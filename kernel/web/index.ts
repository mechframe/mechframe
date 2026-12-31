/**
 * The kernel's web half: its public surface (SPEC.md section 6).
 *
 * Modules import from "@/kernel" only (and their tests from
 * "@/kernel/testing"). Everything else under kernel/web is private and may
 * change in any release. Built so far: the typed API client, `defineModule`
 * and the app shell (`mountApp`, the session, the guards, the slots, the
 * site, `<Seo>`), the UI kit (`src/ui/`) and the admin's `AdminPage`; K4
 * goes on with the screens.
 */
export { KERNEL_WEB_VERSION } from "./src/version";
export {
  ApiProblem,
  api,
  apiQueryOptions,
  createApiClient,
  useApiMutation,
  useApiQuery,
} from "./src/api/client";
export type { ApiClientOptions, KernelPaths, ProblemBody } from "./src/api/client";
export { defineModule, defineSite } from "./src/modules";
export type { ModuleDefinition, ModuleRoute, SiteAuthParts, SiteDefinition } from "./src/modules";
export type {
  AdminLinkEntry,
  CommentPartProps,
  ContentCommentsEntry,
  ContentReactionsEntry,
  ContentShareEntry,
  EditorToolEntry,
  IconName,
  Lazy,
  LazyOf,
  LinkEntry,
  LinkLoaders,
  OrderActionPartProps,
  OrderActionsEntry,
  ProseEmbedEntry,
  ReactionPartProps,
  RefReadiness,
  RefUploadEntry,
  RefUploader,
  SharePartProps,
  SignUpEntry,
  SignUpPartProps,
  SiteToolEntry,
  SlotName,
  Slots,
} from "./src/slots/types";

export { mountApp } from "./src/app/mount";
// The frame's account links, for a site's own header (`defineSite({ header })`, decision 0048),
// and a part a page draws after the site frame's footer (`dev plans/contracts/after-footer.md`).
export { AfterFooter, SiteAccountLinks } from "./src/app/frames";
/** The 404 page, for a module's public page whose content isn't there (pages, blog). */
export { NotFound } from "./src/app/pages/KernelPages";
export type { AppOptions } from "./src/app/mount";
export type { AdminSection } from "./src/app/context";
export { ADMIN_SECTIONS } from "./src/slots/sidebar";

export { useSession, useSignOut } from "./src/session/session";
// Where the session lives in the query cache, for a part that must know who's signed in
// at the moment it acts, not at its last render (`reactions`' writes, decision 0068).
export { SESSION_KEY } from "./src/session/session";
export type { Session, SessionUser } from "./src/session/session";
// One permission, or any one of several (decision 0097), and whether someone holds it.
export { holds } from "./src/session/permission";
export type { Permission } from "./src/session/permission";
export { RequireAuth, RequirePermission } from "./src/guards/guards";
// The sign-in page's address that brings the person back to a path on this site.
export { signInFor } from "./src/guards/next";
export { SLOT_LINKS, useSlot, SlotOutlet } from "./src/slots/slots";
// Where an admin page offers to share what it's about (`content.share`, decision 0067).
export { ShareParts } from "./src/slots/ShareParts";
export type { ShareProps } from "./src/slots/ShareParts";
// Where a public page draws reactions under one of its things (`content.reactions`, decision 0068).
export { ReactionParts } from "./src/slots/ReactionParts";
export type { ReactionProps } from "./src/slots/ReactionParts";
// Where a public page draws the comments under one of its things (`content.comments`, decision 0069).
export { CommentParts } from "./src/slots/CommentParts";
export type { CommentProps } from "./src/slots/CommentParts";
export { OrderActionParts } from "./src/slots/OrderActionParts";
export { useModuleEnabled, useSite } from "./src/site/site";
export type { Site } from "./src/site/site";
// A third-party script or iframe held for the visitor's consent (hook 6, decision 0052).
export { CONSENT_COOKIE, ConsentGate, useConsent } from "./src/consent/consent";
export type { Consent, ConsentCategory, ConsentGateProps } from "./src/consent/consent";
// Light and dark, on a site that offers both (decision 0148): the button for a site's own header,
// and the choice itself for a part of its own. Null, and nothing drawn, on a site that names one theme.
export { ColorSchemeButton } from "./src/scheme/ColorSchemeButton";
export type { ColorSchemeButtonProps } from "./src/scheme/ColorSchemeButton";
export { useColorScheme } from "./src/scheme/colorScheme";
export type { ColorScheme, ColorSchemeChoice } from "./src/scheme/colorScheme";
// Whether this person may open a locked thing, and how to get in until they can (hook 9, decision 0052).
export { useAccess } from "./src/access/access";
export type { Access, AccessOffer } from "./src/access/access";
// A settings section's admin form, for a module's admin.settings.section part (K4.8).
export { useSettings } from "./src/settings/useSettings";
export type { SaveOutcome, SettingsForm, SettingsValues } from "./src/settings/useSettings";
// The AI's problems in the editor's words, for a module's own AI task (a generated cover, decision 0065).
export { sayAi } from "./src/ai/words";
export { Seo } from "./src/seo/Seo";
export type { SeoProps } from "./src/seo/Seo";

// A file sent straight to the bucket on a `kernel.uploads` ticket, whole or in parts,
// what drops sent again (decisions 0080 and 0115).
export { UploadStopped, sendFile } from "./src/uploads/send";
export type { PartLink, SendOptions, SendTicket } from "./src/uploads/send";

// An editor's versions and the trash (hook 15, decision 0134): the History button, and the
// note after a delete, with its Undo.
export { History } from "./src/revisions/History";
export type { HistoryProps, VersionBack } from "./src/revisions/History";
export { useTrashNote } from "./src/revisions/useTrashNote";
export type { TrashedThing } from "./src/revisions/useTrashNote";

// The admin's page header, for a module's admin pages too (K4.6, decision 0044).
export { AdminPage } from "./src/admin/AdminPage";
export type { AdminPageProps } from "./src/admin/AdminPage";

// The UI kit (K4 contract §4 item 4; src/ui/README.md).
export * from "./src/ui";
