"""
db.py — Backstage
=================
Database abstraction layer. All SQL lives here — app.py and the frontend never
touch the database directly.

Dual-mode operation
-------------------
The module detects its environment at import time by checking the DATABASE_URL
environment variable:

  - DATABASE_URL is SET   → PostgreSQL via pg8000 + SQLAlchemy (Vercel / production)
  - DATABASE_URL is UNSET → SQLite via SQLAlchemy (local development)

This means local development requires zero setup — just run python3 app.py and
a SQLite file (backstage.db) is created automatically in the project directory.

Driver choice: pg8000 (not psycopg2)
--------------------------------------
Vercel's serverless Python environment does not include the native system libraries
that psycopg2 requires (libpq). pg8000 is a pure-Python PostgreSQL driver that works
everywhere Python does, including Vercel serverless functions.

SQLAlchemy is used as the query interface for both backends so the query code is
identical regardless of which database is in use. NullPool is used for PostgreSQL
so SQLAlchemy doesn't try to maintain a connection pool across serverless invocations
(each Vercel request gets a fresh connection, which is then immediately closed).

Schema design
-------------
A single 'records' table holds all data from every Backstage table:

    id         TEXT PRIMARY KEY   -- record ID (e.g. "recABC123")
    table_id   TEXT NOT NULL      -- which table this record belongs to
    fields     TEXT NOT NULL      -- all record fields as a JSON string
    updated_at TEXT               -- ISO 8601 timestamp of last update

All record fields (title, caption, status, slides, post_date, etc.)
are stored as a single JSON string in the 'fields' column. This keeps the schema
flexible — new fields can be added to records without any database migration.
"""

import os
import json
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

DATABASE_URL = os.getenv("DATABASE_URL")


# ── Engine setup ──────────────────────────────────────────────────────────────

if DATABASE_URL:
    # Production (Vercel): PostgreSQL via pg8000
    #
    # Why strip ?sslmode=require from the URL?
    # Neon's connection string includes ?sslmode=require, which is a libpq parameter.
    # pg8000 does not understand libpq-style URL parameters — it uses ssl_context instead.
    # We strip all query params from the URL and pass the SSL context separately.
    import ssl
    pg_url = DATABASE_URL.replace("postgresql://", "postgresql+pg8000://", 1)
    pg_url = pg_url.split("?")[0]  # strip ?sslmode=require and any other query params

    # Verify Neon's certificate (it is publicly trusted). certifi supplies the CA
    # bundle so this works on Vercel, whose runtime may not ship system CAs.
    import certifi
    ssl_ctx = ssl.create_default_context(cafile=certifi.where())

    # NullPool: do not maintain a connection pool. Each request gets a fresh
    # connection that is closed immediately when the 'with engine.connect()' block exits.
    # This is correct for serverless where there is no persistent process to hold a pool.
    engine = create_engine(pg_url, connect_args={"ssl_context": ssl_ctx}, poolclass=NullPool)
    PG = True

else:
    # Local development: SQLite
    # The database file is created automatically in the project root directory.
    # It is gitignored so each developer has their own local copy.
    # BACKSTAGE_DB_PATH lets tests use a throwaway file.
    DB_PATH = os.getenv("BACKSTAGE_DB_PATH") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "backstage.db")
    engine = create_engine(f"sqlite:///{DB_PATH}")
    PG = False


# ── Schema ────────────────────────────────────────────────────────────────────

def init_db():
    """
    Creates the 'records' table and its index if they do not already exist.

    Safe to call on every application startup — uses CREATE TABLE IF NOT EXISTS
    so it is a no-op if the schema already exists.

    Called once at module load time in app.py. On Vercel serverless, this runs
    on every cold start (i.e. the first request after a period of inactivity).

    The schema differs slightly between PostgreSQL and SQLite:
    - SQLite supports DEFAULT (datetime('now')) for the updated_at column
    - PostgreSQL uses application-level timestamps (_now() function) instead
    """
    with engine.connect() as conn:
        if PG:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS records (
                    id         TEXT PRIMARY KEY,
                    table_id   TEXT NOT NULL,
                    fields     TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT
                )
            """))
        else:
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS records (
                    id         TEXT PRIMARY KEY,
                    table_id   TEXT NOT NULL,
                    fields     TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT DEFAULT (datetime('now'))
                )
            """))
        # Index on table_id so filtering by table is fast even with thousands of records
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_table_id ON records(table_id)"
        ))
        conn.commit()


# ── Internal helpers ──────────────────────────────────────────────────────────

