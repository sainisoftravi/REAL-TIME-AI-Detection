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
    max_people: int = 30
    samples_per_person: int = 4


class RenameFacePayload(BaseModel):
    name: str


_cat_lock = threading.Lock()
_cat_stop = threading.Event()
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

        category_words = (
            "minister", "president", "leader", "cricketer", "actor", "actress",
            "governor", "ceo", "general", "politician", "celebrity", "celebrities",
            "singer", "bollywood", "hollywood", "footballer", "athlete", "scientist",
            "player", "anchor", "journalist", "presenter", "host", "reporter",
            "comedian", "musician", "director", "author", "model", "hero",
        )
        if len(clean_names) == 1 and (
            " " not in clean_names[0]
            or any(cw in clean_names[0].lower() for cw in category_words)
        ):
            expanded = resolve_category_people(clean_names[0], max_people=25)
            if expanded:
                clean_names = expanded

        target_n = max(1, min(8, int(payload.samples_per_person)))
        fr = manager.registry.get("fr")
        results = []

        for person_name in clean_names:
            urls = fetch_candidate_face_urls(person_name, max_urls=target_n * 7, multi_angle=True)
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
                        min_face_px=52,
                        min_det_score=0.58,
                        dedup_sim=0.86,
                        anchor_sim_min=0.40,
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

        people = resolve_category_people(payload.query, max_people=max(1, min(50, payload.max_people)))
        if not people:
            raise HTTPException(status_code=404, detail="No public figures matched that category keyword")

        target_n = max(1, min(6, int(payload.samples_per_person)))
        fr = manager.registry.get("fr")

        with _cat_lock:
            _cat_stop.clear()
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
                    if _cat_stop.is_set():
                        break
                    with _cat_lock:
                        _cat_status["current"] = person_name
                        _cat_status["done"] = idx

                    existing = sum(1 for f in fr.list_faces() if f["name"].strip().lower() == person_name.lower())
                    if existing >= target_n:
                        continue

                    urls = fetch_candidate_face_urls(person_name, max_urls=target_n * 6, multi_angle=True)
                    added = 0
                    for u in urls:
                        if _cat_stop.is_set() or existing + added >= target_n:
                            break
                        img_b = download_image_bytes(u)
                        if not img_b:
                            continue
                        try:
                            fr.enroll_face(
                                person_name,
                                img_b,
                                require_single_face=True,
                                min_face_px=52,
                                min_det_score=0.58,
                                dedup_sim=0.86,
                                anchor_sim_min=0.40,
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

    @r.post("/auto_enroll_stop")
    def stop_auto_enroll_category():
        _cat_stop.set()
        with _cat_lock:
            _cat_status["running"] = False
            _cat_status["current"] = ""
        return {"status": "stopped"}

    @r.patch("/{face_id}")
    def rename_face(face_id: str, payload: RenameFacePayload):
        fr = manager.registry.get("fr")
        if not fr.rename_face(face_id, payload.name):
            raise HTTPException(status_code=404, detail="Face not found or invalid name")
        return {"status": "ok"}

    @r.delete("/person/{person_name}")
    def delete_person(person_name: str):
        fr = manager.registry.get("fr")
        removed = fr.delete_person(person_name)
        return {"status": "ok", "removed": removed}

    @r.delete("/{face_id}")
    def delete_face(face_id: str):
        fr = manager.registry.get("fr")
        if not fr.delete_face(face_id):
            raise HTTPException(status_code=404, detail="Face not found")
        return {"status": "ok"}

    return r
