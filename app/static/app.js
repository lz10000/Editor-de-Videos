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

  populateTimelineSelects();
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
          ${f.kind === "video" && (folderKey === "brutos" || folderKey === "exportacao") ? `<button class="btn btn-sm btn-primary" onclick="loadVideoIntoTimeline('${folderKey}', '${escapeHtml(f.name)}')">Timeline</button>` : ""}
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

/* ===== Timeline & Ferramentas de Corte ===== */
const tlState = {
  folder: null,
  videoName: null,
  duration: 0,
  width: 0,
  height: 0,
  hasAudio: true,
  segments: [], // [{ id, start, end, speed }]
  selectedId: null,
  currentTime: 0,
};

let tlNextId = 1;
const TRACK_LABEL_WIDTH = 96;

function fmtTime(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const mins = Math.floor(s / 60);
  const rem = (s % 60).toFixed(1).padStart(4, "0");
  return `${String(mins).padStart(2, "0")}:${rem}`;
}

function populateTimelineSelects() {
  const srcSel = document.getElementById("tl-source-select");
  if (!srcSel) return;
  const prevSrc = srcSel.value;
  const allVideos = [
    ...(state.folders.brutos || []).filter((f) => f.kind === "video").map((f) => ({ ...f, folder: "brutos", tag: "Bruto" })),
    ...(state.folders.exportacao || []).filter((f) => f.kind === "video").map((f) => ({ ...f, folder: "exportacao", tag: "Export" })),
  ];
  if (allVideos.length === 0) {
    srcSel.innerHTML = `<option value="">(Envie um vídeo primeiro)</option>`;
  } else {
    srcSel.innerHTML = allVideos
      .map((f) => `<option value="${f.folder}::${escapeHtml(f.name)}">[${f.tag}] ${escapeHtml(f.name)}</option>`)
      .join("");
    if (prevSrc && allVideos.some((f) => `${f.folder}::${f.name}` === prevSrc)) {
      srcSel.value = prevSrc;
    }
  }

  const audioSel = document.getElementById("tl-audio-extra");
  const prevAudio = audioSel.value;
  const allAudios = [
    ...(state.folders.exportacao || []).filter((f) => f.kind === "audio").map((f) => ({ ...f, folder: "exportacao" })),
    ...(state.folders.brutos || []).filter((f) => f.kind === "audio").map((f) => ({ ...f, folder: "brutos" })),
  ];
  audioSel.innerHTML =
    `<option value="">Nenhum</option>` +
    allAudios
      .map((f) => `<option value="${f.folder}::${escapeHtml(f.name)}">${escapeHtml(f.name)}</option>`)
      .join("");
  if (prevAudio) audioSel.value = prevAudio;

  const srtSel = document.getElementById("tl-legenda-srt");
  const prevSrt = srtSel.value;
  const allSrts = [
    ...(state.folders.exportacao || []).filter((f) => f.kind === "subtitle").map((f) => ({ ...f, folder: "exportacao" })),
    ...(state.folders.brutos || []).filter((f) => f.kind === "subtitle").map((f) => ({ ...f, folder: "brutos" })),
  ];
  srtSel.innerHTML =
    `<option value="">Nenhuma</option>` +
    allSrts
      .map((f) => `<option value="${f.folder}::${escapeHtml(f.name)}">${escapeHtml(f.name)}</option>`)
      .join("");
  if (prevSrt) srtSel.value = prevSrt;
}

function loadSelectedIntoTimeline() {
  const val = document.getElementById("tl-source-select").value;
  if (!val || !val.includes("::")) {
    showToast("Envie um vídeo para 'videos brutos/' primeiro.");
    return;
  }
  const [folder, name] = val.split("::");
  loadVideoIntoTimeline(folder, name);
}

