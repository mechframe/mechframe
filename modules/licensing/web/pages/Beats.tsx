// The beat store, /beats (`dev plans/contracts/licensing.md` §2; VM Website's Beat
// store board): a chip for each genre and Tempo, Key and Mood beside them, each kept
// in the address; the beats newest first, each heard in place; and, where there's
// room, the licenses of the one picked beside the list. On a phone a beat's License
// is a link to its own page, where the licenses are. The heading and the lead are the
// server copy's own, so a crawler reads what a person sees.
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Button, LoadError, Select, Seo, buttonClass, useSession, useSite } from "@/kernel";
import type { PlayerItem } from "@/modules/audio-player/public";

import { PAYMENTS_MANAGE } from "../admin";
import { BeatPlay, BeatWave } from "../components/BeatPlayer";
import { closedWords } from "../components/BuyBeat";
import { LicenseChoice } from "../components/LicenseChoice";
import { useBeatFilters, useBeats } from "../reads";
import { NOTHING, STORE_PAGE, beatPath, drawnLineOf, findingFrom, queueOf, searchOf, sells, temposOf, type BeatFilters, type Finding, type LiveBeat } from "../store";

import "../store.css";

const LEAD = "Preview a beat, then pick a license.";

function Filters({ finding, filters, several, go }: { finding: Finding; filters: BeatFilters; several: boolean; go: (next: Finding) => void }) {
  const tempos = temposOf(filters);
  // One choice can still narrow the list: a beat needn't have a tempo, a key or a mood.
  // Only a store of one beat has nothing to narrow.
  const offered = (choices: readonly unknown[], chosen: string) => chosen !== "" || (several && choices.length > 0);
  const selects = { tempo: offered(tempos, finding.tempo), key: offered(filters.keys, finding.key), mood: offered(filters.moods, finding.mood) };
  const some = selects.tempo || selects.key || selects.mood;
  if (!filters.genres.length && !some) return null;
  const chip = (genre: string) => `${STORE_PAGE}${searchOf({ ...finding, genre })}`;
  return (
    <div className="mf-beats-filters">
      {filters.genres.length ? (
        <nav className="mf-beats-chips" aria-label="Genre">
          <Link to={chip("")} preventScrollReset className="mf-beats-chip" aria-current={finding.genre === "" ? "page" : undefined}>
            All
          </Link>
          {filters.genres.map((each) => (
            <Link key={each.slug} to={chip(each.slug)} preventScrollReset className="mf-beats-chip" aria-current={finding.genre === each.slug ? "page" : undefined}>
              {each.label}
            </Link>
          ))}
        </nav>
      ) : null}
      {some ? <div className="mf-beats-selects">
        {selects.tempo ? (
          <Select aria-label="Tempo" value={finding.tempo} onChange={(event) => { go({ ...finding, tempo: event.target.value }); }}>
            <option value="">Any tempo</option>
            {tempos.map((each) => (
              <option key={each.value} value={each.value}>
                {each.words}
              </option>
            ))}
          </Select>
        ) : null}
        {selects.key ? (
          <Select aria-label="Key" value={finding.key} onChange={(event) => { go({ ...finding, key: event.target.value }); }}>
            <option value="">Any key</option>
            {filters.keys.map((each) => (
              <option key={each} value={each}>
                {each}
              </option>
            ))}
          </Select>
        ) : null}
        {selects.mood ? (
          <Select aria-label="Mood" value={finding.mood} onChange={(event) => { go({ ...finding, mood: event.target.value }); }}>
            <option value="">Any mood</option>
            {filters.moods.map((each) => (
              <option key={each.slug} value={each.slug}>
                {each.label}
              </option>
            ))}
          </Select>
        ) : null}
      </div> : null}
    </div>
  );
}

function Row({ beat, queue, picked, onPick }: { beat: LiveBeat; queue: readonly PlayerItem[]; picked: boolean; onPick: () => void }) {
  const page = beatPath(beat.slug);
  const line = [drawnLineOf(beat), ...beat.moods.map((each) => each.label)].filter(Boolean).join(", ");
  return (
    <li className={picked ? "mf-beats-row mf-beats-row--picked" : "mf-beats-row"}>
      <BeatPlay beat={beat} queue={queue} />
      <div className="mf-beats-row-words">
        <h2 className="mf-beats-row-title">
          <Link to={page}>{beat.title}</Link>
        </h2>
        {line ? <p className="mf-beats-row-line">{line}</p> : null}
      </div>
      <div className="mf-beats-row-wave">
        <BeatWave beat={beat} queue={queue} />
      </div>
      {/* One of the two is drawn: the panel is beside the list only where there's room for it. */}
      <Button className="mf-beats-row-pick" aria-pressed={picked} onClick={onPick}>
        License <span className="mf-visually-hidden">{beat.title}</span>
      </Button>
      <Link to={page} className={buttonClass({}, "mf-beats-row-go")}>
        License <span className="mf-visually-hidden">{beat.title}</span>
      </Link>
    </li>
  );
}

