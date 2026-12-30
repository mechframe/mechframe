// What "Add a panel" opens (`dev plans/contracts/nutrition-facts.md` §2): the
// site's things of one type at a time, drafts too, by search and a page at a
// time (featured's picker is the pattern). One that has a panel already opens it.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button, Dialog, Field, Input, LinkButton, LoadError, Select } from "@/kernel";

import { ABOUT, api, editorPath, type PanelChoice, type PanelType } from "../api";

export type PanelPickerProps = {
  /** The types a panel may be for: at least one. */
  types: readonly PanelType[];
  busy: boolean;
  onPick: (thing: PanelChoice) => void;
  onClose: () => void;
};

export function PanelPicker({ types, busy, onPick, onClose }: PanelPickerProps) {
  const [type, setType] = useState(types[0]?.type ?? "");
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const label = types.find((each) => each.type === type)?.label ?? type;
  const pages = useInfiniteQuery({
    queryKey: ["get", ABOUT, type, words],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(ABOUT, { params: { query: { type, ...(words ? { q: words } : {}), ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the list.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const found = pages.data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <Dialog title="What's the panel for?" onClose={onClose} wide>
      <div className="mf-nutrition-stack">
        <form
          role="search"
          className="mf-nutrition-search"
          onSubmit={(event) => {
            event.preventDefault();
            setWords(typed.trim());
          }}
        >
          {types.length > 1 ? (
            <Field label="Show">
              <Select
                value={type}
                onChange={(event) => {
                  setType(event.target.value);
                }}
              >
                {types.map((each) => (
                  <option key={each.type} value={each.type}>
                    {each.label}
                  </option>
                ))}
              </Select>
            </Field>
          ) : null}
          <Field label={`Search ${label.toLowerCase()}`}>
            <Input
              type="search"
              value={typed}
              maxLength={200}
              onChange={(event) => {
                setTyped(event.target.value);
              }}
            />
          </Field>
          <Button type="submit" icon="search">
            Search
          </Button>
        </form>
        {pages.error && !pages.data ? (
          <LoadError what={label} error={pages.error} onRetry={() => void pages.refetch()} inline />
        ) : pages.isPending ? (
          <p className="mf-nutrition-hint" role="status">
            Looking…
          </p>
        ) : found.length === 0 ? (
          <p className="mf-nutrition-hint" role="status">
            {words ? `Nothing in ${label.toLowerCase()} matches “${words}”.` : `There are no ${label.toLowerCase()} yet.`}
          </p>
        ) : (
          <ul className="mf-nutrition-choices" aria-label={label}>
            {found.map((thing) => (
              <li key={thing.id} className="mf-nutrition-choice">
                <span className="mf-nutrition-words">
                  <span className="mf-nutrition-strong">{thing.title}</span>
                  <span className="mf-nutrition-hint">{[thing.line, thing.live ? "" : "Not on the site yet."].filter(Boolean).join(" · ")}</span>
                </span>
                {thing.panel ? (
                  <LinkButton size="small" to={editorPath(thing.panel)} aria-label={`Open ${thing.title}'s panel`}>
                    Open its panel
                  </LinkButton>
                ) : (
                  <Button
                    size="small"
                    disabled={busy}
                    aria-label={`Choose ${thing.title}`}
                    onClick={() => {
                      onPick(thing);
                    }}
                  >
                    Choose
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
        {pages.isFetchNextPageError ? (
          <LoadError what="The next ones" error={pages.error} onRetry={() => void pages.fetchNextPage()} inline />
        ) : pages.error && pages.data ? (
          <LoadError what={label} error={pages.error} onRetry={() => void pages.refetch()} inline />
        ) : null}
        <div className="mf-dialog-actions">
          {pages.hasNextPage && !pages.error ? (
            <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
              {pages.isFetchingNextPage ? "Loading…" : "Load more"}
            </Button>
          ) : null}
          <Button onClick={onClose}>Cancel</Button>
        </div>
      </div>
    </Dialog>
  );
}
