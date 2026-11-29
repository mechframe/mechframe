// A member's page, /collective/:slug (`dev plans/contracts/roster.md` §2; VM
// Website's Artist board): the crumbs, the photo, the badge, the name, what they
// do, their bio, "Book {name}" while the settings have a booking link, their
// links, their work in tabs (one a kind, named by the settings, with the kit's
// tabs and their arrow keys; a tab only with something live in it), and "Also in
// the collective". An old slug moves on to the new one. The words are the
// server copy's own.
import { useState } from "react";
import { Link, Navigate, useParams } from "react-router";

import { ApiProblem, LoadError, NotFound, Pill, Seo, Tabs, buttonClass, useSite } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { COLLECTIVE, initialsOf, isMoved, pathOf, type Member as MemberData, type WorkTab } from "../api";
import { MemberChip } from "../components/MemberChip";
import { useCollectivePage, useMember, useMembers } from "../reads";
import "../roster.css";

function Booking({ link, name }: { link: string; name: string }) {
  const words = `Book ${name}`;
  return link.startsWith("/") ? (
    <Link to={link} className={buttonClass({ variant: "primary" })}>
      {words}
    </Link>
  ) : (
    <a href={link} className={buttonClass({ variant: "primary" })} rel="noreferrer">
      {words}
    </a>
  );
}

function TabPanel({ tab }: { tab: WorkTab }) {
  return (
    <ul className="mf-roster-tab-list">
      {tab.items.map((each) => (
        <li key={`${each.type}:${each.id}`}>
          {each.path ? (
            <Link to={each.path} className="mf-roster-work-card">
              {each.image ? <img src={each.image} alt="" className="mf-roster-work-card-image" /> : <span className="mf-roster-work-card-image" aria-hidden="true" />}
              <span className="mf-roster-work-card-words">
                <span className="mf-roster-work-card-title">{each.title}</span>
                {each.line ? <span className="mf-roster-work-card-line">{each.line}</span> : null}
              </span>
            </Link>
          ) : (
            <span className="mf-roster-work-card">{each.title}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

function Page({ member, others, booking, heading }: { member: MemberData; others: readonly { id: string; name: string; photo: MemberData["photo"]; path: string }[]; booking: string; heading: string }) {
  const paragraphs = member.bio.split(/\n{2,}/).filter((each) => each.trim());
  return (
    <div className="mf-roster mf-roster-member">
      <nav aria-label="Breadcrumb" className="mf-roster-crumbs">
        <Link to={COLLECTIVE}>{heading}</Link>
        <span aria-hidden="true"> / </span>
        <span aria-current="page">{member.name}</span>
      </nav>
      <div className="mf-roster-hero">
        <div className="mf-roster-hero-photo">
          {member.photo ? (
            <Picture image={member.photo} sizes="(min-width: 60rem) 40vw, 100vw" loading="eager" />
          ) : (
            <span className="mf-roster-card-plain" aria-hidden="true">
              {initialsOf(member.name)}
            </span>
          )}
        </div>
        <div className="mf-roster-hero-words">
          {member.badge ? (
            <span>
              <Pill tone="info">{member.badge}</Pill>
            </span>
          ) : null}
          <h1>{member.name}</h1>
          {member.line ? <p className="mf-roster-hero-line">{member.line}</p> : null}
          {paragraphs.map((each, index) => (
            <p key={index} className="mf-roster-hero-bio">
              {each}
            </p>
          ))}
          {booking ? (
            <div className="mf-roster-hero-actions">
              <Booking link={booking} name={member.name} />
            </div>
          ) : null}
          {member.links.length ? (
            <ul className="mf-roster-links-list" aria-label={`${member.name} elsewhere`}>
              {member.links.map((each) => (
                <li key={each.url}>
                  <a href={each.url} rel="noreferrer me">
                    {each.service}
                  </a>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>
      {member.tabs.length ? (
        <section aria-label="Work" className="mf-roster-work-tabs">
          <Tabs label={`${member.name}'s work`} tabs={member.tabs.map((tab, index) => ({ id: String(index), label: tab.label, panel: <TabPanel tab={tab} /> }))} />
        </section>
      ) : null}
      {others.length ? (
        <section aria-labelledby="mf-roster-also" className="mf-roster-also">
          <h2 id="mf-roster-also">Also in the collective</h2>
          <ul className="mf-roster-chips-list">
            {others.map((each) => (
              <li key={each.id}>
                <MemberChip member={each} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

export default function Member() {
  const site = useSite();
  const slug = useParams().slug ?? "";
  const found = useMember(slug);
  const members = useMembers();
  const page = useCollectivePage();
  // The others fill in when their list comes: only the member and the words hold the page (cubic on #177).
  const settled = !found.isPending && !page.isPending;
  const [drawn, setDrawn] = useState(settled);
  if (settled && !drawn) setDrawn(true);

  if (found.error instanceof ApiProblem && found.error.status === 404) return <NotFound />;
  if (found.data && isMoved(found.data)) return <Navigate to={found.data.moved_to} replace />;
  if (!drawn) return null;
  if (found.error) return <LoadError what="The member's page" error={found.error} onRetry={() => void found.refetch()} />;
  if (!found.data) return null; // another member's, on its way

  const member = found.data;
  const others = (members.data?.items ?? []).filter((each) => each.id !== member.id);
  const description = member.bio.replace(/\s+/g, " ").trim().slice(0, 160) || member.line || `${member.name}'s page.`;
  return (
    <>
      <Seo title={site ? `${member.name} · ${site.name}` : member.name} description={description} path={pathOf(member.slug)} />
      <Page member={member} others={others} booking={page.data?.booking_link ?? ""} heading={page.data?.title ?? "Members"} />
      {page.error ? <LoadError what="The page's words" error={page.error} onRetry={() => void page.refetch()} /> : null}
    </>
  );
}
