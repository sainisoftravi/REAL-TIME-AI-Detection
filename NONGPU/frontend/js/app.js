let currentCameras = [];
let currentDetections = [];
let filteredDetections = [];
let activeFeedFilter = "all";
let sliderDirty = false;
let lastGridSignature = "";
let lastFeedSignature = "";
let focusedCamId = null;
let scrubbingCamId = null;

document.getElementById('confSlider').addEventListener('mousedown', () => sliderDirty = true);
document.getElementById('confSlider').addEventListener('mouseup', () => sliderDirty = false);
document.getElementById('worldConfSlider').addEventListener('mousedown', () => sliderDirty = true);
document.getElementById('worldConfSlider').addEventListener('mouseup', () => sliderDirty = false);

function setFeedFilter(aiType) {
  activeFeedFilter = aiType;
  document.querySelectorAll('.filter-tabs button').forEach(btn => {
    btn.className = btn.dataset.filter === aiType ? 'tab-active' : 'sec';
  });
  lastFeedSignature = "";
  renderFeed();
}

function setFocusCam(camId) {
  focusedCamId = camId;
  document.getElementById('showAllBtn').style.display = camId ? 'inline-block' : 'none';
  lastGridSignature = "";
  refreshState();
}

function getSelectedAiModules() {
  const checked = [];
  document.querySelectorAll('input[name="aiMod"]:checked').forEach(el => checked.push(el.value));
  return checked.length ? checked : ["anpr"];
}

function setSelectedAiModules(modules) {
  const set = new Set(modules && modules.length ? modules : ["anpr"]);
  document.querySelectorAll('input[name="aiMod"]').forEach(el => {
    el.checked = set.has(el.value);
  });
  togglePpeOptionsVisibility();
  toggleObjectOptionsVisibility();
  toggleCountOptionsVisibility();
  toggleTrafficOptionsVisibility();
  toggleParkingOptionsVisibility();
  toggleIntrusionOptionsVisibility();
  toggleInOutOptionsVisibility();
}

function toggleInOutOptionsVisibility() {
  const checked = document.querySelector('input[name="aiMod"][value="in_out"]')?.checked;
  const row = document.getElementById('inOutOptionsRow');
  if (row) row.style.display = checked ? 'flex' : 'none';
}

function getSelectedInOutOptions() {
  const in_out_classes = [];
  document.querySelectorAll('input[name="inOutClass"]:checked').forEach(el => in_out_classes.push(el.value));
  const in_out_record = Boolean(document.getElementById('inOutRecord')?.checked);
  return {
    in_out_classes: in_out_classes.length ? in_out_classes : ['person', 'car', 'motorcycle', 'bus', 'truck', 'bicycle', 'auto_rickshaw', 'e_rickshaw', 'scooty'],
    in_out_record
  };
}

function setSelectedInOutOptions(aiOptions) {
  const opts = aiOptions || {};
  const defaults = ['person', 'car', 'motorcycle', 'bus', 'truck', 'bicycle', 'auto_rickshaw', 'e_rickshaw', 'scooty'];
  const set = new Set(opts.in_out_classes && opts.in_out_classes.length ? opts.in_out_classes : defaults);
  document.querySelectorAll('input[name="inOutClass"]').forEach(el => { el.checked = set.has(el.value); });
  const recEl = document.getElementById('inOutRecord');
  if (recEl) recEl.checked = opts.in_out_record !== false;
}

function toggleIntrusionOptionsVisibility() {
  const checked = document.querySelector('input[name="aiMod"][value="intrusion"]')?.checked;
  const row = document.getElementById('intrusionOptionsRow');
  if (row) row.style.display = checked ? 'flex' : 'none';
}

function getSelectedIntrusionOptions() {
  const intrusion_targets = [];
  document.querySelectorAll('input[name="intrusionTarget"]:checked').forEach(el => intrusion_targets.push(el.value));
  return { intrusion_targets: intrusion_targets.length ? intrusion_targets : ['person'] };
}

function setSelectedIntrusionOptions(aiOptions) {
  const opts = aiOptions || {};
  const defaults = ['person'];
  const set = new Set(opts.intrusion_targets && opts.intrusion_targets.length ? opts.intrusion_targets : defaults);
  document.querySelectorAll('input[name="intrusionTarget"]').forEach(el => { el.checked = set.has(el.value); });
}

