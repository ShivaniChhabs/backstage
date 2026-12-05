"""
app.py — Backstage
==================
Flask backend. Handles all HTTP routes and authentication.
All data reads/writes go through db.py — this file contains no SQL.

Authentication
--------------
Every route except GET / requires an X-API-Key header (or ?key= query param).
Valid keys are loaded from the API_KEYS environment variable (comma-separated).
The frontend stores the key in localStorage and injects it on every request via authFetch().

Environment variables (set in .env locally, Vercel dashboard in production)
---------------------------------------------------------------------------
API_KEYS      — comma-separated valid access keys e.g. "key1,key2"
DATABASE_URL  — Neon PostgreSQL connection string (production only; SQLite used locally)
PORT          — set automatically by Vercel/Render; defaults to 5000 locally
"""

from dotenv import load_dotenv
import os

load_dotenv()  # Must run before importing db — db.py reads DATABASE_URL at import time

from flask import Flask, render_template, jsonify, request
import db as database

app = Flask(__name__)


# ── Auth ──────────────────────────────────────────────────────────────────────

# Load valid API keys from environment. Split on comma, strip whitespace, drop blanks.
# If API_KEYS is not set (e.g. local dev without .env), _VALID_KEYS is empty and all
# requests are allowed through — so local dev works without any key.
_VALID_KEYS = {k.strip() for k in os.getenv("API_KEYS", "").split(",") if k.strip()}


@app.before_request
def check_auth():
    """
    Runs before every request. Enforces API key authentication on all routes
    except the root page (which serves the login UI itself).

    Key can be passed as:
      - Header:      X-API-Key: <key>
      - Query param: ?key=<key>  (useful for AI agents or quick testing in a browser)

    Returns 401 JSON if the key is missing or invalid.
    If API_KEYS env var is not set, all requests are allowed (useful for local dev).
    """
    if request.path in ("/", "/docs"):
        return  # Always serve the login page and docs — auth happens client-side first
    key = request.headers.get("X-API-Key") or request.args.get("key")
    if _VALID_KEYS and key in _VALID_KEYS:
        return  # Valid key
    if not _VALID_KEYS:
        # API_KEYS env var is not set — fail closed in all environments.
        # Set API_KEYS in your .env (local) or Vercel dashboard (production).
        return jsonify({"error": "Server misconfiguration: API_KEYS not set"}), 500
    return jsonify({"error": "Unauthorized"}), 401


# ── Table configuration ────────────────────────────────────────────────────────
#
# All tables — core and user-created — use the same config format and the same
# DB-backed storage. There is no "dynamic vs fixed" distinction at runtime.
#
# Core tables are seeded to the DB once at startup (if not already present).
# After that the DB is the source of truth — edits via /api/tables/<id> persist.
# Core tables cannot be deleted via the API.

# IDs that cannot be deleted via the API. Backstage's tables (posts, needs,
# colors, formulas, facts, tips, assets, series) are defined in Phase 1.
CORE_TABLE_IDS = frozenset()

# Seed configs written to DB on first cold start. List order drives sidebar order.
# DB takes priority after first seed, so API edits are durable.
_CORE_TABLE_SEEDS = []

# ── In-memory state (populated from DB at startup) ─────────────────────────────
TABLES      = []   # [{"name": str, "id": str}] — ordered, drives the sidebar
VALID_IDS   = set()
DATE_SORTED = set()
TABLE_FIELDS = {}  # table_id → set of valid field names (strict validation)
FIELD_SCHEMA = {}  # table_id → {field_name: {type, choices}}
_ALL_CONFIGS = {}  # table_id → full config dict (single source of truth)


