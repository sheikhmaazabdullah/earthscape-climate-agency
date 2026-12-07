"""Shared SQLite access + schema (idempotent, safe to call on an existing database).

Every module that touches database/earthscape.db goes through connect(), which makes
sure all tables exist and upgrades older databases (e.g. adds ticket columns)."""
import sqlite3, pathlib, os

BASE = pathlib.Path(__file__).resolve().parents[1]
DB_PATH = pathlib.Path(os.environ.get("EARTHSCAPE_DB") or BASE / "database" / "earthscape.db")  # env override used by the tests

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT, role TEXT);
CREATE TABLE IF NOT EXISTS stations(station_id INTEGER PRIMARY KEY, name TEXT UNIQUE, latitude REAL, longitude REAL);
CREATE TABLE IF NOT EXISTS climate_records(record_id INTEGER PRIMARY KEY, station_id INTEGER REFERENCES stations, date TEXT, source TEXT, temperature_c REAL, rainfall_mm REAL, humidity_pct REAL, co2_ppm REAL);
CREATE TABLE IF NOT EXISTS alerts(alert_id INTEGER PRIMARY KEY, station TEXT, date TEXT, type TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS support_tickets(ticket_id INTEGER PRIMARY KEY, username TEXT, category TEXT, message TEXT, status TEXT DEFAULT 'Open', created_at TEXT);
CREATE TABLE IF NOT EXISTS alert_config(key TEXT PRIMARY KEY, value REAL NOT NULL, updated_by TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS notifications(notification_id INTEGER PRIMARY KEY, alert_key TEXT UNIQUE, created_at TEXT, channel TEXT, station TEXT, alert_type TEXT, severity TEXT, detail TEXT, recipients TEXT, delivery TEXT);
CREATE TABLE IF NOT EXISTS audit_log(event_id INTEGER PRIMARY KEY, ts TEXT, username TEXT, event TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS perf_log(entry_id INTEGER PRIMARY KEY, ts TEXT, stage TEXT, seconds REAL, rows INTEGER, note TEXT);
CREATE INDEX IF NOT EXISTS idx_audit_user_ts ON audit_log(username, ts);
CREATE INDEX IF NOT EXISTS idx_perf_stage ON perf_log(stage, ts);
"""


def ensure_schema(con):
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(support_tickets)")}
    for name, ddl in (("category", "TEXT"), ("created_at", "TEXT")):
        if name not in cols:  # database created by the first (v1) build_db.py
            con.execute(f"ALTER TABLE support_tickets ADD COLUMN {name} {ddl}")
    con.commit()


def connect(path=None):
    p = pathlib.Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=15)
    ensure_schema(con)
    return con


def now_utc():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
