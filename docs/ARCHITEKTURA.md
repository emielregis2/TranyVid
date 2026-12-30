# Architektura TranyVid 0.4.1

## 1. Przepływ danych

```text
Chrome (MV3: panel i skan aktywnej karty)
  -> API HTTP 127.0.0.1:18745, token + kontrola Host/Origin
  -> kolejka SQLite (zadania, ustawienia, historia)
  -> harmonogram / nadzorowane procesy pobierania
  -> yt-dlp -> aria2 lub natywny downloader
  -> FFmpeg / FFprobe -> publikacja zweryfikowanego MP4
  -> lokalny stan zakończenia zlecenia
  -> service worker Chrome -> neutralne powiadomienie systemowe
```

Chrome Native Messaging służy wyłącznie do inicjalizacji lokalnego API: native_host/TranyVidHost.cs odbiera pojedynczą ramkę „ensure” i sprawdza istniejący silnik. Jeżeli nie działa, uruchamia pythonw.exe z ustaloną ścieżką background_launcher.py przez CreateProcess bez dziedziczenia uchwytów Chrome. Rejestrator native_host/register.py kompiluje lokalny host z systemowym C# .NET Framework i zapisuje manifest HKCU z dokładnym allowed_origins. Tokenu nie zapisuje w logach ani repozytorium. Dalsze pobieranie wykorzystuje lokalne API i pozostaje niezależne od cyklu życia przeglądarki; blokada instancji chroni przed duplikatami. Zamknięcie panelu ani zmiana strony nie zatrzymują zleconych pobrań.

## 2. Rozszerzenie

| Plik | Odpowiedzialność |
|---|---|
| chrome_extension/discover.js | Heurystyczne odkrywanie filmów na aktywnej karcie; agregacja odnośników, miniatury, filtr wariantów jakości, limit 50 |
| chrome_extension/popup.js i popup.html | Wybór kandydatów, zapis katalogu i ustawień, kontrola kolejki, analiza jakości, rozliczenie ostatniego zlecenia |
| chrome_extension/queue_metrics.js | Prędkość łączna i ostrożny szacunek czasu pozostałego |
| chrome_extension/background.js | Alarm, pobieranie neutralnych zdarzeń zakończenia i potwierdzanie utworzenia alertu |
| chrome_extension/manifest.json | Uprawnienia activeTab, scripting, storage, alarms, notifications, nativeMessaging; host permission tylko do 127.0.0.1 |

Rozszerzenie nie wymaga ogólnego dostępu do wszystkich witryn ani importu cookies. Skan odbywa się w kontekście wybranej karty. Nie obchodzi DRM i mechanizmów kontroli dostępu. Token jest lokalnie zapamiętywany w pamięci rozszerzenia i nie trafia do Git.

## 3. Backend i formaty

| Plik | Odpowiedzialność |
|---|---|
| backend/server.py | Autoryzowane API, baza, ustawienia, harmonogram, rejestr zdarzeń zleceń |
| backend/background_launcher.py | Ukryty tryb pracy Windows, pojedyncza instancja, log |
| backend/folder_picker.py | Natywny wybór folderu |
| backend/quality.py | Deterministyczne reguły kwalifikacji i wyboru wariantu |
| backend/engine.py | Ekstrakcja metadanych, pobranie materiału, weryfikacja, konwersja i atomowa publikacja |
| backend/supervisor.py | Monitorowanie rzeczywistych bajtów, czasu, procesów potomnych i aktywności |
| backend/transfer_worker.py | Izolowany proces pobierania |
| backend/transfer_policy.py | Odraczanie, ponowienia i dostosowanie limitów hosta |
| backend/workdirs.py | Walidacja, ukrycie i sprzątanie zarządzanych katalogów roboczych |

Reguła wyboru to wysokość obrazu do 1440p (malejąco), następnie preferencja źródłowego MP4 przy równej wysokości oraz przepływność i właściwości audio. Format o znanej rozdzielczości i kontenerze nie jest odrzucany wyłącznie przez brak nazwy kodeka; jawne audio-only i DRM są wykluczone. Bezpośrednie źródła z brakiem deklaracji wysokości mogą być sprawdzane przez FFprobe. Jakość nie jest sztucznie zwiększana.

Przy oddzielnych strumieniach dołączany jest dostępny dźwięk. Po pobraniu weryfikowana jest zgodność rzeczywistej rozdzielczości z wybraną. FFmpeg próbuje zmienić kontener bez ponownego kodowania, a gdy to niemożliwe, koduje do MP4. FFprobe potwierdza wynik. Plik końcowy otrzymuje czytelną nazwę i jest publikowany w bezpiecznej operacji z kontrolą zawartości — kolizja różnej zawartości prowadzi do numerowania, nigdy do cichego zastąpienia odmiennego pliku.

