import os
import re
import time
import threading
import cv2

from backend.config import VIDEOS_DIR


def resolve_video_source(url: str) -> tuple[str, bool]:
    """
    Resolves RTSP, local video files, direct HTTP video URLs, or YouTube/web video URLs.
    For non-live YouTube/web VODs, downloads once into data/videos/ so OpenCV plays reliably
    without HTTP 403, missing headers, or stream expiry.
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
                "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
            }
            with yt_dlp.YoutubeDL(probe_opts) as ydl:
                info = ydl.extract_info(src, download=False)
                if "entries" in info and info["entries"]:
                    info = info["entries"][0]

                is_live = bool(info.get("is_live", False))
                vid_id = re.sub(r"[^A-Za-z0-9_-]", "", str(info.get("id") or "webvid"))

                if not is_live:
                    cached_mp4 = os.path.join(VIDEOS_DIR, f"yt_{vid_id}.mp4")
                    if os.path.exists(cached_mp4) and os.path.getsize(cached_mp4) > 1024:
                        print(f"[VIDEO] Using cached YouTube video: {cached_mp4}")
                        return cached_mp4, True

                    print(f"[VIDEO] Downloading YouTube video '{info.get('title', vid_id)}' for AI playback...")
                    dl_opts = {
                        "format": "best[ext=mp4][vcodec^=avc1][height<=1080]/best[ext=mp4][height<=1080]/bestvideo[ext=mp4][height<=1080]/best[height<=1080]/best",
                        "outtmpl": os.path.join(VIDEOS_DIR, f"yt_{vid_id}.%(ext)s"),
                        "merge_output_format": "mp4",
                        "quiet": True,
                        "no_warnings": True,
                        "noplaylist": True,
                        "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
                    }
                    with yt_dlp.YoutubeDL(dl_opts) as ydl_dl:
                        ydl_dl.download([src])

                    if os.path.exists(cached_mp4) and os.path.getsize(cached_mp4) > 1024:
                        print(f"[VIDEO] Downloaded YouTube video to: {cached_mp4}")
                        return cached_mp4, True

                # Live stream fallback
                stream_url = info.get("url")
                if stream_url:
                    return stream_url, not is_live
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
