# Instalacja TranyVid 0.4.0 na innym komputerze

## 1. Obsługiwane środowisko

| Element | Zalecenie |
|---|---|
| System | Windows 11 (środowisko testowane) |
| Przeglądarka | Google Chrome, rozszerzenie Manifest V3 |
| Python | Python 3.12 z launcherem `py.exe` |
| Multimedia | FFmpeg i FFprobe dostępne w PATH |
| Przyspieszanie pobierania | aria2c (opcjonalnie) |
| Dysk | Katalog z prawem zapisu i odpowiednią ilością wolnego miejsca |
| Sieć | Dostęp do źródeł, do których użytkownik ma uprawnienia |

Instalacja jest lokalna, bez serwera zewnętrznego i bez konta TranyVid. Nie jest potrzebny Node.js ani Playwright do normalnego używania. Są przydatne wyłącznie do testów programistycznych.

Windows 11 i Chrome są konfiguracją zweryfikowaną. Inne przeglądarki oparte na Chromium (np. Edge), Windows 10, macOS i Linux nie zostały przetestowane jako docelowe środowiska. Skrypty uruchomieniowe, wybór katalogu oraz ukrywanie zasobów roboczych są dostosowane do Windows; nie należy traktować tej instrukcji jako potwierdzenia obsługi innych systemów.

## 2. Pobranie kodu

