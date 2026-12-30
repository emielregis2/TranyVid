# Przewodnik użytkownika TranyVid 0.4.1

## 1. Wybór materiałów

Po jednorazowej rejestracji register_native.bat wystarczy kliknąć ikonę TranyVid w Chrome. Jeżeli silnik jest zatrzymany, pojawi się informacja „Uruchamianie…”, a po kilku sekundach połączenie zostanie nawiązane automatycznie z lokalnym tokenem. Nie musisz uruchamiać start.bat ani wpisywać tokenu. Jeśli silnik już działa, panel tylko się z nim łączy. Wcześniejsza ręczna pauza pozostaje zachowana; użyj „Wznów pobieranie”, jeśli chcesz reaktywować kolejkę.

Otwórz stronę z materiałami, do których pobrania masz uprawnienia, i kliknij ikonę TranyVid. Rozszerzenie analizuje aktualną kartę, a nie wszystkie otwarte strony. Wykrywa film główny i powiązane filmy na podstawie elementów dokumentu; również elementy poza widocznym obszarem. Wszystkie wykryte pozycje (do 50) są od razu dostępne i zaznaczone. Warianty formatu, rozdzielczości i kodeka są pomijane jako odrębne filmy.

- Odznacz dowolny materiał lub użyj „Zaznacz wszystkie” / „Odznacz”.
- Miniatury pomagają zidentyfikować pozycje; możesz je wyłączyć.
- „Sprawdź jakość wybranych” pokazuje najwyższą rozpoznaną jakość i format.
- „Skanuj” odświeża listę z zachowaniem wyboru rozpoznanych adresów.
- Możesz ręcznie dodać adres HTTP(S) pojedynczego materiału.
- „Panel” otwiera większy widok w osobnej karcie.
- Kliknięcie „Dodaj do kolejki” zleca wyłącznie zaznaczone pozycje. Zmiana strony nie przerywa zadań.

## 2. Rozdzielczość i format

Rozdzielczość jest ważniejsza od formatu źródłowego. Wybierana jest najwyższa rozpoznana rozdzielczość nieprzekraczająca 1440p. Przy remisie preferowany jest MP4, a następnie przepływność i właściwości audio. Wynik zapisywany jest jako MP4.

| Dostępne źródła | Wybrany wariant | Wynik |
|---|---|---|
| MP4 1080p i TS 1440p | TS 1440p | MP4 1440p |
| MP4 1440p i TS 1440p | MP4 1440p | MP4 1440p |
| MP4 2160p i TS 720p | TS 720p | MP4 720p |
| TS 480p | TS 480p | MP4 480p |

Nie ma sztucznego zwiększania rozdzielczości. FFmpeg próbuje najpierw zmienić kontener bez ponownego kodowania; jeśli to niemożliwe, koduje obraz i dźwięk do zgodnego MP4 z zachowaniem rozdzielczości. FFprobe sprawdza rzeczywistą wysokość obrazu, kontener i czas trwania. Plik o niezgodnej lub niepotwierdzonej jakości nie jest publikowany. DRM i odmowy dostępu nie są obchodzone.

## 3. Katalog docelowy i nazwy

Pole „Aktywny katalog” przyjmuje pełną ścieżkę. Wpisz ją i zatwierdź Enterem lub przyciskiem „Zapisz”. Brakujący folder zostanie utworzony, o ile istnieje dysk i masz prawa zapisu. Alternatywnie użyj „Wybierz…” lub historii ostatnich katalogów.

Zmiana aktywnego katalogu natychmiast przekierowuje wszystkie oczekujące, jeszcze nierozpoczęte zadania. Aktywne, odroczone, wcześniej rozpoczęte i mające pliki robocze dokończą się w swoim dotychczasowym katalogu. Program pokazuje liczbę przekierowanych i zachowanych zadań. Jeśli w nowym katalogu istnieje już nieukończone zadanie z tym samym zestawem linków, konflikt jest raportowany, a wcześniejsze zadanie pozostaje w starym katalogu — nic nie jest usuwane. Nowo dodawane linki korzystają z aktualnego folderu. Przed dodaniem do kolejki program sprawdza aktualny zapis ustawień.

