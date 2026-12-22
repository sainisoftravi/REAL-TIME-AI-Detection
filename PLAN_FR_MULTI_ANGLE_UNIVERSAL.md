# Plan: Universal Face Search, Multi-Angle (Side-Face) Recognition & Gallery Preview

## 1. Objective
Upgrade **Face Recognition (FR)** and **Face Gallery (`/faces`)** so that:
1. You can search **any** profession, role, or group worldwide (e.g., `indian actor`, `indian anchor`, `world anchor`, `news presenter`, `journalist`, `politician`, `athlete`, etc.) and automatically fetch & enroll all matching people without hardcoded lists.
2. Each enrolled person gets **multiple diverse angles** (front, 3/4, interview/side-angle) plus **pose-aware side-face matching** so people turning sideways in YouTube videos or RTSP feeds are still recognized accurately.
3. Gallery thumbnails show the full face cleanly (`object-contain`), and clicking any face opens a **full-size Preview Lightbox** with Zoom, **Rename**, and **Delete** options.

---

## 2. Universal Dynamic People Search (`backend/core/web_face_fetcher.py`)
1. **Expand Role Synonyms & Wikipedia Discovery:**
   - Automatically map search terms like `anchor` → also query `"news presenter"` / `"television journalist"` / `"news anchor"` on Wikipedia so searches like **`indian anchor`** and **`world anchor`** return full lists of anchors/presenters.
   - Query **three** live Wikipedia sources dynamically (no hardcoded name lists):
     - `List of ...` / `List of current ...` pages (`prop=links`, batch-verified for human biographies).
     - Direct Wikipedia biography search (`gsrsearch`, `prop=extracts|pageimages`).
     - Wikipedia `Category:` search (`cmtitle=Category:...`) for deeper coverage (up to `30–50` people per search).
2. **Universal Detection in `/api/faces/auto_enroll` (`backend/api/faces.py`):**
   - Remove the narrow `category_words` restriction: if the user enters a single word or any role/plural/group phrase (or uses the Category box), dynamically resolve people via Wikipedia; if it's a specific full name (e.g. `Rajat Sharma`), enroll that exact person with multi-angle photos.

---

## 3. Multi-Angle Photo Collection & Side-Face Detection (`fr_engine.py` & `web_face_fetcher.py`)
1. **Multi-Angle Web Image Queries per Person:**
   - Fetch candidates across **3 visual queries**:
     - `"{name} portrait"` (front clear face)
     - `"{name} interview"` (natural 3/4 and side-angle TV/video frames)
     - `"{name} side profile"` (side-angle face)
   - Lower `dedup_sim` from `0.92` to **`0.86`** and support **`4–6` samples per person** so genuinely different head angles (front, left, right, glasses/no-glasses) are kept in `gallery.json`.
2. **Primary-Portrait Consistency Check:**
   - Anchor each person's Wikipedia infobox portrait as their primary reference and ensure additional multi-angle web photos match that person (`cosine sim >= 0.40`) so wrong-person event photos are never enrolled under the wrong name.
3. **Landmark-Based Side-Face Matching (`fr_engine.py`):**
   - Use `InsightFace`'s 5 facial landmarks (`left_eye`, `right_eye`, `nose`, `left_mouth`, `right_mouth`) to detect side/3-quarter yaw:
     - **Front face:** use normal `fr_threshold` (default `0.45`).
     - **Side / 3/4 face:** use a slightly relaxed threshold (`max(0.34, fr_threshold - 0.08)`) **only if** the top match beats the 2nd-best person by a clear margin (`>= 0.07`), preventing false matches while catching side profiles.

---

## 4. UI & Gallery Quality Improvements (`/faces`)
- **Click-to-Preview Lightbox Modal:** Click any face thumbnail in the Face Gallery to open the full-resolution picture with Zoom, **Rename Person**, **Delete Photo**, and **Delete All Photos of Person** actions.
- **No Cropped Heads in Thumbnails:** Use `object-contain` on gallery cards so tall portraits (like `Rajnath Singh`) never cut off the face.
- **Bulk Scale Controls:** Choose **up to 30–50 people** and **3–6 multi-angle photos per person** in Bulk Category Auto-Enroll with live progress.

---

## 5. Implementation Steps (Upon Approval)
1. Upgrade `web_face_fetcher.py` (universal anchor/actor/role discovery + multi-angle queries: portrait + interview + side profile).
2. Upgrade `fr_engine.py` (pose/yaw-aware side-face matching + `0.86` angle dedup + primary-portrait consistency check).
3. Update `faces.py` & `frontend-next/src/app/faces/page.tsx` (clickable image preview modal, `object-contain`, rename/delete, sync to `NONGPU/`).
4. Update `README.md`, commit, and push to `origin main`.
