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

- Python 3
- Python-paketit:
  - `requests`
  - `beautifulsoup4`

Asenna riippuvuudet esimerkiksi:

```powershell
python -m pip install requests beautifulsoup4
```

## Käyttö

Aja skripti oletusasetuksilla:

```powershell
python laske_kanssajuoksijat.py
```

Oletuksena kohdejuoksija on Veikko Punkka ja käyttöön otetaan enintään 5 arkistosivua.

### Lisävaihtoehdot

```text
-n, --max-sivut N       Käydä enintään N arkistosivua läpi
--kaikki-sivut          Käy läpi kaikki navigaatiossa ilmoitetut arkistosivut
--paivita-valimuisti    Ohita välimuisti ja lataa sivut uudelleen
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

## Tulostiedostot

Ilman `--nimi-tunniste`-asetusta skripti luo:

| Tiedosto | Sisältö |
| --- | --- |
| `top10_kanssajuoksijat.csv` | Kohdejuoksijan 10 yleisintä kanssajuoksijaa |
| `top10_kisat.csv` | 10 kisaa, joissa oli eniten vertailtavia juoksijoita |
| `monimaraton_sivut.csv` | Mahdolliset monimaraton- tai moniosakisasivut |

Nimetty ajon tunniste luo vastaavat nimetyt tiedostot, esimerkiksi:

```text
top10_kanssajuoksijat_petri_juuti.csv
top10_kisat_petri_juuti.csv
monimaraton_sivut_petri_juuti.csv
```

Top 10 -tiedostot käyttävät puolipistettä erotinmerkkinä ja UTF-8 BOM -koodausta.

## Välimuisti ja poikkeukset

`hae_sivu_html` käyttää `sivu_valimuisti.json`-tiedostoa ladattujen HTML-sivujen välimuistina.
Sivu tallennetaan välimuistiin verkosta ladattaessa. Välimuistissa olevia sivuja ei ladata uudelleen,
ellei `--paivita-valimuisti` anneta.

`monimaraton_poikkeukset.json` sisältää URL-kohtaisia jäsennykseen käytettäviä poikkeussääntöjä
epätavallisille tulossivuille, kuten usean päivän tai kellonaikaisen osion sisältäville sivuille.

Koska välimuisti ja debug-, tulos- ja lokitiedostot ovat ajon tuotoksia, ne on määritetty
`.gitignore`-tiedostossa ohitettaviksi versionhallinnassa.
