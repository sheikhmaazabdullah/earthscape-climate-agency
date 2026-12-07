"""Automated, ENCRYPTED backups (Non-Functional Requirement: Data Backup + Data Security).

  python src/backup.py                      create a backup now (run daily by the scheduled task)
  python src/backup.py --list               list backups
  python src/backup.py --verify FILE        decrypt + integrity-check a backup
  python src/backup.py --restore FILE --out restored.db     decrypt a .db.enc back to a SQLite file
  python src/backup.py --keep 14            retention (default 14 newest sets)

Each run writes database/backups/earthscape_<stamp>.db.enc + .sql.enc + .manifest.json.
Files are Fernet-encrypted with config/encryption.key (or env EARTHSCAPE_KEY). Keep the key apart
from the backups in production; for the eProject ZIP it is shipped in config/ so the examiner can restore."""
import sys, json, hashlib, sqlite3, tempfile, pathlib, argparse, datetime, os
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from db import DB_PATH, BASE
from security import get_fernet, audit

OUT = BASE / "database" / "backups"


def _sha(b): return hashlib.sha256(b).hexdigest()


def create_backup(keep=14, db_path=None, out_dir=None):
    db_path = pathlib.Path(db_path or DB_PATH); out = pathlib.Path(out_dir or OUT); out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    f = get_fernet()
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td) / "snap.db"
        src, dst = sqlite3.connect(db_path), sqlite3.connect(tmp)
        src.backup(dst)                      # consistent online snapshot (safe while the app is running)
        dst.close()
        con = sqlite3.connect(tmp)
        sql = "\n".join(con.iterdump()).encode("utf-8")
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        counts = {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}
        con.close(); src.close()
        db_bytes = tmp.read_bytes()
    db_enc, sql_enc = f.encrypt(db_bytes), f.encrypt(sql)
    (out / f"earthscape_{stamp}.db.enc").write_bytes(db_enc)
    (out / f"earthscape_{stamp}.sql.enc").write_bytes(sql_enc)
    manifest = dict(created=stamp, cipher="Fernet (AES-128-CBC + HMAC-SHA256)", plaintext_db_sha256=_sha(db_bytes),
                    db_enc_sha256=_sha(db_enc), sql_enc_sha256=_sha(sql_enc), row_counts=counts)
    (out / f"earthscape_{stamp}.manifest.json").write_text(json.dumps(manifest, indent=2))
    prune(keep, out)
    audit("system", "backup_created", f"earthscape_{stamp}")
    return dict(stamp=stamp, files=[f"earthscape_{stamp}.db.enc", f"earthscape_{stamp}.sql.enc"], row_counts=counts)


def list_backups(out_dir=None):
    out = pathlib.Path(out_dir or OUT)
    rows = []
    for m in sorted(out.glob("earthscape_*.manifest.json"), reverse=True):
        d = json.loads(m.read_text()); stamp = d["created"]
        size = sum((out / f"earthscape_{stamp}{e}").stat().st_size for e in (".db.enc", ".sql.enc") if (out / f"earthscape_{stamp}{e}").exists())
        rows.append(dict(stamp=stamp, size_kb=round(size / 1024, 1), records=d["row_counts"].get("climate_records")))
    return rows


def prune(keep=14, out_dir=None):
    out = pathlib.Path(out_dir or OUT)
    stamps = sorted((m.name[len("earthscape_"):-len(".manifest.json")] for m in out.glob("earthscape_*.manifest.json")), reverse=True)
    for s in stamps[keep:]:
        for e in (".db.enc", ".sql.enc", ".manifest.json"):
            (out / f"earthscape_{s}{e}").unlink(missing_ok=True)


def restore(path, dest):
    data = get_fernet().decrypt(pathlib.Path(path).read_bytes())
    pathlib.Path(dest).write_bytes(data)
    return dest


def verify(path):
    """Decrypt a .db.enc, check SQLite integrity and (if a manifest exists) the recorded hashes."""
    p = pathlib.Path(path)
    raw = p.read_bytes()
    data = get_fernet().decrypt(raw)
    with tempfile.TemporaryDirectory() as td:
        t = pathlib.Path(td) / "v.db"; t.write_bytes(data)
        con = sqlite3.connect(t); ok = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        n = con.execute("SELECT COUNT(*) FROM climate_records").fetchone()[0]; con.close()
    man = p.with_name(p.name.replace(".db.enc", ".manifest.json"))
    hashes_ok = None
    if man.exists():
        m = json.loads(man.read_text()); hashes_ok = (m["db_enc_sha256"] == _sha(raw) and m["plaintext_db_sha256"] == _sha(data))
    return dict(integrity_ok=ok, climate_records=n, hashes_ok=hashes_ok)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true"); ap.add_argument("--verify"); ap.add_argument("--restore")
    ap.add_argument("--out", default="restored_earthscape.db"); ap.add_argument("--keep", type=int, default=14)
    a = ap.parse_args()
    if a.list:
        for r in list_backups(): print(r)
    elif a.verify: print(verify(a.verify))
    elif a.restore: print("Restored to", restore(a.restore, a.out))
    else:
        r = create_backup(a.keep); print(f"Encrypted backup written: {r['files'][0]} (+ .sql.enc, manifest) records={r['row_counts'].get('climate_records')}")
