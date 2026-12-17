import os
import time
import shutil
import subprocess
import threading
from collections import deque
import cv2


def write_mp4_clip(frames_with_ts, out_path: str) -> bool:
    """Encodes a list of (timestamp, annotated_BGR_frame) tuples into a browser-playable H.264 MP4 clip."""
    if not frames_with_ts:
        return False

    frames = [f for _, f in frames_with_ts]
    if len(frames_with_ts) >= 2:
        span = max(0.2, frames_with_ts[-1][0] - frames_with_ts[0][0])
        fps = max(8.0, min(30.0, (len(frames_with_ts) - 1) / span))
    else:
        fps = 15.0

    out_w, out_h = 960, 540
    resized_frames = [
        f if (f.shape[1] == out_w and f.shape[0] == out_h) else cv2.resize(f, (out_w, out_h))
        for f in frames
    ]

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "bgr24",
            "-s", f"{out_w}x{out_h}",
            "-r", f"{fps:.2f}",
            "-i", "-",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            out_path,
        ]
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for rf in resized_frames:
                proc.stdin.write(rf.tobytes())
            proc.stdin.close()
            proc.wait(timeout=15)
            if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                return True
        except Exception as e:
            print(f"[WARN] FFmpeg clip encode fallback: {e}")

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(out_path, fourcc, fps, (out_w, out_h))
    for rf in resized_frames:
        writer.write(rf)
    writer.release()
    return os.path.exists(out_path)


class ClipBuffer:
    """Thread-safe rolling buffer of annotated frames for event MP4 recording."""

    def __init__(self, buffer_seconds: float = 6.5, maxlen: int = 220):
        self.buffer = deque(maxlen=maxlen)
        self.lock = threading.Lock()
        self.buffer_seconds = buffer_seconds

    def push(self, ts: float, annotated_view):
        with self.lock:
            self.buffer.append((ts, annotated_view.copy()))
            while self.buffer and (ts - self.buffer[0][0]) > self.buffer_seconds:
                self.buffer.popleft()

    def get_window(self, start_ts: float, end_ts: float):
        with self.lock:
            return [(ts, f.copy()) for ts, f in self.buffer if start_ts <= ts <= end_ts]

    def save_async(self, start_ts: float, end_ts: float, video_path: str):
        def _worker():
            wait_needed = max(0.0, end_ts - time.time())
            if wait_needed > 0:
                time.sleep(wait_needed)
            frames = self.get_window(start_ts, end_ts)
            if frames:
                write_mp4_clip(frames, video_path)

        threading.Thread(target=_worker, daemon=True).start()
