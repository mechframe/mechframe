// A product's variants in its editor (`dev plans/contracts/marketplace.md` §2 B):
// each a fieldset of its name, price, stock (blank for no limit), Pre-order,
// Ships and what it delivers once paid. A variant orders name can be set to 0,
// not taken off; one that doesn't ship sells one at a time.
import { Button, Field, Input, Switch } from "@/kernel";

import type { Thing } from "../admin";
import { MAX_DELIVERS, MAX_LABEL, MAX_VARIANTS, blankVariant, type Problems, type VariantForm } from "../editing";

export type VariantsFieldProps = {
  variants: readonly VariantForm[];
  onChange: (variants: VariantForm[]) => void;
  /** Delivers' picker, for the variant with this key. */
  onPickDelivers: (key: string) => void;
  /** Whether a module that acts on a paid order is on, so Delivers is offered. */
  delivering: boolean;
  checked: Problems;
  /** The server's refusal for the variants as a whole. */
  error: string | undefined;
};

export function VariantsField({ variants, onChange, onPickDelivers, delivering, checked, error }: VariantsFieldProps) {
  function set(key: string, change: Partial<VariantForm>) {
    onChange(variants.map((each) => (each.key === key ? { ...each, ...change } : each)));
  }
  return (
    <fieldset className="mf-shop-variants">
      <legend className="mf-shop-legend">Variants</legend>
      <p className="mf-shop-hint">What&rsquo;s sold, at what price: a CD and a vinyl, or a shirt&rsquo;s sizes. Blank stock has no limit.</p>
      {error ? <p className="mf-field-error">{error}</p> : null}
      {variants.map((variant, at) => {
        const said = checked.variant?.[variant.key] ?? {};
        const name = variant.label.trim() || `Variant ${String(at + 1)}`;
        return (
          <fieldset key={variant.key} className="mf-shop-variant">
            <legend className="mf-shop-variant-name">{name}</legend>
            <div className="mf-shop-variant-grid">
              <Field label="Name" error={said.label}>
                <Input
                  value={variant.label}
                  maxLength={MAX_LABEL}
                  onChange={(event) => {
                    set(variant.key, { label: event.target.value });
                  }}
                />
              </Field>
              <Field label="Price" hint="In dollars: 15 or 15.50." error={said.price}>
                <Input
                  value={variant.price}
                  inputMode="decimal"
                  maxLength={12}
                  onChange={(event) => {
                    set(variant.key, { price: event.target.value });
                  }}
                />
              </Field>
              <Field label="Stock" hint={variant.held ? `${String(variant.held)} held by checkouts now.` : "Blank for no limit."} error={said.stock}>
                <Input
                  value={variant.stock}
                  inputMode="numeric"
                  maxLength={7}
                  onChange={(event) => {
                    set(variant.key, { stock: event.target.value });
                  }}
                />
              </Field>
            </div>
            <div className="mf-shop-variant-switches">
              <Switch
                label="Ships"
                hint={variant.ships ? "The buyer gives an address on Stripe's page." : "Nothing ships: it sells one at a time."}
                checked={variant.ships}
                onChange={(on) => {
                  set(variant.key, { ships: on });
                }}
              />
              <Switch
                label="Pre-order"
                hint="Sold now, sent when it's out."
                checked={variant.preorder}
                onChange={(on) => {
                  set(variant.key, { preorder: on });
                }}
              />
            </div>
            {delivering || variant.delivers.length ? (
              <div className="mf-shop-delivers">
                <span className="mf-shop-strong">Delivers</span>
                {variant.delivers.length ? (
                  <ul className="mf-shop-things" aria-label={`What ${name} delivers`}>
                    {variant.delivers.map((thing: Thing) => (
                      <li key={`${thing.type}:${thing.id}`} className="mf-shop-thing">
                        <span className="mf-shop-words">
                          <span>{thing.title}</span>
                          {thing.line ? <span className="mf-shop-quiet">{thing.line}</span> : null}
                        </span>
                        <Button
                          size="small"
                          aria-label={`Remove ${thing.title} from ${name}`}
                          onClick={() => {
                            set(variant.key, { delivers: variant.delivers.filter((each) => each !== thing) });
                          }}
                        >
                          Remove
                        </Button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <span className="mf-shop-quiet">Nothing: buying it delivers no file.</span>
                )}
                {delivering && variant.delivers.length < MAX_DELIVERS ? (
                  <Button
                    size="small"
                    icon="plus"
                    aria-label={`Add what ${name} delivers`}
                    onClick={() => {
                      onPickDelivers(variant.key);
                    }}
                  >
                    Add
                  </Button>
                ) : null}
              </div>
            ) : null}
            <div className="mf-shop-actions">
              <Button
                size="small"
                disabled={variants.length === 1 || variant.sold}
                aria-label={`Remove the variant ${name}`}
                onClick={() => {
                  onChange(variants.filter((each) => each.key !== variant.key));
                }}
              >
                Remove
              </Button>
              {variant.sold ? <span className="mf-shop-quiet">Orders name it: set its stock to 0 instead.</span> : null}
            </div>
          </fieldset>
        );
      })}
      {variants.length < MAX_VARIANTS ? (
        <div>
          <Button
            size="small"
            icon="plus"
            onClick={() => {
              onChange([...variants, blankVariant()]);
            }}
          >
            Add a variant
          </Button>
        </div>
      ) : null}
    </fieldset>
  );
}
