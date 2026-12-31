// Marketplace › Download codes, /admin/download-codes (`dev plans/contracts/download-codes.md`
// §2): codes made for what's sold or handed out, printed, looked up and stopped.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { AdminPage, ApiProblem, Button, Card, EmptyState, LinkButton, LoadError, Pill, Table, failureWords, useToast, type Column } from "@/kernel";

import { BATCH, BATCHES, PATH, START, STOP, api, day, many, type BatchView, type State } from "../api";
import { BatchDialog } from "../components/BatchDialog";
import { GetDialog } from "../components/GetDialog";
import { LookUp } from "../components/LookUp";
import "../download-codes.css";

type Open = { what: "make" } | { what: "change"; batch: BatchView } | { what: "get"; batch: BatchView };

const KEY = ["get", BATCHES, "pages"] as const;
const STATES: Record<State, { words: string; tone: "success" | "neutral" | "info" }> = {
  on: { words: "On", tone: "success" },
  stopped: { words: "Stopped", tone: "neutral" },
  ended: { words: "Ended", tone: "neutral" },
  used: { words: "All opened", tone: "info" },
};

function useBatches() {
  return useInfiniteQuery({
    queryKey: KEY,
    initialPageParam: "",
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(BATCHES, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export default function AdminDownloadCodes() {
  const queries = useQueryClient();
  const toast = useToast();
  const listed = useBatches();
  const [open, setOpen] = useState<Open | null>(null);
  const [busy, setBusy] = useState(false);
  const batches = listed.data?.pages.flatMap((page) => page.items) ?? [];
  const again = () => queries.invalidateQueries({ queryKey: KEY });
  const close = () => {
    setOpen(null);
  };

  const flip = async (batch: BatchView) => {
    const stopping = batch.state !== "stopped";
    setBusy(true);
    try {
      await api.POST(stopping ? STOP : START, { params: { path: { batch_id: batch.id } } });
      toast({ tone: "success", text: stopping ? "Stopped. What somebody opened already stays theirs." : "They open again." });
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      await again();
      setBusy(false);
    }
  };

  const columns: readonly Column<BatchView>[] = [
    {
      key: "name",
      header: "What they're for",
      cell: ({ name, files }) => (
        <span className="mf-codes-words">
          <span>{name}</span>
          <span className="mf-codes-quiet">{files.map((file) => file.title).join(", ") || "No files"}</span>
        </span>
      ),
    },
    {
      key: "opened",
      header: "Opened",
      cell: ({ shared, count, opened, ends_at, state }) => (
        <span className="mf-codes-words">
          <span>
            {opened.toLocaleString("en-US")} of {many(count, shared ? "person" : "code", shared ? "people" : "codes")}
          </span>
          {ends_at ? (
            <span className="mf-codes-quiet">
              {state === "ended" ? "Ended" : "Until"} {day(ends_at)}
            </span>
          ) : null}
        </span>
      ),
    },
    { key: "state", header: "State", cell: ({ state }) => <Pill tone={STATES[state].tone}>{STATES[state].words}</Pill> },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (batch) => (
        <span className="mf-codes-buttons">
          <Button
            size="small"
            aria-label={`Get the codes for ${batch.name}`}
            onClick={() => {
              setOpen({ what: "get", batch });
            }}
          >
            Get the codes
          </Button>
          <Button
            size="small"
            aria-label={`Change ${batch.name}`}
            onClick={() => {
              setOpen({ what: "change", batch });
            }}
          >
            Change
          </Button>
          <Button size="small" aria-label={`${batch.state === "stopped" ? "Start" : "Stop"} ${batch.name}`} disabled={busy} onClick={() => void flip(batch)}>
            {batch.state === "stopped" ? "Start" : "Stop"}
          </Button>
        </span>
      ),
    },
  ];

  return (
    <AdminPage
      page="Download codes"
      title="Download codes"
      lead="A code on a CD, a tag or a card. Whoever has it gets the files, with no account."
      actions={
        <>
          <LinkButton to={PATH}>See the page</LinkButton>
          <Button
            variant="primary"
            onClick={() => {
              setOpen({ what: "make" });
            }}
          >
            Make codes
          </Button>
        </>
      }
    >
      <div className="mf-codes-admin">
        {listed.error && !listed.data ? (
          <LoadError what="Your codes" error={listed.error} onRetry={() => void listed.refetch()} />
        ) : listed.data ? (
          <Card flush>
            <Table
              caption="Your codes, the newest first"
              captionHidden
              columns={columns}
              rows={batches}
              rowKey={({ id }) => id}
              rowHeader="name"
              stacks
              empty={<EmptyState title="No codes yet">Make some for a CD, a shirt or a show, then print them.</EmptyState>}
            />
          </Card>
        ) : (
          <p role="status" className="mf-codes-quiet">
            Loading…
          </p>
        )}
        {listed.isFetchNextPageError ? (
          <LoadError what="The older ones" error={listed.error} onRetry={() => void listed.fetchNextPage()} />
        ) : listed.hasNextPage ? (
          <div>
            <Button disabled={listed.isFetchingNextPage} onClick={() => void listed.fetchNextPage()}>
              Show older ones
            </Button>
          </div>
        ) : null}
        {batches.length > 0 ? <LookUp /> : null}
      </div>
      {open === null ? null : open.what === "get" ? (
        <GetDialog batch={open.batch} onClose={close} />
      ) : (
        <BatchDialog
          batch={open.what === "change" ? open.batch : undefined}
          onStale={() => void again()}
          onDone={(saved) => {
            void again();
            // New ones are to be printed next, so that's what opens.
            if (open.what === "make" && saved) setOpen({ what: "get", batch: saved });
            else close();
            toast({ tone: "success", text: open.what === "make" ? "They're made, and they work now." : "They're changed." });
          }}
          onDelete={async (batch) => {
            await api.DELETE(BATCH, { params: { path: { batch_id: batch.id } } });
            await again();
            close();
            toast({ tone: "success", text: "They're deleted." });
          }}
          onClose={close}
        />
      )}
    </AdminPage>
  );
}
