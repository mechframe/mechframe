// shop's web binding (SPEC.md section 8; dev plans/contracts/marketplace.md §2 B).
// 0.1.0 gives a site its reads, the cart and checkout (`public.ts`), for the
// site's own shop pages; Marketplace › Products, the editor and Orders, drawn
// to VM Website's boards, come with 0.1.1.
import { defineModule } from "@/kernel";

export default defineModule({
  id: "shop",
  routes: { public: [], member: [], admin: [] },
});
