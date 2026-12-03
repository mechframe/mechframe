"""media: the library every module picks images from (`dev plans/contracts/media.md`).

Images are re-encoded without metadata (`pictures`), stored in the kernel's
public bucket with their smaller copies (`service`), and placed by other
modules through `public`. It loads nothing from elsewhere: the public bucket's
address is already one `img-src` allows (`https:`), and the kernel adds it to
`media-src`. `CSP` gives `media-src` `blob:`, since the Video tab plays a file
the person picked from an address of its own making, to measure it and draw its
first frame before a byte is sent (Codex on #188, decision 0083).
"""

from typing import Any

CSP: list[tuple[str, str] | tuple[str, str, str]] = [("media-src", "blob:")]
BOT_PROVIDER: Any = None
#: Its two upload routes take a phone's photo, past the site's MAX_BODY_BYTES: the
#: 15 MB `pictures` reads and the form's own few bytes (decision 0054).
BODY_LIMITS = (
    ("POST", "/admin/images", 16 * 1024 * 1024),
    ("PUT", "/admin/images/{image_id}/file", 16 * 1024 * 1024),
    # A video's first frame and what the browser read of it, the video itself going
    # straight to the bucket (decision 0080); and a captions file of up to 1 MB.
    ("POST", "/admin/videos", 5 * 1024 * 1024),
    ("PUT", "/admin/videos/{video_id}/file", 5 * 1024 * 1024),
    ("PUT", "/admin/videos/{video_id}/captions", 2 * 1024 * 1024),
)
