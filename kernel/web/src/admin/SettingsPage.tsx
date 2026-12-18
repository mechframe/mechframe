/**
 * What the three Settings pages share (VM Website `AdminSettings.dc.html`):
 * the page header, then Site, Features and System as tabs. Each tab is a page
 * of its own (`/admin/settings`, `/features`, `/system`), so the tabs are
 * links, the current one marked as the page; a tab shows only for those who
 * may open its page.
 */
import type { ReactNode } from "react";
import { useLocation } from "react-router";

import { useSession } from "../session/session";
import { AdminPage } from "./AdminPage";
import { PageTabs } from "./PageTabs";

export const SETTINGS_TABS = [
  { to: "/admin/settings", label: "Site", permission: "kernel.settings.manage" },
  { to: "/admin/settings/features", label: "Features", permission: "kernel.module.manage" },
  { to: "/admin/settings/system", label: "System", permission: "kernel.settings.manage" },
  { to: "/admin/settings/ai", label: "AI", permission: "kernel.settings.manage" },
  // The keys of each outside provider: the owner's alone (decision 0095).
  { to: "/admin/settings/sign-in", label: "Sign-in", permission: "kernel.oauth.manage" },
  // A writing style's page belongs to Writing, so the tab stays marked there (VM Website Dev 17's S1).
  { to: "/admin/settings/writing", label: "Writing", permission: "kernel.writing.manage", under: true },
] as const;

export type SettingsPageProps = {
  /** The head's title: "Settings", "Features", "System". */
  page: string;
  actions?: ReactNode;
  children: ReactNode;
};

export function SettingsPage({ page, actions, children }: SettingsPageProps) {
  const session = useSession();
  const { pathname } = useLocation();
  // The sidebar lists only the first three, so the breadcrumb takes each tab's own name.
  // A trailing slash opens the same page, so it matches as the tab's own address.
  const path = pathname.replace(/\/$/, "");
  const here = SETTINGS_TABS.find((tab) => tab.to === path || ("under" in tab && path.startsWith(`${tab.to}/`)));
  const tabs = SETTINGS_TABS.filter((tab) => session.status === "signed-in" && session.can(tab.permission));
  return (
    <AdminPage page={page} title="Settings" lead="How the site runs. Changes are written to the activity log." actions={actions} {...(here ? { crumb: here.label } : {})}>
      <PageTabs label="Settings" tabs={tabs} />
      <div className="mf-settings">{children}</div>
    </AdminPage>
  );
}
