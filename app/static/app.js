let state = {
  folders: { brutos: [], referencia: [], exportacao: [] },
  vozes: [],
  jobs: [],
};

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.add("hidden"), 3500);
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function populateSelects() {
  const brutosVideos = state.folders.brutos.filter(
    (f) => f.kind === "video" || f.kind === "audio"
  );

  for (const id of ["prod-video", "leg-video"]) {
    const sel = document.getElementById(id);
    const prev = sel.value;
    if (brutosVideos.length === 0) {
      sel.innerHTML = `<option value="">(Envie um vídeo para "videos brutos/" primeiro)</option>`;
    } else {
      sel.innerHTML = brutosVideos
        .map((f) => `<option value="${escapeHtml(f.name)}">${escapeHtml(f.name)} (${formatBytes(f.size)})</option>`)
        .join("");
      if (prev && brutosVideos.some((f) => f.name === prev)) {
        sel.value = prev;
      }
    }
  }

  for (const id of ["prod-voz", "voz-select"]) {
    const sel = document.getElementById(id);
    if (sel.options.length === 0 && state.vozes.length > 0) {
      sel.innerHTML = state.vozes
        .map((v) => `<option value="${escapeHtml(v.id)}">${escapeHtml(v.label)}</option>`)
        .join("");
    }
  }
}

function previewMedia(url, name, kind) {
  const box = document.getElementById("preview-box");
  document.getElementById("preview-title").textContent = name;

  if (kind === "video") {
    box.innerHTML = `<video src="${url}" controls autoplay></video>`;
  } else if (kind === "audio") {
    box.innerHTML = `<audio src="${url}" controls autoplay></audio>`;
  } else if (kind === "image") {
    box.innerHTML = `<img src="${url}" alt="${escapeHtml(name)}" />`;
  } else {
    fetch(url)
      .then((r) => r.text())
      .then((txt) => {
        box.innerHTML = `<pre class="job-logs" style="width:100%;max-height:320px;">${escapeHtml(txt)}</pre>`;
      });
  }
}

function renderFolder(folderKey) {
  const container = document.getElementById(`list-${folderKey}`);
  const files = state.folders[folderKey] || [];
  if (folderKey === "exportacao") {
    document.getElementById("count-exportacao").textContent = `${files.length} arquivo(s)`;
  }

  if (files.length === 0) {
    container.innerHTML = `<div class="empty-msg">Nenhum arquivo nesta pasta.</div>`;
    return;
  }

  container.innerHTML = files
    .map(
      (f) => `
      <div class="file-item">
        <div class="file-info">
          <div class="file-name" title="${escapeHtml(f.name)}">${escapeHtml(f.name)}</div>
          <div class="file-meta">${formatBytes(f.size)} · ${escapeHtml(f.modified)}</div>
        </div>
        <div class="file-actions">
          <button class="btn btn-sm btn-secondary" onclick="previewMedia('${f.url}', '${escapeHtml(f.name)}', '${f.kind}')">Ver</button>
          <a class="btn btn-sm btn-ghost" href="${f.url}" download="${escapeHtml(f.name)}">Baixar</a>
          <button class="btn btn-sm btn-danger" onclick="deleteFile('${folderKey}', '${escapeHtml(f.name)}')">×</button>
        </div>
      </div>`
    )
    .join("");
}

function renderJobs() {
  const container = document.getElementById("jobs-list");
  const jobs = state.jobs || [];
  document.getElementById("jobs-count").textContent = `${jobs.length} tarefa(s)`;

  const running = jobs.filter((j) => j.status === "running" || j.status === "queued").length;
  const pill = document.getElementById("live-status");
  if (running > 0) {
    pill.textContent = `${running} tarefa(s) em andamento...`;
    pill.className = "pill pill-running";
  } else {
    pill.textContent = "Pronto";
    pill.className = "pill pill-idle";
  }

  if (jobs.length === 0) {
    container.innerHTML = `<div class="empty-msg">Nenhuma tarefa executada ainda.</div>`;
    return;
  }

  const labels = {
    queued: "Na fila",
    running: "Processando",
    done: "Concluído",
    error: "Erro",
  };

  container.innerHTML = jobs
    .map((j) => {
      const outputsHtml = (j.outputs || [])
        .map(
          (o) =>
            `<button class="btn btn-sm btn-secondary" onclick="previewMedia('${o.url}', '${escapeHtml(o.name)}', '${o.kind}')">▶ ${escapeHtml(o.name)}</button>`
        )
        .join("");

      const duration = j.duration_sec != null ? ` · ${j.duration_sec}s` : "";
      const logText = (j.logs || []).slice(-18).join("\n") || "Iniciando...";

      return `
      <div class="job-card">
        <div class="job-head">
          <div class="job-title">${escapeHtml(j.title)} <span class="muted">(${j.created_at}${duration})</span></div>
          <span class="badge badge-${j.status}">${labels[j.status] || j.status}</span>
        </div>
        <pre class="job-logs">${escapeHtml(logText)}</pre>
        ${outputsHtml ? `<div class="job-outputs">${outputsHtml}</div>` : ""}
      </div>`;
    })
    .join("");
}

