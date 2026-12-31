// An album in a list: its cover (a plain tile without one), its title, and its
// day, place and how many photos, all one link to its page.
import { Link } from "react-router";

import { Picture as Shown } from "@/modules/media/public";

import { countWords, dayWords, type LiveAlbum } from "../api";
import "../galleries.css";

/** An album's day, place and count: "July 4, 2026 · The barn · 80 photos". */
export function AlbumLine({ album }: { album: Pick<LiveAlbum, "date" | "place" | "count"> }) {
  return (
    <p className="mf-galleries-line">
      <time dateTime={album.date}>{dayWords(album.date)}</time>
      {[album.place, countWords(album.count)].filter(Boolean).map((each) => ` · ${each}`)}
    </p>
  );
}

export type AlbumCardProps = {
  album: LiveAlbum;
  /** The heading's level: 2 on a page of them, 3 inside a section with its own. */
  level?: 2 | 3;
};

export function AlbumCard({ album, level = 2 }: AlbumCardProps) {
  const Heading = level === 3 ? "h3" : "h2";
  return (
    <article className="mf-galleries-card">
      <Link to={album.path} className="mf-galleries-card-link">
        {album.cover ? (
          // The title beside it says what it is, so the link's name is its words.
          <Shown image={{ ...album.cover, decorative: true }} sizes="(min-width: 60rem) 20rem, (min-width: 40rem) 50vw, 100vw" className="mf-galleries-card-picture" />
        ) : (
          <span className="mf-galleries-card-picture mf-galleries-card-plain" aria-hidden="true" />
        )}
        <Heading className="mf-galleries-card-title">{album.title}</Heading>
        <AlbumLine album={album} />
      </Link>
    </article>
  );
}
