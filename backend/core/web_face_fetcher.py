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

BIO_MARKERS = (
    "born", "actor", "actress", "singer", "politician", "minister",
    "president", "prime minister", "player", "cricketer", "footballer",
    "athlete", "director", "musician", "artist", "celebrity", "writer",
    "ceo", "scientist", "journalist", "anchor", "presenter", "governor",
    "businessperson", "host", "comedian", "model",
)

ROLE_SYNONYMS = {
    "anchor": ["news presenter", "television journalist", "news anchor"],
    "host": ["television presenter", "talk show host"],
    "minister": ["government minister", "cabinet minister"],
    "chief minister": ["chief ministers of India"],
    "actor": ["film actor", "actress"],
    "celebrity": ["actor", "singer", "film personality"],
    "cricketer": ["cricketers"],
}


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
        print(f"[WEB-FR] Google CSE skipped: {exc}", flush=True)
    return urls


def _fetch_wikimedia(name: str, limit: int = 12) -> list[str]:
    urls = []
    q = urllib.parse.quote_plus(name)

    # 1. Wikipedia main infobox portrait FIRST (highest accuracy anchor for this exact person)
    try:
        wp_url = (
            f"https://en.wikipedia.org/w/api.php?action=query&generator=search"
            f"&gsrsearch={q}&gsrlimit=3&prop=pageimages&piprop=original|thumbnail&pithumbsize=900&format=json"
        )
        wp = _http_get_json(wp_url, ua=WIKI_UA)
        for page in wp.get("query", {}).get("pages", {}).values():
            orig = page.get("original", {}).get("source")
            thumb = page.get("thumbnail", {}).get("source")
            for u in (orig, thumb):
                if u and not u.lower().endswith(".svg") and u not in urls:
                    urls.append(u)
    except Exception as exc:
        print(f"[WEB-FR] Wikipedia lookup skipped: {exc}", flush=True)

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
        print(f"[WEB-FR] Wikimedia Commons lookup skipped: {exc}", flush=True)

    return urls


