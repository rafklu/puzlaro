# Krok 1: gra z dowolnego zestawu urządzeń

**Cel:** zagrać prawdziwą partię i mieć na dysku komplet zdjęć i kliknięć.

**W zakresie:** obraz kontenera z automatycznym HTTPS, start gry z telefonu, piloty, kamery, podgląd z kodem QR, dźwięki urządzeń, zapis zdjęć i zdarzeń.

**Poza zakresem:** tryb głosowy, półka i kod kreskowy, analiza obrazu, mapa na żywo. Komunikację zaprojektuj tak, żeby głos był później tylko kolejnym źródłem kliknięć.

## Etapy

Po każdym etapie: testy przechodzą, commit, lista do sprawdzenia na telefonie i stop.

### A. Próba łączności

Największe ryzyko, dlatego pierwsze. Minimalna strona bez gry i bez wyglądu.

- Kontener odczytuje adres z pierwszego wejścia po HTTP, tworzy własny urząd i certyfikat, przekierowuje na HTTPS.
- Strona pokazuje wynik czterech prób: WebSocket, SSE z POST, kamera, dźwięk po dotknięciu.
- Użytkownik sprawdza ją na iPhonie i Androidzie, w przeglądarce i z ikony na ekranie głównym.

**Wynik:** decyzja, czy na iPhonie wystarczy zapasowy kanał, czy trzeba instalować certyfikat. Dopisz ją do `docs/SPEC.md`.

### B. Silnik gry

`app/game.py` i zapis zdarzeń, bez interfejsu.

- Kliknięcia, cofnięcie z danego urządzenia, pauza, automatyczne zamknięcie i wznowienie.
- Odtworzenie stanu z `events.jsonl`, odporność na powtórzone i spóźnione zdarzenia.
- Test na scenariuszu z pierwszej gry: 194 elementy w 38 minut, odstępy od 0,4 s.

### C. Pilot i podgląd

- Ekran pilota według `docs/pilot-wzor.html`, ten sam kształt na wszystkich pilotach.
- Przydział dźwięków i granie po `ack`.
- „Trwa gra”: „Klikam”, „Jestem kamerą”, „Tylko patrzę”.
- Praca bez sieci i dosyłanie zaległych kliknięć.

### D. Kamera

- Zdjęcie 1,5 s po kliknięciu, wspólne dla kliknięć z tego okna, i co 20 s w ciszy.
- Najwyższa rozdzielczość, jaką daje przeglądarka. Zapisz ją w zdarzeniu.
- Kolejka zdjęć na urządzeniu i ponawianie wysyłki.

### E. Wydanie

- Obraz dla `amd64` i `arm64`, `compose.yml`, README sprawdzone na czystym komputerze.

## Kryteria odbioru

1. Telefon otwiera adres, raz akceptuje certyfikat i zaczyna grę jednym przyciskiem, na Androidzie i na iPhonie.
2. Gra działa na jednym telefonie, bez kamery i bez laptopa.
3. Gra działa z samą kamerą: zdjęcia powstają co 20 s.
4. Drugi telefon otwiera ten sam adres, widzi trwającą grę i dołącza jako kamera.
5. Laptop jest naraz kamerą, podglądem i pilotem pod spacją.
6. Dwa piloty klikają naraz, a licznik się zgadza.
7. Po kliknięciu kształt zmienia się na wszystkich pilotach, a dźwięk słychać tylko z tego naciśniętego.
8. Dwa urządzenia mają różne dźwięki.
9. Po kliknięciu plik zdjęcia pojawia się w folderze gry w ciągu 5 s.
10. „Cofnij” na jednym telefonie nie usuwa kliknięcia z drugiego i przywraca poprzedni kształt.
11. „Pauza” zatrzymuje stoper i zdjęcia na wszystkich urządzeniach.
12. Pilot traci sieć, dostaje 3 kliknięcia i wraca: licznik rośnie dokładnie o 3.
13. Po zamknięciu strony kamery pilot w ciągu 15 s pokazuje „Brak kamery”.
14. Restart kontenera w trakcie gry nie gubi stanu.
15. Osoba, która nie zna projektu, zaczyna grę w 5 minut według README, bez edytowania plików.
16. Ten sam obraz działa na `amd64` i `arm64`.

Do testów automatycznych: Chromium ze sztuczną kamerą (`--use-fake-device-for-media-stream`, `--use-fake-ui-for-media-stream`).
