# Testy TranyVid — stan 0.4.1 i historia regresji

**Wersja 0.4.1:** 54/54 testy jednostkowe, 5/5 testy JavaScript PASS; testy rejestracji na dokładny identyfikator, odrzucenia nieprawidłowego identyfikatora i nieznanego polecenia, automatycznego połączenia i współbieżnych kliknięć. Na PX13 potwierdzono poprawną rejestrację w obu widokach HKCU, protokół Native Messaging i zimny start lokalnego silnika przez binarną ramkę (ok. 3,42 s); 599 zadań pozostawało w kolejce z zachowaną pauzą. Nie przetestowano jeszcze kliknięcia w rzeczywistym Chrome ani instalacji na innym komputerze.

**Wersja 0.4.0:** 52/52 testy jednostkowe, 4/4 testy JavaScript, folder_smoke i integration_smoke PASS; supervisor_range_smoke PASS (9 różnych pozycji Range, 8 równoległych żądań). Testy symulowanych woluminów, rezerwacji, braku miejsca, zachowania fragmentów, automatycznego odblokowania, komunikacji nadrzędny/roboczy i blokady procesu; lokalny disk_guard_smoke sprawdza MP4 i TS z wymuszoną odmową i odzyskaniem pojemności. Nie wypełnia rzeczywistego dysku.

**Wersja 0.3.9:** 44/44 testy jednostkowe, folder_smoke i cztery testy JavaScript PASS (także nowy test pauzy, licznika i ETA). Nie przeprowadzano ponownego pełnego testu rzeczywistego pobierania w 0.3.9; zmiana dotyczy planisty, statystyk i katalogu.

**Poprzednia zweryfikowana wersja:** 0.3.8. Wynik: 41/41 testów jednostkowych, testy JavaScript widoku kolejki, ETA i powiadomień, discovery_smoke oraz pełny browser_smoke PASS. Test 1080p MP4 kontra 1440p TS wykonany w 0.3.7 potwierdził zapis MP4 1440p; mechanizm wyboru jakości nie był zmieniany w 0.3.8.

Poniższe wyniki wcześniejszych wersji zachowano historycznie; nie opisują one każdorazowo najnowszego zachowania programu.

Środowisko testowe: Windows, Python 3.12, FFmpeg/FFprobe, aria2, Playwright/Chromium. Testy automatyczne wykorzystują neutralne lokalne materiały syntetyczne, odizolowane foldery i bazy SQLite.

| Test | Wynik w 0.3.1 |
|---|---|
| Testy jednostkowe: jakość, nazewnictwo, nadzór transferu, restart, zapominanie i tryb tła | 23/23 PASS |
| Widok kolejki (JS): ukończone ukryte, błędy widoczne | PASS |
| queue_retry_smoke.py: odroczenie, kolejność i ponowienia, czasy | PASS |
| folder_smoke.py: trwałość i synchronizacja katalogu | PASS |
| supervisor_range_smoke.py: rzeczywisty aria2, odczyt bajtów i prędkości, 8 połączeń równoległych | PASS |
| browser_smoke.py: pełny przepływ w izolowanym Chrome, wybór rozdzielczości, TS → MP4, katalog, błędy i usuwanie | PASS |

## Uruchamianie

