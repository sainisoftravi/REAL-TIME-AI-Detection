# Plan: Web / Google Image Auto-Enrollment for Face Recognition (FR)

## 1. What We Understood
You want to test **Face Recognition (FR)** on **YouTube videos or live RTSP streams** without manually downloading and uploading photos one by one:
1. You enter a person's name (for example: `Narendra Modi`, `Amit Shah`) in the **Face Gallery (`/faces`)** UI.
2. The system automatically searches the web / Google-style image sources for that person's photos.
3. It verifies that each photo contains a **single, clear front/side face** using `InsightFace` (skipping group photos or blurry images), saves **3–5 diverse reference angles** into the FR Gallery, and immediately recognizes them as **`Narendra Modi`** or **`Amit Shah`** while playing a YouTube video.

---

## 2. Why Direct Google Scraping Fails & Our Reliable Architecture
Direct scraping of `google.com/search?tbm=isch` inside Docker often gets blocked by anti-bot CAPTCHAs or JavaScript-only pages. To make this **100% reliable out of the box** (with zero manual setup):

1. **Multi-Source Web Image Fetcher (`backend/core/web_face_fetcher.py`):**
   - **Source 1 — Optional Official Google Custom Search API:** If `GOOGLE_CSE_API_KEY` and `GOOGLE_CSE_CX` are set in `.env`, queries Google Image Search directly.
   - **Source 2 — Wikimedia / Wikipedia REST API (Zero-Config, High-Res Portraits):** Fetches clean, high-resolution portraits for public figures (politicians, celebrities, athletes, etc.) with zero CAPTCHA blocks.
   - **Source 3 — DuckDuckGo / Bing Image Search Fallback (`ddgs` / lightweight HTTP):** Searches `"{name} face portrait"` for additional angles and non-Wikipedia names.

2. **Automatic `InsightFace` Quality & Single-Face Gate:**
   - Every downloaded candidate image is checked by `FaceRecognitionEngine`:
     - Must contain **exactly 1 clear face** (`len(faces) == 1`) — prevents enrolling the wrong person from a crowd/group photo!
     - Face bounding box must be `>= 64×64 px` with high detection confidence (`det_score >= 0.65`).
     - Deduplicates near-identical embeddings (`cosine similarity > 0.92`) so we keep **3–5 distinct angles/lighting samples** per person.

3. **Multi-Sample FR Matching (`backend/ai_engines/fr_engine.py`):**
   - Store multiple enrolled samples under the same person name (`Narendra Modi`) so live YouTube/RTSP video matches against all saved angles (front, left, right, smiling, serious) for much higher recognition accuracy.

---

## 3. API & UI Changes

### Backend (`backend/api/faces.py`)
- `POST /api/faces/auto_enroll`
  - Body: `{ "names": ["Narendra Modi", "Amit Shah"], "samples_per_person": 4 }`
  - Fetches candidate images, validates single clear face via `InsightFace`, enrolls up to `N` diverse samples per person, and returns enrolled count + thumbnails + any skipped reasons.
- `GET /api/faces/search_preview?name=Narendra+Modi`
  - Optional preview mode: returns candidate face-verified thumbnails so you can pick or click **Enroll All**.

### Frontend (`frontend-next/src/app/faces/page.tsx` + Legacy UI)
- Add an **"Auto-Enroll from Web (Google / Wiki)"** panel:
  - Input field for one or multiple names (e.g. `Narendra Modi, Amit Shah`).
  - Sample count selector (`3` / `5` photos per person).
  - **1-Click "Fetch & Enroll Faces"** button with progress/result summary.
  - Group enrolled gallery cards by Person Name so multiple reference photos per person stay neat.

---

## 4. Implementation Steps (Upon Approval)
1. Build `backend/core/web_face_fetcher.py` (Google CSE optional + Wikipedia/Wikimedia + DuckDuckGo/Bing fallback).
2. Enhance `fr_engine.py` with single-face validation & multi-sample deduplication.
3. Add `/api/faces/auto_enroll` in `backend/api/faces.py`.
4. Update `/faces` in `frontend-next/` (and sync to `NONGPU/`).
5. Update `README.md`, commit, and push to `origin main`.
