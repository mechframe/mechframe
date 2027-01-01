// An order beside the list (`dev plans/contracts/marketplace.md` §2 B; VM Website's
// AdminOrders board): its number, who bought it, its first picture and items,
// the total, how it was paid and where it ships. Then what can be done: one to
// ship takes a tracking number and Mark as shipped, or Refund; one with nothing
// to ship offers other modules' actions (`shop.order.actions`, downloads'
// "Resend download links") and Refund; the rest Resend receipt. One the buyer's
// bank has (decision 0153) says so and does neither until that's settled. Refund is the
// whole order, before shipping, and asks first. Its history last.
import { useQueryClient } from "@tanstack/react-query";
import { useId, useState, type ReactNode } from "react";

import { ApiProblem, Button, Dialog, Field, Input, OrderActionParts, failureWords, useToast, when } from "@/kernel";
import { Picture } from "@/modules/media/public";

import { ADMIN_ORDER, ADMIN_ORDERS, addressOf, itemsOf, numberOf, type AdminOrder } from "../admin";
import { api, money } from "../api";

const MAX_TRACKING = 200;

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="mf-shop-fact">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function history(order: AdminOrder): { words: string; at: string }[] {
  const said: { words: string; at: string | null }[] = [
    { words: order.status === "pending" ? "Sent to Stripe's page" : "Checked out", at: order.created_at },
    { words: "Paid on Stripe", at: order.paid_at },
    { words: "Receipt emailed", at: order.receipt_at },
    { words: order.tracking ? `Shipped, tracking ${order.tracking}` : "Shipped", at: order.shipped_at },
    { words: order.lost ? "Their bank took the payment back" : "On hold: their bank took the payment back", at: order.held_at },
    { words: "Refund asked", at: order.refund_asked_at },
    { words: "Refunded", at: order.refunded_at },
  ];
  return said.filter((each): each is { words: string; at: string } => each.at !== null);
}

