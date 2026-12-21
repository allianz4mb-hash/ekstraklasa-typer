import database
import pandas as pd
import streamlit as st
import utils


def dodaj_miejsca_ex_aequo(df, klucze_remisu):
  """Dodaje kolumnę '#' z miejscami ex aequo (np. 1, 1, 3) dla posortowanego DataFrame."""
  miejsca = []
  poprzedni_klucz = None
  aktualne_miejsce = 1

  for idx, (_, row) in enumerate(df.iterrows()):
    klucz = tuple(row[k] for k in klucze_remisu)
    if klucz != poprzedni_klucz:
      aktualne_miejsce = idx + 1
      poprzedni_klucz = klucz
    miejsca.append(aktualne_miejsce)

  df_out = df.copy()
  df_out.insert(0, "#", miejsca)
  return df_out


def formatuj_liderow(lista_nickow):
  """Ładnie formatuje listę liderów na kafelku, gdy jest remis na 1. miejscu."""
  if not lista_nickow:
    return "-"
  if len(lista_nickow) <= 2:
    return ", ".join(lista_nickow)
  return f"{lista_nickow[0]} (+{len(lista_nickow) - 1})"


def renderuj_naglowek_sekcji(tytul, typ_badge, tekst_badge):
  """Wyświetla nagłówek mini-rankingu wraz z czytelną etykietą jego roli."""
  if typ_badge == "ranking":
    kolor_tla = "#0e7490"
    kolor_tekstu = "#ffffff"
    ikona = "🏆"
  else:
    kolor_tla = "#475569"
    kolor_tekstu = "#f1f5f9"
    ikona = "👀"

  st.markdown(
      f'<div style="display:flex; align-items:center; flex-wrap:wrap; gap:8px; '
      f'margin-top:10px; margin-bottom:2px;">'
      f'<span style="font-size:1.25rem; font-weight:700; line-height:1.2;">{tytul}</span>'
      f'<span style="background:{kolor_tla}; color:{kolor_tekstu}; '
      f'font-size:10px; font-weight:700; letter-spacing:0.4px; padding:3px 9px; '
      f'border-radius:999px; text-transform:uppercase; white-space:nowrap;">'
      f'{ikona} {tekst_badge}</span>'
      f'</div>',
      unsafe_allow_html=True,
  )


