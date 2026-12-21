import html
import json
import random
import re
import requests
import streamlit as st
import utils
from views.ranking import oblicz_punkty_za_mecz, wylicz_klasyfikacje

GEMINI_BASE_URL = "[https://generativelanguage.googleapis.com/v1beta](https://generativelanguage.googleapis.com/v1beta)"
PREFEROWANY_MODEL = "models/gemini-3.5-flash-lite"

WYKLUCZONE_SLOWA_MODELU = (
    "embedding",
    "imagen",
    "veo",
    "tts",
    "audio",
    "image",
    "robotics",
    "computer-use",
    "live",
    "aqa",
    "transcribe",
    "dialog",
    "native-audio",
    "research",
    "thinking",
)

FORMATY_PRASOWKI = (
    (
        "Klasyczne studio Liga+ Extra: dynamiczny wstęp o nastrojach w kolejce,"
        " potem najciekawsze zwroty w tabeli i na koniec krótka zapowiedź"
        " kolejnego weekendu."
    ),
    (
        "Pilny flesz redakcyjny: zacznij od największej sensacji lub głównego"
        " ruchu w tabeli, jak z paska 'Z ostatniej chwili', potem krótko"
        " rozlicz resztę bohaterów i pechowców."
    ),
    (
        "Rozdanie mini-nagród kolejki: wymyśl 3-4 lekkie, piłkarskie kategorie"
        " (inne niż w poprzednich wydaniach) i pod każdą w 2 zdaniach"
        " skomentuj fakty z raportu."
    ),
    (
        "Opowieść z szatni i taktycznej tablicy: skup się na jednym głównym"
        " pojedynku kolejki albo starciu 'serce vs rozum', a pozostałe wątki"
        " wpleć wokół niego."
    ),
    (
        "List otwarty komentatora: zwróć się bezpośrednio do grupy, zaczep z"
        " uśmiechem największych wygranych, pechowców oraz tych, którzy"
        " zaspali z typowaniem."
    ),
    (
        "Prasówka przez pryzmat wyścigu o tytuł i walki o utrzymanie: najpierw"
        " rzut oka na cały obraz rundy, potem konkretne dowody z tej kolejki"
        " (serie, rekordy, rodzynki)."
    ),
)


def pobierz_klucz_gemini():
  try:
    klucz = st.secrets.get("GEMINI_API_KEY", "")
    return str(klucz).strip()
  except Exception:
    return ""


def _ocen_model_gemini(nazwa_modelu):
  """Wyższa krotka oznacza bardziej preferowany model do podsumowań."""
  low = nazwa_modelu.lower()
  dokladny_ulubiony = 1 if low == PREFEROWANY_MODEL else 0
  jest_flash_lite = 1 if "flash-lite" in low else 0
  jest_flash = 1 if "flash" in low else 0
  stabilny = (
      0 if any(x in low for x in ("preview", "exp", "alpha", "beta")) else 1
  )
  m = re.search(r"gemini-(\d+(?:\.\d+)?)", low)
  wersja = float(m.group(1)) if m else 0.0
  return (
      dokladny_ulubiony,
      jest_flash_lite,
      stabilny,
      jest_flash,
      wersja,
      nazwa_modelu,
  )


@st.cache_data(ttl=600, show_spinner=False)
def _pobierz_modele_z_api(api_key):
  """Pobiera listę modeli i rzuca wyjątek przy błędzie, aby cache nie zapisywał pustej listy."""
  resp = requests.get(
      f"{GEMINI_BASE_URL}/models",
      headers={"x-goog-api-key": api_key},
      params={"pageSize": 200},
      timeout=15,
  )
  if resp.status_code != 200:
    try:
      msg = resp.json().get("error", {}).get("message", resp.text[:250])
    except Exception:
      msg = resp.text[:250]
    raise RuntimeError(f"HTTP {resp.status_code}: {msg}")

  dane = resp.json()
  modele = []
  for item in dane.get("models", []):
    nazwa = str(item.get("name", ""))
    metody = item.get("supportedGenerationMethods", []) or []
    if "generateContent" not in metody:
      continue
    low = nazwa.lower()
    if not low.startswith("models/gemini-"):
      continue
    if any(slowo in low for slowo in WYKLUCZONE_SLOWA_MODELU):
      continue
    modele.append(nazwa)

  if not modele:
    raise RuntimeError(
        "API nie zwróciło żadnego pasującego modelu tekstowego Gemini."
    )

  modele.sort(key=_ocen_model_gemini, reverse=True)
  return modele


def pobierz_dostepne_modele_gemini(api_key, pokaz_blad=True):
  """Zwraca listę modeli Gemini; przy błędzie pokazuje powód i daje model domyślny."""
  if not api_key:
    return []

  try:
    return list(_pobierz_modele_z_api(api_key))
  except Exception as e:
    if pokaz_blad:
      st.warning(
          f"Nie udało się odświeżyć listy modeli z API ({e}). Ustawiam"
          f" domyślny model `{PREFEROWANY_MODEL}`."
      )
    return [PREFEROWANY_MODEL]


pobierz_dostepne_modele_gemini.clear = _pobierz_modele_z_api.clear


def _wyciagnij_gole(mecz):
  gole_h = mecz.get("gole_gospodarze")
  gole_a = mecz.get("gole_goscie")
  wynik_str = str(mecz.get("wynik", ""))

  if (gole_h is None or gole_a is None) and ":" in wynik_str:
    parts = wynik_str.split(":")
    try:
      gole_h = int(parts[0].strip())
      gole_a = int(parts[1].strip())
    except Exception:
      return None, None

  if gole_h is None or gole_a is None:
    return None, None

  try:
    return int(gole_h), int(gole_a)
  except (ValueError, TypeError):
    return None, None


