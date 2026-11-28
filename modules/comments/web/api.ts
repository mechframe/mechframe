// comments' typed clients (decision 0042): its paths from modules/comments/openapi.json,
// made into schema.ts by `npm run api:types`, and the kernel's for a report. No
// fetch() in components.
import { createApiClient, type KernelPaths } from "@/kernel";

import type { components, paths } from "./schema";

export const { api, useApiQuery } = createApiClient<paths>();
export const { api: kernelApi } = createApiClient<KernelPaths>();

export type Thread = components["schemas"]["Thread"];
export type ThreadComment = components["schemas"]["ThreadComment"];
export type Queue = components["schemas"]["Queue"];
export type QueuedComment = components["schemas"]["QueuedComment"];

export const THREAD = "/api/comments";
export const QUEUE = "/api/comments/admin";
export const DECIDE = "/api/comments/admin/{id}/{verdict}";
export const REPORT = "/api/kernel/moderation/reports";

/** The content type a comment is, as item references and reactions name it. */
export const COMMENT = "comments.comment";

export type Sort = "top" | "newest";
export type Status = "waiting" | "approved" | "spam";
