// Everyone credited, /admin/music/credits (`dev plans/contracts/discography.md` §2;
// the canvas's AdminCredits board): a note for a name not linked to a profile yet,
// the table of names with their profile state and what each is credited for, Edit
// for a name and its profile state, and the Roles card with its list edited in
// place. Credits themselves are added on a release, in the album editor, and on a
// track, on the Tracks board. While the site has members (0.1.8,
// `dev plans/contracts/discography-link-it.md`), a name may link to one: the
// note's Link it opens its name (`?link=<person>`) at the member search.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation, useSearchParams } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Attention,
  Button,
  Card,
  Dialog,
  Field,
  Input,
  LoadError,
  Select,
  Table,
  failureWords,
  useToast,
  type Column,
} from "@/kernel";

import { MAX_NAME, MAX_ROLE, PEOPLE, PROFILE_WORDS, RELEASES, ROLES, TRACKS, api, useApiQuery, type AdminPerson, type AdminRole, type PersonChange, type Profile } from "../api";
import { MemberPicker } from "../components/MemberPicker";
import { useFocusAfterRemoval } from "../rows";
import "../music.css";

/** The states a name may be saved as; `member` is saved as the member it links to. */
const SETTABLE: readonly Exclude<Profile, "member">[] = ["unlinked", "collective", "not_member"];

/** A name's profile, and for a linked one its member and why the site has no link. */
function ProfileCell({ person, membersOn }: { person: AdminPerson; membersOn: boolean }) {
  const words = PROFILE_WORDS[person.profile];
  if (person.profile !== "member") return words;
  const member = person.member;
  const theirs = member?.name && member.name.toLowerCase() !== person.name.toLowerCase() ? member.name : null;
  const note = !membersOn ? "Members are off: no link on the site" : member?.state === "hidden" ? "Hidden: no link on the site" : member?.state === "gone" ? "Gone from the site" : null;
  return (
    <>
      {words}
      {theirs ? <span className="mf-music-sub">{theirs}</span> : null}
      {note ? <span className="mf-music-sub">{note}</span> : null}
    </>
  );
}

function problemOf(error: unknown): string {
  if (error instanceof ApiProblem) return Object.values(error.errors).flat().join(" ") || error.detail;
  return error instanceof Error ? failureWords(error) : "That didn't go through. Try again.";
}

