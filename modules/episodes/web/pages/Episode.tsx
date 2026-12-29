// One episode, /episodes/:slug (`dev plans/contracts/episodes.md` §2): its title,
// its day, the player waiting for Play, its summary, and what it's about, linked
// to that thing's own page. A site that wants its own look draws this address
// itself, on `useEpisode` and `EpisodePlayer`.
import { Link, useParams } from "react-router";

import { ApiProblem, LoadError, NotFound, Seo, useSite } from "@/kernel";

import { EPISODES, dayWords, episodePath } from "../api";
import { EpisodePlayer } from "../components/EpisodePlayer";
import { useEpisode } from "../reads";
import "../episodes.css";

export default function Episode() {
  const site = useSite();
  const slug = useParams().slug ?? "";
  const { data: episode, error, isPending, refetch } = useEpisode(slug);
  if (error instanceof ApiProblem && error.status === 404) return <NotFound />;
  if (error) return <LoadError what="The episode" error={error} onRetry={() => void refetch()} />;
  if (isPending) return null;
  const paragraphs = episode.summary.split(/\n{2,}/).filter((each) => each.trim());
  return (
    <article className="mf-episodes-one">
      <Seo title={site ? `${episode.title} · ${site.name}` : episode.title} description={episode.summary || episode.title} path={episodePath(episode.slug)} />
      <header className="mf-episodes-head">
        <h1>{episode.title}</h1>
        <p className="mf-episodes-day">
          <time dateTime={episode.date}>{dayWords(episode.date)}</time>
        </p>
      </header>
      <EpisodePlayer key={episode.id} episode={episode} />
      {paragraphs.map((each, index) => (
        <p key={index} className="mf-episodes-summary">
          {each}
        </p>
      ))}
      {episode.about ? <p>About: {episode.about.path ? <Link to={episode.about.path}>{episode.about.title}</Link> : episode.about.title}</p> : null}
      <p>
        <Link to={EPISODES}>All the episodes</Link>
      </p>
    </article>
  );
}
