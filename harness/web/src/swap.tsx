// A picker as a site's page draws it (harness/web/swap.html, at
// /swap.html?place=<key>; dev plans/contracts/swap-picker.md §2): the module's
// plain one, or with &own=1 one the page draws itself from `useSwapPicker`,
// spreading its props on buttons and a panel of its own. Sample words only.
import "../../../themes/machined-dark/tokens.css";
import "../../../themes/machined-light/tokens.css";
import "../../../themes/vibrant-mindz/tokens.css";
import "./frame.css";

import { defineSite, mountApp } from "@/kernel";
import { SwapPicker, useSwapPicker } from "@/modules/swap-picker/public";

function Own({ place }: { place: string }) {
  const { picker, picked, isPending, groupProps, choiceProps, panelProps } = useSwapPicker(place);
  if (isPending) return <p role="status">Reading the picker…</p>;
  if (!picker || !picked) return <p>There&rsquo;s no picker here.</p>;
  return (
    <>
      <h2>{picker.title}</h2>
      <div {...groupProps}>
        {picker.choices.map((choice) => {
          const { ref, ...props } = choiceProps(choice);
          return (
            <button key={choice.id} ref={ref} {...props} className="mf-button">
              {choice.name}
            </button>
          );
        })}
      </div>
      <div {...panelProps} data-testid="own-panel">
        <h3>{picked.name}</h3>
        <p>{picked.allergens.text}</p>
      </div>
    </>
  );
}

function Swap() {
  const asked = new URLSearchParams(window.location.search);
  const place = asked.get("place") ?? "";
  return (
    <section className="frame-long">
      <h1>The home page</h1>
      {asked.has("own") ? <Own place={place} /> : <SwapPicker place={place} />}
    </section>
  );
}

const site = defineSite({
  routes: {
    public: [{ path: "/swap.html", lazy: () => Promise.resolve({ default: Swap }) }],
    member: [],
  },
});

void mountApp({ modules: [], site });
