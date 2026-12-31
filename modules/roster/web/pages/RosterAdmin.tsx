// Collective › Members, /admin/roster (`dev plans/contracts/roster.md` §2; VM
// Website's AdminMembers board): the members in their order, dragged, or moved
// with the arrow keys or Move up and Move down (the kit's `SortList`, decision
// 0156), to set it on the Collective page and the homepage ring; the notes while photos, lines or bios are missing; Add a
// member, Disciplines (for staff holding kernel.taxonomy.manage) and View the
// Collective page. Someone holding `roster.profile.edit` alone goes straight to
// their own profile, or is told none is linked yet (decision 0076).
import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router";

import { AdminPage, ApiProblem, Attention, Button, Card, Dialog, Field, Input, LinkButton, LoadError, SortList, buttonClass, failureWords, useSession, useToast, type SortRow } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { COLLECTIVE, DISCIPLINES, LIST, MANAGE, ORDER, PUBLIC_LIST, api, initialsOf, useApiQuery, type AdminProfile } from "../api";
import { EditDisciplines, TAXONOMY } from "../components/Disciplines";
import "../roster.css";

function onSiteWords(profile: AdminProfile): string {
  if (!profile.shown) return "Hidden";
  return profile.on_ring ? "Shown" : "Shown, not on the ring";
}

function MemberRow({ profile, sort }: { profile: AdminProfile; sort: SortRow }) {
  return (
    <>
      <span className="mf-roster-handle">
        {sort.grip}
        {sort.steps}
      </span>
      <span className="mf-roster-row-number">{String(sort.index + 1)}</span>
      <span className="mf-roster-row-member">
        {profile.picture ? (
          <Picture image={{ ...profile.picture, decorative: true }} sizes="40px" className="mf-roster-row-photo" />
        ) : (
          <span className="mf-roster-initials" aria-hidden="true">
            {initialsOf(profile.name)}
          </span>
        )}
        <span className="mf-roster-row-words">
          <span className="mf-roster-row-name">{profile.name}</span>
          <span className="mf-roster-row-line">{profile.line || "No line yet"}</span>
        </span>
      </span>
      <span className="mf-roster-row-cell">{profile.picture ? "Photo" : "No photo"}</span>
      <span className="mf-roster-row-cell">{profile.account?.name ?? "No account"}</span>
      <span className="mf-roster-row-cell">{onSiteWords(profile)}</span>
      <LinkButton size="small" to={`/admin/roster/${profile.id}`} className="mf-roster-row-edit" aria-label={`Edit ${profile.name}`}>
        Edit
      </LinkButton>
    </>
  );
}

