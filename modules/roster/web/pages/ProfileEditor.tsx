// A member's profile, /admin/roster/:id (`dev plans/contracts/roster.md` §2; VM
// Website's AdminMember board): the photo, Name, Address, What they do,
// Disciplines, Bio and Badge; the work on their page; their links; for staff,
// the account linked to it and whether it shows on the Collective page and the
// homepage ring. A member holding `roster.profile.edit` changes their own photo,
// line, disciplines, bio, links and work, and sees the rest without changing it
// (decision 0076). History brings an earlier save back, and Delete goes to Trash
// (hook 15). A save someone else got to first asks which to keep (the kit's
// SaveConflict); leaving with changes asks first (portfolio's editor is the
// pattern), and the editor has its own address for that.
import { useQueryClient } from "@tanstack/react-query";
import { useId, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Button,
  Card,
  Chip,
  Dialog,
  Field,
  History,
  Input,
  LoadError,
  SaveConflict,
  Select,
  Switch,
  TextArea,
  UnsavedDialog,
  buttonClass,
  failureWords,
  useSession,
  useToast,
  useTrashNote,
  useUnsavedGuard,
  type SettingsConflict,
} from "@/kernel";
import { ImagePicker, Picture as Shown, type Image } from "@/modules/media/public";

import {
  ACCOUNTS,
  DISCIPLINES,
  LIST,
  MANAGE,
  ONE,
  PUBLIC_DISCIPLINES,
  PUBLIC_LIST,
  api,
  pathOf,
  useApiQuery,
  type AdminDiscipline,
  type AdminProfile,
  type Photo,
} from "../api";
import { WorkList } from "../components/WorkList";
import {
  LABELS,
  MAX_BADGE,
  MAX_BIO,
  MAX_LINE,
  MAX_LINKS,
  MAX_NAME,
  MAX_SLUG,
  MIN_PHOTO,
  STAFF_FIELDS,
  body,
  changed,
  conflictOf,
  formOf,
  merged,
  problems,
  said,
  type Form,
  type FormField,
} from "../editing";
import "../roster.css";

type Conflict = { said: SettingsConflict; theirs: AdminProfile; mine: Form; fields: FormField[] };

/** media's image as a profile's photo holds it. */
export function photoOf(image: Image): Photo {
  return { id: image.id, url: image.url, srcset: image.srcset, width: image.width, height: image.height, alt: image.alt, decorative: image.decorative };
}

/** Where the server says a field went wrong, by the name it was sent as. */
function fieldErrors(problem: unknown, field: FormField): string | undefined {
  if (!(problem instanceof ApiProblem)) return undefined;
  const sent = field === "photo" ? "photo_id" : field;
  // The kernel names a body's field `body.<name>`, a service's `<name>` (cubic on #177).
  return problem.errors[sent]?.[0] ?? problem.errors[`body.${sent}`]?.[0];
}

type EditorProps = {
  profile: AdminProfile;
  disciplines: readonly AdminDiscipline[];
  manages: boolean;
  count: number;
};

