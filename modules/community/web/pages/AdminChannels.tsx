// Community › Channels, /admin/community (`dev plans/contracts/community.md` §2, The
// web; VM Website's AdminChannels board): the open channels in the order everyone sees,
// dragged (or moved with Move up and Move down from the keyboard) to change it; each
// one's kind and who posts; New channel and Edit channel (name, topic, who reads, who
// posts, slow mode, what it posts by itself), Archive and Restore; and Community
// settings, for those who may save settings: "Anyone can join" as a line naming the
// kernel's sign-up mode with a link to Settings › Site, and when a message waits for a
// moderator. Direct messages are 0.2.0's, so their switches aren't drawn yet.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type DragEvent, type SubmitEvent } from "react";
import { Link } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Button,
  Card,
  Dialog,
  Field,
  Icon,
  Input,
  LoadError,
  SaveBar,
  SaveConflict,
  Select,
  Switch,
  TextArea,
  buttonClass,
  failureWords,
  useSession,
  useSettings,
  useToast,
} from "@/kernel";

import {
  ARCHIVE,
  CHANNEL,
  CHANNELS,
  ORDER,
  RESTORE,
  ROLES,
  ROLES_READ,
  SETTINGS,
  api,
  keys,
  readOverview,
  useApiQuery,
  useKernelQuery,
  type AdminChannel,
  type Announceable,
  type ChannelIn,
} from "../api";
import "../community.css";

type Read = NonNullable<ChannelIn["read"]>;
type Post = NonNullable<ChannelIn["post"]>;
type Role = { id: string; name: string };

const READS: [Read, string][] = [
  ["everyone", "Everyone, signed in or not"],
  ["members", "Signed-in members"],
  ["roles", "Some roles"],
  ["entitled", "A plan's members"],
];
const POSTS: [Post, string][] = [
  ["members", "Signed-in members"],
  ["roles", "Some roles"],
  ["nobody", "Nobody: only what it posts by itself"],
];
const SLOW: [number, string][] = [
  [0, "Off"],
  [5, "5 seconds"],
  [10, "10 seconds"],
  [30, "30 seconds"],
  [60, "1 minute"],
  [120, "2 minutes"],
  [300, "5 minutes"],
  [600, "10 minutes"],
  [900, "15 minutes"],
  [1800, "30 minutes"],
  [3600, "1 hour"],
  [7200, "2 hours"],
  [21600, "6 hours"],
];
const SIGN_UP: Record<string, string> = {
  open: "Anyone can make an account and join.",
  invite: "Only someone with an invite can make an account.",
  closed: "Nobody can make an account: sign-up is closed.",
};
const SETTING_LABELS: Record<string, string> = {
  hold_new_member_links: "Links from new members wait for a moderator",
  new_member_days: "Days a member counts as new",
  hold_repeats: "Repeated messages wait for a moderator",
  badges: "Badges",
  member_badge: "A member's badge",
};

