// License types, /admin/licensing/tiers (`dev plans/contracts/licensing.md` §4): what
// each license costs, the files it comes with, its agreement and whether it's on
// offer. Each opens in a dialog; a save is its next version, and what the last one
// sold keeps its terms. Taking one off offer asks first.
import { useQueryClient } from "@tanstack/react-query";
import { useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Button,
  Card,
  Dialog,
  EmptyState,
  Field,
  Input,
  LoadError,
  Pill,
  Select,
  Switch,
  Table,
  UnsavedDialog,
  failureWords,
  useToast,
  useUnsavedGuard,
  type Column,
} from "@/kernel";

import { AGREEMENTS_PAGE, STORE, TEMPLATES, TIER, TIERS, agreementName, amountFrom, amountText, badPrice, fileWord, filesOf, keyFrom, priceLike, priceOf, type LicenseFormat, type Tier } from "../admin";
import { api, useApiQuery } from "../api";
import { PhoneLabel } from "../components/PhoneLabel";
import { StoreNotes } from "../components/StoreNotes";
import { MAX_AMOUNT } from "../editing";
import { useOwnMove, useTurns } from "../saves";
import "../licensing.css";

const FORMATS: readonly LicenseFormat[] = ["wav", "stems", "mp3"];
const MAX_TIER_NAME = 60;

type Form = { name: string; price: string; per_work: boolean; files: LicenseFormat[]; exclusive: boolean; buyer_share: string; template: string; position: string };
type Wrong = Partial<Record<keyof Form, string>>;

export function tierForm(tier: Tier | null, position: number, currency: string): Form {
  if (!tier) return { name: "", price: "", per_work: false, files: ["wav"], exclusive: false, buyer_share: "50", template: "", position: String(position) };
  return {
    name: tier.name,
    price: amountText(tier.price, currency),
    per_work: tier.per_work,
    files: [...tier.files],
    exclusive: tier.exclusive,
    buyer_share: String(tier.buyer_share),
    template: tier.template,
    position: String(tier.position),
  };
}

const whole = (text: string) => /^\d{1,3}$/.test(text.trim()) && Number(text) <= 100;

/** What's wrong with a license before it's sent; `taken` holds the keys others have. */
export function tierProblems(form: Form, isNew: boolean, taken: ReadonlySet<string>, currency: string): Wrong {
  const wrong: Wrong = {};
  const key = keyFrom(form.name);
  if (!form.name.trim()) wrong.name = "A license needs a name.";
  else if (isNew && !key) wrong.name = "Its name needs a letter from A to Z.";
  else if (isNew && taken.has(key)) wrong.name = "There's a license with that name already. Edit that one, or pick another name.";
  const amount = amountFrom(form.price, currency);
  if (amount === null || amount < 1 || amount > MAX_AMOUNT) wrong.price = badPrice(currency);
  if (form.files.length === 0) wrong.files = "It comes with one file at least.";
  if (!whole(form.buyer_share)) wrong.buyer_share = "A whole number from 0 to 100.";
  if (!whole(form.position)) wrong.position = "A whole number from 0 to 100.";
  if (!form.template) wrong.template = "Pick the agreement it's sold under.";
  return wrong;
}

/** Whether the form says anything its version doesn't. */
function unsaved({ base, form }: { base: { form: Form }; form: Form }): boolean {
  return JSON.stringify(form) !== JSON.stringify(base.form);
}

