# koszyk

Prywatny tracker cen produktów spożywczych i drogeryjnych. Raz dziennie sprawdza
wybrane strony produktów, zapisuje ceny i pokazuje, co potaniało, o ile i do kiedy
obowiązuje cena (jeśli sklep to podaje).

*A small, private grocery price tracker. Stdlib-only Python, SQLite history,
reads schema.org JSON-LD from product pages.*

## Jak to działa

1. W `config.toml` wpisujesz adresy stron produktów, które chcesz śledzić.
2. `koszyk sprawdz` pobiera strony i odczytuje cenę z danych strukturalnych
   [schema.org](https://schema.org/Offer) (JSON-LD), które sklepy publikują dla
   wyszukiwarek. To stabilniejsze niż czytanie wyglądu strony i działa w wielu
   sklepach bez osobnego kodu.
3. `koszyk raport` pokazuje obniżki: względem ceny regularnej podanej przez sklep
   albo względem mediany wcześniejszych pomiarów.

## Wymagania

Python 3.11+. Bez zewnętrznych bibliotek.

## Szybki start

```bash
git clone <adres-repo> && cd koszyk
cp config.example.toml config.toml   # wpisz swoje produkty
python -m koszyk sprawdz
python -m koszyk raport
```

Przykładowy raport:

```
-23.1%  Kawa ziarnista 1 kg [Sklep A]
      49,99 zł (było 64,99 zł, wg: cena regularna, do 2026-12-15)
      https://sklep.example/produkt/kawa-ziarnista-1kg
```

### Polecenia

| Polecenie | Co robi |
|---|---|
| `python -m koszyk sprawdz [-k KATEGORIA]` | pobiera ceny i zapisuje je w bazie |
| `python -m koszyk raport [-k KATEGORIA] [--prog 15] [--json]` | lista obniżek |
| `python -m koszyk gazetki [-s FRAZA] [--sklep NAZWA] [--z-bazy] [--json]` | oferty tygodnia sieci pasujące do szukanych fraz |
| `python -m koszyk historia URL` | historia cen jednego produktu |

### Gazetki

W sekcji `[[gazetki]]` w `config.toml` wpisujesz strony, na których sieci pokazują
ofertę tygodnia jako listę produktów. `gazetki` pobiera je, odczytuje produkty
z danych zapisanych w stronie (JSON-LD, `application/json`, `window.X = {...}`)
i pokazuje te, które pasują do fraz z `szukaj` w configu albo z opcji `-s`:

```bash
python -m koszyk gazetki                       # frazy z configu
python -m koszyk gazetki -s "wódk*" -s gin     # własne frazy
python -m koszyk gazetki --z-bazy -s piwo      # bez pobierania, z ostatniego zapisu
```

```
49,99 zł (było 64,99 zł, -23,1%)       Lidl       Gin London Dry 0,7 l  2026-12-11 – 2026-12-24
24,99 zł (było 29,99 zł, -16,7%)       Biedronka  Wódka Czysta 0,5 l  … – 2026-12-14
```

Promocje, które już się skończyły, są pomijane. Każde pobranie zostaje w bazie,
więc ceny z kolejnych tygodni można później porównać.

Parser `promo` jest ogólny. Jeśli przy jakiejś sieci pojawia się „brak cen na stronie”,
strona ładuje produkty dopiero przez JavaScript i ta sieć potrzebuje własnego parsera.

**Alkohol:** polskie prawo zakazuje reklamy i promocji napojów alkoholowych poza piwem,
więc w gazetkach publikowanych w internecie wina i mocnych alkoholi zwykle nie ma.
Oferty na nie bywają tylko w katalogach dostępnych w sklepach stacjonarnych.

### Uruchamianie codziennie

Linux / macOS (cron, codziennie o 7:15):

```
15 7 * * * cd /sciezka/do/koszyk && python3 -m koszyk sprawdz && python3 -m koszyk raport > raport.txt
```

Windows: Harmonogram zadań → nowe zadanie → `python -m koszyk sprawdz`.

## Dodawanie sklepu bez JSON-LD

Jeśli `sprawdz` wypisuje „brak cen na stronie”, sklep nie publikuje danych
schema.org. Dodaj moduł w `koszyk/parsers/` z funkcją `parse(html, url) -> list[Offer]`,
zarejestruj go w `koszyk/parsers/__init__.py` i ustaw `parser = "nazwa"` przy produkcie.

## Zasady korzystania

- **Narzędzie do użytku prywatnego.** Repozytorium zawiera tylko kod. Nie publikuj
  zebranych danych (baza i raporty są w `.gitignore`).
- **Szanuj sklepy.** Narzędzie przestrzega `robots.txt` i robi przerwę między
  zapytaniami do tego samego serwisu. Nie zmniejszaj opóźnienia, nie odpytuj stron
  częściej niż raz dziennie i sprawdź regulamin serwisu, z którego korzystasz.
- Za sposób użycia odpowiada użytkownik.

## Testy

```bash
python -m unittest discover -s tests
```

## Licencja

MIT
