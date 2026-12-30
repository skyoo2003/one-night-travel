"""Checks the published data and pages against the agreed rules. Needs Node for rules.js. Run: python3 scripts/test_plans.py"""
import copy, datetime, html, json, math, os, pathlib, re, subprocess, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build, draft, pages
from compose import Facts, combine, compose, is_open, next_weekend, route_works, with_choices

DATA = json.loads((ROOT / "data/plans.json").read_text(encoding="utf-8"))
PLACES, STAYS = DATA["places"], DATA["stays"]
DRIVES = json.loads((ROOT / "data/drives.json").read_text(encoding="utf-8"))["drives"]
WEEKEND = [datetime.date.fromisoformat(day) for day in DATA["weekend"]]
WEEKS = ["2026-11-29", "2026-12-06", "2026-12-13", "2026-12-20", "2026-12-27"]


def answer(week, *names, slug="zoo", model="a", text=""):
    return build.Answer(week, slug, model, build.norm(text), set(names), text)


def spots(plan):
    return [PLACES[key] for key in (*plan["first"], plan["day2"])]


def in_node(expression, *args):
    """Ask the page's own rules, so the test cannot drift from what visitors see."""
    script = f"""import * as rules from "./rules.js"; import fs from "node:fs";
const {{ plans, places }} = JSON.parse(fs.readFileSync("data/plans.json")); const args = process.argv.slice(1);
console.log(JSON.stringify({expression}));"""
    done = subprocess.run(["node", "--input-type=module", "-e", script, "--", *map(str, args)], cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def usable_plans(age):
    return in_node("rules.choosePlans(plans, places, args[0]).map((p) => p.id)", age)


def place(name, **changes):
    return {"name": name, "closedWeekdays": [], "closedPeriods": [], "opens": "09:00", "lastEntry": "17:00", "closes": "18:00", "breaks": [], "spendMinutes": 60, "weeksSeen": 0} | changes


def small_world(minutes=(), **changes):
    """One concept: a and b (or c) on Saturday, stays s and t, then d (or e) on Sunday. Everything is 15 minutes apart unless said."""
    places = {key: place(key, **changes.get(key, {})) for key in "abcde"}
    points = [*"abcdest", "home"]
    drives = {f"{x}>{y}": {"km": 10, "minutes": 15} for x in points for y in points if x != y}
    for pair, value in dict(minutes).items():
        drives[pair]["minutes"] = drives[">".join(reversed(pair.split(">")))]["minutes"] = value
    concept = {"id": "k", "title": "제목", "insteadOf": "궁", "first": [["a", "b"], ["a", "c"]], "day2": ["d", "e"], "stays": ["s", "t"], "spare": []}
    return concept, Facts(places, {"s": {"vacant": None}, "t": {"vacant": None}}, drives, [{"id": "home"}], (datetime.date(2027, 1, 16), datetime.date(2027, 1, 17)))


def stops(plan):
    return plan and (plan["first"], plan["day2"])


class ComposeTest(unittest.TestCase):
    def test_the_first_choice_wins_and_the_same_data_gives_the_same_plan(self):
        self.assertEqual(stops(combine(*small_world())), (["a", "b"], "d"))
        self.assertEqual(combine(*small_world()), combine(*small_world()))

    def test_a_place_named_four_weeks_running_gives_way_to_the_next_choice(self):
        self.assertEqual(stops(combine(*small_world(b={"weeksSeen": 4}))), (["a", "c"], "d"))
        self.assertEqual(stops(combine(*small_world(b={"weeksSeen": 3}))), (["a", "b"], "d"))
        self.assertIsNone(combine(*small_world(a={"weeksSeen": 4})))

    def test_closed_places_give_way(self):
        self.assertEqual(stops(combine(*small_world(b={"closedWeekdays": [6]}))), (["a", "c"], "d"))
        self.assertEqual(stops(combine(*small_world(b={"closedWeekdays": [0]}))), (["a", "b"], "d"))  # shut on Sunday, visited on Saturday
        self.assertEqual(stops(combine(*small_world(d={"closedPeriods": [["2027-01-17", "2027-02-28"]]}))), (["a", "b"], "e"))
        self.assertEqual(stops(combine(*small_world(b={"closes": "13:00", "lastEntry": "12:00"}))), (["a", "c"], "d"))  # lunch comes first

    def test_a_break_moves_the_visit_instead_of_dropping_it(self):
        plan = combine(*small_world(a={"spendMinutes": 90, "breaks": [["12:00", "13:00"]]}))
        self.assertEqual([step["when"] for step in plan["steps"][0]], ["점심", "오후", "오후"])

    def test_lunch_comes_before_a_visit_that_has_to_wait_until_the_afternoon(self):
        plan = combine(*small_world(b={"opens": "13:00", "spendMinutes": 120}, a={"spendMinutes": 30}))
        self.assertEqual([step["when"] for step in plan["steps"][0]], ["오전", "점심", "오후"])

    def test_the_second_day_does_not_go_back_to_the_first(self):
        self.assertEqual(stops(combine(*small_world({"b>d": 9}))), (["a", "b"], "e"))
        self.assertEqual(stops(combine(*small_world({"b>d": 10}))), (["a", "b"], "d"))
        near = {f"{x}>{y}": 5 for x in "abdst" for y in "abdst" if x < y}
        self.assertEqual(stops(combine(*small_world(near))), (["a", "b"], "d"))  # all in one neighbourhood

    def test_long_drives_are_refused(self):
        self.assertEqual(stops(combine(*small_world({"a>b": 21}))), (["a", "c"], "d"))
        self.assertEqual(stops(combine(*small_world({"b>s": 31}))), (["a", "c"], "d"))  # one of the two stays is too far
        self.assertEqual(stops(combine(*small_world({"d>home": 31}))), (["a", "b"], "e"))  # 15 + 31 - 15 minutes more on the way home

    def test_the_old_yongin_plan_is_refused(self):
        """Nam June Paik Art Center, 27 minutes out to the resort and 30 back to the map museum 9 minutes from the start."""
        _, facts = small_world({"a>s": 27, "s>d": 30, "a>d": 9})
        self.assertFalse(route_works(["a"], "s", "d", facts))

    def test_changes_say_why(self):
        concept, facts = small_world()
        before, none = compose([concept], facts, {})
        self.assertIsNone(none)
        self.assertEqual(compose([concept], facts, {}, before)[1], [])
        for changes, why in (({"b": {"weeksSeen": 4}}, "b가 AI 답변에 4주 내내 나와서"), ({"b": {"closedWeekdays": [6]}}, "b가 이번 주말에 닫아서")):
            now, said = compose([concept], small_world(**changes)[1], {}, before)
            self.assertEqual((now[0]["first"], said), (["a", "c"], [{"title": "제목", "what": "가는 곳이 바뀌었어요", "why": why}]))
            self.assertNotEqual(now[0]["page"], before[0]["page"])
        self.assertEqual(compose([concept], small_world(a={"weeksSeen": 4})[1], {}, before)[1][0]["what"], "이번 주에는 쉬어요")

    def test_the_alternative_to_the_most_repeated_place_comes_first(self):
        concept, facts = small_world()
        concepts = [concept | {"id": key, "title": key, "insteadOf": key} for key in ("x", "y", "z")]
        plans, _ = compose(concepts, facts, {"y": 9, "x": 3, "z": 3})
        self.assertEqual([p["id"] for p in plans], ["y", "x", "z"])
        plans, said = compose(concepts, facts, {"z": 9, "y": 1, "x": 1}, plans)
        self.assertEqual([p["id"] for p in plans], ["z", "y", "x"])  # a tie keeps last week's order
        self.assertEqual((said[0]["title"], said[0]["what"]), ("z", "앞으로 옮겼어요"))

    def test_the_plans_are_for_the_coming_weekend(self):
        self.assertEqual(next_weekend(datetime.date(2027, 1, 4)), (datetime.date(2027, 1, 9), datetime.date(2027, 1, 10)))
        self.assertEqual(next_weekend(datetime.date(2027, 1, 9))[0], datetime.date(2027, 1, 16))


class DraftTest(unittest.TestCase):
    def test_a_concept_that_names_only_its_first_day_gets_the_rest_from_its_region(self):
        concept, facts = small_world({"b>e": 12, "b>s": 25}, c={"opens": "20:00", "closes": "23:00"})
        items = {key: item | {"region": "x" if key == "d" else "k", "indoor": key == "e"} for key, item in facts.places.items()}
        stays = {"s": {"region": "k", "vacant": None}, "t": {"region": "k", "vacant": False}}
        short = {"id": "k", "region": "k", "first": [["a", "b"]]}
        full = with_choices(short, items, stays, facts.drives)
        self.assertEqual((full["day2"], full["stays"], full["spare"]), (["e", "a"], ["s", "t"], ["e"]))  # not d, another region, nor c, open at night only
        self.assertEqual(with_choices(short | {"day2": ["a"]}, items, stays, facts.drives)["day2"], ["a"])

    def test_a_stop_of_the_plan_is_never_its_day_two_or_spare_place(self):
        concept, facts = small_world()
        plan = combine(concept | {"day2": ["a", "b", "d"], "spare": ["a", "b", "d", "e"]}, facts)
        self.assertEqual((plan["day2"], plan["spare"]["place"]), ("d", "e"))

    def test_the_tourism_office_text_is_read_or_left_blank(self):
        self.assertEqual(draft.hours("09:00~18:00 (입장 마감 17:30)"), ("09:00", "17:30", "18:00"))
        self.assertEqual(draft.hours("하절기 9:00~18:00, 동절기 9:00~17:00"), ("?", "?", "?"))
        self.assertEqual(draft.closed_days("매주 월요일 / 1월 1일 / 설날·추석 당일"), ([1], [["2027-01-01", "2027-01-01"], ["2027-02-06", "2027-02-09"]]))
        self.assertEqual(draft.closed_days("매주 토요일~일요일")[0], [0, 6])
        self.assertEqual(draft.closed_days("매주 월요일, 화요일")[0], [1, 2])
        self.assertEqual(draft.closed_days("연중무휴"), ([], []))

    def test_only_what_a_person_finished_is_accepted(self):
        verified = {"regions": [], "places": {}, "stays": {}, "concepts": []}
        done = {"region": "k", "name": "가", "do": "봅니다"}
        concept = {"id": "k-one", "region": "k", "title": "하루", "first": [["a", "b"]]}
        drafted = {"regions": [{"id": "k", "name": "곳", "trait": "섬"}], "stays": {}, "concepts": [concept],
                   "places": {"a": done, "b": done | {"name": "나", "check": {"usetime": "09:00~18:00"}}, "c": done | {"name": "다", "do": "?"}}}
        left, why = draft.accept(drafted, verified)
        self.assertEqual((list(verified["places"]), verified["concepts"]), (["a"], []))
        self.assertEqual(why, {"나": ["check"], "다": ["do"], "k-one 하루": ["b"]})
        left["places"]["b"].pop("check")
        draft.accept(left, verified)
        self.assertEqual((list(verified["places"]), verified["concepts"]), (["a", "b"], [concept]))


class PlansTest(unittest.TestCase):
    def test_the_first_screen_counts_the_place_each_question_repeats_most(self):
        zoo = [{"name": "동물원", "aliases": ["동물원", "큰동물원"]}, {"name": "수족관", "aliases": ["수족관"]}]
        answers = [answer(WEEKS[1], "동물원", "큰동물원"), answer(WEEKS[1], "수족관"), answer(WEEKS[2], "큰동물원"),
                   answer(WEEKS[2], "수족관", slug="other"), answer(WEEKS[1], "수족관", slug="other")]
        self.assertEqual(build.weekly(answers, WEEKS[1:], "zoo", zoo), {"place": "동물원", "seen": [1, 1, 0, 0], "asked": [2, 1, 0, 0]})  # two names in one answer count once

    def test_the_newest_measured_sunday_ends_the_five_weeks(self):
        monday = datetime.date(2027, 1, 4)
        self.assertEqual(build.recent_weeks(monday, lambda week: True), ["2026-12-06", "2026-12-13", "2026-12-20", "2026-12-27", "2027-01-03"])
        self.assertEqual(build.recent_weeks(monday, lambda week: week < "2027")[-1], "2026-12-27")  # not published yet
        self.assertEqual(build.recent_weeks(datetime.date(2027, 1, 3), lambda week: True)[-1], "2027-01-03")
        with self.assertRaises(RuntimeError):
            build.recent_weeks(monday, lambda week: False)

    def test_places_that_joined_or_left_the_list_this_week(self):
        watched = [{"name": name, "aliases": [name]} for name in ("늘", "새로", "빠짐", "가끔", "새질문", "옛모델", "이미")]
        answers = [answer(week, "늘") for week in WEEKS] + [answer(week, "새로") for week in WEEKS[1:]] + [answer(week, "빠짐") for week in WEEKS[:4]] + [answer(WEEKS[2], "가끔")]
        answers += [answer(week, "새질문", slug="late") for week in WEEKS[1:]]  # the question, not the place, is new
        answers += [answer(WEEKS[0], "옛모델", model="retired")] + [answer(week, "옛모델") for week in WEEKS[1:4]]
        answers += [answer(WEEKS[0], "이미", model="retired")] + [answer(week, "이미") for week in WEEKS[1:]]  # on last week's list too
        self.assertEqual(build.changes(answers, WEEKS, watched), {"new": ["새로"], "gone": ["빠짐"]})

    def test_ages_and_closed_days_are_counted_only_in_questions_about_children(self):
        used = {"zoo": "아이랑 가기 좋은 동물원", "ski": "스키장"}
        texts = ["만 36개월 미만 무료", "3세대가 즐기는 곳. 매주 월요일 휴관", "유아 의자가 있는 곳\n3. 세미원", "추천 연령: 4 세 이상, 연중무휴"]
        answers = [answer(WEEKS[1], text=text) for text in texts] + [answer(WEEKS[1], slug="ski", text="7세부터")]
        self.assertEqual(build.unsaid(answers, used), {"questions": 1, "answers": 4, "age": 2, "closed": 2})

    def test_the_page_shows_what_changed_and_what_answers_leave_out(self):
        index = html.unescape((ROOT / "index.html").read_text(encoding="utf-8"))
        struck, gone = {r["name"] for r in DATA["repeated"]}, set(DATA["changes"]["gone"])
        self.assertLessEqual(set(DATA["changes"]["new"]), struck)
        self.assertFalse(gone & struck)
        for name in DATA["changes"]["new"] + DATA["changes"]["gone"]:
            self.assertIn(name, index)
        self.assertIn(f"{DATA['unsaid']['answers']}개 중 {DATA['unsaid']['age']}개", index)
        self.assertIn(f'data-week="{DATA["weeks"][-1]}"', index)

    def test_every_question_was_counted(self):
        self.assertGreaterEqual(DATA["questions"], 35)  # fewer means the new week was only partly published
        self.assertEqual(len(DATA["weeks"]), 4)

    def test_the_first_screen_shows_real_weekly_counts(self):
        index = html.unescape((ROOT / "index.html").read_text(encoding="utf-8"))
        self.assertIn(len(DATA["weekly"]), (1, 2, 3))  # a question that stops repeating one place is left out
        for row in DATA["weekly"]:
            with self.subTest(row["text"]):
                self.assertIn(row["place"], {r["name"] for r in DATA["repeated"]})
                self.assertTrue(all(0 < seen <= asked for seen, asked in zip(row["seen"], row["asked"], strict=True)))
                self.assertEqual(len(row["seen"]), len(DATA["weeks"]))
                self.assertIn(row["text"], index)
                self.assertIn(f'{sum(row["asked"])}개 중 {sum(row["seen"])}개', index)
                self.assertIn(f'https://www.genrank.com/ko-kr/q/{row["slug"]}"', index)

    def test_enough_regions_to_publish(self):
        """Fails until four regions are checked. The weekly job runs this first, so nothing smaller is published."""
        ready = [r["name"] for r in DATA["regions"] if any(p["region"] == r["id"] for p in DATA["plans"])]
        self.assertGreaterEqual(len(ready), 4, f"only {ready} so far")
        self.assertGreaterEqual(len(DATA["plans"]), 16)

    def test_every_plan_follows_the_rules(self):
        facts = Facts(PLACES, STAYS, DRIVES, DATA["origins"], WEEKEND)
        for p in DATA["plans"]:
            with self.subTest(p["id"]):
                self.assertTrue(p["line"] and p["why"] and p["whySource"].startswith("http"))
                self.assertEqual(len(p["stays"]), 2)
                for key in p["stays"]:
                    self.assertTrue(route_works(p["first"], key, p["day2"], facts), key)
                    self.assertGreaterEqual(STAYS[key]["max"], 4)
                    self.assertIs(STAYS[key]["dayUseOffered"], False)
                for key, day in [*((key, WEEKEND[0]) for key in p["first"]), (p["day2"], WEEKEND[1])]:
                    self.assertTrue(is_open(PLACES[key], day), key)
                    self.assertLess(PLACES[key]["weeksSeen"], 4)
                    self.assertTrue(PLACES[key]["do"] and PLACES[key]["spend"] and PLACES[key]["booking"])
                for item in (*spots(p), *(STAYS[key] for key in p["stays"])):
                    self.assertTrue(item["sources"] and item["checkedAt"])

    def test_the_first_plan_suits_every_age(self):
        self.assertTrue(all(spot["minMonths"] in (0, None) for spot in spots(DATA["plans"][0])))

    def test_youngest_age_takes_plans_off(self):
        toddler_only = "rules.choosePlans([plans[0]], {...places, [plans[0].day2]: {...places[plans[0].day2], minMonths: 48}}, args[0]).length"
        self.assertEqual([in_node(toddler_only, age) for age in (3, 4)], [0, 1])
        self.assertEqual(set(usable_plans("")), {p["id"] for p in DATA["plans"]})

    def test_dull_plans_go_last_and_ties_keep_the_order_of_the_week(self):
        order = [p["id"] for p in DATA["plans"]]
        self.assertEqual(usable_plans(""), order)
        for age in (3, 6):
            dull = lambda key: sum(age < spot["funFrom"] for spot in spots(next(p for p in DATA["plans"] if p["id"] == key)))
            self.assertEqual(usable_plans(age), sorted((key for key in order if key in usable_plans(age)), key=dull))

    def test_a_home_has_a_drive_there_and_back(self):
        for p in DATA["plans"]:
            for home in (o["id"] for o in DATA["origins"]):
                drives = in_node("rules.homeDrives(plans.find((p) => p.id === args[0]), args[1])", p["id"], home) if p is DATA["plans"][0] else {"go": p["drives"][f"{home}>{p['first'][0]}"], "back": p["drives"][f"{p['day2']}>{home}"]}
                self.assertEqual((drives["go"], drives["back"]), (DRIVES[f"{home}>{p['first'][0]}"], DRIVES[f"{p['day2']}>{home}"]))

    def test_a_sent_link_opens_the_same_plan_later(self):
        plan = DATA["plans"][0]
        self.assertEqual(in_node("rules.sentAddress(args[0], args[2], args[1])", plan["page"], *plan["stays"]), f"{plan['page']}.html?stay={plan['stays'][1]}")
        for p in DATA["plans"]:
            self.assertIn(p, DATA["sent"])
            self.assertTrue((ROOT / f"{p['page']}.html").is_file())
        later = copy.deepcopy(DATA)
        changed = later["plans"][0]
        gone = changed["day2"]
        lost, changed["page"], changed["day2"] = PLACES[gone]["name"], "other", next(p["day2"] for p in DATA["plans"] if p["day2"] != gone)
        for other in later["plans"]:
            other["first"] = [key for key in other["first"] if PLACES[key]["name"] != lost]
            if PLACES[other["day2"]]["name"] == lost:
                other["day2"] = changed["day2"]
        text = html.unescape(pages.render(later, plan, sent=True))
        self.assertIn(f"{lost}: 이번 주 추천에서는 빠졌어요.", text)
        for spot in spots(plan):
            self.assertIn(spot["name"], text)

    def test_old_addresses_still_lead_somewhere(self):
        for old, region in pages.MOVED.items():
            text = (ROOT / f"{old}.html").read_text(encoding="utf-8")
            to = re.search('url=(.*?)"', text)[1]
            self.assertEqual(to, f"./#region-{region}" if any(p["region"] == region for p in DATA["plans"]) else "./")

    def test_a_room_and_its_price_agree(self):
        for p in DATA["plans"]:
            self.assertFalse(all(STAYS[key]["vacant"] is False for key in p["stays"]), f"{p['id']} has nowhere to sleep")
        for s in STAYS.values():
            with self.subTest(s["id"]):
                self.assertEqual(s["vacant"] is True, bool(s["price"]))
                if s["price"]:
                    self.assertIn(f"{s['price']:,}원", s["rate"])
                if "wingsbooking.com" in s["link"] or "booking.com/hotel" in s["link"]:
                    self.assertIn(f"={DATA['rateNight']}", s["link"])  # otherwise it opens on today for one adult

    def test_spare_places_are_close_indoor_and_open(self):
        for p in DATA["plans"]:
            if spare := p["spare"]:
                with self.subTest(p["id"], spare=spare["place"]):
                    item = PLACES[spare["place"]]
                    self.assertTrue(item["indoor"])
                    self.assertLessEqual(p["drives"][f"{spare['from']}>{spare['place']}"]["minutes"], 20)
                    self.assertTrue(is_open(item, WEEKEND[spare["day"] != "첫날"]))
                    self.assertLess(item["weeksSeen"], 4)
                    self.assertNotIn(spare["place"], (*p["first"], p["day2"]))

    def test_a_place_that_was_named_links_to_its_questions(self):
        for p in DATA["plans"]:
            for spot in spots(p):
                self.assertEqual(bool(spot["answersSeen"]), 1 <= len(spot["seenIn"]) <= 3, spot["name"])

    def test_rate_night_is_a_saturday(self):
        self.assertEqual(datetime.date.fromisoformat(DATA["rateNight"]).weekday(), 5)

    def test_every_plan_has_its_own_readable_page(self):
        this_week = {"index.html": None, **{f"{p['id']}.html": p for p in DATA["plans"]}}
        for name, plan in {**this_week, **{f"{p['page']}.html": p for p in DATA["plans"]}}.items():
            text = (ROOT / name).read_text(encoding="utf-8")
            body = html.unescape(text)
            self.assertNotIn("{{", text, name)
            self.assertIn("출처: GenRank.com", body, name)
            image = re.search('og:image" content="https://skyoo2003.github.io/one-night-travel/(.*?)"', text)[1]
            self.assertTrue((ROOT / image).is_file(), image)
            for shown in [plan] if plan else DATA["plans"]:
                for words in (shown["title"], shown["line"], *(spot["name"] for spot in spots(shown))):
                    self.assertIn(words, body, name)
            if plan:
                self.assertEqual('name="robots" content="noindex"' in text, name not in this_week)
                self.assertIn(f'rel="canonical" href="https://skyoo2003.github.io/one-night-travel/{plan["id"]}.html"', text)
                self.assertLess(body.index(plan["why"]), body.index("나이 제한" if "나이 제한" in body else "이용 나이"))  # the reason to go comes before the details
                self.assertIn('class="timetable"', text)
                for words in (*(spot["do"] for spot in spots(plan)), *(STAYS[key]["name"] for key in plan["stays"])):
                    self.assertIn(words, body, name)
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        for name in set(this_week) - {"index.html"}:
            self.assertIn(f'href="{name}"', index)
        urls = re.findall("<loc>https://skyoo2003.github.io/one-night-travel/(.*?)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertEqual(sorted(url or "index.html" for url in urls), sorted(this_week))

    def test_the_timetable_runs_from_morning_to_evening(self):
        order = ["오전", "오후", "저녁"]
        for p in DATA["plans"]:
            for day in pages.timetable(p, DATA).split("<section>")[1:]:
                parts = [order.index(when) for when in re.findall("<i>([^<]+)</i>", day)]
                self.assertEqual(parts, sorted(parts), p["id"])

    def test_no_api_key_is_published(self):
        keys = [os.environ[name] for name in ("GENRANK_API_KEY", "TOUR_API_KEY") if os.environ.get(name)]
        for path in ROOT.rglob("*"):
            if path.suffix in {".html", ".js", ".json", ".py", ".md", ".css", ".xml"} and ".cache" not in path.parts:
                text = path.read_text(encoding="utf-8")
                self.assertFalse(any(key in text for key in keys), path.name)

    def test_crossed_out_places_were_repeated_every_week_and_never_suggested(self):
        self.assertGreaterEqual(len(DATA["repeated"]), 10)
        self.assertEqual({r["weeksSeen"] for r in DATA["repeated"]}, {len(DATA["weeks"])})
        suggested = {s["name"] for p in DATA["plans"] for s in spots(p)}
        self.assertEqual(len(DATA["repeated"]), len({r["name"] for r in DATA["repeated"]}))
        self.assertFalse(suggested & {r["name"] for r in DATA["repeated"]})

    def test_every_road_joins_its_two_stops(self):
        for p in DATA["plans"]:
            for leg, road in p["roads"].items():
                with self.subTest(p["id"], leg=leg):
                    points = [tuple(map(float, pair.split(","))) for pair in road.split(" ")]
                    for key, (x, y) in zip(leg.split(">"), (points[0], points[-1])):
                        spot = PLACES.get(key) or STAYS[key]
                        self.assertLess(math.hypot((x - spot["lng"]) * 88.3, (y - spot["lat"]) * 111), 1, key)

    def test_photos_exist_with_a_licence_we_may_publish(self):
        photos = [item["photo"] for item in (*PLACES.values(), *STAYS.values()) if "photo" in item]
        self.assertEqual({photo["src"] for photo in photos}, {f"photos/{path.name}" for path in (ROOT / "photos").iterdir()})
        for stay in STAYS.values():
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
