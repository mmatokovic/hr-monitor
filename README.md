# HR Monitor

[![HR Monitor](https://github.com/mmatokovic/hr-monitor/actions/workflows/scrape.yml/badge.svg)](https://github.com/mmatokovic/hr-monitor/actions/workflows/scrape.yml)

Pet neovisnih monitora, zajednički pregled i obavijesti preko ntfy. U direktoriju [data](data) nalazi se posljednje uspješno stanje svakog monitora. Git čuva ranije verzije. Klikni na naziv monitora za podatke.

| Monitor | Što prati | Planirana provjera |
| --- | --- | --- |
| [Letovi](data/letovi.json) | [Putujmo jeftino](https://putujmojeftino.com/wp-json/wp/v2/posts?per_page=36&_fields=title,link,date_gmt) i [Putoholičari](https://putoholicari.net.hr/wp-json/wp/v2/posts?per_page=10&_fields=title,link,date_gmt), polasci iz Zagreba, Zadra i Splita | Svaka 4 sata |
| [Državni poticaji](data/poticaji.json) | [FZOEU](https://www.fzoeu.hr/hr/nacionalni-javni-pozivi-i-natjecaji/1367) i [mjere HZZ-a](https://mjere.hzz.hr/), uključujući promjene statusa poziva Fonda | Svaka 2 sata |
| [Fuš u Zagrebu](https://mmatokovic.github.io/hr-monitor/#fus) | Montaža i popravak namještaja, sitni popravci, čišćenje, šetnje pasa i instrukcije u Zagrebu, Novom Zagrebu i Sesvetama | Svaka 2 sata |
| [Promet](data/promet.json) | [Grad Zagreb, zatvaranja prometnica](https://data.zagreb.hr/hr/dataset/prometnice), početak, očekivani kraj i lokacija | Svakih 30 minuta |
| [Carinske prodaje](data/carina.json) | [Carinska uprava](https://carina.gov.hr/pristup-informacijama/nabava-prodaje-i-oglasi/javna-prodaja/2735), PCU Zagreb, Rijeka, Osijek i Split te usmene javne dražbe | Svakih 6 sati |

## Fuš u Zagrebu

Pokreni `python -m hr_monitor run fus --dry-run` za provjeru bez slanja obavijesti. Monitor bez ključa čita javne preglede upita. Kontakt s naručiteljem može tražiti prijavu ili uvjete za izvođače.

- [eMajstor](https://www.emajstor.hr/imenik/brzi_popravci#projectsContainer) prikazuje zadnje projekte za kućne majstore, montažu namještaja, popravak namještaja i čišćenje. Poveznica otvara popis u odgovarajućoj kategoriji. Potraži naslov iz obavijesti.
- [PraviMajstor](https://pravimajstor.hr/potraznja) vodi na pojedinačne upite odabrane po ključnim riječima.
- [Siterice](https://www.siterice.hr/zelim-biti-siterica/18979-zagreb) prikazuju nedavne datirane upite za čišćenje, šetnje pasa i instrukcije. Otvori poveznicu nakon prijave.

Prikaz obuhvaća upite stare do sedam dana (`max_age_days`). Relativni datumi su približni. ntfy javlja samo upite u kojima prepoznamo vikend, večer ili početak od 15 h nadalje. Bez jasnog termina upit ostaje na stranici pod „Za dogovor“. Oznaka „popodne“ sama nije dovoljna za obavijest. Prepoznavanje iz kratkih opisa može pogriješiti.

Na vrhu su upiti s odgovarajućim terminom. Unutar skupine zahtjevniji radovi idu na kraj, a prednost imaju više izričito navedene satnice, zatim vjerojatno lakši i noviji zadaci. Procjena se temelji na ključnim riječima i površini. Iznos bez jedinice vremena ne računamo kao satnicu. Provjeri termin, cijenu i dostupnost s naručiteljem. Javni pregledi prikazuju samo dio potražnje. Monitor ne šalje prijave i ne sprema opise naručitelja. Pri grešci na jednoj stranici čuva njezine prethodne upite do isteka i provjerava ostale.

## Letovi bez registracije

Monitor čita javni WordPress REST API dvaju portala. Ako API ne odgovori ispravno, koristi RSS tog portala. Ako ni RSS ne uspije, zadržava zadnje poznate objave tog izvora i prijavljuje upozorenje u Actions.

Polazište, vrsta ponude i cijena prepoznaju se iz naslova. Oznaka do 100 € vrijedi za najave povratnih karata s jednim navedenim iznosom i bez naznake smještaja. Iznos u `highlight_eur` možeš promijeniti. Druge objave ostaju vidljive. Datum je datum objave. Cijenu, prtljagu, rokove i dostupnost provjeri na izvoru.

## Kako čitati podatke

- Poticaji obuhvaćaju dva izvora. HZZ prikazuje mjere i kad prijave nisu otvorene. Kod Fonda datum označava otvaranje. Za prodaje provjeri krajnji rok i uvjete u službenom pozivu.
- Zatvaranja su snimke dostupnih podataka u lokalnom vremenu. Nestanak s popisa nije potvrda prohodnosti. Izvor je Grad Zagreb, [Otvorena dozvola](https://data.gov.hr/otvorena-dozvola). Koordinate vode na OpenStreetMap.
- Početna snimka ne šalje obavijesti. Sljedeće provjere prijavljuju nove i izmijenjene zapise te uklanjanje prometnih ograničenja s popisa. Povratak prethodno uklonjene objave može proizvesti novu obavijest. Brojevi na sučelju označavaju zapise u izvoru. Vrijeme zadnje promjene ne mijenja se kad nema razlika.

## GitHub Actions

[Run workflow](https://github.com/mmatokovic/hr-monitor/actions/workflows/scrape.yml) pokreće sve monitore ili jedan po izboru na grani main. Raspored je u UTC-u. GitHub može kasniti. Uskladi cron izraze u [workflowu](.github/workflows/scrape.yml) i [konfiguraciji](config/monitors.toml). Test provjerava podudaranje. U konfiguraciji odaberi polazišta i dijelove naziva ulica. Konfiguracija i rezultati u javnom repozitoriju su javni.

1. Za obavijesti dodaj [Actions secret](https://github.com/mmatokovic/hr-monitor/settings/secrets/actions/new) s imenom `NTFY_TOPIC` i nasumičnim nazivom teme na ntfy.sh. Pretplati se na tu temu u aplikaciji. Za odvojene kanale postavi `NTFY_LETOVI`, `NTFY_POTICAJI`, `NTFY_FUS`, `NTFY_PROMET` ili `NTFY_CARINA`. Pojedinačni secret ima prednost. Bez teme provjere i arhiviranje rade bez slanja poruka. Nemoj objavljivati temu u kodu.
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
