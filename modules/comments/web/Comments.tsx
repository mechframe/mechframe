// The comments under a thing (`content.comments`; `dev plans/contracts/comments.md` §2),
// drawn as VM Website's Post board draws them: the heading and Top or Newest, the form,
// then each comment with its name, badge, time, words, heart, Reply and Report, and
// its replies one level in. A comment staff took away reads "This comment was
// removed.", its replies kept. Twenty comments a page, then More comments. Another
// sort keeps the shown page until its own has loaded, so the page under it stays put.
//
// The hearts are reactions' `love` (decision 0069), read for the whole page at once
// (`primeReactions`) and drawn by the kernel's `ReactionParts`, small. A thing the site
// doesn't show now, or a read that fails, draws nothing: the page goes on without it.
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type ReactNode } from "react";

import { ReactionParts, TimeAgo } from "@/kernel";
import { primeReactions } from "@/modules/reactions/public";

import { COMMENT, THREAD, api, useApiQuery, type Sort, type Thread, type ThreadComment } from "./api";
import { CommentForm } from "./CommentForm";
import { CommentIcon } from "./icons";
import { ReportButton } from "./Report";
import "./comments.css";

type Props = { type: string; id: string };

type More = { after: number; items: ThreadComment[]; next: string | null };

/** Every comment and reply on the page, for one read of their hearts. */
function idsOf(items: ThreadComment[]): string[] {
  return items.flatMap((each) => [each.id, ...each.replies.map((reply) => reply.id)]);
}

function Hearts({ ids, children }: { ids: string[]; children: ReactNode }) {
  const queryClient = useQueryClient();
  // The page's hearts in one read before their rows draw, so each row finds its own.
  const primed = useQuery({
    queryKey: ["comments", "hearts", ids],
    queryFn: async () => {
      await primeReactions(queryClient, COMMENT, ids);
      return true;
    },
    staleTime: 30_000,
    retry: false,
  });
  return primed.isPending ? null : <>{children}</>;
}

function One({
  comment,
  thread,
  reply,
  onReply,
}: {
  comment: ThreadComment;
  thread: Thread;
  reply?: boolean;
  onReply?: () => void;
}) {
  if (comment.removed) {
    return (
      <p className="mf-comment-removed" id={`comment-${comment.id}`}>
        This comment was removed.
      </p>
    );
  }
  return (
    <article className={reply ? "mf-comment mf-comment--reply" : "mf-comment"} id={`comment-${comment.id}`} aria-label={`${comment.name ?? ""}'s comment`}>
      <span className="mf-comment-avatar" aria-hidden="true">
        <CommentIcon name="user" size={22} />
      </span>
      <div className="mf-comment-main">
        <p className="mf-comment-head">
          <span className="mf-comment-name">{comment.name}</span>
          {comment.badge ? (
            <span className="mf-comment-badge">
              <span className="mf-comment-badge-dot" aria-hidden="true" />
              {comment.badge}
            </span>
          ) : null}
          <TimeAgo at={comment.at} className="mf-comment-time" />
        </p>
        {/* Made on the server and cleaned to p, br and a (`service.html_of`). */}
        <div className="mf-comment-words" dangerouslySetInnerHTML={{ __html: comment.html ?? "" }} />
        <div className="mf-comment-actions">
          <ReactionParts type={COMMENT} id={comment.id} keys={["love"]} small />
          {thread.open && onReply ? (
            <button type="button" className="mf-comment-action" onClick={onReply}>
              <CommentIcon name="reply" />
              Reply
            </button>
          ) : null}
          <ReportButton id={comment.id} />
        </div>
      </div>
    </article>
  );
}

export default function Comments({ type, id }: Props) {
  const heading = useId();
  const [sort, setSort] = useState<Sort>("top");
  // The reply form, under its top-level comment, answering the comment pressed: a
  // reply's own id, which the server takes to its top-level one, so a reply under a
  // removed comment still goes (Codex on #175).
  const [replyTo, setReplyTo] = useState<{ top: string; parent: string } | null>(null);
  // The shown page stays while another sort loads (VM Website's B1).
  const read = useApiQuery("get", THREAD, { params: { query: { type, id, sort } } }, { placeholderData: keepPreviousData });
  // The pages after the first, for the first page they follow: a new read of the first
  // (another sort, a comment shown) starts over from it, as the admin's lists do.
  const [extra, setExtra] = useState<More | null>(null);
  const [loading, setLoading] = useState(false);
  const [moreFailed, setMoreFailed] = useState(false);
  if (read.error || !read.data) return null;
  const thread = read.data;
  const more = extra?.after === read.dataUpdatedAt ? extra : null;
  const items = [...thread.items, ...(more?.items ?? [])];
  const next = more ? more.next : thread.next_cursor;

  const showMore = async () => {
    if (!next) return;
    const after = read.dataUpdatedAt;
    setLoading(true);
    setMoreFailed(false);
    try {
      const { data } = await api.GET(THREAD, { params: { query: { type, id, sort, cursor: next } } });
      if (data) setExtra({ after, items: [...(more?.items ?? []), ...data.items], next: data.next_cursor });
    } catch {
      setMoreFailed(true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="mf-comments" aria-labelledby={heading}>
      <div className="mf-comments-top">
        <h2 id={heading}>Comments</h2>
        <div role="group" aria-label="Sort comments" className="mf-comments-sort">
          {(["top", "newest"] as const).map((each) => (
            <button
              key={each}
              type="button"
              className="mf-comments-chip"
              aria-pressed={sort === each}
              onClick={() => {
                setSort(each);
              }}
            >
              {each === "top" ? "Top" : "Newest"}
            </button>
          ))}
        </div>
      </div>
      <CommentForm type={type} id={id} thread={thread} />
      <Hearts ids={idsOf(items)}>
        <div className="mf-comments-list">
          {items.map((comment) => (
            <div key={comment.id} className="mf-comments-thread">
              <One
                comment={comment}
                thread={thread}
                onReply={() => {
                  setReplyTo(replyTo?.parent === comment.id ? null : { top: comment.id, parent: comment.id });
                }}
              />
              {comment.replies.map((reply) => (
                <One
                  key={reply.id}
                  comment={reply}
                  thread={thread}
                  reply
                  onReply={() => {
                    // A reply to a reply answers its top-level comment (§8, 2), on the server.
                    setReplyTo(replyTo?.parent === reply.id ? null : { top: comment.id, parent: reply.id });
                  }}
                />
              ))}
              {replyTo?.top === comment.id && thread.open ? (
                <div className="mf-comment-reply-form">
                  <CommentForm
                    type={type}
                    id={id}
                    thread={thread}
                    parentId={replyTo.parent}
                    onDone={() => {
                      setReplyTo(null);
                    }}
                  />
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </Hearts>
      {next ? (
        <button type="button" className="mf-comments-more" onClick={() => void showMore()} disabled={loading}>
          {loading ? "Loading…" : "More comments"}
        </button>
      ) : null}
      {moreFailed ? <p role="status">The next comments didn&apos;t load. Try again.</p> : null}
    </section>
  );
}
