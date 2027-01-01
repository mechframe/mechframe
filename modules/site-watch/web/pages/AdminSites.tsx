// Site watch, /admin/watch (`dev plans/contracts/site-watch.md` §4): every site that's
// watched and how it stands, the ones in trouble first. One opens on a page of its own.
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { AdminPage, Button, Card, EmptyState, LoadError, Pill, Table, TimeAgo, type Column } from "@/kernel";

import { PAGE, SITES, askAgain, plainAddress, standing, useApiQuery, type WatchedSite } from "../api";
import { AddDialog } from "../components/AddDialog";
import "../site-watch.css";

const COLUMNS: readonly Column<WatchedSite>[] = [
  {
    key: "site",
    header: "Site",
    cell: (site) => (
      <span className="mf-site-watch-words">
        <Link className="mf-site-watch-link" to={`${PAGE}/${site.id}`}>
          {site.name}
        </Link>
        {plainAddress(site.address) === site.name ? null : <span className="mf-site-watch-quiet">{plainAddress(site.address)}</span>}
      </span>
    ),
  },
  {
    key: "stands",
    header: "How it stands",
    cell: (site) => {
      const { tone, label } = standing(site.state);
      return <Pill tone={tone}>{label}</Pill>;
    },
  },
  {
    key: "says",
    header: "What's wrong",
    cell: (site) =>
      site.says === null ? null : (
        <span className="mf-site-watch-words">
          <span>{site.says}</span>
          {site.wrong > 1 ? <span className="mf-site-watch-quiet">{site.wrong === 2 ? "And one more thing" : `And ${String(site.wrong - 1)} more things`}</span> : null}
        </span>
      ),
  },
  {
    key: "looked",
    header: "Last looked at",
    cell: (site) => (
      <span className="mf-site-watch-quiet">
        {site.looking ? "Looking now…" : site.looked_at === null ? "Not yet" : <TimeAgo at={site.looked_at} />}
        {site.late && !site.looking ? ", which is too long ago" : null}
        {site.unreached && !site.looking ? ". Nothing answered here the last time" : null}
      </span>
    ),
  },
];

export default function AdminSites() {
  const navigate = useNavigate();
  const [adding, setAdding] = useState(false);
  const read = useApiQuery("get", SITES, {}, { refetchInterval: ({ state: { data } }) => askAgain(data?.items.some((each) => each.looking)) });
  const sites = read.data?.items ?? [];
  const full = read.data !== undefined && sites.length >= read.data.most;
  const add = (
    <Button
      variant="primary"
      disabled={full}
      onClick={() => {
        setAdding(true);
      }}
    >
      Watch a site
    </Button>
  );

  return (
    <AdminPage
      page="Site watch"
      title="Site watch"
      lead="Each site is used as a visitor would, every five minutes, and you get an email when something on it breaks."
      actions={sites.length > 0 ? add : null}
    >
      <div className="mf-site-watch">
        {read.error && !read.data ? (
          <LoadError what="The sites" error={read.error} onRetry={() => void read.refetch()} />
        ) : read.isPending ? (
          <p className="mf-site-watch-quiet" role="status">
            Loading the sites…
          </p>
        ) : sites.length === 0 ? (
          <Card>
            <EmptyState title="No site is watched yet" action={add}>
              Add a site that earns money, and you hear that it broke before a customer tells you. A site can&rsquo;t say that it&rsquo;s down itself, so watch each from another.
            </EmptyState>
          </Card>
        ) : (
          <>
            <Card flush>
              <Table caption="The sites that are watched, the ones in trouble first" captionHidden columns={COLUMNS} rows={sites} rowKey={(site) => site.id} rowHeader="site" stacks />
            </Card>
            {full ? <p className="mf-site-watch-quiet">{`That's all ${String(sites.length)} there can be. Take one off the list to watch another.`}</p> : null}
            {read.error ? <LoadError what="How they stand now" error={read.error} onRetry={() => void read.refetch()} /> : null}
          </>
        )}
      </div>
      {adding ? (
        <AddDialog
          onAdded={(id) => void navigate(`${PAGE}/${id}`)}
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
