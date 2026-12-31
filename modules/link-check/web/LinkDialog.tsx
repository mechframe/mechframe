// One link, opened from Links: what's wrong with it and what that means to a visitor, each
// page it's on with a way to its editor, and what can be done about it here.
import { useEffect, useRef, useState } from "react";

import { Button, Dialog, LinkButton, LoadError, Pill, TimeAgo, buttonClass, failureWords, useSession } from "@/kernel";

import { WHY, WRITE, api, count, opens, plural, standing, useApiQuery, saysWords, type LinkOpened, type LinkUse, type LinkView } from "./api";

function Uses({ link }: { link: LinkOpened }) {
  // A page has a row for a link, a picture and its share picture each: said together.
  const pages = new Map<string, LinkUse[]>();
  for (const use of link.uses) pages.set(use.path, [...(pages.get(use.path) ?? []), use]);
  const more = link.pages - pages.size;
  return (
    <section aria-labelledby="link-check-uses" className="mf-link-check-opened">
      <h3 id="link-check-uses" className="mf-link-check-heading">
        {link.pages === 1 ? "The page it's on" : `The ${count(link.pages)} pages it's on`}
      </h3>
      <ul className="mf-link-check-uses">
        {[...pages].map(([path, uses]) => {
          const [first] = uses;
          return first ? (
            <li key={path}>
              <span className="mf-link-check-link">
                <a href={path} target="_blank" rel="noreferrer">
                  {first.title}
                </a>
                {uses.map((use) => (
                  <span key={use.kind} className="mf-link-check-where">
                    {saysWords(use)}
                  </span>
                ))}
              </span>
              {first.editor === null ? (
                <span className="mf-link-check-where">Written in the site&apos;s own code</span>
              ) : (
                <LinkButton size="small" to={first.editor} aria-label={`Edit the page: ${first.title}`}>
                  Edit the page
                </LinkButton>
              )}
            </li>
          ) : null;
        })}
      </ul>
      {more > 0 ? <p className="mf-link-check-aside">{`And ${plural(more, "more page")}.`}</p> : null}
    </section>
  );
}

export function LinkDialog({ link, onChanged, onClose }: { link: LinkView; onChanged: () => void; onClose: (said?: string) => void }) {
  const session = useSession();
  const read = useApiQuery("get", "/api/link-check/admin/links/{link_id}", { params: { path: { link_id: link.id } } });
  const [newer, setNewer] = useState<LinkOpened | null>(null);
  const [doing, setDoing] = useState<"check" | "fine" | null>(null);
  const [problem, setProblem] = useState("");
  const [said, setSaid] = useState("");
  const open = useRef(true);
  useEffect(() => {
    open.current = true;
    return () => {
      open.current = false;
    };
  }, []);
  const opened = newer ?? read.data;
  const now = opened ?? link;
  const may = session.status === "signed-in" && session.can(WRITE);
  const stands = standing(now);

  const run = async (what: "check" | "fine", ask: () => Promise<void>) => {
    setDoing(what);
    setProblem("");
    setSaid("");
    try {
      await ask();
      onChanged();
    } catch (error) {
      if (open.current) setProblem(failureWords(error));
    } finally {
      if (open.current) setDoing(null);
    }
  };
  const check = () =>
    run("check", async () => {
      const { data } = await api.POST("/api/link-check/admin/links/{link_id}/check", { params: { path: { link_id: link.id } } });
      if (!data || !open.current) return;
      if (data.link === null) onClose("It's off every page now, so it's off the list.");
      else {
        setNewer(data.link);
        setSaid("That's how it is now.");
      }
    });
  const fine = (is: boolean) =>
    run("fine", async () => {
      const { data } = await api.PUT("/api/link-check/admin/links/{link_id}/fine", { params: { path: { link_id: link.id } }, body: { fine: is } });
      if (!data || !open.current) return;
      setNewer(data);
      setSaid(is ? "It isn't said again unless its trouble changes." : "It's back among the links that need a look.");
    });

  return (
    <Dialog
      wide
      className="mf-link-check-dialog"
      title={now.address}
      onClose={() => {
        onClose();
      }}
    >
      <div className="mf-link-check-opened">
        <div className="mf-link-check-trouble">
          <Pill tone={stands.tone}>{stands.label}</Pill>
          {now.why === null ? null : (
            <>
              <p className="mf-link-check-why">{WHY[now.why].why(now)}</p>
              <p className="mf-link-check-aside">{WHY[now.why].fix}</p>
            </>
          )}
          <p className="mf-link-check-aside">
            {now.since === null ? null : (
              <>
                Found <TimeAgo at={now.since} />.{" "}
              </>
            )}
            {now.asked_at === null ? (
              "It hasn't been checked yet."
            ) : (
              <>
                Last checked <TimeAgo at={now.asked_at} />.
              </>
            )}
          </p>
        </div>
        {opened ? <Uses link={opened} /> : null}
        {read.error && !opened ? <LoadError what="The pages it's on" error={read.error} onRetry={() => void read.refetch()} /> : null}
        {problem ? (
          <p className="mf-dialog-error" role="alert">
            {problem}
          </p>
        ) : null}
        <p className="mf-link-check-aside" role="status">
          {doing === "check" ? "Reading its pages and asking again…" : said}
        </p>
      </div>
      <div className="mf-dialog-actions">
        <Button
          onClick={() => {
            onClose();
          }}
        >
          Done
        </Button>
        <a className={buttonClass({})} href={opens(now)} target="_blank" rel="noreferrer">
          Open it
        </a>
        {may && now.why !== null ? (
          <Button disabled={doing !== null} onClick={() => void fine(!now.fine)}>
            {now.fine ? "It isn't fine" : "It's fine as it is"}
          </Button>
        ) : null}
        <Button variant="primary" disabled={doing !== null} onClick={() => void check()}>
          Check again
        </Button>
      </div>
    </Dialog>
  );
}
