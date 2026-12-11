"""
app.py — Backstage
==================
Flask backend: HTTP routes, auth, and table configuration.
Content rules live in backstage.py; all SQL lives in db.py.

Authentication
--------------
Every route except GET / and GET /docs requires an X-API-Key header (or ?key=).
API_KEYS holds one key per person as key:name pairs, comma-separated:

    API_KEYS=abc123:shivani,def456:cofounder

The name is recorded as created_by / updated_by on every write. A bare key
without ":name" is accepted and recorded as "api".

Environment variables (.env locally, Vercel dashboard in production)
---------------------------------------------------------------------
API_KEYS      — key:name pairs, see above
DATABASE_URL  — Neon PostgreSQL connection string (production only; SQLite locally)
CLOUDINARY_URL — cloudinary://<api_key>:<api_secret>@<cloud_name>, for uploads.
                 Unset locally → files go to uploads/ (never on Vercel).
PORT          — defaults to 5050 locally (5000 is taken by macOS AirPlay)
"""

from dotenv import load_dotenv
import os
import uuid
from datetime import datetime, timezone

load_dotenv()  # Must run before importing db — db.py reads DATABASE_URL at import time

from flask import Flask, render_template, jsonify, request, g, send_from_directory
import db as database
import backstage as bs
from backstage import RuleError

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024   # uploads are resized in the browser first

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")


# ── Auth ──────────────────────────────────────────────────────────────────────

def _parse_keys(raw):
    keys = {}
    for entry in (raw or "").split(","):
        entry = entry.strip()
        if not entry:
            continue
        key, _, name = entry.partition(":")
        keys[key.strip()] = name.strip() or "api"
    return keys


_KEYS = _parse_keys(os.getenv("API_KEYS"))


@app.before_request
def check_auth():
    """Require a valid key on everything except the page shell and docs. Fails closed."""
    if request.path in ("/", "/docs") or request.path.startswith(("/static/", "/uploads/")):
        return   # page shell, docs, JS/CSS, and locally stored uploads (random file names)
    if not _KEYS:
        return jsonify({"error": "Server misconfiguration: API_KEYS not set"}), 500
    key = request.headers.get("X-API-Key") or request.args.get("key")
    if key not in _KEYS:
        return jsonify({"error": "Unauthorized"}), 401
    g.user = _KEYS[key]


# ── Table configuration ───────────────────────────────────────────────────────
#
# Core tables come from backstage.CORE_TABLES (code is the source of truth).
# Fields added to a core table through POST /api/fields are stored in the DB
# and appended. Extra tables created through POST /api/tables live in the DB.

CONFIGS = {}   # table_id → config dict, in sidebar order
TABLES = []    # [{"name", "id"}] — drives the sidebar


def _load_all_tables():
    try:
        stored = dict(database.load_all_table_configs())
    except Exception as e:
        print(f"[startup] DB read failed: {e}")
        stored = {}

    CONFIGS.clear()
    for tid, code_cfg in bs.CORE_TABLES:
        cfg = {**code_cfg, "fields": list(code_cfg["fields"])}
        known = {f["name"] for f in cfg["fields"]}
        retired = bs.RETIRED_FIELDS.get(tid, set())
        extras = [f for f in stored.get(tid, {}).get("fields", [])
                  if f["name"] not in known and f["name"] not in retired]
        cfg["fields"] += extras
        if stored.get(tid) != cfg:
            try:
                database.save_table_config(tid, cfg)
            except Exception as e:
                print(f"[startup] Failed to save {cfg['name']}: {e}")
        CONFIGS[tid] = cfg
    for tid, cfg in stored.items():
        if tid not in bs.CORE_IDS:
            CONFIGS[tid] = cfg
    TABLES[:] = [{"name": c["name"], "id": tid} for tid, c in CONFIGS.items()]


def _ensure_table(table_id):
    """True if table_id exists. Reloads from the DB once on a miss (cold starts)."""
    if table_id in CONFIGS:
        return True
    _load_all_tables()
    return table_id in CONFIGS


