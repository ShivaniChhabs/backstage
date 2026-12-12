"""
backstage.py — Backstage's tables and content rules
====================================================
Pure logic: table definitions, field validation, and the rules from the brief.
No Flask and no SQL here. Callers pass a `lookup(table_id)` function that
returns {record_id: fields} so rules can check linked records.

Hard rule (brief): posts may only use Colors, Facts and Tips that are verified.
Anything missing becomes a Needs row, never an invented value.
"""

import re
from datetime import date

# ── Choices ───────────────────────────────────────────────────────────────────

POST_STATUSES = ["Draft", "Needs you", "Approved", "Posted", "Unused"]
TWEET_SLOTS = ["Morning", "Evening"]
TWEET_STATUSES = ["Draft", "Needs you", "Approved", "Posted"]
TWEET_FORMATS = ["Hook", "Fact", "Formula", "Tip", "List", "Thread", "Personal", "App"]
TWEET_MAX = 280
SERIES_NAMES = [
    "Color Formula", "Style or Color History", "Runway Reference",
    "Style Influence Code", "Weekly Challenge", "Outfit Repeater", "Color of the Year",
]
NEED_TYPES = ["Handwriting", "Photo approval", "Joke approval", "Fact check", "Other"]
NEED_STATUSES = ["Open", "Done"]
COLOR_SOURCES = ["Measured", "Wada", "Pantone close match", "Brand", "Own photo"]
TIP_TYPES = ["Color principle", "Fabric fact", "Stylist convention"]
# Cover types from the Dec 11 audit (content-bible/visual-playbook.md): tag every post with
# one so saves and shares can be compared by type; never the same type twice in a row.
COVER_TYPES = ["photo", "type", "flat-lay", "fabric", "collage"]
ASSET_KINDS = ["Nature photo", "Fabric photo", "Archive image", "Handwriting", "Croquis"]
# Posts go out every other day, weekends included. Series take turns in rotation
# order; series that share a number alternate in that turn. "Annual" = Color of the Year.
ROTATION = ["1", "2", "3", "4", "5", "6", "7", "8", "Annual"]
CADENCE_DAYS = 2
DEFAULT_CADENCE_START = "2026-12-14"   # a post day that starts the rotation (setting: cadence_start)

# The 8 fun-fact rules (content-bible/facts-and-tips.md). Facts.rule_check maps key → bool.
FACT_RULES = [
    ("checkable",          "Checkable with 2 sources or 1 primary"),
    ("specific",           "Specific name, year or place"),
    ("surprising",         "Surprising"),
    ("wearable",           "Wearable"),
    ("legend_labeled",     "Legends labeled as legends"),
    ("first_ever_sourced", "No 'first ever' without a source"),
    ("no_gossip",          "No gossip about real people's bodies or private lives"),
    ("one_sentence",       "One sentence"),
]
FACT_RULE_KEYS = [k for k, _ in FACT_RULES]

# Set by the server on every write; clients cannot write them.
SYSTEM_FIELDS = ["created_at", "created_by", "updated_at", "updated_by"]

FIELD_TYPES = {"text", "longtext", "number", "date", "singleSelect", "checkbox", "url", "link", "json"}


def _sel(name, choices):
    return {"name": name, "type": "singleSelect", "choices": choices}


def _link(name, to, multiple=False):
    return {"name": name, "type": "link", "to": to, "multiple": multiple}


# ── Core tables ───────────────────────────────────────────────────────────────
# Code is the source of truth for these. Fields added later through the API are
# kept and appended. "sort" names the field records are sorted by.

