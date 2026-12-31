"""Links to a video, a song or a show that another site plays (contract §3). Their
pages answer 200 for one that's gone, so its oEmbed is asked instead, which
doesn't (oembed.com, 2.3.5). Bandcamp has none: its links are asked as any other.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import parse_qs, quote, urlsplit

_YOUTUBE: Final = "https://www.youtube.com/oembed?format=json&url="
_VIMEO: Final = "https://vimeo.com/api/oembed.json?url="
_SOUNDCLOUD: Final = "https://soundcloud.com/oembed?format=json&url="
_SPOTIFY: Final = "https://open.spotify.com/oembed?url="

_YOUTUBE_HOSTS: Final = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
_SPOTIFY_KINDS: Final = {"track", "album", "playlist", "artist", "show", "episode"}
#: soundcloud.com's own pages, which aren't somebody's.
_SOUNDCLOUD_OWN: Final = {"discover", "search", "pages", "stream", "charts", "you", "upload"}


def _youtube(host: str, parts: list[str], query: dict[str, list[str]]) -> str | None:
    video = playlist = None
    if host == "youtu.be":
        video = parts[0] if parts else None
    elif parts[:1] == ["watch"]:
        video = query.get("v", [None])[0]
    elif parts[:1] == ["playlist"] or parts == ["embed", "videoseries"]:
        playlist = query.get("list", [None])[0]
    elif len(parts) == 2 and parts[0] in {"embed", "shorts", "live", "v"}:
        video = parts[1]
    if video:
        return f"https://www.youtube.com/watch?v={quote(video, safe='')}"
    return f"https://www.youtube.com/playlist?list={quote(playlist, safe='')}" if playlist else None


def _vimeo(host: str, parts: list[str], query: dict[str, list[str]]) -> str | None:
    """A number, and the word after it that opens an unlisted one."""
    if host == "player.vimeo.com":
        parts = [*parts[1:], *query.get("h", [])] if parts[:1] == ["video"] else []
    if not parts or not parts[0].isdigit() or len(parts) > 2:
        return None
    if len(parts) == 2 and not re.fullmatch(r"[0-9a-f]+", parts[1]):
        parts = parts[:1]
    return "https://vimeo.com/" + "/".join(parts)


def oembed(address: str) -> str | None:
    """Where to ask about the thing `address` plays, or None for any other link."""
    url = urlsplit(address)
    host = (url.hostname or "").lower()
    parts = [part for part in url.path.split("/") if part]
    query = parse_qs(url.query)
    if host in _YOUTUBE_HOSTS or host == "youtu.be":
        thing, asks = _youtube(host, parts, query), _YOUTUBE
    elif host in {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}:
        thing, asks = _vimeo(host, parts, query), _VIMEO
    elif host == "w.soundcloud.com":
        thing, asks = query.get("url", [None])[0], _SOUNDCLOUD
    elif host in {"soundcloud.com", "www.soundcloud.com", "m.soundcloud.com"}:
        somebodys = len(parts) >= 2 and parts[0] not in _SOUNDCLOUD_OWN
        thing, asks = (
            "https://soundcloud.com/" + "/".join(parts) if somebodys else None
        ), _SOUNDCLOUD
    elif host == "open.spotify.com":
        named = [part for part in parts if part != "embed" and not part.startswith("intl-")]
        plays = len(named) == 2 and named[0] in _SPOTIFY_KINDS
        thing, asks = ("https://open.spotify.com/" + "/".join(named) if plays else None), _SPOTIFY
    else:
        return None
    return asks + quote(thing, safe="") if thing else None
