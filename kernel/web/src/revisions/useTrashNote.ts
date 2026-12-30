/**
 * The note an editor or a list shows once its delete went through (decision
 * 0134): "“Spring tour” moved to Trash." with **Undo** right there.
 *
 * Undo finds the thing in the trash and puts it back, with its id, as a draft,
 * then says so, with what couldn't come back and a way to open it. A module's
 * delete route answers as it always did: nothing about the trash is in it.
 *
 *     const trashed = useTrashNote();
 *     await api.DELETE("/api/blog/admin/posts/{id}", …);
 *     trashed({ type: "blog.post", id: post.id, title: post.title });
 *
 * The notes outlive the page they were asked from, so an editor that moves to
 * its list says it on the way.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, type RefObject } from "react";
import { useNavigate } from "react-router";

import { ApiProblem, api } from "../api/client";
import { said } from "../auth/words";
import { useToast } from "../ui/Toast";
import { quoted } from "../ui/words";
import { TRASH_REFUSED, backWords } from "./words";

export type TrashedThing = {
  /** Its content type, as the module's source names it: "blog.post". */
  type: string;
  id: string;
  title: string;
  /** Where focus goes once the note is closed or its Undo pressed, when the page still has it. */
  returnTo?: RefObject<HTMLElement | null>;
};

export function useTrashNote(): (thing: TrashedThing) => void {
  const toast = useToast();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return useCallback(
    ({ type, id, title, returnTo }: TrashedThing) => {
      const kept = returnTo ? { returnTo } : {};
      const undo = async () => {
        try {
          const { data } = await api.GET("/api/kernel/admin/trash", { params: { query: { type, thing: id, limit: 1 } } });
          const [row] = data?.items ?? [];
          if (!row) {
            toast({ ...kept, text: TRASH_REFUSED["kernel.trash_not_found"] ?? "" });
            return;
          }
          const { data: back } = await api.POST("/api/kernel/admin/trash/{trash_id}/restore", { params: { path: { trash_id: row.id } } });
          if (!back) throw ApiProblem.unreachable();
          const { link } = back;
          toast({
            ...kept,
            tone: "success",
            text: backWords(back),
            ...(link ? { action: { label: "Open", run: () => void navigate(link) } } : {}),
          });
        } catch (error) {
          const words = error instanceof ApiProblem ? said(error, TRASH_REFUSED) : "";
          toast({ ...kept, tone: "danger", text: `${quoted(title)} couldn't be brought back. ${words}`.trim() });
        }
        // Every list and count it's in again, or gone from: they're the modules' own.
        await queryClient.invalidateQueries();
      };
      toast({ ...kept, tone: "success", text: `${quoted(title)} moved to Trash.`, action: { label: "Undo", run: () => void undo() } });
    },
    [toast, queryClient, navigate],
  );
}
