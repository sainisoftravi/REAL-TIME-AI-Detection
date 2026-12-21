import os
import re
import json
import urllib.request
import urllib.parse

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
WIKI_UA = "VisionAI-Platform/1.0 (https://github.com/sainisoftravi/REAL-TIME-AI-Detection)"


def _http_get_json(url: str, timeout: float = 8.0, ua: str = USER_AGENT) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _http_get_text(url: str, timeout: float = 8.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def download_image_bytes(url: str, timeout: float = 7.0, max_bytes: int = 6 * 1024 * 1024) -> bytes | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype and not ("image/" in ctype or "octet-stream" in ctype):
                return None
            data = resp.read(max_bytes + 1)
            if len(data) > max_bytes or len(data) < 2048:
                return None
            return data
    except Exception:
        return None


def _fetch_google_cse(name: str, limit: int = 10) -> list[str]:
    api_key = os.environ.get("GOOGLE_CSE_API_KEY", "").strip()
    cx = os.environ.get("GOOGLE_CSE_CX", "").strip()
    if not api_key or not cx:
        return []
    urls = []
    try:
        q = urllib.parse.quote_plus(f"{name} portrait face")
        url = (
            f"https://www.googleapis.com/customsearch/v1?key={api_key}&cx={cx}"
            f"&searchType=image&num={min(10, limit)}&q={q}"
        )
        data = _http_get_json(url)
        for item in data.get("items", []):
            link = item.get("link")
            if link and link.startswith("http"):
                urls.append(link)
    except Exception as exc:
        print(f"[WEB-FR] Google CSE skipped: {exc}")
    return urls


def _fetch_wikimedia(name: str, limit: int = 14) -> list[str]:
    urls = []
    q = urllib.parse.quote_plus(name)

    # 1. Wikipedia page main portrait
    try:
        wp_url = (
            f"https://en.wikipedia.org/w/api.php?action=query&generator=search"
            f"&gsrsearch={q}&gsrlimit=4&prop=pageimages&piprop=original|thumbnail&pithumbsize=900&format=json"
        )
        wp = _http_get_json(wp_url, ua=WIKI_UA)
        for page in wp.get("query", {}).get("pages", {}).values():
            orig = page.get("original", {}).get("source")
            thumb = page.get("thumbnail", {}).get("source")
            for u in (orig, thumb):
                if u and not u.lower().endswith(".svg") and u not in urls:
                    urls.append(u)
    except Exception as exc:
        print(f"[WEB-FR] Wikipedia lookup skipped: {exc}")

    # 2. Wikimedia Commons image files
    try:
        cm_url = (
            f"https://commons.wikimedia.org/w/api.php?action=query&generator=search"
            f"&gsrnamespace=6&gsrsearch={q}&gsrlimit={limit}&prop=imageinfo&iiprop=url|mime&iiurlwidth=900&format=json"
        )
        cm = _http_get_json(cm_url, ua=WIKI_UA)
        for page in cm.get("query", {}).get("pages", {}).values():
            for info in page.get("imageinfo", []):
                mime = (info.get("mime") or "").lower()
                if mime not in ("image/jpeg", "image/png", "image/webp"):
                    continue
                u = info.get("thumburl") or info.get("url")
                if u and u not in urls:
                    urls.append(u)
    except Exception as exc:
        print(f"[WEB-FR] Wikimedia Commons lookup skipped: {exc}")

    return urls


def _fetch_bing_images(name: str, limit: int = 15) -> list[str]:
    urls = []
    try:
        q = urllib.parse.quote_plus(f"{name} face portrait")
        html = _http_get_text(f"https://www.bing.com/images/search?q={q}&form=HDRSC2")
        matches = re.findall(r'murl(?:&quot;|")?\s*:\s*(?:&quot;|")?(https?://[^"&]+)', html)
        for u in matches:
            u_clean = u.replace("\\/", "/")
            if u_clean not in urls and not u_clean.lower().endswith(".svg"):
                urls.append(u_clean)
            if len(urls) >= limit:
                break
    except Exception as exc:
        print(f"[WEB-FR] Bing image search skipped: {exc}")
    return urls


def fetch_candidate_face_urls(name: str, max_urls: int = 24) -> list[str]:
    """Collects candidate portrait URLs from Google CSE (if configured), Wikipedia/Wikimedia, and Bing."""
    seen = set()
    out = []
    for u in _fetch_google_cse(name) + _fetch_wikimedia(name) + _fetch_bing_images(name):
        if u not in seen:
            seen.add(u)
            out.append(u)
        if len(out) >= max_urls:
            break
    return out