Z repozytorium [TranyVid](https://github.com/emielregis2/TranyVid) pobierz archiwum kodu lub sklonuj repozytorium, jeżeli masz dostęp. Dla instalacji udokumentowanej w tym pliku wybierz wydanie `v0.4.0`; bieżąca dokumentacja może być nowsza niż sam tag.

Git (w PowerShell):

```powershell
git clone https://github.com/emielregis2/TranyVid.git
Set-Location TranyVid
git checkout v0.4.0
```

Alternatywa: pobierz ZIP z kodem, rozpakuj do stałego katalogu, np. `C:\Tools\TranyVid`. Nie uruchamiaj programu z wnętrza archiwum ZIP ani z katalogu, który zostanie później usunięty. Do instalacji nie kopiuj środowiska .venv z innego komputera.

## 3. Zależności

1. Zainstaluj Python 3.12 (np. przez instalator z [python.org](https://www.python.org/downloads/windows/)). Upewnij się, że launcher py.exe działa.
2. Zainstaluj Chrome.
3. Zainstaluj FFmpeg wraz z FFprobe. Opcjonalnie doinstaluj aria2. Jeżeli w systemie jest dostępny WinGet, skrypt projektu wskazuje następujące polecenia:

```powershell
winget install Gyan.FFmpeg
winget install aria2.aria2
```

Po instalacji otwórz nowe okno PowerShell i sprawdź:

```powershell
py -3.12 --version
ffmpeg -version
ffprobe -version
aria2c --version
```

Ostatnie polecenie jest opcjonalne. Brak aria2c nie uniemożliwia używania programu; pobieranie przejmuje natywny downloader.

4. Z katalogu głównego projektu uruchom:

```powershell
.\install.bat
```

Instalator tworzy .venv z Pythonem 3.12, instaluje przypiętą wersję yt-dlp z requirements.txt i sprawdza dostępność narzędzi. Nie wymaga samodzielnego aktywowania .venv. Informacja o braku FFmpeg/FFprobe oznacza konieczność poprawienia instalacji lub PATH przed pobieraniem.

## 4. Uruchomienie lokalnego silnika

Uruchom `start.bat` dwuklikiem lub w PowerShell:

```powershell
.\start.bat
```

Skrypt uruchamia silnik w tle za pomocą start_background.vbs. Nie trzeba utrzymywać otwartego okna PowerShell. Port lokalny: 127.0.0.1:18745. Program chroni się przed uruchomieniem drugiej instancji, ale nie uruchamia się automatycznie po każdym logowaniu do Windows — po ponownym uruchomieniu komputera uruchom start.bat.

Opcjonalna kontrola: `Test-NetConnection 127.0.0.1 -Port 18745`. Jeżeli port jest niedostępny, sprawdź sekcję diagnostyczną poniżej.

## 5. Instalacja rozszerzenia Chrome

1. Otwórz `chrome://extensions/`.
2. Włącz tryb programisty.
3. Kliknij „Załaduj rozpakowane” i wskaż **podkatalog chrome_extension** projektu.
4. Przypnij rozszerzenie TranyVid do paska narzędzi.
5. Otwórz panel. Przy pierwszym połączeniu potrzebujesz tokenu utworzonego przez lokalny silnik. Skopiuj go z pliku:

```powershell
Get-Content "$env:LOCALAPPDATA\TranyVid\token.txt"
```

Wklej token do pola połączenia i kliknij „Połącz”. Status powinien zmienić się na „Połączony”. Token jest zapamiętywany w profilu Chrome — przy normalnym kolejnym uruchomieniu nie trzeba go wpisywać ponownie. Nie umieszczaj go w GitHubie, raportach, zrzutach ekranu ani wiadomościach. Nie przenoś tokenu na nowy komputer; nowa instalacja tworzy swój własny.

6. Ustaw aktywny katalog docelowy, np. `D:\Video\Test` (gdy masz dysk D:) lub `C:\Users\Public\Videos\Test`. Możesz wpisać własną pełną ścieżkę i nacisnąć Zapisz/Enter lub wybrać katalog w oknie Windows. Brakujące foldery zostaną utworzone, jeśli pozwalają na to prawa zapisu.
7. Powiadomienia wymagają zezwolenia Chrome i włączonych powiadomień systemowych Windows. Jeżeli Chrome poprosi o akceptację uprawnienia rozszerzenia do powiadomień, potwierdź je, jeżeli chcesz korzystać z alertów.

## 6. Pierwszy test

Użyj własnego lub legalnie udostępnionego materiału testowego obsługiwanego przez ekstraktor. Otwórz go w Chrome, kliknij ikonę TranyVid i sprawdź listę. Opcjonalnie odznacz pozycje i użyj „Sprawdź jakość wybranych”. Kliknij „Dodaj do kolejki”. Sprawdź podsumowanie ostatniego zlecenia, licznik, katalog i wynikowy plik MP4. Po ukończeniu sprawdź neutralne powiadomienie. Szczegóły: [obsługa programu](OBSLUGA.md).

## 7. Aktualizacja istniejącej instalacji

Aktualizuj w tym samym katalogu, aby zachować identyfikator załadowanego rozszerzenia i jego ustawienia.

1. W panelu użyj „Wstrzymaj pobieranie” i poczekaj na 0 zadań w toku. Oczekujące i odroczone mogą pozostać w trwałej kolejce; nie trzeba jej opróżniać.
2. Zamknij panel rozszerzenia i zatrzymaj wyłącznie proces silnika TranyVid. Jeżeli pracuje w konsoli, użyj Ctrl+C; w trybie tła użyj Menedżera zadań (szczegóły/wiersz polecenia) i upewnij się, że jest to proces Python uruchamiający plik backend\background_launcher.py z katalogu Twojej instalacji. Nie kończ wszystkich procesów Python. Jeśli stara wersja uruchomiła równocześnie dwa silniki na porcie 18745, po bezpiecznej pauzie trzeba zatrzymać oba zweryfikowane procesy przed uruchomieniem nowej wersji. Od 0.4.0 oba tryby współdzielą blokadę instancji; nie uruchamiaj starszego kodu obok nowego.
3. Gdy silnik jest zatrzymany, możesz wykonać kopię lokalnej bazy queue.sqlite3 z katalogu %LOCALAPPDATA%\TranyVid do bezpiecznej lokalizacji. Nie przesyłaj jej do repozytorium.
4. Uaktualnij pliki kodu. W klonie Git użyj np. `git fetch --tags` i przejdź do wybranej wersji (dla gałęzi main: `git checkout main`, następnie `git pull --ff-only`). W instalacji z ZIP zastąp pliki źródłowe nową wersją, pozostawiając katalog instalacji.
5. Uruchom ponownie install.bat, aby zaktualizować zależności, jeśli zostały zmienione, następnie start.bat.
6. W chrome://extensions/ kliknij „Odśwież” przy TranyVid. **Nie usuwaj i nie instaluj rozszerzenia od nowa**, gdy nie jest to konieczne.
7. Otwórz panel, sprawdź status połączenia, katalog oraz historię. Aktualizacja silnika automatycznie migruje lokalną bazę w sposób niedestrukcyjny.

Zmiana samego kodu rozszerzenia nie wystarcza do aktualizacji uruchomionego procesu Python; silnik trzeba uruchomić ponownie po aktualizacji backendu.

## 8. Dane lokalne i przeniesienie na drugi komputer

| Lokalizacja | Znaczenie |
|---|---|
| %LOCALAPPDATA%\TranyVid\queue.sqlite3 | Kolejka, historia adresów i wynikowych ścieżek, ustawienia, liczniki, zlecenia i statusy powiadomień |
| %LOCALAPPDATA%\TranyVid\token.txt | Poufny token API danej instalacji |
| %LOCALAPPDATA%\TranyVid\background.log | Lokalny log uruchomienia silnika |
| Katalog docelowy | Gotowe MP4 |
| .tranyvid w katalogu docelowym | Ukryte/systemowe pliki robocze, usuwane po stanach końcowych |

Na innym komputerze standardowo powstaje nowa baza i nowy token. Gotowe pliki można przenosić oddzielnie. Historia zawiera ścieżki bezwzględne, dlatego przeniesienie samej bazy bez odpowiednich plików i folderów nie odtworzy całego środowiska. Nie kopiuj aktywnej bazy, tokenu, środowiska .venv ani fragmentów roboczych bez zrozumienia konsekwencji. Kopia historii jest poufna.

## 9. Diagnostyka

| Objaw | Co sprawdzić |
|---|---|
| Offline | Czy start.bat uruchomił silnik; czy port 18745 jest dostępny |
| Nieprawidłowy token | Czy token pochodzi z bieżącej instalacji i czy nie ma dodatkowych spacji |
| Brak FFmpeg/FFprobe | PATH w nowym PowerShell, instalację obu programów |
| Nie tworzy katalogu | Pełna ścieżka, dostępny dysk i prawo zapisu |
| Nie widać nowych funkcji | Restart silnika po aktualizacji backendu oraz odświeżenie rozszerzenia |
| Brak powiadomienia | Chrome musi działać, systemowe ustawienia powiadomień i tryb „Nie przeszkadzać” |
| Błąd pobrania | Szczegół błędu w kolejce; w razie potrzeby ponów albo zapomnij |

Log tła można przeczytać poleceniem `Get-Content "$env:LOCALAPPDATA\TranyVid\background.log" -Tail 30`. Tryb `start_console.bat` jest przeznaczony do diagnostyki **tylko wtedy, gdy silnik tła jest zatrzymany**. Może wyświetlić poufny token. Przed udostępnieniem logów usuń tokeny, prywatne adresy i ścieżki.
