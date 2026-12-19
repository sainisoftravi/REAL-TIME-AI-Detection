import os
import shutil
import subprocess
from fastapi import APIRouter
from pydantic import BaseModel

from backend.config import DATA_DIR, save_config
from backend.core import db


def _get_gpu_info() -> dict | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).decode("utf-8", errors="ignore").strip()
        if not out:
            return None
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        return {
            "name": parts[0],
            "vram_used_mb": int(parts[1]),
            "vram_total_mb": int(parts[2]),
            "gpu_util_pct": int(parts[3]),
            "temp_c": int(parts[4]),
        }
    except Exception:
        return None


def _get_ram_info() -> dict:
    try:
        if os.path.exists("/proc/meminfo"):
            mem = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    mem[k.strip()] = int(v.strip().split()[0])
            total_mb = mem.get("MemTotal", 0) // 1024
            avail_mb = mem.get("MemAvailable", mem.get("MemFree", 0)) // 1024
            return {"total_mb": total_mb, "used_mb": max(0, total_mb - avail_mb)}
    except Exception:
        pass
    return {"total_mb": 0, "used_mb": 0}


class CleanupPayload(BaseModel):
    days: int = 30


def create_system_router(manager):
    r = APIRouter(prefix="/api/system", tags=["system"])

    @r.get("/stats")
    def system_stats():
        disk = shutil.disk_usage(DATA_DIR)
        return {
            "gpu": _get_gpu_info(),
            "ram": _get_ram_info(),
            "cpu_cores": os.cpu_count() or 1,
            "disk_total_gb": round(disk.total / (1024**3), 1),
            "disk_used_gb": round(disk.used / (1024**3), 1),
            "disk_free_gb": round(disk.free / (1024**3), 1),
            "active_workers": len(manager.workers),
            "total_cameras": len(manager.cfg.get("cameras", [])),
            "retention_days": manager.cfg.get("retention_days", 30),
        }

    @r.post("/cleanup")
    def run_cleanup(payload: CleanupPayload):
        days = max(1, min(365, payload.days))
        manager.cfg["retention_days"] = days
        save_config(manager.cfg)
        removed = db.cleanup_old_events(days)
        return {"status": "ok", "removed_events": removed, "retention_days": days}

    return r
