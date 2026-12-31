/**
 * The Activity page's words for the kernel's audit actions (`KERNEL_ACTIONS`
 * in `kernel/backend/kernel/audit.py`), as staff read them beside who did
 * each, and the kinds its filter stands for (VM Website `AdminActivity.dc.html`).
 *
 * A kind is a set of actions and prefixes, which the staff's log takes as
 * several `action`s at once. The board's Content and Money are modules'
 * actions, which have no kind until the modules declare theirs: they show
 * under All, their kind named after the module.
 */
import { DONE } from "../account/Activity";

/** What an action says, given the name of whom it concerns. */
type Words = string | ((subject: string) => string);

const STAFF: Readonly<Record<string, Words>> = {
  "auth.session_ended": "Signed a device out",
  "auth.second_factor_undone": "Removed a second factor from its email",
  "auth.user.removed_unverified": "Removed an unconfirmed account",
  "auth.user.deleted": "Deleted an account its owner asked to delete",
  "auth.user.suspended": (subject) => `Suspended ${subject}`,
  "auth.user.restored": (subject) => `Restored ${subject}`,
  "auth.user.roles_changed": (subject) => `Changed ${subject}'s roles`,
  "auth.user.second_factor_reminded": (subject) => `Reminded ${subject} to set up a second factor`,
  "auth.name_changed": (subject) => `Changed ${subject}'s name`,
  "auth.user.owner_link_issued": (subject) => `Gave ${subject} an owner's link from the server`,
  "auth.invite.sent": "Invited someone",
  "auth.invite.resent": "Sent an invite again",
  "auth.invite.revoked": "Took back an invite",
  "auth.role.created": "Created a role",
  "auth.role.changed": "Changed a role",
  "auth.role.deleted": "Deleted a role",
  "kernel.settings_saved": "Saved settings",
  "auth.oauth_keys_saved": "Saved a sign-in provider's keys",
  "auth.oauth_keys_removed": "Removed a sign-in provider's keys",
  "kernel.module.enabled": "Switched a module on",
  "kernel.module.disabled": "Switched a module off",
  "kernel.job.retried": "Retried a failed job",
  "kernel.job.discarded": "Discarded a failed job",
  "kernel.term.created": "Added a term",
  "kernel.term.changed": "Changed a term",
  "kernel.term.deleted": "Deleted a term",
  "kernel.writing_style.created": "Made a writing style",
  "kernel.writing_style.changed": "Changed a writing style",
  "kernel.writing_style.deleted": "Deleted a writing style",
  "kernel.revision.restored": "Brought back an earlier version",
  "kernel.trash.added": "Moved something to the trash",
  "kernel.trash.restored": "Took something back out of the trash",
  "kernel.trash.let_go": "Let something in the trash go for good",
  "kernel.seed.ran": "Loaded the seed data",
  "kernel.recovery.settled": "Put the site back from a copy",
  "kernel.moderation.dismissed": "Dismissed a report",
  "kernel.moderation.hidden": "Hid something reported",
  "kernel.moderation.deleted": "Deleted something reported",
  "kernel.moderation.timed_out": (subject) => `Timed out ${subject}`,
  "kernel.moderation.time_out_lifted": (subject) => `Lifted ${subject}'s time-out`,
};

/** "Signed in", "Suspended Ann Example"; an action the kernel doesn't know, by its name. */
export function whatHappened(action: string, subject: string): string {
  const words = STAFF[action] ?? DONE[action];
  if (words === undefined) return action;
  return typeof words === "string" ? words : words(subject);
}

export type Kind = { label: string; actions: readonly string[] };

export const KINDS: readonly Kind[] = [
  {
    label: "Sign-in",
    actions: [
      "auth.sign_in",
      "auth.code_sent",
      "auth.second_factor",
      "auth.step_up",
      "auth.sign_out",
      "auth.session_ended",
      "auth.password_reset_requested",
      "auth.password_reset",
      "auth.password_changed",
      "auth.email_change_requested",
      "auth.email_changed",
      "auth.email_restored",
      "auth.totp_setup_started",
      "auth.totp_confirmed",
      "auth.totp_removed",
      "auth.recovery_codes_replaced",
      "auth.passkey_registration_started",
      "auth.passkey_added",
      "auth.passkey_renamed",
      "auth.passkey_removed",
      "auth.second_factor_undone",
      "auth.identity_linked",
      "auth.identity_unlinked",
    ],
  },
  {
    label: "Accounts and roles",
    actions: [
      "auth.sign_up",
      "auth.email_verified",
      "auth.verification_resent",
      "auth.data_export_requested",
      "auth.data_export_ready",
      "auth.data_export_downloaded",
      "auth.deletion_scheduled",
      "auth.deletion_cancelled",
      "auth.name_changed",
      "auth.user.",
      "auth.role.",
      "auth.invite.",
    ],
  },
  { label: "Moderation", actions: ["kernel.moderation."] },
  { label: "Settings", actions: ["kernel.settings_saved", "auth.oauth_keys_saved", "auth.oauth_keys_removed", "kernel.module.", "kernel.job.", "kernel.seed.", "kernel.recovery.", "kernel.writing_style."] },
  { label: "Terms", actions: ["kernel.term."] },
  { label: "Versions and trash", actions: ["kernel.revision.", "kernel.trash."] },
];

function holds(kind: Kind, action: string): boolean {
  return kind.actions.some((each) => (each.endsWith(".") ? action.startsWith(each) : action === each));
}

/** An action's kind: the kernel's, else its module's name ("blog.post_published" → "Blog"). */
export function kindOf(action: string): string {
  const kind = KINDS.find((each) => holds(each, action));
  if (kind) return kind.label;
  const owner = action.split(".")[0] ?? action;
  return owner.charAt(0).toUpperCase() + owner.slice(1);
}
