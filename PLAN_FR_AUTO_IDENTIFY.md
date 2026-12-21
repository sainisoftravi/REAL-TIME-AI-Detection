# Plan: Automatic Unknown-Face Identification (Zero Manual Enrollment)

## 1. The Problem
Currently, `InsightFace` (`buffalo_l`) only matches faces against people already enrolled in `gallery.json`. If you play a random **YouTube video**, **uploaded video**, or **RTSP stream** without enrolling anyone first, every face is labeled **`UNKNOWN`**.

## 2. How Automatic Identification Will Work (RTSP + Upload + YouTube)
Whenever `fr` is enabled on a camera/video, we add a **non-blocking background Face Resolver** (`backend/core/reverse_face_lookup.py`) so video playback stays at 25–30 FPS while unknown faces are identified automatically:

### Layer 1 — YouTube Title/Description Auto-Seed (Fast, Zero API Key)
- When a YouTube URL is opened in `rtsp_reader.py` / `camera_worker.py`, `yt-dlp` already reads the video's `title` and `tags`.
- If `fr` is active on that source, extract likely person names from the title/tags and trigger `web_face_fetcher` in the background so public figures in the video are recognized within seconds.

### Layer 2 — Live Reverse Image Search on `UNKNOWN` Faces (Works on RTSP, Local Video & YouTube)
- When `fr_engine.py` detects an **`UNKNOWN`** face with good clarity (`det_score >= 0.65`, face size `>= 64×64 px`):
  1. **Deduplicate by Face Embedding:** Cache recently queried unknown embeddings in memory (so the same unknown person is only looked up **once**, not on every frame).
  2. **Background Reverse Face Lookup (`reverse_face_lookup.py`):**
     - **Primary (Best Accuracy):** If `SERPAPI_KEY` is configured in `.env`, upload the cropped face to **Google Lens Reverse Image Search** (`serpapi.com`, `engine=google_lens`) to get the exact `knowledge_graph` / `visual_matches` person name.
     - **Free Built-In Fallback (Zero API Key):** Upload the cropped face JPEG via HTTP multipart to **Bing Visual Search** (`bing.com/images/search?view=detailv2&iss=sbiupload`) to extract the matched person name / entity title.
  3. **Auto-Enroll Locally:** Once a valid person name is returned (e.g., `Narendra Modi`), automatically enroll that face crop + embedding into `gallery.json` under that name.
  4. **Instant Local Matching:** On all subsequent frames, `fr_engine.py` matches that person locally in `< 2ms` and displays **`Narendra Modi`** instead of **`UNKNOWN`**!

### Layer 3 — Privacy / Non-Public Fallback
- If a person on a private CCTV/RTSP camera is not a public figure on Google/Bing, the resolver caches that embedding as unresolved for 5 minutes (avoiding repeated lookups) and displays `UNKNOWN`.

---

## 3. UI & Settings Additions
- **Camera AI Config (`AiConfigModal.tsx` & Legacy UI):** Add an **`Auto-Identify Unknown Faces (Web / Google Lens)`** toggle under `FR` options (enabled by default).
- **System Settings (`/settings`):** Optional input/info for `SERPAPI_KEY` (Google Lens) if the user wants maximum reverse-search accuracy beyond the free Bing Visual Search fallback.

---

## 4. Implementation Steps (Upon Approval)
1. Create `backend/core/reverse_face_lookup.py` (Bing Visual Search image upload + optional SerpAPI Google Lens).
2. Add async `UNKNOWN` face queue & embedding cache in `fr_engine.py` + YouTube metadata name extraction hook.
3. Add `fr_auto_identify` toggle in `backend/config.py`, `AiConfigModal.tsx`, and `NONGPU/`.
4. Update `README.md`, commit, and push to `origin main`.
