// Old addresses, /admin/redirects (`dev plans/contracts/redirects.md` §2): what's asked for
// and isn't here, then each old address and where it goes, one added at a time or as a list.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { AdminPage, Button, Card, LoadError, Pill, SearchBox, Table, TimeAgo, failureWords, useToast, type Column } from "@/kernel";

import { LIST, MISSED, api, askedWords, count, readAgain, takesWords, useApiQuery, type MissedView, type RedirectView } from "../api";
import { ListDialog } from "../components/ListDialog";
import { RedirectDialog } from "../components/RedirectDialog";
import "../redirects.css";

/** What's open over the page. */
type Open = { what: "add"; old?: string } | { what: "change"; redirect: RedirectView } | { what: "list" };

const TROUBLE = {
  not_used: { tone: "neutral", label: "Not used: this site has a page there" },
  nowhere: { tone: "danger", label: "Goes nowhere: there's no page there" },
} as const;

function Missed({ onSend }: { onSend: (path: string) => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [leaving, setLeaving] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const read = useApiQuery("get", MISSED, {});
  const rows = read.data?.items ?? [];

  const leave = async (path: string) => {
    setLeaving(path);
    try {
      await api.POST("/api/redirects/admin/missed/leave", { body: { path } });
      await readAgain(queryClient, MISSED);
      toast({ tone: "success", text: `${path} isn't said again.` });
      // Its row went, and the focus with it.
      if (document.activeElement === document.body) heading.current?.focus();
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setLeaving(null);
    }
  };
  const columns: readonly Column<MissedView>[] = [
    { key: "path", header: "Address", cell: ({ path }) => <span className="mf-redirects-address">{path}</span> },
    { key: "asked", header: "Asked for", cell: askedWords },
    { key: "last", header: "Last", cell: ({ last_at: at }) => <TimeAgo at={at} /> },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: ({ path }) => (
        <span className="mf-redirects-actions">
          <Button size="small" aria-label={`Leave it: ${path}`} disabled={leaving !== null} onClick={() => void leave(path)}>
            Leave it
          </Button>
          <Button
            size="small"
            variant="primary"
            aria-label={`Send it on: ${path}`}
            onClick={() => {
              onSend(path);
            }}
          >
            Send it on
          </Button>
        </span>
      ),
    },
  ];
  return (
    <section aria-labelledby="missed" className="mf-redirects-part">
      <h2 id="missed" ref={heading} tabIndex={-1} className="mf-redirects-heading">
        Asked for, and not here
      </h2>
      <p className="mf-redirects-aside">Addresses that people and search engines came to and found nothing at. Who they were isn&apos;t kept.</p>
      {read.error && !read.data ? (
        <LoadError what="What was asked for" error={read.error} onRetry={() => void read.refetch()} />
      ) : (
        <Card flush>
          <Table
            caption="Addresses asked for that aren't here, the most asked first"
            captionHidden
            columns={columns}
            rows={rows}
            rowKey={({ path }) => path}
            rowHeader="path"
            stacks
            empty={<p className="mf-redirects-empty">{read.isPending ? "Loading…" : "Nothing so far."}</p>}
          />
        </Card>
      )}
    </section>
  );
}

