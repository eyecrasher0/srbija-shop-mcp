"""`srbija-shop-mcp setup`: connect the server to Claude Code and say what is left."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "srbija-shop"
RELEASE = "https://github.com/eyecrasher0/srbija-shop-mcp/releases/latest"


def command() -> str:
    started = Path(sys.argv[0])
    if started.stem == "srbija-shop-mcp" and started.exists():
        return str(started.resolve())
    return shutil.which("srbija-shop-mcp") or "srbija-shop-mcp"


def connect_claude_code(executable: str) -> bool:
    claude = shutil.which("claude")
    if not claude:
        return False
    options = {"capture_output": True, "text": True, "timeout": 60}
    # Replaces an older registration; fails harmlessly when there is none.
    subprocess.run([claude, "mcp", "remove", "--scope", "user", NAME], **options)
    added = subprocess.run([claude, "mcp", "add", "--scope", "user", NAME, "--", executable], **options)
    return added.returncode == 0


def main() -> None:
    executable = command()
    if connect_claude_code(executable):
        print("✓ Claude Code je povezan. Otvorite novu sesiju.")
    else:
        config = {"mcpServers": {NAME: {"command": executable}}}
        print("Claude Code nije povezan. Za drugi program dodajte u njegova MCP podešavanja:\n")
        print(json.dumps(config, indent=2, ensure_ascii=False))
    print("\nPet sajtova radi odmah. Za Gigatron, ePonuda i Idealno otvorite u Firefoxu")
    print(f"fajl srbija-shop-mcp.xpi sa stranice {RELEASE}")
