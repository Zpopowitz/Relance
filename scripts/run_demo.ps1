# Relance demo launcher for Windows 11.
# The demo PC may have no git. From the repo folder:
#   powershell -ExecutionPolicy Bypass -File scripts\run_demo.ps1
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

function Test-Tool([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Invoke-Checked([scriptblock]$Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE"
    }
}

Write-Host "Relance demo" -ForegroundColor Cyan
Write-Host "Repo: $Root"

$PythonCmd = $null
$PythonArgs = @()
if (Test-Tool "py") {
    & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $PythonCmd = "py"
        $PythonArgs = @("-3")
    }
}
if (-not $PythonCmd) {
    foreach ($candidate in @("python", "python3")) {
        if (-not (Test-Tool $candidate)) { continue }
        & $candidate -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $PythonCmd = $candidate
            break
        }
    }
}
if (-not $PythonCmd) {
    Write-Host ""
    Write-Host "Python 3.11 or newer was not found on PATH." -ForegroundColor Yellow
    Write-Host "Install it and check Add python.exe to PATH:"
    Write-Host "  https://www.python.org/downloads/windows/"
    Write-Host "Or in a terminal:"
    Write-Host "  winget install -e --id Python.Python.3.12"
    Write-Host "Close this window, open a new one, and run the script again."
    exit 1
}

$NodeOk = (Test-Tool "node") -and (Test-Tool "npm")
if (-not $NodeOk) {
    Write-Host ""
    Write-Host "Node.js and npm were not found on PATH." -ForegroundColor Yellow
    Write-Host "Install the current LTS:"
    Write-Host "  https://nodejs.org/"
    Write-Host "Or in a terminal:"
    Write-Host "  winget install -e --id OpenJS.NodeJS.LTS"
    Write-Host "Close this window, open a new one, and run the script again."
    exit 1
}

Write-Host ("Python: " + $PythonCmd + " " + ($PythonArgs -join " "))
Write-Host ("Node:   " + (node --version) + "    npm: " + (npm --version))

$Grokathon = Join-Path $Root "data\grokathon"
if (-not (Test-Path $Grokathon)) {
    Write-Host "data/grokathon is missing. Fetching the public schools files."
    try {
        & (Join-Path $Root "scripts\fetch_data.ps1")
    } catch {
        Write-Host "Could not fetch data/grokathon. The dashboard still uses the files already in output/." -ForegroundColor Yellow
    }
}

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating .venv"
    Invoke-Checked { & $PythonCmd @PythonArgs -m venv (Join-Path $Root ".venv") }
}
& $VenvPython -m pip --version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $VenvPython -m ensurepip --upgrade
    if ($LASTEXITCODE -ne 0) {
        Remove-Item -Recurse -Force (Join-Path $Root ".venv")
        Invoke-Checked { & $PythonCmd @PythonArgs -m venv (Join-Path $Root ".venv") }
    }
}
Invoke-Checked { & $VenvPython -m pip install --upgrade pip }

$Requirements = Join-Path $Root "agent\requirements.txt"
if (-not (Test-Path $Requirements)) {
    Write-Host ""
    Write-Host "agent\requirements.txt was not found, so the assistant on port 8787 was not started." -ForegroundColor Yellow
    Write-Host "The dashboard will still open. Add the agent folder and run this script again to start the assistant."
} else {
    Write-Host "Installing agent requirements"
    Invoke-Checked { & $VenvPython -m pip install -r $Requirements }

    $Launch = $null
    if (Test-Path (Join-Path $Root "agent\run.py")) {
        $Launch = "& '$VenvPython' '$(Join-Path $Root 'agent\run.py')'"
    } elseif (Test-Path (Join-Path $Root "agent\server.py")) {
        $Launch = "& '$VenvPython' -m uvicorn agent.server:app --host 127.0.0.1 --port 8787"
    } elseif (Test-Path (Join-Path $Root "agent\app.py")) {
        $Launch = "& '$VenvPython' -m uvicorn agent.app:app --host 127.0.0.1 --port 8787"
    } elseif (Test-Path (Join-Path $Root "agent\main.py")) {
        $Launch = "& '$VenvPython' '$(Join-Path $Root 'agent\main.py')'"
    }
    if (-not $Launch) {
        Write-Host "agent\requirements.txt is present, but no run.py, server.py, app.py, or main.py was found." -ForegroundColor Yellow
    } else {
        $EnvExample = Join-Path $Root "agent\.env.example"
        $EnvFile = Join-Path $Root "agent\.env"
        if ((-not (Test-Path $EnvFile)) -and (Test-Path $EnvExample)) {
            Copy-Item $EnvExample $EnvFile
            Write-Host "Copied agent\.env.example to agent\.env. Add XAI_API_KEY there if you have one. The assistant runs offline without a key."
        }
        $LoadEnv = ""
        if (Test-Path $EnvFile) {
            Write-Host "Reading agent\.env (values are not printed)."
            $LoadEnv = @"
Get-Content '$EnvFile' | ForEach-Object {
    if (`$_ -match '^\s*#' -or `$_ -notmatch '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { return }
    `$name = `$Matches[1]
    `$value = `$Matches[2].Trim().Trim('"').Trim("'")
    Set-Item -Path "Env:`$name" -Value `$value
}
"@
        } else {
            Write-Host "agent\.env was not found. The assistant will start without XAI_API_KEY." -ForegroundColor Yellow
        }
        $WindowCommand = @"
`$Host.UI.RawUI.WindowTitle = 'Relance assistant :8787'
Set-Location '$Root'
$LoadEnv
`$env:PORT = '8787'
`$env:ASSISTANT_PORT = '8787'
Write-Host 'Relance assistant on http://127.0.0.1:8787'
$Launch
"@
        Start-Process -FilePath "powershell.exe" -WorkingDirectory $Root -ArgumentList @(
            "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $WindowCommand
        )
        Write-Host "Assistant window started on port 8787."
    }
}

Set-Location (Join-Path $Root "web")
if (-not (Test-Path "node_modules")) {
    Write-Host "Installing web dependencies (npm ci)"
    Invoke-Checked { npm ci }
} else {
    Write-Host "web\node_modules is already present. Skipping npm ci."
}
Write-Host "Starting the dashboard. The browser opens at http://localhost:5173 once it answers."
$WaitAndOpen = @'
$deadline = (Get-Date).AddSeconds(90)
$ready = $false
while ((Get-Date) -lt $deadline) {
    try {
        $response = Invoke-WebRequest -Uri "http://127.0.0.1:5173/" -UseBasicParsing -TimeoutSec 2
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch {}
    Start-Sleep -Seconds 1
}
if ($ready) {
    Write-Host "Dashboard is up at http://localhost:5173"
} else {
    Write-Host "Dashboard did not answer on port 5173 yet. Opening the browser anyway."
}
Start-Process "http://localhost:5173"
'@
Start-Process -FilePath "powershell.exe" -WindowStyle Hidden -ArgumentList @(
    "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $WaitAndOpen
)
npm run dev
exit $LASTEXITCODE
