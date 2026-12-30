// The rules the page and scripts/test_plans.py share.

/** Months the place asks for against the youngest child's full years. An unknown limit (null) is never too high. */
export const tooYoung = (place, age) => age !== "" && place.minMonths !== null && age * 12 < place.minMonths;

/** The place that takes this plan off the list, if there is one. The spare place never does. */
export const barredBy = (plan, age) => [plan.main, plan.day2].find((place) => tooYoung(place, age));

/** The places in this plan the youngest child would enjoy, by our own estimate. */
export const funSpots = (plan, age) => (age === "" ? [] : [plan.main, plan.day2].filter((place) => age >= place.funFrom));

const DULL_STOP = 30; // minutes, our own estimate

/** Plans this family can use, best first: the shortest drive from home, plus DULL_STOP minutes for each place the youngest would not enjoy. */
export function choosePlans(plans, age, home) {
  const cost = (plan) => (home ? plan.fromHome[home].minutes : 0) + (age === "" ? 0 : (2 - funSpots(plan, age).length) * DULL_STOP);
  return plans.filter((plan) => !barredBy(plan, age)).sort((a, b) => cost(a) - cost(b));
}

/** A long drive is only an estimate, so round it up to five minutes. */
export const homeDrive = ({ km, minutes }) => `차로 ${Math.round(km)}km, 막히지 않으면 약 ${Math.ceil(minutes / 5) * 5}분`;

const OTHER_CITY = /부산|대구|울산|인천|대전|광주/;

/** Other cities have a 어린이대공원 too, so the bare name counts only in a text about Seoul, on a line that names no other city. */
function isSeoulPark(text, start) {
  const line = text.slice(text.lastIndexOf("\n", start) + 1).split("\n", 1)[0];
  return text.includes("서울") && !OTHER_CITY.test(line);
}

/**
 * Cut a pasted plan into pieces; a piece naming a repeated place also has that `place`. A place's `others` are similar names of somewhere else.
 * Spacing and markdown inside a name are ignored. The longest name wins, so 롯데월드 아쿠아리움 is not read as 롯데월드.
 */
export function strike(pasted, repeated) {
  const text = pasted.normalize("NFC");
  const words = repeated
    .flatMap((place) => [...place.aliases.map((word) => ({ word, place })), ...(place.others ?? []).map((word) => ({ word }))])
    .sort((a, b) => b.word.length - a.word.length);
  const letters = [...text.matchAll(/[0-9a-z가-힣]/gi)];
  const flat = letters.map(([letter]) => letter.toLowerCase()).join("");
  const parts = [];
  let done = 0;
  for (let i = 0; i < letters.length; i++) {
    const start = letters[i].index;
    const endOf = (word) => letters[i + word.length - 1].index + 1;
    const found = words.find(({ word }) => flat.startsWith(word, i) && !/[\n,]/.test(text.slice(start, endOf(word)))); // a name never runs into the next item
    if (!found) continue;
    if (found.place && (found.word !== "어린이대공원" || isSeoulPark(text, start))) {
      if (start > done) parts.push({ text: text.slice(done, start) });
      done = endOf(found.word);
      parts.push({ text: text.slice(start, done), place: found.place });
    }
    i += found.word.length - 1;
  }
  if (done < text.length) parts.push({ text: text.slice(done) });
  return parts;
}