function toggleTrafficOptionsVisibility() {
  const checked = document.querySelector('input[name="aiMod"][value="traffic"]')?.checked;
  const row = document.getElementById('trafficOptionsRow');
  if (row) row.style.display = checked ? 'flex' : 'none';
}

function toggleParkingOptionsVisibility() {
  const checked = document.querySelector('input[name="aiMod"][value="parking"]')?.checked;
  const row = document.getElementById('parkingOptionsRow');
  if (row) row.style.display = checked ? 'flex' : 'none';
}

function getSelectedTrafficOptions() {
  const traffic_rules = [];
  document.querySelectorAll('input[name="trafficRule"]:checked').forEach(el => traffic_rules.push(el.value));
  const traffic_direction = document.getElementById('trafficDirection')?.value || 'down';
  const traffic_anpr = Boolean(document.getElementById('trafficAnpr')?.checked);
  return {
    traffic_rules: traffic_rules.length ? traffic_rules : ['wrong_way', 'overtake'],
    traffic_direction,
    traffic_anpr
  };
}

function setSelectedTrafficOptions(aiOptions) {
  const opts = aiOptions || {};
  const defaults = ['wrong_way', 'overtake'];
  const set = new Set(opts.traffic_rules && opts.traffic_rules.length ? opts.traffic_rules : defaults);
  document.querySelectorAll('input[name="trafficRule"]').forEach(el => { el.checked = set.has(el.value); });
  const dirEl = document.getElementById('trafficDirection');
  if (dirEl) dirEl.value = opts.traffic_direction || 'down';
  const anprEl = document.getElementById('trafficAnpr');
  if (anprEl) anprEl.checked = opts.traffic_anpr !== false;
}

function getSelectedParkingOptions() {
  const parking_rules = [];
  document.querySelectorAll('input[name="parkingRule"]:checked').forEach(el => parking_rules.push(el.value));
  const parking_dwell_sec = parseInt(document.getElementById('parkingDwellSec')?.value || '10', 10);
  const parking_anpr = Boolean(document.getElementById('parkingAnpr')?.checked);
  return {
    parking_rules: parking_rules.length ? parking_rules : ['no_parking', 'wrong_parking'],
    parking_dwell_sec,
    parking_anpr
  };
}

function setSelectedParkingOptions(aiOptions) {
  const opts = aiOptions || {};
  const defaults = ['no_parking', 'wrong_parking'];
  const set = new Set(opts.parking_rules && opts.parking_rules.length ? opts.parking_rules : defaults);
  document.querySelectorAll('input[name="parkingRule"]').forEach(el => { el.checked = set.has(el.value); });
  const dwellEl = document.getElementById('parkingDwellSec');
  if (dwellEl) dwellEl.value = String(opts.parking_dwell_sec || 10);
  const anprEl = document.getElementById('parkingAnpr');
  if (anprEl) anprEl.checked = opts.parking_anpr !== false;
}

function toggleCountOptionsVisibility() {
  const cntChecked = document.querySelector('input[name="aiMod"][value="count"]')?.checked;
  const row = document.getElementById('countOptionsRow');
  if (row) row.style.display = cntChecked ? 'flex' : 'none';
}

function getSelectedCountOptions() {
  const count_classes = [];
  document.querySelectorAll('input[name="countClass"]:checked').forEach(el => count_classes.push(el.value));
  return { count_classes: count_classes.length ? count_classes : ["person", "car", "motorcycle", "bus", "truck", "bicycle", "auto_rickshaw", "e_rickshaw", "scooty"] };
}

function setSelectedCountOptions(aiOptions) {
  const opts = aiOptions || {};
  const defaults = ["person", "car", "motorcycle", "bus", "truck", "bicycle", "auto_rickshaw", "e_rickshaw", "scooty"];
  const set = new Set(opts.count_classes && opts.count_classes.length ? opts.count_classes : defaults);
  document.querySelectorAll('input[name="countClass"]').forEach(el => {
    el.checked = set.has(el.value);
  });
}

