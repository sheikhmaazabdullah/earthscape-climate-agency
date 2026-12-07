"""End-to-end test suite - run: python tests/run_tests.py  (real project data/code, cross-platform)

Mutating tests (logins, tickets, thresholds, notifications, backups) run against a TEMPORARY COPY of the
database with a temporary encryption key, so the submission database is never modified."""
import sys, os, pathlib, subprocess, shutil, tempfile, datetime, sqlite3, re
BASE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src")); sys.path.insert(0, str(BASE / "scripts"))
TMP = pathlib.Path(tempfile.mkdtemp(prefix="earthscape_tests_"))
shutil.copy(BASE / "database" / "earthscape.db", TMP / "test.db")
from cryptography.fernet import Fernet
os.environ["EARTHSCAPE_DB"] = str(TMP / "test.db")           # must be set BEFORE importing project modules
os.environ["EARTHSCAPE_KEY"] = Fernet.generate_key().decode()
os.environ.setdefault("EARTHSCAPE_ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("EARTHSCAPE_ANALYST_PASSWORD", "test-analyst-pw")
os.environ.setdefault("EARTHSCAPE_VIEWER_PASSWORD", "test-viewer-pw")
import pandas as pd
import db, security, alerts, notify, perf, tickets, backup, stream_engine
from ingest import load, write_partitioned
from ml_models import detect_anomalies, forecast_trend, correlations
from alerts import check, DEFAULT_THRESHOLDS

results = []
def T(name, cond, detail=""):
    results.append((name, "PASS" if cond else "FAIL", detail)); print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")

raw_csv = BASE / "data" / "raw" / "climate_records.csv"
con = db.connect(); security.ensure_demo_users(con)

# ---- authentication / RBAC (real bcrypt check against the users table)
T("TC01 Valid login (admin)", security.authenticate("admin", "test-admin-pw", con)["ok"])
T("TC02 Invalid login rejected", not security.authenticate("admin", "wrongpass", con)["ok"] and not security.authenticate("nobody", "x", con)["ok"])
T("TC03 RBAC roles distinct", len({security.authenticate(u, p, con)["role"] for u, p, _ in security.DEMO_USERS}) == 3)

# ---- data pipeline
df = load(raw_csv)
T("TC04 Ingestion loads dataset", len(df) == 9135, f"({len(df)} rows)")
T("TC05 Missing values handled at ingestion", df["temperature_c"].isna().sum() == 0, "(median imputation)")
try:
    bad = BASE / "data" / "raw" / "_bad.csv"; bad.write_text("a,b\n1,2\n"); load(bad); ok = False
except ValueError: ok = True
finally: bad.unlink(missing_ok=True)
T("TC06 Invalid file rejected with error", ok)
T("TC07 Partitioned storage writes 300 partitions", write_partitioned(df, TMP / "hdfs_sim_test") == 300)
_raw = raw_csv.read_text()
_m = subprocess.run([sys.executable, str(BASE / "mapreduce" / "mapper.py")], input=_raw, capture_output=True, text=True)
_r = subprocess.run([sys.executable, str(BASE / "mapreduce" / "reducer.py")], input="\n".join(sorted(_m.stdout.splitlines())), capture_output=True, text=True)
_lines = [l for l in _r.stdout.splitlines() if l.strip()]
T("TC08 MapReduce produces 300 monthly aggregates", len(_lines) == 300, f"({len(_lines)} lines)")
raw_df = pd.read_csv(raw_csv, parse_dates=["date"])
d = detect_anomalies(raw_df)
T("TC09 Anomaly detection finds injected anomalies", int(d.is_anomaly.sum()) == 30, f"({int(d.is_anomaly.sum())} found)")
_, py = forecast_trend(raw_df, "Karachi")
T("TC10 Karachi forecast is a warming trend", 0 < py < 0.5, f"({py:+.3f} C/yr)")
T("TC11 Correlation matrix is 4x4", correlations(d).shape == (4, 4))
T("TC12 Alert engine fires on thresholds", len(check(d, DEFAULT_THRESHOLDS)) == 578, f"({len(check(d, DEFAULT_THRESHOLDS))} alerts)")
_c = sqlite3.connect(BASE / "database" / "earthscape.db"); n = _c.execute("SELECT COUNT(*) FROM climate_records").fetchone()[0]; _c.close()
T("TC13 Database holds all records", n == 9135, f"({n} rows)")

# ---- security
hashes = [r[0] for r in con.execute("SELECT password_hash FROM users")]
T("TC14 Passwords stored as bcrypt hashes", len(hashes) == 3 and all(h.startswith("$2") for h in hashes) and not any("test-admin-pw" in h for h in hashes))
for _ in range(security.MAX_FAILS): security.authenticate("viewer", "bad", con)
lock = security.authenticate("viewer", "test-viewer-pw", con)
T("TC15 Account locks after 5 failed logins", not lock["ok"] and "Too many" in lock["message"], f"({lock['message']})")
pa = {r: security.pages_for(r) for r in security.ROLES}
T("TC16 Page access matrix enforced", len(pa["admin"]) == 11 and len(pa["analyst"]) == 9 and len(pa["viewer"]) == 5
  and not security.can_access("viewer", "ML Lab") and not security.can_access("analyst", "Admin — Support Tickets")
  and security.can_access("admin", "Admin — Security & Backups"), f"(admin {len(pa['admin'])}, analyst {len(pa['analyst'])}, viewer {len(pa['viewer'])} pages)")

# ---- alerts, notifications
alerts.save_thresholds(dict(temp_c=40, rainfall_mm=100, co2_ppm=430), "analyst", con)
lowered = len(check(d, alerts.get_thresholds(con)))
try: alerts.save_thresholds(dict(temp_c=5, rainfall_mm=100, co2_ppm=430), "analyst", con); rejected = False
except ValueError: rejected = True
alerts.reset_thresholds("analyst", con)
T("TC17 Alert thresholds editable, validated, persisted", lowered > 578 and rejected and alerts.get_thresholds(con) == DEFAULT_THRESHOLDS, f"(40 degC -> {lowered} alerts; reset OK)")
al = pd.DataFrame(check(d, DEFAULT_THRESHOLDS), columns=["date", "station", "type", "detail"])
r1, r2 = notify.dispatch(al, "batch", con), notify.dispatch(al, "batch", con)
T("TC18 Notification log is de-duplicated", r1["new"] == 578 and r2["new"] == 0 and r2["already_logged"] == 578, f"({r1['new']} new, then {r2['new']})")

# ---- real-time stream integrated with batch
eng = stream_engine.StreamEngine(raw_df, "Karachi", DEFAULT_THRESHOLDS, seed=1, month=6)
rd = [eng.next_reading() for _ in range(200)]
cs = stream_engine.combine_summary(raw_df, "Karachi", rd, DEFAULT_THRESHOLDS, month=6)
ok_alert = all((r["temperature_c"] >= 42) == any(t == "HEAT" for t, _ in r["alerts"]) for r in rd)
T("TC19 Stream engine + batch/stream combined view", len(rd) == 200 and ok_alert and cs["total_records"] == cs["batch_records"] + 200
  and cs["total_alerts"] == cs["batch_alerts"] + cs["stream_alerts"] and cs["stream_alerts"] > 0, f"({cs['stream_alerts']} stream alerts in 200 readings)")

# ---- support tickets (DB + encryption at rest)
tid = tickets.create("viewer", "Data issue", "Test message | with a pipe", con)
stored = con.execute("SELECT message FROM support_tickets WHERE ticket_id=?", (tid,)).fetchone()[0]
back = tickets.list_all(con).query("ticket_id==@tid").iloc[0]
tickets.set_status(tid, "Resolved", "admin", con)
T("TC20 Ticket stored in DB, message encrypted at rest", stored.startswith("enc:v1:") and "pipe" not in stored and back.message == "Test message | with a pipe"
  and con.execute("SELECT status FROM support_tickets WHERE ticket_id=?", (tid,)).fetchone()[0] == "Resolved")

# ---- encrypted backups
KEY1 = os.environ["EARTHSCAPE_KEY"]
bk = TMP / "backups"; res = backup.create_backup(keep=2, db_path=TMP / "test.db", out_dir=bk)
enc = bk / res["files"][0]
head = enc.read_bytes()[:16]
v = backup.verify(enc); restored = backup.restore(enc, TMP / "restored.db")
n_r = sqlite3.connect(restored).execute("SELECT COUNT(*) FROM climate_records").fetchone()[0]
T("TC21 Encrypted backup round-trip (create, verify, restore)", head != b"SQLite format 3\x00" and v["integrity_ok"] and v["hashes_ok"] and n_r == 9135, f"(restored {n_r} records)")
os.environ["EARTHSCAPE_KEY"] = Fernet.generate_key().decode()
os.environ.setdefault("EARTHSCAPE_ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("EARTHSCAPE_ANALYST_PASSWORD", "test-analyst-pw")
os.environ.setdefault("EARTHSCAPE_VIEWER_PASSWORD", "test-viewer-pw")
try: backup.verify(enc); wrong = False
except Exception: wrong = True
T("TC22 Backup unreadable with a different key", wrong)
os.environ["EARTHSCAPE_KEY"] = KEY1

# ---- performance monitoring
bres = perf.benchmark(); stages = {r["stage"] for r in bres}
logged = {r[0] for r in con.execute("SELECT DISTINCT stage FROM perf_log")}
T("TC23 Performance benchmark times 8 pipeline stages and stores them", len(stages) == 8 and stages <= logged and all(r["seconds"] >= 0 for r in bres),
  f"({sum(r['seconds'] for r in bres):.2f} s total)")

# ---- documentation
guide = (BASE / "docs" / "USER_GUIDE.md").read_text(encoding="utf-8")
faq_n = len(re.findall(r"^### ", guide.split("## FAQ", 1)[1].split("## Glossary", 1)[0], flags=re.M))
T("TC24 User guide covers every page; FAQ has 10+ questions", all(p in guide for p in security.PAGE_ACCESS) and faq_n >= 10, f"({faq_n} FAQ entries)")

# ---- TLS certificate
try:
    import make_cert
    make_cert.CERTS = TMP / "certs"; crt, key = make_cert.make(force=True)
    from cryptography import x509
    cert = x509.load_pem_x509_certificate(crt.read_bytes())
    T("TC25 Self-signed TLS certificate generated for HTTPS", "localhost" in cert.subject.rfc4514_string() and key.exists())
except Exception as e:
    T("TC25 Self-signed TLS certificate generated for HTTPS", False, repr(e))

# ---- UI smoke test: every role opens every page it is allowed (skipped if streamlit is not installed)
try:
    from streamlit.testing.v1 import AppTest
    import warnings; warnings.filterwarnings("ignore")
    con.execute("DELETE FROM audit_log"); con.commit()
    bad_pages, n_pages = [], 0
    for user, pw in [("viewer", "test-viewer-pw"), ("analyst", "test-analyst-pw"), ("admin", "test-admin-pw")]:
        at = AppTest.from_file(str(BASE / "app.py"), default_timeout=90).run()
        at.text_input[0].set_value(user); at.text_input[1].set_value(pw); at.button[0].click().run()
        for pg in at.sidebar.radio[0].options:
            at.sidebar.radio[0].set_value(pg).run(); n_pages += 1
            if len(at.exception): bad_pages.append(f"{user}:{pg}")
    T(f"TC26 UI smoke test - all {n_pages} role/page combinations render without errors", not bad_pages and n_pages == 25, f"({bad_pages or 'viewer 5 + analyst 9 + admin 11 pages'})")
except ImportError:
    print("[SKIP] TC26 UI smoke test (streamlit not installed)")

con.close()
passed = sum(1 for _, s, _ in results if s == "PASS")
print(f"\n{passed}/{len(results)} tests passed")
stamp = datetime.date.today().strftime("%d %b %Y")
pathlib.Path(BASE / "tests" / "TEST_RESULTS.md").write_text(
    f"# Test Results - {stamp}\n\n| Test Case | Result | Detail |\n|---|---|---|\n" + "\n".join(f"| {n} | {s} | {dt} |" for n, s, dt in results)
    + f"\n\n**{passed}/{len(results)} tests passed.**\n\nMutating tests run on a temporary copy of the database; the submission database is not modified.\n", encoding="utf-8")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if passed == len(results) else 1)
