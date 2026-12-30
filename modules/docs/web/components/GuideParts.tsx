// A guide's body, part by part (`dev plans/contracts/docs.md` §2). Only a part's
// `html` is HTML, made and cleaned by the server, and it goes through the kit's
// `Prose`; everything else is text.
import { Prose, Tabs } from "@/kernel";

import type { GuidePart } from "../api";
import { CodeBlock } from "./CodeBlock";
import "../docs.css";

type Of<Kind extends GuidePart["kind"]> = Extract<GuidePart, { kind: Kind }>;

export function GuideParts({ parts }: { parts: readonly GuidePart[] }) {
  return (
    <div className="mf-docs-parts">
      {/* A guide's parts never move while it's read: their place names them. */}
      {parts.map((part, at) => (
        <Part key={at} part={part} />
      ))}
    </div>
  );
}

function Part({ part }: { part: GuidePart }) {
  switch (part.kind) {
    case "words":
      return <Prose html={part.html} />;
    case "heading":
      return part.level === 2 ? <h2 id={part.id}>{part.title}</h2> : <h3 id={part.id}>{part.title}</h3>;
    case "code":
      return <CodeBlock code={part.code} />;
    case "picture":
      return <Picture part={part} />;
    case "say":
      return (
        <div className="mf-docs-say">
          {part.text.split("\n\n").map((each, at) => (
            <p key={at}>{each}</p>
          ))}
        </div>
      );
    case "note":
      return (
        <div className={part.careful ? "mf-docs-note mf-docs-note--careful" : "mf-docs-note"} role="note">
          <p className="mf-docs-note-name">{part.careful ? "Careful" : "Note"}</p>
          <GuideParts parts={part.parts} />
        </div>
      );
    case "tabs":
      return (
        <Tabs
          label={part.label}
          // Its place, not its words: an id with a space in it leaves the panel with no name.
          tabs={part.tabs.map((tab, at) => ({ id: String(at), label: tab.title, panel: <GuideParts parts={tab.parts} /> }))}
        />
      );
    case "choose":
      return (
        <div className="mf-docs-choose">
          <Choice choice={part.yes} kind="yes" />
          <Choice choice={part.no} kind="no" />
        </div>
      );
    case "rows":
      return (
        <dl className="mf-docs-rows">
          {part.rows.map((row) => (
            <div key={row.title}>
              <dt>{row.title}</dt>
              <dd>
                <Prose html={row.html} />
              </dd>
            </div>
          ))}
        </dl>
      );
  }
}

function Picture({ part }: { part: Of<"picture"> }) {
  return (
    <figure className="mf-docs-picture">
      <img src={part.src} alt={part.alt} width={part.width} height={part.height} loading="lazy" />
      {part.caption ? <figcaption>{part.caption}</figcaption> : null}
    </figure>
  );
}

function Choice({ choice, kind }: { choice: Of<"choose">["yes"]; kind: "yes" | "no" }) {
  return (
    <section className={`mf-docs-choice mf-docs-choice--${kind}`} aria-labelledby={choice.id}>
      <h2 id={choice.id}>{choice.title}</h2>
      <Prose html={choice.html} />
    </section>
  );
}