Gotowe pliki dostają czytelne nazwy. Jeśli plik MP4 o tej samej nazwie, rozmiarze i identycznej zawartości już istnieje, silnik może go atomowo zastąpić. Jeśli zawartość jest inna, powstaje nowa nazwa z sufiksem _1, _2 itd. Publikacja jest synchronizowana przy pobieraniu równoległym.

## 4. Historia i pomijanie

Program zapamiętuje uporządkowany zestaw adresów źródłowych, katalog, stan zadania oraz wynikową ścieżkę. Przy domyślnych ustawieniach:

| Sytuacja | Działanie |
|---|---|
| Zgodny wpis ukończenia i wcześniej zapisany niepusty MP4 jest nadal w katalogu | Pomiń |
| Wcześniej zapisany plik został usunięty, przeniesiony, przemianowany lub jest pusty/niedostępny | Dodaj nowe zadanie |
| Brak zgodnego wpisu historii | Dodaj nowe zadanie |
| Zgodne zadanie jeszcze trwa lub oczekuje | Nie twórz drugiego; uwzględnij jego wynik w zleceniu |
| Zgodne zadanie ma błąd lub zostało anulowane | Nie dubluj; rozwiąż je w kolejce |
| Włączono „Pobierz ponownie już ukończone” | Dodaj nowe zadanie nawet wtedy, gdy wcześniejszy plik istnieje |

Sprawdzenie obecności dotyczy ścieżki zapisanej w historii, nie przeszukuje całego dysku i nie rozpoznaje dowolnych ręcznie przemianowanych kopii po odcisku zawartości. Sprawdza obecność niepustego MP4 w katalogu; nie wykonuje ponownego pełnego testu integralności każdego istniejącego pliku. Zasada dotyczy tego samego zestawu adresów i katalogu, a nie porównywania tytułów z różnych witryn.

Historia jest lokalna, w SQLite. Reset licznika nie usuwa jej ani gotowych plików. Jest poufna i nie trafia do GitHub.

## 5. Rozliczenie zlecenia i kolejka

„Materiały na stronie” to lista kandydatów do zlecenia, a nie kolejka. Po dodaniu do kolejki „Ostatnie zlecenie” pokazuje liczbę wybranych, dodanych i pominiętych pozycji wraz z przyczyną. Przykład: wybrano 25, dodano 8, pominięto 17 istniejących. Program nie wyświetla 25 oczekujących zadań, jeśli faktycznie trzeba pobrać 8.

| Licznik | Znaczenie |
|---|---|
| W toku | Analiza, pobieranie lub konwersja |
| Oczekują | Zadania czekające na wolne miejsce w kolejce |
| Odroczone | Zadania oczekujące na automatyczne ponowienie |
| Błędy | Zadania końcowo nieudane |
| Anulowane | Zadania zatrzymane przez użytkownika |
| Już pobrane | Liczba pominiętych zgłoszeń, dla których wcześniejszy plik nadal istnieje, od aktualizacji lub ostatniego resetu; nie jest częścią fizycznych pobrań |
| Gotowe | Ukończone zadania liczone od ostatniego resetu względem aktualnej sumy |

Panel pokazuje łączną mierzoną prędkość, szacunek czasu pozostałego do końca i ostatnie zakończenie. Szacunek nie jest gwarancją — zależy od rozmiarów plików, stanu serwera, analizy, opóźnień i konwersji. Ukończone pozycje znikają z listy roboczej, ale zachowują się w historii.

„Wstrzymaj pobieranie” blokuje uruchamianie kolejnych zadań i pozwala aktywnym transferom się zakończyć. W trakcie pauzy można dodawać zadania lub zmienić katalog. Pauza zachowuje się po zamknięciu panelu i restarcie silnika, a „Wznów pobieranie” uruchamia planistę z dotychczasową wydajnością. Nie jest to anulowanie zadań.

„Resetuj licznik” po potwierdzeniu wyłącza wcześniejsze sukcesy ze statystyki i zeruje licznik „Już pobrane”. Nie usuwa historii, gotowych plików, błędów ani innych zadań.

Błędy są wyróżnione. Użyj „Ponów od początku”, aby odtworzyć próbę, lub „Zapomnij”, aby usunąć wpis błędu/anulowania i jego pliki robocze. „Anuluj” zatrzymuje dane aktywne/oczekujące zadanie. Ukończony plik nie jest usuwany przez te operacje.