export function OrderPanel({ order }: { order: AdminOrder }) {
  const id = useId();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [tracking, setTracking] = useState("");
  const [busy, setBusy] = useState(false);
  const [refunding, setRefunding] = useState(false);
  const refundAsked = order.refund_asked_at !== null && order.status === "paid";
  const held = order.held_at !== null && order.status === "paid";
  const toShip = order.status === "paid" && order.fulfilment === "to_ship" && !refundAsked && !held;
  const digital = order.status === "paid" && order.fulfilment === "none" && !refundAsked && !held;
  const ships = order.lines.some((line) => line.ships);
  const delivers = order.lines.flatMap((line) => line.delivers);
  const who = order.name ?? order.email ?? "Someone";
  const kind = order.user_id ? "Member" : "Guest";
  const total =
    order.total === null
      ? "Not paid yet"
      : order.shipping
        ? `${money(order.total, order.currency)}, shipping ${money(order.shipping, order.currency)}`
        : money(order.total, order.currency);
  const paidWith = `Stripe${order.live ? "" : " in test mode"}${order.card_last4 ? `, card ending ${order.card_last4}` : ""}`;

  async function act(what: () => Promise<{ data?: AdminOrder | undefined }>, done: string) {
    setBusy(true);
    try {
      const { data } = await what();
      if (data) queryClient.setQueryData(["get", ADMIN_ORDER, { params: { path: { order_id: order.id } } }], data);
      await queryClient.invalidateQueries({ queryKey: ["get", ADMIN_ORDERS] });
      toast({ tone: "success", text: done });
      return true;
    } catch (error) {
      toast({ tone: "danger", text: error instanceof Error ? failureWords(error) : "That didn't go through. Try again." });
      if (error instanceof ApiProblem) await queryClient.invalidateQueries({ queryKey: ["get", ADMIN_ORDER] });
      return false;
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mf-shop-order" aria-labelledby={`${id}-number`}>
      <div className="mf-shop-order-head">
        <h2 id={`${id}-number`} className="mf-shop-order-number">
          {numberOf(order)}
        </h2>
        <span className="mf-shop-quiet">{[who, kind, order.email && order.name ? order.email : null].filter(Boolean).join(", ")}</span>
      </div>
      <div className="mf-shop-order-items">
        {order.picture ? (
          <Picture image={{ ...order.picture, decorative: true }} sizes="48px" className="mf-shop-order-picture" />
        ) : (
          <span className="mf-shop-order-picture" aria-hidden="true" />
        )}
        <span>{itemsOf(order.lines)}</span>
      </div>
      <dl className="mf-shop-facts">
        <Row label="Total">{total}</Row>
        {order.status !== "pending" ? <Row label="Paid with">{paidWith}</Row> : null}
        {ships && order.address ? <Row label="Ships to">{addressOf(order.address)}</Row> : null}
        {ships && order.rate_label ? <Row label="Shipping">{order.rate_label}</Row> : null}
      </dl>
      {toShip ? (
        <div className="mf-shop-order-act">
          <Field label="Tracking number">
            <Input
              value={tracking}
              placeholder="Carrier and number"
              maxLength={MAX_TRACKING}
              onChange={(event) => {
                setTracking(event.target.value);
              }}
            />
          </Field>
          <div className="mf-shop-actions">
            <Button
              variant="primary"
              disabled={busy}
              onClick={() =>
                void act(
                  () => api.POST("/api/shop/admin/orders/{order_id}/ship", { params: { path: { order_id: order.id } }, body: { tracking: tracking.trim() } }),
                  `${numberOf(order)} is marked shipped. The buyer is emailed.`,
                ).then((done) => {
                  if (done) setTracking("");
                })
              }
            >
              Mark as shipped
            </Button>
            {order.refundable ? (
              <Button
                disabled={busy}
                onClick={() => {
                  setRefunding(true);
                }}
              >
                Refund
              </Button>
            ) : null}
          </div>
          <span className="mf-shop-note">Marking it shipped emails the customer with the tracking number.</span>
        </div>
      ) : digital ? (
        <div className="mf-shop-order-act mf-shop-actions">
          <OrderActionParts orderId={order.id} number={order.number} status={order.status} delivers={delivers} />
          {order.refundable ? (
            <Button
              disabled={busy}
              onClick={() => {
                setRefunding(true);
              }}
            >
              Refund
            </Button>
          ) : null}
        </div>
      ) : order.status === "paid" || order.status === "refunded" ? (
        <div className="mf-shop-order-act">
          {held && order.lost ? (
            <p className="mf-shop-hint" role="status">
              {`The buyer’s bank decided for the buyer and gave them the money back${
                order.fulfilment === "shipped" ? ". It had shipped already." : ships ? ", so it doesn’t ship." : ", so what it delivered stays closed."
              }`}
            </p>
          ) : held ? (
            <p className="mf-shop-hint" role="status">
              {order.fulfilment === "shipped"
                ? "The buyer’s bank took this payment back while it looks into it. It had shipped already."
                : `The buyer’s bank took this payment back while it looks into it, so ${ships ? "it doesn’t ship" : "what it delivered is on hold"}. That ends by itself if the bank decides for you.`}
            </p>
          ) : refundAsked ? (
            <p className="mf-shop-hint" role="status">
              A refund is under way: it turns refunded once Stripe says the money went back, and it won&rsquo;t ship.
            </p>
          ) : null}
          <div className="mf-shop-actions">
            <Button
              disabled={busy || !order.email}
              onClick={() => void act(() => api.POST("/api/shop/admin/orders/{order_id}/receipt", { params: { path: { order_id: order.id } } }), "The receipt is on its way again.")}
            >
              Resend receipt
            </Button>
          </div>
        </div>
      ) : null}
      <div className="mf-shop-history">
        <h3 className="mf-shop-strong">History</h3>
        <ul>
          {history(order).map((each) => (
            <li key={each.words}>
              {each.words}, {when(each.at)}
            </li>
          ))}
        </ul>
      </div>
      {refunding ? (
        <Dialog
          title={`Refund ${numberOf(order)}?`}
          onClose={() => {
            setRefunding(false);
          }}
        >
          <p className="mf-dialog-lead">
            {order.total === null ? "The whole order" : `All ${money(order.total, order.currency)}`} goes back to the buyer&rsquo;s card through Stripe,
            and {ships ? "it won’t ship" : "what it delivered stops working"}. This can&rsquo;t be undone.
          </p>
          <div className="mf-dialog-actions">
            <Button
              onClick={() => {
                setRefunding(false);
              }}
            >
              Keep it
            </Button>
            <Button
              variant="primary"
              disabled={busy}
              onClick={() =>
                void act(
                  () => api.POST("/api/shop/admin/orders/{order_id}/refund", { params: { path: { order_id: order.id } } }),
                  "The refund is asked of Stripe. The order turns refunded once it's done.",
                ).then(() => {
                  setRefunding(false);
                })
              }
            >
              Refund
            </Button>
          </div>
        </Dialog>
      ) : null}
    </section>
  );
}
