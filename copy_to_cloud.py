"""
copy_to_cloud.py — copy the local Backstage (backstage.db + uploads/) to production
===================================================================================
One-off move from your Mac to Neon + Cloudinary. Every record keeps its id, so
links between posts, needs, colors and formulas survive. Any local photo URL
(http://127.0.0.1:5050/uploads/... or localhost) is uploaded to Cloudinary and
the record is rewritten to the Cloudinary URL.

    DATABASE_URL=... CLOUDINARY_URL=... python3 copy_to_cloud.py            # dry run
    DATABASE_URL=... CLOUDINARY_URL=... python3 copy_to_cloud.py --apply

Refuses to write into a database that already has records, unless --merge
(then records with the same id are overwritten by the local copy).
"""

import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_DB = os.getenv("BACKSTAGE_DB_PATH") or os.path.join(HERE, "backstage.db")
UPLOAD_DIR = os.path.join(HERE, "uploads")
LOCAL_URL = re.compile(r"https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0)(?::\d+)?/uploads/([\w.\-]+)")


def local_rows(path=LOCAL_DB):
    c = sqlite3.connect(path)
    rows = c.execute("SELECT id, table_id, fields FROM records ORDER BY table_id, id").fetchall()
    c.close()
    return [(rid, tid, json.loads(f or "{}")) for rid, tid, f in rows]


def rewrite(value, upload, cache):
    """Replace every local upload URL inside value (any nesting) using upload(name)."""
    if isinstance(value, str):
        def swap(m):
            name = m.group(1)
            if name not in cache:
                cache[name] = upload(name)
            return cache[name]
        return LOCAL_URL.sub(swap, value)
    if isinstance(value, list):
        return [rewrite(v, upload, cache) for v in value]
    if isinstance(value, dict):
        return {k: rewrite(v, upload, cache) for k, v in value.items()}
    return value


def cloud_upload(name):
    import cloud
    path = os.path.join(UPLOAD_DIR, name)
    if not os.path.exists(path):
        raise SystemExit(f"Missing local file uploads/{name}; nothing was written.")
    with open(path, "rb") as f:
        return cloud.upload_to_cloudinary(f.read(), name, folder="backstage/uploads")


def main(argv):
    apply, merge = "--apply" in argv, "--merge" in argv
    for var in ("DATABASE_URL", "CLOUDINARY_URL"):
        if not os.getenv(var):
            raise SystemExit(f"Set {var} first (the production value).")
    rows = local_rows()
    names = sorted({m.group(1) for _, _, f in rows for m in LOCAL_URL.finditer(json.dumps(f))})
    missing = [n for n in names if not os.path.exists(os.path.join(UPLOAD_DIR, n))]
    if missing:
        raise SystemExit(f"Local files missing from uploads/: {', '.join(missing)}")

    import db   # connects to DATABASE_URL (Neon) at import
    with db.engine.connect() as conn:   # read-only until --apply
        has_table = conn.execute(db.text(
            "SELECT to_regclass('public.records') IS NOT NULL")).scalar()
        existing = conn.execute(db.text("SELECT COUNT(*) FROM records")).scalar() if has_table else 0
    tables = {}
    for _, tid, _ in rows:
        tables[tid] = tables.get(tid, 0) + 1
    print(f"Local: {len(rows)} records {tables}; {len(names)} photos to move to Cloudinary.")
    print(f"Target already has {existing} records.")
    if existing and not merge:
        raise SystemExit("Target is not empty. Re-run with --merge to overwrite matching ids.")
    if not apply:
        print("Dry run: nothing written. Re-run with --apply.")
        return

    db.init_db()
    cache = {}
    for rid, tid, fields in rows:
        db.upsert_record(tid, rid, rewrite(fields, cloud_upload, cache))
    print(f"Copied {len(rows)} records and moved {len(cache)} photos.")


if __name__ == "__main__":
    main(sys.argv[1:])