def _build_in_memory(table_id, cfg):
    """Sync one table config into all in-memory structures."""
    existing = next((t for t in TABLES if t["id"] == table_id), None)
    if existing:
        existing["name"] = cfg["name"]
    else:
        TABLES.append({"name": cfg["name"], "id": table_id})
    VALID_IDS.add(table_id)
    _ALL_CONFIGS[table_id] = cfg

    field_defs = cfg.get("fields", [])
    TABLE_FIELDS[table_id] = {f["name"] for f in field_defs}

    if cfg.get("sort") == "date" or any(f["type"] == "date" for f in field_defs):
        DATE_SORTED.add(table_id)
    else:
        DATE_SORTED.discard(table_id)

    schema = {}
    for f in field_defs:
        if f["type"] == "singleSelect":
            schema[f["name"]] = {"type": "singleSelect", "choices": f.get("choices", [])}
        elif f["type"] == "checkbox":
            schema[f["name"]] = {"type": "checkbox"}
    FIELD_SCHEMA[table_id] = schema


# ── Field validation ──────────────────────────────────────────────────────────

def _validate_field(table_id, field, value):
    """
    Validate a field name and value against FIELD_SCHEMA.

    For singleSelect fields: value must be one of the allowed choices (or None to clear).
    For checkbox fields: value must be a boolean (or None to clear).
    Fields not present in FIELD_SCHEMA (plain text, numbers, dates) are allowed through —
    we don't have a complete schema for those types.

    Returns (True, None) if valid, or (False, error_message) if invalid.
    """
    known = TABLE_FIELDS.get(table_id, set())
    if known and field not in known:
        if value is None:
            return True, None  # Always allow clearing/removing any field, even unknown ones
        return False, f"Unknown field '{field}' — not a valid field for this table"

    schema = FIELD_SCHEMA.get(table_id, {})
    field_info = schema.get(field)
    if not field_info:
        return True, None  # Not a typed field — no further validation needed
    if value is None:
        return True, None  # Clearing a field is always valid

    if field_info["type"] == "singleSelect":
        if value not in field_info["choices"]:
            return False, f"Invalid value for '{field}': must be one of {field_info['choices']}"

    elif field_info["type"] == "checkbox":
        if not isinstance(value, bool):
            return False, f"'{field}' must be true or false, got: {repr(value)}"

    return True, None


def _load_all_tables():
    """
    Load all table configs from the DB and build in-memory state.

    Core tables are seeded to the DB on first run if missing. After that the DB
    is the source of truth — edits via /api/tables/<id> are durable.

    Order guarantee: core tables appear first (in seed order), followed by any
    user-created tables appended in DB insertion order.
    """
    try:
        db_configs = dict(database.load_all_table_configs())
    except Exception as e:
        print(f"[startup] DB read failed: {e}")
        db_configs = {}

    # Core tables — seed if absent, then build from DB (DB wins after first seed)
    for table_id, seed_cfg in _CORE_TABLE_SEEDS:
        if table_id not in db_configs:
            try:
                database.save_table_config(table_id, seed_cfg)
            except Exception as e:
                print(f"[startup] Failed to seed {seed_cfg['name']}: {e}")
            cfg = seed_cfg
        else:
            cfg = db_configs[table_id]
        _build_in_memory(table_id, cfg)

    # User-created tables (non-core) — append after core tables
    for table_id, cfg in db_configs.items():
        if table_id not in CORE_TABLE_IDS:
            _build_in_memory(table_id, cfg)


# ── Initialise database on startup ────────────────────────────────────────────

try:
    database.init_db()
except Exception as _init_err:
    print(f"[startup] init_db failed: {_init_err}")

try:
    _load_all_tables()
except Exception as _load_err:
    print(f"[startup] _load_all_tables failed: {_load_err}")


def _ensure_table(table_id):
    """
    Returns True if table_id is valid.
    On miss, retries a full reload from DB before giving up (handles transient
    cold-start failures on Vercel serverless).
    """
    if table_id in VALID_IDS:
        return True
    _load_all_tables()
    return table_id in VALID_IDS


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """
    Serve the main single-page application.
    Passes the TABLES list to the template so the sidebar can be rendered server-side.
    This route is exempt from auth — the login screen is part of the page itself.
    """
    deletable_ids = {t["id"] for t in TABLES if t["id"] not in CORE_TABLE_IDS}
    return render_template("index.html", tables=TABLES, dynamic_ids=deletable_ids)


