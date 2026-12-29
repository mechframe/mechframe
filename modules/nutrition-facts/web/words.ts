// A panel in words, the same ones the server copy prints (`public.py`'s
// ESTIMATE and DAILY_VALUE; tests/backend/test_hooks.py holds them together).
import type { PanelRow, PanelSource } from "./api";

export const ESTIMATE = "“est.” marks an estimate: a number worked out, not measured.";
export const DAILY_VALUE = "The % Daily Value tells you how much a nutrient in a serving of food contributes to a daily diet. 2,000 calories a day is used for general nutrition advice.";

/** A row's name and amount as the label sets them: added sugars read "Includes 10 g Added Sugars", with no amount beside. */
export function rowWords(row: Pick<PanelRow, "key" | "name" | "amount">): { name: string; amount: string } {
  return row.key === "added_sugars" ? { name: `Includes ${row.amount} Added Sugars`, amount: "" } : { name: row.name, amount: row.amount };
}

/** A day in US order: "December 14, 2026". */
export function dayWords(day: string): string {
  const at = new Date(`${day}T00:00:00Z`);
  return Number.isNaN(at.getTime()) ? day : at.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
}

/** A source as a page says it: "A food database: USDA FoodData Central". */
export function sourceWords(source: Pick<PanelSource, "words" | "name">): string {
  return `${source.words}: ${source.name}`;
}
