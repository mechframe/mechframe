// What "Choose what it's about" opens (`dev plans/contracts/episodes.md` §2): the
// site's things of one type at a time, drafts too, by search and a page at a
// time (featured's picker is the pattern).
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button, Dialog, Field, Input, LoadError, Select } from "@/kernel";

import { ABOUT, api, type AboutThing, type AboutType } from "../api";

export type AboutPickerProps = {
  /** The types an episode may be about: at least one. */
  types: readonly AboutType[];
  onPick: (thing: AboutThing) => void;
  onClose: () => void;
};

export function AboutPicker({ types, onPick, onClose }: AboutPickerProps) {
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
    <Dialog title="What's it about?" onClose={onClose} wide>
      <div className="mf-episodes-stack">
        <form
          role="search"
          className="mf-episodes-search"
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
          <p className="mf-episodes-hint" role="status">
            Looking…
          </p>
        ) : found.length === 0 ? (
          <p className="mf-episodes-hint" role="status">
            {words ? `Nothing in ${label.toLowerCase()} matches “${words}”.` : `There are no ${label.toLowerCase()} yet.`}
          </p>
        ) : (
          <ul className="mf-episodes-choices" aria-label={label}>
            {found.map((thing) => (
              <li key={thing.id} className="mf-episodes-choice">
                <span className="mf-episodes-choice-words">
                  <span className="mf-episodes-row-title">{thing.title}</span>
                  <span className="mf-episodes-hint">{[thing.line, thing.live ? "" : "Not on the site yet: the link shows once it's live."].filter(Boolean).join(" ")}</span>
                </span>
                <Button
                  size="small"
                  aria-label={`Choose ${thing.title}`}
                  onClick={() => {
                    onPick(thing);
                  }}
                >
                  Choose
                </Button>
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
