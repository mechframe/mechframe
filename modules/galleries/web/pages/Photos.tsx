// The site's photo albums, /photos (`dev plans/contracts/galleries.md` §2): every
// published one, newest day first, a page at a time. A site that wants its own
// look draws this address itself, on `useAlbums`. The words are the server
// copy's own, so a crawler reads what a person sees.
import { Button, LoadError, Seo, useSite } from "@/kernel";

import { PHOTOS } from "../api";
import { AlbumCard } from "../components/AlbumCard";
import { useAlbums } from "../reads";
import "../galleries.css";

export default function Photos() {
  const site = useSite();
  const pages = useAlbums();
  // Nothing until it answers, so the footer comes with the page (decision 0066).
  if (pages.isPending) return null;
  const albums = pages.data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <div className="mf-galleries">
      <Seo title={site ? `Photos · ${site.name}` : "Photos"} description={site ? `Photos from ${site.name}.` : "Photos."} path={PHOTOS} />
      <h1>Photos</h1>
      {pages.error && !pages.data ? (
        <LoadError what="The albums" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : albums.length ? (
        <>
          <ul className="mf-galleries-cards" aria-label="Photo albums">
            {albums.map((album) => (
              <li key={album.id}>
                <AlbumCard album={album} />
              </li>
            ))}
          </ul>
          {pages.isFetchNextPageError ? (
            <LoadError what="The next albums" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
          ) : pages.error ? (
            <LoadError what="The albums" error={pages.error} onRetry={() => void pages.refetch()} />
          ) : pages.hasNextPage ? (
            <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
              {pages.isFetchingNextPage ? "Loading…" : "Load more"}
            </Button>
          ) : null}
        </>
      ) : (
        <p className="mf-galleries-empty">Nothing here yet.</p>
      )}
    </div>
  );
}
