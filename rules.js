// The rules the page and scripts/test_plans.py share.

/** Months the place asks for against the youngest child's full years. An unknown limit (null) is never too high. */
export const tooYoung = (place, age) => age !== "" && place.minMonths !== null && age * 12 < place.minMonths;

/** The place that takes this plan off the list, if there is one. The spare place never does. */
export const barredBy = (plan, age) => [plan.main, plan.day2].find((place) => tooYoung(place, age));

/** Plans this family can use, nearest first once a home is chosen. */
export function choosePlans(plans, age, home) {
  const list = plans.filter((plan) => !barredBy(plan, age));
  return home ? list.sort((a, b) => a.fromHome[home].minutes - b.fromHome[home].minutes) : list;
}

/** A long drive is only an estimate, so round it up to five minutes. */
export const homeDrive = ({ km, minutes }) => `차로 ${Math.round(km)}km, 막히지 않으면 약 ${Math.ceil(minutes / 5) * 5}분`;
