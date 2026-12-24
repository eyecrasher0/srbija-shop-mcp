"""Pack the server into dist/srbija-shop-mcp.mcpb, installed in Claude Desktop by opening it."""

import json
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
manifest = json.loads((ROOT / "packaging/manifest.json").read_text())
manifest["version"] = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
files = [ROOT / name for name in ("pyproject.toml", "uv.lock", "README.md", "LICENSE")]
files += sorted((ROOT / "src").rglob("*.py"))
target = ROOT / "dist/srbija-shop-mcp.mcpb"
target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
    for file in files:
        archive.write(file, file.relative_to(ROOT).as_posix())
print(target)