function togglePpeOptionsVisibility() {
  const ppeChecked = document.querySelector('input[name="aiMod"][value="ppe"]')?.checked;
  const row = document.getElementById('ppeOptionsRow');
  if (row) row.style.display = ppeChecked ? 'flex' : 'none';
}

const COCO_80_CLASSES = [
  "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat",
  "traffic light", "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat",
  "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "backpack",
  "umbrella", "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard", "sports ball",
  "kite", "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
  "bottle", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana", "apple",
  "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza", "donut", "cake",
  "chair", "couch", "potted plant", "bed", "dining table", "toilet", "tv", "laptop",
  "mouse", "remote", "keyboard", "cell phone", "microwave", "oven", "toaster", "sink",
  "refrigerator", "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush"
];

const CUSTOM_EXTRA_OBJECTS = ["dustbin", "scooter", "scooty", "auto rickshaw", "e-rickshaw", "bag", "luggage", "camera", "fridge", "crate", "stand"];
const ALL_OBJECT_TAGS = [...new Set([...COCO_80_CLASSES, ...CUSTOM_EXTRA_OBJECTS])];
const COCO_SET = new Set(COCO_80_CLASSES);

function renderObjectPresetChips() {
  const container = document.getElementById('objectPresetChips');
  if (!container) return;
  const selected = getSelectedObjectOptions().object_classes.map(s => s.toLowerCase());
  const currentSet = new Set(selected);
  const query = (document.getElementById('objSearchInput')?.value || "").trim().toLowerCase();

  const badge = document.getElementById('objSelectedBadge');
  if (badge) {
    badge.innerText = selected.length ? `(${selected.length} selected)` : "(All 80+ COCO)";
  }

  const allKnown = [...new Set([...selected, ...ALL_OBJECT_TAGS])];
  const visible = query ? allKnown.filter(tag => tag.includes(query)) : allKnown;

  container.innerHTML = visible.length
    ? visible.map(tag => {
        const active = currentSet.has(tag) ? 'active' : '';
        const customCls = COCO_SET.has(tag) ? '' : 'custom';
        return `<span class="obj-chip ${active} ${customCls}" onclick="toggleObjectTag('${tag}')">${tag}</span>`;
      }).join('')
    : `<span style="font-size:11px; color:#8b949e;">No matching object. Use "+ Add" to add "${query}".</span>`;
}

function toggleObjectTag(tag) {
  const list = getSelectedObjectOptions().object_classes.map(s => s.toLowerCase());
  const idx = list.indexOf(tag.toLowerCase());
  if (idx >= 0) list.splice(idx, 1);
  else list.push(tag.toLowerCase());
  document.getElementById('objectClassesInput').value = list.join(', ');
  renderObjectPresetChips();
}

function addCustomObjectTag() {
  const el = document.getElementById('customObjInput');
  const val = (el?.value || "").trim().toLowerCase();
  if (!val) return;
  const list = getSelectedObjectOptions().object_classes.map(s => s.toLowerCase());
  val.split(',').map(s => s.trim()).filter(Boolean).forEach(t => {
    if (!list.includes(t)) list.push(t);
  });
  document.getElementById('objectClassesInput').value = list.join(', ');
  el.value = "";
  renderObjectPresetChips();
}

function clearObjectSelection() {
  document.getElementById('objectClassesInput').value = "";
  renderObjectPresetChips();
}

function syncObjectChipsFromInput() {
  renderObjectPresetChips();
}

function toggleObjectOptionsVisibility() {
  const objChecked = document.querySelector('input[name="aiMod"][value="object"]')?.checked;
  const row = document.getElementById('objectOptionsRow');
  if (row) {
    row.style.display = objChecked ? 'flex' : 'none';
    if (objChecked) renderObjectPresetChips();
  }
}

function getSelectedObjectOptions() {
  const raw = document.getElementById('objectClassesInput')?.value || "";
  const object_classes = raw.split(',').map(s => s.trim()).filter(Boolean);
  return { object_classes };
}

function setSelectedObjectOptions(aiOptions) {
  const opts = aiOptions || {};
  const input = document.getElementById('objectClassesInput');
  if (input) {
    input.value = (opts.object_classes && opts.object_classes.length) ? opts.object_classes.join(', ') : '';
  }
  renderObjectPresetChips();
}

