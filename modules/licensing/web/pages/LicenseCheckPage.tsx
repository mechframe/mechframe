// Whether a license is real, /license/:number (`dev plans/contracts/licensing.md` §2):
// the page an agreement prints. It says the beat, the license, the artist name and
// the day, and never the buyer's legal name or address. Unknown and malformed numbers
// read the same.
import { useParams } from "react-router";

import { ApiProblem, Card, LoadError, Pill, Seo, useSite, type Tone } from "@/kernel";

import { useLicenseCheck } from "../reads";
import { dayOf, type LicenseCheck } from "../store";

import "../store.css";

const SAID: Record<LicenseCheck["status"], { tone: Tone; pill: string; words: string }> = {
  active: { tone: "success", pill: "Valid", words: "This license is real, and it stands." },
  revoked: { tone: "danger", pill: "Not valid", words: "This license was refunded or ended. It no longer gives any rights." },
  test: { tone: "warning", pill: "Test", words: "This license was made to try the store with a test card. It gives no rights." },
};

/** While its payment is being looked into it gives no rights, and why is nobody else's business. */
const HELD: (typeof SAID)["active"] = { tone: "warning", pill: "On hold", words: "This license is on hold, so it gives no rights right now. Ask whoever holds it." };

function Found({ license }: { license: LicenseCheck }) {
  const said = license.held ? HELD : SAID[license.status];
  const facts: [string, string][] = [
    ["Beat", license.beat],
    ["License", license.tier],
    ["Licensed to", license.artist_name ?? "Name removed"],
    ["Issued", dayOf(license.issued_at)],
    ["Number", license.license_id],
  ];
  return (
    <Card title={said.words} actions={<Pill tone={said.tone}>{said.pill}</Pill>}>
      <dl className="mf-beats-facts">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

export default function LicenseCheckPage() {
  const site = useSite();
  const { number = "" } = useParams();
  const found = useLicenseCheck(number);
  const unknown = found.error instanceof ApiProblem && found.error.status === 404;
  return (
    <div className="mf-beats mf-beats--words">
      <Seo title={site ? `License check · ${site.name}` : "License check"} noindex />
      <h1>License check</h1>
      {unknown ? (
        <p role="status">There&rsquo;s no license with that number. Check it against the agreement: it starts with LIC and has four groups of four.</p>
      ) : found.error && !found.data ? (
        <LoadError what="The license" error={found.error} onRetry={() => void found.refetch()} />
      ) : found.data ? (
        <Found license={found.data} />
      ) : (
        <p aria-busy="true">Checking the number…</p>
      )}
    </div>
  );
}