def _powod_rozstrzygniecia(wyzej, nizej):
  if wyzej["Punkty"] != nizej["Punkty"]:
    return ""
  if wyzej["Dokładne"] != nizej["Dokładne"]:
    return (
        f"więcej trafień za 3 pkt ({wyzej['Dokładne']} vs {nizej['Dokładne']})"
    )
  if wyzej["Turbokozak"] != nizej["Turbokozak"]:
    return (
        f"więcej tytułów Turbokozaka ({wyzej['Turbokozak']} vs"
        f" {nizej['Turbokozak']})"
    )
  if wyzej["Ostatnia_Kolejka"] != nizej["Ostatnia_Kolejka"]:
    return (
        f"lepszy wynik w tej kolejce ({wyzej['Ostatnia_Kolejka']} vs"
        f" {nizej['Ostatnia_Kolejka']})"
    )
  if round(wyzej["Sredni_Blad"], 6) != round(nizej["Sredni_Blad"], 6):
    return (
        f"niższy średni błąd bramkowy ({wyzej['Sredni_Blad']:.2f} vs"
        f" {nizej['Sredni_Blad']:.2f})"
    )
  if wyzej["Historia_Kolejek"] != nizej["Historia_Kolejek"]:
    return "lepsze wyniki we wcześniejszych kolejkach"
  if wyzej["Mecze"] != nizej["Mecze"]:
    return f"wyższa frekwencja ({wyzej['Mecze']} vs {nizej['Mecze']})"
  return "pełny remis statystyczny"


def _wynik_slownie(gole_dla, gole_przeciw):
  if gole_dla > gole_przeciw:
    return "zwyciestwo"
  if gole_dla < gole_przeciw:
    return "porazka"
  return "remis"


def pobierz_rozegrane_kolejki(wszystkie_mecze):
  kolejki = set()
  for m in wszystkie_mecze:
    if str(m.get("status", "")).upper() != "FT":
      continue
    gole_h, gole_a = _wyciagnij_gole(m)
    if gole_h is not None and gole_a is not None:
      kolejki.add(utils.wyciagnij_numer_kolejki(m.get("kolejka")))
  return sorted(kolejki)


