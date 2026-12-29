// The sign-off (`dev plans/contracts/dishes.md` §2): what a draft still needs, the
// site's own page to read first, and "Mark as perfected", which says the name and
// the allergen line once more before it publishes. A published dish says who
// approved it and when, with Take it down.
import { useState } from "react";

import { Button, Card, Dialog, Pill, and, buttonClass } from "@/kernel";

import { dishPath, type AdminDish } from "../api";
import { missingWords } from "../editing";

/** "December 14, 2026", as every date a person reads (decision 0107). */
export function dayOf(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
}

export type SignOffProps = {
  dish: AdminDish;
  signs: boolean;
  /** Whether the form holds changes nobody has saved. */
  dirty: boolean;
  busy: boolean;
  onSign: () => void;
  onTakeDown: () => void;
};

export function SignOff({ dish, signs, dirty, busy, onSign, onTakeDown }: SignOffProps) {
  const [asking, setAsking] = useState<"sign" | "down" | null>(null);
  const live = dish.status === "published";
  const missing = missingWords(dish.missing);
  const close = () => {
    setAsking(null);
  };
  const view = (
    <a className={buttonClass({})} href={dishPath(dish.slug)} target="_blank" rel="noreferrer">
      {live ? "View on the site" : "See it on the site"}
    </a>
  );
  return (
    <Card title="Sign-off" actions={<Pill tone={live ? "success" : "neutral"}>{live ? "Perfected" : "Draft"}</Pill>} className="mf-dishes-sign">
      {live ? (
        <>
          <p className="mf-dishes-plain">
            {dish.signed_off ? `Perfected by ${dish.signed_off.by?.name ?? "someone whose account is gone"}, ${dayOf(dish.signed_off.at)}.` : "Perfected."}
          </p>
          {signs ? <p className="mf-dishes-hint">Saving a change to it shows at once, and signs it off again under your name.</p> : null}
          <div className="mf-dishes-actions">
            {view}
            <Button
              disabled={busy}
              onClick={() => {
                setAsking("down");
              }}
            >
              Take it down
            </Button>
          </div>
        </>
      ) : (
        <>
          <p className="mf-dishes-plain">Nobody sees this dish until it&rsquo;s marked as perfected.</p>
          {/* What's missing is the saved dish's, so changes not saved come first. */}
          {dirty ? <p className="mf-dishes-hint">Save your changes first.</p> : missing.length ? <p className="mf-dishes-hint">{`It still needs ${and(missing)}.`}</p> : null}
          {!signs ? <p className="mf-dishes-hint">Someone who may sign dishes off does that.</p> : null}
          <div className="mf-dishes-actions">
            {view}
            {signs ? (
              <Button
                variant="primary"
                disabled={busy || dirty || missing.length > 0}
                onClick={() => {
                  setAsking("sign");
                }}
              >
                Mark as perfected
              </Button>
            ) : null}
          </div>
          <p className="mf-dishes-hint">Until then, the page on the site opens only for people who work on dishes.</p>
        </>
      )}
      {asking === "sign" ? (
        <Dialog title={`Mark ${dish.name} as perfected?`} onClose={close}>
          <p className="mf-dialog-lead">It goes on the site right away, under your name, with this allergen line:</p>
          <blockquote className="mf-dishes-quote">{dish.allergens}</blockquote>
          <div className="mf-dialog-actions">
            <Button onClick={close}>Not yet</Button>
            <Button
              variant="primary"
              disabled={busy}
              onClick={() => {
                close();
                onSign();
              }}
            >
              Mark as perfected
            </Button>
          </div>
        </Dialog>
      ) : null}
      {asking === "down" ? (
        <Dialog title={`Take ${dish.name} down?`} onClose={close}>
          <p className="mf-dialog-lead">Its page goes from the site now, and it&rsquo;s a draft again until someone marks it as perfected.</p>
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
