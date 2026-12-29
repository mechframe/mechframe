// What a site's own pages (and other modules listing nutrition-facts in
// `requires`) may import from its web, as `@/modules/nutrition-facts/public`
// (SPEC 7, decision 0057): the live panels for some things, the panel drawn as
// the US label reads, and their types.
export { NutritionPanel } from "./components/NutritionPanel";
export type { NutritionPanelProps } from "./components/NutritionPanel";
export { MAX_ASKED, useNutrition } from "./reads";
export type { LivePanel, PanelRow, PanelSource } from "./api";
