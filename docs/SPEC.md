# Puzlaro: specyfikacja

Ustalenia projektowe: co budujemy i dlaczego. Zakres bieżących prac jest w `docs/KROK-1.md`.

„Mózg” to kontener, a „pilot”, „kamera” i „podgląd” to role urządzeń.

## Cel

Układamy puzzle drużyną. Chcemy zobaczyć, jaką strategię przyjęliśmy i które obszary obrazka były najtrudniejsze, a które najłatwiejsze. Docelowo ma to pomóc ocenić trudność nowych puzzli przed ułożeniem.

Drugi cel to kronika kolekcji: chcemy wiedzieć, jakie puzzle mamy, które już układaliśmy i co na nich było.

Każde kliknięcie oznacza ułożony element i wyzwala zdjęcie stołu. Nie rozpoznajemy, który element ktoś położył. Z serii zdjęć odtwarzamy, kiedy wypełniło się każde miejsce obrazka.

## Zasady

- **Prostota i wygoda są najważniejsze.** Od wyjęcia telefonu do pierwszego elementu są trzy ruchy: otwórz aplikację, wybierz puzzle, naciśnij „Układamy”. Funkcja, która dodaje krok przed pierwszym kliknięciem, trafia na po grze albo dzieje się sama.
- **Gra należy do mózgu, a nie do urządzenia.** Telefon może się rozładować, a gra trwa dalej.
- **Żadne urządzenie nie jest obowiązkowe.** Jeden telefon wystarczy, żeby zagrać. Każde kolejne tylko dodaje dane.
- **Działamy jako drużyna.** Bez wyników, przycisków i rankingów dla osób.
- **Pilot ma trzy rzeczy:** duży przycisk, „Cofnij” i „Pauza”. Nic więcej. Tylko w pauzie dochodzą kod QR i „Zakończ grę”.
- **Dane zostają w domu.** Zdjęcia nie wychodzą z sieci domowej i nie trafiają do gita.
- **Surowe zdjęcia i zdarzenia zostają na zawsze.** Analizę zawsze da się policzyć od nowa.
- **Każdy może to uruchomić u siebie.** Gotowy obraz kontenera, jedna komenda, ustawienia w przeglądarce. Żadnych założeń o sieci, domenie ani sprzęcie autora.
- Interfejs po polsku, a teksty w jednym pliku, żeby dało się dodać angielski.

## Architektura

Kontener Dockera („mózg”) działa na dowolnej infrastrukturze użytkownika: serwerze domowym, NAS, mini PC, Raspberry Pi albo laptopie. Podaje jedną aplikację WWW, trzyma półkę z puzzlami i stan gry, zapisuje dane. Wszystkie urządzenia to zwykłe przeglądarki, które otwierają ten sam adres.

Na każdym urządzeniu wybiera się, w czym pomaga:

| Rola | Co robi | Typowe urządzenie |
|---|---|---|
| Pilot, dowolnie wiele | klik, cofnij, pauza | telefon, klawiatura laptopa |
| Kamera, dowolnie wiele | robi zdjęcia na polecenie mózgu, opcjonalnie słucha komend głosowych | telefon na statywie, laptop, kamera USB |
| Podgląd, dowolnie wiele | licznik, stoper, kod QR dla gości, ostrzeżenia | laptop, tablet |

Jedno urządzenie może być naraz kamerą, pilotem i podglądem, np. laptop z klawiszem spacji.

**Kontener nigdy nie sięga do kamery sam.** Każda kamera dołącza przez przeglądarkę.

### Konfiguracje, które mają działać

| Zestaw | Co powstaje |
|---|---|
| 1 telefon w ręku | czasy i tempo, bez mapy |
| 1 telefon na statywie | pełne dane: kamera i komendy głosowe (krok 3). Do tego czasu same zdjęcia co 20 s |
| 2 telefony | pełne dane: pilot i kamera |
| laptop z kamerą i telefon | pełne dane oraz podgląd na dużym ekranie |
| sam laptop | pełne dane: kamera i spacja jako klik |
| wiele pilotów i kamer | pełne dane, mniej zasłoniętych miejsc |

### Adres i HTTPS

HTTPS jest potrzebny od kroku 1. Bez niego przeglądarka nie daje kamery, mikrofonu ani blokady wygaszania ekranu.

