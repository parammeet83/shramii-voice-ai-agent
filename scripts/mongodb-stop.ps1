# Stop the portable MongoDB cleanly.
$backend = Join-Path (Split-Path $PSScriptRoot -Parent) 'backend'
& "$backend\.venv\Scripts\python.exe" "$backend\scripts\local_databases.py" stop mongodb
exit $LASTEXITCODE
