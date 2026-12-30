"""Write index.html, one page per plan and sitemap.xml from data/plans.json and template.html. Run alone after a wording change: python3 pages.py"""
import datetime, html, json, pathlib, re, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent
SITE = "https://skyoo2003.github.io/one-night-travel/"
NAME = "뻔한 데 말고, 하룻밤"
esc = html.escape


def quote(text):
    return urllib.parse.quote(text, safe="")


def date(iso, year=True):
    y, m, d = map(int, iso.split("-"))
    return (f"{y}년 " if year else "") + f"{m}월 {d}일"


def region(address):
    province, city = address.split()[:2]
    short = re.sub("(?<=..)[시군구]$", "", city)  # 중구 keeps its 구
    return short if province == "경기도" else f"{province[:2]} {short}"


def neighbourhood(address):
    """The city with its dong, myeon or gu: the area to look for a meal in."""
    _, city, rest = address.split(maxsplit=2)
    part = re.search(r"\(([가-힣]+\d*[동가])\d*[가]?\)", rest) or re.match(r"([가-힣]+[읍면동구])\b", rest)
    return f"{city} {part[1]}" if part else city


def out(href, text, css="text-link"):
    return f'<a class="{css}" href="{esc(href)}" target="_blank" rel="noopener">{esc(text)}<span class="sr"> (새 창)</span></a>'


def facts(rows):
    return "<dl>" + "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in rows if value) + "</dl>"


def drive_text(drive):
    km = f"{drive['km']:.0f}" if drive["km"] >= 10 else f"{drive['km']:g}"
    time = "10분 안쪽" if drive["minutes"] < 10 else f"약 {drive['minutes']}분"
    return f"차로 <b>{km}km</b>, 막히지 않으면 <b>{time}</b>"


def map_point(place):
    return f"{quote(place['name'])},{place['lat']},{place['lng']}"


def photo(spot):
    if "photo" in spot:
        p = spot["photo"]
        return f'<figure class="photo"><img src="{p["src"]}" alt="{esc(p["alt"])}" decoding="async"><figcaption>사진: 한국관광공사, 공공누리 제{p["kogl"]}유형</figcaption></figure>'
    link = out(spot["photoPage"], "숙소 사진 보러 가기") if "photoPage" in spot else ""
    return f'<p class="no-photo">이 화면에 실을 수 있는 사진이 없습니다.{link}</p>'


def booking(place):
    text = esc(place["booking"])
    return f'{text} {out(place["bookingUrl"], "예약 페이지")}' if "bookingUrl" in place else text


def age_text(place):
    unknown = "나이 조건 확인 못 함" if place["minMonths"] is None else ""
    return ". ".join(filter(None, [unknown, esc(place["age"])]))


def fun_text(place):
    return f"만 {place['funFrom']}세쯤부터" if place["funFrom"] else "아기부터"


def glance(plan, data):
    """Price, ages and bookings, shown at the top of the plan."""
    main, day2, stays = plan["main"], plan["day2"], plan["stays"]
    night = f"{date(data['rateNight'], year=False)}(토) 4명"
    prices = [s["price"] for s in stays if s["vacant"]]
    limits = [spot["minMonths"] for spot in (main, day2)]
    entry = []
    if any(limits):
        entry.append(f"만 {max(filter(None, limits)) // 12}세부터")
    if None in limits:
        entry.append("안내를 찾지 못한 곳 있음")
    ahead = [esc(spot["name"]) for spot in (main, day2) if spot["bookAhead"]]
    away = dict.fromkeys(region(s["address"]) for s in stays if region(s["address"]) != region(main["address"]))
    rows = facts([
        ("숙박", f"{night} {min(prices):,}원부터" if prices else f"{night} 요금 확인 못 함"),
        ("숙소 위치", ", ".join(away)),
        ("이용 나이", ". ".join(entry) or "제한 없음"),
        ("즐길 나이", f"첫날 {fun_text(main)}, 둘째 날 {fun_text(day2)}"),
        ("미리 예약", ", ".join(ahead) or "필요하다는 안내 없음"),
    ])
    return f'<div class="glance">{rows}</div>'


