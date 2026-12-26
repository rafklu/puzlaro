# Puzlaro

Kronika puzzli i aplikacja do układania ich drużyną. Pamięta, co mamy i co już układaliśmy, liczy ułożone elementy, robi zdjęcia stołu i pokazuje, które obszary były najtrudniejsze. Działa jako kontener, który każdy uruchamia u siebie.

## Zanim zaczniesz

- `docs/SPEC.md`: co budujemy i dlaczego. Przeczytaj przed projektowaniem nowej funkcji.
- `docs/KROK-1.md`: bieżący zakres, etapy i kryteria odbioru. Nie wychodź poza niego.
- `docs/pilot-wzor.html`: działający wzór ekranu pilota i dźwięków.

Gdy ustalenie się zmienia, popraw `docs/SPEC.md` w tym samym commicie.

## Zasady produktu

1. Prostota wygrywa. Nic nie może dodać kroku przed pierwszym kliknięciem.
2. Gramy jako drużyna: bez wyników i rankingów dla osób.
3. Pilot ma tylko duży przycisk, „Cofnij” i „Pauza”.
4. Po akcji zmienia się kształt kawałka, a nie kolor.
5. Dźwięk gra tylko urządzenie, na którym wykonano akcję, po `ack` z mózgu.
6. Żadnych założeń o sieci, domenie ani sprzęcie użytkownika.
7. Zdjęcia nie opuszczają sieci domowej. Bez telemetrii.

## Zasady techniczne

- Python z FastAPI. Strony w czystym HTML, CSS i JS (moduły ES), bez kroku budowania i bez CDN.
- Stan gry wynika z `events.jsonl`. Do tego pliku tylko dopisujemy, a cofnięcie to nowe zdarzenie.
- Każda akcja i każde zdjęcie ma identyfikator nadany na urządzeniu. Ponowne wysłanie niczego nie dubluje.
- Logika gry (`app/game.py`) nie zna sieci, plików ani zegara. Czas dostaje jako argument.
- Kontener nigdy nie sięga do kamery. Robi to przeglądarka.
- Teksty interfejsu tylko w `app/web/i18n/pl.json`.
- Nazwy w kodzie po angielsku, dokumentacja i interfejs po polsku.
- Nowa zależność wymaga uzasadnienia w opisie commita.

## Praca

- Najpierw test, potem kod, przynajmniej dla `app/game.py`.
- Małe commity, jeden temat na commit.
- Po każdym etapie z `docs/KROK-1.md` zatrzymaj się i daj krótką listę do sprawdzenia na prawdziwym telefonie. Nie pisz, że coś działa na telefonie, jeśli sprawdziła to tylko przeglądarka testowa.
- Nie commituj `data/`, certyfikatów ani kluczy.

## Komendy

Uzupełnij po etapie A: uruchomienie, testy, budowa obrazu.
