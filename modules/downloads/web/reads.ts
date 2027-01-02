// downloads' public reads as hooks (`dev plans/contracts/marketplace.md` §2 C): a
// site's own account and key pages draw from these, as VM Website's Downloads does,
// and so does a module that lists downloads in `requires` (`public.ts`, decision 0057).
import { useQueryClient } from "@tanstack/react-query";

import { FILE_LINK, KEY, KEY_LINK, MINE, useApiMutation, useApiQuery } from "./api";

/**
 * The signed-in account's downloads: each file once, with its uses left. While
 * the site keeps them out of accounts, `in_account` is false and there are none.
 */
export function useMyDownloads({ enabled = true }: { enabled?: boolean } = {}) {
  return useApiQuery("get", MINE, {}, { enabled });
}

/**
 * Makes a link to one of the account's files: `mutate({ params: { path: { file_id } } })`
 * answers `{ url, expires_at, uses_left }`, a link that downloads it for a few
 * minutes, and spends one of a purchase's uses. A refusal is an ApiProblem: 409
 * `downloads.used_up` with none left, 409 `downloads.held` while the buyer's bank has the
 * payment or once it gave it back to them (`held` and `lost` on its row), 403 `kernel.no_access`. The list is read again after.
 */
export function useDownloadLink() {
  const queryClient = useQueryClient();
  return useApiMutation("post", FILE_LINK, {
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["get", MINE] });
    },
  });
}

/**
 * The file an emailed key opens, and a way to make its link: `link.mutate()`
 * spends one of the purchase's uses and answers the link; 409 `downloads.used_up`
 * with none left, 409 `downloads.held` while the buyer's bank has the payment or once it gave
 * it back to them (`held` and `lost`), 410
 * `downloads.revoked` once it was refunded or revoked. An unknown key is
 * an ApiProblem, 404 `downloads.key_not_found`.
 */
export function useKey(key: string) {
  const queryClient = useQueryClient();
  const params = { params: { path: { key } } };
  const read = useApiQuery("get", KEY, params, { enabled: key !== "", retry: false });
  const made = useApiMutation("post", KEY_LINK, {
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["get", KEY, params] });
    },
  });
  const mutate = () => {
    made.mutate(params);
  };
  return { ...read, link: { ...made, mutate, mutateAsync: () => made.mutateAsync(params) } };
}
