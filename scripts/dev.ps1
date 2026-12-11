# Load the project toolchain into the current shell (dot-source this file):
#   . .\scripts\dev.ps1
# Keeps everything workspace-local: portable Git in ..\.tools\git, venv in .venv.

$projectRoot = Split-Path -Parent $PSScriptRoot
$workspaceRoot = Split-Path -Parent $projectRoot
$tools = Join-Path $workspaceRoot '.tools'

$gitCmd = Join-Path $tools 'git\cmd'
if (Test-Path (Join-Path $gitCmd 'git.exe')) {
    $env:Path = "$gitCmd;$env:Path"
    $env:GIT_PAGER = 'cat'
    Write-Host "[dev] git  -> $gitCmd (portable)"
}

$venvScripts = Join-Path $projectRoot '.venv\Scripts'
if (Test-Path (Join-Path $venvScripts 'python.exe')) {
    $env:Path = "$venvScripts;$env:Path"
    $env:VIRTUAL_ENV = Join-Path $projectRoot '.venv'
    Write-Host "[dev] venv -> $venvScripts"
}

if (Get-Command python -ErrorAction SilentlyContinue) {
    Write-Host "[dev] python: $(python --version 2>&1)"
}
if (Get-Command git -ErrorAction SilentlyContinue) {
    Write-Host "[dev] git:    $(git --version 2>&1)"
}

Write-Host "[dev] ready. try: pytest / ruff check . / alembic upgrade head"