## 6. Wydajność, wznawianie i katalogi robocze

### Ochrona przed zapełnieniem dysku

W panelu aktywnego katalogu wyświetlane są wolna pojemność rzeczywistego woluminu i poziom rezerwy. W „Wydajność” można zmienić minimalną rezerwę (1–100 GiB, domyślnie 5 GiB) i zapisać ustawienia. Silnik sprawdza dysk każdego zadania, także gdy starsze transfery używają innego katalogu. Przed pobraniem szacuje potrzebny dodatkowy rozmiar, uwzględniając równoległe zadania, pliki robocze, scalanie i konwersję do MP4.

Zadania, dla których nie można zarezerwować przestrzeni, pozostają w kolejce z oznaczeniem „Brak miejsca”; nie są błędami i nie zużywają limitu ponowień. W razie spadku wolnej pojemności w trakcie pracy nadzorca kończy dedykowany proces transferu i zachowuje dane robocze. Po zwolnieniu miejsca próby są podejmowane automatycznie, chyba że włączono ręczną pauzę. Przy blokadzie na jednym woluminie inne woluminy mogą nadal działać.

Zastrzeżenie: metadane mogą być niedokładne lub nieznane, a inne programy mogą wypełniać dysk. Rezerwacja jest celowo konserwatywna (może opóźniać pobranie), kontrola okresowa nie daje absolutnej gwarancji; nie każdy protokół gwarantuje wznowienie dokładnie od ostatniego bajtu. Silnik nigdy nie usuwa gotowych plików w celu zwolnienia miejsca.


Domyślnie: 3 równoległe filmy, 8 segmentów na plik. W panelu Wydajność możesz zmienić liczbę segmentów (1, 4, 8, 16) i równoległych filmów (1–5). Równoległość i segmentacja zależą od protokołu, serwera i dostępności aria2; nie każdy transfer da się podzielić.

Nadzorca rozpoznaje brak przyrostu bajtów. Przy zablokowanym transferze odracza zadanie po 90 sekundach, stosuje ograniczone ponowienia z przerwami 60/180/300 sekund oraz ogranicza obciążenie hosta. Nie obchodzi ograniczeń dostępu ani DRM. Wyczerpanie ponowień kończy się błędem.

Pliki robocze trafiają do ukrytego/systemowego folderu .tranyvid w katalogu docelowym. Nie usuwaj ich ręcznie przy aktywnych lub odroczonych zadaniach. Po stanie końcowym aplikacja sprząta pliki robocze i pusty folder, zachowując gotowe materiały.

## 7. Powiadomienia po zakończeniu

Każde zlecenie ma własny trwały stan niezależnie od innych pobrań. Zlicza pozycje zakończone w ramach zlecenia, wcześniej istniejące oraz pozycje już obecne w kolejce. Po zakończeniu wszystkich dostajesz neutralny alert systemowy, np.:

> TranyVid — Pobieranie zakończone
>
> Gotowe: 25 / 25 · wcześniej ukończone: 17

W przypadku błędów lub anulowania komunikat wskazuje, że zlecenie wymaga uwagi. Alert nie zawiera tytułów materiałów, adresów ani folderów. Chrome sprawdza zdarzenia w tle (standardowo co około 30 s; harmonogram może się opóźnić). Jeżeli panel jest zamknięty lub korzystasz z innego programu, silnik pracuje dalej, a alert może pojawić się na pulpicie. Gdy Chrome jest całkowicie zamknięty, alerty oczekują na kolejne uruchomienie Chrome. Wyświetlenie zależy od uprawnień przeglądarki oraz ustawień Windows (np. „Nie przeszkadzać”). W panelu można zawsze sprawdzić stan zlecenia.

## 8. Zgłaszanie problemów

Pomocna informacja do zgłoszenia: wersja TranyVid, system i przeglądarka, tekst błędu, liczba wybranych/dodanych/pominiętych, oczekiwana i faktyczna rozdzielczość, czy folder został zmieniony, orientacyjny moment zdarzenia i czy ponowienie się udało. Nie udostępniaj tokenów, prywatnych adresów ani danych historii w publicznych zgłoszeniach. Jeżeli problem dotyczy konkretnego źródła, przekazuj jego adres prywatnie wyłącznie wtedy, gdy masz uprawnienia do jego udostępnienia.
