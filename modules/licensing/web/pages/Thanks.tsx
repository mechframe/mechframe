// Back from Stripe's page once it's paid, /beats/thanks. The license is written when
// Stripe's own notice comes, a moment later, and its files are mailed; someone
// signed in finds them in their account too.
import { Link } from "react-router";

import { Seo, useSession, useSite } from "@/kernel";

import { STORE_PAGE } from "../store";

import "../store.css";

export default function Thanks() {
  const site = useSite();
  const session = useSession();
  return (
    <div className="mf-beats mf-beats--words">
      <Seo title={site ? `Thank you · ${site.name}` : "Thank you"} noindex />
      <h1>Thank you</h1>
      <p>Your files and your agreement are on their way to the email address you gave.</p>
      {session.status === "signed-in" ? (
        <p>
          They&rsquo;re under Licenses in <Link to="/account">your account</Link> too, once the payment is confirmed.
        </p>
      ) : null}
      <p>
        <Link to={STORE_PAGE}>Back to the beats</Link>
      </p>
    </div>
  );
}
