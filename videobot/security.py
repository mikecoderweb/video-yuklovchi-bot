"""Foydalanuvchi yuborgan havolani tekshirish (SSRF dan himoya)."""
import ipaddress
import socket
from urllib.parse import urlsplit

PLATFORMS = {
    "instagram.com": "📸 Instagram",
    "tiktok.com": "🎵 TikTok",
    "youtube.com": "▶️ YouTube",
    "youtu.be": "▶️ YouTube",
    "facebook.com": "👥 Facebook",
    "fb.watch": "👥 Facebook",
    "twitter.com": "🐦 X / Twitter",
    "x.com": "🐦 X / Twitter",
    "pinterest.com": "📌 Pinterest",
    "pin.it": "📌 Pinterest",
    "vk.com": "💬 VK",
    "likee.video": "❤️ Likee",
    "snapchat.com": "👻 Snapchat",
    "reddit.com": "👽 Reddit",
}


def known_platform(url: str) -> str | None:
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    for domain, name in PLATFORMS.items():
        if host == domain or host.endswith("." + domain):
            return name
    return None


def is_youtube(url: str) -> bool:
    return "YouTube" in (known_platform(url) or "")


def platform_name(url: str) -> str:
    return known_platform(url) or "🌐 " + (urlsplit(url).hostname or "Havola").removeprefix("www.")


def is_safe_url(url: str) -> bool:
    """Faqat ochiq internetdagi http(s) manzillarga ruxsat (bloklovchi funksiya)."""
    try:
        parts = urlsplit(url)
        port = parts.port
        host = parts.hostname
        if parts.scheme not in ("http", "https") or not host:
            return False
        if parts.username or parts.password or port not in (None, 80, 443):
            return False
        addresses = socket.getaddrinfo(host, port or 443, proto=socket.IPPROTO_TCP)
    except (ValueError, OSError):
        return False
    return bool(addresses) and all(
        ipaddress.ip_address(a[4][0].split("%")[0]).is_global for a in addresses
    )
