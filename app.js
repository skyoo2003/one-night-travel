import { drawPicker, drawPlanMap } from "./map.js";

const $ = (id) => document.getElementById(id);

function h(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(Boolean));
  return node;
}

const formatDate = (iso) => {
  const [year, month, day] = iso.split("-").map(Number);
  return `${year}년 ${month}월 ${day}일`;
};

function region(address) {
  const [province, city] = address.split(" ");
  const short = city.replace(/[시군구]$/, "");
  return province === "경기도" ? short : `${province.slice(0, 2)} ${short}`;
}

const outLink = (href, text, className) =>
  h("a", { href, className, target: "_blank", rel: "noopener" }, text, h("span", { className: "sr" }, " (새 창)"));

const facts = (rows) =>
  h("dl", {}, ...rows.filter(([, value]) => value).map(([name, value]) => h("div", {}, h("dt", {}, name), h("dd", {}, value))));

const withPhoneLinks = (text) =>
  h("span", {}, ...text.split(/(\d{3}-\d{3,4}-\d{4})/).map((part, i) => (i % 2 ? h("a", { href: `tel:${part}` }, part) : part)));

function weekCount(seen, total) {
  const marks = h("span", { className: "marks", ariaHidden: "true" }, ...Array.from({ length: total }, (_, i) => h("i", { className: i < seen ? "on" : "" })));
  return h("span", { className: "weeks" }, marks, `${total}주 중 ${seen}주`);
}

const mapLink = (place) =>
  outLink(`https://map.kakao.com/link/map/${encodeURIComponent(place.name)},${place.lat},${place.lng}`, "지도에서 보기", "text-link");

function photo({ src, alt, kogl }) {
  const figure = h("figure", { className: "photo" },
    h("img", { src, alt, decoding: "async", onerror: () => figure.remove() }),
    h("figcaption", {}, `사진: 한국관광공사, 공공누리 제${kogl}유형`));
  return figure;
}

function placeSign(label, place, totalWeeks) {
  return h("li", { className: "sign sight" },
    h("p", { className: "sign-label" }, label),
    h("h3", {}, place.name),
    h("p", { className: "address" }, place.address),
    place.photo ? photo(place.photo) : h("p", { className: "no-photo" }, "이 화면에 실을 수 있는 사진이 없습니다."),
    facts([
      ["쉬는 날", place.closed],
      ["주의할 점", withPhoneLinks(place.tip)],
      ["AI 추천", weekCount(place.weeksSeen, totalWeeks)],
      ["확인한 날", formatDate(place.checkedAt)],
    ]),
    h("p", { className: "links" }, outLink(place.sources[0], "운영 안내 보기", "text-link"), mapLink(place)));
}

const stayDetail = (stay) => [
  h("p", { className: "address" }, stay.address),
  stay.photo ? photo(stay.photo) : h("p", { className: "no-photo" }, "이 화면에 실을 수 있는 사진이 없습니다.", outLink(stay.photoPage, "숙소 사진 보러 가기", "text-link")),
  facts([
    ["방", `${stay.room} (기준 ${stay.base}명, 최대 ${stay.max}명)`],
    ["주의할 점", stay.note],
    ["확인한 날", formatDate(stay.checkedAt)],
  ]),
  outLink(stay.link, "요금과 빈방 확인하기", "button"),
  h("p", { className: "links" }, mapLink(stay)),
];

function route(plan, totalWeeks, onStay) {
  const toStay = h("b");
  const toDay2 = h("b");
  const detail = h("div", { className: "stay-detail" });
  const drive = (minutes) => h("li", { className: "drive" }, minutes, h("small", {}, "막히지 않을 때 추정"));

  function choose(stay) {
    toStay.textContent = `약 ${stay.minutesFromMain}분`;
    toDay2.textContent = `약 ${stay.minutesToDay2}분`;
    detail.replaceChildren(...stayDetail(stay));
    onStay(stay);
  }
  choose(plan.stays[0]);

  const choices = plan.stays.map((stay, i) =>
    h("label", { className: "choice" },
      h("input", { type: "radio", name: "stay", checked: i === 0, onchange: () => choose(stay) }),
      h("span", {}, stay.name)));

  return [
    placeSign("첫날", plan.main, totalWeeks),
    drive(toStay),
    h("li", { className: "sign lodging" },
      h("fieldset", {}, h("legend", { className: "sign-label" }, "하룻밤, 둘 중 한 곳"), h("div", { className: "choices" }, ...choices)),
      detail),
    drive(toDay2),
    placeSign("둘째 날", plan.day2, totalWeeks),
  ];
}

