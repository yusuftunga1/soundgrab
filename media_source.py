"""Validation and extraction of a single Instagram video."""

import re
from urllib.parse import urlsplit


INSTAGRAM_URL = "https://www.instagram.com/"
INSTAGRAM_PATH = re.compile(r"/(p|reels?|tv)/([A-Za-z0-9_-]{5,30})/?")


class InstagramError(ValueError):
    pass


def instagram_url(value):
    if len(value) > 2048 or any(char.isspace() or ord(char) < 32 for char in value):
        return None
    try:
        link = urlsplit(value)
    except ValueError:
        return None
    if link.scheme != "https" or link.netloc.lower() not in {"instagram.com", "www.instagram.com"}:
        return None
    match = INSTAGRAM_PATH.fullmatch(link.path)
    if match is None:
        return None
    kind, shortcode = match.groups()
    return f"{INSTAGRAM_URL}{'reel' if kind == 'reels' else kind}/{shortcode}/"


def media_url(source):
    return source if source.startswith(INSTAGRAM_URL) else f"https://www.youtube.com/watch?v={source}"


def extract_media(downloader, source, *, download):
    if not source.startswith(INSTAGRAM_URL):
        return downloader.extract_info(media_url(source), download=download)
    info = downloader.extract_info(source, download=False, process=False, ie_key="Instagram")
    if not isinstance(info, dict) or info.get("_type") not in (None, "video") or "entries" in info:
        raise InstagramError("Bu sürüm Instagram’da tek videolu gönderileri destekliyor.")
    return downloader.process_ie_result(info, download=download)


def instagram_mp4(formats, require_audio=False):
    return next((item for item in reversed(formats)
                 if isinstance(item, dict) and item.get("ext") == "mp4" and item.get("protocol") == "https"
                 and item.get("vcodec") != "none" and not item.get("has_drm")
                 and (not require_audio or item.get("acodec") != "none")), None)


def instagram_format_selector(context, require_audio=False):
    selected = instagram_mp4(context["formats"], require_audio)
    if selected is None:
        raise InstagramError("Instagram bu gönderi için uygun bir MP4 akışı sunmadı.")
    yield selected


def instagram_thumbnail(value):
    if not isinstance(value, str):
        return None
    try:
        link = urlsplit(value)
        host = link.hostname or ""
        if (link.scheme == "https" and link.username is None and link.password is None and link.port is None
                and any(host.endswith(f".{domain}") for domain in ("cdninstagram.com", "fbcdn.net"))):
            return value
    except ValueError:
        pass
    return None
