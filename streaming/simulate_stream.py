"""Real-time simulator (CLI): one sensor reading per second with rolling average and alert check.
Uses the same engine as the dashboard's Live Stream page, so numbers are consistent.
  python streaming/simulate_stream.py [--station Karachi] [--interval 1] [--count 0] [--no-inject]"""
import sys, time, argparse, pathlib
BASE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
import pandas as pd
from stream_engine import StreamEngine
from alerts import get_thresholds

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--station", default="Karachi"); ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--count", type=int, default=0, help="0 = run until Ctrl+C")
    ap.add_argument("--no-inject", action="store_true", help="do not force demo extreme events")
    a = ap.parse_args()
    df = pd.read_csv(BASE / "data" / "raw" / "climate_records.csv", parse_dates=["date"])
    eng = StreamEngine(df, a.station, get_thresholds(), inject_events=not a.no_inject)
    print(f"Streaming EarthScape sensor feed (Ctrl+C to stop) — station={a.station}")
    n = 0
    try:
        while a.count == 0 or n < a.count:
            r = eng.next_reading(); n += 1
            flag = "".join(f"  <-- ALERT: {t} ({d})" for t, d in r["alerts"])
            print(f"{r['ts']:%H:%M:%S} temp={r['temperature_c']}°C rain={r['rainfall_mm']}mm hum={r['humidity_pct']}% "
                  f"co2={r['co2_ppm']}ppm rolling_avg={r['rolling_avg_temp']:.2f} z={r['temp_z']:+.1f}{flag}", flush=True)
            time.sleep(a.interval)
    except KeyboardInterrupt:
        print("\nStream stopped.")
