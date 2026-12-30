// The account's Licenses (`account.section`; `dev plans/contracts/licensing.md` §2):
// every license the person bought, its files and its agreement, and the page anyone
// can check it on.
import { Link } from "react-router";

import { Button, EmptyState, LoadError, Pill } from "@/kernel";

import { LicenseFiles } from "./components/LicenseFiles";
import { useLicenseLink, useMyLicenses } from "./reads";
import { checkPath, dayOf, type MyLicense } from "./store";

import "./store.css";

function Item({ license }: { license: MyLicense }) {
  const link = useLicenseLink();
  return (
    <li className="mf-beats-license">
      <div className="mf-beats-license-words">
        <span className="mf-beats-license-name">
          {license.beat}, {license.tier}
        </span>
        <span className="mf-beats-quiet">
          Licensed {dayOf(license.issued_at)}. <Link to={checkPath(license.license_id)}>{license.license_id}</Link>
        </span>
      </div>
      {license.status === "revoked" ? (
        <Pill tone="neutral">Refunded or ended</Pill>
      ) : (
        <LicenseFiles license={license} link={(format) => link.mutateAsync({ params: { path: { license_id: license.id, format } } })} />
      )}
    </li>
  );
}

export default function AccountLicenses() {
  const mine = useMyLicenses();
  if (mine.error && !mine.data) return <LoadError what="Your licenses" error={mine.error} onRetry={() => void mine.refetch()} />;
  if (!mine.data) return <p className="mf-beats-quiet">Loading your licenses…</p>;
  const found = mine.data.pages.flatMap((each) => each.items);
  if (!found.length) return <EmptyState title="No licenses yet">The beats you license show up here, with their files and agreements.</EmptyState>;
  return (
    <>
      <ul className="mf-beats-licenses" aria-label="Your licenses">
        {found.map((each) => (
          <Item key={each.id} license={each} />
        ))}
      </ul>
      {mine.isFetchNextPageError ? (
        <LoadError what="Your next licenses" error={mine.error} onRetry={() => void mine.fetchNextPage()} />
      ) : mine.hasNextPage ? (
        <Button disabled={mine.isFetchingNextPage} onClick={() => void mine.fetchNextPage()}>
          Load more
        </Button>
      ) : null}
    </>
  );
}
