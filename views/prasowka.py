from datetime import datetime
from zoneinfo import ZoneInfo
import ai_podsumowanie
import database
import streamlit as st


def _formatuj_date(ts_str):
  if not ts_str:
    return ""
  try:
    dt = datetime.fromisoformat(str(ts_str).replace("Z", "+00:00"))
    return dt.astimezone(ZoneInfo("Europe/Warsaw")).strftime("%d.%m.%Y, %H:%M")
  except Exception:
    return ""


def render_prasowka():
  st.header("📰 Prasówka: Studio Liga+ Extra")
  st.caption(
      "Cotygodniowe podsumowania kolejek z przymrużeniem oka, przygotowane na"
      " podstawie wyników i statystyk całej rundy."
  )

  wpisy = database.pobierz_wszystkie_podsumowania(tylko_opublikowane=True)

  if not wpisy:
    st.info(
        "Brak opublikowanych prasówek. Pierwsze wydanie pojawi się po"
        " zakończeniu kolejki i zatwierdzeniu przez organizatora."
    )
    return

  mapa_wpisow = {int(w["kolejka"]): w for w in wpisy}
  dostepne_kolejki = sorted(mapa_wpisow.keys(), reverse=True)

  wybrana_kolejka = st.selectbox(
      "Wybierz wydanie:",
      options=dostepne_kolejki,
      format_func=lambda k: (
          f"{k}. kolejka: {mapa_wpisow[k].get('tytul') or 'Podsumowanie'}"
      ),
      key="prasowka_wybor_kolejki",
  )

  wpis = mapa_wpisow[wybrana_kolejka]
  tytul = wpis.get("tytul", "")
  tresc = wpis.get("tresc", "")
  data_str = _formatuj_date(wpis.get("zaktualizowano") or wpis.get("utworzono"))

  karta_html = ai_podsumowanie.formatuj_karte_prasowki_html(
      wybrana_kolejka, tytul, tresc, data_str
  )
  st.markdown(karta_html, unsafe_allow_html=True)

  st.markdown("<br>", unsafe_allow_html=True)
  with st.expander("📋 Skopiuj tekst (np. na grupę Messenger)"):
    gotowy_tekst = ai_podsumowanie.sformatuj_do_messengera(
        wybrana_kolejka, tytul, tresc
    )
    st.code(gotowy_tekst, language=None)
