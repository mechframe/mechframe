/**
 * `/admin/moderation`, the Moderation queue (decision 0078; contract
 * `dev plans/contracts/moderation-queue.md` §2; VM Website
 * `AdminModeration.dc.html`): every open report and every post the filters
 * held, newest first or oldest first, with what it is, why, who wrote it and
 * how often they've been reported before. A row's buttons are only the
 * actions the server says this person may take (`actions`); once one goes,
 * the row says what happened where it stood, and the tabs' counts move. Ban
 * asks first. The Filters card counts what the kernel's filters hold, and
 * Edit (`kernel.settings.manage`) opens them; the last card says what each
 * action does.
 */
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type RefObject } from "react";
import { useSearchParams } from "react-router";

import { ApiProblem, api, useApiQuery } from "../api/client";
import type { components } from "../api/schema";
import { said } from "../auth/words";
import { useSession } from "../session/session";
import { useSettings, type SaveOutcome } from "../settings/useSettings";
import { Attention } from "../ui/Attention";
import { Button, LinkButton } from "../ui/Button";
import { Card } from "../ui/Card";
import { Dialog } from "../ui/Dialog";
import { EmptyState } from "../ui/EmptyState";
import { Field, Input, TextArea } from "../ui/Field";
import { LoadError } from "../ui/LoadError";
import { SaveConflict } from "../ui/SaveConflict";
import { Tabs } from "../ui/Tabs";
import { TimeAgo } from "../ui/TimeAgo";
import { useToast } from "../ui/Toast";
import { AdminPage } from "./AdminPage";
import { REASON_WORDS } from "./moderationWords";

export type Case = components["schemas"]["Case"];
type Cases = components["schemas"]["Cases"];
type Action = Case["actions"][number];
type Tab = "open" | "handled";

export const CASES = "/api/kernel/admin/moderation/cases";
const ACT = "/api/kernel/admin/moderation/cases/{case_id}/actions";
export const QUEUE_PAGE = "/admin/moderation";
const SETTINGS = "kernel.settings.manage";
/** A time-out from the queue lasts a day, as the board's button says. */
const A_DAY = 1440;

const HELD: Readonly<Record<string, string>> = {
  term: "a blocked word",
  domain: "a blocked site",
  links: "too many links",
  // community's own holds (decision 0085)
  new_member: "a new member's link",
  repeat: "the same words again",
};

const BUTTONS: Readonly<Record<Action, string>> = {
  hide: "Hide",
  delete: "Delete",
  time_out: "Time out for a day",
  ban: "Ban",
  dismiss: "Dismiss",
};

/** A row's buttons in the board's order, Hide first and Dismiss last (VM Website's Q1). */
const ORDER: readonly Action[] = ["hide", "delete", "time_out", "ban", "dismiss"];

/** The board's line for each outcome, where the row's buttons stood. */
export const DONE: Readonly<Record<Action, string>> = {
  hide: "Hidden. The author can still see it.",
  delete: "Deleted for good.",
  time_out: "Timed out for a day.",
  ban: "Banned and signed out.",
  dismiss: "Dismissed. The post stays up.",
};

/** What each action does: the board's last card. */
const LEGEND: readonly [string, string][] = [
  ["Hide", "Takes it down; the author can still see it"],
  ["Delete", "Removes it for good"],
  ["Time out", "They can read but not post for a while"],
  ["Ban", "Suspends the account; they're signed out"],
  ["Dismiss", "Nothing wrong; the post stays up"],
];

const capital = (words: string): string => words.charAt(0).toUpperCase() + words.slice(1);

/** Why it's here, on the row's pill: the reason most reported, or what the filters held. */
export function why(item: Case): string {
  if (item.reason === "filter") {
    const held = item.held.map((reason) => HELD[reason] ?? reason);
    return capital(held.length ? held.join(", ") : "held by the filters");
  }
  const reason = REASON_WORDS[item.reason] ?? capital(item.reason.replace(/_/g, " "));
  return item.reason === "other" && item.note ? `${reason}: ${item.note}` : reason;
}

/** Who brought it here: "Reported by 3 people", "Reported by 1 person", "Held by the filters". */
export function by(item: Case): string {
  if (item.source === "filter" && item.report_count <= 1) return "Held by the filters";
  const people = item.source === "filter" ? item.report_count - 1 : item.report_count;
  return `Reported by ${String(people)} ${people === 1 ? "person" : "people"}`;
}

/** Who wrote it, and how often they've been reported before: the board's "[name], [n] earlier reports". */
export function who(author: NonNullable<Case["author"]>): string {
  const name = author.guest ? `${author.name}, a guest` : author.name;
  const earlier = author.earlier;
  const past = earlier === 0 ? "No earlier reports" : `${String(earlier)} earlier report${earlier === 1 ? "" : "s"}`;
  return `${name}, ${past}`;
}

