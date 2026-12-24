"""One command for everything: MCP server by default, or a search printed as JSON."""

import argparse
import asyncio
import sys
from types import UnionType
from typing import Literal, get_args, get_origin

from pydantic import ValidationError

from .http import ShopError
from .models import CarQuery, Condition, Currency, HomeQuery, SearchQuery, Sort
from .providers import CARS, HOMES, describe_shops, get_shop, search_everywhere


def _add_fields(command: argparse.ArgumentParser, model) -> None:
    """One --option for every field of the query model, which checks the values itself."""
    for name, field in model.model_fields.items():
        kind = field.annotation
        if isinstance(kind, UnionType):
            kind = get_args(kind)[0]
        options = {"action": "store_true"} if kind is bool else {
            "default": field.default, "required": field.is_required(),
            "choices": get_args(kind) if get_origin(kind) is Literal else None,
            "type": kind if kind in (int, float) else None}
        command.add_argument("--" + name.replace("_", "-"), help=field.description, **options)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="srbija-shop-mcp", description=(
        "Search Serbian shops. Without a command it runs as an MCP server over stdio."))
    commands = root.add_subparsers(dest="command")
    commands.add_parser("setup", help="connect the MCP server to Claude Code")
    commands.add_parser("shops", help="list shops")
    search = commands.add_parser("search", help="search one shop, or all shops with direct access")
    search.add_argument("query")
    search.add_argument("--shop", help="shop id; all direct shops when omitted")
    search.add_argument("--price-from", type=int)
    search.add_argument("--price-to", type=int)
    search.add_argument("--currency", choices=get_args(Currency), default="rsd")
    search.add_argument("--condition", choices=get_args(Condition))
    search.add_argument("--city")
    search.add_argument("--sort", choices=get_args(Sort), default="default")
    search.add_argument("--page", type=int, default=1)
    search.add_argument("--max-pages", type=int)
    search.add_argument("--limit", type=int, default=5, help="items per shop")
    for name, model, text in (("cars", CarQuery, "search cars"), ("homes", HomeQuery, "search flats, houses, land")):
        command = commands.add_parser(name, help=text)
        _add_fields(command, model)
        command.add_argument("--limit", type=int, default=10)
    item = commands.add_parser("item", help="full details of one item")
    item.add_argument("shop")
    item.add_argument("id")
    return root


async def answer(args: argparse.Namespace):
    if args.command == "item":
        return await get_shop(args.shop).details(args.id)
    if args.command in ("cars", "homes"):
        shop, model = (CARS, CarQuery) if args.command == "cars" else (HOMES, HomeQuery)
        result = await shop.find(model(**{name: getattr(args, name) for name in model.model_fields}))
        return result.model_copy(update={"items": result.items[:max(1, args.limit)]})
    query = SearchQuery(**{name: getattr(args, name) for name in SearchQuery.model_fields})
    limit = max(1, args.limit)
    if not args.shop:
        return await search_everywhere(query, limit)
    result = await get_shop(args.shop).search(query)
    return result.model_copy(update={"items": result.items[:limit]})


def main() -> None:
    args = parser().parse_args()
    if args.command is None:
        from .mcp_server import mcp
        mcp.run()
    elif args.command == "setup":
        from . import setup
        setup.main()
    elif args.command == "shops":
        for shop in describe_shops():
            print(f"{shop['id']:16} {shop['access']:8} {shop['url']}")
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        try:
            print(asyncio.run(answer(args)).model_dump_json(indent=1, exclude_none=True))
        except ValidationError as error:
            sys.exit(f"Error: {error.errors()[0]['loc']}: {error.errors()[0]['msg']}")
        except ShopError as error:
            sys.exit(f"Error: {error}")