function Panel({ beat, tests }: { beat: LiveBeat; tests: boolean }) {
  const [tier, setTier] = useState("");
  const buyable = beat.tiers.filter((each) => sells(each, tests));
  const offer = buyable.find((each) => each.key === tier) ?? buyable[0];
  return (
    <aside className="mf-beats-panel mf-beats-panel--side" aria-label={`Licenses for ${beat.title}`}>
      <div className="mf-beats-panel-head">
        <p className="mf-beats-quiet">License this beat</p>
        <h2 className="mf-beats-panel-title">{beat.title}</h2>
      </div>
      <LicenseChoice beat={beat} value={offer?.key ?? ""} onChange={setTier} tests={tests} legend="Pick a license" legendHidden />
      {offer ? (
        <Link to={`${beatPath(beat.slug)}?license=${encodeURIComponent(offer.key)}`} className={buttonClass({ variant: "primary" })}>
          Continue
        </Link>
      ) : (
        <p className="mf-beats-note">{closedWords(beat)}</p>
      )}
      <p className="mf-beats-quiet">Every license comes with its agreement as a PDF.</p>
    </aside>
  );
}

export default function Beats() {
  const site = useSite();
  const session = useSession();
  const [params, setParams] = useSearchParams();
  const finding = findingFrom(params);
  const filters = useBeatFilters();
  const beats = useBeats(finding);
  const [picked, setPicked] = useState("");
  // A first load holds back until the beats and the filters answer, so <main>
  // stays empty and the footer comes with the page (decision 0066).
  const settled = !beats.isPending && !filters.isPending;
  const [drawn, setDrawn] = useState(settled);
  if (settled && !drawn) setDrawn(true);
  if (!drawn) return null;

  const go = (next: Finding) => {
    setParams(new URLSearchParams(searchOf(next)), { preventScrollReset: true });
  };
  const found = beats.data?.pages.flatMap((each) => each.items) ?? [];
  const queue = queueOf(found);
  const shown = found.find((each) => each.slug === picked) ?? found[0];
  const tests = session.status === "signed-in" && session.can(PAYMENTS_MANAGE);
  const narrowed = searchOf(finding) !== "";
  // While another filter's beats are on their way, the ones drawn are the last filter's.
  const several = narrowed || beats.isPlaceholderData || found.length > 1;
  return (
    <div className="mf-beats">
      <Seo title={site ? `Beat store · ${site.name}` : "Beat store"} description={LEAD} path={STORE_PAGE} />
      <header className="mf-beats-head">
        <h1>Beat store</h1>
        <p className="mf-beats-lead">{LEAD}</p>
      </header>
      {filters.data ? <Filters finding={finding} filters={filters.data} several={several} go={go} /> : null}
      {filters.error ? <LoadError what="The filters" error={filters.error} onRetry={() => void filters.refetch()} /> : null}
      {beats.error && !found.length ? (
        <LoadError what="The beats" error={beats.error} onRetry={() => void beats.refetch()} />
      ) : shown ? (
        <div className="mf-beats-columns">
          <div className="mf-beats-main">
            <ul className="mf-beats-list" aria-label="Beats" aria-busy={beats.isPlaceholderData}>
              {found.map((each) => (
                <Row
                  key={each.slug}
                  beat={each}
                  queue={queue}
                  picked={each.slug === shown.slug}
                  onPick={() => {
                    setPicked(each.slug);
                  }}
                />
              ))}
            </ul>
            {beats.isFetchNextPageError ? (
              <LoadError what="The next beats" error={beats.error} onRetry={() => void beats.fetchNextPage()} />
            ) : beats.hasNextPage ? (
              <Button disabled={beats.isFetchingNextPage} onClick={() => void beats.fetchNextPage()}>
                Load more
              </Button>
            ) : null}
          </div>
          {/* A beat's own choice of license: another beat starts from its first. */}
          <Panel key={shown.slug} beat={shown} tests={tests} />
        </div>
      ) : narrowed ? (
        <div className="mf-beats-none" role="status">
          <p>No beats match that.</p>
          <Button
            onClick={() => {
              go(NOTHING);
            }}
          >
            Show every beat
          </Button>
        </div>
      ) : (
        <p className="mf-beats-none">No beats are for sale yet.</p>
      )}
    </div>
  );
}
