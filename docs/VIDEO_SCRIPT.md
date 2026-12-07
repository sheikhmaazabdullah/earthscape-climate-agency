# Demo Video Script (~6-8 min, record with OBS / Xbox Game Bar)
1. (0:00) Title + problem in 30 sec
2. Login: show a wrong password (rejected), then **viewer** — note the 5-page sidebar; log out, log in as **analyst**, then **admin** (11 pages). Mention bcrypt + lockout.
3. Ingestion: run generate + ingest, show partitioned folders
4. MapReduce in terminal (mapper|sort|reducer) — explain Hadoop Streaming
5. Notebook: anomaly + forecast + correlation results
6. Dashboard tour: Overview (map, KPIs, scroll-zoom, heatmap) -> Station Explorer -> MapReduce Explorer -> ML Lab
7. **Alerts Center**: lower the heat threshold 42 -> 40, Save (counts change), Send notifications, show the Notification log, Reset to defaults
8. **Live Stream**: Start stream, point at rolling average, red alert markers, then the Batch + stream combined table; show the alerts in the Notification log
9. **Data & Quality -> Performance & monitoring**: Run pipeline benchmark, show stage timings, page-load table, CPU/memory
10. **User Guide & FAQ** tab tour (30 sec)
11. Support: submit a ticket; as admin, open Support Tickets and set status; open **Security & Backups**: Run encrypted backup, Verify, audit log
12. Terminal: `python src/backup.py --list`; optionally `python scripts/run_secure.py` (HTTPS)
13. Close: findings (warming trend) + limitations stated honestly (simulated stream, local Hadoop mode, 99% uptime is a target)
