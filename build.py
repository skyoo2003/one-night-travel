"""Merge facts checked page by page (data/verified.json) with API data into data/plans.json, save the photos, and write the pages."""
import collections, json, re

import pages
from api import ROOT, drive_route, drive_table, genrank, save_photo, tour_common, tour_photo

WEEKS = ["2026-12-06", "2026-12-13", "2026-12-20", "2026-12-27"]
CATEGORIES = ["places-travel", "places-cultural", "places-entertainment", "places-sports", "places-cities"]
GENERAL = {"places-best-general", "places-best-general-2", "shopping-best-general-4"}
NOT_DOMESTIC_TRIP = re.compile("세계 최고|세계에서|해외|나라|살기 좋은|공연장|신혼여행")


def norm(text):
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def load_answers():
    """Return (week, question slug, is_family_question, normalized text, normalized entity names) for every usable answer, and the questions used."""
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
        try:
            results = [genrank(f"/questions/{slug}/results", week=week) for week in WEEKS]
        except RuntimeError as error:
            if "WEEK_NOT_MEASURED" not in str(error):
                raise
            continue  # a question missing any week would make places look rare
        used[slug] = text
        family = bool(re.search("가족|아이", text)) or slug.startswith("entertainment")
        for week, result in zip(WEEKS, results):
            for r in result["responses"]:
                if r["status"] == "ok":
                    answers.append((week, slug, family, norm(r["response_text"] or ""), {norm(e["name"]) for e in r["entities"]}))
    return answers, used


def mentions(answers, aliases):
    """Loose match (any substring), so a rare place is never undercounted. One (week, question slug) per answer."""
    return [(week, slug) for week, slug, _, text, names in answers if any(a in text or any(a in n for n in names) for a in aliases)]


def weeks_recommended(answers, aliases):
    """Strict match (exact name, family questions only), so a repeated place is never overcounted."""
    return len({week for week, _, family, _, names in answers if family and names & set(aliases)})


def weekly(answers, slug, repeated):
    """The repeated place this question's answers name most, with how many answers named it and how many there were, week by week."""
    by_week = [[names for w, s, _, _, names in answers if (w, s) == (week, slug)] for week in WEEKS]
    seen = {r["name"]: [sum(bool(names & set(r["aliases"])) for names in week) for week in by_week] for r in repeated}
    place = max(seen, key=lambda name: sum(seen[name]))
    return {"place": place, "seen": seen[place], "asked": [len(week) for week in by_week]}


def main():
    verified = json.loads((ROOT / "data/verified.json").read_text(encoding="utf-8"))
    answers, used = load_answers()

    def spot(kind, key, with_photo=True):
        item = dict(verified[kind][key])
        content_id = item.pop("contentId")
        common = tour_common(content_id)
        item.pop("contentTypeId")
        aliases = item.pop("aliases", None)
        photo_alt = item.pop("photoAlt", None)
        item |= {"id": key, "address": common["addr1"], "lng": float(common["mapx"]), "lat": float(common["mapy"]), "checkedAt": verified["checkedAt"]}
        if aliases:
            found = mentions(answers, aliases)
            by_question = collections.Counter(slug for _, slug in found)
            item |= {"weeksSeen": len({week for week, _ in found}), "answersSeen": len(found),
                     "seenIn": [{"slug": slug, "text": used[slug]} for slug, _ in by_question.most_common(3)]}
        if photo_alt and with_photo:
            url, kogl = tour_photo(content_id)
            extension = url.rsplit(".", 1)[-1].lower()
            item["photo"] = {"src": f"photos/{key}.{extension}", "alt": photo_alt, "kogl": kogl}
            save_photo(url, ROOT / item["photo"]["src"])
        return item

    def at(place):
        return place["lng"], place["lat"]

    plans = []
    for plan in verified["plans"]:
        main_spot, day2 = spot("places", plan["main"]), spot("places", plan["day2"])
        stays = [spot("stays", key) for key in plan["stays"]]
        spare = spot("places", plan["spare"], with_photo=False) if "spare" in plan else None
        drives = drive_table([at(s) for s in [main_spot, *stays, day2, *([spare] if spare else [])]])
        for i, stay in enumerate(stays, 1):
            stay |= {"fromMain": drives[0][i], "toDay2": drives[i][3], "route": drive_route([at(s) for s in (main_spot, stay, day2)])}
        plans.append({"id": plan["main"], "main": main_spot, "stays": stays, "day2": day2})
        if spare:
            spare |= {"fromMain": drives[0][4], "fromDay2": drives[3][4]}
            plans[-1]["spare"] = spare

    origins = verified["origins"]
    from_home = drive_table([at(p) for p in [*origins, *(plan["main"] for plan in plans)]])
    for j, plan in enumerate(plans, len(origins)):
        plan["fromHome"] = {origin["id"]: from_home[i][j] for i, origin in enumerate(origins)}

    repeated = [{"name": r["name"], "weeksSeen": weeks_recommended(answers, r["aliases"]), "answersSeen": len(mentions(answers, r["aliases"]))}
                for r in verified["repeated"]]
    output = {
        "credits": ["출처: GenRank.com", "한국관광공사 TourAPI", "이동 거리, 시간과 경로: OSRM, © OpenStreetMap contributors"],
        "weeks": WEEKS, "questions": len(used), "answers": len(answers), "rateNight": verified["rateNight"],
        "origins": origins, "weekly": [{"slug": slug, "text": used[slug], **weekly(answers, slug, verified["repeated"])} for slug in verified["weekly"]],
        "repeated": repeated, "plans": plans,
    }
    (ROOT / "data/plans.json").write_text(json.dumps(output, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    pages.write(output)
    print(f"{len(plans)} plans, {len(repeated)} repeated places, {len(used)} questions, {len(answers)} answers")


if __name__ == "__main__":
    main()
