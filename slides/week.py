"""
slides/week.py — the tools /draft-week uses
============================================
    .venv/bin/python -m slides.week plan 2026-12-24     # post slots in the 7 days from then, as JSON
    .venv/bin/python -m slides.week library             # what's verified and usable, as JSON
    .venv/bin/python -m slides.week draft FILE --check  # check a drafted post, change nothing
    .venv/bin/python -m slides.week draft FILE          # check, render, create post + Needs
    .venv/bin/python -m slides.week stub FILE           # a post that can't be drafted yet:
                                                        #   creates it with notes + Needs, no slides

A draft FILE is JSON:
    {"post": {"title", "series", "post_date", "caption", "pinterest_title", "x_text",
              "app_slide", "notes"},
     "slides": [{"template", "content"}, ...],
     "needs": [{"type": "Joke approval", "ask": "..."}, ...]}

formula_id, fact_ids, tip_ids and asset_ids are filled in from what the slides use.
Nothing is created unless every check passes. Talks to Backstage over its API
(see slides/render.py for BACKSTAGE_URL and BACKSTAGE_KEY).
"""

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import date, timedelta

from backstage import CADENCE_DAYS, DEFAULT_CADENCE_START
from slides.build import BANNED, Library, SlideError
from slides.render import LIB_TABLES, ROOT, Api, _report, due_for, publish, render_slides

SERIES_TEMPLATES = {
    "Color Formula": ["formula-cover", "formula-fabrics"],
    "Style or Color History": ["history-cover", "history-facts"],
    "Runway Reference": ["runway-looks", "runway-steal"],
    "Style Influence Code": ["influence-cover", "influence-code"],
    "Weekly Challenge": ["play-cover", "play-levels"],
    "Outfit Repeater": ["repeater-cover", "repeater-ways"],
    "Color of the Year": ["coty-cover", "formula-fabrics"],
}
NEED_TYPES = ["Handwriting", "Photo approval", "Joke approval", "Fact check", "Other"]


def _posts(api):
    return [p for p in api.call("GET", "/api/records/posts") if p.get("post_date")]


# ── plan ──────────────────────────────────────────────────────────────────────
# One post every CADENCE_DAYS days, weekends included, counted from the
# cadence_start setting. Slot k (k = 0 on cadence_start) takes the k-th turn of
# the rotation: series ordered by their rotation number, cycling. Series that
# share a number alternate each time that turn comes round, in table order.
# The schedule is fixed by date, not by what got posted, so the calendar and
# /draft-week always agree and moving one post never reshuffles the rest.

