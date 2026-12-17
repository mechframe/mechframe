// ESLint for this site's web app, as MechFrame's own (SPEC.md section 16: zero warnings).
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

const COLOUR = String.raw`(?:^|[\s(,:])#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})(?![\w-])|\b(?:rgba?|hsla?|hwb|oklch|oklab|lab|lch|color)\(`;

export default tseslint.config(
  {
    ignores: [
      "**/node_modules/**",
      "**/dist/**",
      "**/coverage/**",
      "test-results/**",
      "playwright-report/**",
      // Generated from the kernel's openapi.json, in MechFrame.
      "src/kernel/src/api/schema.ts",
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
      // No colour written in code: a page takes its colours from the theme's tokens
      // (var(--mf-color-*), src/theme/tokens.css).
      "no-restricted-syntax": [
        "error",
        {
          selector: `Literal[value=/${COLOUR}/]`,
          message: "A colour comes from the theme: use a var(--mf-color-*) token.",
        },
        {
          selector: `TemplateElement[value.raw=/${COLOUR}/]`,
          message: "A colour comes from the theme: use a var(--mf-color-*) token.",
        },
        // A date names its order: US, "December 14, 2026", as every module's does, whatever
        // order the visitor's browser writes dates in. A formatter given `undefined`, or a
        // date written with no locale at all, follows the browser. A count may: with
        // `x.toLocaleString()` only a date made on the spot is refused, or one whose
        // options name a part of a date.
        {
          selector: String.raw`CallExpression[callee.property.name=/^toLocale(?:Date|Time)String$/][arguments.0.type='Identifier'][arguments.0.name='undefined']`,
          message: 'A date is in US order: give "en-US" (SPEC.md section 8).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name=/^toLocale(?:Date|Time)String$/][arguments.length=0]`,
          message: 'A date is in US order: give "en-US" (SPEC.md section 8).',
        },
        {
          selector: String.raw`:matches(CallExpression, NewExpression)[callee.property.name='DateTimeFormat'][arguments.0.type='Identifier'][arguments.0.name='undefined']`,
          message: 'A date is in US order: give "en-US" (SPEC.md section 8).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name='toLocaleString'][arguments.0.type='Identifier'][arguments.0.name='undefined']:matches([callee.object.type='NewExpression'][callee.object.callee.name='Date'], :has(> ObjectExpression:has(Property:matches([key.name=/^(?:dateStyle|timeStyle|weekday|era|year|month|day|dayPeriod|hour|minute|second|timeZone|timeZoneName)$/], [key.value=/^(?:dateStyle|timeStyle|weekday|era|year|month|day|dayPeriod|hour|minute|second|timeZone|timeZoneName)$/]))))`,
          message: 'A date is in US order: give "en-US" (SPEC.md section 8).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name='toLocaleString'][arguments.length=0][callee.object.type='NewExpression'][callee.object.callee.name='Date']`,
          message: 'A date is in US order: give "en-US" (SPEC.md section 8).',
        },
        {
          selector: String.raw`CallExpression[callee.property.name=/^format/][callee.object.callee.property.name='DateTimeFormat'][callee.object.arguments.length=0]`,
          message: 'A date is in US order: give "en-US" (SPEC.md section 8).',
        },
      ],
    },
  },
  {
    // A test may compare a colour as the browser computes it.
    files: ["**/*.test.{ts,tsx}", "e2e/**"],
    rules: { "no-restricted-syntax": "off" },
  },
  {
    files: ["eslint.config.js"],
    extends: [tseslint.configs.disableTypeChecked],
    languageOptions: { globals: { ...globals.node } },
  },
);