function EditPerson({ person, membersOn, linking, onClose }: { person: AdminPerson; membersOn: boolean; linking: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState(person.name);
  // Opened by Link it, the name starts at the member search.
  const [profile, setProfile] = useState<Profile>(linking ? "member" : person.profile);
  // The member to link to: the one linked until another is picked.
  const [picked, setPicked] = useState(person.roster_profile_id);
  const [refused, setRefused] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  // The name read again, as a conflict reads it: a field the person left takes
  // theirs, one they changed stays, and the next Save sends the new version
  // (CodeRabbit on #145).
  const [held, setHeld] = useState(person);
  if (held !== person) {
    if (name.trim() === held.name) setName(person.name);
    if (profile === held.profile) setProfile(person.profile);
    if (picked === held.roster_profile_id) setPicked(person.roster_profile_id);
    setHeld(person);
  }
  // Kept open while a save waits: its answer closes this one (CodeRabbit on #145).
  const close = busy ? () => undefined : onClose;
  const change: PersonChange = { version: person.version };
  if (name.trim() !== person.name) change.name = name.trim();
  if (profile !== "member") {
    if (profile !== person.profile) change.profile = profile;
  } else if (picked && picked !== person.roster_profile_id) change.member_id = picked;
  // A member's profile saves only with a member to name.
  const ready = Boolean(name.trim()) && (profile !== "member" || Boolean(picked)) && Object.keys(change).length > 1;
  async function save() {
    setBusy(true);
    setRefused(null);
    try {
      const { data } = await api.PATCH("/api/discography/admin/people/{person_id}", { params: { path: { person_id: person.id } }, body: change });
      if (data) queryClient.setQueryData(["get", PEOPLE], data);
      void queryClient.invalidateQueries({ queryKey: ["get", RELEASES] });
      void queryClient.invalidateQueries({ queryKey: ["get", TRACKS] });
      toast({ tone: "success", text: "Saved." });
      onClose();
    } catch (error) {
      setRefused(error);
      if (error instanceof ApiProblem && error.code === "discography.changed") void queryClient.invalidateQueries({ queryKey: ["get", PEOPLE] });
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog title={`Edit ${held.name}`} onClose={close}>
      <form
        className="mf-music-stack"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <Field label="Name" hint="Every credit to this name changes with it.">
          <Input
            value={name}
            maxLength={MAX_NAME}
            required
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </Field>
        <Field label="Profile" hint={profile === "member" ? "The name links to the member's page while they're shown." : undefined}>
          <Select
            value={profile}
            onChange={(event) => {
              setProfile(event.target.value as Profile);
            }}
          >
            {membersOn || person.profile === "member" ? <option value="member">{PROFILE_WORDS.member}</option> : null}
            {SETTABLE.map((each) => (
              <option key={each} value={each}>
                {PROFILE_WORDS[each]}
              </option>
            ))}
          </Select>
        </Field>
        {profile === "member" ? (
          <>
            {person.member ? <p className="mf-music-hint">{person.member.name ? `Linked to ${person.member.name}.` : "The linked member is gone from the site."}</p> : null}
            {membersOn ? (
              <MemberPicker
                value={picked}
                onPick={(member) => {
                  setPicked(member.id);
                }}
              />
            ) : (
              <p className="mf-music-hint">Members are off: the link stays for when they&rsquo;re back.</p>
            )}
          </>
        ) : null}
        {refused ? (
          <p className="mf-music-error">
            {refused instanceof ApiProblem && refused.code === "discography.changed"
              ? `Someone changed this name since you opened it. It reads “${person.name}”, ${PROFILE_WORDS[person.profile]}, now: save again to keep what you chose.`
              : problemOf(refused)}
          </p>
        ) : null}
        <div className="mf-dialog-actions">
          <Button type="button" disabled={busy} onClick={close}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy || !ready}>
            Save
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** `key` is the row's own, kept as it moves and as rows before it go, and never sent (`rows.ts`). */
type RoleRow = { key: string; id: string | null; name: string; credits: number };

function EditRoles({ roles, onClose }: { roles: readonly AdminRole[]; onClose: () => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [rows, setRows] = useState<RoleRow[]>(roles.map((each) => ({ key: each.id, id: each.id, name: each.name, credits: each.credits })));
  const [made, setMade] = useState(0);
  const { rowsRef, removedAt } = useFocusAfterRemoval<HTMLFormElement>();
  const [refused, setRefused] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [tried, setTried] = useState(false);
  // A role credits name keeps a name: left blank, it would read as removed, and
  // the whole save be refused (CodeRabbit on #145).
  const unnamed = (row: RoleRow) => row.credits > 0 && !row.name.trim();
  function put(index: number, row: RoleRow) {
    setRows((now) => now.map((each, at) => (at === index ? row : each)));
  }
  function move(index: number, by: -1 | 1) {
    setRows((now) => {
      const next = [...now];
      const [one] = next.splice(index, 1);
      if (one) next.splice(index + by, 0, one);
      return next;
    });
  }
  async function save() {
    setTried(true);
    if (rows.some(unnamed)) return;
    setBusy(true);
    setRefused(null);
    try {
      const items = rows.filter((each) => each.name.trim()).map((each) => (each.id ? { id: each.id, name: each.name.trim() } : { name: each.name.trim() }));
      const { data } = await api.PUT(ROLES, { body: { items } });
      if (data) queryClient.setQueryData(["get", ROLES], data);
      void queryClient.invalidateQueries({ queryKey: ["get", PEOPLE] });
      toast({ tone: "success", text: "The roles are saved." });
      onClose();
    } catch (error) {
      setRefused(error);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog title="Edit the roles" onClose={onClose}>
      <form
        ref={rowsRef}
        className="mf-music-stack"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <ol className="mf-music-list">
          {rows.map((row, index) => (
            <li key={row.key} className="mf-music-credit">
              <Field
                label={`Role ${String(index + 1)}`}
                hint={row.credits ? (row.credits === 1 ? "1 credit names it" : `${String(row.credits)} credits name it`) : undefined}
                error={tried && unnamed(row) ? "Credits name this role: give it a name." : undefined}
              >
                <Input
                  data-row-first
                  value={row.name}
                  maxLength={MAX_ROLE}
                  onChange={(event) => {
                    put(index, { ...row, name: event.target.value });
                  }}
                />
              </Field>
              <span className="mf-music-order">
                <Button size="small" icon="chevron-down" className="mf-music-up" aria-label={`Move ${row.name || "this role"} up`} disabled={index === 0} onClick={() => {
                    move(index, -1);
                  }} />
                <Button size="small" icon="chevron-down" aria-label={`Move ${row.name || "this role"} down`} disabled={index === rows.length - 1} onClick={() => {
                    move(index, 1);
                  }} />
              </span>
              <Button
                size="small"
                icon="close"
                aria-label={`Remove ${row.name || "this role"}`}
                disabled={row.credits > 0}
                onClick={() => {
                  removedAt(index);
                  setRows((now) => now.filter((_, at) => at !== index));
                }}
              />
            </li>
          ))}
        </ol>
        <p className="mf-music-hint">A role that credits name stays until they're changed.</p>
        <div>
          <Button
            size="small"
            icon="plus"
            data-row-add
            onClick={() => {
              setRows((now) => [...now, { key: `new-${String(made)}`, id: null, name: "", credits: 0 }]);
              setMade(made + 1);
            }}
          >
            Add a role
          </Button>
        </div>
        {refused ? <p className="mf-music-error">{problemOf(refused)}</p> : null}
        <div className="mf-dialog-actions">
          <Button type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy || !rows.some((each) => each.name.trim())}>
            Save the roles
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export default function AdminCredits() {
  const people = useApiQuery("get", PEOPLE);
  const roles = useApiQuery("get", ROLES);
  const [editing, setEditing] = useState<AdminPerson | null>(null);
  const [roling, setRoling] = useState(false);
  const [search, setSearch] = useSearchParams();
  const location = useLocation();
  const everyone = people.data?.items ?? [];
  const membersOn = people.data?.members_on ?? false;
  const unlinked = everyone.find((each) => each.profile === "unlinked");
  // The name Link it asked for, in the address, while there are members to link.
  const asked = membersOn ? everyone.find((each) => each.id === search.get("link")) : undefined;
  const open = editing ?? asked;
  function closeEditor() {
    setEditing(null);
    if (search.has("link")) {
      const rest = new URLSearchParams(search);
      rest.delete("link");
      setSearch(rest, { replace: true, state: location.state as unknown });
    }
  }

  const columns: readonly Column<AdminPerson>[] = [
    { key: "name", header: "Name", cell: (person) => person.name },
    { key: "profile", header: "Profile", cell: (person) => <ProfileCell person={person} membersOn={membersOn} /> },
    { key: "for", header: "Credited for", cell: (person) => person.credited_for },
    {
      key: "edit",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (person) => (
        <Button
          size="small"
          aria-label={`Edit ${person.name}`}
          onClick={() => {
            setEditing(person);
          }}
        >
          Edit
        </Button>
      ),
    },
  ];

  return (
    <AdminPage page="Credits" title="Credits" lead="Everyone credited on a release or a track. Credits are added in a release's editor and on the Tracks board.">
      {unlinked && people.data ? (
        <div className="mf-music-note">
          <Attention
            tone="warning"
            what={people.data.unlinked === 1 ? `“${unlinked.name}” isn't linked to a profile` : `${String(people.data.unlinked)} names aren't linked to a profile`}
            why={`${unlinked.name} is credited for ${unlinked.credited_for}. Mark the collective's own name, and anyone who isn't a member, so the list shows who's left to link.`}
            {...(membersOn ? { action: { label: "Link it", to: `/admin/music/credits?link=${unlinked.id}` } } : {})}
          />
        </div>
      ) : null}
      <div className="mf-music-board mf-music-board--panel mf-music-board--roles">
        <div className="mf-music-main">
          {people.error ? (
            <LoadError what="The credits" error={people.error} onRetry={() => void people.refetch()} />
          ) : people.data ? (
            <Card flush>
              <Table caption="People credited" captionHidden columns={columns} rows={everyone} rowKey={(person) => person.id} rowHeader="name" empty="No one is credited yet." />
            </Card>
          ) : null}
        </div>
        <div className="mf-music-side">
          <Card
            title="Roles"
            level={2}
            actions={
              roles.data ? (
                <Button
                  size="small"
                  onClick={() => {
                    setRoling(true);
                  }}
                >
                  Edit
                </Button>
              ) : null
            }
          >
            {roles.error ? (
              <LoadError what="The roles" error={roles.error} onRetry={() => void roles.refetch()} inline />
            ) : (
              <dl className="mf-music-roles">
                {(roles.data?.items ?? []).map((role) => (
                  <div key={role.id}>
                    <dt>{role.name}</dt>
                    <dd>{role.credits === 0 ? "None yet" : role.credits === 1 ? "1 credit" : `${String(role.credits)} credits`}</dd>
                  </div>
                ))}
              </dl>
            )}
          </Card>
        </div>
      </div>
      {open ? (
        <EditPerson
          key={open.id}
          person={everyone.find((each) => each.id === open.id) ?? open}
          membersOn={membersOn}
          linking={!editing}
          onClose={closeEditor}
        />
      ) : null}
      {roling && roles.data ? (
        <EditRoles
          roles={roles.data.items}
          onClose={() => {
            setRoling(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
