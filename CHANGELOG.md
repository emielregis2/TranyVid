# Historia zmian

## 0.4.1 — automatyczne uruchamianie po kliknięciu rozszerzenia
- Natywny komponent Windows, rejestrowany jednorazowo dla aktualnie załadowanego rozszerzenia Chrome. Kiedy lokalny silnik nie działa, uruchamia go jako niezależny ukryty proces; gdy działa, tylko nawiązuje połączenie.
- Automatyczne przekazanie lokalnego tokenu do dozwolonego rozszerzenia, ścisły wykaz identyfikatorów i tylko jedno polecenie „ensure”, bez dowolnych poleceń systemowych. Rejestracja HKCU bez uprawnień administratora; rejestrator wykrywa ścieżkę instalacji i identyfikator Chrome na każdym komputerze.
- Komponent uruchamia proces bez dziedziczenia uchwytów kanału Chrome; zamknięcie okna rozszerzenia nie zatrzymuje silnika. Automatyczny start nie zmienia statusu ręcznej pauzy. Ręczne start.bat pozostaje awaryjną alternatywą.

## 0.4.0 — ochrona wolnego miejsca
- Kontrola pojemności docelowego woluminu przy przydziale zadania, po analizie rozmiaru wybranego źródła, przed konwersją i co około sekundę podczas aktywnego transferu. Rezerwa domyślnie 5 GiB, konfigurowalna 1–100 GiB.
- Wspólna rezerwacja dla zadań na tym samym woluminie, niezależna dla innych woluminów. Budżet konserwatywny uwzględnia jednoczesne istnienie źródła, scalonych strumieni i wyniku MP4. Przy braku metadanych wykorzystywana jest ostrożna wartość szacunkowa oraz kontrola w trakcie.
- Brak miejsca lub niedostępność woluminu powoduje oczekiwanie, nie błąd ani zużycie limitu ponowień. Dane robocze pozostają. Po odzyskaniu miejsca planista automatycznie podejmuje próbę; ręczna pauza pozostaje nadrzędna.
- Panel: wolne miejsce, rezerwa, liczba oczekujących z powodu miejsca i oznaczenie ich na liście; ETA całej kolejki jest niedostępne przy blokadzie pojemności.
- Blokada jednej instancji silnika (niezależnie od trybu konsolowego/ukrytego) oraz wyłączna rezerwacja portu na Windows.

## 0.3.9 — pauza, zmiana katalogu i licznik pominiętych
- Wstrzymaj/Wznów w panelu: trwała flaga w SQLite, niezależna od limitu transferów. Aktywne pobrania dokańczają się bezpiecznie, nowe i odroczone nie startują podczas pauzy. Migracja dawnego operacyjnego limitu 0 zachowuje pauzę i przywraca limit 3.
- Zmiana aktywnego katalogu (także wybór oknem Windows lub z historii) atomowo przekierowuje nierozpoczęte zadania oczekujące. Aktywne, odroczone, wcześniej rozpoczęte oraz posiadające pliki robocze pozostają w poprzednim folderze. Konflikty z istniejącymi zadaniami są jawnie raportowane, bez usuwania zadań. Panel pokazuje wynik przekierowania.
- Nowy licznik „Już pobrane” sumuje pominięte zgłoszenia, których wcześniej zapisany niepusty MP4 jest nadal obecny. Oddzielny od fizycznych pobrań i pozostałych przyczyn pominięcia. Zaczyna się od zera przy aktualizacji, trwa między restartami i zeruje się razem z licznikiem zakończonych.
- Dodano testy regresji pauzy, migracji, przekierowania, konfliktów, zapisu roboczego i licznika.

## Dokumentacja po wydaniu 0.3.8
- Dodano instrukcję instalacji na innym komputerze, aktualizacji, diagnostyki i przewodnik użytkownika; uaktualniono opis architektury oraz punkt wejścia do testów. Bez zmian w logice i wersji pakietu.

