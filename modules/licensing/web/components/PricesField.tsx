// What a beat costs under each license on offer: the license's own price unless
// the beat sets one, which a license priced per beat needs. Under each, what
// still keeps the beat from selling under it.
import { and, Field, Input } from "@/kernel";

import { amountText, fileWord, filesOf, money, type Beat, type StoreTier } from "../admin";
import type { Form, Problems } from "../editing";

/** What the beat still needs before `tier` can sell it, in words; "" when nothing of the beat's own is missing. */
export function needs(tier: StoreTier, beat: Beat | null): string {
  if (!beat) return "";
  const has = new Set<string>(beat.files.map((each) => each.format));
  const files = tier.files.filter((each) => !has.has(each)).map(fileWord);
  const price = tier.per_work && beat.prices[tier.key] === undefined;
  const wanted = [...(files.length > 0 ? [`its ${and(files)}`] : []), ...(price ? ["a price"] : [])];
  return wanted.length > 0 ? `Not offered yet: it needs ${and(wanted)}.` : "";
}

export function PricesField({
  tiers,
  beat,
  prices,
  currency,
  onChange,
  checked,
  error,
}: {
  tiers: readonly StoreTier[];
  beat: Beat | null;
  prices: Form["prices"];
  currency: string;
  onChange: (prices: Form["prices"]) => void;
  checked: Problems;
  error?: string | undefined;
}) {
  if (tiers.length === 0) return <p className="mf-licensing-hint">There&rsquo;s no license on offer yet, so there&rsquo;s nothing to price.</p>;
  return (
    <div className="mf-licensing-stack">
      {error ? <p className="mf-field-error">{error}</p> : null}
      {tiers.map((tier) => {
        const price = money(tier.price, currency);
        const wants = needs(tier, beat);
        return (
          <div key={tier.key} className="mf-licensing-price">
            <Field
              label={`${tier.name} price`}
              hint={`${filesOf(tier.files)}. ${tier.per_work ? `${price} or more. Blank: not offered.` : `Blank: ${price}, the license's own.`}`}
              error={checked.price?.[tier.key]}
            >
              <Input
                value={prices[tier.key] ?? ""}
                inputMode="decimal"
                maxLength={12}
                placeholder={tier.per_work ? "" : amountText(tier.price, currency)}
                onChange={(event) => {
                  onChange({ ...prices, [tier.key]: event.target.value });
                }}
              />
            </Field>
            {wants ? <p className="mf-licensing-needs">{wants}</p> : null}
          </div>
        );
      })}
    </div>
  );
}