CORE_TABLES = [
    ("posts", {
        "name": "Posts", "sort": "post_date",
        "fields": [
            {"name": "title", "type": "text"},
            _sel("series", SERIES_NAMES),
            _sel("cover_type", COVER_TYPES),
            {"name": "post_date", "type": "date"},
            _sel("status", POST_STATUSES),
            # [{"template": str, "content": {...}, "image_url": "https://..."}], in order
            {"name": "slides", "type": "json"},
            {"name": "caption", "type": "longtext"},
            {"name": "pinterest_title", "type": "text"},
            # [{"title": str (max 100), "image_url": "https://...", "artboard": str}], 2:3 Pinterest pins
            {"name": "pins", "type": "json"},
            {"name": "x_text", "type": "longtext"},
            _link("formula_id", "formulas"),
            _link("fact_ids", "facts", multiple=True),
            _link("tip_ids", "tips", multiple=True),
            _link("asset_ids", "assets", multiple=True),
            {"name": "app_slide", "type": "checkbox"},
            {"name": "notes", "type": "longtext"},
        ],
    }),
    ("needs", {
        "name": "Needs", "sort": "due_date",
        "fields": [
            _sel("type", NEED_TYPES),
            {"name": "ask", "type": "longtext"},
            _link("post_id", "posts"),
            {"name": "due_date", "type": "date"},
            _sel("status", NEED_STATUSES),
            {"name": "upload", "type": "url"},
            {"name": "slide", "type": "number"},   # 1-based slide the Need is about, for the preview
        ],
    }),
    ("colors", {
        "name": "Colors", "sort": "name",
        "fields": [
            {"name": "name", "type": "text"},
            {"name": "hex", "type": "text"},
            {"name": "rgb", "type": "text", "readonly": True},   # derived from hex
            _sel("source", COLOR_SOURCES),
            {"name": "verified", "type": "checkbox"},
            {"name": "notes", "type": "longtext"},
        ],
    }),
    ("formulas", {
        "name": "Formulas", "sort": "name",
        "fields": [
            {"name": "name", "type": "text"},
            # [{"color_id": "rec…", "ratio": 60, "role": "skirt or trousers", "fabric": "suede"}]
            {"name": "colors", "type": "json", "refs": "colors", "ref_key": "color_id"},
            {"name": "skip_line", "type": "longtext"},
            {"name": "influence", "type": "text"},
            {"name": "source", "type": "text"},
        ],
    }),
    ("facts", {
        "name": "Facts", "sort": "created_at",
        "fields": [
            {"name": "text", "type": "longtext"},
            # [{"label": "Royal Museums Greenwich", "url": "https://..."}]
            {"name": "sources", "type": "json"},
            # {"checkable": true, "specific": true, ...} — keys from FACT_RULES
            {"name": "rule_check", "type": "json"},
            {"name": "legend", "type": "checkbox"},
            {"name": "verified", "type": "checkbox"},
        ],
    }),
    ("tips", {
        "name": "Tips", "sort": "created_at",
        "fields": [
            {"name": "text", "type": "longtext"},
            _sel("type", TIP_TYPES),
            {"name": "reason", "type": "longtext"},
            {"name": "source", "type": "text"},
            {"name": "verified", "type": "checkbox"},
        ],
    }),
    ("assets", {
        "name": "Assets", "sort": "created_at",
        "fields": [
            _sel("kind", ASSET_KINDS),
            {"name": "url", "type": "url"},
            {"name": "source", "type": "text"},
            {"name": "license", "type": "text"},
            {"name": "approved", "type": "checkbox"},
            _link("colors", "colors", multiple=True),
        ],
    }),
    ("series", {
        "name": "Series", "sort": "created_at",
        "fields": [
            {"name": "name", "type": "text"},
            _sel("rotation", ROTATION),
            {"name": "template_set", "type": "text"},
            {"name": "description", "type": "longtext"},
        ],
    }),
    ("tweets", {
        # X posts, two a day (Morning, Evening), drawn from approved IG posts.
        "name": "Tweets", "sort": "tweet_date",
        "fields": [
            {"name": "text", "type": "longtext"},
            _link("post_id", "posts"),
            {"name": "tweet_date", "type": "date"},
            _sel("slot", TWEET_SLOTS),
            _sel("status", TWEET_STATUSES),
            _sel("format", TWEET_FORMATS),
            {"name": "thread", "type": "longtext"},     # follow-up tweets for a Thread
            {"name": "chars", "type": "number", "readonly": True},   # len(text), set by the server
            {"name": "image", "type": "text"},          # which image to attach, in words
            {"name": "image_url", "type": "url"},
            {"name": "link", "type": "url"},
            {"name": "slug", "type": "text"},
            {"name": "notes", "type": "longtext"},
        ],
    }),
]
CORE_IDS = frozenset(tid for tid, _ in CORE_TABLES)

# Core fields that were removed from the code. Saved table configs still list them,
# and anything a config lists that the code doesn't is treated as a user-added field,
# so name them here or they come back on the next startup.
RETIRED_FIELDS = {"series": {"weekday"}}   # Dec 10, 2026: weekday → rotation

# Values filled in on create when the client leaves them out.
DEFAULTS = {
    "posts": {"status": "Draft"},
    "needs": {"status": "Open"},
    "tweets": {"status": "Draft"},
}


