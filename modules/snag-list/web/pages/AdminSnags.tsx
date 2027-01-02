// The Snag list, /admin/snags (`dev plans/contracts/snag-list.md` §2): what's to fix, what's
// fixed and to be looked at, and what's done, each with its page, its spot and its screen.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import { AdminPage, ApiProblem, Attention, Button, Card, Chip, LoadError, Table, TimeAgo, failureWords, useColorScheme, useToast, type Column } from "@/kernel";

import { LIST, STATE_WORDS, api, change, count, narrower, readAgain, screenWords, seenAt, themeWords, thingWords, type SnagView, type State } from "../api";
import { ChangeDialog } from "../components/ChangeDialog";
import { TextDialog } from "../components/TextDialog";
import { leftAlone } from "../focus";
import { hideFlag, useFlagHidden } from "../kept";
import "../snag-list.css";

type Shown = { state: State; label: string; none: string };
const TO_FIX: Shown = { state: "fix", label: STATE_WORDS.fix, none: "Nothing to fix. Open a page of the site and press the flag at its left edge to say what's wrong there." };
const STATES: readonly Shown[] = [
  TO_FIX,
  { state: "check", label: STATE_WORDS.check, none: "Nothing to look at. What's marked fixed waits here until somebody has seen it's good." },
  { state: "done", label: STATE_WORDS.done, none: "Nothing done yet. What's done is kept here for 90 days." },
];

/** What comes next for one: the state it goes to, the button, and what's said after. */
const NEXT: Record<State, readonly { to: State; press: string; said: string }[]> = {
  fix: [{ to: "check", press: "Mark fixed", said: "It's to be checked now." }],
  check: [
    { to: "done", press: "It's good", said: "It's done." },
    { to: "fix", press: "Still wrong", said: "It's to fix again." },
  ],
  done: [{ to: "fix", press: "Open again", said: "It's to fix again." }],
};

/** Its page in a window as wide as it was seen in. */
function openAsWide(one: SnagView): void {
  window.open(seenAt(one), "_blank", `popup,noopener,width=${String(one.width)},height=${String(Math.min(one.height, window.screen.availHeight || one.height))}`);
}

/** An address too long for its column goes on at its next part. A part too long for it still breaks. */
function Address({ path }: { path: string }) {
  const [first = "", ...parts] = path.split("/").slice(1);
  return (
    <span>
      {`/${first}`}
      {parts.map((part, at) => (
        <Fragment key={at}>
          /<wbr />
          {part}
        </Fragment>
      ))}
    </span>
  );
}

