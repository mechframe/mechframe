// Content › Dishes, /admin/dishes (`dev plans/contracts/dishes.md` §2): every dish
// in the site's order, drafts too, each with its picture, how it stands and its
// home page place; put in order by dragging, by the arrow keys or by Move up and
// Move down (the kit's `SortList`, decision 0156);
// and Add a dish, which asks for its name alone.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { AdminPage, ApiProblem, Button, Card, Dialog, EmptyState, Field, Input, LinkButton, LoadError, Pill, SortList, failureWords, useSession, useToast, type SortRow } from "@/kernel";

import { CHOICES, LIST, MANAGE, ORDER, PUBLIC_LIST, api, editorPath, useApiQuery, type AdminDish } from "../api";
import { DishImage } from "../components/DishImage";
import { MAX_NAME, moved } from "../editing";
import "../dishes.css";

type RowProps = {
  dish: AdminDish;
  place: string | undefined;
  /** Whether this person sets the order. */
  orders: boolean;
  sort: SortRow;
};

function DishRow({ dish, place, orders, sort }: RowProps) {
  return (
    <>
      <span className="mf-dishes-row-dish">
        {sort.grip}
        <DishImage picture={dish.picture} />
      </span>
      <span className="mf-dishes-row-words">
        <span className="mf-dishes-row-name">{dish.name}</span>
        <span className="mf-dishes-row-state">
          <Pill tone={dish.status === "published" ? "success" : "neutral"}>{dish.status === "published" ? "Perfected" : "Draft"}</Pill>
          {place ? <span className="mf-dishes-hint">{`Home page: ${place}`}</span> : null}
        </span>
      </span>
      <span className="mf-dishes-actions">
        {sort.steps}
        <LinkButton size="small" to={editorPath(dish.id)} aria-label={`${orders ? "Edit" : "Open"} ${dish.name}`}>
          {orders ? "Edit" : "Open"}
        </LinkButton>
      </span>
    </>
  );
}

function AddDish({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | undefined>(undefined);

  function add(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!name.trim()) {
      setProblem("A dish needs a name.");
      return;
    }
    setBusy(true);
    setProblem(undefined);
    void (async () => {
      try {
        const { data } = await api.POST(LIST, { body: { name: name.trim() } });
        if (!data) throw new Error("The site answered without the dish.");
        await queryClient.invalidateQueries({ queryKey: ["get", LIST] });
        void navigate(editorPath(data.id));
      } catch (error) {
        setProblem(error instanceof ApiProblem ? error.detail : error instanceof Error ? failureWords(error) : "That didn't go through. Try again.");
        setBusy(false);
      }
    })();
  }

  // Open until the site answers: closing it wouldn't stop the add, whose dish opens once it's there.
  const close = () => {
    if (!busy) onClose();
  };
  return (
    <Dialog title="Add a dish" onClose={close}>
      <form onSubmit={add}>
        <p className="mf-dialog-lead">It starts as a draft nobody else sees. Fill it in, then it&rsquo;s marked as perfected.</p>
        <Field label="Name" error={problem}>
          <Input
            value={name}
            maxLength={MAX_NAME}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
        </Field>
        <div className="mf-dialog-actions">
          <Button disabled={busy} onClick={close}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy}>
            Add
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

export default function DishesAdmin() {
  const session = useSession();
  const manages = session.status === "signed-in" && session.can(MANAGE);
  const queryClient = useQueryClient();
  const toast = useToast();
  const listed = useApiQuery("get", LIST);
  const choices = useApiQuery("get", CHOICES);
  const [saving, setSaving] = useState(false);
  const [adding, setAdding] = useState(false);
  // The order as moved here, until the server answers.
  const [order, setOrder] = useState<AdminDish[] | null>(null);

  if (listed.error) {
    return (
      <AdminPage page="Dishes" title="Dishes">
        <LoadError what="The dishes" error={listed.error} onRetry={() => void listed.refetch()} />
      </AdminPage>
    );
  }
  if (!listed.data) return null;
  const shown = order ?? listed.data.items;
  const places = new Map((choices.data?.home ?? []).map((each) => [each.key, each.label] as const));

  function move(from: number, to: number) {
    const taken = shown[from];
    if (!taken || to < 0 || to >= shown.length || from === to) return;
    const next = moved(shown, from, to);
    setOrder(next);
    setSaving(true);
    void (async () => {
      try {
        const { data } = await api.PUT(ORDER, { body: { ids: next.map((each) => each.id) } });
        if (data) queryClient.setQueryData(["get", LIST], data);
        await queryClient.invalidateQueries({ queryKey: ["get", PUBLIC_LIST] });
        toast({ tone: "success", text: "The new order is saved." });
      } catch (error) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "The order didn't save. Try again." });
        await listed.refetch();
      } finally {
        setOrder(null);
        setSaving(false);
      }
    })();
  }

  const addButton = manages ? (
    <Button
      variant="primary"
      icon="plus"
      className="mf-dishes-add"
      onClick={() => {
        setAdding(true);
      }}
    >
      Add a dish
    </Button>
  ) : null;

  return (
    <AdminPage page="Dishes" title="Dishes" lead="A dish is a draft until it's marked as perfected. The site shows them in this order." actions={addButton}>
      <div className="mf-dishes">
        {choices.error ? <LoadError what="Where dishes stand on the home page" error={choices.error} onRetry={() => void choices.refetch()} /> : null}
        {shown.length ? (
          <Card flush>
            <SortList
              label="Dishes, in order"
              items={shown}
              idOf={(dish) => dish.id}
              nameOf={(dish) => dish.name}
              onMove={move}
              movable={manages}
              still={saving}
              rowClassName={() => "mf-dishes-row"}
            >
              {(dish, sort) => <DishRow dish={dish} place={dish.home ? places.get(dish.home) : undefined} orders={manages} sort={sort} />}
            </SortList>
          </Card>
        ) : (
          <EmptyState title="No dishes yet">{manages ? "Add the first one: it only needs a name to start." : "Someone who edits dishes adds the first."}</EmptyState>
        )}
        {adding ? (
          <AddDish
            onClose={() => {
              setAdding(false);
            }}
          />
        ) : null}
      </div>
    </AdminPage>
  );
}
