// Code to copy: the words as they are, wrapped rather than cut off on a phone, and
// a Copy button that says when it's done. A browser that won't let a page write to
// the clipboard gets the code selected instead, ready for the reader's own copy.
import { useEffect, useRef, useState } from "react";

import "../docs.css";

export type CodeBlockProps = {
  code: string;
  /** What the code is, for a screen reader's button: "Copy the command". "Copy" when left out. */
  what?: string;
};

type Copied = "no" | "copied" | "selected";
const WORDS: Record<Copied, string> = { no: "Copy", copied: "Copied", selected: "Selected" };
/** How long the button says so. */
const SAYS_MS = 2500;

export function CodeBlock({ code, what }: CodeBlockProps) {
  const [state, setState] = useState<Copied>("no");
  const words = useRef<HTMLElement>(null);

  useEffect(() => {
    if (state === "no") return;
    const timer = setTimeout(() => {
      setState("no");
    }, SAYS_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [state]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setState("copied");
    } catch {
      if (words.current) getSelection()?.selectAllChildren(words.current);
      setState("selected");
    }
  };

  return (
    <div className="mf-docs-code" data-lines={code.includes("\n") ? "many" : "one"}>
      <pre>
        <code ref={words}>{code}</code>
      </pre>
      <button type="button" className="mf-docs-copy" aria-label={state === "no" ? what : undefined} onClick={() => void copy()}>
        {WORDS[state]}
      </button>
      <span className="mf-visually-hidden" role="status">
        {state === "copied" ? "Copied" : state === "selected" ? "The code is selected: copy it with your keyboard." : ""}
      </span>
    </div>
  );
}
