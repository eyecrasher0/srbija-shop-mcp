# srbija-shop-mcp

MCP server i lokalni REST API: AI asistent pretražuje srpske prodavnice i oglase umesto vas.

| Sajt | id | Šta prodaje | Cena i sortiranje |
|---|---|---|---|
| KupujemProdajem | `kupujemprodajem` | oglasi, novo i polovno | ceo sajt |
| Ananas | `ananas` | marketplace, sve kategorije | pročitane strane (do 5) |
| Tehnomedia | `tehnomedia` | bela tehnika, TV, telefoni | ceo sajt |
| PC Practic | `pcpractic` | računari i oprema | ceo sajt |
| Uspon | `uspon` | računari i tehnika | pročitane strane (do 5) |

| Gigatron, ePonuda, Idealno | `gigatron`, `eponuda`, `idealno` | tehnika, poređenje cena | preko pregledača, pročitane strane (do 5), eksperimentalno |

Sajtovi koji (decembar 2026) nisu podržani:

- **BCGroup, Lilly**: blokiraju automatske zahteve.
- **Tehnomanija**: pravila zabranjuju programe za preuzimanje sadržaja.
- **Shoppster, WinWin, ComTrade Shop, Maxi, Benu, dm, JYSK, Decathlon, Limundo, Kupindo**: robots.txt zatvara pretragu.
- **Cenoteka**: pravila sajta zabranjuju skripte. **Halo oglasi**: pravila zabranjuju preuzimanje sadržaja.
- **Dr Techno**: rezultati se učitavaju tek u pregledaču.

Nezvaničan projekat, nije povezan sa navedenim sajtovima.

## Instalacija

Potreban je Python 3.11+.

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

### MCP (Claude Code)

```bash
claude mcp add --scope user srbija-shop -- "$PWD/.venv/bin/srbija-shop-mcp"
```

Alati: `list_shops`, `search_items`, `search_all_shops`, `get_item`.
Primer: „Nađi polovan iPhone 13 u Nišu do 250 evra“.

### Proširenje za Gigatron, ePonuda i Idealno

Ovi sajtovi puštaju samo prave pregledače. Zato MCP otvori karticu u vašem pregledaču, vi po potrebi
potvrdite da ste čovek, a proširenje pošalje proizvode sa te stranice nazad na ovaj računar.

- **Firefox:** `about:debugging#/runtime/this-firefox` → „Load Temporary Add-on“ → `extension/manifest.json`.
  Važi do gašenja Firefoxa; za trajnu instalaciju otvorite potpisani `.xpi`. Potreban je Firefox 140+.
  Fajl za potpisivanje na addons.mozilla.org pravi `python3 scripts/build_extension.py`.
- **Chrome, Brave, Edge:** `chrome://extensions` → „Developer mode“ → „Load unpacked“ → folder `extension`.

Ako proširenje nije u podrazumevanom pregledaču, podesite npr. `SRBIJA_SHOP_BROWSER=firefox`.

Proširenje radi samo u karticama koje je otvorio MCP, ne čita kolačiće ni lozinke i ne rešava captcha.
Jedan zahtev otvara jednu karticu i u njoj čita najviše 5 strana (`max_pages`); `search_all_shops` ih ne otvara.

### REST API

```bash
.venv/bin/srbija-shop-api   # http://127.0.0.1:8787/docs
```

- `GET /shops`
- `GET /search?query=samsung+ssd&limit=5` (sve prodavnice odjednom)
- `GET /shops/kupujemprodajem/search?query=iphone+13&price_to=300&currency=eur&city=Niš&sort=price_asc`
- `GET /shops/kupujemprodajem/items/{id}`

Port se menja preko `SRBIJA_SHOP_PORT`. API sluša samo na ovom računaru.

## Pravila korišćenja

- Samo čitanje: nema prijave, poruka ni postavljanja oglasa.
- Najviše jedan zahtev na 1,5 s po sajtu, keš 5 minuta samo u memoriji, bez baze.
- Koristi samo javne stranice; `/api/` je zatvoren u robots.txt sajta i ne koristi se.
- Ime prodavca i telefon se ne vraćaju; brojevi u tekstu oglasa se skrivaju koliko je moguće.
- **Pravila KupujemProdajem (tačka 11) zabranjuju neovlašćeno kopiranje i skrejpovanje sadržaja.**
  Za javni servis ili masovno preuzimanje potrebna je njihova dozvola.
- Ananas zabranjuje javno i komercijalno korišćenje sadržaja bez pisane saglasnosti; projekat je za ličnu upotrebu.

## Nova prodavnica

Za običnu prodavnicu nasledite `WebShop` iz `providers/webshops.py`, inače napravite klasu po `providers/base.py`, pa je dodajte u `providers/__init__.py`. MCP i API je odmah vide.

## Testovi

```bash
.venv/bin/pytest
```
