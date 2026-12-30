# TranyVid — Video Manager

**Wersja 0.4.1** · Windows 11 / Chrome / Python 3.12

Uniwersalny, lokalny menedżer materiałów wideo: rozszerzenie Chrome MV3 oraz niezależny silnik Python. Przeznaczony do zapisu materiałów, do których użytkownik ma uprawnienia. Nie obchodzi DRM ani kontroli dostępu.

## Funkcje

- Wykrywanie filmu głównego i powiązanych materiałów na stronie; miniatury, selekcja oraz podgląd rozpoznanej jakości. Wszystkie rozpoznane pozycje (maksymalnie 50) są od razu wyświetlane i zaznaczone; użytkownik może odznaczyć dowolną pozycję. Warianty jakości nie stanowią osobnych filmów.
- Najwyższa rozpoznana rozdzielczość do 1440p; przy równej rozdzielczości preferowany MP4. Pozostałe obsługiwane kontenery są zamieniane na MP4 przy pomocy FFmpeg. FFprobe potwierdza rozdzielczość, kontener i poprawność wyniku.
- Aktywny katalog docelowy dla nowych zadań, historia katalogów i natywne okno wyboru. Jeśli nazwa i rozmiar są takie same, silnik porównuje zawartość: wyłącznie identyczny MP4 jest zastępowany, a inne pliki otrzymują sufiksy _1, _2 itd.
- Ochrona dysku: domyślnie 5 GiB konfigurowalnej rezerwy (1–100 GiB), szacowanie potrzeb na podstawie metadanych i plików roboczych, niezależne limity woluminów oraz automatyczne wznowienie po zwolnieniu miejsca. Panel pokazuje wolną pojemność i zadania blokowane przez dysk. Jedna instancja silnika chroni przed podwójną rezerwacją.
- Równoległe pobieranie (domyślnie 8 segmentów, 3 filmy jednocześnie), z opcjonalnym aria2 i natywnymi fragmentami HLS/DASH.
- Monitorowanie rzeczywistego postępu; po 90 s bez przyrostu danych transfer jest odraczany. Maksymalnie trzy automatyczne ponowienia z przerwami 60/180/300 s, zmniejszaniem liczby segmentów i ograniczaniem obciążenia hosta.
- Podsumowanie ostatniego zlecenia pokazuje wybrane, rzeczywiście dodane i pominięte pozycje wraz z przyczyną. Domyślnie pomija już ukończone dla tego samego zestawu adresów i katalogu tylko wtedy, gdy zapisany wcześniej niepusty MP4 nadal istnieje w katalogu docelowym. Przeniesiony, usunięty lub niedostępny plik jest zlecany ponownie. Opcja „Pobierz ponownie już ukończone” tworzy nowe zadanie z zachowaniem historii; nie dubluje zadań niezakończonych.
- Trwała pauza i wznawianie z panelu. Pauza nie rozpoczyna nowych zadań, lecz pozwala bezpiecznie zakończyć aktywne. Zmiana katalogu od razu przekierowuje nierozpoczęte zadania; rozpoczęte i częściowo pobrane zachowują poprzedni katalog.
- Zbiorcze liczniki, w tym osobny licznik pominiętych, których plik nadal istnieje, łączna prędkość i szacowany czas opróżnienia kolejki, czasy ukończenia i aktywna kolejka bez ukończonych pozycji. Błędy można ponowić od początku lub usunąć („Zapomnij”). „Resetuj licznik” zeruje statystyki zakończonych i pominiętych pobrań, zachowując historię, pliki, błędy i bieżące zadania; ustawienie jest trwałe.
- Neutralne powiadomienie systemowe po zakończeniu każdego zlecenia (liczby bez nazw i adresów), również przy zamkniętym panelu, dopóki Chrome działa. Niezakończone lub odroczone pozycje opóźniają powiadomienie, błędy są oznaczane jako wymagające uwagi. Po ponownym uruchomieniu Chrome oczekujące powiadomienia są dostarczane; widoczność zależy od systemowych ustawień powiadomień.
- Kliknięcie ikony Chrome automatycznie uruchamia lokalny silnik i łączy go z panelem po jednorazowej rejestracji Native Messaging. Silnik działa w tle bez otwartego okna PowerShella; zamknięcie popupu nie przerywa pobrań.

## Instalacja i uruchomienie

