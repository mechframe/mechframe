// Content › Swap picker, /admin/swap-picker (`dev plans/contracts/
// swap-picker.md` §2): every place the site's code names for a picker, each
// with how it stands and what it still needs.
import { AdminPage, LinkButton, LoadError, Pill, Table, useSession, type Column } from "@/kernel";

import { LIST, MANAGE, editorPath, useApiQuery, type PickerPlace } from "../api";
import { lackWords } from "../editing";
import "../swap.css";

function standing({ picker, where }: PickerPlace): string {
  if (where === null) return "No page of the site has this place any more. Take it down, then delete it.";
  if (!picker) return "Nothing here yet.";
  if (picker.needs_look) return "Something in it has changed since it was last approved.";
  if (picker.status === "published") return "On the site.";
  const lacks = lackWords(picker);
  return lacks.length ? (lacks.length === 1 ? (lacks[0] ?? "") : `${lacks[0] ?? ""} And ${String(lacks.length - 1)} more.`) : "Ready to go on the site.";
}

function StatusPill({ picker }: PickerPlace) {
  if (!picker) return <Pill tone="neutral">Not set up</Pill>;
  if (picker.needs_look) return <Pill tone="warning">Look again</Pill>;
  return picker.status === "published" ? <Pill tone="success">Live</Pill> : <Pill tone="neutral">Draft</Pill>;
}

function columns(manages: boolean): readonly Column<PickerPlace>[] {
  return [
    {
      key: "place",
      header: "Place",
      cell: (row) => (
        <span className="mf-swap-row-words">
          <span className="mf-swap-strong">{row.name}</span>
          {row.where ? <span className="mf-swap-hint">{`On ${row.where}`}</span> : null}
        </span>
      ),
    },
    { key: "status", header: "Status", cell: (row) => <StatusPill {...row} /> },
    { key: "standing", header: "How it stands", cell: standing },
    {
      key: "open",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (row) =>
        row.picker || manages ? (
          <LinkButton size="small" to={editorPath(row.place)} aria-label={`${row.picker ? "Open" : "Set up"} ${row.name}`}>
            {row.picker ? "Open" : "Set up"}
          </LinkButton>
        ) : null,
    },
  ];
}

export default function AdminPickers() {
  const session = useSession();
  const manages = session.status === "signed-in" && session.can(MANAGE);
  const pickers = useApiQuery("get", LIST);
  return (
    <AdminPage page="Swap picker" title="Swap picker" lead="Sections where a visitor picks one of a few choices, and its picture, words and allergen line change with it. The site's code says where each one goes.">
      <div className="mf-swap-admin">
        {pickers.error ? (
          <LoadError what="The pickers" error={pickers.error} onRetry={() => void pickers.refetch()} />
        ) : pickers.data ? (
          <Table
            caption="Places for a picker"
            captionHidden
            columns={columns(manages)}
            rows={pickers.data.places}
            rowKey={(row) => row.place}
            rowHeader="place"
            stacks
            empty="No page of the site has a place for a picker yet. Its code names each one."
          />
        ) : null}
      </div>
    </AdminPage>
  );
}
