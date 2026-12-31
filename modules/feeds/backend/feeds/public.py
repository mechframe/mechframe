"""What another module may use of feeds: RSS written right, for one that makes a
feed of its own, as `podcast` will."""

from feeds.rss import MEDIA_TYPE, Channel, Enclosure, Item, rss

__all__ = ["MEDIA_TYPE", "Channel", "Enclosure", "Item", "rss"]
