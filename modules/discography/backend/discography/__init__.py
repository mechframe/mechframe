"""discography: the site's music library (`dev plans/contracts/discography.md`).

Releases (albums, EPs and singles) with their tracks in order, credits,
streaming links and covers from the media library (`media.public`), drafted,
scheduled for release day and published through the kernel's lifecycle. A
track plays from a stream file a job makes from its uploaded master
(`audio`, soundfile, decision 0070), else from its SoundCloud link (read by
`embeds.public.recognise`). Its pages play through `audio-player`, which it
requires (0.1.1), counting a live track's plays through `audio_player.public`;
`featured` reads the library through `public.py`. A single from a file (0.1.6)
is a draft release with one upload, published by the job once its stream file
is made; the web's `refs.upload` entry offers it wherever a track is added.
Every master goes from the browser straight to the private bucket, a big one in
parts (0.1.9, `kernel.uploads`, decision 0117).

`CSP` is empty: the stream files are the public bucket's, whose origin the
kernel lets `<audio>` play while it's set (decision 0070), and SoundCloud's
widget is `audio-player`'s, under its own CSP.
"""

from typing import Any

CSP: list[tuple[str, str] | tuple[str, str, str]] = []
BOT_PROVIDER: Any = None
#: None past the site's: a master goes straight to the bucket (decision 0117).
BODY_LIMITS: tuple[tuple[str, str, int], ...] = ()
