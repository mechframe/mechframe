// The harness's web app: the kernel's shell with every module built in this
// repo (modules/<id>/web/module.web.ts). The scaffolds still waiting to be
// built (modules/_<id>) and the template are left out. dishes brings no page
// of its own, so the harness draws them as a site does (dishes.tsx).
// Every theme, so a page can be checked in each (<html data-theme="...">); a
// site imports its own one.
import "../../../themes/machined-dark/tokens.css";
import "../../../themes/machined-light/tokens.css";
import "../../../themes/new-release/tokens.css";
import "../../../themes/vibrant-mindz/tokens.css";

import { defineSite, mountApp, type ModuleDefinition } from "@/kernel";

import probe from "./probe.web";

const bindings = import.meta.glob<{ default: ModuleDefinition }>(
  ["../../../modules/*/web/module.web.ts", "!../../../modules/_*/**"],
  { eager: true },
);

const site = defineSite({
  routes: {
    public: [
      { path: "/dishes", lazy: () => import("./dishes").then((page) => ({ default: page.DishList })) },
      { path: "/dishes/:slug", lazy: () => import("./dishes").then((page) => ({ default: page.DishPage })) },
    ],
    member: [],
  },
});

// The probe's pages are there while the test support mounts it (harness/probe.py), and only then.
void mountApp({ modules: [...Object.values(bindings).map((binding) => binding.default), probe], site });