async function loadVideoIntoTimeline(folder, name) {
  showToast(`Carregando ${name} na timeline...`);
  const res = await fetch(`/api/probe/${folder}/${encodeURIComponent(name)}`);
  if (!res.ok) {
    showToast("Não foi possível inspecionar o vídeo.");
    return;
  }
  const info = await res.json();
  tlState.folder = folder;
  tlState.videoName = name;
  tlState.duration = info.duration || 0;
  tlState.width = info.width || 0;
  tlState.height = info.height || 0;
  tlState.hasAudio = info.has_audio;
  tlState.segments = [{ id: tlNextId++, start: 0, end: tlState.duration, speed: 1.0 }];
  tlState.selectedId = tlState.segments[0].id;
  tlState.currentTime = 0;

  const videoEl = document.getElementById("tl-video");
  videoEl.src = `/api/media/${folder}/${encodeURIComponent(name)}`;
  videoEl.load();

  document.getElementById("tl-info").textContent = `${name} · ${info.width}x${info.height} · ${fmtTime(info.duration)}`;
  document.getElementById("tl-total-time").textContent = fmtTime(info.duration);
  document.getElementById("tl-out-name").value = `${name.replace(/\.[^.]+$/, "")}_editado`;
  document.getElementById("tl-texto-fim").value = Math.min(5, Math.ceil(info.duration));

  const srcSel = document.getElementById("tl-source-select");
  if (srcSel) srcSel.value = `${folder}::${name}`;

  tlSyncInspector();
  tlRenderTracks();
  document.querySelector(".timeline-section").scrollIntoView({ behavior: "smooth", block: "start" });
}

function tlGetCanvasWidth() {
  const scrollEl = document.querySelector(".tl-tracks-scroll");
  const base = Math.max(600, (scrollEl ? scrollEl.clientWidth : 800) - TRACK_LABEL_WIDTH - 12);
  const zoom = Number(document.getElementById("tl-zoom").value) || 1;
  return Math.round(base * zoom);
}

function tlGetSelected() {
  return tlState.segments.find((s) => s.id === tlState.selectedId) || null;
}

function tlSyncInspector() {
  const seg = tlGetSelected();
  const speedSel = document.getElementById("tl-seg-speed");
  if (seg && speedSel) {
    speedSel.value = String(seg.speed);
  }
  const totalOut = tlState.segments.reduce((acc, s) => acc + (s.end - s.start) / (s.speed || 1), 0);
  document.getElementById("tl-out-duration").textContent = `Final: ${totalOut.toFixed(1)}s`;
}

function tlUpdatePlayhead() {
  const laneWidth = tlGetCanvasWidth();
  const ratio = tlState.duration > 0 ? Math.min(1, Math.max(0, tlState.currentTime / tlState.duration)) : 0;
  const playhead = document.getElementById("tl-playhead");
  playhead.style.left = `${TRACK_LABEL_WIDTH + ratio * laneWidth}px`;
  document.getElementById("tl-current-time").textContent = fmtTime(tlState.currentTime);
  tlUpdateOverlayPreview();
}

function tlUpdateOverlayPreview() {
  const box = document.getElementById("tl-overlay-preview");
  const txt = document.getElementById("tl-texto").value.trim();
  const pos = document.getElementById("tl-texto-pos").value;
  const ini = Number(document.getElementById("tl-texto-ini").value) || 0;
  const fim = Number(document.getElementById("tl-texto-fim").value) || 0;
  if (txt && tlState.currentTime >= ini && tlState.currentTime <= fim) {
    box.textContent = txt;
    box.className = `tl-overlay-preview pos-${pos}`;
  } else {
    box.className = "tl-overlay-preview hidden";
  }
}

