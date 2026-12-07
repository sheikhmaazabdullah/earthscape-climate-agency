# EarthScape Climate Agency — Big Data eProject (Aptech) — COMPLETE
A big-data climate analytics project: Hadoop-style partitioned storage, MapReduce aggregation,
ML anomaly detection and an interactive Streamlit dashboard over 9,135 daily records from 5 Pakistani stations (2020-2024).
Submission window: 08–12 Dec 2026 via ProConnect (submit on 08 Dec).

## Run it (Windows, no Docker)
1. pip install -r requirements.txt
2. python src/generate_sample_data.py        # or: python src/fetch_openmeteo.py (real data)
3. python src/ingest.py                       # partitioned HDFS-style storage (300 partitions)
4. cat data/raw/climate_records.csv | python mapreduce/mapper.py | sort | python mapreduce/reducer.py
5. python database/build_db.py                # SQLite DB + MongoDB JSON export
6. streamlit run app.py        # or: python scripts/run_secure.py (HTTPS)
Demo accounts (admin / analyst / viewer) are seeded on first run from the EARTHSCAPE_ADMIN_PASSWORD, EARTHSCAPE_ANALYST_PASSWORD and EARTHSCAPE_VIEWER_PASSWORD environment variables - no credentials are stored in this repository.

## Dashboard (v2 — 7 Dec 2026)
Streamlit + Plotly, dark climate theme, global station + date-range filters, scroll-to-zoom charts.
Pages by role (viewer 5 · analyst 9 · admin 11): Overview · Station Explorer · **Live Stream** (real-time
simulator integrated with batch history) · MapReduce Explorer · ML Lab · Alerts Center (editable thresholds,
notification log) · Data & Quality (lineage + **Performance & monitoring**) · **User Guide & FAQ** · Support ·
Admin — Support Tickets · **Admin — Security & Backups**. Theme lives in .streamlit/config.toml.

## Security & operations (added in v2)
- Login checks **bcrypt** hashes in the SQLite `users` table; 5 failed attempts lock an account for 5 minutes; every page is role-gated (src/security.py); audit log of logins, denials, threshold changes, backups.
- **Encrypted backups** (Fernet): `python src/backup.py` · `--list` · `--verify FILE` · `--restore FILE --out restored.db`. Key: `config/encryption.key` (shipped so the examiner can restore; keep it apart from backups in real use).
- **Daily schedule (Windows)**: `scripts\schedule_backup.bat` (or `schedule_backup.ps1`) registers a 02:00 task. Linux cron: `0 2 * * * cd /path/to/project && python src/backup.py`.
- **HTTPS**: `python scripts/run_secure.py` -> https://localhost:8502 (self-signed cert; browser warns once).
- **Uptime probe**: `python scripts/healthcheck.py` (schedule every 5 min) and `--report`.
- Support tickets live in the database, message text encrypted at rest.
- Optional alert delivery: set EARTHSCAPE_SMTP_HOST/PORT/USER/PASS + EARTHSCAPE_ALERT_TO (email digest) and/or EARTHSCAPE_WEBHOOK_URL. Not configured by default; email/webhook paths were not tested against a live server.
- User docs: docs/USER_GUIDE.md (also inside the app) · NFR notes (load balancing, monitoring, compliance): docs/NFR_NOTES.md.
- The live SQLite file and climate CSVs are NOT encrypted (would need SQLCipher). Windows Task Scheduler scripts were written but not run on Windows by the author.

Windows (verified by the group on Windows, 21 Nov 2026): the same steps work in PowerShell;
for the MapReduce step use:  cmd /c "type data\raw\climate_records.csv | python mapreduce\mapper.py | sort | python mapreduce\reducer.py"
Tests: python tests/run_tests.py  (cross-platform, 26/26; mutating tests use a temporary DB copy)

## Verified results
9,135 records · 300 monthly aggregates · 30 anomalies · Karachi +0.065°C/yr · 578 alerts · 26/26 tests passed (tests/run_tests.py)
Full report: EarthScape_Project_Report.docx · Results detail: docs/RESULTS.md · Assumptions: ReadMe.doc
