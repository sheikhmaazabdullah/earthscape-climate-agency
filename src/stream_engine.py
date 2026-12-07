"""Real-time stream engine (spec: Real-time Data Processing, integrated with batch processing).

Generates sensor readings whose statistics come from the BATCH dataset (per station + calendar month),
keeps a rolling window, scores each reading against the batch baseline and raises threshold alerts.
Used by the dashboard's Live Stream page and by streaming/simulate_stream.py (CLI)."""
import random, datetime
from collections import deque
import numpy as np
import pandas as pd
from alerts import check, check_reading, DEFAULT_THRESHOLDS


class StreamEngine:
    def __init__(self, df_batch, station, thresholds=None, window=10, inject_events=True, seed=None, month=None):
        self.station, self.th = station, dict(thresholds or DEFAULT_THRESHOLDS)
        self.window, self.inject, self.seq = deque(maxlen=window), inject_events, 0
        self.rng = random.Random(seed)
        self.month = month or datetime.date.today().month
        d = df_batch[(df_batch.station == station) & (df_batch.date.dt.month == self.month)]
        if d.empty: d = df_batch[df_batch.station == station]
        self.base = dict(t_mu=float(d.temperature_c.mean()), t_sd=max(float(d.temperature_c.std()), 0.5),
                         r_mu=float(d.rainfall_mm.mean()), h_mu=float(d.humidity_pct.mean()),
                         h_sd=max(float(d.humidity_pct.std()), 1.0), c_mu=float(d.co2_ppm.mean()),
                         c_sd=max(float(d.co2_ppm.std()), 0.5))

    def next_reading(self):
        b, g = self.base, self.rng
        temp = g.gauss(b["t_mu"], b["t_sd"])
        rain = max(0.0, g.expovariate(1 / max(b["r_mu"], 0.5)) if g.random() < 0.35 else 0.0)
        hum = min(100.0, max(0.0, g.gauss(b["h_mu"], b["h_sd"])))
        co2 = g.gauss(b["c_mu"], b["c_sd"])
        injected = None
        if self.inject and g.random() < 0.10:   # demo mode: force an extreme event so alerts are visible
            injected = g.choice(["HEAT", "FLOOD_RISK", "CO2"])
            if injected == "HEAT": temp = self.th["temp_c"] + g.uniform(0.5, 4)
            elif injected == "FLOOD_RISK": rain = self.th["rainfall_mm"] + g.uniform(5, 60)
            else: co2 = self.th["co2_ppm"] + g.uniform(1, 20)
        r = dict(seq=self.seq, ts=datetime.datetime.now(), station=self.station, temperature_c=round(temp, 2),
                 rainfall_mm=round(rain, 2), humidity_pct=round(hum, 1), co2_ppm=round(co2, 1))
        self.window.append(r["temperature_c"]); self.seq += 1
        r["rolling_avg_temp"] = round(sum(self.window) / len(self.window), 2)
        r["temp_z"] = round((r["temperature_c"] - b["t_mu"]) / b["t_sd"], 2)
        r["is_anomaly"] = abs(r["temp_z"]) > 3
        r["alerts"] = check_reading(r, self.th)
        r["injected"] = injected is not None
        return r


def combine_summary(df_batch, station, readings, thresholds=None, month=None):
    """Batch + stream numbers side by side for one station (the 'seamless integration' view)."""
    th = dict(thresholds or DEFAULT_THRESHOLDS)
    b = df_batch[df_batch.station == station]
    s = pd.DataFrame(readings) if readings else pd.DataFrame(columns=["temperature_c", "rainfall_mm", "alerts"])
    b_alerts = len(check(b, th))
    s_alerts = int(sum(len(a) for a in s["alerts"])) if len(s) else 0
    bm = b[b.date.dt.month == month] if month else b      # like-for-like: same calendar month as the stream baseline
    b_mean = float(bm.temperature_c.mean())
    s_mean = float(s.temperature_c.mean()) if len(s) else float("nan")
    return dict(batch_records=len(b), stream_records=len(s), total_records=len(b) + len(s),
                batch_mean_temp=round(b_mean, 2), stream_mean_temp=round(s_mean, 2) if len(s) else None,
                delta_temp=round(s_mean - b_mean, 2) if len(s) else None,
                batch_alerts=b_alerts, stream_alerts=s_alerts, total_alerts=b_alerts + s_alerts)