@app.route("/docs")
def docs():
    """Serve the API reference documentation page (no auth required)."""
    return render_template("docs.html")


@app.route("/api/records/<table_id>")
def records(table_id):
    """
    GET /api/records/<table_id>

    Returns records from the specified table as a JSON array.
    Each record includes an '_id' field plus all stored fields as top-level keys.

    Optional query param filters (any field name → value):
      ?status=Draft
      ?status=Draft&verified=true

    Filter values are matched case-insensitively. Boolean strings "true"/"false"
    are coerced so scripts don't need to worry about the type.

    Sorting: date-sorted tables by 'Post Date', others by 'Seq'.
    (Phase 1 switches this to Backstage's snake_case field names.)

    Returns 400 if table_id is not in VALID_IDS.
    Returns 500 with error details if the database query fails.
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    try:
        sort_field = "Post Date" if table_id in DATE_SORTED else "Seq"
        rows = database.get_records(table_id, sort_field=sort_field)

        # Apply query param filters — any param that isn't a reserved key is treated as a field filter
        reserved = {"key"}  # 'key' is the auth query param, not a field
        filters = {k: v for k, v in request.args.items() if k not in reserved}
        if filters:
            def _matches(record):
                for field, wanted in filters.items():
                    actual = record.get(field)
                    # Coerce boolean strings so ?verified=true works
                    if wanted.lower() == "true":
                        wanted_cmp = True
                    elif wanted.lower() == "false":
                        wanted_cmp = False
                    else:
                        wanted_cmp = wanted
                    if isinstance(actual, str):
                        if actual.lower() != str(wanted_cmp).lower():
                            return False
                    else:
                        if actual != wanted_cmp:
                            return False
                return True
            rows = [r for r in rows if _matches(r)]

        return jsonify(rows)
    except Exception as e:
        return jsonify({"error": str(e), "type": type(e).__name__}), 500


@app.route("/api/schema/<table_id>")
def schema(table_id):
    """
    GET /api/schema/<table_id>

    Returns the field schema for the specified table — which fields are
    single-select dropdowns and what their valid choices are.

    Used by the frontend to decide which cells to render as editable dropdowns
    and what options to show in each dropdown.

    Response format:
    {
      "status": { "type": "singleSelect", "choices": ["Draft", "Needs you", "Approved", "Posted", "Unused"] }
    }

    Returns an empty object {} if the table has no configured schema (not an error).
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    # Include __knownFields__ so the frontend can populate colOrder even on empty tables.
    # The frontend strips this key out of tableSchema before using it for cell rendering.
    schema = FIELD_SCHEMA.get(table_id, {})
    known = list(TABLE_FIELDS.get(table_id, set()))
    cfg = _ALL_CONFIGS.get(table_id, {})
    textarea_fields = [f["name"] for f in cfg.get("fields", []) if f["type"] == "longtext"]
    return jsonify({**schema, "__knownFields__": known, "__textareaFields__": textarea_fields})


