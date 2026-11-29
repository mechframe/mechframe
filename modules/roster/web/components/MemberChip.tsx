// A member as a chip (the Artist board's "Also in the collective"): their photo,
// or their initials while they have none, and their name, a link to their page.
// A site's own homepage ring or credits may draw it (`public.ts`).
import { Link } from "react-router";

import { Picture } from "@/modules/media/public";

import { initialsOf, type MemberCard } from "../api";
import "../roster.css";

export type MemberChipProps = { member: Pick<MemberCard, "name" | "photo" | "path"> };

export function MemberChip({ member }: MemberChipProps) {
  return (
    <Link to={member.path} className="mf-roster-chip">
      {member.photo ? (
        <Picture image={{ ...member.photo, decorative: true }} sizes="40px" className="mf-roster-chip-photo" />
      ) : (
        <span className="mf-roster-initials" aria-hidden="true">
          {initialsOf(member.name)}
        </span>
      )}
      <span>{member.name}</span>
    </Link>
  );
}
