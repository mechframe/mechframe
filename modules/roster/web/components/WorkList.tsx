// A profile's work, "On this page" (`dev plans/contracts/roster.md` §2): other
// modules' things through item references (hook 11), in the member's order, each
// with its picture, title, line and kind, and Move up, Move down and Remove; one
// that shows nowhere says why. Add opens the kit's `ItemPicker` (decision 0155)
// over the site's live things.
import { useState } from "react";

import { Button, ItemPicker, LoadError, type ItemAsk } from "@/kernel";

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

async function find({ type, q, cursor }: ItemAsk) {
  const { data } = await api.GET(PICK, { params: { query: { type, ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without the things to add.");
  return data;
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
        <ItemPicker
          title="Add to this page"
          kinds={kinds.data.items}
          queryKey={["get", PICK]}
          find={find}
          verb="Add"
          taken={(each) => has.has(`${each.type}:${each.id}`)}
          full={work.length >= MAX_WORK ? `The page holds ${String(MAX_WORK)}: remove something to add more.` : null}
          onPick={(thing) => {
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
