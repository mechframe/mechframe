// What a site's own pages (and modules listing download-codes in `requires`) may import from
// its web, as `@/modules/download-codes/public` (SPEC 7, decision 0057): what a code opens,
// for a site that draws `/code` another way.
export { lastOpened, useCode } from "./reads";
export type { Code } from "./reads";
export type { Opened, OpenedFile } from "./api";
