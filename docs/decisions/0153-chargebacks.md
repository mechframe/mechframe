# 0153: what a buyer's bank takes back closes by itself, and the proof goes to Stripe as a draft

- **Date:** 2026-12-30
- **Status:** Decided; applied with its PR. The owner rated the module Must on 2026-12-30, and the roadmap puts it ahead of its wave.
- **Context:**
  - A buyer can have their bank take a payment back months after the sale. The site never heard: the buyer kept the download or the license, and the owner had days to answer with nothing gathered.
  - Stripe takes one answer to a dispute. What answers it is spread over modules that may not import each other: shop has the parcel, downloads what was fetched, licensing what was agreed to.
- **Decision:**
  1. **payments hears it** (0.1.12): Stripe's three `charge.dispute` notices, the newest by Stripe's own time standing. `payments.dispute.changed` says to look, and `payments.public.held` says how a payment stands. What it bought is closed while the bank has the money or has given it to the buyer.
  2. **Each seller closes what was bought,** and opens it again after: shop (0.1.17, `shop.order.held`), downloads (0.1.14) and licensing (0.1.7). This half comes to every site that sells, with no new module.
  3. **Hook 16, proof of a sale:** a module's `proof.py`'s `PROOF` gives what it recorded of a sale by its `purpose`, and `kernel.proof.about` asks them all (SPEC 1.27).
  4. **The module `chargebacks`** shows each one, what the bank wants and by when, puts the proof on it in Stripe as a draft, and tells the owner (`dev plans/contracts/chargebacks.md`).
- **The choices that are easy to change later:**
  - *Closed at once,* not once the bank decides, which takes 60 to 75 days. A buyer whose bank made a mistake waits, and staff can open it.
  - *The site never sends the answer.* A bank reads one, so a person sends it, in Stripe.
  - *A bank that only asks closes nothing:* no money was taken, and a refund often ends it.
  - *A lost one isn't revoked,* only kept closed, since a bank can change its mind.
  - *The owner's alone,* as Payments is.
- **Alternatives:**
  - *End the license or the download at once:* a win would have to make them again.
  - *Read each dispute back from Stripe:* the owner's key would need a permission it doesn't have, and the notice is signed and whole.
  - *chargebacks asking each seller by name:* the next module that sells would be left out until someone remembered.
- **Consequences:**
  - A site that already takes payments has a step for its owner: add the three notices to its endpoint in Stripe. Until then it's as it was. `updates.json` marks the four as money, so a site that updates itself holds them for its owner.
  - A payment the bank has can't be refunded from here, 409 `payments.disputed`.
  - The spec is 1.27, a minor. The kernel is `0.1.0-dev.32`.
- **See:** SPEC 4, 6 and 7; `kernel/backend/kernel/proof.py`; `modules/payments/backend/payments/disputes.py`; `modules/chargebacks/MODULE.md`.
