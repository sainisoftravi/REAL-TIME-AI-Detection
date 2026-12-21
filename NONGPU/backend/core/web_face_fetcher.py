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


CATEGORY_PACKS: dict[str, list[str]] = {
    "indian_chief_ministers": [
        "Yogi Adityanath", "Nitish Kumar", "Mamata Banerjee", "M. K. Stalin",
        "Devendra Fadnavis", "N. Chandrababu Naidu", "Siddaramaiah", "Bhajan Lal Sharma",
        "Mohan Yadav", "Vishnu Deo Sai", "Himanta Biswa Sarma", "Bhagwant Mann",
        "Pushkar Singh Dhami", "Nayab Singh Saini", "Pinarayi Vijayan", "Hemant Soren",
        "Sukhvinder Singh Sukhu", "Revanth Reddy", "Mohan Charan Majhi", "Pema Khandu",
    ],
    "indian_ministers": [
        "Narendra Modi", "Amit Shah", "Rajnath Singh", "Nirmala Sitharaman",
        "S. Jaishankar", "Nitin Gadkari", "Kiren Rijiju", "Ashwini Vaishnaw",
        "Piyush Goyal", "Dharmendra Pradhan", "Mansukh Mandaviya", "Bhupender Yadav",
        "Hardeep Singh Puri", "Jyotiraditya Scindia", "Sarbananda Sonowal", "Pralhad Joshi",
        "Yogi Adityanath", "Rahul Gandhi", "Mallikarjun Kharge", "Akhilesh Yadav",
    ],
    "world_leaders": [
        "Narendra Modi", "Donald Trump", "Joe Biden", "Vladimir Putin",
        "Xi Jinping", "Emmanuel Macron", "Keir Starmer", "Olaf Scholz",
        "Giorgia Meloni", "Justin Trudeau", "Benjamin Netanyahu", "Volodymyr Zelenskyy",
        "Recep Tayyip Erdogan", "Mohammed bin Salman", "Anthony Albanese", "Shigeru Ishiba",
        "Luiz Inacio Lula da Silva", "Cyril Ramaphosa", "Pedro Sanchez", "Mark Rutte",
    ],
    "indian_cricketers": [
        "Virat Kohli", "Rohit Sharma", "MS Dhoni", "Jasprit Bumrah",
        "Hardik Pandya", "Ravindra Jadeja", "KL Rahul", "Shubman Gill",
        "Rishabh Pant", "Suryakumar Yadav", "Sachin Tendulkar", "Gautam Gambhir",
    ],
    "tech_ceos": [
        "Sundar Pichai", "Satya Nadella", "Elon Musk", "Tim Cook",
        "Mark Zuckerberg", "Jensen Huang", "Sam Altman", "Jeff Bezos",
    ],
    "celebrities": [
        "Shah Rukh Khan", "Amitabh Bachchan", "Salman Khan", "Akshay Kumar",
        "Deepika Padukone", "Priyanka Chopra", "Aamir Khan", "Ranbir Kapoor",
        "Alia Bhatt", "Tom Cruise", "Leonardo DiCaprio", "Dwayne Johnson",
        "Taylor Swift", "Cristiano Ronaldo", "Lionel Messi", "Keanu Reeves",
        "Robert Downey Jr.", "Scarlett Johansson", "Brad Pitt", "Angelina Jolie",
    ],
}


def resolve_category_people(query: str, max_people: int = 20) -> list[str]:
    """Resolves a role/category keyword (e.g. 'chief minister', 'minister', 'president') into public figures."""
    q = (query or "").strip().lower()
    if not q:
        return []

    people: list[str] = []
    if "chief minister" in q or q == "cm":
        people.extend(CATEGORY_PACKS["indian_chief_ministers"])
    if any(k in q for k in ("minister", "cabinet", "mp", "lok sabha", "parliament")) and "chief minister" not in q:
        for p in CATEGORY_PACKS["indian_ministers"]:
            if p not in people:
                people.append(p)
    if any(k in q for k in ("president", "prime minister", "pm", "leader", "world", "head of state")):
        for p in CATEGORY_PACKS["world_leaders"]:
            if p not in people:
                people.append(p)
    if any(k in q for k in ("cricket", "ipl", "bcci")):
        for p in CATEGORY_PACKS["indian_cricketers"]:
            if p not in people:
                people.append(p)
    if any(k in q for k in ("ceo", "tech", "founder")):
        for p in CATEGORY_PACKS["tech_ceos"]:
            if p not in people:
                people.append(p)
    if any(k in q for k in ("celebrity", "celebrities", "star", "actor", "actress", "bollywood", "hollywood", "singer", "hero")):
        for p in CATEGORY_PACKS["celebrities"]:
            if p not in people:
                people.append(p)

    # Fast single-batch Wikipedia biography search for ANY topic/role worldwide
    if len(people) < max_people:
        try:
            enc = urllib.parse.quote_plus(query.strip())
            wp_url = (
                f"https://en.wikipedia.org/w/api.php?action=query&generator=search"
                f"&gsrsearch={enc}&gsrlimit=25&prop=extracts|pageimages&exintro=1&explaintext=1&exsentences=2&format=json"
            )
            data = _http_get_json(wp_url, ua=WIKI_UA)
            bio_markers = (
                "born", "actor", "actress", "singer", "politician", "minister",
                "president", "player", "cricketer", "footballer", "athlete",
                "director", "musician", "artist", "celebrity", "writer", "ceo", "scientist",
            )
            for page in data.get("query", {}).get("pages", {}).values():
                if len(people) >= max_people:
                    break
                t = str(page.get("title") or "").strip()
                ext = str(page.get("extract") or "").lower()
                if any(b in ext for b in bio_markers) and 2 <= len(t.split()) <= 4 and t not in people:
                    people.append(t)
        except Exception as exc:
            print(f"[WEB-FR] Category Wikipedia batch lookup skipped: {exc}", flush=True)

    # Secondary Wikipedia List-of-links fallback if still under max_people
    if len(people) < max_people:
        from backend.core.reverse_face_lookup import _verify_wikipedia_person

        for search_q in (f"List of current {query.strip()}", f"List of {query.strip()}"):
            if len(people) >= max_people:
                break
            try:
                enc = urllib.parse.quote_plus(search_q)
                wp_url = (
                    f"https://en.wikipedia.org/w/api.php?action=query&generator=search"
                    f"&gsrsearch={enc}&gsrlimit=1&prop=links&pllimit=60&plnamespace=0&format=json"
                )
                data = _http_get_json(wp_url, ua=WIKI_UA)
                for page in data.get("query", {}).get("pages", {}).values():
                    for lnk in page.get("links", []):
                        if len(people) >= max_people:
                            break
                        t = str(lnk.get("title") or "").strip()
                        words = t.split()
                        if 2 <= len(words) <= 3 and all(w[:1].isupper() for w in words):
                            if not any(b in t.lower() for b in ("list of", "ministry", "cabinet", "government", "election", "party", "parliament", "india", "united", "state", "district", "act ")):
                                if t not in people and _verify_wikipedia_person(t):
                                    people.append(t)
            except Exception as exc:
                print(f"[WEB-FR] Category Wikipedia lookup skipped: {exc}", flush=True)

    return people[:max_people]
