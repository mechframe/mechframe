// Buying a beat (`dev plans/contracts/licensing.md` §1 and §2): pick a license, say
// who it's for, read the agreement exactly as it will be sold, accept it, and pay on
// Stripe's page. The agreement opens in a dialog, so the license and the names it was
// drawn for can't change under it: closing it lets them.
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type RefObject, type SubmitEvent } from "react";

import { ApiProblem, Button, Dialog, Field, Input, useSession } from "@/kernel";

import { PAYMENTS_MANAGE, money } from "../admin";
import { fieldErrors, useAgreement, useBeatCheckout } from "../reads";
import { PUBLIC_WORK, blocksOf, sells, type BeatOffer, type LiveBeat } from "../store";
import { LicenseChoice } from "./LicenseChoice";

import "../store.css";

const NAMES = ["legal_name", "artist_name", "email"] as const;
type Name = (typeof NAMES)[number];
type Errors = Partial<Record<Name, string[]>>;

const MANY = "That's a lot of tries. Wait ten minutes, then try again.";
const UNAVAILABLE = "That license can't be bought right now.";

/** Why nothing went to Stripe, in the buyer's words. */
function refusal(error: unknown): string {
  if (error instanceof ApiProblem) {
    if (error.code === "licensing.unavailable") return UNAVAILABLE;
    if (error.code === "licensing.busy") return "Someone else is checking out this beat. Try again in a minute.";
    if (error.code === "licensing.work_not_found") return "This beat isn't for sale any more.";
    if (error.code === "payments.closed") return "The store isn't open yet, so nothing can be bought.";
    if (error.status === 429) return MANY;
    if (error.status === 0) return "The site couldn't be reached. Check your connection, then try again.";
  }
  return "Stripe's page couldn't be opened. Nothing was charged. Try again in a moment.";
}

/** What to say in place of the form when no license can be bought. */
export function closedWords(beat: LiveBeat): string {
  if (beat.held) return "Someone is paying for this beat's exclusive license right now. Try again in half an hour.";
  return "This beat's licenses aren't on sale right now.";
}

export type BuyBeatProps = {
  beat: LiveBeat;
  /** The license picked before they came, by its key. */
  picked?: string;
};

type Reading = { text: string; hash: string; price: number; currency: string; tier: string; legal_name: string; artist_name: string; again: boolean };

function Terms({
  beat,
  offer,
  reading,
  problem,
  leaving,
  onPay,
  onClose,
  returnTo,
}: {
  beat: LiveBeat;
  offer: BeatOffer;
  reading: Reading;
  problem: string;
  leaving: boolean;
  onPay: () => void;
  onClose: () => void;
  returnTo: RefObject<HTMLButtonElement | null>;
}) {
  const [accepted, setAccepted] = useState("");
  const [missed, setMissed] = useState(false);
  const box = useRef<HTMLInputElement>(null);
  const id = useId();
  // Accepted is of these words: read again, they're accepted again.
  const yes = accepted === reading.hash;
  // The agreement's own price, never the page's: that one is another read, so it may be another price.
  const price = money(reading.price, reading.currency);
  return (
    <Dialog wide title="Your agreement" onClose={onClose} returnTo={returnTo}>
      <p className="mf-dialog-lead">
        {beat.title}, {offer.name}, {price}. You get it as a PDF too.
      </p>
      {reading.again ? (
        <p role="alert" className="mf-beats-again">
          The agreement changed since you read it. This is the new one.
        </p>
      ) : null}
      {/* Focusable, so the keyboard can scroll it. */}
      <div className="mf-beats-terms" role="region" aria-label="The agreement" tabIndex={0}>
        {blocksOf(reading.text).map((block, index) => (block.heading ? <h3 key={index}>{block.words}</h3> : <p key={index}>{block.words}</p>))}
      </div>
      <div className="mf-beats-accept">
        <input
          ref={box}
          id={`${id}-accept`}
          type="checkbox"
          checked={yes}
          aria-describedby={missed && !yes ? `${id}-missed` : undefined}
          aria-invalid={missed && !yes ? true : undefined}
          onChange={(event) => {
            setAccepted(event.target.checked ? reading.hash : "");
          }}
        />
        <label htmlFor={`${id}-accept`}>I&rsquo;ve read this agreement and I accept it</label>
      </div>
      {missed && !yes ? (
        <p id={`${id}-missed`} role="alert" className="mf-dialog-error">
          Accept the agreement first.
        </p>
      ) : null}
      {problem ? (
        <p role="alert" className="mf-dialog-error">
          {problem}
        </p>
      ) : null}
      <div className="mf-dialog-actions">
        <Button onClick={onClose}>Close</Button>
        <Button
          variant="primary"
          onClick={() => {
            setMissed(!yes);
            if (yes) onPay();
            else box.current?.focus();
          }}
        >
          {leaving ? "Taking you to Stripe…" : `Pay ${price}`}
        </Button>
      </div>
    </Dialog>
  );
}

