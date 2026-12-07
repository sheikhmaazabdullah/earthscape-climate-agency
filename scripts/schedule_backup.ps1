# Alternative to schedule_backup.bat (PowerShell). Registers a daily 02:00 encrypted backup.
# Run:  powershell -ExecutionPolicy Bypass -File scripts\schedule_backup.ps1
$root   = (Resolve-Path "$PSScriptRoot\..").Path
$python = (Get-Command python).Source
$action  = New-ScheduledTaskAction -Execute $python -Argument "src\backup.py" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At 2:00AM
Register-ScheduledTask -TaskName "EarthScapeBackup" -Action $action -Trigger $trigger -Description "EarthScape encrypted DB backup" -Force
Write-Host "Scheduled EarthScapeBackup daily at 02:00. Test: Start-ScheduledTask -TaskName EarthScapeBackup"
