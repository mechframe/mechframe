// The UI kit's page (harness/web/kit.html): every part of the kit in its
// states, in the admin's look and the site's, on whichever theme
// <html data-theme> names. Playwright checks it (kernel/tests/e2e/kit.spec.ts):
// axe in every theme, each control's boundary, the focus rings with real Tab
// presses, the table's scroller and the save bar's room. Sample words only.
import "../../../themes/machined-dark/tokens.css";
import "../../../themes/machined-light/tokens.css";
import "../../../themes/new-release/tokens.css";
import "../../../themes/vibrant-mindz/tokens.css";
import "../../../kernel/web/src/app/frames.css";
import "./kit.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider, createBrowserRouter } from "react-router";

import {
  Accordion,
  Attention,
  BotFields,
  Button,
  Card,
  Chip,
  Dialog,
  EmptyState,
  Field,
  Icon,
  Input,
  LinkButton,
  LoadError,
  MarkdownEditor,
  Pill,
  Prose,
  QrCode,
  QuietLink,
  SaveBar,
  ScrollMemory,
  SaveConflict,
  SearchBox,
  SearchFields,
  SectionHistory,
  Select,
  StatCard,
  Switch,
  Table,
  Tabs,
  TextArea,
  ToastProvider,
  useBotProof,
  useToast,
  type Column,
  type HistoryVersion,
} from "@/kernel";

import { SharedParts } from "./parts";

type Person = { id: string; email: string; name: string; roles: string; joined: string; seen: string };

const PEOPLE: Person[] = [
  { id: "1", email: "ann.example@mechframe.test", name: "Ann Example", roles: "Owner, Editor", joined: "Nov 12, 2026", seen: "Today" },
  { id: "2", email: "bo.sample@mechframe.test", name: "Bo Sample", roles: "Member", joined: "Nov 14, 2026", seen: "Yesterday" },
  { id: "3", email: "cy.placeholder@mechframe.test", name: "Cy Placeholder", roles: "Moderator", joined: "Nov 15, 2026", seen: "2 days ago" },
];

const COLUMNS: Column<Person>[] = [
  { key: "name", header: "Name", cell: (person) => person.name },
  { key: "email", header: "Email", cell: (person) => person.email },
  { key: "roles", header: "Roles", cell: (person) => person.roles },
  { key: "joined", header: "Joined", cell: (person) => person.joined },
  { key: "seen", header: "Last seen", cell: (person) => person.seen },
  {
    key: "edit",
    header: "Actions",
    align: "end",
    cell: (person) => <Button size="small">Edit {person.name}</Button>,
  },
];

const PLAIN: Column<Person>[] = COLUMNS.slice(0, 5);

const HISTORY: HistoryVersion[] = [
  { number: 2, changed: ["name"], via: "form", saved_at: "2026-11-18T21:40:00Z", saved_by_id: "u1" },
  { number: 1, changed: ["description"], via: "form", saved_at: "2026-11-17T10:00:00Z", saved_by_id: "u1" },
];

/** A file's name with no space or hyphen in it: one word to the browser, wider than a note (KS15). */
const LONG_NAME = "a_file_name_with_no_space_in_it_that_goes_on_and_on_and_on_and_on_and_on_and_on_and_on.mp4";

function Toaster() {
  const toast = useToast();
  return (
    <>
      <Button
        onClick={() => {
          toast({ tone: "success", text: "Saved" });
        }}
      >
        Show a note
      </Button>
      <Button
        onClick={() => {
          toast({ tone: "danger", text: "That didn't work. Try again." });
        }}
      >
        Show a failure note
      </Button>
      <Button
        onClick={() => {
          toast({ tone: "success", text: `${LONG_NAME} is in the library.` });
        }}
      >
        Show a long name's note
      </Button>
    </>
  );
}

