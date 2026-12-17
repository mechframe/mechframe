// The lint's rule on dates (decision 0107), MechFrame's own and the site template's: a date
// names its order, "en-US", and a count still follows the visitor's browser.
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { Linter } from "eslint";
import tseslint from "typescript-eslint";
import { describe, expect, it } from "vitest";

const ROOT = resolve(fileURLToPath(import.meta.url), "../../../..");

/** What a config's `no-restricted-syntax` says of a line of TypeScript. */
async function said(config: string, code: string): Promise<string[]> {
  const url = pathToFileURL(resolve(ROOT, config)).href;
  const { default: parts } = (await import(/* @vite-ignore */ url)) as { default: Linter.Config[] };
  const rule = parts.map((part) => part.rules?.["no-restricted-syntax"]).find((each) => Array.isArray(each));
  if (rule === undefined) throw new Error(`${config} has no rule`);
  const found = new Linter().verify(
    code,
    [
      {
        files: ["**/*.ts"],
        languageOptions: { parser: tseslint.parser, parserOptions: { tsconfigRootDir: ROOT } },
        rules: { "no-restricted-syntax": rule },
      },
    ],
    "a.ts",
  );
  return found.map(({ message }) => message);
}

describe.each(["eslint.config.js", "templates/site/web/eslint.config.js"])("%s", (config) => {
  it.each([
    "day.toLocaleDateString()",
    "day.toLocaleTimeString()",
    "day.toLocaleDateString(undefined, { month: 'long' })",
    "day.toLocaleTimeString(undefined)",
    "new Date(at).toLocaleString()",
    "new Date(at).toLocaleString(undefined)",
    "day.toLocaleString(undefined, { month: 'long', day: 'numeric' })",
    "day.toLocaleString(undefined, { dateStyle: 'medium' })",
    "day.toLocaleString(undefined, { 'month': 'long', 'day': 'numeric' })",
    "new Intl.DateTimeFormat(undefined, { month: 'long' })",
    "Intl.DateTimeFormat(undefined)",
    "new Intl.DateTimeFormat().format(day)",
  ])("refuses a date in the visitor's order: %s", async (code) => {
    expect(await said(config, code)).toEqual([expect.stringContaining("A date is in US order")]);
  });

  it.each([
    "day.toLocaleDateString('en-US', { month: 'long' })",
    "new Intl.DateTimeFormat('en-US').format(day)",
    "count.toLocaleString()",
    // CodeRabbit on #269: a count follows the visitor's browser (decision 0107).
    "count.toLocaleString(undefined)",
    "(1234.5).toLocaleString(undefined, { maximumFractionDigits: 0 })",
    "price.toLocaleString(undefined, { style: 'currency', currency: 'USD' })",
    "price.toLocaleString(undefined, { 'style': 'percent' })",
    "soldOn({ day: 3 }).toLocaleString(undefined)",
    "new Intl.NumberFormat(undefined).format(count)",
  ])("passes a date in US order, and a count: %s", async (code) => {
    expect(await said(config, code)).toEqual([]);
  });
});
