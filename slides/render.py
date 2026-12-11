"""
slides/render.py — render slides to 1080×1350 PNGs, on a Mac
=============================================================
    .venv/bin/python -m slides.render samples            # slides/samples.json → renders/samples/
    .venv/bin/python -m slides.render post <post_id>     # render, check, upload, save on the post
    .venv/bin/python -m slides.render post <post_id> --dry-run   # only write renders/<post_id>/

`post` talks to Backstage over its API: BACKSTAGE_URL (default
http://127.0.0.1:5050; .env points it at the live site) and BACKSTAGE_KEY
(default: the first key in API_KEYS).
Images go through POST /api/upload, so Cloudinary credentials stay on the server.
If any slide breaks a layout rule nothing is uploaded.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

from slides.build import H, W, Library, SlideError, build, weak_pairs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RENDERS = os.path.join(ROOT, "renders")
LIB_TABLES = ["colors", "formulas", "facts", "tips", "assets"]


def render_slides(slides, lib, out_dir):
    """[{template, content}] → {files, errors, warnings, needs}. Writes PNGs to out_dir."""
    result = {"files": [], "errors": [], "warnings": [], "needs": [], "slide_of": {}}
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(HERE, "checks.js")) as f:
        checks = f.read()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")   # the Chrome already on this Mac
        page = browser.new_page(viewport={"width": W, "height": H})
        # The page reads handwriting photos pixel by pixel, which needs CORS on images.
        def cors(route):
            try:
                r = route.fetch()
            except Exception:
                return route.abort()
            route.fulfill(response=r, headers={**r.headers, "access-control-allow-origin": "*"})
        page.route(lambda u: not u.startswith("data:") and "fonts.g" not in u, cors)
        for i, s in enumerate(slides, 1):
            where = f"Slide {i} ({s['template']})"
            path = os.path.join(out_dir, f"{i:02d}-{s['template']}.png")
            try:
                html, needs = build(s["template"], s.get("content"), lib)
            except (SlideError, KeyError, TypeError, AttributeError) as e:
                what = e if isinstance(e, SlideError) else f"content has the wrong shape ({e!r})"
                result["errors"].append(f"{where}: {what}")
                result["files"].append(None)
                continue
            page.set_content(html, wait_until="load")
            page.evaluate("ready()")
            found = page.evaluate(checks)
            result["errors"] += [f"{where}: {e}" for e in found["errors"]]
            result["warnings"] += [f"{where}: {e}" for e in found["warnings"]]
            for n in needs:
                if n not in result["needs"]:
                    result["needs"].append(n)
                    result["slide_of"][n[1]] = i
            if (s.get("content") or {}).get("formula"):
                for a, b, d in weak_pairs(lib.formula(s["content"]["formula"])[1]):
                    msg = f"{a} and {b} are close in lightness ({d} apart), hard to tell apart on a phone"
                    if msg not in result["warnings"]:
                        result["warnings"].append(msg)
            page.screenshot(path=path)
            result["files"].append(path)
        browser.close()
    return result


class Api:
    def __init__(self):
        load_dotenv(os.path.join(ROOT, ".env"))
        self.base = os.getenv("BACKSTAGE_URL", "http://127.0.0.1:5050").rstrip("/")
        self.key = os.getenv("BACKSTAGE_KEY") or os.getenv("API_KEYS", "").split(",")[0].split(":")[0]

    def call(self, method, path, data=None, ctype="application/json"):
        body = json.dumps(data).encode() if data is not None and not isinstance(data, bytes) else data
        req = urllib.request.Request(self.base + path, data=body, method=method,
                                     headers={"X-API-Key": self.key, "Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit(f"Backstage said {e.code}: {e.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"Can't reach Backstage at {self.base}: {e.reason}")

    def upload(self, path):
        b = uuid.uuid4().hex
        with open(path, "rb") as f:
            data = f.read()
        body = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{os.path.basename(path)}"\r\n'
                f"Content-Type: image/png\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
        return self.call("POST", "/api/upload", body, f"multipart/form-data; boundary={b}")["url"]


def _report(res):
    for k in ("errors", "warnings"):
        for line in res[k]:
            print(f"{k[:-1].upper()}: {line}")
    for t, ask in res["needs"]:
        print(f"NEED ({t}): {ask}")


def render_post(post_id, dry_run=False, force=False):
    api = Api()
    post = api.call("GET", f"/api/records/posts/{post_id}")
    if post.get("status") in ("Approved", "Posted") and not (force or dry_run):
        sys.exit(f"That post is {post['status']}. Use --force to replace its slides.")
    slides = post.get("slides") or []
    if not slides:
        sys.exit("That post has no slides.")
    tables = {t: {r["_id"]: r for r in api.call("GET", f"/api/records/{t}")} for t in LIB_TABLES}
    needs = [n for n in api.call("GET", "/api/records/needs") if n.get("post_id") == post_id]
    res = render_slides(slides, Library(tables, needs), os.path.join(RENDERS, post_id))
    _report(res)
    if res["errors"]:
        sys.exit("Nothing uploaded. Fix the errors above and run it again.")
    if dry_run:
        print(f"Wrote {len(slides)} slides to renders/{post_id}/")
        return res
    publish(api, post_id, slides, res["files"], res["needs"], needs, post.get("post_date"),
            res["slide_of"])
    print(f"Rendered and saved {len(slides)} slides.")
    return res


def due_for(post_date):
    """Needs are due two days before the post goes out (never in the past)."""
    if not post_date:
        return None
    from datetime import date, timedelta
    d = date.fromisoformat(post_date) - timedelta(days=2)
    return max(d, date.today()).isoformat()


def publish(api, post_id, slides, files, new_needs, existing_needs, post_date, slide_of=None):
    """Upload rendered PNGs, save their URLs on the post, open Needs not already open."""
    out = [dict(s, image_url=api.upload(f)) for s, f in zip(slides, files)]
    api.call("PATCH", f"/api/update/posts/{post_id}", {"fields": {"slides": out}})
    # A Done Need without an upload didn't supply anything, so only Open ones count as asked.
    asked = {n.get("ask") for n in existing_needs if n.get("status") == "Open"}
    opened = []
    for ntype, ask in new_needs:
        if ask not in asked:
            fields = {"type": ntype, "ask": ask, "post_id": post_id}
            if (slide_of or {}).get(ask):
                fields["slide"] = slide_of[ask]
            if due_for(post_date):
                fields["due_date"] = due_for(post_date)
            api.call("POST", "/api/records/needs", fields)
            asked.add(ask)
            opened.append((ntype, ask))
    return opened


def render_samples():
    sys.path.insert(0, ROOT)
    import app
    lookup = app.make_lookup()
    with open(os.path.join(HERE, "samples.json")) as f:
        slides = json.load(f)
    res = render_slides(slides, Library({t: lookup(t) for t in LIB_TABLES}), os.path.join(RENDERS, "samples"))
    _report(res)
    print(f"Wrote {sum(1 for f in res['files'] if f)} slides to renders/samples/")
    return res


def main():
    ap = argparse.ArgumentParser(description="Render Backstage slides")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("samples")
    p = sub.add_parser("post")
    p.add_argument("post_id")
    p.add_argument("--dry-run", action="store_true", help="render locally, change nothing")
    p.add_argument("--force", action="store_true", help="re-render an Approved or Posted post")
    a = ap.parse_args()
    if a.cmd == "samples":
        sys.exit(1 if render_samples()["errors"] else 0)
    render_post(a.post_id, a.dry_run, a.force)


if __name__ == "__main__":
    main()
