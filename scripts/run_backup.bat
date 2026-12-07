@echo off
REM Called by the Windows scheduled task: runs one encrypted backup and appends to a log.
cd /d "%~dp0.."
python src\backup.py >> database\backups\backup_task.log 2>&1
