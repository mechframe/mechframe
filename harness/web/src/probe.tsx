// The probe's note in an editor (`harness/probe.py`; probe.web.ts): two fields, Save, Delete and
// History, wired as a module's editor wires them. Kernel parts only, sample words only.
import { useState } from "react";
import { useNavigate, useParams } from "react-router";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { AdminPage, Button, Card, Dialog, Field, History, Input, LoadError, TextArea, failureWords, quoted, useToast, useTrashNote } from "@/kernel";

const NOTE = "probe.note";

type Note = { id: string; slug: string; title: string; body: string; version: number; live: boolean };

/** The probe's routes aren't in the typed client: what they answer, or what they refuse with. */
async function ask<Answer>(method: string, path: string, body?: unknown): Promise<Answer> {
  const answer = await fetch(`/api/probe${path}`, {
    method,
    ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  if (!answer.ok) throw new Error(((await answer.json()) as { detail?: string }).detail ?? "That didn't work.");
  return (answer.status === 204 ? undefined : await answer.json()) as Answer;
}

export function Notes() {
  return (
    <AdminPage page="Notes" title="Notes" lead="The harness's own notes, one at a time.">
      <Card title="Nothing to list">
        <p>A note is opened by its address.</p>
      </Card>
    </AdminPage>
  );
}

export function NoteEditor() {
  const id = useParams().id ?? "";
  const read = useQuery({ queryKey: ["probe", id], queryFn: () => ask<Note>("GET", `/admin/notes/${id}`), retry: false });
  if (read.error) return <LoadError what="The note" error={read.error} onRetry={() => void read.refetch()} />;
  if (!read.data) return <p role="status">Loading…</p>;
  // Drawn again from what's saved each time that moves on: a version brought back, or this one's save.
  return <Editor key={read.data.version} note={read.data} />;
}

function Editor({ note }: { note: Note }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const trashed = useTrashNote();
  const [title, setTitle] = useState(note.title);
  const [body, setBody] = useState(note.body);
  const [deleting, setDeleting] = useState(false);
  const again = () => queryClient.invalidateQueries({ queryKey: ["probe", note.id] });
  const failed = (error: unknown) => {
    toast({ tone: "danger", text: failureWords(error) });
  };
  const save = async () => {
    try {
      await ask("PUT", `/notes/${note.id}`, { slug: note.slug, title, body, version: note.version });
      toast({ tone: "success", text: "Saved." });
      await again();
    } catch (error) {
      failed(error);
    }
  };
  const remove = async () => {
    try {
      await ask("DELETE", `/notes/${note.id}`);
      queryClient.removeQueries({ queryKey: ["probe", note.id] });
      await navigate("/admin/probe");
      trashed({ type: NOTE, id: note.id, title: note.title });
    } catch (error) {
      setDeleting(false);
      failed(error);
    }
  };
  return (
    <AdminPage
      page="Note"
      title={note.title}
      lead={note.live ? "Live on the site." : "A draft."}
      actions={
        <>
          <Button
            onClick={() => {
              setDeleting(true);
            }}
          >
            Delete
          </Button>
          <Button variant="primary" onClick={() => void save()}>
            Save
          </Button>
        </>
      }
    >
      {/* In the card, as a song's and an art piece's are; a post's is in the page's head. */}
      <Card
        title="The note"
        actions={<History type={NOTE} id={note.id} version={note.version} unsaved={title !== note.title || body !== note.body} onRestored={() => again()} />}
      >
        <Field id="probe-title" label="Title">
          <Input
            value={title}
            onChange={(event) => {
              setTitle(event.target.value);
            }}
          />
        </Field>
        <Field id="probe-body" label="Words">
          <TextArea
            rows={8}
            value={body}
            onChange={(event) => {
              setBody(event.target.value);
            }}
          />
        </Field>
      </Card>
      {deleting ? (
        <Dialog
          title={`Delete ${quoted(note.title)}?`}
          onClose={() => {
            setDeleting(false);
          }}
        >
          <p className="mf-dialog-lead">It goes to Trash for 30 days, and comes back as a draft if you want it.</p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setDeleting(false);
              }}
            >
              Keep it
            </Button>
            <Button variant="primary" onClick={() => void remove()}>
              Delete
            </Button>
          </div>
        </Dialog>
      ) : null}
    </AdminPage>
  );
}
