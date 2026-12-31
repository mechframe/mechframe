// One row of a player's list (VM Website `AdminPlayers.dc.html`, `placement`): the
// grip and Move up and Move down (the kit's `SortList`, decision 0156); the picture (an item's
// cover or a video's poster, or YouTube's mark for a link: nothing loads from
// YouTube here); the title and its line; the kind of a link, or of an item in a
// player with kinds; the dates, which open the dates dialog; the pill; and Remove.
import { Button, Icon, Pill, Select, type SortRow } from "@/kernel";

import { PILLS, datesWords, titleOf, wide, type Kind, type Row, type State } from "../api";

export type PlacementRowProps = {
  row: Row;
  state: State;
  /** Its grip, and Move up and Move down. */
  sort: SortRow;
  kinds: readonly Kind[];
  /** The type's label, for an item whose module is off. */
  typeLabel: string;
  onRemove: () => void;
  onDates: () => void;
  onKind: (kind: string | null) => void;
  /** While a save is on its way: nothing changes until it answers (Codex on #157). */
  disabled?: boolean;
};

/** The words under a row's title. */
function lineOf(row: Row, typeLabel: string): string {
  if (row.ref) return row.ref.line;
  if (row.link) return `youtu.be/${row.link.video_id}`;
  if (row.removed) return "Its page is gone. Saving leaves it out.";
  return `${typeLabel} are switched off on the site. Saving keeps it.`;
}

export function PlacementRow({ row, state, sort, kinds, typeLabel, onRemove, onDates, onKind, disabled = false }: PlacementRowProps) {
  const title = titleOf(row);
  const pill = PILLS[state];
  const video = row.item ? wide(row.item.type) : false;
  // A link's kind always shows; an item's where its player has kinds and it's there to be shown.
  const kinded = Boolean(row.link) || (Boolean(row.ref) && kinds.length > 0);
  return (
    <>
      {sort.grip}
      {sort.steps}
      {row.link ? (
        <span className="mf-featured-mark" role="img" aria-label="YouTube">
          <Icon name="play" />
        </span>
      ) : row.ref?.image ? (
        <img className={video ? "mf-featured-cover mf-featured-cover--wide" : "mf-featured-cover"} src={row.ref.image} alt="" width={video ? 78 : 44} height={44} loading="lazy" />
      ) : (
        <span className={video ? "mf-featured-cover mf-featured-cover--wide mf-featured-cover--none" : "mf-featured-cover mf-featured-cover--none"} aria-hidden="true">
          <Icon name={video ? "play" : "music"} />
        </span>
      )}
      <span className="mf-featured-words">
        <span className="mf-featured-title">{title}</span>
        <span className="mf-featured-line">{lineOf(row, typeLabel)}</span>
      </span>
      {kinded ? (
        <Select
          className="mf-featured-kind"
          aria-label={`Kind of ${title}`}
          value={(row.link ? row.link.kind : row.kind) ?? ""}
          disabled={disabled}
          onChange={(event) => {
            onKind(event.target.value || null);
          }}
        >
          <option value="">No kind</option>
          {kinds.map((each) => (
            <option key={each.key} value={each.key}>
              {each.label}
            </option>
          ))}
        </Select>
      ) : null}
      <Button size="small" icon="calendar" className="mf-featured-dates" aria-label={`Dates of ${title}: ${datesWords(row.starts_at, row.ends_at)}`} onClick={onDates} disabled={disabled || row.removed}>
        {datesWords(row.starts_at, row.ends_at)}
      </Button>
      <Pill tone={pill.tone}>{pill.label}</Pill>
      <Button size="small" icon="close" aria-label={`Remove ${title}`} onClick={onRemove} disabled={disabled} />
    </>
  );
}
