from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import BaseModel

from backend.core.web_face_fetcher import fetch_candidate_face_urls, download_image_bytes


class AutoEnrollPayload(BaseModel):
    names: list[str]
    samples_per_person: int = 4


def create_faces_router(manager):
    r = APIRouter(prefix="/api/faces", tags=["faces"])

    @r.get("")
    def list_faces():
        fr = manager.registry.get("fr")
        return {"faces": fr.list_faces()}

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

    @r.delete("/{face_id}")
    def delete_face(face_id: str):
        fr = manager.registry.get("fr")
        if not fr.delete_face(face_id):
            raise HTTPException(status_code=404, detail="Face not found")
        return {"status": "ok"}

    return r