class RuleError(Exception):
    """A write broke a field type or a content rule. Message is shown to the user."""


def label_for(fields):
    """Human label for a record: name, title, text or ask."""
    for key in ("name", "title", "text", "ask"):
        if fields.get(key):
            return str(fields[key])
    return ""


def _short(s, n=60):
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"


# ── Field types ───────────────────────────────────────────────────────────────

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_HEX_RE = re.compile(r"#[0-9A-F]{6}")


def coerce(fdef, value, lookup):
    """Check one value against its field definition. Returns the value to store."""
    name, t = fdef["name"], fdef["type"]
    if value is None:
        return None
    if value == "" and t not in ("text", "longtext"):
        return None

    if t in ("text", "longtext"):
        if not isinstance(value, str):
            raise RuleError(f"'{name}' must be text")
        return value

    if t == "number":
        if isinstance(value, bool):
            raise RuleError(f"'{name}' must be a number")
        if isinstance(value, (int, float)):
            return value
        if isinstance(value, str):
            try:
                f = float(value.strip())
                return int(f) if f.is_integer() else f
            except ValueError:
                pass
        raise RuleError(f"'{name}' must be a number")

    if t == "date":
        if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
            raise RuleError(f"'{name}' must be a date like 2026-12-07")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise RuleError(f"'{name}': {value} is not a real date")
        return value

    if t == "url":
        if not isinstance(value, str) or not value.startswith(("http://", "https://")):
            raise RuleError(f"'{name}' must be a link starting with https://")
        return value

    if t == "checkbox":
        if not isinstance(value, bool):
            raise RuleError(f"'{name}' must be true or false")
        return value

    if t == "singleSelect":
        if value not in fdef.get("choices", []):
            raise RuleError(f"'{name}' must be one of: {', '.join(fdef.get('choices', []))}")
        return value

    if t == "link":
        target = lookup(fdef["to"])
        if fdef.get("multiple"):
            if not isinstance(value, list) or not all(isinstance(i, str) for i in value):
                raise RuleError(f"'{name}' must be a list of record ids")
            ids = list(dict.fromkeys(value))  # dedupe, keep order
        else:
            if not isinstance(value, str):
                raise RuleError(f"'{name}' must be a record id")
            ids = [value]
        missing = [i for i in ids if i not in target]
        if missing:
            raise RuleError(f"'{name}': no {fdef['to']} record with id {', '.join(missing)}")
        return ids if fdef.get("multiple") else value

    if t == "json":
        return value

    raise RuleError(f"'{name}' has unknown type {t}")


# ── Table rules ───────────────────────────────────────────────────────────────
# Each takes (merged record, record before the write, lookup, record id or None)
# and returns derived field values to store (or None). Raises RuleError.

def _colors_rule(rec, before, lookup, rid):
    out = {}
    raw = rec.get("hex")
    if raw:
        h = raw.strip().upper()
        if not h.startswith("#"):
            h = "#" + h
        if not _HEX_RE.fullmatch(h):
            raise RuleError("hex must look like #6B6B3A")
        if h != raw:
            out["hex"] = h
        rgb = f"{int(h[1:3], 16)}, {int(h[3:5], 16)}, {int(h[5:7], 16)}"
        if rec.get("rgb") != rgb:
            out["rgb"] = rgb
    else:
        if rec.get("rgb"):
            out["rgb"] = None
        if rec.get("verified"):
            raise RuleError("A color can't be verified without a hex value")
    return out


def _formulas_rule(rec, before, lookup, rid):
    parts = rec.get("colors")
    if parts is None:
        return
    if not isinstance(parts, list):
        raise RuleError("colors must be a list of {color_id, ratio, role, fabric}")
    colors = lookup("colors")
    total, seen = 0, set()
    for i, p in enumerate(parts, 1):
        if not isinstance(p, dict):
            raise RuleError(f"colors item {i} must be an object")
        extra = set(p) - {"color_id", "ratio", "role", "fabric"}
        if extra:
            raise RuleError(f"colors item {i}: unknown key {', '.join(sorted(extra))}")
        cid = p.get("color_id")
        if cid not in colors:
            raise RuleError(f"colors item {i}: no color with id {cid!r}")
        if cid in seen:
            raise RuleError(f"colors item {i}: {label_for(colors[cid])} is listed twice")
        seen.add(cid)
        r = p.get("ratio")
        if isinstance(r, bool) or not isinstance(r, (int, float)) or r <= 0:
            raise RuleError(f"colors item {i}: ratio must be a positive number")
        for k in ("role", "fabric"):
            if p.get(k) is not None and not isinstance(p[k], str):
                raise RuleError(f"colors item {i}: {k} must be text")
        total += r
    if parts and abs(total - 100) > 1e-9:
        raise RuleError(f"Formula ratios add up to {total:g}, not 100")


