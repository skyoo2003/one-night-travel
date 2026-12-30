"""Draft a new region, or more places for one we have, from the tourism office's data. Nothing in a draft is published.

python3 scripts/draft.py new gapyeong 가평 가평군   writes data/drafts/gapyeong.json
python3 scripts/draft.py accept gapyeong          moves what a person has finished into data/verified.json

An entry is finished when no "?" is left in it and its "check" (what the tourism office wrote) is deleted, which says that a person compared the two."""
import datetime, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api import drive_table, tour_common, tour_intro, tour_list, tour_rooms
from build import KST, load_answers, mentions, norm, recent_weeks

BLANK = "?"
PLACES, STAYS, CONCEPTS = 10, 6, 4
DAYS = "일월화수목금토"
# shortcut: only the holidays of early 2027, add the next ones before they come
HOLIDAYS = {"1월 1일": ["2027-01-01", "2027-01-01"], "신정": ["2027-01-01", "2027-01-01"], "설": ["2027-02-06", "2027-02-09"]}


def plain(text):
    return re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", text or "")).strip()


def intro_of(item):
    """The tourism office names the same field differently for museums, so drop that ending."""
    return {key.removesuffix("culture"): plain(value) for key, value in tour_intro(item["contentid"], item["contenttypeid"]).items()}


def hours(text):
    """(opens, last entry, closes). Blank unless there is exactly one pair of hours, since seasons and days often differ."""
    pairs = re.findall(r"(\d{1,2}:\d\d)\s*[~∼-]\s*(\d{1,2}:\d\d)", text)
    if len(pairs) != 1:
        return BLANK, BLANK, BLANK
    last = re.search(r"마감\s*:?\s*(\d{1,2}:\d\d)", text)
    return tuple(f"{time:0>5}" for time in (pairs[0][0], last[1] if last else pairs[0][1], pairs[0][1]))


def closed_days(text):
    weekdays = {0, 6} if "주말" in text else set()
    for run in re.findall(r"매주\s*((?:[월화수목금토일]요일[\s,/·와과~]*)+)", text):
        days = [DAYS.index(day) for day in re.findall("([월화수목금토일])요일", run)]
        weekdays |= {(days[0] + n) % 7 for n in range((days[-1] - days[0]) % 7 + 1)} if "~" in run else set(days)
    periods = [days for name, days in HOLIDAYS.items() if name in text]
    return sorted(weekdays), [days for i, days in enumerate(periods) if days not in periods[:i]]


def draft_place(item, region):
    intro, common = intro_of(item), tour_common(item["contentid"])
    opens, last_entry, closes = hours(intro.get("usetime", ""))
    weekdays, periods = closed_days(intro.get("restdate", ""))
    minutes = re.fullmatch(r"(\d+)분", intro.get("spendtime", ""))
    place = {
        "region": region, "contentId": item["contentid"], "contentTypeId": item["contenttypeid"], "name": item["title"], "aliases": [norm(item["title"])],
        "closed": intro.get("restdate") or BLANK, "closedWeekdays": weekdays, "closedPeriods": periods, "opens": opens, "lastEntry": last_entry, "closes": closes, "breaks": [],
        "tip": f"문의 {intro['infocenter']}" if intro.get("infocenter") else BLANK, "sources": [BLANK], "do": BLANK,
        "spend": f"약 {minutes[1]}분" if minutes else BLANK, "spendMinutes": int(minutes[1]) if minutes else BLANK,
        "minMonths": None, "age": "", "booking": BLANK, "bookAhead": BLANK, "indoor": True if item["contenttypeid"] == "14" else BLANK, "funFrom": BLANK,
        "check": {"overview": plain(common["overview"]), "homepage": plain(common.get("homepage")), "photo": item["firstimage"], **{key: value for key, value in intro.items() if value not in ("", "0") and not key.startswith("content")}},
    }
    return place | ({"photoAlt": BLANK} if item["firstimage"] else {})


def draft_stay(item, region):
    """A stay with a room for four, or None."""
    rooms = [room for room in tour_rooms(item["contentid"]) if int(room.get("roommaxcount") or 0) >= 4]
    if not rooms:
        return None
    room = min(rooms, key=lambda room: (int(room.get("roombasecount") or 0) < 4, int(room["roommaxcount"])))
    stay = {
        "region": region, "contentId": item["contentid"], "contentTypeId": "32", "name": item["title"], "room": room["roomtitle"], "base": int(room.get("roombasecount") or 0) or BLANK, "max": int(room["roommaxcount"]),
        "link": BLANK, "sources": [BLANK], "note": "", "dayUseOffered": BLANK, "linkShowsRates": BLANK, "rate": "", "price": None, "vacant": None,
        "check": {"rooms": [f"{r['roomtitle']} 기준 {r['roombasecount']} 최대 {r['roommaxcount']}" for r in rooms], "photo": item["firstimage"], **{key: value for key, value in intro_of(item).items() if value not in ("", "0") and not key.startswith("content")}},
    }
    return stay | ({"photoAlt": BLANK} if item["firstimage"] else {"photoPage": BLANK})


def facts_known(place):
    """Places the tourism office describes well come first: they are the quickest to check and the likeliest to be open."""
    return sum(place[key] != BLANK for key in ("opens", "closed", "spend")) + 2 * bool(place["check"].get("expguide")) + ("photoAlt" in place) + (place["contentTypeId"] == "14")


