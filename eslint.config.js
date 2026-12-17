// ESLint for every web workspace (SPEC.md section 16: zero warnings).
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  {
    ignores: [
      "**/node_modules/**",
      "**/dist/**",
      "**/coverage/**",
      ".venv/**",
      // Claude Code's worktrees, each a whole copy of the repo: linted in their own checkout.
      ".claude/**",
      "modules/_template/**",
      "templates/**",
      // The CLI's fixture modules: linted in a site the smoke makes (tools/site_smoke.py).
      "cli/tests/fixtures/**",
      // Generated from kernel/openapi.json (npm run api:types); api:check holds it current.
      "kernel/web/src/api/schema.ts",
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.strictTypeChecked,
  {
    languageOptions: {
      globals: { ...globals.browser },
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "@typescript-eslint/consistent-type-imports": "error",
      // No colour written in code: a part takes its colours from the theme's
      // tokens (SPEC.md section 16, themes/README.md). tests/test_themes.py
      // checks the CSS the same way. A hex of 3, 4, 6 or 8 digits anywhere in
      // a string or a template (a shadow's "0 0 2px #123456" too), or a colour
      // function, color() among them (cubic and CodeRabbit on #80).
      "no-restricted-syntax": [
        "error",
        {
          selector: String.raw`Literal[value=/(?:^|[\s(,:])#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![\w-])|\b(?:rgba?|hsla?|hwb|oklch|oklab|lab|lch|color)\(/]`,
          message: "A colour comes from the theme: use a var(--mf-color-*) token.",
        },
        {
          selector: String.raw`TemplateElement[value.raw=/(?:^|[\s(,:])#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![\w-])|\b(?:rgba?|hsla?|hwb|oklch|oklab|lab|lch|color)\(/]`,
          message: "A colour comes from the theme: use a var(--mf-color-*) token.",
        },
        // A date names its order: US, "December 14, 2026", whatever order the
        // visitor's browser writes dates in (decision 0107). A date formatter given
        // `undefined`, or a date written with no locale at all, follows the browser.
        // The syntax can't tell a date kept in a variable from a number in
        // `x.toLocaleString()`, so there only a date made on the spot is caught, or
        // one whose options name a part of a date: a count follows the browser
        // (CodeRabbit on #260 and #269; harness/web/src/lint.test.ts).
        {
          selector: String.raw`CallExpression[callee.property.name=/^toLocale(?:Date|Time)String$/][arguments.0.type='Identifier'][arguments.0.name='undefined']`,
          message: 'A date is in US order: give "en-US" (decision 0107).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name=/^toLocale(?:Date|Time)String$/][arguments.length=0]`,
          message: 'A date is in US order: give "en-US" (decision 0107).',
        },
        {
          selector: String.raw`:matches(CallExpression, NewExpression)[callee.property.name='DateTimeFormat'][arguments.0.type='Identifier'][arguments.0.name='undefined']`,
          message: 'A date is in US order: give "en-US" (decision 0107).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name='toLocaleString'][arguments.0.type='Identifier'][arguments.0.name='undefined']:matches([callee.object.type='NewExpression'][callee.object.callee.name='Date'], :has(> ObjectExpression:has(Property:matches([key.name=/^(?:dateStyle|timeStyle|weekday|era|year|month|day|dayPeriod|hour|minute|second|timeZone|timeZoneName)$/], [key.value=/^(?:dateStyle|timeStyle|weekday|era|year|month|day|dayPeriod|hour|minute|second|timeZone|timeZoneName)$/]))))`,
          message: 'A date is in US order: give "en-US" (decision 0107).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name='toLocaleString'][arguments.length=0][callee.object.type='NewExpression'][callee.object.callee.name='Date']`,
          message: 'A date is in US order: give "en-US" (decision 0107).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name=/^format/][callee.object.callee.property.name='DateTimeFormat'][callee.object.arguments.length=0]`,
          message: 'A date is in US order: give "en-US" (decision 0107).',
        },
      ],
    },
  },
  {
    // A test may compare a colour as the browser computes it.
    files: ["**/*.test.{ts,tsx}", "kernel/tests/e2e/**"],
    rules: { "no-restricted-syntax": "off" },
  },
  {
    files: ["eslint.config.js"],
    extends: [tseslint.configs.disableTypeChecked],
    languageOptions: { globals: { ...globals.node } },
  },
);