/** A license picked, who it's for, its agreement read and accepted, then Stripe's page. */
export function BuyBeat({ beat, picked = "" }: BuyBeatProps) {
  const session = useSession();
  const tests = session.status === "signed-in" && session.can(PAYMENTS_MANAGE);
  const agreement = useAgreement();
  const checkout = useBeatCheckout();
  const queryClient = useQueryClient();
  const [tier, setTier] = useState(picked);
  const [legal, setLegal] = useState("");
  const [artist, setArtist] = useState("");
  const [typed, setTyped] = useState<string | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const [problem, setProblem] = useState("");
  const [reading, setReading] = useState<Reading | null>(null);
  const wantedRef = useRef<Name | null>(null);
  // One for each agreement asked for or closed: an answer that comes after another
  // began, or after the dialog was closed, opens nothing.
  const turnRef = useRef(0);
  const formRef = useRef<HTMLFormElement>(null);
  const read = useRef<HTMLButtonElement>(null);

  const buyable = beat.tiers.filter((each) => sells(each, tests));
  // The one picked while it sells, else the first that does.
  const offer = buyable.find((each) => each.key === tier) ?? buyable[0];
  const email = typed ?? (session.status === "signed-in" ? session.user.email : "");

  // Once the dialog has gone: a field behind it can't take focus.
  useEffect(() => {
    const name = wantedRef.current;
    if (!name || reading) return;
    wantedRef.current = null;
    formRef.current?.querySelector<HTMLElement>(`[name="${name}"]`)?.focus();
  }, [errors, reading]);

  const refused = (found: Errors) => {
    wantedRef.current = NAMES.find((name) => found[name]) ?? null;
    setErrors(found);
  };

  const draw = async (asked: { tier: string; legal_name: string; artist_name: string }, again: boolean): Promise<void> => {
    const turn = turnRef.current;
    // The licenses behind the dialog are read again too: a price may have changed.
    void queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_WORK, { params: { path: { slug: beat.slug } } }] });
    try {
      const drawn = await agreement.mutateAsync({ params: { path: { slug: beat.slug } }, body: asked });
      if (turn !== turnRef.current) return;
      setReading({ ...asked, ...drawn, again });
      setProblem("");
    } catch (error) {
      if (turn !== turnRef.current) return;
      setReading(null);
      const said = error instanceof ApiProblem ? fieldErrors(error, NAMES) : {};
      if (Object.keys(said).length) refused(said);
      else setProblem(error instanceof ApiProblem && error.status >= 400 && error.status < 500 ? refusal(error) : "The agreement couldn't be read. Try again in a moment.");
    }
  };

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!offer || agreement.isPending) return;
    const found: Errors = {};
    if (!legal.trim()) found.legal_name = ["Enter your legal name: the agreement is made out to it."];
    if (!artist.trim()) found.artist_name = ["Enter the name you release under. Your own name is fine."];
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) found.email = ["Enter your email address: your files and your agreement go there."];
    setProblem("");
    refused(found);
    if (Object.keys(found).length) return;
    turnRef.current += 1;
    void draw({ tier: offer.key, legal_name: legal.trim(), artist_name: artist.trim() }, false);
  };

  const pay = () => {
    if (!reading || checkout.isPending || checkout.leaving || agreement.isPending) return;
    const { tier: sold, legal_name, artist_name, hash } = reading;
    const turn = turnRef.current;
    setProblem("");
    checkout.mutate(
      { params: { path: { slug: beat.slug } }, body: { tier: sold, legal_name, artist_name, hash, email: email.trim(), accepted: true } },
      {
        onError: (error) => {
          if (turn !== turnRef.current) return;
          if (error instanceof ApiProblem && error.code === "licensing.terms_changed") {
            void draw({ tier: sold, legal_name, artist_name }, true);
            return;
          }
          const said = error instanceof ApiProblem ? fieldErrors(error, NAMES) : {};
          if (Object.keys(said).length) {
            setReading(null);
            refused(said);
            return;
          }
          setProblem(refusal(error));
          // It can't be bought: nothing left to accept.
          if (error instanceof ApiProblem && ["licensing.unavailable", "licensing.work_not_found"].includes(error.code)) setReading(null);
        },
      },
    );
  };

  const sold = reading ? beat.tiers.find((each) => each.key === reading.tier) : undefined;
  return (
    <div className="mf-beats-buy">
      <LicenseChoice beat={beat} value={offer?.key ?? ""} onChange={setTier} tests={tests} legend="License this beat" />
      {offer ? (
        <form className="mf-beats-form" aria-label="Who the license is for" noValidate ref={formRef} onSubmit={submit}>
          {!offer.available ? (
            <p className="mf-beats-note">
              The store isn&rsquo;t open, so only you can buy this, to try a sale. If Stripe is connected with a live key, your card is really charged.
            </p>
          ) : null}
          <Field label="Your legal name" hint="As the agreement should say it." error={errors.legal_name}>
            <Input name="legal_name" autoComplete="name" maxLength={200} required value={legal} onChange={(event) => { setLegal(event.target.value); }} />
          </Field>
          <Field label="Artist name" hint="The name you release under." error={errors.artist_name}>
            <Input name="artist_name" autoComplete="nickname" maxLength={200} required value={artist} onChange={(event) => { setArtist(event.target.value); }} />
          </Field>
          <Field label="Email" hint="Your files and your agreement go here." error={errors.email}>
            <Input name="email" type="email" autoComplete="email" maxLength={320} required value={email} onChange={(event) => { setTyped(event.target.value); }} />
          </Field>
          {problem && !reading ? (
            <p role="alert" className="mf-beats-problem">
              {problem}
            </p>
          ) : null}
          {/* Never disabled while it asks: a button that is loses the focus the dialog gives back. */}
          <Button ref={read} type="submit" variant="primary">
            {agreement.isPending ? "Reading the agreement…" : "Read the agreement"}
          </Button>
          <p className="mf-beats-quiet">Next you read it, accept it and pay on Stripe&rsquo;s page. Every license comes with its agreement as a PDF.</p>
        </form>
      ) : (
        <>
          <p className="mf-beats-note" role="status">
            {closedWords(beat)}
          </p>
          {problem ? (
            <p role="alert" className="mf-beats-problem">
              {problem}
            </p>
          ) : null}
        </>
      )}
      {reading && sold ? (
        <Terms
          beat={beat}
          offer={sold}
          reading={reading}
          problem={problem}
          leaving={checkout.isPending || checkout.leaving}
          onPay={pay}
          returnTo={read}
          onClose={() => {
            turnRef.current += 1;
            setReading(null);
            setProblem("");
          }}
        />
      ) : null}
    </div>
  );
}