def render_statystyki(wszystkie_mecze):
  st.header("📊 Centrum Statystyk i Hala Sław")
  st.caption(
      "Dodatkowe klasyfikacje i ciekawostki z całej rundy. Przy identycznych"
      " wynikach gracze zajmują miejsca ex aequo."
  )

  gracze = database.pobierz_liste_graczy()
  wszystkie_typy = database.pobierz_wszystkie_typy()

  if not gracze:
    st.info("Brak zarejestrowanych graczy w bazie.")
    return

  if not wszystkie_mecze or not wszystkie_typy:
    st.info(
        "Statystyki pojawią się po rozegraniu pierwszych meczów i zliczeniu"
        " typów."
    )
    return

  mapa_meczow = {str(m["id"]): m for m in wszystkie_mecze}

  stats = {
      g: {
          "Gracz": g,
          "Punkty": 0,
          "Mecze": 0,
          "Dokladne": 0,
          "Suma_Bledow": 0,
          "Turbokozak": 0,
          "Turbokozak_Pkt": 0,
          "Mister_Pudlo": 0,
          "Mister_Pudlo_Pkt": 0,
          "Trafione_Remisy": 0,
          "Max_Seria": 0,
          "Aktualna_Seria": 0,
      }
      for g in gracze
  }

  punkty_w_kolejce = {}
  dokladne_w_kolejce = {}
  mecze_w_kolejce = {}
  historia_meczow_gracza = {g: [] for g in gracze}

  for t in wszystkie_typy:
    nick = str(t.get("gracz_nick", "")).strip()
    mecz_id = str(t.get("mecz_id"))

    if nick not in stats or mecz_id not in mapa_meczow:
      continue

    mecz = mapa_meczow[mecz_id]
    if str(mecz.get("status", "")).upper() != "FT":
      continue

    gole_h = mecz.get("gole_gospodarze")
    gole_a = mecz.get("gole_goscie")
    wynik_str = str(mecz.get("wynik", ""))

    if (gole_h is None or gole_a is None) and ":" in wynik_str:
      parts = wynik_str.split(":")
      try:
        gole_h = int(parts[0].strip())
        gole_a = int(parts[1].strip())
      except Exception:
        continue

    typ_h = t.get("typ_gospodarze")
    typ_a = t.get("typ_goscie")

    if (
        gole_h is None
        or gole_a is None
        or typ_h is None
        or typ_a is None
    ):
      continue

    try:
      typ_h_int, typ_a_int = int(typ_h), int(typ_a)
      gole_h_int, gole_a_int = int(gole_h), int(gole_a)
    except (ValueError, TypeError):
      continue

    pts = utils.oblicz_punkty_za_mecz(
        typ_h_int, typ_a_int, gole_h_int, gole_a_int
    )
    blad = abs(typ_h_int - gole_h_int) + abs(typ_a_int - gole_a_int)

    stats[nick]["Mecze"] += 1
    stats[nick]["Punkty"] += pts
    stats[nick]["Suma_Bledow"] += blad

    if pts == 3:
      stats[nick]["Dokladne"] += 1

    if gole_h_int == gole_a_int and pts > 0:
      stats[nick]["Trafione_Remisy"] += 1

    nr_kol = utils.wyciagnij_numer_kolejki(mecz.get("kolejka"))
    if nr_kol not in punkty_w_kolejce:
      punkty_w_kolejce[nr_kol] = {}
      dokladne_w_kolejce[nr_kol] = {}
      mecze_w_kolejce[nr_kol] = {}

    punkty_w_kolejce[nr_kol][nick] = (
        punkty_w_kolejce[nr_kol].get(nick, 0) + pts
    )
    dokladne_w_kolejce[nr_kol][nick] = dokladne_w_kolejce[nr_kol].get(
        nick, 0
    ) + (1 if pts == 3 else 0)
    mecze_w_kolejce[nr_kol][nick] = mecze_w_kolejce[nr_kol].get(nick, 0) + 1

    historia_meczow_gracza[nick].append(
        (str(mecz.get("data_meczu") or ""), nr_kol, pts)
    )

  rozegrane_kolejki = sorted(punkty_w_kolejce.keys())

  if not rozegrane_kolejki:
    st.info(
        "Brak zakończonych meczów z wytypowanymi wynikami. Wróć tu po"
        " pierwszym gwizdku końcowym!"
    )
    return

  # Zliczanie Turbokozakow, Mister Pudlo (wraz z punktami z tych kolejek) oraz rekordow
  rekordy_kolejki = []

  for nr_kol in rozegrane_kolejki:
    aktywni = {
        g: punkty_w_kolejce[nr_kol].get(g, 0)
        for g in gracze
        if mecze_w_kolejce[nr_kol].get(g, 0) > 0
    }
    if not aktywni:
      continue

    max_pkt = max(aktywni.values())
    min_pkt = min(aktywni.values())

    for g, pkt_kol in aktywni.items():
      if pkt_kol == max_pkt:
        stats[g]["Turbokozak"] += 1
        stats[g]["Turbokozak_Pkt"] += pkt_kol
      if max_pkt != min_pkt and pkt_kol == min_pkt:
        stats[g]["Mister_Pudlo"] += 1
        stats[g]["Mister_Pudlo_Pkt"] += pkt_kol

      rekordy_kolejki.append({
          "Gracz": g,
          "Kolejka": f"{nr_kol}. kolejka",
          "Punkty": pkt_kol,
          "3 pkt": dokladne_w_kolejce[nr_kol].get(g, 0),
          "_nr_kol": nr_kol,
      })

  # Zliczanie najdluzszej i aktualnej serii meczow z punktami
  for g in gracze:
    mecze_gracza = sorted(
        historia_meczow_gracza[g], key=lambda x: (x[0], x[1])
    )
    max_s = 0
    cur_s = 0
    for _, _, pts in mecze_gracza:
      if pts > 0:
        cur_s += 1
        if cur_s > max_s:
          max_s = cur_s
      else:
        cur_s = 0
    stats[g]["Max_Seria"] = max_s
    stats[g]["Aktualna_Seria"] = cur_s

  # Ostatnie 3 rozegrane kolejki do Tabeli Formy
  ostatnie_3 = rozegrane_kolejki[-3:]
  for g in gracze:
    stats[g]["Forma_3"] = sum(
        punkty_w_kolejce[k].get(g, 0) for k in ostatnie_3
    )
    stats[g]["Mecze_3"] = sum(
        mecze_w_kolejce[k].get(g, 0) for k in ostatnie_3
    )

  # --- PODSUMOWANIE LIDEROW KATEGORII (KAFELKI NA GORZE Z OBSLUGA REMISOW) ---
  aktywni_ogolem = [s for s in stats.values() if s["Mecze"] > 0]

  if aktywni_ogolem and rekordy_kolejki:
    best_kozak_key = max(
        (s["Turbokozak"], s["Turbokozak_Pkt"]) for s in aktywni_ogolem
    )
    liderzy_kozak = [
        s["Gracz"]
        for s in aktywni_ogolem
        if (s["Turbokozak"], s["Turbokozak_Pkt"]) == best_kozak_key
    ]

    best_snajper_val = min(
        round(s["Suma_Bledow"] / s["Mecze"], 2) for s in aktywni_ogolem
    )
    liderzy_snajper = [
        s["Gracz"]
        for s in aktywni_ogolem
        if round(s["Suma_Bledow"] / s["Mecze"], 2) == best_snajper_val
    ]

    best_seria_key = max(
        (s["Max_Seria"], s["Aktualna_Seria"]) for s in aktywni_ogolem
    )
    liderzy_seria = [
        s["Gracz"]
        for s in aktywni_ogolem
        if (s["Max_Seria"], s["Aktualna_Seria"]) == best_seria_key
    ]

    best_rekord_key = max(
        (r["Punkty"], r["3 pkt"]) for r in rekordy_kolejki
    )
    liderzy_rekord = [
        r
        for r in rekordy_kolejki
        if (r["Punkty"], r["3 pkt"]) == best_rekord_key
    ]
    rekord_nicki = list(dict.fromkeys(r["Gracz"] for r in liderzy_rekord))
    rekord_opis = (
        liderzy_rekord[0]["Kolejka"]
        if len(liderzy_rekord) == 1
        else f"{len(liderzy_rekord)}x wyrównany"
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
      st.metric(
          "👑 Król Turbokozaków",
          formatuj_liderow(liderzy_kozak),
          f"{best_kozak_key[0]} wygr. ({best_kozak_key[1]} pkt)",
      )
    with k2:
      st.metric(
          "🎯 Najlepszy Snajper",
          formatuj_liderow(liderzy_snajper),
          f"{best_snajper_val:.2f} błędu / mecz",
      )
    with k3:
      st.metric(
          "🔥 Rekord Kolejki",
          f"{formatuj_liderow(rekord_nicki)} ({best_rekord_key[0]} pkt)",
          rekord_opis,
      )
    with k4:
      st.metric(
          "⚡ Najdłuższa Seria",
          formatuj_liderow(liderzy_seria),
          f"{best_seria_key[0]} meczów z rzędu",
      )

  st.markdown("---")

  # --- KROTKA LEGENDA ---
  st.markdown(
      '<div style="display:flex; flex-wrap:wrap; align-items:center; gap:12px; '
      'font-size:12px; margin-bottom:10px; opacity:0.95;">'
      '<span><span style="background:#0e7490; color:#fff; font-size:10px; '
      'font-weight:700; padding:2px 8px; border-radius:999px; '
      'text-transform:uppercase; white-space:nowrap;">🏆 Dogrywka w tabeli</span> '
      'wpływa na główny ranking przy remisie pkt</span>'
      '<span><span style="background:#475569; color:#f1f5f9; font-size:10px; '
      'font-weight:700; padding:2px 8px; border-radius:999px; '
      'text-transform:uppercase; white-space:nowrap;">👀 Tylko do wglądu</span> '
      'ciekawostka, nie liczy się do głównego rankingu</span>'
      '<span><strong>★</strong> kolumna decyduje o kolejności w danej tabeli '
      '(pozostałe są tylko informacyjne)</span>'
      '</div>',
      unsafe_allow_html=True,
  )

  # --- RZAD 1: TURBOKOZAK I MISTER PUDLO ---
  col1, col2 = st.columns(2)

  with col1:
    renderuj_naglowek_sekcji(
        "👑 Klasyfikacja Turbokozaków", "ranking", "Dogrywka w tabeli #2"
    )
    st.caption(
        "★ Kolejność: Tytuły → Pkt w wygranych. Do tabeli głównej wlicza się"
        " sama liczba tytułów."
    )
    df_kozak = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Tytuły": s["Turbokozak"],
            "Pkt w wygranych": (
                str(s["Turbokozak_Pkt"]) if s["Turbokozak"] > 0 else "-"
            ),
            "_sort_pkt": s["Turbokozak_Pkt"] if s["Turbokozak"] > 0 else -1,
        }
        for s in stats.values()
    ]).sort_values(
        by=["Tytuły", "_sort_pkt", "Gracz"], ascending=[False, False, True]
    )
    df_kozak = dodaj_miejsca_ex_aequo(df_kozak, ["Tytuły", "_sort_pkt"])
    df_kozak = df_kozak.drop(columns=["_sort_pkt"])
    st.dataframe(
        df_kozak,
        width="stretch",
        hide_index=True,
        column_config={
            "Tytuły": st.column_config.NumberColumn(
                label="Tytuły ★",
                help=(
                    "1. kryterium tutaj oraz 2. kryterium dogrywki w tabeli"
                    " głównej."
                ),
            ),
            "Pkt w wygranych": st.column_config.TextColumn(
                label="Pkt w wygranych ★",
                help=(
                    "2. kryterium przy remisie w liczbie tytułów (nie wpływa"
                    " na tabelę główną)."
                ),
            ),
        },
    )

  with col2:
    renderuj_naglowek_sekcji(
        "🙈 Klasyfikacja Mister Pudło", "info", "Tylko do wglądu"
    )
    st.caption(
        "★ Kolejność: Tytuły → Pkt w tych kolejkach (mniej pkt = wyżej)."
    )
    df_pudlo = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Tytuły": s["Mister_Pudlo"],
            "Pkt w tych kolejkach": (
                str(s["Mister_Pudlo_Pkt"]) if s["Mister_Pudlo"] > 0 else "-"
            ),
            "_sort_pkt": (
                s["Mister_Pudlo_Pkt"] if s["Mister_Pudlo"] > 0 else 999999
            ),
        }
        for s in stats.values()
    ]).sort_values(
        by=["Tytuły", "_sort_pkt", "Gracz"], ascending=[False, True, True]
    )
    df_pudlo = dodaj_miejsca_ex_aequo(df_pudlo, ["Tytuły", "_sort_pkt"])
    df_pudlo = df_pudlo.drop(columns=["_sort_pkt"])
    st.dataframe(
        df_pudlo,
        width="stretch",
        hide_index=True,
        column_config={
            "Tytuły": st.column_config.NumberColumn(
                label="Tytuły ★",
                help="Liczba kolejek z najniższym wynikiem punktowym.",
            ),
            "Pkt w tych kolejkach": st.column_config.TextColumn(
                label="Pkt w tych kolejkach ★",
                help=(
                    "2. kryterium przy remisie: niższa suma punktów daje"
                    " wyższe miejsce."
                ),
            ),
        },
    )

  # --- RZAD 2: MALE PUNKTY I REKORD KOLEJKI ---
  col3, col4 = st.columns(2)

  with col3:
    renderuj_naglowek_sekcji(
        "🎯 Snajper (Małe Punkty)", "ranking", "Dogrywka w tabeli #4"
    )
    st.caption(
        "Im mniej, tym lepiej. ★ Decyduje: Śr. błąd. Suma błędów i Mecze:"
        " tylko informacyjnie."
    )
    if aktywni_ogolem:
      df_snajper = pd.DataFrame([
          {
              "Gracz": s["Gracz"],
              "Śr. błąd": round(s["Suma_Bledow"] / s["Mecze"], 2),
              "Suma błędów": s["Suma_Bledow"],
              "Mecze": s["Mecze"],
          }
          for s in aktywni_ogolem
      ]).sort_values(
          by=["Śr. błąd", "Mecze", "Gracz"], ascending=[True, False, True]
      )
      df_snajper = dodaj_miejsca_ex_aequo(df_snajper, ["Śr. błąd"])
      st.dataframe(
          df_snajper,
          width="stretch",
          hide_index=True,
          column_config={
              "Śr. błąd": st.column_config.NumberColumn(
                  label="Śr. błąd ★",
                  format="%.2f",
                  help=(
                      "Decyduje o miejscu tutaj oraz jako 4. kryterium"
                      " dogrywki w tabeli głównej."
                  ),
              ),
              "Suma błędów": st.column_config.NumberColumn(
                  label="Suma błędów",
                  help="Tylko informacyjnie: nie decyduje o kolejności.",
              ),
              "Mecze": st.column_config.NumberColumn(
                  label="Mecze",
                  help=(
                      "Tylko informacyjnie: nie decyduje o kolejności w tej"
                      " tabeli."
                  ),
              ),
          },
      )

  with col4:
    renderuj_naglowek_sekcji(
        "🔥 Rekord Kolejki (TOP 5)", "info", "Tylko do wglądu"
    )
    st.caption("★ Kolejność: Punkty → 3 pkt. Kolejka: tylko informacyjnie.")
    df_rekordy = pd.DataFrame(rekordy_kolejki).sort_values(
        by=["Punkty", "3 pkt", "_nr_kol", "Gracz"],
        ascending=[False, False, True, True],
    )
    df_rekordy = dodaj_miejsca_ex_aequo(df_rekordy, ["Punkty", "3 pkt"])
    df_rekordy = df_rekordy[df_rekordy["#"] <= 5].drop(columns=["_nr_kol"])
    st.dataframe(
        df_rekordy,
        width="stretch",
        hide_index=True,
        column_config={
            "Kolejka": st.column_config.TextColumn(
                label="Kolejka",
                help="Tylko informacyjnie: kiedy padł wynik.",
            ),
            "Punkty": st.column_config.NumberColumn(
                label="Punkty ★",
                help="1. kryterium w tym rankingu.",
            ),
            "3 pkt": st.column_config.NumberColumn(
                label="3 pkt ★",
                help="2. kryterium przy remisie punktowym.",
            ),
        },
    )

  # --- RZAD 3: TABELA FORMY I SKUTECZNOSC ---
  col5, col6 = st.columns(2)

  with col5:
    etykieta_formy = ", ".join(f"{k}." for k in ostatnie_3)
    renderuj_naglowek_sekcji(
        "📈 Tabela Formy (Ostatnie 3 kolejki)", "info", "Tylko do wglądu"
    )
    st.caption(
        f"Kolejki: {etykieta_formy} ★ Decyduje: Punkty. Mecze: tylko"
        " informacyjnie."
    )
    df_forma = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Punkty": s["Forma_3"],
            "Mecze": s["Mecze_3"],
        }
        for s in stats.values()
    ]).sort_values(
        by=["Punkty", "Mecze", "Gracz"], ascending=[False, False, True]
    )
    df_forma = dodaj_miejsca_ex_aequo(df_forma, ["Punkty"])
    st.dataframe(
        df_forma,
        width="stretch",
        hide_index=True,
        column_config={
            "Punkty": st.column_config.NumberColumn(
                label="Punkty ★",
                help="Suma punktów z ostatnich 3 rozegranych kolejek.",
            ),
            "Mecze": st.column_config.NumberColumn(
                label="Mecze",
                help=(
                    "Tylko informacyjnie: nie decyduje o kolejności w tej"
                    " tabeli."
                ),
            ),
        },
    )

  with col6:
    renderuj_naglowek_sekcji(
        "📊 Skuteczność (Średnia pkt/mecz)", "info", "Tylko do wglądu"
    )
    st.caption(
        "★ Decyduje: Śr. pkt/mecz. Punkty i Mecze: tylko informacyjnie."
    )
    if aktywni_ogolem:
      df_skut = pd.DataFrame([
          {
              "Gracz": s["Gracz"],
              "Śr. pkt/mecz": round(s["Punkty"] / s["Mecze"], 2),
              "Punkty": s["Punkty"],
              "Mecze": s["Mecze"],
          }
          for s in aktywni_ogolem
      ]).sort_values(
          by=["Śr. pkt/mecz", "Punkty", "Gracz"], ascending=[False, False, True]
      )
      df_skut = dodaj_miejsca_ex_aequo(df_skut, ["Śr. pkt/mecz"])
      st.dataframe(
          df_skut,
          width="stretch",
          hide_index=True,
          column_config={
              "Śr. pkt/mecz": st.column_config.NumberColumn(
                  label="Śr. pkt/mecz ★",
                  format="%.2f",
                  help="Decyduje o kolejności w tym rankingu.",
              ),
              "Punkty": st.column_config.NumberColumn(
                  label="Punkty",
                  help="Tylko informacyjnie: nie decyduje o kolejności.",
              ),
              "Mecze": st.column_config.NumberColumn(
                  label="Mecze",
                  help=(
                      "Tylko informacyjnie: nie decyduje o kolejności w tej"
                      " tabeli."
                  ),
              ),
          },
      )

  # --- RZAD 4: KROL REMISOW I NAJDLUZSZA SERIA ---
  col7, col8 = st.columns(2)

  with col7:
    renderuj_naglowek_sekcji(
        "🤝 Król Remisów", "info", "Tylko do wglądu"
    )
    st.caption(
        "Remisy za 1 lub 3 pkt. ★ Decyduje: Trafione remisy. Mecze: tylko"
        " informacyjnie."
    )
    df_remisy = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Trafione remisy": s["Trafione_Remisy"],
            "Mecze": s["Mecze"],
        }
        for s in stats.values()
    ]).sort_values(
        by=["Trafione remisy", "Mecze", "Gracz"], ascending=[False, False, True]
    )
    df_remisy = dodaj_miejsca_ex_aequo(df_remisy, ["Trafione remisy"])
    st.dataframe(
        df_remisy,
        width="stretch",
        hide_index=True,
        column_config={
            "Trafione remisy": st.column_config.NumberColumn(
                label="Trafione remisy ★",
                help="Decyduje o kolejności w tym rankingu.",
            ),
            "Mecze": st.column_config.NumberColumn(
                label="Mecze",
                help=(
                    "Tylko informacyjnie: nie decyduje o kolejności w tej"
                    " tabeli."
                ),
            ),
        },
    )

  with col8:
    renderuj_naglowek_sekcji(
        "⚡ Najdłuższa Seria", "info", "Tylko do wglądu"
    )
    st.caption(
        "Mecze z rzędu z min. 1 pkt. ★ Kolejność: Rekord serii → Aktualna"
        " seria."
    )
    df_seria = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Rekord serii": s["Max_Seria"],
            "Aktualna seria": s["Aktualna_Seria"],
        }
        for s in stats.values()
    ]).sort_values(
        by=["Rekord serii", "Aktualna seria", "Gracz"],
        ascending=[False, False, True],
    )
    df_seria = dodaj_miejsca_ex_aequo(
        df_seria, ["Rekord serii", "Aktualna seria"]
    )
    st.dataframe(
        df_seria,
        width="stretch",
        hide_index=True,
        column_config={
            "Rekord serii": st.column_config.NumberColumn(
                label="Rekord serii ★",
                help="1. kryterium: najdłuższa passa meczów z punktami.",
            ),
            "Aktualna seria": st.column_config.NumberColumn(
                label="Aktualna seria ★",
                help="2. kryterium przy remisie: obecna aktywna passa.",
            ),
        },
    )
