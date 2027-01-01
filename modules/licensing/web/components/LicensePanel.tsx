// One license beside the list (`dev plans/contracts/licensing.md` §2): who holds it,
// what they paid, its files by signed links, and what can be done: mail its link
// again, end it, or send the money back. Ending and refunding ask first.
import { useQueryClient } from "@tanstack/react-query";
import { useId, useState, type ReactNode } from "react";

import { Button, Dialog, Pill, failureWords, useSession, useToast, when } from "@/kernel";

import { LICENSE, LICENSES, MANAGE_LICENSES, fileWord, money, type HeldFile, type License } from "../admin";
import { api, browser } from "../api";

const NOT_DONE = "That didn't go through. Try again.";

export function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="mf-licensing-fact">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** How a license stands, the same in the list and here. Orders says a lost one in the same words. */
export function LicenseState({ license }: { license: Pick<License, "status" | "held_at" | "lost"> }) {
  if (license.status !== "active") return <Pill tone="neutral">Ended</Pill>;
  if (license.held_at === null) return <Pill tone="success">Active</Pill>;
  return license.lost ? <Pill tone="neutral">Chargeback lost</Pill> : <Pill tone="warning">On hold</Pill>;
}

export function LicensePanel({ license }: { license: License }) {
  const id = useId();
  const session = useSession();
  const may = session.status === "signed-in" && session.can(MANAGE_LICENSES);
  const queryClient = useQueryClient();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<"end" | "refund" | null>(null);
  const path = { params: { path: { license_id: license.id } } };
  const active = license.status === "active";
  const held = active && license.held_at !== null;
  const price = money(license.price, license.currency);

  async function act(what: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await what();
      if (done) toast({ tone: "success", text: done });
    } catch (error) {
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : NOT_DONE });
    } finally {
      setBusy(false);
      setAsking(null);
    }
  }

  async function open(format: HeldFile) {
    const { data } = await api.POST("/api/licensing/licenses/{license_id}/files/{format}/link", { params: { path: { license_id: license.id, format } } });
    if (!data) throw new Error("The site answered without the link.");
    browser.go(data.url);
  }

  async function refresh() {
    await Promise.all([queryClient.invalidateQueries({ queryKey: ["get", LICENSE] }), queryClient.invalidateQueries({ queryKey: ["get", LICENSES] })]);
  }

  return (
    <section className="mf-licensing-panel" aria-labelledby={`${id}-title`}>
      <div className="mf-licensing-words">
        <h2 id={`${id}-title`} className="mf-licensing-title">
          {license.beat}, {license.tier}
        </h2>
        <span className="mf-licensing-quiet mf-licensing-id">{license.license_id}</span>
      </div>
      <div className="mf-licensing-row">
        <LicenseState license={license} />
        {license.exclusive ? <Pill tone="info">Exclusive</Pill> : null}
        {license.test ? <Pill tone="warning">Test mode</Pill> : null}
      </div>
      <dl className="mf-licensing-facts">
        <Fact label="Legal name">{license.legal_name ?? "Erased"}</Fact>
        <Fact label="Artist name">{license.artist_name ?? "None"}</Fact>
        <Fact label="Email">{license.email ?? "None"}</Fact>
        <Fact label="Paid">{price}</Fact>
        <Fact label="Sold">{when(license.issued_at)}</Fact>
        {license.revoked_at ? <Fact label="Ended">{when(license.revoked_at)}</Fact> : null}
      </dl>
      {held ? (
        <p className="mf-licensing-hint" role="status">
          {license.lost ? (
            <>
              The buyer&rsquo;s bank gave them this payment back, so its files stay closed to them.
              {license.exclusive ? " End the license if you want to sell the beat again." : null}
            </>
          ) : (
            <>The buyer&rsquo;s bank took this payment back while it looks into it, so its files are closed to them. They open again by themselves if the bank decides for you.</>
          )}
        </p>
      ) : null}
      {license.files.length > 0 ? (
        <div className="mf-licensing-stack mf-licensing-close">
          <h3 className="mf-licensing-strong mf-licensing-part">Files</h3>
          <div className="mf-licensing-actions">
            {license.files.map((format) => (
              <Button key={format} size="small" disabled={busy} aria-label={`Download the ${fileWord(format)}`} onClick={() => void act(() => open(format))}>
                {format === "agreement" ? "Agreement" : format === "stems" ? "Stems" : fileWord(format)}
              </Button>
            ))}
          </div>
        </div>
      ) : (
        <p className="mf-licensing-hint">It opens nothing now that it&rsquo;s ended.</p>
      )}
      {may && active ? (
        <div className="mf-licensing-pairs mf-licensing-act">
          {held ? null : (
            <>
              <Button
                disabled={busy || !license.email}
                onClick={() => void act(() => api.POST("/api/licensing/admin/licenses/{license_id}/resend", path), "Its link is on its way again. The old one has stopped working.")}
              >
                Resend its link
              </Button>
              <Button
                disabled={busy}
                onClick={() => {
                  setAsking("refund");
                }}
              >
                Refund
              </Button>
            </>
          )}
          <Button
            disabled={busy}
            onClick={() => {
              setAsking("end");
            }}
          >
            End license
          </Button>
        </div>
      ) : null}
      {asking ? (
        <Dialog
          title={asking === "refund" ? "Refund this license?" : "End this license?"}
          onClose={() => {
            setAsking(null);
          }}
        >
          <p className="mf-dialog-lead">
            {asking === "refund"
              ? `All ${price} goes back to the buyer's card through Stripe, and the license ends once Stripe confirms it. This can't be undone.`
              : "The buyer keeps no right to the beat, their downloads stop, and their money isn't sent back: Refund does both. This can't be undone."}
          </p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setAsking(null);
              }}
            >
              Keep it
            </Button>
            <Button
              variant="primary"
              disabled={busy}
              onClick={() =>
                void (asking === "refund"
                  ? act(async () => {
                      await api.POST("/api/licensing/admin/licenses/{license_id}/refund", path);
                      await refresh();
                    }, "The refund is on its way. The license ends once Stripe confirms it.")
                  : act(async () => {
                      await api.POST("/api/licensing/admin/licenses/{license_id}/revoke", path);
                      await refresh();
                    }, "The license is ended."))
              }
            >
              {asking === "refund" ? `Refund ${price}` : "End license"}
            </Button>
          </div>
        </Dialog>
      ) : null}
    </section>
  );
}