def wylicz_raport_kolejki(
    wszystkie_mecze, gracze, wszystkie_typy, info_gracze, wybrana_kolejka
):
  """Tworzy kompletny, zweryfikowany raport JSON dla kolejki i całej rundy."""
  mapa_meczow = {str(m["id"]): m for m in wszystkie_mecze}
  gracze_set = set(gracze)

  typy_mapa = {}
  for t in wszystkie_typy:
    nick = str(t.get("gracz_nick", "")).strip()
    mecz_id = str(t.get("mecz_id"))
    if nick not in gracze_set or mecz_id not in mapa_meczow:
      continue
    typ_h = t.get("typ_gospodarze")
    typ_a = t.get("typ_goscie")
    if typ_h is None or typ_a is None:
      continue
    try:
      typy_mapa[(mecz_id, nick)] = (int(typ_h), int(typ_a))
    except (ValueError, TypeError):
      continue

  rekordy_ft_do_kolejki = []
  punkty_w_kolejce = {}
  dokladne_w_kolejce = {}
  trafione_w_kolejce = {}
  pudla_w_kolejce = {}
  mecze_w_kolejce = {}
  bledy_w_kolejce = {}
  remisy_trafione = {g: 0 for g in gracze}
  historia_meczow_gracza = {g: [] for g in gracze}
  rozegrane_kolejki_set = set()

  mecze_wybranej_ft = []
  mecze_wybranej_inne = []

  for m in wszystkie_mecze:
    nr_kol = utils.wyciagnij_numer_kolejki(m.get("kolejka"))
    status = str(m.get("status", "")).upper()
    gole_h, gole_a = _wyciagnij_gole(m)

    if nr_kol == wybrana_kolejka:
      if status == "FT" and gole_h is not None and gole_a is not None:
        mecze_wybranej_ft.append((m, gole_h, gole_a))
      else:
        mecze_wybranej_inne.append({
            "mecz": f"{m.get('gospodarze', '?')} - {m.get('goscie', '?')}",
            "status": status or "NS",
        })

    if (
        status != "FT"
        or gole_h is None
        or gole_a is None
        or nr_kol > wybrana_kolejka
    ):
      continue

    rozegrane_kolejki_set.add(nr_kol)
    mecz_id = str(m["id"])
    data_str = str(m.get("data_meczu") or "")

    for g in gracze:
      typ_pair = typy_mapa.get((mecz_id, g))
      if typ_pair is None:
        continue
      typ_h, typ_a = typ_pair
      pts = oblicz_punkty_za_mecz(typ_h, typ_a, gole_h, gole_a)
      blad = abs(typ_h - gole_h) + abs(typ_a - gole_a)

      rekordy_ft_do_kolejki.append({
          "nick": g,
          "nr_kolejki": nr_kol,
          "pts": pts,
          "blad": blad,
      })

      punkty_w_kolejce.setdefault(nr_kol, {})[g] = (
          punkty_w_kolejce.get(nr_kol, {}).get(g, 0) + pts
      )
      dokladne_w_kolejce.setdefault(nr_kol, {})[g] = (
          dokladne_w_kolejce.get(nr_kol, {}).get(g, 0)
          + (1 if pts == 3 else 0)
      )
      trafione_w_kolejce.setdefault(nr_kol, {})[g] = (
          trafione_w_kolejce.get(nr_kol, {}).get(g, 0)
          + (1 if pts == 1 else 0)
      )
      pudla_w_kolejce.setdefault(nr_kol, {})[g] = (
          pudla_w_kolejce.get(nr_kol, {}).get(g, 0)
          + (1 if pts == 0 else 0)
      )
      mecze_w_kolejce.setdefault(nr_kol, {})[g] = (
          mecze_w_kolejce.get(nr_kol, {}).get(g, 0) + 1
      )
      bledy_w_kolejce.setdefault(nr_kol, {})[g] = (
          bledy_w_kolejce.get(nr_kol, {}).get(g, 0) + blad
      )

      if gole_h == gole_a and pts > 0:
        remisy_trafione[g] += 1

      historia_meczow_gracza[g].append((data_str, nr_kol, pts))

  rozegrane_kolejki = sorted(rozegrane_kolejki_set)

  # Tabela główna przed i po wybranej kolejce
  tabela_po = wylicz_klasyfikacje(gracze, rekordy_ft_do_kolejki, info_gracze)
  poprzednie_kolejki = [k for k in rozegrane_kolejki if k < wybrana_kolejka]
  poprzednie_miejsca = {}
  stary_lider = None

  if poprzednie_kolejki:
    rekordy_przed = [
        r for r in rekordy_ft_do_kolejki if r["nr_kolejki"] < wybrana_kolejka
    ]
    tabela_przed = wylicz_klasyfikacje(gracze, rekordy_przed, info_gracze)
    poprzednie_miejsca = {
        s["Gracz"]: idx + 1 for idx, s in enumerate(tabela_przed)
    }
    if tabela_przed:
      stary_lider = tabela_przed[0]["Gracz"]

  pkt_lidera = tabela_po[0]["Punkty"] if tabela_po else 0
  nowy_lider = tabela_po[0]["Gracz"] if tabela_po else None

  tabela_raport = []
  ruchy = []
  for idx, s in enumerate(tabela_po):
    miejsce = idx + 1
    nick = s["Gracz"]
    poprz = poprzednie_miejsca.get(nick)
    zmiana = (poprz - miejsce) if poprz is not None else 0

    powod_remisu = ""
    if idx > 0 and tabela_po[idx - 1]["Punkty"] == s["Punkty"]:
      powod_remisu = (
          f"Za {tabela_po[idx - 1]['Gracz']}: "
          + _powod_rozstrzygniecia(tabela_po[idx - 1], s)
      )

    tabela_raport.append({
        "miejsce": miejsce,
        "poprzednie_miejsce": poprz,
        "zmiana_miejsc": zmiana,
        "gracz": nick,
        "pkt": s["Punkty"],
        "strata_do_lidera": pkt_lidera - s["Punkty"],
        "dokladne_3pkt": s["Dokładne"],
        "trafione_1pkt": s["Trafione"],
        "mecze": s["Mecze"],
        "turbokozaki": s["Turbokozak"],
        "sr_blad": round(s["Sredni_Blad"], 2) if s["Mecze"] > 0 else None,
        "ulubiony_klub": s["Klub"] or None,
        "rozstrzygniecie_przy_rownych_pkt": powod_remisu or None,
    })
    if poprz is not None:
      ruchy.append((nick, zmiana, poprz, miejsce))

  max_awans = max((r[1] for r in ruchy), default=0)
  najwiekszy_awans = [
      {"gracz": r[0], "awans_o": r[1], "z": r[2], "na": r[3]}
      for r in ruchy
      if max_awans > 0 and r[1] == max_awans
  ]
  max_spadek = min((r[1] for r in ruchy), default=0)
  najwiekszy_spadek = [
      {"gracz": r[0], "spadek_o": abs(r[1]), "z": r[2], "na": r[3]}
      for r in ruchy
      if max_spadek < 0 and r[1] == max_spadek
  ]

  # Analiza meczów wybranej kolejki
  mecze_raport = []
  rodzynki = []
  serce_vs_rozum = []

  for m, gole_h, gole_a in mecze_wybranej_ft:
    mecz_id = str(m["id"])
    gosp = str(m.get("gospodarze", "Gospodarz"))
    gosc = str(m.get("goscie", "Gość"))
    nazwa_meczu = f"{gosp} - {gosc}"
    wynik_str = f"{gole_h}:{gole_a}"

    trafili_3 = []
    trafili_1 = []
    spudlowali = []
    nie_typowali = []
    suma_pkt_meczu = 0

    for g in gracze:
      typ_pair = typy_mapa.get((mecz_id, g))
      klub_gracza = str(
          (info_gracze.get(g) or {}).get("ulubiony_klub", "")
      ).strip()

      if typ_pair is None:
        nie_typowali.append(g)
        if (
            klub_gracza
            and klub_gracza != "— Brak —"
            and klub_gracza.lower() in (gosp.lower(), gosc.lower())
            and mecze_w_kolejce.get(wybrana_kolejka, {}).get(g, 0) > 0
        ):
          serce_vs_rozum.append({
              "gracz": g,
              "klub": klub_gracza,
              "mecz": nazwa_meczu,
              "typ": "brak typu (mimo typowania innych meczów kolejki)",
              "wynik": wynik_str,
              "zdobyte_pkt": 0,
          })
        continue

      typ_h, typ_a = typ_pair
      pts = oblicz_punkty_za_mecz(typ_h, typ_a, gole_h, gole_a)
      suma_pkt_meczu += pts
      if pts == 3:
        trafili_3.append(g)
      elif pts == 1:
        trafili_1.append(g)
      else:
        spudlowali.append(g)

      if klub_gracza and klub_gracza != "— Brak —":
        kl = klub_gracza.lower()
        if kl == gosp.lower():
          serce_vs_rozum.append({
              "gracz": g,
              "klub": klub_gracza,
              "mecz": nazwa_meczu,
              "typ": f"{typ_h}:{typ_a}",
              "wynik": wynik_str,
              "typ_na_swoj_klub": _wynik_slownie(typ_h, typ_a),
              "faktyczny_wynik_klubu": _wynik_slownie(gole_h, gole_a),
              "zdobyte_pkt": pts,
          })
        elif kl == gosc.lower():
          serce_vs_rozum.append({
              "gracz": g,
              "klub": klub_gracza,
              "mecz": nazwa_meczu,
              "typ": f"{typ_h}:{typ_a}",
              "wynik": wynik_str,
              "typ_na_swoj_klub": _wynik_slownie(typ_a, typ_h),
              "faktyczny_wynik_klubu": _wynik_slownie(gole_a, gole_h),
              "zdobyte_pkt": pts,
          })

    liczba_typow = len(trafili_3) + len(trafili_1) + len(spudlowali)
    mecze_raport.append({
        "mecz": nazwa_meczu,
        "wynik": wynik_str,
        "wytypowalo": liczba_typow,
        "laczne_pkt_ligi": suma_pkt_meczu,
        "trafienia_3pkt": len(trafili_3),
        "kto_3pkt": trafili_3,
        "trafienia_1pkt": len(trafili_1),
        "pudla": len(spudlowali),
        "nie_typowalo": len(nie_typowali),
    })

    if len(trafili_3) == 1:
      rodzynki.append({
          "typ": "jedyny_dokladny_wynik_3pkt",
          "gracz": trafili_3[0],
          "mecz": nazwa_meczu,
          "wynik": wynik_str,
      })
    if len(trafili_3) + len(trafili_1) == 1 and liczba_typow >= 3:
      jedyny = (trafili_3 + trafili_1)[0]
      rodzynki.append({
          "typ": "jedyny_ktory_zapunktowal_w_meczu",
          "gracz": jedyny,
          "mecz": nazwa_meczu,
          "wynik": wynik_str,
      })

  mecze_do_oceny = [x for x in mecze_raport if x["wytypowalo"] >= 3]
  najwieksza_pulapka = []
  najwieksza_kopalnia = []
  if mecze_do_oceny:
    min_suma = min(x["laczne_pkt_ligi"] for x in mecze_do_oceny)
    max_suma = max(x["laczne_pkt_ligi"] for x in mecze_do_oceny)
    najwieksza_pulapka = [
        {
            "mecz": x["mecz"],
            "wynik": x["wynik"],
            "pkt_ligi": x["laczne_pkt_ligi"],
            "trafienia_3pkt": x["trafienia_3pkt"],
            "pudla": x["pudla"],
        }
        for x in mecze_do_oceny
        if x["laczne_pkt_ligi"] == min_suma
    ]
    najwieksza_kopalnia = [
        {
            "mecz": x["mecz"],
            "wynik": x["wynik"],
            "pkt_ligi": x["laczne_pkt_ligi"],
            "trafienia_3pkt": x["trafienia_3pkt"],
            "pudla": x["pudla"],
        }
        for x in mecze_do_oceny
        if x["laczne_pkt_ligi"] == max_suma and max_suma != min_suma
    ]

  # Wyniki graczy w wybranej kolejce + nieobecni
  liczba_ft_w_kolejce = len(mecze_wybranej_ft)
  wyniki_kolejki = []
  nieobecni_cala = []
  spoznialscy_czesciowi = []

  aktywni_w_wybranej = {
      g: punkty_w_kolejce.get(wybrana_kolejka, {}).get(g, 0)
      for g in gracze
      if mecze_w_kolejce.get(wybrana_kolejka, {}).get(g, 0) > 0
  }

  for g in gracze:
    mcz_k = mecze_w_kolejce.get(wybrana_kolejka, {}).get(g, 0)
    if mcz_k == 0:
      op_razem = sum(
          1
          for k in rozegrane_kolejki
          if mecze_w_kolejce.get(k, {}).get(g, 0) == 0
      )
      op_z_rzedu = 0
      for k in reversed(rozegrane_kolejki):
        if mecze_w_kolejce.get(k, {}).get(g, 0) == 0:
          op_z_rzedu += 1
        else:
          break
      nieobecni_cala.append({
          "gracz": g,
          "opuszczone_kolejki_razem": op_razem,
          "opuszczone_kolejki_z_rzedu": op_z_rzedu,
      })
      continue

    pkt_k = punkty_w_kolejce[wybrana_kolejka][g]
    dok_k = dokladne_w_kolejce[wybrana_kolejka][g]
    traf_k = trafione_w_kolejce[wybrana_kolejka][g]
    pudla_k = pudla_w_kolejce[wybrana_kolejka][g]
    sr_blad_k = round(bledy_w_kolejce[wybrana_kolejka][g] / mcz_k, 2)
    opuscil = liczba_ft_w_kolejce - mcz_k

    wyniki_kolejki.append({
        "gracz": g,
        "pkt": pkt_k,
        "trafione_3pkt": dok_k,
        "trafione_1pkt": traf_k,
        "pudla": pudla_k,
        "wytypowane_mecze": mcz_k,
        "opuszczone_mecze": opuscil,
        "sr_blad_w_kolejce": sr_blad_k,
    })

    if opuscil > 0:
      brakujace = []
      for m, _, _ in mecze_wybranej_ft:
        if (str(m["id"]), g) not in typy_mapa:
          brakujace.append(
              f"{m.get('gospodarze', '?')} - {m.get('goscie', '?')}"
          )
      spoznialscy_czesciowi.append({
          "gracz": g,
          "wytypowane": mcz_k,
          "opuszczone": opuscil,
          "brakujace_mecze": brakujace,
      })

  wyniki_kolejki.sort(
      key=lambda x: (x["pkt"], x["trafione_3pkt"], -x["sr_blad_w_kolejce"]),
      reverse=True,
  )

  turbokozak_kol = None
  mister_pudlo_kol = None
  if aktywni_w_wybranej:
    max_p = max(aktywni_w_wybranej.values())
    min_p = min(aktywni_w_wybranej.values())
    turbokozak_kol = {
        "pkt": max_p,
        "gracze": [g for g, p in aktywni_w_wybranej.items() if p == max_p],
    }
    if max_p != min_p:
      mister_pudlo_kol = {
          "pkt": min_p,
          "gracze": [g for g, p in aktywni_w_wybranej.items() if p == min_p],
      }

  # Statystyki całej rundy (do wybranej kolejki)
  tk_liczba = {g: 0 for g in gracze}
  tk_pkt = {g: 0 for g in gracze}
  mp_liczba = {g: 0 for g in gracze}
  mp_pkt = {g: 0 for g in gracze}
  wszystkie_wyniki_kol = []

  for nr_k in rozegrane_kolejki:
    akt = {
        g: punkty_w_kolejce.get(nr_k, {}).get(g, 0)
        for g in gracze
        if mecze_w_kolejce.get(nr_k, {}).get(g, 0) > 0
    }
    if not akt:
      continue
    mx = max(akt.values())
    mn = min(akt.values())
    for g, p in akt.items():
      if p == mx:
        tk_liczba[g] += 1
        tk_pkt[g] += p
      if mx != mn and p == mn:
        mp_liczba[g] += 1
        mp_pkt[g] += p
      wszystkie_wyniki_kol.append({
          "gracz": g,
          "kolejka": nr_k,
          "pkt": p,
          "dokladne_3pkt": dokladne_w_kolejce.get(nr_k, {}).get(g, 0),
      })

  rekord_rundy = None
  nowy_lub_wyrownany_rekord = []
  if wszystkie_wyniki_kol:
    naj_pkt = max(x["pkt"] for x in wszystkie_wyniki_kol)
    rekordy = [x for x in wszystkie_wyniki_kol if x["pkt"] == naj_pkt]
    rekord_rundy = {"pkt": naj_pkt, "kto": rekordy[:5]}
    nowy_lub_wyrownany_rekord = [
        x for x in rekordy if x["kolejka"] == wybrana_kolejka
    ]

  # Serie meczowe
  serie_info = []
  przerwane_serie = []
  for g in gracze:
    mecze_g = sorted(historia_meczow_gracza[g], key=lambda x: (x[0], x[1]))
    max_s = 0
    cur_s = 0
    seria_przed_kolejka = 0
    for _, nr_k, pts in mecze_g:
      if nr_k < wybrana_kolejka:
        seria_przed_kolejka = seria_przed_kolejka + 1 if pts > 0 else 0
      if pts > 0:
        cur_s += 1
        if cur_s > max_s:
          max_s = cur_s
      else:
        cur_s = 0
    serie_info.append({
        "gracz": g,
        "rekord_serii": max_s,
        "aktualna_seria": cur_s,
    })
    if seria_przed_kolejka >= 4 and cur_s == 0:
      przerwane_serie.append({
          "gracz": g,
          "przerwana_passa_meczow": seria_przed_kolejka,
      })

  ostatnie_3 = rozegrane_kolejki[-3:]
  forma_3 = sorted(
      [
          {
              "gracz": g,
              "pkt_ostatnie_3": sum(
                  punkty_w_kolejce.get(k, {}).get(g, 0) for k in ostatnie_3
              ),
              "mecze_ostatnie_3": sum(
                  mecze_w_kolejce.get(k, {}).get(g, 0) for k in ostatnie_3
              ),
          }
          for g in gracze
      ],
      key=lambda x: (x["pkt_ostatnie_3"], x["mecze_ostatnie_3"]),
      reverse=True,
  )

  aktywni_ogolem = [s for s in tabela_po if s["Mecze"] > 0]
  snajper_top = [
      {
          "gracz": s["Gracz"],
          "sr_blad": round(s["Sredni_Blad"], 2),
          "mecze": s["Mecze"],
      }
      for s in sorted(aktywni_ogolem, key=lambda x: x["Sredni_Blad"])[:5]
  ]
  skutecznosc_top = [
      {
          "gracz": s["Gracz"],
          "sr_pkt_na_mecz": round(s["Punkty"] / s["Mecze"], 2),
          "pkt": s["Punkty"],
          "mecze": s["Mecze"],
      }
      for s in sorted(
          aktywni_ogolem, key=lambda x: x["Punkty"] / x["Mecze"], reverse=True
      )[:5]
  ]
  turbokozacy_top = sorted(
      [
          {"gracz": g, "tytuly": tk_liczba[g], "pkt_w_wygranych": tk_pkt[g]}
          for g in gracze
          if tk_liczba[g] > 0
      ],
      key=lambda x: (x["tytuly"], x["pkt_w_wygranych"]),
      reverse=True,
  )[:5]
  mister_pudlo_top = sorted(
      [
          {
              "gracz": g,
              "tytuly": mp_liczba[g],
              "pkt_w_tych_kolejkach": mp_pkt[g],
          }
          for g in gracze
          if mp_liczba[g] > 0
      ],
      key=lambda x: (x["tytuly"], -x["pkt_w_tych_kolejkach"]),
      reverse=True,
  )[:5]
  remisy_top = sorted(
      [
          {"gracz": g, "trafione_remisy": remisy_trafione[g]}
          for g in gracze
          if remisy_trafione[g] > 0
      ],
      key=lambda x: x["trafione_remisy"],
      reverse=True,
  )[:5]

  return {
      "kolejka": wybrana_kolejka,
      "czy_wszystkie_mecze_kolejki_zakonczone": len(mecze_wybranej_inne) == 0,
      "liczba_meczow_ft_w_kolejce": liczba_ft_w_kolejce,
      "mecze_przelozone_lub_nierozegrane": mecze_wybranej_inne,
      "aktualna_kolejka": {
          "turbokozak": turbokozak_kol,
          "mister_pudlo": mister_pudlo_kol,
          "nowy_lub_wyrownany_rekord_rundy": nowy_lub_wyrownany_rekord,
          "wyniki_graczy": wyniki_kolejki,
          "nieobecni_cala_kolejka": nieobecni_cala,
          "spoznialscy_czesciowi": spoznialscy_czesciowi,
          "najwieksza_pulapka": najwieksza_pulapka,
          "najwieksza_kopalnia_pkt": najwieksza_kopalnia,
          "rodzynki": rodzynki,
          "serce_vs_rozum_ulubione_kluby": serce_vs_rozum,
          "mecze": mecze_raport,
      },
      "kontekst_rundy": {
          "rozegrane_kolejki_liczba": len(rozegrane_kolejki),
          "zmiana_lidera": (
              {"byl": stary_lider, "jest": nowy_lider}
              if stary_lider and nowy_lider and stary_lider != nowy_lider
              else None
          ),
          "najwiekszy_awans": najwiekszy_awans,
          "najwiekszy_spadek": najwiekszy_spadek,
          "tabela_glowna": tabela_raport,
          "turbokozacy_top": turbokozacy_top,
          "mister_pudlo_top": mister_pudlo_top,
          "snajper_male_pkt_top": snajper_top,
          "forma_ostatnie_3_kolejki": {
              "kolejki": ostatnie_3,
              "top_3": forma_3[:3],
              "dol_3": forma_3[-3:] if len(forma_3) >= 3 else forma_3,
          },
          "skutecznosc_pkt_na_mecz_top": skutecznosc_top,
          "krol_remisow_top": remisy_top,
          "rekord_kolejki_rundy": rekord_rundy,
          "najdluzsze_serie_top": sorted(
              serie_info,
              key=lambda x: (x["rekord_serii"], x["aktualna_seria"]),
              reverse=True,
          )[:5],
          "aktywne_serie_min_4": [
              x for x in serie_info if x["aktualna_seria"] >= 4
          ],
          "przerwane_serie_w_tej_kolejce": przerwane_serie,
      },
  }


