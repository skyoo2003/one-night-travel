"""Checks the published data against the agreed rules. Run: python3 scripts/test_plans.py"""
import json, math, pathlib, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data/plans.json").read_text(encoding="utf-8"))
SATURDAY, SUNDAY = 6, 0


class PlansTest(unittest.TestCase):
    def test_enough_distinct_plans(self):
        self.assertGreaterEqual(len({p["main"]["name"] for p in DATA["plans"]}), 12)

    def test_every_plan_follows_the_rules(self):
        for p in DATA["plans"]:
            with self.subTest(p["id"]):
                for spot in (p["main"], p["day2"]):
                    self.assertIn(spot["weeksSeen"], (0, 1, 2))
                self.assertGreaterEqual(p["main"]["weeksSeen"], 1)
                self.assertNotEqual(p["main"]["name"], p["day2"]["name"])
                self.assertNotIn(SATURDAY, p["main"]["closedWeekdays"])
                self.assertNotIn(SUNDAY, p["day2"]["closedWeekdays"])
                self.assertEqual(len({s["name"] for s in p["stays"]}), 2)
                for s in p["stays"]:
                    self.assertGreaterEqual(s["max"], 4)
                    self.assertIs(s["dayUseOffered"], False)
                    self.assertLessEqual(s["minutesFromMain"], 30)
                    self.assertLessEqual(s["minutesToDay2"], 35)
                if "개월부터" in p["main"]["tip"]:
                    self.assertGreater(p["main"]["minMonths"], 0)
                for spot in (p["main"], p["day2"], *p["stays"]):
                    self.assertTrue(spot["sources"] and spot["checkedAt"])

    def test_crossed_out_places_were_repeated_every_week_and_never_suggested(self):
        self.assertGreaterEqual(len(DATA["repeated"]), 10)
        self.assertEqual({r["weeksSeen"] for r in DATA["repeated"]}, {len(DATA["weeks"])})
        suggested = {s["name"] for p in DATA["plans"] for s in (p["main"], p["day2"])}
        self.assertFalse(suggested & {r["name"] for r in DATA["repeated"]})

    def test_every_route_passes_its_three_stops(self):
        for p in DATA["plans"]:
            for s in p["stays"]:
                with self.subTest(p["id"], stay=s["id"]):
                    road = [tuple(map(float, pair.split(","))) for pair in s["route"].split(" ")]
                    for spot, points in ((p["main"], road[:1]), (s, road), (p["day2"], road[-1:])):
                        nearest = min(math.hypot((x - spot["lng"]) * 88.3, (y - spot["lat"]) * 111) for x, y in points)
                        self.assertLess(nearest, 1, f"{spot['name']} is {nearest:.1f}km off the road")

    def test_photos_exist_with_a_licence_we_may_publish(self):
        photos = [spot["photo"] for p in DATA["plans"] for spot in (p["main"], p["day2"], *p["stays"]) if "photo" in spot]
        self.assertEqual(len({photo["src"] for photo in photos}), 36)
        for stay in (s for p in DATA["plans"] for s in p["stays"]):
            self.assertTrue("photo" in stay or stay["photoPage"].startswith("http"), stay["name"])
        for photo in photos:
            with self.subTest(photo["src"]):
                self.assertIn(photo["kogl"], (1, 3))
                self.assertTrue(photo["alt"])
                self.assertTrue((ROOT / photo["src"]).is_file())

    def test_no_raw_answers_and_genrank_is_credited(self):
        raw = json.dumps(DATA)
        for field in ("response_text", "responses", "entities", "citations", "cells_4w", "mean_rank"):
            self.assertNotIn(f'"{field}"', raw)
        self.assertIn("출처: GenRank.com", DATA["credits"])


if __name__ == "__main__":
    unittest.main()
