# Fetch the read-only Grokathon schools dataset into data/grokathon/.
# The clone is gitignored. Do not commit raw source files.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Dest = Join-Path $Root "data\grokathon"

if (Test-Path (Join-Path $Dest ".git")) {
    Write-Host "data/grokathon already present; pulling latest."
    git -C $Dest pull --ff-only
    exit 0
}

New-Item -ItemType Directory -Force -Path (Join-Path $Root "data") | Out-Null
git clone --depth 1 --filter=blob:none --sparse https://github.com/Enlaye/Grokathon.git $Dest
git -C $Dest sparse-checkout set data/schools
Write-Host "Fetched schools data into $Dest\data\schools"
