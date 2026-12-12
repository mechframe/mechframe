/**
 * Tabs that are pages of their own (Settings' five, People's two), drawn as
 * the kit's tabs. They're links, so the current one is marked as the page,
 * Back works, and each has an address.
 */
import "./settings.css";

import { NavLink } from "react-router";

export type PageTab = {
  to: string;
  label: string;
  /** Whether a page under this address marks the tab too. */
  under?: boolean;
};

export function PageTabs({ label, tabs }: { label: string; tabs: readonly PageTab[] }) {
  return (
    <nav aria-label={label} className="mf-settings-tabs">
      <ul className="mf-tab-row">
        {tabs.map((tab) => (
          <li key={tab.to}>
            <NavLink to={tab.to} end={!tab.under} className="mf-tab mf-tab-link">
              {tab.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}
