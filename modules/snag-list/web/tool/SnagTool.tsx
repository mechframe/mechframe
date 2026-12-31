// The flag on the site's own pages, and what it opens (`dev plans/contracts/snag-list.md` §2):
// the page's open ones with a pin at each one's spot, pointing at another, and saying what's
// wrong with it. The kernel draws it for staff who hold the permission, and nobody else.
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { useLocation } from "react-router";

import { ApiProblem, Button, Icon, LinkButton, LoadError, useSession, useToast } from "@/kernel";

import { HERE, HERE_SHOWN, PAGE, askedFor, plural, useApiQuery, type SnagView } from "../api";
import { hideFlag, useDraft, useFlagHidden, type Draft } from "../kept";
import { OURS, around, find, selectorOf, thingOf, within, wordsOf } from "../place";
import "../snag-list.css";
import { Here } from "./Here";
import { Outline, Pins, useSpots } from "./Marks";
import { Pointing } from "./Pointing";
import { Writing } from "./Writing";

const NONE: readonly SnagView[] = [];
const PHONE = 600;

/** The page's address as a browser writes it, whatever the router was given. */
function written({ pathname, search }: { pathname: string; search: string }): { path: string; query: string } {
  const url = new URL(window.location.origin);
  url.pathname = pathname;
  url.search = search;
  return { path: url.pathname, query: url.search };
}

/** What's known of a spot as it's picked: the thing, or the nearest around it a selector finds; none is the page. */
function spotOf(picked: Element | null, x: number, y: number): Omit<Draft, "words" | "path" | "query"> {
  let element = picked;
  while (element && selectorOf(element) === null) element = element.parentElement;
  const selector = element && selectorOf(element);
  const theme = document.documentElement.dataset.theme ?? "";
  return {
    title: document.title.slice(0, 1000),
    ...(element && selector ? { selector, thing: thingOf(element), says: wordsOf(element), ...within(element, x, y) } : { thing: "page" as const }),
    width: window.innerWidth,
    height: window.innerHeight,
    theme: /^[\w-]{1,64}$/.test(theme) ? theme : "", // an id, as every theme's is
  };
}

type Side = { x: "left" | "right"; y: "top" | "bottom" };
/** The side of the window a thing isn't on, so the panel doesn't lie over it. */
function clearOf(element: Element): Side {
  const box = element.getBoundingClientRect();
  return {
    x: box.left + box.width / 2 > window.innerWidth / 2 ? "left" : "right",
    y: box.top + box.height / 2 > window.innerHeight / 2 ? "top" : "bottom",
  };
}

/** Brought to the middle; on a phone, to the middle of what a panel leaves. */
function bringIn(element: Element): void {
  element.scrollIntoView({ block: "center", behavior: "instant" });
  if (window.innerWidth <= PHONE) window.scrollBy({ top: window.innerHeight / 4, behavior: "instant" });
}

