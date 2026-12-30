// One page of the site, opened from SEO: how it looks on Google, how it looks shared, each
// thing to put right with why it matters, and what can be done about it here.
import { useEffect, useRef, useState } from "react";

import { Attention, Button, Dialog, LinkButton, Pill, buttonClass, failureWords, useSession } from "@/kernel";

import { FAULTS, WRITE, api, crumbs, fixWords, themeColours, type PageView, type Site } from "./api";

function OnGoogle({ page, name }: { page: PageView; name: string }) {
  return (
    <figure className="mf-seo-preview">
      <figcaption className="mf-seo-preview-name">On Google, about like this</figcaption>
      <div className="mf-seo-google">
        <span className="mf-seo-google-site">{name}</span>
        <span className="mf-seo-google-at">{page.url === null ? page.path : crumbs(page.url)}</span>
        <span className="mf-seo-google-title">{page.title ?? "(No title)"}</span>
        <span className={page.description === null ? "mf-seo-google-words mf-seo-none" : "mf-seo-google-words"}>
          {page.description ?? "No description: Google picks its own words from the page."}
        </span>
      </div>
    </figure>
  );
}

function Shared({ page }: { page: PageView }) {
  // The address that wouldn't load, so a new picture is tried whatever became of the last.
  const [lost, setLost] = useState<string | null>(null);
  const whose = { page: "The page's own picture.", made: "Made here, from its title.", site: "The site's picture, since the page has none of its own." };
  return (
    <figure className="mf-seo-preview">
      <figcaption className="mf-seo-preview-name">When the link is shared</figcaption>
      <div className="mf-seo-shared">
        {page.image !== null && lost !== page.image ? (
          <img
            className="mf-seo-shared-picture"
            src={page.image}
            alt="The picture it's shared with"
            onError={() => {
              setLost(page.image);
            }}
          />
        ) : (
          <span className="mf-seo-shared-picture mf-seo-none">{page.image === null ? "No picture" : "The picture couldn't be loaded here"}</span>
        )}
        <span className="mf-seo-shared-words">
          <span className="mf-seo-google-at">{page.url === null ? "" : new URL(page.url).host}</span>
          <span className="mf-seo-shared-title">{page.title ?? "(No title)"}</span>
          {page.description === null ? null : <span className="mf-seo-shared-description">{page.description}</span>}
        </span>
      </div>
      {page.image_from === null ? null : <span className="mf-seo-aside">{whose[page.image_from]}</span>}
    </figure>
  );
}

type Doing = "look" | "make" | "off";

export function PageDialog({
  page,
  site,
  onChanged,
  onClose,
}: {
  page: PageView;
  site: Site | undefined;
  onChanged: (page: PageView) => void;
  onClose: () => void;
}) {
  const session = useSession();
  const box = useRef<HTMLDivElement>(null);
  const open = useRef(true);
  const [doing, setDoing] = useState<Doing | null>(null);
  const [problem, setProblem] = useState("");
  const [said, setSaid] = useState("");
  const may = session.status === "signed-in" && session.can(WRITE);
  const can = site?.pictures.can ?? false;
  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);

  const run = async (what: Doing, done: string, ask: () => Promise<{ data?: PageView }>) => {
    setDoing(what);
    setProblem("");
    setSaid("");
    try {
      const { data } = await ask();
      if (!open.current || !data) return;
      onChanged(data);
      setSaid(done);
    } catch (error) {
      if (open.current) setProblem(failureWords(error));
    } finally {
      if (open.current) setDoing(null);
    }
  };
  const look = () => run("look", "That's how it is now.", () => api.POST("/api/seo/admin/pages/look", { body: { path: page.path } }));
  const make = () => {
    const colours = box.current ? themeColours(box.current) : null;
    return run("make", "It's made, and links shared from now on show it.", () =>
      api.PUT("/api/seo/admin/pictures", { body: { path: page.path, ...(colours ? { colours } : {}) } }),
    );
  };
  const off = () =>
    run("off", "It's off. Links already shared may show it a while longer.", () =>
      api.DELETE("/api/seo/admin/pictures", { params: { query: { path: page.path } } }),
    );

  const opens = page.kind === "page";
  const without = opens && page.image_from !== "page" && page.image_from !== "made";
  return (
    <Dialog wide title={page.title ?? page.path} onClose={onClose}>
      <div ref={box} className="mf-seo-opened">
        <p className="mf-seo-page-path">{page.path}</p>
        {opens ? (
          <div className="mf-seo-previews">
            <OnGoogle page={page} name={site?.name ?? ""} />
            <Shared page={page} />
          </div>
        ) : null}
        <section aria-labelledby="seo-to-fix" className="mf-seo-to-fix">
          <h3 id="seo-to-fix" className="mf-seo-heading">
            {page.faults.length === 0 ? "Nothing to fix" : page.faults.length === 1 ? "One thing to fix" : `${String(page.faults.length)} things to fix`}
          </h3>
          {page.faults.length === 0 ? <p className="mf-seo-aside">It has all that Google and a shared link ask for.</p> : null}
          <ul className="mf-seo-faults">
            {page.faults.map((fault) => (
              <li key={fault}>
                <Pill tone={FAULTS[fault].tone}>{FAULTS[fault].label}</Pill>
                <p className="mf-seo-why">{FAULTS[fault].why(page)}</p>
                <p className="mf-seo-aside">{fixWords(page, fault)}</p>
              </li>
            ))}
          </ul>
        </section>
        {without && may && can && !page.drawable ? (
          <Attention tone="info" what="No picture can be drawn from this title" why="It has letters the picture's typeface doesn't. Give the page a picture of its own instead." />
        ) : null}
        {problem ? (
          <p className="mf-dialog-error" role="alert">
            {problem}
          </p>
        ) : null}
        <p className="mf-seo-aside" role="status">
          {doing === "make" ? "Drawing it…" : doing === "look" ? "Reading the page…" : said}
        </p>
      </div>
      <div className="mf-dialog-actions">
        <Button onClick={onClose}>Done</Button>
        {opens ? (
          <a className={buttonClass({})} href={page.path} target="_blank" rel="noreferrer">
            See the page
          </a>
        ) : null}
        <Button disabled={doing !== null} onClick={() => void look()}>
          Look again
        </Button>
        {may && page.image_from === "made" ? (
          <Button disabled={doing !== null} onClick={() => void off()}>
            Take the picture off
          </Button>
        ) : null}
        {may && can && without && page.drawable ? (
          <Button variant={page.editor === null ? "primary" : "secondary"} disabled={doing !== null} onClick={() => void make()}>
            Make a picture
          </Button>
        ) : null}
        {page.editor === null ? null : (
          <LinkButton variant="primary" to={page.editor}>
            Edit it
          </LinkButton>
        )}
      </div>
    </Dialog>
  );
}
