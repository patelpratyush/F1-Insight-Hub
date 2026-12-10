/** Client mirror of f1_core.fantasy.budget.validate_team, for instant feedback. The server
 * stays the authority: it re-validates every save against current prices. */

export interface PriceItem {
  ref: string;
  name: string;
  price: number; // tenths of a million
}
export interface PriceBook {
  drivers: PriceItem[];
  constructors: PriceItem[];
}
export interface Selection {
  driverRefs: string[];
  constructorRefs: string[];
  captainRef: string | null;
}
export type IssueCode =
  | "WRONG_DRIVER_COUNT"
  | "WRONG_CONSTRUCTOR_COUNT"
  | "DUPLICATE_PICK"
  | "UNKNOWN_DRIVER"
  | "UNKNOWN_CONSTRUCTOR"
  | "CAPTAIN_NOT_IN_TEAM"
  | "OVER_BUDGET";
export interface TeamIssue {
  code: IssueCode;
  message: string;
}

export const DRIVER_COUNT = 5;
export const CONSTRUCTOR_COUNT = 2;

export const formatPrice = (tenths: number) => `${(tenths / 10).toFixed(1)}M`;

const priceOf = (items: PriceItem[]) => new Map(items.map((i) => [i.ref, i.price]));

export function teamCost(sel: Selection, prices: PriceBook): number {
  const d = priceOf(prices.drivers);
  const c = priceOf(prices.constructors);
  return (
    sel.driverRefs.reduce((s, r) => s + (d.get(r) ?? 0), 0) +
    sel.constructorRefs.reduce((s, r) => s + (c.get(r) ?? 0), 0)
  );
}

export function validateTeamClient(sel: Selection, prices: PriceBook, budget: number): TeamIssue[] {
  const issues: TeamIssue[] = [];
  const d = priceOf(prices.drivers);
  const c = priceOf(prices.constructors);
  if (sel.driverRefs.length !== DRIVER_COUNT)
    issues.push({ code: "WRONG_DRIVER_COUNT", message: `Pick exactly ${DRIVER_COUNT} drivers (${sel.driverRefs.length} picked).` });
  if (sel.constructorRefs.length !== CONSTRUCTOR_COUNT)
    issues.push({ code: "WRONG_CONSTRUCTOR_COUNT", message: `Pick exactly ${CONSTRUCTOR_COUNT} constructors (${sel.constructorRefs.length} picked).` });
  if (new Set(sel.driverRefs).size !== sel.driverRefs.length || new Set(sel.constructorRefs).size !== sel.constructorRefs.length)
    issues.push({ code: "DUPLICATE_PICK", message: "Each driver and constructor can be picked once." });
  if (sel.driverRefs.some((r) => !d.has(r))) issues.push({ code: "UNKNOWN_DRIVER", message: "A picked driver has no current price." });
  if (sel.constructorRefs.some((r) => !c.has(r)))
    issues.push({ code: "UNKNOWN_CONSTRUCTOR", message: "A picked constructor has no current price." });
  if (sel.captainRef === null || !sel.driverRefs.includes(sel.captainRef))
    issues.push({ code: "CAPTAIN_NOT_IN_TEAM", message: "Choose a captain from your drivers." });
  const cost = teamCost(sel, prices);
  if (cost > budget)
    issues.push({ code: "OVER_BUDGET", message: `Team costs ${formatPrice(cost)}, over the ${formatPrice(budget)} budget.` });
  return issues;
}