function Editor({ profile, disciplines, manages, count }: EditorProps) {
  const id = useId();
  const queryClient = useQueryClient();
  const toast = useToast();
  const trashed = useTrashNote();
  const navigate = useNavigate();
  const accounts = useApiQuery("get", ACCOUNTS, {}, { enabled: manages });
  const [saved, setSaved] = useState<AdminProfile>(profile);
  const [form, setForm] = useState<Form>(() => formOf(profile));
  // The fields as they stand now, for an answer that lands after more typing.
  const formNow = useRef(form);
  useLayoutEffect(() => {
    formNow.current = form;
  });
  const [checked, setChecked] = useState<Partial<Record<FormField, string>>>({});
  const [refused, setRefused] = useState<unknown>(null);
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [busy, setBusy] = useState(false);
  const [picking, setPicking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const saveButton = useRef<HTMLButtonElement>(null);

  const dirty = changed(form, formOf(saved)).length > 0;
  const choices = accounts.data?.items ?? [];
  const names = new Map<string, string>([
    ...disciplines.map((each) => [each.slug, each.label] as const),
    ...choices.map((each) => [each.id, each.name] as const),
    ...(saved.account ? [[saved.account.id, saved.account.name] as const] : []),
  ]);
  const locked = (field: FormField) => !manages && STAFF_FIELDS.has(field);

  function set<K extends FormField>(field: K, value: Form[K]) {
    setForm((now) => ({ ...now, [field]: value }));
  }

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["get", LIST] }),
      queryClient.invalidateQueries({ queryKey: ["get", DISCIPLINES] }),
      queryClient.invalidateQueries({ queryKey: ["get", ACCOUNTS] }),
      queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_LIST] }),
      queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_DISCIPLINES] }),
    ]);
  }

  /** Takes in the profile the server answered with: what was typed after `sent` stays as typed. */
  function took(data: AdminProfile, sent: Form) {
    queryClient.setQueryData(["get", ONE, { params: { path: { profile_id: data.id } } }], data);
    setSaved(data);
    setForm((now) => {
      const answer = formOf(data);
      for (const field of changed(now, sent)) (answer as Record<FormField, unknown>)[field] = now[field];
      return answer;
    });
    setConflict(null);
    void refresh();
  }

  async function save(from: Form = form, onto: AdminProfile = saved, carried: readonly FormField[] = []): Promise<AdminProfile> {
    const found = problems(from);
    setChecked(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    setRefused(null);
    const sent = changed(from, formOf(onto));
    if (sent.length === 0) {
      // Theirs kept for every field: nothing to send, and the question is answered (CodeRabbit on #177).
      setConflict(null);
      return onto;
    }
    try {
      const { data } = await api.PATCH(ONE, { params: { path: { profile_id: onto.id } }, body: { version: onto.version, ...body(from, sent) } });
      if (!data) throw new Error("The site answered without the profile.");
      took(data, from);
      return data;
    } catch (error) {
      if (error instanceof ApiProblem && error.code === "roster.changed") {
        const theirs = error.extra.profile as AdminProfile;
        const latest = formNow.current;
        const fields = [...new Set([...carried, ...sent, ...changed(latest, formOf(onto))])];
        const conflicting = conflictOf(error.detail, formOf(onto), latest, theirs, fields);
        if (conflicting.conflicts.length === 0) {
          // They changed only what you didn't: theirs, with yours on top, saved again.
          const next = merged(formOf(onto), latest, theirs, new Set(), fields);
          setSaved(theirs);
          setForm(next);
          formNow.current = next;
          return save(next, theirs, fields);
        }
        setConflict({ said: conflicting, theirs, mine: latest, fields });
      }
      throw error;
    }
  }

  async function act(what: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await what();
      if (done) toast({ tone: "success", text: done });
    } catch (error) {
      setRefused(error);
      if (!(error instanceof ApiProblem && error.code === "roster.changed")) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      }
    } finally {
      setBusy(false);
    }
  }

  /** A version from the profile's History is back: every field as the server has it now. */
  async function reread() {
    const { data } = await api.GET(ONE, { params: { path: { profile_id: saved.id } } });
    if (!data) throw new Error("The site answered without the profile.");
    queryClient.setQueryData(["get", ONE, { params: { path: { profile_id: data.id } } }], data);
    setSaved(data);
    setForm(formOf(data));
    setChecked({});
    setRefused(null);
    setConflict(null);
    void refresh();
  }

  async function remove() {
    await api.DELETE(ONE, { params: { path: { profile_id: saved.id } } });
    queryClient.removeQueries({ queryKey: ["get", ONE, { params: { path: { profile_id: saved.id } } }] });
    await refresh();
    guard.release();
    setDeleting(false);
    trashed({ type: "roster.profile", id: saved.id, title: saved.name });
    void navigate("/admin/roster");
  }

  const guard = useUnsavedGuard(dirty, async () => {
    try {
      await save();
      return null;
    } catch (error) {
      return error instanceof Error ? failureWords(error) : "";
    }
  });

  const errorOf = (field: FormField) => checked[field] ?? fieldErrors(refused, field);
  const where = saved.shown ? `Shown on the Collective page at ${pathOf(saved.slug)}${saved.on_ring ? " and on the homepage ring" : ""}.` : "Hidden: nothing of it shows on the site until it's shown.";
  const links = form.links.length < MAX_LINKS ? [...form.links, ""] : form.links;
  const account = saved.account;

  return (
    <AdminPage
      page="Members"
      crumb={saved.name}
      title={saved.name}
      lead={where}
      actions={
        <>
          <History type="roster.profile" id={saved.id} version={saved.version} unsaved={dirty} onRestored={() => void act(reread)} />
          {saved.path ? (
            <a className={buttonClass({})} href={saved.path} target="_blank" rel="noreferrer">
              View profile
            </a>
          ) : null}
          <Button ref={saveButton} type="submit" form={`${id}-form`} variant="primary" disabled={busy || !dirty}>
            Save
          </Button>
        </>
      }
    >
      <form
        id={`${id}-form`}
        className="mf-roster-editor"
        aria-label={`${saved.name}'s profile`}
        onSubmit={(event) => {
          event.preventDefault();
          void act(() => save(), saved.shown ? "Saved: the page shows it now." : "Saved.");
        }}
      >
        {conflict ? (
          <SaveConflict
            conflict={conflict.said}
            labels={LABELS}
            saving={busy}
            returnTo={saveButton}
            format={(field, value) => said(field as FormField, value, names)}
            onResolve={(picked) => {
              const keep = new Set(Object.entries(picked).filter(([, choice]) => choice === "theirs").map(([field]) => field));
              const next = merged(formOf(saved), conflict.mine, conflict.theirs, keep, conflict.fields);
              const carried = conflict.fields.filter((field) => !keep.has(field));
              setSaved(conflict.theirs);
              setForm(next);
              formNow.current = next;
              void act(() => save(next, conflict.theirs, carried), "Saved.");
            }}
            onCancel={() => {
              setConflict(null);
            }}
          />
        ) : null}
        <div className="mf-roster-editor-main">
          <Card level={2}>
            <h2 className="mf-roster-editor-heading">Profile</h2>
            <div className="mf-roster-editor-photo">
              {form.photo ? <Shown image={form.photo} sizes="160px" /> : <span className="mf-roster-no-photo">No photo yet</span>}
              <span className="mf-roster-editor-photo-words">
                <Button
                  size="small"
                  icon="upload"
                  onClick={() => {
                    setPicking(true);
                  }}
                >
                  {form.photo ? "Change photo" : "Upload photo"}
                </Button>
                <span className="mf-roster-hint">Square, at least {String(MIN_PHOTO)} px</span>
                {form.photo ? (
                  <Button
                    size="small"
                    onClick={() => {
                      set("photo", null);
                    }}
                  >
                    Remove photo
                  </Button>
                ) : null}
              </span>
              {errorOf("photo") ? <p className="mf-field-error">{errorOf("photo")}</p> : null}
            </div>
            <Field label="Name" hint={locked("name") ? "Staff change a member's name." : undefined} error={errorOf("name")}>
              <Input
                value={form.name}
                maxLength={MAX_NAME}
                readOnly={locked("name")}
                onChange={(event) => {
                  set("name", event.target.value);
                }}
              />
            </Field>
            <Field label="Address" hint={pathOf(form.slug || "…")} error={errorOf("slug")}>
              <Input
                value={form.slug}
                maxLength={MAX_SLUG}
                readOnly={locked("slug")}
                onChange={(event) => {
                  set("slug", event.target.value);
                }}
              />
            </Field>
            <Field label="What they do" hint="One line on their card, such as MC, producer and poet." error={errorOf("line")}>
              <Input
                value={form.line}
                maxLength={MAX_LINE}
                onChange={(event) => {
                  set("line", event.target.value);
                }}
              />
            </Field>
            <fieldset className="mf-roster-disciplines">
              <legend>Disciplines</legend>
              <p className="mf-roster-hint">Used for filters on the Collective page.</p>
              {disciplines.length ? (
                <div className="mf-roster-chips" role="group" aria-label="Disciplines">
                  {disciplines.map((each) => (
                    <Chip
                      key={each.id}
                      pressed={form.disciplines.includes(each.slug)}
                      onPressedChange={(pressed) => {
                        set("disciplines", pressed ? [...form.disciplines, each.slug] : form.disciplines.filter((slug) => slug !== each.slug));
                      }}
                    >
                      {each.label}
                    </Chip>
                  ))}
                </div>
              ) : (
                <p className="mf-roster-hint">No disciplines yet. Staff add them on Members.</p>
              )}
              {errorOf("disciplines") ? <p className="mf-field-error">{errorOf("disciplines")}</p> : null}
            </fieldset>
            <Field label="Bio" hint="A few sentences in their own words." error={errorOf("bio")}>
              <TextArea
                value={form.bio}
                rows={5}
                maxLength={MAX_BIO}
                onChange={(event) => {
                  set("bio", event.target.value);
                }}
              />
            </Field>
            <Field label="Badge" hint="A pill on their card, such as Solo work. Empty for none." error={errorOf("badge")}>
              <Input
                value={form.badge}
                maxLength={MAX_BADGE}
                readOnly={locked("badge")}
                onChange={(event) => {
                  set("badge", event.target.value);
                }}
              />
            </Field>
          </Card>
          <Card level={2}>
            <WorkList
              work={form.work}
              error={errorOf("work")}
              onChange={(work) => {
                set("work", work);
              }}
            />
          </Card>
        </div>
        <div className="mf-roster-editor-side">
          {manages ? (
            <Card level={2}>
              <h2 className="mf-roster-editor-heading">Account</h2>
              <Field label="Account" hint="They may edit this profile, while their role lets them." error={errorOf("user_id")}>
                <Select
                  value={form.user_id}
                  onChange={(event) => {
                    set("user_id", event.target.value);
                  }}
                >
                  <option value="">No account</option>
                  {choices
                    .filter((each) => each.profile_id === null || each.profile_id === saved.id)
                    .map((each) => (
                      <option key={each.id} value={each.id}>
                        {each.name}
                      </option>
                    ))}
                  {form.user_id && !choices.some((each) => each.id === form.user_id) ? <option value={form.user_id}>{names.get(form.user_id) ?? "An account"}</option> : null}
                </Select>
              </Field>
              {account ? (
                <p className="mf-roster-hint">{account.may_edit ? `${account.name} can edit this profile.` : `${account.name} can't edit it: their role doesn't let them.`}</p>
              ) : null}
            </Card>
          ) : null}
          {manages ? (
            <Card level={2}>
              <h2 className="mf-roster-editor-heading">On the site</h2>
              <Switch
                label="Show on the Collective page"
                hint="Hidden, it has no page at all."
                checked={form.shown}
                onChange={(on) => {
                  set("shown", on);
                }}
              />
              <Switch
                label="Show on the homepage ring"
                checked={form.on_ring}
                onChange={(on) => {
                  set("on_ring", on);
                }}
              />
              <p className="mf-roster-hint">
                Number {String(saved.position + 1)} of {String(count)} in the order, hidden members too. <Link to="/admin/roster">Members</Link> sets it.
              </p>
            </Card>
          ) : null}
          <Card level={2}>
            <fieldset className="mf-roster-links">
              <legend>Links</legend>
              <p className="mf-roster-hint">Up to {String(MAX_LINKS)}, each an https address. Each is named by its site, such as SoundCloud.</p>
              {links.map((url, index) => (
                <Field key={index} label={`Link ${String(index + 1)}`}>
                  <Input
                    type="url"
                    value={url}
                    maxLength={500}
                    onChange={(event) => {
                      const next = [...form.links];
                      next[index] = event.target.value;
                      set("links", next);
                    }}
                  />
                </Field>
              ))}
              {errorOf("links") ? <p className="mf-field-error">{errorOf("links")}</p> : null}
            </fieldset>
          </Card>
          {manages ? (
            <Button
              disabled={busy}
              onClick={() => {
                setDeleting(true);
              }}
            >
              Delete this profile
            </Button>
          ) : null}
        </div>
      </form>
      {picking ? (
        <ImagePicker
          title="Choose the member's photo"
          onPick={(image) => {
            set("photo", photoOf(image));
            setPicking(false);
          }}
          onClose={() => {
            setPicking(false);
          }}
        />
      ) : null}
      {deleting ? (
        <Dialog
          title={`Delete ${saved.name}?`}
          onClose={() => {
            setDeleting(false);
          }}
        >
          <p className="mf-dialog-lead">
            {saved.shown ? "Their page goes from the site at once. " : ""}
            The profile goes to Trash for 30 days, and can be brought back from there.
          </p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setDeleting(false);
              }}
            >
              Keep it
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void act(remove)}>
              Delete
            </Button>
          </div>
        </Dialog>
      ) : null}
      <UnsavedDialog guard={guard} what="This profile" />
    </AdminPage>
  );
}

export default function ProfileEditor() {
  const session = useSession();
  const manages = session.status === "signed-in" ? session.can(MANAGE) : false;
  const chosen = useParams().id ?? "";
  const one = useApiQuery("get", ONE, { params: { path: { profile_id: chosen } } }, { enabled: chosen !== "" });
  const disciplines = useApiQuery("get", DISCIPLINES);
  const listed = useApiQuery("get", LIST, {}, { enabled: manages });
  if (one.error || disciplines.error) {
    // Either read failing says so, with Try again, never a blank page (cubic and CodeRabbit on #177).
    return (
      <AdminPage page="Members" title="Member">
        {one.error ? <LoadError what="The profile" error={one.error} onRetry={() => void one.refetch()} /> : null}
        {disciplines.error ? <LoadError what="The disciplines" error={disciplines.error} onRetry={() => void disciplines.refetch()} /> : null}
      </AdminPage>
    );
  }
  if (!one.data || !disciplines.data) return null;
  return <Editor key={one.data.id} profile={one.data} disciplines={disciplines.data.items} manages={manages} count={listed.data?.items.length ?? 1} />;
}
