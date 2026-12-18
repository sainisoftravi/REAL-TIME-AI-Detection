const zoomStates = {
  vpVehicle: { scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0 },
  vpPlate:   { scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0 }
};

function applyZoomTransform(vpId) {
  const st = zoomStates[vpId];
  const vp = document.getElementById(vpId);
  if (!vp) return;
  const img = vp.querySelector('img');
  if (img) {
    img.style.transform = `translate(${st.x}px, ${st.y}px) scale(${st.scale})`;
  }
  const maxScale = Math.max(zoomStates.vpVehicle.scale, zoomStates.vpPlate.scale);
  document.getElementById('zoomLevelLabel').innerText = `${Math.round(maxScale * 100)}%`;
}

function stepZoom(delta) {
  ['vpVehicle', 'vpPlate'].forEach(vpId => {
    const st = zoomStates[vpId];
    st.scale = Math.max(1.0, Math.min(6.0, +(st.scale + delta).toFixed(2)));
    if (st.scale === 1.0) { st.x = 0; st.y = 0; }
    applyZoomTransform(vpId);
  });
}

function resetZoom() {
  ['vpVehicle', 'vpPlate'].forEach(vpId => {
    zoomStates[vpId] = { scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0 };
    applyZoomTransform(vpId);
  });
}

function initZoomViewport(vpId) {
  const vp = document.getElementById(vpId);
  vp.addEventListener('wheel', (e) => {
    e.preventDefault();
    const st = zoomStates[vpId];
    const delta = e.deltaY < 0 ? 0.35 : -0.35;
    st.scale = Math.max(1.0, Math.min(6.0, +(st.scale + delta).toFixed(2)));
    if (st.scale === 1.0) { st.x = 0; st.y = 0; }
    applyZoomTransform(vpId);
  }, { passive: false });

  vp.addEventListener('mousedown', (e) => {
    const st = zoomStates[vpId];
    if (st.scale <= 1.0) return;
    st.dragging = true;
    st.startX = e.clientX - st.x;
    st.startY = e.clientY - st.y;
  });

  window.addEventListener('mousemove', (e) => {
    const st = zoomStates[vpId];
    if (!st.dragging) return;
    st.x = e.clientX - st.startX;
    st.y = e.clientY - st.startY;
    applyZoomTransform(vpId);
  });

  window.addEventListener('mouseup', () => {
    zoomStates[vpId].dragging = false;
  });
}

initZoomViewport('vpVehicle');
initZoomViewport('vpPlate');
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeInspectModal(); });

function openInspectModal(idx) {
  const item = filteredDetections[idx];
  if (!item) return;
  resetZoom();
  document.getElementById('modalPlateText').innerText = `[${(item.ai_type || 'ANPR').toUpperCase()}] ${item.text}`;
  document.getElementById('modalMeta').innerText = `${item.camera} • ${item.zone} • Conf: ${item.conf}% • ${item.time}`;
  document.getElementById('modalVehicleImg').src = item.vehicle_url;
  document.getElementById('modalPlateImg').src = item.plate_url;

  const vDl = document.getElementById('modalVehicleDownload');
  const pDl = document.getElementById('modalPlateDownload');
  if (vDl && item.vehicle_url) vDl.href = `${item.vehicle_url}?download=1`;
  if (pDl && item.plate_url) pDl.href = `${item.plate_url}?download=1`;

  const vid = document.getElementById('modalVideoPlayer');
  const dl = document.getElementById('modalVideoDownload');
  if (item.video_url) {
    vid.src = item.video_url;
    dl.href = `${item.video_url}?download=1`;
    vid.load();
  }
  document.getElementById('inspectModal').classList.add('open');
}

function closeInspectModal() {
  const vid = document.getElementById('modalVideoPlayer');
  vid.pause();
  vid.removeAttribute('src');
  document.getElementById('inspectModal').classList.remove('open');
}