def named_by_ai():
    """Whether AI named a place in each of the last four weeks, counted the way the build does."""
    weeks = recent_weeks(datetime.datetime.now(KST).date())
    answers = [a for a in load_answers(weeks)[0] if a.week in weeks[1:]]
    return lambda title: len({week for week, _ in mentions(answers, [norm(title)])}) == 4


def draft(region, name, districts, verified, is_repeated):
    known = {item["contentId"] for kind in ("places", "stays") for item in verified[kind].values()}
    listed = [item for item in tour_list(districts) if item["contentid"] not in known and not is_repeated(item["title"])]
    weekend = [place for place in (draft_place(item, region) for item in listed) if not {0, 6} & {*place["closedWeekdays"]}]
    places = sorted(weekend, key=lambda place: (-facts_known(place), place["name"]))[:PLACES]
    if not places:
        raise SystemExit(f"nothing new is listed in {', '.join(districts)}")
    spot = {item["contentid"]: (float(item["mapx"]), float(item["mapy"])) for item in listed}
    where = [spot[place["contentId"]] for place in places]
    middle = [sum(axis) / len(where) for axis in zip(*where)]
    close = lambda item: (float(item["mapx"]) - middle[0]) ** 2 + (float(item["mapy"]) - middle[1]) ** 2
    stays = []
    for item in sorted((item for item in tour_list(districts, (32,)) if item["contentid"] not in known), key=close):
        if len(stays) < STAYS and (stay := draft_stay(item, region)):
            stays.append(stay)
    keys = [f"p{place['contentId']}" for place in places]
    table = drive_table(where)
    concepts = []
    for i, key in enumerate(keys[:CONCEPTS]):
        partner = min((j for j in range(len(keys)) if j != i), key=lambda j: table[i][j]["minutes"], default=None)
        first = [key, keys[partner]] if partner is not None and table[i][partner]["minutes"] <= 20 else [key]
        concepts.append({"id": f"{region}-{BLANK}", "region": region, **dict.fromkeys(("title", "line", "why", "whySource", "insteadOf", "insteadText"), BLANK), "first": [first]})
    old = any(r["id"] == region for r in verified["regions"])
    return {"regions": [] if old else [{"id": region, "name": name, "trait": BLANK, "districts": districts}], "places": dict(zip(keys, places)), "stays": {f"s{stay['contentId']}": stay for stay in stays}, "concepts": concepts}


def blanks(entry, path=""):
    """Where an entry still needs a person."""
    if isinstance(entry, dict):
        return [where for key, value in entry.items() for where in ([key] if key == "check" else blanks(value, f"{path}{key}"))]
    if isinstance(entry, list):
        return [where for value in entry for where in blanks(value, path)]
    return [path] if isinstance(entry, str) and (entry == BLANK or path == "id" and BLANK in entry) else []


def accept(drafted, verified):
    """Move the finished entries over. Returns what is left and why. A concept waits for its places, everything waits for its region."""
    left = {"regions": [], "places": {}, "stays": {}, "concepts": []}
    why = {}
    for region in drafted["regions"]:
        if missing := blanks(region):
            left["regions"].append(region)
            why[region["name"]] = missing
        else:
            verified["regions"].append(region)
    regions = {region["id"] for region in verified["regions"]}
    for kind in ("places", "stays"):
        for key, item in drafted[kind].items():
            missing = blanks(item) + ([] if item["region"] in regions else ["region"]) + (["key already used"] if key in verified["places"] | verified["stays"] else [])
            if missing:
                left[kind][key], why[item["name"]] = item, missing
            else:
                verified[kind][key] = item
    for concept in drafted["concepts"]:
        used = {*sum(concept["first"], []), *concept.get("day2", []), *concept.get("spare", [])}
        missing = blanks(concept) + sorted(used - verified["places"].keys()) + sorted({*concept.get("stays", [])} - verified["stays"].keys())
        missing += (["region"] if concept["region"] not in regions else []) + (["id already used"] if any(c["id"] == concept["id"] for c in verified["concepts"]) else [])
        if missing:
            left["concepts"].append(concept)
            why[f"{concept['id']} {concept['title']}"] = missing
        else:
            verified["concepts"].append(concept)
    return left, why


def write(path, data):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("new", "accept") or not re.fullmatch("[a-z]+", sys.argv[2]) or sys.argv[1] == "new" and len(sys.argv) < 5:
        raise SystemExit(__doc__)
    command, region, *rest = sys.argv[1:]
    path, checked = ROOT / f"data/drafts/{region}.json", ROOT / "data/verified.json"
    verified = json.loads(checked.read_text(encoding="utf-8"))
    if command == "new":
        if path.exists():
            raise SystemExit(f"{path} already exists. Finish it or move it away first, so no checked fact is lost.")
        made = draft(region, rest[0], rest[1:], verified, named_by_ai())
        write(path, made)
        return print(f"{path}: {len(made['places'])} places, {len(made['stays'])} stays, {len(made['concepts'])} concepts to finish")
    left, why = accept(json.loads(path.read_text(encoding="utf-8")), verified)
    write(checked, verified)
    if why:
        write(path, left)
    else:
        path.unlink()
    for name, missing in why.items():
        print(f"still waiting: {name} ({', '.join(dict.fromkeys(missing))})")
    print("now run: python3 build.py && python3 scripts/test_plans.py")


if __name__ == "__main__":
    main()
