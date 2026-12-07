# Test Results - 07 Dec 2026

| Test Case | Result | Detail |
|---|---|---|
| TC01 Valid login (admin) | PASS |  |
| TC02 Invalid login rejected | PASS |  |
| TC03 RBAC roles distinct | PASS |  |
| TC04 Ingestion loads dataset | PASS | (9135 rows) |
| TC05 Missing values handled at ingestion | PASS | (median imputation) |
| TC06 Invalid file rejected with error | PASS |  |
| TC07 Partitioned storage writes 300 partitions | PASS |  |
| TC08 MapReduce produces 300 monthly aggregates | PASS | (300 lines) |
| TC09 Anomaly detection finds injected anomalies | PASS | (30 found) |
| TC10 Karachi forecast is a warming trend | PASS | (+0.065 C/yr) |
| TC11 Correlation matrix is 4x4 | PASS |  |
| TC12 Alert engine fires on thresholds | PASS | (578 alerts) |
| TC13 Database holds all records | PASS | (9135 rows) |
| TC14 Passwords stored as bcrypt hashes | PASS |  |
| TC15 Account locks after 5 failed logins | PASS | (Too many failed attempts. Try again in 5 min.) |
| TC16 Page access matrix enforced | PASS | (admin 11, analyst 9, viewer 5 pages) |
| TC17 Alert thresholds editable, validated, persisted | PASS | (40 degC -> 613 alerts; reset OK) |
| TC18 Notification log is de-duplicated | PASS | (578 new, then 0) |
| TC19 Stream engine + batch/stream combined view | PASS | (24 stream alerts in 200 readings) |
| TC20 Ticket stored in DB, message encrypted at rest | PASS |  |
| TC21 Encrypted backup round-trip (create, verify, restore) | PASS | (restored 9135 records) |
| TC22 Backup unreadable with a different key | PASS |  |
| TC23 Performance benchmark times 8 pipeline stages and stores them | PASS | (1.14 s total) |
| TC24 User guide covers every page; FAQ has 10+ questions | PASS | (14 FAQ entries) |
| TC25 Self-signed TLS certificate generated for HTTPS | PASS |  |
| TC26 UI smoke test - all 25 role/page combinations render without errors | PASS | (viewer 5 + analyst 9 + admin 11 pages) |

**26/26 tests passed.**

Mutating tests run on a temporary copy of the database; the submission database is not modified.
