// The top of the page (`dev plans/contracts/review-requests.md` §2): whether review
// requests are on, what's still missing, the switch itself for whoever may use it,
// and the customers held for staff. Switching on asks first, and says who will hear
// from the site by themselves and who won't.
import { useState } from "react";
import { Link } from "react-router";

import { Attention, Button, Card, Dialog, Pill } from "@/kernel";

import { api, customers, planWords, type Missing, type Overview } from "../api";
import { useAct } from "../reads";

const MISSING: Record<Missing, { what: string; why: string; label: string; to: string }> = {
  link: { what: "There's nowhere to send people yet", why: "Add the link where your customers write a review.", label: "Add the link", to: "/admin/settings" },
  postal_address: { what: "There's no postal address", why: "US law puts one in an email like this. A P.O. box will do.", label: "Add it", to: "/admin/settings" },
  mail: { what: "This site has no mail set up", why: "Every email would go nowhere. Set the mail variables on the host, then deploy.", label: "See System", to: "/admin/settings/system" },
};

function SwitchOn({ overview, onClose }: { overview: Overview; onClose: () => void }) {
  const { busy, act } = useAct();
  // Open until the site answers, by Escape too.
  const close = () => {
    if (!busy) onClose();
  };
  const { waiting, passed, held } = overview.counts;
  const later = waiting - passed;
  const late = passed + held;
  return (
    <Dialog title="Switch on review requests?" onClose={close}>
      <p className="mf-dialog-lead">{planWords(overview)}</p>
      {later > 0 ? <p className="mf-dialog-lead">{customers(later)} in the list will be asked, each on their own day.</p> : null}
      {late > 0 ? <p className="mf-dialog-lead">{customers(late)} should have been asked before today. They won&rsquo;t be, unless you ask them yourself.</p> : null}
      <p className="mf-dialog-lead">Everyone gets the same email, happy or not. Don&rsquo;t offer anything for a review: Google doesn&rsquo;t allow it.</p>
      <div className="mf-dialog-actions">
        <Button disabled={busy} onClick={close}>
          Not yet
        </Button>
        <Button
          variant="primary"
          disabled={busy}
          onClick={() => {
            void act(async () => {
              await api.PUT("/api/review-requests/admin/switch", { body: { on: true } });
              return "Review requests are on.";
            }).then((done) => {
              if (done) onClose();
            });
          }}
        >
          Switch them on
        </Button>
      </div>
    </Dialog>
  );
}

function AskAll({ count, onClose }: { count: number; onClose: () => void }) {
  const { busy, act } = useAct();
  const close = () => {
    if (!busy) onClose();
  };
  return (
    <Dialog title={`Ask ${count === 1 ? "them" : `all ${customers(count)}`}?`} onClose={close}>
      <p className="mf-dialog-lead">Their emails start going at the next sending time. Remove anyone it&rsquo;s too late to ask first.</p>
      <div className="mf-dialog-actions">
        <Button disabled={busy} onClick={close}>
          Not yet
        </Button>
        <Button
          variant="primary"
          disabled={busy}
          onClick={() => {
            void act(async () => {
              const { data } = await api.POST("/api/review-requests/admin/held/ask");
              return `${customers(data?.asking ?? 0)} will be asked.`;
            }).then((done) => {
              if (done) onClose();
            });
          }}
        >
          Ask them all
        </Button>
      </div>
    </Dialog>
  );
}

export function Sending({ overview, maySwitch }: { overview: Overview; maySwitch: boolean }) {
  const { busy, act } = useAct();
  const [asking, setAsking] = useState<"on" | "all" | null>(null);
  const { on, missing, counts } = overview;
  const close = () => {
    setAsking(null);
  };
  return (
    <>
      {missing.map((each) => {
        const { what, why, label, to } = MISSING[each];
        return <Attention key={each} tone={on ? "danger" : "warning"} what={what} why={on ? `${why} Until then, nothing goes out.` : why} action={{ label, to }} />;
      })}
      <Card title="Sending">
        <div className="mf-reviews-sending">
          <div className="mf-reviews-sending-words">
            <Pill tone={on ? (missing.length > 0 ? "warning" : "success") : "neutral"}>{on ? "On" : "Off"}</Pill>
            <p>
              {on
                ? planWords(overview)
                : "Nobody is emailed. Add customers whenever you like: they're only asked once this is on."}
            </p>
          </div>
          {maySwitch ? (
            on ? (
              <Button
                disabled={busy}
                onClick={() => {
                  void act(async () => {
                    await api.PUT("/api/review-requests/admin/switch", { body: { on: false } });
                    return "Review requests are off. Nobody is emailed.";
                  });
                }}
              >
                Switch off
              </Button>
            ) : missing.length === 0 ? (
              <Button
                variant="primary"
                onClick={() => {
                  setAsking("on");
                }}
              >
                Switch on
              </Button>
            ) : null
          ) : on ? null : (
            <p className="mf-reviews-quiet">Only the site&rsquo;s owner can switch this on.</p>
          )}
        </div>
        {maySwitch && !on && missing.length > 0 ? <p className="mf-reviews-quiet">You can switch it on once nothing above is missing.</p> : null}
      </Card>
      {on && counts.held > 0 ? (
        <Attention
          tone="info"
          what={`${counts.held === 1 ? "1 customer is" : `${customers(counts.held)} are`} waiting for you to ask`}
          why="Their day passed while nothing could go out, so nobody was emailed by surprise."
          {...(missing.length === 0
            ? {
                action: {
                  label: counts.held === 1 ? "Ask them" : "Ask them all",
                  onPress: () => {
                    setAsking("all");
                  },
                },
              }
            : {})}
        />
      ) : null}
      {asking === "on" ? <SwitchOn overview={overview} onClose={close} /> : null}
      {asking === "all" ? <AskAll count={counts.held} onClose={close} /> : null}
    </>
  );
}

/** The email as a made-up customer gets it, with a test to yourself. */
export function TheEmail({ overview }: { overview: Overview }) {
  const { busy, act } = useAct();
  const { email } = overview;
  const mail = !overview.missing.includes("mail");
  return (
    <div className="mf-reviews-list">
      <Card title="The email" className="mf-reviews-email">
        <p className="mf-reviews-subject">
          <span className="mf-reviews-quiet">Subject:</span> {email.subject}
        </p>
        <div className="mf-reviews-paper">
          {email.paragraphs.map((each, at) => (
            <p key={at}>{each}</p>
          ))}
          {email.places.map(({ name, url }) => (
            <p key={url}>
              <a href={url} target="_blank" rel="noreferrer">
                Review us on {name}
                <span className="mf-visually-hidden"> (opens in a new tab)</span>
              </a>
            </p>
          ))}
          {email.about ? <p className="mf-reviews-quiet">{email.about}</p> : null}
          <hr />
          {email.footer.map((each) => (
            <p key={each} className="mf-reviews-quiet">
              {each}
            </p>
          ))}
          <p className="mf-reviews-quiet">Stop these emails</p>
        </div>
      </Card>
      <p className="mf-reviews-quiet">
        Sam and the kitchen are made up. <Link to="/admin/settings">Change the words in Settings</Link>, under Review requests.
      </p>
      {mail ? (
        <Button
          disabled={busy}
          onClick={() => {
            void act(async () => {
              const { data } = await api.POST("/api/review-requests/admin/test");
              return `A test is on its way to ${data?.to ?? "you"}.`;
            });
          }}
        >
          Send me a test
        </Button>
      ) : null}
    </div>
  );
}
