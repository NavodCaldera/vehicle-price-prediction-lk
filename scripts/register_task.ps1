# Registers a Windows scheduled task that runs the scraper every day at the given time (default 02:00).
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1 [-At 02:00]
param([string]$At = "02:00", [string]$Name = "VehiclePriceDailyScrape")
$script = Join-Path $PSScriptRoot "run_daily.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At $At
# StartWhenAvailable: if the PC was off at the set time, run as soon as it is back on.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 7) `
    -RunOnlyIfNetworkAvailable
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Registered '$Name': daily at $At -> $script"
