// Where the picker stands (`dev plans/contracts/swap-picker.md` §2): what a
// draft still needs, and "Put it live", which says every choice's name and
// allergen line once more, each beside its dish's own, before it goes on the
// site. A live one says so, with Take it down.
import { useState } from "react";

import { Button, Card, Dialog, Pill } from "@/kernel";

import type { AdminPicker } from "../api";
import { lackWords } from "../editing";

export type GoLiveProps = {
  picker: AdminPicker;
  /** Whether the site's code still names its place. */
  named: boolean;
  publishes: boolean;
  /** Whether the form holds changes nobody has saved. */
  dirty: boolean;
  busy: boolean;
  onPublish: () => void;
  onTakeDown: () => void;
};

export function GoLive({ picker, named, publishes, dirty, busy, onPublish, onTakeDown }: GoLiveProps) {
  const [asking, setAsking] = useState<"live" | "down" | null>(null);
  const live = picker.status === "published";
  const lacks = lackWords(picker);
  const close = () => {
    setAsking(null);
  };
  return (
    <Card title="On the site" actions={<Pill tone={live ? "success" : "neutral"}>{live ? "Live" : "Draft"}</Pill>}>
      <div className="mf-swap-stack">
        {live ? (
          <>
            <p className="mf-swap-plain">{named ? "Visitors see it now." : "Nobody sees it: no page has its place any more."}</p>
            {publishes && named ? <p className="mf-swap-hint">Saving a change to it shows on the site at once.</p> : null}
          </>
        ) : (
          <>
            <p className="mf-swap-plain">Nobody sees it until it&rsquo;s put live.</p>
            {/* What's missing is the saved picker's, so changes not saved come first. */}
            {dirty ? (
              <p className="mf-swap-hint">Save your changes first.</p>
            ) : lacks.length ? (
              <ul className="mf-swap-lacks" aria-label="What it still needs">
                {lacks.map((each) => (
                  <li key={each}>{each}</li>
                ))}
              </ul>
            ) : null}
            {publishes ? null : <p className="mf-swap-hint">Someone who may put pickers live does that.</p>}
          </>
        )}
        <div className="mf-swap-actions">
          {live ? (
            <Button
              disabled={busy}
              onClick={() => {
                setAsking("down");
              }}
            >
              Take it down
            </Button>
          ) : publishes && named ? (
            <Button
              variant="primary"
              disabled={busy || dirty || lacks.length > 0}
              onClick={() => {
                setAsking("live");
              }}
            >
              Put it live
            </Button>
          ) : null}
        </div>
      </div>
      {asking === "live" ? (
        <Dialog title={`Put ${picker.title} live?`} onClose={close} wide>
          <p className="mf-dialog-lead">It goes on the site right away. Read each choice&rsquo;s allergen line once more: it has to cover everything in what someone gets with that choice.</p>
          <ul className="mf-swap-read" aria-label="Allergen lines">
            {picker.choices.map((choice) => (
              <li key={choice.id}>
                <span className="mf-swap-strong">{choice.name}</span>
                <blockquote className="mf-swap-quote">{choice.allergens.text}</blockquote>
                {choice.about?.caution ? <p className="mf-swap-hint">{`${choice.about.title ?? "Its dish"}'s own line says: ${choice.about.caution}`}</p> : null}
              </li>
            ))}
          </ul>
          <div className="mf-dialog-actions">
            <Button onClick={close}>Not yet</Button>
            <Button
              variant="primary"
              disabled={busy}
              onClick={() => {
                close();
                onPublish();
              }}
            >
              Put it live
            </Button>
          </div>
        </Dialog>
      ) : null}
      {asking === "down" ? (
        <Dialog title={`Take ${picker.title} down?`} onClose={close}>
          <p className="mf-dialog-lead">It goes from the site within a minute, and it&rsquo;s a draft again until someone puts it live.</p>
          <div className="mf-dialog-actions">
            <Button onClick={close}>Keep it up</Button>
            <Button
              variant="primary"
              disabled={busy}
              onClick={() => {
                close();
                onTakeDown();
              }}
            >
              Take it down
            </Button>
          </div>
        </Dialog>
      ) : null}
    </Card>
  );
}
