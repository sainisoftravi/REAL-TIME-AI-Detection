import os
import re
import glob
import time
import threading
import cv2

from backend.config import VIDEOS_DIR


def resolve_video_source(url: str) -> tuple[str, bool]:
    """
    Resolves RTSP, local video files, direct HTTP video URLs, or YouTube/web video URLs.
    For non-live YouTube/web VODs, downloads once into data/videos/ so OpenCV plays reliably.
    Returns (playable_source, is_file_or_vod).
    """
    src = (url or "").strip()
    if src.lower().startswith("rtsp://") or src.lower().startswith("rtsps://"):
        return src, False

    if os.path.exists(src):
        return src, True

    lower = src.lower()
    is_web_platform = any(
        host in lower
        for host in ("youtube.com/", "youtu.be/", "vimeo.com/", "dailymotion.com/", "twitch.tv/", "facebook.com/", "instagram.com/")
    )
    if is_web_platform:
        try:
            import yt_dlp

            probe_opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "nocheckcertificate": True,
            }
            with yt_dlp.YoutubeDL(probe_opts) as ydl:
                info = ydl.extract_info(src, download=False)
                if "entries" in info and info["entries"]:
                    info = info["entries"][0]

                is_live = bool(info.get("is_live", False))
                vid_id = re.sub(r"[^A-Za-z0-9_-]", "", str(info.get("id") or "webvid"))

                if not is_live:
                    existing = [
                        p for p in glob.glob(os.path.join(VIDEOS_DIR, f"yt_{vid_id}.*"))
                        if not p.endswith(".part") and os.path.getsize(p) > 1024
                    ]
                    if existing:
                        print(f"[VIDEO] Using cached YouTube video: {existing[0]}")
                        return existing[0], True

                    print(f"[VIDEO] Downloading YouTube video '{info.get('title', vid_id)}' for AI playback...")
                    dl_opts = {
                        "format": "bv*[height<=1080]/b[height<=1080]/bv*/b",
                        "outtmpl": os.path.join(VIDEOS_DIR, f"yt_{vid_id}.%(ext)s"),
                        "quiet": True,
                        "no_warnings": True,
                        "noplaylist": True,
                        "nocheckcertificate": True,
                    }
                    with yt_dlp.YoutubeDL(dl_opts) as ydl_dl:
                        ydl_dl.download([src])

                    downloaded = [
                        p for p in glob.glob(os.path.join(VIDEOS_DIR, f"yt_{vid_id}.*"))
                        if not p.endswith(".part") and os.path.getsize(p) > 1024
                    ]
                    if downloaded:
                        print(f"[VIDEO] Downloaded YouTube video to: {downloaded[0]}")
                        return downloaded[0], True

                stream_url = info.get("url")
                if stream_url:
                    return stream_url, not is_live
        except Exception as exc:
            print(f"[WARN] yt-dlp failed to resolve '{src}': {exc}")
            return "", False

    # Direct HTTP(S) video link (.mp4, .m3u8, etc.)
    is_vod = not lower.endswith(".m3u8")
    return src, is_vod


class LatestFrameReader:
    """Thread-safe reader for RTSP streams, YouTube/HTTP URLs, and local video files."""

    def __init__(self, url: str):
        self.url = url
        self.frame = None
        self.running = True
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._update, daemon=True)
        self.thread.start()

    def _open_capture(self):
        playable, is_vod = resolve_video_source(self.url)
        if not playable:
            return None, False
        if playable.lower().startswith("rtsp"):
            cap = cv2.VideoCapture(playable, cv2.CAP_FFMPEG)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        else:
            cap = cv2.VideoCapture(playable)
        return cap, is_vod

    def _update(self):
        cap, is_vod = self._open_capture()
        try:
            while self.running:
                if cap is None:
                    time.sleep(2.0)
                    if self.running:
                        cap, is_vod = self._open_capture()
                    continue

                t0 = time.time()
                ret, frame = cap.read()
                if ret:
                    with self.lock:
                        self.frame = frame
                    if is_vod:
                        fps = cap.get(cv2.CAP_PROP_FPS)
                        fps = fps if (fps and 1.0 <= fps <= 60.0) else 25.0
                        delay = max(0.0, (1.0 / fps) - (time.time() - t0))
                        if delay > 0:
                            time.sleep(delay)
                else:
                    if is_vod and cap.isOpened():
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret2, frame2 = cap.read()
                        if ret2:
                            with self.lock:
                                self.frame = frame2
                            continue
                    time.sleep(2.0)
                    if self.running:
                        cap.release()
                        cap, is_vod = self._open_capture()
        finally:
            if cap is not None:
                cap.release()

    def read(self):
        with self.lock:
            return self.frame.copy() if self.frame is not None else None

    def stop(self):
        self.running = False
        self.thread.join(timeout=3.0)