function start(data, area) {
  const { plans, repeated, weeks } = data;
  let current = plans.find((p) => `#${p.id}` === location.hash) ?? plans[0];
  let chosenStay;

  const exitNumber = (plan) => plans.indexOf(plan) + 1;
  const available = () => plans.filter((p) => !($("under48").checked && Math.max(p.main.minMonths ?? 0, p.day2.minMonths ?? 0) >= 48));

  const planMap = () => drawPlanMap($("plan-map"), area, current, chosenStay);
  const picker = () => drawPicker($("picker-map"), area, plans, {
    current, available: available(), onPick: open, name: (plan) => `${region(plan.main.address)}, ${plan.main.name}`,
  });

  function selectStay(stay) {
    chosenStay = stay;
    $("plan-map").setAttribute("aria-label",
      `경로 지도. 첫날 ${current.main.name}에서 숙소 ${stay.name}까지 약 ${stay.minutesFromMain}분, 둘째 날 ${current.day2.name}까지 약 ${stay.minutesToDay2}분`);
    planMap();
  }

  function render() {
    const list = available();
    $("exit-number").textContent = `출구 ${exitNumber(current)}`;
    $("plan-title").replaceChildren(h("span", { className: "from" }, h("strong", {}, region(current.main.address)), "에서"), " 하룻밤");
    $("count").textContent = `${list.indexOf(current) + 1} / ${list.length}`;
    $("route").replaceChildren(...route(current, weeks.length, selectStay));
    $("exit-list").replaceChildren(...list.map((plan) => {
      const button = h("button", { type: "button", onclick: () => open(plan) },
        h("span", { className: "number" }, String(exitNumber(plan))),
        h("strong", {}, region(plan.main.address)),
        h("span", {}, plan.main.name));
      if (plan === current) button.setAttribute("aria-current", "true");
      return h("li", {}, button);
    }));
    picker();
  }

  function open(plan) {
    show(plan);
    $("plan-title").focus({ preventScroll: true });
  }

  function show(plan) {
    current = plan;
    history.replaceState(null, "", `#${plan.id}`);
    render();
    $("plan").scrollIntoView();
  }

  function move(step) {
    const list = available();
    show(list[(list.indexOf(current) + step + list.length) % list.length]);
  }

  $("repeated").replaceChildren(...repeated.map((place, i) => {
    const item = h("li", {}, h("s", {}, place.name));
    item.style.setProperty("--at", (i / repeated.length) ** 0.65);
    item.style.setProperty("--tilt", `${[-1.2, 0.8, -0.5, 1.3][i % 4]}deg`);
    return item;
  }));
  $("exit-region").textContent = region(current.main.address);
  $("exit-name").textContent = current.main.name;
  $("exit-route").textContent = `${current.stays[0].name}에서 자고, 다음 날 ${current.day2.name}`;
  $("period").textContent = `, ${formatDate(weeks.at(-1))}까지 ${weeks.length}주`;
  $("weeks").textContent = `기준 주간은 ${weeks.map(formatDate).join(", ")}입니다. 여행지 질문 ${data.questions}개에 AI가 답한 ${data.answers.toLocaleString("ko")}편을 셌습니다.`;

  const finish = () => $("opening").classList.add("done");
  $("skip").addEventListener("click", finish);
  $("exit").addEventListener("animationend", finish);
  $("prev").addEventListener("click", () => move(-1));
  $("next").addEventListener("click", () => move(1));
  $("under48").addEventListener("change", () => {
    if (!available().includes(current)) {
      current = plans[(plans.indexOf(current) + 1) % plans.length];
      history.replaceState(null, "", `#${current.id}`);
    }
    render();
  });

  for (const id of ["map-figure", "pager", "exits", "exit-number"]) $(id).hidden = false;
  render();
  new ResizeObserver(planMap).observe($("plan-map"));
  new ResizeObserver(picker).observe($("picker-map"));
  $("opening").classList.add("ready");
}

const themeColors = [...document.querySelectorAll('meta[name="theme-color"]')].map((meta) => [meta, meta.content]);

function useTheme(choice) {
  const fixed = choice !== "system";
  if (fixed) document.documentElement.dataset.theme = choice;
  else delete document.documentElement.dataset.theme;
  for (const [meta, original] of themeColors) meta.content = fixed ? themeColors[choice === "light" ? 0 : 1][1] : original;
}

$("theme").value = document.documentElement.dataset.theme ?? "system";
useTheme($("theme").value);
$("theme").addEventListener("change", ({ target }) => {
  useTheme(target.value);
  try {
    localStorage.setItem("theme", target.value);
  } catch {} // private mode: the choice still holds until the page closes
});

try {
  const response = await fetch("data/plans.json");
  if (!response.ok) throw new Error(`plans.json ${response.status}`);
  // The outlines are only a backdrop, so the maps still work without them.
  const area = await fetch("data/area.json").then((r) => (r.ok ? r.json() : [])).catch(() => []);
  start(await response.json(), area);
} catch (error) {
  console.error(error);
  $("plan-title").textContent = "계획을 불러오지 못했습니다";
  $("route").replaceChildren(h("li", {}, "인터넷 연결을 확인하고 페이지를 새로 고쳐 주세요."));
}
