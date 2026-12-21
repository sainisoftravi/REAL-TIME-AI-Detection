from collections import Counter
import os
import re
import html as html_lib
import json
import base64
import uuid
import urllib.request
import urllib.parse

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
WIKI_UA = "VisionAI-Platform/1.0 (https://github.com/sainisoftravi/REAL-TIME-AI-Detection)"

STOP_WORDS = {
    "live", "news", "latest", "breaking", "speech", "interview", "video", "today",
    "full", "hindi", "english", "official", "channel", "times", "india", "world",
    "update", "updates", "watch", "highlights", "exclusive", "press", "conference",
    "podcast", "debate", "show", "episode", "part", "new", "viral", "trending",
    "youtube", "facebook", "instagram", "twitter", "wikipedia", "getty", "images",
    "photo", "photos", "portrait", "wallpaper", "stock", "alamy", "shutterstock",
    "parliament", "lok", "sabha", "rajya", "budget", "session",
    "bing", "microsoft", "visual", "search", "sign", "privacy", "cookies",
    "feedback", "rewards", "copilot", "safesearch", "related", "images",
    "pages", "including", "similar", "view", "more", "upload", "paste",
    "camera", "filter", "results", "english", "united", "states",
}


def _verify_wikipedia_person(candidate: str) -> str | None:
    """Confirms a candidate string corresponds to an actual person/entity on Wikipedia."""
    clean = re.sub(r"\s+", " ", (candidate or "").strip())
    if len(clean) < 4 or len(clean) > 45:
        return None
    words = clean.split()
    if not (2 <= len(words) <= 4):
        return None
    if all(w.lower() in STOP_WORDS for w in words):
        return None

    try:
        q = urllib.parse.quote_plus(clean)
        url = (
            f"https://en.wikipedia.org/w/api.php?action=query&list=search"
            f"&srsearch={q}&srlimit=2&format=json"
        )
        req = urllib.request.Request(url, headers={"User-Agent": WIKI_UA})
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        hits = data.get("query", {}).get("search", [])
        if hits:
            title = hits[0].get("title", "").strip()
            snippet = re.sub(r"<[^>]+>", "", hits[0].get("snippet", "")).lower()
            if any(
                k in snippet
                for k in (
                    "born", "politician", "minister", "actor", "actress",
                    "cricketer", "player", "leader", "singer", "president",
                    "business", "indian", "american", "prime", "member",
                    "journalist", "anchor", "youtuber", "author", "director",
                    "producer", "entrepreneur", "ceo", "founder", "scientist",
                    "professor", "comedian", "musician", "artist", "athlete",
                )
            ):
                return title
    except Exception:
        pass
    return None


def extract_names_from_title(title: str) -> list[str]:
    """Extracts likely public-figure names from YouTube title/tags/description (Title Case, ALL CAPS, PM/CM titles)."""
    if not title:
        return []
    raw_matches = re.findall(r"\b([A-Z][A-Za-z]{1,18}(?:\s+[A-Z][A-Za-z]{1,18}){1,2})\b", title)
    found = []
    seen = set()
    for raw in raw_matches:
        cand = raw.title() if raw.isupper() else raw
        words = cand.split()
        if any(w.lower() in STOP_WORDS for w in words):
            continue
        verified = _verify_wikipedia_person(cand)
        if verified and verified.lower() not in seen:
            seen.add(verified.lower())
            found.append(verified)
        if len(found) >= 6:
            break
    print(f"[FR-AUTO] Title metadata checked -> extracted: {found}", flush=True)
    return found


def _bing_visual_search(jpeg_bytes: bytes) -> str | None:
    """Uploads a base64-encoded face crop via Bing Visual Search imageBin form and extracts verified person name."""
    b64_img = base64.b64encode(jpeg_bytes).decode("ascii")
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex[:16]}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="imageBin"\r\n\r\n'
        f"{b64_img}\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")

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
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            status = getattr(resp, "status", 200)
            raw_html = resp.read().decode("utf-8", errors="ignore")
        decoded = html_lib.unescape(raw_html)

        # Extract all result titles, captions, queries & alt texts across the full Bing response
        candidates = []
        candidates.extend(re.findall(r'"(?:name|title|bestGuess|displayName|entityName|caption|displayText|query)"\s*:\s*"([^"]{4,90})"', decoded))
        candidates.extend(re.findall(r'alt="([^"]{4,90})"', decoded))
        candidates.extend(re.findall(r'title="([^"]{4,90})"', decoded))

        freq: Counter[str] = Counter()
        for text in candidates:
            low_t = text.lower()
            if any(b in low_t for b in ("bing", "microsoft", "visual search", "sign in", "privacy", "cookie", "feedback", "rewards", "copilot")):
                continue
            for m in re.findall(r"\b([A-Z][a-z]{1,18}(?:\s+[A-Z][a-z]{1,18}){1,2})\b", text):
                words = m.split()
                if any(w.lower() in STOP_WORDS for w in words):
                    continue
                freq[m] += 1

        top_phrases = [phrase for phrase, _ in freq.most_common(12)]
        for phrase in top_phrases:
            verified = _verify_wikipedia_person(phrase)
            if verified:
                print(f"[WEB-FR] Bing identified face as: {verified}", flush=True)
                return verified
        print(f"[WEB-FR] Bing status={status} html_len={len(decoded)} top_phrases={top_phrases[:5]} -> no verified person.", flush=True)
    except Exception as exc:
        print(f"[WEB-FR] Bing visual search error: {exc}", flush=True)
    return None


def identify_face_bytes(jpeg_bytes: bytes) -> str | None:
    """Attempts to identify an unknown face crop via reverse image search."""
    if not jpeg_bytes:
        return None
    return _bing_visual_search(jpeg_bytes)
