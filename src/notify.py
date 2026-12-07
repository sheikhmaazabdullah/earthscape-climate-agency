"""Notifications: every alert that fires is written once (de-duplicated) to the `notifications` table,
the in-app notification log. Optional external delivery (email digest / webhook) switches on only
when environment variables are set - nothing is sent otherwise.

  EARTHSCAPE_SMTP_HOST, EARTHSCAPE_SMTP_PORT (587), EARTHSCAPE_SMTP_USER, EARTHSCAPE_SMTP_PASS,
  EARTHSCAPE_ALERT_TO (comma separated)      -> email digest of NEW High-severity alerts
  EARTHSCAPE_WEBHOOK_URL                      -> JSON POST of the same digest (Slack/Teams-style)"""
import os, json
import pandas as pd
from db import connect, now_utc

SEVERITY = {"HEAT": "High", "FLOOD_RISK": "High", "CO2": "Moderate"}
RECIPIENTS = "admin,analyst"   # roles that receive alert notifications; viewers see them read-only


def _external(rows):
    """Best-effort email/webhook digest. Returns a short delivery status string."""
    high = [r for r in rows if r["severity"] == "High"]
    if not high:
        return "in-app"
    status = ["in-app"]
    text = f"EarthScape: {len(high)} new High-severity alert(s)\n" + "\n".join(
        f"- {r['station']} {r['alert_type']} {r['detail']} ({r['date']})" for r in high[:20])
    host, to = os.environ.get("EARTHSCAPE_SMTP_HOST"), os.environ.get("EARTHSCAPE_ALERT_TO")
    if host and to:
        try:
            import smtplib
            from email.message import EmailMessage
            m = EmailMessage(); m["Subject"] = f"EarthScape alert digest ({len(high)})"
            m["From"] = os.environ.get("EARTHSCAPE_SMTP_USER", "earthscape@localhost"); m["To"] = to; m.set_content(text)
            with smtplib.SMTP(host, int(os.environ.get("EARTHSCAPE_SMTP_PORT", "587")), timeout=10) as s:
                s.starttls()
                if os.environ.get("EARTHSCAPE_SMTP_USER"):
                    s.login(os.environ["EARTHSCAPE_SMTP_USER"], os.environ.get("EARTHSCAPE_SMTP_PASS", ""))
                s.send_message(m)
            status.append("email")
        except Exception as e:
            status.append(f"email-failed({type(e).__name__})")
    url = os.environ.get("EARTHSCAPE_WEBHOOK_URL")
    if url:
        try:
            import requests
            requests.post(url, json={"text": text}, timeout=10).raise_for_status()
            status.append("webhook")
        except Exception as e:
            status.append(f"webhook-failed({type(e).__name__})")
    return "+".join(status)


def _insert(con, rows, channel):
    new = []
    for r in rows:
        cur = con.execute(
            "INSERT OR IGNORE INTO notifications(alert_key,created_at,channel,station,alert_type,severity,detail,recipients,delivery) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (r["alert_key"], now_utc(), channel, r["station"], r["alert_type"], r["severity"], r["detail"], RECIPIENTS, "in-app"))
        if cur.rowcount: new.append(r)
    return new


def dispatch(alerts_df, channel="batch", con=None):
    """Log alerts (DataFrame: date, station, type, detail) to the notification log. Returns counts."""
    own = con is None; con = con or connect()
    rows = [dict(alert_key=f"{str(a.date)[:10]}|{a.station}|{a.type}", date=str(a.date)[:10], station=a.station,
                 alert_type=a.type, severity=SEVERITY.get(a.type, "Moderate"), detail=a.detail)
            for a in alerts_df.itertuples()]
    new = _insert(con, rows, channel)
    delivery = _external(new) if new else "in-app"
    if delivery != "in-app" and new:
        keys = [r["alert_key"] for r in new]
        con.executemany("UPDATE notifications SET delivery=? WHERE alert_key=?", [(delivery, k) for k in keys])
    con.commit()
    if own: con.close()
    return dict(new=len(new), already_logged=len(rows) - len(new), delivery=delivery)


def dispatch_live(station, alert_type, detail, ts_iso, con=None):
    """One real-time (stream) alert -> notification log immediately."""
    own = con is None; con = con or connect()
    r = dict(alert_key=f"stream|{ts_iso}|{station}|{alert_type}", date=ts_iso[:19], station=station,
             alert_type=alert_type, severity=SEVERITY.get(alert_type, "Moderate"), detail=detail)
    new = _insert(con, [r], "stream")
    delivery = _external(new) if new else "in-app"
    if new and delivery != "in-app":
        con.execute("UPDATE notifications SET delivery=? WHERE alert_key=?", (delivery, r["alert_key"]))
    con.commit()
    if own: con.close()
    return bool(new)


def list_notifications(limit=500, con=None):
    own = con is None; con = con or connect()
    df = pd.read_sql_query("SELECT created_at, channel, station, alert_type AS type, severity, detail, recipients, delivery "
                           "FROM notifications ORDER BY notification_id DESC LIMIT ?", con, params=(limit,))
    if own: con.close()
    return df


def count(con=None):
    own = con is None; con = con or connect()
    n = con.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
    if own: con.close()
    return n
