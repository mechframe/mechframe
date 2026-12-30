# Changelog: licensing

## 0.1.2

A fix. The public's pages come in 0.1.3, so still don't put an agreement in use on a public site.

- Fixed: "A new genre…" picked in the beat editor while a save was on its way, just as someone else's save of another field came in, cleared the beat's genre. It asks for the new one's name now, and sends nothing until it has it.
- Fixed: "Use theirs" picked over a new genre, where theirs is none, saved nothing and left the question open. The rest is saved now.
- Fixed: for a beat with no genre, a new one's box opened during a save closed when the save came back.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.1

The staff's pages. The public's come in 0.1.3, so don't put an agreement in use on a public site before then.

- Beats: the list, and an editor with the files, the makers' shares, the prices, a genre and moods of its own, a cover, and Put on sale, Schedule and Take off sale.
- License types, Agreements with what a lawyer still has to write, Licenses sold with Resend, Refund and End license, and Requests.
- Beats and License types say why nothing sells, each with the page that fixes it. `GET /admin/store` answers it.
- The credit line in Settings, and Dashboard cards for requests waiting and for a buyer still owed a refund after a day.
- An agreement's heading is drawn as one in the PDF when it's indented or right under a line. It printed its `##`.
- Text with a NUL character, which Postgres can't hold, is refused with 422. It was a 500.
- One license and one request have an address of their own: `GET /admin/licenses/{id}` and `GET /admin/requests/{id}`.

## 0.1.0

The backend (decision 0118, `dev plans/contracts/licensing.md`). The admin's pages come in 0.1.1 and the public's in 0.1.3.

- Beats with a tagged preview, a WAV, stems and an MP3, the makers' shares, a genre and moods, published through the kernel's lifecycle.
- Three licenses to start with: Basic, Premium and Exclusive, none with a limit on use. Each is versioned, and so are the agreements.
- The buyer reads the agreement and accepts it before paying, and what's accepted is what's sold: its words, its hash and its PDF never change.
- An exclusive holds its beat while it's paid for and sells once. A second payment is refunded in full. A refund Stripe refuses or fails is asked for again, and the buyer is told once the money is back.
- Private files by signed links, for the account or by the key mailed for the license; a public check of any license; requests for film, TV, ads and games.
