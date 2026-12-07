"""Configurable threshold alerts (spec: Notifications and Alerts).

Thresholds live in the database (table alert_config) so analysts/admins can change them from the
Alerts Center without touching code; DEFAULT_THRESHOLDS is the fallback and the baseline for the tests."""
DEFAULT_THRESHOLDS = dict(temp_c=42.0, rainfall_mm=100.0, co2_ppm=430.0)
THRESHOLDS = DEFAULT_THRESHOLDS            # backwards-compatible alias
LIMITS = dict(temp_c=(25.0, 60.0), rainfall_mm=(10.0, 500.0), co2_ppm=(380.0, 1000.0))  # sane editable ranges
LABELS = dict(temp_c="Heat threshold (°C)", rainfall_mm="Flood-risk threshold (mm / day)", co2_ppm="CO2 threshold (ppm)")


def get_thresholds(con=None):
    """Current thresholds: database values over defaults. Never raises (falls back to defaults)."""
    th = dict(DEFAULT_THRESHOLDS)
    try:
        from db import connect
        own = con is None; con = con or connect()
        for k, v in con.execute("SELECT key, value FROM alert_config"):
            if k in th: th[k] = float(v)
        if own: con.close()
    except Exception:
        pass
    return th


def validate(new):
    out = {}
    for k, (lo, hi) in LIMITS.items():
        try:
            v = float(new[k])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"{LABELS[k]}: a number is required")
        if not lo <= v <= hi:
            raise ValueError(f"{LABELS[k]} must be between {lo:g} and {hi:g}")
        out[k] = v
    return out


def save_thresholds(new, user, con=None):
    from db import connect, now_utc
    from security import audit
    clean = validate(new)
    own = con is None; con = con or connect()
    old = get_thresholds(con)
    for k, v in clean.items():
        con.execute("INSERT INTO alert_config(key,value,updated_by,updated_at) VALUES(?,?,?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_by=excluded.updated_by, updated_at=excluded.updated_at",
                    (k, v, user, now_utc()))
    con.commit()
    changes = ", ".join(f"{k}: {old[k]:g}->{clean[k]:g}" for k in clean if old[k] != clean[k]) or "no change"
    audit(user, "alert_thresholds_changed", changes, con)
    if own: con.close()
    return clean


def reset_thresholds(user, con=None):
    return save_thresholds(DEFAULT_THRESHOLDS, user, con)


def check(df, th=DEFAULT_THRESHOLDS):
    out=[]
    for _,r in df.iterrows():
        if r.temperature_c>=th["temp_c"]: out.append((r.date,r.station,"HEAT",f"{r.temperature_c}°C"))
        if r.rainfall_mm>=th["rainfall_mm"]: out.append((r.date,r.station,"FLOOD_RISK",f"{r.rainfall_mm}mm rain"))
        if r.co2_ppm>=th["co2_ppm"]: out.append((r.date,r.station,"CO2",f"{r.co2_ppm}ppm"))
    return out


def check_reading(r, th):
    """Alerts for ONE reading (dict) - used by the real-time stream. Returns [(type, detail)]."""
    out = []
    if r["temperature_c"] >= th["temp_c"]: out.append(("HEAT", f"{r['temperature_c']}°C"))
    if r["rainfall_mm"] >= th["rainfall_mm"]: out.append(("FLOOD_RISK", f"{r['rainfall_mm']}mm rain"))
    if r["co2_ppm"] >= th["co2_ppm"]: out.append(("CO2", f"{r['co2_ppm']}ppm"))
    return out
