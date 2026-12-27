# Start the portable MongoDB. Returns once it accepts connections.
$backend = Join-Path (Split-Path $PSScriptRoot -Parent) 'backend'
& "$backend\.venv\Scripts\python.exe" "$backend\scripts\local_databases.py" start mongodb
exit $LASTEXITCODE
