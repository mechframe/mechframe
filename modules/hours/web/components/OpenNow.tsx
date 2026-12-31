// "Open now, until 5 PM", for a site's header, footer or home page. Nothing until it's known,
// and nothing while nobody has said when the place is open.
import { Link } from "react-router";

import { PATH } from "../api";
import { useHours } from "../reads";
import "../hours.css";

export type OpenNowProps = {
  /** A link to the Hours page; off where the line already stands on it. */
  link?: boolean;
};

export function OpenNow({ link = true }: OpenNowProps) {
  const now = useHours().data?.now;
  if (!now) return null;
  const said = (
    <>
      <span className="mf-hours-dot" aria-hidden="true" />
      {now.words}
    </>
  );
  const look = now.open ? "mf-hours-now mf-hours-now--open" : "mf-hours-now";
  return link ? (
    <Link to={PATH} className={look}>
      {said}
    </Link>
  ) : (
    <p className={look}>{said}</p>
  );
}
