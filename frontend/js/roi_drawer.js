let editingRoiCamId = null;
let draftRoiPoints = [];

function startAddRoi(camId) {
  editingRoiCamId = camId;
  draftRoiPoints = [];
  lastGridSignature = "";
  refreshState();
}

function cancelRoiEdit() {
  editingRoiCamId = null;
  draftRoiPoints = [];
  lastGridSignature = "";
  refreshState();
}

function undoRoiPoint() {
  draftRoiPoints.pop();
  redrawActiveCanvas();
}

async function saveNewRoi(camId) {
  if (draftRoiPoints.length < 3) {
    return alert("Click at least 3 points on the video to create a polygon.");
  }
  const nameInput = document.getElementById(`roiName-${camId}`);
  const zoneName = nameInput ? nameInput.value.trim() : "";
  const roleSelect = document.getElementById(`roiRole-${camId}`);
  const role = roleSelect ? roleSelect.value : "normal";

  await fetch(`/api/cameras/${camId}/rois`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: zoneName, role, points: draftRoiPoints })
  });
  editingRoiCamId = null;
  draftRoiPoints = [];
  lastGridSignature = "";
  refreshState();
}

async function deleteSingleRoi(camId, roiId) {
  await fetch(`/api/cameras/${camId}/rois/${roiId}`, { method: 'DELETE' });
  lastGridSignature = "";
  refreshState();
}

async function clearAllRois(camId) {
  await fetch(`/api/cameras/${camId}/rois`, { method: 'DELETE' });
  if (editingRoiCamId === camId) {
    editingRoiCamId = null;
    draftRoiPoints = [];
  }
  lastGridSignature = "";
  refreshState();
}

function onCanvasClick(event, camId) {
  if (editingRoiCamId !== camId) return;
  const canvas = event.target;
  const rect = canvas.getBoundingClientRect();
  const nx = (event.clientX - rect.left) / rect.width;
  const ny = (event.clientY - rect.top) / rect.height;
  draftRoiPoints.push([Math.max(0, Math.min(1, nx)), Math.max(0, Math.min(1, ny))]);
  redrawActiveCanvas();
}

function redrawActiveCanvas() {
  if (!editingRoiCamId) return;
  const canvas = document.getElementById(`canvas-${editingRoiCamId}`);
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  canvas.width = rect.width || 640;
  canvas.height = rect.height || 360;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  if (!draftRoiPoints.length) return;

  ctx.beginPath();
  draftRoiPoints.forEach((pt, idx) => {
    const px = pt[0] * canvas.width;
    const py = pt[1] * canvas.height;
    if (idx === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  if (draftRoiPoints.length >= 3) {
    ctx.closePath();
    ctx.fillStyle = "rgba(0, 229, 153, 0.25)";
    ctx.fill();
  }
  ctx.strokeStyle = "#ffd700";
  ctx.lineWidth = 2.5;
  ctx.stroke();

  draftRoiPoints.forEach((pt, idx) => {
    const px = pt[0] * canvas.width;
    const py = pt[1] * canvas.height;
    ctx.beginPath();
    ctx.arc(px, py, 5, 0, Math.PI * 2);
    ctx.fillStyle = idx === 0 ? "#00e599" : "#ffd700";
    ctx.fill();
    ctx.strokeStyle = "#000";
    ctx.lineWidth = 1.5;
    ctx.stroke();
  });
}

window.addEventListener('resize', redrawActiveCanvas);
