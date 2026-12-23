# Architektura i ustalenia — 0.1

Rozszerzenie Chrome MV3 (activeTab, scripting, storage) → lokalne API HTTP uwierzytelniane tokenem → kolejka SQLite → silnik yt-dlp → aria2 / natywny downloader → FFmpeg/FFprobe → aktywny katalog.

Wybrana wersja MVP wykorzystuje lokalne API zamiast Native Messaging, aby kolejka była niezależna od cyklu życia okna Chrome i aby nie wymagać rejestracji hosta w rejestrze Windows. Serwis nasłuchuje tylko na 127.0.0.1, sprawdza Host, Origin i token. Żadna strona internetowa nie może sama zlecić operacji bez tokenu. Rozszerzenie nie czyta sekretów i nie wykonuje skryptów pobranych z Internetu.

Kolejność jakości: rozdzielczość 1–1440p rosnąco; MP4 preferowany przy równej wysokości; bitrate. Strumienie rozdzielone można połączyć. Nieznana jakość wymaga potwierdzenia FFprobe. Zapis końcowy wyłącznie jako zweryfikowany MP4. Plik roboczy jest zachowany w przypadku niepowodzenia.

Aktywny katalog zmieniany w popupie; ustawienia zapisywane lokalnie. Każde zlecenie zachowuje snapshot katalogu, liczby segmentów i listy adresów.

Dalszy rozwój: adaptery witryn, analiza ramek i jawnych zasobów sieciowych, podgląd jakości przed zleceniem, szczegółowe logi i zarządzanie historią oraz pomiar wydajności na różnych łączach.
