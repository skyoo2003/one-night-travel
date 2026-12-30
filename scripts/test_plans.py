"""Checks the published data and pages against the agreed rules. Needs Node for rules.js. Run: python3 scripts/test_plans.py"""
import datetime, html, json, math, os, pathlib, re, subprocess, unicodedata, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data/plans.json").read_text(encoding="utf-8"))
SATURDAY, SUNDAY = 6, 0


def spots(plan):
    return plan["main"], plan["day2"]


def usable_plans(age, home=""):
    """Ask the page's own rule, so the test cannot drift from what visitors see."""
    script = """import { choosePlans } from "./rules.js"; import fs from "node:fs";
const [age, home] = process.argv.slice(1);
console.log(JSON.stringify(choosePlans(JSON.parse(fs.readFileSync("data/plans.json")).plans, age, home).map((p) => p.id)));"""
    done = subprocess.run(["node", "--input-type=module", "-e", script, "--", str(age), home], cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def struck_in(text):
    """The places the page strikes in a pasted plan, as (words in the text, place) pairs, after checking that no text is lost."""
    script = """import { strike } from "./rules.js"; import fs from "node:fs";
console.log(JSON.stringify(strike(process.argv[1], JSON.parse(fs.readFileSync("data/plans.json")).repeated)));"""
    done = subprocess.run(["node", "--input-type=module", "-e", script, "--", text], cwd=ROOT, capture_output=True, text=True, check=True)
    parts = json.loads(done.stdout)
    assert "".join(part["text"] for part in parts) == unicodedata.normalize("NFC", text)
    return [(part["text"], part["place"]["name"]) for part in parts if "place" in part]


class PlansTest(unittest.TestCase):
    def test_a_pasted_plan_loses_the_repeated_places(self):
        self.assertEqual(struck_in("- 오전: **에버랜드**에서 판다\n- 오후: 캐리비안 베이"), [("에버랜드", "에버랜드"), ("캐리비안 베이", "캐리비안베이")])
        self.assertEqual(struck_in("롯데월드 아쿠아리움 갔다가 롯데월드"), [("롯데월드 아쿠아리움", "롯데월드 아쿠아리움"), ("롯데월드", "롯데월드 어드벤처")])
        self.assertEqual(struck_in(unicodedata.normalize("NFD", "서울숲 산책")), [("서울숲", "서울숲")])  # text copied from a Mac file name
        self.assertEqual(struck_in("양평양떼목장에서 놀기"), [])
        self.assertEqual(struck_in(""), [])

    def test_a_different_place_with_a_similar_name_stays(self):
        for text in ("부산 어린이대공원", "부산 초읍 어린이대공원", "대구 여행\n- 어린이대공원", "서울 1일차\n울산 2일차: 어린이대공원", "롯데월드 어드벤처 부산", "롯데월드타워 전망대", "국립민속박물관 파주"):
            self.assertEqual(struck_in(text), [], text)
        self.assertEqual(struck_in("서울 나들이\n- 어린이대공원"), [("어린이대공원", "서울어린이대공원")])

    def test_a_strike_never_joins_two_items(self):
        self.assertEqual(struck_in("서울대공원, 동물원"), [("서울대공원", "서울대공원")])
        self.assertEqual(struck_in("과천\n서울대공원"), [("서울대공원", "서울대공원")])

    def test_enough_distinct_plans(self):
        self.assertGreaterEqual(len({p["main"]["name"] for p in DATA["plans"]}), 10)
        self.assertNotIn("수미마을", json.dumps(DATA, ensure_ascii=False))

    def test_every_plan_follows_the_rules(self):
        for p in DATA["plans"]:
            with self.subTest(p["id"]):
                for spot in spots(p):
                    self.assertIn(spot["weeksSeen"], (0, 1, 2))
                    self.assertTrue(spot["do"] and spot["spend"] and spot["booking"])
                    self.assertIn("minMonths", spot)
                self.assertGreaterEqual(p["main"]["weeksSeen"], 1)
                self.assertNotEqual(p["main"]["name"], p["day2"]["name"])
                self.assertNotIn(SATURDAY, p["main"]["closedWeekdays"])
                self.assertNotIn(SUNDAY, p["day2"]["closedWeekdays"])
                self.assertEqual(len({s["name"] for s in p["stays"]}), 2)
                for s in p["stays"]:
                    self.assertGreaterEqual(s["max"], 4)
                    self.assertIs(s["dayUseOffered"], False)
                    self.assertLessEqual(s["fromMain"]["minutes"], 30)
                    self.assertLessEqual(s["toDay2"]["minutes"], 35)
                for spot in (p["main"], p["day2"], *p["stays"]):
                    self.assertTrue(spot["sources"] and spot["checkedAt"])

    def test_the_first_plan_suits_every_age(self):
        self.assertEqual([spot["minMonths"] for spot in spots(DATA["plans"][0])], [0, 0])

    def test_youngest_age_takes_plans_off(self):
        everything = {p["id"] for p in DATA["plans"]}
        self.assertEqual(set(usable_plans("")), everything)
        limits = {"jobworld": 48, "osanbird": 48}  # 잡월드 48개월부터, 안전체험관 2022년생까지라 1월 16일에 만 4세
        for age in range(7):
            usable = set(usable_plans(age))
            for plan, months in limits.items():
                self.assertEqual(plan in usable, age * 12 >= months, f"{plan} at {age}")
            unlimited = {p["id"] for p in DATA["plans"] if all(spot["minMonths"] in (None, 0) for spot in spots(p))}
            self.assertLessEqual(unlimited, usable)
        self.assertEqual(set(usable_plans(6)), everything)

    def test_a_home_sorts_plans_by_driving_time(self):
        for home in (o["id"] for o in DATA["origins"]):
            minutes = {p["id"]: p["fromHome"][home]["minutes"] for p in DATA["plans"]}
            order = [minutes[plan] for plan in usable_plans("", home)]
            self.assertEqual(order, sorted(minutes.values()))

    def test_the_youngest_can_enjoy_the_first_plan(self):
        self.assertEqual(usable_plans(2, "suwon")[0], "zoozoo")  # not the art museum 12 minutes away, where nothing may be touched
        self.assertEqual(usable_plans(4, "bundang")[0], "jobworld")
        self.assertEqual(usable_plans(4, "suwon")[0], "osanbird")
        self.assertEqual(usable_plans(3, "jamsil")[0], "baekje")  # one dull stop does not justify 40 more minutes of driving

    def test_a_room_and_its_price_agree(self):
        for p in DATA["plans"]:
            self.assertFalse(all(s["vacant"] is False for s in p["stays"]), f"{p['id']} has nowhere to sleep")
            for s in p["stays"]:
                with self.subTest(p["id"], stay=s["id"]):
                    self.assertEqual(s["vacant"] is True, bool(s["price"]))
                    if s["price"]:
                        self.assertIn(f"{s['price']:,}원", s["rate"])
                    if "wingsbooking.com" in s["link"] or "booking.com/hotel" in s["link"]:
                        self.assertIn(f"={DATA['rateNight']}", s["link"])  # otherwise it opens on today for one adult

    def test_spare_places_are_close_indoor_and_open(self):
        struck = {r["name"] for r in DATA["repeated"]}
        for p in DATA["plans"]:
            if spare := p.get("spare"):
                with self.subTest(p["id"], spare=spare["id"]):
                    self.assertTrue(spare["indoor"])
                    near, weekday = min((spare["fromMain"]["minutes"], SATURDAY), (spare["fromDay2"]["minutes"], SUNDAY))
                    self.assertLessEqual(near, 20)
                    self.assertNotIn(weekday, spare["closedWeekdays"])
                    self.assertLessEqual(spare["weeksSeen"], 2)
                    self.assertNotIn(spare["name"], struck | {s["name"] for s in spots(p)})

    def test_struck_places_were_named_more_often_than_any_kept_place(self):
        kept = [spot["answersSeen"] for p in DATA["plans"] for spot in spots(p)]
        self.assertGreater(min(r["answersSeen"] for r in DATA["repeated"]), max(kept))
        for p in DATA["plans"]:
            for spot in spots(p):
                self.assertEqual(bool(spot["answersSeen"]), 1 <= len(spot["seenIn"]) <= 3, spot["name"])

    def test_rate_night_is_a_saturday(self):
        self.assertEqual(datetime.date.fromisoformat(DATA["rateNight"]).weekday(), 5)

    def test_every_plan_has_its_own_readable_page(self):
        pages = {"index.html": DATA["plans"][0], **{f"{p['id']}.html": p for p in DATA["plans"]}}
        self.assertEqual({path.name for path in ROOT.glob("*.html")} - {"template.html"}, set(pages))
        titles = set()
        for name, plan in pages.items():
            text = (ROOT / name).read_text(encoding="utf-8")
            titles.add(re.search("<title>(.*?)</title>", text)[1])
            body = html.unescape(text)
            self.assertNotIn("{{", text, name)
            for spot in (*spots(plan), *plan["stays"]):
                self.assertIn(spot["name"], body, name)
            for spot in spots(plan):
                self.assertIn(spot["do"], body, name)
            self.assertIn("출처: GenRank.com", body, name)
            image = re.search('og:image" content="https://skyoo2003.github.io/one-night-travel/(.*?)"', text)[1]
            self.assertEqual(image, "og.png" if name == "index.html" else f"og/{plan['id']}.png")
            self.assertTrue((ROOT / image).is_file(), image)
        self.assertEqual(len(titles), len(pages))
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        for name in set(pages) - {"index.html"}:
            self.assertIn(f'href="{name}"', index)
        urls = re.findall("<loc>https://skyoo2003.github.io/one-night-travel/(.*?)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertEqual(sorted(url or "index.html" for url in urls), sorted(pages))

    def test_no_api_key_is_published(self):
        keys = [os.environ[name] for name in ("GENRANK_API_KEY", "TOUR_API_KEY") if os.environ.get(name)]
        for path in ROOT.rglob("*"):
            if path.suffix in {".html", ".js", ".json", ".py", ".md", ".css", ".xml"} and ".cache" not in path.parts:
                text = path.read_text(encoding="utf-8")
                self.assertFalse(any(key in text for key in keys), path.name)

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
        self.assertEqual({photo["src"] for photo in photos}, {f"photos/{path.name}" for path in (ROOT / "photos").iterdir()})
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