class Cadence:
    def __init__(self, series, start=DEFAULT_CADENCE_START, every=CADENCE_DAYS):
        self.start, self.every = date.fromisoformat(start), every
        ordered = sorted(series, key=lambda s: s.get("created_at") or "")
        nums = sorted({s["rotation"] for s in ordered if str(s.get("rotation", "")).isdigit()}, key=int)
        self.turns = [[s["name"] for s in ordered if s.get("rotation") == n] for n in nums]

    def is_slot(self, day):
        """A post day: on or after the start, every `every` days. Nothing before the start."""
        return day >= self.start and (day - self.start).days % self.every == 0

    def series_for(self, day):
        """Series for a post day (None when there's no rotation or it isn't a post day)."""
        if not self.turns or not self.is_slot(day):
            return None
        k = (day - self.start).days // self.every
        group = self.turns[k % len(self.turns)]
        return group[(k // len(self.turns)) % len(group)]


def cadence(api):
    start = api.call("GET", "/api/settings/cadence_start").get("value") or DEFAULT_CADENCE_START
    return Cadence(api.call("GET", "/api/records/series"), start)


def plan(start, api, days=7):
    first = date.fromisoformat(start)
    end = first + timedelta(days=days)
    cad = cadence(api)
    posts = _posts(api)
    by_date = {}
    for p in posts:
        by_date.setdefault(p["post_date"], []).append(p)

    # The app slide alternates post by post, carrying on from the last post before this window.
    before = sorted((p for p in posts if p["post_date"] < first.isoformat()), key=lambda p: p["post_date"])
    app_next = not before[-1].get("app_slide") if before else True

    # Color of the Year goes out early December: it takes the first post day from Dec 1 to 14
    # in a year with no Color of the Year post yet.
    coty_years = {p["post_date"][:4] for p in posts if p.get("series") == "Color of the Year"}

    slots, off = [], []
    for i in range(days):
        day = first + timedelta(days=i)
        iso = day.isoformat()
        existing = by_date.get(iso, [])
        if not cad.is_slot(day):
            off += [f"{iso}: {p.get('title') or 'untitled'} ({p.get('series')}, {p['_id']})" for p in existing]
            continue
        series = cad.series_for(day)
        if day.month == 12 and day.day <= 14 and str(day.year) not in coty_years:
            series = "Color of the Year"
            coty_years.add(str(day.year))
        slot = {"date": iso, "weekday": day.strftime("%a"), "series": series,
                "templates": SERIES_TEMPLATES.get(series, []) + (["app-tag"] if app_next else []),
                "app_slide": app_next}
        if existing:
            slot["skip"] = "already has: " + "; ".join(
                f"{p.get('title') or 'untitled'} ({p.get('status')}, {p['_id']})" for p in existing)
            app_next = not existing[-1].get("app_slide")
        else:
            app_next = not app_next
        slots.append(slot)
    out = {"from": first.isoformat(), "to": (end - timedelta(days=1)).isoformat(),
           "every_days": cad.every, "cadence_start": cad.start.isoformat(), "slots": slots}
    if off:
        out["posts_off_cadence"] = off
    return out


# ── library ───────────────────────────────────────────────────────────────────

def library(api):
    t = {name: api.call("GET", f"/api/records/{name}") for name in LIB_TABLES}
    colors = {c["_id"]: c for c in t["colors"]}
    out = {"colors": [], "colors_not_usable": [], "formulas": [], "facts": [], "facts_not_usable": [],
           "tips": [], "tips_not_usable": [], "assets": []}
    for c in t["colors"]:
        if c.get("verified"):
            out["colors"].append({"name": c["name"], "hex": c["hex"], "source": c.get("source")})
        else:
            out["colors_not_usable"].append({"name": c.get("name"), "why": "no hex" if not c.get("hex") else "not verified"})
    for f in t["formulas"]:
        items = f.get("colors") or []
        parts = [{"color": colors.get(p["color_id"], {}).get("name"), "ratio": p["ratio"],
                  "role": p.get("role"), "fabric": p.get("fabric")} for p in items]
        blocked = [colors.get(p["color_id"], {}).get("name") or p["color_id"]
                   for p in items if not colors.get(p["color_id"], {}).get("verified")]
        out["formulas"].append({
            "name": f["name"], "colors": parts, "skip_line": f.get("skip_line"), "influence": f.get("influence"),
            "usable": not blocked, "blocked_by": blocked,
            "missing_fabric_or_role": [p["color"] for p in parts if not (p["fabric"] and p["role"])]})
    for x in t["facts"]:
        row = {"id": x["_id"], "text": x.get("text"), "legend": bool(x.get("legend")),
               "sources": len(x.get("sources") or []),
               "rules_checked": sum(1 for v in (x.get("rule_check") or {}).values() if v)}
        (out["facts"] if x.get("verified") else out["facts_not_usable"]).append(row)
    for x in t["tips"]:
        row = {"id": x["_id"], "type": x.get("type"), "text": x.get("text"), "reason": x.get("reason")}
        (out["tips"] if x.get("verified") else out["tips_not_usable"]).append(row)
    out["assets"] = [{"id": a["_id"], "kind": a.get("kind"), "source": a.get("source"), "url": a.get("url")}
                     for a in t["assets"] if a.get("approved")]
    since = (date.today() - timedelta(weeks=8)).isoformat()
    out["recent_posts"] = sorted(
        ({"date": p["post_date"], "series": p.get("series"), "title": p.get("title"),
          "formula": next((f["name"] for f in t["formulas"] if f["_id"] == p.get("formula_id")), None)}
         for p in _posts(api) if p["post_date"] >= since), key=lambda p: p["date"])
    return out


# ── draft ─────────────────────────────────────────────────────────────────────

def _banlist():
    with open(os.path.join(ROOT, "content-bible", "ai-phrase-banlist.md")) as f:
        text = f.read()
    m = re.search(r"## Words\n\n(.+?)\n", text)
    words = [re.sub(r"\s*\(.*", "", w).strip() for w in m.group(1).split("·")] if m else []
    return [w for w in words if w]


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def check_copy(post, slides):
    """Caption, Pinterest and X rules from content-bible/captions.md, plus the banlist everywhere."""
    errors = []
    cap = post.get("caption") or ""
    if not cap.strip():
        errors.append("caption is empty")
    tags = re.findall(r"#\w+", cap)
    if len(tags) > 5:
        errors.append(f"caption has {len(tags)} hashtags; max 5")
    if len(cap) > 2200:
        errors.append(f"caption is {len(cap)} characters; max 2200")
    if not (re.search(r"\b(What Should I Wear|the app)\b", cap, re.I) and re.search(r"\b(I|I'm|I've|I'd|my)\b", cap)):
        errors.append("caption needs one first-person line about the app (\"I built What Should I Wear to…\")")
    if not (post.get("pinterest_title") or "").strip():
        errors.append("pinterest_title is empty")
    elif len(post["pinterest_title"]) > 100:
        errors.append(f"pinterest_title is {len(post['pinterest_title'])} characters; max 100")
    if not (post.get("x_text") or "").strip():
        errors.append("x_text is empty")
    elif len(post["x_text"]) > 280:
        errors.append(f"x_text is {len(post['x_text'])} characters; max 280")
    if "!" in "".join(_strings([s.get("content") for s in slides])):
        errors.append("slides use an exclamation mark (voice.md: none on slides)")
    if cap.count("!") > 1:
        errors.append("caption has more than one exclamation mark")
    words = _banlist()
    fields = {"caption": cap, "pinterest_title": post.get("pinterest_title") or "",
              "x_text": post.get("x_text") or "", "slides": " ".join(_strings([s.get("content") for s in slides]))}
    for where, text in fields.items():
        for pat, why in BANNED:
            if re.search(pat, text, re.I if pat.islower() or "|" in pat else 0):
                errors.append(f"{where}: {why}")
        for w in words:
            if re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", text, re.I):
                errors.append(f"{where}: banned phrase \"{w}\" (ai-phrase-banlist.md)")
    return errors


def links(slides, lib):
    """formula_id, fact_ids, tip_ids, asset_ids from what the slides reference."""
    out = {"formula_id": None, "fact_ids": [], "tip_ids": [], "asset_ids": []}

    def add(field, table, ref):
        rid = lib.find_id(table, ref)
        if rid not in out[field]:
            out[field].append(rid)

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "fact" and isinstance(v, str):
                    add("fact_ids", "facts", v)
                elif k == "tip" and isinstance(v, str):
                    add("tip_ids", "tips", v)
                elif k == "asset" and isinstance(v, str):
                    add("asset_ids", "assets", v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    for s in slides:
        c = s.get("content") or {}
        if c.get("formula"):
            fid = lib.find_id("formulas", c["formula"])
            if out["formula_id"] not in (None, fid):
                raise SlideError("slides use two different formulas; a post has one")
            out["formula_id"] = fid
        for ref in c.get("why") or []:
            if ref:
                add("tip_ids", "tips", ref)
        walk(c)
    return {k: v for k, v in out.items() if v}


def _load(path):
    with open(path) as f:
        d = json.load(f)
    if not isinstance(d, dict) or not isinstance(d.get("post"), dict):
        sys.exit(f"{path}: expected {{\"post\": {{...}}, \"slides\": [...], \"needs\": [...]}}")
    return d


def _check_post(d, api, need_slides=True):
    post, slides, needs = d["post"], d.get("slides") or [], d.get("needs") or []
    errors = []
    for k in ("title", "series", "post_date"):
        if not post.get(k):
            errors.append(f"post.{k} is missing")
    allowed = {"title", "series", "post_date", "caption", "pinterest_title", "x_text", "app_slide", "notes"}
    if set(post) - allowed:
        errors.append(f"post can't set: {', '.join(sorted(set(post) - allowed))} (filled in or set by Backstage)")
    for n in needs:
        if n.get("type") not in NEED_TYPES or not (n.get("ask") or "").strip():
            errors.append(f"need {n} must have a type ({', '.join(NEED_TYPES)}) and an ask")
    if post.get("post_date"):
        clash = [p for p in _posts(api) if p["post_date"] == post["post_date"]]
        if clash:
            errors.append(f"{post['post_date']} already has a post: {clash[0].get('title')} ({clash[0]['_id']})")
    if need_slides:
        names = [s.get("template") for s in slides]
        allowed_t = SERIES_TEMPLATES.get(post.get("series"), [])
        body = [n for n in names if n != "app-tag"]
        if not body:
            errors.append("no slides")
        elif not allowed_t:
            errors.append(f"unknown series {post.get('series')!r}")
        elif body[0] != allowed_t[0]:
            errors.append(f"{post['series']} starts with {allowed_t[0]}, not {body[0]}")
        for n in body:
            if n not in allowed_t:
                errors.append(f"{n} isn't a {post.get('series')} template ({', '.join(allowed_t)})")
        if bool(post.get("app_slide")) != ("app-tag" in names):
            errors.append("app_slide and the slides disagree: app_slide true means the last slide is app-tag")
        if "app-tag" in names and names[-1] != "app-tag":
            errors.append("app-tag must be the last slide")
        errors += check_copy(post, slides)
    return errors


def draft(path, check_only=False):
    d = _load(path)
    api = Api()
    errors = _check_post(d, api)
    tables = {t: {r["_id"]: r for r in api.call("GET", f"/api/records/{t}")} for t in LIB_TABLES}
    lib = Library(tables)
    try:
        link = links(d.get("slides") or [], lib)
    except SlideError as e:
        errors.append(str(e))
        link = {}
    out_dir = tempfile.mkdtemp(prefix="draft-")
    res = render_slides(d.get("slides") or [], lib, out_dir) if d.get("slides") else \
        {"files": [], "errors": [], "warnings": [], "needs": [], "slide_of": {}}
    res["errors"] = errors + res["errors"]
    _report(res)
    if res["errors"]:
        sys.exit(f"Not created: {len(res['errors'])} problem(s) above.")
    if check_only:
        print(f"OK: would create the post with {len(res['files'])} slides and "
              f"{len(res['needs']) + len(d.get('needs') or [])} Needs. Slides in {out_dir}")
        return
    post = dict(d["post"], status="Draft", **link)
    post["slides"] = [{"template": s["template"], "content": s.get("content") or {}} for s in d["slides"]]
    pid = api.call("POST", "/api/records/posts", post)["id"]
    try:
        opened = publish(api, pid, post["slides"], res["files"],
                         res["needs"] + [(n["type"], n["ask"]) for n in d.get("needs") or []], [], post["post_date"],
                         res["slide_of"])
    except SystemExit as e:
        sys.exit(f"{e}\nThe post {pid} was created but its slides were not saved. "
                 f"Run: .venv/bin/python -m slides.render post {pid}")
    final = api.call("GET", f"/api/records/posts/{pid}")
    print(json.dumps({"created": pid, "title": final.get("title"), "date": final.get("post_date"),
                      "status": final.get("status"), "slides": len(post["slides"]),
                      "needs": [f"{t}: {a}" for t, a in opened], "warnings": res["warnings"]}, indent=1))


def stub(path):
    d = _load(path)
    api = Api()
    errors = _check_post(d, api, need_slides=False)
    if not d.get("needs"):
        errors.append("a stub needs at least one Need saying what's missing")
    if not (d["post"].get("notes") or "").strip():
        errors.append("a stub needs notes: the idea, and what you'd draft once the Needs are done")
    if errors:
        for e in errors:
            print("ERROR:", e)
        sys.exit("Not created.")
    pid = api.call("POST", "/api/records/posts", dict(d["post"], status="Draft"))["id"]
    for n in d["needs"]:
        fields = {"type": n["type"], "ask": n["ask"], "post_id": pid}
        if due_for(d["post"]["post_date"]):
            fields["due_date"] = due_for(d["post"]["post_date"])
        api.call("POST", "/api/records/needs", fields)
    final = api.call("GET", f"/api/records/posts/{pid}")
    print(json.dumps({"created": pid, "title": final.get("title"), "status": final.get("status"),
                      "needs": [n["ask"] for n in d["needs"]]}, indent=1))


def main():
    ap = argparse.ArgumentParser(description="Tools for /draft-week")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("start", help="first day to plan, YYYY-MM-DD")
    p.add_argument("--days", type=int, default=7, help="how many days to plan (default 7)")
    sub.add_parser("library")
    p = sub.add_parser("draft")
    p.add_argument("file")
    p.add_argument("--check", action="store_true", help="check and render only; create nothing")
    p = sub.add_parser("stub")
    p.add_argument("file")
    a = ap.parse_args()
    if a.cmd == "plan":
        print(json.dumps(plan(a.start, Api(), a.days), indent=1))
    elif a.cmd == "library":
        print(json.dumps(library(Api()), indent=1, ensure_ascii=False))
    elif a.cmd == "draft":
        draft(a.file, a.check)
    else:
        stub(a.file)


if __name__ == "__main__":
    main()