def _facts_rule(rec, before, lookup, rid):
    sources = rec.get("sources")
    if sources is not None:
        if not isinstance(sources, list):
            raise RuleError("sources must be a list of {label, url}")
        for i, s in enumerate(sources, 1):
            if not isinstance(s, dict) or set(s) - {"label", "url"}:
                raise RuleError(f"sources item {i} must be {{label, url}}")
            if not (s.get("label") or s.get("url")):
                raise RuleError(f"sources item {i} needs a label or a url")
            if s.get("url") and not str(s["url"]).startswith(("http://", "https://")):
                raise RuleError(f"sources item {i}: url must start with https://")
    check = rec.get("rule_check")
    if check is not None:
        if not isinstance(check, dict):
            raise RuleError("rule_check must be an object of rule → true/false")
        unknown = set(check) - set(FACT_RULE_KEYS)
        if unknown:
            raise RuleError(f"rule_check: unknown rule {', '.join(sorted(unknown))}. "
                            f"Rules: {', '.join(FACT_RULE_KEYS)}")
        if not all(isinstance(v, bool) for v in check.values()):
            raise RuleError("rule_check values must be true or false")


def _tips_rule(rec, before, lookup, rid):
    if rec.get("type") == "Stylist convention" and not (rec.get("source") or "").strip():
        raise RuleError("A Stylist convention tip needs a source")


def _posts_rule(rec, before, lookup, rid):
    # Hard rule: only verified facts and tips, and formulas whose colors are all verified.
    # Checked when the link changes, so a later un-verify doesn't lock unrelated edits.
    for field, table, word in (("fact_ids", "facts", "facts"), ("tip_ids", "tips", "tips")):
        if rec.get(field) == before.get(field):
            continue
        recs = lookup(table)
        bad = [_short(label_for(recs[i])) for i in rec.get(field) or [] if not recs[i].get("verified")]
        if bad:
            raise RuleError(f"Posts can only use verified {word}. Not verified: {'; '.join(bad)}")

    fid = rec.get("formula_id")
    if fid and fid != before.get("formula_id"):
        formula = lookup("formulas")[fid]
        colors = lookup("colors")
        bad = []
        for p in formula.get("colors") or []:
            c = colors.get(p.get("color_id"), {})
            if not c.get("verified"):
                bad.append(c.get("name") or p.get("color_id"))
        if bad:
            raise RuleError(f"Formula '{formula.get('name')}' uses unverified colors: "
                            f"{', '.join(bad)}. Verify them or open a Needs row instead.")

    slides = rec.get("slides")
    if slides is not None:
        if not isinstance(slides, list):
            raise RuleError("slides must be a list of {template, content, image_url}")
        for i, s in enumerate(slides, 1):
            if not isinstance(s, dict) or not isinstance(s.get("template"), str) or not s["template"]:
                raise RuleError(f"slide {i} needs a template name")
            if set(s) - {"template", "content", "image_url"}:
                raise RuleError(f"slide {i}: allowed keys are template, content, image_url")
            if s.get("content") is not None and not isinstance(s["content"], dict):
                raise RuleError(f"slide {i}: content must be an object")
            url = s.get("image_url")
            if url is not None and not str(url).startswith(("http://", "https://")):
                raise RuleError(f"slide {i}: image_url must start with https://")

    pins = rec.get("pins")
    if pins is not None:
        if not isinstance(pins, list):
            raise RuleError("pins must be a list of {title, image_url}")
        for i, pin in enumerate(pins, 1):
            if not isinstance(pin, dict) or set(pin) - {"title", "image_url", "artboard"}:
                raise RuleError(f"pin {i}: allowed keys are title, image_url, artboard")
            if not str(pin.get("image_url") or "").startswith(("http://", "https://")):
                raise RuleError(f"pin {i}: image_url must start with https://")
            if len(pin.get("title") or "") > 100:
                raise RuleError(f"pin {i}: Pinterest titles max out at 100 characters")

    status = rec.get("status")
    if rid and status == "Posted" and before.get("status") not in ("Approved", "Posted"):
        raise RuleError("Approve the post before marking it Posted.")
    if rid and status in ("Approved", "Posted") and status != before.get("status"):
        open_needs = open_needs_for(rid, lookup)
        if open_needs:
            raise RuleError(f"This post has {len(open_needs)} open Need{'' if len(open_needs) == 1 else 's'}. Finish {'it' if len(open_needs) == 1 else 'them'} before "
                            f"marking it {status}.")


