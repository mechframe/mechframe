# Changelog: feeds

## 0.1.0

The first version (`dev plans/contracts/feeds.md`, decision 0161).

- What's new on the site as RSS: everything at `/feed`, and one feed for each module that publishes, such as `/feed/blog`. No module writes anything for it.
- Each public page's head names them, so a reader given any page's address finds them.
- `/admin/feeds`: each feed's address to copy, a switch for each kind, a post's whole text or its description alone, and how many things a feed holds.
- `feeds.public`: `rss`, for a module that makes a feed of its own.
- It requires the kernel `^0.1.0-dev.35`, which holds hook 19.
