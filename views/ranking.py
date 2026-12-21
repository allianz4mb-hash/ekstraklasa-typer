import database
import pandas as pd
import streamlit as st
import utils


def oblicz_punkty_za_mecz(typ_h, typ_a, wynik_h, wynik_a):
  if (
      typ_h is None
      or typ_a is None
      or wynik_h is None
      or wynik_a is None
  ):
    return 0

  try:
    typ_h, typ_a = int(typ_h), int(typ_a)
    wynik_h, wynik_a = int(wynik_h), int(wynik_a)
  except (ValueError, TypeError):
    return 0

  if typ_h == wynik_h and typ_a == wynik_a:
    return 3

  roznica_typ = typ_h - typ_a
  roznica_wynik = wynik_h - wynik_a

  if (
      (roznica_typ > 0 and roznica_wynik > 0)
      or (roznica_typ < 0 and roznica_wynik < 0)
      or (roznica_typ == 0 and roznica_wynik == 0)
  ):
    return 1

  return 0


def wylicz_klasyfikacje(gracze, rekordy_ft, info_gracze):
  """Wylicza posortowaną tabelę według 5-stopniowej hierarchii z regulaminu."""
  statystyki = {
      g: {
          "Gracz": g,
          "Punkty": 0,
          "Dokładne": 0,
          "Trafione": 0,
          "Mecze": 0,
          "Suma_Bledow": 0,
          "Turbokozak": 0,
          "Klub": (info_gracze.get(g) or {}).get("ulubiony_klub", ""),
      }
      for g in gracze
  }

  punkty_w_kolejce = {}
  mecze_w_kolejce = {}
  rozegrane_kolejki_set = set()

  for r in rekordy_ft:
    nick = r["nick"]
    pts = r["pts"]
    blad = r["blad"]
    nr_kolejki = r["nr_kolejki"]

    statystyki[nick]["Mecze"] += 1
    statystyki[nick]["Punkty"] += pts
    statystyki[nick]["Suma_Bledow"] += blad

    if pts == 3:
      statystyki[nick]["Dokładne"] += 1
    elif pts == 1:
      statystyki[nick]["Trafione"] += 1

    rozegrane_kolejki_set.add(nr_kolejki)

    if nr_kolejki not in punkty_w_kolejce:
      punkty_w_kolejce[nr_kolejki] = {}
      mecze_w_kolejce[nr_kolejki] = {}

    punkty_w_kolejce[nr_kolejki][nick] = (
        punkty_w_kolejce[nr_kolejki].get(nick, 0) + pts
    )
    mecze_w_kolejce[nr_kolejki][nick] = (
        mecze_w_kolejce[nr_kolejki].get(nick, 0) + 1
    )

  rozegrane_kolejki = sorted(rozegrane_kolejki_set, reverse=True)

  for nr_kol in rozegrane_kolejki:
    aktywni = {
        g: punkty_w_kolejce[nr_kol].get(g, 0)
        for g in gracze
        if mecze_w_kolejce[nr_kol].get(g, 0) > 0
    }
    if aktywni:
      max_pkt_kol = max(aktywni.values())
      for g, pkt_kol in aktywni.items():
        if pkt_kol == max_pkt_kol:
          statystyki[g]["Turbokozak"] += 1

  for g, s in statystyki.items():
    s["Sredni_Blad"] = (
        s["Suma_Bledow"] / s["Mecze"] if s["Mecze"] > 0 else float("inf")
    )
    s["Ostatnia_Kolejka"] = (
        punkty_w_kolejce[rozegrane_kolejki[0]].get(g, 0)
        if rozegrane_kolejki
        else 0
    )
    s["Historia_Kolejek"] = tuple(
        punkty_w_kolejce[k].get(g, 0) for k in rozegrane_kolejki[1:]
    )

  def klucz_sortowania(s):
    sredni_blad_key = (
        -round(s["Sredni_Blad"], 6) if s["Mecze"] > 0 else float("-inf")
    )
    return (
        s["Punkty"],
        s["Dokładne"],
        s["Turbokozak"],
        s["Ostatnia_Kolejka"],
        sredni_blad_key,
        s["Historia_Kolejek"],
        s["Mecze"],
    )

  return sorted(statystyki.values(), key=klucz_sortowania, reverse=True)


