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

function placeStop(label, place, weekCount) {
  return h("li", { className: "stop" },
    h("p", { className: "when" }, label),
    h("h3", {}, place.name),
    h("p", { className: "address" }, place.address),
    facts([
      ["쉬는 날", place.closed],
      ["주의할 점", place.tip],
      ["AI 추천", `${weekCount}주 중 ${place.weeksSeen}주`],
      ["확인한 날", formatDate(place.checkedAt)],
    ]),
    outLink(place.sources[0], "운영 안내 보기", "text-link"));
}

function stayCard(stay) {
  return h("li", { className: "stay" },
    h("h3", {}, stay.name),
    h("p", { className: "address" }, stay.address),
    h("p", { className: "drive" }, "첫날 장소에서 ", h("b", {}, `약 ${stay.minutesFromMain}분`), ", 둘째 날 장소까지 ", h("b", {}, `약 ${stay.minutesToDay2}분`)),
    facts([
      ["방", `${stay.room} (기준 ${stay.base}명, 최대 ${stay.max}명)`],
      ["주의할 점", stay.note],
      ["확인한 날", formatDate(stay.checkedAt)],
    ]),
    outLink(stay.link, "요금과 빈방 확인하기", "button"));
}

function start(data) {
  const { plans, repeated, weeks } = data;
  let current = plans.find((p) => `#${p.id}` === location.hash) ?? plans[0];

  const available = () => plans.filter((p) => !($("under48").checked && Math.max(p.main.minMonths ?? 0, p.day2.minMonths ?? 0) >= 48));

  function render() {
    const list = available();
    $("plan-title").textContent = `${region(current.main.address)}에서 하룻밤`;
    $("count").textContent = `${list.indexOf(current) + 1} / ${list.length}`;
    $("route").replaceChildren(
      placeStop("첫날", current.main, weeks.length),
      h("li", { className: "stop night" },
        h("p", { className: "when" }, "하룻밤, 둘 중 한 곳"),
        h("ul", { className: "stays" }, ...current.stays.map(stayCard))),
      placeStop("둘째 날", current.day2, weeks.length));
  }

  function move(step) {
    const list = available();
    current = list[(list.indexOf(current) + step + list.length) % list.length];
    history.replaceState(null, "", `#${current.id}`);
    render();
    $("plan").scrollIntoView();
  }

  $("repeated").replaceChildren(...repeated.map((place, i) => {
    const item = h("li", {}, h("s", {}, place.name));
    item.style.setProperty("--i", i);
    return item;
  }));
  $("opening").style.setProperty("--count", repeated.length);
  $("left-name").textContent = current.main.name;
  $("left-route").textContent = `${current.stays[0].name}에서 자고, 다음 날 ${current.day2.name}`;
  $("period").textContent = `, ${formatDate(weeks[0])}부터 ${formatDate(weeks.at(-1))}까지 ${weeks.length}주`;
  $("weeks").textContent = `기준 주간은 ${weeks.map(formatDate).join(", ")}입니다. 여행지 질문 ${data.questions}개에 AI가 답한 ${data.answers.toLocaleString("ko")}편을 셌습니다.`;

  const finish = () => $("opening").classList.add("done");
  $("skip").addEventListener("click", finish);
  $("left").addEventListener("animationend", finish);
  $("prev").addEventListener("click", () => move(-1));
  $("next").addEventListener("click", () => move(1));
  $("under48").addEventListener("change", () => {
    if (!available().includes(current)) {
      current = plans[(plans.indexOf(current) + 1) % plans.length];
      history.replaceState(null, "", `#${current.id}`);
    }
    render();
  });

  render();
  $("pager").hidden = false;
  $("opening").classList.add("ready");
}

try {
  const response = await fetch("data/plans.json");
  if (!response.ok) throw new Error(`plans.json ${response.status}`);
  start(await response.json());
} catch (error) {
  console.error(error);
  $("plan-title").textContent = "계획을 불러오지 못했습니다";
  $("route").replaceChildren(h("li", {}, "인터넷 연결을 확인하고 페이지를 새로 고쳐 주세요."));
}
