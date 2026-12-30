"""Merge facts checked page by page (data/verified.json) with API data into data/plans.json, and save the photos."""
import json, re

from api import ROOT, drive_minutes, drive_route, genrank, save_photo, tour_common, tour_photo

WEEKS = ["2026-12-06", "2026-12-13", "2026-12-20", "2026-12-27"]
CATEGORIES = ["places-travel", "places-cultural", "places-entertainment", "places-sports", "places-cities"]
GENERAL = {"places-best-general", "places-best-general-2", "shopping-best-general-4"}
NOT_DOMESTIC_TRIP = re.compile("세계 최고|세계에서|해외|나라|살기 좋은|공연장|신혼여행")


def norm(text):
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def load_answers():
    """Return (week, is_family_question, normalized text, normalized entity names) for every usable answer."""
    questions = {}
    for category in CATEGORIES:
        for q in genrank(f"/categories/{category}/questions")["questions"]:
            if q["status"] == "active" and not NOT_DOMESTIC_TRIP.search(q["text"]):
                questions[q["slug"]] = q["text"]
    for q in genrank("/categories/places/questions")["questions"]:
        if q["slug"] in GENERAL:
            questions[q["slug"]] = q["text"]
    answers, used = [], 0
    for slug, text in questions.items():
        try:
            results = [genrank(f"/questions/{slug}/results", week=week) for week in WEEKS]
        except RuntimeError as error:
            if "WEEK_NOT_MEASURED" not in str(error):
                raise
            continue  # a question missing any week would make places look rare
        used += 1
        family = bool(re.search("가족|아이", text)) or slug.startswith("entertainment")
        for week, result in zip(WEEKS, results):
            for r in result["responses"]:
                if r["status"] == "ok":
                    answers.append((week, family, norm(r["response_text"] or ""), {norm(e["name"]) for e in r["entities"]}))
    return answers, used


def weeks_mentioned(answers, aliases):
    """Loose match (any substring), so a rare place is never undercounted."""
    return len({week for week, _, text, names in answers if any(a in text or any(a in n for n in names) for a in aliases)})


def weeks_recommended(answers, aliases):
    """Strict match (exact name, family questions only), so a repeated place is never overcounted."""
    return len({week for week, family, _, names in answers if family and names & set(aliases)})


def main():
    verified = json.loads((ROOT / "data/verified.json").read_text(encoding="utf-8"))
    answers, used = load_answers()

    def spot(kind, key):
        item = dict(verified[kind][key])
        content_id = item.pop("contentId")
        common = tour_common(content_id)
        item.pop("contentTypeId")
        aliases = item.pop("aliases", None)
        photo_alt = item.pop("photoAlt", None)
        item |= {"id": key, "address": common["addr1"], "lng": float(common["mapx"]), "lat": float(common["mapy"]), "checkedAt": verified["checkedAt"]}
        if aliases:
            item["weeksSeen"] = weeks_mentioned(answers, aliases)
        if photo_alt:
            url, kogl = tour_photo(content_id)
            extension = url.rsplit(".", 1)[-1].lower()
            item["photo"] = {"src": f"photos/{key}.{extension}", "alt": photo_alt, "kogl": kogl}
            save_photo(url, ROOT / item["photo"]["src"])
        return item

    plans = []
    for plan in verified["plans"]:
        main_spot, day2 = spot("places", plan["main"]), spot("places", plan["day2"])
        stays = [spot("stays", key) for key in plan["stays"]]
        minutes = drive_minutes([(s["lng"], s["lat"]) for s in [main_spot, *stays, day2]])
        for i, stay in enumerate(stays, 1):
            stay |= {"minutesFromMain": minutes[0][i], "minutesToDay2": minutes[i][-1]}
            stay["route"] = drive_route([(s["lng"], s["lat"]) for s in (main_spot, stay, day2)])
        plans.append({"id": plan["main"], "main": main_spot, "stays": stays, "day2": day2})

    repeated = [{"name": r["name"], "weeksSeen": weeks_recommended(answers, r["aliases"])} for r in verified["repeated"]]
    output = {
        "credits": ["출처: GenRank.com", "한국관광공사 TourAPI", "이동 시간과 경로: OSRM, © OpenStreetMap contributors"],
        "weeks": WEEKS, "questions": used, "answers": len(answers),
        "exampleChildAges": verified["exampleChildAges"], "repeated": repeated, "plans": plans,
    }
    (ROOT / "data/plans.json").write_text(json.dumps(output, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(plans)} plans, {len(repeated)} repeated places, {used} questions, {len(answers)} answers")


if __name__ == "__main__":
    main()
