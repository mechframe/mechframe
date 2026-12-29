// licensing's web binding (SPEC.md section 8; `dev plans/contracts/licensing.md`): the
// staff's pages, under Beats in the admin's sidebar, and its line in Settings
// (0.1.1). The public's come in 0.1.2.
import { defineModule } from "@/kernel";

import {
  AGREEMENTS_PAGE,
  BEATS_PAGE,
  EITHER_BEATS,
  LICENSES_PAGE,
  MANAGE_REQUESTS,
  MANAGE_TIERS,
  READ_LICENSES,
  REQUESTS_PAGE,
  TIERS_PAGE,
} from "./admin";

export default defineModule({
  id: "licensing",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: BEATS_PAGE, lazy: () => import("./pages/BeatsAdmin"), permission: EITHER_BEATS },
      // A beat or an agreement being edited has an address of its own, so the kit's guard asks before another replaces it.
      { path: `${BEATS_PAGE}/:id`, lazy: () => import("./pages/BeatEditor"), permission: EITHER_BEATS },
      { path: TIERS_PAGE, lazy: () => import("./pages/TiersAdmin"), permission: MANAGE_TIERS },
      { path: AGREEMENTS_PAGE, lazy: () => import("./pages/AgreementsAdmin"), permission: MANAGE_TIERS },
      { path: `${AGREEMENTS_PAGE}/:key`, lazy: () => import("./pages/AgreementEditor"), permission: MANAGE_TIERS },
      { path: LICENSES_PAGE, lazy: () => import("./pages/LicensesAdmin"), permission: READ_LICENSES },
      { path: `${LICENSES_PAGE}/:id`, lazy: () => import("./pages/LicensesAdmin"), permission: READ_LICENSES },
      { path: REQUESTS_PAGE, lazy: () => import("./pages/RequestsAdmin"), permission: MANAGE_REQUESTS },
      { path: `${REQUESTS_PAGE}/:id`, lazy: () => import("./pages/RequestsAdmin"), permission: MANAGE_REQUESTS },
    ],
  },
  slots: {
    "nav.admin": [
      { label: "Beats", to: BEATS_PAGE, section: "Beats", icon: "beats", permission: EITHER_BEATS },
      { label: "License types", to: TIERS_PAGE, section: "Beats", icon: "beats", permission: MANAGE_TIERS },
      { label: "Agreements", to: AGREEMENTS_PAGE, section: "Beats", icon: "beats", permission: MANAGE_TIERS },
      { label: "Licenses sold", to: LICENSES_PAGE, section: "Beats", icon: "beats", permission: READ_LICENSES },
      { label: "Requests", to: REQUESTS_PAGE, section: "Beats", icon: "beats", permission: MANAGE_REQUESTS },
    ],
    "admin.settings.section": [{ id: "licensing", title: "Beat licenses", lazy: () => import("./pages/LicensingSettings") }],
  },
});