def _parsuj_odpowiedz_json(tekst):
  tekst = tekst.strip()
  if tekst.startswith("```"):
    tekst = re.sub(r"^```(?:json)?\s*", "", tekst)
    tekst = re.sub(r"\s*```$", "", tekst)
  try:
    dane = json.loads(tekst)
    if isinstance(dane, dict) and ("tytul" in dane or "tresc" in dane):
      return (
          str(dane.get("tytul", "")).strip(),
          str(dane.get("tresc", "")).strip(),
      )
  except Exception:
    pass

  linie = [ln.strip() for ln in tekst.splitlines() if ln.strip()]
  if not linie:
    return "", ""
  return linie[0][:100], "\n\n".join(linie[1:])


def wyczysc_do_messengera(tekst):
  """Usuwa resztki formatowania markdown i myślników em-dash."""
  if not tekst:
    return ""
  w = str(tekst)
  w = w.replace("—", ",").replace("–", "-")
  w = re.sub(r"\*\*(.*?)\*\*", r"\1", w)
  w = re.sub(r"__(.*?)__", r"\1", w)
  w = re.sub(r"^#+\s*", "", w, flags=re.MULTILINE)
  w = re.sub(r"[ \t]+,", ",", w)
  w = re.sub(r"\n{3,}", "\n\n", w)
  return w.strip()