## 4. Stan, deduplikacja i prywatność

SQLite w %LOCALAPPDATA%\TranyVid\queue.sqlite3:
- jobs — zadania (adresy, tytuł, katalog, stan, pomiary, wynik i dane jakości); historia ukończeń;
- settings — katalog, ustawienia segmentów i równoległości, ostatnie katalogi i podsumowanie ostatniego zlecenia;
- host_limits — czasowe limity obciążenia hostów;
- completion_batches — skład zleceń, stan końcowy, potwierdzenie alertu.

Segmentacja jest przypisywana w chwili zlecenia. Zmiana aktywnego katalogu i przekierowanie nierozpoczętych zadań są zapisywane w jednej transakcji pod blokadą planisty. Zadania rozpoczęte, odroczone, z danymi roboczymi lub w konflikcie unikalności zachowują stary katalog. Trwała flaga pauzy jest sprawdzana przy każdym przydziale; pozostawia aktywne transfery do bezpiecznego dokończenia. Moduł disk_space.py identyfikuje woluminy przez urządzenie systemu plików i stosuje rezerwacje pod blokadą. Przed zapisem danych proces roboczy żąda rezerwacji od nadrzędnego nadzorcy przez istniejący kanał zdarzeń i odpowiedź na stdin, a nadzorca cyklicznie sprawdza wolne miejsce. Flagi disk_wait i disk_required w SQLite zachowują przyczynę i wymagany szacunek po restarcie; oczekiwanie na miejsce nie jest błędem sieciowym. Blokada engine.lock obejmuje oba sposoby uruchomienia, a port jest rezerwowany wyłącznie. Licznik pominięć istniejących plików jest aktualizowany w transakcji zapisu zlecenia i resetowany razem z licznikiem sukcesów. Unikalny indeks zadań nieukończonych zapobiega zleceniu dwóch aktywnych prób dla tego samego zestawu adresów i katalogu. Zakończone wpisy pozostają w historii. Weryfikacja duplikatu przegląda odpowiadające rekordy i sprawdza, czy plik wynikowy nadal istnieje jako niepusty MP4 w katalogu docelowym. Jeżeli nie można potwierdzić jego obecności, tworzy nowe zadanie. Reset statystyki ustawia znacznik wyłączenia zakończonych rekordów z licznika, bez ich usuwania.

Katalog roboczy .tranyvid jest zarządzany w obrębie folderu docelowego i ma atrybuty Hidden/System w Windows. Zadania aktywne/odroczone zachowują fragmenty. Po stanie końcowym aplikacja sprząta swój katalog zadania i pusty folder nadrzędny. Publikacja synchronizowana jest pomiędzy procesami.

## 5. Zdarzenia ukończenia

Każde zlecenie powiązane jest z zadaniami nowymi i współdzielonymi (wcześniej oczekującymi). Liczba już istniejących plików jest doliczana na podstawie weryfikacji przy zleceniu. Zlecenie zakończone wyłącznie sukcesami lub istniejącymi plikami generuje informację o sukcesie; błędy/anulowania/brak ważnego adresu generują ostrzeżenie. Odłożone zadania nie są traktowane jako ukończone.

Service worker sprawdza zdarzenia przez lokalne API, tworzy alert ze stabilnym identyfikatorem i potwierdza jego utworzenie. Niezatwierdzone zdarzenia pozostają w bazie. Alert zawiera tylko zagregowane liczby, bez nazw materiałów, adresów i katalogów. Przeglądarka oraz system operacyjny decydują o fizycznym wyświetleniu. Alert nie zapewnia dostarczenia do użytkownika, jeśli powiadomienia są wyciszone.

## 6. Bezpieczeństwo i utrzymanie

Serwis nasłuchuje na adresie 127.0.0.1, sprawdza Host, Origin i token. Rozszerzenie skanuje wybraną kartę w kontrolowany sposób, nie wykonuje skryptów pobranych z Internetu. Token, historia, pliki, logi i kopie zapasowe pozostają poza repozytorium. Token traktuj jak poufne hasło. Nie udostępniaj portu poza komputerem.

Ustawienia i schemat bazy migrowane są lokalnie. Instalację, aktualizację i diagnostykę opisuje [INSTALACJA.md](INSTALACJA.md), zasady użytkowe [OBSLUGA.md](OBSLUGA.md), a regresje [TESTY.md](TESTY.md).
