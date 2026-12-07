"""Security layer: bcrypt authentication against the DB, login lockout, role-based page access,
audit log, and Fernet (AES-128-CBC + HMAC) encryption helpers for data at rest.

Spec mapping: User Authentication and Authorization; Data Security (encryption)."""
import os, pathlib, datetime
import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from db import connect, now_utc, BASE

# ------------------------------------------------------------------ roles / page access
ROLES = ("admin", "analyst", "viewer")
_ALL = {"admin", "analyst", "viewer"}
_STAFF = {"admin", "analyst"}
PAGE_ACCESS = {  # ordered: this is also the sidebar order
    "Overview": _ALL,
    "Station Explorer": _ALL,
    "Live Stream": _STAFF,
    "MapReduce Explorer": _STAFF,
    "ML Lab": _STAFF,
    "Alerts Center": _ALL,
    "Data & Quality": _STAFF,
    "User Guide & FAQ": _ALL,
    "Support": _ALL,
    "Admin — Support Tickets": {"admin"},
    "Admin — Security & Backups": {"admin"},
}
# Demo account passwords are supplied through environment variables so no
# credentials are stored in the repository. Set EARTHSCAPE_ADMIN_PASSWORD,
# EARTHSCAPE_ANALYST_PASSWORD and EARTHSCAPE_VIEWER_PASSWORD before first run.
DEMO_USERS = [("admin", os.environ.get("EARTHSCAPE_ADMIN_PASSWORD", ""), "admin"),
              ("analyst", os.environ.get("EARTHSCAPE_ANALYST_PASSWORD", ""), "analyst"),
              ("viewer", os.environ.get("EARTHSCAPE_VIEWER_PASSWORD", ""), "viewer")]
MAX_FAILS, LOCK_WINDOW_S = 5, 300


def pages_for(role):
    return [p for p, roles in PAGE_ACCESS.items() if role in roles]


def can_access(role, page):
    return role in PAGE_ACCESS.get(page, set())


def can_edit_alerts(role):
    return role in _STAFF


# ------------------------------------------------------------------ passwords
def hash_password(pw):
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(pw, hashed):
    try:
        return bcrypt.checkpw(pw.encode("utf-8"), hashed.encode("ascii"))
    except (ValueError, AttributeError):
        return False


def ensure_demo_users(con=None):
    """Seed the three demo accounts; upgrade legacy (unsalted SHA-256) hashes to bcrypt."""
    own = con is None; con = con or connect()
    for u, p, r in DEMO_USERS:
        if not p:
            continue
        row = con.execute("SELECT password_hash FROM users WHERE username=?", (u,)).fetchone()
        if row is None:
            con.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?,?)", (u, hash_password(p), r))
        elif not str(row[0]).startswith("$2"):
            con.execute("UPDATE users SET password_hash=?, role=? WHERE username=?", (hash_password(p), r, u))
    con.commit()
    if own: con.close()


# ------------------------------------------------------------------ audit + lockout
def audit(username, event, detail="", con=None):
    own = con is None
    try:
        con = con or connect()
        con.execute("INSERT INTO audit_log(ts,username,event,detail) VALUES(?,?,?,?)",
                    (now_utc(), str(username)[:64], event, str(detail)[:300]))
        con.commit()
        if own: con.close()
    except Exception:  # auditing must never break the app
        pass


def lockout_seconds_left(username, con):
    """Seconds the account stays locked: >= MAX_FAILS failures within LOCK_WINDOW_S, none cleared by a success."""
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=LOCK_WINDOW_S)).strftime("%Y-%m-%d %H:%M:%S")
    ok = con.execute("SELECT MAX(ts) FROM audit_log WHERE username=? AND event='login_ok'", (username,)).fetchone()[0]
    since = max(since, ok) if ok else since
    rows = con.execute("SELECT ts FROM audit_log WHERE username=? AND event='login_failed' AND ts>? ORDER BY ts",
                       (username, since)).fetchall()
    if len(rows) < MAX_FAILS:
        return 0
    last = datetime.datetime.strptime(rows[-1][0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc)
    left = LOCK_WINDOW_S - (datetime.datetime.now(datetime.timezone.utc) - last).total_seconds()
    return max(0, int(left) + 1)


def authenticate(username, password, con=None):
    """Return dict(ok, role, message). Verifies a bcrypt hash stored in the users table."""
    own = con is None; con = con or connect()
    try:
        username = (username or "").strip()
        left = lockout_seconds_left(username, con) if username else 0
        if left:
            audit(username, "login_blocked", "account temporarily locked", con)
            return dict(ok=False, role=None, message=f"Too many failed attempts. Try again in {(left + 59) // 60} min.")
        row = con.execute("SELECT password_hash, role FROM users WHERE username=?", (username,)).fetchone()
        good = verify_password(password or "", row[0]) if row else (verify_password("x", _DUMMY) and False)
        if row and good:
            audit(username, "login_ok", f"role={row[1]}", con)
            return dict(ok=True, role=row[1], message="")
        audit(username, "login_failed", "bad credentials", con)
        return dict(ok=False, role=None, message="Invalid credentials.")
    finally:
        if own: con.close()


_DUMMY = bcrypt.hashpw(b"dummy", bcrypt.gensalt(rounds=12)).decode("ascii")  # equalises timing for unknown users

# ------------------------------------------------------------------ encryption at rest
KEY_PATH = BASE / "config" / "encryption.key"
PREFIX = "enc:v1:"


def get_fernet():
    env = os.environ.get("EARTHSCAPE_KEY")
    if env:
        return Fernet(env.encode())
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not KEY_PATH.exists():
        KEY_PATH.write_bytes(Fernet.generate_key())
        try: os.chmod(KEY_PATH, 0o600)
        except OSError: pass
    return Fernet(KEY_PATH.read_bytes().strip())


def encrypt_text(text):
    return PREFIX + get_fernet().encrypt(text.encode("utf-8")).decode("ascii")


def decrypt_text(value):
    """Decrypt a stored value; plaintext legacy values are returned unchanged."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    try:
        return get_fernet().decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        return "[unreadable - encryption key mismatch]"