## 0.3.8 — neutralne powiadomienie i weryfikacja obecności plików
- Pominięcie wpisu historii tylko wtedy, gdy wcześniej zapisany niepusty MP4 nadal znajduje się w katalogu docelowym; brakujący plik automatycznie tworzy nowe zadanie.
- Trwałe śledzenie poszczególnych zleceń, także pozycji już oczekujących w kolejce. Po zakończeniu wszystkich pozycji neutralne powiadomienie Chrome/Windows z liczbami, bez tytułów, ścieżek czy adresów; błędy i anulowania nie są raportowane jako sukces.
- Rozszerzenie sprawdza zdarzenia w tle, zachowuje oczekujące powiadomienia w SQLite do potwierdzenia ich utworzenia. Panel pokazuje stan ostatniego zlecenia.

## 0.3.7 — rozliczenie zlecenia, pełna lista i jawne ponowne pobranie
- Podsumowanie ostatniego zlecenia pokazuje liczbę wybranych, dodanych i pominiętych pozycji, z podziałem przyczyn. Zachowuje się po zamknięciu panelu, a reset licznika usuwa podsumowanie ostatniego zlecenia.
- Opcjonalne ponowne pobranie ukończonych zadań tworzy nowy wpis, zachowując historię i licznik wcześniejszych sukcesów. Domyślnie nadal pomijane są ukończone, a niezakończone zadania nie są dublowane.
- Atomowa migracja SQLite zachowuje wszystkie wpisy i identyfikatory oraz wymusza unikalność zadań nieukończonych.
- Uproszczony wybór: wszystkie wykryte filmy (do 50) od razu na liście i zaznaczone, bez rozwijania i powtarzanego oświadczenia. Nadal obowiązują uprawnienia do materiałów oraz wykluczenie DRM i odmów dostępu.

## 0.3.6 — reset licznika pobrań
- Przycisk „Resetuj licznik” w podsumowaniu kolejki. Po zatwierdzeniu dotychczasowe ukończone pozycje przestają być uwzględniane w statystyce, ale pozostają w bazie i mechanizmie deduplikacji; pliki nie są usuwane.
- Zadania w toku, oczekujące, odroczone, błędy i anulowane pozostają bez zmian. Kolejne zakończenia są liczone od nowa; reset jest trwały w SQLite.

## 0.3.5 — limit domyślnej listy materiałów
- Film główny i maksymalnie 12 widocznych pozycji powiązanych na domyślnej liście; priorytet elementów renderowanych w dokumencie, także poniżej ekranu.
- Dodatkowe wykryte pozycje są dostępne przez „Pokaż więcej”, początkowo odznaczone. Zwinięcie odznacza dodatkowe pozycje; analiza jakości i dodawanie do kolejki obejmują tylko zaznaczone pozycje widocznej listy.
- Bez zmiany istniejących zadań, ustawień i silnika.

## 0.3.4 — widoczność katalogów roboczych i ręczna ścieżka
- Katalogi .tranyvid i zadania otrzymują atrybuty Hidden i System w Windows; po stanach końcowych sprzątane są robocze pliki oraz pusty katalog nadrzędny, także w cyklicznej kontroli. Aktywne i odroczone fragmenty nie są usuwane.
- Blokada publikacji w Windows używa nazwanego mutexu zamiast pliku w katalogu docelowym.
- Wpisanie pełnej nowej ścieżki i zatwierdzenie automatycznie tworzy brakujące katalogi; panel potwierdza ich utworzenie.

## 0.3.3 — poprawa rozpoznawania jakości i diagnostyki
- Wideo z rozpoznaną wysokością i kontenerem nie jest odrzucane wyłącznie z powodu niewypełnionego pola kodeka; strumienie jawnie audio-only, DRM i rozdzielczości ponad limit pozostają wykluczone.
- Rozróżnienie przyczyn błędów ekstraktora, braku wymiarów, DRM, limitu jakości, odpowiedzi HTTP i przejściowych problemów sieciowych; bez ponawiania odmów dostępu w innym downloaderze.

