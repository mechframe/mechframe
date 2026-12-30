/**
 * The admin sidebar's order (K4 contract §2): Dashboard, then the modules'
 * entries grouped by `section` in `adminSections` order (sections it doesn't
 * list after, as they appear) and each section's pages in its `pages` order
 * (pages it doesn't list after, as they appear), then People and access, then
 * Settings. An entry with no section sits under Dashboard, and Trash after
 * them, for someone who may delete a thing it holds (decision 0134). The kernel's own
 * pages that belong to a module's section sit in it (`SECTIONED`): the
 * Moderation queue under Community (decision 0078). A group with nothing
 * the person may open isn't shown. The kernel's own carry the boards' icons (VM
 * Website `AdminDashboard.dc.html`): Dashboard's grid, People and access's
 * lock, Settings' gear. A site that gives no sections of its own gets the
 * boards' (`ADMIN_SECTIONS`), so a module's group has its icon, and its pages
 * their order.
 */
import type { AdminSection } from "../app/context";
import type { Placed } from "./slots";
import type { IconName } from "./types";

export type SidebarItem = { label: string; to: string; icon?: IconName };
export type SidebarGroup = { label?: string; icon?: IconName; items: SidebarItem[] };

type KernelItem = SidebarItem & { permission?: string };

/** The boards' module sections, in their order, each with its icon, and the pages of those with more than one in the boards' order (VM Website's admin boards' sidebar; PF4). */
export const ADMIN_SECTIONS: readonly AdminSection[] = [
  { label: "Homepage", icon: "home" },
  { label: "Music", icon: "music" },
  { label: "Beats", icon: "beats" },
  { label: "Marketplace", icon: "shop", pages: ["/admin/shop/products", "/admin/shop/orders", "/admin/downloads", "/admin/payments"] },
  { label: "Collective", icon: "people", pages: ["/admin/roster", "/admin/portfolio"] },
  { label: "Community", icon: "chat", pages: ["/admin/community", "/admin/moderation", "/admin/comments"] },
  {
    label: "Content",
    icon: "document",
    pages: ["/admin/pages", "/admin/blog", "/admin/campaigns", "/admin/contact", "/admin/media"],
  },
];

const PEOPLE: KernelItem[] = [
  { label: "People", to: "/admin/people", permission: "auth.user.manage" },
  { label: "Roles", to: "/admin/roles", permission: "auth.user.manage" },
  { label: "Activity", to: "/admin/activity", permission: "auth.audit.read" },
];

/** The kernel's pages that sit in a module's section, as the boards draw them. */
const SECTIONED: readonly (KernelItem & { section: string })[] = [
  { label: "Moderation queue", to: "/admin/moderation", permission: "kernel.moderation.act", section: "Community" },
];

const SETTINGS: KernelItem[] = [
  { label: "Site", to: "/admin/settings", permission: "kernel.settings.manage" },
  { label: "Features", to: "/admin/settings/features", permission: "kernel.module.manage" },
  { label: "System", to: "/admin/settings/system", permission: "kernel.settings.manage" },
];

function item(entry: Placed<"nav.admin">): SidebarItem {
  return entry.icon === undefined ? { label: entry.label, to: entry.to } : { label: entry.label, to: entry.to, icon: entry.icon };
}

/** `items` with those `pages` names first, in its order, each once; the rest after, as they come. */
function inOrder(items: SidebarItem[], pages: readonly string[]): SidebarItem[] {
  const listed = [...new Set(pages)].flatMap((to) => items.filter((each) => each.to === to));
  return [...listed, ...items.filter((each) => !pages.includes(each.to))];
}

/** The kernel's Trash, in the unnamed group at the top (decision 0134). */
const TRASH: SidebarItem = { label: "Trash", to: "/admin/trash", icon: "trash" };

/**
 * The sidebar's groups, from the entries the person may see (`useSlot("nav.admin")`).
 * `trash`: whether there's a kind of thing they may delete, so Trash is theirs to open.
 */
export function adminSidebar(
  entries: readonly Placed<"nav.admin">[],
  sections: readonly AdminSection[],
  can: (permission: string) => boolean,
  trash = false,
): SidebarGroup[] {
  const kernel = (items: KernelItem[]) =>
    items.filter((each) => each.permission === undefined || can(each.permission)).map(({ label, to }) => ({ label, to }));
  const top: SidebarGroup = {
    items: [
      { label: "Dashboard", to: "/admin", icon: "dashboard" },
      ...entries.filter((entry) => entry.section === undefined).map(item),
      ...(trash ? [TRASH] : []),
    ],
  };
  const named = new Map<string, SidebarItem[]>();
  for (const entry of entries) {
    if (entry.section === undefined) continue;
    named.set(entry.section, [...(named.get(entry.section) ?? []), item(entry)]);
  }
  for (const { section, permission, label, to } of SECTIONED) {
    if (permission !== undefined && !can(permission)) continue;
    named.set(section, [...(named.get(section) ?? []), { label, to }]);
  }
  // Each section once, at its first place and with its first icon (cubic on #79).
  const listed = [...new Set(sections.map((section) => section.label))];
  const order = [...listed.filter((label) => named.has(label)), ...[...named.keys()].filter((label) => !listed.includes(label))];
  const modules = order.map((label): SidebarGroup => {
    const first = sections.find((section) => section.label === label);
    const icon = first?.icon;
    const items = inOrder(named.get(label) ?? [], first?.pages ?? []);
    return icon === undefined ? { label, items } : { label, icon, items };
  });
  const groups: SidebarGroup[] = [
    top,
    ...modules,
    { label: "People and access", icon: "lock", items: kernel(PEOPLE) },
    { label: "Settings", icon: "settings", items: kernel(SETTINGS) },
  ];
  return groups.filter((group) => group.items.length > 0);
}
