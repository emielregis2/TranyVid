# Testy TranyVid 0.3.1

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
.\.venv\Scripts\python.exe tests\queue_retry_smoke.py
.\.venv\Scripts\python.exe tests\folder_smoke.py
.\.venv\Scripts\python.exe tests\supervisor_range_smoke.py
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests\browser_smoke.py
```

FFmpeg/FFprobe oraz aria2 muszą być dostępne w PATH dla testów transferu. Test przeglądarkowy 0.3.1 korzysta z osobnego portu, tymczasowej kopii rozszerzenia i profilu, nie ingeruje w zwykłą kolejkę.

## Zakres weryfikacji

Testy nie gwarantują obsługi wszystkich zewnętrznych witryn. Wynik wyboru jakości zależy od wariantów rozpoznanych przez ekstraktor w chwili pobierania. Testy nie obchodziły ochrony dostępu ani DRM.
