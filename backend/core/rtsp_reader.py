import os
import time
import threading
import cv2


def resolve_video_source(url: str) -> tuple[str, bool]:
    """
    Resolves RTSP, local video files, direct HTTP video URLs, or YouTube/web video URLs.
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
            ydl_opts = {
                "format": "best[ext=mp4][height<=1080]/best[height<=1080]/best",
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(src, download=False)
                if "url" in info:
                    return info["url"], not bool(info.get("is_live", False))
                if "entries" in info and info["entries"]:
                    first = info["entries"][0]
                    return first.get("url", src), not bool(first.get("is_live", False))
        except Exception as exc:
            print(f"[WARN] yt-dlp failed to resolve '{src}': {exc}")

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
                        # Loop VOD / local video files seamlessly
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret2, frame2 = cap.read()
                        if ret2:
                            with self.lock:
                                self.frame = frame2
                            continue
                    time.sleep(0.5)
                    if self.running:
                        cap.release()
                        cap, is_vod = self._open_capture()
        finally:
            cap.release()

    def read(self):
        with self.lock:
            return self.frame.copy() if self.frame is not None else None

    def stop(self):
        self.running = False
        self.thread.join(timeout=3.0)
