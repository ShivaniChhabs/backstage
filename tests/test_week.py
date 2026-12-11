"""/draft-week tools: planning, copy checks, links. Uses the Flask test client as the API.

Needs the render venv:  .venv/bin/python -m unittest discover tests
"""

import os
import sys
import tempfile
import unittest
from datetime import date, timedelta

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

    def test_every_other_day_rotation_with_weekends(self):
        p = week.plan("2027-03-06", self.api, days=10)   # a Saturday
        dates = [s["date"] for s in p["slots"]]
        self.assertEqual(len(dates), 5)
        gaps = {(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in zip(dates, dates[1:])}
        self.assertEqual(gaps, {2})
        self.assertTrue(any(date.fromisoformat(d).weekday() >= 5 for d in dates))   # weekends included
        # five turns in rotation order, starting wherever the window falls
        order = ["Color Formula", "Style or Color History", "Runway Reference",
                 "Style Influence Code", "Weekly Challenge", "Outfit Repeater"]
        names = [s["series"] for s in p["slots"]]
        self.assertEqual(len(set(names)), 5)
        self.assertEqual([s["app_slide"] for s in p["slots"]], [True, False, True, False, True])
        self.assertEqual(p["slots"][0]["templates"][-1], "app-tag")
        self.assertNotIn("app-tag", p["slots"][1]["templates"])
        for s in p["slots"]:
            self.assertEqual(s["templates"][0], week.SERIES_TEMPLATES[s["series"]][0])
        self.assertTrue(all(n in order for n in names))

    def test_rotation_order_and_shared_turn_alternates(self):
        cad = week.cadence(self.api)
        start = cad.start
        self.assertEqual([cad.series_for(start + timedelta(days=2 * k)) for k in range(5)],
                         ["Color Formula", "Style or Color History", "Runway Reference",
                          "Style Influence Code", "Weekly Challenge"])
        self.assertEqual(cad.series_for(start + timedelta(days=2 * 9)), "Outfit Repeater")
        self.assertEqual(cad.series_for(start + timedelta(days=2 * 14)), "Weekly Challenge")
        self.assertIsNone(cad.series_for(start + timedelta(days=1)))          # not a post day
        self.assertEqual(cad.series_for(start - timedelta(days=2)), "Outfit Repeater")  # before the start too

    def test_existing_posts_skip_and_carry_the_app_slide(self):
        cad = week.cadence(self.api)
        day = cad.start + timedelta(days=200)
        self.post(title="Here", series="Runway Reference", post_date=day.isoformat(), app_slide=True)
        self.post(title="Off", series="Runway Reference", post_date=(day + timedelta(days=1)).isoformat())
        p = week.plan(day.isoformat(), self.api, days=4)
        self.assertIn("skip", p["slots"][0])
        self.assertFalse(p["slots"][1]["app_slide"])
        self.assertEqual(len(p["posts_off_cadence"]), 1)

    def test_color_of_the_year_in_early_december(self):
        p = week.plan("2027-12-01", self.api, days=14)
        self.assertEqual(p["slots"][0]["series"], "Color of the Year")
        self.assertEqual(sum(s["series"] == "Color of the Year" for s in p["slots"]), 1)
        self.assertNotIn("Color of the Year", [s["series"] for s in week.plan("2027-12-15", self.api)["slots"]])

    def test_publish_records_the_slide_a_need_is_about(self):
        from slides.render import publish

        class Up(FakeApi):
            def upload(self, path):
                return "https://res.cloudinary.com/x/" + os.path.basename(path)
        api = Up()
        pid = self.post(title="P", post_date="2031-01-01")
        slides = [{"template": "a", "content": {}}, {"template": "b", "content": {}}]
        publish(api, pid, slides, ["/t/1.png", "/t/2.png"],
                [("Handwriting", "Write: hi"), ("Other", "general")], [], "2031-01-01",
                {"Write: hi": 2})
        needs = {n["ask"]: n for n in api.call("GET", "/api/records/needs") if n.get("post_id") == pid}
        self.assertEqual(needs["Write: hi"]["slide"], 2)
        self.assertNotIn("slide", needs["general"])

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
