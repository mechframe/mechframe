/**
 * Finding one of the site's things and putting it in (decision 0155;
 * `dev plans/contracts/item-picker.md`): one search box over every kind of
 * thing the place takes, songs, products and posts together, with a chip for
 * each kind there's something in, to look through one alone. Nine places had
 * each built their own, and each made a person say what kind of thing it was
 * before they could look.
 *
 *     <ItemPicker title="What's it about?" kinds={types} queryKey={["get", ABOUT]}
 *                 find={find} onPick={choose} onClose={close} />
 *
 * `ItemPicker` is the dialog; `ItemSearch` is what's inside it, for an editor
 * that searches where it stands. The module gives `find`, one page of one kind
 * from its own route (hook 11's `refs.pick`, or its own list): the kit asks no
 * address itself, so what someone may see stays the module's to decide.
 *
 * With `verb="Add"` it stays open for the next one, and what's in says Added.
 */
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { Button } from "./Button";
import { Dialog } from "./Dialog";
import { LoadError } from "./LoadError";
import { Chip } from "./Pill";
import { SearchBox } from "./SearchBox";

/** A kind of thing the place takes, by its content type, with its name for many of them: "Songs". */
export type ItemKind = { type: string; label: string };

/** A thing found. What else a module's own answer holds comes back with it in `onPick`. */
export type FoundItem = {
  id: string;
  title: string;
  /** A line that tells it from the next one: its artist, its date, its price. */
  line?: string | null;
  image?: string | null;
  /** False for a draft: it says it isn't on the site yet. */
  live?: boolean;
};

export type ItemPage<T> = { items: readonly T[]; next_cursor: string | null };

/** One page of one kind. `q` is null for no words, and the newest come first. */
export type ItemAsk = { type: string; q: string | null; cursor: string | null };

export type ItemSearchProps<T extends FoundItem> = {
  kinds: readonly ItemKind[];
  /** The kind it opens on; every kind together otherwise. */
  first?: string | undefined;
  find: (ask: ItemAsk) => Promise<ItemPage<T>>;
  /** What its answers are kept under: the route, and whatever else they depend on. */
  queryKey: readonly unknown[];
  onPick: (item: T, type: string) => void;
  /** Choose, for the one it's about; Add, for a list that takes several. */
  verb?: "Choose" | "Add";
  /** Whether it's in already: its button says so, and does nothing. */
  taken?: ((item: T, type: string) => boolean) | undefined;
  /** One that isn't offered at all: the post a post is related to is never itself. */
  leaveOut?: ((item: T, type: string) => boolean) | undefined;
  /** Why no more can go in, said over the list: every button waits. */
  full?: string | null | undefined;
  /** While a pick is being saved. */
  busy?: boolean | undefined;
  /** What a draft's line ends with. */
  notLive?: string | undefined;
  /** More about a thing, under its line. */
  note?: ((item: T, type: string) => ReactNode) | undefined;
  /** What stands in the button's place, for a thing that's opened and not picked; null keeps the button. */
  instead?: ((item: T, type: string) => ReactNode) | undefined;
  /** A thing's picture, where a square one won't do. */
  picture?: ((item: T, type: string) => ReactNode) | undefined;
  /** What a list with nothing in it says, for a kind that needs its own words. */
  none?: string | undefined;
};

/** How many of each kind stand under every kind together: enough to see it's there. */
const FEW = 5;
const LONGEST = 200;
/** How long the typing rests before it looks. */
const REST_MS = 250;
const EVERYTHING = "";

/** A kind's name inside a sentence: "songs", and still "YouTube links". */
const lower = (label: string): string => (/^\p{Lu}[^\s\p{Lu}]*(\s|$)/u.test(label) ? label.charAt(0).toLowerCase() + label.slice(1) : label);

type RowsProps<T extends FoundItem> = Pick<ItemSearchProps<T>, "onPick" | "taken" | "busy" | "note" | "instead" | "picture"> & {
  type: string;
  label: string;
  items: readonly T[];
  verb: "Choose" | "Add";
  notLive: string;
  full: boolean;
};

