// Comments to approve (/admin/comments; `dev plans/contracts/comments.md` §2), drawn as
// VM Website's AdminComments board draws it: the banner while comments wait, then
// Waiting, Approved and Spam with their counts. A waiting row has Approve, Don't
// publish and Spam; once acted on, it says what happened where it stood. The waiting
// come oldest first, the rest newest decided first. Each row runs edge to edge in the
// card; on a phone its reason drops under the name, as the board's does.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { AdminPage, Attention, Button, Card, EmptyState, LoadError, Tabs, TimeAgo, buttonClass, useToast } from "@/kernel";

import { DECIDE, QUEUE, api, useApiQuery, type Queue, type QueuedComment, type Status } from "../api";
import "../comments.css";

const TABS: readonly { id: Status; label: string }[] = [
  { id: "waiting", label: "Waiting" },
  { id: "approved", label: "Approved" },
  { id: "spam", label: "Spam" },
];

type Verdict = "approve" | "reject" | "spam";

/** Where a verdict moves a comment's count: a rejected one has no tab. */
const MOVES: Record<Verdict, Status | null> = { approve: "approved", spam: "spam", reject: null };

const DONE: Record<Verdict, string> = {
  approve: "Approved. It shows on the page.",
  spam: "Marked as spam. Never shown.",
  reject: "Not published.",
};

export function waited(oldest: string, now: Date = new Date()): string {
  const days = Math.floor((now.getTime() - new Date(oldest).getTime()) / 86_400_000);
  if (days < 1) return "The oldest came in today.";
  return `The oldest has waited ${String(days)} day${days === 1 ? "" : "s"}.`;
}

function Row({ comment, first, tab }: { comment: QueuedComment; first: boolean; tab: Status }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [done, setDone] = useState<Verdict | null>(null);
  const [busy, setBusy] = useState(false);

  const act = async (verdict: Verdict) => {
    setBusy(true);
    try {
      await api.POST(DECIDE, { params: { path: { id: comment.id, verdict } } });
      setDone(verdict);
      // The row stays where it stood with its line, as the board draws it: only the tabs'
      // counts move now, and the lists are read again when a tab is next opened.
      const to = MOVES[verdict];
      queryClient.setQueriesData<Queue>({ queryKey: ["get", QUEUE] }, (shown) =>
        shown
          ? {
              ...shown,
              counts: {
                ...shown.counts,
                ...(tab === "spam" ? { spam: Math.max(0, shown.counts.spam - 1) } : { waiting: Math.max(0, shown.counts.waiting - 1) }),
                ...(to ? { [to]: shown.counts[to] + 1 } : {}),
              },
            }
          : shown,
      );
      void queryClient.invalidateQueries({ queryKey: ["get", QUEUE], refetchType: "none" });
    } catch {
      toast({ tone: "danger", text: "That didn't go through. Someone may have handled it already; the list is read again." });
      void queryClient.invalidateQueries({ queryKey: ["get", QUEUE] });
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="mf-queue-row" id={first ? "oldest" : undefined}>
      <div className="mf-queue-head">
        <span className="mf-queue-who">
          <span className="mf-queue-name">{comment.name}</span>
          <span className="mf-queue-kind">{comment.kind === "guest" ? "Guest" : "Member"}</span>
          <span className="mf-queue-on">
            on{" "}
            {comment.on?.path ? <Link to={comment.on.path}>{comment.on.title}</Link> : (comment.on?.title ?? "something that's gone")},{" "}
            <TimeAgo at={comment.at} />
          </span>
        </span>
        {comment.reason ? <span className="mf-queue-reason">{comment.reason}</span> : null}
      </div>
      <p className="mf-queue-words">{comment.body}</p>
      {tab === "waiting" ? (
        done ? (
          <p className="mf-queue-done" role="status">
            {DONE[done]}
          </p>
        ) : (
          <div className="mf-queue-actions">
            <Button variant="primary" icon="check" disabled={busy} onClick={() => void act("approve")}>
              Approve
            </Button>
            <Button disabled={busy} onClick={() => void act("reject")}>
              Don&apos;t publish
            </Button>
            <Button disabled={busy} onClick={() => void act("spam")}>
              Spam
            </Button>
          </div>
        )
      ) : tab === "spam" ? (
        // A comment held as spam may still be approved: the way out of the spam memory (cubic on #175).
        done ? (
          <p className="mf-queue-done" role="status">
            {DONE[done]}
          </p>
        ) : (
          <div className="mf-queue-actions">
            <Button icon="check" disabled={busy} onClick={() => void act("approve")}>
              Approve
            </Button>
          </div>
        )
      ) : null}
    </li>
  );
}

function List({ tab }: { tab: Status }) {
  const listed = useApiQuery("get", QUEUE, { params: { query: { status: tab } } });
  if (listed.error) return <LoadError what="The comments" error={listed.error} onRetry={() => void listed.refetch()} />;
  if (!listed.data) return null;
  if (!listed.data.items.length) {
    return tab === "waiting" ? (
      <EmptyState title="All caught up">New comments that need approval will show up here.</EmptyState>
    ) : (
      <EmptyState title="Nothing here yet">Comments you handle show up here.</EmptyState>
    );
  }
  return (
    <ul className="mf-queue" aria-label="Comments">
      {listed.data.items.map((comment, at) => (
        <Row key={comment.id} comment={comment} first={at === 0} tab={tab} />
      ))}
    </ul>
  );
}

export default function AdminComments() {
  const [params, setParams] = useSearchParams();
  const asked = params.get("tab");
  const tab: Status = asked === "approved" || asked === "spam" ? asked : "waiting";
  const counts = useApiQuery("get", QUEUE, { params: { query: { status: "waiting" } } });
  const known = counts.data;
  const label = (each: (typeof TABS)[number]) => (known ? `${each.label} (${String(known.counts[each.id])})` : each.label);

  return (
    <AdminPage
      page="Comments to approve"
      title="Comments to approve"
      lead="Comments from guests, and anyone's first comment, wait here before anyone else sees them."
      actions={
        <Link className={buttonClass({ variant: "secondary" })} to="/admin/settings/features">
          Settings
        </Link>
      }
    >
      <div className="mf-queue-page">
        {known && known.counts.waiting > 0 && known.oldest_waiting_at ? (
          <Attention
            tone="warning"
            what="Comments are waiting for approval"
            why={`Guests see a note that theirs is waiting. ${waited(known.oldest_waiting_at)}`}
            action={{ label: "Start with the oldest", to: "/admin/comments#oldest" }}
          />
        ) : null}
        <Tabs
          label="Comments"
          selected={tab}
          onSelect={(next) => {
            setParams(next === "waiting" ? {} : { tab: next });
          }}
          tabs={TABS.map((each) => ({
            id: each.id,
            label: label(each),
            panel: each.id === tab ? <Card><List tab={tab} /></Card> : null,
          }))}
        />
        <p className="mf-queue-note">Approved comments appear on the page and in what search engines read. Spam teaches the filter.</p>
      </div>
    </AdminPage>
  );
}
