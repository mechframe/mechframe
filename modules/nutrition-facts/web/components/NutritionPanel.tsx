// A nutrition panel as a page shows it (`dev plans/contracts/nutrition-facts.md`
// §2), in the US label's order: the serving, Calories large, each row with its
// amount and its % Daily Value, the vitamins and minerals under a thick rule,
// and under the label what it doesn't carry (omega-3), what "est." and the
// percent mean, and where the numbers came from. A real table, so a screen
// reader names each amount by its nutrient.
import { useId } from "react";

import type { LivePanel, PanelRow } from "../api";
import { DAILY_VALUE, ESTIMATE, dayWords, rowWords, sourceWords } from "../words";
import "../nutrition.css";

export type NutritionPanelProps = {
  panel: Pick<LivePanel, "serving" | "sources" | "rows" | "any_estimated">;
  /** What it's for, when a page draws more than one panel: a version's name. */
  name?: string;
  /** Its heading's level: 2 on a page, 3 under a part that has its own. */
  level?: 2 | 3 | 4;
  className?: string;
};

function Estimated({ row }: { row: PanelRow }) {
  if (!row.estimated) return null;
  // The space sits outside the span: a name made from the words drops one at its edge.
  return (
    <>
      {" "}
      <span className="mf-nutrition-est">est.</span>
    </>
  );
}

function Rows({ rows, percents }: { rows: readonly PanelRow[]; percents: boolean }) {
  return rows.map((row) => {
    const said = rowWords(row);
    return (
      <tr key={row.key} className={`mf-nutrition-row mf-nutrition-row--${row.key === "calories" ? "calories" : row.section}`} data-level={row.level}>
        <th scope="row" colSpan={said.amount ? 1 : 2}>
          {said.name}
          {said.amount ? null : <Estimated row={row} />}
        </th>
        {said.amount ? (
          <td className="mf-nutrition-amount">
            {said.amount}
            <Estimated row={row} />
          </td>
        ) : null}
        {percents ? <td className="mf-nutrition-percent">{row.percent === null ? null : `${String(row.percent)}%`}</td> : null}
      </tr>
    );
  });
}

export function NutritionPanel({ panel, name, level = 2, className }: NutritionPanelProps) {
  const id = useId();
  const Heading = `h${String(level)}` as "h2" | "h3" | "h4";
  const label = panel.rows.filter((row) => row.section !== "below");
  const below = panel.rows.filter((row) => row.section === "below");
  const percents = label.some((row) => row.percent !== null);
  return (
    <section className={className ? `mf-nutrition ${className}` : "mf-nutrition"} aria-labelledby={id}>
      <div className="mf-nutrition-label">
        <Heading id={id} className="mf-nutrition-title">
          Nutrition Facts{name ? " " : null}
          {name ? <span className="mf-nutrition-name">{name}</span> : null}
        </Heading>
        <p className="mf-nutrition-serving">
          <span>Serving size</span> <span>{panel.serving}</span>
        </p>
        <table className="mf-nutrition-table">
          <thead>
            <tr>
              <th scope="col" colSpan={2}>
                Amount per serving
              </th>
              {percents ? (
                <th scope="col" className="mf-nutrition-percent">
                  % Daily Value
                </th>
              ) : null}
            </tr>
          </thead>
          <tbody>
            <Rows rows={label} percents={percents} />
          </tbody>
        </table>
        {percents ? <p className="mf-nutrition-note">{DAILY_VALUE}</p> : null}
      </div>
      {below.length > 0 ? (
        <table className="mf-nutrition-table mf-nutrition-below">
          <caption className="mf-nutrition-caption">Also in a serving</caption>
          <tbody>
            <Rows rows={below} percents={false} />
          </tbody>
        </table>
      ) : null}
      {panel.any_estimated ? <p className="mf-nutrition-note">{ESTIMATE}</p> : null}
      {panel.sources.length > 0 ? (
        <ul className="mf-nutrition-sources" aria-label={panel.sources.length === 1 ? "Source" : "Sources"}>
          {panel.sources.map((source, index) => (
            <li key={index}>
              {source.url ? (
                <a href={source.url} rel="noreferrer">
                  {sourceWords(source)}
                </a>
              ) : (
                sourceWords(source)
              )}
              {source.date ? `, ${dayWords(source.date)}` : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
