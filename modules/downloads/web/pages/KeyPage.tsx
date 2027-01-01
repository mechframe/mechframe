// The page an emailed key opens (/downloads/:key; `dev plans/contracts/marketplace.md`
// §8, 7): the file, how many downloads are left, and Download, which makes a fresh
// link and spends one, as the account's Downloads does. A site whose key page is
// elsewhere (downloads' `Options`) draws its own from `useKey`. The site's frame draws
// the `<main>` it sits in.
import { useParams } from "react-router";

import { ApiProblem, Button, Card, Seo, useSite } from "@/kernel";

import { closedWords, described, follow, usesLeft } from "../api";
import { useKey } from "../reads";
import "../downloads.css";

function refusal(error: unknown): string {
  if (error instanceof ApiProblem) {
    if (error.code === "downloads.used_up") return "You've used all your downloads of this file. Ask the site for more.";
    if (error.code === "downloads.held") return closedWords({ lost: error.extra.lost === true }).why;
    if (error.code === "downloads.revoked") return "This purchase was refunded or revoked, so it no longer downloads.";
    if (error.status === 429) return "That's a lot of tries. Wait a few minutes, then try again.";
  }
  return "The link couldn't be made. Try again in a moment.";
}

export default function KeyPage() {
  const site = useSite();
  const { key = "" } = useParams();
  const found = useKey(key);
  const item = found.data;
  const gone = found.error instanceof ApiProblem && (found.error.status === 404 || found.error.status === 422);

  return (
    <div className="mf-downloads-key">
      {site ? <Seo title={`Your download · ${site.name}`} description="Download what you bought." noindex /> : null}
      <h1>Your download</h1>
      {gone ? (
        <p>This download link isn&apos;t one this site gave out. Check the link in your email.</p>
      ) : found.error ? (
        <p role="alert">{refusal(found.error)}</p>
      ) : !item ? (
        <p aria-busy="true">Finding your download…</p>
      ) : (
        <Card>
          <div className="mf-downloads-row">
            <div className="mf-downloads-words">
              <span className="mf-downloads-title">{item.title}</span>
              <span className="mf-downloads-line">{described(item)}</span>
              <span className="mf-downloads-left">{item.revoked ? "Revoked" : item.held ? closedWords(item).word : usesLeft(item)}</span>
            </div>
            {item.revoked ? (
              <span className="mf-downloads-done">This purchase was refunded or revoked, so it no longer downloads.</span>
            ) : item.held ? (
              <span className="mf-downloads-done">{closedWords(item).why}</span>
            ) : item.uses_left <= 0 ? (
              <span className="mf-downloads-done">Download limit reached</span>
            ) : (
              <Button
                variant="primary"
                className="mf-downloads-button"
                disabled={found.link.isPending}
                onClick={() => {
                  void found.link.mutateAsync().then((made) => {
                    follow(made.url);
                  }, () => undefined);
                }}
              >
                Download
              </Button>
            )}
          </div>
          {found.link.error ? <p role="alert">{refusal(found.link.error)}</p> : null}
        </Card>
      )}
      <p className="mf-downloads-note">Each Download makes a fresh link that works for a few minutes.</p>
    </div>
  );
}
