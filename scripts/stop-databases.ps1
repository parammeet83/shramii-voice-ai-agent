# Stop the project's PostgreSQL and MongoDB cleanly. Other PostgreSQL servers are not affected.
$backend = Join-Path (Split-Path $PSScriptRoot -Parent) 'backend'
& "$backend\.venv\Scripts\python.exe" "$backend\scripts\local_databases.py" stop
exit $LASTEXITCODE
