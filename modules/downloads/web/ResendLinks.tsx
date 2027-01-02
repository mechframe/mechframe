// "Resend download links" on a paid order: downloads' part of the slot
// `shop.order.actions` (decision 0089), which shop's order panel draws through the
// kernel's `OrderActionParts` for a paid order with nothing to ship. Every download the
// order delivered is mailed again with new links. It draws nothing unless the order is
// paid and delivers a file of downloads'; the binding offers it only to those who hold
// `downloads.access.manage`, the permission its route asks for.
import { ApiProblem, Button, useToast, type OrderActionPartProps } from "@/kernel";

import { RESEND_ORDER, TYPE, useApiMutation } from "./api";

export default function ResendLinks({ orderId, status, delivers }: OrderActionPartProps) {
  const toast = useToast();
  const resend = useApiMutation("post", RESEND_ORDER);
  if (status !== "paid" || !delivers.some((thing) => thing.type === TYPE)) return null;
  return (
    <Button
      disabled={resend.isPending}
      onClick={() => {
        resend.mutate(
          { params: { path: { order_id: orderId } } },
          {
            onSuccess: (sent) => {
              toast({
                tone: sent.sent ? "success" : "neutral",
                text: sent.sent ? "Download links sent again. The old ones stop working." : "There's no address to send them to.",
              });
            },
            onError: (error) => {
              toast({
                tone: "danger",
                text:
                  error instanceof ApiProblem && error.code === "downloads.nothing_to_send"
                    ? "This order has no downloads to send."
                    : error instanceof ApiProblem && error.code === "downloads.held"
                      ? error.extra.lost === true
                        ? "The buyer's bank gave them this payment back, so its links aren't sent."
                        : "The buyer's bank took this payment back, so its links aren't sent until that's settled."
                      : "That didn't go through. Try again.",
              });
            },
          },
        );
      }}
    >
      Resend download links
    </Button>
  );
}