function roleName(id: string, roles: readonly Role[] | undefined): string {
  const found = roles?.find((role) => role.id === id);
  if (found) return found.name;
  const spaced = id.replace(/-/g, " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

function rolesWords(ids: readonly string[], roles: readonly Role[] | undefined): string {
  return ids.length ? ids.map((id) => roleName(id, roles)).join(", ") : "No role chosen";
}

/** Who posts there, as the board's rows say it: "Signed-in members", "The collective only". */
function postWords(channel: Pick<AdminChannel, "post" | "post_roles">, roles?: readonly Role[]): string {
  if (channel.post === "members") return "Signed-in members";
  if (channel.post === "nobody") return "Nobody: it posts by itself";
  if (channel.post_roles.length === 1 && channel.post_roles[0] === "artist") return "The collective only";
  return `${rolesWords(channel.post_roles, roles)} only`;
}

function readWords(channel: Pick<AdminChannel, "read" | "read_roles">, roles?: readonly Role[]): string | null {
  if (channel.read === "members") return "Read by signed-in members";
  if (channel.read === "roles") return `Read by ${rolesWords(channel.read_roles, roles)}`;
  if (channel.read === "entitled") return "Read by a plan's members";
  return null;
}

type RowProps = {
  channel: AdminChannel;
  index: number;
  count: number;
  /** The id of the channel being dragged: the list may change before the drop (CodeRabbit on #214). */
  dragging: string | null;
  disabled: boolean;
  roles: readonly Role[] | undefined;
  onDragging: (id: string | null) => void;
  onDrop: (onto: string) => void;
  onMove: (from: number, to: number) => void;
  onEdit: (channel: AdminChannel) => void;
};

function ChannelRow({ channel, index, count, dragging, disabled, roles, onDragging, onDrop, onMove, onEdit }: RowProps) {
  const drop = (event: DragEvent<HTMLLIElement>) => {
    event.preventDefault();
    onDrop(channel.id);
  };
  const reads = readWords(channel, roles);
  return (
    <li
      className={`mf-channels-row${dragging === channel.id ? " mf-channels-row--dragged" : ""}`}
      draggable={!disabled}
      onDragStart={(event) => {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", channel.slug);
        onDragging(channel.id);
      }}
      onDragEnd={() => {
        onDragging(null);
      }}
      onDragOver={(event) => {
        if (dragging !== null && !disabled) event.preventDefault();
      }}
      onDrop={drop}
    >
      <span className="mf-channels-handle">
        <span className="mf-channels-grip" aria-hidden="true" title="Drag to reorder">
          <Icon name="grip" />
        </span>
        <span className="mf-channels-order">
          <Button
            size="small"
            icon="chevron-down"
            className="mf-channels-up"
            aria-label={`Move #${channel.slug} up`}
            disabled={disabled || index === 0}
            onClick={() => {
              onMove(index, index - 1);
            }}
          />
          <Button
            size="small"
            icon="chevron-down"
            aria-label={`Move #${channel.slug} down`}
            disabled={disabled || index === count - 1}
            onClick={() => {
              onMove(index, index + 1);
            }}
          />
        </span>
      </span>
      <span className="mf-channels-name">
        <span className="mf-channels-slug">#{channel.slug}</span>
        {channel.topic ? <span className="mf-channels-line">{channel.topic}</span> : null}
      </span>
      <span className="mf-channels-cell">{channel.announces.length ? "Posts by itself" : "Chat"}</span>
      <span className="mf-channels-cell">
        {postWords(channel, roles)}
        {reads ? <span className="mf-channels-line">{reads}</span> : null}
      </span>
      <Button
        size="small"
        aria-label={`Edit #${channel.slug}`}
        onClick={() => {
          onEdit(channel);
        }}
      >
        Edit
      </Button>
    </li>
  );
}

type Draft = {
  slug: string;
  topic: string;
  read: Read;
  post: Post;
  read_roles: string[];
  post_roles: string[];
  slow_seconds: number;
  announces: string[];
};

const BLANK: Draft = { slug: "", topic: "", read: "everyone", post: "members", read_roles: [], post_roles: [], slow_seconds: 0, announces: [] };

function draftOf(channel: AdminChannel): Draft {
  return {
    slug: channel.slug,
    topic: channel.topic ?? "",
    read: channel.read as Read,
    post: channel.post as Post,
    read_roles: [...channel.read_roles],
    post_roles: [...channel.post_roles],
    slow_seconds: channel.slow_seconds,
    announces: [...channel.announces],
  };
}

/** Roles to tick from the roles read, or their keys typed where the person may not read them. */
function RolePicker({ label, value, roles, error, onChange }: { label: string; value: string[]; roles: readonly Role[] | undefined; error: string | undefined; onChange: (next: string[]) => void }) {
  // The words as typed, commas and spaces kept; null shows the roles as they stand.
  const [typed, setTyped] = useState<string | null>(null);
  if (!roles) {
    return (
      <Field label={label} hint="The roles' keys, separated by commas, like artist, moderator." error={error}>
        <Input
          value={typed ?? value.join(", ")}
          onChange={(event) => {
            setTyped(event.target.value);
            onChange(
              event.target.value
                .split(",")
                .map((each) => each.trim())
                .filter(Boolean),
            );
          }}
          onBlur={() => {
            setTyped(null);
          }}
        />
      </Field>
    );
  }
  // Every role stored on it stays in sight to take off: "member" though it isn't offered, and
  // one the roles no longer list (CodeRabbit on #214).
  const ticks = [
    ...roles.filter((role) => role.id !== "member" || value.includes(role.id)),
    ...value.filter((id) => !roles.some((role) => role.id === id)).map((id) => ({ id, name: id })),
  ];
  return (
    <fieldset className="mf-channels-ticks">
      <legend className="mf-field-label">{label}</legend>
      {ticks.map((role) => (
          <label key={role.id} className="mf-channels-tick">
            <input
              type="checkbox"
              checked={value.includes(role.id)}
              onChange={(event) => {
                onChange(event.target.checked ? [...value, role.id] : value.filter((id) => id !== role.id));
              }}
            />
            {role.name}
          </label>
        ))}
      {error ? <p className="mf-community-error">{error}</p> : null}
    </fieldset>
  );
}

type EditProps = {
  channel: AdminChannel | null;
  announceable: readonly Announceable[];
  roles: readonly Role[] | undefined;
  onClose: () => void;
};

function EditChannel({ channel, announceable, roles, onClose }: EditProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [opened] = useState<Draft>(() => (channel ? draftOf(channel) : BLANK));
  const [draft, setDraft] = useState<Draft>(opened);
  // The version the draft edits: a save sends it; someone else's save since is offered back (CodeRabbit on #214).
  const [version, setVersion] = useState(channel?.version ?? null);
  const [theirs, setTheirs] = useState<AdminChannel | null>(null);
  // What's on its way, named on its button (CodeRabbit on #214).
  const [busy, setBusy] = useState<"save" | "archive" | null>(null);
  // Dropping a changed draft asks first.
  const [dropping, setDropping] = useState(false);
  const changed = JSON.stringify(draft) !== JSON.stringify(opened);
  const leave = () => {
    if (changed && !busy) setDropping(true);
    else onClose();
  };
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState<string | null>(null);
  const change = (patch: Partial<Draft>) => {
    setDraft((now) => ({ ...now, ...patch }));
  };

  const after = async () => {
    await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", CHANNELS] }), queryClient.invalidateQueries({ queryKey: keys.overview })]);
  };

  const save = (event?: SubmitEvent<HTMLFormElement>, over?: number) => {
    event?.preventDefault();
    if (!draft.slug.trim()) {
      setErrors({ slug: "A channel needs a name." });
      return;
    }
    const body: ChannelIn = {
      slug: draft.slug.trim(),
      topic: draft.topic.trim() || null,
      read: draft.read,
      post: draft.post,
      read_roles: draft.read === "roles" ? draft.read_roles : [],
      post_roles: draft.post === "roles" ? draft.post_roles : [],
      slow_seconds: draft.slow_seconds,
      announces: draft.announces,
      ...(channel ? { version: over ?? version } : {}),
    };
    setBusy("save");
    setErrors({});
    setProblem(null);
    setTheirs(null);
    setDropping(false);
    void (async () => {
      try {
        if (channel) await api.PUT(CHANNEL, { params: { path: { id: channel.id } }, body });
        else await api.POST(CHANNELS, { body });
        await after();
        toast({ tone: "success", text: channel ? `#${body.slug} is saved.` : `#${body.slug} is open.` });
        onClose();
      } catch (error) {
        if (error instanceof ApiProblem && error.code === "community.channel_changed") {
          setTheirs(error.extra.channel as AdminChannel);
        } else if (error instanceof ApiProblem && error.code === "community.slug_taken") {
          setErrors({ slug: error.detail || "Another channel has that name." });
        } else if (error instanceof ApiProblem && Object.keys(error.errors).length) {
          const found: Record<string, string> = {};
          for (const [key, said] of Object.entries(error.errors)) {
            const field = key.replace(/^body\./, "").split(".")[0] ?? key;
            found[field] = said.join(" ");
          }
          setErrors(found);
        } else {
          setProblem(error instanceof ApiProblem && error.detail ? error.detail : failureWords(error));
        }
        setBusy(null);
      }
    })();
  };

  const archive = () => {
    if (!channel) return;
    setBusy("archive");
    void (async () => {
      try {
        await api.POST(ARCHIVE, { params: { path: { id: channel.id } } });
        await after();
        toast({ tone: "success", text: `#${channel.slug} is archived. Its messages are kept.` });
        onClose();
      } catch (error) {
        setProblem(failureWords(error));
        setBusy(null);
      }
    })();
  };

  return (
    <Dialog title={channel ? "Edit channel" : "New channel"} onClose={leave} wide>
      <form
        onSubmit={(event) => {
          save(event);
        }}
        className="mf-channels-form"
      >
        <Field label="Name" hint="Lowercase, words joined by dashes. It's the channel's address too." error={errors.slug}>
          <Input
            value={draft.slug}
            maxLength={40}
            onChange={(event) => {
              change({ slug: event.target.value.toLowerCase() });
            }}
          />
        </Field>
        <Field label="Topic" hint="A line under its name." error={errors.topic}>
          <TextArea
            rows={2}
            maxLength={200}
            value={draft.topic}
            onChange={(event) => {
              change({ topic: event.target.value });
            }}
          />
        </Field>
        <Field label="Who can read" error={errors.read}>
          <Select
            value={draft.read}
            onChange={(event) => {
              change({ read: event.target.value as Read });
            }}
          >
            {READS.map(([key, words]) => (
              <option key={key} value={key}>
                {words}
              </option>
            ))}
          </Select>
        </Field>
        {draft.read === "roles" ? (
          <RolePicker
            label="The roles that read it"
            value={draft.read_roles}
            roles={roles}
            error={errors.read_roles}
            onChange={(next) => {
              change({ read_roles: next });
            }}
          />
        ) : null}
        {draft.read === "entitled" ? <p className="mf-community-quiet">Members whose plan includes this channel read it. A plan says which channels it opens.</p> : null}
        <Field label="Who can post" hint="Among those who can read it." error={errors.post}>
          <Select
            value={draft.post}
            onChange={(event) => {
              change({ post: event.target.value as Post });
            }}
          >
            {POSTS.map(([key, words]) => (
              <option key={key} value={key}>
                {words}
              </option>
            ))}
          </Select>
        </Field>
        {draft.post === "roles" ? (
          <RolePicker
            label="The roles that post in it"
            value={draft.post_roles}
            roles={roles}
            error={errors.post_roles}
            onChange={(next) => {
              change({ post_roles: next });
            }}
          />
        ) : null}
        <Field label="Slow mode: time between someone's messages" hint="Staff who run the channels aren't slowed." error={errors.slow_seconds}>
          <Select
            value={String(draft.slow_seconds)}
            onChange={(event) => {
              change({ slow_seconds: Number(event.target.value) });
            }}
          >
            {(SLOW.some(([seconds]) => seconds === draft.slow_seconds) ? SLOW : [...SLOW, [draft.slow_seconds, `${String(draft.slow_seconds)} seconds`] as [number, string]]).map(([seconds, words]) => (
              <option key={seconds} value={seconds}>
                {words}
              </option>
            ))}
          </Select>
        </Field>
        {announceable.length || draft.announces.length ? (
          <fieldset className="mf-channels-ticks">
            <legend className="mf-field-label">Posts by itself when there is</legend>
            {[
              ...announceable,
              // A type it announces that's no longer offered stays in sight, to untick (CodeRabbit on #214).
              ...draft.announces.filter((type) => !announceable.some((each) => each.type === type)).map((type) => ({ type, label: type })),
            ].map((each) => (
              <label key={each.type} className="mf-channels-tick">
                <input
                  type="checkbox"
                  checked={draft.announces.includes(each.type)}
                  onChange={(event) => {
                    change({ announces: event.target.checked ? [...draft.announces, each.type] : draft.announces.filter((type) => type !== each.type) });
                  }}
                />
                <span>
                  Something new in {each.label}
                  {each.type === "blog.post" ? <span className="mf-community-quiet"> (a post its writer sends to the community)</span> : null}
                </span>
              </label>
            ))}
            {errors.announces ? <p className="mf-community-error">{errors.announces}</p> : null}
          </fieldset>
        ) : null}
        {problem ? (
          <p className="mf-community-error" role="alert">
            {problem}
          </p>
        ) : null}
        {theirs ? (
          <div className="mf-community-error" role="alert">
            <p>Someone saved #{theirs.slug} since you opened it.</p>
            <div className="mf-channels-row-actions">
              <Button
                size="small"
                onClick={() => {
                  setDraft(draftOf(theirs));
                  setVersion(theirs.version);
                  setTheirs(null);
                }}
              >
                Start from theirs
              </Button>
              <Button
                size="small"
                onClick={() => {
                  setVersion(theirs.version);
                  save(undefined, theirs.version);
                }}
              >
                Save mine over theirs
              </Button>
            </div>
          </div>
        ) : null}
        {dropping ? (
          <div className="mf-community-note" role="alert">
            <p>Drop your changes to {channel ? `#${channel.slug}` : "the new channel"}?</p>
            <div className="mf-channels-row-actions">
              <Button size="small" onClick={onClose}>
                Drop them
              </Button>
              <Button
                size="small"
                onClick={() => {
                  setDropping(false);
                }}
              >
                Keep editing
              </Button>
            </div>
          </div>
        ) : null}
        <div className="mf-dialog-actions mf-channels-actions">
          {channel ? (
            <Button className="mf-channels-archive" disabled={busy !== null} onClick={archive}>
              {busy === "archive" ? "Archiving…" : "Archive channel"}
            </Button>
          ) : null}
          <Button onClick={leave}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy !== null}>
            {busy === "save" ? (channel ? "Saving…" : "Opening…") : channel ? "Save" : "Open the channel"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function badgeList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((each): each is string => typeof each === "string") : ["artist"];
}

type SignUpRead = { mode: string | undefined; failed: unknown; retry: () => void };

function CommunitySettings({ roles, signUp }: { roles: readonly Role[] | undefined; signUp: SignUpRead }) {
  const form = useSettings("community");
  const toast = useToast();
  const [typedDays, setTypedDays] = useState<string | null>(null);
  if (form.read === "failed") return <LoadError what="Community's settings" error={form.problem} onRetry={form.retry} inline />;
  if (form.read === "loading") return <p className="mf-community-quiet">Loading…</p>;
  const days = typeof form.values.new_member_days === "number" ? form.values.new_member_days : 7;
  const changed = Object.keys(form.changes);
  return (
    <Card title="Community settings" level={2}>
      <div className="mf-channels-settings">
        <div className="mf-channels-join">
          <span className="mf-field-label">Anyone can join</span>
          {signUp.mode === undefined && signUp.failed ? (
            <LoadError what="The sign-up mode" error={signUp.failed} onRetry={signUp.retry} inline>
              <Link to="/admin/settings">Change it in Settings › Site</Link>
            </LoadError>
          ) : (
            <span>
              {signUp.mode ? (SIGN_UP[signUp.mode] ?? `Sign-up is ${signUp.mode}.`) : "Reading the sign-up mode…"} <Link to="/admin/settings">Change it in Settings › Site</Link>
            </span>
          )}
        </div>
        <div className="mf-switch-rows">
          <Switch
            label={SETTING_LABELS.hold_new_member_links}
            hint={`Until they've been around for ${days === 1 ? "1 day" : `${String(days)} days`}.`}
            checked={form.values.hold_new_member_links !== false}
            onChange={(on) => {
              form.set("hold_new_member_links", on);
            }}
          />
          <Switch
            label={SETTING_LABELS.hold_repeats}
            hint="The same words as one of their last three in a channel, within 10 minutes."
            checked={form.values.hold_repeats !== false}
            onChange={(on) => {
              form.set("hold_repeats", on);
            }}
          />
        </div>
        <Field label={SETTING_LABELS.new_member_days} hint="1 to 90." error={form.errors.new_member_days}>
          <Input
            type="number"
            inputMode="numeric"
            min={1}
            max={90}
            value={typedDays ?? String(days)}
            onChange={(event) => {
              const words = event.target.value;
              setTypedDays(words);
              if (/^\d+$/.test(words)) form.set("new_member_days", Number.parseInt(words, 10));
            }}
            onBlur={() => {
              setTypedDays(null);
            }}
          />
        </Field>
        <RolePicker
          label="Badges: the roles whose name shows beside a member's (their holders are the Artists)"
          value={badgeList(form.values.badges)}
          roles={roles}
          error={form.errors.badges}
          onChange={(next) => {
            form.set("badges", next);
          }}
        />
        <Field label={SETTING_LABELS.member_badge} hint="Beside a member who holds none of those roles." error={form.errors.member_badge}>
          <Input
            maxLength={30}
            value={typeof form.values.member_badge === "string" ? form.values.member_badge : ""}
            onChange={(event) => {
              form.set("member_badge", event.target.value);
            }}
          />
        </Field>
        {form.conflict ? (
          <SaveConflict conflict={form.conflict} labels={SETTING_LABELS} saving={form.saving} onResolve={(choices) => void form.resolve(choices)} onCancel={form.dropConflict} />
        ) : null}
      </div>
      {form.dirty ? (
        <SaveBar
          changes={changed.length}
          what={changed.map((key) => SETTING_LABELS[key] ?? key).join(", ")}
          saving={form.saving}
          onDiscard={form.discard}
          onSave={() =>
            void form.save().then((outcome) => {
              if (outcome.status === "saved") toast({ tone: "success", text: "Community's settings are saved." });
            })
          }
        />
      ) : null}
    </Card>
  );
}

export default function AdminChannels() {
  const session = useSession();
  const signedIn = session.status === "signed-in" ? session : null;
  const readsRoles = signedIn?.can(ROLES_READ) ?? false;
  const settles = signedIn?.can(SETTINGS) ?? false;
  const queryClient = useQueryClient();
  const toast = useToast();
  const listed = useApiQuery("get", CHANNELS);
  const rolesRead = useKernelQuery("get", ROLES, undefined, { enabled: readsRoles });
  const overview = useQuery({ queryKey: keys.overview, queryFn: readOverview, enabled: settles, staleTime: 30_000 });
  const [dragging, setDragging] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // The editor open, as one instance: a save or archive that ends after it closed closes only itself (CodeRabbit on #214).
  const [editing, setEditing] = useState<{ channel: AdminChannel | "new"; key: number } | null>(null);
  const opened = useRef(0);
  const edit = (channel: AdminChannel | "new") => {
    opened.current += 1;
    setEditing({ channel, key: opened.current });
  };
  const [moved, setMoved] = useState<AdminChannel[] | null>(null);
  const roles: Role[] | undefined = rolesRead.data?.roles.map((role) => ({ id: role.id, name: role.name }));

  // The whole page only with nothing to show: a read again that fails keeps an open editor and its draft (CodeRabbit on #214).
  if (listed.error && !listed.data) {
    return (
      <AdminPage page="Channels" title="Channels">
        <LoadError what="The channels" error={listed.error} onRetry={() => void listed.refetch()} />
      </AdminPage>
    );
  }
  if (!listed.data) return null;
  const open = listed.data.items.filter((each) => !each.archived);
  const archived = listed.data.items.filter((each) => each.archived);
  const shown = moved ?? open;

  function move(from: number, to: number) {
    if (to < 0 || to >= shown.length || from === to) return;
    const next = [...shown];
    const [taken] = next.splice(from, 1);
    if (!taken) return;
    next.splice(to, 0, taken);
    setMoved(next);
    setSaving(true);
    void (async () => {
      try {
        const { data } = await api.PUT(ORDER, { body: { ids: next.map((each) => each.id) } });
        if (data) queryClient.setQueryData(["get", CHANNELS], data);
        await queryClient.invalidateQueries({ queryKey: keys.overview });
        toast({ tone: "success", text: `#${taken.slug} is number ${String(to + 1)} now.` });
      } catch (error) {
        toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "The order didn't save. Try again." });
        await listed.refetch();
      } finally {
        setMoved(null);
        setSaving(false);
      }
    })();
  }

  function dropOnto(onto: string) {
    const from = shown.findIndex((each) => each.id === dragging);
    const to = shown.findIndex((each) => each.id === onto);
    setDragging(null);
    if (from >= 0 && to >= 0) move(from, to);
  }

  function restore(channel: AdminChannel) {
    void (async () => {
      try {
        await api.POST(RESTORE, { params: { path: { id: channel.id } } });
        await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", CHANNELS] }), queryClient.invalidateQueries({ queryKey: keys.overview })]);
        toast({ tone: "success", text: `#${channel.slug} is open again, last in the order.` });
      } catch (error) {
        toast({ tone: "danger", text: failureWords(error) });
      }
    })();
  }

  return (
    <AdminPage
      page="Channels"
      title="Channels"
      lead="Where the community talks. Drag to change the order everyone sees."
      actions={
        <>
          <Link to="/community" className={buttonClass({})} target="_blank" rel="noreferrer">
            View Community
          </Link>
          <Button
            variant="primary"
            icon="plus"
            onClick={() => {
              edit("new");
            }}
          >
            New channel
          </Button>
        </>
      }
    >
      {listed.error ? <LoadError what="The channels" error={listed.error} onRetry={() => void listed.refetch()} inline /> : null}
      {shown.length ? (
        <Card flush>
          <div className="mf-channels-table">
            <div className="mf-channels-head" aria-hidden="true">
              <span />
              <span>Channel</span>
              <span>Kind</span>
              <span>Who posts</span>
              <span />
            </div>
            <ol className="mf-channels-list" aria-label="Channels, in order">
              {shown.map((channel, index) => (
                <ChannelRow
                  key={channel.id}
                  channel={channel}
                  index={index}
                  count={shown.length}
                  dragging={dragging}
                  disabled={saving}
                  roles={roles}
                  onDragging={setDragging}
                  onDrop={dropOnto}
                  onMove={move}
                  onEdit={edit}
                />
              ))}
            </ol>
          </div>
        </Card>
      ) : (
        <p className="mf-community-quiet">No channels yet. New channel opens the first.</p>
      )}
      {archived.length ? (
        <Card title="Archived" description="They're off the Community page; their messages are kept." level={2}>
          <ul className="mf-channels-archived">
            {archived.map((channel) => (
              <li key={channel.id}>
                <span className="mf-channels-slug">#{channel.slug}</span>
                <span className="mf-community-quiet">{channel.messages === 1 ? "1 message" : `${channel.messages.toLocaleString()} messages`}</span>
                <Button
                  size="small"
                  aria-label={`Restore #${channel.slug}`}
                  onClick={() => {
                    restore(channel);
                  }}
                >
                  Restore
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      {settles ? (
        <CommunitySettings
          roles={roles}
          signUp={{ mode: overview.data?.sign_up, failed: overview.isError ? overview.error : null, retry: () => void overview.refetch() }}
        />
      ) : null}
      {editing ? (
        <EditChannel
          key={editing.key}
          channel={editing.channel === "new" ? null : editing.channel}
          announceable={listed.data.announceable}
          roles={roles}
          onClose={() => {
            const mine = editing.key;
            setEditing((now) => (now?.key === mine ? null : now));
          }}
        />
      ) : null}
    </AdminPage>
  );
}
