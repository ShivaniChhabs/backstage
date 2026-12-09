"""
slides/build.py — slide content JSON → HTML
============================================
Resolves everything a slide refers to against the libraries, so a slide can't
show an unverified or invented value:

  colors    name or id from Colors; must be verified. Hex is never in content.
  formula   name or id from Formulas; all its colors must be verified.
  facts     id (or the start of the text) from Facts; must be verified.
  tip       id (or the start of the text) from Tips; must be verified.
  photo     {"label": "moss on wet stone", "asset": id?, "caption": str?}
  note      {"text": "trust the suede", "row": 0?}  one handwritten line

Anything wrong raises SlideError. A missing photo is not an error: the slide
gets a visible placeholder and the build returns a Need for it. When that Need
is Done with an upload, the next render uses the upload. Likewise a Done
Handwriting Need asking "Write: <note text>" replaces the Caveat stand-in.
"""

import os
import re

from jinja2 import Environment, FileSystemLoader, select_autoescape

W, H = 1080, 1350

_env = Environment(loader=FileSystemLoader(os.path.join(os.path.dirname(__file__), "templates")),
                   autoescape=select_autoescape(["html"]))

# name → (file, label above the title, required content keys)
TEMPLATES = {
    "formula-cover":   ("cover.html", "Color formula", ["title", "intro", "formula", "photo"]),
    "formula-fabrics": ("rows.html", "", ["title", "formula"]),
    "history-cover":   ("history-cover.html", "Style history", ["title", "intro", "photo"]),
    "history-facts":   ("history-facts.html", "", ["title", "paragraphs", "fun_fact"]),
    "runway-looks":    ("runway-looks.html", "Runway reference", ["title", "looks"]),
    "runway-steal":    ("rows.html", "", ["title", "rows"]),
    "influence-cover": ("cover.html", "Style influence code", ["title", "intro", "photo"]),
    "influence-code":  ("rows.html", "", ["title", "rows"]),
    "play-cover":      ("play-cover.html", "Weekly challenge", ["title", "rules", "photo"]),
    "play-levels":     ("rows.html", "", ["title", "rows"]),
    "repeater-cover":  ("cover.html", "Outfit repeater", ["title", "intro", "photo"]),
    "repeater-ways":   ("rows.html", "", ["title", "rows"]),
    "coty-cover":      ("cover.html", "Color of the year", ["title", "intro", "photo"]),
    "app-tag":         ("app-tag.html", "", ["intro"]),
}

OPTIONAL = {"kicker", "footer", "note", "colors", "points", "sticky", "stamp", "formula",
            "photo", "tip", "title", "why"}

BANNED = [(r"—", "em dash"), (r"save this", '"save this"'),
          (r"\[[A-Z ]{3,}\]", "unfilled placeholder"),
          (r"admit one|opening night|\bcurtains?\b|\btickets?\b|(?<!dress )\brehears", "theater reference")]


class SlideError(ValueError):
    pass


