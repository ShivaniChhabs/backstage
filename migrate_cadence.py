"""
migrate_cadence.py — one-off (Dec 10, 2026): Series weekday → rotation
=======================================================================
Posts moved from Mon–Fri to every other day. Each Series row swaps its
weekday for a rotation number (Mon→1 … Fri→5, Annual stays Annual), and the
cadence_start setting is saved if it isn't set. Safe to run twice.

    python3 migrate_cadence.py                      # local backstage.db, dry run
    python3 migrate_cadence.py --apply
    DATABASE_URL=... python3 migrate_cadence.py --apply   # Neon
"""

import json
import sys

from dotenv import load_dotenv

load_dotenv()
import db  # noqa: E402  (reads DATABASE_URL at import)
from backstage import DEFAULT_CADENCE_START  # noqa: E402

TURN = {"Mon": "1", "Tue": "2", "Wed": "3", "Thu": "4", "Fri": "5", "Annual": "Annual"}


def main(apply):
    print("Target:", "Neon" if db.PG else "local backstage.db")
    with db.engine.connect() as conn:
        rows = conn.execute(db.text(
            "SELECT id, fields FROM records WHERE table_id = 'series'")).fetchall()
    changes = []
    for rid, raw in rows:
        f = json.loads(raw or "{}")
        if "weekday" not in f:
            continue
        new = {k: v for k, v in f.items() if k != "weekday"}
        if f["weekday"] in TURN and not new.get("rotation"):
            new["rotation"] = TURN[f["weekday"]]
        changes.append((rid, new))
        print(f"  {f.get('name')}: weekday {f['weekday']} → rotation {new.get('rotation')}")
    start = db.get_setting("cadence_start")
    print(f"  cadence_start: {start or 'unset → ' + DEFAULT_CADENCE_START}")
    if not apply:
        print(f"Dry run: {len(changes)} series to change. Re-run with --apply.")
        return
    for rid, new in changes:
        db.upsert_record("series", rid, new)
    if not start:
        db.set_setting("cadence_start", DEFAULT_CADENCE_START)
    print(f"Changed {len(changes)} series.")


if __name__ == "__main__":
    main("--apply" in sys.argv)
