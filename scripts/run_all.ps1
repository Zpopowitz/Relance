# Build every Relance stage the config's files can support.
#   powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1 -Config examples\sample_district\district.yaml -Out C:\temp\relance
param(
    [string]$Config = "config\bps.yaml",
    [string]$Out = "output"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
python -m relance run --config $Config --out $Out
exit $LASTEXITCODE
