import os
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.core.manager import MultiCameraAIManager
from backend.api.streams import create_streams_router
from backend.api.cameras import create_cameras_router
from backend.api.events import create_events_router
from backend.api.faces import create_faces_router
from backend.api.auth import create_auth_router
from backend.api.system import create_system_router

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))

app = FastAPI(title="Multi-AI Real-Time Video Analytics Platform (ANPR + PPE + Object + FR)")
manager = MultiCameraAIManager()

app.include_router(create_streams_router(manager))
app.include_router(create_cameras_router(manager))
app.include_router(create_events_router(manager))
app.include_router(create_faces_router(manager))
app.include_router(create_auth_router())
app.include_router(create_system_router(manager))

if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))