function TierDialog({ tier, tiers, agreements, currency, onClose }: { tier: Tier | null; tiers: readonly Tier[]; agreements: readonly string[]; currency: string; onClose: () => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  // The version a save follows, and the form as that version has it.
  const [base, setBase] = useState(() => ({ tier, form: tierForm(tier, tiers.length, currency) }));
  const [form, setForm] = useState<Form>(base.form);
  // As they stand now, for a save that starts, or is answered, after this was drawn.
  const typed = useRef({ base, form });
  const inTurn = useTurns();
  useLayoutEffect(() => {
    typed.current = { base, form };
  });
  const box = useRef<HTMLFormElement>(null);
  const [wrong, setWrong] = useState<Wrong>({});
  const [refused, setRefused] = useState("");
  const [busy, setBusy] = useState(false);

  function set<K extends keyof Form>(field: K, value: Form[K]) {
    setForm((now) => ({ ...now, [field]: value }));
  }

  /** The version to go on from and the form over it: at once for a save that waits its turn, and in the next drawing. */
  function stand(tierNow: Tier, form_: Form | null) {
    const now = { tier: tierNow, form: tierForm(tierNow, tierNow.position, currency) };
    typed.current = { base: now, form: form_ ?? now.form };
    setBase(typed.current.base);
    setForm(typed.current.form);
  }

  /** What's typed, saved as the license's next version; it throws why it wasn't, in words. */
  async function put(): Promise<void> {
    const { base, form } = typed.current;
    const found = tierProblems(form, base.tier === null, new Set(tiers.map((each) => each.key)), currency);
    setWrong(found);
    if (Object.keys(found).length > 0) throw new Error("Some fields need fixing first: they're marked.");
    const key = base.tier?.key ?? keyFrom(form.name);
    const offered = `${form.name.trim()} is on offer.`;
    setBusy(true);
    setRefused("");
    try {
      const { data } = await api.PUT(TIER, {
        params: { path: { key } },
        body: {
          version: base.tier?.version ?? 0,
          name: form.name.trim(),
          price: amountFrom(form.price, currency) ?? 0,
          per_work: form.per_work,
          files: form.files,
          exclusive: form.exclusive,
          buyer_share: Number(form.buyer_share),
          template: form.template,
          position: Number(form.position),
        },
      });
      if (!data) throw new Error("The site answered without the license.");
      // Changed while the save was on its way: what's typed stays, for the next version.
      stand(data, typed.current.form === form ? null : typed.current.form);
      await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", TIERS] }), queryClient.invalidateQueries({ queryKey: ["get", STORE] })]);
      toast({ tone: "success", text: box.current && unsaved(typed.current) ? `${offered} Save again to keep what you've changed since.` : offered });
    } catch (error) {
      let why = error instanceof Error ? failureWords(error) : "That didn't go through. Try again.";
      if (error instanceof ApiProblem && error.code === "licensing.changed") {
        const { data } = await api.GET(TIERS).catch(() => ({ data: undefined }));
        const theirs = data?.items.find((each) => each.key === key);
        if (data && theirs) {
          queryClient.setQueryData(["get", TIERS, {}], data);
          stand(theirs, typed.current.form);
          why = `Someone saved this license since you opened it: it's ${theirs.name} now, ${priceOf(theirs, currency)}, with ${filesOf(theirs.files)}. Save again to replace that with what's here.`;
        }
      } else if (error instanceof ApiProblem) {
        const said = Object.fromEntries(Object.entries(error.errors).map(([field, words]) => [field, words[0]])) as Wrong;
        setWrong(said);
      }
      setRefused(why);
      throw new Error(why, { cause: error });
    } finally {
      setBusy(false);
    }
  }

  const guard = useUnsavedGuard(unsaved({ base, form }), async () => {
    try {
      // The save before this one may have sent it all.
      await inTurn(async () => (unsaved(typed.current) ? put() : undefined));
      return null;
    } catch (error) {
      return error instanceof Error ? error.message : "";
    }
  });
  const own = useOwnMove(guard);

  async function save() {
    try {
      await inTurn(put);
    } catch {
      return; // said in the dialog
    }
    if (!unsaved(typed.current) && own.free()) onClose();
  }

  return (
    <>
      <Dialog title={tier ? `Edit ${tier.name}` : "Add a license"} onClose={onClose}>
        <form
          ref={box}
          className="mf-licensing-stack"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <p className="mf-dialog-lead">Licenses already sold keep the terms they were sold with.</p>
          {refused ? (
            <p className="mf-field-error" role="alert">
              {refused}
            </p>
          ) : null}
          <Field label="Name" error={wrong.name}>
            <Input
              value={form.name}
              maxLength={MAX_TIER_NAME}
              onChange={(event) => {
                set("name", event.target.value);
              }}
            />
          </Field>
          <Switch
            label="Each beat sets its own price"
            hint="The price below is then the least a beat can ask."
            checked={form.per_work}
            onChange={(on) => {
              set("per_work", on);
            }}
          />
          <Field label={form.per_work ? "Lowest price" : "Price"} hint={`In ${currency.toUpperCase()}, such as ${priceLike(currency)}.`} error={wrong.price}>
            <Input
              value={form.price}
              inputMode="decimal"
              maxLength={12}
              onChange={(event) => {
                set("price", event.target.value);
              }}
            />
          </Field>
          <fieldset className="mf-licensing-set">
            <legend className="mf-licensing-strong mf-licensing-set-name">Files it comes with</legend>
            {wrong.files ? <p className="mf-field-error">{wrong.files}</p> : null}
            <div className="mf-licensing-checks">
              {FORMATS.map((format) => (
                <label key={format} className="mf-licensing-check">
                  <input
                    type="checkbox"
                    checked={form.files.includes(format)}
                    onChange={(event) => {
                      const on = event.target.checked;
                      set("files", FORMATS.filter((each) => (each === format ? on : form.files.includes(each))));
                    }}
                  />
                  {format === "stems" ? "Stems" : fileWord(format)}
                </label>
              ))}
            </div>
          </fieldset>
          <Switch
            label="Exclusive"
            hint="Sold once: the beat then comes off sale for everyone else."
            checked={form.exclusive}
            onChange={(on) => {
              set("exclusive", on);
            }}
          />
          <Field label="Buyer's share of the writing, %" hint="Printed in the agreement; the beat's makers share the rest." error={wrong.buyer_share}>
            <Input
              value={form.buyer_share}
              inputMode="numeric"
              maxLength={3}
              onChange={(event) => {
                set("buyer_share", event.target.value);
              }}
            />
          </Field>
          <Field label="Agreement" error={wrong.template}>
            <Select
              value={form.template}
              onChange={(event) => {
                set("template", event.target.value);
              }}
            >
              <option value="">Pick one</option>
              {agreements.map((key) => (
                <option key={key} value={key}>
                  {agreementName(key)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Place in the list" hint="The lowest number comes first." error={wrong.position}>
            <Input
              value={form.position}
              inputMode="numeric"
              maxLength={3}
              onChange={(event) => {
                set("position", event.target.value);
              }}
            />
          </Field>
          <div className="mf-dialog-actions">
            <Button onClick={onClose}>Cancel</Button>
            <Button type="submit" variant="primary" disabled={busy}>
              {tier && !tier.active ? "Save and offer it again" : "Save"}
            </Button>
          </div>
        </form>
      </Dialog>
      <UnsavedDialog guard={own.guard} what="This license" />
    </>
  );
}

export default function TiersAdmin() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const listed = useApiQuery("get", TIERS, {});
  const agreements = useApiQuery("get", TEMPLATES, {});
  const store = useApiQuery("get", STORE, {});
  // With the currency it was opened in, which its price is typed in.
  const [open, setOpen] = useState<{ tier: Tier | null; currency: string } | null>(null);
  const [retiring, setRetiring] = useState<Tier | null>(null);
  const [busy, setBusy] = useState(false);
  // Until it's read, no price is drawn or asked for: nobody could say what 500 is.
  const currency = store.data?.currency;
  const rows = [...(listed.data?.items ?? [])].sort((a, b) => Number(b.active) - Number(a.active) || a.position - b.position);
  const keys = [...new Set((agreements.data?.items ?? []).map((each) => each.key))];
  const inUse = new Set((agreements.data?.items ?? []).filter((each) => each.active).map((each) => each.key));

  async function retire(tier: Tier) {
    setBusy(true);
    try {
      await api.DELETE(TIER, { params: { path: { key: tier.key } } });
      toast({ tone: "success", text: `${tier.name} is off offer.` });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
    } finally {
      setBusy(false);
      setRetiring((now) => (now === tier ? null : now));
      await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", TIERS] }), queryClient.invalidateQueries({ queryKey: ["get", STORE] })]);
    }
  }

  const columns: Column<Tier>[] = [
    {
      key: "license",
      header: "License",
      cell: (row) => (
        <span className="mf-licensing-words">
          <span className="mf-licensing-strong">{row.name}</span>
          {row.exclusive ? <span className="mf-licensing-quiet">Exclusive, sold once</span> : null}
        </span>
      ),
    },
    { key: "price", header: "Price", cell: (row) => <span className="mf-licensing-cell">{currency ? priceOf(row, currency) : null}</span> },
    {
      key: "files",
      header: "Files",
      cell: (row) => (
        <span className="mf-licensing-cell">
          <PhoneLabel>Files</PhoneLabel>
          {filesOf(row.files)}
        </span>
      ),
    },
    {
      key: "agreement",
      header: "Agreement",
      cell: (row) => (
        <span className="mf-licensing-words">
          <span>
            <PhoneLabel>Agreement</PhoneLabel>
            <Link className="mf-licensing-link" to={`${AGREEMENTS_PAGE}/${row.template}`}>
              {agreementName(row.template)}
            </Link>
          </span>
          {agreements.data && !inUse.has(row.template) ? <span className="mf-licensing-quiet">Not in use yet</span> : null}
        </span>
      ),
    },
    {
      key: "state",
      header: "Status",
      cell: (row) => (
        <span className="mf-licensing-status">
          <Pill tone={row.active ? "success" : "neutral"}>{row.active ? "On offer" : "Off offer"}</Pill>
        </span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      align: "end",
      cell: (row) => (
        <span className="mf-licensing-buttons">
          <Button
            size="small"
            aria-label={`Edit ${row.name}`}
            onClick={() => {
              if (currency) setOpen({ tier: row, currency });
            }}
          >
            Edit
          </Button>
          {row.active ? (
            <Button
              size="small"
              aria-label={`Take off offer: ${row.name}`}
              onClick={() => {
                setRetiring(row);
              }}
            >
              Take off
            </Button>
          ) : null}
        </span>
      ),
    },
  ];

  const failed = listed.error ?? agreements.error ?? (store.data ? null : store.error);
  return (
    <AdminPage
      page="License types"
      title="License types"
      lead="What a beat can be bought under: the price, the files and the agreement."
      actions={
        <Button
          variant="primary"
          icon="plus"
          disabled={!listed.data || !agreements.data || !currency}
          onClick={() => {
            if (currency) setOpen({ tier: null, currency });
          }}
        >
          Add license
        </Button>
      }
    >
      <StoreNotes store={store.data} />
      <div className="mf-licensing-list mf-licensing-rows">
        {failed ? (
          <LoadError
            what="The licenses"
            error={failed}
            onRetry={() => {
              void listed.refetch();
              void agreements.refetch();
              void store.refetch();
            }}
          />
        ) : listed.data && store.data ? (
          <Card flush>
            <Table
              caption="License types"
              captionHidden
              columns={columns}
              rows={rows}
              rowKey={(row) => row.key}
              rowHeader="license"
              stacks
              empty={<EmptyState title="No licenses yet">Add license starts the first: its name, its price and its files.</EmptyState>}
            />
          </Card>
        ) : (
          <p className="mf-licensing-hint" role="status">
            Loading the licenses…
          </p>
        )}
      </div>
      {open ? (
        <TierDialog
          tier={open.tier}
          tiers={listed.data?.items ?? []}
          agreements={keys}
          currency={open.currency}
          onClose={() => {
            // An older dialog's save may be answered once another is open.
            setOpen((now) => (now === open ? null : now));
          }}
        />
      ) : null}
      {retiring ? (
        <Dialog
          title={`Take ${retiring.name} off offer?`}
          onClose={() => {
            setRetiring(null);
          }}
        >
          <p className="mf-dialog-lead">No beat can be bought under it from now. Licenses already sold stand, and you can offer it again later.</p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setRetiring(null);
              }}
            >
              Keep it
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void retire(retiring)}>
              Take off offer
            </Button>
          </div>
        </Dialog>
      ) : null}
    </AdminPage>
  );
}
