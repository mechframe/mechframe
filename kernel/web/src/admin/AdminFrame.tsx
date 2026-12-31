/**
 * The admin's frame (K4 contract §4 item 6; decision 0040; VM Website
 * `AdminDashboard.dc.html` and shell-slots.md): the sidebar, the top bar and
 * the page beside them, in the admin's look.
 *
 * - **The sidebar:** the site's mark and name with an Admin badge; its
 *   sections in the contract's order (`adminSidebar`), each with its icon, a
 *   section's pages shown under it while one of them is open (VM Website
 *   `AdminBlog.dc.html`); the signed-in person at the bottom.
 * - **The top bar:** where the page sits (Admin / section / page), Search or
 *   jump to (Ctrl K or ⌘ K opens it anywhere in the admin), the notices, View
 *   site.
 * - **Under 960px** the sidebar folds away behind Menu, which opens it in
 *   place under the bar, so the pages follow Menu in the tab order; it shuts
 *   on every move, back to where it was opened too.
 */
import "./admin.css";

import { useEffect, useId, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";

import { useApiQuery } from "../api/client";
import { useKernelSetup } from "../app/context";
import { Skip } from "../app/frames";
import { ColorSchemeButton } from "../scheme/ColorSchemeButton";
import { useSession } from "../session/session";
import { useSite } from "../site/site";
import { adminSidebar, type SidebarGroup, type SidebarItem } from "../slots/sidebar";
import { useSlot } from "../slots/slots";
import { LinkButton } from "../ui/Button";
import { Icon } from "../ui/Icon";
import { CrumbContext } from "./AdminPage";
import { JumpTo } from "./JumpTo";
import { Notices } from "./Notices";
import { roleWords, useRoles } from "./roleAccess";

/** Whether `pathname` is `to` or a page under it. */
function within(pathname: string, to: string): boolean {
  return pathname === to || pathname.startsWith(`${to}/`);
}

/**
 * The sidebar's page `pathname` is on, and its section: the one whose address
 * it's at or under, the longest when several are (Features under Site).
 */
export function whereIs(groups: readonly SidebarGroup[], pathname: string): { group?: SidebarGroup; item?: SidebarItem } {
  let found: { group?: SidebarGroup; item?: SidebarItem } = {};
  for (const group of groups) {
    for (const item of group.items) {
      const deeper = item.to === "/admin" ? pathname === "/admin" : within(pathname, item.to);
      if (deeper && (found.item === undefined || item.to.length > found.item.to.length)) found = { group, item };
    }
  }
  return found;
}

/** A link's `end`: only its own address, when another page sits under it (Site, then Features). */
function exact(item: SidebarItem, all: readonly SidebarItem[]): boolean {
  return item.to === "/admin" || all.some((other) => other !== item && other.to.startsWith(`${item.to}/`));
}

/** A sidebar's icon, every one at the boards' 18px: the envelope and the key are 20 by themselves. */
function Glyph({ name }: { name?: SidebarItem["icon"] }) {
  return name ? <Icon name={name} size={18} /> : <span className="mf-admin-nav-blank" aria-hidden="true" />;
}

function Sidebar({ groups, current }: { groups: readonly SidebarGroup[]; current: SidebarGroup | undefined }) {
  const all = groups.flatMap((group) => group.items);
  return (
    <nav aria-label="Admin" className="mf-admin-nav">
      <ul className="mf-admin-nav-list">
        {groups.flatMap((group) => {
          if (group.label === undefined) {
            return group.items.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} end={exact(item, all)}>
                  <Glyph name={item.icon} />
                  <span>{item.label}</span>
                </NavLink>
              </li>
            ));
          }
          const [first] = group.items;
          if (!first) return [];
          const open = group === current;
          return [
            <li key={group.label}>
              <Link to={first.to} className="mf-admin-nav-section">
                <Glyph name={group.icon} />
                <span>{group.label}</span>
              </Link>
              {open ? (
                <ul className="mf-admin-nav-pages" aria-label={group.label}>
                  {group.items.map((item) => (
                    <li key={item.to}>
                      <NavLink to={item.to} end={exact(item, all)}>
                        {item.label}
                      </NavLink>
                    </li>
                  ))}
                </ul>
              ) : null}
            </li>,
          ];
        })}
      </ul>
    </nav>
  );
}

function Brand() {
  const site = useSite();
  return (
    <div className="mf-admin-brand">
      {site?.logo ? <img className="mf-admin-brand-mark" src={site.logo} alt="" width={26} height={26} /> : null}
      {site ? <span className="mf-admin-brand-name">{site.name}</span> : null}
      <span className="mf-admin-badge">Admin</span>
    </div>
  );
}

