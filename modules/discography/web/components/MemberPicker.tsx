// Find a member to link a credited name to (0.1.8,
// `dev plans/contracts/discography-link-it.md` §2): a search of the site's
// members through item references (hook 11), hidden ones too, a page at a time,
// each a radio with its picture or initials, name and line.
import { useInfiniteQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { Button, Field, Input, LoadError } from "@/kernel";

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

export function MemberPicker({ value, onPick }: MemberPickerProps) {
  const group = useId();
  const [q, setQ] = useState("");
  const query = q.trim() ? { q: q.trim() } : {};
  const found = useInfiniteQuery({
    queryKey: ["get", MEMBERS, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(MEMBERS, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without its members.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const items = found.data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <div className="mf-music-stack">
      <Field label="Find a member">
        <Input
          type="search"
          value={q}
          maxLength={200}
          onChange={(event) => {
            setQ(event.target.value);
          }}
          onKeyDown={(event) => {
            // Enter searches nothing more, and never saves the name half-chosen.
            if (event.key === "Enter") event.preventDefault();
          }}
        />
      </Field>
      {found.error && !found.data ? (
        <LoadError what="The members" error={found.error} onRetry={() => void found.refetch()} inline />
      ) : items.length ? (
        <fieldset className="mf-music-group">
          <legend className="mf-visually-hidden">Members</legend>
          <ul className="mf-music-list">
            {items.map((each) => (
              <li key={each.id}>
                <label className="mf-music-member">
                  <input
                    type="radio"
                    name={group}
                    value={each.id}
                    checked={value === each.id}
                    onChange={() => {
                      onPick(each);
                    }}
                  />
                  {each.image ? (
                    <img src={each.image} alt="" className="mf-music-member-image" />
                  ) : (
                    <span className="mf-music-member-image" aria-hidden="true">
                      {initials(each.name)}
                    </span>
                  )}
                  <span className="mf-music-member-words">
                    <span>{each.name}</span>
                    {each.line ? <span className="mf-music-sub">{each.line}</span> : null}
                    {each.shown ? null : <span className="mf-music-sub">Hidden</span>}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      ) : found.data && !found.hasNextPage ? (
        <p className="mf-music-hint">{q.trim() ? "No member matches that." : "The site has no members yet."}</p>
      ) : null}
      {found.isFetchNextPageError ? (
        <LoadError what="The next members" error={found.error} onRetry={() => void found.fetchNextPage()} inline />
      ) : found.error && found.data ? (
        <LoadError what="The members" error={found.error} onRetry={() => void found.refetch()} inline />
      ) : found.hasNextPage ? (
        <div>
          <Button type="button" size="small" disabled={found.isFetchingNextPage} onClick={() => void found.fetchNextPage()}>
            Load more
          </Button>
        </div>
      ) : null}
    </div>
  );
}