function tlRenderTracks() {
  const laneWidth = tlGetCanvasWidth();
  const canvas = document.getElementById("tl-tracks-canvas");
  canvas.style.width = `${TRACK_LABEL_WIDTH + laneWidth}px`;

  // Régua
  const ruler = document.getElementById("tl-ruler");
  ruler.innerHTML = "";
  const dur = tlState.duration || 10;
  const step = dur <= 15 ? 1 : dur <= 60 ? 5 : 10;
  for (let t = 0; t <= dur; t += step) {
    const left = (t / dur) * laneWidth;
    const tick = document.createElement("div");
    tick.className = "tl-tick";
    tick.style.left = `${left}px`;
    tick.textContent = fmtTime(t);
    ruler.appendChild(tick);
  }

  // Faixa V1 (Vídeo)
  const vLane = document.getElementById("tl-track-video");
  vLane.innerHTML = "";
  if (tlState.segments.length === 0) {
    vLane.innerHTML = `<div class="muted" style="padding:10px 12px;">Nenhum vídeo carregado.</div>`;
  } else {
    tlState.segments.forEach((seg, idx) => {
      const left = (seg.start / dur) * laneWidth;
      const width = Math.max(24, ((seg.end - seg.start) / dur) * laneWidth);
      const el = document.createElement("div");
      el.className = `tl-clip ${seg.id === tlState.selectedId ? "selected" : ""}`;
      el.style.left = `${left}px`;
      el.style.width = `${width}px`;
      el.innerHTML = `
        <div class="tl-handle tl-handle-left" data-edge="left"></div>
        <span>#${idx + 1} (${seg.start.toFixed(1)}s–${seg.end.toFixed(1)}s · ${seg.speed}x)</span>
        <div class="tl-handle tl-handle-right" data-edge="right"></div>
      `;
      el.addEventListener("mousedown", (e) => {
        tlState.selectedId = seg.id;
        tlSyncInspector();
        const edge = e.target.dataset ? e.target.dataset.edge : null;
        if (edge) {
          e.stopPropagation();
          tlStartTrimDrag(e, seg, edge, laneWidth);
        } else {
          tlRenderTracks();
        }
      });
      vLane.appendChild(el);
    });
  }

  // Faixa A1 (Áudio)
  const aLane = document.getElementById("tl-track-audio");
  aLane.innerHTML = "";
  if (tlState.duration > 0) {
    const audioExtra = document.getElementById("tl-audio-extra").value;
    const label = audioExtra ? `Áudio original + ${audioExtra.split("::")[1]}` : tlState.hasAudio ? "Áudio original do vídeo" : "Sem áudio";
    aLane.innerHTML = `<div class="tl-clip tl-clip-audio" style="left:0px;width:${laneWidth}px;"><span>${escapeHtml(label)}</span></div>`;
  }

  // Faixa T1 (Texto / Legenda)
  const tLane = document.getElementById("tl-track-text");
  tLane.innerHTML = "";
  const txt = document.getElementById("tl-texto").value.trim();
  const srt = document.getElementById("tl-legenda-srt").value;
  if (tlState.duration > 0 && (txt || srt)) {
    const ini = Math.max(0, Math.min(dur, Number(document.getElementById("tl-texto-ini").value) || 0));
    const fim = Math.max(ini + 0.5, Math.min(dur, Number(document.getElementById("tl-texto-fim").value) || dur));
    const left = txt ? (ini / dur) * laneWidth : 0;
    const width = txt ? Math.max(30, ((fim - ini) / dur) * laneWidth) : laneWidth;
    const label = txt ? `Texto: "${txt}"${srt ? " + SRT" : ""}` : `Legenda: ${srt.split("::")[1]}`;
    tLane.innerHTML = `<div class="tl-clip tl-clip-text" style="left:${left}px;width:${width}px;"><span>${escapeHtml(label)}</span></div>`;
  }

  tlSyncInspector();
  tlUpdatePlayhead();
}

