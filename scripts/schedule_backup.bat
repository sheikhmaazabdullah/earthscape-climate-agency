@echo off
REM Registers a DAILY 02:00 backup in Windows Task Scheduler (run once, from any cmd window).
REM Remove later with:  schtasks /Delete /TN EarthScapeBackup /F
schtasks /Create /SC DAILY /ST 02:00 /TN EarthScapeBackup /TR "\"%~dp0run_backup.bat\"" /F
if %ERRORLEVEL%==0 (echo Scheduled: EarthScapeBackup daily at 02:00. Test now with: schtasks /Run /TN EarthScapeBackup) else (echo Failed - try running this window as Administrator, or use schedule_backup.ps1)
