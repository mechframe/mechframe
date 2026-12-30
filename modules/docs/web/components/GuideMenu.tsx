// The side of every guide: the search box, and the menu, which waits behind "All
// docs pages" on a phone. While someone searches, what's found takes the menu's
// place. A folder's guides show under it while the reader is on one of them.
import { useId, useState, type SyntheticEvent } from "react";
import { Link, useNavigate } from "react-router";

import type { MenuPage, MenuSection } from "../api";
import { useGuideSearch, type GuideSearch } from "../reads";

export type GuideMenuProps = {
  sections: readonly MenuSection[];
  /** The guide being read: /docs/install. */
  here: string;
};

export function GuideMenu({ sections, here }: GuideMenuProps) {
  const field = useId();
  const navigate = useNavigate();
  const [words, setWords] = useState("");
  const search = useGuideSearch(words, sections);
  const { found } = search;
  const asked = words.trim();
  const clear = () => {
    setWords("");
  };
  const first = (event: SyntheticEvent) => {
    event.preventDefault();
    const best = found[0];
    if (!best) return;
    clear();
    void navigate(best.path);
  };
  return (
    <div className="mf-docs-side">
      <form role="search" onSubmit={first}>
        <label htmlFor={field}>Search the docs</label>
        <input
          id={field}
          type="search"
          value={words}
          autoComplete="off"
          onChange={(event) => {
            setWords(event.target.value);
          }}
          onKeyDown={(event) => {
            if (event.key === "Escape") clear();
          }}
        />
      </form>
      <p className={asked ? "mf-docs-count" : "mf-visually-hidden"} role="status">
        {asked ? counted(search) : ""}
      </p>
      {asked ? (
        <ul className="mf-docs-found">
          {found.map((guide) => (
            <li key={guide.path}>
              <Link to={guide.path} onClick={clear}>
                <span className="mf-docs-found-title">{guide.title}</span>
                {guide.snippet ? <span className="mf-docs-found-words">{guide.snippet}</span> : null}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <>
          {/* A new one for each guide, so it closes as the reader moves. */}
          <details key={here} className="mf-docs-all">
            <summary>All docs pages</summary>
            <nav aria-label="Docs">
              <Sections sections={sections} here={here} />
            </nav>
          </details>
          <nav aria-label="Docs" className="mf-docs-menu">
            <Sections sections={sections} here={here} />
          </nav>
        </>
      )}
    </div>
  );
}

function counted({ found, searching, failed, more }: GuideSearch): string {
  const count = found.length;
  if (count === 0) {
    if (searching) return "Searching…";
    return failed ? "That search didn't go through. Try again in a moment." : "No guide says that.";
  }
  if (more) return `The first ${String(count)} guides. Add a word to narrow it down.`;
  return count === 1 ? "1 guide" : `${String(count)} guides`;
}

function Sections({ sections, here }: GuideMenuProps) {
  return sections.map((section) => (
    <section key={section.title}>
      <span className="mf-docs-section">{section.title}</span>
      <ul>
        {section.pages.map((page) => (
          <Entry key={page.path} page={page} here={here} />
        ))}
      </ul>
    </section>
  ));
}

function Entry({ page, here }: { page: MenuPage; here: string }) {
  const open = page.path === here || page.pages.some((each) => each.path === here);
  return (
    <li>
      <MenuLink to={page.path} title={page.title} here={here} />
      {open && page.pages.length > 0 ? (
        <ul>
          {page.pages.map((each) => (
            <li key={each.path}>
              <MenuLink to={each.path} title={each.title} here={here} />
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

function MenuLink({ to, title, here }: { to: string; title: string; here: string }) {
  return (
    <Link to={to} aria-current={to === here ? "page" : undefined}>
      {title}
    </Link>
  );
}
