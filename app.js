import { drawPicker, drawPlanMap } from "./map.js";
import { barredBy, choosePlans, funSpots, homeDrive, strike, tooYoung } from "./rules.js";

const $ = (id) => document.getElementById(id);
const pageOf = (id) => `${id}.html`;

function start({ plans, origins, repeated }, area) {
  let current;
  let list;
  let opening = 0;

  const planCalled = (id) => plans.find((plan) => plan.id === id);
  const chosenStay = () => current.stays.find((stay) => stay.id === document.querySelector("[name=stay]:checked").value);
  const planUrl = () => pageOf(current.id) + (chosenStay() === current.stays[0] ? "" : `?stay=${chosenStay().id}`);

  function say(text, ...more) {
    $("notice").replaceChildren(text, ...more);
  }

  function sayTooYoung(place, then) {
    const clear = Object.assign(document.createElement("button"), { type: "button", className: "text-link", textContent: "나이 조건 지우기" });
    clear.addEventListener("click", () => {
      $("age").value = "";
      $("age").dispatchEvent(new Event("change"));
      $("age").focus();
    });
    say(`${$("age").selectedOptions[0].text}에게 맞지 않는 곳(${place.name})이 ${then} `, clear);
  }

  /** Say why this plan comes first for the chosen age and home. */
  function sayWhy(plan) {
    const [age, home] = [$("age").value, $("home").value];
    const child = `${$("age").selectedOptions[0].text} 아이`;
    const fun = funSpots(plan, age);
    const reasons = [
      fun.length === 2 && `두 곳 모두 ${child}가 즐길 만합니다.`,
      fun.length === 1 && `${child}가 즐길 만한 곳은 ${fun[0].name}입니다.`,
      age && !fun.length && `${child}가 즐길 만한 곳은 없습니다. 거리가 가까워 먼저 보여 드립니다.`,
      home && `${origins.find((o) => o.id === home).name}에서 ${homeDrive(plan.fromHome[home])}입니다.`,
    ].filter(Boolean);
    say(`첫 번째 계획은 ${plan.main.name}입니다. ${reasons.join(" ")}`);
  }

  const drawMap = () => drawPlanMap($("plan-map"), area, current, chosenStay());
  const drawExits = () => drawPicker($("picker-map"), area, plans, {
    current, available: list, onPick: (plan) => open(plan.id), name: (plan) => plan.main.name,
  });
  const mapSize = new ResizeObserver(drawMap);

  function showStay() {
    const stay = chosenStay();
    $("plan-map").setAttribute("aria-label",
      `경로 지도. 첫날 ${current.main.name}에서 숙소 ${stay.name}까지 ${stay.fromMain.km}km, 둘째 날 ${current.day2.name}까지 ${stay.toDay2.km}km`);
    drawMap();
  }

  /** Everything the two choices change: the list, its order, the pager and the drive from home. */
  function refresh() {
    const [age, home] = [$("age").value, $("home").value];
    const origin = origins.find((o) => o.id === home);
    list = choosePlans(plans, age, home);

    const items = [...$("exit-list").children];
    items.sort((a, b) => list.indexOf(planCalled(a.dataset.plan)) - list.indexOf(planCalled(b.dataset.plan)));
    for (const item of items) {
      const plan = planCalled(item.dataset.plan);
      item.hidden = !list.includes(plan);
      item.querySelector(".home").textContent = origin ? homeDrive(plan.fromHome[home]) : "";
      item.firstElementChild.ariaCurrent = plan === current ? "true" : null;
    }
    $("exit-list").replaceChildren(...items);

    const at = list.indexOf(current);
    $("count").textContent = at < 0 ? `${list.length}개` : `${at + 1} / ${list.length}`;
    if (list.length) {
      $("prev").href = pageOf(list.at(at < 0 ? -1 : at - 1).id);
      $("next").href = pageOf(list[(at + 1) % list.length].id);
    }

    $("from-home").hidden = !origin;
    if (origin) {
      const { name, lng, lat } = current.main;
      const link = Object.assign(document.createElement("a"), {
        className: "text-link", target: "_blank", rel: "noopener", textContent: "카카오맵 길찾기",
        href: `https://map.kakao.com/link/from/${encodeURIComponent(origin.name)},${origin.lat},${origin.lng}/to/${encodeURIComponent(name)},${lat},${lng}`,
      });
      $("from-home").replaceChildren(`${origin.name}에서 ${homeDrive(current.fromHome[home])} `, link);
    }
    if (current.spare) $("spare").hidden = tooYoung(current.spare, age);
    if ($("exit") && list.length) {
      const [{ id, main, stays, day2 }] = list;
      $("exit-region").textContent = $("exit-list").querySelector(`[data-plan=${id}] strong`).textContent;
      $("exit-name").textContent = main.name;
      $("exit-rest").textContent = `${stays[0].name}에서 자고, 다음 날 ${day2.name}`;
    }
    drawExits();
  }

  /** Show only the lines that name a repeated place: an AI answer is long, and the exit sign should stay in sight. */
  function showStruck() {
    const lines = [[]];
    for (const part of strike($("pasted").value, repeated)) {
      const [first, ...rest] = part.text.split("\n");
      lines.at(-1).push({ ...part, text: first });
      for (const text of rest) lines.push([{ text }]);
    }
    const hits = lines.filter((line) => line.some((part) => part.place));
    const places = new Set(hits.flat().map((part) => part.place).filter(Boolean));
    let order = 0;
    $("struck-lines").replaceChildren(...hits.map((line) => {
      const row = document.createElement("p");
      row.append(...line.flatMap(({ text, place }) => {
        if (!place) return [text];
        const name = Object.assign(document.createElement("s"), { textContent: text });
        name.style.setProperty("--n", order++);
        const seen = Object.assign(document.createElement("small"), { textContent: `${place.answersSeen}편` });
        return [name, seen];
      }));
      return row;
    }));
    $("struck-lines").hidden = !places.size;
    $("verdict").textContent = places.size
      ? `AI가 4주 내내 추천한 곳이 ${places.size}곳 있습니다.`
      : `AI가 4주 내내 추천한 수도권 ${repeated.length}곳은 여기에 없습니다. 수도권에서 하룻밤이라면 이렇게 가 보세요.`;
    $("paste").hidden = true;
    $("struck").hidden = false;
    $("opening").classList.add("done");
    $("exit").scrollIntoView({ block: "nearest" }); // on a phone, just far enough to see where to go instead
    $("verdict").focus({ preventScroll: true });
  }

  /** Take over the plan now in the page. */
  function mount(stayId) {
    current = planCalled($("plan-body").dataset.plan);
    const radio = [...document.querySelectorAll("[name=stay]")].find((input) => input.value === stayId);
    if (radio) radio.checked = true;
    mapSize.disconnect();
    mapSize.observe($("plan-map"));
    showStay();
    refresh();
  }

  /** Swap in another plan's page. Every plan is already written as HTML, so nothing is rendered here. */
  async function open(id, { stay, write = "pushState", follow = true } = {}) {
    const turn = ++opening;
    try {
      const response = await fetch(pageOf(id));
      if (!response.ok) throw new Error(`${pageOf(id)} ${response.status}`);
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      if (turn !== opening) return; // a newer choice won
      $("plan-body").replaceWith(document.adoptNode(page.getElementById("plan-body")));
      document.title = page.title;
    } catch (error) {
      console.error(error);
      location.href = pageOf(id);
      return;
    }
    mount(stay);
    if (write) history[write](null, "", planUrl());
    if (!follow) return;
    $("plan").scrollIntoView();
    $("plan-title").focus({ preventScroll: true });
  }

  const planNamed = () => planCalled(location.pathname.match(/(\w+)\.html$/)?.[1]) ?? planCalled(location.hash.slice(1)); // old links look like #osanbird
  const planInAddress = () => (planNamed() ?? plans[0]).id;
  const stayInAddress = () => new URLSearchParams(location.search).get("stay");

  document.addEventListener("click", (event) => {
    if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest("#prev, #next, #exit-list a");
    if (!link) return;
    event.preventDefault();
    say("");
    open(link.getAttribute("href").replace(".html", ""));
  });

  $("plan").addEventListener("change", ({ target }) => {
    if (target.name !== "stay") return;
    showStay();
    history.replaceState(null, "", planUrl());
  });

  $("plan").addEventListener("click", async ({ target }) => {
    if (target.id !== "share") return;
    const url = new URL(planUrl(), location.href).href;
    if (navigator.share) return navigator.share({ title: document.title, url }).catch(() => {}); // closing the sheet is not an error
    try {
      await navigator.clipboard.writeText(url);
      target.textContent = "주소를 복사했습니다";
    } catch {
      prompt("이 주소를 복사해 보내 주세요.", url);
    }
  });

  /** Open the first plan for the choices. The page does not scroll, so the visitor can still change the other choice. */
  function showBest() {
    const [best] = list;
    if (!best) return sayTooYoung(barredBy(current, $("age").value), "있고, 남는 계획이 없습니다.");
    if (!$("age").value && !$("home").value) return say("");
    sayWhy(best);
    if (best !== current) open(best.id, { write: "replaceState", follow: false });
  }

  for (const id of ["age", "home"]) {
    try {
      const saved = localStorage.getItem(id);
      if ([...$(id).options].some((option) => option.value === saved)) $(id).value = saved;
    } catch {} // private mode: the choice still holds until the page closes
    $(id).addEventListener("change", () => {
      try {
        localStorage.setItem(id, $(id).value);
      } catch {}
      refresh();
      showBest();
    });
  }

  if ($("paste")) {
    const example = $("pasted").defaultValue;
    $("pasted").addEventListener("focus", () => $("pasted").value === example && $("pasted").select()); // so a paste replaces the example
    $("paste").addEventListener("submit", (event) => {
      event.preventDefault();
      showStruck();
    });
    $("again").addEventListener("click", () => {
      $("struck").hidden = true;
      $("paste").hidden = false;
      $("opening").classList.remove("done");
      $("pasted").focus();
      $("pasted").select();
    });
    $("strike").disabled = false;
  }

  window.addEventListener("popstate", () => open(planInAddress(), { stay: stayInAddress(), write: null }));

  mount(stayInAddress());
  new ResizeObserver(drawExits).observe($("picker-map"));
  const barred = barredBy(current, $("age").value);
  if (planInAddress() !== current.id) open(planInAddress(), { write: "replaceState" });
  else if (!planNamed()) showBest(); // a returning visitor: the saved choices pick the plan
  else if (barred) sayTooYoung(barred, "있습니다.");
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
  document.documentElement.classList.remove("js"); // the plans stay readable and the links still work
}
