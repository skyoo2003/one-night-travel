// The rules the page and scripts/test_plans.py share.

export const spotsOf = (plan, places) => [...plan.first, plan.day2].map((key) => places[key]);

/** Months the place asks for against the youngest child's full years. An unknown limit (null) is never too high. */
export const tooYoung = (place, age) => age !== "" && place.minMonths !== null && age * 12 < place.minMonths;

/** The place that takes this plan off the list, if there is one. The spare place never does. */
export const barredBy = (plan, places, age) => spotsOf(plan, places).find((place) => tooYoung(place, age));

/** Plans this family can use. Plans with more stops the youngest would not enjoy go later; otherwise the week's order stays. Home never changes it. */
export function choosePlans(plans, places, age) {
  const dull = (plan) => (age === "" ? 0 : spotsOf(plan, places).filter((place) => age < place.funFrom).length);
  return plans.filter((plan) => !barredBy(plan, places, age)).sort((a, b) => dull(a) - dull(b));
}

/** The drives to the first stop and back from the last one. */
export const homeDrives = (plan, home) => ({ go: plan.drives[`${home}>${plan.first[0]}`], back: plan.drives[`${plan.day2}>${home}`] });

/** A long drive is only an estimate, so round it up to five minutes. */
export const roughly = ({ minutes }) => `약 ${Math.ceil(minutes / 5) * 5}분`;

/** The address that keeps opening this very plan and stay, whatever later weeks recommend. */
export const sentAddress = (page, stay, firstStay) => `${page}.html${stay === firstStay ? "" : `?stay=${stay}`}`;