def seen(place, data):
    if not place["answersSeen"]:
        return f"여행지 질문 {data['questions']}개의 답변에 나오지 않은 곳"
    links = "".join(f'<li>{out("https://www.genrank.com/ko-kr/q/" + q["slug"], q["text"])}</li>' for q in place["seenIn"])
    return (f"{data['answers']:,}편 중 {place['answersSeen']}편에 나옴"
            f'<details><summary>어떤 질문에 나왔나</summary><ul>{links}</ul>'
            f"<p>4주 중 {place['weeksSeen']}주에 나왔습니다. 장소의 품질이나 인기 순위가 아닙니다. GenRank 페이지는 가장 최근 주를 보여 주어 숫자가 다를 수 있습니다.</p></details>")


def with_phone_links(text):
    return re.sub(r"\d{3}-\d{3,4}-\d{4}", lambda m: f'<a href="tel:{m[0]}">{m[0]}</a>', esc(text))


def place_card(label, place, data):
    return f'''<li class="sign sight">
<p class="sign-label">{label}</p>
<h3>{esc(place["name"])}</h3>
<p class="address">{esc(place["address"])}</p>
{photo(place)}
<p class="do">{esc(place["do"])}</p>
{facts([
    ("머무는 시간", esc(place["spend"])), ("이용 나이", age_text(place)), ("즐길 나이", f"{fun_text(place)}(직접 판단)"), ("쉬는 날", esc(place["closed"])), ("예약", booking(place)),
    ("주의할 점", with_phone_links(place["tip"])), ("AI 답변", seen(place, data)), ("확인한 날", date(place["checkedAt"])),
])}
<p class="links">{out(place["sources"][0], "운영 안내 보기")}{out(f"https://map.kakao.com/link/map/{map_point(place)}", "지도에서 보기")}{out("https://map.kakao.com/link/search/" + quote(neighbourhood(place["address"]) + " 식당"), "근처 식당 찾기")}</p>
</li>'''


def stay_card(i, stay, data):
    night = f"{date(data['rateNight'], year=False)}(토) 4명"
    rate = f"{night} 기준 {esc(stay['rate'])}" if stay["rate"] else f"{night} 요금 확인 못 함"
    return f'''<div class="stay-detail for-{i}">
<h3 class="sr">{esc(stay["name"])}</h3>
<p class="address">{esc(stay["address"])}</p>
{photo(stay)}
{facts([
    ("방", f"{esc(stay['room'])} (기준 {stay['base']}명, 최대 {stay['max']}명)"), ("요금", rate),
    ("주의할 점", esc(stay["note"])), ("확인한 날", date(stay["checkedAt"])),
])}
{out(stay["link"], "요금과 빈방 확인하기" if stay["linkShowsRates"] else "숙소 안내 보기", "button")}
<p class="links">{out(f"https://map.kakao.com/link/map/{map_point(stay)}", "지도에서 보기")}</p>
</div>'''


def drive_row(legs):
    """One line per stay; the checked stay decides which one shows."""
    return '<li class="drive">' + "".join(
        f'<p class="for-{i}">{drive_text(drive)} {out(f"https://map.kakao.com/link/from/{map_point(a)}/to/{map_point(b)}", "카카오맵 길찾기")}</p>'
        for i, (a, b, drive) in enumerate(legs)) + "</li>"


def spare_card(plan):
    spare = plan["spare"]
    near, drive = min((("첫날", spare["fromMain"]), ("둘째 날", spare["fromDay2"])), key=lambda pair: pair[1]["minutes"])
    return f'''<aside class="spare" id="spare">
<h3>비가 오거나 시간이 남으면 <strong>{esc(spare["name"])}</strong></h3>
<p>{esc(spare["do"])} 실내이고, {near} 장소에서 {drive_text(drive)}입니다.</p>
{facts([("머무는 시간", esc(spare["spend"])), ("이용 나이", age_text(spare)), ("쉬는 날", esc(spare["closed"])), ("예약", booking(spare)), ("주의할 점", with_phone_links(spare["tip"]))])}
<p class="links">{out(spare["sources"][0], "운영 안내 보기")}{out(f"https://map.kakao.com/link/map/{map_point(spare)}", "지도에서 보기")}</p>
</aside>'''


