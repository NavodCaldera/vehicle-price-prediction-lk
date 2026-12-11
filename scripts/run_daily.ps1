# Scrape job (run by Windows Task Scheduler at log-on and on network connect): scrape, then commit the database and push it to GitHub.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force logs | Out-Null

# Cool-down: Wi-Fi can reconnect many times a day; skip if the last run started under 3 hours ago.
$stamp = "logs\last_run_start.txt"
if ((Test-Path $stamp) -and ((Get-Date) - (Get-Item $stamp).LastWriteTime).TotalHours -lt 3) { exit 0 }
Set-Content -Path $stamp -Value (Get-Date -Format s)
$gitLog = "logs\git_$(Get-Date -Format yyyy-MM-dd).log"

& "$root\.venv\Scripts\python.exe" -m src.scraper.run_daily
$scrapeExit = $LASTEXITCODE   # 1 = blocked or error; whatever was saved before is still pushed

git add data/listings.sqlite *>> $gitLog
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git commit -m "data: daily scrape $(Get-Date -Format yyyy-MM-dd)" *>> $gitLog
    git pull --rebase *>> $gitLog
    git push *>> $gitLog
}
exit $scrapeExit
