// Content › Review requests, /admin/review-requests (`dev plans/contracts/review-requests.md`
// §2): whether they're on, then who is still to be asked, who was, who never is, and
// the email itself. Add a customer is the page's own action.
import { useState } from "react";
import { useSearchParams } from "react-router";

import { AdminPage, Button, LoadError, Tabs, useSession } from "@/kernel";

import { OVERVIEW, SWITCH, useApiQuery } from "../api";
import { CustomerForm } from "../components/CustomerForm";
import { Asked, DontAsk, ToAsk } from "../components/Lists";
import { Sending, TheEmail } from "../components/Sending";
import "../review-requests.css";

const TABS = ["to-ask", "asked", "dont-ask", "email"] as const;
type Tab = (typeof TABS)[number];

const tabOf = (value: string | null): Tab => TABS.find((each) => each === value) ?? "to-ask";

const withCount = (label: string, count: number) => (count > 0 ? `${label} (${count.toLocaleString("en-US")})` : label);

export default function AdminReviewRequests() {
  const session = useSession();
  const maySwitch = session.status === "signed-in" && session.can(SWITCH);
  const [search, setSearch] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const tab = tabOf(search.get("tab"));
  const read = useApiQuery("get", OVERVIEW);
  const overview = read.data;
  const counts = overview?.counts;
  const on = overview?.on ?? false;
  return (
    <AdminPage
      page="Review requests"
      title="Review requests"
      lead="One email to each customer a few days after the work is done, with a link to leave you a review."
      actions={
        <Button
          variant="primary"
          icon="plus"
          onClick={() => {
            setAdding(true);
          }}
        >
          Add a customer
        </Button>
      }
    >
      <div className="mf-reviews">
        {read.error && !overview ? <LoadError what="Whether review requests are on" error={read.error} onRetry={() => void read.refetch()} /> : null}
        {overview ? <Sending overview={overview} maySwitch={maySwitch} /> : null}
        <Tabs
          label="Review requests"
          selected={tab}
          onSelect={(next) => {
            setSearch(next === "to-ask" ? {} : { tab: next });
          }}
          tabs={[
            { id: "to-ask", label: withCount("To ask", (counts?.waiting ?? 0) + (counts?.held ?? 0)), panel: tab === "to-ask" ? <ToAsk on={on} sends={on && overview?.missing.length === 0} /> : null },
            { id: "asked", label: "Asked", panel: tab === "asked" ? <Asked /> : null },
            { id: "dont-ask", label: "Don't ask", panel: tab === "dont-ask" ? <DontAsk /> : null },
            { id: "email", label: "The email", panel: tab === "email" && overview ? <TheEmail overview={overview} /> : null },
          ]}
        />
      </div>
      {adding ? (
        <CustomerForm
          request={null}
          on={on}
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
    </AdminPage>
  );
}