def plan_body(plan, data):
    plans, main, day2, stays = data["plans"], plan["main"], plan["day2"], plan["stays"]
    n = plans.index(plan)
    choices = "".join(f'<label class="choice"><input type="radio" name="stay" class="stay-{i}" value="{s["id"]}"{" checked" if i == 0 else ""}><span>{esc(s["name"])}</span></label>' for i, s in enumerate(stays))
    return f'''<div class="wrap plan-body" id="plan-body" data-plan="{plan["id"]}">
<div class="plan-top">
<div class="plan-head">
<p class="exit-tab">출구 {n + 1}</p>
<h2 id="plan-title" tabindex="-1"><span class="from"><strong>{esc(region(main["address"]))}</strong> 쪽으로</span> 하룻밤</h2>
<p class="basis">토요일에 떠나 일요일에 돌아오는 1박입니다. 차로 다니는 4인 가족에 맞췄습니다.</p>
<p class="from-home" id="from-home" hidden></p>
{glance(plan, data)}
<button class="button line needs-js" id="share" type="button">이 계획 보내기</button>
</div>
<figure class="map-figure needs-js">
<div class="map plan-map" id="plan-map" role="img"></div>
<figcaption>위치와 거리를 보는 약도입니다. 길: © OpenStreetMap contributors. 경계: 통계청 SGIS, vuski/admdongkor</figcaption>
</figure>
<nav class="pager" aria-label="계획 넘기기">
<a id="prev" class="button line" href="{plans[n - 1]["id"]}.html">이전</a>
<span id="count" role="status">{n + 1} / {len(plans)}</span>
<a id="next" class="button" href="{plans[(n + 1) % len(plans)]["id"]}.html">다른 계획 보기</a>
</nav>
</div>
<div class="days">
<ol class="route">
{place_card("첫날", main, data)}
{drive_row([(main, s, s["fromMain"]) for s in stays])}
<li class="sign lodging">
<fieldset><legend class="sign-label">하룻밤, 둘 중 한 곳</legend><div class="choices">{choices}</div></fieldset>
{"".join(stay_card(i, s, data) for i, s in enumerate(stays))}
</li>
{drive_row([(s, day2, s["toDay2"]) for s in stays])}
{place_card("둘째 날", day2, data)}
</ol>
{spare_card(plan) if "spare" in plan else ""}
</div>
</div>'''


def counts(data):
    """The two ranges the list of repeated places compares."""
    struck = [r["answersSeen"] for r in data["repeated"]]
    kept = [spot["answersSeen"] for p in data["plans"] for spot in (p["main"], p["day2"])]
    return min(struck), max(struck), min(kept), max(kept)


def credit(data):
    return f'<a href="https://www.genrank.com/">출처: GenRank.com</a>, {date(data["weeks"][-1])}까지 {len(data["weeks"])}주'


def weekly_row(row, weeks):
    cells = "".join(f'<span style="--week:{i}"><span class="sr">{date(week)} {asked}편 중 </span>{seen}<span class="sr">편</span></span>'
                    for i, (week, seen, asked) in enumerate(zip(weeks, row["seen"], row["asked"])))
    return f'''<li><p class="question">{out("https://www.genrank.com/ko-kr/q/" + row["slug"], row["text"], "")}</p><p class="total">{sum(row["asked"])}편 중 {sum(row["seen"])}편</p>
<p class="answer"><s>{esc(row["place"])}</s></p><p class="cells">{cells}</p></li>'''


def opening(data):
    first = data["plans"][0]
    dates = "".join(f"<span>{int(week[5:7])}/{int(week[8:])}</span>" for week in data["weeks"])
    rows = "".join(weekly_row(row, data["weeks"]) for row in data["weekly"])
    return f'''<header class="opening">
{{{{theme}}}}
<svg class="road" viewBox="0 0 1200 420" preserveAspectRatio="none" aria-hidden="true">
<path d="M330 420 570 0h40l170 420z" fill="#26292d"/>
<path d="M640 420C660 250 760 120 1200 60v70C900 170 860 280 900 420z" fill="#2f3337"/>
<path d="M330 420 570 0M900 420C860 280 900 170 1200 130" fill="none" stroke="#ffd400" stroke-width="5"/>
<path d="M556 420 589 0" fill="none" stroke="#e9ecee" stroke-width="7" stroke-dasharray="70 46"/>
</svg>
<div class="wrap">
<h1>뻔한 데 말고, <span>하룻밤</span></h1>
<p class="lead"><b>차로 가는 4인 가족의 수도권 1박.</b> AI가 4주 내내 추천한 {len(data["repeated"])}곳을 빼고 계획 {len(data["plans"])}개를 남겼습니다.</p>
<div class="gantry">
<div class="sign straight">
<div class="weekly-head"><h2>이렇게 물으면 매주 같은 곳</h2><p class="weekly-dates" aria-hidden="true">{dates}</p></div>
<ul class="weekly">{rows}</ul>
<p class="source">같은 곳이 자주 나온 질문 {len(data["weekly"])}개입니다. AI가 그곳을 장소로 꼽은 답변을 셌습니다. {credit(data)}</p>
</div>
<div class="exit">
<p class="exit-tab">대신 나가는 곳</p>
<div class="exit-panel">
<div class="choose needs-js">{{{{choose}}}}</div>
<p class="exit-region"><span id="exit-region">{esc(region(first["main"]["address"]))}</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19 18 6M8 5h11v11"/></svg></p>
<p class="exit-name" id="exit-name">{esc(first["main"]["name"])}</p>
<p id="exit-rest">{esc(first["stays"][0]["name"])}에서 자고, 다음 날 {esc(first["day2"]["name"])}</p>
<a class="button dark" href="#plan">이 계획 보기</a>
</div>
</div>
</div>
</div>
</header>'''


