// shop's web binding (SPEC.md section 8; dev plans/contracts/marketplace.md §2 B).
// A site's own shop pages read `public.ts` (the reads, the cart and checkout);
// the admin's are Marketplace › Products, its editor and Orders, drawn to VM
// Website's boards (0.1.1). An order's panel draws other modules' actions
// (`shop.order.actions`, decision 0089).
import { defineModule } from "@/kernel";

import { MANAGE_ORDERS, MANAGE_PRODUCTS } from "./api";

export default defineModule({
  id: "shop",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: "/admin/shop/products", lazy: () => import("./pages/ProductsAdmin"), permission: MANAGE_PRODUCTS },
      // A product in the editor has an address of its own, so the kit's guard asks before another replaces it.
      { path: "/admin/shop/products/:id", lazy: () => import("./pages/ProductEditor"), permission: MANAGE_PRODUCTS },
      { path: "/admin/shop/orders", lazy: () => import("./pages/OrdersAdmin"), permission: MANAGE_ORDERS },
      { path: "/admin/shop/orders/:id", lazy: () => import("./pages/OrdersAdmin"), permission: MANAGE_ORDERS },
    ],
  },
  slots: {
    "nav.admin": [
      { label: "Products", to: "/admin/shop/products", section: "Marketplace", icon: "shop", permission: MANAGE_PRODUCTS },
      { label: "Orders", to: "/admin/shop/orders", section: "Marketplace", icon: "shop", permission: MANAGE_ORDERS },
    ],
  },
});
