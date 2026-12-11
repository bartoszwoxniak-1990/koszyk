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
| `python -m koszyk historia URL` | historia cen jednego produktu |

### Uruchamianie codziennie

Linux / macOS (cron, codziennie o 7:15):

```
15 7 * * * cd /sciezka/do/koszyk && python3 -m koszyk sprawdz && python3 -m koszyk raport > raport.txt
```

Windows: Harmonogram zadań → nowe zadanie → `python -m koszyk sprawdz`.

## Dodawanie sklepu bez JSON-LD

Jeśli `sprawdz` wypisuje „brak ceny na stronie”, sklep nie publikuje danych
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
