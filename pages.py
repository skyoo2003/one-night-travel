"""Write index.html, one page per concept, one per plan ever sent and sitemap.xml from data/plans.json and template.html. Run alone after a wording change: python3 pages.py"""
import datetime, html, json, pathlib, re, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent
SITE = "https://skyoo2003.github.io/one-night-travel/"
NAME = "뻔한 데 말고, 하룻밤"
esc = html.escape
# Addresses of the first version. They lead to the region that took their place, or to the first screen.
MOVED = {"sheep": "yangpyeong", "italy": "gapyeong", "sinbi": "gapyeong", "zoorarium": "paju", "changgyeong": "seoul", "maritime": "incheon",
         "osanbird": "", "zoozoo": "", "baekje": "", "seoullife": "", "jobworld": "", "njp": ""}


def quote(text):
    return urllib.parse.quote(text, safe="")


def date(iso, year=True):
    y, m, d = map(int, iso.split("-"))
    return (f"{y}년 " if year else "") + f"{m}월 {d}일"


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
    return f'<p class="no-photo">쓸 수 있는 공개 사진이 없어요.{link}</p>'


def booking(place):
    text = esc(place["booking"])
    return f'{text} {out(place["bookingUrl"], "예약 페이지")}' if "bookingUrl" in place else text


def age_text(place):
    unknown = "나이 안내를 찾지 못했어요" if place["minMonths"] is None else ""
    return ". ".join(filter(None, [unknown, esc(place["age"])]))


def fun_text(place):
    return f"만 {place['funFrom']}세쯤부터" if place["funFrom"] else "아기부터"


def spots_of(plan, data):
    return [data["places"][key] for key in (*plan["first"], plan["day2"])]


def stays_of(plan, data):
    return [data["stays"][key] for key in plan["stays"]]


def glance(plan, data):
    """Price, ages and bookings, beside the map."""
    spots, stays = spots_of(plan, data), stays_of(plan, data)
    night = f"{date(data['rateNight'], year=False)}(토) 4명"
    prices = [s["price"] for s in stays if s["vacant"]]
    limits = [spot["minMonths"] for spot in spots]
    entry = []
    if any(limits):
        entry.append(f"만 {max(filter(None, limits)) // 12}세부터")
    if None in limits:
        entry.append("안내를 찾지 못한 곳이 있어요")
    ahead = [esc(spot["name"]) for spot in spots if spot["bookAhead"]]
    rows = facts([
        ("숙박", f"{night} {min(prices):,}원부터" if prices else f"{night} 요금을 확인하지 못했어요"),
        ("이용 나이", ". ".join(entry) or "제한 없음"),
        ("즐길 나이", ", ".join(f"{esc(spot['name'])} {fun_text(spot)}" for spot in spots)),
        ("미리 예약", ", ".join(ahead) or "따로 안내가 없어요"),
    ])
    return f'<div class="glance">{rows}</div>'


def evidence(place, data):
    """Where the facts come from. Folded, because the reasons to go come first."""
    if place["answersSeen"]:
        links = "".join(f'<li>{out("https://www.genrank.com/ko-kr/q/" + q["slug"], q["text"])}</li>' for q in place["seenIn"])
        seen = (f"<p>AI 답변 {data['answers']:,}개 중 {place['answersSeen']}개, 4주 중 {place['weeksSeen']}주에 나왔어요. 인기나 품질 순위는 아니에요. "
                f"GenRank 페이지는 가장 최근 주만 보여 줘서 숫자가 다를 수 있어요.</p><ul>{links}</ul>")
    else:
        seen = f"<p>여행지 질문 {data['questions']}개에 AI가 답한 {data['answers']:,}개에는 나오지 않은 곳이에요.</p>"
    sources = "".join(f"<li>{out(url, url.split('/')[2])}</li>" for url in place["sources"])
    return f"<details><summary>AI 답변과 확인한 자료</summary>{seen}<p>{date(place['checkedAt'])}에 확인한 자료예요.</p><ul>{sources}</ul></details>"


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
    ("주의할 점", with_phone_links(place["tip"])),
])}
{evidence(place, data)}
<p class="links">{out(place["sources"][0], "운영 안내 보기")}{out(f"https://map.kakao.com/link/map/{map_point(place)}", "지도에서 보기")}{out("https://map.kakao.com/link/search/" + quote(neighbourhood(place["address"]) + " 식당"), "근처 식당 찾기")}</p>
</li>'''


def stay_card(i, stay, data):
    night = f"{date(data['rateNight'], year=False)}(토) 4명"
    rate = f"{night} 기준 {esc(stay['rate'])}" if stay["rate"] else f"{night} 요금을 확인하지 못했어요"
    return f'''<div class="stay-detail for-{i}">