def sformatuj_do_messengera(kolejka, tytul, tresc):
  czysty_tytul = wyczysc_do_messengera(tytul)
  czysta_tresc = wyczysc_do_messengera(tresc)
  naglowek = f"⚽ EKSTRAKLAPA TYPER | {kolejka}. KOLEJKA"
  if czysty_tytul:
    return f"{naglowek}\n📰 {czysty_tytul}\n\n{czysta_tresc}"
  return f"{naglowek}\n\n{czysta_tresc}"


def generuj_prasowke_ai(
    api_key,
    raport,
    poprzednie_prasowki=None,
    notka_admina="",
    model_name=None,
    styl_opis="Standardowa (Liga+ Extra, 180-260 słów)",
):
  """Wysyła zweryfikowany raport JSON do Gemini API i zwraca (sukces, tytul, tresc, blad)."""
  if not api_key:
    return (
        False,
        "",
        "",
        "Brak klucza GEMINI_API_KEY w Streamlit Secrets.",
    )

  dostepne = pobierz_dostepne_modele_gemini(api_key, pokaz_blad=False)
  kandydaci_modeli = []

  if model_name:
    pelna = (
        model_name
        if model_name.startswith("models/")
        else f"models/{model_name}"
    )
    kandydaci_modeli.append(pelna)
  for m in dostepne:
    if m not in kandydaci_modeli:
      kandydaci_modeli.append(m)

  if not kandydaci_modeli:
    kandydaci_modeli = [PREFEROWANY_MODEL]

  # Maksymalnie 2 próby: wybrany model + 1 model zapasowy na wypadek timeoutu / 429 / 503
  kandydaci_modeli = kandydaci_modeli[:2]

  if "Krótka" in styl_opis:
    instrukcja_dlugosci = (
        "Długość: ok. 110-160 słów. Krótko, dynamicznie, idealnie do wrzucenia"
        " na Messengera bez przewijania."
    )
    temperatura = 0.9
  elif "Mocniejsza" in styl_opis:
    instrukcja_dlugosci = (
        "Długość: ok. 200-280 słów. Więcej sportowej szyderki, błyskotliwych"
        " porównań i lekkich docinków dla pechowców oraz zapominalskich, ale"
        " wciąż sympatycznie i z klasą."
    )
    temperatura = 1.05
  else:
    instrukcja_dlugosci = (
        "Długość: ok. 180-260 słów. 3-4 krótkie, wartkie akapity z oszczędnymi"
        " emoji."
    )
    temperatura = 0.95

  wylosowany_format = random.choice(FORMATY_PRASOWKI)

  system_instruction = f"""Jesteś prowadzącym i felietonistą ligowego studia "Liga+ Extra" dla prywatnej grupy znajomych grających w "Ekstraklapa Typer" (PKO BP Ekstraklasa).
Twój styl: półprofesjonalny komentarz sportowy połączony z ciętym, ale sympatycznym humorem (kolejka cudów, autobus w polu karnym, winda w górę, strefa spadkowa, puchary, chłodna kalkulacja vs serce kibica).

Koncepcja i forma tego wydania:
{wylosowany_format}

Zasady twarde:
1. Opieraj się WYŁĄCZNIE na faktach i liczbach z dostarczonego raportu JSON. Nigdy nie wymyślaj wyników meczów, punktów, miejsc ani nazwisk.
2. Możesz lekko podszczypywać i żartować z formy, słabej kolejki, błędnych typów na ulubiony klub czy zgapionych/nieoddanych typów ("sami sobie winni, tabela nie bierze jeńców, pewnie żałują"), ale trzymaj się wyłącznie sportu i zabawy. Zero ataków osobistych i zero niemiłego tonu.
3. Wykorzystaj najciekawsze wątki z kolejki ORAZ szerszy kontekst całej rundy: zmiany w tabeli, ścisk punktowy, rozstrzygnięcia dogrywki (np. 3 pkt, Turbokozak, mały błąd), serie, rekordy, rodzynki, mecz-pułapkę, typowanie ulubionego klubu oraz ewentualne nawiązania do poprzednich prasówek. Nie musisz na siłę wymieniać każdej osoby z tabeli; skup się na historiach, które naprawdę robią robotę.
4. Nie powtarzaj układu akapitów, stylu otwarcia, porównań ani puent z poprzednich opublikowanych prasówek. Traktuj je tylko jako pamięć wątków (do ewentualnego nawiązania fabularnego), a nie jako szablon do skopiowania.
5. Jeśli w raporcie są mecze przełożone lub nierozegrane, krótko o tym wspomnij, żeby nikt się nie zdziwił.
6. Jeśli użytkownik przekazał notkę admina, wpleć ją naturalnie jako smaczek z szatni.
7. Nie używaj składni Markdown typu **pogrubienie**, *kursywa*, # nagłówki ani list z gwiazdkami. Pisz czystym tekstem z naturalnymi akapitami i umiarkowaną liczbą emoji, tak aby tekst wyglądał świetnie także po wklejeniu do Messengera.
8. Nie używaj długich pauz typu "—" (em-dash). Zamiast nich stosuj przecinki, dwukropki lub kropki.
9. {instrukcja_dlugosci}

Zwróć wyłącznie obiekt JSON o dokładnie dwóch polach:
- "tytul": chwytliwy, prasowy tytuł kolejki (maks. ok. 8-12 słów, bez emoji na początku lub maksymalnie jedno)
- "tresc": kompletny tekst prasówki (bez powtarzania tytułu w pierwszej linii)."""

  kontekst_poprzednich = []
  if poprzednie_prasowki:
    for p in poprzednie_prasowki[:2]:
      kontekst_poprzednich.append({
          "kolejka": p.get("kolejka"),
          "tytul": p.get("tytul", ""),
          "tresc": str(p.get("tresc", ""))[:1200],
      })

  payload_dane = {
      "raport_faktow": raport,
      "poprzednie_opublikowane_prasowki_dla_ciaglosci": kontekst_poprzednich,
      "notka_admina_z_szatni": notka_admina.strip() if notka_admina else None,
  }

  body = {
      "system_instruction": {"parts": [{"text": system_instruction}]},
      "contents": [
          {
              "role": "user",
              "parts": [
                  {
                      "text": (
                          "Napisz prasówkę dla kolejki numer"
                          f" {raport.get('kolejka')} na podstawie poniższych"
                          " danych:\n"
                          + json.dumps(
                              payload_dane, ensure_ascii=False, indent=None
                          )
                      )
                  }
              ],
          }
      ],
      "generationConfig": {
          "temperature": temperatura,
          "responseMimeType": "application/json",
      },
  }

  ostatni_blad = ""
  for idx, aktualny_model in enumerate(kandydaci_modeli):
    try:
      resp = requests.post(
          f"{GEMINI_BASE_URL}/{aktualny_model}:generateContent",
          headers={
              "x-goog-api-key": api_key,
              "Content-Type": "application/json",
          },
          json=body,
          timeout=45,
      )

      if resp.status_code != 200:
        try:
          err_msg = resp.json().get("error", {}).get("message", resp.text[:300])
        except Exception:
          err_msg = resp.text[:300]

        if resp.status_code in (401, 403):
          return (
              False,
              "",
              "",
              f"Odrzucono klucz API ({resp.status_code}): {err_msg}",
          )
        if resp.status_code in (429, 500, 503):
          ostatni_blad = (
              f"Chwilowy błąd Gemini ({resp.status_code}, model"
              f" {aktualny_model}): {err_msg}"
          )
          if idx + 1 < len(kandydaci_modeli):
            continue
          return False, "", "", ostatni_blad
        return (
            False,
            "",
            "",
            f"Błąd Gemini API ({resp.status_code}, model {aktualny_model}):"
            f" {err_msg}",
        )

      wynik = resp.json()
      kandydaci = wynik.get("candidates", [])
      if not kandydaci:
        ostatni_blad = (
            f"Model {aktualny_model} nie zwrócił żadnej odpowiedzi (puste"
            " candidates)."
        )
        if idx + 1 < len(kandydaci_modeli):
          continue
        return False, "", "", ostatni_blad

      parts = kandydaci[0].get("content", {}).get("parts", [])
      tekst = "".join(
          p.get("text", "")
          for p in parts
          if not p.get("thought") and "text" in p
      ).strip()

      if not tekst:
        ostatni_blad = f"Odpowiedź modelu {aktualny_model} była pusta."
        if idx + 1 < len(kandydaci_modeli):
          continue
        return False, "", "", ostatni_blad

      tytul, tresc = _parsuj_odpowiedz_json(tekst)
      tytul = wyczysc_do_messengera(tytul)
      tresc = wyczysc_do_messengera(tresc)

      if not tresc:
        return (
            False,
            "",
            "",
            "Nie udało się odczytać treści z odpowiedzi modelu.",
        )

      return True, tytul, tresc, ""

    except requests.Timeout:
      ostatni_blad = (
          f"Przekroczono czas oczekiwania dla modelu {aktualny_model} (45 s)."
      )
      if idx + 1 < len(kandydaci_modeli):
        continue
      return False, "", "", ostatni_blad
    except Exception as e:
      return False, "", "", f"Błąd połączenia z Gemini API: {str(e)}"

  return False, "", "", ostatni_blad or "Nie udało się wygenerować prasówki."


