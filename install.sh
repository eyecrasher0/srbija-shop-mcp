#!/bin/sh
# Linux i macOS: instalira srbija-shop-mcp i povezuje ga sa Claude Code.
set -eu
SOURCE="${SRBIJA_SHOP_SOURCE:-https://github.com/eyecrasher0/srbija-shop-mcp/archive/refs/heads/main.tar.gz}"
PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "Instaliram uv (upravlja Pythonom)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
uv tool install --force --python ">=3.11" "srbija-shop-mcp @ $SOURCE"
"$(uv tool dir --bin)/srbija-shop-mcp" setup