def render_ranking(wszystkie_mecze):
  gracze = database.pobierz_liste_graczy()
  wszystkie_typy = database.pobierz_wszystkie_typy()
  info_gracze = database.pobierz_informacje_o_graczach()
  kluby_mapa = database.pobierz_mapa_klubow_logo(wszystkie_mecze)

  if not gracze:
    st.info("Brak zarejestrowanych graczy w bazie.")
    return

  mapa_meczow = {str(m["id"]): m for m in wszystkie_mecze}
  gracze_set = set(gracze)
  aktualna_kolejka_nr = utils.wyznacz_aktualna_kolejke(wszystkie_mecze)

  rekordy_ft = []
  rozegrane_kolejki_set = set()

  for t in wszystkie_typy:
    nick = t.get("gracz_nick")
    mecz_id = str(t.get("mecz_id"))

    if nick not in gracze_set or mecz_id not in mapa_meczow:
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
        pass

    typ_h = t.get("typ_gospodarze")
    typ_a = t.get("typ_goscie")

    if (
        gole_h is not None
        and gole_a is not None
        and typ_h is not None
        and typ_a is not None
    ):
      try:
        typ_h_int, typ_a_int = int(typ_h), int(typ_a)
        gole_h_int, gole_a_int = int(gole_h), int(gole_a)
      except (ValueError, TypeError):
        continue

      pts = oblicz_punkty_za_mecz(
          typ_h_int, typ_a_int, gole_h_int, gole_a_int
      )
      blad = abs(typ_h_int - gole_h_int) + abs(typ_a_int - gole_a_int)
      nr_kolejki = utils.wyciagnij_numer_kolejki(mecz.get("kolejka"))

      rekordy_ft.append({
          "nick": nick,
          "nr_kolejki": nr_kolejki,
          "pts": pts,
          "blad": blad,
      })
      rozegrane_kolejki_set.add(nr_kolejki)

  posortowani = wylicz_klasyfikacje(gracze, rekordy_ft, info_gracze)

  # Porównanie pozycji względem stanu sprzed ostatniej rozegranej kolejki
  rozegrane_kolejki = sorted(rozegrane_kolejki_set)
  poprzednie_miejsca = {}
  kolejka_bazowa_nr = None

  if len(rozegrane_kolejki) >= 2:
    ostatnia_nr = rozegrane_kolejki[-1]
    kolejka_bazowa_nr = rozegrane_kolejki[-2]
    rekordy_poprzednie = [
        r for r in rekordy_ft if r["nr_kolejki"] < ostatnia_nr
    ]
    posortowani_poprzednio = wylicz_klasyfikacje(
        gracze, rekordy_poprzednie, info_gracze
    )
    poprzednie_miejsca = {
        s["Gracz"]: idx + 1 for idx, s in enumerate(posortowani_poprzednio)
    }

  df = pd.DataFrame(posortowani)
  l_graczy = len(df)

  css_style = """<style>
.ekstraklasa-container {
    font-family: 'Montserrat', 'Arial Black', sans-serif;
    max-width: 900px;
    margin: 0 auto;
    background-color: #0b0e14;
    padding: 15px;
    border-radius: 12px;
    box-shadow: 0 10px 30px rgba(0,0,0,0.5);
}
.tv-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: #06090e;
    padding: 12px 18px;
    border-radius: 8px;
    margin-bottom: 12px;
    border-bottom: 2px solid #00f2ff;
}
.tv-logo-title {
    color: #ffffff;
    font-size: 16px;
    font-weight: 900;
    letter-spacing: 1px;
    text-transform: uppercase;
}
.tv-logo-sub {
    color: #8f9bba;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
}
.tv-round-badge {
    background: linear-gradient(135deg, #0052cc 0%, #00f2ff 100%);
    color: #ffffff;
    padding: 6px 14px;
    border-radius: 6px;
    font-weight: 900;
    font-size: 14px;
    letter-spacing: 1px;
    text-transform: uppercase;
    box-shadow: 0 2px 8px rgba(0,242,255,0.3);
}
.ekstraklasa-table {
    width: 100%;
    border-collapse: separate;
    border-spacing: 0 6px;
}
.ekstraklasa-header {
    color: #8f9bba;
    font-size: 11px;
    text-transform: uppercase;
    font-weight: 800;
    letter-spacing: 1px;
    padding: 8px 6px;
}
.ekstraklasa-row {
    height: 48px;
    font-size: 15px;
    font-weight: 800;
    text-transform: uppercase;
}
.pos-lider {
    background: linear-gradient(90deg, #00f2ff 0%, #15c5cf 100%);
    color: #05131a;
}
.pos-podium {
    background: linear-gradient(90deg, #bcbebe 0%, #a2a4a4 100%);
    color: #111;
}
.pos-srodek {
    background: #1b2028;
    color: #ffffff;
}
.pos-spadek {
    background: linear-gradient(90deg, #d32f2f 0%, #9a0007 100%);
    color: #ffffff;
}
.cell-pos {
    width: 68px;
    text-align: center;
    padding: 0 4px 0 8px;
    white-space: nowrap;
    border-top-left-radius: 6px;
    border-bottom-left-radius: 6px;
}
.pos-wrap {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
}
.pos-num {
    min-width: 18px;
    text-align: center;
    font-size: 16px;
    font-weight: 900;
}
.trend-badge {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 28px;
    padding: 2px 5px;
    border-radius: 999px;
    background: rgba(6, 12, 20, 0.85);
    border: 1px solid rgba(255, 255, 255, 0.14);
    font-size: 10px;
    font-weight: 800;
    line-height: 1.1;
    letter-spacing: 0;
}
.trend-up {
    color: #4ade80;
}
.trend-down {
    color: #ff6b6b;
}
.trend-same {
    color: #cbd5e1;
}
.cell-logo {
    width: 35px;
    text-align: center;
}
.cell-logo img {
    width: 26px;
    height: 26px;
    object-fit: contain;
    vertical-align: middle;
}
.cell-nick {
    text-align: left;
    padding-left: 8px;
    letter-spacing: 0.5px;
}
.cell-pts {
    text-align: center;
    width: 60px;
    font-size: 18px;
    font-weight: 900;
}
.cell-stat {
    text-align: center;
    width: 50px;
    font-size: 13px;
    opacity: 0.85;
}
.cell-stat-last {
    text-align: center;
    width: 50px;
    font-size: 13px;
    opacity: 0.85;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
}
.trend-legend {
    margin-top: 8px;
    text-align: right;
    color: #8f9bba;
    font-size: 11px;
    font-weight: 600;
}
</style>"""

  tv_header_html = (
      '<div class="tv-header"><div><div class="tv-logo-sub">PKO BANK'
      ' POLSKI</div><div class="tv-logo-title">⚽'
      f' EKSTRAKLAPA</div></div><div class="tv-round-badge">{aktualna_kolejka_nr}.'
      ' KOLEJKA</div></div>'
  )

  html_rows = []
  for idx, row in df.iterrows():
    miejsce = idx + 1
    nick = row["Gracz"]
    klub = row["Klub"]
    pts = row["Punkty"]
    dok = row["Dokładne"]
    traf = row["Trafione"]
    mcz = row["Mecze"]

    logo_url = kluby_mapa.get(klub, "")
    if logo_url:
      logo_img = f'<img src="{logo_url}" title="{klub}">'
    else:
      logo_img = '<span style="opacity:0.3;">⚽</span>'

    if miejsce == 1:
      klasa_pos = "pos-lider"
    elif miejsce in [2, 3]:
      klasa_pos = "pos-podium"
    elif l_graczy >= 4 and miejsce > (l_graczy - 2):
      klasa_pos = "pos-spadek"
    else:
      klasa_pos = "pos-srodek"

    if nick in poprzednie_miejsca:
      poprz = poprzednie_miejsca[nick]
      roznica = poprz - miejsce
      if roznica > 0:
        tooltip = (
            f"Awans o {roznica} (poprzednio: {poprz}. miejsce po"
            f" {kolejka_bazowa_nr}. kolejce)"
        )
        trend_html = (
            f'<span class="trend-badge trend-up" title="{tooltip}">'
            f'▲{roznica}</span>'
        )
      elif roznica < 0:
        tooltip = (
            f"Spadek o {abs(roznica)} (poprzednio: {poprz}. miejsce po"
            f" {kolejka_bazowa_nr}. kolejce)"
        )
        trend_html = (
            f'<span class="trend-badge trend-down" title="{tooltip}">'
            f'▼{abs(roznica)}</span>'
        )
      else:
        tooltip = (
            f"Bez zmian (poprzednio: {poprz}. miejsce po"
            f" {kolejka_bazowa_nr}. kolejce)"
        )
        trend_html = (
            f'<span class="trend-badge trend-same" title="{tooltip}">•</span>'
        )
    else:
      trend_html = ""

    row_html = (
        f'<tr class="ekstraklasa-row {klasa_pos}"><td class="cell-pos">'
        f'<div class="pos-wrap"><span class="pos-num">{miejsce}</span>'
        f'{trend_html}</div></td><td class="cell-logo">{logo_img}</td><td'
        f' class="cell-nick">{nick}</td><td class="cell-pts">{pts}</td><td'
        f' class="cell-stat">{dok}</td><td class="cell-stat">{traf}</td><td'
        f' class="cell-stat-last">{mcz}</td></tr>'
    )
    html_rows.append(row_html)

  rows_combined = "".join(html_rows)

  if kolejka_bazowa_nr is not None:
    legend_html = (
        '<div class="trend-legend">'
        f'Zmiana pozycji względem stanu po {kolejka_bazowa_nr}. kolejce: '
        '<span class="trend-up">▲</span> awans · '
        '<span class="trend-down">▼</span> spadek · '
        '<span class="trend-same">•</span> bez zmian'
        '</div>'
    )
  else:
    legend_html = (
        '<div class="trend-legend">'
        'Strzałki zmian pozycji pojawią się od 2. rozegranej kolejki.'
        '</div>'
    )

  full_html = (
      f"{css_style}<div"
      f' class="ekstraklasa-container">{tv_header_html}<table'
      ' class="ekstraklasa-table"><thead><tr><th class="ekstraklasa-header"'
      ' style="text-align:center;">#</th><th class="ekstraklasa-header"'
      ' style="text-align:center;">KLUB</th><th class="ekstraklasa-header"'
      ' style="text-align:left; padding-left:8px;">GRACZ</th><th'
      ' class="ekstraklasa-header" style="text-align:center;">PKT</th><th'
      ' class="ekstraklasa-header" style="text-align:center;">3PKT</th><th'
      ' class="ekstraklasa-header" style="text-align:center;">1PKT</th><th'
      ' class="ekstraklasa-header"'
      f' style="text-align:center;">MECZE</th></tr></thead><tbody>{rows_combined}</tbody></table>{legend_html}</div>'
  )

  st.markdown(full_html, unsafe_allow_html=True)
