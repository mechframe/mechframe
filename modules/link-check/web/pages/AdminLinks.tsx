// Links, /admin/links (`dev plans/contracts/link-check.md` §2): how many of the site's links
// go nowhere, and the links, the broken ones first. A link opened says what's wrong with it
// and each page it's on (`LinkDialog`).
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import { AdminPage, Attention, Button, Card, LoadError, Pill, SearchBox, Select, Table, TimeAgo, failureWords, useToast, type Column } from "@/kernel";

import { LinkDialog } from "../LinkDialog";
import { LIST, SUMMARY, api, count, isShow, onWords, plural, standing, standsWords, useApiQuery, type LinkView, type Show, type Summary } from "../api";
import "../link-check.css";

/** How often the page asks again while a check is going on. */
const BUSY_MS = 3_000;

const busy = (now: Summary | undefined): boolean => now !== undefined && (now.looked.running || now.waiting > 0);

function Standing({ now, asking, onCheck }: { now: Summary; asking: boolean; onCheck: () => void }) {
  const { at, running, failed, pages_over: pages, links_over: links } = now.looked;
  const over = [pages > 0 ? plural(pages, "page") : "", links > 0 ? plural(links, "address", "addresses") : ""].filter(Boolean).join(" and ");
  return (
    <Card
      title="How the links stand"
      actions={
        <Button variant={at === null ? "primary" : "secondary"} disabled={asking || busy(now)} onClick={onCheck}>
          {busy(now) ? "Checking…" : at === null ? "Check the links" : "Check now"}
        </Button>
      }
    >
      <p className="mf-link-check-stands">{standsWords(now)}</p>
      <p className="mf-link-check-aside" role="status">
        {running ? "Reading every page. " : now.waiting > 0 ? `Asking other sites about ${count(now.waiting)} more. ` : null}
        {at === null ? (
          "It reads every page of the site, and finds the links, pictures and players on them that go nowhere. Nothing on a page is changed."
        ) : (
          <>
            {`${plural(now.links, "link or picture", "links and pictures")} on ${plural(now.pages, "page")}. Last checked `}
            <TimeAgo at={at} />. It checks again each night, and asks other sites about a good link once a week.
          </>
        )}
      </p>
      {over ? <p className="mf-link-check-aside">{`There were ${over} more than one check takes, so they aren't here.`}</p> : null}
      {failed === "not_served" ? (
        <Attention
          tone="danger"
          what="The site's jobs can't read its pages"
          why="Its worker isn't told what they are. In the site's backend/app/worker.py, give create_worker the same site= as create_app, then deploy."
        />
      ) : failed === "error" ? (
        <Attention tone="danger" what="The last check broke before it finished" why="What's here may be old. Check again, and if it breaks again, System says why." />
      ) : null}
    </Card>
  );
}

/** What an empty list says, for what was asked of it. */
function nothing(now: Summary | undefined, q: string, show: Show | null): string {
  if (now?.looked.at === null) return "Check the links, and they show here.";
  if (q) return `Nothing here for “${q}”.`;
  if (show === "broken") return "Nothing's broken.";
  if (show === "unsure") return "Every site gave a clear answer.";
  if (show === "fine") return "Nobody has called a link fine as it is.";
  return "No page has a link or a picture to check.";
}