- **Domyślnie własny certyfikat.** Kontener tworzy go przy pierwszym uruchomieniu. Użytkownik raz na urządzenie akceptuje ostrzeżenie przeglądarki, tak jak w Synology. Dzięki temu aplikacja działa w każdej sieci bez domeny.
- **Opcjonalnie import certyfikatu** w ustawieniach (klucz i certyfikat), np. z Let's Encrypt dla własnej domeny. Wtedy ostrzeżenia nie ma.
- **iPhone wymaga sprawdzenia na początku.** Według starszych zgłoszeń Safari otwiera stronę po zaakceptowaniu ostrzeżenia, ale odrzuca WebSocket z takim certyfikatem. Klient ma więc mieć zapasowy kanał (SSE i zwykłe POST), a ekran „Zaufaj temu serwerowi” ma pozwalać pobrać i zainstalować certyfikat.
- **Adres ustala się sam.** Kontener nie zna adresu gospodarza w sieci, ale pozna go z pierwszego wejścia. Strona startowa działa po HTTP, odczytuje adres, pod którym ją otwarto, tworzy dla niego certyfikat i przekierowuje na HTTPS. Ten sam adres trafia do kodu QR. Wyjątek: jeśli ktoś otworzy stronę na komputerze z kontenerem przez `localhost`, kod QR z takim adresem nie zadziała w telefonie. Aplikacja ma wtedy raz poprosić o adres komputera w sieci i pokazać, gdzie go znaleźć. Zmienna `HOST_ADDR` zostaje tylko jako wyjście awaryjne.
- Certyfikat wystawia lokalny urząd (CA) utworzony w kontenerze, osobny w każdej instalacji. Klucza nigdy nie wbudowujemy w obraz.
- **Urząd może podpisywać tylko adresy lokalne** (sieci prywatne, `.local`, `.lan` i podobne) oraz nazwę, pod którą otwarto aplikację pierwszy raz. Kto ukradnie klucz, nie podszyje się nim pod bank. Pod inną nazwą aplikacja się nie otworzy.
- **Jeden port na HTTP i HTTPS.** Serwer rozpoznaje rodzaj połączenia po pierwszym bajcie. Kontener nie wie, na jaki port wystawił go użytkownik, więc przekierowuje na ten sam adres i port, zmieniając tylko `http` na `https`.
- Nowy adres serwera dopisujemy do certyfikatu. Telefony bez zainstalowanego urzędu zobaczą wtedy ostrzeżenie jeszcze raz.
- Przez `localhost` strona działa po HTTP, bo przeglądarka i tak uznaje ten adres za bezpieczny.

### Dystrybucja

- Publiczny obraz dla `amd64` i `arm64`, z numerami wersji. Uruchomienie: jedna komenda `docker run` albo krótki `compose.yml` z jednym wolumenem na dane.
- Pierwsze otwarcie: adres i certyfikat ustalają się same, a potem od razu „Układamy”. Żadnych obowiązkowych pól ani kont.
- Reszta ustawień w aplikacji: komendy głosowe, dźwięki, własny certyfikat, opcjonalny PIN.
- Aktualizacja obrazu nie rusza danych. Format danych ma numer wersji i migracje.
- Bez telemetrii. Jedyne połączenie na zewnątrz to wyszukiwanie kodu kreskowego i da się je wyłączyć.
- Aplikacja jest przeznaczona do sieci lokalnej. README ma ostrzegać, żeby nie wystawiać jej do internetu.
- Model mowy jest w obrazie, więc głos działa bez internetu. Przed publikacją trzeba sprawdzić licencje modelu i bibliotek.

### Komunikacja

- WebSocket w obie strony: kliknięcia, stan, polecenia, sygnał życia.
- Zdjęcia osobno, przez HTTP POST, żeby duży plik nie blokował poleceń. Dźwięk w trybie głosowym też osobnym połączeniem.
- Każde kliknięcie i każde zdjęcie ma własny identyfikator nadany na urządzeniu. Ponowne wysłanie niczego nie dubluje.

| Kierunek | Wiadomość | Znaczenie |
|---|---|---|
| pilot → mózg | `click`, `undo`, `pause`, `resume` | działania gracza |
| mózg → urządzenie | `welcome` | numer dźwięku urządzenia, poprawka zegara, bieżący stan |
| mózg → urządzenie | `ack` | akcja o danym identyfikatorze została wykonana; dopiero wtedy gra dźwięk |
| mózg → wszyscy | `state` | identyfikator gry, licznik, stoper, pauza, stan kamer |
| mózg → kamery | `take_photo` | numer zdjęcia i powód: `click` albo `idle` |
| urządzenie → mózg | `hello`, `heartbeat` | rola, stały identyfikator urządzenia, sygnał życia |

