"""shop's email templates (kernel.email, decision 0033).

- `shop.receipt` goes to the buyer, member or guest, once an order is paid
  (and again when staff resend it): what they bought, Stripe's amounts, and the
  seller's name and address. It's about their own order, so it carries no
  unsubscribe.
- `shop.shipped` tells the buyer their order is on its way, with its tracking.
- `shop.order_paid` is the notification of that key (kernel.notifications)
  for those who hold `shop.order.manage`, as each chose.
"""

from kernel import email

EMAILS: dict[str, email.Template] = {
    "shop.receipt": email.Template(
        subject="Your order $number from $seller",
        text=(
            "Thank you for your order.\n\n"
            "Order $number, $date\n\n"
            "$items\n\n"
            "Subtotal: $subtotal\n"
            "Shipping: $shipping\n"
            "Tax: $tax\n"
            "Total: $total\n"
            "Paid by $paid_by\n\n"
            "See your order: $link\n\n"
            "$seller\n$seller_address\n$policies\n"
        ),
        html=(
            "<p>Thank you for your order.</p>"
            "<p><strong>Order $number</strong>, $date</p>"
            '<p style="white-space: pre-line">$items</p>'
            "<p>Subtotal: $subtotal<br>Shipping: $shipping<br>Tax: $tax<br>"
            "<strong>Total: $total</strong><br>Paid by $paid_by</p>"
            '<p><a href="$link">See your order</a></p>'
            '<p style="white-space: pre-line">$seller\n$seller_address\n$policies</p>'
        ),
        label="Order receipt",
    ),
    "shop.shipped": email.Template(
        subject="Order $number is on its way",
        text=(
            "Order $number from $seller is on its way.\n\n"
            "$items\n\n"
            "$tracking\n\n"
            "See your order: $link\n"
        ),
        html=(
            "<p>Order $number from $seller is on its way.</p>"
            '<p style="white-space: pre-line">$items</p>'
            "<p>$tracking</p>"
            '<p><a href="$link">See your order</a></p>'
        ),
        label="Order on its way",
    ),
    "shop.order_paid": email.Template(
        subject="Order $number was paid",
        text="Order $number was paid: $total, from $buyer.\n\n$what\n\nOpen it: $link\n",
        html=(
            "<p>Order $number was paid: $total, from $buyer.</p><p>$what</p>"
            '<p><a href="$link">Open the order</a></p>'
        ),
        label="New order, for staff",
    ),
}