def _parse_fields(raw):
    """
    Parse the 'fields' column value into a Python dict.

    The fields column is always stored as a JSON string (TEXT column).
    However, depending on the driver and how data was inserted, the value
    returned from the DB might already be a dict (e.g. from older JSONB columns
    before the migration). This function handles both cases safely.
    """
    if isinstance(raw, dict):
        return raw       # Already parsed (e.g. remnant of old JSONB column behaviour)
    return json.loads(raw)  # Normal case: TEXT column containing a JSON string


def _now():
    """
    Returns the current UTC time as an ISO 8601 string.
    Used as the updated_at timestamp on all write operations.
    Example: "2026-04-02T18:30:00.123456+00:00"
    """
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


# ── Public API ────────────────────────────────────────────────────────────────

def get_records(table_id, sort_field=None):
    """
    Fetch all records for a given table_id.

    Parameters
    ----------
    table_id : str
        The table ID to fetch records for (e.g. "posts").
    sort_field : str or None
        If provided, sort the results by this field name.
        A date field sorts as a string (ISO dates sort correctly); "Seq" sorts numerically.

    Returns
    -------
    list of dict
        Each dict has '_id' (the record ID) plus all fields from the JSON blob
        as top-level keys. Example:
        [
          { "_id": "recABC123", "title": "The Olive Formula", "status": "Draft", ... },
          ...
        ]

    Sorting note
    ------------
    Sorting happens in Python (not SQL) because the fields are stored as JSON strings
    and SQL cannot sort by a JSON property without JSON_EXTRACT which varies across
    DB engines. The sort key handles three cases: None values (sorted last),
    numeric values (sorted numerically), and string values (sorted lexicographically).
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT id, fields FROM records WHERE table_id = :tid"),
            {"tid": table_id}
        )
        rows = result.fetchall()

    records = [{"_id": row[0], **_parse_fields(row[1])} for row in rows]

    if sort_field:
        def _sort_key(r):
            val = r.get(sort_field)
            if val is None:
                return (1, 0, "")         # None values go to the end
            if isinstance(val, (int, float)):
                return (0, val, "")       # Numeric sort (e.g. Seq field)
            return (0, 0, str(val))       # String sort (e.g. Post Date field)
        records.sort(key=_sort_key)

    return records


def update_record(table_id, record_id, field, value):
    """
    Update a single field on a single record.

    Reads the current fields JSON, modifies the target field, writes it back.
    All within a single database connection so the read-modify-write is atomic
    at the connection level (not a true transaction lock, but sufficient for
    a low-concurrency internal tool).

    Parameters
    ----------
    table_id : str
        The table the record belongs to.
    record_id : str
        The record ID (e.g. "recABC123").
    field : str
        The field name to update (e.g. "Status", "Caption").
    value : any or None
        The new value. Pass None to remove the field from the record entirely.

    Returns
    -------
    bool
        True if the record was found and updated. False if the record_id
        does not exist in the specified table (app.py returns 404 in this case).
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT fields FROM records WHERE id = :rid AND table_id = :tid"),
            {"rid": record_id, "tid": table_id}
        )
        row = result.fetchone()
        if not row:
            return False  # Record not found

        fields = _parse_fields(row[0])

        # Apply the update
        if value is None:
            fields.pop(field, None)  # Remove field entirely
        else:
            fields[field] = value

        conn.execute(
            text("UPDATE records SET fields = :f, updated_at = :ts WHERE id = :rid"),
            {"f": json.dumps(fields), "ts": _now(), "rid": record_id}
        )

        conn.commit()
    return True


