// The Collective page, /collective (`dev plans/contracts/roster.md` §2; VM
// Website's Collective board, its top and Members): the settings' title and
// lead, a filter by discipline while any discipline has a shown member (each a
// link, `?discipline=`, so a filter is an address), and a card per shown member
// in staff's order. The words are the server copy's own, so a crawler reads what
// a person sees. How the filter looks is VM Website's to draw (the owner,
// 2026-11-29); this is the plain row until its board says otherwise.
import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import { ApiProblem, LoadError, NotFound, Seo, useSite } from "@/kernel";

import { COLLECTIVE } from "../api";
import { MemberCardView } from "../components/MemberCardView";
import { useCollectivePage, useDisciplines, useMembers } from "../reads";
import "../roster.css";

export default function Collective() {
  const site = useSite();
  const [search] = useSearchParams();
  const discipline = search.get("discipline") ?? "";
  const page = useCollectivePage();
  const disciplines = useDisciplines();
  const members = useMembers({ discipline });
  // A first load holds back until the members, the filter and the words answer,
  // so <main> stays empty and the footer comes with the page (decision 0066).
  const settled = !members.isPending && !disciplines.isPending && !page.isPending;
  const [drawn, setDrawn] = useState(settled);
  if (settled && !drawn) setDrawn(true);

  // A discipline that isn't one is not found, a hand-typed one that isn't even a slug too (cubic on #177).
  if (members.error instanceof ApiProblem && (members.error.code === "roster.discipline_not_found" || (discipline !== "" && members.error.code === "kernel.invalid_request"))) return <NotFound />;
  if (!drawn) return null;

  const title = page.data?.title ?? "Members";
  const lead = page.data?.lead ?? "";
  const chips = disciplines.data?.items ?? [];
  const cards = members.data?.items ?? [];
  const named = chips.find((each) => each.slug === discipline);

  return (
    <div className="mf-roster">
      <Seo
        title={site ? `${named ? `${named.label} · ` : ""}${title} · ${site.name}` : title}
        description={lead || `The members of ${site?.name ?? "the site"}.`}
        path={COLLECTIVE}
      />
      <h1>{title}</h1>
      {lead ? <p className="mf-roster-lead">{lead}</p> : null}
      {chips.length ? (
        <nav className="mf-roster-filter" aria-label="Show">
          <Link to={COLLECTIVE} className="mf-roster-filter-chip" aria-current={discipline === "" ? "page" : undefined}>
            All
          </Link>
          {chips.map((each) => (
            <Link key={each.slug} to={`${COLLECTIVE}?discipline=${each.slug}`} className="mf-roster-filter-chip" aria-current={discipline === each.slug ? "page" : undefined}>
              {each.label}
            </Link>
          ))}
        </nav>
      ) : null}
      {disciplines.error ? <LoadError what="The disciplines" error={disciplines.error} onRetry={() => void disciplines.refetch()} /> : null}
      {page.error ? <LoadError what="The page's words" error={page.error} onRetry={() => void page.refetch()} /> : null}
      {members.error ? (
        <LoadError what="The members" error={members.error} onRetry={() => void members.refetch()} />
      ) : cards.length ? (
        <section aria-labelledby="mf-roster-members">
          <h2 id="mf-roster-members" className="mf-visually-hidden">
            Members
          </h2>
          <ul className="mf-roster-cards">
            {cards.map((card) => (
              <li key={card.id}>
                <MemberCardView member={card} />
              </li>
            ))}
          </ul>
        </section>
      ) : members.isPending ? null : (
        <p className="mf-roster-empty">Nothing here yet.</p>
      )}
    </div>
  );
}
