"""Turn the checked places into this week's plans. No network and no clock: the same input always gives the same plans.

A concept lists its choices best first. The first combination that is open that weekend, was not named by AI four weeks
running and keeps to the route rules becomes the plan."""
import collections, datetime, hashlib, statistics

ARRIVE, LEAVE = 11 * 60, 10 * 60  # minutes of the day we assume for reaching the first place and for leaving the stay
LUNCH = 12 * 60
NEAR = 10  # minutes; closer than this is the same neighbourhood
Facts = collections.namedtuple("Facts", "places stays drives origins weekend")  # weekend is (Saturday, Sunday); drives is {"a>b": {"km", "minutes"}}


def clock(text):
    hours, minutes = map(int, text.split(":"))
    return hours * 60 + minutes


def is_open(place, day):
    return day.isoweekday() % 7 not in place["closedWeekdays"] and not any(start <= day.isoformat() <= end for start, end in place["closedPeriods"])


def named_every_week(place):
    return place["weeksSeen"] >= 4


def visit(place, now):
    """When a visit starting at or after `now` begins, or None if it no longer fits into the opening hours."""
    start = max(now, clock(place["opens"]))
    for begins, ends in place["breaks"]:
        if start < clock(ends) and start + place["spendMinutes"] > clock(begins):
            start = clock(ends)
    return start if start <= clock(place["lastEntry"]) and start + place["spendMinutes"] <= clock(place["closes"]) else None


def period(minute):
    return "오전" if minute < LUNCH else "오후" if minute < 18 * 60 else "저녁"


def day_steps(keys, now, facts):
    """The visits of one day with lunch between them, or None when a place would be shut."""
    steps, eaten = [], False
    for i, key in enumerate(keys):
        if i:
            now += facts.drives[f"{keys[i - 1]}>{key}"]["minutes"]
        start = visit(facts.places[key], now)
        if start is not None and start >= LUNCH and not eaten:
            steps.append({"when": "점심", "what": "lunch"})
            now, eaten = now + 60, True
            start = visit(facts.places[key], now)
        if start is None:
            return None
        steps.append({"when": period(start), "what": "visit", "place": key})
        now = start + facts.places[key]["spendMinutes"]
    return steps if eaten else [*steps, {"when": "점심", "what": "lunch"}]


def extra_way_home(stay, day2, facts):
    """Minutes the second day's stop adds to the drive home, for the middle one of the homes."""
    minutes = lambda a, b: facts.drives[f"{a}>{b}"]["minutes"]
    return statistics.median(minutes(stay, day2) + minutes(day2, home["id"]) - minutes(stay, home["id"]) for home in facts.origins)


def route_works(first, stay, day2, facts):
    minutes = lambda a, b: facts.drives[f"{a}>{b}"]["minutes"]
    stops = [*first, stay, day2]
    if any(minutes(a, b) > 20 for a, b in zip(first, first[1:])):
        return False
    turns_back = any(min(minutes(spot, day2), minutes(day2, spot)) < NEAR for spot in first)
    if turns_back and any(minutes(a, b) >= NEAR for a in stops for b in stops if a != b):
        return False
    return minutes(first[-1], stay) <= 30 and minutes(stay, day2) <= 35 and extra_way_home(stay, day2, facts) <= 30


def usable(key, day, facts):
    return is_open(facts.places[key], day) and not named_every_week(facts.places[key])


def spare_for(concept, used, facts):
    """An indoor place within 20 minutes of the last stop of either day."""
    saturday, sunday = facts.weekend
    for key in concept["spare"]:
        if key in used:
            continue
        near = [(facts.drives[f"{stop}>{key}"]["minutes"], label, stop) for label, stop, day in (("첫날", used[-2], saturday), ("둘째 날", used[-1], sunday)) if usable(key, day, facts)]
        if near and min(near)[0] <= 20:
            return {"place": key, "day": min(near)[1], "from": min(near)[2]}
    return None


def with_choices(concept, places, stays, drives):
    """A concept only has to say where its first day goes. Whatever else it leaves out comes from its region, nearest first."""
    last = concept["first"][0][-1]
    near = lambda items: sorted((key for key, item in items.items() if item["region"] == concept["region"] and key != last), key=lambda key: (drives[f"{last}>{key}"]["minutes"], key))
    by_day = [key for key in near(places) if clock(places[key]["opens"]) < LUNCH]  # an evening place is no use on the way home
    return {"day2": by_day, "stays": sorted(near(stays), key=lambda key: stays[key]["vacant"] is False), "spare": [key for key in by_day if places[key]["indoor"]]} | concept


