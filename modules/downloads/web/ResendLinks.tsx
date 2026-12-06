// "Resend download links" on a paid order (the slot `shop.order.actions`, which shop
// 0.1.1 draws; decision 0089): every download the order delivered mailed again with
// new links. It draws nothing unless the order is paid and delivers a downloads file.
// Its props are shop's `OrderActionProps`, typed here until the kernel exports them.
import { ApiProblem, Button, useToast } from "@/kernel";

import { MANAGE_ACCESS, RESEND_ORDER, TYPE, useApiMutation } from "./api";

export type OrderActionProps = {
  orderId: string;
  number: number;
  status: "pending" | "paid" | "expired" | "refunded";
  delivers: { type: string; id: string }[];
};

/** Who may press it: those who hold this. */
export const PERMISSION = MANAGE_ACCESS;

export default function ResendLinks({ orderId, status, delivers }: OrderActionProps) {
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
                text: error instanceof ApiProblem && error.code === "downloads.nothing_to_send" ? "This order has no downloads to send." : "That didn't go through. Try again.",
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
