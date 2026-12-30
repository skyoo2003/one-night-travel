// The rules the page and scripts/test_plans.py share.

/** Months the place asks for against the youngest child's full years. An unknown limit (null) is never too high. */
export const tooYoung = (place, age) => age !== "" && place.minMonths !== null && age * 12 < place.minMonths;

/** The place that takes this plan off the list, if there is one. The spare place never does. */
export const barredBy = (plan, age) => [plan.main, plan.day2].find((place) => tooYoung(place, age));

/** The places in this plan the youngest child would enjoy, by our own estimate. Being let in is not the same as having fun. */
export const funSpots = (plan, age) => (age === "" ? [] : [plan.main, plan.day2].filter((place) => age >= place.funFrom));

const DULL_STOP = 30; // our own weight: a stop the youngest would not enjoy counts like this many more minutes of driving

/** Plans this family can use, best first: places the youngest enjoys weighed against the drive from home. */
export function choosePlans(plans, age, home) {
  const cost = (plan) => (home ? plan.fromHome[home].minutes : 0) + (age === "" ? 0 : (2 - funSpots(plan, age).length) * DULL_STOP);
  return plans.filter((plan) => !barredBy(plan, age)).sort((a, b) => cost(a) - cost(b));
}

/** A long drive is only an estimate, so round it up to five minutes. */
export const homeDrive = ({ km, minutes }) => `차로 ${Math.round(km)}km, 막히지 않으면 약 ${Math.ceil(minutes / 5) * 5}분`;
