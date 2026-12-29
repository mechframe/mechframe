// licensing's typed client (decision 0042): its paths from modules/licensing/openapi.json,
// made into schema.ts by `npm run api:types`. No fetch() in components.
import { createApiClient } from "@/kernel";

import type { paths } from "./schema";

export const { api, useApiQuery, useApiMutation } = createApiClient<paths>();
