// The account's Downloads (`account.section`; `dev plans/contracts/marketplace.md` §2 C):
// everything the person bought to download, each with Download, which makes a fresh
// link and spends one of its uses, as VM Website's Downloads board draws the list.
import { ApiProblem, Button, EmptyState, LoadError } from "@/kernel";

import { ON_HOLD, described, follow, usesLeft, type MyDownload } from "./api";
import { useDownloadLink, useMyDownloads } from "./reads";
import "./downloads.css";

function Item({ item, readAt }: { item: MyDownload; readAt: number }) {
  const link = useDownloadLink();
  const refused = link.error instanceof ApiProblem && link.error.code === "downloads.used_up";
  const held = item.held || (link.error instanceof ApiProblem && link.error.code === "downloads.held" && readAt <= link.submittedAt);
  // A refusal stands until the list is read again; then the list's count says, so
  // Download is back once staff allow more (CodeRabbit on #221).
  const used = refused && readAt <= link.submittedAt;
  return (
    <li className="mf-downloads-row">
      <div className="mf-downloads-words">
        <span className="mf-downloads-title">{item.title}</span>
        <span className="mf-downloads-line">{described(item)}</span>
        <span className="mf-downloads-left">{held ? "On hold" : usesLeft(item)}</span>
      </div>
      {held ? (
        <span className="mf-downloads-done">{ON_HOLD}</span>
      ) : item.uses_left <= 0 || used ? (
        <span className="mf-downloads-done">Download limit reached</span>
      ) : (
        <Button
          variant="primary"
          className="mf-downloads-button"
          disabled={link.isPending}
          onClick={() => {
            void link.mutateAsync({ params: { path: { file_id: item.file_id } } }).then((made) => {
              follow(made.url);
            }, () => undefined);
          }}
        >
          Download
        </Button>
      )}
      {link.error && !refused && !held ? (
        <p role="alert" className="mf-downloads-alert">
          The link couldn&apos;t be made. Try again in a moment.
        </p>
      ) : null}
    </li>
  );
}

export default function AccountDownloads() {
  const mine = useMyDownloads();
  if (mine.error) return <LoadError what="Your downloads" error={mine.error} onRetry={() => void mine.refetch()} />;
  if (!mine.data) {
    return (
      <p className="mf-downloads-muted" role="status">
        Loading your downloads…
      </p>
    );
  }
  if (!mine.data.in_account) return <p>Download what you bought from the links in your email.</p>;
  if (!mine.data.items.length) return <EmptyState title="Nothing to download yet">Files you buy show up here.</EmptyState>;
  return (
    <ul className="mf-downloads-list" aria-label="Your downloads">
      {mine.data.items.map((item) => (
        <Item key={item.file_id} item={item} readAt={mine.dataUpdatedAt} />
      ))}
    </ul>
  );
}
