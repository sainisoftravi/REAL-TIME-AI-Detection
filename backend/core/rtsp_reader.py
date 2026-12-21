import os
import re
import glob
import time
import threading
import cv2

from backend.config import DATA_DIR, VIDEOS_DIR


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
        # 1. Fast local cache check for YouTube video ID before hitting network
        m_yt = re.search(r"(?:v=|youtu\.be/|youtube\.com/(?:shorts|live)/)([A-Za-z0-9_-]{6,})", src)
        if m_yt:
            fast_id = re.sub(r"[^A-Za-z0-9_-]", "", m_yt.group(1))
            video_exts = (".mp4", ".mkv", ".webm", ".mov", ".avi")
            cached = [
                p for p in glob.glob(os.path.join(VIDEOS_DIR, f"yt_{fast_id}.*"))
                if p.lower().endswith(video_exts) and os.path.getsize(p) > 1024
            ]
            if cached:
                print(f"[VIDEO] Using cached YouTube video: {cached[0]}", flush=True)
                return cached[0], True

        try:
            import yt_dlp

            cookies_path = os.environ.get("YOUTUBE_COOKIES_FILE", os.path.join(DATA_DIR, "youtube_cookies.txt"))
            probe_opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "nocheckcertificate": True,
            }
            if os.path.exists(cookies_path) and os.path.getsize(cookies_path) > 0:
                probe_opts["cookiefile"] = cookies_path
            with yt_dlp.YoutubeDL(probe_opts) as ydl:
                info = ydl.extract_info(src, download=False)
                if "entries" in info and info["entries"]:
                    info = info["entries"][0]

                is_live = bool(info.get("is_live", False))
                vid_title = str(info.get("title") or "")
                vid_tags = " ".join(str(t) for t in (info.get("tags") or [])[:15])
                vid_desc = str(info.get("description") or "")[:400]
                meta_text = f"{vid_title}\n{vid_tags}\n{vid_desc}".strip()
                vid_id = re.sub(r"[^A-Za-z0-9_-]", "", str(info.get("id") or "webvid"))
                title_sidecar = os.path.join(VIDEOS_DIR, f"yt_{vid_id}.title.txt")
                if meta_text and not os.path.exists(title_sidecar):
                    try:
                        with open(title_sidecar, "w", encoding="utf-8") as tf:
                            tf.write(meta_text)
                    except OSError:
                        pass

                video_exts = (".mp4", ".mkv", ".webm", ".mov", ".avi")
                if not is_live:
                    existing = [
                        p for p in glob.glob(os.path.join(VIDEOS_DIR, f"yt_{vid_id}.*"))
                        if p.lower().endswith(video_exts) and os.path.getsize(p) > 1024
                    ]
                    if existing:
                        print(f"[VIDEO] Using cached YouTube video: {existing[0]}", flush=True)
                        return existing[0], True

                    print(f"[VIDEO] Downloading YouTube video '{info.get('title', vid_id)}' for AI playback...", flush=True)
                    dl_opts = {
                        "format": "bv*[height<=720][fps<=30][ext=mp4]/b[height<=720][fps<=30][ext=mp4]/bv*[height<=720][ext=mp4]/b[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/bv*/b",
                        "outtmpl": os.path.join(VIDEOS_DIR, f"yt_{vid_id}.%(ext)s"),
                        "quiet": True,
                        "no_warnings": True,
                        "noplaylist": True,
                        "nocheckcertificate": True,
                    }
                    if os.path.exists(cookies_path) and os.path.getsize(cookies_path) > 0:
                        dl_opts["cookiefile"] = cookies_path
                    with yt_dlp.YoutubeDL(dl_opts) as ydl_dl:
                        ydl_dl.download([src])

                    downloaded = [
                        p for p in glob.glob(os.path.join(VIDEOS_DIR, f"yt_{vid_id}.*"))
                        if p.lower().endswith(video_exts) and os.path.getsize(p) > 1024
                    ]
                    if downloaded:
                        print(f"[VIDEO] Downloaded YouTube video to: {downloaded[0]}", flush=True)
                        return downloaded[0], True

                stream_url = info.get("url")
                if stream_url:
                    return stream_url, not is_live
        except Exception as exc:
            msg = str(exc)
            print(f"[WARN] yt-dlp failed to resolve '{src}': {msg}")
            if "sign in to confirm" in msg.lower() or "cookies" in msg.lower():
                return "ERR:YouTube requires data/youtube_cookies.txt or Upload MP4", False
            return "", False

    is_vod = not lower.endswith(".m3u8")
    return src, is_vod


