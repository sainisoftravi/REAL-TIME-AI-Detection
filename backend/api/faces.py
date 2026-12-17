from fastapi import APIRouter, UploadFile, File, Form, HTTPException


def create_faces_router(manager):
    r = APIRouter(prefix="/api/faces", tags=["faces"])

    @r.get("")
    def list_faces():
        fr = manager.registry.get("fr")
        return {"faces": fr.list_faces()}

    @r.post("")
    async def enroll_face(name: str = Form(...), file: UploadFile = File(...)):
        if not name.strip():
            raise HTTPException(status_code=400, detail="Person name is required")
        img_bytes = await file.read()
        fr = manager.registry.get("fr")
        try:
            entry = fr.enroll_face(name, img_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"status": "ok", "face": entry}

    @r.delete("/{face_id}")
    def delete_face(face_id: str):
        fr = manager.registry.get("fr")
        if not fr.delete_face(face_id):
            raise HTTPException(status_code=404, detail="Face not found")
        return {"status": "ok"}

    return r
