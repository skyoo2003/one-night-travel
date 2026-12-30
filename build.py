"""Merge facts checked page by page (data/verified.json) with API data, compose this week's plans into data/plans.json, and write the pages.
python3 build.py --weekly counts the newest four weeks and composes the plans again from the places already saved. It needs only the GenRank key."""
import collections, datetime, itertools, json, re, sys

import pages
from api import ROOT, drive_route, drive_table, genrank, save_photo, tour_common, tour_names, tour_photo
from compose import Facts, compose, next_weekend, route_works, with_choices

CATEGORIES = ["places-travel", "places-cultural", "places-entertainment", "places-sports", "places-cities"]
GENERAL = {"places-best-general", "places-best-general-2", "shopping-best-general-4"}
NOT_DOMESTIC_TRIP = re.compile("세계 최고|세계에서|해외|나라|살기 좋은|공연장|신혼여행")
WITH_CHILDREN = re.compile("가족|아이")
# Counted loosely (a fee limit or a suggested age is also an age), so the page never understates what the answers say.
AGE = re.compile(r"\d\s*(세(?![기계대])|살|개월)")
CLOSED = re.compile("휴무|휴관|휴원|휴장|쉬는 ?날|무휴")
KST = datetime.timezone(datetime.timedelta(hours=9))
Answer = collections.namedtuple("Answer", "week slug model text names raw")  # text and names are normalized, raw is the answer as written


def norm(text):
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def measured(week):
    try:
        genrank("/questions/travel-attractions-best-general/results", week=week)
    except RuntimeError as error:
        if "WEEK_NOT_MEASURED" not in str(error):
            raise
        return False
    return True


def recent_weeks(today, is_measured=measured):
    """The newest measured Sunday and the four before it. The page counts the last four; the first one shows what changed."""
    sunday = today - datetime.timedelta(days=today.isoweekday() % 7)
    for back in range(3):
        last = sunday - datetime.timedelta(weeks=back)
        if is_measured(last.isoformat()):
            return [(last - datetime.timedelta(weeks=n)).isoformat() for n in range(4, -1, -1)]
    raise RuntimeError(f"nothing measured in the three weeks up to {sunday}")


def load_answers(weeks):
    """Every usable answer of the five weeks, and the questions asked in all of the last four."""
    questions = {}
    for category in CATEGORIES:
        for q in genrank(f"/categories/{category}/questions")["questions"]:
            if q["status"] == "active" and not NOT_DOMESTIC_TRIP.search(q["text"]):
                questions[q["slug"]] = q["text"]
    for q in genrank("/categories/places/questions")["questions"]:
        if q["slug"] in GENERAL:
            questions[q["slug"]] = q["text"]
    answers, used = [], {}
    for slug, text in questions.items():
        results = {}
        for week in reversed(weeks):
            try:
                results[week] = genrank(f"/questions/{slug}/results", week=week)
            except RuntimeError as error:
                if "WEEK_NOT_MEASURED" not in str(error):
                    raise
                break
        if len(results) < 4:
            continue  # a question missing any of the four weeks would make places look rare
        used[slug] = text
        for week, result in results.items():
            for r in result["responses"]:
                if r["status"] == "ok":
                    answers.append(Answer(week, slug, r["model_id"], norm(r["response_text"] or ""), {norm(e["name"]) for e in r["entities"]}, r["response_text"] or ""))
    return answers, used


def mentions(answers, aliases):
    """Loose match (any substring), so a rare place is never undercounted. One (week, question slug) per answer."""
    return [(a.week, a.slug) for a in answers if any(alias in a.text or any(alias in n for n in a.names) for alias in aliases)]


def weeks_recommended(answers, aliases):
    """Strict match (exact name), so a repeated place is never overcounted."""
    return {a.week for a in answers if a.names & set(aliases)}


def weekly(answers, weeks, slug, repeated):
    """The repeated place this question's answers name most, with how many answers named it and how many there were, week by week."""
    by_week = [[a.names for a in answers if (a.week, a.slug) == (week, slug)] for week in weeks]
    seen = {r["name"]: [sum(bool(names & set(r["aliases"])) for names in week) for week in by_week] for r in repeated}
    place = max(seen, key=lambda name: sum(seen[name]))
    return {"place": place, "seen": seen[place], "asked": [len(week) for week in by_week]}