def _sort_field(cfg):
    names = {f["name"] for f in cfg.get("fields", [])}
    sort = cfg.get("sort")
    if sort in names or sort == "created_at":
        return sort
    if sort == "date":   # older extra tables: first date field
        return next((f["name"] for f in cfg["fields"] if f["type"] == "date"), "created_at")
    if sort == "seq":
        return "Seq"
    return "created_at"


try:
    database.init_db()
except Exception as _init_err:
    print(f"[startup] init_db failed: {_init_err}")

try:
    _load_all_tables()
except Exception as _load_err:
    print(f"[startup] _load_all_tables failed: {_load_err}")


# ── Record operations (used by routes and by seed.py) ─────────────────────────

class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


def make_lookup():
    """Per-operation cache: table_id → {record_id: fields}."""
    cache = {}

    def lookup(table_id):
        if table_id not in cache:
            cache[table_id] = {r.pop("_id"): r for r in database.get_records(table_id)}
        return cache[table_id]
    return lookup


def _now():
    return datetime.now(timezone.utc).isoformat()


def _sync_post_after_needs(post_ids, user):
    """Move posts between Draft/Approved and "Needs you" as their Needs open and close."""
    lookup = make_lookup()
    posts = lookup("posts")
    for pid in {p for p in post_ids if p}:
        post = posts.get(pid)
        if not post:
            continue
        new_status = bs.post_status_for_needs(post, len(bs.open_needs_for(pid, lookup)))
        if new_status:
            database.update_record_multi("posts", pid, {
                "status": new_status, "updated_at": _now(), "updated_by": user,
            })


def create_record(table_id, fields, user):
    if not _ensure_table(table_id):
        raise NotFound("Invalid table")
    lookup = make_lookup()
    clean, merged = bs.validate(table_id, CONFIGS[table_id], None, fields, lookup)
    record = dict(merged)
    now = _now()
    record.update(created_at=now, created_by=user, updated_at=now, updated_by=user)
    record_id = "rec" + uuid.uuid4().hex[:14]
    database.upsert_record(table_id, record_id, record)
    if table_id == "needs":
        _sync_post_after_needs([record.get("post_id")], user)
    return {"_id": record_id, **record}


def update_record(table_id, record_id, fields, user):
    if not _ensure_table(table_id):
        raise NotFound("Invalid table")
    current = database.get_record(table_id, record_id)
    if current is None:
        raise NotFound("Record not found")
    current.pop("_id", None)
    lookup = make_lookup()
    clean, merged = bs.validate(table_id, CONFIGS[table_id], current, fields, lookup,
                                record_id=record_id)
    clean.update(updated_at=_now(), updated_by=user)
    database.update_record_multi(table_id, record_id, clean)
    if table_id == "needs":
        _sync_post_after_needs([current.get("post_id"), merged.get("post_id")], user)
    return database.get_record(table_id, record_id)


def delete_record(table_id, record_id, user):
    if not _ensure_table(table_id):
        raise NotFound("Invalid table")
    current = database.get_record(table_id, record_id)
    if current is None:
        raise NotFound("Record not found")
    refs = bs.references_to(table_id, record_id, CONFIGS, make_lookup())
    if refs:
        raise Conflict("Still used by " + "; ".join(refs[:5]) +
                       (f" and {len(refs) - 5} more" if len(refs) > 5 else ""))
    database.delete_record(table_id, record_id)
    if table_id == "needs":
        _sync_post_after_needs([current.get("post_id")], user)


