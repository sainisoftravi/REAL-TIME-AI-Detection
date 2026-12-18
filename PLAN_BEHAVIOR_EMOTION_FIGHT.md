# Plan: Real-Time Behavior, Emotion & Fight Instigator Detection

## 1. Overview & Goals
Add two new real-time AI capabilities to the platform:
1. **Emotion / Mood Detection (`emotion`):** Detect `HAPPY`, `SAD`, `ANGRY`, `NEUTRAL`, `SURPRISE`, `FEAR` on faces in real time.
2. **Behavior & Fight Detection with Instigator ("Who Started First") (`behavior`):** Monitor groups of people, detect sudden fighting/aggression, and identify **which person (`PERSON #ID`) initiated the fight first**, saving pre-fight + fight MP4 clips.

---

## 2. Recommended AI Stack (RTX 3060 / 4060 / 5080)

| Capability | Recommended Model / Method | Why |
| :--- | :--- | :--- |
| **Face Emotion** | **HSEmotion (`enet_b0_8_best_vgaf` ONNX)** + `InsightFace` face crops | ~2–5 ms per face on GPU; accurate on `Happy`, `Sad`, `Angry`, `Neutral`, `Surprise`, `Fear` |
| **Pose & Multi-Person Tracking** | **`yolo11s-pose.pt` (`ultralytics`) + `ByteTrack` (`model.track(..., persist=True)`)** | Gives persistent `Person ID` + 17 keypoints (wrists, elbows, shoulders, hips, ankles) in a single GPU pass (~25–40 FPS) |
| **Fight & Instigator Logic** | **Temporal Keypoint Kinematics + Rolling 5s Timeline** | Measures wrist strike velocity, directional lunge toward another person's bounding box, and body fall; looks back in the timeline to flag who crossed the aggression threshold first |

> **Camera Placement Note:**
> - **Emotion (`emotion`)** requires clear faces (`>= 48×48 px`), best for entry gates, counters, lobbies, and indoor rooms.
> - **Fight / Behavior (`behavior`)** works on standard wide CCTV angles because it uses full-body pose keypoints rather than facial close-ups.

---

## 3. How "Who Started First" (Instigator Attribution) Works

1. **Persistent Person Tracking:** Every person in the scene gets a persistent `track_id` (`PERSON #1`, `PERSON #2`, `PERSON #3`, ...).
2. **Rolling 5-Second Behavior Buffer:** For each `track_id`, store `(timestamp, bbox, keypoints, aggression_score)` over the last 5 seconds:
   - **Strike / Punch Score:** Rapid wrist velocity directed toward a nearby person's head/torso box.
   - **Lunge / Shove Score:** Sudden center-of-mass acceleration toward another person within `1.5×` body width.
   - **Fall / Knockdown Score:** Sudden drop in bounding-box aspect ratio (`height / width`).
3. **Fight Trigger & Instigator Lookup:**
   - When 2+ nearby people show elevated kinetic interaction (or a strike hits/enters another person's box), trigger **`FIGHT DETECTED`**.
   - Scan the last `1.5s–4.0s` of the rolling buffer to find the **earliest `track_id`** whose aggression score spiked above threshold while moving toward another person -> label **`INSTIGATOR: PERSON #X (First Action)`** in **Red** and other participants in **Orange**.
   - Save an H.264 MP4 clip starting **3.0 seconds BEFORE** the trigger (`first_aggression_ts - 3.0s` to `now + 2.0s`) so the saved video clearly shows who started it.

---

## 4. Planned File Structure

```text
backend/
├── ai_engines/
│   ├── emotion_engine.py     # Face detection + HSEmotion/ONNX mood classification
│   ├── behavior_engine.py    # yolo11s-pose + ByteTrack + Fight & Instigator timeline
│   └── registry.py           # Register "emotion" and "behavior"
├── config.py                 # Add "emotion" & "behavior" to AVAILABLE_AI_MODULES
frontend/
├── index.html                # Checkboxes: Emotion (Mood) & Behavior / Fight Detection
├── css/styles.css            # .ai-pill.emotion, .ai-pill.behavior
└── js/app.js                 # Filter tabs & Instigator alert styling
```

---

## 5. Implementation Phases

- [ ] **Phase 1: Emotion Engine (`emotion_engine.py`)** — Integrate `HSEmotion` / ONNX emotion classifier with `InsightFace` face boxes and per-emotion color coding (`Happy`=Green, `Angry`=Red, `Sad`=Blue, `Neutral`=Gray).
- [ ] **Phase 2: Behavior & Fight Engine (`behavior_engine.py`)** — Integrate `yolo11s-pose.pt` + `ByteTrack`, per-person 5s keypoint history buffer, strike/lunge/fall scoring, and `INSTIGATOR: PERSON #X` attribution.
- [ ] **Phase 3: Pre-Fight Clip Recording & UI** — Add `Emotion` and `Behavior / Fight` checkboxes, feed filter tabs, and alert cards highlighting the instigator + pre-fight MP4 clip.
- [ ] **Phase 4: Verify, Commit & Sync `README.md`** — Test on sample crowd/fight and emotion videos, commit, and update `README.md`.
