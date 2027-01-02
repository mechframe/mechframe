// Pointing at what's wrong: a sheet of glass over the page, so a press picks what's under it
// and the page never hears it: no link followed, no button pressed, no video started, one from
// another site among them. The page scrolls under it as ever. By keyboard, the arrow keys go
// through the page's things and Enter picks.
import { useEffect, useId, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";

import { Button } from "@/kernel";

import { thingWords } from "../api";
import { thingAt, thingOf, thingsHere, wordsOf } from "../place";
import { Outline } from "./Marks";

const named = (element: Element): string => thingWords({ thing: thingOf(element), says: wordsOf(element).slice(0, 120) });

/** A thing brought to where it can be seen, clear of a header that stays and of the bar. */
function bringIn(element: Element): void {
  const box = element.getBoundingClientRect();
  if (box.top < 100 || box.bottom > window.innerHeight - 160) element.scrollIntoView({ block: "center", behavior: "instant" });
}

export function Pointing({ onPick, onWhole, onStop }: { onPick: (element: Element, x: number, y: number) => void; onWhole: () => void; onStop: () => void }) {
  const [over, setOver] = useState<Element | null>(null);
  const [said, setSaid] = useState("");
  const [up, setUp] = useState(false);
  const glass = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const mouse = useRef<{ x: number; y: number } | null>(null);
  const how = useId();

  useEffect(() => {
    glass.current?.focus({ preventScroll: true });
  }, []);
  const stop = useRef(onStop);
  useEffect(() => {
    stop.current = onStop;
  });
  useEffect(() => {
    // Wherever the focus is, and before the page hears it: Escape stops, and Tab goes round the
    // glass and the bar's buttons, so a link on the page is never reached, to be followed.
    const pressed = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "Escape" && event.key !== "Tab") return;
      event.preventDefault();
      event.stopPropagation();
      if (event.key === "Escape") {
        stop.current();
        return;
      }
      const stops = [glass.current, ...(bar.current?.querySelectorAll("button") ?? [])];
      const at = stops.findIndex((each) => each === document.activeElement);
      const next = event.shiftKey ? (at <= 0 ? stops.length : at) - 1 : (at + 1) % stops.length;
      stops[next]?.focus({ preventScroll: true });
    };
    // The page moved under a pointer that didn't.
    const moved = () => {
      if (mouse.current) setOver(thingAt(mouse.current.x, mouse.current.y));
    };
    window.addEventListener("keydown", pressed, true);
    window.addEventListener("scroll", moved, { capture: true, passive: true });
    return () => {
      window.removeEventListener("keydown", pressed, true);
      window.removeEventListener("scroll", moved, { capture: true });
    };
  }, []);

  const go = (to: (all: Element[], at: number) => number) => {
    const all = thingsHere();
    if (all.length === 0) return;
    const at = over ? all.indexOf(over) : -1;
    const next = all[Math.min(all.length - 1, Math.max(0, to(all, at)))];
    if (!next) return;
    mouse.current = null; // the keys have it now
    bringIn(next);
    setOver(next);
    setSaid(named(next));
  };
  /** The first one in view, for a first press. */
  const first = (all: Element[]) => Math.max(0, all.findIndex((each) => each.getBoundingClientRect().top >= 0));

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowDown" || event.key === "ArrowRight") go((all, at) => (at < 0 ? first(all) : at + 1));
    else if (event.key === "ArrowUp" || event.key === "ArrowLeft") go((all, at) => (at < 0 ? first(all) : at - 1));
    else if (event.key === "Home") go(() => 0);
    else if (event.key === "End") go((all) => all.length - 1);
    else if (event.key === "Enter" || event.key === " ") {
      if (over) {
        const box = over.getBoundingClientRect();
        onPick(over, box.left + box.width / 2, box.top + box.height / 2);
      }
    } else return;
    event.preventDefault();
  };
  const onClick = (event: MouseEvent<HTMLDivElement>) => {
    const picked = thingAt(event.clientX, event.clientY);
    if (picked) onPick(picked, event.clientX, event.clientY);
    else onWhole(); // the bare page
  };

  return (
    <>
      <div
        ref={glass}
        role="application"
        tabIndex={0}
        aria-label="Point at what's wrong"
        aria-describedby={how}
        className="mf-snag-glass"
        onKeyDown={onKeyDown}
        onClick={onClick}
        onPointerMove={(event) => {
          if (event.pointerType === "touch") return; // a finger that scrolls; a tap picks
          mouse.current = { x: event.clientX, y: event.clientY };
          setOver(thingAt(event.clientX, event.clientY));
        }}
      />
      {over ? (
        <div className="mf-snag-layer">
          <Outline element={over} />
        </div>
      ) : null}
      <div ref={bar} className="mf-snag-bar" data-up={up || undefined}>
        <div className="mf-snag-bar-words">
          <p className="mf-snag-strong" id={how}>
            Press what&apos;s wrong. <span className="mf-snag-keys">Or use the arrow keys and Enter; Escape stops.</span>
          </p>
          <p className={over ? "mf-snag-over" : "mf-snag-quiet"} aria-hidden="true">
            {over ? named(over) : "Links and buttons do nothing while you point."}
          </p>
          <p className="mf-visually-hidden" role="status">
            {said}
          </p>
        </div>
        <div className="mf-snag-actions">
          <Button size="small" onClick={onStop}>
            Stop
          </Button>
          <Button size="small" onClick={onWhole}>
            The whole page
          </Button>
          <Button
            size="small"
            onClick={() => {
              setUp(!up);
              glass.current?.focus({ preventScroll: true });
            }}
          >
            {up ? "Move this down" : "Move this up"}
          </Button>
        </div>
      </div>
    </>
  );
}
