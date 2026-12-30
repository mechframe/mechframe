// The Settings section "Collective" (`admin.settings.section`;
// `dev plans/contracts/roster.md` §2): the Collective page's title and lead,
// where "Book {name}" goes (empty hides it), and what each kind's tab is called
// on a member's page (empty is the kind's own name; kinds given one name share a
// tab). The Site tab's one Save sends it; when someone else saved one of these
// meanwhile, the question of which to keep is asked here.
import type { ReactNode } from "react";

import { Field, Input, LoadError, SaveConflict, failureWords, useSettings, useToast } from "@/kernel";

import { KINDS, useApiQuery } from "../api";
import "../roster.css";

const LABELS = { title: "Title", lead: "Lead", booking_link: "Booking link", tab_names: "Tabs on a member’s page" };

const namesOf = (value: unknown) => (typeof value === "object" && value !== null ? value : {}) as Record<string, string>;

export default function CollectiveSettings() {
  const form = useSettings("roster");
  const toast = useToast();
  const kinds = useApiQuery("get", KINDS);
  if (form.read === "failed") {
    return <LoadError what="The Collective page's settings" error={form.problem} onRetry={form.retry} inline />;
  }
  if (form.read === "loading") return <p className="mf-roster-hint">Loading…</p>;
  const text = (key: string, fallback = "") => {
    const value = form.values[key];
    return typeof value === "string" ? value : fallback;
  };
  const names = namesOf(form.values.tab_names);
  /** A setting as the question says it: each kind by its own name, then what its tab is called. */
  const said = (field: string, value: unknown): ReactNode => {
    if (field !== "tab_names") return typeof value === "string" && value ? value : "Blank";
    const given = Object.entries(namesOf(value));
    if (given.length === 0) return "Each kind’s own name";
    return (
      <ul>
        {given.map(([type, name]) => (
          <li key={type}>
            {kinds.data?.items.find((kind) => kind.type === type)?.label ?? type}: {name}
          </li>
        ))}
      </ul>
    );
  };
  return (
    <div className="mf-roster-settings">
      {form.conflict ? (
        <SaveConflict
          conflict={form.conflict}
          labels={LABELS}
          saving={form.saving}
          format={said}
          onResolve={(choices) => {
            void form.resolve(choices).then((outcome) => {
              if (outcome.status === "refused") toast({ tone: "danger", text: outcome.problem instanceof Error ? failureWords(outcome.problem) : "That didn't go through. Try again." });
              else if (outcome.status !== "conflict") toast({ tone: "success", text: "Settings saved." });
            });
          }}
          onCancel={form.dropConflict}
        />
      ) : null}
      <Field label={LABELS.title} hint="The Collective page's heading." error={form.errors.title}>
        <Input
          value={text("title", "Members")}
          maxLength={60}
          onChange={(event) => {
            form.set("title", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.lead} hint="The line under the title." error={form.errors.lead}>
        <Input
          value={text("lead")}
          maxLength={300}
          onChange={(event) => {
            form.set("lead", event.target.value);
          }}
        />
      </Field>
      <Field label={LABELS.booking_link} hint="Where Book on a member's page goes: a page here, such as /contact, or an https address. Empty hides it." error={form.errors.booking_link}>
        <Input
          value={text("booking_link")}
          maxLength={500}
          onChange={(event) => {
            form.set("booking_link", event.target.value);
          }}
        />
      </Field>
      <fieldset className="mf-roster-tab-names">
        <legend>{LABELS.tab_names}</legend>
        <p className="mf-roster-hint">What each kind&rsquo;s tab is called. Empty is its own name; kinds with the same name share a tab.</p>
        {kinds.error ? <LoadError what="The kinds of thing" error={kinds.error} onRetry={() => void kinds.refetch()} inline /> : null}
        {(kinds.data?.items ?? []).map((kind) => (
          <Field key={kind.type} label={kind.label}>
            <Input
              value={names[kind.type] ?? ""}
              placeholder={kind.label}
              maxLength={60}
              onChange={(event) => {
                // In the order they were, so typing a name back leaves nothing changed (cubic on #177).
                const typed = event.target.value;
                const next = typed.trim()
                  ? Object.fromEntries([...Object.entries(names).map(([type, name]) => [type, type === kind.type ? typed : name] as const), ...(kind.type in names ? [] : [[kind.type, typed] as const])])
                  : Object.fromEntries(Object.entries(names).filter(([type]) => type !== kind.type));
                form.set("tab_names", next);
              }}
            />
          </Field>
        ))}
        {form.errors.tab_names ? <p className="mf-field-error">{form.errors.tab_names}</p> : null}
      </fieldset>
    </div>
  );
}