### Zachowanie

- „Układamy” otwiera grę i uruchamia stoper. Urządzenie, które ją zaczęło, staje się pilotem.
- Można zacząć bez wybierania puzzli i przypisać je później.
- Naraz trwa jedna gra. Kto otworzy aplikację w jej trakcie, widzi „Trwa gra” i wybiera: „Klikam”, „Jestem kamerą” albo „Tylko patrzę”.
- Goście dołączają kodem QR. Pokazuje go podgląd oraz pilot, ale tylko w pauzie.
- Czas nadaje mózg. Kliknięcie wysłane po zerwaniu połączenia niesie czas z telefonu, poprawiony o różnicę zegarów ustaloną przy połączeniu.
- Zdjęcie powstaje 1,5 s po kliknięciu, żeby ręka zniknęła z kadru. Kliknięcia, które padną w tym oknie, dzielą jedno zdjęcie.
- W ciszy zdjęcie powstaje co 20 s, także gdy nie ma żadnego pilota. W pauzie żadne.
- „Cofnij” usuwa ostatnie kliknięcie z tego urządzenia, a nie cudze. Zdjęcie zostaje.
- „Pauza” działa dla wszystkich. Klik dużego kawałka w pauzie tylko wznawia grę i nie liczy elementu.
- Duży stoper na pilocie pokazuje czas od ostatniego elementu, a „Cofnij” przywraca poprzedni. Czas całej gry jest na podglądzie.
- „Zakończ grę” jest na podglądzie oraz na pilocie, ale tylko w pauzie.
- Po 30 minutach bez kliknięcia gra się zamyka. Następny klik ją wznawia i liczy element. Ekran startowy pokazuje wtedy „Wróć do gry” obok „Układamy”. Puzzle zostają na półce ze stanem „w trakcie” i można do nich wrócić innego dnia.
- Gra, w której nikt jeszcze nie kliknął, nie zamyka się sama. Zamyka ją przycisk na podglądzie lub kamerze.
- Gdy kamera przestaje odpowiadać, z ekranu pilota znika jeden z sąsiednich kawałków, a w jego miejscu jest napis „Brak kamery”. Podgląd pokazuje komunikat. Dźwięku nie ma.
- Po zerwaniu połączenia urządzenie wraca samo, pamięta rolę i dosyła zaległe kliknięcia i zdjęcia.
- Bez połączenia licznik i kształt na pilocie zmieniają się od razu. Dźwięki spóźnionych potwierdzeń nie grają.

### Wygląd

Wzór: `docs/pilot-wzor.html`. Działa po otwarciu w przeglądarce.

- **Ekran pilota to układanka.** Duży kawałek liczy element, a „Cofnij” i „Pauza” to kawałki pod nim. Stoper jest największym napisem, bo telefon leży na stole.
- **Po akcji zmienia się kształt boków, a nie kolory.** Wypustki chowają się, wychodzą z drugiej strony i przesuwają.
- Kształt zależy tylko od identyfikatora gry i numeru elementu. Jest więc taki sam na wszystkich pilotach, a „Cofnij” przywraca poprzedni.
- W pauzie duży kawałek lekko wysuwa się z układanki.
- Płaskie kolory, bez gradientów i cieni: niebieski `#1f6fd0` to nasz kawałek, żółty `#f2a600` to sterowanie, pomarańczowy `#f47230` to reszta układanki.
- Czcionki: Fredoka do tytułów i liczb, Rubik do tekstu. Obie są w obrazie, bez pobierania z internetu.
- Półka i ustawienia są spokojne, a bohaterem jest zdjęcie pudełka.
- Mapa trudności w odcieniach jednego koloru, od jasnego (łatwo) do ciemnego (trudno).
- Jasny i ciemny motyw. Animacje wyłączone, gdy system prosi o ograniczenie ruchu.

### Dźwięki urządzeń

