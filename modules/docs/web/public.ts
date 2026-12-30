// What a site's own pages (and other modules listing docs in `requires`) may import
// from docs' web, as `@/modules/docs/public` (SPEC 7, decision 0057): the reads, a
// guide's parts for a page of the site's own look, and the block of code to copy,
// for a homepage that shows the same command.
export { CodeBlock } from "./components/CodeBlock";
export type { CodeBlockProps } from "./components/CodeBlock";
export { GuideParts } from "./components/GuideParts";
export { DOCS } from "./api";
export type { DocsMenu, Guide, GuideLink, GuidePart } from "./api";
export { useDocsMenu, useGuide, useGuideSearch, type GuideSearch } from "./reads";
