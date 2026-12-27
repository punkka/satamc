# Juoksija.fi kanssajuoksija-analyysi

Tämä Python-skripti lukee Juoksija.fi:n tulosarkiston ja selvittää, kuinka usein valittu juoksija
esiintyy tuloksissa samoissa kisoissa muiden 100 mc -listalle kuuluvien juoksijoiden kanssa.

Skripti:

- lukee juoksijoiden nimet tiedostosta `100mcLista.csv`
- selaa Juoksija.fi:n tulosarkistosivuja
- etsii kohdejuoksijan osumat yksittäisiltä tulossivuilta
- laskee kohdejuoksijan TOP 10 kanssajuoksijat
- luettelee TOP 10 kisat, joissa oli eniten samoja juoksijoita
- tunnistaa mahdollisia monimaraton- tai moniosakisasivuja
- tallentaa ladatut sivut välimuistiin, jotta toistuvat ajot ovat nopeampia

## Vaatimukset

- Python 3.9 tai uudempi
- `requests`
- `beautifulsoup4`

## Rakenne

- `laske_kanssajuoksijat.py` — komentorivin käynnistys ja analyysin työnkulun orkestrointi
- `satamc_cli.py` — komentoriviargumenttien käsittely
- `satamc_cache.py` — HTTP-pyynnöt, välimuisti ja poikkeusasetusten lataus
- `satamc_scraping.py` — arkiston navigointi ja kisalinkkien keruu
- `satamc_parsing.py` — tulossivujen HTML-, osio-, nimi- ja päivämääräjäsennys
- `satamc_models.py` — nimetyt juoksija-, osio-, kisatulos- ja lokitietueet
- `satamc_ranking.py` — Top 10 -järjestäminen
- `satamc_output.py` — syötejuoksijoiden luku ja CSV-tulosteiden kirjoitus
- `satamc_html_output.py` — yhdistettyjen ja erillisten HTML-raporttien kirjoitus
- `update_100mc_lista.py` — 100mc-listan päivitys Satamc:n julkaisemasta taulukosta

## Asennus

Suorita järjestelmän Python-asennus käyttöjärjestelmäsi ohjeilla. Linuxissa pakettien nimet
vaihtelevat jakelun mukaan. Esimerkkejä:

**Ubuntu ja Debian**

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip
```

**Fedora**

```bash
sudo dnf install python3 python3-pip
```

**Arch Linux**

```bash
sudo pacman -S python python-pip
```

**openSUSE**

```bash
sudo zypper install python3 python3-pip
```

**macOS**

Asenna Python 3 esimerkiksi [Homebrew'lla](https://brew.sh/):

```bash
brew install python
```

Voit myös asentaa Pythonin [virallisesta macOS-asennuspaketista](https://www.python.org/downloads/macos/).

Siirry projektin juurikansioon ja luo virtuaaliympäristö. Linuxissa ja macOS:ssa:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
```

Windows PowerShellissä:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Asenna riippuvuudet aina virtuaaliympäristöön. Joissakin Linux-jakeluissa järjestelmän Python ei
salli pakettien asentamista suoraan `pip`-komennolla; virtuaaliympäristö välttää tämän ongelman.

Seuraavissa komennoissa käytetään `python`-komentoa. Linuxissa ja macOS:ssa käytä sen sijaan
`python3`-komentoa.

Tarkista asetukset ennen ajon alkamista:

```powershell
python laske_kanssajuoksijat.py --help
```

## Käyttö

Aja skripti oletusasetuksilla projektin juurikansiosta:

```powershell
python laske_kanssajuoksijat.py
```

## Testit

Testit käyttävät Pythonin standardikirjaston `unittest`-testirunkoa. Aja koko
offline-testikokonaisuus projektin juuresta (Linuxissa ja macOS:ssa käytä `python3`-komentoa):

```powershell
python -m unittest discover -v
```

Verkkopyynnöt testataan mockeilla, joten testit eivät lataa Juoksija.fi:stä sivuja.

Oletuksena kohdejuoksija on Veikko Punkka ja käyttöön otetaan enintään 5 arkistosivua.

### Lisävaihtoehdot

