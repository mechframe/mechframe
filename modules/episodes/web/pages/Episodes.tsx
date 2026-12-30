// The site's episodes, /episodes (`dev plans/contracts/episodes.md` §2): every
// published one, newest date first, a page at a time. A site that wants its own
// look draws this address itself, on `useEpisodes`. The words are the server
// copy's own, so a crawler reads what a person sees.
import { Button, LoadError, Seo, useSite } from "@/kernel";

import { EPISODES } from "../api";
import { EpisodeCard } from "../components/EpisodeCard";
import { useEpisodes } from "../reads";
import "../episodes.css";

export default function Episodes() {
  const site = useSite();
  const pages = useEpisodes();
  // Nothing until it answers, so the footer comes with the page (decision 0066).
  if (pages.isPending) return null;
  const episodes = pages.data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <div className="mf-episodes">
      <Seo title={site ? `Episodes · ${site.name}` : "Episodes"} description={site ? `Episodes from ${site.name}.` : "Episodes."} path={EPISODES} />
      <h1>Episodes</h1>
      {pages.error && !pages.data ? (
        <LoadError what="The episodes" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : episodes.length ? (
        <>
          <ul className="mf-episodes-cards" aria-label="Episodes">
            {episodes.map((episode) => (
              <li key={episode.id}>
                <EpisodeCard episode={episode} />
              </li>
            ))}
          </ul>
          {pages.isFetchNextPageError ? (
            <LoadError what="The next episodes" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
          ) : pages.error ? (
            <LoadError what="The episodes" error={pages.error} onRetry={() => void pages.refetch()} />
          ) : pages.hasNextPage ? (
            <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
              {pages.isFetchingNextPage ? "Loading…" : "Load more"}
            </Button>
          ) : null}
        </>
      ) : (
        <p className="mf-episodes-empty">Nothing here yet.</p>
      )}
    </div>
  );
}
