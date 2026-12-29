// backups' web binding (SPEC.md section 8). 0.1.0 is the backend and the command
// alone: the admin's page comes in 0.1.1.
import { defineModule } from "@/kernel";

export default defineModule({
  id: "backups",
  routes: { public: [], member: [], admin: [] },
  slots: {},
});
