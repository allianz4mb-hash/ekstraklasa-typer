import database
import pandas as pd
import streamlit as st
import utils


def render_statystyki(wszystkie_mecze):
  st.header("📊 Centrum Statystyk i Hala Sław")
  st.caption(
      "Dodatkowe klasyfikacje i ciekawostki z całej rundy. Każdy znajdzie tu"
      " kategorię dla siebie!"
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

  # Inicjalizacja licznikow dla kazdego gracza
  stats = {
      g: {
          "Gracz": g,
          "Punkty": 0,
          "Mecze": 0,
          "Dokladne": 0,
          "Suma_Bledow": 0,
          "Turbokozak": 0,
          "Mister_Pudlo": 0,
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

  # Zliczanie Turbokozakow, Mister Pudlo oraz rekordow kolejki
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
      if max_pkt != min_pkt and pkt_kol == min_pkt:
        stats[g]["Mister_Pudlo"] += 1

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

  # --- PODSUMOWANIE LIDEROW KATEGORII (KAFELKI NA GORZE) ---
  aktywni_ogolem = [s for s in stats.values() if s["Mecze"] > 0]

  if aktywni_ogolem:
    lider_kozak = max(
        aktywni_ogolem, key=lambda x: (x["Turbokozak"], x["Punkty"])
    )
    lider_snajper = min(
        aktywni_ogolem,
        key=lambda x: (x["Suma_Bledow"] / x["Mecze"], -x["Mecze"]),
    )
    lider_seria = max(
        aktywni_ogolem, key=lambda x: (x["Max_Seria"], x["Aktualna_Seria"])
    )
    najlepszy_rekord = max(
        rekordy_kolejki, key=lambda x: (x["Punkty"], x["3 pkt"])
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
      st.metric(
          "👑 Król Turbokozaków",
          lider_kozak["Gracz"],
          f"{lider_kozak['Turbokozak']} wygr. kolejek",
      )
    with k2:
      sr_blad = lider_snajper["Suma_Bledow"] / lider_snajper["Mecze"]
      st.metric(
          "🎯 Najlepszy Snajper",
          lider_snajper["Gracz"],
          f"{sr_blad:.2f} błędu / mecz",
      )
    with k3:
      st.metric(
          "🔥 Rekord Kolejki",
          f"{najlepszy_rekord['Gracz']} ({najlepszy_rekord['Punkty']} pkt)",
          najlepszy_rekord["Kolejka"],
      )
    with k4:
      st.metric(
          "⚡ Najdłuższa Seria",
          lider_seria["Gracz"],
          f"{lider_seria['Max_Seria']} meczów z rzędu",
      )

  st.markdown("---")

  # --- RZAD 1: TURBOKOZAK I MISTER PUDLO ---
  col1, col2 = st.columns(2)

  with col1:
    st.subheader("👑 Klasyfikacja Turbokozaków")
    df_kozak = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Tytuły": s["Turbokozak"],
            "Punkty razem": s["Punkty"],
        }
        for s in stats.values()
    ]).sort_values(
        by=["Tytuły", "Punkty razem"], ascending=[False, False]
    )
    df_kozak.insert(0, "#", range(1, len(df_kozak) + 1))
    st.dataframe(df_kozak, use_container_width=True, hide_index=True)

  with col2:
    st.subheader("🙈 Klasyfikacja Mister Pudło")
    df_pudlo = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Tytuły": s["Mister_Pudlo"],
            "Mecze": s["Mecze"],
        }
        for s in stats.values()
    ]).sort_values(
        by=["Tytuły", "Mecze"], ascending=[False, False]
    )
    df_pudlo.insert(0, "#", range(1, len(df_pudlo) + 1))
    st.dataframe(df_pudlo, use_container_width=True, hide_index=True)

  # --- RZAD 2: MALE PUNKTY I REKORD KOLEJKI ---
  col3, col4 = st.columns(2)

  with col3:
    st.subheader("🎯 Snajper (Małe Punkty)")
    st.caption(
        "Im niższy średni błąd bramkowy na mecz, tym bliżej rzeczywistych"
        " wyników."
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
      ]).sort_values(by=["Śr. błąd", "Mecze"], ascending=[True, False])
      df_snajper.insert(0, "#", range(1, len(df_snajper) + 1))
      st.dataframe(df_snajper, use_container_width=True, hide_index=True)

  with col4:
    st.subheader("🔥 Rekord Kolejki (TOP 5)")
    st.caption("Najwyższe zdobycze punktowe w jednej kolejce w tej rundzie.")
    df_rekordy = (
        pd.DataFrame(rekordy_kolejki)
        .sort_values(
            by=["Punkty", "3 pkt", "_nr_kol"], ascending=[False, False, True]
        )
        .head(5)
        .drop(columns=["_nr_kol"])
    )
    df_rekordy.insert(0, "#", range(1, len(df_rekordy) + 1))
    st.dataframe(df_rekordy, use_container_width=True, hide_index=True)

  # --- RZAD 3: TABELA FORMY I SKUTECZNOSC ---
  col5, col6 = st.columns(2)

  with col5:
    etykieta_formy = ", ".join(f"{k}." for k in ostatnie_3)
    st.subheader("📈 Tabela Formy (Ostatnie 3 kolejki)")
    st.caption(f"Uwzględnione kolejki: {etykieta_formy}")
    df_forma = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Punkty": s["Forma_3"],
            "Mecze": s["Mecze_3"],
        }
        for s in stats.values()
    ]).sort_values(by=["Punkty", "Mecze"], ascending=[False, False])
    df_forma.insert(0, "#", range(1, len(df_forma) + 1))
    st.dataframe(df_forma, use_container_width=True, hide_index=True)

  with col6:
    st.subheader("📊 Skuteczność (Średnia pkt/mecz)")
    st.caption(
        "Ranking wyrównujący szanse przy różnej liczbie wytypowanych meczów."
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
          by=["Śr. pkt/mecz", "Punkty"], ascending=[False, False]
      )
      df_skut.insert(0, "#", range(1, len(df_skut) + 1))
      st.dataframe(df_skut, use_container_width=True, hide_index=True)

  # --- RZAD 4: KROL REMISOW I NAJDLUZSZA SERIA ---
  col7, col8 = st.columns(2)

  with col7:
    st.subheader("🤝 Król Remisów")
    st.caption("Liczba poprawnie wyczutych remisów (za 1 pkt lub 3 pkt).")
    df_remisy = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Trafione remisy": s["Trafione_Remisy"],
            "Mecze": s["Mecze"],
        }
        for s in stats.values()
    ]).sort_values(
        by=["Trafione remisy", "Mecze"], ascending=[False, False]
    )
    df_remisy.insert(0, "#", range(1, len(df_remisy) + 1))
    st.dataframe(df_remisy, use_container_width=True, hide_index=True)

  with col8:
    st.subheader("⚡ Najdłuższa Seria")
    st.caption("Najwięcej wytypowanych meczów z rzędu ze zdobytym min. 1 pkt.")
    df_seria = pd.DataFrame([
        {
            "Gracz": s["Gracz"],
            "Rekord serii": s["Max_Seria"],
            "Aktualna seria": s["Aktualna_Seria"],
        }
        for s in stats.values()
    ]).sort_values(
        by=["Rekord serii", "Aktualna seria"], ascending=[False, False]
    )
    df_seria.insert(0, "#", range(1, len(df_seria) + 1))
    st.dataframe(df_seria, use_container_width=True, hide_index=True)
