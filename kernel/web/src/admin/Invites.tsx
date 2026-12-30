/**
 * `/admin/people/invites` (VM Website `AdminPeople.dc.html`, its Invites tab;
 * contract `dev plans/contracts/k2-invites-and-keys.md`, part A; decision
 * 0099): invite an address with the role already set, and the invites waiting
 * or lately ended, each to resend or take back
 * (`/api/auth/admin/invites`, `auth.user.manage`, and `auth.role.assign` to
 * change anything; sending and resending ask for step-up).
 *
 * `?role=<id>` picks the role, for a link that opens the tab ready. A role
 * the server would refuse isn't offered, and one asked for that way says why.
 * The link is only ever in the mail, so nothing here can show or copy it.
 */
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState, type SubmitEvent } from "react";
import { Link, useSearchParams } from "react-router";

import { ApiProblem, api } from "../api/client";
import type { components } from "../api/schema";
import { refusedQuietly } from "../auth/StepUp";
import { said } from "../auth/words";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";
import { Field, Input, Select } from "../ui/Field";
import { LoadError } from "../ui/LoadError";
import { Pill } from "../ui/Pill";
import { Table, type Column } from "../ui/Table";
import { useToast } from "../ui/Toast";
import { Day } from "../ui/Day";
import { PeoplePage, useCanAssign } from "./PeoplePage";
import { MEMBER, OWNER, roleName, useHeld, useRoles, whyNotGrant, type RoleView } from "./roleAccess";

export type Invite = components["schemas"]["InviteView"];

const INVITES = ["get", "/api/auth/admin/invites"] as const;
const EMAIL = /^[^\s@]+@[^\s@]+$/;

const REFUSED: Readonly<Record<string, string>> = {
  "auth.role_unknown": "That role was just deleted. Reload the page and choose another.",
  "auth.role_not_yours": "You can invite someone only to a role whose permissions you all hold.",
  "auth.invite_not_owner": "An owner is never made by invite. Invite them to another role, then make them an owner in People.",
  "auth.invite_waiting": "This address already has an invite waiting. Resend that one, or revoke it first.",
  "auth.invite_not_found": "This invite was just accepted or revoked.",
  "auth.account_not_active": "Your account is no longer active.",
  "kernel.mail_off": "This site can't send mail yet, so the invite would never arrive. Set up mail first.",
};
/** The refusals that are about the address typed. */
const ABOUT_ADDRESS = new Set(["auth.invite_has_account", "auth.invite_waiting", "kernel.invalid_request"]);

/**
 * The roles the person may invite to, the site's own first, then the
 * built-in ones from the least: the first is picked, so never Admin unless
 * it's all there is.
 */
export function invitable(roles: readonly RoleView[], held: ReadonlySet<string>, owner: boolean): RoleView[] {
  const least = [MEMBER, "editor", "admin"];
  const rank = (role: RoleView) => (role.builtin ? 1 + (least.includes(role.id) ? least.indexOf(role.id) : least.length) : 0);
  return roles.filter((role) => role.id !== OWNER && whyNotGrant(role, held, owner) === null).sort((a, b) => rank(a) - rank(b));
}

/** Reads the list again after a change, any read begun before it stopped. */
function useReadAgain(): () => Promise<void> {
  const queryClient = useQueryClient();
  return async () => {
    await queryClient.cancelQueries({ queryKey: INVITES });
    await queryClient.invalidateQueries({ queryKey: INVITES });
  };
}

