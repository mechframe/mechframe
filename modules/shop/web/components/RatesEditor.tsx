// Shipping rates (`dev plans/contracts/marketplace.md` §8, 3 and its changes after
// approval): shop's own, though no board draws them, so they sit on Orders,
// folded under the list. Each rate is a label, an amount, the countries it covers
// and how many days it takes; Stripe's page shows a country's rates, 5 at most.
// What's saved replaces what was.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiProblem, Button, Field, Input, LoadError, failureWords, useToast } from "@/kernel";

import { ADMIN_RATES, amountFrom, amountText, type RateIn, type RateShown } from "../admin";
import { api, useApiQuery } from "../api";
import { MAX_LABEL, newKey } from "../editing";

const MAX_RATES = 10;

type RateForm = { key: string; label: string; amount: string; countries: string; min_days: string; max_days: string };

function formOf(rate: RateShown): RateForm {
  return {
    key: rate.id,
    label: rate.label,
    amount: amountText(rate.amount),
    countries: rate.countries.join(", "),
    min_days: String(rate.min_days),
    max_days: String(rate.max_days),
  };
}

function blank(): RateForm {
  return { key: newKey(), label: "", amount: "", countries: "", min_days: "3", max_days: "7" };
}

/** Country codes as typed, "us, CA" : "US", "CA"; anything else is a problem. */
export function countriesFrom(words: string): string[] | null {
  const found = words
    .split(/[\s,]+/)
    .map((each) => each.trim().toUpperCase())
    .filter(Boolean);
  if (found.length === 0 || found.some((each) => !/^[A-Z]{2}$/.test(each))) return null;
  return [...new Set(found)];
}

function days(text: string): number | null {
  return /^\d{1,2}$/.test(text.trim()) && Number(text) >= 1 && Number(text) <= 90 ? Number(text) : null;
}

/** The rates as they'd be saved, or what's wrong with each by its key. */
export function ratesFrom(forms: readonly RateForm[]): { rates: RateIn[] } | { problems: Record<string, string> } {
  const rates: RateIn[] = [];
  const problems: Record<string, string> = {};
  for (const each of forms) {
    const amount = amountFrom(each.amount === "" ? "0" : each.amount);
    const countries = countriesFrom(each.countries);
    const min = days(each.min_days);
    const max = days(each.max_days);
    if (!each.label.trim()) problems[each.key] = "Name it: Standard, International.";
    else if (amount === null) problems[each.key] = "An amount such as 5 or 4.50, or 0 for free.";
    else if (countries === null) problems[each.key] = "Two-letter country codes, separated by commas: US, CA.";
    else if (min === null || max === null || min > max) problems[each.key] = "Days from 1 to 90, the first no more than the second.";
    else rates.push({ label: each.label.trim(), amount, countries, min_days: min, max_days: max });
  }
  return Object.keys(problems).length ? { problems } : { rates };
}

export function RatesEditor() {
  const loaded = useApiQuery("get", ADMIN_RATES);
  if (loaded.error) return <LoadError what="The shipping rates" error={loaded.error} onRetry={() => void loaded.refetch()} inline />;
  if (!loaded.data) {
    return (
      <p className="mf-shop-hint" role="status">
        Loading the rates…
      </p>
    );
  }
  return <Rates saved={loaded.data.items} />;
}

function same(forms: readonly RateForm[], saved: readonly RateShown[]): boolean {
  return JSON.stringify(forms) === JSON.stringify(saved.map(formOf));
}

function Rates({ saved }: { saved: readonly RateShown[] }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [forms, setForms] = useState<RateForm[]>(() => saved.map(formOf));
  // A new read (a tab focused again, another's save) replaces the form only while
  // nothing in it has changed since the last: what's typed is never lost (Codex on #222).
  const [seen, setSeen] = useState(saved);
  if (seen !== saved) {
    setSeen(saved);
    if (same(forms, seen)) setForms(saved.map(formOf));
  }
  const [problems, setProblems] = useState<Record<string, string>>({});
  const [refused, setRefused] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function set(key: string, change: Partial<RateForm>) {
    setForms((now) => now.map((each) => (each.key === key ? { ...each, ...change } : each)));
  }

  async function save() {
    const made = ratesFrom(forms);
    if ("problems" in made) {
      setProblems(made.problems);
      return;
    }
    setProblems({});
    setRefused(null);
    setBusy(true);
    try {
      const { data } = await api.PUT(ADMIN_RATES, { body: { rates: made.rates } });
      if (data) {
        // What's saved is the form now, at its own keys: the read that follows matches it.
        setSeen(data.items);
        setForms(data.items.map(formOf));
        queryClient.setQueryData(["get", ADMIN_RATES], data);
      }
      toast({ tone: "success", text: "The shipping rates are saved." });
    } catch (error) {
      setRefused(error instanceof ApiProblem || error instanceof Error ? failureWords(error) : "That didn't go through. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="mf-shop-rates"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      {forms.length === 0 ? <p className="mf-shop-quiet">No rates yet: a cart with something that ships can&rsquo;t check out until there is one.</p> : null}
      {forms.map((rate, at) => {
        const name = rate.label.trim() || `Rate ${String(at + 1)}`;
        return (
          <fieldset key={rate.key} className="mf-shop-rate">
            <legend className="mf-visually-hidden">{name}</legend>
            <Field label="Name">
              <Input
                value={rate.label}
                maxLength={MAX_LABEL}
                onChange={(event) => {
                  set(rate.key, { label: event.target.value });
                }}
              />
            </Field>
            <Field label="Amount" hint="0 for free.">
              <Input
                value={rate.amount}
                inputMode="decimal"
                maxLength={12}
                onChange={(event) => {
                  set(rate.key, { amount: event.target.value });
                }}
              />
            </Field>
            <Field label="Countries" hint="US, CA">
              <Input
                value={rate.countries}
                maxLength={800}
                onChange={(event) => {
                  set(rate.key, { countries: event.target.value });
                }}
              />
            </Field>
            <Field label="Days, at least">
              <Input
                value={rate.min_days}
                inputMode="numeric"
                maxLength={2}
                onChange={(event) => {
                  set(rate.key, { min_days: event.target.value });
                }}
              />
            </Field>
            <Field label="Days, at most">
              <Input
                value={rate.max_days}
                inputMode="numeric"
                maxLength={2}
                onChange={(event) => {
                  set(rate.key, { max_days: event.target.value });
                }}
              />
            </Field>
            <div className="mf-shop-rate-end">
              <Button
                size="small"
                aria-label={`Remove the rate ${name}`}
                onClick={() => {
                  setForms((now) => now.filter((each) => each.key !== rate.key));
                }}
              >
                Remove
              </Button>
            </div>
            {problems[rate.key] ? <p className="mf-field-error mf-shop-rate-problem">{problems[rate.key]}</p> : null}
          </fieldset>
        );
      })}
      {refused ? <p className="mf-field-error">{refused}</p> : null}
      <div className="mf-shop-actions">
        {forms.length < MAX_RATES ? (
          <Button
            size="small"
            icon="plus"
            onClick={() => {
              setForms((now) => [...now, blank()]);
            }}
          >
            Add a rate
          </Button>
        ) : null}
        <Button type="submit" variant="primary" disabled={busy}>
          Save the rates
        </Button>
      </div>
    </form>
  );
}
