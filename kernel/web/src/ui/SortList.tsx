/**
 * Rows put in order by touch, mouse or keyboard (decision 0156;
 * `dev plans/contracts/sort-list.md`). Four modules had each built one on the
 * browser's own drag and drop, which a finger can't work: on a phone only Move
 * up and Move down did anything.
 *
 *     <SortList label="Dishes, in order" items={dishes} idOf={(dish) => dish.id}
 *               nameOf={(dish) => dish.name} onMove={move} still={saving}>
 *       {(dish, { grip, steps }) => <>{grip} {dish.name} {steps}</>}
 *     </SortList>
 *
 * - The **grip** is dragged by finger, pen or mouse; a mouse may drag the row by
 *   any part that isn't a control. The other rows make room as it goes, the page
 *   scrolls when it reaches an edge, and Escape puts it back.
 * - On the grip, the up and down arrows move the row a place, Home and End to
 *   either end.
 * - The **steps**, Move up and Move down, are there for whoever can't drag (WCAG
 *   2.5.7). Where a row has no room, `steps="asked"` shows them beside the grip
 *   once it's pressed.
 *
 * `onMove(from, to)` hands up one move. The page keeps the order and saves it:
 * draw the new one at once, so the row stays where it was dropped.
 */
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent as Pressed, type ReactNode } from "react";

import { Button } from "./Button";
import { Icon } from "./Icon";

export type SortRow = {
  /** The row's place in the list as it stands, from 0. */
  index: number;
  /** What it's dragged by; null where the list can't be put in order. */
  grip: ReactNode;
  /** Move up and Move down; null where the grip shows them, or the list can't be put in order. */
  steps: ReactNode;
};

export type SortListProps<T> = {
  /** What the list is, and that it's in order: "Dishes, in order". */
  label: string;
  items: readonly T[];
  idOf: (item: T) => string;
  /** What a row is called where it's moved: "Move Harbour lights up". */
  nameOf: (item: T) => string;
  onMove: (from: number, to: number) => void;
  /** False for someone who may look but not put it in order: no grip and no steps. */
  movable?: boolean;
  /** While an order is being saved: nothing moves, and the focus stays where it is. */
  still?: boolean;
  /** `asked` keeps Move up and Move down out of the row until its grip is pressed. */
  steps?: "shown" | "asked";
  className?: string | undefined;
  rowClassName?: ((item: T, index: number) => string | undefined) | undefined;
  children: (item: T, row: SortRow) => ReactNode;
};

/** How far the pointer goes before a press is a drag. */
const SLACK = 4;
/** How near an edge of what scrolls it has to come, and how fast that goes at most, each frame. */
const EDGE = 56;
const FASTEST = 14;
const CONTROLS = "button, a, input, select, textarea, label, summary, [contenteditable]";

type Box = { top: number; height: number };
type Drag = { id: string; from: number; to: number; by: number; room: number };

/** The place a row lands in once it's moved by `by`: past each row whose middle the edge that leads has passed. */
export function landing(boxes: readonly Box[], from: number, by: number): number {
  const mine = boxes[from];
  let to = from;
  if (!mine) return to;
  boxes.forEach((box, at) => {
    const middle = box.top + box.height / 2;
    if (at > from && mine.top + mine.height + by > middle) to = at;
    else if (at < from && mine.top + by < middle) to = Math.min(to, at);
  });
  return to;
}

/** How far a row that isn't dragged moves aside. */
function aside(at: number, drag: Drag): number {
  if (at > drag.from && at <= drag.to) return -drag.room;
  if (at < drag.from && at >= drag.to) return drag.room;
  return 0;
}

/** The nearest thing around the list that scrolls up and down: the page, or a box in it. */
function scrollerOf(node: HTMLElement): HTMLElement {
  for (let at = node.parentElement; at; at = at.parentElement) {
    const flow = getComputedStyle(at).overflowY;
    if ((flow === "auto" || flow === "scroll") && at.scrollHeight > at.clientHeight) return at;
  }
  return (document.scrollingElement ?? document.documentElement) as HTMLElement;
}