**Instrukcja krok po kroku:** [instalacja na innym komputerze, aktualizacja, dane lokalne i diagnostyka](docs/INSTALACJA.md). **Przewodnik:** [obsługa programu, jakość, kolejka, historia i powiadomienia](docs/OBSLUGA.md).

1. Zainstaluj Python 3.12 z launcherem `py.exe`, Chrome oraz FFmpeg i FFprobe dostępne w PATH. Opcjonalnie zainstaluj aria2 (np. `winget install aria2.aria2`).
2. Uruchom `install.bat`, który tworzy lokalne środowisko `.venv` i instaluje zależności.
3. W Chrome otwórz `chrome://extensions/`, włącz tryb programisty, wybierz „Załaduj rozpakowane” i wskaż folder `chrome_extension`.
4. Uruchom **jednorazowo** `register_native.bat`. Rejestrator wykryje ID rozszerzenia w bieżącym profilu lub poprosi o jego podanie z chrome://extensions.
5. Kliknij ikonę TranyVid. Lokalny komponent uruchomi silnik, jeśli nie działa, i przekaże token automatycznie tylko zarejestrowanemu rozszerzeniu. `start.bat` i ręczne połączenie z tokenem pozostają awaryjną alternatywą.
6. Wpisz ręcznie pełną ścieżkę aktywnego katalogu (brakujące katalogi zostaną utworzone przy zapisie), zatwierdź Enterem lub „Zapisz”, wskaż dozwolone materiały i dodaj je do kolejki. Silnik i katalog pozostają niezależne od aktualnie otwartej karty.
7. Po aktualizacji backendu wstrzymaj kolejkę, poczekaj na 0 aktywnych transferów, zatrzymaj poprzedni proces silnika, w razie potrzeby ponownie zarejestruj komponent i kliknij ikonę. Odśwież rozszerzenie w `chrome://extensions/`, nie usuwaj go, aby zachować ustawienia. Pełna procedura w [instrukcji instalacji](docs/INSTALACJA.md).

## Architektura i bezpieczeństwo

- API nasłuchuje wyłącznie na `127.0.0.1:18745`, kontroluje Host, Origin i token.
- Ustawienia, kolejka SQLite, token i dziennik pracy w tle są w `%LOCALAPPDATA%\TranyVid`.
- Niedokończone pliki znajdują się w katalogu `.tranyvid` wewnątrz folderu docelowego, ukrytym i systemowym w Windows. Aktywne i odroczone zadania zachowują fragmenty; po zakończeniu, błędzie końcowym lub anulowaniu katalog roboczy jest sprzątany, a pusty katalog nadrzędny usuwany. Operacja „Zapomnij” usuwa wyłącznie wpis błędu/anulowania i jego robocze fragmenty, nie gotowe pliki.
- Rozszerzenie nie importuje cookies, nie wymaga uprawnień do wszystkich witryn i nie obchodzi DRM.
- Dane użytkownika, pliki wideo, tokeny, kopie zapasowe i prywatne raporty testów nie są częścią repozytorium.

Więcej: [architektura](docs/ARCHITEKTURA.md), [wyniki i instrukcje testów](docs/TESTY.md), [historia zmian](CHANGELOG.md).

## Ograniczenia

Wykrywanie rekomendacji jest heurystyczne, nie rekurencyjne; dynamiczne strony, strumienie wymagające sesji, DRM i ograniczenia po stronie serwera mogą nie być obsługiwane. Skuteczność segmentacji i wznawiania zależy od protokołu, serwera i poprawności zapisanych fragmentów. Szacowany czas kolejki bazuje na próbkach rozmiarów aktywnych transferów, łącznej zmierzonej prędkości i ostatnich obserwacjach; rozmiary oczekujących filmów nie są znane, a czas analizy i konwersji może wydłużyć przewidywany koniec. Nieznana jakość, której nie udało się potwierdzić, nie jest pobierana; brak samej nazwy kodeka nie wyklucza wariantu z rozpoznaną wysokością i kontenerem. Komunikaty rozróżniają brak metadanych, odmowę dostępu, DRM, limit jakości i przejściowe problemy serwera. Źródła bez dostępnego audio mogą dać niemy plik. Silnik uruchamia się ręcznie, nie przy każdym logowaniu do Windows.

## Testy

`test.bat` uruchamia testy jednostkowe. Testy integracyjne i przeglądarkowe są opisane w [docs/TESTY.md](docs/TESTY.md). Wykorzystują neutralne, syntetyczne materiały lokalne; nie potrzebują konta na zewnętrznej stronie.
