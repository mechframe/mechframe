// licensing's web binding (SPEC.md section 8). 0.1.0 is the backend alone: the
// admin's pages come in 0.1.1 and the public's in 0.1.2.
import { defineModule } from "@/kernel";

export default defineModule({
  id: "licensing",
  routes: { public: [], member: [], admin: [] },
  slots: {},
});
