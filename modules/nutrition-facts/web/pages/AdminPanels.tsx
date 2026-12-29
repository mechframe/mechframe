// Content › Nutrition facts, /admin/nutrition-facts (`dev plans/contracts/
// nutrition-facts.md` §2): every panel by what it's for, each with how it
// stands and what it still needs; a search by name; and Add a panel, which
// asks what it's for.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";

import { AdminPage, Button, LinkButton, LoadError, Pill, SearchBox, Table, failureWords, useSession, useToast, type Column } from "@/kernel";

import { ABOUT, LIST, MANAGE, aboutWords, api, editorPath, missingWords, useApiQuery, type PanelChoice, type PanelSummary } from "../api";
import { PanelPicker } from "../components/PanelPicker";
import "../nutrition.css";

/** What the list says beside a panel's status. */
function standing(panel: PanelSummary): string {
  if (panel.about.state === "gone") return "What it's for was deleted.";
  if (panel.needs_look) return "It has changed since the numbers were checked.";
  if (panel.status === "published") return panel.about.state === "live" ? "On the site." : "Shows once what it's for is on the site.";
  return panel.missing.length > 0 ? `Needs ${missingWords(panel.missing)}.` : "Ready to go on the site.";
}

const COLUMNS: readonly Column<PanelSummary>[] = [
  {
    key: "about",
    header: "For",
    cell: (panel) => (
      <span className="mf-nutrition-words">
        <span className="mf-nutrition-strong">{aboutWords(panel.about)}</span>
        {panel.about.line ? <span className="mf-nutrition-hint">{panel.about.line}</span> : null}
      </span>
    ),
  },
  {
    key: "status",
    header: "Status",
    cell: (panel) =>
      panel.needs_look ? <Pill tone="warning">Check the numbers</Pill> : <Pill tone={panel.status === "published" ? "success" : "neutral"}>{panel.status === "published" ? "Live" : "Draft"}</Pill>,
  },
  { key: "standing", header: "How it stands", cell: standing },
  {
    key: "open",
    header: <span className="mf-visually-hidden">Actions</span>,
    align: "end",
    cell: (panel) => (
      <LinkButton size="small" to={editorPath(panel.id)} aria-label={`Open ${aboutWords(panel.about)}`}>
        Open
      </LinkButton>
    ),
  },
];

export default function AdminPanels() {
  const [typed, setTyped] = useState("");
  const [words, setWords] = useState("");
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const session = useSession();
  const manages = session.status === "signed-in" && session.can(MANAGE);
  const panels = useApiQuery("get", LIST, { params: { query: words ? { q: words } : {} } });
  const choices = useApiQuery("get", ABOUT, {}, { enabled: manages });
  const types = choices.data?.types ?? [];

  async function add(thing: PanelChoice) {
    setBusy(true);
    try {
      const { data } = await api.POST(LIST, { body: { about: { type: thing.type, id: thing.id } } });
      if (!data) throw new Error("The site answered without the panel.");
      void queryClient.invalidateQueries({ queryKey: ["get", LIST] });
      void queryClient.invalidateQueries({ queryKey: ["get", ABOUT] });
      void navigate(editorPath(data.id));
    } catch (error) {
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      setBusy(false);
    }
  }

  return (
    <AdminPage
      page="Nutrition facts"
      title="Nutrition facts"
      lead="What's in one serving, in the US label's format, for anything the site shows. Type numbers from a lab, a product's label or a food database: nothing here is worked out from a recipe."
      actions={
        types.length > 0 ? (
          <Button
            variant="primary"
            icon="plus"
            onClick={() => {
              setAdding(true);
            }}
          >
            Add a panel
          </Button>
        ) : null
      }
    >
      <div className="mf-nutrition-admin">
        {choices.error ? <LoadError what="What a panel can be for" error={choices.error} onRetry={() => void choices.refetch()} /> : null}
        {choices.data && types.length === 0 ? <p className="mf-nutrition-hint">There&rsquo;s nothing for a panel to be for yet: turn on a feature that shows dishes, products or something like them.</p> : null}
        <form
          role="search"
          className="mf-nutrition-search"
          onSubmit={(event) => {
            event.preventDefault();
            setWords(typed.trim());
          }}
        >
          <SearchBox
            label="Search panels"
            value={typed}
            maxLength={200}
            onChange={(event) => {
              setTyped(event.target.value);
              if (event.target.value === "") setWords("");
            }}
          />
          <Button type="submit">Search</Button>
        </form>
        {panels.error ? (
          <LoadError what="The panels" error={panels.error} onRetry={() => void panels.refetch()} />
        ) : panels.data ? (
          <Table
            caption="Nutrition panels"
            captionHidden
            columns={COLUMNS}
            rows={panels.data.items}
            rowKey={(panel) => panel.id}
            rowHeader="about"
            stacks
            empty={words ? `No panel is for anything with “${words}” in its name.` : manages ? "No panels yet. Add a panel makes the first." : "No panels yet."}
          />
        ) : null}
      </div>
      {adding ? (
        <PanelPicker
          types={types}
          busy={busy}
          onPick={(thing) => void add(thing)}
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
