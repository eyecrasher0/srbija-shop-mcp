# srbija-shop-mcp

MCP server i lokalni REST API: AI asistent pretražuje srpske prodavnice i oglase umesto vas.

| Sajt | Status |
|---|---|
| KupujemProdajem | radi: pretraga, filteri, detalji oglasa |
| Gigatron | još nije podržan: sajt blokira automatske zahteve (Cloudflare) |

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

Alati: `list_shops`, `search_items`, `get_item`.
Primer: „Nađi polovan iPhone 13 u Nišu do 250 evra“.

### REST API

```bash
.venv/bin/srbija-shop-api   # http://127.0.0.1:8787/docs
```

- `GET /shops`
- `GET /shops/kupujemprodajem/search?query=iphone+13&price_to=300&currency=eur&city=Niš&sort=price_asc`
- `GET /shops/kupujemprodajem/items/{id}`

Port se menja preko `SRBIJA_SHOP_PORT`. API sluša samo na ovom računaru.

## Pravila korišćenja

- Samo čitanje: nema prijave, poruka ni postavljanja oglasa.
- Najviše jedan zahtev na 1,5 s, keš 5 minuta samo u memoriji, bez baze.
- Koristi samo javne stranice; `/api/` je zatvoren u robots.txt sajta i ne koristi se.
- Ime prodavca i telefon se ne vraćaju; brojevi u tekstu oglasa se skrivaju koliko je moguće.
- **Pravila KupujemProdajem (tačka 11) zabranjuju neovlašćeno kopiranje i skrejpovanje sadržaja.**
  Za javni servis ili masovno preuzimanje potrebna je njihova dozvola.

## Nova prodavnica

Napravite klasu po `providers/base.py` i dodajte je u `providers/__init__.py`. MCP i API je odmah vide.

## Testovi

```bash
.venv/bin/pytest
```
