/**
 * `/admin/people` (K4 contract §2 addition 4 and §4 item 7; SPEC 14.1; VM
 * Website `AdminPeople.dc.html`): everyone with an account, the newest first,
 * fifty at a time, found by name or address (`GET /api/auth/admin/users`,
 * `auth.user.manage`). Open someone to change their name
 * (`PUT /api/auth/admin/users/{id}/name`, `auth.user.manage`, step-up;
 * decision 0061) or their roles (`PUT /api/auth/admin/users/{id}/roles`,
 * `auth.role.assign`, step-up). Someone without a name shows by address.
 *
 * Its Invites tab is a page of its own (`./Invites`, decision 0099), which
 * hands over an address to look for when that address has an account.
 *
 * `?show=unconfirmed`, where the notice's "See who" leads (`./PeopleNotices`),
 * lists only the people who never confirmed their email, under a line that
 * says so and leads back to everyone.
 *
 * Left off, not faked: Export (the owner, 2026-12-30: not wanted), the Staff
 * and Members chips (the list has no filter by role), and suspending and
 * restoring from here.
 */
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type SubmitEvent } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { ApiProblem, api } from "../api/client";
import type { components } from "../api/schema";
import { refusedQuietly } from "../auth/StepUp";
import { said } from "../auth/words";
import { refreshSession, useSession } from "../session/session";
import { Button, LinkButton } from "../ui/Button";
import { Card } from "../ui/Card";
import { Dialog } from "../ui/Dialog";
import { Field, Input, Switch } from "../ui/Field";
import { LoadError } from "../ui/LoadError";
import { Pill, type Tone } from "../ui/Pill";
import { Table, type Column } from "../ui/Table";
import { useToast } from "../ui/Toast";
import { Day } from "../ui/Day";
import { UNCONFIRMED, UNFINISHED } from "./PeopleNotices";
import { PeoplePage, useCanAssign } from "./PeoplePage";
import { MEMBER, roleName, useHeld, useRoles, whyNotGrant, whyNotRename, type RoleView } from "./roleAccess";

export type Person = components["schemas"]["Person"];

/** How long typing rests before the list is asked again. */
export const SEARCH_REST_MS = 300;

function useRested(value: string, ms: number): string {
  const [rested, setRested] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setRested(value);
    }, ms);
    return () => {
      clearTimeout(timer);
    };
  }, [value, ms]);
  return rested;
}

/** A person's standing: suspended, being deleted, their email unconfirmed, or active. */
export function standing(person: Person): { tone: Tone; label: string } {
  if (person.status === "suspended") return { tone: "danger", label: "Suspended" };
  if (person.status === "deleting") return { tone: "neutral", label: "Being deleted" };
  if (!person.verified) return { tone: "warning", label: "Email not confirmed" };
  return { tone: "success", label: "Active" };
}

/** The roles a person's row shows: a member's role left out beside any other, as the board draws it. */
export function shownRoles(roles: readonly string[]): readonly string[] {
  const staff = roles.filter((role) => role !== MEMBER);
  return staff.length > 0 ? staff : roles;
}

/** Staff without a second factor can't open the admin: that's worth a warning, a member's isn't. */
export function secondFactor(person: Person): { tone: Tone; label: string } | null {
  if (person.second_factor) return { tone: "success", label: "On" };
  if (person.roles.some((role) => role !== MEMBER)) return { tone: "warning", label: "Not set up" };
  return null;
}

const REFUSED: Readonly<Record<string, string>> = {
  "auth.last_owner": "The site's last owner stays an owner. Make someone else an owner first.",
  "auth.role_not_yours": "You can only grant or remove a role whose permissions you all hold.",
  "auth.role_unknown": "One of those roles was just deleted. Close this and open the person again.",
  "auth.account_not_active": "This account is being deleted, or yours is no longer active.",
};

const NAME_REFUSED: Readonly<Record<string, string>> = {
  "auth.role_not_yours": "Only an owner changes an owner's name, and anyone else's only someone holding every permission they hold.",
  "auth.account_not_active": "This account is being deleted, or yours is no longer active.",
  "kernel.invalid_request": "A name is up to 120 characters, on one line.",
};

const PEOPLE = ["get", "/api/auth/admin/users"] as const;

/**
 * A person, opened from the list: their name, saved on its own with the
 * dialog left open, then their roles for those who may grant them, saved and
 * closed. Saving either of your own refreshes the session.
 */