function Sent({ onChange }: { onChange: (redirect: RedirectView) => void }) {
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  const query = q ? { q } : {};
  const list = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the list.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const rows = list.data?.pages.flatMap((page) => page.items) ?? [];
  const columns: readonly Column<RedirectView>[] = [
    {
      key: "old",
      header: "Old address",
      cell: (one) => (
        <span className="mf-redirects-address">
          <span>{one.old}</span>
          {one.under ? <span className="mf-redirects-small">{takesWords(one)}</span> : null}
        </span>
      ),
    },
    {
      key: "to",
      header: "Goes to",
      cell: (one) => (
        <span className="mf-redirects-address">
          <a href={one.to} target="_blank" rel="noreferrer">
            {one.to}
          </a>
          {one.trouble === null ? null : <Pill tone={TROUBLE[one.trouble].tone}>{TROUBLE[one.trouble].label}</Pill>}
        </span>
      ),
    },
    {
      key: "used",
      header: "Used",
      cell: ({ used, used_at: at }) =>
        at === null ? (
          "Not yet"
        ) : (
          <span className="mf-redirects-address">
            <span>{used === 1 ? "Once" : `${count(used)} times`}</span>
            <span className="mf-redirects-small">
              <TimeAgo at={at} />
            </span>
          </span>
        ),
    },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (one) => (
        <Button
          size="small"
          aria-label={`Change it: ${one.old}`}
          onClick={() => {
            onChange(one);
          }}
        >
          Change it
        </Button>
      ),
    },
  ];
  const failed = list.error && !list.isFetchNextPageError ? <LoadError what="The old addresses" error={list.error} onRetry={() => void list.refetch()} /> : null;
  return (
    <section aria-labelledby="redirects-sent" className="mf-redirects-part">
      <h2 id="redirects-sent" className="mf-redirects-heading">
        Sent on
      </h2>
      <form
        role="search"
        className="mf-redirects-search"
        onSubmit={(event) => {
          event.preventDefault();
          setQ(typed.trim());
        }}
      >
        <SearchBox
          label="Search by either address"
          value={typed}
          maxLength={200}
          onChange={(event) => {
            setTyped(event.target.value);
            if (event.target.value === "") setQ("");
          }}
        />
        <Button type="submit">Search</Button>
      </form>
      {failed}
      {list.error && !list.data ? null : (
        <Card flush>
          <Table
            caption="Old addresses and where each goes, newest first"
            captionHidden
            columns={columns}
            rows={rows}
            rowKey={(one) => one.id}
            rowHeader="old"
            stacks
            empty={
              <p className="mf-redirects-empty">
                {list.isPending ? "Loading…" : q ? `Nothing here for “${q}”.` : "None yet. Add the addresses an older site had, or a page had before it moved."}
              </p>
            }
          />
        </Card>
      )}
      {list.isFetchNextPageError ? (
        <LoadError what="The other addresses" error={list.error} onRetry={() => void list.fetchNextPage()} />
      ) : list.hasNextPage ? (
        <Button disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>
          {list.isFetchingNextPage ? "Loading…" : "Show more"}
        </Button>
      ) : null}
    </section>
  );
}

export default function AdminRedirects() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState<Open | null>(null);
  const add = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(null);
  };
  /** Says so and reads both lists again; done once they're in. */
  const changed = async (said: string) => {
    toast({ tone: "success", text: said });
    await readAgain(queryClient, LIST, MISSED);
  };
  return (
    <AdminPage
      page="Old addresses"
      title="Old addresses"
      lead="Links to pages that moved, or that an older site had, and where each lands now. A page that's here always wins."
      actions={
        <>
          <Button
            onClick={() => {
              setOpen({ what: "list" });
            }}
          >
            Add a list
          </Button>
          <Button
            ref={add}
            variant="primary"
            onClick={() => {
              setOpen({ what: "add" });
            }}
          >
            Add one
          </Button>
        </>
      }
    >
      <div className="mf-redirects">
        <Missed
          onSend={(old) => {
            setOpen({ what: "add", old });
          }}
        />
        <Sent
          onChange={(redirect) => {
            setOpen({ what: "change", redirect });
          }}
        />
      </div>
      {open === null ? null : open.what === "list" ? (
        <ListDialog
          onAdded={(said, all) => {
            void changed(said);
            if (all) setOpen((now) => (now === open ? null : now)); // another may be open by now
          }}
          onClose={close}
        />
      ) : (
        <RedirectDialog
          redirect={open.what === "change" ? open.redirect : undefined}
          old={open.what === "add" ? open.old : undefined}
          returnTo={add}
          onDone={async (said) => {
            await changed(said); // its row goes first, so the focus isn't left on it
            setOpen((now) => (now === open ? null : now));
          }}
          onStale={() => void readAgain(queryClient, LIST)}
          onClose={close}
        />
      )}
    </AdminPage>
  );
}
