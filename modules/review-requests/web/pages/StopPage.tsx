// The page a review email's Stop link opens (`dev plans/contracts/review-requests.md`
// §2). It says what its button does, and opening it changes nothing, since mail
// scanners open links. The server's copy (`server_copy.py`) has the same words.
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

import { ApiProblem, Button, Seo, useSite } from "@/kernel";

import { STOP, api, type StopLink } from "../api";
import "../review-requests.css";

const TITLE = "Stop review emails";
const LINE = "Press Stop and we won't email you to ask for a review again.";

export default function StopPage() {
  const site = useSite();
  const [search] = useSearchParams();
  const token = search.get("token") ?? "";
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<StopLink | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const answer = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (done || failed) answer.current?.focus();
  }, [done, failed]);

  const press = async () => {
    setBusy(true);
    setFailed(null);
    try {
      const { data } = await api.POST(STOP, { params: { query: { token } } });
      if (!data) throw new Error("The site answered without saying it stopped.");
      setDone(data);
    } catch (error) {
      setFailed(
        error instanceof ApiProblem && error.status === 404
          ? "This link isn't one the site knows any more. If another email comes, use the link in that one."
          : "That didn't go through. Try again in a moment.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="mf-reviews-stop">
      <Seo title={site ? `${TITLE} · ${site.name}` : TITLE} description={LINE} path="/review-requests/stop" noindex />
      {done ? (
        <div role="status" tabIndex={-1} ref={answer} className="mf-reviews-stop-answer">
          <h1>That&rsquo;s stopped</h1>
          <p>We won&rsquo;t email {done.email_hint} to ask for a review again.</p>
        </div>
      ) : (
        <>
          <h1>{TITLE}</h1>
          {token ? (
            <>
              <p>{LINE}</p>
              <Button variant="primary" disabled={busy} onClick={() => void press()}>
                {busy ? "Just a moment…" : "Stop"}
              </Button>
            </>
          ) : (
            <p>This page needs the link from the email. Open &ldquo;Stop these emails&rdquo; at the bottom of it.</p>
          )}
          {failed ? (
            <div role="alert" tabIndex={-1} ref={answer} className="mf-reviews-stop-failed">
              {failed}
            </div>
          ) : null}
        </>
      )}
    </article>
  );
}