@app.route("/api/update/<table_id>/<record_id>", methods=["PATCH"])
def update_record(table_id, record_id):
    """
    PATCH /api/update/<table_id>/<record_id>

    Accepts two body formats:

    Single-field (original):
    { "field": "Status", "value": "Posted" }

    Multi-field (new — cuts round trips for scripts that update several fields at once):
    { "fields": { "status": "Posted", "post_date": "2026-12-07" } }

    Returns { "ok": true } on success.
    Returns 400 if table_id is invalid, body is malformed, or a value fails validation.
    Returns 404 if the record_id does not exist in the specified table.
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    body = request.get_json()
    if not body:
        return jsonify({"error": "Missing request body"}), 400

    # Multi-field format: { "fields": { ... } }
    if "fields" in body:
        if not isinstance(body["fields"], dict):
            return jsonify({"error": "'fields' must be an object"}), 400
        for field, value in body["fields"].items():
            valid, err = _validate_field(table_id, field, value)
            if not valid:
                return jsonify({"error": err}), 400
        ok = database.update_record_multi(table_id, record_id, body["fields"])
        if not ok:
            return jsonify({"error": "Record not found"}), 404
        return jsonify({"ok": True})

    # Single-field format: { "field": "...", "value": ... }
    if "field" not in body or "value" not in body:
        return jsonify({"error": "Provide either 'fields' (object) or 'field' + 'value'"}), 400
    valid, err = _validate_field(table_id, body["field"], body["value"])
    if not valid:
        return jsonify({"error": err}), 400
    ok = database.update_record(table_id, record_id, body["field"], body["value"])
    if not ok:
        return jsonify({"error": "Record not found"}), 404
    return jsonify({"ok": True})


@app.route("/api/records/<table_id>", methods=["POST"])
def create_record(table_id):
    """
    POST /api/records/<table_id>

    Creates a new record in the specified table.

    Request body (JSON): any dict of field name → value pairs.

    Returns { "ok": true, "id": "<new_record_id>" } on success.
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    body = request.get_json()
    if not isinstance(body, dict):
        return jsonify({"error": "Body must be a JSON object"}), 400
    for field, value in body.items():
        valid, err = _validate_field(table_id, field, value)
        if not valid:
            return jsonify({"error": err}), 400
    import uuid
    record_id = "rec" + uuid.uuid4().hex[:14]
    database.upsert_record(table_id, record_id, body)
    return jsonify({"ok": True, "id": record_id}), 201


