"""shop's publishable content (hook 1, decision 0052): its products."""

from shop.models import Product

PUBLISHABLE: tuple[type, ...] = (Product,)