function List({ now }: { now: Summary | undefined }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  const [opened, setOpened] = useState<LinkView | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const asked = params.get("show");
  const show = isShow(asked) ? asked : null;

  const query = { ...(q ? { q } : {}), ...(show ? { show } : {}) };
  const links = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the links.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const rows = links.data?.pages.flatMap((page) => page.items) ?? [];

  const columns: readonly Column<LinkView>[] = [
    {
      key: "link",
      header: "Link",
      cell: (link) => (
        <span className="mf-link-check-link">
          <span>{link.address}</span>
          <span className="mf-link-check-where">{onWords(link)}</span>
        </span>
      ),
    },
    {
      key: "stands",
      header: "How it stands",
      cell: (link) => {
        const { tone, label } = standing(link);
        return <Pill tone={tone}>{label}</Pill>;
      },
    },
    { key: "since", header: "Since", cell: (link) => (link.since === null ? "" : <TimeAgo at={link.since} />) },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (link) => (
        <Button
          size="small"
          aria-label={`See where it is: ${link.address}`}
          onClick={() => {
            setOpened(link);
          }}
        >
          See where it is
        </Button>
      ),
    },
  ];
  const counts: [Show, string, number][] = [
    ["broken", "Broken", now?.broken ?? 0],
    ["unsure", "Couldn't tell", now?.unsure ?? 0],
    ["fine", "Fine as they are", now?.fine ?? 0],
  ];

  return (
    <section aria-labelledby="link-check-links" className="mf-link-check-list">
      <h2 id="link-check-links" ref={heading} tabIndex={-1} className="mf-link-check-heading">
        The links
      </h2>
      <form
        role="search"
        className="mf-link-check-search"
        onSubmit={(event) => {
          event.preventDefault();
          setQ(typed.trim());
        }}
      >
        <SearchBox
          label="Search by address"
          value={typed}
          maxLength={200}
          onChange={(event) => {
            setTyped(event.target.value);
            if (event.target.value === "") setQ("");
          }}
        />
        <Button type="submit">Search</Button>
        <Select
          aria-label="Which links"
          value={show ?? ""}
          onChange={(event) => {
            const next = event.target.value;
            setParams(
              (before) => {
                const after = new URLSearchParams(before);
                if (next) after.set("show", next);
                else after.delete("show");
                return after;
              },
              { replace: true },
            );
          }}
        >
          <option value="">Every link</option>
          {counts.map(([key, label, n]) => (
            <option key={key} value={key}>
              {`${label} (${count(n)})`}
            </option>
          ))}
        </Select>
      </form>
      {links.error && !links.data ? (
        <LoadError what="The links" error={links.error} onRetry={() => void links.refetch()} />
      ) : (
        <Card flush>
          <Table
            caption="The site's links, the broken ones first"
            captionHidden
            columns={columns}
            rows={rows}
            rowKey={(link) => link.id}
            rowHeader="link"
            stacks
            empty={<p className="mf-link-check-empty">{links.isPending ? "Loading…" : nothing(now, q, show)}</p>}
          />
        </Card>
      )}
      {links.isFetchNextPageError ? (
        <LoadError what="The other links" error={links.error} onRetry={() => void links.fetchNextPage()} />
      ) : links.error && links.data ? (
        <LoadError what="The links" error={links.error} onRetry={() => void links.refetch()} />
      ) : links.hasNextPage ? (
        <Button disabled={links.isFetchingNextPage} onClick={() => void links.fetchNextPage()}>
          {links.isFetchingNextPage ? "Loading…" : "Show more"}
        </Button>
      ) : null}
      {opened ? (
        <LinkDialog
          key={opened.id}
          link={opened}
          returnTo={heading}
          onChanged={async () => {
            void queryClient.invalidateQueries({ queryKey: ["get", SUMMARY] });
            await queryClient.invalidateQueries({ queryKey: ["get", LIST] });
            // TanStack tells the page in a timer of its own, after the read is in.
            await new Promise((shown) => setTimeout(shown));
          }}
          onClose={(said) => {
            setOpened(null);
            if (said) toast({ tone: "success", text: said });
          }}
        />
      ) : null}
    </section>
  );
}

export default function AdminLinks() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const read = useApiQuery("get", SUMMARY, {}, { refetchInterval: ({ state: { data } }) => (busy(data) ? BUSY_MS : false) });
  const now = read.data;

  // The rows change as a look ends and as each other site answers: read them again then.
  const seen = now ? [now.looked.at, now.links, now.broken, now.unsure, now.waiting].join(" ") : null;
  const last = useRef<string | null>(null);
  useEffect(() => {
    if (last.current !== null && seen !== null && last.current !== seen) void queryClient.invalidateQueries({ queryKey: ["get", LIST] });
    if (seen !== null) last.current = seen;
  }, [seen, queryClient]);

  const check = async () => {
    setAsking(true);
    try {
      const { data } = await api.POST("/api/link-check/admin/check");
      if (data) queryClient.setQueryData(["get", SUMMARY, {}], data);
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setAsking(false);
    }
  };

  return (
    <AdminPage page="Links" title="Links" lead="The links, pictures and players on the site that go nowhere, and the pages they're on.">
      <div className="mf-link-check">
        {read.error && !now ? <LoadError what="How the links stand" error={read.error} onRetry={() => void read.refetch()} /> : null}
        {now ? <Standing now={now} asking={asking} onCheck={() => void check()} /> : null}
        <List now={now} />
      </div>
    </AdminPage>
  );
}
