/**
 * `/admin/trash` (decision 0134; `dev plans/contracts/revisions.md` §2): what
 * staff deleted, held 30 days: who deleted it, and the day it goes for good.
 * **Restore** puts one back as a draft, with its id; **Delete forever** lets
 * it go now, and asks first. One at a time: no button empties it all.
 *
 * It holds the kinds of thing this person may delete, so the page has no
 * permission of its own; someone who may delete none sees the no-access page,
 * and the sidebar doesn't name it (`AdminFrame`).
 */
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useNavigate } from "react-router";

import { ApiProblem, api } from "../api/client";
import type { components } from "../api/schema";
import { NoAccess } from "../app/pages/KernelPages";
import { said } from "../auth/words";
import { TRASH_REFUSED, backWords } from "../revisions/words";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { Dialog } from "../ui/Dialog";
import { EmptyState } from "../ui/EmptyState";
import { LoadError } from "../ui/LoadError";
import { Table, type Column } from "../ui/Table";
import { useToast } from "../ui/Toast";
import { quoted, when } from "../ui/words";
import { AdminPage } from "./AdminPage";

type Trashed = components["schemas"]["Trashed"];

const TRASH = "/api/kernel/admin/trash";
const ONE = "/api/kernel/admin/trash/{trash_id}";

/** "Jan 29, 2027", in US order (decision 0107). */
const day = (iso: string): string => new Date(iso).toLocaleDateString("en-US", { dateStyle: "medium" });

/** What it goes by: its title, or its kind for one saved without any. */
const called = (thing: Trashed): string => (thing.title ? quoted(thing.title) : `this ${thing.label.toLowerCase()}`);

export default function Trash() {
  const toast = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const list = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [letting, setLetting] = useState<Trashed | null>(null);

  const pages = useInfiniteQuery({
    queryKey: ["get", TRASH, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(TRASH, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });

  const act = async (thing: Trashed, how: "restore" | "forever") => {
    setBusy(thing.id);
    const path = { params: { path: { trash_id: thing.id } } };
    let gone = true;
    try {
      if (how === "restore") {
        const { data: back } = await api.POST("/api/kernel/admin/trash/{trash_id}/restore", path);
        if (!back) throw ApiProblem.unreachable();
        const { link } = back;
        toast({
          tone: "success",
          text: backWords(back),
          returnTo: list,
          ...(link ? { action: { label: "Open", run: () => void navigate(link) } } : {}),
        });
      } else {
        await api.DELETE(ONE, path);
        toast({ tone: "success", text: `${thing.title ? quoted(thing.title) : `The ${thing.label.toLowerCase()}`} is gone for good.`, returnTo: list });
      }
    } catch (error) {
      gone = error instanceof ApiProblem && error.code === "kernel.trash_not_found";
      toast({ tone: "danger", text: error instanceof ApiProblem ? said(error, TRASH_REFUSED) : "That didn't work. Try again.", returnTo: list });
    }
    setLetting(null);
    // What's back is in its own lists and counts again, which are its module's.
    await queryClient.invalidateQueries();
    setBusy(null);
    // Its row went, and the focus with it: the list takes it.
    if (gone) list.current?.focus();
  };

  if (pages.error instanceof ApiProblem && pages.error.status === 403) return <NoAccess />;

  const rows = pages.data?.pages.flatMap((page) => page.items) ?? [];
  const columns: Column<Trashed>[] = [
    {
      key: "title",
      header: "What",
      cell: (thing) => (
        <span className="mf-people-who">
          <span className="mf-people-name">{thing.title || "Untitled"}</span>
          <span className="mf-people-email">{thing.label}</span>
        </span>
      ),
    },
    {
      key: "at",
      header: "Deleted",
      cell: (thing) => (
        <span className="mf-trash-when">
          <time dateTime={thing.at}>{when(thing.at)}</time>
          <span className="mf-people-email">{thing.by ? `By ${thing.by}` : "By someone whose account is gone"}</span>
        </span>
      ),
    },
    {
      key: "until",
      header: "Goes for good",
      cell: (thing) => (
        <>
          <span className="mf-trash-until">Goes for good </span>
          <time dateTime={thing.until}>{day(thing.until)}</time>
        </>
      ),
    },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (thing) => (
        <span className="mf-trash-actions">
          <Button
            size="small"
            disabled={busy !== null}
            aria-label={`Restore ${called(thing)}`}
            onClick={() => {
              void act(thing, "restore");
            }}
          >
            Restore
          </Button>
          <Button
            size="small"
            disabled={busy !== null}
            aria-label={`Delete forever ${called(thing)}`}
            onClick={() => {
              setLetting(thing);
            }}
          >
            Delete forever
          </Button>
        </span>
      ),
    },
  ];

  return (
    <AdminPage page="Trash" title="Trash" lead="What you delete waits here for 30 days, then goes for good. What you restore comes back as a draft, or goes back into what it was part of.">
      {pages.error && !pages.data ? (
        <LoadError what="The trash" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : pages.isPending ? (
        <p className="mf-needs-clear">Loading…</p>
      ) : (
        <div ref={list} tabIndex={-1} role="group" aria-label="In the trash" className="mf-trash">
          {rows.length === 0 ? (
            // In a card with its padding, not an empty table in a flush one, so the kit draws its dashed box.
            <Card>
              <EmptyState title="Trash is empty">Delete something and it waits here for 30 days, in case you want it back.</EmptyState>
            </Card>
          ) : (
            <Card flush>
              <Table
                caption="In the trash, the last deleted first"
                captionHidden
                columns={columns}
                rows={rows}
                rowKey={(thing) => thing.id}
                rowHeader="title"
                stacks
              />
            </Card>
          )}
          {pages.isFetchNextPageError ? (
            <LoadError what="The rest of the trash" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
          ) : pages.error ? (
            <LoadError what="The trash" error={pages.error} onRetry={() => void pages.refetch()} />
          ) : pages.hasNextPage ? (
            <div className="mf-moderation-more">
              <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
                {pages.isFetchingNextPage ? "Loading…" : "Show more"}
              </Button>
            </div>
          ) : null}
        </div>
      )}
      {letting ? (
        <Dialog
          title={`Delete ${called(letting)} forever?`}
          returnTo={list}
          onClose={() => {
            if (busy === null) setLetting(null);
          }}
        >
          <p className="mf-dialog-lead">It goes now, with every version of it. This can&rsquo;t be undone.</p>
          <div className="mf-dialog-actions">
            <Button
              disabled={busy !== null}
              onClick={() => {
                setLetting(null);
              }}
            >
              Keep it in Trash
            </Button>
            <Button
              variant="primary"
              disabled={busy !== null}
              onClick={() => {
                void act(letting, "forever");
              }}
            >
              {busy === letting.id ? "Deleting…" : "Delete forever"}
            </Button>
          </div>
        </Dialog>
      ) : null}
    </AdminPage>
  );
}
