// A guide, at /docs, /docs/:page and /docs/:folder/:page (`dev plans/contracts/docs.md`
// §2), to the approved drawings: the search box and the menu, the guide, and what's
// on this page. An address that moved goes to the one the guide has now.
import { Link, Navigate, useLocation, useParams } from "react-router";

import { ApiProblem, LoadError, NotFound, Pill, Seo, useSite } from "@/kernel";

import { DOCS, type Guide } from "../api";
import { GuideMenu } from "../components/GuideMenu";
import { GuideParts } from "../components/GuideParts";
import { useDocsMenu, useGuide } from "../reads";
import "../docs.css";

export default function GuidePage() {
  const { folder, page } = useParams();
  const { hash } = useLocation();
  const asked = [DOCS, folder, page].filter(Boolean).join("/");
  const menu = useDocsMenu();
  const { data: guide, error, refetch } = useGuide(asked);
  if (error instanceof ApiProblem && error.status === 404) return <NotFound />;
  if (guide && guide.path !== asked) return <Navigate to={{ pathname: guide.path, hash }} replace />;
  // Nothing yet, so the frame keeps its footer back too. A menu that failed leaves the guide to be read.
  if (menu.isPending) return null;
  return (
    <div className="mf-docs">
      <GuideMenu sections={menu.data?.sections ?? []} here={asked} />
      {guide ? <Read guide={guide} /> : <div className="mf-docs-guide mf-docs-guide--wait">{error ? <LoadError what="The guide" error={error} onRetry={() => void refetch()} /> : null}</div>}
    </div>
  );
}

function Read({ guide }: { guide: Guide }) {
  const site = useSite();
  return (
    <>
      <Seo title={site ? `${guide.title} · ${site.name}` : guide.title} description={guide.summary} path={guide.path} type="article" />
      <article className={guide.wide ? "mf-docs-guide mf-docs-guide--wide" : "mf-docs-guide"}>
        <div className="mf-docs-head">
          <h1>{guide.title}</h1>
          {guide.badge ? <Pill tone={guide.tone}>{guide.badge}</Pill> : null}
          {guide.detail ? <span className="mf-docs-detail">{guide.detail}</span> : null}
        </div>
        <p className="mf-docs-summary">{guide.summary}</p>
        <GuideParts key={guide.path} parts={guide.parts} />
        <Foot guide={guide} />
      </article>
      {guide.contents.length > 0 ? (
        <nav className="mf-docs-contents" aria-label="On this page">
          <span className="mf-docs-section">On this page</span>
          <ul>
            {guide.contents.map((place) => (
              <li key={place.id}>
                <a href={`#${place.id}`}>{place.title}</a>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}
    </>
  );
}

/** The next guide in its section, and where a change to this one is suggested. */
function Foot({ guide }: { guide: Guide }) {
  if (!guide.next && !guide.edit) return null;
  return (
    <div className="mf-docs-foot">
      {guide.next ? (
        <p>
          <Link to={guide.next.path}>Next: {guide.next.title}</Link>
        </p>
      ) : null}
      {guide.edit ? (
        <p>
          <a href={guide.edit}>Suggest a change to this page</a>
        </p>
      ) : null}
    </div>
  );
}