class LatestFrameReader:
    """Thread-safe reader for RTSP streams, YouTube/HTTP URLs, and local video files with VOD seek/pause."""

    def __init__(self, url: str):
        self.url = url
        self.frame = None
        self.running = True
        self.lock = threading.Lock()
        self.ctrl_lock = threading.Lock()

        self.is_vod = False
        self.paused = False
        self.fps = 25.0
        self.total_frames = 0
        self.current_frame = 0
        self._seek_frame: int | None = None
        self.frame_seq = 0
        self.source_title = ""
        self.last_error = ""
        self._vod_consumed = threading.Event()
        self._vod_consumed.set()

        self.thread = threading.Thread(target=self._update, daemon=True)
        self.thread.start()

    def _open_capture(self):
        playable, is_vod = resolve_video_source(self.url)
        if playable.startswith("ERR:"):
            self.last_error = playable[4:]
            return None, False
        if not playable:
            return None, False
        self.last_error = ""
        if playable:
            base_no_ext = os.path.splitext(playable)[0]
            sidecar = f"{base_no_ext}.title.txt"
            if os.path.exists(sidecar):
                try:
                    with open(sidecar, "r", encoding="utf-8") as tf:
                        self.source_title = tf.read().strip()
                except OSError:
                    pass
        if playable.lower().startswith("rtsp"):
            cap = cv2.VideoCapture(playable, cv2.CAP_FFMPEG)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        else:
            cap = cv2.VideoCapture(playable)

        with self.ctrl_lock:
            self.is_vod = is_vod
            if is_vod and cap.isOpened():
                fps = cap.get(cv2.CAP_PROP_FPS)
                self.fps = fps if (fps and 1.0 <= fps <= 60.0) else 25.0
                self.total_frames = max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0))
                self.current_frame = 0
                m_t = re.search(r"[?&]t=(\d+)s?", self.url)
                if m_t and self.total_frames > 0:
                    start_sec = int(m_t.group(1))
                    start_frm = max(0, min(self.total_frames - 1, int(start_sec * self.fps)))
                    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frm)
                    self.current_frame = start_frm
        return cap, is_vod

    def set_paused(self, paused: bool):
        with self.ctrl_lock:
            self.paused = paused
            return self.paused

    def toggle_pause(self) -> bool:
        with self.ctrl_lock:
            self.paused = not self.paused
            return self.paused

    def seek_seconds(self, seconds: float):
        with self.ctrl_lock:
            if not self.is_vod or self.total_frames <= 0:
                return
            target = int(max(0.0, seconds) * self.fps)
            self._seek_frame = max(0, min(self.total_frames - 1, target))

    def step_seconds(self, delta_seconds: float):
        with self.ctrl_lock:
            if not self.is_vod or self.total_frames <= 0:
                return
            cur_sec = self.current_frame / max(1.0, self.fps)
            target = int(max(0.0, cur_sec + delta_seconds) * self.fps)
            self._seek_frame = max(0, min(self.total_frames - 1, target))

    def get_playback_state(self) -> dict:
        with self.ctrl_lock:
            fps = max(1.0, self.fps)
            return {
                "is_vod": self.is_vod,
                "paused": self.paused,
                "position": round(self.current_frame / fps, 2),
                "duration": round(self.total_frames / fps, 2) if self.total_frames > 0 else 0.0,
            }

    def _update(self):
        cap, is_vod = self._open_capture()
        try:
            while self.running:
                if cap is None:
                    time.sleep(2.0)
                    if self.running:
                        cap, is_vod = self._open_capture()
                    continue

                seek_target = None
                is_paused = False
                with self.ctrl_lock:
                    if self._seek_frame is not None:
                        seek_target = self._seek_frame
                        self._seek_frame = None
                    is_paused = self.paused

                if seek_target is not None and is_vod:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, seek_target)
                    ret_s, frame_s = cap.read()
                    if ret_s:
                        with self.lock:
                            self.frame = frame_s
                            self.frame_seq += 1
                        with self.ctrl_lock:
                            self.current_frame = seek_target
                    continue

                if is_paused and is_vod:
                    time.sleep(0.05)
                    continue

                if is_vod:
                    # Wait briefly for CameraWorker to consume the previous VOD frame so no frames are skipped
                    self._vod_consumed.wait(timeout=0.25)

                t0 = time.time()
                ret, frame = cap.read()
                if ret:
                    with self.lock:
                        self.frame = frame
                        self.frame_seq += 1
                    if is_vod:
                        self._vod_consumed.clear()
                        with self.ctrl_lock:
                            self.current_frame = int(cap.get(cv2.CAP_PROP_POS_FRAMES) or (self.current_frame + 1))
                        delay = max(0.0, (1.0 / min(30.0, max(1.0, self.fps))) - (time.time() - t0))
                        if delay > 0:
                            time.sleep(delay)
                else:
                    if is_vod and cap.isOpened():
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ret2, frame2 = cap.read()
                        if ret2:
                            with self.lock:
                                self.frame = frame2
                                self.frame_seq += 1
                            with self.ctrl_lock:
                                self.current_frame = 0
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

    def read_with_seq(self, last_seq: int):
        with self.lock:
            if self.frame is None or self.frame_seq == last_seq:
                return None, last_seq
            out = self.frame.copy()
            seq = self.frame_seq
        if self.is_vod:
            self._vod_consumed.set()
        return out, seq

    def stop(self):
        self.running = False
        self.thread.join(timeout=3.0)