def _fetch_bing_images(name: str, limit: int = 18, multi_angle: bool = True) -> list[str]:
    """Fetches front, interview (3/4), and side-profile candidates for better side-face matching."""
    queries = (
        [f"{name} face portrait", f"{name} interview", f"{name} side profile"]
        if multi_angle
        else [f"{name} face portrait"]
    )
    per_query = max(4, limit // len(queries))
    buckets: list[list[str]] = []

    for q_text in queries:
        bucket = []
        try:
            q = urllib.parse.quote_plus(q_text)
            html = _http_get_text(f"https://www.bing.com/images/search?q={q}&form=HDRSC2")
            matches = re.findall(r'murl(?:&quot;|")?\s*:\s*(?:&quot;|")?(https?://[^"&]+)', html)
            for u in matches:
                u_clean = u.replace("\\/", "/")
                if not u_clean.lower().endswith(".svg"):
                    bucket.append(u_clean)
                if len(bucket) >= per_query:
                    break
        except Exception as exc:
            print(f"[WEB-FR] Bing image search skipped ({q_text}): {exc}", flush=True)
        buckets.append(bucket)

    # Interleave buckets so front, interview, and side-profile photos are evenly sampled
    urls = []
    for i in range(per_query):
        for b in buckets:
            if i < len(b) and b[i] not in urls:
                urls.append(b[i])
            if len(urls) >= limit:
                return urls
    return urls


def fetch_candidate_face_urls(name: str, max_urls: int = 28, multi_angle: bool = True) -> list[str]:
    """Collects multi-angle candidate portrait URLs from Google CSE, Wikipedia/Wikimedia, and Bing."""
    seen = set()
    out = []
    for u in _fetch_google_cse(name) + _fetch_wikimedia(name) + _fetch_bing_images(name, multi_angle=multi_angle):
        if u not in seen:
            seen.add(u)
            out.append(u)
        if len(out) >= max_urls:
            break
    return out


NON_PERSON_TITLE_WORDS = (
    "list of", "ministry", "cabinet", "government", "election", "party",
    "parliament", "united", "district", "constituency", "assembly",
    "council", "administration", "tenure", "presidency", "premiership",
    "governorship", "awards", "cinema", "television", "channel", "network",
    "first ", "second ", "third ", "fourth ", "fifth ", "sixth ",
    "seventh ", "eighth ", "ninth ", "tenth ", "interim ", "coalition",
)
NON_PERSON_EXT_MARKERS = (
    "council of ministers", "was formed on", "is the government",
    "general election", "legislative assembly", "television channel",
    "news network", "news channel", "broadcasting", "political party",
)


def _is_person_bio(title: str, extract: str) -> bool:
    """Ensures a Wikipedia page is an actual individual person, not a ministry/cabinet/channel."""
    t_low = (title or "").strip().lower()
    if not t_low or any(ch.isdigit() for ch in t_low):
        return False
    if any(w in t_low for w in NON_PERSON_TITLE_WORDS):
        return False
    ext_low = (extract or "").strip().lower()
    if not ext_low or any(m in ext_low for m in NON_PERSON_EXT_MARKERS):
        return False
    if ext_low.startswith("the ") and "born" not in ext_low:
        return False
    return any(b in ext_low for b in BIO_MARKERS)


def _matches_region(text: str, region_hints: tuple[str, ...]) -> bool:
    """Word-boundary region match (e.g. prevents 'indian' from matching 'indiana')."""
    if not region_hints:
        return True
    pattern = r"\b(?:" + "|".join(re.escape(rg) for rg in region_hints) + r")\b"
    return bool(re.search(pattern, (text or "").lower()))


def _filter_human_titles_batch(titles: list[str], role_hints: tuple[str, ...] = (), region_hints: tuple[str, ...] = ()) -> list[str]:
    """Batch-verifies Wikipedia titles (up to 20 per call) as human biographies matching optional role/region."""
    verified: list[str] = []
    for i in range(0, len(titles), 20):
        chunk = titles[i : i + 20]
        if not chunk:
            continue
        try:
            joined = urllib.parse.quote("|".join(chunk))
            url = (
                f"https://en.wikipedia.org/w/api.php?action=query&titles={joined}"
                f"&prop=extracts|pageimages&exintro=1&explaintext=1&exsentences=2&format=json"
            )
            data = _http_get_json(url, ua=WIKI_UA)
            for page in data.get("query", {}).get("pages", {}).values():
                t = str(page.get("title") or "").strip()
                ext = str(page.get("extract") or "").lower()
                if not _is_person_bio(t, ext):
                    continue
                if role_hints and not any(rh in ext for rh in role_hints):
                    continue
                if not _matches_region(ext, region_hints):
                    continue
                verified.append(t)
        except Exception as exc:
            print(f"[WEB-FR] Batch bio verify skipped: {exc}", flush=True)
    return verified


QUERY_ABBREVS = {
    "up": "Uttar Pradesh",
    "mp": "Madhya Pradesh",
    "tn": "Tamil Nadu",
    "ap": "Andhra Pradesh",
    "hp": "Himachal Pradesh",
    "jk": "Jammu and Kashmir",
    "uk": "United Kingdom",
    "us": "United States",
    "usa": "United States",
    "cm": "chief minister",
    "pm": "prime minister",
}


def _expand_role_queries(query: str) -> list[str]:
    q = query.strip()
    norm = q
    for abbr, full in QUERY_ABBREVS.items():
        norm = re.sub(rf"\b{re.escape(abbr)}\b", full, norm, flags=re.IGNORECASE)
    queries = [norm] if norm.lower() != q.lower() else []
    if q not in queries:
        queries.append(q)
    low = norm.lower()
    for key, syns in ROLE_SYNONYMS.items():
        if key in low:
            for s in syns:
                alt = re.sub(re.escape(key), s, low, flags=re.IGNORECASE).strip()
                if alt and alt not in queries:
                    queries.append(alt)
    return queries[:4]


def resolve_category_people(query: str, max_people: int = 30) -> list[str]:
    """100% dynamic resolver: finds real public figures from Wikipedia for any role/category/name query."""
    q = (query or "").strip()
    if not q:
        return []

    people: list[str] = []
    seen_low: set[str] = set()
    expanded_queries = _expand_role_queries(q)
    q_low = q.lower()

    region_hints: tuple[str, ...] = ("indian", "india") if "indian" in q_low else ()
    role_hints: tuple[str, ...] = ()
    if any(k in q_low for k in ("anchor", "journalist", "presenter", "reporter")):
        role_hints = ("journalist", "anchor", "presenter", "news", "television", "reporter", "host", "broadcaster")
    elif any(k in q_low for k in ("actor", "actress", "bollywood", "hollywood")):
        role_hints = ("actor", "actress", "film", "cinema")
    elif "chief minister" in q_low:
        role_hints = ("chief minister", "politician")
    elif "minister" in q_low:
        role_hints = ("minister", "politician")
    elif "president" in q_low or "prime minister" in q_low:
        role_hints = ("president", "prime minister", "politician")
    elif "cricketer" in q_low or "cricket" in q_low:
        role_hints = ("cricketer", "cricket")

    def _add(name: str):
        low = name.strip().lower()
        if low and low not in seen_low:
            seen_low.add(low)
            people.append(name.strip())

    # 1. Dynamic Wikipedia "List of current ..." / "List of ..." pages -> batch-verified human links
    candidate_links: list[str] = []
    skip_words = (
        "list of", "ministry", "cabinet", "government", "election", "party",
        "parliament", "united", "district", "act ", "constituency", "assembly",
        "television", "channel", "network", "awards", "cinema",
    )
    key_terms = [w for w in re.findall(r"[a-z]+", q_low) if len(w) >= 4 and w not in ("world", "indian")]
    for eq in expanded_queries[:2]:
        for search_q in (f"List of current {eq}", f"List of {eq}"):
            try:
                enc = urllib.parse.quote_plus(search_q)
                wp_url = (
                    f"https://en.wikipedia.org/w/api.php?action=query&generator=search"
                    f"&gsrsearch={enc}&gsrlimit=2&prop=links&pllimit=80&plnamespace=0&format=json"
                )
                data = _http_get_json(wp_url, ua=WIKI_UA)
                for page in data.get("query", {}).get("pages", {}).values():
                    ptitle = str(page.get("title") or "").lower()
                    if region_hints and not _matches_region(ptitle, region_hints):
                        continue
                    if key_terms and not any(kt in ptitle for kt in key_terms) and not any(rh in ptitle for rh in role_hints):
                        continue
                    for lnk in page.get("links", []):
                        t = str(lnk.get("title") or "").strip()
                        words = t.split()
                        if 2 <= len(words) <= 4 and all(w[:1].isupper() for w in words):
                            if not any(b in t.lower() for b in skip_words) and t not in candidate_links:
                                candidate_links.append(t)
            except Exception as exc:
                print(f"[WEB-FR] Category list lookup skipped: {exc}", flush=True)

    if candidate_links:
        for person in _filter_human_titles_batch(candidate_links[:60], role_hints=role_hints, region_hints=region_hints):
            _add(person)
            if len(people) >= max_people:
                return people[:max_people]

    # 2. Wikipedia Category members (gsrnamespace=14 -> categorymembers)
    for eq in expanded_queries[:2]:
        if len(people) >= max_people:
            break
        try:
            enc = urllib.parse.quote_plus(eq)
            cat_search = (
                f"https://en.wikipedia.org/w/api.php?action=query&list=search"
                f"&srsearch={enc}&srnamespace=14&srlimit=2&format=json"
            )
            cs = _http_get_json(cat_search, ua=WIKI_UA)
            cat_titles: list[str] = []
            for hit in cs.get("query", {}).get("search", []):
                raw_ctitle = str(hit.get("title") or "")
                if region_hints and not _matches_region(raw_ctitle, region_hints):
                    continue
                ctitle = urllib.parse.quote(raw_ctitle)
                cm_url = f"https://en.wikipedia.org/w/api.php?action=query&list=categorymembers&cmtitle={ctitle}&cmnamespace=0&cmlimit=40&format=json"
                cm = _http_get_json(cm_url, ua=WIKI_UA)
                for m in cm.get("query", {}).get("categorymembers", []):
                    t = str(m.get("title") or "").strip()
                    if 2 <= len(t.split()) <= 4 and t not in cat_titles:
                        cat_titles.append(t)
            if cat_titles:
                for person in _filter_human_titles_batch(cat_titles[:40], role_hints=role_hints, region_hints=region_hints):
                    _add(person)
                    if len(people) >= max_people:
                        return people[:max_people]
        except Exception as exc:
            print(f"[WEB-FR] Wikipedia category members skipped: {exc}", flush=True)

    # 3. Direct dynamic Wikipedia biography search across expanded queries
    for eq in expanded_queries:
        if len(people) >= max_people:
            break
        try:
            enc = urllib.parse.quote_plus(eq)
            wp_url = (
                f"https://en.wikipedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={enc}&gsrlimit=25&prop=extracts|pageimages&exintro=1&explaintext=1&exsentences=2&format=json"
            )
            data = _http_get_json(wp_url, ua=WIKI_UA)
            for page in data.get("query", {}).get("pages", {}).values():
                if len(people) >= max_people:
                    break
                t = str(page.get("title") or "").strip()
                ext = str(page.get("extract") or "").lower()
                if not _is_person_bio(t, ext) or not (2 <= len(t.split()) <= 4):
                    continue
                if role_hints and not any(rh in ext for rh in role_hints):
                    continue
                if not _matches_region(ext, region_hints):
                    continue
                _add(t)
        except Exception as exc:
            print(f"[WEB-FR] Category Wikipedia batch lookup skipped: {exc}", flush=True)

    return people[:max_people]
