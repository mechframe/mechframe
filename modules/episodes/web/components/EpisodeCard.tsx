// An episode in a list: its picture (a plain tile without one), its title and
// its day, all one link to its page. No player: a list loads nothing from YouTube.
import { Link } from "react-router";

import { Picture } from "@/modules/media/public";

import { dayWords, type LiveEpisode } from "../api";
import "../episodes.css";

export type EpisodeCardProps = {
  episode: LiveEpisode;
  /** The heading's level: 2 on a page of them, 3 inside a section with its own. */
  level?: 2 | 3;
};

export function EpisodeCard({ episode, level = 2 }: EpisodeCardProps) {
  const Heading = level === 3 ? "h3" : "h2";
  return (
    <article className="mf-episodes-card">
      <Link to={episode.path} className="mf-episodes-card-link">
        {episode.picture ? (
          // The title beside it says what it is, so the link's name is the title and the day.
          <Picture image={{ ...episode.picture, decorative: true }} sizes="(min-width: 60rem) 20rem, (min-width: 40rem) 50vw, 100vw" className="mf-episodes-card-picture" />
        ) : (
          <span className="mf-episodes-card-plain" aria-hidden="true" />
        )}
        <Heading className="mf-episodes-card-title">{episode.title}</Heading>
        <time dateTime={episode.date} className="mf-episodes-day">
          {dayWords(episode.date)}
        </time>
      </Link>
    </article>
  );
}
