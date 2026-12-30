"""GenRank and TourAPI clients. Responses are cached outside the published data; keys are masked in anything stored."""
import hashlib, itertools, json, os, pathlib, time, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
CACHE = pathlib.Path(os.environ.get("ONE_NIGHT_CACHE", ROOT / ".cache"))
GENRANK_KEY = os.environ.get("GENRANK_API_KEY", "")
TOUR_KEY = urllib.parse.unquote(os.environ.get("TOUR_API_KEY", ""))
_last_genrank = 0.0


def _mask(text):
    for key in filter(None, (GENRANK_KEY, TOUR_KEY, urllib.parse.quote(TOUR_KEY, safe=""), urllib.parse.quote_plus(TOUR_KEY))):
        text = text.replace(key, "***")
    return text


def _cached(name, url, headers=None, gap=0.0):
    global _last_genrank
    path = CACHE / (hashlib.sha1(name.encode()).hexdigest() + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["body"]
    status, body = 0, ""
    for attempt in range(3):
        if gap:
            time.sleep(max(0, gap - (time.time() - _last_genrank)))
            _last_genrank = time.time()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "one-night-build", **(headers or {})})
            with urllib.request.urlopen(request, timeout=60) as response:
                status, body = response.status, _mask(response.read().decode())
        except urllib.error.HTTPError as error:
            status, body = error.code, _mask(error.read().decode(errors="replace"))
        except OSError as error:
            status, body = 0, _mask(repr(error))
        if status not in (0, 429, 500, 502, 503):
            break
        time.sleep(8 * (attempt + 1))
    if status != 200:
        raise RuntimeError(f"{name} -> {status} {body[:200]}")
    data = json.loads(body)
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"name": name, "body": data}, ensure_ascii=False), encoding="utf-8")
    return data


def genrank(path, **query):
    name = path + "?" + urllib.parse.urlencode(sorted({"language": "ko", **query}.items()))
    # 2.2s gap keeps us under the 30 requests/minute limit
    return _cached("G" + name, "https://www.genrank.com/api/v2" + name, {"Authorization": "Bearer " + GENRANK_KEY}, gap=2.2)


def _tour(operation, content_id, **more):
    query = {"MobileOS": "ETC", "MobileApp": "feasibility", "_type": "json", "numOfRows": 1000, "pageNo": 1, "contentId": content_id, **more}
    name = operation + "?" + urllib.parse.urlencode(sorted(query.items()))
    data = _cached("T" + name, "https://apis.data.go.kr/B551011/KorService2/" + name + "&" + urllib.parse.urlencode({"serviceKey": TOUR_KEY}))
    items = data["response"]["body"]["items"]
    return items["item"] if items else []


def tour_common(content_id):
    return _tour("detailCommon2", content_id)[0]


def tour_intro(content_id, kind):
    """Opening hours, closed days, ages and phone number, as the tourism office wrote them."""
    return (_tour("detailIntro2", content_id, contentTypeId=kind) or [{}])[0]


def tour_rooms(content_id):
    return _tour("detailInfo2", content_id, contentTypeId=32)


def tour_list(districts, kinds=(12, 14)):
    """Every sight (12), museum (14) or stay (32) the tourism office lists in these districts of Seoul, Incheon and Gyeonggi."""
    listed = []
    for province in (11, 28, 41):
        for kind in kinds:
            for page in itertools.count(1):
                query = {"MobileOS": "ETC", "MobileApp": "feasibility", "_type": "json", "numOfRows": 1000, "pageNo": page, "contentTypeId": kind, "lDongRegnCd": province}
                name = "areaBasedList2?" + urllib.parse.urlencode(sorted(query.items()))
                data = _cached("T" + name, "https://apis.data.go.kr/B551011/KorService2/" + name + "&" + urllib.parse.urlencode({"serviceKey": TOUR_KEY}))
                items = data["response"]["body"]["items"]
                found = items["item"] if items else []
                listed += [item for item in found if item["addr1"].split()[1:2] and item["addr1"].split()[1] in districts]
                if len(found) < 1000:
                    break
    return listed


def tour_names(districts):
    return sorted({item["title"] for item in tour_list(districts)})


def tour_photo(content_id):
    """Return (url, KOGL type) of the main photo, or of the first detail photo when there is no main one."""
    common = tour_common(content_id)
    url, kogl = common["firstimage"], common["cpyrhtDivCd"]
    if not url:
        detail = _tour("detailImage2", content_id)[0]
        url, kogl = detail["originimgurl"], detail["cpyrhtDivCd"]
    return url, int(kogl.removeprefix("Type"))


def drive_table(points):
    """Free-flow {"km", "minutes"} by car between every pair of (lng, lat) points, OSRM on OpenStreetMap."""
    path = ";".join(f"{x},{y}" for x, y in points)
    data = _cached("D" + path, f"https://router.project-osrm.org/table/v1/driving/{path}?annotations=duration,distance", gap=1.1)
    return [[{"km": round(meters / 1000, 1), "minutes": round(seconds / 60)} for meters, seconds in zip(*rows)]
            for rows in zip(data["distances"], data["durations"])]


def drive_route(points):
    """Road shape through (lng, lat) points as "lng,lat lng,lat ...", which stays on one line in the published JSON."""
    path = ";".join(f"{x},{y}" for x, y in points)
    data = _cached("R" + path, f"https://router.project-osrm.org/route/v1/driving/{path}?overview=simplified&geometries=geojson", gap=1.1)
    return " ".join(f"{x:.4f},{y:.4f}" for x, y in data["routes"][0]["geometry"]["coordinates"])


def save_photo(url, path):
    """Store the file byte for byte: KOGL type 3 photos must not be cropped, resized or converted."""
    if path.exists():
        return
    request = urllib.request.Request(url.replace("http://", "https://"), headers={"User-Agent": "one-night-build"})
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
    if not body.startswith((b"\xff\xd8", b"\x89PNG")):
        raise RuntimeError(f"{url} is not a JPEG or PNG")
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(body)
