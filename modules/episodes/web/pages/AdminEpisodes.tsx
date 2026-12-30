// Content › Episodes, /admin/episodes (`dev plans/contracts/episodes.md` §2): every
// episode, newest date first, each with its picture, its day, what it's about and
// a pill unless it's live; a search by title; and Add an episode.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useState } from "react";

import { AdminPage, Button, LinkButton, LoadError, Pill, SearchBox, Table, type Column } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { LIST, STATUS_WORDS, api, dayWords, type AdminEpisode } from "../api";
import { aboutWords } from "../editing";
import "../episodes.css";

const TONE = { draft: "neutral", scheduled: "info", published: "success" } as const;

const COLUMNS: readonly Column<AdminEpisode>[] = [
  {
    key: "episode",
    header: "Episode",
    cell: (episode) => (
      <span className="mf-episodes-row">
        {episode.picture ? (
          <Picture image={{ ...episode.picture, decorative: true }} sizes="96px" className="mf-episodes-row-picture" />
        ) : (
          <span className="mf-episodes-row-picture mf-episodes-row-plain" aria-hidden="true" />
        )}
        <span className="mf-episodes-row-title">{episode.title}</span>
      </span>
    ),
  },
  {
    key: "status",
    header: "Status",
    cell: (episode) => <Pill tone={TONE[episode.status]}>{STATUS_WORDS[episode.status]}</Pill>,
  },
  { key: "day", header: "Date", cell: (episode) => dayWords(episode.date) },
  { key: "about", header: "About", cell: (episode) => (episode.about ? aboutWords(episode.about) : <span className="mf-episodes-hint">Nothing</span>) },
  {
    key: "edit",
    header: <span className="mf-visually-hidden">Actions</span>,
    align: "end",
    cell: (episode) => (
      <LinkButton size="small" to={`/admin/episodes/${episode.id}`} aria-label={`Edit ${episode.title}`}>
        Edit
      </LinkButton>
    ),
  },
];

export default function AdminEpisodes() {
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const query = words ? { q: words } : {};
  const pages = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the episodes.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  return (
    <AdminPage
      page="Episodes"
      title="Episodes"
      lead="Each video you put out, with a page of its own. Nothing loads from YouTube until someone presses Play."
      actions={
        <LinkButton variant="primary" icon="plus" to="/admin/episodes/new">
          Add an episode
        </LinkButton>
      }
    >
      <div className="mf-episodes-admin">
        <form
          role="search"
          className="mf-episodes-search"
          onSubmit={(event) => {
            event.preventDefault();
            setWords(typed.trim());
          }}
        >
          <SearchBox
            label="Search episodes"
            value={typed}
            maxLength={200}
            onChange={(event) => {
              setTyped(event.target.value);
              if (event.target.value === "") setWords("");
            }}
          />
          <Button type="submit">Search</Button>
        </form>
        {pages.error && !pages.data ? (
          <LoadError what="The episodes" error={pages.error} onRetry={() => void pages.refetch()} />
        ) : pages.data ? (
          <>
            <Table
              caption="Episodes"
              captionHidden
              columns={COLUMNS}
              rows={pages.data.pages.flatMap((page) => page.items)}
              rowKey={(episode) => episode.id}
              rowHeader="episode"
              stacks
              empty={words ? `No episode's title has “${words}” in it.` : "No episodes yet. Add an episode puts up the first."}
            />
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
        ) : null}
      </div>
    </AdminPage>
  );
}
