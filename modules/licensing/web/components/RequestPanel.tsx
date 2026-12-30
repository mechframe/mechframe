// One request for a license beside the list (`dev plans/contracts/licensing.md` §2):
// what they want a beat for, in their words. A reply goes from the reader's own
// email; the site only marks the request.
import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { Link } from "react-router";

import { Attention, Button, Pill, buttonClass, failureWords, useToast, when } from "@/kernel";

import { BEATS_PAGE, REQUEST, REQUESTS, REQUEST_WORDS, USE_WORDS, type LicenseRequest, type RequestStatus } from "../admin";
import { api } from "../api";
import { Fact } from "./LicensePanel";

/** Why a request was held as spam, in words: the kernel's bot check's reasons. */
const HELD: Readonly<Record<string, string>> = {
  honeypot: "It filled in the form's hidden trap",
  too_fast: "It was sent faster than a person types",
  not_from_form: "It wasn't sent from the form",
  provider_error: "The bot check couldn't be made",
};

export function heldWords(reason: string): string {
  return HELD[reason] ?? `Held by the bot check (${reason})`;
}

/** The reader's own mail, opened on a reply. */
export function replyTo(request: Pick<LicenseRequest, "email" | "beat">): string {
  return `mailto:${encodeURIComponent(request.email)}?subject=${encodeURIComponent(`Your request for ${request.beat}`)}`;
}

const MOVES: Record<RequestStatus, readonly { status: RequestStatus; label: string; done: string }[]> = {
  new: [
    { status: "answered", label: "Mark answered", done: "Marked answered." },
    { status: "closed", label: "Close it", done: "The request is closed." },
  ],
  answered: [
    { status: "closed", label: "Close it", done: "The request is closed." },
    { status: "new", label: "Mark new", done: "It's new again." },
  ],
  closed: [{ status: "new", label: "Open it again", done: "It's new again." }],
};

export function RequestPanel({ request }: { request: LicenseRequest }) {
  const id = useId();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const path = { params: { path: { request_id: request.id } } };
  const said = REQUEST_WORDS[request.status];

  async function mark(status: RequestStatus, done: string) {
    setBusy(true);
    try {
      const { data } = await api.POST("/api/licensing/admin/requests/{request_id}/status", { ...path, body: { status } });
      if (data) {
        // A read that began before this would put the old status back.
        await queryClient.cancelQueries({ queryKey: ["get", REQUEST, path] });
        queryClient.setQueryData(["get", REQUEST, path], data);
      }
      await queryClient.invalidateQueries({ queryKey: ["get", REQUESTS] });
      toast({ tone: "success", text: done });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mf-licensing-panel" aria-labelledby={`${id}-title`}>
      <div className="mf-licensing-words">
        <h2 id={`${id}-title`} className="mf-licensing-title">
          {request.project}
        </h2>
        <span className="mf-licensing-quiet">
          {request.name}
          {request.company ? `, ${request.company}` : ""}
        </span>
      </div>
      <div>
        <Pill tone={said.tone}>{said.words}</Pill>
      </div>
      {request.held ? <Attention tone="warning" what="This may be spam" why={`${heldWords(request.held)}.`} /> : null}
      <dl className="mf-licensing-facts">
        <Fact label="Beat">
          {request.work_id ? (
            <Link className="mf-licensing-link" to={`${BEATS_PAGE}/${request.work_id}`}>
              {request.beat}
            </Link>
          ) : (
            request.beat
          )}
        </Fact>
        <Fact label="For">{USE_WORDS[request.use]}</Fact>
        <Fact label="Budget">{request.budget || "Not said"}</Fact>
        <Fact label="Email">{request.email}</Fact>
        <Fact label="Sent">{when(request.created_at)}</Fact>
      </dl>
      <p className="mf-licensing-message">{request.message}</p>
      <div className="mf-licensing-pairs mf-licensing-act">
        <a className={buttonClass({ variant: "primary" })} href={replyTo(request)}>
          Reply by email
        </a>
        {MOVES[request.status].map((each) => (
          <Button key={each.status} disabled={busy} onClick={() => void mark(each.status, each.done)}>
            {each.label}
          </Button>
        ))}
      </div>
    </section>
  );
}