def changes(answers, weeks, watched):
    """Places that began or stopped being named in four weeks running. Only questions and AIs measured in all five weeks count, so a new question or AI is not news."""
    def in_every_week(field):
        return set.intersection(*({getattr(a, field) for a in answers if a.week == week} for week in weeks))
    slugs, models = in_every_week("slug"), in_every_week("model")
    same = [a for a in answers if a.slug in slugs and a.model in models]
    found = {"new": [], "gone": []}
    for place in watched:
        seen = weeks_recommended(same, place["aliases"])
        before, now = seen >= set(weeks[:4]), seen >= set(weeks[1:])
        ever = weeks_recommended(answers, place["aliases"])  # what the two lists really showed, whichever AI said it
        if now and not ever >= set(weeks[:4]):
            found["new"].append(place["name"])
        elif before and not ever >= set(weeks[1:]):
            found["gone"].append(place["name"])
    return found


def unsaid(answers, used):
    """How many answers about trips with children give any age in figures, or mention closed days at all."""
    asked = [a for a in answers if WITH_CHILDREN.search(used[a.slug])]
    return {"questions": len({a.slug for a in asked}), "answers": len(asked), "age": sum(bool(AGE.search(a.raw)) for a in asked), "closed": sum(bool(CLOSED.search(a.raw)) for a in asked)}


def count(places, verified):
    """Everything on the page that comes from GenRank. Writes each place's counts into the places."""
    weeks = recent_weeks(datetime.datetime.now(KST).date())
    five_weeks, used = load_answers(weeks)
    answers = [a for a in five_weeks if a.week in weeks[1:]]
    for key, place in places.items():
        found = mentions(answers, verified["places"][key]["aliases"])
        by_question = collections.Counter(slug for _, slug in found)
        place |= {"weeksSeen": len({week for week, _ in found}), "answersSeen": len(found),
                  "seenIn": [{"slug": slug, "text": used[slug]} for slug, _ in by_question.most_common(3)]}
    struck = [r for r in verified["watched"] if len(weeks_recommended(answers, r["aliases"])) == 4]
    rows = [{"slug": slug, "text": used[slug], **weekly(answers, weeks[1:], slug, struck)} for slug in verified["weekly"] if slug in used]
    report_candidates(answers, verified)
    return {
        "weeks": weeks[1:], "questions": len(used), "answers": len(answers),
        "weekly": [row for row in rows if all(row["seen"])], "changes": changes(five_weeks, weeks, verified["watched"]), "unsaid": unsaid(answers, used), "watched": len(verified["watched"]),
        "repeated": [{"name": r["name"], "weeksSeen": 4, "answersSeen": len(mentions(answers, r["aliases"]))} for r in struck],
    }


def report_candidates(answers, verified):
    """Name the places in our regions that answers mention and nobody has checked yet. Only a log line: a person checks them first."""
    known = {norm(alias) for item in [*verified["places"].values(), *verified["watched"]] for alias in item["aliases"]}
    named = set().union(*(a.names for a in answers))
    for region, names in json.loads((ROOT / "data/names.json").read_text(encoding="utf-8")).items():
        print(f"not checked yet in {region}: {', '.join(name for name in names if norm(name) in named - known) or 'none'}")


