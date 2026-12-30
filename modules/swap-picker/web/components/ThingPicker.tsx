// What "Say which one it is" opens (`dev plans/contracts/swap-picker.md` §2):
// the site's things of one type at a time, such as dishes' versions, drafts
// too, by search and a page at a time (nutrition-facts' picker is the pattern).
// Each one's own allergen line is read here, before it's chosen.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button, Dialog, Field, Input, LoadError, Select } from "@/kernel";

import { ABOUT, api, type SwapThing, type SwapThingType } from "../api";

export type ThingPickerProps = {
  /** What it's for: "Oat base". */
  of: string;
  /** The types a choice may be: at least one. */
  types: readonly SwapThingType[];
  onPick: (thing: SwapThing) => void;
  onClose: () => void;
};

export function ThingPicker({ of, types, onPick, onClose }: ThingPickerProps) {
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
    <Dialog title={`What is ${of}?`} onClose={onClose} wide>
      <div className="mf-swap-stack">
        <form
          role="search"
          className="mf-swap-search"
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
          <p className="mf-swap-hint" role="status">
            Looking…
          </p>
        ) : found.length === 0 ? (
          <p className="mf-swap-hint" role="status">
            {words ? `Nothing in ${label.toLowerCase()} matches “${words}”.` : `There are no ${label.toLowerCase()} yet.`}
          </p>
        ) : (
          <ul className="mf-swap-things" aria-label={label}>
            {found.map((thing) => (
              <li key={thing.id} className="mf-swap-thing">
                <span className="mf-swap-row-words">
                  <span className="mf-swap-strong">{thing.title}</span>
                  <span className="mf-swap-hint">{[thing.line, thing.live ? "" : "Not on the site yet."].filter(Boolean).join(" · ")}</span>
                  {thing.caution ? <span className="mf-swap-hint">{`Its own allergen line: ${thing.caution}`}</span> : null}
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
