import { drawPicker, drawPlanMap } from "./map.js";
import { barredBy, choosePlans, homeDrives, roughly, sentAddress, tooYoung } from "./rules.js";

const $ = (id) => document.getElementById(id);

/** Tell the visitor what is slow or broken, with a button to try again when there is something to retry. */
function status(text, retry) {
  $("status").replaceChildren(text);
  if (!retry) return;
  const button = Object.assign(document.createElement("button"), { type: "button", className: "button", textContent: "다시 시도" });
  button.addEventListener("click", retry);
  $("status").append(button);
}

/** Fetch and read a file. Calls onSlow after 2 seconds and gives up after 15. */
async function load(url, read, onSlow) {
  const slow = setTimeout(onSlow, 2000);
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw new Error(`${url} ${response.status}`);
    return await response[read]();
  } finally {
    clearTimeout(slow);
  }
}

function start({ plans, sent, places, stays, origins, regions }, area) {
  const plan = $("plan-body") && [...plans, ...sent].find(({ page }) => page === $("plan-body").dataset.page);
  const say = (...text) => $("notice").replaceChildren(...text);

  /** Show the drives there and back. Choosing a home explains the plans, it never reorders them. */
  function homeText(shown) {
    const origin = origins.find(({ id }) => id === $("home").value);
    if (!origin) return "";
    const { go, back } = homeDrives(shown, origin.id);
    return `${origin.name}에서 가는 데 ${roughly(go)}, 돌아오는 데 ${roughly(back)}`;
  }

  function showPlan() {
    const barred = barredBy(plan, places, $("age").value);
    say(barred ? `${$("age").selectedOptions[0].text}는 ${barred.name}에 들어갈 수 없어요. 아래에서 다른 계획을 골라 보세요.` : "");
    const text = homeText(plan);
    $("from-home").hidden = !text;
    $("from-home").textContent = text && `${text} 걸려요. 길이 막히지 않을 때 기준이에요.`;
    if (plan.spare) $("spare").hidden = tooYoung(places[plan.spare.place], $("age").value);
  }

  /** With ten regions the page would be endless, so only the chosen one is open. Its address is the #region-… link, so Back works. */
  let open = plans[0].region;
  function showRegion() {
    const asked = location.hash.replace("#region-", "");
    if (regions.some(({ id }) => id === asked)) open = asked;
    for (const block of document.querySelectorAll(".region")) block.hidden = block.dataset.region !== open;
    for (const tile of document.querySelectorAll("#region-list li")) {
      if (tile.dataset.region === open) tile.firstChild.setAttribute("aria-current", "true");
      else tile.firstChild.removeAttribute("aria-current");
    }
    drawRegions();
    return open === asked;
  }

  /** Move only as far as the first plans need, so the yellow choice on the map stays in sight where there is room. */
  function pickRegion(id) {
    if (location.hash !== `#region-${id}`) history.pushState(null, "", `#region-${id}`);
    showRegion();
    document.querySelector(`#region-${id} h3`).scrollIntoView({ block: "nearest" });
  }

  const drawRegions = () => drawPicker($("picker-map"), area, regions.filter(({ id }) => plans.some((p) => p.region === id)), open, pickRegion);

  function showCards() {
    const list = choosePlans(plans, places, $("age").value);
    for (const cards of document.querySelectorAll(".concept-list")) {
      const rank = (card) => list.findIndex(({ id }) => id === card.dataset.plan);
      const sorted = [...cards.children].sort((a, b) => rank(a) - rank(b));
      for (const card of sorted) {
        card.hidden = rank(card) < 0;
        card.querySelector(".home").textContent = homeText(plans.find(({ id }) => id === card.dataset.plan));
      }
      cards.replaceChildren(...sorted);
    }
  }

  if (!plan) {
    if (showRegion()) $(`region-${open}`).scrollIntoView(); // it was hidden when the browser looked for it
    for (const tile of document.querySelectorAll("#region-list a")) {
      tile.addEventListener("click", (event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey) return; // a new tab is still a new tab
        event.preventDefault();
        pickRegion(tile.parentElement.dataset.region);
      });
    }
    addEventListener("hashchange", showRegion);
    return new ResizeObserver(drawRegions).observe($("picker-map"));
  }

  const refresh = () => {
    showCards();
    showPlan();
  };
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
    });
  }
  refresh();

  const chosen = () => document.querySelector("[name=stay]:checked").value;
  function showStay() {
    const stops = [...plan.first, chosen(), plan.day2].map((key) => places[key] ?? stays[key]);
    $("plan-map").setAttribute("aria-label", `경로 지도. ${stops.map(({ name }) => name).join(", ")} 순서로 갑니다.`);
    drawPlanMap($("plan-map"), area, { stops, stays: plan.stays.map((key) => stays[key]), chosen: stays[chosen()], roads: plan.roads });
  }
  const radios = [...document.querySelectorAll("[name=stay]")];
  const asked = radios.find(({ value }) => value === new URLSearchParams(location.search).get("stay"));
  if (asked) asked.checked = true;
  for (const radio of radios) {
    radio.addEventListener("change", () => {
      showStay();
      history.replaceState(null, "", chosen() === plan.stays[0] ? location.pathname : `?stay=${chosen()}`);
    });
  }
  new ResizeObserver(showStay).observe($("plan-map"));

  $("share").addEventListener("click", async ({ target }) => {
    const url = new URL(sentAddress(plan.page, chosen(), plan.stays[0]), location.href).href;
    if (navigator.share) return navigator.share({ title: document.title, url }).catch(() => {}); // closing the sheet is not an error
    try {
      await navigator.clipboard.writeText(url);
      target.textContent = "주소를 복사했어요";
    } catch {
      prompt("이 주소를 복사해 보내 주세요.", url);
    }
  });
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

// The page is rebuilt on the Monday after each measured Sunday. When that fails the last good one stays up, so say how old it is.
if ($("fresh") && Date.now() - Date.parse($("fresh").dataset.week) > 9 * 24 * 60 * 60 * 1000) {
  const [, month, day] = $("fresh").dataset.week.split("-").map(Number);
  $("fresh").textContent = `이번 주 자료를 아직 받지 못했어요. 지금 보이는 건 ${month}월 ${day}일 자료예요.`;
  $("changes-title").textContent = `${month}월 ${day}일에 달라진 곳`;
}

async function begin() {
  status(""); // takes the retry button away, so it cannot start the page twice
  try {
    const onSlow = () => status("지도를 준비하고 있어요. 계획은 지금도 읽을 수 있어요.");
    const data = await load("data/plans.json", "json", onSlow);
    const area = await load("data/area.json", "json", onSlow).catch(() => []); // the outlines are only a backdrop, so the maps still work without them
    status("");
    document.documentElement.classList.add("js");
    start(data, area);
  } catch (error) {
    console.error(error);
    document.documentElement.classList.remove("js"); // the plans stay readable and the links still work
    status("지도를 불러오지 못했어요. 계획은 그대로 읽을 수 있어요.", begin);
  }
}
begin();
