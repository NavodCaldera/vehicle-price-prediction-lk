# Registers a Windows scheduled task that scrapes whenever the laptop is in use and online:
#   - when you log on, and
#   - whenever a network (Wi-Fi) connects, and
#   - every hour while the laptop is on, so the backfill runs back to back.
# It runs only with a network, one copy at a time. Once the backfill is done, run_daily.py skips runs within 3 h of
# the last one.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1
param([string]$Name = "VehiclePriceDailyScrape")
$script = Join-Path $PSScriptRoot "run_daily.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""

$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$logon.Delay = "PT2M"   # give Wi-Fi a moment to connect

# Event 10000 in NetworkProfile/Operational = "network connected".
$eventClass = Get-CimClass -ClassName MSFT_TaskEventTrigger -Namespace Root/Microsoft/Windows/TaskScheduler
$network = New-CimInstance -CimClass $eventClass -ClientOnly
$network.Enabled = $true
$network.Delay = "PT1M"
$network.Subscription = @"
<QueryList><Query Id="0" Path="Microsoft-Windows-NetworkProfile/Operational">
<Select Path="Microsoft-Windows-NetworkProfile/Operational">*[System[EventID=10000]]</Select>
</Query></QueryList>
"@

$hourly = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1)

$settings = New-ScheduledTaskSettingsSet -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 7) `
    -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $Name -Action $action -Trigger @($logon, $network, $hourly) -Settings $settings -Force | Out-Null
Write-Host "Registered '$Name': log-on, network connect and hourly"
