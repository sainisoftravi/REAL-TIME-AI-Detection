import os
import re
import html as html_lib
import json
import uuid
import urllib.request
import urllib.parse

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

STOP_WORDS = {
    "live", "news", "latest", "breaking", "speech", "interview", "video", "today",
    "full", "hindi", "english", "official", "channel", "times", "india", "world",
    "update", "updates", "watch", "highlights", "exclusive", "press", "conference",
    "podcast", "debate", "show", "episode", "part", "new", "viral", "trending",
    "youtube", "facebook", "instagram", "twitter", "wikipedia", "getty", "images",
    "photo", "photos", "portrait", "wallpaper", "stock", "alamy", "shutterstock",
}


def _verify_wikipedia_person(candidate: str) -> str | None:
    """Confirms a candidate string corresponds to an actual person/entity on Wikipedia."""
    clean = re.sub(r"\s+", " ", (candidate or "").strip())
    if len(clean) < 4 or len(clean) > 45:
        return None
    words = clean.split()
    if not (2 <= len(words) <= 4):
        return None
    if any(w.lower() in STOP_WORDS for w in words):
        return None

    try:
        q = urllib.parse.quote_plus(clean)
        url = (
            f"https://en.wikipedia.org/w/api.php?action=query&list=search"
            f"&srsearch={q}&srlimit=2&format=json"
        )
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        hits = data.get("query", {}).get("search", [])
        if hits:
            title = hits[0].get("title", "").strip()
            snippet = re.sub(r"<[^>]+>", "", hits[0].get("snippet", "")).lower()
            # Ensure it looks like a person/biography match and shares words with candidate
            c_lower = clean.lower()
            t_lower = title.lower()
            if any(w in t_lower for w in c_lower.split()) and any(
                k in snippet for k in ("born", "politician", "minister", "actor", "actress", "cricketer", "player", "leader", "singer", "president", "business", "indian", "american")
            ):
                return title
    except Exception:
        pass
    return None


def extract_names_from_title(title: str) -> list[str]:
    """Extracts likely public-figure names from a YouTube video title."""
    if not title:
        return []
    # Match 2-3 consecutive capitalized words (e.g. "Narendra Modi", "Amit Shah")
    raw_matches = re.findall(r"\b([A-Z][a-z]{1,18}(?:\s+[A-Z][a-z]{1,18}){1,2})\b", title)
    found = []
    seen = set()
    for cand in raw_matches:
        words = cand.split()
        if any(w.lower() in STOP_WORDS for w in words):
            continue
        verified = _verify_wikipedia_person(cand)
        if verified and verified.lower() not in seen:
            seen.add(verified.lower())
            found.append(verified)
        if len(found) >= 5:
            break
    return found


def _bing_visual_search(jpeg_bytes: bytes) -> str | None:
    """Uploads a cropped face JPEG to Bing Visual Search and extracts a verified person name."""
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex[:16]}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="face.jpg"\r\n'
        f"Content-Type: image/jpeg\r\n\r\n"
    ).encode("utf-8") + jpeg_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    url = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload&FORM=SBIHMP"
    headers = {
        "User-Agent": USER_AGENT,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Origin": "https://www.bing.com",
        "Referer": "https://www.bing.com/images",
    }
    try:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            raw_html = resp.read().decode("utf-8", errors="ignore")
        decoded = html_lib.unescape(raw_html)

        # Extract candidate entity/page titles returned by Bing Visual Search
        candidates = []
        candidates.extend(re.findall(r'"(?:title|name|bestGuess|displayName|entityName|caption|text)"\s*:\s*"([^"]{4,70})"', decoded))
        candidates.extend(re.findall(r'aria-label="([^"]{4,70})"', decoded))
        candidates.extend(re.findall(r'alt="([^"]{4,70})"', decoded))

        # Look for 2-3 capitalized words inside those titles and verify via Wikipedia
        seen = set()
        for text in candidates[:40]:
            for m in re.findall(r"\b([A-Z][a-z]{1,18}(?:\s+[A-Z][a-z]{1,18}){1,2})\b", text):
                low = m.lower()
                if low in seen:
                    continue
                seen.add(low)
                verified = _verify_wikipedia_person(m)
                if verified:
                    return verified
    except Exception as exc:
        print(f"[WEB-FR] Bing visual search skipped: {exc}")
    return None


def _serpapi_google_lens_search(jpeg_bytes: bytes) -> str | None:
    """Optional SerpAPI Google Lens lookup if SERPAPI_KEY is configured and a public image host is used."""
    api_key = os.environ.get("SERPAPI_KEY", "").strip()
    if not api_key:
        return None
    # SerpAPI Google Lens requires a public URL; if not available, fall through to Bing multipart upload.
    return None


def identify_face_bytes(jpeg_bytes: bytes) -> str | None:
    """Attempts to identify an unknown face crop via reverse image search."""
    if not jpeg_bytes:
        return None
    res = _serpapi_google_lens_search(jpeg_bytes)
    if res:
        return res
    return _bing_visual_search(jpeg_bytes)
