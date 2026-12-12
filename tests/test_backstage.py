"""
Backstage API and rule tests. Runs against a throwaway SQLite file.

    python3 -m unittest discover tests
"""

import os
import sys
import tempfile
import unittest

_TMP = tempfile.mkdtemp()
os.environ["BACKSTAGE_DB_PATH"] = os.path.join(_TMP, "test.db")
os.environ["DATABASE_URL"] = ""   # never touch Neon from tests, even if .env sets it
os.environ["CLOUDINARY_URL"] = ""  # nor Cloudinary: uploads go to a temp folder
os.environ["API_KEYS"] = "k-shivani:shivani,k-co:cofounder"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A      # noqa: E402
import seed          # noqa: E402

S = {"X-API-Key": "k-shivani"}
C = {"X-API-Key": "k-co"}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = A.app.test_client()

    def get(self, path, h=S):
        r = self.c.get(path, headers=h)
        return r.status_code, r.get_json()

    def post(self, table, fields, h=S):
        r = self.c.post(f"/api/records/{table}", headers=h, json=fields)
        return r.status_code, r.get_json()

    def patch(self, table, rid, fields, h=S):
        r = self.c.patch(f"/api/update/{table}/{rid}", headers=h, json={"fields": fields})
        return r.status_code, r.get_json()

    def ok_post(self, table, fields, h=S):
        code, body = self.post(table, fields, h)
        self.assertEqual(code, 201, body)
        return body["id"]

    def by(self, table, key, value):
        return next(r for r in self.get(f"/api/records/{table}")[1] if r.get(key) == value)


class TestAuth(Base):
    def test_keys(self):
        self.assertEqual(self.c.get("/api/me").status_code, 401)
        self.assertEqual(self.c.get("/api/me", headers={"X-API-Key": "nope"}).status_code, 401)
        self.assertEqual(self.get("/api/me")[1], {"user": "shivani"})
        self.assertEqual(self.get("/api/me", C)[1], {"user": "cofounder"})
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(self.c.get("/docs").status_code, 200)

    def test_updated_by(self):
        rid = self.ok_post("tips", {"text": "t", "type": "Color principle"})
        rec = self.get(f"/api/records/tips/{rid}")[1]
        self.assertEqual((rec["created_by"], rec["updated_by"]), ("shivani", "shivani"))
        code, body = self.patch("tips", rid, {"reason": "r"}, C)
        self.assertEqual(code, 200)
        self.assertEqual(body["record"]["updated_by"], "cofounder")
        self.assertEqual(body["record"]["created_by"], "shivani")
        self.assertEqual(self.patch("tips", rid, {"updated_by": "x"})[0], 400)


class TestTables(Base):
    def test_core_tables(self):
        ids = [t["id"] for t in self.get("/api/tables")[1]]
        self.assertEqual(ids[:9], ["posts", "needs", "colors", "formulas", "facts", "tips",
                                   "assets", "series", "tweets"])
        sch = self.get("/api/schema/posts")[1]
        self.assertEqual(sch["fact_ids"], {"type": "link", "to": "facts", "multiple": True})
        self.assertEqual(sch["status"]["choices"],
                         ["Draft", "Needs you", "Approved", "Posted", "Unused"])
        r = self.c.patch("/api/tables/posts", headers=S, json={"name": "X"})
        self.assertEqual(r.status_code, 400)

    def test_field_types(self):
        self.assertEqual(self.post("posts", {"post_date": "2026-13-01"})[0], 400)
        self.assertEqual(self.post("posts", {"status": "Scheduled"})[0], 400)
        self.assertEqual(self.post("posts", {"nope": "x"})[0], 400)
        self.assertEqual(self.post("posts", {"fact_ids": ["recMissing"]})[0], 400)
        self.assertEqual(self.post("assets", {"url": "not a link"})[0], 400)
        rid = self.ok_post("posts", {"title": "Defaults"})
        self.assertEqual(self.get(f"/api/records/posts/{rid}")[1]["status"], "Draft")


