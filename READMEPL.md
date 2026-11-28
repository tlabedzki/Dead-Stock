# Dead Stock

[![Tests](https://github.com/tlabedzki/Dead-Stock/actions/workflows/tests.yml/badge.svg)](https://github.com/tlabedzki/Dead-Stock/actions/workflows/tests.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
[![Release](https://img.shields.io/github/v/release/tlabedzki/Dead-Stock)](https://github.com/tlabedzki/Dead-Stock/releases)
[![English](docs/img/flag-gb.svg "English")](README.md)

Narzędzie dla fikcyjnego sklepu internetowego: przy każdym wolno schodzącym produkcie decyduje, czy go przecenić,
poczekać, czy sprzedać do outletu.

**Problem.** Towar, który nie schodzi, zamraża gotówkę i miejsce w magazynie. Kierownik sklepu przecenia go „na oko”.
Za mała przecena niczego nie rusza, za duża zjada marżę, a potem nikt nie sprawdza, czy się opłaciła.

**Podejście.** Model uczy się z przecen samego sklepu, jak mocno każda kategoria reaguje na obniżkę ceny. Każdy
wariant dla każdego wolnego produktu przelicza na gotówkę, a miniony rok odtwarza i ocenia kluczem odpowiedzi,
którego w prawdziwym sklepie nikt nie ma.

<!-- generated:result -->
**Wynik.** Na koniec 2024 roku nie schodzą 484 produkty; leży w nich towar za 2,97 mln zł w cenie zakupu. Model
odtworzył 1 518 przecen sklepu z 2024 roku i przewidział 88% gotówki, którą przyniosły. Jego decyzje dają +0,06% w
porównaniu z brakiem zmian, a przeceny sklepu „na oko” −2,3%.
<!-- /generated:result -->

![Lista decyzji w aplikacji: każdy wolny produkt z decyzją, gotówką w 90 dni i powodem w jednym zdaniu](docs/img/app-decisions.png)

**Stack:** Python · pandas · NumPy · SciPy · DuckDB · Plotly · Dash · pytest

<!-- generated:summary -->
- **Trafione:** prawdziwa elastyczność mieści się w przedziale 95% w 13 z 13 kategorii, a model nie powtarza strat
  sklepu z przecen „na oko”.
- **Chybione:** prognoza gotówki z przecen sięgnęła 87,7% faktycznej (próg to 90%), a zysk z decyzji jest mały (+0,06%),
  bo wolny produkt sprzedaje kilka sztuk w roku.
<!-- /generated:summary -->

## 1. Sklep z towarem, który nie schodzi

Lumo to fikcyjny polski sklep internetowy z 2 000 produktów i czterema latami zamówień. Kupiec zamawia „na oko”, więc
część produktów się piętrzy, a część znika z oferty z resztką na półce. Raz w tygodniu kierownik przecenia produkty,
których zapas wystarczyłby na ponad pół roku. Sześć tygodni przed wycofaniem produktu jego towar idzie na wyprzedaż,
a to, co zostanie, odkupuje outlet za 30% ceny zakupu. Pytania właściciela:

| Pytanie | Jak odpowiada analiza | Gdzie leży prawdziwa odpowiedź |
|---|---|---|
| Które produkty nie schodzą i ile gotówki w nich leży? | Dni zapasu i dni od ostatniej sprzedaży w `stock_movement_data` (rozdział 3) | – (definicje przyjęte w projekcie) |
| O ile więcej sprzeda się produkt z rabatem 30%? | Elastyczność cenowa kategorii z własnych zmian cen i przecen sklepu (rozdział 4) | `true_elasticity` w `markdown_data` |
| Przecenić, poczekać czy oddać do outletu? | Gotówka w 90 dni dla każdego wariantu (rozdział 5) | `true_uplift` i utracony popyt w `lost_demand_data` |
| Czy przeceny sklepu się opłaciły i czy model zrobiłby to lepiej? | Test wsteczny na przecenach z 2024 roku (rozdział 6) | `true_uplift` |

## 2. Skąd wiadomo, co jest prawdą

Dane pochodzą z [Data-Generatora](https://github.com/tlabedzki/Data-Generator) w wersji 1.9.0. Generator symuluje
sklep dzień po dniu i zapisuje, co naprawdę napędza popyt. Kluczem odpowiedzi są dwie kolumny `markdown_data`
i jedna tabela:

- `true_elasticity`: jak mocno kategoria produktu reaguje na zmianę ceny. Elastyczność cenowa (price elasticity)
  1,2 oznacza, że przy cenie niższej o 10% sprzedaje się o ok. 13% więcej sztuk.
- `true_uplift`: ile razy więcej produkt sprzedał w czasie przeceny, niż sprzedałby w cenie regularnej.
- `lost_demand_data`: linie zamówień, których klienci nie mogli złożyć, bo półka była pusta. Sklep ich nie widzi.

Model nie czyta żadnej z nich: `data.load` je usuwa, a czytają je tylko kontrola (`python main.py --check`) i wycena
w teście wstecznym. Każdy próg modelu ustawiono na drugim sklepie (seed 7, czyli te same ustawienia z innymi liczbami
losowymi). Sklep, o którym mówi README (seed 42), uruchomiono raz, po zamrożeniu metody, jako kontrolę.

## 3. Który towar nie schodzi?

**Pytanie.** Które produkty zamrażają gotówkę i ile?

**Co robi analiza.** Dla każdego produktu, który ma towar na koniec 2024 roku, model liczy dni od ostatniej
sprzedaży i dni zapasu (days of cover), czyli stan magazynu podzielony przez oczekiwaną sprzedaż dzienną w cenie
regularnej. Produkt jest martwy (dead) po 90 dniach bez sprzedaży, a wolny (slow), gdy jego zapas wystarczyłby na
ponad 180 dni. Oczekiwana sprzedaż bierze się tylko z dni z towarem na półce: dzień bez towaru nie mówi, ile sztuk
chcieli klienci.

**Wynik.**

<!-- generated:detect -->
Na 31.12.2024 wolno schodzą 484 produkty, z tego 120 produktów bez sprzedaży od 90 dni. To 4 848 sztuk za 2,97 mln zł w
cenie zakupu.
<!-- /generated:detect -->

**Co to znaczy dla sklepu.** To lista, nad którą pracuje kierownik. Kolejne rozdziały wyceniają każdy produkt z tej
listy.

## 4. Jak mocno popyt reaguje na obniżkę ceny?

**Pytanie.** Jeśli produkt kosztuje o 30% mniej, o ile więcej sztuk się sprzeda?

**Co robi analiza.** Model to regresja Poissona (model dla liczby sprzedanych sztuk) dopasowana do dziennej sprzedaży
każdego produktu, z osobnym poziomem dla każdego produktu oraz dla każdej kategorii w każdym miesiącu. Dzięki temu efekt
ceny, czyli elastyczność, bierze się tylko ze zmian ceny danego produktu: jego przecen i zmian ceny regularnej. Dni
zakończone pustą półką model traktuje jako ucięte: popyt był co najmniej taki, jak sprzedaż, a resztę uzupełnia
dopasowanie (algorytm EM). Małe kategorie są przyciągane do średniej wszystkich kategorii tym mocniej, im większy jest
ich szum (empirical Bayes). Bootstrap po produktach, czyli wielokrotne losowanie produktów ze zwracaniem, daje każdej
ocenie przedział 95%.

**Jak to sprawdzamy.** Porównujemy z `true_elasticity` na dwa sposoby: czy przedział 95% każdej kategorii obejmuje
prawdę oraz o ile średnio mylą się oceny. Błąd 0,2 to różnica między sprzedażą 1,6 a 1,7 raza większą przy rabacie
30%.

**Wynik.**

<!-- generated:elasticity -->
Średni błąd elastyczności to 0,07, największy 0,19 (Baby & Kids, 254 przeceny). Najwięcej przecen ma Electronics
(1 616): 1,65 wobec prawdy 1,60.

![Clothing najmocniej reaguje na obniżkę ceny: elastyczność 1,76](docs/img/elasticity.png)
<!-- /generated:elasticity -->

**Co to znaczy dla sklepu.** Własne przeceny sklepu wystarczą, żeby wiedzieć, jak głęboka musi być przecena w każdej
kategorii. Małe kategorie potrzebują dłuższej historii, zanim ich liczbie można zaufać.

## 5. Przecenić, poczekać czy oddać do outletu?

**Pytanie.** Co dziś zrobić z każdym wolnym produktem?

**Co robi analiza.** Dla każdego produktu model wycenia 15 wariantów, od ceny regularnej do rabatu 70% co 5%, oraz
sprzedaż całego towaru do outletu od razu. Gotówka z wariantu w 90 dni to sztuki, które towar może sprzedać w tej cenie
(najwyżej tyle, ile jest w magazynie), pomnożone przez cenę bez VAT i przez część, która zostaje sklepowi po rabatach na
liniach, anulowaniach i zwrotach. Do tego dochodzi kwota od outletu za sztuki, które zostaną na koniec, a odejmuje się
koszt trzymania towaru (25% jego wartości rocznie, wskaźnik sklepu). Przecena albo outlet muszą dać co najmniej 10%
więcej niż czekanie. Mniejszy zysk na produkcie, który sprzedaje kilka sztuk rocznie, to głównie szum.

**Wynik.**

<!-- generated:decision -->
Decyzje na 31.12.2024: 37 przecen, 427 „czekaj” i 20 „do outletu”. Razem dają 1,38 mln zł w 90 dni, o 21,6 tys. zł
więcej, niż gdyby wszystko czekało. Przykład: Dress Mango Premium Linen (44 szt.) przy rabacie 50% przynosi 11 861 zł, a
w cenie regularnej 9 621 zł.

![Rabat 50% daje najwięcej: 11 861 zł w 90 dni](docs/img/cash-curve.png)
<!-- /generated:decision -->

**Co to znaczy dla sklepu.** Większość wolnych produktów powinna po prostu poczekać. Lista wskazuje te nieliczne,
przy których przecena albo outlet wyraźnie się opłaca. Przy każdym jedno zdanie mówi dlaczego.

## 6. Czy w 2024 roku by to zadziałało?

**Pytanie.** Czy model trafnie przewiduje gotówkę z przeceny? Czy jego decyzje są lepsze od decyzji sklepu?

**Co robi analiza.** Co miesiąc model dopasowywano wyłącznie do historii sprzed tego miesiąca. Dla każdej przeceny,
którą sklep zaczął w 2024 roku, model na podstawie danych z dnia poprzedniego przewidział gotówkę z tych samych dni
przy rabacie wybranym przez sklep. Prognozy dla wolnych produktów koryguje stosunek gotówki faktycznej do
przewidzianej z przecen roku 2023 (kalibracja). Sklep przecenia produkt po słabym okresie, więc jego niedawna
sprzedaż zaniża to, co sprzeda później.

**Jak to sprawdzamy.** Gotówkę przewidzianą porównujemy z faktyczną (linie zamówień z tych dni). Decyzje wyceniamy
według prawdy z danych. Popyt pokazany przez klientów, czyli sprzedane sztuki plus utracony popyt, podzielony przez
`true_uplift` daje popyt w cenie regularnej. Dzięki temu każdy wariant (wybór modelu, rabat wybrany przez sklep „na oko”
i brak zmian) wyceniamy na tych samych dniach, tym samym towarze i tych samych klientach.

**Wynik.**

<!-- generated:backtest -->
Prognoza: 2,62 mln zł wobec faktycznych 2,99 mln zł (87,7%; kalibracja z 2023 roku 1,02): przy przecenach towaru, który
nie schodzi, 89,8%, a przy wyprzedażach produktów wycofywanych (81) 57,5%. Według prawdy: bez zmian 5,33 mln zł,
przeceny sklepu 5,20 mln zł (−2,3%), decyzje modelu 5,33 mln zł (+0,06%).

![Przeceny sklepu „na oko” kosztują 2,3% gotówki, a decyzje modelu ją zachowują](docs/img/backtest.png)

![Model przewiduje 88% gotówki, którą przyniosły przeceny](docs/img/prediction.png)
<!-- /generated:backtest -->

**Co to znaczy dla sklepu.** Przeceny „na oko” tracą pieniądze na wolnych produktach. Decyzja, która bierze pod
uwagę reakcję na cenę i outlet, je zachowuje. Prognoza gotówki wychodzi za nisko, więc sklep powinien planować ją
z zapasem.

## 7. Analiza kontra prawda

<!-- generated:verdicts -->
| Kryterium (opis projektu) | Seed 7 (strojenie) | Seed 42 (kontrola) |
|---|---|---|
| Prawda w 95% przedziale w ≥ 90% kategorii z ≥ 30 przecenami | 15 / 15 (spełnione) | 13 / 13 (spełnione) |
| Średni błąd elastyczności ≤ 0,15 | 0,089 (spełnione) | 0,065 (spełnione) |
| Przewidziana / faktyczna gotówka przecen 2024 w ±10% | 91,3% (spełnione) | 87,7% (niespełnione) |
| Decyzje lepsze niż „nic nie zmieniać” | +0,24% (spełnione) | +0,06% (spełnione) |
| Największy błąd elastyczności (dawne kryterium ±0,2, dla porównania) | 0,254 | 0,189 |
| Przeceny sklepu „na oko” wobec „nic nie zmieniać” (dla porównania) | −4,7% | −2,3% |
<!-- /generated:verdicts -->

**Dlaczego zmieniło się kryterium elastyczności.** Opis projektu wymagał, żeby każda kategoria z co najmniej 30
przecenami mieściła się w ±0,2 od prawdy. Przy ok. 50 przecenach to kwestia szczęścia: na sklepie do strojenia
kategoria Office pomyliła się o 0,54 nawet wtedy, gdy model dostał prawdziwy, nieucięty popyt z klucza odpowiedzi.
Od 28 listopada 2026 roku kontrola sprawdza więc, czy model zna swoją niepewność: prawda ma leżeć w przedziale 95%
w co najmniej 90% tych kategorii, a średni błąd ma wynosić najwyżej 0,15. Tabela pokazuje dla porównania także
największy błąd.

**Gdzie metody się pomyliły i czego to uczy.**

- Na sklepie do strojenia pierwsze oceny elastyczności wyszły wyraźnie za niskie. Głębokie przeceny wyprzedają
  towar, a dzień z pustą półką ukrywa, ile sztuk chcieli klienci. Potraktowanie takich dni jako uciętych (EM)
  zamknęło większość różnicy. Lekcja: w danych magazynowych sprzedane sztuki zaniżają to, czego chcieli klienci.
- Bez kalibracji prognoza dla przecenianego produktu była dużo niższa od tego, co sprzedał. Sklep przecenia produkty
  po słabym okresie, więc ich niedawna sprzedaż to dolna granica zwykłego poziomu.
- Na sklepie kontrolnym prognoza i tak wyszła poniżej progu, głównie przy wyprzedażach produktów wycofywanych.
  Kalibracja z jednego roku nie przeniosła się na kolejny, a sklep do strojenia przeszedł próg ledwo. Po przebiegu
  kontrolnym metody już nie strojono.
- Najbardziej mylą się kategorie z małą liczbą przecen. Na sklepie do strojenia działo się tak nawet wtedy, gdy model
  dostał utracony popyt z klucza odpowiedzi. Ich przedział 95% jest szeroki, więc aplikacja pokazuje, jak niepewna
  jest ta liczba.
- Gdyby model znał prawdziwy popyt każdej przeceny, jego decyzje zyskałyby kilka razy więcej. Hamuje je to, jak mało
  sprzedaje wolny produkt.
- Przy budowie wyszedł błąd w danych: w małych kategoriach Data-Generator dawał przecenie mniej niż jej prawdziwy
  wzrost. Poprawiono go w Data-Generatorze 1.9.0 przed wydaniem.

Klucz odpowiedzi ocenia każdą liczbę powyżej, także tam, gdzie metoda nie wystarcza. Ponieważ kontrola może wypaść
źle, jej pozytywny wynik ma wagę.

## 8. Wnioski i ograniczenia

**Rekomendacje.**

1. Przeceniać tylko tam, gdzie przecena daje wyraźnie więcej gotówki niż czekanie. Dla większości wolnych produktów
   lepiej poczekać.
2. Wliczać outlet: dla produktu, którego nikt nie kupuje, outlet dziś jest lepszy niż outlet za trzy miesiące
   o koszt trzymania towaru.
3. Uczyć się reakcji na cenę z własnych przecen i stosować różne głębokości, żeby kolejna ocena była lepsza.

**Ograniczenia.** Dane są syntetyczne: w Data-Generatorze przecena działa tak samo w każdym miesiącu i w czasie jej
trwania nic innego (reklama, konkurencja, nowszy model) nie zmienia popytu. Metodę ustawiono na jednym sklepie
(seed 7) i raz sprawdzono na drugim (seed 42). Horyzont 90 dni, próg 10% i koszt trzymania to wybory projektu.
W prawdziwym sklepie nie ma `true_uplift`, więc sprawdzianem byłby zaplanowany test: część wolnych produktów
przeceniona o losowe głębokości, a część zostawiona bez zmian.

## Szybki start

Potrzebujesz Gita i Pythona 3.11. Sklonuj repozytorium:

```bash
git clone https://github.com/tlabedzki/Dead-Stock.git
cd Dead-Stock
```

<details><summary>Utwórz i włącz środowisko wirtualne z Pythonem 3.11 (Windows, macOS i Linux)</summary>

Podanie wersji wybiera Pythona 3.11 nawet wtedy, gdy domyślny jest inny.

| Krok | Windows (PowerShell) | macOS i Linux |
|---|---|---|
| Utwórz | `py -3.11 -m venv .venv` | `python3.11 -m venv .venv` |
| Włącz | `.venv\Scripts\Activate.ps1` | `source .venv/bin/activate` |
| Sprawdź | `python --version` pokazuje `Python 3.11.x` | `python --version` pokazuje `Python 3.11.x` |

Jeśli PowerShell mówi, że uruchamianie skryptów jest wyłączone, uruchom raz
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` i włącz środowisko ponownie.

</details>

Potem zainstaluj pakiety, pobierz dane i uruchom:

```bash
pip install -r requirements.txt
python scripts/get_data.py
python main.py
```

`get_data.py` klonuje Data-Generator 1.9.0 i generuje oba sklepy do `data/raw/` (ok. trzech minut). `main.py`
wypisuje wynik dla seedu 42 i zapisuje listę decyzji do `output/dead-stock-seed-42.xlsx` (ok. czterech minut).
`python main.py --check` sprawdza też kryteria z rozdziału 7.

### Aplikacja

`python -m ui.app` otwiera pod adresem http://127.0.0.1:8050 listę decyzji, jeden produkt z krzywą gotówki i jego
ostatnim rokiem, odtworzenie 2024 roku i elastyczność (Ctrl+C zatrzymuje). Aplikacja czyta przebieg zapisany przez
`main.py`, więc najpierw uruchom `main.py`.

## Dane

Syntetyczne, z [Data-Generatora](https://github.com/tlabedzki/Data-Generator) 1.9.0 (MIT): 2 000 produktów,
400 000 linii zamówień, lata 2021–2024, braki towaru i przeceny włączone, seedy 42 i 7. `scripts/get_data.py`
generuje je od nowa, a z sieci pobiera tylko generator. Produkty noszą prawdziwe nazwy marek wyłącznie jako
etykiety; Lumo, jego ceny i sprzedaż są fikcyjne. `data/sample/` zawiera produkty dwóch kategorii z seedu 42 do
testów.

```mermaid
erDiagram
    product_data ||--o{ order_data : "is sold in"
    product_data ||--o{ stock_movement_data : "moves in"
    product_data ||--o{ price_history : "is priced in"
    product_data ||--o{ markdown_data : "is marked down in"
    product_data ||--o{ outlet_data : "is sold to the outlet in"
    product_data ||--o{ lost_demand_data : "is missing in"
    order_data ||--o| return_data : "comes back in"
    product_data {
        int product_id PK
        string category
    }
    markdown_data {
        int markdown_id PK
        int product_id FK
        float markdown_rate
        float true_uplift "truth"
    }
    stock_movement_data {
        int stock_movement_id PK
        int product_id FK
        int stock_after
    }
    lost_demand_data {
        int product_id FK
        int quantity "truth"
    }
```

Kolumny każdej tabeli: [Data-Generator, docs/columns.md](https://github.com/tlabedzki/Data-Generator/blob/main/docs/columns.md).

## Dlaczego te technologie

Jeden przebieg czyta cztery lata jednego sklepu z 2 000 produktów na jednym komputerze: wiersz na produkt i dzień
zbudowany z ruchów magazynowych, model dopasowany 25 razy (co miesiąc przez dwa lata, potem na całej historii)
i jedna lista decyzji. Świeży klon odtwarza wszystko bez serwera, konta i klucza.

| Narzędzie | Co robi w projekcie i dlaczego pasuje | Rozważona alternatywa |
|---|---|---|
| DuckDB | Zamienia ruchy magazynowe, ceny i przeceny w jeden wiersz na produkt i dzień za pomocą SQL na tabelach Parquet, bez bazy do stawiania. | Sam pandas: siatka dni i stan przenoszony z dnia na dzień jako łańcuchy groupby, trudniejsze w czytaniu; SQLite: tabele trzeba by najpierw załadować. |
| NumPy i SciPy | Regresja Poissona z poziomem dla każdego produktu i każdej kategorii w miesiącu: aktualizacje w zamkniętej postaci dopasowują 2 000 produktów w ok. sekundę, więc bootstrap i comiesięczne dopasowania są szybkie. | statsmodels: regresja na poziomie pojedynczej przeceny była na sklepie do strojenia dużo bardziej zaszumiona (wolny produkt sprzedaje w przecenie ok. jednej sztuki), a GLM z 2 000 kolumnami produktów byłby wolny. |
| Siatka głębokości | 15 głębokości i outlet dają całą krzywą gotówki, którą rysuje aplikacja. | SciPy `minimize_scalar`: jeden punkt bez krzywej, który może utknąć na skokach zaokrąglonych cen. |
| Dash z Mantine, Plotly | Aplikacja i wykresy README w wyglądzie pozostałych projektów portfolio, z tego samego kodu wykresów. | – (zasada wyglądu portfolio) |
| openpyxl | Lista decyzji jako plik Excel, jak w Purchase Planner. | – |
| Data-Generator | Dane syntetyczne z kluczem odpowiedzi dla każdej przeceny. | – (zasada danych portfolio) |

## Struktura projektu

<details><summary>Pokaż drzewo</summary>

```
main.py                 decision list, backtest, --check
src/dead_stock/         data, daily history, elasticity, cash and decisions, backtest, pipeline, report, figures
ui/                     Dash app with Mantine
scripts/                data, sample, README charts, screenshots
data/sample/            a cut of the data for the tests
docs/img/               charts and screenshots for the README
tests/                  pytest tests
```

</details>

## Testy

```bash
pip install -r requirements-dev.txt
python -m pytest
```

35 testów (ok. 40 sekund) działa na próbce: dzienna historia kontra ruchy magazynowe, regresja na danych o znanej
elastyczności, gotówka z danej możliwości, decyzje, test wsteczny, plik Excel, funkcje aplikacji reagujące na
działania użytkownika (callbacks) i wygląd aplikacji. `python main.py --check` sprawdza kryteria na pełnych danych.

## Licencja

MIT, zob. [LICENSE](LICENSE). [Changelog](CHANGELOG.md).

Ostatnia aktualizacja README: 2026-11-28
