// licensing's typed client (decision 0042): its paths from modules/licensing/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();

/** How the browser leaves for a signed link: a test replaces `go`, as jsdom navigates nowhere. */
export const browser = {
  go: (url: string): void => {
    window.location.assign(url);
  },
};
