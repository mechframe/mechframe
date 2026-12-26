// Pinning and unpinning a message (`dev plans/contracts/community-pins.md` §2), from the feed
// or the list of them. The answer is put in place at once; how many are pinned now comes from
// the socket (`hearPins`) or, should it be away, from the channels read again.
import { useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { ApiProblem, useToast } from "@/kernel";

import { PIN, api, keys, type MessageView } from "./api";
import { siteWords } from "./failure";
import { apply, unpinned } from "./live";
import { readPinsAgain } from "./reads";

/**
 * Pins `message` in the channel `slug`, or unpins it: whether it's done. One press at a time; a
 * refusal says why in a note.
 */
export function usePinning(slug: string): (message: MessageView, pinned: boolean) => Promise<boolean> {
  const client = useQueryClient();
  const toast = useToast();
  const busy = useRef(false);
  return async (message, pinned) => {
    if (busy.current) return false;
    busy.current = true;
    const which = { params: { path: { id: message.id } } };
    let done = false;
    try {
      if (pinned) {
        const { data } = await api.PUT(PIN, which);
        if (data) apply(client, slug, { type: "message.changed", message: data.message });
      } else {
        await api.DELETE(PIN, which);
        unpinned(client, slug, message.id);
      }
      done = true;
    } catch (error) {
      if (!pinned && error instanceof ApiProblem && error.status === 404) {
        // Deleted or hidden a moment ago: its pin went with it, and the feed may not have heard.
        unpinned(client, slug, message.id);
        void client.invalidateQueries({ queryKey: keys.page(slug) });
        done = true;
      } else {
        const why = error instanceof ApiProblem && error.status < 500 ? siteWords(error) : "";
        toast({ tone: "danger", text: why || `That message wasn't ${pinned ? "pinned" : "unpinned"}. Try again in a moment.` });
      }
    } finally {
      busy.current = false;
    }
    // Refused, it may have gone, or they may not pin here any more: read again too.
    readPinsAgain(client, slug);
    void client.invalidateQueries({ queryKey: keys.overview });
    return done;
  };
}
