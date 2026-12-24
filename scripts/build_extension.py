"""Pack extension/ into dist/ for addons.mozilla.org. The same sources give the same file."""

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
source = ROOT / "extension"
version = json.loads((source / "manifest.json").read_text())["version"]
target = ROOT / "dist" / f"srbija-shop-mcp-extension-{version}.zip"
target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
    for file in sorted(f for f in source.iterdir() if not f.name.startswith(".")):
        info = zipfile.ZipInfo(file.name, (2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        archive.writestr(info, file.read_bytes())
print(target)
