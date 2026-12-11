"""/draft-week tools: planning, copy checks, links. Uses the Flask test client as the API.

Needs the render venv:  .venv/bin/python -m unittest discover tests
"""

import os
import sys
import tempfile
import unittest
from datetime import date

_TMP = tempfile.mkdtemp()
# setdefault: when every suite runs in one process the app is already set up by the first
os.environ.setdefault("BACKSTAGE_DB_PATH", os.path.join(_TMP, "week.db"))
os.environ["DATABASE_URL"] = ""
os.environ["CLOUDINARY_URL"] = ""
os.environ.setdefault("API_KEYS", "k-shivani:shivani")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A      # noqa: E402
import seed          # noqa: E402
from slides import week   # noqa: E402
from slides.build import Library, SlideError   # noqa: E402


class FakeApi:
    def __init__(self):
        self.c = A.app.test_client()

    def call(self, method, path, data=None, ctype=None):
        r = self.c.open(path, method=method, json=data, headers={"X-API-Key": "k-shivani"})
        assert r.status_code < 300, (path, r.get_json())
        return r.get_json()


GOOD = {"title": "T", "series": "Color Formula", "post_date": "2027-01-04",
        "caption": "Olive, cream and cognac.\n\nI built What Should I Wear for this.\n\n#olive",
        "pinterest_title": "Olive outfit formula", "x_text": "60 olive, 30 cream, 10 cognac."}


class TestWeek(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed.main()
        cls.api = FakeApi()

    def post(self, **f):
        return self.api.call("POST", "/api/records/posts", f)["id"]

    def test_plan_series_and_app_slide(self):
        p = week.plan("2027-03-03", self.api)       # a Wednesday: plans its Mon–Fri
        self.assertEqual(p["week_of"], "2027-03-01")
        self.assertEqual([d["series"] for d in p["days"]],
                         ["Color Formula", "Style or Color History", "Runway Reference",
                          "Style Influence Code", "Weekly Challenge"])
        self.assertEqual([d["app_slide"] for d in p["days"]], [True, False, True, False, True])
        self.assertEqual(p["days"][0]["templates"][-1], "app-tag")
        self.assertNotIn("app-tag", p["days"][1]["templates"])

    def test_friday_alternates_and_existing_posts_skip(self):
        self.post(title="Repeat", series="Outfit Repeater", post_date="2027-04-09", app_slide=True)
        p = week.plan("2027-04-12", self.api)
        self.assertEqual(p["days"][4]["series"], "Weekly Challenge")
        self.assertFalse(p["days"][0]["app_slide"])     # carries on from the last post
        self.assertEqual(week.plan("2027-04-19", self.api)["days"][4]["series"], "Outfit Repeater")
        self.assertIn("skip", week.plan("2027-04-09", self.api)["days"][4])

    def test_color_of_the_year_in_early_december(self):
        self.assertEqual(week.plan("2027-12-06", self.api)["days"][0]["series"], "Color of the Year")
        self.assertEqual(week.plan("2027-12-20", self.api)["days"][0]["series"], "Color Formula")

    def test_copy_rules(self):
        self.assertEqual(week.check_copy(GOOD, []), [])
        bad = lambda **k: week.check_copy(dict(GOOD, **k), [])
        self.assertTrue(bad(caption=GOOD["caption"] + " #a #b #c #d #e"))
        self.assertTrue(bad(caption="Olive. #olive"))                          # no app line
        self.assertTrue(bad(caption=GOOD["caption"] + " An effortless look."))  # banlist
        self.assertTrue(bad(caption=GOOD["caption"] + " Wear it — now."))
        self.assertTrue(bad(x_text="x" * 281))
        self.assertTrue(bad(pinterest_title="p" * 101))
        self.assertTrue(week.check_copy(GOOD, [{"template": "x", "content": {"title": "Wow!"}}]))
        # Banned words match whole words only
        self.assertEqual(week.check_copy(dict(GOOD, caption=GOOD["caption"] + " Seamstress."), []), [])

    def test_post_shape(self):
        d = {"post": dict(GOOD), "slides": [{"template": "history-cover", "content": {}}], "needs": []}
        errs = week._check_post(d, self.api)
        self.assertTrue(any("starts with formula-cover" in e for e in errs))
        d["slides"] = [{"template": "formula-cover", "content": {}}, {"template": "app-tag", "content": {}}]
        self.assertTrue(any("app_slide" in e for e in week._check_post(d, self.api)))
        d["post"]["app_slide"] = True
        self.assertEqual(week._check_post(d, self.api), [])
        d["needs"] = [{"type": "Vibes", "ask": "x"}]
        self.assertTrue(week._check_post(d, self.api))

    def test_links_come_from_slides(self):
        tables = {t: {r["_id"]: r for r in self.api.call("GET", f"/api/records/{t}")}
                  for t in ("colors", "formulas", "facts", "tips", "assets")}
        lib = Library(tables)
        fact = next(i for i, f in tables["facts"].items() if f["text"].startswith("A March 1858"))
        got = week.links([{"template": "formula-cover", "content": {"formula": "Olive"}},
                          {"template": "history-facts", "content": {"fun_fact": {"fact": "A March 1858"}}}], lib)
        self.assertEqual(got["fact_ids"], [fact])
        self.assertEqual(tables["formulas"][got["formula_id"]]["name"], "Olive")
        with self.assertRaises(SlideError):
            week.links([{"template": "a", "content": {"formula": "Olive"}},
                        {"template": "b", "content": {"formula": "Brunch"}}], lib)


if __name__ == "__main__":
    unittest.main()