async function refreshAll() {
  try {
    const res = await fetch("/api/overview");
    if (!res.ok) return;
    state = await res.json();
    populateSelects();
    renderFolder("brutos");
    renderFolder("referencia");
    renderFolder("exportacao");
    renderJobs();
  } catch (err) {
    console.error("Erro ao atualizar:", err);
  }
}

async function uploadFiles(folder, fileList) {
  if (!fileList || fileList.length === 0) return;
  const formData = new FormData();
  for (const file of fileList) {
    formData.append("files", file);
  }
  showToast(`Enviando ${fileList.length} arquivo(s)...`);
  const res = await fetch(`/api/files/${folder}`, { method: "POST", body: formData });
  if (res.ok) {
    showToast("Upload concluído!");
    await refreshAll();
  } else {
    showToast("Erro ao enviar arquivo.");
  }
}

async function deleteFile(folder, name) {
  if (!confirm(`Excluir "${name}"?`)) return;
  const res = await fetch(`/api/files/${folder}/${encodeURIComponent(name)}`, { method: "DELETE" });
  if (res.ok) {
    showToast(`"${name}" excluído.`);
    await refreshAll();
  }
}

// Alternar abas
document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`form-${btn.dataset.tab}`).classList.add("active");
  });
});

// Enviar formulário: Produzir Vídeo
document.getElementById("form-produzir").addEventListener("submit", async (e) => {
  e.preventDefault();
  const video = document.getElementById("prod-video").value;
  if (!video) {
    showToast("Envie um vídeo para 'videos brutos/' primeiro.");
    return;
  }
  const payload = {
    video,
    nome: document.getElementById("prod-nome").value.trim() || null,
    texto: document.getElementById("prod-texto").value.trim() || null,
    voz: document.getElementById("prod-voz").value,
    velocidade: document.getElementById("prod-velocidade").value.trim() || "+0%",
    modelo: document.getElementById("prod-modelo").value,
    estilo: document.getElementById("prod-estilo").value,
    formato: document.getElementById("prod-formato").value,
    manter_audio_original: document.getElementById("prod-manter-audio").checked,
  };
  const res = await fetch("/api/jobs/produzir", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    showToast("Produção iniciada! Acompanhe os logs ao lado.");
    await refreshAll();
  } else {
    const err = await res.json();
    showToast(err.detail || "Erro ao iniciar produção.");
  }
});

// Enviar formulário: Gerar Voz
document.getElementById("form-voz").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    nome: document.getElementById("voz-nome").value.trim() || "narracao",
    texto: document.getElementById("voz-texto").value.trim(),
    voz: document.getElementById("voz-select").value,
    velocidade: document.getElementById("voz-velocidade").value.trim() || "+0%",
  };
  const res = await fetch("/api/jobs/voz", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    showToast("Geração de voz iniciada!");
    await refreshAll();
  } else {
    const err = await res.json();
    showToast(err.detail || "Erro ao gerar voz.");
  }
});

// Enviar formulário: Legendar
document.getElementById("form-legendar").addEventListener("submit", async (e) => {
  e.preventDefault();
  const video = document.getElementById("leg-video").value;
  if (!video) {
    showToast("Envie um vídeo para 'videos brutos/' primeiro.");
    return;
  }
  const payload = {
    video,
    modelo: document.getElementById("leg-modelo").value,
    estilo: document.getElementById("leg-estilo").value,
    formato: document.getElementById("leg-formato").value,
    queimar: document.getElementById("leg-queimar").checked,
  };
  const res = await fetch("/api/jobs/legendar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    showToast("Transcrição Whisper iniciada!");
    await refreshAll();
  } else {
    const err = await res.json();
    showToast(err.detail || "Erro ao legendar.");
  }
});

refreshAll();
setInterval(refreshAll, 2500);