def save(base, verified, before):
    """Compose the plans, keep every plan that was ever published, and write the pages."""
    saved = json.loads((ROOT / "data/drives.json").read_text(encoding="utf-8"))
    counted = count(base["places"], verified)
    weekend = next_weekend(datetime.datetime.now(KST).date())
    facts = Facts(base["places"], base["stays"], saved["drives"], base["origins"], weekend)
    repeated = {r["name"]: r["answersSeen"] for r in counted["repeated"]}
    concepts = [with_choices(c, verified["places"], verified["stays"], saved["drives"]) for c in verified["concepts"]]
    plans, plan_changes = compose(concepts, facts, repeated, before and before["plans"])
    if before and before["weekend"] == [day.isoformat() for day in weekend]:
        plan_changes = (before["planChanges"] or []) + plan_changes or before["planChanges"]  # the second run of a week keeps what the first one announced
    for plan in plans:
        stops = [f"{a}>{b}" for a, b in legs(plan["first"], plan["stays"], plan["day2"])]
        homes = [leg for home in base["origins"] for leg in (f"{home['id']}>{plan['first'][0]}", f"{plan['day2']}>{home['id']}")]
        spare = [f"{plan['spare']['from']}>{plan['spare']['place']}"] if plan["spare"] else []
        plan |= {"drives": {leg: saved["drives"][leg] for leg in [*stops, *homes, *spare]}, "roads": {leg: saved["roads"][leg] for leg in stops}}
    sent = {plan["page"]: plan for plan in [*(before["sent"] if before else []), *plans]}
    output = base | counted | {"weekend": [day.isoformat() for day in weekend], "plans": plans, "planChanges": plan_changes, "sent": list(sent.values())}
    (ROOT / "data/plans.json").write_text(json.dumps(output, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    pages.write(output)
    print(f"{output['weeks'][-1]}: {len(plans)} plans for {output['weekend'][0]}, {len(output['repeated'])} repeated places, {output['questions']} questions, {output['answers']} answers, plan changes {plan_changes}")


def legs(first, stays, day2):
    """Every drive of a plan, for each stay it offers."""
    return [*zip(first, first[1:]), *((first[-1], stay) for stay in stays), *((stay, day2) for stay in stays)]


def main():
    verified = json.loads((ROOT / "data/verified.json").read_text(encoding="utf-8"))
    published = json.loads((ROOT / "data/plans.json").read_text(encoding="utf-8"))
    before = published if "sent" in published else None
    if "--weekly" in sys.argv:
        return save({key: published[key] for key in ("credits", "rateNight", "origins", "regions", "places", "stays")}, verified, before)

    def spot(kind, key):
        item = dict(verified[kind][key])
        content_id = item.pop("contentId")
        common = tour_common(content_id) if content_id else {"addr1": item["address"], "mapx": item["lng"], "mapy": item["lat"]}  # a place the tourism office does not list
        item.pop("contentTypeId")
        item.pop("region")
        item.pop("aliases", None)
        photo_alt = item.pop("photoAlt", None)
        item |= {"id": key, "address": common["addr1"], "lng": float(common["mapx"]), "lat": float(common["mapy"]), "checkedAt": verified["checkedAt"]}
        if photo_alt:
            url, kogl = tour_photo(content_id)
            extension = url.rsplit(".", 1)[-1].lower()
            item["photo"] = {"src": f"photos/{key}.{extension}", "alt": photo_alt, "kogl": kogl}
            save_photo(url, ROOT / item["photo"]["src"])
        return item

    places = {key: spot("places", key) for key in verified["places"]}
    stays = {key: spot("stays", key) for key in verified["stays"]}
    origins = verified["origins"]
    points = {**{home["id"]: home for home in origins}, **places, **stays}
    at = lambda key: (points[key]["lng"], points[key]["lat"])
    drives, roads = {}, {}
    for region in verified["regions"]:
        stops = {key for kind in ("places", "stays") for key, item in verified[kind].items() if item["region"] == region["id"]}
        keys = [*(home["id"] for home in origins), *sorted(stops)]
        table = drive_table([at(key) for key in keys])
        drives |= {f"{a}>{b}": table[i][j] for i, a in enumerate(keys) for j, b in enumerate(keys) if a != b}
        region |= {axis: sum(points[key][axis] for key in stops) / len(stops) for axis in ("lng", "lat")}
        facts = Facts(places, stays, drives, origins, None)
        for concept in (with_choices(c, verified["places"], verified["stays"], drives) for c in verified["concepts"] if c["region"] == region["id"]):
            for first, stay, day2 in itertools.product(concept["first"], concept["stays"], concept["day2"]):
                if day2 not in first and route_works(first, stay, day2, facts):
                    for a, b in legs(first, [stay], day2):
                        roads.setdefault(f"{a}>{b}", drive_route([at(a), at(b)]))
    (ROOT / "data/drives.json").write_text(json.dumps({"drives": drives, "roads": roads}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    (ROOT / "data/names.json").write_text(json.dumps({region["name"]: tour_names(region["districts"]) for region in verified["regions"]}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    save({
        "credits": ["출처: GenRank.com", "한국관광공사 TourAPI", "이동 거리, 시간과 경로: OSRM, © OpenStreetMap contributors"],
        "rateNight": verified["rateNight"], "origins": origins, "regions": verified["regions"], "places": places, "stays": stays,
    }, verified, before)


if __name__ == "__main__":
    main()