function tlStartTrimDrag(downEvent, seg, edge, laneWidth) {
  const startX = downEvent.clientX;
  const origStart = seg.start;
  const origEnd = seg.end;
  const dur = tlState.duration || 1;

  function onMove(ev) {
    const dx = ev.clientX - startX;
    const dt = (dx / laneWidth) * dur;
    if (edge === "left") {
      seg.start = Math.max(0, Math.min(seg.end - 0.2, Number((origStart + dt).toFixed(2))));
      tlSeek(seg.start);
    } else {
      seg.end = Math.min(dur, Math.max(seg.start + 0.2, Number((origEnd + dt).toFixed(2))));
      tlSeek(seg.end);
    }
    tlRenderTracks();
  }

  function onUp() {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
  }

  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

function tlSeek(sec) {
  const v = document.getElementById("tl-video");
  const clamped = Math.max(0, Math.min(tlState.duration || 0, sec));
  tlState.currentTime = clamped;
  if (v && v.readyState >= 1) {
    v.currentTime = clamped;
  }
  tlUpdatePlayhead();
}

function tlStep(delta) {
  tlSeek(tlState.currentTime + delta);
}

function tlTogglePlay() {
  const v = document.getElementById("tl-video");
  if (!v.src) return;
  if (v.paused) {
    v.play();
  } else {
    v.pause();
  }
}

function tlSplitAtPlayhead() {
  if (!tlState.duration) return showToast("Carregue um vídeo na timeline primeiro.");
  const t = tlState.currentTime;
  const idx = tlState.segments.findIndex((s) => t > s.start + 0.15 && t < s.end - 0.15);
  if (idx === -1) {
    return showToast("Posicione a agulha vermelha dentro de um trecho para dividir.");
  }
  const orig = tlState.segments[idx];
  const leftSeg = { id: tlNextId++, start: orig.start, end: Number(t.toFixed(2)), speed: orig.speed };
  const rightSeg = { id: tlNextId++, start: Number(t.toFixed(2)), end: orig.end, speed: orig.speed };
  tlState.segments.splice(idx, 1, leftSeg, rightSeg);
  tlState.selectedId = rightSeg.id;
  tlRenderTracks();
  showToast(`Dividido em ${fmtTime(t)}.`);
}

function tlTrimIn() {
  const seg = tlGetSelected();
  if (!seg) return;
  if (tlState.currentTime >= seg.end - 0.2) return showToast("A agulha precisa estar antes do fim do trecho.");
  seg.start = Number(tlState.currentTime.toFixed(2));
  tlRenderTracks();
}

function tlTrimOut() {
  const seg = tlGetSelected();
  if (!seg) return;
  if (tlState.currentTime <= seg.start + 0.2) return showToast("A agulha precisa estar depois do início do trecho.");
  seg.end = Number(tlState.currentTime.toFixed(2));
  tlRenderTracks();
}

function tlMoveSelected(dir) {
  const idx = tlState.segments.findIndex((s) => s.id === tlState.selectedId);
  if (idx === -1) return;
  const target = idx + dir;
  if (target < 0 || target >= tlState.segments.length) return;
  const [item] = tlState.segments.splice(idx, 1);
  tlState.segments.splice(target, 0, item);
  tlRenderTracks();
}

function tlDuplicateSelected() {
  const idx = tlState.segments.findIndex((s) => s.id === tlState.selectedId);
  if (idx === -1) return;
  const orig = tlState.segments[idx];
  const copy = { id: tlNextId++, start: orig.start, end: orig.end, speed: orig.speed };
  tlState.segments.splice(idx + 1, 0, copy);
  tlState.selectedId = copy.id;
  tlRenderTracks();
  showToast("Trecho duplicado.");
}

function tlDeleteSelected() {
  if (tlState.segments.length <= 1) return showToast("Mantenha pelo menos 1 trecho na timeline.");
  const idx = tlState.segments.findIndex((s) => s.id === tlState.selectedId);
  if (idx === -1) return;
  tlState.segments.splice(idx, 1);
  tlState.selectedId = tlState.segments[Math.max(0, idx - 1)].id;
  tlRenderTracks();
  showToast("Trecho removido.");
}

function tlReset() {
  if (!tlState.duration) return;
  tlState.segments = [{ id: tlNextId++, start: 0, end: tlState.duration, speed: 1.0 }];
  tlState.selectedId = tlState.segments[0].id;
  tlRenderTracks();
  showToast("Cortes resetados.");
}

function tlSetSegmentSpeed(val) {
  const seg = tlGetSelected();
  if (!seg) return;
  seg.speed = Number(val) || 1.0;
  tlRenderTracks();
}

async function tlExport() {
  if (!tlState.videoName || tlState.segments.length === 0) {
    return showToast("Carregue um vídeo na timeline antes de exportar.");
  }
  const audioVal = document.getElementById("tl-audio-extra").value;
  const srtVal = document.getElementById("tl-legenda-srt").value;
  const payload = {
    folder: tlState.folder,
    video: tlState.videoName,
    nome: document.getElementById("tl-out-name").value.trim() || null,
    segmentos: tlState.segments.map((s) => ({ start: s.start, end: s.end, speed: s.speed })),
    formato: document.getElementById("tl-formato").value,
    volume: (Number(document.getElementById("tl-volume").value) || 100) / 100,
    fade: document.getElementById("tl-fade").checked,
    texto_overlay: document.getElementById("tl-texto").value.trim() || null,
    texto_posicao: document.getElementById("tl-texto-pos").value,
    texto_inicio: Number(document.getElementById("tl-texto-ini").value) || 0,
    texto_fim: Number(document.getElementById("tl-texto-fim").value) || 5,
    audio_extra_folder: audioVal ? audioVal.split("::")[0] : null,
    audio_extra: audioVal ? audioVal.split("::")[1] : null,
    legenda_folder: srtVal ? srtVal.split("::")[0] : null,
    legenda_srt: srtVal ? srtVal.split("::")[1] : null,
    estilo_legenda: "publicitario",
  };

  const res = await fetch("/api/jobs/editar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    showToast("Exportação da timeline iniciada! Veja o progresso em Atividades & Logs.");
    await refreshAll();
  } else {
    const err = await res.json();
    showToast(err.detail || "Erro ao exportar timeline.");
  }
}

// Eventos do vídeo e da régua da timeline
(function initTimelineEvents() {
  const videoEl = document.getElementById("tl-video");
  const playBtn = document.getElementById("tl-play-btn");
  const ruler = document.getElementById("tl-ruler");

  videoEl.addEventListener("timeupdate", () => {
    tlState.currentTime = videoEl.currentTime || 0;
    tlUpdatePlayhead();
  });
  videoEl.addEventListener("play", () => (playBtn.textContent = "⏸ Pause"));
  videoEl.addEventListener("pause", () => (playBtn.textContent = "▶ Play"));

  function seekFromPointer(e) {
    if (!tlState.duration) return;
    const rect = ruler.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    tlSeek(ratio * tlState.duration);
  }

  ruler.addEventListener("mousedown", (e) => {
    seekFromPointer(e);
    const onMove = (ev) => seekFromPointer(ev);
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });

  // Atalhos de teclado quando não estiver digitando em input/textarea
  window.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if (!tlState.duration) return;
    if (e.code === "Space") {
      e.preventDefault();
      tlTogglePlay();
    } else if (e.key === "s" || e.key === "S") {
      e.preventDefault();
      tlSplitAtPlayhead();
    } else if (e.key === "i" || e.key === "I") {
      e.preventDefault();
      tlTrimIn();
    } else if (e.key === "o" || e.key === "O") {
      e.preventDefault();
      tlTrimOut();
    } else if (e.key === "Delete") {
      e.preventDefault();
      tlDeleteSelected();
    }
  });

  document.getElementById("tl-audio-extra").addEventListener("change", tlRenderTracks);
  document.getElementById("tl-legenda-srt").addEventListener("change", tlRenderTracks);
})();

