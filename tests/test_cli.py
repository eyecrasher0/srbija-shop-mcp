import json

import pytest

from srbija_shop import cli
from srbija_shop.models import Item, SearchResult


class Shop:
    async def search(self, query):
        self.query = query
        items = [Item(shop="s", id=str(i), title="Čaša", price=i, url="https://s.rs") for i in range(1, 9)]
        return SearchResult(shop="s", total=8, page=1, pages=1, items=items)


def run(monkeypatch, capsys, *argv):
    shop = Shop()
    monkeypatch.setattr(cli, "get_shop", lambda _: shop)
    monkeypatch.setattr("sys.argv", ["srbija-shop-mcp", *argv])
    cli.main()
    return shop, capsys.readouterr().out


def test_search_prints_json(monkeypatch, capsys):
    shop, out = run(monkeypatch, capsys, "search", "čaša", "--shop", "s", "--price-to", "9", "--currency", "eur", "--limit", "2")
    assert (shop.query.query, shop.query.price_to, shop.query.currency) == ("čaša", 9, "eur")
    assert [i["title"] for i in json.loads(out)["items"]] == ["Čaša", "Čaša"]


def test_bad_values_and_shops(monkeypatch, capsys):
    with pytest.raises(SystemExit, match="page"):
        run(monkeypatch, capsys, "search", "x", "--shop", "s", "--page", "0")
    monkeypatch.undo()
    monkeypatch.setattr("sys.argv", ["srbija-shop-mcp", "search", "x", "--shop", "nope"])
    with pytest.raises(SystemExit, match="Unknown shop"):
        cli.main()
