// Find a member to link a credited name to (0.1.8,
// `dev plans/contracts/discography-link-it.md` §2): a search of the site's
// members through item references (hook 11), hidden ones too, each with its
// picture or initials, name and line. The kit's `ItemSearch` draws it (decision 0155).
import { ItemSearch, type ItemAsk } from "@/kernel";

import { MEMBERS, api, type MemberChoice } from "../api";

export type MemberPickerProps = {
  /** The member picked, if one is. */
  value: string | null;
  onPick: (member: MemberChoice) => void;
};

/** "J Tone" as "JT", for a member with no picture. */
function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => String.fromCodePoint(word.codePointAt(0) ?? 0))
    .join("")
    .toUpperCase();
}

async function find({ q, cursor }: ItemAsk) {
  const { data } = await api.GET(MEMBERS, { params: { query: { ...(q ? { q } : {}), ...(cursor ? { cursor } : {}) } } });
  if (!data) throw new Error("The site answered without its members.");
  return { items: data.items.map((member) => ({ id: member.id, title: member.name, line: member.line, image: member.image, live: member.shown, member })), next_cursor: data.next_cursor };
}

export function MemberPicker({ value, onPick }: MemberPickerProps) {
  return (
    <ItemSearch
      kinds={[{ type: "members", label: "Members" }]}
      queryKey={["get", MEMBERS]}
      find={find}
      taken={(each) => each.id === value}
      notLive="Hidden"
      picture={(each) =>
        each.image ? (
          <img src={each.image} alt="" className="mf-music-member-image" />
        ) : (
          <span className="mf-music-member-image" aria-hidden="true">
            {initials(each.title)}
          </span>
        )
      }
      onPick={(each) => {
        onPick(each.member);
      }}
    />
  );
}
