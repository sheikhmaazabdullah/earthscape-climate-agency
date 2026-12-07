# EarthScape Climate Intelligence Platform — User Guide

## Quick start
1. Open the dashboard (`streamlit run app.py` → http://localhost:8501, or `python scripts/run_secure.py` → https://localhost:8502).
2. Sign in with one of the demo accounts (**admin**, **analyst** or **viewer**); their passwords are set through the EARTHSCAPE_ADMIN_PASSWORD, EARTHSCAPE_ANALYST_PASSWORD and EARTHSCAPE_VIEWER_PASSWORD environment variables.
3. Use the **Global filters** in the sidebar (station and date range). They apply to Overview, Station Explorer, ML Lab and Alerts Center.
4. Scroll over any chart to zoom; double-click a chart to reset it. Use the camera icon on a chart to save it as an image.
5. Sign out with **Logout** (sidebar). Five wrong passwords lock an account for five minutes.

## Roles
| Page | Viewer | Analyst | Admin |
|---|:-:|:-:|:-:|
| Overview | ✔ | ✔ | ✔ |
| Station Explorer | ✔ | ✔ | ✔ |
| Live Stream | — | ✔ | ✔ |
| MapReduce Explorer | — | ✔ | ✔ |
| ML Lab | — | ✔ | ✔ |
| Alerts Center (view + notification log) | ✔ | ✔ | ✔ |
| Alerts Center — edit thresholds / send notifications | — | ✔ | ✔ |
| Data & Quality (incl. Performance & monitoring) | — | ✔ | ✔ |
| User Guide & FAQ | ✔ | ✔ | ✔ |
| Support (submit and see your own tickets) | ✔ | ✔ | ✔ |
| Admin — Support Tickets | — | — | ✔ |
| Admin — Security & Backups | — | — | ✔ |

Pages your role cannot open are not shown in the sidebar and are refused (and logged) if reached another way.

## Page guide
**Overview** — headline KPIs, a map of the five stations (colour = warming trend), the temperature series with anomalies marked, and a seasonal heatmap.

**Station Explorer** — one station in depth: temperature, rainfall, humidity and CO2 over time, plus the hottest and wettest days.

**Live Stream** — simulated real-time sensor readings for one station. Each reading is compared with the batch history of the same station and month (z-score), the rolling 10-reading average is drawn, and threshold alerts are logged to the notification log immediately. The *Batch + stream* table at the bottom combines record counts, mean temperature and alert counts from both worlds.

**MapReduce Explorer** — the Hadoop Streaming job: pipeline diagram, mapper and reducer code, and the 300-row monthly aggregate it produces.

**ML Lab** — anomaly detection (z-score per station-month, compared with Isolation Forest), the correlation heatmap, and a temperature trend forecast with a confidence band.

**Alerts Center** — alert counts by type, an alert register you can filter and download, editable thresholds (Analyst/Admin) and the notification log.

**Data & Quality** — data lineage, missing values, data dictionary, and the **Performance & monitoring** panel (benchmark of each pipeline stage, page-load times, CPU / memory / disk).

**Support** — send feedback or report a data issue; track the status of your tickets.

**Admin pages** — ticket review with status updates; encrypted backups, encryption status and the audit log.

## Tutorials
### Tutorial 1 — Investigate a heatwave
1. Sign in as **analyst**. In the sidebar choose **Station = Karachi** and a date range around the period you care about.
2. Open **Overview** and look for red cross markers on the temperature chart (anomalies).
3. Open **Alerts Center** and read the register for HEAT alerts in the same range.
4. Open **ML Lab** to see whether the warming trend for the station supports a longer-term pattern.

### Tutorial 2 — Change an alert threshold and notify
1. Sign in as **analyst** and open **Alerts Center**.
2. Expand **Edit alert thresholds**, change *Heat threshold* (for example from 42 to 40 °C) and press **Save thresholds**. The counts update immediately.
3. Press **Send notifications for the alerts in view**. New alerts are added to the **Notification log** once; pressing again adds nothing (no duplicates).
4. Press **Reset to defaults** to restore 42 °C / 100 mm / 430 ppm. Every change is written to the audit log.

### Tutorial 3 — Run the live stream
1. Sign in as **analyst**, open **Live Stream**, choose a station and press **Start stream**.
2. Watch the temperature, the rolling average and the dashed batch-mean line. Red × markers are alerts.
3. Open **Alerts Center → Notification log**: channel `stream` rows are the alerts you just saw.
4. Scroll to **Batch + stream — combined view** for the merged numbers.

### Tutorial 4 — Measure performance
1. Sign in as **analyst**, open **Data & Quality** and scroll to **Performance & monitoring**.
2. Press **Run pipeline benchmark**. Each stage (ingest, partition write, MapReduce, ML, alerts, DB query) is timed on the real data.
3. Compare the bar chart with the page-load table, which fills in as you use the app.

### Tutorial 5 — Report a problem
1. Open **Support**, choose a category, describe the problem and press **Submit ticket**.
2. Your ticket appears under *Your tickets*. An Admin reviews it under *Admin — Support Tickets* and sets the status to In progress or Resolved.

## FAQ
### What are the demo passwords, and are they safe to keep?
The demo accounts (admin, analyst, viewer) are for evaluation only. Their passwords come from environment variables and are stored as bcrypt hashes in the `users` table. Change them before any real deployment.

### I see fewer pages in the sidebar than a colleague. Why?
Pages are tied to your role (see the Roles table). The Viewer role is read-only and has no ML, MapReduce, stream or performance pages.

### The login says I am locked out.
Five failed attempts within five minutes lock that username for five minutes. Wait, then sign in again with the correct password. An Admin can see the attempts in *Admin — Security & Backups → Audit log*.

### What does an anomaly mean here?
A daily temperature more than three standard deviations from the mean of the same station and calendar month (|z| > 3). Isolation Forest is shown beside it for comparison; the headline count uses the z-score set so it is reproducible.

### Why do the Live Stream numbers look different from the history?
The stream is simulated. It is centred on the batch statistics for the same station and month, with optional injected extreme events (checkbox) so alerts show up in a short demonstration.

### Can I change what counts as an alert?
Yes — Analysts and Admins can edit the heat, flood-risk and CO2 thresholds in the Alerts Center. Allowed ranges: heat 25–60 °C, rain 10–500 mm/day, CO2 380–1000 ppm.

### How do alert notifications reach people?
Every alert is written once to the Notification log (visible in the Alerts Center). For email, set `EARTHSCAPE_SMTP_HOST`, `EARTHSCAPE_SMTP_PORT`, `EARTHSCAPE_SMTP_USER`, `EARTHSCAPE_SMTP_PASS` and `EARTHSCAPE_ALERT_TO` before starting the app; for a chat webhook set `EARTHSCAPE_WEBHOOK_URL`. Only new High-severity alerts are sent, as one digest. Without these variables nothing leaves the machine.

### How do I download data?
The Alert register and the Notification log have download buttons (CSV). The raw data is in `data/raw/` and the monthly MapReduce output in `data/processed/`.

### How do I add my own data?
Place a CSV or JSON file with the columns date, station, temperature_c, rainfall_mm, humidity_pct, co2_ppm in `data/raw/`, then run `python src/ingest.py` (validates, imputes missing values, partitions) and the MapReduce step from the README.

### How are backups made, and how do I restore one?
`python src/backup.py` writes an encrypted backup set to `database/backups/`. A Windows Task Scheduler job (`scripts\schedule_backup.bat`) runs it daily at 02:00. Verify with `python src/backup.py --verify <file>.db.enc`; restore with `python src/backup.py --restore <file>.db.enc --out restored.db`. The key is `config/encryption.key`.

### Is the connection encrypted?
`python scripts/run_secure.py` serves the app over HTTPS with a self-signed certificate. Your browser will warn once; choose Advanced → Continue. The plain `streamlit run app.py` is HTTP and is meant for local use.

### Do I need Hadoop installed?
No. The mapper and reducer run in Hadoop Streaming local mode (`cat file | mapper | sort | reducer`). `docs/HDFS_COMMANDS.md` shows how to run the same code on a single-node Hadoop cluster.

### The page feels slow the first time.
The first load fills the in-memory cache (dataset, anomalies, alerts). Later pages are faster; see the Page-load times table in Data & Quality.

### Where do I report a bug or ask for a feature?
Open **Support**, pick a category and submit a ticket.

## Glossary
| Term | Meaning |
|---|---|
| Anomaly | A reading far outside the normal range for its station and month (|z| > 3). |
| z-score | How many standard deviations a value is from the mean. |
| Isolation Forest | An ML method that isolates unusual records using random splits. |
| MapReduce | Split-then-combine processing: the mapper emits key/value pairs, the reducer aggregates them. |
| Partition | A folder of data for one year / month / station, as in HDFS layouts. |
| Rolling average | The mean of the last 10 stream readings. |
| Threshold alert | A notification raised when a reading crosses a configured limit. |
| Fernet | Symmetric encryption (AES-128 + HMAC) used for backups and ticket text. |
| bcrypt | A slow, salted password-hashing function. |
