# srbija-shop-mcp

MCP server i lokalni REST API: AI asistent pretražuje srpske prodavnice i oglase umesto vas.

| Sajt | id | Šta prodaje | Cena i sortiranje |
|---|---|---|---|
| KupujemProdajem | `kupujemprodajem` | oglasi, novo i polovno | ceo sajt |
| Ananas | `ananas` | marketplace, sve kategorije | pročitane strane (do 5) |
| Tehnomedia | `tehnomedia` | bela tehnika, TV, telefoni | ceo sajt |
| PC Practic | `pcpractic` | računari i oprema | ceo sajt |
| Uspon | `uspon` | računari i tehnika | pročitane strane (do 5) |
| Polovni automobili | `polovniautomobili` | automobili: marka, model, godište, kilometraža, snaga… | ceo sajt, cene u evrima |
| 4zida | `4zida` | stanovi, kuće, placevi, lokali, garaže: prodaja i izdavanje | ceo sajt, cene u evrima |
| Gigatron, ePonuda, Idealno | `gigatron`, `eponuda`, `idealno` | tehnika, poređenje cena | preko pregledača, pročitane strane (do 5), eksperimentalno |

Sajtovi koji (decembar 2026) nisu podržani:

- **BCGroup, Lilly**: blokiraju automatske zahteve.
- **Tehnomanija**: pravila zabranjuju programe za preuzimanje sadržaja.
- **Shoppster, WinWin, ComTrade Shop, Maxi, Benu, dm, JYSK, Decathlon, Limundo, Kupindo**: robots.txt zatvara pretragu.
- **Cenoteka**: pravila sajta zabranjuju skripte. **Halo oglasi**: pravila zabranjuju preuzimanje sadržaja.
- **Dr Techno**: rezultati se učitavaju tek u pregledaču.

Nezvaničan projekat, nije povezan sa navedenim sajtovima.

Na primer: „Nađi Golf 7 dizel od 2015. do 10.000 evra“ ili „Dvosoban stan za izdavanje na Vračaru do 700 evra“.

## Najlakše: pošaljite link svom AI asistentu

Asistentu koji ima pristup terminalu (Claude Code, Codex, Cursor…) napišite:

> Podesi mi ovo i nađi polovan iPhone 13 u Nišu do 250 evra: https://github.com/eyecrasher0/srbija-shop-mcp

Uputstvo za njega je u [AGENTS.md](AGENTS.md). Asistent bez terminala (običan čat na sajtu) ne može sam da pretražuje.

## Instalacija

Python ne treba instalirati posebno.

**Claude Desktop:** preuzmite `srbija-shop-mcp.mcpb` sa [stranice izdanja](https://github.com/eyecrasher0/srbija-shop-mcp/releases/latest),
otvorite ga i kliknite „Install“.

**Claude Code, Linux i macOS:**

```bash
curl -LsSf https://raw.githubusercontent.com/eyecrasher0/srbija-shop-mcp/main/install.sh | sh
```

**Claude Code, Windows (PowerShell):**

```powershell
irm https://raw.githubusercontent.com/eyecrasher0/srbija-shop-mcp/main/install.ps1 | iex
```

Za druge MCP programe ista komanda na kraju ispiše podešavanja koja treba dodati.
Zatim pitajte, na primer: „Nađi polovan iPhone 13 u Nišu do 250 evra“.

Alati: `list_shops`, `search_items`, `search_all_shops`, `get_item`.

### Proširenje za Gigatron, ePonuda i Idealno

Ovi sajtovi puštaju samo prave pregledače. Zato MCP otvori karticu u vašem pregledaču, vi po potrebi
potvrdite da ste čovek, a proširenje pošalje proizvode sa te stranice nazad na ovaj računar.

- **Firefox 140+:** preuzmite `srbija-shop-mcp.xpi` sa [stranice izdanja](https://github.com/eyecrasher0/srbija-shop-mcp/releases/latest), otvorite ga u Firefoxu i kliknite „Add“.
- **Chrome, Brave, Edge:** `chrome://extensions` → „Developer mode“ → „Load unpacked“ → folder `extension` (nije isprobano).

Ako proširenje nije u podrazumevanom pregledaču, podesite npr. `SRBIJA_SHOP_BROWSER=firefox`.

Proširenje radi samo u karticama koje je otvorio MCP, ne čita kolačiće ni lozinke i ne rešava captcha.
Jedan zahtev otvara jednu karticu i u njoj čita najviše 5 strana (`max_pages`); `search_all_shops` ih ne otvara.

### REST API

```bash
srbija-shop-api   # http://127.0.0.1:8787/docs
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

## Razvoj

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
python3 scripts/build_mcpb.py        # paket za Claude Desktop
python3 scripts/build_extension.py   # fajl za potpisivanje na addons.mozilla.org
```

## Licenca

[GPL-3.0](LICENSE)
