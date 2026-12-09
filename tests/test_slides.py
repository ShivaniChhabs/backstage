"""Slide content rules (no browser needed). Layout rules run in slides/render.py."""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from slides.build import Library, SlideError, build, lightness, weak_pairs   # noqa: E402

TABLES = {
    "colors": {"c1": {"name": "Olive", "hex": "#6B6B3A", "verified": True},
               "c2": {"name": "Cream", "hex": "#EFE6D2", "verified": True},
               "c3": {"name": "Chocolate"},
               "c4": {"name": "Aqua", "hex": "#5FC3BF", "verified": True, "source": "Pantone close match"}},
    "formulas": {"f1": {"name": "Good", "colors": [{"color_id": "c1", "ratio": 70, "fabric": "Suede"},
                                                   {"color_id": "c2", "ratio": 30}]},
                 "f2": {"name": "Bad", "colors": [{"color_id": "c1", "ratio": 70}, {"color_id": "c3", "ratio": 30}]}},
    "facts": {"a": {"text": "Stripes were navy issue.", "verified": True,
                    "sources": [{"label": "One"}, {"label": "Two"}]},
              "b": {"text": "Napoleon story.", "verified": True, "legend": True},
              "u": {"text": "Unchecked.", "verified": False}},
    "tips": {"t": {"text": "Unverified tip"}},
    "assets": {"ok": {"url": "https://e.com/a.jpg", "approved": True}, "no": {"url": "https://e.com/b.jpg"}},
}
COVER = {"title": "T", "intro": "I", "formula": "Good", "photo": {"label": "moss"}}


class TestBuild(unittest.TestCase):
    def setUp(self):
        self.lib = Library(TABLES)

    def bad(self, template, content, word):
        with self.assertRaises(SlideError) as e:
            build(template, content, self.lib)
        self.assertIn(word, str(e.exception))

    def test_colors_come_from_the_table(self):
        html, _ = build("formula-cover", COVER, self.lib)
        self.assertIn("#6B6B3A", html)
        self.bad("formula-cover", dict(COVER, formula="Bad"), "not verified")
        self.bad("coty-cover", {"title": "T", "intro": "I", "photo": {"label": "x"}, "colors": ["#123456"]}, "No match")
        html, _ = build("coty-cover", {"title": "T", "intro": "I", "photo": {"label": "x"}, "colors": ["Aqua"]}, self.lib)
        self.assertIn("close match", html)

    def test_facts_and_tips_verified(self):
        ok = {"title": "T", "paragraphs": [{"fact": "b", "text": "A legend, sadly."}], "fun_fact": {"fact": "a"}}
        self.assertIn("2 sources", build("history-facts", ok, self.lib)[0])
        self.bad("history-facts", dict(ok, fun_fact={"fact": "u"}), "not verified")
        self.bad("history-facts", dict(ok, fun_fact={"text": "Made up"}), "must name a fact")
        self.bad("history-facts", dict(ok, paragraphs=[{"fact": "b"}]), "legend")
        self.bad("play-levels", {"title": "T", "rows": [{"heading": "a", "text": "b"}] * 2, "tip": "t"}, "not verified")

    def test_missing_fabric(self):
        self.bad("formula-fabrics", {"title": "T", "formula": "Good"}, "no fabric for Cream")

    def test_photos_become_needs(self):
        _, needs = build("formula-cover", COVER, self.lib)
        self.assertEqual(needs, [("Photo approval", "Photo: moss")])
        _, needs = build("formula-cover", dict(COVER, photo={"label": "moss", "asset": "no"}), self.lib)
        self.assertEqual(len(needs), 1)
        html, needs = build("formula-cover", dict(COVER, photo={"label": "moss", "asset": "ok"}), self.lib)
        self.assertEqual(needs, [])
        self.assertIn("https://e.com/a.jpg", html)

    def test_finished_needs_are_used(self):
        lib = Library(TABLES, [{"ask": "Photo: moss", "status": "Done", "upload": "https://e.com/m.jpg"},
                               {"ask": "Write: hi there", "status": "Done", "upload": "https://e.com/h.jpg"}])
        html, needs = build("formula-cover", dict(COVER, note={"text": "hi there"}), lib)
        self.assertEqual(needs, [])
        self.assertIn("m.jpg", html)
        self.assertIn("h.jpg", html)

    def test_banned_copy(self):
        for text in ("Save this", "a — b", "@[YOUR HANDLE]", "Admit one", "rehearsing"):
            with self.subTest(text):
                with self.assertRaises(SlideError):
                    build("formula-cover", dict(COVER, intro=text), self.lib)
        build("formula-cover", dict(COVER, intro="What Should I Wear finds it"), self.lib)

    def test_shape_and_escaping(self):
        self.bad("nope", {}, "Unknown template")
        self.bad("formula-cover", {"title": "T"}, "missing")
        self.bad("formula-cover", dict(COVER, hex="#fff"), "doesn't use")
        self.assertIn("&lt;b&gt;", build("formula-cover", dict(COVER, title="<b>"), self.lib)[0])

    def test_lightness(self):
        self.assertAlmostEqual(lightness("#FFFFFF"), 100, places=3)
        self.assertAlmostEqual(lightness("#000000"), 0)
        pair = [{"name": "Olive", "hex": "#6B6B3A"}, {"name": "Cognac", "hex": "#8A4B2A"}]
        self.assertEqual(len(weak_pairs(pair)), 1)
        pair[1] = {"name": "Cream", "hex": "#EFE6D2"}
        self.assertEqual(weak_pairs(pair), [])


if __name__ == "__main__":
    unittest.main()