/** A note shown while the dialog is open: drawn over it, and its Close pressed there (M34). */
function DialogNote() {
  const toast = useToast();
  return (
    <Button
      onClick={() => {
        toast({ tone: "danger", text: "It couldn't be deleted. Try again." });
      }}
    >
      Try it
    </Button>
  );
}

const PROSE =
  "<h2>Who we are</h2><p>A crew from Boston making <strong>music</strong>, <em>poetry</em> and art. " +
  'See <a href="#site-look">the credits</a>.</p><blockquote><p>Sample words only.</p></blockquote>' +
  "<ul><li>One</li><li>Two</li></ul>";

function Writing() {
  const [body, setBody] = useState("## Who we are\n\nA crew from Boston making music.");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  return (
    <div className="kit-stack" data-kit="writing">
      <MarkdownEditor
        label="Page body"
        value={body}
        onChange={setBody}
        preview={() => Promise.resolve(PROSE)}
        previewTitle="About"
        previewNote="This is how the page looks on the site."
        hint="Markdown works here: ## for a heading, **bold**, *italic* and links."
      />
      <SearchFields
        title={title}
        description={description}
        onTitle={setTitle}
        onDescription={setDescription}
        fallbackTitle="About | UI kit"
        fallbackDescription="A crew from Boston making music."
        hint="Left empty, these use the title and the page's opening words."
      />
    </div>
  );
}