/** "Big Haas" → "BH"; "ann.example@…" → "AE"; "bo@…" → "B". */
export function initials(nameOrEmail: string): string {
  const name = nameOrEmail.includes("@") ? (nameOrEmail.split("@")[0] ?? "") : nameOrEmail;
  const parts = name.split(/[\s._+-]+/).filter(Boolean);
  return parts
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

/**
 * The signed-in person's card: their name, or their address until the account
 * has one, over their roles by name once the roles read is in (K4.7), by id
 * before it or without it.
 */
function Person() {
  const session = useSession();
  const named = useRoles();
  if (session.status !== "signed-in") return null;
  const { email, roles } = session.user;
  const called = session.user.name ?? email;
  return (
    <div className="mf-admin-person">
      <span className="mf-admin-avatar" aria-hidden="true">
        {initials(called)}
      </span>
      <span className="mf-admin-person-words">
        <span className="mf-admin-person-name">{called}</span>
        <span className="mf-admin-person-role">{roleWords(roles, named.data?.roles)}</span>
      </span>
      <Link to="/" className="mf-admin-person-site" aria-label="View site" title="View site">
        <Icon name="external" />
      </Link>
    </div>
  );
}

function Crumbs({ group, item, crumb }: { group: SidebarGroup | undefined; item: SidebarItem | undefined; crumb: string | undefined }) {
  const last = crumb ?? item?.label;
  const first = group?.label === undefined ? undefined : group.items[0];
  return (
    <nav aria-label="Breadcrumb" className="mf-admin-crumbs">
      <ol>
        <li>{last === undefined ? <span aria-current="page">Admin</span> : <Link to="/admin">Admin</Link>}</li>
        {group?.label !== undefined && first ? (
          <li>
            <Link to={first.to}>{group.label}</Link>
          </li>
        ) : null}
        {last === undefined ? null : (
          <li>
            <span aria-current="page">{last}</span>
          </li>
        )}
      </ol>
    </nav>
  );
}

export function AdminFrame() {
  const { adminSections } = useKernelSetup();
  const entries = useSlot("nav.admin");
  const session = useSession();
  const can = session.status === "signed-in" ? session.can : () => false;
  // Whether Trash is theirs is the server's to say: each kind of thing has its own permission to
  // delete, and its owner's. Not said yet, or not read, it isn't named.
  const trash = useApiQuery("get", "/api/kernel/admin/trash/kinds", {}, { enabled: session.status === "signed-in", staleTime: 5 * 60_000 });
  const groups = adminSidebar(entries, adminSections, can, (trash.data?.kinds.length ?? 0) > 0);
  const location = useLocation();
  const { pathname } = location;
  const { group, item } = whereIs(groups, pathname);
  const railId = useId();
  const [crumb, setCrumb] = useState<string>();
  // Shut on every move, a move back to where it was opened included (CodeRabbit
  // on #84): each move is a location of its own, so its key is new, or an
  // older one's on Back. Reset as the move is drawn, not in an effect after.
  const [menuOpen, setMenuOpen] = useState(false);
  const [drawnAt, setDrawnAt] = useState(location.key);
  if (drawnAt !== location.key) {
    setDrawnAt(location.key);
    setMenuOpen(false);
  }
  const [jumping, setJumping] = useState(false);

  useEffect(() => {
    const jump = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setJumping(true);
      }
    };
    document.addEventListener("keydown", jump);
    return () => {
      document.removeEventListener("keydown", jump);
    };
  }, []);

  return (
    <CrumbContext.Provider value={setCrumb}>
      <div className={menuOpen ? "mf-admin mf-admin-look mf-admin--menu" : "mf-admin mf-admin-look"}>
        <Skip />
        {/* A landmark of its own: it stands before the sidebar it opens, outside the page's header. */}
        <div role="region" aria-label="Top bar" className="mf-admin-phone-bar">
          <Brand />
          <button
            type="button"
            className="mf-admin-menu"
            aria-expanded={menuOpen}
            aria-controls={railId}
            onClick={() => {
              setMenuOpen(!menuOpen);
            }}
          >
            {menuOpen ? <Icon name="close" /> : null}
            Menu
          </button>
        </div>
        <aside id={railId} className="mf-admin-rail" aria-label="Admin sections">
          <Brand />
          <Sidebar groups={groups} current={group} />
          <Person />
        </aside>
        <div className="mf-admin-column">
          <header className="mf-admin-top">
            <Crumbs group={group} item={item} crumb={crumb} />
            <button
              type="button"
              className="mf-admin-jump"
              aria-keyshortcuts="Control+K Meta+K"
              onClick={() => {
                setJumping(true);
              }}
            >
              <Icon name="search" />
              <span className="mf-admin-jump-words">Search or jump to</span>
              <kbd className="mf-admin-key">Ctrl K</kbd>
            </button>
            <ColorSchemeButton className="mf-admin-icon-button mf-admin-scheme" size={18} />
            <Notices />
            <LinkButton to="/" size="small" className="mf-admin-view-site">
              View site
              <Icon name="external" />
            </LinkButton>
          </header>
          <main id="main" className="mf-admin-main">
            <Outlet />
          </main>
        </div>
        {jumping ? (
          <JumpTo
            groups={groups}
            onClose={() => {
              setJumping(false);
            }}
          />
        ) : null}
      </div>
    </CrumbContext.Provider>
  );
}
