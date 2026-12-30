// SEO, /admin/seo (`dev plans/contracts/seo.md` §2): how many of the site's pages are
// ready, what the whole site says of itself, the rule that makes a picture for every page
// with none, and the pages, the ones that need a look first. A page opened shows how it
// looks on Google and shared, and each thing to put right (`PageDialog`).
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router";

import {
  AdminPage,
  Attention,
  Button,
  Card,
  LinkButton,
  LoadError,
  Pill,
  SearchBox,
  Select,
  Switch,
  Table,
  TimeAgo,
  failureWords,
  useSession,
  useToast,
  type Column,
  type Tone,
} from "@/kernel";

import { PageDialog } from "../PageDialog";
import {
  FAULTS,
  FAULT_KEYS,
  LIST,
  SITE,
  WRITE,
  api,
  count,
  isShow,
  readyWords,
  sameColours,
  themeColours,
  useApiQuery,
  type PageView,
  type Show,
  type Site,
} from "../api";
import "../seo.css";

/** How often the page asks again while a look, or a picture, is on its way. */
const BUSY_MS = 3_000;

const busy = (site: Site | undefined): boolean => site !== undefined && (site.looked.running || site.pictures.waiting > 0);

function Standing({ site, onLook, asking }: { site: Site; onLook: () => void; asking: boolean }) {
  const { at, running, failed, left_out: left } = site.looked;
  return (
    <Card
      title="How the site stands"
      actions={
        <Button variant={at === null ? "primary" : "secondary"} disabled={asking || running} onClick={onLook}>
          {running ? "Looking…" : at === null ? "Look at the site" : "Look again"}
        </Button>
      }
    >
      <p className="mf-seo-ready">{at === null ? "Nobody has looked at the site yet." : readyWords(site)}</p>
      <p className="mf-seo-aside" role="status">
        {running ? "Reading every page the way a visitor gets it. " : null}
        {at === null ? (
          "It reads every page the sitemap lists, and says what Google and a shared link will show. It takes a few seconds."
        ) : (
          <>
            Last looked <TimeAgo at={at} />. It looks again each night, and a minute after something goes live.
          </>
        )}
      </p>
      {left > 0 ? <p className="mf-seo-aside">{`${count(left)} more ${left === 1 ? "page is" : "pages are"} listed than one look takes, so they aren't here.`}</p> : null}
      {failed === "not_served" ? (
        <Attention
          tone="danger"
          what="The site's jobs can't read its pages"
          why="Its worker isn't told what they are. In the site's backend/app/worker.py, give create_worker the same site= as create_app, then deploy."
        />
      ) : failed === "error" ? (
        <Attention tone="danger" what="The last look broke before it finished" why="What's here may be old. Look again, and if it breaks again, System says why." />
      ) : null}
    </Card>
  );
}

function Line({ name, tone, state, children }: { name: string; tone: Tone; state: string; children: ReactNode }) {
  return (
    <div className="mf-seo-line">
      <dt>{name}</dt>
      <dd>
        <Pill tone={tone}>{state}</Pill>
        <span className="mf-seo-aside">{children}</span>
      </dd>
    </div>
  );
}

/** What every page leans on, which Settings › Site holds, for whoever may change it there. */
function WholeSite({ site }: { site: Site }) {
  const session = useSession();
  return (
    <Card
      title="The whole site"
      description="What every page leans on."
      actions={
        session.status === "signed-in" && session.can("kernel.settings.manage") ? (
          <LinkButton to="/admin/settings" size="small">
            Change these in Settings
          </LinkButton>
        ) : undefined
      }
    >
      <dl className="mf-seo-lines">
        {site.hidden ? (
          <Line name="Search engines" tone="danger" state="Asked to stay away">
            Right while the site is being built. When it opens, turn ROBOTS_NOINDEX off on the host, then deploy.
          </Line>
        ) : (
          <Line name="Search engines" tone="success" state="Welcome">
            Google may list every public page.
          </Line>
        )}
        <Line name="Description" tone={site.description ? "success" : "warning"} state={site.description ? "Set" : "Missing"}>
          {site.description ?? "What the home page says under its name on Google, unless it has its own."}
        </Line>
        <Line name="Share image" tone={site.card_image ? "success" : "warning"} state={site.card_image ? "Set" : "Missing"}>
          {site.card_image ? "A page with no picture of its own is shared with it." : "A page with no picture of its own is shared with none."}
        </Line>
        <Line name="Logo" tone={site.logo ? "success" : "warning"} state={site.logo ? "Set" : "Missing"}>
          {site.logo ? "Google may show it beside the site's name." : "Google has none to show beside the site's name."}
        </Line>
        <Line name="AI crawlers" tone="neutral" state={site.crawlers ? "Welcome" : "Turned away"}>
          {site.crawlers ? "ChatGPT, Claude and the rest may read the site, and answer with it." : "The site asks ChatGPT, Claude and the rest not to read it."}
        </Line>
      </dl>
      <p className="mf-seo-files">
        <span className="mf-seo-aside">What crawlers are given:</span>
        {["/sitemap.xml", "/robots.txt", "/llms.txt"].map((file) => (
          <a key={file} href={file} target="_blank" rel="noreferrer">
            {file.slice(1)}
          </a>
        ))}
      </p>
    </Card>
  );
}

