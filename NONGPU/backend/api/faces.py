import threading
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import BaseModel

from backend.core.web_face_fetcher import (
    fetch_candidate_face_urls,
    download_image_bytes,
    resolve_category_people,
)


class AutoEnrollPayload(BaseModel):
    names: list[str]
    samples_per_person: int = 4


class CategoryEnrollPayload(BaseModel):
    query: str
    max_people: int = 20
    samples_per_person: int = 2


_cat_lock = threading.Lock()
_cat_status = {"running": False, "query": "", "done": 0, "total": 0, "current": "", "enrolled_total": 0}


def create_faces_router(manager):
    r = APIRouter(prefix="/api/faces", tags=["faces"])

    @r.get("")
    def list_faces():
        fr = manager.registry.get("fr")
        return {"faces": fr.list_faces()}

    @r.get("/enroll_status")
    def enroll_status():
        with _cat_lock:
            return dict(_cat_status)

    @r.post("")
    async def enroll_face(name: str = Form(...), files: list[UploadFile] = File(None), file: UploadFile = File(None)):
        if not name.strip():
            raise HTTPException(status_code=400, detail="Person name is required")
        upload_list = list(files or [])
        if file is not None:
            upload_list.append(file)
        if not upload_list:
            raise HTTPException(status_code=400, detail="At least one image file is required")

        fr = manager.registry.get("fr")
        enrolled = []
        errors = []
        for uf in upload_list:
            img_bytes = await uf.read()
            try:
                entry = fr.enroll_face(name, img_bytes)
                enrolled.append(entry)
            except ValueError as exc:
                errors.append(f"{uf.filename}: {exc}")

        if not enrolled:
            raise HTTPException(status_code=400, detail="; ".join(errors) or "No valid faces enrolled")
        return {"status": "ok", "face": enrolled[0], "enrolled": enrolled, "errors": errors}

    @r.post("/auto_enroll")
    def auto_enroll_from_web(payload: AutoEnrollPayload):
        clean_names = [n.strip() for n in payload.names if n.strip()]
        if not clean_names:
            raise HTTPException(status_code=400, detail="Provide at least one person name")

        # If user typed a role/category (e.g. "Chief minister") into the name box, expand it automatically!
        category_words = (
            "minister", "president", "leader", "cricketer", "actor", "actress",
            "governor", "ceo", "general", "politician", "celebrity", "celebrities",
            "singer", "bollywood", "hollywood", "footballer", "athlete", "scientist", "player",
        )
        if len(clean_names) == 1 and (
            " " not in clean_names[0]
            or any(cw in clean_names[0].lower() for cw in category_words)
        ):
            expanded = resolve_category_people(clean_names[0], max_people=15)
            if expanded:
                clean_names = expanded

        target_n = max(1, min(8, int(payload.samples_per_person)))
        fr = manager.registry.get("fr")
        results = []

        for person_name in clean_names:
            urls = fetch_candidate_face_urls(person_name, max_urls=target_n * 6)
            enrolled_entries = []
            skipped = 0
            for url in urls:
                if len(enrolled_entries) >= target_n:
                    break
                img_bytes = download_image_bytes(url)
                if not img_bytes:
                    skipped += 1
                    continue
                try:
                    entry = fr.enroll_face(
                        person_name,
                        img_bytes,
                        require_single_face=True,
                        min_face_px=56,
                        min_det_score=0.60,
                        dedup_sim=0.92,
                    )
                    enrolled_entries.append(entry)
                except ValueError:
                    skipped += 1

            results.append({
                "name": person_name,
                "enrolled_count": len(enrolled_entries),
                "faces": enrolled_entries,
                "candidates_checked": len(urls),
                "skipped": skipped,
            })

        return {"status": "ok", "results": results}

    @r.post("/auto_enroll_category")
    def auto_enroll_category(payload: CategoryEnrollPayload):
        with _cat_lock:
            if _cat_status["running"]:
                raise HTTPException(status_code=409, detail=f"Category enrollment already running ({_cat_status['done']}/{_cat_status['total']})")

        people = resolve_category_people(payload.query, max_people=max(1, min(35, payload.max_people)))
        if not people:
            raise HTTPException(status_code=404, detail="No public figures matched that category keyword")

        target_n = max(1, min(4, int(payload.samples_per_person)))
        fr = manager.registry.get("fr")

        with _cat_lock:
            _cat_status.update({
                "running": True,
                "query": payload.query,
                "done": 0,
                "total": len(people),
                "current": people[0],
                "enrolled_total": 0,
            })

        def _bg_worker():
            try:
                for idx, person_name in enumerate(people):
                    with _cat_lock:
                        _cat_status["current"] = person_name
                        _cat_status["done"] = idx

                    existing = sum(1 for f in fr.list_faces() if f["name"].strip().lower() == person_name.lower())
                    if existing >= target_n:
                        continue

                    urls = fetch_candidate_face_urls(person_name, max_urls=target_n * 5)
                    added = 0
                    for u in urls:
                        if existing + added >= target_n:
                            break
                        img_b = download_image_bytes(u)
                        if not img_b:
                            continue
                        try:
                            fr.enroll_face(
                                person_name,
                                img_b,
                                require_single_face=True,
                                min_face_px=56,
                                min_det_score=0.60,
                                dedup_sim=0.92,
                            )
                            added += 1
                            with _cat_lock:
                                _cat_status["enrolled_total"] += 1
                        except ValueError:
                            continue
            finally:
                with _cat_lock:
                    _cat_status["done"] = _cat_status["total"]
                    _cat_status["running"] = False
                    _cat_status["current"] = ""

        threading.Thread(target=_bg_worker, daemon=True).start()
        return {"status": "started", "people": people, "total": len(people)}

    @r.delete("/{face_id}")
    def delete_face(face_id: str):
        fr = manager.registry.get("fr")
        if not fr.delete_face(face_id):
            raise HTTPException(status_code=404, detail="Face not found")
        return {"status": "ok"}

    return r