<h3 class="sr">{esc(stay["name"])}</h3>
<p class="address">{esc(stay["address"])}</p>
{photo(stay)}
{facts([
    ("방", f"{esc(stay['room'])} (기준 {stay['base']}명, 최대 {stay['max']}명)"), ("요금", rate),
    ("주의할 점", with_phone_links(stay["note"])), ("확인한 날", date(stay["checkedAt"])),
])}
{out(stay["link"], "요금과 빈방 확인하기" if stay["linkShowsRates"] else "숙소 안내 보기", "button")}
<p class="links">{out(f"https://map.kakao.com/link/map/{map_point(stay)}", "지도에서 보기")}</p>
</div>'''


def way(a, b, drive):
    return f'{drive_text(drive)} {out(f"https://map.kakao.com/link/from/{map_point(a)}/to/{map_point(b)}", "카카오맵 길찾기")}'


def drive_row(legs):
    """One line per stay; the checked stay decides which one shows."""
    return '<li class="drive">' + "".join(f'<p class="for-{i}">{way(*leg)}</p>' for i, leg in enumerate(legs)) + "</li>"


def spare_card(plan, data):
    spare, day, stop = data["places"][plan["spare"]["place"]], plan["spare"]["day"], plan["spare"]["from"]
    return f'''<aside class="spare" id="spare">
<h3>비가 오거나 시간이 남으면 들러 보세요 <strong>{esc(spare["name"])}</strong></h3>
<p>{esc(spare["do"])} 실내라서 날씨 걱정이 없어요. {day}에 가는 {esc(data["places"][stop]["name"])}에서 {drive_text(plan["drives"][f"{stop}>{spare['id']}"])} 거리예요.</p>
{facts([("머무는 시간", esc(spare["spend"])), ("이용 나이", age_text(spare)), ("쉬는 날", esc(spare["closed"])), ("예약", booking(spare)), ("주의할 점", with_phone_links(spare["tip"]))])}
<p class="links">{out(spare["sources"][0], "운영 안내 보기")}{out(f"https://map.kakao.com/link/map/{map_point(spare)}", "지도에서 보기")}</p>
</aside>'''


def timetable(plan, data):
    """Both days, one line per stop. Parts of the day, not minutes: families run late."""
    def lines(steps):
        for step in steps:
            if step["what"] == "lunch":
                text = "<b>점심</b>"
            else:
                place = data["places"][step["place"]]
                text = f'<b>{esc(place["name"])}</b> <span>{esc(place["do"])}</span>'
            yield step["when"] if step["what"] == "visit" else "", text
    saturday, sunday = map(list, map(lines, plan["steps"]))
    if plan["spare"]:
        extra = ("오후" if plan["spare"]["day"] == "첫날" else "", f'<span>시간이 남으면</span> <b>{esc(data["places"][plan["spare"]["place"]]["name"])}</b>')
        rows = saturday if plan["spare"]["day"] == "첫날" else sunday
        rows.insert(next((i for i, (when, _) in enumerate(rows) if when == "저녁"), len(rows)), extra)
    saturday.append(("저녁", f'<b>숙소</b> <span>{" 또는 ".join(esc(s["name"]) for s in stays_of(plan, data))}</span>'))
    sunday.append(("", "<b>집으로</b>"))
    day = lambda title, rows: f'<section><h3>{title}</h3><ol>{"".join(f"<li><i>{when}</i><p>{text}</p></li>" for when, text in rows)}</ol></section>'
    return f'''<div class="timetable">{day("첫날, 토요일", saturday)}{day("둘째 날, 일요일", sunday)}</div>
