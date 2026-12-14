// Messages, a member's page (community 0.2.0; `dev plans/contracts/community-dms.md`, The
// web; VM Website's Messages board, its 22 states): `/community/messages`, the inbox, and
// `/community/messages/:id`, a conversation, in Community's chat look. The heading (DW1),
// then the conversations (380px, newest first) beside the one open, or "Choose a
// conversation…" (DW3) with none; 760px and narrower, the inbox alone or the conversation
// alone with a way back. The live socket watches no channel here: it brings the reader's
// direct messages, the other's typing and who's online. With the switch off it isn't here.
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";

import { LinkButton, LoadError, NotFound, Seo, useSession, useSite } from "@/kernel";

import { keys, readOverview } from "../api";
import { Choose, Conversation } from "../Conversation";
import { Inbox } from "../Inbox";
import { useLive } from "../live";
import "../community.css";

export default function Messages() {
  const { id = null } = useParams();
  const session = useSession();
  const site = useSite();
  const overview = useQuery({ queryKey: keys.overview, queryFn: readOverview, staleTime: 30_000 });
  const live = useLive(null, null, overview.dataUpdatedAt);
  const verified = session.status === "signed-in" && session.user.verified;

  if (overview.isError && !overview.data) {
    return (
      <div className="mf-community-page">
        <div className="mf-community-hero">
          <LoadError what="Your messages" error={overview.error} onRetry={() => void overview.refetch()} />
        </div>
      </div>
    );
  }
  if (overview.data && !overview.data.direct_messages) return <NotFound />;

  const artists = new Set((overview.data?.artists ?? []).flatMap((each) => (each.id ? [each.id] : [])));
  // The socket's word on who's online, when it names everyone (its list stops at 50); else the card's.
  const complete = live.online && live.online.people.length >= live.online.count ? live.online : null;
  const online = complete ? new Set(complete.people.flatMap((each) => (each.id ? [each.id] : []))) : null;
  return (
    <div className="mf-community-page">
      <Seo title={site ? `Messages · ${site.name}` : "Messages"} path={id ? `/community/messages/${id}` : "/community/messages"} noindex />
      <section className="mf-community-hero">
        <div className="mf-community-heading">
          <h1 className="mf-community-title">Messages</h1>
          {/* The site's words or community's (0.3.1), as on the Community page. */}
          <p className="mf-community-lead">{overview.data?.messages_lead ?? "\u00a0"}</p>
        </div>
        <div className="mf-community-row">
          <LinkButton to="/community" className="mf-community-button">
            Community
          </LinkButton>
        </div>
      </section>
      <section className="mf-community-chat" aria-label="Direct messages">
        <div className="mf-dm" data-open={id ? "true" : "false"}>
          {overview.data ? <Inbox open={id} artists={artists} /> : null}
          {!overview.data ? (
            <p className="mf-community-none">Loading…</p>
          ) : id ? (
            <Conversation
              key={id}
              id={id}
              verified={verified}
              timedOut={overview.data.timed_out_until}
              status={live.status}
              artists={artists}
              online={online}
              typing={live.dmTyping}
              onTyping={live.typedDm}
            />
          ) : (
            <Choose />
          )}
        </div>
      </section>
    </div>
  );
}
