// The probe module's web binding: an editor for its notes, the smallest a module could have, so
// the kernel's own parts of an editor are used in a browser before any module takes them:
// History, the note after a delete with its Undo, and Trash (decision 0134). No sidebar entry:
// the admin's boards are measured against the modules' alone.
import { defineModule } from "@/kernel";

const EDIT = "kernel.ai.write";

export default defineModule({
  id: "probe",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: "/admin/probe", lazy: () => import("./probe").then((page) => ({ default: page.Notes })), permission: EDIT },
      { path: "/admin/probe/:id", lazy: () => import("./probe").then((page) => ({ default: page.NoteEditor })), permission: EDIT },
    ],
  },
});
