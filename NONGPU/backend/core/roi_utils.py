import cv2
import numpy as np

ROI_PALETTE = [
    (0, 215, 255),
    (255, 180, 0),
    (220, 90, 255),
    (80, 255, 140),
    (0, 140, 255),
]


def compile_polygons(rois: list, w: int, h: int):
    compiled = []
    for idx, roi in enumerate(rois or []):
        pts = roi.get("points", [])
        if len(pts) >= 3:
            arr = np.array([[int(p[0] * w), int(p[1] * h)] for p in pts], dtype=np.int32)
            role = str(roi.get("role", "normal")).lower()
            if role == "in":
                color = (0, 230, 120)
            elif role == "out":
                color = (0, 140, 255)
            else:
                color = ROI_PALETTE[idx % len(ROI_PALETTE)]
            compiled.append((roi.get("name", f"Zone {idx + 1}"), arr, color))
    return compiled


def upscale_and_sharpen(crop, target_w: int, strength: float = 0.4):
    """Upscales small crops to target_w using Lanczos4 and applies light unsharp masking."""
    if crop is None or crop.size == 0:
        return crop
    h, w = crop.shape[:2]
    if w < target_w:
        scale = target_w / max(w, 1)
        crop = cv2.resize(crop, (target_w, max(1, int(h * scale))), interpolation=cv2.INTER_LANCZOS4)
    blur = cv2.GaussianBlur(crop, (0, 0), 1.0)
    return cv2.addWeighted(crop, 1.0 + strength, blur, -strength, 0)


