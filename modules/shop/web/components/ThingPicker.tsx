// Choosing another module's thing for a product (hook 11's pick, `dev plans/contracts/marketplace.md`
// §2 B): About takes a thing of any type a module gives (the release behind
// "Listen first", the painting in portfolio); a variant's Delivers takes one of a
// module that acts on a paid order (downloads' files). A type, a search, a page
// at a time with Load more, drafts too, and Choose.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button, Dialog, Field, Input, LoadError, Select } from "@/kernel";

import { PICK, thingOf, type Thing, type ThingType } from "../admin";
import { api } from "../api";

export type ThingPickerProps = {
  title: string;
  types: readonly ThingType[];
  /** What's chosen already, by `type:id`. */
  taken: ReadonlySet<string>;
  onPick: (thing: Thing) => void;
  onClose: () => void;
};

export function ThingPicker({ title, types, taken, onPick, onClose }: ThingPickerProps) {
  const [type, setType] = useState(types[0]?.type ?? "");
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const label = types.find((each) => each.type === type)?.label ?? type;
  const pages = useInfiniteQuery({
    queryKey: ["get", PICK, type, words],
    enabled: type !== "",
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(PICK, { params: { query: { type, ...(words ? { q: words } : {}), ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the list.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const found = pages.data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <Dialog title={title} onClose={onClose} wide>
      <div className="mf-shop-stack">
        {types.length === 0 ? (
          <p className="mf-shop-hint" role="status">
            Nothing here can be chosen yet: no module that gives things is on.
          </p>
        ) : (
          <form
            role="search"
            className="mf-shop-search-form"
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
        )}
        {pages.error && !pages.data ? (
          <LoadError what={label} error={pages.error} onRetry={() => void pages.refetch()} inline />
        ) : type && pages.isPending ? (
          <p className="mf-shop-hint" role="status">
            Looking…
          </p>
        ) : type && found.length === 0 ? (
          <p className="mf-shop-hint" role="status">
            {words ? `Nothing in ${label.toLowerCase()} matches “${words}”.` : `There are no ${label.toLowerCase()} yet.`}
          </p>
        ) : null}
        {found.length ? (
          <ul className="mf-shop-choices" aria-label={label}>
            {found.map((each) => {
              const chosen = taken.has(`${each.type}:${each.id}`);
              return (
                <li key={each.id} className="mf-shop-choice">
                  {each.image ? <img src={each.image} alt="" className="mf-shop-thumb" /> : <span className="mf-shop-thumb" aria-hidden="true" />}
                  <span className="mf-shop-words">
                    <span className="mf-shop-strong">{each.title}</span>
                    <span className="mf-shop-quiet">{each.live ? each.line : `${each.line ? `${each.line}. ` : ""}Not on the site yet.`}</span>
                  </span>
                  <Button
                    size="small"
                    aria-label={chosen ? `Chosen: ${each.title}` : `Choose ${each.title}`}
                    disabled={chosen}
                    onClick={() => {
                      onPick(thingOf(each));
                    }}
                  >
                    {chosen ? "Chosen" : "Choose"}
                  </Button>
                </li>
              );
            })}
          </ul>
        ) : null}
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
          <Button onClick={onClose}>Close</Button>
        </div>
      </div>
    </Dialog>
  );
}
