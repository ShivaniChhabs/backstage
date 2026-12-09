import unittest

import copy_to_cloud as c


class RewriteTest(unittest.TestCase):
    def test_rewrites_nested_local_urls_once(self):
        calls = []
        def up(name):
            calls.append(name)
            return f"https://res.cloudinary.com/x/{name}"
        cache = {}
        data = {"slides": [{"url": "http://127.0.0.1:5050/uploads/a.png"},
                           {"url": "http://localhost:5000/uploads/a.png"}],
                "upload": "http://127.0.0.1:5050/uploads/b-1.jpg",
                "other": "https://example.com/uploads/c.png", "n": 3}
        out = c.rewrite(data, up, cache)
        self.assertEqual(out["slides"][0]["url"], "https://res.cloudinary.com/x/a.png")
        self.assertEqual(out["slides"][1]["url"], "https://res.cloudinary.com/x/a.png")
        self.assertEqual(out["upload"], "https://res.cloudinary.com/x/b-1.jpg")
        self.assertEqual(out["other"], "https://example.com/uploads/c.png")
        self.assertEqual(out["n"], 3)
        self.assertEqual(calls, ["a.png", "b-1.jpg"])

    def test_local_rows_reads_real_db_shape(self):
        import os
        if not os.path.exists(c.LOCAL_DB):
            self.skipTest("no local db")
        rows = c.local_rows()
        self.assertTrue(all(isinstance(f, dict) for _, _, f in rows))


if __name__ == "__main__":
    unittest.main()