function Tool({ person }: { person: string }) {
  const { pathname, search, hash, key } = useLocation();
  const { path, query } = written({ pathname, search });
  const asked = askedFor(hash);
  const toast = useToast();
  const hidden = useFlagHidden();
  const [draft, setDraft] = useDraft(person);
  const [saving, setSaving] = useState(false);
  const [mode, setMode] = useState<"shut" | "open" | "pointing">(asked ? "open" : "shut");
  const [shown, setShown] = useState(asked);
  const [side, setSide] = useState<Side>({ x: "left", y: "bottom" });
  const [place, setPlace] = useState(key);
  if (place !== key) {
    // Another page, or another one asked for: pointing at the last one is over.
    setPlace(key);
    setShown(asked);
    if (asked) setMode("open");
    else if (mode === "pointing") setMode("open");
  }
  const read = useApiQuery("get", HERE, { params: { query: { path } } }, { enabled: !hidden || mode !== "shut" });
  const items = read.data?.items ?? NONE;
  const open = mode === "open";
  const spots = useSpots(open && draft === null ? items : NONE);

  const flag = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const point = useRef<HTMLButtonElement>(null);
  /** Where the focus goes once what's to have it is drawn. */
  const next = useRef<RefObject<HTMLElement | null> | null>(null);
  useEffect(() => {
    next.current?.current?.focus({ preventScroll: true });
    next.current = null;
  });

  const [drafted, setDrafted] = useState<Element | null>(null);
  const onDraftsPage = draft !== null && draft.path === path;
  // Picked before a reload: found again as any other is.
  const picked = useMemo(() => {
    if (!open || !onDraftsPage) return null;
    return drafted?.isConnected ? drafted : find({ selector: draft.selector ?? null, thing: draft.thing });
  }, [open, onDraftsPage, drafted, draft]);
  const larger = picked && around(picked);

  // One asked for by its address, or pressed in the panel, is brought to where it can be seen.
  const seen = useRef<string | null>(null);
  const target = open && shown !== null ? spots.get(shown) : undefined;
  useEffect(() => {
    if (shown === null || target === undefined) {
      if (shown === null) seen.current = null;
      return;
    }
    if (seen.current === shown) return;
    seen.current = shown;
    bringIn(target);
    const side = requestAnimationFrame(() => {
      setSide(clearOf(target));
    });
    return () => {
      cancelAnimationFrame(side);
    };
  }, [shown, target]);

  // Held by the permission, but not let in: no second factor yet. There's nothing to do here.
  if (read.error instanceof ApiProblem && read.error.status === 403) return null;

  const shut = () => {
    setMode("shut");
    setShown(null);
    next.current = flag;
  };
  const start = () => {
    setMode("pointing");
    setShown(null);
  };
  const take = (element: Element | null, x: number, y: number) => {
    const spot = spotOf(element, x, y);
    const kept = spot.selector ? find({ selector: spot.selector, thing: spot.thing }) : null;
    setDraft({ ...spot, path, query, words: draft?.words ?? "" });
    setDrafted(kept);
    if (kept) setSide(clearOf(kept));
    setMode("open");
  };
  const show = (id: string) => {
    seen.current = null; // pressed again, it's brought in again
    setShown(id);
    const element = spots.get(id);
    if (id === shown && element) {
      bringIn(element);
      setSide(clearOf(element));
    }
  };

  return (
    <aside className="mf-admin-look mf-snag" aria-label="Snag list" {...{ [OURS]: "" }}>
      {mode === "pointing" ? (
        <Pointing
          onPick={take}
          onWhole={() => {
            take(null, 0, 0);
          }}
          onStop={() => {
            next.current = point;
            setMode("open");
          }}
        />
      ) : null}
      {mode === "shut" && !hidden ? (
        <button
          ref={flag}
          type="button"
          className="mf-snag-flag"
          aria-label={`Snag list: ${items.length === 0 ? "nothing open on this page" : `${plural(items.length, "thing")} open on this page`}${draft ? ", and one not saved" : ""}`}
          onClick={() => {
            if (!draft) next.current = heading;
            setMode("open");
          }}
        >
          <Icon name="flag" size={18} />
          {items.length > 0 ? <span className="mf-snag-count">{items.length > 99 ? "99+" : items.length}</span> : null}
          {draft ? <span className="mf-snag-unsaved" /> : null}
        </button>
      ) : null}
      {open ? (
        <>
          <div className="mf-snag-layer">
            {picked ? <Outline key="picked" element={picked} /> : null}
            {target ? <Outline key="shown" element={target} /> : null}
            {draft ? null : <Pins items={items} spots={spots} shown={shown} onPress={show} />}
          </div>
          <section
            ref={panel}
            className="mf-snag-panel"
            role="dialog"
            aria-labelledby="snag-list-title"
            data-x={side.x}
            data-y={side.y}
            onKeyDown={(event) => {
              if (event.key !== "Escape" || event.defaultPrevented) return;
              event.preventDefault();
              event.stopPropagation();
              shut();
            }}
          >
            <header className="mf-snag-head">
              <h2 id="snag-list-title" ref={heading} tabIndex={-1} className="mf-snag-title">
                {draft ? "What's wrong here?" : "Snag list"}
              </h2>
              <button type="button" className="mf-snag-close" aria-label="Close the snag list" onClick={shut}>
                <Icon name="close" size={14} />
              </button>
            </header>
            {draft ? (
              <Writing
                draft={draft}
                path={path}
                saving={saving}
                onSaving={setSaving}
                onWords={(words) => {
                  setDraft({ ...draft, words });
                }}
                onAround={
                  larger
                    ? () => {
                        const box = picked.getBoundingClientRect();
                        take(larger, box.left + (draft.at_x ?? 0.5) * box.width, box.top + (draft.at_y ?? 0.5) * box.height);
                      }
                    : null
                }
                onPointAgain={start}
                onDone={() => {
                  setDraft(null);
                  setDrafted(null);
                  next.current = point;
                }}
              />
            ) : (
              <div className="mf-snag-stack">
                <div className="mf-snag-actions">
                  <Button ref={point} variant="primary" onClick={start}>
                    Point at it
                  </Button>
                  <Button
                    onClick={() => {
                      take(null, 0, 0);
                    }}
                  >
                    The whole page
                  </Button>
                </div>
                {read.error && !read.data ? (
                  <LoadError inline what="What's open on this page" error={read.error} onRetry={() => void read.refetch()} />
                ) : read.isPending ? (
                  <p className="mf-snag-quiet">Loading…</p>
                ) : items.length === 0 ? (
                  <p className="mf-snag-quiet">Nothing is open on this page.</p>
                ) : (
                  <Here
                    items={items}
                    spots={spots}
                    shown={shown}
                    panel={panel}
                    onShow={show}
                    onGone={() => {
                      heading.current?.focus({ preventScroll: true });
                    }}
                  />
                )}
                {shown !== null && read.data && !items.some(({ id }) => id === shown) ? (
                  <p className="mf-snag-quiet" role="status">
                    {items.length < HERE_SHOWN ? "The one you asked for is done, or off the list." : `The one you asked for isn't among the first ${String(HERE_SHOWN)} here. If it's still open, the whole list has it.`}
                  </p>
                ) : null}
                <div className="mf-snag-foot">
                  <LinkButton size="small" to={PAGE}>
                    The whole list
                  </LinkButton>
                  {hidden ? null : (
                    <Button
                      size="small"
                      onClick={() => {
                        hideFlag(true);
                        setMode("shut");
                        toast({ tone: "neutral", text: "The flag is hidden in this browser. The Snag list in the admin brings it back." });
                      }}
                    >
                      Hide the flag
                    </Button>
                  )}
                </div>
              </div>
            )}
          </section>
        </>
      ) : null}
    </aside>
  );
}

export default function SnagTool() {
  const session = useSession();
  // Someone else signed in has a tool of their own, with none of the last one's words.
  return session.status === "signed-in" ? <Tool key={session.user.id} person={session.user.id} /> : null;
}
