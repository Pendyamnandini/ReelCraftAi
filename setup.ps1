param([switch]$AI)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
$reelPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
& $reelPython -m pip install -r backend/requirements.txt
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($AI) {
    & $reelPython -m pip install -r backend/requirements-ai.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
npm.cmd --prefix frontend ci --cache frontend/.npm-cache
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm.cmd --prefix frontend run build
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if (!(Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
