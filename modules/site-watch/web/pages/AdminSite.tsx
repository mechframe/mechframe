// One site, /admin/watch/<id> (`dev plans/contracts/site-watch.md` §4): what's wrong with it
// and what puts that right, each thing that's looked at, and what broke before.
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router";

import { AdminPage, ApiProblem, Attention, Button, Card, LinkButton, LoadError, Pill, Table, TimeAgo, failureWords, useToast, when, type Column } from "@/kernel";

import {
  LOOK,
  PAGE,
  SITE,
  SITES,
  api,
  askAgain,
  knownWords,
  plainAddress,
  plainPath,
  standing,
  thingName,
  upWords,
  useApiQuery,
  type SiteOpened,
  type Thing,
  type Trouble,
} from "../api";
import { ChangeDialog } from "../components/ChangeDialog";
import "../site-watch.css";

const THINGS: readonly Column<Thing>[] = [
  {
    key: "what",
    header: "What",
    cell: (thing) => (
      <span className="mf-site-watch-words">
        <span>{thingName(thing)}</span>
        {thing.title ? <span className="mf-site-watch-quiet">{thing.title}</span> : null}
      </span>
    ),
  },
  {
    key: "stands",
    header: "How it stands",
    cell: (thing) => {
      const { tone, label } = standing(thing.state);
      return <Pill tone={tone}>{label}</Pill>;
    },
  },
  {
    key: "known",
    header: "What's known",
    cell: (thing) => (
      <span className="mf-site-watch-words">
        <span>{thing.says ?? knownWords(thing)}</span>
        {thing.again ? <span className="mf-site-watch-quiet">It went otherwise this time, so it&rsquo;s tried once more in a minute.</span> : null}
      </span>
    ),
  },
  {
    key: "checked",
    header: "Last looked at",
    cell: (thing) => <span className="mf-site-watch-quiet">{thing.checked_at === null ? "Not yet" : <TimeAgo at={thing.checked_at} />}</span>,
  },
];

const TROUBLES: readonly Column<Trouble>[] = [
  { key: "says", header: "What broke", cell: (each) => each.says },
  { key: "stands", header: "Now", cell: (each) => (each.ended_at === null ? <Pill tone="danger">Still wrong</Pill> : <Pill tone="success">Over</Pill>) },
  { key: "began", header: "Since", cell: (each) => <span className="mf-site-watch-quiet">{when(each.began_at)}</span> },
  { key: "lasted", header: "For", cell: (each) => <span className="mf-site-watch-quiet">{each.ended_at === null ? `${each.lasted} so far` : each.lasted}</span> },
];

const keyOf = (id: string) => ["get", SITE, { params: { path: { site_id: id } } }] as const;

export default function AdminSite() {
  const id = useParams().id ?? "";
  const read = useApiQuery("get", SITE, { params: { path: { site_id: id } } }, { refetchInterval: ({ state: { data } }) => askAgain(data?.looking) });
  const none = read.error instanceof ApiProblem && [404, 422].includes(read.error.status);
  if (read.data && !none) return <Opened key={id} site={read.data} stale={read.error} onRetry={() => void read.refetch()} />;
  return (
    <AdminPage page="Site watch" title="Site watch">
      {none ? (
        <Attention tone="warning" what="That site isn't watched" why="Somebody may have taken it off the list." action={{ label: "All sites", to: PAGE }} />
      ) : read.error ? (
        <LoadError what="The site" error={read.error} onRetry={() => void read.refetch()} />
      ) : (
        <p className="mf-site-watch-quiet" role="status">
          Loading the site…
        </p>
      )}
    </AdminPage>
  );
}

