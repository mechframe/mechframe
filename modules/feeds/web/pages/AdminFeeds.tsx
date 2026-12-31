// Feeds, /admin/feeds (`dev plans/contracts/feeds.md` §2): the address of the feed that
// holds everything, each kind of thing the site publishes with its own address and a switch,
// and how much a feed says. Each choice is saved as it's made.
import { useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { AdminPage, ApiProblem, Button, Card, EmptyState, Field, Input, LoadError, Select, Switch, TimeAgo, failureWords, useToast } from "@/kernel";

import { FEEDS, KEY, api, chosen, sizes, turned, useApiQuery, type Choices, type FeedsView, type KindView } from "../api";
import "../feeds.css";

/** Copies an address, and says whether the browser did. */
function useCopy(): (address: string) => Promise<void> {
  const toast = useToast();
  return async (address) => {
    try {
      await navigator.clipboard.writeText(address);
      toast({ tone: "success", text: "The address is copied." });
    } catch {
      toast({ tone: "danger", text: "Your browser didn't copy it. Select the address and copy it." });
    }
  };
}

/** Saves a choice, one after the other: each is made of what the last one left. */
function useSave(): (change: (now: FeedsView) => Choices, said: string) => void {
  const queries = useQueryClient();
  const toast = useToast();
  const last = useRef<Promise<void>>(Promise.resolve());
  const save = async (change: (now: FeedsView) => Choices, said: string) => {
    const now = queries.getQueryData<FeedsView>(KEY);
    if (!now) return;
    try {
      const { data } = await api.PUT(FEEDS, { body: { ...change(now), version: now.version } });
      if (data) queries.setQueryData(KEY, data);
      toast({ tone: "success", text: said });
    } catch (error) {
      const crossed = error instanceof ApiProblem && error.code === "kernel.settings_conflict";
      toast({ tone: "danger", text: crossed ? "Someone else changed this just now. The page shows theirs: look again before you change it." : failureWords(error) });
      if (crossed) await queries.invalidateQueries({ queryKey: KEY });
    }
  };
  return (change, said) => {
    last.current = last.current.then(() => save(change, said));
  };
}

function Everything({ feeds, onCopy }: { feeds: FeedsView; onCopy: (address: string) => void }) {
  return (
    <Card title="The site's feed" description="Everything new on the site, the newest first, for anyone who follows sites in a reader. Slack takes it, too.">
      <Field
        label="Its address"
        hint="A reader finds it by itself when it's given the address of any page here."
        aside={
          <Button
            size="small"
            aria-label="Copy the address of the site's feed"
            onClick={() => {
              onCopy(feeds.url);
            }}
          >
            Copy
          </Button>
        }
      >
        <Input value={feeds.url} readOnly />
      </Field>
      {feeds.kinds.length > 0 && !feeds.kinds.some((kind) => kind.on) ? <p className="mf-feeds-aside">Nothing is in it now. Turn something on below.</p> : null}
    </Card>
  );
}

function Kind({ kind, onTurn, onCopy }: { kind: KindView; onTurn: (on: boolean) => void; onCopy: (address: string) => void }) {
  return (
    <li className="mf-feeds-kind">
      <Switch
        label={kind.name}
        hint={
          kind.newest ? (
            <>
              Newest: {kind.newest.title}, <TimeAgo at={kind.newest.at} />
            </>
          ) : (
            "Nothing live yet"
          )
        }
        checked={kind.on}
        onChange={onTurn}
      />
      {kind.on ? (
        <div className="mf-feeds-address">
          <a href={kind.url} target="_blank" rel="noreferrer">
            {kind.url}
          </a>
          <Button
            size="small"
            aria-label={`Copy the address of ${kind.name}`}
            onClick={() => {
              onCopy(kind.url);
            }}
          >
            Copy
          </Button>
        </div>
      ) : null}
    </li>
  );
}

function Feeds({ feeds }: { feeds: FeedsView }) {
  const save = useSave();
  const copy = useCopy();
  const onCopy = (address: string) => void copy(address);
  return (
    <>
      <Everything feeds={feeds} onCopy={onCopy} />
      <Card title="What's in it" description="Each kind has a feed of its own, too, for people who want only that.">
        {feeds.kinds.length === 0 ? (
          <EmptyState title="Nothing to put in a feed yet">Turn on a module that publishes things, such as Blog, and it shows here.</EmptyState>
        ) : (
          <ul className="mf-feeds-kinds">
            {feeds.kinds.map((kind) => (
              <Kind
                key={kind.type}
                kind={kind}
                onCopy={onCopy}
                onTurn={(on) => {
                  save((now) => turned(now, kind.type, on), on ? `${kind.name}: in the feeds from now on.` : `${kind.name}: out of the feeds. What a reader has already, it keeps.`);
                }}
              />
            ))}
          </ul>
        )}
      </Card>
      <Card title="How much it says">
        <div className="mf-feeds-much">
          <Switch
            label="The whole text of each post"
            hint="Off, a post is its title, its description and its picture, and people come here to read the rest."
            checked={feeds.whole}
            onChange={(whole) => {
              save((now) => ({ ...chosen(now), whole }), whole ? "Posts are in the feeds whole." : "The feeds hold each post's description, not its text.");
            }}
          />
          <Field label="How many things a feed holds" hint="A reader keeps what it has seen, so this only matters to someone new.">
            <Select
              value={feeds.most}
              onChange={(event) => {
                const most = Number(event.target.value);
                save((now) => ({ ...chosen(now), most }), `Each feed holds the newest ${String(most)}.`);
              }}
            >
              {sizes(feeds.most).map((most) => (
                <option key={most} value={most}>
                  {`The newest ${String(most)}`}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </Card>
    </>
  );
}

export default function AdminFeeds() {
  const feeds = useApiQuery("get", FEEDS);
  return (
    <AdminPage page="Feeds" title="Feeds" lead="What's new on the site, for people who follow sites in a reader instead of by email.">
      <div className="mf-feeds">
        {feeds.data ? (
          <Feeds feeds={feeds.data} />
        ) : feeds.isError ? (
          <LoadError
            what="The feeds"
            error={feeds.error}
            onRetry={() => {
              void feeds.refetch();
            }}
          />
        ) : (
          <p role="status" className="mf-feeds-aside">
            Loading…
          </p>
        )}
      </div>
    </AdminPage>
  );
}
