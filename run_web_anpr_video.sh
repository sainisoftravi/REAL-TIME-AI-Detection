#!/usr/bin/env bash
set -e

cd ~/live_anpr
source ~/live_anpr/venv/bin/activate

# Stop any previous web_anpr server using port 8090
pkill -f "uvicorn web_anpr_app" || true
sleep 1

NVIDIA_LIBS=$(python3 -c 'import glob, os, sys; sp = next(p for p in sys.path if "site-packages" in p); print(":".join(glob.glob(os.path.join(sp, "nvidia", "*", "lib"))))')
export LD_LIBRARY_PATH="${NVIDIA_LIBS}:${LD_LIBRARY_PATH}"

uvicorn web_anpr_app_video:app --host 0.0.0.0 --port 8090