<p class="basis">첫날 오전 11시에 도착해 다음 날 10시에 숙소를 나서는 일정이에요. 문 여는 시간에 맞춰 짰어요.</p>'''


def instead(plan, data):
    """Which place that AI keeps naming this plan stands in for."""
    answers = {r["name"]: r["answersSeen"] for r in data["repeated"]}.get(plan["insteadOf"])
    if not answers:
        return ""
    return f'<p class="instead"><s>{esc(plan["insteadOf"])}</s>, 최근 4주 동안 AI 답변 {answers}개에 나왔어요. <b>{esc(plan["insteadText"])}</b></p>'


def region_of(plan, data):
    return next(r for r in data["regions"] if r["id"] == plan["region"])


def route(plan, data):
    """Every stop as a card, with the drive between them."""
    first, day2, stays, drives = [data["places"][key] for key in plan["first"]], data["places"][plan["day2"]], stays_of(plan, data), plan["drives"]
    choices = "".join(f'<label class="choice"><input type="radio" name="stay" class="stay-{i}" value="{s["id"]}"{" checked" if i == 0 else ""}><span>{esc(s["name"])}</span></label>' for i, s in enumerate(stays))
    leg = lambda a, b: (a, b, drives[f"{a['id']}>{b['id']}"])
    cards = [place_card("첫날", first[0], data)]
    for a, b in zip(first, first[1:]):
        cards += [f'<li class="drive"><p>{way(*leg(a, b))}</p></li>', place_card("첫날, 이어서", b, data)]
    return f'''<ol class="route">
{"".join(cards)}
{drive_row([leg(first[-1], s) for s in stays])}
<li class="sign lodging">
<fieldset><legend class="sign-label">하룻밤, 둘 중 한 곳</legend><div class="choices">{choices}</div></fieldset>
{"".join(stay_card(i, s, data) for i, s in enumerate(stays))}
</li>
{drive_row([leg(s, day2) for s in stays])}
{place_card("둘째 날", day2, data)}
</ol>'''


def concept_card(plan, data, current=None):
    first = ", ".join(esc(data["places"][key]["name"]) for key in (*plan["first"], plan["day2"]))
    photo = data["places"][plan["first"][0]].get("photo")
    picture = f'<img src="{photo["src"]}" alt="" loading="lazy" decoding="async">' if photo else ""
    mark = ' aria-current="true"' if plan is current else ""
    return f'''<li data-plan="{plan["id"]}"><a href="{plan["id"]}.html"{mark}>{picture}<strong>{esc(plan["title"])}</strong><span>{esc(plan["line"])}</span><small>{first}</small>
{f'<small class="for">{esc(plan["insteadOf"])} 대신</small>' if instead(plan, data) else ""}<small class="home"></small></a></li>'''


def plan_body(plan, data):
    region = region_of(plan, data)
    now = next((p for p in data["plans"] if p["id"] == plan["id"]), None)
    old = ""
    if not now or now["page"] != plan["page"]:
        shown = {key for p in data["plans"] for key in (*p["first"], p["day2"])}
        gone = ", ".join(spot["name"] for spot in spots_of(plan, data) if spot["id"] not in shown)
        old = f'''<p class="old">받으신 계획을 그대로 열었어요. {esc(gone) + ": 이번 주 추천에서는 빠졌어요." if gone else "이번 주 추천은 이 계획과 조금 달라요."}
<a class="text-link" href="{f"{plan['id']}.html" if now else "./"}">이번 주 계획 보기</a></p>'''
    return f'''<article class="wrap story">
{old}
<p class="exit-tab">{esc(region["name"])}</p>
<h1 id="plan-title">{esc(plan["title"])}</h1>
<p class="line">{esc(plan["line"])}</p>
<section class="why"><h2>여기서만 되는 이유</h2><p>{esc(plan["why"])}</p>{out(plan["whySource"], "근거 자료 보기")}</section>
{timetable(plan, data)}
{instead(plan, data)}
{{{{choose}}}}
<button class="button line needs-js" id="share" type="button">이 계획 보내기</button>
</article>
<div class="wrap plan-body" id="plan-body" data-page="{plan["page"]}">
<div class="plan-top">
<figure class="map-figure needs-js">
<div class="map plan-map" id="plan-map" role="img"></div>
<figcaption>번호 순서대로 가요. 위치와 거리를 보는 약도예요. 길: © OpenStreetMap contributors. 경계: 통계청 SGIS, vuski/admdongkor</figcaption>
</figure>
{glance(plan, data)}
</div>
<div class="days">
{route(plan, data)}
{spare_card(plan, data) if plan["spare"] else ""}
</div>
</div>
<section class="wrap concepts"><h2>{esc(region["name"])}의 다른 1박 계획</h2><ul class="concept-list">{"".join(concept_card(p, data) for p in data["plans"] if p["region"] == plan["region"] and p["id"] != plan["id"])}</ul>
<p><a class="text-link" href="./#regions">다른 지역 보기</a></p></section>'''


def counts(data):
    """The two ranges the list of repeated places compares."""
    struck = [r["answersSeen"] for r in data["repeated"]]
    kept = [spot["answersSeen"] for p in data["plans"] for spot in spots_of(p, data)]
    return min(struck), max(struck), min(kept), max(kept)


def credit(data):
    return f'<a href="https://www.genrank.com/">출처: GenRank.com</a>, {date(data["weeks"][-1])}까지 {len(data["weeks"])}주'


def bar(part, whole):
    """How much of the answers, drawn. The same numbers are always written beside it."""
    return f'<span class="bar" aria-hidden="true"><i style="width:{part / whole:.0%}"></i></span>'


def weekly_row(row):
    seen, asked = sum(row["seen"]), sum(row["asked"])
    return f'''<li><p class="question">{out("https://www.genrank.com/ko-kr/q/" + row["slug"], row["text"], "")}</p>
