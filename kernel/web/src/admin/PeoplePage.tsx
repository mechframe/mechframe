/**
 * What People's two pages share (VM Website `AdminPeople.dc.html`): the
 * header, with "Invite someone" for those who may, the notices about people
 * with something still to finish (`./PeopleNotices`), then People and Invites
 * as tabs, each a page of its own.
 */
import type { ReactNode } from "react";

import { useSession } from "../session/session";
import { AdminPage } from "./AdminPage";
import { PageTabs } from "./PageTabs";
import { PeopleNotices } from "./PeopleNotices";

const TABS = [
  { to: "/admin/people", label: "People" },
  { to: "/admin/people/invites", label: "Invites" },
] as const;

/** Whether the person may give roles, and so change a person's or invite someone to one. */
export function useCanAssign(): boolean {
  const session = useSession();
  return session.status === "signed-in" && session.can("auth.role.assign");
}

export function PeoplePage({ page, action, children }: { page: "People" | "Invites"; action: ReactNode; children: ReactNode }) {
  const canAssign = useCanAssign();
  return (
    <AdminPage
      page={page}
      title="People"
      lead={canAssign ? "Everyone with an account. Open someone to change their name or roles." : "Everyone with an account. Open someone to change their name."}
      actions={canAssign ? action : undefined}
    >
      <PeopleNotices />
      <PageTabs label="People" tabs={TABS} />
      {children}
    </AdminPage>
  );
}