def _run(fn, *args, ok_status=200):
    """Call a record operation and turn its exceptions into (json error, status)."""
    try:
        return fn(*args), ok_status
    except RuleError as e:
        return jsonify({"error": str(e)}), 400
    except NotFound as e:
        return jsonify({"error": str(e)}), 404
    except Conflict as e:
        return jsonify({"error": str(e)}), 409


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Serve the single-page app. Auth happens client-side via the login screen."""
    extra_ids = {t["id"] for t in TABLES if t["id"] not in bs.CORE_IDS}
    return render_template("index.html", tables=TABLES, dynamic_ids=extra_ids)


@app.route("/docs")
def docs():
    return render_template("docs.html")


@app.route("/api/me")
def me():
    """GET /api/me → {"user": "shivani"} for the key in use."""
    return jsonify({"user": g.user})


@app.route("/api/records/<table_id>")
def records(table_id):
    """
    GET /api/records/<table_id>[?field=value&...]

    All records as a flat JSON array, each with '_id'. Query params filter by
    equality (case-insensitive; "true"/"false" match checkboxes). A link field
    matches if it contains the id (e.g. ?fact_ids=rec123).
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    try:
        rows = database.get_records(table_id, sort_field=_sort_field(CONFIGS[table_id]))
    except Exception as e:
        return jsonify({"error": str(e), "type": type(e).__name__}), 500

    filters = {k: v for k, v in request.args.items() if k != "key"}
    if filters:
        def _matches(record):
            for field, wanted in filters.items():
                actual = record.get(field)
                w = {"true": True, "false": False}.get(wanted.lower(), wanted)
                if isinstance(actual, list):
                    if w not in actual:
                        return False
                elif isinstance(actual, str):
                    if actual.lower() != str(w).lower():
                        return False
                elif w is False and actual is None:
                    continue   # unchecked checkboxes are stored as absent
                elif actual != w:
                    return False
            return True
        rows = [r for r in rows if _matches(r)]
    return jsonify(rows)


@app.route("/api/schema/<table_id>")
def schema(table_id):
    """
    GET /api/schema/<table_id>

    Field types the frontend renders specially: singleSelect (with choices),
    checkbox, link (with target table), json, readonly and system fields. Plain
    text/number/date/url fields are omitted (they're inline-editable text).
    __fields__ lists every field definition; __knownFields__ lists every column.
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    cfg = CONFIGS[table_id]
    out = {}
    for f in cfg.get("fields", []):
        t = f["type"]
        if f.get("readonly"):
            out[f["name"]] = {"type": "readonly"}
        elif t == "singleSelect":
            out[f["name"]] = {"type": t, "choices": f.get("choices", [])}
        elif t == "checkbox":
            out[f["name"]] = {"type": t}
        elif t == "link":
            out[f["name"]] = {"type": t, "to": f["to"], "multiple": bool(f.get("multiple"))}
        elif t == "json":
            out[f["name"]] = {"type": t, **({"refs": f["refs"]} if f.get("refs") else {})}
    for name in bs.SYSTEM_FIELDS:
        out[name] = {"type": "system"}
    known = [f["name"] for f in cfg.get("fields", [])] + bs.SYSTEM_FIELDS
    textareas = [f["name"] for f in cfg.get("fields", []) if f["type"] == "longtext"]
    return jsonify({**out, "__knownFields__": known, "__textareaFields__": textareas,
                    "__fields__": cfg.get("fields", [])})


@app.route("/api/records/<table_id>", methods=["POST"])
def create_record_route(table_id):
    """POST /api/records/<table_id> with a flat field object → 201 {"ok", "id", "record"}."""
    result, status = _run(create_record, table_id, request.get_json(silent=True), g.user,
                          ok_status=201)
    if status != 201:
        return result, status
    return jsonify({"ok": True, "id": result["_id"], "record": result}), 201


@app.route("/api/create/<table_id>", methods=["POST"])
def create_record_wrapped(table_id):
    """POST /api/create/<table_id> with {"fields": {...}} → 201 full record."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("fields"), dict):
        return jsonify({"error": "Body must be { \"fields\": { ... } }"}), 400
    result, status = _run(create_record, table_id, body["fields"], g.user, ok_status=201)
    if status != 201:
        return result, status
    return jsonify(result), 201