/** What's wrong, each with what puts it right, and what to know of how it's looked at. */
function Stands({ site }: { site: SiteOpened }) {
  const wrong = site.checks.filter((each) => each.state === "broken" || each.state === "soon" || (each.state === "unsure" && site.says === each.says));
  const { tone, label } = standing(site.state);
  const settled = site.on && !site.looking && site.looked_at !== null;
  return (
    <Card title="How it stands">
      <div className="mf-site-watch-stack">
        <p className="mf-site-watch-state">
          <Pill tone={tone}>{label}</Pill>
          <span className="mf-site-watch-quiet" role="status">
            {!site.on ? (
              "Nobody is told when it breaks."
            ) : site.looking ? (
              "Looking at it now…"
            ) : site.looked_at === null ? (
              "The first look begins in a moment."
            ) : (
              <>
                Looked at <TimeAgo at={site.looked_at} />, and again every five minutes.
              </>
            )}
          </span>
        </p>
        {site.late && !site.looking ? (
          <Attention
            tone="danger"
            what="Nobody has looked at it for a while"
            why="This site's own jobs do that, every five minutes, and they've stopped. System says how they are."
            action={{ label: "Open System", to: "/admin/settings/system" }}
          />
        ) : null}
        {site.unreached && !site.looking ? (
          <Attention tone="warning" what="Nothing on the internet answered from here the last time" why="That's this site's own connection, not the one it watches, so nothing is said of it. It's tried again every five minutes." />
        ) : null}
        {site.on ? wrong.map((each) => <Attention key={each.id} tone={each.state === "broken" ? "danger" : "warning"} what={each.says} why={each.fix} />) : null}
        {site.up === null ? null : <p>{upWords(site)}</p>}
        {site.own ? <p className="mf-site-watch-quiet">This is the site you&rsquo;re on. It can&rsquo;t tell you that it&rsquo;s down itself, so watch it from another one too.</p> : null}
        {settled && site.has_forms === false ? (
          <p className="mf-site-watch-quiet">Its forms aren&rsquo;t tried: only a MechFrame site with a recent kernel can say whether they work.</p>
        ) : null}
        {settled && site.checks.length > 0 && !site.checks.some((each) => each.kind === "domain") ? (
          <p className="mf-site-watch-quiet">When its domain runs out isn&rsquo;t known here: not every registry says.</p>
        ) : null}
      </div>
    </Card>
  );
}

function Opened({ site, stale, onRetry }: { site: SiteOpened; stale: unknown; onRetry: () => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const [changing, setChanging] = useState(false);
  const [asking, setAsking] = useState(false);

  /** What a change answered is how the site stands now. */
  const keep = async (now: SiteOpened) => {
    await queryClient.cancelQueries({ queryKey: keyOf(site.id) });
    queryClient.setQueryData(keyOf(site.id), now);
    void queryClient.invalidateQueries({ queryKey: ["get", SITES] });
  };
  const look = async () => {
    setAsking(true);
    try {
      const { data } = await api.POST(LOOK, { params: { path: { site_id: site.id } } });
      if (data) await keep(data);
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setAsking(false);
    }
  };

  return (
    <AdminPage
      page={site.name}
      title={<span className="mf-site-watch-breaks">{site.name}</span>}
      lead={
        <a className="mf-site-watch-breaks" href={site.address} target="_blank" rel="noreferrer">
          {plainAddress(site.address)}
        </a>
      }
      actions={
        <>
          <LinkButton to={PAGE}>All sites</LinkButton>
          <Button
            onClick={() => {
              setChanging(true);
            }}
          >
            Change
          </Button>
          {site.on ? (
            <Button variant="primary" disabled={asking || site.looking} onClick={() => void look()}>
              {site.looking ? "Looking…" : "Look now"}
            </Button>
          ) : null}
        </>
      }
    >
      <div className="mf-site-watch">
        {stale ? <LoadError what="How it stands now" error={stale} onRetry={onRetry} /> : null}
        <Stands site={site} />
        <section aria-labelledby="site-watch-things" className="mf-site-watch-part">
          <h2 id="site-watch-things" className="mf-site-watch-heading">
            What&rsquo;s looked at
          </h2>
          <Card flush>
            <Table
              caption="Each thing that's looked at on the site"
              captionHidden
              columns={THINGS}
              rows={site.checks}
              rowKey={(thing) => thing.id}
              rowHeader="what"
              stacks
              empty={
                <p className="mf-site-watch-empty">
                  {site.paths.length > 0 ? `The home page and ${site.paths.map(plainPath).join(", ")}, once it's been looked at.` : "The home page, once it's been looked at."}
                </p>
              }
            />
          </Card>
        </section>
        <section aria-labelledby="site-watch-troubles" className="mf-site-watch-part">
          <h2 id="site-watch-troubles" className="mf-site-watch-heading">
            What broke in the last 90 days
          </h2>
          <Card flush>
            <Table
              caption="What broke on the site, what's still wrong first"
              captionHidden
              columns={TROUBLES}
              rows={site.troubles}
              rowKey={(trouble) => trouble.id}
              rowHeader="says"
              stacks
              empty={<p className="mf-site-watch-empty">Nothing, as far as anyone here knows.</p>}
            />
          </Card>
        </section>
      </div>
      {changing ? (
        <ChangeDialog
          site={site}
          onKept={(now) => void keep(now)}
          onSaved={(now) => {
            setChanging(false);
            toast({ tone: "success", text: now.on ? "Saved. It's being looked at now." : "Saved. It isn't watched until you switch it on again." });
          }}
          onGone={() => {
            void queryClient.invalidateQueries({ queryKey: ["get", SITES] });
            toast({ tone: "success", text: `${site.name} is off the list.` });
            void navigate(PAGE);
          }}
          onStale={() => void queryClient.invalidateQueries({ queryKey: keyOf(site.id) })}
          onClose={() => {
            setChanging(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
