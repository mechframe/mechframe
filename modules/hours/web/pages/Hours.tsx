// When the place is open, /hours (`dev plans/contracts/hours.md` §2): now, the days coming up
// that aren't like the week, the week, and where it is. The words are the server copy's own,
// but for now, which is this minute's, and whose time it is, for someone elsewhere.
import { LoadError, Seo, useSite } from "@/kernel";

import { PATH } from "../api";
import { OpenNow } from "../components/OpenNow";
import { OpeningHours } from "../components/OpeningHours";
import { useHours, zoneWords } from "../reads";
import "../hours.css";

export default function Hours() {
  const site = useSite();
  const { data, error, isPending, refetch } = useHours();
  // Nothing until it answers, so the footer comes with the page (decision 0066).
  if (isPending) return null;
  const title = site ? `Hours · ${site.name}` : "Hours";
  if (!data?.set)
    return (
      <div className="mf-hours">
        <Seo title={title} path={PATH} noindex />
        <h1>Hours</h1>
        {error ? <LoadError what="The hours" error={error} onRetry={() => void refetch()} /> : <p className="mf-hours-quiet">They aren&apos;t here yet.</p>}
      </div>
    );
  const { days, now, place, zone } = data;
  const elsewhere = zoneWords(zone);
  return (
    <div className="mf-hours">
      <Seo title={title} description={data.description} path={PATH} />
      <h1>Hours</h1>
      <div className="mf-hours-top" role="status">
        <OpenNow link={false} />
        {now?.note ? <p>{now.note}</p> : null}
      </div>
      {days.length > 0 ? (
        <section aria-labelledby="hours-coming">
          <h2 id="hours-coming">Coming up</h2>
          <dl className="mf-hours-lines">
            {days.map((day) => (
              <div key={`${day.first} ${day.last}`} className="mf-hours-line">
                <dt>
                  {day.name ? (
                    <>
                      {day.name}
                      <span className="mf-hours-quiet">{day.when}</span>
                    </>
                  ) : (
                    day.when
                  )}
                </dt>
                <dd>
                  {day.words}
                  {day.note ? <span className="mf-hours-quiet">{day.note}</span> : null}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ) : null}
      <section aria-labelledby="hours-week">
        <h2 id="hours-week">The week</h2>
        <OpeningHours />
        {elsewhere ? <p className="mf-hours-quiet">{elsewhere}</p> : null}
      </section>
      {place && (place.lines.length > 0 || place.phone) ? (
        <section aria-labelledby="hours-place">
          <h2 id="hours-place">Find us</h2>
          <address className="mf-hours-place" aria-labelledby="hours-place">
            {place.name ? <span>{place.name}</span> : null}
            {place.lines.map((line) => (
              <span key={line}>{line}</span>
            ))}
            {place.phone ? place.phone_link ? <a href={place.phone_link}>{place.phone}</a> : <span>{place.phone}</span> : null}
            {place.directions ? (
              <a href={place.directions} target="_blank" rel="noreferrer">
                Directions
              </a>
            ) : null}
          </address>
        </section>
      ) : null}
    </div>
  );
}
