// What a site's own pages (and other modules listing dishes in `requires`) may
// import from dishes' web, as `@/modules/dishes/public` (SPEC 7, decision 0057):
// the reads and the draft's mark, so a site draws its own list of dishes, a
// dish's page and its home page's tiles (`dev plans/contracts/dishes.md` §2).
export { useDish, useDishes } from "./reads";
export type { DishRead } from "./reads";
export { DraftNote } from "./components/DraftNote";
export type { DraftNoteProps } from "./components/DraftNote";
export { DISHES, dishPath } from "./api";
export type { DishCard, DishPart, DishPicture, DishPreview, DishVersion, LiveDish } from "./api";