@app.route("/api/update/<table_id>/<record_id>", methods=["PATCH"])
def update_record_route(table_id, record_id):
    """
    PATCH /api/update/<table_id>/<record_id>

    {"field": "status", "value": "Approved"}  or  {"fields": {"status": "Approved", ...}}
    null clears a field. Returns {"ok": true, "record": {...}} including
    server-set values (e.g. rgb from hex, updated_by).
    """
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Missing request body"}), 400
    if "fields" in body:
        if not isinstance(body["fields"], dict):
            return jsonify({"error": "'fields' must be an object"}), 400
        changes = body["fields"]
    elif "field" in body and "value" in body:
        changes = {body["field"]: body["value"]}
    else:
        return jsonify({"error": "Provide either 'fields' (object) or 'field' + 'value'"}), 400
    result, status = _run(update_record, table_id, record_id, changes, g.user)
    if status != 200:
        return result, status
    return jsonify({"ok": True, "record": result})


@app.route("/api/records/<table_id>/<record_id>", methods=["GET", "DELETE"])
def record_by_id(table_id, record_id):
    """GET one record, or DELETE it (409 if other records still link to it)."""
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    if request.method == "GET":
        record = database.get_record(table_id, record_id)
        if record is None:
            return jsonify({"error": "Record not found"}), 404
        return jsonify(record)
    result, status = _run(delete_record, table_id, record_id, g.user)
    if status != 200:
        return result, status
    return jsonify({"ok": True})


# ── Table and field management ────────────────────────────────────────────────

def _check_field_defs(fields):
    for f in fields:
        if not isinstance(f, dict) or not f.get("name") or f.get("type") not in bs.FIELD_TYPES:
            return f"Invalid field definition: {f}"
        if f["name"] in bs.SYSTEM_FIELDS:
            return f"'{f['name']}' is reserved"
        if f["type"] == "link" and f.get("to") not in CONFIGS:
            return f"Link field '{f['name']}' needs 'to' set to an existing table id"
    return None


@app.route("/api/tables", methods=["GET", "POST"])
def tables_endpoint():
    """GET lists tables; POST {"name", "fields", "sort"} creates an extra table."""
    if request.method == "GET":
        return jsonify(TABLES)
    body = request.get_json(silent=True)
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
    err = _check_field_defs(fields)
    if err:
        return jsonify({"error": err}), 400
    table_id = "tblDyn" + uuid.uuid4().hex[:10]
    cfg = {"name": name, "fields": fields, "sort": body.get("sort", "created_at")}
    database.save_table_config(table_id, cfg)
    CONFIGS[table_id] = cfg
    TABLES.append({"name": name, "id": table_id})
    return jsonify({"ok": True, "id": table_id, "name": name}), 201


@app.route("/api/tables/<table_id>", methods=["PATCH", "DELETE"])
def table_by_id(table_id):
    """PATCH or DELETE an extra table. Core tables are defined in backstage.py."""
    if not _ensure_table(table_id):
        return jsonify({"error": "Table not found"}), 400
    if table_id in bs.CORE_IDS:
        return jsonify({"error": "Core tables are defined in backstage.py. "
                                 "Use POST /api/fields to add a field."}), 400
    if request.method == "DELETE":
        database.delete_table_config(table_id)
        CONFIGS.pop(table_id, None)
        TABLES[:] = [t for t in TABLES if t["id"] != table_id]
        return jsonify({"ok": True})

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Body must be a JSON object"}), 400
    cfg = dict(CONFIGS[table_id])
    if "fields" in body:
        err = _check_field_defs(body["fields"])
        if err:
            return jsonify({"error": err}), 400
        cfg["fields"] = body["fields"]
    if "sort" in body:
        cfg["sort"] = body["sort"]
    if isinstance(body.get("name"), str) and body["name"].strip():
        cfg["name"] = body["name"].strip()
    database.save_table_config(table_id, cfg)
    CONFIGS[table_id] = cfg
    for t in TABLES:
        if t["id"] == table_id:
            t["name"] = cfg["name"]
    return jsonify({"ok": True})


