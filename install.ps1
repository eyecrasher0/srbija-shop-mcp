# Windows: instalira srbija-shop-mcp i povezuje ga sa Claude Code.
$ErrorActionPreference = "Stop"
$source = if ($env:SRBIJA_SHOP_SOURCE) { $env:SRBIJA_SHOP_SOURCE } else { "https://github.com/eyecrasher0/srbija-shop-mcp/archive/refs/heads/main.tar.gz" }
$env:PYTHONUTF8 = "1"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "Instaliram uv (upravlja Pythonom)..."
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
}
uv tool install --force --python ">=3.11" "srbija-shop-mcp @ $source"
if ($LASTEXITCODE -ne 0) { throw "Instalacija nije uspela" }
& (Join-Path (uv tool dir --bin) "srbija-shop-mcp.exe") setup
