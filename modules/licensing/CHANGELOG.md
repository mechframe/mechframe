# Changelog: licensing

## 0.1.0

The backend (decision 0118, `dev plans/contracts/licensing.md`). The admin's pages come in 0.1.1 and the public's in 0.1.2.

- Beats with a tagged preview, a WAV, stems and an MP3, the makers' shares, a genre and moods, published through the kernel's lifecycle.
- Three licenses to start with: Basic, Premium and Exclusive, none with a limit on use. Each is versioned, and so are the agreements.
- The buyer reads the agreement and accepts it before paying, and what's accepted is what's sold: its words, its hash and its PDF never change.
- An exclusive holds its beat while it's paid for and sells once. A second payment is refunded in full. A refund Stripe refuses or fails is asked for again, and the buyer is told once the money is back.
- Private files by signed links, for the account or by the key mailed for the license; a public check of any license; requests for film, TV, ads and games.
