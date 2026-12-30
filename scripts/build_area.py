"""Turn admdongkor's dong boundaries into data/area.json, the simplified city outlines behind the maps.

Run once per boundary release (needs Node for npx):
curl -LO https://raw.githubusercontent.com/vuski/admdongkor/master/ver20261001/HangJeongDong_ver20261001.geojson
python3 scripts/build_area.py HangJeongDong_ver20261001.geojson
"""
import json, pathlib, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def ring_path(ring):
    """Relative SVG path in 1/10000 degree, measured from (126E, 39N). app.js applies the projection."""
    points = [(round((x - 126) * 1e4), round((39 - y) * 1e4)) for x, y in ring[:-1]]
    steps = [f"{x - px},{y - py}" for (px, py), (x, y) in zip(points, points[1:])]
    return f"M{points[0][0]},{points[0][1]}l{' '.join(steps)}z"


def main(source):
    with tempfile.TemporaryDirectory() as folder:
        merged = pathlib.Path(folder) / "city.geojson"
        subprocess.run([
            "npx", "--yes", "mapshaper@0.8.39", source,
            "-filter", '["서울특별시","인천광역시","경기도"].indexOf(sidonm)>=0',
            "-each", 'city=sggnm.replace(/^(.+시).+구$/,"$1")',
            "-dissolve", "sidonm,city",
            "-clip", "bbox=126.2,36.85,127.95,38.1",
            "-simplify", "visvalingam", "interval=120", "keep-shapes", "-clean",
            "-each", "cx=this.innerX,cy=this.innerY",
            "-o", str(merged), "precision=0.0001",
        ], check=True)
        features = json.loads(merged.read_text(encoding="utf-8"))["features"]
    cities = []
    for feature in features:
        shape, info = feature["geometry"], feature["properties"]
        polygons = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        cities.append({
            "name": info["city"], "seoul": info["sidonm"] == "서울특별시",
            "lng": round(info["cx"], 4), "lat": round(info["cy"], 4),
            "d": "".join(ring_path(ring) for polygon in polygons for ring in polygon),
        })
    out = ROOT / "data/area.json"
    out.write_text(json.dumps(cities, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(cities)} cities, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1])
