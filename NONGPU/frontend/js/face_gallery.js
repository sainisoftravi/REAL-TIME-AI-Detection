async function loadFaces() {
  try {
    const res = await fetch('/api/faces');
    if (!res.ok) return;
    const data = await res.json();
    const container = document.getElementById('faceGalleryList');
    if (!data.faces || !data.faces.length) {
      container.innerHTML = `<span style="font-size:12px; color:#8b949e;">No faces enrolled yet.</span>`;
      return;
    }
    container.innerHTML = data.faces.map(f => `
      <div class="face-chip">
        <img src="${f.image_url}" alt="${f.name}" />
        <div>
          <div style="font-size:12px; font-weight:600;">${f.name}</div>
          <button class="danger" style="padding:2px 6px; font-size:10px; margin-top:2px;" onclick="deleteFace('${f.id}')">Remove</button>
        </div>
      </div>
    `).join('');
  } catch (e) {
    console.error(e);
  }
}

async function enrollFace() {
  const name = document.getElementById('faceName').value.trim();
  const fileInput = document.getElementById('faceFile');
  if (!name) return alert("Enter person's name");
  if (!fileInput.files.length) return alert("Select a face photo");

  const fd = new FormData();
  fd.append('name', name);
  fd.append('file', fileInput.files[0]);

  const res = await fetch('/api/faces', { method: 'POST', body: fd });
  if (!res.ok) {
    const err = await res.json();
    return alert(err.detail || "Failed to enroll face");
  }
  document.getElementById('faceName').value = "";
  fileInput.value = "";
  loadFaces();
}

async function deleteFace(faceId) {
  await fetch(`/api/faces/${faceId}`, { method: 'DELETE' });
  loadFaces();
}
