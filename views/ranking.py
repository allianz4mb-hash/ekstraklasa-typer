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


def render_ranking(wszystkie_mecze):
  gracze = database.pobierz_liste_graczy()
  wszystkie_typy = database.pobierz_wszystkie_typy()
  info_gracze = database.pobierz_informacje_o_graczach()
  kluby_mapa = database.pobierz_mapa_klubow_logo(wszystkie_mecze)

  if not gracze:
    st.info("Brak zarejestrowanych graczy w bazie.")
    return

  mapa_meczow = {str(m["id"]): m for m in wszystkie_mecze}
  aktualna_kolejka_nr = utils.wyznacz_aktualna_kolejke(wszystkie_mecze)

  statystyki = {
      g: {
          "Gracz": g,
          "Punkty": 0,
          "Dokładne": 0,
          "Trafione": 0,
          "Mecze": 0,
          "Suma_Bledow": 0,
          "Turbokozak": 0,
          "Klub": info_gracze.get(g, {}).get("ulubiony_klub", ""),
      }
      for g in gracze
  }

  # Zbieranie punktow i aktywnosci w poszczegolnych kolejkach (do Turbokozaka i historii)
  punkty_w_kolejce = {}
  mecze_w_kolejce = {}
  rozegrane_kolejki_set = set()

  for t in wszystkie_typy:
    nick = t.get("gracz_nick")
    mecz_id = str(t.get("mecz_id"))

    if nick not in statystyki:
      continue

    if mecz_id in mapa_meczow:
      mecz = mapa_meczow[mecz_id]

      status_meczu = str(mecz.get("status", "")).upper()
      if status_meczu != "FT":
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

        statystyki[nick]["Mecze"] += 1
        statystyki[nick]["Punkty"] += pts
        statystyki[nick]["Suma_Bledow"] += blad

        if pts == 3:
          statystyki[nick]["Dokładne"] += 1
        elif pts == 1:
          statystyki[nick]["Trafione"] += 1

        nr_kolejki = utils.wyciagnij_numer_kolejki(mecz.get("kolejka"))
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

  # Kolejki posortowane od najnowszej do najstarszej
  rozegrane_kolejki = sorted(rozegrane_kolejki_set, reverse=True)

  # Zliczanie tytulow Turbokozaka Kolejki
  for nr_kol in rozegrane_kolejki:
    aktywni = {
        g: punkty_w_kolejce[nr_kol].get(g, 0)
        for g in gracze
        if mecze_w_kolejce[nr_kol].get(g, 0