Z katalogu głównego projektu:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node tests\test_queue_view.js
node tests\test_queue_metrics.js
node tests\test_notifications.js
.\.venv\Scripts\python.exe tests\queue_retry_smoke.py
.\.venv\Scripts\python.exe tests\folder_smoke.py
.\.venv\Scripts\python.exe tests\supervisor_range_smoke.py
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests\discovery_smoke.py
.\.venv\Scripts\python.exe tests\browser_smoke.py
```

FFmpeg/FFprobe oraz aria2 muszą być dostępne w PATH dla testów transferu. Test przeglądarkowy korzysta z osobnego portu, tymczasowej kopii rozszerzenia i profilu, nie ingeruje w zwykłą kolejkę.

## Zakres weryfikacji

Testy nie gwarantują obsługi wszystkich zewnętrznych witryn. Wynik wyboru jakości zależy od wariantów rozpoznanych przez ekstraktor w chwili pobierania. Testy nie obchodziły ochrony dostępu ani DRM.

## Regresja 0.3.2
- `test_naming.py`: identyczne pliki zastępowane, równe rozmiary z różną zawartością numerowane, identyczny numerowany wariant wykorzystywany, równoległe procesy nie tracą odmiennych plików.
- `collision_smoke.py`: realne neutralne MP4 z lokalnego serwera; identyczne wersje zastępowane, różne rozdzielczości numerowane.
- `node tests/test_queue_metrics.js`: suma prędkości, szacowanie czasu kolejki, odrzucanie nieaktualnych pomiarów, brak rozmiaru, finalizacja.

Wynik: 27/27 testów jednostkowych PASS; testy JS widoku i ETA, collision_smoke, supervisor_range_smoke oraz browser_smoke PASS. Dodatkowy test neutralnych plików w tymczasowym katalogu na dysku docelowym: PASS.

## Regresja 0.3.3
- `test_extraction_diagnostics.py`: warianty o znanej rozdzielczości i brakującym kodeku; limit 1440p i wykluczenie DRM/audio-only; osobne komunikaty HTTP 403, 404, problemu wymiarów i 503. Testy wykorzystują neutralne symulowane metadane.

Wynik: 34/34 testy jednostkowe PASS; queue_retry_smoke, collision_smoke, supervisor_range_smoke oraz browser_smoke PASS.

## Regresja 0.3.4
- `test_workdirs.py`: atrybuty Hidden/System, usuwanie katalogu zakończonego zadania i pustego nadrzędnego, zachowanie zadań odroczonych/aktywnych, kontrola ścieżki i sprzątanie starego pliku blokady.
- `folder_smoke.py`: automatyczne utworzenie wielopoziomowej ścieżki wpisanej ręcznie, potwierdzenie nowego katalogu, historia i zachowanie ścieżek wcześniejszych zleceń.

Wynik: 38/38 testów jednostkowych PASS; testy JS widoku i ETA, folder_smoke, queue_retry_smoke, collision_smoke, supervisor_range_smoke oraz browser_smoke PASS. Test atrybutów i usunięcia katalogów w wydzielonej, tymczasowej lokalizacji na docelowym dysku również PASS.


## Regresja 0.3.5
- `discovery_smoke.py`: 25 unikalnych materiałów, w tym 12 ukrytych w DOM przed widocznymi lub 12 nadmiarowych widocznych; domyślnie zaznaczone 13, pozostałe odznaczone i dostępne po rozwinięciu. Sprawdza miniatury, 14 pominiętych wariantów jakości, wybór dodatkowych pozycji, zwijanie, ponowny skan i liczbę wybranych zadań.

Wynik: 38/38 testów jednostkowych PASS; testy JS widoku kolejki i ETA, discovery_smoke oraz pełny browser_smoke PASS na neutralnych materiałach lokalnych.


## Regresja 0.3.6
- `test_queue_counter.py`: migracja starej bazy, zachowanie rekordów i plików, utrzymanie deduplikacji, błędów i wszystkich stanów nieukończonych; ponowny reset, restart i liczenie kolejnych sukcesów.
- `browser_smoke.py`: anulowanie potwierdzenia, reset z zachowaniem błędu i plików, trwałość po ponownym otwarciu panelu, dalsze ponowienie i zapominanie błędu.

Wynik: 39/39 testów jednostkowych PASS; testy JS widoku kolejki i ETA, discovery_smoke oraz pełny browser_smoke PASS na neutralnych materiałach lokalnych.


## Regresja 0.3.7
- `test_enqueue_batch.py`: 13 wybranych, 7 ukończonych w historii, 6 faktycznie dodanych; jawne ponowne pobranie z zachowaniem historii, przyczyny pominięcia i brak duplikacji otwartych zadań.
- `test_queue_counter.py`: migracja starszego schematu i zachowanie wszystkich danych; reset, trwałość i deduplikacja.
- `browser_smoke.py`: widoczne podsumowanie ostatniego zlecenia, trwałość przy przeładowaniu, pominięcie ukończonego zadania, jawne ponowne pobranie, zachowanie historii i istniejącego identycznego MP4.

Wynik: 40/40 testów jednostkowych PASS; testy JS widoku kolejki i ETA, discovery_smoke oraz pełny browser_smoke PASS na neutralnych materiałach lokalnych.
- Uproszczony wybór: `discovery_smoke.py` sprawdza widoczność i zaznaczenie wszystkich 25 wykrytych materiałów, pomijanie 14 wariantów jakości i zachowanie odznaczeń przy ponownym skanie. Test Chrome wykonuje pobrania bez powtarzanego oświadczenia.


## Regresja 0.3.8
- `test_completion.py`: zlecenie 25 pozycji (17 plików istniejących, 8 nowych), brak zdarzenia podczas odroczenia, zdarzenie 25/25, trwałość po restarcie i potwierdzeniu, wykrycie przeniesionego i pustego pliku, współdzielone zadania, błędy/anulowanie i natychmiastowe zakończenie zlecenia składającego się tylko z istniejących plików.
- `test_notifications.js`: neutralne komunikaty, obsługa błędów, stabilne identyfikatory, uprawnienie do powiadomień i potwierdzenie odebrania.
- `browser_smoke.py`: stan zakończenia zlecenia w panelu, alarm service workera i potwierdzenie pięciu testowych powiadomień przez API Chrome w profilu izolowanym. Widoczność toasta Windows zależy od ustawień systemowych.

Wynik: 41/41 testów jednostkowych PASS; testy JS widoku kolejki, ETA i powiadomień, discovery_smoke oraz pełny browser_smoke PASS na neutralnych materiałach lokalnych.