@app.route("/api/create/<table_id>", methods=["POST"])
def create_record_v2(table_id):
    """
    POST /api/create/<table_id>

    Create endpoint taking { "fields": {...} } and returning the full record.

    Request body (JSON):
    {
      "fields": {
        "title": "...",
        "status": "Draft",
        ...
      }
    }

    Response:
    {
      "_id": "rec...",
      "title": "...",
      "status": "Draft",
      ...
    }

    Returns 400 if table_id is invalid or body is malformed.
    Returns 201 on success with the full record (id + all fields flattened).
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    body = request.get_json()
    if not isinstance(body, dict) or not isinstance(body.get("fields"), dict):
        return jsonify({"error": "Body must be { \"fields\": { ... } }"}), 400
    fields = body["fields"]
    for field, value in fields.items():
        valid, err = _validate_field(table_id, field, value)
        if not valid:
            return jsonify({"error": err}), 400
    import uuid
    record_id = "rec" + uuid.uuid4().hex[:14]
    database.upsert_record(table_id, record_id, fields)
    return jsonify({"_id": record_id, **fields}), 201


@app.route("/api/tables", methods=["GET", "POST"])
def tables_endpoint():
    """
    GET  /api/tables → list all tables (static + dynamic)
    POST /api/tables → create a new dynamic table
    """
    if request.method == "GET":
        return jsonify(TABLES)
    # POST — create a dynamic table
    return create_table_handler()


def create_table_handler():
    """
    POST /api/tables

    Create a new dynamic table. Config is persisted to the DB so it survives
    cold starts on Vercel. The in-memory TABLES/VALID_IDS/etc. are updated
    immediately so the current process sees the table right away.

    Request body:
    {
      "name": "Ideas",
      "sort": "date",          // "date" or "seq" (default "seq")
      "fields": [
        { "name": "Post Date", "type": "date" },
        { "name": "Caption",   "type": "longtext" },
        { "name": "Status",    "type": "singleSelect", "choices": ["Draft","Posted"] },
        { "name": "Approved",  "type": "checkbox" }
      ]
    }

    Returns { "ok": true, "id": "tblDyn...", "name": "..." }
    """
    body = request.get_json()
    if not isinstance(body, dict):
        return jsonify({"error": "Body must be a JSON object"}), 400

    name = (body.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required"}), 400
    if any(t["name"].lower() == name.lower() for t in TABLES):
        return jsonify({"error": f"A table named '{name}' already exists"}), 400

    fields = body.get("fields", [])
    if not fields:
        return jsonify({"error": "At least one field is required"}), 400

    VALID_TYPES = {"text", "longtext", "number", "date", "singleSelect", "checkbox", "url"}
    for f in fields:
        if not isinstance(f, dict) or f.get("type") not in VALID_TYPES:
            return jsonify({"error": f"Invalid field definition: {f}"}), 400

    sort = body.get("sort", "seq")
    import uuid
    table_id = "tblDyn" + uuid.uuid4().hex[:10]
    cfg = {"name": name, "fields": fields, "sort": sort}
    database.save_table_config(table_id, cfg)

    _build_in_memory(table_id, cfg)
    return jsonify({"ok": True, "id": table_id, "name": name}), 201


@app.route("/api/tables/<table_id>", methods=["PATCH", "DELETE"])
def table_by_id(table_id):
    """
    PATCH  /api/tables/<table_id> → update field definitions for a dynamic table
    DELETE /api/tables/<table_id> → delete a dynamic table and all its records
    """
    if request.method == "PATCH":
        return update_table_handler(table_id)
    return delete_table_handler(table_id)


def update_table_handler(table_id):
    """
    PATCH /api/tables/<table_id>

    Replace the field definitions for any table.
    Body: { "fields": [...], "sort": "date"|"seq" }  (name cannot be changed)

    Updates DB config and in-memory state immediately.
    """
    if table_id not in VALID_IDS:
        return jsonify({"error": "Table not found"}), 400
    body = request.get_json()
    if not isinstance(body, dict):
        return jsonify({"error": "Body must be a JSON object"}), 400

    fields = body.get("fields")
    if fields is not None:
        VALID_TYPES = {"text", "longtext", "number", "date", "singleSelect", "checkbox", "url"}
        for f in fields:
            if not isinstance(f, dict) or f.get("type") not in VALID_TYPES:
                return jsonify({"error": f"Invalid field definition: {f}"}), 400

    cfg = _ALL_CONFIGS.get(table_id, {}).copy()
    if fields is not None:
        cfg["fields"] = fields
    if "sort" in body:
        cfg["sort"] = body["sort"]
    if "name" in body and isinstance(body["name"], str) and body["name"].strip():
        cfg["name"] = body["name"].strip()

    database.save_table_config(table_id, cfg)
    _build_in_memory(table_id, cfg)
    return jsonify({"ok": True})


def delete_table_handler(table_id):
    """DELETE a table and all its records. Core tables are protected."""
    if table_id in CORE_TABLE_IDS:
        return jsonify({"error": "Core tables cannot be deleted"}), 400
    if table_id not in VALID_IDS:
        return jsonify({"error": "Table not found"}), 400
    database.delete_table_config(table_id)
    TABLES[:] = [t for t in TABLES if t["id"] != table_id]
    VALID_IDS.discard(table_id)
    DATE_SORTED.discard(table_id)
    TABLE_FIELDS.pop(table_id, None)
    FIELD_SCHEMA.pop(table_id, None)
    _ALL_CONFIGS.pop(table_id, None)
    return jsonify({"ok": True})


@app.route("/api/records/<table_id>/<record_id>", methods=["GET", "DELETE"])
def record_by_id(table_id, record_id):
    """
    GET    /api/records/<table_id>/<record_id> → fetch one record without pulling full table
    DELETE /api/records/<table_id>/<record_id> → permanently delete a record
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    if request.method == "GET":
        record = database.get_record(table_id, record_id)
        if record is None:
            return jsonify({"error": "Record not found"}), 404
        return jsonify(record)
    # DELETE
    ok = database.delete_record(table_id, record_id)
    if not ok:
        return jsonify({"error": "Record not found"}), 404
    return jsonify({"ok": True})