<p class="answer"><s>{esc(row["place"])}</s></p><p class="total">답변 {asked}개 중 {seen}개</p>{bar(seen, asked)}</li>'''


def shown_regions(data):
    return [r for r in data["regions"] if any(p["region"] == r["id"] for p in data["plans"])]


def opening(data):
    rows = "".join(weekly_row(row) for row in data["weekly"])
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
<p class="lead"><b>주말에 어디 갈지 AI에게 물으면 늘 같은 곳만 나오죠.</b> 그런 곳은 빼고, 네 식구가 차로 다녀올 수도권 1박 2일을 모았어요.</p>
<div class="gantry">
<div class="sign straight">
<h2>AI에게 물어보면 4주 내내 같은 답</h2>
<p class="source">여러 AI에게 매주 같은 질문을 하고, 답변에 가장 자주 나온 곳을 세어 봤어요.</p>
<ul class="weekly">{rows}</ul>
<p class="source">{credit(data)}</p>
</div>
<a class="exit" href="#regions">
<span class="exit-tab">출구</span>
<span class="exit-panel"><strong>어느 지역으로 갈까요?</strong><span>{len(shown_regions(data))}개 지역, 계획 {len(data["plans"])}개</span>
<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v15M5 12.5l7 7 7-7"/></svg></span>
</a>
</div>
</div>
</header>'''


def plan_news(data):
    """What this week's data changed in the plans. Nothing on the first build, when there is no last week to compare."""
    if data["planChanges"] is None:
        return ""
    rows = "".join(f'<li><b>{esc(c["title"])}</b> {c["why"]} {c["what"]}.</li>' for c in data["planChanges"])
    saturday, sunday = data["weekend"]
    return f'''<section class="wrap plan-news" id="plan-news"><h2>이번 주에 바뀐 계획</h2>
{f"<ul>{rows}</ul>" if rows else "<p>이번 주는 지난주와 같아요.</p>"}
<p class="basis">{date(saturday, year=False)}과 {date(sunday, year=False)}에 문 여는 곳으로 다시 짰어요.</p></section>
'''


def regions(data):
    """Region first, then its concepts side by side."""
    mine = lambda region: [p for p in data["plans"] if p["region"] == region["id"]]
    signs = "".join(f'<li data-region="{r["id"]}"><a href="#region-{r["id"]}"><strong>{esc(r["name"])}</strong><small><span class="sr">계획 </span>{len(mine(r))}개</small><span>{esc(r["trait"])}</span></a></li>' for r in shown_regions(data))
    blocks = "".join(f'''<section class="region" id="region-{r["id"]}" data-region="{r["id"]}"><h3>{esc(r["name"])} <span>{esc(r["trait"])}</span></h3>
<ul class="concept-list">{"".join(concept_card(p, data) for p in mine(r))}</ul>
<p class="other"><a class="text-link" href="#regions">다른 지역 보기</a></p></section>''' for r in shown_regions(data))
    return f'''<section class="wrap regions" id="regions" aria-labelledby="regions-title">
<h2 id="regions-title">어느 지역으로 갈까요?</h2>
<p class="hint">지역을 고르면 아래에 그곳의 1박 계획이 나와요.</p>
<div class="exits-body"><div class="map picker-map needs-js" id="picker-map"></div><ul class="exit-list" id="region-list">{signs}</ul></div>
{blocks}
</section>'''