```text
-n, --max-sivut N       Käydä enintään N arkistosivua läpi
--kaikki-sivut          Käy läpi kaikki navigaatiossa ilmoitetut arkistosivut
--paivita-valimuisti    Ohita välimuisti ja lataa sivut uudelleen
--valimuistin-max-paivaa N  Uudelleenlataa N päivää vanhemmat välimuistisivut
--etunimi ETUNIMI       Valitse kohdejuoksijan etunimi
--sukunimi SUKUNIMI     Valitse kohdejuoksijan sukunimi
--nimi-tunniste         Lisää kohdejuoksijan nimi tulostiedostojen nimiin
--debug-poikkeukset     Tulosta poikkeussivujen osioiden ja osumien tiedot
--debug-tekstit         Tulosta poikkeustilan osioiden koko teksti
```

Esimerkkejä:

```powershell
# Käy läpi 10 arkistosivua
python laske_kanssajuoksijat.py --max-sivut 10

# Käy läpi kaikki arkistosivut
python laske_kanssajuoksijat.py --kaikki-sivut

# Laske tulokset toiselle juoksijalle
python laske_kanssajuoksijat.py --etunimi Petri --sukunimi "Juuti" --nimi-tunniste

# Päivitä välimuisti ja tulosta poikkeussivujen debug-tiedot
python laske_kanssajuoksijat.py --paivita-valimuisti --debug-poikkeukset --debug-tekstit
```

## Syötetiedosto

`100mcLista.csv` sisältää vertailtavat juoksijat. Skripti lukee nimet sarakkeista C ja D.

Tiedoston koodaus tunnistetaan automaattisesti UTF-8-, Windows-1252- ja Latin-1-muodoista.
CSV-erotin tunnistetaan puolipisteen ja pilkun perusteella.
`100mcLista.csv` on 100 Marathon Club Finland ry:n omaisuutta, eikä MIT-lisenssi kata tätä tiedostoa.

`update_100mc_lista.py` hakee uusimman listan Satamc:n verkkosivuston linkittämästä julkisesta
100+ maratonin taulukosta ja tallentaa sen skriptin vieressä olevaan `100mcLista.csv`-tiedostoon.
Aja komennot projektin juurikansiosta; tarvitset verkkoyhteyden. Suorita ensin kuiva-ajo, joka
lataa ja tarkistaa datan muuttamatta paikallista tiedostoa.

Windows PowerShellissä:

```powershell
python update_100mc_lista.py --dry-run
```

Linuxissa ja macOS:ssa:

```bash
python3 update_100mc_lista.py --dry-run
```

Kun kuiva-ajo onnistuu, tee varsinainen päivitys samalla komennolla poistamalla `--dry-run`.
Esimerkiksi PowerShellissä:

```powershell
python update_100mc_lista.py
```

Linuxissa ja macOS:ssa:

```bash
python3 update_100mc_lista.py
```

Päivitys korvaa paikallisen CSV-tiedoston vasta, kun lataus, otsikkorivi ja juoksijatiedot on
validoitu. Tiedosto kirjoitetaan atomisesti, joten epäonnistunut lataus tai virheellinen vastaus
ei korvaa aiempaa listaa.

## Tulostiedostot

Tulostiedostot tallennetaan skriptin kansioon. Ilman `--nimi-tunniste`-asetusta skripti luo:

| Tiedosto | Sisältö |
| --- | --- |
| `top10_kanssajuoksijat.csv` | Kohdejuoksijan 10 yleisintä kanssajuoksijaa |
| `top10_kisat.csv` | 10 kisaa, joissa oli eniten vertailtavia juoksijoita |
| `monimaraton_sivut.csv` | Mahdolliset monimaraton- tai moniosakisasivut (vain, jos sivuja löytyy) |
| `raportti.html` | Yhdistetty raportti kaikista tuloksista |
| `top10_kanssajuoksijat.html` | Erillinen kanssajuoksijoiden HTML-sivu |
| `top10_kisat.html` | Erillinen kisojen HTML-sivu |
| `monimaraton_sivut.html` | Erillinen monimaraton-sivu (vain, jos sivuja löytyy) |

Nimetty ajon tunniste luo vastaavat nimetyt tiedostot, esimerkiksi:

```text
top10_kanssajuoksijat_petri_juuti.csv
top10_kisat_petri_juuti.csv
monimaraton_sivut_petri_juuti.csv
raportti_petri_juuti.html
top10_kanssajuoksijat_petri_juuti.html
top10_kisat_petri_juuti.html
monimaraton_sivut_petri_juuti.html
```

HTML-sivut ovat itsenäisiä tiedostoja, käyttävät sisäistä muotoilua eivätkä tarvitse verkkoyhteyttä.
Top 10 -CSV-tiedostot käyttävät puolipistettä erotinmerkkinä ja UTF-8 BOM -koodausta.
Juoksijat järjestetään yhteisten kisojen määrän mukaan laskevasti. Saman määrän saaneet jakavat
sijoituksen; nimet näytetään tasatilanteessa aakkosjärjestyksessä, joka ei vaikuta sijoitukseen.
Sijoitus noudattaa kilpailusijoitusta: esimerkiksi 4, 4, 6 (sijaa 5 ei näytetä).

Esimerkki kanssajuoksijoista:

```csv
Sija;Nimi;Yhteiset kisat
1;Petri S. Juuti;195
2;Jaana Lehtinen;178
3;Pauli Kuosmanen;177
```

Esimerkki kisatiedostosta:

```csv
Sija;Kisa;Kanssajuoksijoita;URL
1;Helsinki City Running Day – Helsinki 18.5.2019;77;https://juoksija.fi/tulokset-kisat/helsinki-city-running-day-helsinki-18-5-2019/
```

## Välimuisti ja poikkeukset

`fetch_page` käyttää `sivu_valimuisti.json`-tiedostoa ladattujen HTML-sivujen välimuistina.
Sivu tallennetaan välimuistiin verkosta ladattaessa. Välimuistissa olevia sivuja ei ladata uudelleen,
ellei `--paivita-valimuisti` anneta.
Oletuksena yli 30 vuorokautta vanhat välimuistisivut ladataan uudelleen.
Vaihtoehdolla `--valimuistin-max-paivaa 0` vanhenemista ei oteta käyttöön.

`monimaraton_poikkeukset.json` sisältää URL-kohtaisia jäsennykseen käytettäviä poikkeussääntöjä
epätavallisille tulossivuille, kuten usean päivän tai kellonaikaisen osion sisältäville sivuille.

Poikkeustiedoston muoto on:

```json
{
  "https://juoksija.fi/tulokset-kisat/esimerkkikisa/": {
    "tila": "paivamaaraotsikot"
  }
}
```

Tuetut tilat ovat:

- `paivamaaraotsikot` — tulokset on jaettu viikonpäivä- tai pp.kk.vvvv-otsikoilla
- `pvm_klo` — tulokset on jaettu pp.kk.vvvv klo hh-otsikoilla

Tuntematon tai puuttuva tila ohitetaan oletusjäsennyksellä. URL-osoite normalisoidaan ennen hakua.

Koska välimuisti ja debug-, tulos- ja lokitiedostot ovat ajon tuotoksia, ne on määritetty
`.gitignore`-tiedostossa ohitettaviksi versionhallinnassa.

## Ongelmien selvittäminen

- Jos nimet eivät tunnistu CSV-tiedostosta, tarkista että etunimi ja sukunimi ovat sarakkeissa C ja D.
- Jos ajon aloitus pysähtyy heti, varmista että `100mcLista.csv` on saman kansion juuritasolla kuin skripti.
- Jos verkosta lataaminen epäonnistuu, kokeile pienempää `--max-sivut`-arvoa tai suorita ajon alku
  uudelleen välimuistia käyttäen.
- Jos tulosta koskeva HTML-rakenne on poikkeava, aja `--debug-poikkeukset --debug-tekstit` ja tarkista
  osioiden jakautuminen.
- Isolla `--kaikki-sivut`-ajolla voi olla erittäin pitkä runtime. Aloita pienemmällä sivumäärällä.

## Lisenssi

Tämän tietovaraston alkuperäinen lähdekoodi ja dokumentaatio ovat MIT-lisensoituja.
`100mcLista.csv` ja muu kolmannen osapuolen sisältö eivät kuulu lisenssin piiriin.
Katso tarkemmat ehdot [LICENSE-tiedostosta](LICENSE).