- Mózg przydziela każdemu urządzeniu wolny dźwięk przy dołączeniu, bez pytania. Można go zmienić w ustawieniach. Od siódmego urządzenia dźwięki się powtarzają, w innej wysokości.
- Gra **tylko urządzenie, na którym wykonano akcję**, i dopiero po `ack` z mózgu. Pozostałe zmieniają kształt po cichu.
- Element, cofnięcie, pauza i wznowienie to ten sam dźwięk w innym układzie nut. Zestaw jest we wzorze pilota.

### Tryb głosowy

Dla telefonu na statywie, którego nie da się wygodnie dotykać. Skoro nikt nie patrzy na ekran, telefon musi odpowiadać dźwiękiem.

**Komendy** (każdą można zmienić):

| Domyślnie | Działanie |
|---|---|
| „bingo” | element ułożony |
| „cofnij” | cofnięcie ostatniego elementu z tego urządzenia |
| „pauza” | pauza, a powiedziana drugi raz wznawia grę |

**Odpowiedzi:**

| Sytuacja | Co słychać |
|---|---|
| element policzony | dźwięk tego urządzenia |
| co 50 elementów | liczba, np. „sto pięćdziesiąt” |
| cofnięcie | dźwięk tego urządzenia i „Cofnięte, 149” |
| pauza i wznowienie | „Pauza”, „Gramy” |
| problem | np. „Nie widzę stołu” |

- **Brak dźwięku znaczy, że element nie został policzony.** Potwierdzenie ma przyjść w mniej niż sekundę, bo inaczej ludzie powtórzą słowo.
- Element potwierdza dźwięk, a nie zdanie, bo elementy padają średnio co 12 s, a często szybciej.
- W ustawieniach jest wybór: dźwięki i głos, same dźwięki, cisza.
- Mikrofon nie słucha, gdy telefon sam mówi. Inaczej „Cofnięte” wywołałoby „cofnij”.
- **Zmiana słowa:** użytkownik mówi nowe słowo trzy razy, a aplikacja pokazuje, ile razy je rozpoznała. Odrzuca słowa zbyt podobne do innych komend i takie, których model nie zna. Ustawienia zapisuje mózg, więc robi się to raz.
- **Rozpoznawanie działa w mózgu, lokalnie.** Propozycja: Vosk z małym polskim modelem i słownikiem ograniczonym do komend. Telefon wysyła dźwięk razem z obrazem z tej samej zgody na kamerę i mikrofon. Nie używamy rozpoznawania mowy z przeglądarki, bo może wysyłać dźwięk do internetu i nie wiadomo, czy działa razem z kamerą.
- Gdy kilka urządzeń usłyszy tę samą komendę w ciągu około 1 s, liczy się raz. Potwierdza ją to, które słyszało najgłośniej.
- Dźwięku nie zapisujemy.
- Rozpoznana komenda to zwykłe `click`, `undo` albo `pause` z tego urządzenia.

### Dane

```
data/
  puzzles/<id>/
    puzzle.json      kod EAN, nazwa, liczba elementów, stan, brakujące
                     elementy, notatka (wszystko opcjonalne)
    box.jpg
    finished.jpg     gotowa układanka
  games/2026-12-26_1930/
    game.json        id puzzli, jeśli znane
    events.jsonl     dziennik zdarzeń, tylko dopisywanie
    photos/
      0215_z0231_kamera-2.jpg
      0215_z0232_cisza_kamera-2.jpg
```

Nazwa zdjęcia zaczyna się od licznika elementów, a `z0231` to numer kolejny zdjęcia w grze. Bez niego zdjęcie po cofnięciu nadpisałoby wcześniejsze. Datę w nazwie folderu gry liczymy w strefie czasowej urządzenia, które zaczęło grę.

Stan gry da się odtworzyć z samego `events.jsonl`. Katalog `data/` jest poza kontenerem (wolumin) i w `.gitignore`. Grę zapisaną u znajomych można przenieść do domu, kopiując jej folder.

## Kroki

**Krok 1, gra z dowolnego zestawu urządzeń.** Szczegóły w `docs/KROK-1.md`.

**Krok 2, półka.** Ekran startowy z całą kolekcją.

