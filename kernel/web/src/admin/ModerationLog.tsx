/**
 * `/admin/moderation/log`, the moderators' log (decision 0078; contract
 * `dev plans/contracts/moderation-queue.md` §8, 3): the Moderation queue's
 * "Activity log" button opens it. Editors moderate but don't hold
 * `auth.audit.read`, so this is K3's narrower log (`GET
 * /api/kernel/admin/moderation/log`): moderation and suspensions only, newest
 * first, each person by their name alone, with no address or browser.
 */
import { useInfiniteQuery } from "@tanstack/react-query";

import { ApiProblem, api } from "../api/client";
import type { components } from "../api/schema";
import { Button, LinkButton } from "../ui/Button";
import { Card } from "../ui/Card";
import { LoadError } from "../ui/LoadError";
import { Table, type Column } from "../ui/Table";
import { TimeAgo } from "../ui/TimeAgo";
import { whatHappened } from "./actions";
import { AdminPage } from "./AdminPage";
import { REASON_WORDS } from "./moderationWords";

type Entry = components["schemas"]["ModerationLogEntry"];
type People = Readonly<Record<string, { name: string }>>;

const LOG = "/api/kernel/admin/moderation/log";

/** Who did it: their name, or the kernel itself when nobody did. */
export function actorOf(entry: Entry, people: People): string {
  if (entry.actor_id === null) return "MechFrame";
  return people[entry.actor_id]?.name ?? "A former member";
}

/** What happened, in the activity log's words, naming whom it was done to. */
export function happened(entry: Entry, people: People): string {
  const subject = entry.subject_id === null ? "someone" : (people[entry.subject_id]?.name ?? "a former member");
  const what = whatHappened(entry.action, subject);
  return entry.result === "success" ? what : `${what} (didn't go through)`;
}

/** The reason the entry gives, as the queue words it. */
export function reasonOf(entry: Entry): string {
  const reason = entry.details.reason;
  return typeof reason === "string" ? (REASON_WORDS[reason] ?? reason) : "";
}

export default function ModerationLog() {
  const pages = useInfiniteQuery({
    queryKey: ["get", LOG, "pages"],
    initialPageParam: "",
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LOG, { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const entries = pages.data?.pages.flatMap((page) => page.items) ?? [];
  const people: People = Object.fromEntries((pages.data?.pages ?? []).flatMap((page) => Object.entries(page.people)));

  const columns: Column<Entry>[] = [
    { key: "when", header: "When", cell: (entry) => <TimeAgo at={entry.at} /> },
    { key: "who", header: "Who", cell: (entry) => actorOf(entry, people) },
    { key: "what", header: "What happened", cell: (entry) => happened(entry, people) },
    { key: "why", header: "Reason", cell: (entry) => reasonOf(entry) },
  ];

  return (
    <AdminPage
      page="Moderation log"
      // The sidebar names the queue; the breadcrumb ends in this page's own name (VM Website's Q14).
      crumb="Moderation log"
      title="Moderation log"
      lead="Every action taken on a report, and every suspension, newest first."
      actions={
        <LinkButton variant="secondary" to="/admin/moderation">
          Moderation queue
        </LinkButton>
      }
    >
      {pages.error && !pages.data ? (
        <LoadError what="The moderation log" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : (
        <Card flush>
          <Table
            caption="Moderation actions, newest first"
            captionHidden
            columns={columns}
            rows={entries}
            rowKey={(entry) => String(entry.id)}
            empty={<p className="mf-needs-clear">{pages.isPending ? "Reading the log…" : "Nothing has been done yet."}</p>}
          />
          {pages.isFetchNextPageError ? (
            <LoadError what="The next entries" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
          ) : pages.error ? (
            <LoadError what="The moderation log" error={pages.error} onRetry={() => void pages.refetch()} />
          ) : pages.hasNextPage ? (
            <div className="mf-moderation-more">
              <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
                More entries
              </Button>
            </div>
          ) : null}
        </Card>
      )}
    </AdminPage>
  );
}