class TestRules(Base):
    def test_color_hex_and_rgb(self):
        code, body = self.post("colors", {"name": "Test teal", "hex": "5fc3bf"})
        self.assertEqual(code, 201, body)
        self.assertEqual(body["record"]["hex"], "#5FC3BF")
        self.assertEqual(body["record"]["rgb"], "95, 195, 191")
        self.assertEqual(self.post("colors", {"name": "x", "hex": "#12"})[0], 400)
        self.assertEqual(self.post("colors", {"name": "x", "verified": True})[0], 400)
        self.assertEqual(self.patch("colors", body["id"], {"rgb": "1, 2, 3"})[0], 400)

    def test_formula_ratios(self):
        a = self.ok_post("colors", {"name": "A", "hex": "#111111"})
        b = self.ok_post("colors", {"name": "B", "hex": "#EEEEEE"})
        code, body = self.post("formulas", {"name": "Bad", "colors": [
            {"color_id": a, "ratio": 60}, {"color_id": b, "ratio": 30}]})
        self.assertEqual(code, 400)
        self.assertIn("90", body["error"])
        self.ok_post("formulas", {"name": "Good", "colors": [
            {"color_id": a, "ratio": 70, "role": "base"}, {"color_id": b, "ratio": 30}]})
        self.assertEqual(self.post("formulas", {"name": "Dup", "colors": [
            {"color_id": a, "ratio": 50}, {"color_id": a, "ratio": 50}]})[0], 400)

    def test_stylist_convention_needs_source(self):
        self.assertEqual(self.post("tips", {"text": "x", "type": "Stylist convention"})[0], 400)
        self.ok_post("tips", {"text": "x", "type": "Stylist convention", "source": "A stylist"})

    def test_fact_shapes(self):
        self.assertEqual(self.post("facts", {"text": "x", "sources": [{}]})[0], 400)
        self.assertEqual(self.post("facts", {"text": "x", "rule_check": {"vibes": True}})[0], 400)
        self.ok_post("facts", {"text": "x", "sources": [{"label": "L", "url": "https://e.com"}],
                               "rule_check": {"checkable": True, "one_sentence": True}})

    def test_posts_only_use_verified(self):
        unverified_fact = self.ok_post("facts", {"text": "Unverified fact"})
        verified_fact = self.ok_post("facts", {"text": "Verified fact", "verified": True})
        code, body = self.post("posts", {"title": "P", "fact_ids": [unverified_fact]})
        self.assertEqual(code, 400)
        self.assertIn("verified", body["error"])
        self.ok_post("posts", {"title": "P", "fact_ids": [verified_fact]})
        tip = self.ok_post("tips", {"text": "Unverified tip"})
        self.assertEqual(self.post("posts", {"tip_ids": [tip]})[0], 400)

        v = self.ok_post("colors", {"name": "V", "hex": "#222222", "verified": True})
        u = self.ok_post("colors", {"name": "U"})
        f = self.ok_post("formulas", {"name": "Half", "colors": [
            {"color_id": v, "ratio": 50}, {"color_id": u, "ratio": 50}]})
        code, body = self.post("posts", {"formula_id": f})
        self.assertEqual(code, 400)
        self.assertIn("U", body["error"])

    def test_slides_shape(self):
        self.assertEqual(self.post("posts", {"slides": [{"content": {}}]})[0], 400)
        self.ok_post("posts", {"slides": [{"template": "formula-cover", "content": {},
                                           "image_url": "https://e.com/1.png"}]})


class TestNeedsFlow(Base):
    def test_needs_move_post_status(self):
        pid = self.ok_post("posts", {"title": "Olive"})
        n1 = self.ok_post("needs", {"type": "Handwriting", "ask": "Write: trust the suede",
                                    "post_id": pid})
        n2 = self.ok_post("needs", {"type": "Joke approval", "ask": "OK the joke?",
                                    "post_id": pid})
        post = lambda: self.get(f"/api/records/posts/{pid}")[1]
        self.assertEqual(post()["status"], "Needs you")
        code, body = self.patch("posts", pid, {"status": "Approved"})
        self.assertEqual(code, 400)
        self.assertIn("2 open Needs", body["error"])

        self.patch("needs", n1, {"status": "Done", "upload": "https://e.com/h.jpg"}, C)
        self.assertEqual(post()["status"], "Needs you")
        self.patch("needs", n2, {"status": "Done"})
        self.assertEqual(post()["status"], "Draft")
        self.assertEqual(self.patch("posts", pid, {"status": "Approved"})[0], 200)

        # A new open need pulls an approved post back
        n3 = self.ok_post("needs", {"type": "Other", "ask": "One more thing", "post_id": pid})
        self.assertEqual(post()["status"], "Needs you")
        # Deleting the last open need releases it
        self.assertEqual(self.c.delete(f"/api/records/needs/{n3}", headers=S).status_code, 200)
        self.assertEqual(post()["status"], "Draft")

    def test_need_requires_ask(self):
        self.assertEqual(self.post("needs", {"type": "Other"})[0], 400)


class TestDeletes(Base):
    def test_linked_records_block_delete(self):
        c = self.ok_post("colors", {"name": "Linked", "hex": "#333333"})
        d = self.ok_post("colors", {"name": "Partner", "hex": "#CCCCCC"})
        f = self.ok_post("formulas", {"name": "Uses linked", "colors": [
            {"color_id": c, "ratio": 50}, {"color_id": d, "ratio": 50}]})
        r = self.c.delete(f"/api/records/colors/{c}", headers=S)
        self.assertEqual(r.status_code, 409)
        self.assertIn("Uses linked", r.get_json()["error"])
        self.assertEqual(self.c.delete(f"/api/records/formulas/{f}", headers=S).status_code, 200)
        self.assertEqual(self.c.delete(f"/api/records/colors/{c}", headers=S).status_code, 200)


