# Non-Functional Requirements — how each is met, and what is design-only

| Requirement | Implemented and tested | Design / documented only |
|---|---|---|
| Performance monitoring | `perf_log` table; `src/perf.py` benchmark (8 pipeline stages); page-load timing on every page; CPU / memory / disk snapshot; panel in **Data & Quality** (TC23) | — |
| Optimisation | Partitioned storage; MapReduce pre-aggregation (300 rows); `st.cache_data`; vectorised pandas | — |
| Data security | bcrypt passwords; login lockout; role-based page access + guard; audit log; Fernet-encrypted backups and ticket text; HTTPS launcher with self-signed certificate (TC14–TC16, TC20–TC22, TC25) | SQLite file-level encryption (needs SQLCipher); CA-signed certificate; password-change UI |
| Reliability — backup | `src/backup.py` encrypted `.db`/`.sql` + manifest, `--verify`, `--restore`, 14-set retention; daily scheduled task scripts; backup-age warning in the Admin page (TC21) | Off-site copy of backups |
| Reliability — uptime | `scripts/healthcheck.py` measures availability from the Streamlit health endpoint | The 99 % figure is a **target**; no uptime has been measured over a real period |
| Scalability | Partitioned layout + Hadoop Streaming code that runs unchanged on a cluster | Cluster not deployed; see Load balancing below |
| Load balancing | — | Design below (not deployed or tested) |
| Compliance & standards | ISO 8601 dates, SI units, open formats (CSV/JSON); data minimisation; access control + audit trail | No formal certification is claimed |
| Documentation | `docs/USER_GUIDE.md` (also shown in the app), this file, report, README, test results | — |

## Load balancing (design)
The dashboard is a stateless Streamlit process reading shared data, so it scales out by running several instances behind a reverse proxy:

```
clients --HTTPS--> nginx (TLS termination, round-robin, sticky sessions)
                      |--> streamlit :8501
                      |--> streamlit :8502
                      '--> streamlit :8503      all read the same database / HDFS cluster
```
Streamlit holds a WebSocket per session, so the proxy needs sticky sessions (nginx `ip_hash`) and WebSocket upgrade headers. The batch tier scales separately: more DataNodes / MapReduce tasks on a real Hadoop cluster; SQLite would be replaced by a server database (PostgreSQL / MongoDB) once several instances write concurrently. None of this is deployed in the eProject; the single-node setup is what was built and tested.

## Monitoring approach
1. **Application** — stage timings and page-load times in `perf_log`, shown in Data & Quality.
2. **Availability** — `scripts/healthcheck.py` every 5 minutes; `--report` prints availability %.
3. **Security** — `audit_log` (logins, lockouts, denied access, threshold changes, backups) in the Admin page.
4. **Reliability** — warning on the Admin page when no backup exists from the last 24 h.

## Compliance and standards
The project follows environmental-data conventions (ISO 8601 dates, SI units, tabular open formats) and common big-data practice (partitioned columnar-style layout, immutable raw data, lineage on the Data & Quality page). Personal data is limited to usernames and ticket text, which are access-controlled and encrypted at rest. This is good practice, not a legal compliance assessment.
