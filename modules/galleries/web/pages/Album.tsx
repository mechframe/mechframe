// One album, /photos/:slug (`dev plans/contracts/galleries.md` §2): its title, its
// day, place and count, its words, who took the photos, then the photos, each
// opened full screen. A site that wants its own look draws this address itself,
// on `useAlbum` and `AlbumPhotos`.
import { Link, useParams } from "react-router";

import { ApiProblem, LoadError, NotFound, Seo, useSite } from "@/kernel";

import { PHOTOS, albumPath, countWords, dayWords } from "../api";
import { AlbumPhotos } from "../components/AlbumPhotos";
import { AlbumLine } from "../components/AlbumCard";
import { useAlbum } from "../reads";
import "../galleries.css";

export default function Album() {
  const site = useSite();
  const slug = useParams().slug ?? "";
  const { data: album, error, isPending, refetch } = useAlbum(slug);
  if (error instanceof ApiProblem && error.status === 404) return <NotFound />;
  if (error && !album) return <LoadError what="The album" error={error} onRetry={() => void refetch()} />;
  if (isPending) return null;
  const paragraphs = album.about.split(/\n{2,}/).filter((each) => each.trim());
  return (
    <article className="mf-galleries-one">
      {/* A photo opened (`?photo=`) is this page still: its canonical address has none. */}
      <Seo
        title={site ? `${album.title} · ${site.name}` : album.title}
        description={album.about || `${album.title}: ${countWords(album.count)}, ${dayWords(album.date)}.`}
        path={albumPath(album.slug)}
        type="article"
        {...(album.cover ? { image: album.cover.url } : {})}
      />
      <header className="mf-galleries-head">
        <h1>{album.title}</h1>
        <AlbumLine album={album} />
      </header>
      {paragraphs.map((each, index) => (
        <p key={index} className="mf-galleries-words">
          {each}
        </p>
      ))}
      {album.credit ? <p className="mf-galleries-words">{`Photos by ${album.credit}`}</p> : null}
      <AlbumPhotos key={album.id} album={album} />
      <p>
        <Link to={PHOTOS}>All the albums</Link>
      </p>
    </article>
  );
}