- Stany: mam, w trakcie, ułożone, oddane.
- Skanowanie kodu kreskowego telefonem dodaje puzzle na półkę. Kolejność szukania: własna półka, potem UPCitemdb, a na końcu zdjęcie pudełka i liczba elementów wpisana ręcznie.
- Po zeskanowaniu od razu widać, czy już je mamy i czy były układane.
- Puzzle można dodać jako ułożone wcześniej, bez żadnej gry. Wystarczy pudełko, a data jest opcjonalna.
- Karta puzzli: zdjęcie pudełka i gotowej układanki, daty i czasy gier, brakujące elementy, notatka. Po kroku 4 także najtrudniejsze miejsca i animacja.
- Nie ma kompletnej publicznej bazy kodów dla puzzli, więc ręczne uzupełnienie ma być szybkie i potrzebne tylko raz.
- Nie każda przeglądarka ma wbudowany czytnik kodów, więc potrzebna jest biblioteka.

**Krok 3, tryb głosowy.** Według sekcji „Tryb głosowy”. Jeden telefon na statywie daje wtedy pełne dane.

**Krok 4, analiza.** Osobny skrypt uruchamiany po grze.

- Cztery znaczniki (np. ArUco) na rogach maty pozwalają przeliczyć każde zdjęcie na widok z góry, także z aparatu stojącego z boku.
- Zdjęcie pudełka albo gotowej układanki dzielimy na siatkę pól, mniej więcej tyle, ile jest elementów.
- Zdjęcia analizujemy od końca. Dla każdego pola szukamy pierwszego zdjęcia, od którego wygląda już jak na gotowym obrazku.
- Każde pole dostaje czas i ocenę pewności: „widać” albo „domyślone, między zdjęciem A i B”.
- Przy wielu kamerach dla każdego pola wybieramy ujęcie, na którym je widać.
- Wynik: mapa kolejności, mapa trudności obszarów, animacja w przyspieszeniu.
- Trudność liczymy dla obszarów, a nie pojedynczych elementów, bo kilka osób układa naraz. Trzeba uwzględnić, że końcówka idzie szybciej, bo zostaje mało elementów.

**Krok 5, wygoda.** Mapa postępu na żywo na podglądzie, porównanie kolejnych gier tymi samymi puzzlami.

**Później.** Fizyczny przycisk Bluetooth to po prostu kolejne źródło `click`.

## Znane pułapki

- Przy własnej domenie router może blokować publiczną nazwę wskazującą na adres lokalny. Pomaga lokalny wpis DNS.
- Telefon zaczyna odtwarzać dźwięk dopiero po dotknięciu ekranu, więc tryb głosowy włącza się przyciskiem.
- Słowo komendy ma być prawdziwe, ale rzadko używane przy stole. „Pasuje” odpada, bo mówi się też „nie pasuje”.
- Wyciszony iPhone może nie odtwarzać dźwięków ze strony. Do sprawdzenia na urządzeniu.
- Wi-Fi dla gości często blokuje połączenia między urządzeniami.
- Telefon jako kamera musi być podłączony do ładowania, a strona musi zostać na ekranie.
- Trzeba sprawdzić, czy kamera działa, gdy aplikacja jest otwarta z ikony na ekranie głównym telefonu, a nie tylko w przeglądarce.
- Dotknięcie telefonu, który jest kamerą, może przesunąć kadr. Znaczniki to wyrównają, bo każde zdjęcie przelicza się osobno.
- Wyspy układane z boku i potem przenoszone oraz luźne elementy posortowane kolorami będą mylić analizę. Jednolite obszary, np. niebo, dadzą najmniej pewny wynik.

## Liczby z pierwszej gry

Pochodzą z prostego stopera bez kamery. Nadają się na scenariusz testowy.

- 194 elementy w 38 minut, 4 osoby, średnio 11,9 s na element
- co trzecie kliknięcie w mniej niż 5 s po poprzednim, najkrótszy odstęp 0,4 s
- przerwy dłuższe niż 20 s to połowa czasu gry; zdjęcia w ciszy dodałyby 43 sztuki
- duża gra to ponad 1200 zdjęć, po ok. 4 MB daje to blisko 5 GB

## Decyzje

| Temat | Ustalenie |
|---|---|
| Nazwa | Puzlaro, w esperanto „zbiór puzzli” |
| Licencja | MIT |
| Stos | Python z FastAPI, strony w czystym HTML, CSS i JS bez kroku budowania. Analiza i głos też będą w Pythonie |
| Bezczynność | 30 minut przed automatycznym zamknięciem gry nie wlicza się do stopera |

**Otwarte:** czy na iPhonie z własnym certyfikatem wystarczy zapasowy kanał, czy trzeba instalować certyfikat. Rozstrzyga to etap A kroku 1.