export default function AdminSnags() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const [open, setOpen] = useState<SnagView | "text" | null>(null);
  const [busy, setBusy] = useState(false);
  /** The pressed one, where the focus goes once a row has gone. */
  const chip = useRef<HTMLButtonElement>(null);
  const hidden = useFlagHidden();
  /** One theme is every row's, and says nothing. */
  const twoThemes = useColorScheme() !== null;
  const { state, label, none } = STATES.find((each) => each.state === params.get("show")) ?? TO_FIX;
  const list = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query: { state } } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { state, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the list.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const rows = list.data?.pages.flatMap((page) => page.items) ?? [];
  const counts = list.data?.pages.at(-1)?.counts;
  const focusChip = () => {
    chip.current?.focus();
  };

  const move = async (one: SnagView, to: State, said: string) => {
    const mayMove = leftAlone();
    setBusy(true);
    try {
      await change(one, { state: to });
      await readAgain(queryClient);
      toast({ tone: "success", text: said });
    } catch (error) {
      if (error instanceof ApiProblem) await readAgain(queryClient); // someone else got there first
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setBusy(false);
    }
    if (mayMove()) focusChip(); // its row went
  };

  const columns: readonly Column<SnagView>[] = [
    {
      key: "words",
      header: "What's wrong",
      cell: (one) => (
        <span className="mf-snag-cell">
          <span className="mf-snag-words">{one.words}</span>
          <span className="mf-snag-quiet">{thingWords(one)}</span>
        </span>
      ),
    },
    {
      key: "page",
      header: "Page",
      cell: (one) => (
        <span className="mf-snag-cell mf-snag-where">
          <Address path={one.path} />
          {one.title ? <span className="mf-snag-quiet">{one.title}</span> : null}
        </span>
      ),
    },
    {
      key: "screen",
      header: "Seen on",
      cell: (one) => (
        <span className="mf-snag-cell">
          <span>{screenWords(one)}</span>
          {one.theme && twoThemes ? <span className="mf-snag-quiet">{themeWords(one.theme)}</span> : null}
        </span>
      ),
    },
    {
      key: "said",
      header: "Said",
      cell: (one) => (
        <span className="mf-snag-cell">
          <TimeAgo at={one.made_at} />
          {one.by ? <span className="mf-snag-quiet">{one.by}</span> : null}
        </span>
      ),
    },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (one) => (
        <span className="mf-snag-row-actions">
          <a className="mf-button mf-button--secondary mf-button--small" href={seenAt(one)} target="_blank" rel="noreferrer" aria-label={`See it there: ${one.words}`}>
            See it there
          </a>
          {narrower(one, window.innerWidth) ? (
            <Button
              size="small"
              aria-label={`Open it that wide: ${one.words}`}
              onClick={() => {
                openAsWide(one);
              }}
            >
              Open it that wide
            </Button>
          ) : null}
          <Button
            size="small"
            aria-label={`Change it: ${one.words}`}
            onClick={() => {
              setOpen(one);
            }}
          >
            Change it
          </Button>
          {NEXT[one.state].map(({ to, press, said }) => (
            <Button key={to} size="small" disabled={busy} aria-label={`${press}: ${one.words}`} onClick={() => void move(one, to, said)}>
              {press}
            </Button>
          ))}
        </span>
      ),
    },
  ];

  return (
    <AdminPage
      page="Snag list"
      title="Snag list"
      lead="What's wrong on the site's pages, pointed at where it is. Press the flag at the left edge of any page to add to it."
      actions={
        <Button
          onClick={() => {
            setOpen("text");
          }}
        >
          Copy as text
        </Button>
      }
    >
      <div className="mf-snag-page">
        {hidden ? (
          <Attention
            tone="info"
            what="The flag is hidden in this browser"
            why="The site's pages don't show it here. Everyone else sees it as before."
            action={{
              label: "Show it again",
              onPress: () => {
                hideFlag(false);
                toast({ tone: "success", text: "The flag is back on the site's pages." });
                focusChip();
              },
            }}
          />
        ) : null}
        <div className="mf-snag-actions" role="group" aria-label="Show">
          {STATES.map((each) => (
            <Chip
              key={each.state}
              ref={each.state === state ? chip : undefined}
              pressed={each.state === state}
              onPressedChange={() => {
                setParams(each.state === "fix" ? {} : { show: each.state }, { replace: true });
              }}
            >
              {counts ? `${each.label} ${count(counts[each.state])}` : each.label}
            </Chip>
          ))}
        </div>
        {list.error && !list.isFetchNextPageError ? <LoadError what="The list" error={list.error} onRetry={() => void list.refetch()} /> : null}
        {list.error && !list.data ? null : (
          <Card flush>
            <Table
              caption={`${label}, newest first`}
              captionHidden
              columns={columns}
              rows={rows}
              rowKey={(one) => one.id}
              rowHeader="words"
              stacks
              empty={<p className="mf-snag-empty">{list.isPending ? "Loading…" : none}</p>}
            />
          </Card>
        )}
        {list.isFetchNextPageError ? (
          <LoadError what="The rest of the list" error={list.error} onRetry={() => void list.fetchNextPage()} />
        ) : list.hasNextPage ? (
          <Button className="mf-snag-more" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>
            {list.isFetchingNextPage ? "Loading…" : "Show more"}
          </Button>
        ) : null}
      </div>
      {open === null ? null : open === "text" ? (
        <TextDialog
          onClose={() => {
            setOpen(null);
          }}
        />
      ) : (
        <ChangeDialog
          snag={open}
          returnTo={chip}
          onDone={async (said) => {
            toast({ tone: "success", text: said });
            await readAgain(queryClient);
          }}
          onStale={() => void readAgain(queryClient)}
          onClose={() => {
            setOpen(null);
          }}
        />
      )}
    </AdminPage>
  );
}
