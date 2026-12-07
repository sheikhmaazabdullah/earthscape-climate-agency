"""Support tickets stored in the database; message text is encrypted at rest (Fernet)."""
import pandas as pd
from db import connect, now_utc
from security import encrypt_text, decrypt_text, audit

STATUSES = ("Open", "In progress", "Resolved")
CATEGORIES = ["Data issue", "Chart / dashboard", "Alert question", "Feature request", "Other"]


def create(username, category, message, con=None):
    message = (message or "").strip()
    if not message: raise ValueError("empty message")
    if len(message) > 4000: raise ValueError("message too long (max 4000 characters)")
    own = con is None; con = con or connect()
    cur = con.execute("INSERT INTO support_tickets(username,category,message,status,created_at) VALUES(?,?,?,?,?)",
                      (username, category if category in CATEGORIES else "Other", encrypt_text(message), "Open", now_utc()))
    con.commit(); tid = cur.lastrowid
    audit(username, "ticket_created", f"#{tid} {category}", con)
    if own: con.close()
    return tid


def list_all(con=None):
    own = con is None; con = con or connect()
    df = pd.read_sql_query("SELECT ticket_id, created_at, username, category, status, message FROM support_tickets ORDER BY ticket_id DESC", con)
    if own: con.close()
    df["message"] = df["message"].map(decrypt_text)
    return df


def set_status(ticket_id, status, by, con=None):
    if status not in STATUSES: raise ValueError("bad status")
    own = con is None; con = con or connect()
    con.execute("UPDATE support_tickets SET status=? WHERE ticket_id=?", (status, int(ticket_id)))
    con.commit(); audit(by, "ticket_status", f"#{ticket_id} -> {status}", con)
    if own: con.close()


def import_legacy(path, con=None):
    """One-off import of the v1 flat-file tickets (data/support_tickets.txt) into the database."""
    import pathlib
    p = pathlib.Path(path)
    if not p.exists(): return 0
    n = 0
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = [x.strip() for x in ln.split("|")]
        if len(parts) >= 3 and parts[2]:
            create(parts[0] or "unknown", parts[1], " | ".join(parts[2:]), con); n += 1
    p.rename(p.with_suffix(".migrated.txt"))
    return n