def extract_plate_and_vehicle(clean_frame, bbox, plate_text: str = "", conf: float = 0.0):
    """
    1. plate_crop: 640px wide close-up (supports 1-line car & 2-line bike plates).
    2. vehicle_img: 800px wide zoomed-in shot of the full car/bike/scooty.
    """
    h, w = clean_frame.shape[:2]
    x1, y1, x2, y2 = bbox
    pw = max(1, x2 - x1)
    ph = max(1, y2 - y1)
    aspect = pw / float(ph)

    is_two_line = aspect < 2.2
    pad_x = max(10, int(pw * 0.22))
    pad_y = max(12, int(ph * (0.35 if is_two_line else 0.28)))
    px1, py1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    px2, py2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
    plate_crop = upscale_and_sharpen(clean_frame[py1:py2, px1:px2].copy(), target_w=640)

    if is_two_line:
        vx1, vx2 = max(0, int(x1 - pw * 3.2)), min(w, int(x2 + pw * 3.2))
        vy1, vy2 = max(0, int(y1 - ph * 5.5)), min(h, int(y2 + ph * 2.5))
    else:
        vx1, vx2 = max(0, int(x1 - pw * 2.4)), min(w, int(x2 + pw * 2.4))
        vy1, vy2 = max(0, int(y1 - ph * 6.0)), min(h, int(y2 + ph * 2.2))

    raw_vehicle = clean_frame[vy1:vy2, vx1:vx2].copy()
    if raw_vehicle.size == 0:
        return plate_crop, clean_frame.copy()

    orig_vw = raw_vehicle.shape[1]
    target_vw = 800
    scale = (target_vw / max(orig_vw, 1)) if orig_vw < target_vw else 1.0
    vehicle_img = upscale_and_sharpen(raw_vehicle, target_w=target_vw)

    bx1, by1 = int((x1 - vx1) * scale), int((y1 - vy1) * scale)
    bx2, by2 = int((x2 - vx1) * scale), int((y2 - vy1) * scale)
    cv2.rectangle(vehicle_img, (bx1, by1), (bx2, by2), (0, 255, 0), 2)

    if plate_text:
        bar_h = 38
        header_bar = np.full((bar_h, vehicle_img.shape[1], 3), (20, 24, 30), dtype=np.uint8)
        cv2.putText(
            header_bar,
            f"PLATE: {plate_text}   |   CONF: {conf:.0%}",
            (14, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (0, 255, 160),
            2,
        )
        vehicle_img = np.vstack((header_bar, vehicle_img))

    return plate_crop, vehicle_img


def extract_subject_and_context(clean_frame, bbox, label: str = "", conf: float = 0.0, color=(0, 255, 160)):
    """
    Generic dual-capture for PPE, Object Detection, and Face Recognition:
    1. detail_crop: 480px wide upscaled close-up of the detected person/object/face.
    2. context_img: 800px wide surrounding scene with bounding box & header bar.
    """
    h, w = clean_frame.shape[:2]
    x1, y1, x2, y2 = bbox
    bw = max(1, x2 - x1)
    bh = max(1, y2 - y1)

    pad_x = max(12, int(bw * 0.20))
    pad_y = max(12, int(bh * 0.20))
    cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
    detail_crop = upscale_and_sharpen(clean_frame[cy1:cy2, cx1:cx2].copy(), target_w=480)

    sx1, sx2 = max(0, int(x1 - bw * 1.5)), min(w, int(x2 + bw * 1.5))
    sy1, sy2 = max(0, int(y1 - bh * 1.2)), min(h, int(y2 + bh * 1.2))
    raw_ctx = clean_frame[sy1:sy2, sx1:sx2].copy()
    if raw_ctx.size == 0:
        return detail_crop, clean_frame.copy()

    orig_w = raw_ctx.shape[1]
    target_w = 800
    scale = (target_w / max(orig_w, 1)) if orig_w < target_w else 1.0
    context_img = upscale_and_sharpen(raw_ctx, target_w=target_w)

    bx1, by1 = int((x1 - sx1) * scale), int((y1 - sy1) * scale)
    bx2, by2 = int((x2 - sx1) * scale), int((y2 - sy1) * scale)
    cv2.rectangle(context_img, (bx1, by1), (bx2, by2), color, 2)

    if label:
        bar_h = 38
        header_bar = np.full((bar_h, context_img.shape[1], 3), (20, 24, 30), dtype=np.uint8)
        cv2.putText(
            header_bar,
            f"{label}   |   CONF: {conf:.0%}",
            (14, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.72,
            color,
            2,
        )
        context_img = np.vstack((header_bar, context_img))

    return detail_crop, context_img


def extract_face_and_context(clean_frame, bbox, label: str = "", conf: float = 0.0, color=(255, 130, 80)):
    """
    High-clarity Face Recognition dual-capture:
    1. face_crop: 640px wide head+shoulders crop with gentle sharpening (no harsh halos).
    2. context_img: 800px wide person/scene framing.
    """
    h, w = clean_frame.shape[:2]
    x1, y1, x2, y2 = bbox
    bw = max(1, x2 - x1)
    bh = max(1, y2 - y1)

    pad_x = max(24, int(bw * 0.45))
    pad_top = max(30, int(bh * 0.55))
    pad_bot = max(24, int(bh * 0.40))
    fx1, fy1 = max(0, x1 - pad_x), max(0, y1 - pad_top)
    fx2, fy2 = min(w, x2 + pad_x), min(h, y2 + pad_bot)
    face_crop = upscale_and_sharpen(clean_frame[fy1:fy2, fx1:fx2].copy(), target_w=640, strength=0.22)

    sx1, sx2 = max(0, int(x1 - bw * 2.2)), min(w, int(x2 + bw * 2.2))
    sy1, sy2 = max(0, int(y1 - bh * 1.4)), min(h, int(y2 + bh * 2.8))
    raw_ctx = clean_frame[sy1:sy2, sx1:sx2].copy()
    if raw_ctx.size == 0:
        return face_crop, clean_frame.copy()

    orig_w = raw_ctx.shape[1]
    target_w = 800
    scale = (target_w / max(orig_w, 1)) if orig_w < target_w else 1.0
    context_img = upscale_and_sharpen(raw_ctx, target_w=target_w, strength=0.25)

    bx1, by1 = int((x1 - sx1) * scale), int((y1 - sy1) * scale)
    bx2, by2 = int((x2 - sx1) * scale), int((y2 - sy1) * scale)
    cv2.rectangle(context_img, (bx1, by1), (bx2, by2), color, 2)

    if label:
        bar_h = 38
        header_bar = np.full((bar_h, context_img.shape[1], 3), (20, 24, 30), dtype=np.uint8)
        cv2.putText(
            header_bar,
            f"{label}   |   CONF: {conf:.0%}",
            (14, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.72,
            color,
            2,
        )
        context_img = np.vstack((header_bar, context_img))

    return face_crop, context_img


_GAMMA_LUT_NIGHT = np.array([((i / 255.0) ** (1.0 / 1.65)) * 255 for i in range(256)], dtype=np.uint8)
_GAMMA_LUT_BRIGHT = np.array([((i / 255.0) ** (1.0 / 0.68)) * 255 for i in range(256)], dtype=np.uint8)


def normalize_lighting(img):
    """
    Automatically normalizes both low-light/night frames (Gamma 1.65 + CLAHE)
    and heavy-light/overexposed/glare frames (Gamma 0.68 + CLAHE) for all AI models.
    """
    if img is None or img.size == 0:
        return img
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mean_luma = float(gray.mean())
    glare_ratio = float(np.count_nonzero(gray >= 235)) / float(max(1, gray.size))

    if mean_luma < 85.0:
        adjusted = cv2.LUT(img, _GAMMA_LUT_NIGHT)
        clip = 2.5
    elif mean_luma > 180.0 or glare_ratio > 0.18:
        adjusted = cv2.LUT(img, _GAMMA_LUT_BRIGHT)
        clip = 1.8
    else:
        return img

    lab = cv2.cvtColor(adjusted, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8))
    l_eq = clahe.apply(l_ch)
    return cv2.cvtColor(cv2.merge((l_eq, a_ch, b_ch)), cv2.COLOR_LAB2BGR)


# Backward-compatible alias
enhance_low_light = normalize_lighting
