# Kalkulator chłodniczy · przykład i powrót do formularza

Zakres obejmuje kartę „Chłodnicze” i edycję B w tej karcie. Historia obliczeń
pozostaje poza zakresem. Zapis działa lokalnie i nie zmienia ścieżek Google Play.

1. W `tests/test_mobile_freezing_tab.py` odtworzyć start, próbę zastąpienia
   wpisów oraz sytuację, gdy agrest przestaje być darmowy. W `freezing_view.py`
   pokazać przycisk na pustym formularzu. W `freezing_workflow.py` sprawdzić
   katalog i wywołać zwykłe obliczenie dla 100 kg agrestu, 15 do −18 °C, 8 h.
2. Przetestować `FreezingDraftStore` w `tests/test_mobile_freezing_draft.py`.
   Zapisywać surowe pola, produkt i jednostkę w prywatnym pliku JSON, wymieniać
   go atomowo i obsłużyć błędną zawartość. Wynik i uprawnienia pozostają w pamięci.
3. W `offline_jobs_controller.py` zweryfikować tożsamość i aktualność zlecenia
   przed wznowieniem B. Pokryć zmianę i usunięcie zlecenia w `test_mobile_variant_restore.py`.
4. W `freezing_autosave.py` scalić serię zmian w jeden zapis. W `app.py` odczytać
   szkic raz po utworzeniu kontrolek i zapisać go przy pauzie i zatrzymaniu.
   Przetestować przywracanie niedokończonych pól, anulowanie B i czyszczenie.
5. Uruchomić pełne pytest, Ruff, mypy oraz Kivy w osobnych procesach, w tym
   z powiększonym tekstem. Zweryfikować brak wyniku i brak automatycznego
   dostępu płatnego po restarcie oraz brak zmian zapisanych wariantów A i B.