function PersonDialog({ person, roles, canAssign, onClose }: { person: Person; roles: readonly RoleView[]; canAssign: boolean; onClose: () => void }) {
  const session = useSession();
  const queryClient = useQueryClient();
  const toast = useToast();
  const { held, owner } = useHeld();
  const nameId = useId();
  const [saved, setSaved] = useState(person.name ?? "");
  const [typed, setTyped] = useState(person.name ?? "");
  const [nameError, setNameError] = useState("");
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set(person.roles));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const same = chosen.size === person.roles.length && person.roles.every((role) => chosen.has(role));
  const yours = session.status === "signed-in" && session.user.id === person.id;
  const noRename = whyNotRename(person.roles, roles, held, owner);
  // Not while a save is on its way: its ending closes this dialog, and would
  // close another person's opened meanwhile (CodeRabbit on #85).
  const close = () => {
    if (!busy) onClose();
  };

  // A list still loading its first page (a search just begun) would be handed that read,
  // begun before this save, rather than read again: stop it first (K4's gate).
  const readAgain = async (alsoRoles: boolean) => {
    await Promise.all([PEOPLE, UNFINISHED].map((queryKey) => queryClient.cancelQueries({ queryKey })));
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: PEOPLE }),
      // The notices count staff by their roles, and name them (Codex on #370).
      queryClient.invalidateQueries({ queryKey: UNFINISHED }),
      alsoRoles ? queryClient.invalidateQueries({ queryKey: ["get", "/api/auth/admin/roles"] }) : Promise.resolve(),
      // Yourself: the session is read again, a read begun before stopped.
      yours ? refreshSession(queryClient) : Promise.resolve(),
    ]);
  };

  const saveName = async (event: SubmitEvent) => {
    event.preventDefault();
    setBusy(true);
    setNameError("");
    try {
      const { data } = await api.PUT("/api/auth/admin/users/{id}/name", { params: { path: { id: person.id } }, body: { name: typed } });
      const now = data?.name ?? "";
      setSaved(now);
      setTyped(now);
      await readAgain(false);
      toast({ tone: "success", text: now ? `Saved the name ${now}.` : "Removed the name." });
    } catch (caught) {
      if (refusedQuietly(caught)) return;
      setNameError(caught instanceof ApiProblem ? said(caught, NAME_REFUSED) : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  };

  const saveRoles = async () => {
    setBusy(true);
    setError("");
    try {
      await api.PUT("/api/auth/admin/users/{id}/roles", { params: { path: { id: person.id } }, body: { roles: [...chosen] } });
      await readAgain(true);
      toast({ tone: "success", text: `Saved ${saved || person.email}'s roles.` });
      onClose();
    } catch (caught) {
      if (refusedQuietly(caught)) return;
      setError(caught instanceof ApiProblem ? said(caught, REFUSED) : "That didn't work. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title={saved || person.email} onClose={close}>
      <form className="mf-people-rename" noValidate onSubmit={(event) => void saveName(event)}>
        <Field label="Name" id={nameId} hint={noRename ?? "How the site names them. Leave it empty for none."} error={nameError || undefined}>
          <Input
            id={nameId}
            autoComplete="off"
            maxLength={240}
            value={typed}
            readOnly={noRename !== null}
            onChange={(event) => {
              setTyped(event.target.value);
            }}
          />
        </Field>
        {noRename === null ? (
          <div className="mf-dialog-actions">
            <Button type="submit" disabled={busy || typed.trim() === saved}>
              Save name
            </Button>
          </div>
        ) : null}
      </form>
      {canAssign ? (
        <>
          <p className="mf-people-dialog-lead">
            Their roles decide what they can do. Staff roles need a second factor before the admin opens for them.
          </p>
          <fieldset className="mf-people-roles">
            <legend>Roles</legend>
            {roles.map((role) => {
              const why = whyNotGrant(role, held, owner);
              return (
                <Switch
                  key={role.id}
                  label={role.name}
                  hint={why ?? (role.description || undefined)}
                  checked={chosen.has(role.id)}
                  disabled={why !== null || busy}
                  onChange={(on) => {
                    const next = new Set(chosen);
                    if (on) next.add(role.id);
                    else next.delete(role.id);
                    setChosen(next);
                  }}
                />
              );
            })}
          </fieldset>
          {error ? (
            <p className="mf-dialog-error" role="alert">
              {error}
            </p>
          ) : null}
        </>
      ) : null}
      <div className="mf-dialog-actions">
        <Button disabled={busy} onClick={close}>
          {canAssign ? "Cancel" : "Close"}
        </Button>
        {canAssign ? (
          <Button variant="primary" disabled={busy || same} onClick={() => void saveRoles()}>
            Save roles
          </Button>
        ) : null}
      </div>
    </Dialog>
  );
}

/** Whom another page sent here to look for, kept in the move and never in the address bar. */
function useLookedFor(): string {
  const state: unknown = useLocation().state;
  return typeof state === "object" && state !== null && "q" in state && typeof state.q === "string" ? state.q : "";
}

export default function People() {
  const searchId = useId();
  const [typed, setTyped] = useState(useLookedFor());
  const q = useRested(typed.trim(), SEARCH_REST_MS);
  const roles = useRoles();
  const [open, setOpen] = useState<Person | null>(null);
  const canAssign = useCanAssign();
  const [params] = useSearchParams();
  const unconfirmed = params.get("show") === UNCONFIRMED.search;
  const navigate = useNavigate();
  const search = useRef<HTMLInputElement>(null);
  const pages = useInfiniteQuery({
    queryKey: ["get", "/api/auth/admin/users", "pages", q, unconfirmed],
    initialPageParam: "",
    queryFn: async ({ pageParam }) => {
      const query = { ...(q ? { q } : {}), ...(unconfirmed ? { unconfirmed } : {}), ...(pageParam ? { cursor: pageParam } : {}) };
      const { data } = await api.GET("/api/auth/admin/users", { params: { query } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const people = pages.data?.pages.flatMap((page) => page.items) ?? [];
  const known = roles.data?.roles;
  const whom = unconfirmed ? "People who haven't confirmed their email" : "People";
  const caption = q ? `${whom}${unconfirmed ? "," : ""} whose name or email holds "${q}", newest first` : `${whom}, newest first`;
  const nobody = q ? "No one's name or email holds that." : unconfirmed ? "Everyone has confirmed their email." : "No one has an account yet.";

  const columns: Column<Person>[] = [
    {
      key: "person",
      header: "Person",
      cell: (person) => (
        <span className="mf-people-who">
          <span className="mf-people-name">{person.name ?? person.email}</span>
          {person.name ? <span className="mf-people-email">{person.email}</span> : null}
        </span>
      ),
    },
    {
      key: "roles",
      header: "Roles",
      cell: (person) => (
        <span className="mf-people-pills">
          {shownRoles(person.roles).map((role) => (
            <Pill key={role} tone={role === MEMBER ? "neutral" : "info"}>
              {roleName(role, known)}
            </Pill>
          ))}
        </span>
      ),
    },
    {
      key: "factor",
      header: "Second factor",
      cell: (person) => {
        const factor = secondFactor(person);
        return factor ? <Pill tone={factor.tone}>{factor.label}</Pill> : <span className="mf-people-off">Off</span>;
      },
    },
    { key: "seen", header: "Last seen", cell: (person) => <Day at={person.last_seen_at} /> },
    {
      key: "status",
      header: "Status",
      cell: (person) => {
        const shown = standing(person);
        return <Pill tone={shown.tone}>{shown.label}</Pill>;
      },
    },
    ...(known
      ? [
          {
            key: "open",
            header: <span className="mf-visually-hidden">Actions</span>,
            align: "end" as const,
            cell: (person: Person) => (
              <Button
                size="small"
                aria-label={`Open ${person.name ?? person.email}`}
                onClick={() => {
                  setOpen(person);
                }}
              >
                Open
              </Button>
            ),
          },
        ]
      : []),
  ];

  return (
    <PeoplePage
      page="People"
      action={
        <LinkButton variant="primary" icon="plus" to="/admin/people/invites">
          Invite someone
        </LinkButton>
      }
    >
      <div className="mf-people-search">
        <Field label="Search by name or email" id={searchId}>
          <Input
            ref={search}
            id={searchId}
            type="search"
            value={typed}
            onChange={(event) => {
              setTyped(event.target.value);
            }}
          />
        </Field>
      </div>
      {unconfirmed ? (
        <div id={UNCONFIRMED.place} className="mf-people-only">
          <p>Showing only people who haven't confirmed their email.</p>
          <Button
            size="small"
            onClick={() => {
              // The button goes with the line, so the focus is moved first.
              search.current?.focus();
              void navigate("/admin/people");
            }}
          >
            Show everyone
          </Button>
        </div>
      ) : null}
      {roles.error ? (
        // The list still shows; Open waits for the roles (CodeRabbit on #85).
        <LoadError what="The roles" error={roles.error} onRetry={() => void roles.refetch()} inline />
      ) : null}
      {pages.error && !pages.data ? (
        <LoadError what="The people list" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : pages.isPending ? null : (
        <Card flush>
          <Table
            caption={caption}
            captionHidden
            columns={columns}
            rows={people}
            rowKey={(person) => person.id}
            empty={<p className="mf-needs-clear">{nobody}</p>}
          />
          {pages.isFetchNextPageError ? (
            <LoadError what="The next people" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
          ) : pages.error ? (
            <LoadError what="The people list" error={pages.error} onRetry={() => void pages.refetch()} />
          ) : pages.hasNextPage ? (
            <div className="mf-activity-more">
              <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
                Show more
              </Button>
            </div>
          ) : null}
        </Card>
      )}
      {open && known ? (
        <PersonDialog
          person={open}
          roles={known}
          canAssign={canAssign}
          onClose={() => {
            setOpen(null);
          }}
        />
      ) : null}
    </PeoplePage>
  );
}