def _needs_rule(rec, before, lookup, rid):
    if not (rec.get("ask") or "").strip():
        raise RuleError("A Needs row needs an ask, e.g. \"Write: trust the suede\"")


def _tweets_rule(rec, before, lookup, rid):
    text = (rec.get("text") or "").strip()
    if not text:
        raise RuleError("A tweet needs text")
    if len(text) > TWEET_MAX:
        raise RuleError(f"Tweets max out at {TWEET_MAX} characters (this one is {len(text)})")
    return {"chars": len(text)} if rec.get("chars") != len(text) else {}


TABLE_RULES = {
    "colors": _colors_rule,
    "formulas": _formulas_rule,
    "facts": _facts_rule,
    "tips": _tips_rule,
    "posts": _posts_rule,
    "needs": _needs_rule,
    "tweets": _tweets_rule,
}


# ── Validation entry point ────────────────────────────────────────────────────

def validate(table_id, cfg, current, updates, lookup, record_id=None):
    """
    Check a create (current=None) or an update against field types and table rules.

    Returns (clean, merged):
      clean  — the field changes to store (None = remove the field)
      merged — the full record after the write
    Raises RuleError with a message meant for the user.
    """
    if not isinstance(updates, dict):
        raise RuleError("Body must be a JSON object of field → value")
    defs = {f["name"]: f for f in cfg.get("fields", [])}

    clean = {}
    for name, value in updates.items():
        if name in SYSTEM_FIELDS or name == "_id":
            raise RuleError(f"'{name}' is set by the server")
        fdef = defs.get(name)
        if fdef is None:
            if value is None:          # clearing a stray field is always allowed
                clean[name] = None
                continue
            raise RuleError(f"Unknown field '{name}' for {cfg.get('name', table_id)}")
        if fdef.get("readonly"):
            raise RuleError(f"'{name}' is calculated by the server")
        clean[name] = coerce(fdef, value, lookup)

    if current is None:
        for k, v in DEFAULTS.get(table_id, {}).items():
            if clean.get(k) is None:
                clean[k] = v

    merged = dict(current or {})
    for k, v in clean.items():
        if v is None:
            merged.pop(k, None)
        else:
            merged[k] = v

    rule = TABLE_RULES.get(table_id)
    if rule:
        derived = rule(merged, current or {}, lookup, record_id) or {}
        for k, v in derived.items():
            clean[k] = v
            if v is None:
                merged.pop(k, None)
            else:
                merged[k] = v
    return clean, merged


# ── Needs → post status ───────────────────────────────────────────────────────

def open_needs_for(post_id, lookup):
    return [n for n in lookup("needs").values()
            if n.get("post_id") == post_id and n.get("status") == "Open"]


def post_status_for_needs(post, open_count):
    """
    New status for a post after its Needs change, or None to leave it.
    Open needs pull a Draft/Approved post to "Needs you"; when the last one
    closes, a "Needs you" post goes back to Draft, ready for approval.
    """
    status = post.get("status")
    if open_count and status in ("Draft", "Approved"):
        return "Needs you"
    if not open_count and status == "Needs you":
        return "Draft"
    return None


# ── Referential integrity ─────────────────────────────────────────────────────

def references_to(table_id, record_id, configs, lookup):
    """Labels of records that link to table_id/record_id (blocks deletes)."""
    refs = []
    for tid, cfg in configs.items():
        for f in cfg.get("fields", []):
            if f["type"] == "link" and f.get("to") == table_id:
                for rid, rec in lookup(tid).items():
                    v = rec.get(f["name"])
                    if record_id in (v if isinstance(v, list) else [v]):
                        refs.append(f"{cfg['name']}: {_short(label_for(rec) or rid, 40)}")
            elif f["type"] == "json" and f.get("refs") == table_id:
                key = f.get("ref_key", "id")
                for rid, rec in lookup(tid).items():
                    items = rec.get(f["name"]) or []
                    if any(isinstance(p, dict) and p.get(key) == record_id for p in items):
                        refs.append(f"{cfg['name']}: {_short(label_for(rec) or rid, 40)}")
    return refs
