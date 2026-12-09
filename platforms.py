"""TeLoBajo: deteccion y normalizacion de enlaces de las plataformas admitidas."""
from urllib.parse import urlsplit, urlunsplit

YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtu.be", "www.youtube-nocookie.com",
}
TIKTOK_HOSTS = {
    "tiktok.com", "www.tiktok.com", "m.tiktok.com", "vm.tiktok.com", "vt.tiktok.com",
}


def _host(url):
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def detect_platform(url):
    """Devuelve 'youtube', 'tiktok' o None si el enlace no es de una plataforma admitida."""
    host = _host(url)
    if host in YOUTUBE_HOSTS:
        return "youtube"
    if host in TIKTOK_HOSTS:
        return "tiktok"
    return None


def normalize_url(url):
    """yt-dlp solo reconoce los videos de TikTok con 'www.tiktok.com',
    asi que 'tiktok.com/...' y 'm.tiktok.com/...' se reescriben."""
    url = url.strip()
    if url and "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host in ("tiktok.com", "m.tiktok.com"):
        parts = parts._replace(scheme="https", netloc="www.tiktok.com")
        url = urlunsplit(parts)
    return url
