// Sketch maps drawn as SVG in CSS pixels. No tiles, no map library, no network.
const KM_PER_LNG = 88.3; // at 37.5N, close enough across the capital area
const KM_PER_LAT = 111;

function s(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

/** Fit (lng, lat) points into the box and return the projection. */
function fit(box, points, padding) {
  const width = box.clientWidth;
  const height = box.clientHeight;
  const [lngs, lats] = [points.map((p) => p[0]), points.map((p) => p[1])];
  const [west, east, south, north] = [Math.min(...lngs), Math.max(...lngs), Math.min(...lats), Math.max(...lats)];
  const pxPerKm = Math.min((width - 2 * padding) / ((east - west) * KM_PER_LNG), (height - 2 * padding) / ((north - south) * KM_PER_LAT));
  const at = ([lng, lat]) => [
    width / 2 + (lng - (west + east) / 2) * KM_PER_LNG * pxPerKm,
    height / 2 - (lat - (south + north) / 2) * KM_PER_LAT * pxPerKm,
  ];
  return { width, height, pxPerKm, at };
}

const canvas = ({ width, height }, ...children) => s("svg", { viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" }, ...children);

function land(area, { at, pxPerKm }) {
  const [x, y] = at([126, 39]); // origin of the paths in data/area.json
  const unit = pxPerKm / 1e4;
  return s("g", { transform: `matrix(${KM_PER_LNG * unit} 0 0 ${KM_PER_LAT * unit} ${x} ${y})` },
    ...area.map((city) => s("path", { d: city.d, class: city.seoul ? "land seoul" : "land" })));
}

const overlap = (a, b) =>
  Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

/** Put each label on the side of its dot that covers the least of what is already drawn. */
function placeLabels(labels, taken, { width, height }) {
  return labels.map((label) => {
    const [x, y] = label.at;
    const w = label.text.length * 15 + 16;
    const h = 28;
    const inside = (b) => ({ ...b, x: Math.min(Math.max(b.x, 6), width - w - 6), y: Math.min(Math.max(b.y, 6), height - h - 6) });
    const spots = [14, 40].flatMap((gap) => [
      [x + gap, y - h / 2], [x - gap - w, y - h / 2], [x - w / 2, y - gap - h], [x - w / 2, y + gap],
      [x + gap, y - gap - h], [x - gap - w, y - gap - h], [x + gap, y + gap], [x - gap - w, y + gap],
    ]).map(([left, top]) => inside({ x: left, y: top, w, h }));
    const cost = (spot) => taken.reduce((sum, other) => sum + overlap(spot, other), 0);
    const best = spots.reduce((a, b) => (cost(b) < cost(a) ? b : a));
    taken.push(best);
    return { ...label, box: best };
  });
}

function scaleBar({ width, height, pxPerKm }) {
  const km = [20, 10, 5, 2, 1, 0.5, 0.2].find((n) => n * pxPerKm <= width / 4) ?? 0.1;
  const length = km * pxPerKm;
  return s("g", { class: "scale", transform: `translate(14 ${height - 14})` },
    s("path", { d: `M0 -6V0H${length}V-6` }),
    s("text", { x: length + 8, y: 1 }, km < 1 ? `${km * 1000}m` : `${km}km`));
}

const parseRoute = (text) => text.split(" ").map((pair) => pair.split(",").map(Number));

/** First day, the chosen stay and the second day, joined by the real road shape. */
export function drawPlanMap(box, area, plan, chosen) {
  const lngLat = (place) => [place.lng, place.lat];
  // Both routes set the frame, so switching stays does not move the map.
  const frame = fit(box, [plan.main, plan.day2, ...plan.stays].map(lngLat).concat(plan.stays.flatMap((stay) => parseRoute(stay.route))), Math.min(44, box.clientHeight / 5));
  const roadPoints = parseRoute(chosen.route).map(frame.at);
  const road = `M${roadPoints.map((p) => p.map((n) => n.toFixed(1)).join(" ")).join("L")}`;
  const other = plan.stays.find((stay) => stay !== chosen);
  const named = frame.width >= 600; // a phone has no room for names, and the cards follow right below
  const stops = [["첫날", "sight", plan.main], ["숙소", "lodging", chosen], ["둘째 날", "sight", plan.day2], ["다른 숙소", "other", other]]
    .map(([role, kind, place]) => ({ text: named && kind !== "other" ? `${role} ${place.name}` : role, kind, at: frame.at(lngLat(place)) }));
  const taken = stops.map(({ at: [x, y] }) => ({ x: x - 9, y: y - 9, w: 18, h: 18 }));
  taken.push({ x: 0, y: frame.height - 34, w: frame.width / 4 + 60, h: 34 });
  roadPoints.slice(1).forEach(([x, y], i) => {
    const [fromX, fromY] = roadPoints[i];
    const steps = Math.ceil(Math.hypot(x - fromX, y - fromY) / 8);
    for (let k = 1; k <= steps; k++) taken.push({ x: fromX + ((x - fromX) * k) / steps - 3, y: fromY + ((y - fromY) * k) / steps - 3, w: 6, h: 6 });
  });
  const signs = placeLabels(stops, taken, frame);
  const towns = area
    .map((city) => ({ text: city.name, at: frame.at([city.lng, city.lat]) }))
    .map(({ text, at: [x, y] }) => ({ text, x, y, box: { x: x - text.length * 8, y: y - 10, w: text.length * 16, h: 20 } }))
    .filter(({ box: b }) => {
      const fits = b.x > 4 && b.y > 4 && b.x + b.w < frame.width - 4 && b.y + b.h < frame.height - 4 && !taken.some((t) => overlap(b, t));
      if (fits) taken.push(b);
      return fits;
    });

  box.replaceChildren(canvas(frame,
    land(area, frame),
    ...towns.map(({ text, x, y }) => s("text", { class: "town", x, y: y + 5 }, text)),
    s("path", { class: "road-edge", d: road }),
    s("path", { class: "road-line", d: road }),
    ...signs.map(({ at: [x, y], box: b, kind }) => s("path", { class: `leader ${kind}`, d: `M${x} ${y}L${b.x + b.w / 2} ${b.y + b.h / 2}` })),
    ...signs.map(({ at: [cx, cy], kind }) => s("circle", { class: `stop ${kind}`, cx, cy, r: 7 })),
    ...signs.map(({ text, box: b, kind }) => s("g", { class: `map-sign ${kind}` },
      s("rect", { x: b.x, y: b.y, width: b.w, height: b.h, rx: 6 }),
      s("text", { x: b.x + b.w / 2, y: b.y + b.h / 2 + 5 }, text))),
    scaleBar(frame)));
}

/** Push crowded markers apart until each one can be pressed on its own. */
export function spread(points, gap, width, height) {
  const out = points.map(([x, y]) => [x, y]);
  for (let round = 0; round < 400; round++) {
    for (let i = 0; i < out.length; i++) {
      for (let j = i + 1; j < out.length; j++) {
        const [dx, dy] = [out[j][0] - out[i][0] || 0.01, out[j][1] - out[i][1]];
        const distance = Math.max(Math.abs(dx), Math.abs(dy)); // markers are square
        if (distance >= gap) continue;
        const push = (gap - distance) / 2 / distance;
        out[i] = [out[i][0] - dx * push, out[i][1] - dy * push];
        out[j] = [out[j][0] + dx * push, out[j][1] + dy * push];
      }
    }
    for (const p of out) {
      p[0] = Math.min(Math.max(p[0], gap / 2), width - gap / 2);
      p[1] = Math.min(Math.max(p[1], gap / 2), height - gap / 2);
    }
  }
  return out;
}

/** Every plan by exit number. Mouse and touch only: the list beside it is the accessible control. */
export function drawPicker(box, area, plans, { current, available, name, onPick }) {
  const frame = fit(box, plans.map((plan) => [plan.main.lng, plan.main.lat]), 36);
  const dots = plans.map((plan) => frame.at([plan.main.lng, plan.main.lat]));
  const size = 32;
  const spots = spread(dots, size + 4, frame.width, frame.height);
  const shown = plans.map((plan, i) => ({ plan, number: i + 1, dot: dots[i], spot: spots[i] })).filter(({ plan }) => available.includes(plan));
  const pins = spots.map(([x, y]) => ({ x: x - size / 2, y: y - size / 2, w: size, h: size }));
  const cityNames = [["서울", [126.92, 37.5]], ["인천", [126.7, 37.42]]]
    .map(([text, point]) => ({ text, at: frame.at(point) }))
    .filter(({ at: [x, y] }) => area.length && !pins.some((pin) => overlap(pin, { x: x - 16, y: y - 14, w: 32, h: 18 })));
  box.replaceChildren(canvas(frame,
    land(area, frame),
    ...cityNames.map(({ text, at: [x, y] }) => s("text", { class: "town", x, y }, text)),
    ...shown.map(({ dot, spot }) => s("path", { class: "leader", d: `M${dot}L${spot}` })),
    ...shown.map(({ dot: [cx, cy] }) => s("circle", { class: "dot", cx, cy, r: 3.5 })),
    ...shown.map(({ plan, number, spot: [x, y] }) => {
      const pin = s("g", { class: plan === current ? "pin current" : "pin" },
        s("title", {}, name(plan)),
        s("rect", { x: x - size / 2, y: y - size / 2, width: size, height: size, rx: 7 }),
        s("text", { x, y: y + 6 }, String(number)));
      pin.addEventListener("click", () => onPick(plan));
      return pin;
    }),
    scaleBar(frame)));
}
