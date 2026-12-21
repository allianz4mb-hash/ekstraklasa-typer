import json
import ai_podsumowanie
import database
import streamlit as st


def render_admin(wszystkie_mecze):
  st.header("🛠️ Panel Administratora")

  tab_prasowka, tab_skladki = st.tabs(["📰 Generator Prasówki", "💰 Składki"])

  # ==========================================================
  # PODZAKLADKA 1: GENERATOR PRASOWKI AI
  # ==========================================================
  with tab_prasowka:
    flash = st.session_state.pop("prasowka_flash", None)
    if flash:
      poziom, tekst_flash = flash
      if poziom == "success":
        st.success(tekst_flash)
      elif poziom == "warning":
        st.warning(tekst_flash)
      else:
        st.error(tekst_flash)

    api_key = ai_podsumowanie.pobierz_klucz_gemini()
    if not api_key:
      st.error(
          "Brakuje klucza `GEMINI_API_KEY` w Streamlit Secrets. Dodaj go w"
          " **Manage app -> Settings -> Secrets**, aby włączyć generowanie."
      )

    rozegrane_kolejki = ai_podsumowanie.pobierz_rozegrane_kolejki(
        wszystkie_mecze
    )
    if not rozegrane_kolejki:
      st.info(
          "Brak zakończonych kolejek (FT). Generator odblokuje się po"
          " zakończeniu pierwszego meczu."
      )
    else:
      domyslny_indeks = len(rozegrane_kolejki) - 1
      wybrana_kolejka = st.selectbox(
          "Wybierz kolejkę do podsumowania:",
          options=rozegrane_kolejki,
          index=domyslny_indeks,
          format_func=lambda k: f"{k}. kolejka",
          key="admin_prasowka_kolejka",
      )

      istniejacy = database.pobierz_podsumowanie_kolejki(wybrana_kolejka)

      if istniejacy:
        if istniejacy.get("opublikowane"):
          st.success(
              f"Status **{wybrana_kolejka}. kolejki**: ✅ **Opublikowano**"
              " (widoczne dla wszystkich graczy w zakładce Prasówka)."
          )
        else:
          st.info(
              f"Status **{wybrana_kolejka}. kolejki**: 📝 **Szkic**"
              " (niewidoczne dla graczy)."
          )
      else:
        st.caption(
            f"Status **{wybrana_kolejka}. kolejki**: brak zapisanej prasówki."
        )

      if st.session_state.get("prasowka_zaladowana_kol") != wybrana_kolejka:
        st.session_state["prasowka_zaladowana_kol"] = wybrana_kolejka
        st.session_state["prasowka_tytul_input"] = (
            istniejacy.get("tytul", "") if istniejacy else ""
        )
        st.session_state["prasowka_tresc_input"] = (
            istniejacy.get("tresc", "") if istniejacy else ""
        )
        st.session_state["prasowka_notka_input"] = (
            istniejacy.get("notka_admina", "") if istniejacy else ""
        )
        st.session_state["prasowka_niezapisany_szkic"] = False

      gracze = database.pobierz_liste_graczy()
      wszystkie_typy = database.pobierz_wszystkie_typy()
      info_gracze = database.pobierz_informacje_o_graczach()

      raport = ai_podsumowanie.wylicz_raport_kolejki(
          wszystkie_mecze, gracze, wszystkie_typy, info_gracze, wybrana_kolejka
      )

      if not raport["czy_wszystkie_mecze_kolejki_zakonczone"]:
        ile_nierozegranych = len(raport["mecze_przelozone_lub_nierozegrane"])
        st.warning(
            f"Uwaga: w {wybrana_kolejka}. kolejce są jeszcze niezakończone lub"
            f" przełożone mecze ({ile_nierozegranych}). AI otrzyma informację,"
            " żeby ich nie zmyślać i wspomnieć o nich w prasówce."
        )

      if raport["aktualna_kolejka"]["turbokozak"] is None:
        st.warning(
            f"W {wybrana_kolejka}. kolejce nikt nie ma jeszcze wytypowanego"
            " zakończonego meczu."
        )

      wybrany_model = None
      with st.expander("⚙️ Ustawienia modelu i stylu AI", expanded=False):
        st.selectbox(
            "Długość i ostrość humoru:",
            options=[
                "Standardowa (Liga+ Extra, 180-260 słów)",
                "Krótka (szybka na Messengera, 110-160 słów)",
                "Mocniejsza szydera (więcej humoru, 200-280 słów)",
            ],
            key="admin_prasowka_styl",
        )

        if api_key:
          dostepne_modele = ai_podsumowanie.pobierz_dostepne_modele_gemini(
              api_key
          )
          if dostepne_modele:
            wybrany_model = st.selectbox(
                "Model Gemini (pobrane z Twojego klucza):",
                options=dostepne_modele,
                index=0,
                key="admin_prasowka_model",
                help=(
                    "Domyślnie wybierany jest stabilny model Flash z dobrymi"
                    " limitami darmowego planu."
                ),
            )
          else:
            st.caption(
                "Nie udało się pobrać listy modeli automatycznie. Możesz"
                " wpisać nazwę modelu ręcznie lub odświeżyć poniżej."
            )
            wpisany_model = st.text_input(
                "Nazwa modelu z Google AI Studio:",
                value="",
                key="admin_prasowka_model_manual",
            ).strip()
            wybrany_model = wpisany_model or None

          if st.button("🔄 Odśwież listę modeli z API", key="btn_refresh_models"):
            ai_podsumowanie.pobierz_dostepne_modele_gemini.clear()
            st.rerun()
        else:
          st.caption("Dodaj `GEMINI_API_KEY`, aby wybrać model.")

      notka_admina = st.text_area(
          "💬 Twoja notka / smaczek z szatni dla AI (opcjonalnie):",
          key="prasowka_notka_input",
          height=75,
          placeholder=(
              "np. Maciek typował na weselu, a Tomek odgrażał się przed"
              " weekendem, że wejdzie na podium."
          ),
      )

      if st.button(
          "🤖 Generuj szkic AI",
          type="primary",
          width="stretch",
          disabled=(
              not api_key or raport["aktualna_kolejka"]["turbokozak"] is None
          ),
      ):
        wszystkie_p = database.pobierz_wszystkie_podsumowania(
            tylko_opublikowane=True
        )
        poprzednie_p = [
            p for p in wszystkie_p if int(p["kolejka"]) < wybrana_kolejka
        ][:2]

        with st.spinner("Studio Liga+ Extra analizuje wyniki i pisze tekst..."):
          sukces, nowy_tytul, nowa_tresc, blad = (
              ai_podsumowanie.generuj_prasowke_ai(
                  api_key=api_key,
                  raport=raport,
                  poprzednie_prasowki=poprzednie_p,
                  notka_admina=notka_admina,
                  model_name=wybrany_model,
                  styl_opis=st.session_state.get(
                      "admin_prasowka_styl",
                      "Standardowa (Liga+ Extra, 180-260 słów)",
                  ),
              )
          )

        if sukces:
          st.session_state["prasowka_tytul_input"] = nowy_tytul
          st.session_state["prasowka_tresc_input"] = nowa_tresc
          st.session_state["prasowka_niezapisany_szkic"] = True
          st.session_state["prasowka_flash"] = (
              "warning",
              "Wygenerowano nowy szkic w edytorze poniżej! Przeczytaj,"
              " ewentualnie popraw i kliknij **Zapisz jako szkic** lub"
              " **Opublikuj dla graczy**.",
          )
          st.rerun()
        else:
          st.error(blad)

      if st.session_state.get("prasowka_niezapisany_szkic"):
        st.caption(
            "⚠️ Masz niezapisane zmiany w edytorze (poprzednia wersja w bazie"
            " nie została jeszcze nadpisana)."
        )

      st.markdown("---")
      st.subheader("✏️ Edycja przed publikacją")

      ed_tytul = st.text_input(
          "Tytuł wydania:",
          key="prasowka_tytul_input",
          placeholder="np. Maciejk odpala wrotki, a kolejka cudów rozdaje karty!",
      )
      ed_tresc = st.text_area(
          "Treść prasówki:",
          key="prasowka_tresc_input",
          height=260,
          placeholder="Tutaj pojawi się wygenerowany tekst albo wpisz własny...",
      )

      b1, b2 = st.columns(2)
      with b1:
        if st.button("💾 Zapisz jako szkic (ukryte)", width="stretch"):
          if not ed_tresc.strip():
            st.error("Treść nie może być pusta.")
          else:
            ok = database.zapisz_podsumowanie_kolejki(
                wybrana_kolejka,
                ed_tytul,
                ed_tresc,
                notka_admina,
                opublikowane=False,
            )
            if ok:
              st.session_state["prasowka_niezapisany_szkic"] = False
              st.session_state["prasowka_flash"] = (
                  "success",
                  f"Zapisano szkic dla {wybrana_kolejka}. kolejki (niewidoczny"
                  " dla graczy).",
              )
              st.rerun()

      with b2:
        if st.button(
            "🚀 Opublikuj dla graczy", type="primary", width="stretch"
        ):
          if not ed_tresc.strip():
            st.error("Treść nie może być pusta.")
          else:
            ok = database.zapisz_podsumowanie_kolejki(
                wybrana_kolejka,
                ed_tytul,
                ed_tresc,
                notka_admina,
                opublikowane=True,
            )
            if ok:
              st.session_state["prasowka_niezapisany_szkic"] = False
              st.session_state["prasowka_flash"] = (
                  "success",
                  f"Opublikowano prasówkę dla {wybrana_kolejka}. kolejki! Jest"
                  " już widoczna w zakładce Prasówka.",
              )
              st.rerun()

      if istniejacy:
        with st.expander("🗑️ Usuń zapisany wpis tej kolejki"):
          potwierdz = st.checkbox(
              f"Potwierdzam usunięcie prasówki dla {wybrana_kolejka}. kolejki",
              key="potwierdz_usun_prasowke",
          )
          if st.button("Usuń z bazy", disabled=not potwierdz):
            if database.usun_podsumowanie_kolejki(wybrana_kolejka):
              st.session_state["prasowka_zaladowana_kol"] = None
              st.session_state["prasowka_flash"] = (
                  "success",
                  f"Usunięto wpis dla {wybrana_kolejka}. kolejki.",
              )
              st.rerun()

      if ed_tresc.strip():
        st.markdown("---")
        st.subheader("👀 Podgląd karty (jak widzą gracze)")
        st.markdown(
            ai_podsumowanie.formatuj_karte_prasowki_html(
                wybrana_kolejka, ed_tytul, ed_tresc
            ),
            unsafe_allow_html=True,
        )

        st.markdown("<br>", unsafe_allow_html=True)
        st.subheader("📲 Gotowiec do wklejenia na Messengera")
        st.caption("Kliknij ikonę kopiowania w prawym górnym rogu ramki.")
        gotowiec = ai_podsumowanie.sformatuj_do_messengera(
            wybrana_kolejka, ed_tytul, ed_tresc
        )
        st.code(gotowiec, language=None)

      st.markdown("---")
      with st.expander("🔍 Podgląd danych (JSON) wysyłanych do AI"):
        st.caption(
            "Możesz tu sprawdzić, czy wszystkie fakty, awanse, rodzynki i"
            " nieobecności zgadzają się przed wygenerowaniem."
        )
        st.code(json.dumps(raport, ensure_ascii=False, indent=2), language="json")

  # ==========================================================
  # PODZAKLADKA 2: SKLADKI
  # ==========================================================
  with tab_skladki:
    st.subheader("💰 Zarządzanie Wpłatami na Nagrody")
    st.markdown("---")

    statusy_wplat = database.pobierz_status_wplat()
    wszyscy = database.pobierz_liste_graczy()

    if not wszyscy:
      st.info("Brak graczy w bazie danych.")
    else:
      oplaceni_count = sum(1 for g in wszyscy if statusy_wplat.get(g, False))
      total_count = len(wszyscy)
      zebrana_kwota = oplaceni_count * 100
      pelna_pula = total_count * 100

      col_k1, col_k2 = st.columns(2)
      with col_k1:
        st.metric("👥 Status wpłat", f"{oplaceni_count} / {total_count} graczy")
      with col_k2:
        st.metric("💵 Zebrana pula", f"{zebrana_kwota} zł / {pelna_pula} zł")

      st.markdown("---")
      st.subheader("Lista uczestników:")

      nowe_stany = {}
      with st.form("form_wplaty"):
        cols = st.columns(2)
        for i, gracz in enumerate(wszyscy):
          c = cols[i % 2]
          obecny_stan = statusy_wplat.get(gracz, False)
          etykieta = (
              f"✅ **{gracz}** (Opłacono)"
              if obecny_stan
              else f"⏳ **{gracz}** (Oczekuje na wpłatę)"
          )
          nowe_stany[gracz] = c.checkbox(
              etykieta, value=obecny_stan, key=f"wplata_{gracz}"
          )

        st.markdown("<br>", unsafe_allow_html=True)
        btn_zapisz_wplaty = st.form_submit_button(
            "💾 Zapisz zmiany wpłat", type="primary", width="stretch"
        )

        if btn_zapisz_wplaty:
          sukces = database.zapisz_status_wplat(nowe_stany)
          if sukces:
            st.success("✅ Zaktualizowano statusy wpłat w bazie!")
            st.rerun()
          else:
            st.error("❌ Błąd zapisu do bazy.")