class Library:
    """The content tables as {table: {id: record}}, plus this post's finished Needs."""

    def __init__(self, tables, done_needs=()):
        self.t = tables
        self.uploads = {n["ask"].strip(): n["upload"] for n in done_needs
                        if n.get("status") == "Done" and n.get("upload") and n.get("ask")}

    def find(self, table, ref):
        recs = self.t.get(table, {})
        if ref in recs:
            return recs[ref]
        key = "text" if table in ("facts", "tips") else "name"
        low = str(ref).strip().lower()
        if key == "name":
            hits = [r for r in recs.values() if str(r.get(key, "")).lower() == low]
        else:
            hits = [r for r in recs.values() if low and str(r.get(key, "")).lower().startswith(low)]
        if len(hits) != 1:
            raise SlideError(f"{'No' if not hits else 'More than one'} match in {table} for '{ref}'")
        return hits[0]

    def find_id(self, table, ref):
        rec = self.find(table, ref)
        return next(i for i, r in self.t[table].items() if r is rec)

    def verified(self, table, ref):
        r = self.find(table, ref)
        if not r.get("verified"):
            raise SlideError(f"{table[:-1].capitalize()} '{r.get('name') or r.get('text')}' is not verified")
        return r

    def color(self, ref):
        c = self.verified("colors", ref)
        return {"name": c["name"], "hex": c["hex"],
                "close_match": c.get("source") == "Pantone close match"}

    def formula(self, ref):
        f = self.find("formulas", ref)
        parts = [dict(self.color(p["color_id"]), ratio=p["ratio"], role=p.get("role"),
                      fabric=p.get("fabric")) for p in f.get("colors") or []]
        if not 2 <= len(parts) <= 4:
            raise SlideError(f"Formula '{f.get('name')}' needs 2 to 4 colors to fit a slide")
        return f, parts


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def build(template, content, lib):
    """Returns (html, needs) where needs is [(type, ask)]. Raises SlideError."""
    if template not in TEMPLATES:
        raise SlideError(f"Unknown template '{template}'. Templates: {', '.join(TEMPLATES)}")
    file, kicker, required = TEMPLATES[template]
    content = content or {}
    missing = [k for k in required if not content.get(k)]
    if missing:
        raise SlideError(f"{template} is missing: {', '.join(missing)}")
    unknown = set(content) - set(required) - OPTIONAL
    if unknown:
        raise SlideError(f"{template} doesn't use: {', '.join(sorted(unknown))}")
    for s in _strings(content):
        for pat, why in BANNED:
            if re.search(pat, s, re.I if pat.islower() or "|" in pat else 0):
                raise SlideError(f"{template}: {why} in '{s[:60]}'")

    needs = []

    def photo(p):
        if not isinstance(p, dict) or not (p.get("label") or "").strip():
            raise SlideError(f"{template}: each photo needs a label saying what it shows")
        ask = f"Photo: {p['label'].strip()}"
        url = lib.uploads.get(ask)
        if not url and p.get("asset"):
            a = lib.t.get("assets", {}).get(p["asset"])
            if not a:
                raise SlideError(f"No asset {p['asset']}")
            if a.get("approved"):
                url = a.get("url")
        if not url:
            needs.append(("Photo approval", ask))
        return {"url": url, "label": p["label"], "caption": p.get("caption")}

    ctx = {"kicker": content.get("kicker") or kicker, "title": content.get("title"),
           "intro": content.get("intro"), "footer": content.get("footer"),
           "points": content.get("points") or [], "stamp": content.get("stamp"),
           "rules": content.get("rules") or [], "ratio": [], "sticky": None, "note": None,
           "photo": None, "rows": []}

    if content.get("photo"):
        ctx["photo"] = photo(content["photo"])
    ctx["colors"] = [lib.color(c) for c in content.get("colors") or []]
    if len(ctx["colors"]) > 4:
        raise SlideError(f"{template}: at most 4 colors")

    formula = parts = None
    if content.get("formula"):
        formula, parts = lib.formula(content["formula"])
        if file == "cover.html":
            ctx["colors"] = ctx["ratio"] = parts

    if template == "formula-fabrics":
        # why: one verified tip (or null) per color, in formula order
        why = (content.get("why") or []) + [None] * len(parts)
        for p, tip in zip(parts, why):
            if not p["fabric"]:
                raise SlideError(f"Formula '{formula['name']}' has no fabric for {p['name']}")
            sub = f"{p['ratio']}%" + (f" · {p['role']}" if p["role"] else "")
            ctx["rows"].append({"heading": p["name"], "sub": sub, "swatch": p,
                                "text": p["fabric"].rstrip(".") + "."
                                + (" " + lib.verified("tips", tip)["text"] if tip else "")})
        if formula.get("skip_line"):
            ctx["sticky"] = {"label": "Skip", "text": formula["skip_line"]}
    elif file == "rows.html":
        rows = content["rows"]
        if not 2 <= len(rows) <= 4:
            raise SlideError(f"{template}: 2 to 4 rows")
        for r in rows:
            if not r.get("heading") or not r.get("text"):
                raise SlideError(f"{template}: each row needs a heading and text")
            ctx["rows"].append({
                "tag": r.get("tag", ""), "heading": r["heading"], "sub": r.get("sub"), "text": r["text"],
                "photo": photo(r["photo"]) if r.get("photo") else None,
                "swatch": lib.color(r["swatch"]) if r.get("swatch") else None,
                "colors": [lib.color(c) for c in r.get("colors") or []]})

    if content.get("tip"):
        ctx["sticky"] = {"label": "Tip", "text": lib.verified("tips", content["tip"])["text"]}
    elif content.get("sticky"):
        ctx["sticky"] = {"label": content["sticky"].get("label", "Skip"), "text": content["sticky"]["text"]}

    if template == "history-facts":
        # Each is {"fact": ref, "text": optional rewording}. No fact, no paragraph.
        used = []

        def fact(p):
            if not isinstance(p, dict) or not p.get("fact"):
                raise SlideError("history-facts: every paragraph and the fun fact must name a fact")
            f = lib.verified("facts", p["fact"])
            used.append(f)
            text = p.get("text") or f["text"]
            if f.get("legend") and "legend" not in text.lower():
                raise SlideError(f"This fact is a legend, so the slide must say so: '{text[:60]}'")
            return text

        ctx["paragraphs"] = [fact(p) for p in content["paragraphs"]]
        ctx["fun_fact"] = fact(content["fun_fact"])
        labels = []
        for f in used:
            for s in f.get("sources") or []:
                name = s.get("label") or s.get("url")
                if name not in labels:
                    labels.append(name)
        ctx["sources"] = labels
        # The stamp vouches for the fun fact, so count only that fact's sources.
        ctx["source_count"] = len(used[-1].get("sources") or [])

    if template == "runway-looks":
        if len(content["looks"]) != 2:
            raise SlideError("runway-looks needs exactly two looks")
        ctx["looks"] = [{
            "show": l["show"], "photo": photo(l.get("croquis")),
            "pieces": [{"text": p["text"], "color": lib.color(p["color"]) if p.get("color") else None}
                       for p in l["pieces"]]} for l in content["looks"]]

    if template == "app-tag":
        ctx["title"] = content.get("title") or "Try this formula on your own closet."

    n = content.get("note")
    if n:
        if not isinstance(n, dict) or not n.get("text"):
            raise SlideError("note must be {text, row?}")
        ask = f"Write: {n['text'].strip()}"
        ctx["note"] = {"text": n["text"], "row": int(n.get("row", 0)), "url": lib.uploads.get(ask)}
        if not ctx["note"]["url"]:
            needs.append(("Handwriting", ask))   # Caveat stands in until the scan is uploaded

    return _env.get_template(file).render(**ctx), needs


# ── Lightness contrast (brief: flag combos that won't read on a phone) ────────

MIN_DELTA_L = 12   # CIE L* points; below this two swatches blur together at thumbnail size


def lightness(hexv):
    """CIE L* (0 black, 100 white) of #RRGGBB."""
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(int(hexv[i:i + 2], 16)) for i in (1, 3, 5))
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return 116 * y ** (1 / 3) - 16 if y > 0.008856 else 903.3 * y


def weak_pairs(colors):
    """[(name, name, ΔL*)] for pairs too close in lightness."""
    out = []
    for i, a in enumerate(colors):
        for b in colors[i + 1:]:
            d = abs(lightness(a["hex"]) - lightness(b["hex"]))
            if d < MIN_DELTA_L:
                out.append((a["name"], b["name"], round(d, 1)))
    return out
