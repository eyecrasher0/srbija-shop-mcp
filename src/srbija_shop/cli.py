"""One command for everything: MCP server by default, or a search printed as JSON."""

import argparse
import asyncio
import sys
from typing import get_args

from pydantic import ValidationError

from .http import ShopError
from .models import Condition, Currency, SearchQuery, Sort
from .providers import describe_shops, get_shop, search_everywhere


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
    item = commands.add_parser("item", help="full details of one item")
    item.add_argument("shop")
    item.add_argument("id")
    return root


async def answer(args: argparse.Namespace):
    if args.command == "item":
        return await get_shop(args.shop).details(args.id)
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