def update_record_multi(table_id, record_id, fields_to_update):
    """
    Update multiple fields on a single record in one database round trip.

    Parameters
    ----------
    table_id : str
    record_id : str
    fields_to_update : dict  — field name → new value pairs. Pass None as a value to clear a field.

    Returns True if record was found and updated, False if not found.
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT fields FROM records WHERE id = :rid AND table_id = :tid"),
            {"rid": record_id, "tid": table_id}
        )
        row = result.fetchone()
        if not row:
            return False

        fields = _parse_fields(row[0])

        for field, value in fields_to_update.items():
            if value is None:
                fields.pop(field, None)
            else:
                fields[field] = value

        conn.execute(
            text("UPDATE records SET fields = :f, updated_at = :ts WHERE id = :rid"),
            {"f": json.dumps(fields), "ts": _now(), "rid": record_id}
        )

        conn.commit()
    return True


def upsert_record(table_id, record_id, fields):
    """
    Insert a record or update it if it already exists (upsert / INSERT OR REPLACE).

    Used by record creation and the seed script. Safe to call multiple times with the same record_id — the record is updated,
    not duplicated.

    Parameters
    ----------
    table_id : str   — the table this record belongs to
    record_id : str  — the record ID (e.g. "recABC123")
    fields : dict    — all fields for the record (will be JSON-serialised)
    """
    fields_json = json.dumps(fields)
    with engine.connect() as conn:
        if PG:
            # PostgreSQL: ON CONFLICT DO UPDATE (standard SQL upsert)
            conn.execute(text("""
                INSERT INTO records (id, table_id, fields, updated_at)
                VALUES (:id, :tid, :fields, :ts)
                ON CONFLICT (id) DO UPDATE SET
                    fields     = EXCLUDED.fields,
                    updated_at = EXCLUDED.updated_at
            """), {"id": record_id, "tid": table_id, "fields": fields_json, "ts": _now()})
        else:
            # SQLite: ON CONFLICT DO UPDATE (supported since SQLite 3.24)
            conn.execute(text("""
                INSERT INTO records (id, table_id, fields, updated_at)
                VALUES (:id, :tid, :fields, :ts)
                ON CONFLICT(id) DO UPDATE SET
                    fields     = excluded.fields,
                    updated_at = excluded.updated_at
            """), {"id": record_id, "tid": table_id, "fields": fields_json, "ts": _now()})
        conn.commit()


def get_setting(key):
    """
    Retrieve a named setting value stored in the records table under table_id='tblSettings'.
    Returns the value string, or None if not set.
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT fields FROM records WHERE id = :id AND table_id = 'tblSettings'"),
            {"id": key}
        )
        row = result.fetchone()
    if not row:
        return None
    return _parse_fields(row[0]).get("value")


def set_setting(key, value):
    """
    Store a named setting value. Uses the existing records table with table_id='tblSettings'
    so no schema changes are needed.
    """
    upsert_record("tblSettings", key, {"value": value})


def delete_field(table_id, field_name):
    """
    Remove a field from every record in a table.

    Iterates all records for the table, strips the field from the JSON blob,
    and writes back only the rows that actually contained it.

    Parameters
    ----------
    table_id : str    — the table to operate on
    field_name : str  — the field key to remove from all records

    Returns
    -------
    int — number of records that were modified (i.e. actually had the field)
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT id, fields FROM records WHERE table_id = :tid"),
            {"tid": table_id}
        )
        rows = result.fetchall()
        count = 0
        for row in rows:
            fields = _parse_fields(row[1])
            if field_name in fields:
                del fields[field_name]
                conn.execute(
                    text("UPDATE records SET fields = :f, updated_at = :ts WHERE id = :rid"),
                    {"f": json.dumps(fields), "ts": _now(), "rid": row[0]}
                )
                count += 1
        conn.commit()
    return count


def get_record(table_id, record_id):
    """
    Fetch a single record by ID.

    Returns a dict with '_id' + all fields, or None if not found.
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT id, fields FROM records WHERE id = :rid AND table_id = :tid"),
            {"rid": record_id, "tid": table_id}
        )
        row = result.fetchone()
    if not row:
        return None
    return {"_id": row[0], **_parse_fields(row[1])}


def save_table_config(table_id, config_dict):
    """
    Persist a dynamic table's configuration using the existing records table.
    Stored under table_id='tblConfig' so no schema migration is needed.
    config_dict should contain: {name, fields: [{name, type, choices?}], sort: "date"|"seq"}
    """
    upsert_record("tblConfig", table_id, config_dict)


def load_all_table_configs():
    """
    Load all dynamic table configs from the DB.
    Returns a list of (table_id, config_dict) tuples.
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT id, fields FROM records WHERE table_id = 'tblConfig'")
        )
        rows = result.fetchall()
    return [(row[0], _parse_fields(row[1])) for row in rows]


def delete_table_config(table_id):
    """
    Delete a dynamic table's config AND all its records.
    Returns True if the config row existed, False if not found.
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("DELETE FROM records WHERE table_id = 'tblConfig' AND id = :tid"),
            {"tid": table_id}
        )
        # Also delete all records belonging to the table
        conn.execute(
            text("DELETE FROM records WHERE table_id = :tid"),
            {"tid": table_id}
        )
        conn.commit()
    return result.rowcount > 0


def delete_record(table_id, record_id):
    """
    Delete a single record by ID.

    Returns True if a row was deleted, False if the record did not exist.
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("DELETE FROM records WHERE id = :rid AND table_id = :tid"),
            {"rid": record_id, "tid": table_id}
        )
        conn.commit()
    return result.rowcount > 0


def record_count(table_id):
    """
    Returns the number of records in a given table.
    Used by /api/db-status to determine whether the database has been populated.

    Parameters
    ----------
    table_id : str — the table to count records in

    Returns
    -------
    int — the record count (0 if the table is empty or doesn't exist)
    """
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT COUNT(*) FROM records WHERE table_id = :tid"),
            {"tid": table_id}
        )
        row = result.fetchone()
    return row[0] if row else 0
