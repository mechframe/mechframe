// The page a mailed key opens, /beats/files/:key: the license, its files and its
// agreement, for a buyer with no account. Each Download makes a fresh link.
import { Link, useParams } from "react-router";

import { ApiProblem, Card, LoadError, Seo, useSite } from "@/kernel";

import { LicenseFiles } from "../components/LicenseFiles";
import { useLicenseKey, useLicenseKeyLink } from "../reads";
import { checkPath, dayOf } from "../store";

import "../store.css";

export default function LicenseKeyPage() {
  const site = useSite();
  const { key = "" } = useParams();
  const found = useLicenseKey(key);
  const link = useLicenseKeyLink();
  const license = found.data;
  const unknown = found.error instanceof ApiProblem && (found.error.status === 404 || found.error.status === 422);
  return (
    <div className="mf-beats mf-beats--words">
      <Seo title={site ? `Your license · ${site.name}` : "Your license"} noindex />
      <h1>Your license</h1>
      {unknown ? (
        <p>This link doesn&rsquo;t open a license. Check it against the one in your email: only the newest one works.</p>
      ) : found.error && !license ? (
        <LoadError what="Your license" error={found.error} onRetry={() => void found.refetch()} />
      ) : !license ? (
        <p aria-busy="true">Finding your license…</p>
      ) : (
        <Card title={`${license.beat}, ${license.tier}`} description={`Licensed ${dayOf(license.issued_at)}`}>
          {license.status === "revoked" ? (
            <p>This license was refunded or ended, so its files are closed.</p>
          ) : (
            <LicenseFiles license={license} link={(format) => link.mutateAsync({ params: { path: { key, format } } })} />
          )}
          <p className="mf-beats-quiet">
            License number <Link to={checkPath(license.license_id)}>{license.license_id}</Link>. Anyone can check it there.
          </p>
        </Card>
      )}
    </div>
  );
}