function getSelectedPpeOptions() {
  const ppe_rules = {};
  const ppe_classes = [];
  document.querySelectorAll('select[data-ppe-rule]').forEach(sel => {
    const k = sel.dataset.ppeRule;
    ppe_rules[k] = sel.value;
    if (sel.value !== "off") ppe_classes.push(k);
  });
  return { ppe_rules, ppe_classes };
}

function setSelectedPpeOptions(aiOptions) {
  const opts = aiOptions || {};
  const defaults = { helmet: "both", jacket: "both", gloves: "both", shoes: "both", mask: "off" };
  let rules = opts.ppe_rules;
  if (!rules) {
    const oldSet = new Set(opts.ppe_classes && opts.ppe_classes.length ? opts.ppe_classes : ["helmet", "jacket", "gloves", "shoes"]);
    const mode = opts.ppe_violations_only ? "without" : "both";
    rules = {};
    Object.keys(defaults).forEach(k => {
      rules[k] = oldSet.has(k) ? mode : "off";
    });
  }
  document.querySelectorAll('select[data-ppe-rule]').forEach(sel => {
    const k = sel.dataset.ppeRule;
    sel.value = rules[k] || defaults[k] || "off";
  });
}

async function saveConfidence() {
  const pct = parseInt(document.getElementById('confSlider').value, 10);
  const wpct = parseInt(document.getElementById('worldConfSlider').value, 10);
  await fetch('/api/settings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      confidence_threshold: pct / 100.0,
      world_confidence: wpct / 100.0
    })
  });
  refreshState();
}