function Pictures({ site, onSaved }: { site: Site; onSaved: (site: Site) => void }) {
  const session = useSession();
  const toast = useToast();
  const box = useRef<HTMLDivElement>(null);
  const [saving, setSaving] = useState(false);
  const { on, can, waiting, made } = site.pictures;
  const may = session.status === "signed-in" && session.can(WRITE);
  // Read from the page once it's drawn: the theme's own, which a site may have changed since.
  const [now, setNow] = useState<ReturnType<typeof themeColours>>(null);
  useEffect(() => {
    if (box.current) setNow(themeColours(box.current));
  }, []);

  const save = async (next: boolean) => {
    setSaving(true);
    try {
      const colours = box.current ? themeColours(box.current) : null;
      const { data } = await api.PUT("/api/seo/admin/pictures/rule", { body: { on: next, ...(colours ? { colours } : {}) } });
      if (data) onSaved(data);
      toast({ tone: "success", text: next ? "Pictures are being made. Each shows here as it's done." : "The pictures it made are off. Ones made by hand stay." });
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card title="Share pictures" description="What a page is shared with when it has no picture of its own.">
      <div ref={box} className="mf-seo-pictures">
        <Switch
          label="Make one for every page that has none"
          hint={
            can
              ? "The page's title and the site's name, in the site's colours. It's drawn again when the title changes. Turning this off takes them off; ones made by hand stay."
              : "This site has no public bucket to keep pictures in. Set its storage variables on the host first."
          }
          checked={on}
          disabled={!may || saving || (!can && !on)}
          onChange={(next) => void save(next)}
        />
        <p className="mf-seo-aside" role="status">
          {waiting > 0
            ? `Making ${count(waiting)} more…`
            : made > 0
              ? `${count(made)} ${made === 1 ? "page has a picture" : "pages have pictures"} made here.`
              : null}
        </p>
        {on && may && now && !sameColours(now, site.pictures.colours) ? (
          <Attention
            tone="info"
            what="The site's colours have changed since"
            why="The pictures are still in the old ones."
            action={{ label: "Draw them again", onPress: () => void save(true) }}
          />
        ) : null}
      </div>
    </Card>
  );
}

/** What an empty list says, for what was asked of it. */
function nothing(site: Site | undefined, q: string, show: Show | null): string {
  if (site?.looked.at === null) return "Look at the site, and its pages show here.";
  if (q) return `Nothing here for “${q}”.`;
  if (show === "ready") return "No page is ready yet.";
  if (show === "to_fix") return "Nothing needs a look. Every page is ready.";
  return show ? "No page has that wrong with it." : "The site lists no pages yet.";
}

function Pages({ site }: { site: Site | undefined }) {
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  const [opened, setOpened] = useState<PageView | null>(null);
  const asked = params.get("show");
  const show = isShow(asked) ? asked : null;

  const query = { ...(q ? { q } : {}), ...(show ? { show } : {}) };
  const pages = useInfiniteQuery({
    queryKey: ["get", LIST, { params: { query } }, "pages"],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET(LIST, { params: { query: { ...query, ...(pageParam ? { cursor: pageParam } : {}) } } });
      if (!data) throw new Error("The site answered without the pages.");
      return data;
    },
    getNextPageParam: (last) => last.next_cursor,
  });
  const rows = pages.data?.pages.flatMap((page) => page.items) ?? [];

  const columns: readonly Column<PageView>[] = [
    {
      key: "page",
      header: "Page",
      cell: (page) => (
        <span className="mf-seo-page">
          <span>{page.title ?? "(No title)"}</span>
          <span className="mf-seo-page-path">{page.path}</span>
        </span>
      ),
    },
    {
      key: "faults",
      header: "What it needs",
      cell: (page) => (
        <span className="mf-seo-pills">
          {page.faults.length === 0 ? <Pill tone="success">Ready</Pill> : null}
          {page.faults.map((fault) => (
            <Pill key={fault} tone={FAULTS[fault].tone}>
              {FAULTS[fault].label}
            </Pill>
          ))}
        </span>
      ),
    },
    { key: "owner", header: "Part of", cell: (page) => (page.owner === "site" || page.owner === "kernel" ? "The site" : page.owner_name) },
    {
      key: "actions",
      header: <span className="mf-visually-hidden">Actions</span>,
      align: "end",
      cell: (page) => (
        <Button
          size="small"
          aria-label={`See how it looks: ${page.title ?? page.path}`}
          onClick={() => {
            setOpened(page);
          }}
        >
          See how it looks
        </Button>
      ),
    },
  ];

  return (
    <section aria-labelledby="seo-pages" className="mf-seo-list">
      <h2 id="seo-pages" className="mf-seo-heading">
        The pages
      </h2>
      <form
        role="search"
        className="mf-seo-search"
        onSubmit={(event) => {
          event.preventDefault();
          setQ(typed.trim());
        }}
      >
        <SearchBox
          label="Search by title or address"
          value={typed}
          maxLength={200}
          onChange={(event) => {
            setTyped(event.target.value);
            if (event.target.value === "") setQ("");
          }}
        />
        <Button type="submit">Search</Button>
        <Select
          aria-label="Which pages"
          value={show ?? ""}
          onChange={(event) => {
            const next = event.target.value;
            setParams(
              (before) => {
                const after = new URLSearchParams(before);
                if (next) after.set("show", next);
                else after.delete("show");
                return after;
              },
              { replace: true },
            );
          }}
        >
          <option value="">Every page</option>
          <option value="to_fix">The ones that need a look</option>
          <option value="ready">The ones that are ready</option>
          {FAULT_KEYS.filter((fault) => fault === show || (site?.faults[fault] ?? 0) > 0).map((fault) => (
            <option key={fault} value={fault}>
              {`${FAULTS[fault].label} (${count(site?.faults[fault] ?? 0)})`}
            </option>
          ))}
        </Select>
      </form>
      {pages.error && !pages.data ? (
        <LoadError what="The pages" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : (
        <Card flush>
          <Table
            caption="The site's pages, the ones that need a look first"
            captionHidden
            columns={columns}
            rows={rows}
            rowKey={(page) => page.path}
            rowHeader="page"
            stacks
            empty={<p className="mf-seo-empty">{pages.isPending ? "Loading…" : nothing(site, q, show)}</p>}
          />
        </Card>
      )}
      {pages.isFetchNextPageError ? (
        <LoadError what="The other pages" error={pages.error} onRetry={() => void pages.fetchNextPage()} />
      ) : pages.error && pages.data ? (
        <LoadError what="The pages" error={pages.error} onRetry={() => void pages.refetch()} />
      ) : pages.hasNextPage ? (
        <Button disabled={pages.isFetchingNextPage} onClick={() => void pages.fetchNextPage()}>
          {pages.isFetchingNextPage ? "Loading…" : "Show more"}
        </Button>
      ) : null}
      {opened ? (
        <PageDialog
          page={opened}
          site={site}
          onChanged={(page) => {
            setOpened(page);
            void queryClient.invalidateQueries({ queryKey: ["get", LIST] });
            void queryClient.invalidateQueries({ queryKey: ["get", SITE] });
          }}
          onClose={() => {
            setOpened(null);
          }}
        />
      ) : null}
    </section>
  );
}

export default function AdminSeo() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const read = useApiQuery("get", SITE, {}, { refetchInterval: ({ state: { data } }) => (busy(data) ? BUSY_MS : false) });
  const site = read.data;

  // The rows change when a look ends, and as each picture is made or, in new colours, made
  // again, which only the count still to make tells: read them again then.
  const seen = site ? `${site.looked.at ?? ""} ${String(site.pictures.made)} ${String(site.pictures.waiting)}` : null;
  const last = useRef<string | null>(null);
  useEffect(() => {
    if (last.current !== null && seen !== null && last.current !== seen) void queryClient.invalidateQueries({ queryKey: ["get", LIST] });
    if (seen !== null) last.current = seen;
  }, [seen, queryClient]);

  const keep = (next: Site) => {
    queryClient.setQueryData(["get", SITE, {}], next);
  };
  const look = async () => {
    setAsking(true);
    try {
      const { data } = await api.POST("/api/seo/admin/look");
      if (data) keep(data);
    } catch (error) {
      toast({ tone: "danger", text: failureWords(error) });
    } finally {
      setAsking(false);
    }
  };

  return (
    <AdminPage page="SEO" title="SEO" lead="How every page looks on Google and when it's shared, and what's missing.">
      <div className="mf-seo">
        {read.error && !site ? <LoadError what="How the site stands" error={read.error} onRetry={() => void read.refetch()} /> : null}
        {site ? (
          <>
            <Standing site={site} asking={asking} onLook={() => void look()} />
            <div className="mf-seo-pair">
              <WholeSite site={site} />
              <Pictures site={site} onSaved={keep} />
            </div>
          </>
        ) : null}
        <Pages site={site} />
      </div>
    </AdminPage>
  );
}
