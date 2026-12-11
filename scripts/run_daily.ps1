# Runs the daily scrape with the project's virtual environment. Called by Windows Task Scheduler.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
& "$root\.venv\Scripts\python.exe" -m src.scraper.run_daily
exit $LASTEXITCODE
