# Changelog

## 0.1.0 (2026-11-28)

- Comments (`dev plans/contracts/comments.md`, decision 0069): approved comments under any module's live thing, named by its content type and id through item references; Top or Newest, replies one level in; a guest's comment and anyone's first waiting on Comments to approve, with Approve, Don't publish and Spam; held text kept in Spam; reactions' heart on each; reports to the kernel's moderation queue; replies by mail, a guest's once their address is confirmed; the post's server copy holding its comments; the Dashboard's count of the waiting; export and erase.
- The kernel's `content.comments` slot and `CommentParts`, `refs.Ref.open`, page parts (`server_copy.Part`, `Page.thing`), and the kit's `TimeAgo` (decision 0069).