/** The attention's line: the board's, with how many members have been reported before. */
export function waiting(before: number): string {
  const lead = "Reported posts stay up until someone acts.";
  if (before === 0) return lead;
  return `${lead} ${before === 1 ? "One member has" : `${String(before)} members have`} been reported before.`;
}

type BanDialogProps = {
  name: string;
  onBan: () => void;
  onClose: () => void;
  busy: boolean;
  /** Where focus goes once a ban has gone through and the Ban button with it. */
  returnTo: RefObject<HTMLElement | null>;
};

function BanDialog({ name, onBan, onClose, busy, returnTo }: BanDialogProps) {
  return (
    <Dialog title={`Ban ${name}?`} onClose={onClose} returnTo={returnTo}>
      <p className="mf-moderation-ask">They&apos;re signed out everywhere and can&apos;t sign in again until an admin restores them.</p>
      <div className="mf-moderation-actions">
        <Button variant="primary" disabled={busy} onClick={onBan}>
          Ban
        </Button>
        <Button disabled={busy} onClick={onClose}>
          Cancel
        </Button>
      </div>
    </Dialog>
  );
}

function Row({ item, first, onDone }: { item: Case; first: boolean; onDone: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [done, setDone] = useState<Action | null>(null);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const banButton = useRef<HTMLButtonElement>(null);
  const line = useRef<HTMLParagraphElement>(null);

  // The button pressed is gone once an action goes through: focus the line that took its
  // place, so a keyboard or screen reader user isn't left at the page's top (CodeRabbit on #202).
  useEffect(() => {
    if (done) line.current?.focus();
  }, [done]);

  const act = async (action: Action) => {
    setBusy(true);
    try {
      await api.POST(ACT, {
        params: { path: { case_id: item.id } },
        body: action === "time_out" ? { action, minutes: A_DAY } : { action },
      });
      setDone(action);
      setAsking(false);
      onDone();
    } catch (problem) {
      setAsking(false);
      const text = problem instanceof ApiProblem ? said(problem) : "That didn't go through.";
      toast({ tone: "danger", text: `${text} The queue is read again.` });
      void queryClient.invalidateQueries({ queryKey: ["get", CASES] });
    } finally {
      setBusy(false);
    }
  };

  const outcome = done ?? (item.status === "open" ? null : (item.outcome as Action | null));
  return (
    <li className="mf-moderation-row" id={first ? "oldest" : undefined}>
      <div className="mf-moderation-head">
        <span className="mf-moderation-what">
          {item.link && item.status === "open" ? (
            <a className="mf-moderation-thing" href={item.link}>
              {item.what}
            </a>
          ) : (
            <span className="mf-moderation-thing">{item.what}</span>
          )}
          <span className="mf-moderation-why">{why(item)}</span>
        </span>
        <span className="mf-moderation-by">
          {by(item)}, <TimeAgo at={item.last_report_at} />
        </span>
      </div>
      <div className="mf-moderation-post">
        {item.author ? <span className="mf-moderation-who">{who(item.author)}</span> : null}
        <span className="mf-moderation-words">{item.excerpt}</span>
      </div>
      {outcome ? (
        <p ref={line} className="mf-moderation-done" role="status" tabIndex={-1}>
          {DONE[outcome]}
        </p>
      ) : item.actions.length ? (
        <div className="mf-moderation-actions">
          {ORDER.filter((action) => item.actions.includes(action)).map((action) =>
            action === "ban" ? (
              <Button
                key={action}
                ref={banButton}
                disabled={busy}
                onClick={() => {
                  setAsking(true);
                }}
              >
                {BUTTONS.ban}
              </Button>
            ) : (
              <Button key={action} variant={action === "hide" ? "primary" : "secondary"} disabled={busy} onClick={() => void act(action)}>
                {BUTTONS[action]}
              </Button>
            ),
          )}
        </div>
      ) : null}
      {asking ? (
        <BanDialog
          name={item.author?.name ?? "the author"}
          busy={busy}
          returnTo={line}
          onBan={() => void act("ban")}
          onClose={() => {
            setAsking(false);
            banButton.current?.focus();
          }}
        />
      ) : null}
    </li>
  );
}

function List({ tab, oldest, onDone }: { tab: Tab; oldest: boolean; onDone: () => void }) {
  const order = oldest ? "oldest" : "newest";
  const pages = useInfiniteQuery({
    queryKey: ["get", CASES, "pages", tab, order],
    initialPageParam: "",
    queryFn: async ({ pageParam }) => {
      const query = { status: tab, order, ...(pageParam ? { cursor: pageParam } : {}) } as const;
      const { data } = await api.GET(CASES, { params: { query } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  if (pages.error && !pages.data) return <LoadError what="The reports" error={pages.error} onRetry={() => void pages.refetch()} />;
  if (!pages.data) return null;
  const items = pages.data.pages.flatMap((page) => page.items);
  if (!items.length) {
    return tab === "open" ? (
      <EmptyState title="Nothing to review">New reports will show up here.</EmptyState>
    ) : (
      <EmptyState title="Nothing handled yet">Reports you act on show up here.</EmptyState>
    );
  }
  return (
    <>
      <ul className="mf-moderation-list" aria-label="Reports">
        {items.map((item, at) => (
          <Row key={item.id} item={item} first={at === 0} onDone={onDone} />
        ))}
      </ul>
      {pages.isFetchNextPageError ? (
        <LoadError what="The next reports" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
      ) : pages.error ? (
        <LoadError what="The reports" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : pages.hasNextPage ? (
        <div className="mf-moderation-more">
          <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
            More reports
          </Button>
        </div>
      ) : null}
    </>
  );
}

const FILTER_LABELS = { held_terms: "Blocked words", blocked_domains: "Blocked sites", max_links: "Links" } as const;

const lines = (text: string): string[] =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

function sayOutcome(outcome: SaveOutcome): string | null {
  if (outcome.status === "saved" || outcome.status === "unchanged") return null;
  if (outcome.status === "conflict") return "Someone else saved the filters since you opened them. Choose which values to keep.";
  return outcome.problem instanceof ApiProblem ? said(outcome.problem) : "The filters weren't saved.";
}

function FiltersDialog({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const form = useSettings("kernel.moderation");
  const save = useRef<HTMLButtonElement>(null);
  const [terms, setTerms] = useState<string | null>(null);
  const [domains, setDomains] = useState<string | null>(null);
  const shown = (field: "held_terms" | "blocked_domains", typed: string | null): string =>
    typed ?? (Array.isArray(form.values[field]) ? (form.values[field] as string[]).join("\n") : "");

  const finish = (outcome: SaveOutcome) => {
    const problem = sayOutcome(outcome);
    if (problem) {
      if (outcome.status !== "conflict") toast({ tone: "danger", text: problem });
      return;
    }
    // The card counts from the queue's read: read it again (Codex on #202).
    void queryClient.invalidateQueries({ queryKey: ["get", CASES] });
    toast({ tone: "success", text: "Filters saved." });
    onClose();
  };

  return (
    <Dialog title="Filters" onClose={onClose} wide>
      {form.read === "failed" ? (
        <LoadError what="The filters" error={form.problem} onRetry={form.retry} />
      ) : form.read === "loading" ? (
        <p role="status">Reading the filters…</p>
      ) : (
        <form
          className="mf-moderation-filters-form"
          onSubmit={(event) => {
            event.preventDefault();
            void form.save().then(finish);
          }}
        >
          {form.conflict ? (
            <SaveConflict
              conflict={form.conflict}
              labels={FILTER_LABELS}
              saving={form.saving}
              returnTo={save}
              onResolve={(choices) => void form.resolve(choices).then(finish)}
              onCancel={form.dropConflict}
            />
          ) : null}
          <Field label={FILTER_LABELS.held_terms} hint="One a line. Messages and comments with one are held for a moderator." error={form.errors.held_terms}>
            <TextArea
              rows={6}
              disabled={form.saving}
              value={shown("held_terms", terms)}
              onChange={(event) => {
                setTerms(event.target.value);
                form.set("held_terms", lines(event.target.value));
              }}
            />
          </Field>
          <Field label={FILTER_LABELS.blocked_domains} hint="One a line, such as spam.example. A link to one, or to any address under it, is held." error={form.errors.blocked_domains}>
            <TextArea
              rows={4}
              disabled={form.saving}
              value={shown("blocked_domains", domains)}
              onChange={(event) => {
                setDomains(event.target.value);
                form.set("blocked_domains", lines(event.target.value));
              }}
            />
          </Field>
          <Field label="Most links in one post" hint="A post with more is held." error={form.errors.max_links}>
            <Input
              type="number"
              disabled={form.saving}
              min={0}
              max={100}
              value={typeof form.values.max_links === "number" ? String(form.values.max_links) : ""}
              onChange={(event) => {
                form.set("max_links", event.target.value === "" ? "" : Number(event.target.value));
              }}
            />
          </Field>
          <div className="mf-moderation-actions">
            <Button ref={save} type="submit" variant="primary" disabled={form.saving || !form.dirty}>
              Save
            </Button>
            <Button onClick={onClose}>Cancel</Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

function Filters({ counts, canEdit }: { counts: Cases["filters"] | undefined; canEdit: boolean }) {
  const [editing, setEditing] = useState(false);
  const edit = useRef<HTMLButtonElement>(null);
  const words = (count: number, one: string, many: string) => `${String(count)} ${count === 1 ? one : many}`;
  return (
    <Card
      title="Filters"
      level={2}
      className="mf-moderation-side"
      actions={
        canEdit ? (
          <Button
            ref={edit}
            size="small"
            onClick={() => {
              setEditing(true);
            }}
          >
            Edit{" "}
            <span className="mf-visually-hidden">the filters</span>
          </Button>
        ) : null
      }
    >
      <dl className="mf-moderation-filters">
        <div>
          <dt>
            Blocked words<span>Messages and comments with them are held</span>
          </dt>
          <dd>{counts ? words(counts.terms, "word", "words") : "…"}</dd>
        </div>
        <div>
          <dt>
            Blocked sites<span>Links to them are held</span>
          </dt>
          <dd>{counts ? words(counts.domains, "site", "sites") : "…"}</dd>
        </div>
        <div>
          <dt>
            Links<span>{counts ? `More than ${String(counts.max_links)} in one post is held` : "Too many in one post are held"}</span>
          </dt>
          <dd>{counts ? String(counts.max_links) : "…"}</dd>
        </div>
      </dl>
      {editing ? (
        <FiltersDialog
          onClose={() => {
            setEditing(false);
            edit.current?.focus();
          }}
        />
      ) : null}
    </Card>
  );
}

function Legend() {
  return (
    <Card title="What each action does" level={2} className="mf-moderation-side">
      <dl className="mf-moderation-legend">
        {LEGEND.map(([action, does]) => (
          <div key={action}>
            <dt>{action}</dt>
            <dd>{does}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

export default function Moderation() {
  const session = useSession();
  const canEdit = session.status === "signed-in" && session.can(SETTINGS);
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const tab: Tab = params.get("tab") === "handled" ? "handled" : "open";
  const oldest = params.get("order") === "oldest";
  const summary = useApiQuery("get", CASES, { params: { query: { status: "open", limit: 1 } } });
  const known = summary.data;
  const counts = known?.counts;

  const moved = () => {
    // The row keeps its line where it stood, as the board draws it; the lists are
    // read again when a tab is next opened, and the counts now.
    void queryClient.invalidateQueries({ queryKey: ["get", CASES], refetchType: "none" });
    void summary.refetch();
  };

  const select = (next: { tab?: Tab; oldest?: boolean }) => {
    const nextTab = next.tab ?? tab;
    const nextOldest = next.oldest ?? oldest;
    setParams({ ...(nextTab === "handled" ? { tab: nextTab } : {}), ...(nextOldest ? { order: "oldest" } : {}) });
  };

  return (
    <AdminPage
      page="Moderation queue"
      title="Moderation queue"
      lead="Reports from the community and comments, newest first. Every action is written to the activity log."
      actions={
        <LinkButton variant="secondary" to="/admin/moderation/log">
          Activity log
        </LinkButton>
      }
    >
      <div className="mf-moderation-page">
        {summary.error ? <LoadError what="The queue" error={summary.error} onRetry={() => void summary.refetch()} /> : null}
        {known && known.counts.open > 0 ? (
          <Attention
            tone="warning"
            what="Reports are waiting"
            why={waiting(known.reported_before)}
            action={{ label: "Start with the oldest", to: `${QUEUE_PAGE}?order=oldest#oldest` }}
          />
        ) : null}
        <div className="mf-moderation-grid">
          <div className="mf-moderation-main">
            {oldest ? (
              <p className="mf-moderation-order">
                Oldest first.{" "}
                <Button
                  size="small"
                  onClick={() => {
                    select({ oldest: false });
                  }}
                >
                  Show newest first
                </Button>
              </p>
            ) : null}
            <Tabs
              label="Reports"
              selected={tab}
              onSelect={(next) => {
                // Another tab lists newest first again (CodeRabbit on #202).
                select({ tab: next === "handled" ? "handled" : "open", oldest: false });
              }}
              tabs={(["open", "handled"] as const).map((id) => ({
                id,
                label: `${id === "open" ? "Open" : "Handled"}${counts ? ` (${String(counts[id])})` : ""}`,
                panel:
                  id === tab ? (
                    <Card>
                      <List tab={tab} oldest={oldest} onDone={moved} />
                    </Card>
                  ) : null,
              }))}
            />
          </div>
          <div className="mf-moderation-aside">
            <Filters counts={known?.filters} canEdit={canEdit} />
            <Legend />
          </div>
        </div>
      </div>
    </AdminPage>
  );
}