@app.route("/api/fields/<table_id>/<path:field_name>", methods=["DELETE"])
def delete_field(table_id, field_name):
    """
    DELETE /api/fields/<table_id>/<field_name>

    Removes a field from every record in the specified table.
    Use this to clean up garbage columns created by bad writes.

    <field_name> is matched as a URL path segment so names containing slashes
    are supported (e.g. URL-encode special characters as needed).

    Returns { "ok": true, "modified": <count> } — count is the number of
    records that actually contained the field (0 if the field was never written).
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    count = database.delete_field(table_id, field_name)
    return jsonify({"ok": True, "modified": count})


@app.route("/api/fields/<table_id>", methods=["POST"])
def add_field(table_id):
    """
    POST /api/fields/<table_id>

    Append a single new field to a dynamic table's schema.
    Only works on dynamic tables (tblDyn...) — hardcoded tables are fixed.

    Request body:
    { "name": "Seq", "type": "number" }
    { "name": "Status", "type": "singleSelect", "choices": ["Draft", "Posted"] }

    Returns { "ok": true } on success.
    Returns 400 if the table is hardcoded, field def is invalid, or field already exists.
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    body = request.get_json()
    if not isinstance(body, dict):
        return jsonify({"error": "Body must be a JSON object"}), 400

    fname = (body.get("name") or "").strip()
    ftype = body.get("type")
    VALID_TYPES = {"text", "longtext", "number", "date", "singleSelect", "checkbox", "url"}
    if not fname:
        return jsonify({"error": "name is required"}), 400
    if ftype not in VALID_TYPES:
        return jsonify({"error": f"type must be one of {sorted(VALID_TYPES)}"}), 400

    existing_names = TABLE_FIELDS.get(table_id, set())
    if fname in existing_names:
        return jsonify({"error": f"Field '{fname}' already exists"}), 400

    new_field = {"name": fname, "type": ftype}
    if ftype == "singleSelect":
        new_field["choices"] = body.get("choices", [])

    # Persist to DB and update in-memory state for all tables
    cfg = _ALL_CONFIGS.get(table_id, {"name": "", "sort": "seq", "fields": []}).copy()
    cfg["fields"] = cfg.get("fields", []) + [new_field]
    database.save_table_config(table_id, cfg)
    _build_in_memory(table_id, cfg)

    return jsonify({"ok": True})


@app.route("/api/settings/<key>", methods=["GET", "POST"])
def settings(key):
    """
    GET  /api/settings/<key>  → { "value": "..." } (null if not set)
    POST /api/settings/<key>  body: { "value": "..." } → { "ok": true }

    Used to persist shared app state (e.g. pinned post ID in the grid preview)
    server-side so it works across all browsers and devices.
    """
    if request.method == "GET":
        return jsonify({"value": database.get_setting(key)})
    body = request.get_json()
    if not isinstance(body, dict) or "value" not in body:
        return jsonify({"error": "Missing value"}), 400
    database.set_setting(key, body["value"])
    return jsonify({"ok": True})


@app.route("/api/db-status")
def db_status():
    """
    GET /api/db-status

    Returns the current record count per table.
    'ready' is true if there is at least one record in the database.

    Response:
    {
      "counts": { "Posts": 5, "Colors": 15, ... },
      "total": 20,
      "ready": true
    }

    Also used by the auth flow: the frontend tests a new key against this endpoint
    because it's lightweight (no large data fetch) and still requires auth.
    """
    counts = {}
    for t in TABLES:
        counts[t["name"]] = database.record_count(t["id"])
    total = sum(counts.values())
    return jsonify({"counts": counts, "total": total, "ready": total > 0})


if __name__ == "__main__":
    # PORT is set automatically by Vercel/Render. Defaults to 5000 for local dev.
    # host="0.0.0.0" makes the server accessible on the local network (needed for Render).
    # debug=False in production — set to True locally if you want auto-reload on file changes.
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host="0.0.0.0", port=port)
