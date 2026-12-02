$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (!(Test-Path -LiteralPath '.venv/Scripts/python.exe') -or !(Test-Path -LiteralPath 'frontend/dist/index.html')) {
    throw 'Run setup.ps1 before starting ReelCraft AI.'
}
& '.venv/Scripts/python.exe' -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
