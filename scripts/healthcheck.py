"""Uptime probe: GET the Streamlit health endpoint and append the result to database/healthcheck.log.
Run it every few minutes (Task Scheduler / cron) to MEASURE availability against the 99% target.
  python scripts/healthcheck.py [url]          default http://localhost:8501/_stcore/health
  python scripts/healthcheck.py --report       availability % from the log"""
import sys, ssl, time, pathlib, datetime, urllib.request
LOG = pathlib.Path(__file__).resolve().parents[1] / "database" / "healthcheck.log"

def probe(url):
    ctx = ssl._create_unverified_context() if url.startswith("https") else None   # self-signed cert
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=5, context=ctx) as r:
            ok = r.status == 200
    except Exception:
        ok = False
    return ok, time.perf_counter() - t

if __name__ == "__main__":
    if "--report" in sys.argv:
        rows = [l.split(",") for l in LOG.read_text().splitlines()] if LOG.exists() else []
        up = sum(1 for r in rows if r[1] == "UP")
        print(f"{len(rows)} probes, availability {100 * up / len(rows):.2f} %" if rows else "no probes logged yet")
    else:
        url = next((a for a in sys.argv[1:] if a.startswith("http")), "http://localhost:8501/_stcore/health")
        ok, dt = probe(url)
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG, "a") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S},{'UP' if ok else 'DOWN'},{dt:.3f}\n")
        print("UP" if ok else "DOWN", f"{dt:.3f}s")