function Rows<T extends FoundItem>({ type, label, items, verb, notLive, full, busy, onPick, taken, note, instead, picture }: RowsProps<T>) {
  const pictures = picture !== undefined || items.some((each) => each.image);
  const done = verb === "Add" ? "Added" : "Chosen";
  return (
    <ul className="mf-items-list" aria-label={label}>
      {items.map((item) => {
        const has = taken?.(item, type) ?? false;
        const off = has || full || busy === true;
        const line = [item.line, item.live === false ? notLive : null].filter(Boolean).join(" · ");
        const more = note?.(item, type);
        return (
          <li key={item.id} className="mf-items-row">
            {picture ? picture(item, type) : item.image ? <img src={item.image} alt="" className="mf-items-image" loading="lazy" /> : pictures ? <span className="mf-items-image" aria-hidden="true" /> : null}
            <span className="mf-items-words">
              <span className="mf-items-title">{item.title}</span>
              {line ? <span className="mf-items-line">{line}</span> : null}
              {more ? <span className="mf-items-line">{more}</span> : null}
            </span>
            {instead?.(item, type) ?? (
              // Not `disabled`: the button just pressed would drop the focus as it turned to Added.
              <Button
                size="small"
                icon={verb === "Add" ? (has ? "check" : "plus") : has ? "check" : undefined}
                aria-label={has ? `${done}: ${item.title}` : `${verb} ${item.title}`}
                aria-disabled={off || undefined}
                onClick={() => {
                  if (!off) onPick(item, type);
                }}
              >
                {has ? done : verb}
              </Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

type Shared<T extends FoundItem> = Omit<RowsProps<T>, "type" | "label" | "items"> & {
  words: string;
  find: ItemSearchProps<T>["find"];
  queryKey: readonly unknown[];
  none: string | undefined;
  leaveOut: ItemSearchProps<T>["leaveOut"];
};

/** A page's things less the ones left out. */
const offered = <T extends FoundItem>(page: ItemPage<T>, type: string, leaveOut: ItemSearchProps<T>["leaveOut"]): readonly T[] => (leaveOut ? page.items.filter((each) => !leaveOut(each, type)) : page.items);

/** What the search says of itself, where a screen reader hears it change. */
function Said({ children, seen }: { children: string; seen: boolean }) {
  return (
    <p role="status" className={seen ? "mf-items-said" : "mf-visually-hidden"}>
      {children}
    </p>
  );
}

const nothing = (words: string, label: string | null, none: string | undefined): string =>
  words ? `Nothing${label === null ? "" : ` in ${lower(label)}`} matches “${words}”.` : (none ?? (label === null ? "There's nothing to pick from yet." : `There are no ${lower(label)} yet.`));

const counted = (count: number, more: boolean): string => `${String(count)}${more ? " or more" : ""} found.`;

function OneKind<T extends FoundItem>({ kind, words, find, queryKey, none, leaveOut, ...rows }: Shared<T> & { kind: ItemKind }) {
  const pages = useInfiniteQuery({
    queryKey: [...queryKey, "find", kind.type, words],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => find({ type: kind.type, q: words || null, cursor: pageParam }),
    getNextPageParam: (last) => last.next_cursor,
    // The last words' answers stay until the new ones come, so the list doesn't blink at each letter.
    placeholderData: (before) => before,
  });
  const found = pages.data?.pages.flatMap((page) => offered(page, kind.type, leaveOut)) ?? [];
  // A page may hold nothing and still have one after it: what it held isn't there to be picked.
  const empty = pages.data !== undefined && found.length === 0 && !pages.hasNextPage;
  return (
    <div className="mf-items-found" aria-busy={pages.isPlaceholderData || undefined}>
      <Said seen={found.length === 0}>
        {pages.isPending ? "Looking…" : empty ? nothing(words, kind.label, none) : found.length ? counted(found.length, pages.hasNextPage) : ""}
      </Said>
      {pages.error && !pages.data ? <LoadError what={kind.label} error={pages.error} onRetry={() => void pages.refetch()} inline /> : null}
      {found.length ? <Rows {...rows} type={kind.type} label={kind.label} items={found} /> : null}
      {pages.isFetchNextPageError ? (
        <LoadError what="The next ones" error={pages.error} onRetry={() => void pages.fetchNextPage()} inline />
      ) : pages.error && pages.data ? (
        <LoadError what={kind.label} error={pages.error} onRetry={() => void pages.refetch()} inline />
      ) : pages.hasNextPage ? (
        <Button
          size="small"
          className="mf-items-more"
          aria-disabled={pages.isFetching || undefined}
          onClick={() => {
            // Nor while new words are looked for: the page after these isn't theirs.
            if (!pages.isFetching) void pages.fetchNextPage();
          }}
        >
          {pages.isFetchingNextPage ? "Loading…" : "Load more"}
        </Button>
      ) : null}
    </div>
  );
}

type Group<T> = { kind: ItemKind; page: ItemPage<T> | null; error: unknown };

/** The first page of every kind at once. The chips read the one with no words, which the list under them asks for as it opens. */
const everyKind = <T extends FoundItem>(queryKey: readonly unknown[], kinds: readonly ItemKind[], words: string, find: ItemSearchProps<T>["find"]) => ({
  queryKey: [...queryKey, "find", "every", kinds.map((each) => each.type), words],
  // One kind that can't be read leaves the others: it says so in its own place.
  queryFn: async (): Promise<Group<T>[]> => {
    const pages = await Promise.allSettled(kinds.map((each) => find({ type: each.type, q: words || null, cursor: null })));
    const failed = pages.find((each) => each.status === "rejected");
    if (failed && pages.every((each) => each.status === "rejected")) throw failed.reason;
    return pages.map((page, at) => ({ kind: kinds[at] as ItemKind, page: page.status === "fulfilled" ? page.value : null, error: page.status === "rejected" ? (page.reason as unknown) : null }));
  },
});

/** The kinds there's something in, or that couldn't be read. A page with none may still have one after it. */
const something = <T extends FoundItem>(groups: readonly Group<T>[], leaveOut: ItemSearchProps<T>["leaveOut"]) =>
  groups
    .map(({ kind, page, error }) => ({ kind, error, items: page ? offered(page, kind.type, leaveOut) : null, more: Boolean(page?.next_cursor) }))
    .filter((each) => each.items === null || each.items.length > 0 || each.more);

function EveryKind<T extends FoundItem>({ kinds, words, find, queryKey, none, leaveOut, onKind, ...rows }: Shared<T> & { kinds: readonly ItemKind[]; onKind: (type: string) => void }) {
  const id = useId();
  const all = useQuery({ ...everyKind(queryKey, kinds, words, find), placeholderData: (before) => before });
  const groups = something(all.data ?? [], leaveOut);
  const count = groups.reduce((sum, each) => sum + (each.items?.length ?? 0), 0);
  const more = groups.some((each) => each.more);
  return (
    <div className="mf-items-found" aria-busy={all.isPlaceholderData || undefined}>
      <Said seen={groups.length === 0}>{all.isPending ? "Looking…" : all.data && groups.length === 0 ? nothing(words, null, none) : count ? counted(count, more) : ""}</Said>
      {all.error && !all.data ? <LoadError what="What there is" error={all.error} onRetry={() => void all.refetch()} inline /> : null}
      {groups.map(({ kind, items, error, more: further }) => {
        const title = `${id}-${kind.type}`;
        return (
          <section key={kind.type} className="mf-items-group" aria-labelledby={title}>
            <h3 id={title} className="mf-items-kind">
              {kind.label}
            </h3>
            {items ? <Rows {...rows} type={kind.type} label={kind.label} items={items.slice(0, FEW)} /> : <LoadError what={kind.label} error={error} onRetry={() => void all.refetch()} inline />}
            {items && (items.length > FEW || further) ? (
              <Button
                size="small"
                className="mf-items-more"
                onClick={() => {
                  onKind(kind.type);
                }}
              >
                {`More ${lower(kind.label)}`}
              </Button>
            ) : null}
          </section>
        );
      })}
    </div>
  );
}

export function ItemSearch<T extends FoundItem>({ kinds, first, verb = "Choose", full, notLive = "Not on the site yet", ...rest }: ItemSearchProps<T>) {
  const [type, setType] = useState(first ?? (kinds.length === 1 ? (kinds[0]?.type ?? EVERYTHING) : EVERYTHING));
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const chips = useRef<HTMLDivElement>(null);
  const hop = useRef(false);

  useEffect(() => {
    const rest = setTimeout(() => {
      setWords(typed.trim());
    }, REST_MS);
    return () => {
      clearTimeout(rest);
    };
  }, [typed]);

  // "More songs" goes as it's pressed: the focus goes to the chip that's pressed in its place.
  useEffect(() => {
    if (!hop.current) return;
    hop.current = false;
    chips.current?.querySelector<HTMLElement>('[aria-pressed="true"]')?.focus();
  }, [type]);

  // What there is to look through, whatever is typed. A place that opens on one kind named its kinds itself, and keeps them all.
  const asks = first === undefined && kinds.length > 1;
  const all = useQuery({ ...everyKind(rest.queryKey, kinds, "", rest.find), enabled: asks });

  if (kinds.length === 0) {
    return <p className="mf-items-said">There&rsquo;s nothing to pick from: no module that gives things is on.</p>;
  }
  // A kind that has gone, its module switched off meanwhile, leaves every kind that's left.
  const kind = kinds.find((each) => each.type === type) ?? (kinds.length === 1 ? kinds[0] : undefined);
  // Drawn once that's known, so no chip goes from under a finger: a kind with nothing in it to choose has none.
  const filled = something(all.data ?? [], rest.leaveOut).map((each) => each.kind.type);
  const shown = !asks || (all.isError && !all.data) ? kinds : kinds.filter((each) => filled.includes(each.type) || each === kind);
  const shared = { ...rest, verb, notLive, full: Boolean(full), words, none: rest.none, leaveOut: rest.leaveOut };
  return (
    <div className="mf-items">
      <SearchBox
        label={kind ? `Search ${lower(kind.label)}` : "Search everything"}
        className="mf-items-search"
        value={typed}
        maxLength={LONGEST}
        onChange={(event) => {
          setTyped(event.target.value);
        }}
        onKeyDown={(event: KeyboardEvent<HTMLInputElement>) => {
          // Enter looks at once, and never sends the form it may stand in.
          if (event.key !== "Enter") return;
          event.preventDefault();
          setWords(typed.trim());
        }}
      />
      {kinds.length > 1 && shown.length > 0 ? (
        <div ref={chips} className="mf-items-kinds" role="group" aria-label="Show">
          {[{ type: EVERYTHING, label: "Everything" }, ...shown].map((each) => (
            <Chip
              key={each.type}
              pressed={(kind?.type ?? EVERYTHING) === each.type}
              onPressedChange={() => {
                setType(each.type);
              }}
            >
              {each.label}
            </Chip>
          ))}
        </div>
      ) : null}
      {full ? <p className="mf-items-said">{full}</p> : null}
      {kind ? (
        <OneKind key={kind.type} {...shared} kind={kind} />
      ) : (
        <EveryKind
          {...shared}
          kinds={kinds}
          onKind={(next) => {
            hop.current = true;
            setType(next);
          }}
        />
      )}
    </div>
  );
}

export type ItemPickerProps<T extends FoundItem> = ItemSearchProps<T> & {
  title: string;
  onClose: () => void;
  /** Over the search: what choosing one does, or another way to put one in. */
  children?: ReactNode;
};

export function ItemPicker<T extends FoundItem>({ title, onClose, children, ...search }: ItemPickerProps<T>) {
  return (
    <Dialog title={title} onClose={onClose} wide>
      {children}
      <ItemSearch {...search} />
      <div className="mf-dialog-actions">
        {search.verb === "Add" ? (
          <Button variant="primary" onClick={onClose}>
            Done
          </Button>
        ) : (
          <Button onClick={onClose}>Cancel</Button>
        )}
      </div>
    </Dialog>
  );
}