function SendInvite({ roles, emailId }: { roles: readonly RoleView[]; emailId: string }) {
  const toast = useToast();
  const readAgain = useReadAgain();
  const [params] = useSearchParams();
  const { held, owner } = useHeld();
  const [email, setEmail] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const [emailError, setEmailError] = useState("");
  const [there, setThere] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const offered = invitable(roles, held, owner);
  const asked = params.get("role");
  const wanted = picked ?? asked;
  const role = offered.find((each) => each.id === wanted) ?? offered[0];
  const refused = picked === null && asked !== null && role?.id !== asked ? `You can't invite someone as ${roleName(asked, roles)}.` : undefined;
  if (!role) return null;

  const send = (event: SubmitEvent) => {
    event.preventDefault();
    const address = email.trim();
    const ok = EMAIL.test(address);
    setEmailError(ok ? "" : "Enter one email address, like name@example.com.");
    setThere("");
    setError("");
    if (!ok) return;
    setBusy(true);
    void (async () => {
      try {
        await api.POST("/api/auth/admin/invites", { body: { email: address, role: role.id } });
        setEmail("");
        toast({ tone: "success", text: `Sent an invite to ${address}.` });
        await readAgain();
      } catch (caught) {
        if (refusedQuietly(caught)) return;
        if (!(caught instanceof ApiProblem)) throw caught;
        if (caught.code === "auth.invite_has_account") setThere(address);
        if (ABOUT_ADDRESS.has(caught.code))
          setEmailError(
            said(caught, {
              ...REFUSED,
              "auth.invite_has_account": "This address already has an account, so it needs no invite.",
              "kernel.invalid_request": "Enter one email address, like name@example.com.",
            }),
          );
        else setError(said(caught, REFUSED));
      } finally {
        setBusy(false);
      }
    })();
  };

  return (
    <Card title="Invite someone" className="mf-invite" actions={<span className="mf-invite-aside">The invite signs them up with the role already set</span>}>
      <form className="mf-invite-form" noValidate onSubmit={send}>
        <div className="mf-invite-email">
          <Field label="Email" id={emailId} error={emailError || undefined}>
            <Input
              id={emailId}
              type="email"
              autoComplete="off"
              placeholder="name@example.com"
              value={email}
              onChange={(event) => {
                setEmail(event.target.value);
              }}
            />
          </Field>
        </div>
        <div className="mf-invite-role">
          <Field label="Role" hint={refused}>
            <Select
              value={role.id}
              onChange={(event) => {
                setPicked(event.target.value);
              }}
            >
              {offered.map((each) => (
                <option key={each.id} value={each.id}>
                  {each.name}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Button type="submit" variant="primary" className="mf-invite-send" disabled={busy}>
          Send invite
        </Button>
      </form>
      {there ? (
        <p className="mf-invite-there">
          <Link className="mf-text-link" to="/admin/people" state={{ q: there }}>
            Find them in People
          </Link>{" "}
          to give them the role there.
        </p>
      ) : null}
      {error ? (
        <p className="mf-form-error" role="alert">
          {error}
        </p>
      ) : null}
    </Card>
  );
}

/** When it was sent and when it ends, or why it ended before its 7 days were over, as of `read`, when the list was read. */
function Dates({ invite, read }: { invite: Invite; read: number }) {
  const over = Date.parse(invite.ends_at) <= read;
  return (
    <span className="mf-invite-when">
      <span>
        Sent <Day at={invite.sent_at} />, {invite.status === "waiting" ? "ends" : over ? "ended" : "ended early"}
        {invite.status === "ended" && !over ? null : (
          <>
            {" "}
            <Day at={invite.ends_at} />
          </>
        )}
      </span>
      {invite.status === "ended" && !over ? <span className="mf-people-email">Its sender can no longer send it</span> : null}
    </span>
  );
}

export default function Invites() {
  const emailId = useId();
  const toast = useToast();
  const readAgain = useReadAgain();
  const canAssign = useCanAssign();
  const roles = useRoles();
  const { held, owner } = useHeld();
  const listRef = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState("");
  const known = roles.data?.roles;
  const yours = new Set(canAssign && known ? invitable(known, held, owner).map((role) => role.id) : []);
  const pages = useInfiniteQuery({
    queryKey: [...INVITES, "pages"],
    initialPageParam: "",
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET("/api/auth/admin/invites", { params: { query: pageParam ? { cursor: pageParam } : {} } });
      if (!data) throw ApiProblem.unreachable();
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const invites = pages.data?.pages.flatMap((page) => page.items) ?? [];

  const change = async (invite: Invite, how: "resend" | "revoke") => {
    setBusy(invite.id);
    try {
      const params = { path: { id: invite.id } };
      if (how === "resend") await api.POST("/api/auth/admin/invites/{id}/resend", { params });
      else await api.DELETE("/api/auth/admin/invites/{id}", { params });
      toast({ tone: "success", text: how === "resend" ? `Sent ${invite.email} a new link. The old one no longer works.` : `Revoked the invite to ${invite.email}.` });
      await readAgain();
      // Its row is gone, and the focus with it: the list takes it.
      if (how === "revoke") listRef.current?.focus();
    } catch (caught) {
      if (refusedQuietly(caught)) return;
      if (!(caught instanceof ApiProblem)) throw caught;
      toast({ tone: "danger", text: said(caught, { ...REFUSED, "auth.invite_has_account": "This address has an account now. Give them the role in People." }) });
      if (caught.code === "auth.invite_not_found") await readAgain();
    } finally {
      setBusy("");
    }
  };

  const columns: Column<Invite>[] = [
    {
      key: "who",
      header: "Waiting for",
      cell: (invite) => (
        <span className="mf-people-who">
          <span className="mf-people-name">{invite.email}</span>
          {invite.invited_by.name ? <span className="mf-people-email">Invited by {invite.invited_by.name}</span> : null}
        </span>
      ),
    },
    {
      key: "role",
      header: "Role",
      cell: (invite) => <Pill tone={invite.role === MEMBER ? "neutral" : "info"}>{roleName(invite.role, known)}</Pill>,
    },
    { key: "when", header: "When", cell: (invite) => <Dates invite={invite} read={pages.dataUpdatedAt} /> },
    ...(yours.size > 0
      ? [
          {
            key: "actions",
            header: <span className="mf-visually-hidden">Actions</span>,
            cell: (invite: Invite) =>
              yours.has(invite.role) ? (
                <span className="mf-invite-actions">
                  <Button size="small" aria-label={`Resend the invite to ${invite.email}`} disabled={busy !== ""} onClick={() => void change(invite, "resend")}>
                    Resend
                  </Button>
                  <Button size="small" aria-label={`Revoke the invite to ${invite.email}`} disabled={busy !== ""} onClick={() => void change(invite, "revoke")}>
                    Revoke
                  </Button>
                </span>
              ) : null,
          },
        ]
      : []),
  ];

  return (
    <PeoplePage
      page="Invites"
      action={
        <Button
          variant="primary"
          icon="plus"
          onClick={() => {
            document.getElementById(emailId)?.focus();
          }}
        >
          Invite someone
        </Button>
      }
    >
      {roles.error ? <LoadError what="The roles" error={roles.error} onRetry={() => void roles.refetch()} inline /> : null}
      {canAssign && known ? <SendInvite roles={known} emailId={emailId} /> : null}
      {pages.error && !pages.data ? (
        <LoadError what="The invites" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : pages.isPending ? null : (
        <div ref={listRef} tabIndex={-1} role="group" aria-label="Invites" className="mf-invite-list">
          <Card flush>
            <Table
              caption="Invites, newest first"
              captionHidden
              columns={columns}
              rows={invites}
              rowKey={(invite) => invite.id}
              stacks
              empty={<p className="mf-needs-clear">No invite is waiting.</p>}
            />
            {pages.isFetchNextPageError ? (
              <LoadError what="The next invites" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
            ) : pages.error ? (
              <LoadError what="The invites" error={pages.error} onRetry={() => void pages.refetch()} />
            ) : pages.hasNextPage ? (
              <div className="mf-activity-more">
                <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
                  Show more
                </Button>
              </div>
            ) : null}
          </Card>
        </div>
      )}
      <p className="mf-invite-foot">Fans don&apos;t need an invite while sign-up is open: anyone can join as a member.</p>
    </PeoplePage>
  );
}
