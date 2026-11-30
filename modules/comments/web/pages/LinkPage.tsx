// The two pages a guest's mail links open (`dev plans/contracts/comments.md` §8, 4 and 7):
// /comments/confirm and /comments/unsubscribe, drawn as VM Website's CommentsConfirm and
// CommentsUnsubscribe boards: Confirm's 760px column, the display heading, a 54px button,
// and the accent's check once it's done. Each says what its link is for, with one button,
// then the done state. Opening one changes nothing, since link scanners open links; only
// the button does. Both are noindex.
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import { ApiProblem, Button, Seo, useSite } from "@/kernel";

import { api } from "../api";
import { CommentIcon } from "../icons";
import "../comments.css";

type Kind = "confirm" | "unsubscribe";

const WORDS: Record<Kind, { title: string; lead: string; button: string; done: string; line: string; path: string; verb: string }> = {
  confirm: {
    title: "Get replies by email",
    lead: "Press Confirm and replies to your comments will be emailed to you.",
    button: "Confirm",
    done: "You're confirmed",
    line: "Replies to your comments will come to this address. Each email has a link to stop them.",
    path: "/comments/confirm",
    verb: "confirm",
  },
  unsubscribe: {
    title: "Stop replies by email",
    lead: "Press Unsubscribe and replies to your comments won't be emailed to you again.",
    button: "Unsubscribe",
    done: "You're unsubscribed",
    line: "No more replies will be emailed to you. Your comments stay on the site.",
    path: "/comments/unsubscribe",
    verb: "unsubscribe",
  },
};

export function LinkPage({ kind }: { kind: Kind }) {
  const words = WORDS[kind];
  const site = useSite();
  const [search] = useSearchParams();
  const token = search.get("token") ?? "";
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const answer = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (done || failed) answer.current?.focus();
  }, [done, failed]);

  const press = async () => {
    setBusy(true);
    setFailed(null);
    try {
      await api.POST(kind === "confirm" ? "/api/comments/guests/confirm" : "/api/comments/unsubscribe", { body: { token } });
      setDone(true);
    } catch (error) {
      setFailed(
        error instanceof ApiProblem && error.status === 404
          ? "This link isn't one the site knows. Use the newest email's link."
          : "That didn't go through. Try again in a moment.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="mf-comments-page">
      <Seo title={site ? `${words.title} · ${site.name}` : words.title} description={words.lead} path={words.path} noindex />
      {done ? (
        <div role="status" tabIndex={-1} ref={answer} className="mf-comments-page-done">
          <span className="mf-comments-page-check" aria-hidden="true">
            <CommentIcon name="check" size={30} weight={2.4} />
          </span>
          <h1>{words.done}</h1>
          <p className="mf-comments-page-lead">{words.line}</p>
        </div>
      ) : (
        <>
          <h1>{words.title}</h1>
          {token ? (
            <>
              <p className="mf-comments-page-lead">{words.lead}</p>
              <Button variant="primary" className="mf-comments-page-button" onClick={() => void press()} disabled={busy}>
                {busy ? "Just a moment…" : words.button}
              </Button>
            </>
          ) : (
            <p className="mf-comments-page-lead">This page needs the link from the email. Open the link in the newest email to {words.verb}.</p>
          )}
          {failed ? (
            <div role="alert" tabIndex={-1} ref={answer} className="mf-comments-page-problem">
              {failed}
            </div>
          ) : null}
        </>
      )}
    </article>
  );
}