def combine(concept, facts):
    """The best combination of this concept that can be done on the weekend, or None."""
    saturday, sunday = facts.weekend
    for first in concept["first"]:
        morning = day_steps(first, ARRIVE, facts) if all(usable(key, saturday, facts) for key in first) else None
        if not morning:
            continue
        for day2 in concept["day2"]:
            if day2 in first or not usable(day2, sunday, facts):
                continue
            stays = [key for key in concept["stays"] if route_works(first, key, day2, facts)
                     and day_steps([day2], LEAVE + facts.drives[f"{key}>{day2}"]["minutes"], facts)][:2]
            if len(stays) < 2 or all(facts.stays[key]["vacant"] is False for key in stays):
                continue
            leave = LEAVE + max(facts.drives[f"{key}>{day2}"]["minutes"] for key in stays)
            chosen = {"first": first, "stays": stays, "day2": day2, "spare": spare_for(concept, [*first, day2], facts)}
            # Any other choice of stops gets another page, so a link that was sent keeps opening the same plan.
            chosen["page"] = f"{concept['id']}-{hashlib.sha1('>'.join([*first, *stays, day2]).encode()).hexdigest()[:6]}"
            return chosen | {"steps": [morning, day_steps([day2], leave, facts)]}
    return None


def with_subject(name):
    """The name with 이 or 가, whichever its last letter takes."""
    last = ord(name[-1]) - 0xAC00
    return name + ("이" if 0 <= last < 11172 and last % 28 else "가")


def why_changed(old, new, facts):
    saturday, sunday = facts.weekend
    for keys, day in ((old["first"], saturday), ([old["day2"]], sunday)):
        for key in keys:
            if new and key in (*new["first"], new["day2"]):
                continue
            place = facts.places.get(key)
            if not place:
                return "확인한 장소에서 빠져서"
            if named_every_week(place):
                return f"{with_subject(place['name'])} AI 답변에 4주 내내 나와서"
            if not is_open(place, day):
                return f"{with_subject(place['name'])} 이번 주말에 닫아서"
    return "먼저 고르는 곳에 다시 갈 수 있게 되어서" if new else "경로에 맞는 조합이 없어서"


def compose(concepts, facts, repeated, before=None):
    """This week's plans, and what changed since the plans of last week (`before`, None for the first time).

    `repeated` maps each place AI keeps naming to its number of answers. The alternative to the most repeated one comes first."""
    plans = [concept | chosen for concept in concepts if (chosen := combine(concept, facts))]
    old = {plan["id"]: plan for plan in before or []}
    last_order = {key: i for i, key in enumerate(old)}
    plans.sort(key=lambda plan: (-repeated.get(plan["insteadOf"], 0), last_order.get(plan["id"], len(old))))
    if before is None:
        return plans, None
    now = {plan["id"]: plan for plan in plans}
    known = {concept["id"]: concept["title"] for concept in concepts}
    changes = []
    for key in [*now, *(key for key in old if key not in now and key in known)]:
        if key not in old:
            changes.append({"title": known[key], "what": "새로 들어왔어요", "why": "이번 주말에 갈 수 있는 조합이 생겨서"})
        elif key not in now:
            changes.append({"title": known[key], "what": "이번 주에는 쉬어요", "why": why_changed(old[key], None, facts)})
        elif any(old[key][part] != now[key][part] for part in ("first", "day2")):
            changes.append({"title": known[key], "what": "가는 곳이 바뀌었어요", "why": why_changed(old[key], now[key], facts)})
    stayed = [key for key in now if key in old]
    moved = [key for key, before_it in zip(stayed, sorted(stayed, key=last_order.get)) if key != before_it]
    if moved:
        changes.append({"title": now[moved[0]]["title"], "what": "앞으로 옮겼어요", "why": "AI가 반복한 곳의 순서가 바뀌어서"})
    return plans, changes


def next_weekend(today):
    """The first Saturday after today, and its Sunday."""
    saturday = today + datetime.timedelta(days=(5 - today.weekday()) % 7 or 7)
    return saturday, saturday + datetime.timedelta(days=1)
