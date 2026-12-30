// Agreements, /admin/licensing/agreements (`dev plans/contracts/licensing.md` §4):
// each one's words are a lawyer's, and nothing sells under one until it's in use.
// The list says which version every sale uses, and what the newest still needs.
import { Link } from "react-router";

import { AdminPage, Card, EmptyState, LinkButton, LoadError, Pill, Table, and, when, type Column } from "@/kernel";

import { AGREEMENTS_PAGE, NEW, TEMPLATES, TIERS, agreementName, lawyerMarks, type Agreement, type Said } from "../admin";
import { useApiQuery } from "../api";
import { PhoneLabel } from "../components/PhoneLabel";
import "../licensing.css";

export type AgreementRow = { key: string; active: Agreement | null; newest: Agreement };

/** One row an agreement: the version in use, and the newest. */
export function agreementRows(items: readonly Agreement[]): AgreementRow[] {
  const found = new Map<string, AgreementRow>();
  for (const each of items) {
    const row = found.get(each.key);
    found.set(each.key, {
      key: each.key,
      active: each.active ? each : (row?.active ?? null),
      newest: row && row.newest.version > each.version ? row.newest : each,
    });
  }
  return [...found.values()].sort((a, b) => a.key.localeCompare(b.key));
}

export function inUseOf(row: AgreementRow): Said {
  if (!row.active) return { tone: "warning", words: "Not in use" };
  return { tone: "success", words: `Version ${String(row.active.version)} in use` };
}

export function newestOf(row: AgreementRow): string {
  if (row.newest.active) return "In use";
  const version = `Version ${String(row.newest.version)}`;
  if (!row.newest.unfinished) return `${version} is ready to put in use`;
  const left = lawyerMarks(row.newest.body).length;
  return `${version} needs a lawyer in ${left === 1 ? "1 place" : `${String(left)} places`}`;
}

export default function AgreementsAdmin() {
  const listed = useApiQuery("get", TEMPLATES, {});
  const tiers = useApiQuery("get", TIERS, {});

  const columns: Column<AgreementRow>[] = [
    {
      key: "agreement",
      header: "Agreement",
      cell: (row) => (
        <Link className="mf-licensing-link" to={`${AGREEMENTS_PAGE}/${row.key}`}>
          {agreementName(row.key)}
        </Link>
      ),
    },
    {
      key: "used",
      header: "Used by",
      cell: (row) => {
        // "No license on offer" is said only once they've been read.
        const names = tiers.data?.items.filter((each) => each.active && each.template === row.key).map((each) => each.name);
        return (
          <span className="mf-licensing-cell">
            <PhoneLabel>Used by</PhoneLabel>
            {names ? (names.length > 0 ? and(names) : "No license on offer") : tiers.error ? "Not known" : "Loading…"}
          </span>
        );
      },
    },
    {
      key: "newest",
      header: "Newest",
      cell: (row) => (
        <span className="mf-licensing-cell">
          <PhoneLabel>Newest</PhoneLabel>
          {newestOf(row)}
        </span>
      ),
    },
    {
      key: "saved",
      header: "Saved",
      cell: (row) => (
        <span className="mf-licensing-cell">
          <PhoneLabel>Saved</PhoneLabel>
          {when(row.newest.created_at)}
        </span>
      ),
    },
    {
      key: "state",
      header: "Status",
      align: "end",
      cell: (row) => {
        const said = inUseOf(row);
        return (
          <span className="mf-licensing-status">
            <Pill tone={said.tone}>{said.words}</Pill>
          </span>
        );
      },
    },
  ];

  return (
    <AdminPage
      page="Agreements"
      title="Agreements"
      lead="The words every license is sold with. A lawyer writes them; nothing sells under one until it's in use."
      actions={
        <LinkButton variant="primary" icon="plus" to={`${AGREEMENTS_PAGE}/${NEW}`}>
          Add agreement
        </LinkButton>
      }
    >
      {listed.data && tiers.error && !tiers.data ? <LoadError what="The licenses that use them" error={tiers.error} onRetry={() => void tiers.refetch()} inline /> : null}
      <div className="mf-licensing-list mf-licensing-rows">
        {listed.error ? (
          <LoadError what="The agreements" error={listed.error} onRetry={() => void listed.refetch()} />
        ) : listed.data ? (
          <Card flush>
            <Table
              caption="Agreements"
              captionHidden
              columns={columns}
              rows={agreementRows(listed.data.items)}
              rowKey={(row) => row.key}
              rowHeader="agreement"
              stacks
              empty={<EmptyState title="No agreements yet">Add agreement starts the first.</EmptyState>}
            />
          </Card>
        ) : (
          <p className="mf-licensing-hint" role="status">
            Loading the agreements…
          </p>
        )}
      </div>
    </AdminPage>
  );
}
