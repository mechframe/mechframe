// test-copy's web binding (SPEC.md section 8; dev plans/contracts/test-copy.md): nothing to
// draw. The module is a command, and what a copy says on every page is the kernel's
// (`TestCopy`), which a copy has with or without this module.
import { defineModule } from "@/kernel";

export default defineModule({
  id: "test-copy",
  routes: { public: [], member: [], admin: [] },
  slots: {},
});
