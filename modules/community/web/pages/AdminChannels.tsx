// Community › Channels, /admin/community (`dev plans/contracts/community.md` §2, The
// web), as VM Website's AdminChannels board draws it (canvas 149): two columns, one under
// 960px. At left the open channels in the order everyone sees, each row its name with its
// kind under it and who posts at right, dragged (or moved with the arrow keys on its grip)
// to change the order; under them Community settings, for those who may save settings:
// "Anyone can join" as a line naming the kernel's sign-up mode with a link to Settings ›
// Site, when a message waits for a moderator, the days a member counts as new, the Badges
// and a member's badge. At right "Edit channel", a card always shown, editing the row
// chosen (the first at the start); New channel puts a blank one there. Direct messages
// (0.2.0) have their switch among the settings' (CA5).
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type DragEvent, type KeyboardEvent, type SubmitEvent } from "react";
import { Link } from "react-router";

import {
  AdminPage,
  ApiProblem,
  Button,
  Card,
  Field,
  Icon,
  Input,
  LoadError,
  SaveBar,
  SaveConflict,
  Select,
  Switch,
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
  ["everyone", "Everyone"],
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
  direct_messages: "Direct messages",
  badges: "Badges",
  member_badge: "A member's badge",
};
/** What a channel posts by itself, as the board names each: its switch's name and the line under it. */
const ANNOUNCES: Record<string, [string, string]> = {
  "discography.release": ["A new release", "From Music"],
  "blog.post": ["A new blog post", "From Blog, when it's published"],
  "shop.product": ["Something new in the Marketplace", "From the shop, once it's open"],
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

/** Who posts there, as the board's rows say it: "Signed-in members", "Artist only", or the site's own words for the artists (0.3.1). */
function postWords(channel: Pick<AdminChannel, "post" | "post_roles">, roles: readonly Role[] | undefined, artistsOnly: string | null): string {
  if (channel.post === "members") return "Signed-in members";
  if (channel.post === "nobody") return "Nobody: it posts by itself";
  if (artistsOnly !== null && channel.post_roles.length === 1 && channel.post_roles[0] === "artist") return artistsOnly;
  return `${rolesWords(channel.post_roles, roles)} only`;
}

type RowProps = {
  channel: AdminChannel;
  index: number;
  count: number;
  chosen: boolean;
  /** The id of the channel being dragged: the list may change before the drop (CodeRabbit on #214). */
  dragging: string | null;
  disabled: boolean;
  roles: readonly Role[] | undefined;
  /** The site's words for a channel only the artists post in; null names the role. */
  artistsOnly: string | null;
  hint: string;
  onDragging: (id: string | null) => void;
  onDrop: (onto: string) => void;
  onMove: (from: number, to: number) => void;
  onChoose: (channel: AdminChannel) => void;
};

function ChannelRow({ channel, index, count, chosen, dragging, disabled, roles, artistsOnly, hint, onDragging, onDrop, onMove, onChoose }: RowProps) {
  const drop = (event: DragEvent<HTMLLIElement>) => {
    event.preventDefault();
    onDrop(channel.id);
  };
  // The grip moves its row from the keyboard: up and down, one place at a time.
  const keyed = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (disabled) return;
    if (event.key === "ArrowUp" && index > 0) {
      event.preventDefault();
      onMove(index, index - 1);
    } else if (event.key === "ArrowDown" && index < count - 1) {
      event.preventDefault();
      onMove(index, index + 1);
    }
  };
  const classes = ["mf-channels-row", chosen ? "mf-channels-row--chosen" : "", dragging === channel.id ? "mf-channels-row--dragged" : ""].filter(Boolean).join(" ");
  return (
    <li
      className={classes}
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
      <button type="button" className="mf-channels-grip" aria-label={`Move #${channel.slug}`} aria-describedby={hint} aria-disabled={disabled ? "true" : undefined} onKeyDown={keyed} title="Drag to reorder">
        <Icon name="grip" />
      </button>
      <button
        type="button"
        className="mf-channels-pick"
        aria-pressed={chosen}
        onClick={() => {
          onChoose(channel);
        }}
      >
        {/* The spaces keep the button's name words apart; the flex boxes don't draw them. */}
        <span className="mf-channels-name">
          <span className="mf-channels-slug">#{channel.slug}</span>{" "}
          <span className="mf-channels-kind">{channel.announces.length ? "Posts by itself" : "Chat"}</span>
        </span>{" "}
        <span className="mf-channels-who">{postWords(channel, roles, artistsOnly)}</span>
      </button>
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
  /** The channel the card edits, or null for a new one. */
  channel: AdminChannel | null;
  announceable: readonly Announceable[];
  roles: readonly Role[] | undefined;
  /** Another row the person chose while the draft had changes: the card asks first. */
  leaving: string | null;
  onChanged: (changed: boolean) => void;
  onLeave: (go: boolean) => void;
  /** Saved or opened: the channel, to choose it. */
  onSaved: (id: string) => void;
  onArchived: () => void;
  onCancelNew: () => void;
  /** The channel was archived elsewhere while this card had changes: kept to copy from, not saved. */
  gone: boolean;
  onDrop: () => void;
};

function EditChannel({ channel, announceable, roles, leaving, onChanged, onLeave, onSaved, onArchived, onCancelNew, gone, onDrop }: EditProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [opened] = useState<Draft>(() => (channel ? draftOf(channel) : BLANK));
  const [draft, setDraft] = useState<Draft>(opened);
  // The version the draft edits: a save sends it; someone else's save since is offered back (CodeRabbit on #214).
  const [version, setVersion] = useState(channel?.version ?? null);
  const [theirs, setTheirs] = useState<AdminChannel | null>(null);
  // What's on its way, named on its button (CodeRabbit on #214).
  const [busy, setBusy] = useState<"save" | "archive" | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [problem, setProblem] = useState<string | null>(null);
  // Whether this card is still the one on screen: a save or an archive that ends after another
  // row was chosen says so in its toast, and leaves the card where the person put it.
  const shown = useRef(true);
  useEffect(() => {
    shown.current = true;
    return () => {
      shown.current = false;
    };
  }, []);
  const change = (patch: Partial<Draft>) => {
    const next = { ...draft, ...patch };
    setDraft(next);
    onChanged(JSON.stringify(next) !== JSON.stringify(opened));
  };

  const after = async () => {
    await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", CHANNELS] }), queryClient.invalidateQueries({ queryKey: keys.overview })]);
  };

  const save = (event?: SubmitEvent<HTMLFormElement>, over?: number) => {
    event?.preventDefault();
    if (gone) return;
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
    void (async () => {
      try {
        const answer = channel ? await api.PUT(CHANNEL, { params: { path: { id: channel.id } }, body }) : await api.POST(CHANNELS, { body });
        await after();
        toast({ tone: "success", text: channel ? `#${body.slug} is saved.` : `#${body.slug} is open.` });
        if (!shown.current) return;
        onChanged(false);
        onSaved(answer.data?.id ?? channel?.id ?? "");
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
        if (!shown.current) return;
        onChanged(false);
        onArchived();
      } catch (error) {
        setProblem(failureWords(error));
        setBusy(null);
      }
    })();
  };

  const offered = [
    ...announceable,
    // A type it announces that's no longer offered stays in sight, to switch off (CodeRabbit on #214).
    ...draft.announces.filter((type) => !announceable.some((each) => each.type === type)).map((type) => ({ type, label: type })),
  ];

  return (
    <Card title={channel ? "Edit channel" : "New channel"} className="mf-channels-edit">
      <form
        onSubmit={(event) => {
          save(event);
        }}
        className="mf-channels-form"
      >
        <Field label="Name" error={errors.slug}>
          <Input
            value={draft.slug}
            maxLength={40}
            onChange={(event) => {
              change({ slug: event.target.value.toLowerCase() });
            }}
          />
        </Field>
        <Field label="Topic" error={errors.topic}>
          <Input
            value={draft.topic}
            maxLength={200}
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
        {draft.read === "entitled" ? <p className="mf-channels-note">Members whose plan includes this channel read it. A plan says which channels it opens.</p> : null}
        <Field label="Who can post" error={errors.post}>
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
        <Field label="Slow mode: time between someone's messages" error={errors.slow_seconds}>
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
        {offered.length ? (
          <div className="mf-channels-auto" role="group" aria-label="Posts by itself when there is">
            <span className="mf-channels-auto-label" aria-hidden="true">
              Posts by itself when there is
            </span>
            <div className="mf-switch-rows">
              {offered.map((each) => {
                const [name, line] = ANNOUNCES[each.type] ?? [`Something new in ${each.label}`, null];
                return (
                  <Switch
                    key={each.type}
                    label={name}
                    hint={line}
                    checked={draft.announces.includes(each.type)}
                    onChange={(on) => {
                      change({ announces: on ? [...draft.announces, each.type] : draft.announces.filter((type) => type !== each.type) });
                    }}
                  />
                );
              })}
            </div>
            {errors.announces ? <p className="mf-community-error">{errors.announces}</p> : null}
          </div>
        ) : null}
        {problem ? (
          <p className="mf-community-error" role="alert">
            {problem}
          </p>
        ) : null}
        {theirs ? (
          <div className="mf-channels-question" role="alert">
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
        {gone && channel ? (
          <div className="mf-channels-question" role="alert">
            <p>#{channel.slug} was archived meanwhile, so these changes can&rsquo;t be saved to it. Copy what you need, then drop them.</p>
            <div className="mf-channels-row-actions">
              <Button size="small" onClick={onDrop}>
                Drop them
              </Button>
            </div>
          </div>
        ) : null}
        {leaving !== null ? (
          <div className="mf-channels-question" role="alert">
            <p>Drop your changes to {channel ? `#${channel.slug}` : "the new channel"}?</p>
            <div className="mf-channels-row-actions">
              <Button
                size="small"
                onClick={() => {
                  onLeave(true);
                }}
              >
                Drop them
              </Button>
              <Button
                size="small"
                onClick={() => {
                  onLeave(false);
                }}
              >
                Keep editing
              </Button>
            </div>
          </div>
        ) : null}
        <div className="mf-channels-actions">
          <Button type="submit" variant="primary" disabled={busy !== null || gone}>
            {busy === "save" ? (channel ? "Saving…" : "Opening…") : channel ? "Save" : "Open the channel"}
          </Button>
          {gone ? null : channel ? (
            <Button disabled={busy !== null} onClick={archive}>
              {busy === "archive" ? "Archiving…" : "Archive channel"}
            </Button>
          ) : (
            <Button onClick={onCancelNew}>Cancel</Button>
          )}
        </div>
      </form>
    </Card>
  );
}

function badgeList(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((each): each is string => typeof each === "string") : ["artist"];
}

/** Badges as the board draws them: a chip for each role, removable, and "Add a role". */
function BadgePicker({ value, roles, error, onChange }: { value: string[]; roles: readonly Role[] | undefined; error: string | undefined; onChange: (next: string[]) => void }) {
  const ids = useId();
  if (!roles) {
    return <RolePicker label={SETTING_LABELS.badges ?? "Badges"} value={value} roles={roles} error={error} onChange={onChange} />;
  }
  // Not the owner's, and not Member, as the channels' role pickers: every member holds it, so
  // they'd all be Artists (CodeRabbit on #218). One stored stays a chip, to take off.
  const left = roles.filter((role) => role.id !== "owner" && role.id !== "member" && !value.includes(role.id));
  return (
    <div className="mf-channels-badges" role="group" aria-labelledby={`${ids}-label`} aria-describedby={`${ids}-hint`}>
      <span id={`${ids}-label`} className="mf-field-label">
        Badges
      </span>
      <div className="mf-channels-chips">
        {value.map((id) => (
          <span key={id} className="mf-channels-chip">
            {roleName(id, roles)}
            <button
              type="button"
              className="mf-channels-chip-off"
              aria-label={`Remove ${roleName(id, roles)}`}
              onClick={() => {
                onChange(value.filter((each) => each !== id));
              }}
            >
              <Icon name="close" size={14} />
            </button>
          </span>
        ))}
        {left.length ? (
          <Select
            aria-label="Add a role"
            className="mf-channels-add"
            value=""
            onChange={(event) => {
              if (event.target.value) onChange([...value, event.target.value]);
            }}
          >
            <option value="">Add a role</option>
            {left.map((role) => (
              <option key={role.id} value={role.id}>
                {role.name}
              </option>
            ))}
          </Select>
        ) : null}
      </div>
      <span id={`${ids}-hint`} className="mf-field-hint">
        The roles whose name shows beside a member&apos;s. Their holders are the Artists.
      </span>
      {error ? <p className="mf-community-error">{error}</p> : null}
    </div>
  );
}

type SignUpRead = { mode: string | undefined; failed: unknown; retry: () => void };

function CommunitySettings({ roles, signUp }: { roles: readonly Role[] | undefined; signUp: SignUpRead }) {
  const form = useSettings("community");
  const toast = useToast();
  const [typedDays, setTypedDays] = useState<string | null>(null);
  if (form.read === "failed") return <LoadError what="Community's settings" error={form.problem} onRetry={form.retry} inline />;
  if (form.read === "loading") return <p className="mf-channels-note">Loading…</p>;
  const days = typeof form.values.new_member_days === "number" ? form.values.new_member_days : 7;
  const changed = Object.keys(form.changes);
  return (
    <Card title="Community settings" level={2}>
      <div className="mf-channels-join">
        <span className="mf-channels-join-label">Anyone can join</span>
        {signUp.mode === undefined && signUp.failed ? (
          <LoadError what="The sign-up mode" error={signUp.failed} onRetry={signUp.retry} inline>
            <Link to="/admin/settings">Change it in Settings › Site</Link>
          </LoadError>
        ) : (
          <span className="mf-channels-join-line">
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
        {/* CA5 (0.2.0): off, Messages and the members' cards leave Community, and the inbox isn't there. */}
        <Switch
          label={SETTING_LABELS.direct_messages}
          hint="Members can message each other"
          checked={form.values.direct_messages !== false}
          onChange={(on) => {
            form.set("direct_messages", on);
          }}
        />
      </div>
      <div className="mf-channels-settings">
        <Field label={SETTING_LABELS.new_member_days} hint="1 to 90." error={form.errors.new_member_days}>
          <Input
            type="number"
            inputMode="numeric"
            min={1}
            max={90}
            className="mf-channels-days"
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
        <BadgePicker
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
            className="mf-channels-member-badge"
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
  const hint = useId();
  const listed = useApiQuery("get", CHANNELS);
  const rolesRead = useKernelQuery("get", ROLES, undefined, { enabled: readsRoles });
  const overview = useQuery({ queryKey: keys.overview, queryFn: readOverview, enabled: settles, staleTime: 30_000 });
  const [dragging, setDragging] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // The row the card edits by its id ("new" for a blank one, no id being that), and each time
  // it opens again, a new key: a draft starts from the channel as it is then.
  const [chosen, setChosen] = useState<{ id: string | null; key: number }>({ id: null, key: 0 });
  const opened = useRef(0);
  // The card with changes not saved, by its key: a card put in another's place starts with none
  // (CodeRabbit on #218).
  const [dirty, setDirty] = useState<string | null>(null);
  const [leaving, setLeaving] = useState<string | null>(null);
  const [moved, setMoved] = useState<AdminChannel[] | null>(null);
  const roles: Role[] | undefined = rolesRead.data?.roles.map((role) => ({ id: role.id, name: role.name }));
  // Each time the card opens again (a row chosen, New channel, a save, an archive), focus goes to
  // its first field, as the dialog it replaced took it; not as the page loads (CodeRabbit on #218).
  const cardBox = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (chosen.key === 0) return;
    cardBox.current?.querySelector<HTMLInputElement>("input")?.focus();
  }, [chosen.key]);

  // The whole page only with nothing to show: a read again that fails keeps the card and its draft (CodeRabbit on #214).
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
  // Nothing chosen yet, the card takes the first channel by its id, so a move or a read again
  // that puts another first leaves the card and its draft where they are (Codex on #218).
  const first = open[0]?.id ?? null;
  if (chosen.id === null && first !== null) setChosen({ id: first, key: chosen.key });
  // A channel archived elsewhere while its card has changes not saved keeps the card, which says
  // so and keeps the words to copy until they're dropped (CodeRabbit's second look at #218).
  const mine = chosen.id === null || chosen.id === "new" ? undefined : listed.data.items.find((each) => each.id === chosen.id);
  const kept = mine?.archived && dirty === `${mine.id}-${String(chosen.key)}` ? mine : undefined;
  // The card's channel: the one chosen while it's open, else the first; none for a new one.
  const editing = chosen.id === "new" ? null : (kept ?? open.find((each) => each.id === chosen.id) ?? open[0] ?? null);
  const cardKey = `${editing?.id ?? "new"}-${String(chosen.key)}`;

  const go = (id: string | null) => {
    opened.current += 1;
    setDirty(null);
    setLeaving(null);
    setChosen({ id, key: opened.current });
  };
  // The row the card already shows asks nothing and opens nothing again (CodeRabbit on #218).
  const choose = (id: string) => {
    if (id === (editing?.id ?? "new")) return;
    if (dirty === cardKey) setLeaving(id);
    else go(id);
  };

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
            <Icon name="external" />
          </Link>
          <Button
            variant="primary"
            icon="plus"
            onClick={() => {
              choose("new");
            }}
          >
            New channel
          </Button>
        </>
      }
    >
      {listed.error ? <LoadError what="The channels" error={listed.error} onRetry={() => void listed.refetch()} inline /> : null}
      <div className="mf-channels-grid">
        <div className="mf-channels-left">
          <Card flush className="mf-channels-list-card">
            {shown.length ? (
              <>
                <span id={hint} className="mf-visually-hidden">
                  The up and down arrow keys move it.
                </span>
                <ul className="mf-channels-list" aria-label="Channels">
                  {shown.map((channel, index) => (
                    <ChannelRow
                      key={channel.id}
                      channel={channel}
                      index={index}
                      count={shown.length}
                      chosen={chosen.id !== "new" && channel.id === editing?.id}
                      dragging={dragging}
                      disabled={saving}
                      roles={roles}
                      artistsOnly={listed.data.artists_only}
                      hint={hint}
                      onDragging={setDragging}
                      onDrop={dropOnto}
                      onMove={move}
                      onChoose={(picked) => {
                        choose(picked.id);
                      }}
                    />
                  ))}
                </ul>
              </>
            ) : (
              <p className="mf-channels-empty">No channels yet. New channel opens the first.</p>
            )}
          </Card>
          {settles ? (
            <CommunitySettings
              roles={roles}
              signUp={{ mode: overview.data?.sign_up, failed: overview.isError ? overview.error : null, retry: () => void overview.refetch() }}
            />
          ) : null}
          {archived.length ? (
            <Card title="Archived" description="They're off the Community page; their messages are kept." level={2}>
              <ul className="mf-channels-archived">
                {archived.map((channel) => (
                  <li key={channel.id}>
                    <span className="mf-channels-slug">#{channel.slug}</span>
                    <span className="mf-channels-note">{channel.messages === 1 ? "1 message" : `${channel.messages.toLocaleString()} messages`}</span>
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
        </div>
        <div ref={cardBox} className="mf-channels-right">
          <EditChannel
            key={cardKey}
            channel={editing}
            announceable={listed.data.announceable}
            roles={roles}
            leaving={leaving}
            onChanged={(now) => {
              setDirty(now ? cardKey : null);
            }}
            onLeave={(drop) => {
              if (drop && leaving !== null) go(leaving);
              else setLeaving(null);
            }}
            onSaved={(id) => {
              go(id || null);
            }}
            onArchived={() => {
              go(null);
            }}
            onCancelNew={() => {
              go(null);
            }}
            gone={kept !== undefined}
            onDrop={() => {
              go(null);
            }}
          />
        </div>
      </div>
    </AdminPage>
  );
}