class TestSeed(Base):
    def test_seed_is_complete_and_idempotent(self):
        seed.main()
        seed.main()   # second run adds nothing
        colors = self.get("/api/records/colors?verified=true")[1]
        seeded_names = {c["name"] for c in colors if c.get("created_by") == "seed"}
        self.assertEqual(len(seeded_names), 15)
        choc = self.by("colors", "name", "Chocolate")
        self.assertFalse(choc.get("verified"))
        self.assertNotIn("hex", choc)
        formulas = [f for f in self.get("/api/records/formulas")[1] if f["created_by"] == "seed"]
        self.assertEqual(len(formulas), 5)
        facts = [f for f in self.get("/api/records/facts")[1] if f["created_by"] == "seed"]
        self.assertEqual(len(facts), 6)
        self.assertEqual(sum(1 for f in facts if f.get("legend")), 1)
        A.database.save_table_config("series", {**A.CONFIGS["series"], "fields": A.CONFIGS["series"]["fields"]
                                                + [{"name": "weekday", "type": "text"}, {"name": "mine", "type": "text"}]})
        A._load_all_tables()
        names = [f["name"] for f in A.CONFIGS["series"]["fields"]]
        self.assertNotIn("weekday", names)      # retired core field stays gone
        self.assertIn("mine", names)            # user-added field is kept
        series = self.get("/api/records/series")[1]
        self.assertEqual([s["rotation"] for s in series], ["1", "2", "3", "4", "5", "5", "Annual"])
        needs = [n for n in self.get("/api/records/needs?status=Open")[1]
                 if n["created_by"] == "seed"]
        self.assertEqual(len(needs), 7)
        # Aqua Splash formula can't go on a post until chocolate is verified
        aqua = self.by("formulas", "name", "Aqua Splash")
        self.assertEqual(self.post("posts", {"formula_id": aqua["_id"]})[0], 400)
        olive = self.by("formulas", "name", "Olive")
        self.assertEqual(self.post("posts", {"formula_id": olive["_id"]})[0], 201)


class TestPostedAndUpload(Base):
    def test_cover_type(self):
        self.assertEqual(self.post("posts", {"title": "c", "cover_type": "collage"})[0], 201)
        self.assertEqual(self.post("posts", {"title": "c", "cover_type": "poster"})[0], 400)

    def test_tweets(self):
        code, body = self.post("tweets", {"text": "Navy, chocolate, burgundy.", "slot": "Morning"})
        self.assertEqual(code, 201)
        self.assertEqual(body["record"]["chars"], 26)
        self.assertEqual(body["record"]["status"], "Draft")
        self.assertEqual(self.post("tweets", {"text": "x" * 281})[0], 400)
        self.assertEqual(self.post("tweets", {"slot": "Evening"})[0], 400)
        self.assertEqual(self.post("tweets", {"text": "hi", "chars": 5})[0], 400)

    def test_pins(self):
        ok = [{"title": "Plaid vs tartan", "image_url": "https://x.test/p.png", "artboard": "Pin-a"}]
        self.assertEqual(self.post("posts", {"title": "p", "pins": ok})[0], 201)
        self.assertEqual(self.post("posts", {"title": "p", "pins": [{"title": "t", "image_url": "ftp://x"}]})[0], 400)
        self.assertEqual(self.post("posts", {"title": "p", "pins": [{"title": "x" * 101, "image_url": "https://x.test/p.png"}]})[0], 400)
        self.assertEqual(self.post("posts", {"title": "p", "pins": [{"image_url": "https://x.test/p.png", "board": "b"}]})[0], 400)

    def test_posted_requires_approved(self):
        pid = self.ok_post("posts", {"title": "Ship it"})
        code, body = self.patch("posts", pid, {"status": "Posted"})
        self.assertEqual(code, 400)
        self.assertIn("Approve", body["error"])
        self.assertEqual(self.patch("posts", pid, {"status": "Approved"})[0], 200)
        self.assertEqual(self.patch("posts", pid, {"status": "Posted"})[0], 200)
        n = self.ok_post("needs", {"type": "Other", "ask": "One open thing", "post_id": pid})
        self.assertEqual(self.patch("posts", pid, {"status": "Posted"})[0], 200)  # unchanged status is fine
        self.c.delete(f"/api/records/needs/{n}", headers=S)

    def test_upload_local(self):
        import io
        A.UPLOAD_DIR = os.path.join(_TMP, "uploads")
        self.assertEqual(self.c.post("/api/upload", headers=S).status_code, 400)
        r = self.c.post("/api/upload", headers=S, content_type="multipart/form-data",
                        data={"file": (io.BytesIO(b"hello"), "a.txt", "text/plain")})
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/api/upload", content_type="multipart/form-data",
                        data={"file": (io.BytesIO(b"\xff\xd8x"), "a.jpg", "image/jpeg")})
        self.assertEqual(r.status_code, 401)
        r = self.c.post("/api/upload", headers=S, content_type="multipart/form-data",
                        data={"file": (io.BytesIO(b"\xff\xd8x"), "a.jpg", "image/jpeg")})
        self.assertEqual(r.status_code, 200, r.get_json())
        url = r.get_json()["url"]
        self.assertTrue(url.endswith(".jpg"))
        path = "/" + url.split("/", 3)[3]
        self.assertEqual(self.c.get(path).data, b"\xff\xd8x")   # served without a key


if __name__ == "__main__":
    unittest.main()
