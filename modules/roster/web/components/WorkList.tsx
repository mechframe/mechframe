// A profile's work, "On this page" (`dev plans/contracts/roster.md` §2): other
// modules' things through item references (hook 11), in the member's order, each
// with its picture, title, line and kind, and Move up, Move down and Remove; one
// that shows nowhere says why. Add opens a picker: a kind, then a search of its
// live things.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button, Dialog, Field, Input, LoadError, Select } from "@/kernel";

import { KINDS, PICK, api, useApiQuery, type AdminWork } from "../api";
import { MAX_WORK } from "../editing";

export type WorkListProps = {
  work: readonly AdminWork[];
  onChange: (work: AdminWork[]) => void;
  error?: string | undefined;
};

function moved(work: readonly AdminWork[], from: number, to: number): AdminWork[] {
  const next = [...work];
  const [taken] = next.splice(from, 1);
  if (taken) next.splice(to, 0, taken);
  return next;
}

function Picker({ kinds, has, full, onAdd, onClose }: { kinds: readonly { type: string; label: string }[]; has: ReadonlySet<string>; full: boolean; onAdd: (thing: AdminWork) => void; onClose: () => void }) {
  const [kind, setKind] = useState(kinds[0]?.type ?? "");
  const [q, setQ] = useState("");
  const query = { type: kind, ...(q.trim() ? { q: q.trim() } : {}) };
  // A page at a time, from the cursor the last one gave: older things are a Load more away (Codex on #177).
  const found = useInfiniteQuery({
    queryKey: ["get", PICK, { params: { query } }, "pages"],
    enabled: kind !== "",
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(PICK, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the things to add.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const items = found.data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <Dialog title="Add to this page" onClose={onClose} wide>
      <div className="mf-roster-pick-filters">
        <Field label="Kind">
          <Select
            value={kind}
            onChange={(event) => {
              setKind(event.target.value);
            }}
          >
            {kinds.map((each) => (
              <option key={each.type} value={each.type}>
                {each.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Search">
          <Input
            type="search"
            value={q}
            maxLength={200}
            onChange={(event) => {
              setQ(event.target.value);
            }}
          />
        </Field>
      </div>
      {found.error && !found.data ? (
        <LoadError what="What there is to add" error={found.error} onRetry={() => void found.refetch()} inline />
      ) : items.length ? (
        <ul className="mf-roster-pick-list" aria-label="Things to add">
          {items.map((each) => {
            const added = has.has(`${each.type}:${each.id}`);
            return (
              <li key={each.id} className="mf-roster-work-row">
                {each.image ? <img src={each.image} alt="" className="mf-roster-work-image" /> : <span className="mf-roster-work-image" aria-hidden="true" />}
                <span className="mf-roster-work-words">
                  <span className="mf-roster-work-title">{each.title}</span>
                  {each.line ? <span className="mf-roster-work-line">{each.line}</span> : null}
                </span>
                <Button
                  size="small"
                  disabled={added || full}
                  aria-label={added ? `${each.title} is on this page` : `Add ${each.title}`}
                  onClick={() => {
                    onAdd(each);
                  }}
                >
                  {added ? "Added" : "Add"}
                </Button>
              </li>
            );
          })}
        </ul>
      ) : found.data && !found.hasNextPage ? (
        <p className="mf-roster-hint">Nothing live here{q.trim() ? " matches that" : " yet"}.</p>
      ) : null}
      {full ? <p className="mf-roster-hint">The page holds {String(MAX_WORK)}: remove something to add more.</p> : null}
      {found.isFetchNextPageError ? (
        <LoadError what="The next ones" error={found.error} onRetry={() => void found.fetchNextPage()} inline />
      ) : found.error && found.data ? (
        <LoadError what="What there is to add" error={found.error} onRetry={() => void found.refetch()} inline />
      ) : found.hasNextPage ? (
        <Button size="small" disabled={found.isFetchingNextPage} onClick={() => void found.fetchNextPage()}>
          Load more
        </Button>
      ) : null}
      <div className="mf-dialog-actions">
        <Button variant="primary" onClick={onClose}>
          Done
        </Button>
      </div>
    </Dialog>
  );
}

export function WorkList({ work, onChange, error }: WorkListProps) {
  const kinds = useApiQuery("get", KINDS);
  const [picking, setPicking] = useState(false);
  const labels = new Map((kinds.data?.items ?? []).map((each) => [each.type, each.label] as const));
  const has = new Set(work.map((each) => `${each.type}:${each.id}`));
  return (
    <fieldset className="mf-roster-work">
      <legend>On this page</legend>
      <p className="mf-roster-hint">Music, art and posts from the site, in the order the page shows them. Only what&rsquo;s live shows.</p>
      {work.length ? (
        <ol className="mf-roster-work-list" aria-label="On this page">
          {work.map((each, index) => {
            const title = each.title || "Gone from the site";
            return (
              <li key={`${each.type}:${each.id}`} className="mf-roster-work-row">
                {each.image ? <img src={each.image} alt="" className="mf-roster-work-image" /> : <span className="mf-roster-work-image" aria-hidden="true" />}
                <span className="mf-roster-work-words">
                  <span className="mf-roster-work-title">{title}</span>
                  <span className="mf-roster-work-line">
                    {[labels.get(each.type) ?? each.type, each.gone ? "Gone from the site: saving keeps it until you remove it" : each.live ? each.line : "Not live yet: it shows once it's live"].filter(Boolean).join(" · ")}
                  </span>
                </span>
                <span className="mf-roster-work-actions">
                  <Button
                    size="small"
                    icon="chevron-down"
                    className="mf-roster-up"
                    aria-label={`Move ${title} up`}
                    disabled={index === 0}
                    onClick={() => {
                      onChange(moved(work, index, index - 1));
                    }}
                  />
                  <Button
                    size="small"
                    icon="chevron-down"
                    aria-label={`Move ${title} down`}
                    disabled={index === work.length - 1}
                    onClick={() => {
                      onChange(moved(work, index, index + 1));
                    }}
                  />
                  <Button
                    size="small"
                    icon="close"
                    aria-label={`Remove ${title}`}
                    onClick={() => {
                      onChange(work.filter((_, at) => at !== index));
                    }}
                  />
                </span>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="mf-roster-hint">Nothing yet.</p>
      )}
      {error ? <p className="mf-field-error">{error}</p> : null}
      {kinds.error ? <LoadError what="The kinds of thing to add" error={kinds.error} onRetry={() => void kinds.refetch()} inline /> : null}
      <Button
        size="small"
        icon="plus"
        disabled={work.length >= MAX_WORK || !(kinds.data?.items.length ?? 0)}
        onClick={() => {
          setPicking(true);
        }}
      >
        Add
      </Button>
      {picking && kinds.data ? (
        <Picker
          kinds={kinds.data.items}
          has={has}
          full={work.length >= MAX_WORK}
          onAdd={(thing) => {
            // Never past the page's limit, however fast the clicks (cubic and CodeRabbit on #177).
            if (work.length < MAX_WORK) onChange([...work, thing]);
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
    </fieldset>
  );
}