@app.route("/api/fields/<table_id>", methods=["POST"])
def add_field(table_id):
    """POST {"name", "type", "choices"?, "to"?, "multiple"?} adds a field to any table."""
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"error": "Body must be a JSON object"}), 400
    fname = (body.get("name") or "").strip()
    new_field = {"name": fname, "type": body.get("type")}
    if new_field["type"] == "singleSelect":
        new_field["choices"] = body.get("choices", [])
    if new_field["type"] == "link":
        new_field.update(to=body.get("to"), multiple=bool(body.get("multiple")))
    err = _check_field_defs([new_field])
    if err:
        return jsonify({"error": err}), 400
    cfg = dict(CONFIGS[table_id])
    if any(f["name"] == fname for f in cfg["fields"]):
        return jsonify({"error": f"Field '{fname}' already exists"}), 400
    cfg["fields"] = cfg["fields"] + [new_field]
    database.save_table_config(table_id, cfg)
    CONFIGS[table_id] = cfg
    return jsonify({"ok": True})


@app.route("/api/fields/<table_id>/<path:field_name>", methods=["DELETE"])
def delete_field(table_id, field_name):
    """
    Remove a field's values from every record. On an extra table, or an extra
    field on a core table, also drops it from the schema. Core fields stay defined.
    """
    if not _ensure_table(table_id):
        return jsonify({"error": "Invalid table"}), 400
    count = database.delete_field(table_id, field_name)
    core_names = {f["name"] for tid, c in bs.CORE_TABLES if tid == table_id for f in c["fields"]}
    if field_name not in core_names:
        cfg = dict(CONFIGS[table_id])
        cfg["fields"] = [f for f in cfg["fields"] if f["name"] != field_name]
        database.save_table_config(table_id, cfg)
        CONFIGS[table_id] = cfg
    return jsonify({"ok": True, "modified": count})


@app.route("/api/settings/<key>", methods=["GET", "POST"])
def settings(key):
    """Shared key/value settings, e.g. the pinned post in Grid preview."""
    if request.method == "GET":
        return jsonify({"value": database.get_setting(key)})
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or "value" not in body:
        return jsonify({"error": "Missing value"}), 400
    database.set_setting(key, body["value"])
    return jsonify({"ok": True})


# ── Uploads ───────────────────────────────────────────────────────────────────

_UPLOAD_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
                 "image/heic": ".heic"}


@app.route("/api/upload", methods=["POST"])
def upload():
    """
    POST /api/upload (multipart, field "file") → {"url": "https://..."}

    Stores to Cloudinary when CLOUDINARY_URL is set. Otherwise, locally only,
    saves to uploads/ and serves it from /uploads/<name>.
    """
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "No file. Send multipart form field 'file'."}), 400
    ext = _UPLOAD_TYPES.get(f.mimetype)
    if not ext:
        return jsonify({"error": f"Unsupported file type {f.mimetype}. Use JPEG, PNG or WebP."}), 400
    data = f.read()
    name = f"{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:12]}{ext}"

    if os.getenv("CLOUDINARY_URL"):
        import cloud
        try:
            url = cloud.upload_to_cloudinary(data, name, folder="backstage/uploads")
        except Exception as e:
            return jsonify({"error": f"Cloudinary upload failed: {e}"}), 502
        return jsonify({"url": url})

    if os.getenv("VERCEL") or database.PG:
        return jsonify({"error": "Uploads need CLOUDINARY_URL in production"}), 500
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(os.path.join(UPLOAD_DIR, name), "wb") as out:
        out.write(data)
    return jsonify({"url": request.host_url.rstrip("/") + "/uploads/" + name})


@app.route("/uploads/<path:name>")
def uploaded_file(name):
    return send_from_directory(UPLOAD_DIR, name)


@app.route("/api/db-status")
def db_status():
    """Record count per table. Also used by the login screen to test a key."""
    counts = {t["name"]: database.record_count(t["id"]) for t in TABLES}
    total = sum(counts.values())
    return jsonify({"counts": counts, "total": total, "ready": total > 0, "user": g.user})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    app.run(debug=False, host="0.0.0.0", port=port)
