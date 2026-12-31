// Nutrition panels as a site's page draws them (harness/web/nutrition.html, at
// /nutrition.html?type=<type>&ids=<id>,<id>; dev plans/contracts/nutrition-facts.md
// §2): the live ones for the things named, read once through `useNutrition`, each
// in `NutritionPanel`. Sample words only.
import "../../../themes/machined-dark/tokens.css";
import "../../../themes/machined-light/tokens.css";
import "../../../themes/vibrant-mindz/tokens.css";
import "./frame.css";

import { LoadError, defineSite, mountApp } from "@/kernel";
import { NutritionPanel, useNutrition } from "@/modules/nutrition-facts/public";

function Nutrition() {
  const asked = new URLSearchParams(window.location.search);
  const found = useNutrition(asked.get("type") ?? "", (asked.get("ids") ?? "").split(",").filter(Boolean));
  if (found.error) return <LoadError what="The panels" error={found.error} onRetry={() => void found.refetch()} />;
  if (!found.data) return <p role="status">Reading the panels…</p>;
  return (
    <section className="frame-long">
      <h1>What&rsquo;s in it</h1>
      {found.data.items.length === 0 ? <p>No panel is live for it.</p> : null}
      {found.data.items.map((panel, index) => (
        <NutritionPanel key={panel.about.id} panel={panel} {...(found.data.items.length > 1 ? { name: `Version ${String(index + 1)}` } : {})} />
      ))}
    </section>
  );
}

const site = defineSite({
  routes: {
    public: [{ path: "/nutrition.html", lazy: () => Promise.resolve({ default: Nutrition }) }],
    member: [],
  },
});

void mountApp({ modules: [], site });
