// A member's card on the Collective page (the Collective board's Members): the
// photo at 4 by 5, or their initials while they have none, the name, what they
// do and the badge, all one link to their page.
import { Link } from "react-router";

import { Pill } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { initialsOf, type MemberCard } from "../api";

export function MemberCardView({ member }: { member: MemberCard }) {
  return (
    <Link to={member.path} className="mf-roster-card">
      {member.photo ? (
        <Picture image={{ ...member.photo, decorative: true }} sizes="(min-width: 60rem) 300px, 100vw" className="mf-roster-card-photo" />
      ) : (
        <span className="mf-roster-card-plain" aria-hidden="true">
          {initialsOf(member.name)}
        </span>
      )}
      <span className="mf-roster-card-words">
        <span className="mf-roster-card-name">{member.name}</span>
        {member.line ? <span className="mf-roster-card-line">{member.line}</span> : null}
        {member.badge ? (
          <span className="mf-roster-card-badge">
            <Pill tone="info">{member.badge}</Pill>
          </span>
        ) : null}
      </span>
    </Link>
  );
}
