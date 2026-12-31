// Content › Photo albums, /admin/galleries (`dev plans/contracts/galleries.md` §2):
// every album, newest day first, each with its cover, its day, how many photos and
// a pill; a search by title or place; and Add an album, which asks for its title
// and its day alone, then opens it.
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { AdminPage, ApiProblem, Button, Dialog, Field, Input, LinkButton, LoadError, Pill, SearchBox, Table, failureWords, type Column } from "@/kernel";
import { Picture as Shown } from "@/modules/media/public";

import { LIST, STATUS_WORDS, api, countWords, dayWords, editorPath, type AdminAlbum } from "../api";
import { MAX_TITLE, today } from "../editing";
import "../galleries.css";

const TONE = { draft: "neutral", scheduled: "info", published: "success" } as const;

const COLUMNS: readonly Column<AdminAlbum>[] = [
  {
    key: "album",
    header: "Album",
    cell: (album) => (
      <span className="mf-galleries-row">
        {album.cover ? <Shown image={{ ...album.cover, decorative: true }} sizes="96px" className="mf-galleries-row-picture" /> : <span className="mf-galleries-row-picture mf-galleries-row-plain" aria-hidden="true" />}
        <span className="mf-galleries-row-title">{album.title}</span>
      </span>
    ),
  },
  { key: "status", header: "Status", cell: (album) => <Pill tone={TONE[album.status]}>{STATUS_WORDS[album.status]}</Pill> },
  { key: "day", header: "Date", cell: (album) => dayWords(album.date) },
  { key: "count", header: "Photos", cell: (album) => (album.count ? countWords(album.count) : <span className="mf-galleries-hint">None yet</span>) },
  {
    key: "edit",
    header: <span className="mf-visually-hidden">Actions</span>,
    align: "end",
    cell: (album) => (
      <LinkButton size="small" to={editorPath(album.id)} aria-label={`Edit ${album.title}`}>
        Edit
      </LinkButton>
    ),
  },
];

function AddAlbum({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(() => today());
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState<{ title?: string; date?: string }>({});
  const [problem, setProblem] = useState<unknown>(null);

  function add(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = { ...(title.trim() ? {} : { title: "An album needs a title." }), ...(date ? {} : { date: "An album needs its date." }) };
    setChecked(found);
    if (found.title || found.date) return;
    setBusy(true);
    setProblem(null);
    void (async () => {
      try {
        const { data } = await api.POST(LIST, { body: { title: title.trim(), date } });
        if (!data) throw new Error("The site answered without the album.");
        void queryClient.invalidateQueries({ queryKey: ["get", LIST] });
        void navigate(editorPath(data.id));
      } catch (error) {
        setProblem(error);
        setBusy(false);
      }
    })();
  }

  const errors = problem instanceof ApiProblem ? problem.errors : {};
  // Open until the site answers: closing it wouldn't stop the add, whose album opens once it's there.
  const close = () => {
    if (!busy) onClose();
  };
  return (
    <Dialog title="Add an album" onClose={close}>
      <form className="mf-galleries-add" onSubmit={add}>
        <p className="mf-dialog-lead">It starts as a draft nobody else sees. The photos go in next.</p>
        <fieldset className="mf-galleries-fields" disabled={busy}>
          <legend className="mf-visually-hidden">The album</legend>
          <Field label="Title" error={checked.title ?? errors.title?.[0]}>
            <Input
              value={title}
              maxLength={MAX_TITLE}
              onChange={(event) => {
                setTitle(event.target.value);
              }}
            />
          </Field>
          <Field label="Date" hint="The day it happened." error={checked.date ?? errors.date?.[0]}>
            <Input
              type="date"
              value={date}
              onChange={(event) => {
                setDate(event.target.value);
              }}
            />
          </Field>
        </fieldset>
        {problem && !errors.title && !errors.date ? (
          <p role="alert" className="mf-dialog-error">
            {failureWords(problem) || "That didn't go through. Try again."}
          </p>
        ) : null}
        <div className="mf-dialog-actions">
          <Button disabled={busy} onClick={close}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy}>
            Add
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export default function AdminGalleries() {
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const [adding, setAdding] = useState(false);
  const query = words ? { q: words } : {};
  const pages = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the albums.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  return (
    <AdminPage
      page="Photo albums"
      title="Photo albums"
      lead="The photos from a show, a job or a day out, a whole album at a time."
      actions={
        <Button
          variant="primary"
          icon="plus"
          onClick={() => {
            setAdding(true);
          }}
        >
          Add an album
        </Button>
      }
    >
      <div className="mf-galleries-admin">
        <form
          role="search"
          className="mf-galleries-actions"
          onSubmit={(event) => {
            event.preventDefault();
            setWords(typed.trim());
          }}
        >
          <SearchBox
            label="Search albums"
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
          <LoadError what="The albums" error={pages.error} onRetry={() => void pages.refetch()} />
        ) : pages.data ? (
          <>
            <Table
              caption="Photo albums"
              captionHidden
              columns={COLUMNS}
              rows={pages.data.pages.flatMap((page) => page.items)}
              rowKey={(album) => album.id}
              rowHeader="album"
              stacks
              empty={words ? `No album has “${words}” in its title or place.` : "No albums yet. Add an album starts the first."}
            />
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
        ) : null}
      </div>
      {adding ? (
        <AddAlbum
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
