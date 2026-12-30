// A beat's own page, /beats/:slug (`dev plans/contracts/licensing.md` §2): its tagged
// preview, its makers, its licenses and buying one, and "Request a license" for a
// film, a show, an ad or a game. `?license=` picks a license before they came, and
// `?back=` is Stripe's Back link: that checkout is ended and its hold given back.
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { ApiProblem, LoadError, NotFound, Seo, useSite } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { AskForLicense } from "../components/AskForLicense";
import { BeatPlay, BeatWave } from "../components/BeatPlayer";
import { BuyBeat } from "../components/BuyBeat";
import { useBackFromBeatCheckout, useBeat } from "../reads";
import { STORE_PAGE, beatPath, drawnLineOf, lineOf, makersOf, queueOf, type LiveBeat } from "../store";

import "../store.css";

function Shown({ beat, came }: { beat: LiveBeat; came: boolean }) {
  const site = useSite();
  const [params] = useSearchParams();
  // As they came: the address may lose it, and the choice is theirs from then on.
  const [picked] = useState(() => params.get("license") ?? "");
  const queue = queueOf([beat]);
  const line = lineOf(beat);
  const makers = makersOf(beat);
  const description = [line, makers].filter(Boolean).join(". ");
  return (
    <article className="mf-beats">
      <Seo
        title={site ? `${beat.title} · ${site.name}` : beat.title}
        description={description ? `${description}.` : beat.title}
        path={beatPath(beat.slug)}
        {...(beat.cover ? { image: beat.cover.url } : {})}
      />
      <p className="mf-beats-crumb">
        <Link to={STORE_PAGE}>All beats</Link>
      </p>
      {came ? (
        <p className="mf-beats-note" role="status">
          You came back from Stripe&rsquo;s page. If you didn&rsquo;t pay there, nothing was charged.
        </p>
      ) : null}
      <div className="mf-beats-columns">
        <div className="mf-beats-main">
          <header className="mf-beats-top">
            {beat.cover ? (
              <div className="mf-beats-cover">
                <Picture image={beat.cover} sizes="(min-width: 40rem) 12rem, 100vw" loading="eager" />
              </div>
            ) : null}
            <div className="mf-beats-top-words">
              <h1>{beat.title}</h1>
              {line ? <p className="mf-beats-lead">{drawnLineOf(beat)}</p> : null}
              {beat.moods.length ? <p className="mf-beats-quiet">{beat.moods.map((each) => each.label).join(", ")}</p> : null}
              {makers ? <p className="mf-beats-quiet">{makers}</p> : null}
            </div>
          </header>
          {queue.length ? (
            <div className="mf-beats-preview">
              <BeatPlay beat={beat} queue={queue} />
              <BeatWave beat={beat} queue={queue} bars={90} />
            </div>
          ) : null}
        </div>
        <section className="mf-beats-panel" aria-label="Buy a license">
          <BuyBeat beat={beat} picked={picked} />
        </section>
        <section className="mf-beats-request" aria-labelledby="mf-beats-request-title">
          <h2 id="mf-beats-request-title">Request a license</h2>
          <p>A film, a TV show, an ad or a game needs a license of its own. Tell us about it and we&rsquo;ll answer by email.</p>
          <AskForLicense beat={beat} />
        </section>
      </div>
    </article>
  );
}

function Gone({ title }: { title: string }) {
  return (
    <div className="mf-beats mf-beats--words">
      <Seo title={title} noindex />
      <h1>{title}</h1>
      <p role="status">This beat isn&rsquo;t for sale any more.</p>
      <p>
        <Link to={STORE_PAGE}>All beats</Link>
      </p>
    </div>
  );
}

export default function BeatPage() {
  const { slug = "" } = useParams();
  const beat = useBeat(slug);
  const came = useBackFromBeatCheckout();
  if (beat.error instanceof ApiProblem && beat.error.status === 404) {
    // Its page, or no page at all: it may be sold for good while someone reads it.
    return beat.data ? <Gone title={beat.data.title} /> : <NotFound />;
  }
  if (beat.error && !beat.data) return <LoadError what="The beat" error={beat.error} onRetry={() => void beat.refetch()} />;
  if (!beat.data) return null;
  // Another beat's page starts afresh: its form, its agreement and its request.
  return <Shown key={beat.data.slug} beat={beat.data} came={came} />;
}
