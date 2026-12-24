# HR Monitor

[![HR Monitor](https://github.com/mmatokovic/hr-monitor/actions/workflows/scrape.yml/badge.svg)](https://github.com/mmatokovic/hr-monitor/actions/workflows/scrape.yml)

Četiri neovisna monitora, zajednički pregled i obavijesti preko ntfy. U direktoriju [data](data) nalazi se posljednje uspješno stanje svakog monitora. Git čuva ranije verzije. Klikni na naziv monitora za podatke.

| Monitor | Što prati | Planirana provjera |
| --- | --- | --- |
| [Letovi](data/letovi.json) | [Putujmo jeftino](https://putujmojeftino.com/feed/) i [Putoholičari](https://putoholicari.net.hr/feed/), polasci iz Zagreba, Zadra i Splita | Svaka 4 sata |
| [Državni poticaji](data/poticaji.json) | [FZOEU](https://www.fzoeu.hr/hr/nacionalni-javni-pozivi-i-natjecaji/1367) i [mjere HZZ-a](https://mjere.hzz.hr/), uključujući promjene statusa poziva Fonda | Svaka 2 sata |
| [Promet](data/promet.json) | [Grad Zagreb, zatvaranja prometnica](https://data.zagreb.hr/hr/dataset/prometnice), početak, očekivani kraj i lokacija | Svakih 30 minuta |
| [Carinske prodaje](data/carina.json) | [Carinska uprava](https://carina.gov.hr/pristup-informacijama/nabava-prodaje-i-oglasi/javna-prodaja/2735), PCU Zagreb, Rijeka, Osijek i Split te usmene javne dražbe | Svakih 6 sati |

## Povratne karte

Za iznose u eurima dodaj [Actions secret](https://github.com/mmatokovic/hr-monitor/settings/secrets/actions/new) `TRAVELPAYOUTS_TOKEN` iz [Travelpayouts profila](https://app.travelpayouts.com/). Na platformi poveži program Aviasales. Zatim odaberi **Run workflow → letovi** ili pričekaj sljedeću provjeru. Ključ se šalje samo API-ju u zaglavlju. Bez ključa ostaju dostupni RSS izvori.

- [Aviasales Data API](https://support.travelpayouts.com/hc/en-us/articles/203956163-Aviasales-Data-API) daje okvirne cijene iz ranijih pretraga. Pokrivenost ovisi o tržištu i prometu na ruti. Za polaske iz ZAG, ZAD i SPU tražimo povratne karte bez presjedanja u oba smjera, do 100 € po osobi i 2–7 noći. Polazak mora biti od sutra do šest mjeseci unaprijed. Pragovi su u odjeljku `letovi.fares`.
- Za isti par aerodroma i datume spremamo najnižu pronađenu cijenu. Usporedba s prethodnom snimkom prijavljuje nove ponude i padove cijena. Poveznica otvara pretragu za jednu osobu. Prije kupnje provjeri konačnu cijenu i dostupnost.
- Kad izvor nije dostupan, monitor zapisuje upozorenje u Actions i zadržava zadnje poznate ponude tog izvora. Ostali izvori i dalje rade. Datum uz ponudu Aviasalesa je datum polaska. Pragovi za aviokarte ne primjenjuju se na objave s portala.

## Kako čitati podatke

- Dodatne putne ponude preuzimaju se iz RSS naslova. Prepoznavanje polazišta i paketa sa smještajem ovisi o naslovu. Datum označava objavu. Provjeri cijenu, putnike, prtljagu i dostupnost na izvoru.
- Poticaji obuhvaćaju dva izvora. HZZ prikazuje mjere i kad prijave nisu otvorene. Kod Fonda datum označava otvaranje. Za prodaje provjeri krajnji rok i uvjete u službenom pozivu.
- Zatvaranja su snimke dostupnih podataka u lokalnom vremenu. Nestanak s popisa nije potvrda prohodnosti. Izvor je Grad Zagreb, [Otvorena dozvola](https://data.gov.hr/otvorena-dozvola). Koordinate vode na OpenStreetMap.
- Početna snimka ne šalje obavijesti. Sljedeće provjere prijavljuju nove i izmijenjene zapise te uklanjanje prometnih ograničenja s popisa. Povratak prethodno uklonjene objave može proizvesti novu obavijest. Brojevi na sučelju označavaju zapise u izvoru. Vrijeme zadnje promjene ne mijenja se kad nema razlika.

## GitHub Actions

[Run workflow](https://github.com/mmatokovic/hr-monitor/actions/workflows/scrape.yml) pokreće sve monitore ili jedan po izboru na grani main. Raspored je u UTC-u. GitHub može kasniti. Uskladi cron izraze u [workflowu](.github/workflows/scrape.yml) i [konfiguraciji](config/monitors.toml). Test provjerava podudaranje. U konfiguraciji odaberi polazišta i dijelove naziva ulica. Konfiguracija i rezultati u javnom repozitoriju su javni.

1. Za obavijesti dodaj [Actions secret](https://github.com/mmatokovic/hr-monitor/settings/secrets/actions/new) s imenom `NTFY_TOPIC` i nasumičnim nazivom teme na ntfy.sh. Pretplati se na tu temu u aplikaciji. Za odvojene kanale postavi `NTFY_LETOVI`, `NTFY_POTICAJI`, `NTFY_PROMET` ili `NTFY_CARINA`. Pojedinačni secret ima prednost. Bez teme provjere i arhiviranje rade bez slanja poruka. Nemoj objavljivati temu u kodu.
2. Za web odaberi GitHub Actions kao izvor u [Pages](https://github.com/mmatokovic/hr-monitor/settings/pages), dodaj Actions **variable** `ENABLE_PAGES` s vrijednošću `true` i pokreni workflow. Objavljuju se samo web datoteke i JSON snimke.
3. Workflow treba pravo pisanja na main. Promjene uspješnih monitora sprema jednim commitom. Neuspjeli monitor zadržava staru snimku i označava izvršavanje neuspješnim. Obavijesti sadrže do pet primjera i ukupan broj izmjena. Nakon prekida mreže ili neuspjelog Git pusha moguća je ponovljena obavijest.

## Lokalno pokretanje

Python 3.11+ s vremenskom zonom Europe/Zagreb. Pokreni iz korijena projekta.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -m unittest discover -s tests
python -m hr_monitor run --all --dry-run
python -m hr_monitor run promet
python -m http.server 8000 --bind 127.0.0.1
```

Otvori [lokalni pregled](http://127.0.0.1:8000/web/). Opcija `--dry-run` dohvaća podatke bez pisanja i bez slanja poruka. Za rad na kodu koristi `python -m pip install -e .`.