## 0.3.2 — kolizje plików i orientacyjny czas kolejki
- Tylko istniejący MP4 o tej samej nazwie, rozmiarze i identycznej zawartości jest zastępowany atomowo. Każda różnica oznacza numerowany plik. Blokada między procesami podczas publikacji.
- Podsumowanie kolejki pokazuje sumę aktualnych prędkości, przybliżony czas do końca i przewidywaną godzinę. Rozmiary nieznanych zadań szacowane na podstawie zaobserwowanych transferów; po zatrzymaniu lub przy braku danych ETA nie jest wyliczane.

## 0.3.1 — aktywna kolejka, jakość i tryb tła
- Gotowe zadania pozostają w liczniku i historii bazy, ale znikają z listy roboczej.
- Błędy są wyróżnione i można je ponowić od początku lub usunąć opcją „Zapomnij”.
- Rejestrowanie wybranej, dostępnych i zweryfikowanej rozdzielczości; ścisła kontrola FFprobe przed publikacją MP4.
- Silnik Windows działa jako pojedynczy proces w tle; przełączenie z konsoli po zakończeniu bieżących zadań.
- 23 testy jednostkowe oraz testy integracyjne, aria2 i Chrome: PASS.

## 0.3.0 — monitoring kolejki i transferu
- Zbiorcze liczniki, daty zakończenia, rzeczywiste bajty i prędkość.
- Wykrywanie braku postępu, ograniczone ponowienia, odroczenie zadań i ostrożne ograniczanie obciążenia hosta.
- Migracja lokalnej bazy z zachowaniem historii; brak wymyślonych czasów ukończenia starych zadań.

## 0.2.0
- Opcjonalne miniatury, metadane czasu i jakości ze strony oraz sprawdzanie wariantów jakości przez lokalne API przed pobieraniem.
- Rozszerzony panel w osobnej karcie i zachowanie zaznaczeń przy ponownym skanowaniu.
- Ulepszona heurystyka listy filmów i obsługa lokalnego hosta zgodna z MV3.
- Pełny test w izolowanym Chromium: wykrywanie, selekcja, zbiorcze pobieranie, konwersja, zmiana aktywnego katalogu.

## 0.1.0 MVP
- Rozszerzenie MV3 z listą kandydatów, wyborem katalogu i kolejką.
- Silnik Python, SQLite, yt-dlp, FFmpeg/FFprobe i opcjonalne aria2.
- Testy jednostkowe wyboru jakości i walidacji URL.
## 0.2.1 — trwały katalog i połączenie
- Oddzielny zapis katalogu i wydajności; atomowa zmiana ustawień.
- Normalizacja ścieżek Windows, tworzenie katalogu przy zapisaniu i historia ostatnich lokalizacji.
- Automatyczna synchronizacja ze zmianami dokonanymi przez natywne okno wyboru; widoczna zapisana ścieżka.
- Zlecenia zawierają oczekiwany katalog, by odrzucić nieaktualne ustawienie.
- Automatyczne ponowne połączenie przy użyciu lokalnie zapamiętanego tokenu.
- Regresja folder_smoke i test Chromium: PASS.

## 0.2.2 — kolizje nazw i miniatury
- Czytelna nazwa tytuł.mp4 zamiast sufiksu technicznego; numerowanie _1, _2, … tylko przy kolizji.
- Publikacja pliku bez nadpisywania, również przy wielu transferach równoległych.
- Miniatury domyślnie widoczne, obsługa lazy-load i neutralne miejsce zastępcze, możliwość ukrycia.
- Testy jednostkowe 11/11; collision_smoke oraz browser_smoke PASS.

## 0.2.3 — rozpoznawanie rekomendacji
- Linki opisane jako warianty formatu, rozdzielczości, kodeka i pobrania nie stanowią osobnych filmów.
- Grupowanie linków o tym samym adresie i łączenie tytułu z miniaturą z sąsiedniego elementu karty.
- Obsługa lazy-load, miniatur w tle CSS i podglądów umieszczonych poza linkiem.
- Skan pokazuje liczbę filmów głównych, powiązanych i pominiętych wariantów.
- Test discovery_smoke.py PASS: 1 główny + 12 powiązanych, 14 wariantów pominiętych, 13 miniaturek.