export function SortList<T>({ label, items, idOf, nameOf, onMove, movable = true, still = false, steps = "shown", className, rowClassName, children }: SortListProps<T>) {
  const hint = useId();
  const list = useRef<HTMLOListElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [asked, setAsked] = useState<string | null>(null);
  const [said, setSaid] = useState("");
  // The press under way: what ends it takes its listeners off the window.
  const stop = useRef<(() => void) | null>(null);
  // A drag that ends on the grip it began on is a click there too: that one isn't a press.
  const slid = useRef(false);
  const now = useRef({ items, idOf, nameOf, onMove, still });
  useLayoutEffect(() => {
    now.current = { items, idOf, nameOf, onMove, still };
  });

  const move = useCallback((from: number, to: number) => {
    const { items: all, nameOf: name, onMove: tell, still: held } = now.current;
    const item = all[from];
    if (item === undefined || held || to < 0 || to >= all.length || to === from) return;
    setSaid(`${name(item)} is number ${String(to + 1)} of ${String(all.length)}.`);
    tell(from, to);
  }, []);

  // A list read again while a row is held isn't the one it was lifted from: the row goes back.
  const order = items.map(idOf).join("\n");
  useEffect(
    () => () => {
      stop.current?.();
    },
    [order],
  );

  function press(event: Pressed<HTMLElement>, item: T, from: number) {
    slid.current = false;
    const rows = list.current;
    if (!movable || still || event.button !== 0 || !event.isPrimary || !rows) return;
    const id = idOf(item);
    const { pointerId, clientX, clientY } = event;
    const scroller = scrollerOf(rows);
    const page = scroller === document.scrollingElement || scroller === document.documentElement;
    const began = scroller.scrollTop;
    let boxes: Box[] | null = null;
    let room = 0;
    let to = from;
    let at = clientY;
    let frame = 0;

    const draw = () => {
      if (!boxes) return;
      const by = at - clientY + (scroller.scrollTop - began);
      to = landing(boxes, from, by);
      setDrag({ id, from, to, by, room });
    };
    /** Near an edge what scrolls moves on, faster the nearer; the row stays under the pointer. */
    const creep = () => {
      const edges = page ? { top: 0, bottom: window.innerHeight } : scroller.getBoundingClientRect();
      // Only towards the edge it's going to: one lifted beside the other edge is on its way from it.
      const past = at < clientY ? Math.min(0, at - edges.top - EDGE) : Math.max(0, at - edges.bottom + EDGE);
      if (past !== 0) {
        const before = scroller.scrollTop;
        scroller.scrollTop += Math.max(-1, Math.min(1, past / EDGE)) * FASTEST;
        if (scroller.scrollTop !== before) draw();
      }
      frame = requestAnimationFrame(creep);
    };
    const moved = (next: PointerEvent) => {
      if (next.pointerId !== pointerId) return;
      at = next.clientY;
      if (!boxes) {
        if (Math.hypot(next.clientX - clientX, next.clientY - clientY) < SLACK) return;
        boxes = [...rows.children].map((row) => {
          const box = row.getBoundingClientRect();
          return { top: box.top, height: box.height };
        });
        const mine = boxes[from] as Box;
        const after = boxes[from + 1];
        const before = boxes[from - 1];
        // Its height, and the space the list keeps between two rows.
        room = after ? after.top - mine.top : before ? mine.top + mine.height - before.top - before.height : mine.height;
        slid.current = true;
        window.getSelection()?.removeAllRanges();
        frame = requestAnimationFrame(creep);
      }
      draw();
    };
    const over = () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", moved);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", cancelled);
      window.removeEventListener("keydown", keyed, true);
      stop.current = null;
      setDrag(null);
    };
    const up = (last: PointerEvent) => {
      if (last.pointerId !== pointerId) return;
      const lands = boxes ? to : from;
      over();
      move(from, lands);
    };
    const cancelled = (last: PointerEvent) => {
      if (last.pointerId === pointerId) over();
    };
    // Escape is the drag's before it's a dialog's that the list stands in.
    const keyed = (key: globalThis.KeyboardEvent) => {
      if (key.key !== "Escape" || !boxes) return;
      key.preventDefault();
      key.stopPropagation();
      over();
    };
    stop.current?.();
    stop.current = over;
    window.addEventListener("pointermove", moved);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", cancelled);
    window.addEventListener("keydown", keyed, true);
  }

  function keyed(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const to = event.key === "ArrowUp" ? index - 1 : event.key === "ArrowDown" ? index + 1 : event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 : null;
    if (to !== null) {
      event.preventDefault();
      move(index, to);
    } else if (event.key === "Escape" && asked !== null) {
      event.preventDefault();
      setAsked(null);
    }
  }

  return (
    <>
      <p id={hint} hidden>
        {steps === "asked" ? "Drag it, use the up and down arrow keys, or press it for Move up and Move down." : "Drag it, or use the up and down arrow keys."}
      </p>
      <p role="status" className="mf-visually-hidden">
        {said}
      </p>
      <ol ref={list} className={["mf-sort", drag ? "mf-sort--moving" : "", className ?? ""].filter(Boolean).join(" ")} aria-label={label}>
        {items.map((item, index) => {
          const id = idOf(item);
          const name = nameOf(item);
          const held = drag?.id === id;
          const shift = drag ? (held ? drag.by : aside(index, drag)) : 0;
          const step = (to: number, way: "up" | "down") => {
            const off = still || to < 0 || to >= items.length;
            return (
              // Not `disabled`: at either end the focus would fall off the button that took the row there.
              <Button
                size="small"
                icon="chevron-down"
                className={`mf-sort-step mf-sort-step--${way}${to < 0 || to >= items.length ? " mf-sort-step--end" : ""}`}
                aria-label={`Move ${name} ${way}`}
                aria-disabled={off || undefined}
                onClick={() => {
                  if (!off) move(index, to);
                }}
              />
            );
          };
          const both = (
            <span className="mf-sort-steps">
              {step(index - 1, "up")}
              {step(index + 1, "down")}
            </span>
          );
          const grip = movable ? (
            <span className="mf-sort-handle">
              <button
                type="button"
                className="mf-sort-grip"
                aria-label={`Move ${name}`}
                aria-describedby={hint}
                aria-disabled={still || undefined}
                {...(steps === "asked" ? { "aria-expanded": asked === id } : {})}
                title="Drag to put it in order"
                onPointerDown={(event) => {
                  press(event, item, index);
                }}
                onClick={(event) => {
                  // Enter and Space are never the end of a drag.
                  if (steps === "asked" && (event.detail === 0 || !slid.current)) setAsked(asked === id ? null : id);
                }}
                onKeyDown={(event) => {
                  keyed(event, index);
                }}
              >
                <Icon name="grip" />
              </button>
              {steps === "asked" && asked === id ? both : null}
            </span>
          ) : null;
          return (
            <li
              key={id}
              className={["mf-sort-row", held ? "mf-sort-row--held" : "", rowClassName?.(item, index) ?? ""].filter(Boolean).join(" ")}
              style={shift ? { transform: `translateY(${String(shift)}px)` } : undefined}
              // A picture in the row would be dragged on its own.
              onDragStart={(event) => {
                event.preventDefault();
              }}
              onPointerDown={(event) => {
                // A mouse may take the row anywhere but by a control; a finger there is scrolling the page.
                if (event.pointerType === "mouse" && !(event.target as Element).closest(CONTROLS)) press(event, item, index);
              }}
            >
              {children(item, { index, grip, steps: movable && steps === "shown" ? both : null })}
            </li>
          );
        })}
      </ol>
    </>
  );
}