async function saveCamera() {
  const id = document.getElementById('editCamId').value;
  const name = document.getElementById('camName').value;
  const rtsp_url = document.getElementById('camUrl').value;
  const ai_modules = getSelectedAiModules();
  const ppeOpts = getSelectedPpeOptions();
  const objOpts = getSelectedObjectOptions();
  const cntOpts = getSelectedCountOptions();
  const trfOpts = getSelectedTrafficOptions();
  const prkOpts = getSelectedParkingOptions();
  const intOpts = getSelectedIntrusionOptions();
  const ioOpts = getSelectedInOutOptions();
  const combinedOpts = Object.assign({}, ppeOpts, objOpts, cntOpts, trfOpts, prkOpts, intOpts, ioOpts);
  if (!rtsp_url.trim()) return alert("Please enter an RTSP URL");

  if (id) {
    const existing = currentCameras.find(c => c.id === id);
    const mergedOpts = Object.assign({}, existing?.ai_options || {}, combinedOpts);
    await fetch(`/api/cameras/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name,
        rtsp_url,
        enabled: existing ? existing.enabled : true,
        ai_modules,
        ai_options: mergedOpts
      })
    });
  } else {
    await fetch('/api/cameras', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, rtsp_url, enabled: true, ai_modules, ai_options: combinedOpts })
    });
  }
  resetCamForm();
  refreshState();
}

function startEditCamera(id) {
  const cam = currentCameras.find(c => c.id === id);
  if (!cam) return;
  document.getElementById('editCamId').value = cam.id;
  document.getElementById('camName').value = cam.name;
  document.getElementById('camUrl').value = cam.rtsp_url;
  setSelectedAiModules(cam.ai_modules || ["anpr"]);
  setSelectedPpeOptions(cam.ai_options || {});
  setSelectedObjectOptions(cam.ai_options || {});
  setSelectedCountOptions(cam.ai_options || {});
  setSelectedTrafficOptions(cam.ai_options || {});
  setSelectedParkingOptions(cam.ai_options || {});
  setSelectedIntrusionOptions(cam.ai_options || {});
  setSelectedInOutOptions(cam.ai_options || {});
  document.getElementById('saveCamBtn').innerText = "Update Camera";
  document.getElementById('cancelEditBtn').style.display = "inline-block";
}

function resetCamForm() {
  document.getElementById('editCamId').value = "";
  document.getElementById('camName').value = "";
  document.getElementById('camUrl').value = "";
  setSelectedAiModules(["anpr"]);
  setSelectedPpeOptions({});
  setSelectedObjectOptions({});
  setSelectedCountOptions({});
  setSelectedTrafficOptions({});
  setSelectedParkingOptions({});
  setSelectedIntrusionOptions({});
  setSelectedInOutOptions({});
  document.getElementById('saveCamBtn').innerText = "+ Add URL Source";
  document.getElementById('cancelEditBtn').style.display = "none";
}

async function uploadVideoSource() {
  const fileInput = document.getElementById('videoFileInput');
  if (!fileInput || !fileInput.files.length) {
    return alert("Please select a video file (.mp4, .avi, .mkv, .mov) first.");
  }
  const btn = document.getElementById('uploadVideoBtn');
  const origText = btn.innerText;
  btn.disabled = true;
  btn.innerText = "Uploading...";

  try {
    const name = document.getElementById('camName').value.trim();
    const ai_modules = getSelectedAiModules();
    const combinedOpts = Object.assign({}, getSelectedPpeOptions(), getSelectedObjectOptions(), getSelectedCountOptions(), getSelectedTrafficOptions(), getSelectedParkingOptions(), getSelectedIntrusionOptions(), getSelectedInOutOptions());

    const fd = new FormData();
    fd.append('name', name);
    fd.append('ai_modules', JSON.stringify(ai_modules));
    fd.append('ai_options', JSON.stringify(combinedOpts));
    fd.append('file', fileInput.files[0]);

    const res = await fetch('/api/cameras/upload_video', { method: 'POST', body: fd });
    if (!res.ok) {
      const err = await res.json();
      return alert(err.detail || "Video upload failed");
    }
    fileInput.value = "";
    resetCamForm();
    refreshState();
  } finally {
    btn.disabled = false;
    btn.innerText = origText;
  }
}

async function toggleCamera(id) {
  await fetch(`/api/cameras/${id}/toggle`, { method: 'POST' });
  if (focusedCamId === id) focusedCamId = null;
  refreshState();
}

async function deleteCamera(id) {
  await fetch(`/api/cameras/${id}`, { method: 'DELETE' });
  if (focusedCamId === id) focusedCamId = null;
  refreshState();
}

async function clearPlates() {
  await fetch('/api/detections/clear', { method: 'POST' });
  lastFeedSignature = "";
  refreshState();
}

function renderVideoGrid(cameras) {
  const enabledCams = cameras.filter(c => c.enabled !== false);
  const visibleCams = focusedCamId ? enabledCams.filter(c => c.id === focusedCamId) : enabledCams;

  document.getElementById('camCountBadge').innerText = `${enabledCams.length} Live Stream${enabledCams.length === 1 ? '' : 's'}`;

  const sig = JSON.stringify(visibleCams.map(c => ({ id: c.id, name: c.name, url: c.rtsp_url, rois: c.rois, ai: c.ai_modules })))
            + "|" + (focusedCamId || "") + "|" + (editingRoiCamId || "");
  if (sig === lastGridSignature) return;
  lastGridSignature = sig;

  const grid = document.getElementById('videoGrid');
  grid.className = visibleCams.length <= 1 ? 'video-grid single-focus' : 'video-grid';

  if (!visibleCams.length) {
    grid.innerHTML = `<div class="panel" style="text-align:center; color:#8b949e;">No active RTSP streams enabled. Add or enable a camera below.</div>`;
    return;
  }

  grid.innerHTML = visibleCams.map(c => {
    const isDrawing = editingRoiCamId === c.id;
    const rois = c.rois || [];
    const aiPills = (c.ai_modules || ["anpr"]).map(m => `<span class="ai-pill ${m}">${m}</span>`).join(' ');
    return `
      <div class="cam-tile">
        <div class="cam-tile-header">
          <span class="cam-tile-title">${c.name} ${aiPills}</span>
          <div style="display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
            ${isDrawing ? `
              <input type="text" id="roiName-${c.id}" placeholder="Zone Name (e.g. Lane ${rois.length + 1})" style="width:135px; padding:3px 7px;" />
              <select id="roiRole-${c.id}" style="background:#0d1117; color:#e5e7eb; border:1px solid #30363d; border-radius:5px; padding:3px 6px; font-size:11px;">
                <option value="normal">Standard ROI</option>
                <option value="in">IN Lane</option>
                <option value="out">OUT Lane</option>
              </select>
              <button onclick="saveNewRoi('${c.id}')" style="padding:4px 8px;">Save Polygon</button>
              <button class="sec" onclick="undoRoiPoint()" style="padding:4px 8px;">Undo</button>
              <button class="sec" onclick="cancelRoiEdit()" style="padding:4px 8px;">Cancel</button>
            ` : `
              <button class="roi" onclick="startAddRoi('${c.id}')" style="padding:4px 8px;">+ Add Polygon ROI</button>
              ${rois.length ? `<button class="danger" onclick="clearAllRois('${c.id}')" style="padding:4px 8px;">Clear All ROIs</button>` : ''}
              ${focusedCamId
                ? `<button class="sec" style="padding:4px 8px;" onclick="setFocusCam(null)">Grid View</button>`
                : `<button class="sec" style="padding:4px 8px;" onclick="setFocusCam('${c.id}')">Expand</button>`}
            `}
          </div>
        </div>
        <div class="video-stage">
          <img src="/video_feed/${c.id}?t=${Date.now()}" alt="${c.name}" />
          <canvas id="canvas-${c.id}" class="roi-canvas ${isDrawing ? 'drawing' : ''}" onclick="onCanvasClick(event, '${c.id}')"></canvas>
          <div class="roi-hint" style="display:${isDrawing ? 'block' : 'none'};">Click 3 or more points around your zone on the video, enter a zone name, and click Save Polygon.</div>
        </div>
        <div class="roi-chips">
          ${rois.length
            ? rois.map(r => {
                const role = (r.role || 'normal').toLowerCase();
                const roleCls = role === 'in' ? 'in-role' : (role === 'out' ? 'out-role' : '');
                const roleTag = (role === 'in' || role === 'out') ? `[${role.toUpperCase()}] ` : '';
                return `<span class="roi-chip ${roleCls}">${roleTag}${r.name} <span class="x" title="Delete Zone" onclick="deleteSingleRoi('${c.id}', '${r.id}')">×</span></span>`;
              }).join('')
            : `<span style="font-size:11px; color:#6e7681;">Mode: Full Frame Detection (click "+ Add Polygon ROI" to restrict detection zone)</span>`}
        </div>
        ${(c.ai_modules || []).includes("in_out") ? `<div class="live-count-bar" id="inOutBar-${c.id}" style="color:#00e599;">IN: P:0 V:0 • OUT: P:0 V:0</div>` : ''}
        <div class="playback-bar" id="playbackBar-${c.id}">
          <button class="sec" onclick="playbackCmd('${c.id}', 'step', -10)">⏮ -10s</button>
          <button class="roi" id="pbToggle-${c.id}" onclick="playbackCmd('${c.id}', 'toggle', 0)">⏸ Pause</button>
          <button class="sec" onclick="playbackCmd('${c.id}', 'step', 10)">⏭ +10s</button>
          <input type="range" id="pbSeek-${c.id}" min="0" max="100" step="0.5" value="0"
            onmousedown="scrubbingCamId='${c.id}'"
            ontouchstart="scrubbingCamId='${c.id}'"
            oninput="updateSeekLabel('${c.id}', this.value)"
            onchange="seekVideoTo('${c.id}', this.value)" />
          <span class="playback-time" id="pbTime-${c.id}">00:00 / 00:00</span>
        </div>
        ${(c.ai_modules || []).includes("count") ? `<div class="live-count-bar" id="countBar-${c.id}">Live Count: People: 0 • Vehicles: 0</div>` : ''}
      </div>
    `;
  }).join('');

  if (editingRoiCamId) {
    setTimeout(redrawActiveCanvas, 50);
  }
}

function renderFeed() {
  filteredDetections = activeFeedFilter === "all"
    ? currentDetections
    : currentDetections.filter(d => (d.ai_type || "anpr") === activeFeedFilter);

  const feedSig = activeFeedFilter + "|" + JSON.stringify(filteredDetections.map(d => d.plate_url));
  if (feedSig === lastFeedSignature) return;
  lastFeedSignature = feedSig;

  const feedContainer = document.getElementById('plateFeed');
  if (!filteredDetections.length) {
    feedContainer.innerHTML = `<div style="color:#8b949e; font-size:13px;">Waiting for AI detections...</div>`;
    return;
  }

  feedContainer.innerHTML = filteredDetections.map((d, idx) => {
    const aiType = (d.ai_type || "anpr").toLowerCase();
    const isViolation = d.alert_level === "violation";
    return `
      <div class="plate-card ${isViolation ? 'violation' : ''}">
        <div class="dual-thumbs">
          <div class="thumb-wrap" onclick="openInspectModal(${idx})" title="Click to zoom & watch live annotated video clip">
            <img src="${d.vehicle_url}" alt="Context" />
            <span class="thumb-tag">Context</span>
          </div>
          <div class="thumb-wrap" onclick="openInspectModal(${idx})" title="Click to zoom & watch live annotated video clip">
            <img src="${d.plate_url}" alt="${d.text}" />
            <span class="thumb-tag">Crop • 🎬 Clip</span>
          </div>
        </div>
        <div class="card-footer">
          <div>
            <span class="ai-pill ${aiType}">${aiType.toUpperCase()}</span>
            <div class="plate-num ${isViolation ? 'violation' : ''}">${d.text}</div>
          </div>
          <div style="text-align:right;">
            <div><span class="cam-badge">${d.camera}</span> <span class="zone-badge">${d.zone || 'Full'}</span></div>
            <div class="plate-sub">Conf: <strong>${d.conf}%</strong> • ${d.time}</div>
            <div style="margin-top:4px; display:flex; gap:8px; justify-content:flex-end; font-size:11px;">
              <a href="${d.vehicle_url}?download=1" download style="color:#58a6ff; text-decoration:none;">⬇ Pic</a>
              ${d.video_url ? `<a href="${d.video_url}?download=1" download style="color:#00e599; text-decoration:none;">⬇ Clip</a>` : ''}
            </div>
          </div>
        </div>
      </div>
    `;
  }).join('');
}

async function refreshState() {
  try {
    const res = await fetch('/api/state');
    const data = await res.json();
    const cfg = data.config;
    currentCameras = cfg.cameras || [];
    currentDetections = data.detections || [];

    renderVideoGrid(currentCameras);

    const liveCounts = data.live_counts || {};
    const inOutCounts = data.in_out_counts || {};
    const playbackMap = data.playback || {};
    currentCameras.forEach(c => {
      const ioBar = document.getElementById(`inOutBar-${c.id}`);
      if (ioBar) {
        const ioc = inOutCounts[c.id] || {};
        ioBar.innerHTML = `
          <span style="color:#00e599;">IN: <strong>P:${ioc.in_people || 0}</strong> | <strong>V:${ioc.in_vehicles || 0}</strong></span>
          <span style="color:#ffa657;">OUT: <strong>P:${ioc.out_people || 0}</strong> | <strong>V:${ioc.out_vehicles || 0}</strong></span>
          <span style="color:#58a6ff;">NET: P:${ioc.net_people || 0} | V:${ioc.net_vehicles || 0}</span>
          <button class="sec" style="padding:2px 8px; font-size:10px; margin-left:auto;" onclick="resetInOut('${c.id}')">Reset IN/OUT</button>
        `;
      }
      const bar = document.getElementById(`countBar-${c.id}`);
      if (bar) {
        const lc = liveCounts[c.id] || {};
        bar.innerHTML = `
          <span>People: <strong style="color:#58a6ff;">${lc.people || 0}</strong></span>
          <span>Vehicles: <strong style="color:#00e599;">${lc.vehicles || 0}</strong></span>
          <span style="color:#8b949e; font-weight:400;">(Cars: ${lc.cars || 0} • Bikes: ${lc.bikes || 0} • Scooty: ${lc.scooties || 0} • Auto: ${lc.autos || 0} • E-Rick: ${lc.e_rickshaws || 0} • Bus: ${lc.buses || 0} • Truck: ${lc.trucks || 0} • Bicycle: ${lc.bicycles || 0})</span>
        `;
      }
      const pbBar = document.getElementById(`playbackBar-${c.id}`);
      const pb = playbackMap[c.id];
      if (pbBar && pb && pb.is_vod) {
        pbBar.classList.add('visible');
        const toggleBtn = document.getElementById(`pbToggle-${c.id}`);
        if (toggleBtn) toggleBtn.innerText = pb.paused ? '▶ Play' : '⏸ Pause';
        const slider = document.getElementById(`pbSeek-${c.id}`);
        const timeEl = document.getElementById(`pbTime-${c.id}`);
        if (slider && pb.duration > 0) {
          slider.max = pb.duration;
          if (scrubbingCamId !== c.id) {
            slider.value = pb.position;
            if (timeEl) timeEl.innerText = `${fmtTime(pb.position)} / ${fmtTime(pb.duration)}`;
          }
        }
      } else if (pbBar) {
        pbBar.classList.remove('visible');
      }
    });

    if (!sliderDirty) {
      const pct = Math.round((cfg.confidence_threshold || 0.75) * 100);
      document.getElementById('confSlider').value = pct;
      document.getElementById('confVal').innerText = pct + '%';

      const wpct = Math.round((cfg.world_confidence || 0.25) * 100);
      document.getElementById('worldConfSlider').value = wpct;
      document.getElementById('worldConfVal').innerText = wpct + '%';
    }

    const camContainer = document.getElementById('cameraList');
    camContainer.innerHTML = currentCameras.map(c => {
      const isEnabled = c.enabled !== false;
      const roiCount = (c.rois || []).length;
      const aiBadges = (c.ai_modules || ["anpr"]).map(m => `<span class="ai-pill ${m}">${m}</span>`).join('');
      const ppeRules = c.ai_options?.ppe_rules;
      const activePpe = ppeRules
        ? Object.entries(ppeRules).filter(([, v]) => v !== 'off').map(([k, v]) => `${k}:${v}`)
        : (c.ai_options?.ppe_classes || []);
      const ppeList = (c.ai_modules || []).includes("ppe") && activePpe.length
        ? `<span style="color:#ff7b72;font-size:11px;">[${activePpe.join(', ')}]</span>`
        : '';
      return `
        <div class="cam-item ${isEnabled ? 'enabled' : 'disabled'}">
          <div class="cam-meta">
            <div class="cam-name">
              <span>${c.name}</span>
              ${aiBadges} ${ppeList}
              ${isEnabled ? '<span style="color:#00e599;font-size:11px;">● LIVE</span>' : '<span style="color:#8b949e;font-size:11px;">○ PAUSED</span>'}
              ${roiCount ? `<span style="color:#ffd700;font-size:11px;"> • ${roiCount} ROI${roiCount > 1 ? 's' : ''}</span>` : ''}
            </div>
            <div class="cam-url">${c.rtsp_url}</div>
          </div>
          <div style="display:flex; gap:6px; flex-shrink:0;">
            <button class="${isEnabled ? 'warn' : ''}" onclick="toggleCamera('${c.id}')">${isEnabled ? 'Pause' : 'Start'}</button>
            <button class="sec" onclick="startEditCamera('${c.id}')">Edit</button>
            <button class="danger" onclick="deleteCamera('${c.id}')">Del</button>
          </div>
        </div>
      `;
    }).join('');

    renderFeed();
  } catch (e) {
    console.error(e);
  }
}

function fmtTime(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

function updateSeekLabel(camId, val) {
  const slider = document.getElementById(`pbSeek-${camId}`);
  const timeEl = document.getElementById(`pbTime-${camId}`);
  if (timeEl && slider) {
    timeEl.innerText = `${fmtTime(val)} / ${fmtTime(slider.max)}`;
  }
}

async function seekVideoTo(camId, val) {
  await playbackCmd(camId, 'seek', parseFloat(val));
  scrubbingCamId = null;
}

async function playbackCmd(camId, action, value) {
  await fetch(`/api/cameras/${camId}/playback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, value })
  });
  refreshState();
}

async function resetInOut(camId) {
  await fetch(`/api/cameras/${camId}/reset_in_out`, { method: 'POST' });
  refreshState();
}

setInterval(refreshState, 1200);
refreshState();
loadFaces();