def news(data):
    """What the answers leave out, beside what we checked, and what changed since last week."""
    unsaid, changes, week = data["unsaid"], data["changes"], data["weeks"][-1]
    spots = list({spot["id"]: spot for p in data["plans"] for spot in spots_of(p, data)}.values())
    closed = sum(bool(spot["closedWeekdays"]) for spot in spots)
    unknown = sum(spot["minMonths"] is None for spot in spots)
    next_count = (datetime.date.fromisoformat(week) + datetime.timedelta(days=8)).isoformat()

    def names(places):
        return f'<ul>{"".join(f"<li>{esc(name)}</li>" for name in places)}</ul>' if places else "<p>이번 주에는 없어요.</p>"

    def said(what, count):
        return f'<li><p>{what}</p><p><b>{unsaid["answers"]}개 중 {count}개</b></p>{bar(count, unsaid["answers"])}</li>'
    return f'''{plan_news(data)}<section class="news" aria-labelledby="unsaid-title">
<div class="wrap">
<div class="unsaid">
<h2 id="unsaid-title">몇 살부터 갈 수 있는지, 언제 쉬는지도 알아봤어요</h2>
<p>아이와 갈 만한 곳을 AI에게 물으면 이름은 알려 줘도, 정작 필요한 이용 나이와 쉬는 날은 빠뜨릴 때가 많아요.</p>
<ul class="stats">{said("이용 나이를 숫자로 적은 답변", unsaid["age"])}{said("쉬는 날을 언급한 답변", unsaid["closed"])}</ul>
<p>그래서 계획에 넣은 {len(spots)}곳은 하나씩 찾아서 적었어요. <b>{closed}곳은 매주 쉬는 요일이 있으니</b> 날짜를 정하기 전에 확인해 보세요. 나이 안내를 찾지 못한 {unknown}곳에는 확인하지 못했다고 써 두었어요.</p>
<p class="basis">'가족'이나 '아이'가 들어간 질문 {unsaid["questions"]}개의 답변을 셌어요. {credit(data)}</p>
</div>
<div class="changes">
<h2 id="changes-title">이번 주 달라진 곳</h2>
<h3>4주 내내 나와서 새로 뺀 곳</h3>
{names(changes["new"])}
<h3>이번 주 답변에는 안 나온 곳</h3>
{names(changes["gone"])}
<p id="fresh" data-week="{week}">매주 월요일에 다시 세요. 다음은 {date(next_count, year=False)}이에요.</p>
</div>
</div>
</section>'''


def repeated(data):
    """Every place taken off the plans, and how the ones we kept compare."""
    low, high, kept_low, kept_high = counts(data)
    names = "".join(f'<li><s>{esc(r["name"])}</s></li>' for r in data["repeated"])
    spots = {spot["id"] for p in data["plans"] for spot in spots_of(p, data)}
    return f'''<section class="everywhere" aria-labelledby="everywhere-title">
<div class="wrap">
<div class="sign straight">
<h2 id="everywhere-title">그래서 이 {len(data["repeated"])}곳은 뺐어요</h2>
<p>AI가 4주 동안 한 주도 빠짐없이 추천한 곳이에요. 좋은 곳이지만 이미 많이 들어 보셨을 거예요.</p>
<ul class="repeated">{names}</ul>
<dl class="compare">
<div><dt>뺀 {len(data["repeated"])}곳</dt><dd>한 곳이 답변 <b>{low}~{high}개</b>에 나왔어요</dd></div>
<div class="kept"><dt>계획에 넣은 {len(spots)}곳</dt><dd>한 곳이 답변 <b>{kept_low}~{kept_high}개</b>에 나왔어요</dd></div>
</dl>
<p class="source">AI 답변 {data["answers"]:,}개에서 이름이 나온 답변을 셌어요. 인기나 품질 순위는 아니에요. {credit(data)}</p>
</div>
</div>
</section>'''


BRAND = f'''<header class="brand">
{{{{theme}}}}
<div class="wrap"><p><a href="./">{NAME}</a></p><p>AI가 늘 추천하는 곳은 뺀 수도권 가족 1박</p></div>
</header>'''