function AdminLook() {
  const [open, setOpen] = useState(true);
  const [on, setOn] = useState(true);
  const [pressed, setPressed] = useState(true);
  const bot = useBotProof();
  const [dialog, setDialog] = useState(false);
  return (
    <section className="mf-admin-look kit-section" aria-labelledby="admin-look">
      <h2 id="admin-look">The admin's look</h2>

      <h3>Locked fields</h3>
      <fieldset className="kit-row" disabled data-kit="locked">
        <legend className="mf-visually-hidden">Locked while it saves</legend>
        <Field label="A locked line">
          <Input defaultValue="Harbour at night" />
        </Field>
        <Field label="Locked words">
          <TextArea defaultValue="Painted from the sea wall." rows={2} />
        </Field>
        <Field label="A locked choice">
          <Select defaultValue="paintings">
            <option value="paintings">Paintings</option>
          </Select>
        </Field>
      </fieldset>

      <h3>Buttons</h3>
      <div className="kit-row">
        <Button variant="primary" data-kit-boundary="filled">
          Save and go live
        </Button>
        <Button>Discard</Button>
        <Button size="small">
          View site
          <Icon name="external" />
        </Button>
        <Button disabled>Not now</Button>
        <LinkButton to="/kit.html#tabs">Go to the tabs</LinkButton>
        <Button
          onClick={() => {
            setDialog(true);
          }}
        >
          Open a dialog
        </Button>
        <Toaster />
        <QuietLink to="/kit.html#tabs">Open the release</QuietLink>
      </div>
      {dialog ? (
        <Dialog
          title="Delete this role?"
          onClose={() => {
            setDialog(false);
          }}
        >
          <p className="mf-dialog-lead">No one holds it, so nothing else changes.</p>
          <DialogNote />
          <div className="mf-dialog-actions">
            <Button
              variant="primary"
              onClick={() => {
                setDialog(false);
              }}
            >
              Delete
            </Button>
            <Button
              onClick={() => {
                setDialog(false);
              }}
            >
              Keep it
            </Button>
          </div>
        </Dialog>
      ) : null}

      <h3 id="fields">Fields</h3>
      <div className="kit-grid">
        <Field label="Site name" hint="Shown in the title bar.">
          <Input defaultValue="MechFrame test site" data-kit-boundary="field" />
        </Field>
        <Field label="Contact email" error="That's not an email address.">
          <Input defaultValue="not an address" data-kit-boundary="field" />
        </Field>
        <Field label="Time zone">
          <Select defaultValue="ny" data-kit-boundary="field">
            <option value="ny">America/New_York</option>
            <option value="la">America/Los_Angeles</option>
          </Select>
        </Field>
        <Field label="Description">
          <TextArea placeholder="A line or two about the site" data-kit-boundary="field" />
        </Field>
        <Field label="Publish at" hint="The browser draws this field's calendar icon.">
          <Input type="datetime-local" defaultValue="2026-12-25T09:00" data-kit-date />
        </Field>
        <BotFields {...bot.fields} />
      </div>
      <SearchBox label="Search files" />
      <div className="kit-stack">
        <Switch label="Open sign-up" hint="Anyone can make an account." checked={on} onChange={setOn} />
        <Switch label="Direct messages" checked={false} onChange={() => undefined} />
      </div>

      <h3>Pills and chips</h3>
      <div className="kit-row">
        <Pill tone="success">Live</Pill>
        <Pill tone="warning">Processing</Pill>
        <Pill tone="danger">Can't play</Pill>
        <Pill>Draft</Pill>
        <Chip pressed={pressed} onPressedChange={setPressed} data-kit-boundary="pressed">
          Drafts
        </Chip>
        <Chip pressed={false} onPressedChange={() => undefined}>
          Scheduled
        </Chip>
      </div>

      <h3>Dashboard cards</h3>
      <div className="kit-grid">
        <StatCard
          label="Plays this week"
          value="1,284"
          line="Up 18% on last week"
          state={{ tone: "success", label: "Live" }}
          link={{ label: "Music", to: "/kit.html#tabs" }}
          level={3}
        />
      </div>

      <h3>Needs you</h3>
      <div className="kit-stack">
        <Attention
          tone="warning"
          what="The site has no description"
          why="Search engines show the home page's first words instead."
          action={{ label: "Write one", to: "/kit.html#fields" }}
        />
        <Attention tone="danger" what="Three jobs failed" why="Their mail wasn't sent." action={{ label: "See them", to: "/kit.html" }} />
        <Attention tone="warning" what="Two names aren't linked to a profile" why="Mark the collective's own name, so the list shows who's left to link." />
      </div>

      <h3>Cards, sections and tabs</h3>
      <div className="kit-stack">
        <Card title="Recent activity" actions={<LinkButton to="/kit.html" size="small">All activity</LinkButton>}>
          <p>Ann Example changed the site's name.</p>
        </Card>
        <Card title="Model">
          <Attention tone="warning" what="Anthropic doesn't list this model" why="Choose another, or use the host's model." />
        </Card>
        <Accordion id="kit-links" title="Streaming links" meta="Where else it plays: Spotify, Apple Music, YouTube, Amazon, SoundCloud, Bandcamp, Tidal or Deezer, one each.">
          <p>One link for each service.</p>
        </Accordion>
        <Accordion id="kit-transactional" title="TransactionalMailSettings" state={{ tone: "info", label: "Requires configuration" }}>
          <p>Mail goes out once the server is set.</p>
        </Accordion>
        <Accordion id="kit-mail" title="Mail" meta="SMTP, set">
          <p>Mail goes out through the site's SMTP server.</p>
        </Accordion>
        <Accordion id="kit-storage" title="Storage" state={{ tone: "danger", label: "Not set up" }}>
          <p>Files can't be uploaded until storage is set up.</p>
        </Accordion>
        <div id="tabs">
          <Tabs
            label="Settings"
            tabs={[
              { id: "site", label: "Site", panel: <p>The site's name and description.</p> },
              { id: "features", label: "Features", panel: <p>Which modules are on.</p> },
              { id: "system", label: "System", panel: <p>Jobs and services.</p> },
            ]}
          />
        </div>
        <SectionHistory version={2} labels={{ name: "Site name", description: "Description" }} load={() => Promise.resolve(HISTORY)} names={{ u1: "Ann Example" }} />
      </div>

      <h3>Tables</h3>
      <div className="kit-stack">
        <Card title="People" flush>
          <div data-kit="people">
            <Table caption="People" captionHidden columns={COLUMNS} rows={PEOPLE} rowKey={(person) => person.id} rowHeader="name" />
          </div>
        </Card>
        <Card title="Sign-ins" flush>
          <div data-kit="plain">
            <Table caption="Sign-ins" captionHidden columns={PLAIN} rows={PEOPLE} rowKey={(person) => person.id} />
          </div>
        </Card>
        <Card title="Roles of your own">
          <EmptyState title="No roles of your own yet" action={<Button size="small" icon="plus">New role</Button>}>
            Roles you make show here, beside the built-in ones.
          </EmptyState>
        </Card>
        <LoadError what="The jobs" error="The server didn't answer." onRetry={() => undefined} />
      </div>

      <h3>Writing</h3>
      <Writing />

      <SharedParts />

      <h3>Saving</h3>
      <div className="kit-stack">
        <SaveConflict
          conflict={{
            detail: "Someone else saved these settings since you opened them, and changed name too.",
            version: 3,
            at: "2026-11-18T21:40:00Z",
            conflicts: [{ field: "name", yours: "My name", theirs: "Their name" }],
          }}
          labels={{ name: "Site name" }}
          saving={false}
          onResolve={() => undefined}
          onCancel={() => undefined}
        />
        {Array.from({ length: 6 }, (_, at) => (
          <Field key={at} label={`Setting ${String(at + 1)}`}>
            <Input defaultValue={`Value ${String(at + 1)}`} />
          </Field>
        ))}
      </div>
      <SaveBar
        changes={open ? 2 : 0}
        saveLabel="Save and go live"
        onSave={() => {
          setOpen(false);
        }}
        onDiscard={() => {
          setOpen(false);
        }}
      />
    </section>
  );
}

function SiteLook() {
  return (
    <section className="kit-section mf-site-look" aria-labelledby="site-look">
      <h2 id="site-look">The site's look</h2>
      <div className="kit-row">
        <Button variant="primary">Sign in</Button>
        <Button>Use a passkey</Button>
      </div>
      <Field label="Email">
        <Input type="email" defaultValue="ann.example@mechframe.test" data-kit-boundary="field" />
      </Field>
      <h3>Sign-in's sizes</h3>
      <div className="kit-stack kit-narrow">
        <Button variant="strong" size="large" data-kit-boundary="filled">
          <Icon name="key" />
          Sign in with a passkey
        </Button>
        <Field label="Password" size="large" hint="At least 12 characters." aside={<a href="#site-look">Forgot password?</a>}>
          <Input type="password" defaultValue="quiet orbit lantern" data-kit-boundary="field" />
        </Field>
        <Button variant="primary" size="large" data-kit-boundary="filled">
          Create account
        </Button>
        <Button size="large">
          <Icon name="mail" />
          Email me a code instead
        </Button>
      </div>
      <h3>A QR code</h3>
      <QrCode value="otpauth://totp/UI%20kit:ann.example%40mechframe.test?secret=JBSWY3DPEHPK3PXP&issuer=UI%20kit" label="A sample QR code" size={160} />
      <h3>Someone's words</h3>
      <Prose html={PROSE} />
      <h3>The account's cards</h3>
      <Card title="Signed-in devices" description="Anywhere your account is open right now." actions={<Button>Sign out everywhere else</Button>}>
        <p>
          This device <Pill>Now</Pill> <Pill tone="success">On</Pill>
        </p>
      </Card>
    </section>
  );
}

function KitPage() {
  return (
    <main id="main" className="kit">
      <h1>UI kit</h1>
      <p>Every part of the kernel's kit, in its states. Sample words only.</p>
      <SiteLook />
      <AdminLook />
    </main>
  );
}

const router = createBrowserRouter([
  {
    path: "*",
    element: (
      <>
        <ScrollMemory />
        <KitPage />
      </>
    ),
  },
]);
const root = document.getElementById("root");
if (!root) throw new Error("The kit page has no #root.");
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);