def formatuj_karte_prasowki_html(kolejka, tytul, tresc, zaktualizowano=""):
  """Renderuje estetyczną kartę prasówki w stylu telewizyjnym."""
  tytul_bezp = html.escape(str(tytul or f"Podsumowanie {kolejka}. kolejki"))
  akapity_raw = [
      a.strip() for a in str(tresc or "").split("\n\n") if a.strip()
  ]
  if len(akapity_raw) <= 1:
    akapity_raw = [a.strip() for a in str(tresc or "").split("\n") if a.strip()]

  akapity_html = "".join(
      '<p style="margin:0 0 14px 0; line-height:1.68; font-size:15.5px;'
      ' color:#e5e7eb;">'
      f'{html.escape(a).replace(chr(10), "<br>")}</p>'
      for a in akapity_raw
  )

  stopka_html = ""
  if zaktualizowano:
    stopka_html = (
        '<div style="margin-top:16px; padding-top:12px;'
        ' border-top:1px solid rgba(255,255,255,0.08); color:#8f9bba;'
        f' font-size:11px; text-align:right;">Wydanie:'
        f' {html.escape(zaktualizowano)}</div>'
    )

  return (
      '<div style="max-width:860px; margin:0 auto; background:#0b0e14;'
      ' border:1px solid rgba(0,242,255,0.22); border-radius:14px;'
      ' padding:24px 26px; box-shadow:0 10px 30px rgba(0,0,0,0.45);">'
      '<div style="display:flex; justify-content:space-between;'
      ' align-items:center; flex-wrap:wrap; gap:8px; padding-bottom:14px;'
      ' margin-bottom:18px; border-bottom:2px solid #00f2ff;">'
      '<div>'
      '<div style="font-size:10px; font-weight:700; letter-spacing:2px;'
      ' color:#8f9bba; text-transform:uppercase;">STUDIO LIGA+ EXTRA •'
      ' PRASÓWKA TYPERA</div>'
      '<div style="font-size:22px; font-weight:900; color:#ffffff;'
      f' margin-top:4px; line-height:1.25;">{tytul_bezp}</div>'
      '</div>'
      '<div style="background:linear-gradient(135deg,#0052cc 0%,#00f2ff 100%);'
      ' color:#fff; padding:6px 14px; border-radius:8px; font-weight:900;'
      f' font-size:13px; letter-spacing:1px; text-transform:uppercase;">{kolejka}.'
      ' KOLEJKA</div>'
      '</div>'
      f'<div>{akapity_html}</div>'
      f'{stopka_html}'
      '</div>'
  )
