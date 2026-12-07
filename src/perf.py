"""Performance monitoring: stage timings are stored in the perf_log table.

record()/timed() are called by ingest.py and by the dashboard (page-load time); benchmark() times
the whole pipeline on demand (Data & Quality -> Performance & monitoring)."""
import time, sys, subprocess, tempfile, pathlib, contextlib
import pandas as pd
from db import connect, now_utc, BASE

try:
    import psutil
except ImportError:  # optional
    psutil = None


def record(stage, seconds, rows=None, note="", con=None):
    """Best-effort: monitoring must never break the thing being monitored."""
    try:
        own = con is None; con = con or connect()
        con.execute("INSERT INTO perf_log(ts,stage,seconds,rows,note) VALUES(?,?,?,?,?)",
                    (now_utc(), stage, round(float(seconds), 4), None if rows is None else int(rows), note))
        con.commit()
        if own: con.close()
    except Exception:
        pass


@contextlib.contextmanager
def timed(stage, rows=None, note=""):
    t = time.perf_counter()
    yield
    record(stage, time.perf_counter() - t, rows, note)


def benchmark():
    """Time every pipeline stage once on the real project data. Returns list of dicts and stores them."""
    from ingest import load, write_partitioned
    from ml_models import detect_anomalies, forecast_trend, correlations
    from alerts import check, get_thresholds
    raw = BASE / "data" / "raw" / "climate_records.csv"
    out = []

    def stage(name, fn, note=""):
        t = time.perf_counter(); rows = fn(); sec = time.perf_counter() - t
        record(name, sec, rows, note); out.append(dict(stage=name, seconds=round(sec, 4), rows=rows, note=note))

    holder = {}
    def _ingest(): holder["df"] = load(raw, log_perf=False); return len(holder["df"])
    def _partition():
        with tempfile.TemporaryDirectory() as d: return write_partitioned(holder["df"], d)
    def _mapreduce():
        text = raw.read_text()
        m = subprocess.run([sys.executable, str(BASE / "mapreduce" / "mapper.py")], input=text, capture_output=True, text=True)
        s = "\n".join(sorted(m.stdout.splitlines()))
        r = subprocess.run([sys.executable, str(BASE / "mapreduce" / "reducer.py")], input=s, capture_output=True, text=True)
        return len([l for l in r.stdout.splitlines() if l.strip()])
    def _anom(): holder["d"] = detect_anomalies(holder["df"]); return len(holder["d"])
    def _fc():
        for st in sorted(holder["df"].station.unique()): forecast_trend(holder["df"], st)
        return holder["df"].station.nunique()
    def _corr(): return correlations(holder["d"]).size
    def _alerts(): return len(check(holder["d"], get_thresholds()))
    def _dbq():
        con = connect(); n = con.execute("SELECT COUNT(*) FROM climate_records").fetchone()[0]
        con.execute("SELECT s.name, AVG(temperature_c) FROM climate_records c JOIN stations s USING(station_id) GROUP BY s.name").fetchall()
        con.close(); return n

    stage("ingest", _ingest, "read + validate + impute")
    stage("partition_write", _partition, "300 partitions (temp dir)")
    stage("mapreduce", _mapreduce, "mapper | sort | reducer (local Streaming)")
    stage("ml_anomaly", _anom, "z-score (+ Isolation Forest if sklearn)")
    stage("ml_forecast", _fc, "linear trend, 5 stations")
    stage("ml_correlation", _corr, "4x4 matrix")
    stage("alerts_check", _alerts, "threshold scan")
    stage("db_query", _dbq, "count + join/aggregate")
    return out


def latest_benchmark(con=None):
    """Most recent value per pipeline stage (excludes page-load rows)."""
    own = con is None; con = con or connect()
    df = pd.read_sql_query("SELECT stage, seconds, rows, note, ts FROM perf_log WHERE stage NOT LIKE 'page:%' ORDER BY entry_id", con)
    if own: con.close()
    return df.groupby("stage", as_index=False).tail(1).reset_index(drop=True) if not df.empty else df


def page_summary(con=None):
    own = con is None; con = con or connect()
    df = pd.read_sql_query("SELECT REPLACE(stage,'page:','') AS page, COUNT(*) AS loads, ROUND(AVG(seconds),3) AS avg_s, "
                           "ROUND(MAX(seconds),3) AS max_s FROM perf_log WHERE stage LIKE 'page:%' GROUP BY stage ORDER BY avg_s DESC", con)
    if own: con.close()
    return df


def system_snapshot():
    """CPU / memory / disk utilisation (needs psutil; returns None if unavailable)."""
    if psutil is None:
        return None
    return dict(cpu_pct=psutil.cpu_percent(interval=0.2), mem_pct=psutil.virtual_memory().percent,
                mem_used_gb=round(psutil.virtual_memory().used / 2**30, 2),
                disk_pct=psutil.disk_usage(str(BASE)).percent, cores=psutil.cpu_count())