def news(data):
    """What the answers leave out, beside what we checked, and what changed since last week."""
    unsaid, changes, week = data["unsaid"], data["changes"], data["weeks"][-1]
    spots = [spot for p in data["plans"] for spot in (p["main"], p["day2"])]
    limits = sorted(spot["minMonths"] // 12 for spot in spots if spot["minMonths"])
    closed = sum(bool(spot["closedWeekdays"]) for spot in spots)
    squares = '<i class="on"></i>' * unsaid["age"] + "<i></i>" * (unsaid["answers"] - unsaid["age"])
    next_count = (datetime.date.fromisoformat(week) + datetime.timedelta(days=8)).isoformat()

    def names(places, none):
        return f'<ul>{"".join(f"<li>{esc(name)}</li>" for name in places)}</ul>' if places else f"<p>{none}</p>"
    return f'''<section class="news" aria-labelledby="unsaid-title">
<div class="wrap">
<div class="unsaid">
<h2 id="unsaid-title">아이와 갈 곳을 물어도 나이를 숫자로 적은 답은 <strong>{unsaid["answers"]}편 중 {unsaid["age"]}편</strong></h2>
<p class="squares" aria-hidden="true">{squares}</p>
<p>휴관, 휴무 같은 말이 나온 답은 {unsaid["closed"]}편입니다. 그래서 계획에 넣은 {len(spots)}곳은 직접 찾아봤습니다. <b>{len(limits)}곳은 만 {limits[0]}~{limits[-1]}세부터</b>이고, <b>{closed}곳은 매주 하루 쉽니다.</b> 찾지 못한 것은 못 찾았다고 적었습니다.</p>
<p class="basis">'가족'이나 '아이'가 든 질문 {unsaid["questions"]}개의 답변입니다. 무료 나이나 추천 나이만 적은 답도 셌고, 휴무일을 확인하라는 말만 한 답도 셌습니다. {credit(data)}</p>
</div>
<div class="changes">
<h2 id="changes-title">이번 주 달라진 곳</h2>
<h3>새로 4주 내내 나온 곳</h3>
{names(changes["new"], "없습니다.")}
<h3>빠진 곳</h3>
{names(changes["gone"], "없습니다.")}
<p class="basis">{date(week)} 측정을 지난주와 견줬습니다. 가족, 아이, 놀이시설 질문의 답변에서 수도권 {data["watched"]}곳만 살핍니다. 빠진 곳은 지난주까지 4주 내내 나오다가 이번 주 답변에 없는 곳입니다.</p>
<p id="fresh" data-week="{week}">매주 월요일에 새 답변으로 다시 셉니다. 다음은 {date(next_count, year=False)}입니다.</p>
</div>
</div>
</section>'''


def repeated(data):
    """Every place taken off the plans."""
    low, high, kept_low, kept_high = counts(data)
    names = "".join(f'<li><s>{esc(r["name"])}</s> <small>{r["answersSeen"]}<span class="sr">편</span></small></li>' for r in data["repeated"])
    return f'''<section class="everywhere" aria-labelledby="everywhere-title">
<div class="wrap">
<div class="sign straight">
<h2 id="everywhere-title">AI가 4주 내내 추천한 {len(data["repeated"])}곳</h2>
<ul class="repeated">{names}</ul>
<p class="fact">뺀 곳은 {low}~{high}편, 남긴 곳은 {kept_low}~{kept_high}편</p>
<p class="source">숫자는 AI 답변 {data["answers"]:,}편 중 이름이 나온 편수이고, 인기 순위가 아닙니다. {credit(data)}</p>
</div>
</div>
</section>'''


BRAND = f'''<header class="brand">
{{{{theme}}}}
<div class="wrap"><p><a href="./">{NAME}</a></p><p>AI가 4주 내내 추천한 곳을 뺀 수도권 가족 1박</p></div>
</header>'''


def exits(data, current):
    mark = ' aria-current="true"'
    return "".join(
        f'<li data-plan="{p["id"]}"><a href="{p["id"]}.html"{mark if p is current else ""}><span class="number">{i}</span><strong>{esc(region(p["main"]["address"]))}</strong><span>{esc(p["main"]["name"])}</span><span class="home"></span></a></li>'
        for i, p in enumerate(data["plans"], 1))


def render(data, plan=None):
    """One full page: the opening with the first plan, or the page of a single plan."""
    shown = plan or data["plans"][0]
    if plan:
        spots = f"{plan['main']['name']}, {plan['day2']['name']}"
        title = f"{region(plan['main']['address'])} 하룻밤: {spots} | {NAME}"
        description = f"아이와 차로 가는 1박 계획입니다. 첫날 {plan['main']['name']}, 숙소는 {plan['stays'][0]['name']} 또는 {plan['stays'][1]['name']}, 둘째 날 {plan['day2']['name']}입니다."
    else:
        title = f"{NAME} | 아이와 가는 수도권 1박 계획"
        description = f"AI가 4주 내내 추천한 {len(data['repeated'])}곳을 뺀 수도권 가족 1박 계획 {len(data['plans'])}개입니다. 할 일, 이용 나이, 숙소 2곳, 이동 거리가 들어 있습니다."
    url = SITE + (f"{plan['id']}.html" if plan else "")
    linked = {"@context": "https://schema.org", "@type": "WebPage" if plan else "WebApplication", "name": title if plan else NAME, "url": url, "inLanguage": "ko", "isAccessibleForFree": True, "description": description}
    if not plan:
        linked |= {"applicationCategory": "TravelApplication", "operatingSystem": "Web"}
    values = {
        "image": f"og/{plan['id']}.png" if plan else "og.png", "imageRegion": esc(region(shown["main"]["address"])),
        "title": esc(title), "description": esc(description), "url": url, "linked": json.dumps(linked, ensure_ascii=False).replace("<", "\\u003c"),
        "header": BRAND if plan else opening(data) + "\n\n" + news(data), "body": plan_body(shown, data), "exits": exits(data, shown), "repeated": "" if plan else repeated(data),
        "origins": "".join(f'<option value="{o["id"]}">{esc(o["name"])}</option>' for o in data["origins"]),
        "weeks": f"기준 주간은 {', '.join(date(w) for w in data['weeks'])}입니다. 여행지 질문 {data['questions']}개에 AI가 답한 {data['answers']:,}편을 셌습니다.",
    }
    template = (ROOT / "template.html").read_text(encoding="utf-8")
    theme = re.search(r"<!-- theme -->\n(.*?)<!-- /theme -->\n", template, re.S)
    choose = re.search(r'<section class="choose.*?<div class="wrap">\n(.*?)  </div>\n</section>\n', template, re.S)
    page = template.replace(theme[0], "")
    if not plan:
        page = page.replace(choose[0], "")  # the first screen has it on the exit sign
    values["header"] = values["header"].replace("{{theme}}", theme[1].strip()).replace("{{choose}}", choose[1].strip().replace("{{origins}}", values["origins"]))
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], page)


def write(data):
    names = {"index.html": None, **{f"{p['id']}.html": p for p in data["plans"]}}
    for old in ROOT.glob("*.html"):
        if old.name not in names and old.name != "template.html":
            old.unlink()  # the page of a plan that is gone
    for name, plan in names.items():
        (ROOT / name).write_text(render(data, plan), encoding="utf-8")
    checked = max(data["weeks"][-1], *(p["main"]["checkedAt"] for p in data["plans"]))
    urls = "".join(f"<url><loc>{SITE}{'' if name == 'index.html' else name}</loc><lastmod>{checked}</lastmod></url>\n" for name in names)
    (ROOT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n', encoding="utf-8")


if __name__ == "__main__":
    write(json.loads((ROOT / "data/plans.json").read_text(encoding="utf-8")))
