// docs' typed clients (decision 0042): its paths from modules/docs/openapi.json,
// made into schema.ts by `npm run api:types`, and the kernel's for site search.
// No fetch() in components.
import { createApiClient, type KernelPaths, type LinkEntry } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery } = createApiClient<paths>();
export const { useApiQuery: useKernelQuery } = createApiClient<KernelPaths>();

type Schemas = components["schemas"];
export type Guide = Schemas["Guide"];
export type GuidePart = Guide["parts"][number];
export type GuideLink = Schemas["GuideLink"];
export type DocsMenu = Schemas["DocsMenu"];
export type MenuSection = Schemas["DocsMenuSection"];
export type MenuPage = Schemas["DocsMenuPage"];

/** Where the guides are. */
export const DOCS = "/docs";
export const MENU = "/api/docs/menu";
export const PAGE = "/api/docs/page";
export const SEARCH = "/api/kernel/search";
/** The guides, as site search names them. */
export const CONTENT_TYPE = "docs.page";

/** Docs in the header's menu, while the site has a guide (decision 0056). */
export async function headerLink(): Promise<LinkEntry[]> {
  const { data } = await api.GET(MENU);
  return data?.sections.length ? [{ label: "Docs", to: DOCS }] : [];
}