def render(data, plan=None, sent=False):
    """One full page: the first screen, this week's plan of a concept, or a plan exactly as it was sent."""
    shown = plan or data["plans"][0]
    region = region_of(shown, data)["name"]
    if plan:
        title = f"{region} 하룻밤: {plan['title']} | {NAME}"
        description = f"{plan['line']} 아이와 차로 가는 1박 2일 계획이에요. {', '.join(spot['name'] for spot in spots_of(plan, data))}에 들르고, 숙소는 두 곳 중에서 고르세요."
    else:
        title = f"{NAME} | 아이와 가는 수도권 1박 계획"
        description = f"AI에게 물으면 늘 나오는 {len(data['repeated'])}곳은 빼고, 네 식구가 차로 다녀올 수도권 1박 2일 계획 {len(data['plans'])}개를 모았어요. 이틀 시간표와 숙소, 이동 거리까지 담았어요."
    url = SITE + (f"{plan['id']}.html" if plan else "")
    linked = {"@context": "https://schema.org", "@type": "WebPage" if plan else "WebApplication", "name": title if plan else NAME, "url": url, "inLanguage": "ko", "isAccessibleForFree": True, "description": description}
    if not plan:
        linked |= {"applicationCategory": "TravelApplication", "operatingSystem": "Web"}
    values = {
        "robots": '<meta name="robots" content="noindex">' if sent else "",
        "image": f"og/{plan['id']}.png" if plan else "og.png", "imageRegion": esc(region),
        "title": esc(title), "description": esc(description), "url": url, "linked": json.dumps(linked, ensure_ascii=False).replace("<", "\\u003c"),
        "header": BRAND if plan else opening(data), "body": plan_body(shown, data) if plan else "\n\n".join([regions(data), repeated(data), news(data)]),
        "origins": "".join(f'<option value="{o["id"]}">{esc(o["name"])}</option>' for o in data["origins"]),
        "counted": f"{date(data['weeks'][0])}부터 {date(data['weeks'][-1], year=False)}까지 4주, 여행지 질문 {data['questions']}개에 AI가 답한 {data['answers']:,}개",
    }
    template = (ROOT / "template.html").read_text(encoding="utf-8")
    theme = re.search(r"<!-- theme -->\n(.*?)<!-- /theme -->\n", template, re.S)
    choose = re.search(r'<section class="choose.*?</section>\n', template, re.S)
    page = template.replace(theme[0], "")
    page = page.replace(choose[0], "")  # it belongs inside a plan, after the timetable
    values["header"] = values["header"].replace("{{theme}}", theme[1].strip())
    values["body"] = values["body"].replace("{{choose}}", choose[0].replace("{{origins}}", values["origins"]))
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], page)


def notice(text, to):
    """A small page that only leads somewhere else."""
    return f'<!doctype html>\n<html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="robots" content="noindex"><title>{NAME}</title>{text}<p><a href="{to}">{NAME}</a></p></html>\n'


def write(data):
    current = {"index.html": render(data), **{f"{p['id']}.html": render(data, p) for p in data["plans"]}}
    names = dict(current)
    for plan in data["sent"]:
        known = all(key in data["places"] for key in (*plan["first"], plan["day2"])) and all(key in data["stays"] for key in plan["stays"])
        names[f"{plan['page']}.html"] = render(data, plan, sent=True) if known else notice("<p>갈 수 없게 된 곳이 있어 이 계획은 내렸어요.</p>", "./")
        names.setdefault(f"{plan['id']}.html", notice("<p>이 계획은 이번 주에 쉬어요.</p>", "./#regions"))
    shown = {p["region"] for p in data["plans"]}
    for old, region in MOVED.items():
        to = f"./#region-{region}" if region in shown else "./"
        names[f"{old}.html"] = notice(f'<meta http-equiv="refresh" content="0; url={to}">', to)
    for old in ROOT.glob("*.html"):
        if old.name not in names and old.name != "template.html":
            old.unlink()
    for name, text in names.items():
        (ROOT / name).write_text(text, encoding="utf-8")
    checked = max(data["weeks"][-1], *(p["checkedAt"] for p in data["places"].values()))
    urls = "".join(f"<url><loc>{SITE}{'' if name == 'index.html' else name}</loc><lastmod>{checked}</lastmod></url>\n" for name in current)
    (ROOT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n', encoding="utf-8")


if __name__ == "__main__":
    write(json.loads((ROOT / "data/plans.json").read_text(encoding="utf-8")))