function AddMember({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | undefined>(undefined);

  function add(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) {
      setProblem("A member needs a name.");
      return;
    }
    setBusy(true);
    setProblem(undefined);
    void (async () => {
      try {
        const { data } = await api.POST(LIST, { body: { name: name.trim() } });
        if (!data) throw new Error("The site answered without the profile.");
        await queryClient.invalidateQueries({ queryKey: ["get", LIST] });
        toast({ tone: "success", text: `${data.name} is added, hidden until you show them.` });
        void navigate(`/admin/roster/${data.id}`);
      } catch (error) {
        setProblem(error instanceof ApiProblem ? error.detail : error instanceof Error ? failureWords(error) : "That didn't go through. Try again.");
        setBusy(false);
      }
    })();
  }

  return (
    <Dialog title="Add a member" onClose={onClose}>
      <form onSubmit={add}>
        <p className="mf-dialog-lead">Their profile starts hidden. Fill it in, then show it on the Collective page. Once they have an account, link it so they can edit their own.</p>
        <Field label="Name" error={problem}>
          <Input
            value={name}
            maxLength={120}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </Field>
        <div className="mf-dialog-actions">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy}>
            Add
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export default function RosterAdmin() {
  const session = useSession();
  const signedIn = session.status === "signed-in" ? session : null;
  const manages = signedIn?.can(MANAGE) ?? false;
  const mayTaxonomy = signedIn?.can(TAXONOMY) ?? false;
  const queryClient = useQueryClient();
  const toast = useToast();
  const listed = useApiQuery("get", LIST);
  const disciplines = useApiQuery("get", DISCIPLINES, {}, { enabled: manages });
  const [saving, setSaving] = useState(false);
  const [adding, setAdding] = useState(false);
  const [editingDisciplines, setEditingDisciplines] = useState(false);
  // The order as moved here, until the server answers.
  const [moved, setMoved] = useState<AdminProfile[] | null>(null);

  if (listed.error) {
    return (
      <AdminPage page="Members" title="Members">
        <LoadError what="The members" error={listed.error} onRetry={() => void listed.refetch()} />
      </AdminPage>
    );
  }
  if (!listed.data) return null;
  const items = listed.data.items;
  if (!manages) {
    const [own] = items;
    if (own) return <Navigate to={`/admin/roster/${own.id}`} replace />;
    return (
      <AdminPage page="Members" title="Your profile">
        <p className="mf-roster-hint">No profile is linked to your account yet. Ask an admin to link one.</p>
      </AdminPage>
    );
  }

  const shown = moved ?? items;
  const noPhoto = listed.data.no_photo ?? 0;
  const noWords = listed.data.no_words ?? 0;
  const firstWithoutPhoto = shown.find((each) => each.picture === null);

  function move(from: number, to: number) {
    if (to < 0 || to >= shown.length || from === to) return;
    const next = [...shown];
    const [taken] = next.splice(from, 1);
    if (!taken) return;
    next.splice(to, 0, taken);
    setMoved(next);
    setSaving(true);
    void (async () => {
      try {
        const { data } = await api.PUT(ORDER, { body: { ids: next.map((each) => each.id) } });
        if (data) queryClient.setQueryData(["get", LIST], data);
        await queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_LIST] });
        toast({ tone: "success", text: "The new order is saved." });
      } catch (error) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "The order didn't save. Try again." });
        await listed.refetch();
      } finally {
        setMoved(null);
        setSaving(false);
      }
    })();
  }

  return (
    <AdminPage
      page="Members"
      title="Members"
      lead="The members of the collective. Drag to set their order on the Collective page and the homepage ring."
      actions={
        <>
          <Button
            variant="primary"
            icon="plus"
            onClick={() => {
              setAdding(true);
            }}
          >
            Add a member
          </Button>
          <Link to={COLLECTIVE} className={buttonClass({})} target="_blank" rel="noreferrer">
            View the Collective page
          </Link>
          {mayTaxonomy ? (
            <Button
              onClick={() => {
                setEditingDisciplines(true);
              }}
            >
              Disciplines
            </Button>
          ) : null}
        </>
      }
    >
      {noPhoto > 0 || noWords > 0 ? (
        // The notes 12 px apart and 20 px over the list, as the board draws them (VM Website's D3).
        <div className="mf-roster-notes">
          {noPhoto > 0 ? (
            <Attention
              tone="info"
              what={noPhoto === shown.length ? "No member has a photo yet" : noPhoto === 1 ? "1 member has no photo" : `${String(noPhoto)} members have no photo`}
              why="The Collective page and their profile show their initials until a photo is uploaded."
              {...(firstWithoutPhoto ? { action: { label: "Upload the first", to: `/admin/roster/${firstWithoutPhoto.id}` } } : {})}
            />
          ) : null}
          {noWords > 0 ? (
            <Attention
              tone="info"
              what={noWords === 1 ? "1 member has no line or bio" : `${String(noWords)} members have no line or bio`}
              why="Each card shows only the name until it's filled in. Members can fill in their own."
            />
          ) : null}
        </div>
      ) : null}
      {shown.length ? (
        // The list in the kit's card, its heads and rows sharing one set of columns (D1, K4).
        <Card flush>
          <div className="mf-roster-table">
            <div className="mf-roster-head" aria-hidden="true">
              <span />
              <span>#</span>
              <span>Member</span>
              <span>Photo</span>
              <span>Account</span>
              <span>On the site</span>
              <span />
            </div>
            <SortList
              label="Members, in order"
              items={shown}
              idOf={(profile) => profile.id}
              nameOf={(profile) => profile.name}
              onMove={move}
              still={saving}
              className="mf-roster-list"
              rowClassName={() => "mf-roster-row"}
            >
              {(profile, sort) => <MemberRow profile={profile} sort={sort} />}
            </SortList>
          </div>
        </Card>
      ) : (
        <p className="mf-roster-hint">No members yet. Add a member puts up the first.</p>
      )}
      <p className="mf-roster-foot">Members can edit their own profile. Everything they change is in the activity log.</p>
      {adding ? (
        <AddMember
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
      {editingDisciplines && disciplines.error ? (
        // The dialog's list failed: say so, with Try again, rather than open nothing (CodeRabbit on #177).
        <LoadError what="The disciplines" error={disciplines.error} onRetry={() => void disciplines.refetch()} />
      ) : null}
      {editingDisciplines && disciplines.data ? (
        <EditDisciplines
          items={disciplines.data.items}
          onClose={() => {
            setEditingDisciplines(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
