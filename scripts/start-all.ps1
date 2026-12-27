# Start the whole application: databases, then schema and demo data, then backend and frontend.
# The backend and the frontend each open in their own window. Close a window to stop that part.
#
#   -Docker      use Docker Compose for the databases instead of the local programs
#   -ResetDemo   put the demo data back to its starting state, with visits for tomorrow

param([switch]$Docker, [switch]$ResetDemo)

$root = Split-Path $PSScriptRoot -Parent
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

function Assert-Success($step) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Stopped: $step failed" -ForegroundColor Red
        exit 1
    }
}

function Test-Port($port) {
    $client = New-Object Net.Sockets.TcpClient
    try { $client.Connect('127.0.0.1', $port); $true } catch { $false } finally { $client.Dispose() }
}

# Is this our program answering, or another one that took the port?
function Test-Page($url, $text) {
    try { (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 60).Content.Contains($text) } catch { $false }
}

if (-not (Test-Path $python) -or -not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host 'Dependencies are missing. Follow "First-time setup" in README.md.' -ForegroundColor Red
    exit 1
}

# Both databases accept connections before the backend starts.
if ($Docker) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Host 'Docker is not installed or not on PATH' -ForegroundColor Red
        exit 1
    }
    docker compose --project-directory $root up --detach --wait
}
else {
    & $python "$backend\scripts\local_databases.py" start
}
Assert-Success 'Starting the databases'

Push-Location $backend
$setupArguments = @('-m', 'scripts.setup_databases')
if ($ResetDemo) { $setupArguments += '--reset' }
& $python @setupArguments
Pop-Location
Assert-Success 'Preparing the databases'

$apiPort = (& $python -c "import sys; sys.path.insert(0, sys.argv[1]); from app.core.config import get_settings; print(get_settings().api_port)" $backend)
Assert-Success 'Reading the API port'

if (Test-Port $apiPort) {
    Write-Host "Port $apiPort is already in use, so the backend was not started again"
}
else {
    Start-Process $python -ArgumentList '-m', 'app', '--reload' -WorkingDirectory $backend
}
if (Test-Port 3000) {
    Write-Host 'Port 3000 is already in use, so the frontend was not started again'
}
else {
    # The new window inherits this, so a changed API_PORT reaches the frontend.
    $env:API_BASE_URL = "http://127.0.0.1:$apiPort"
    Start-Process cmd.exe -ArgumentList '/c', 'npm run dev' -WorkingDirectory $frontend
}

foreach ($port in $apiPort, 3000) {
    $deadline = (Get-Date).AddSeconds(90)
    while (-not (Test-Port $port)) {
        if ((Get-Date) -gt $deadline) {
            Write-Host "Nothing is answering on port $port. Look for an error in its window." -ForegroundColor Red
            exit 1
        }
        Start-Sleep -Milliseconds 500
    }
}

if (-not (Test-Page "http://127.0.0.1:$apiPort/openapi.json" 'Shramii AI API')) {
    Write-Host "Port $apiPort is used by another program. Close it, or change API_PORT in .env." -ForegroundColor Red
    exit 1
}
if (-not (Test-Page 'http://127.0.0.1:3000' 'Shramii AI')) {
    Write-Host 'Port 3000 is used by another program, or the dashboard has an error.' -ForegroundColor Red
    exit 1
}

Write-Host ''
Write-Host 'Dashboard  http://localhost:3000'
Write-Host "API docs   http://127.0.0.1:$apiPort/docs"
Write-Host "Health     http://127.0.0.1:$apiPort/health/ready"
