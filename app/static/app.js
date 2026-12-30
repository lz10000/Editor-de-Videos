const GUTTER = 86;

const appState = {
  folders: { brutos: [], referencia: [], exportacao: [] },
  projects: [],
  tools: [],
  vozes: [],
  jobs: [],
  activeFolder: "brutos",
  currentProjectFile: null,
  formato: "original",
  progressBar: false,
  fade: false,
  // Projeto editavel completo
  clips: [],     // [{ id, folder, video, duration, start, end, speed, volume, keyframes: [{t, scale}] }]
  overlays: [],  // [{ id, kind: "pill"|"hook"|"text", text, subtext, color, t_start, t_end }]
  audios: [],    // [{ id, label, folder, file, t_start, duration, volume }]
  subtitle: null,// { folder, file } | null
  subtitleData: null, // { format, style, cues: [{start, end, text, color}] }
  selectedType: null, // "clip" | "overlay" | null
  selectedId: null,
  playhead: 0,
  isPlaying: false,
  waveforms: {},
};

let nextId = 1;
let rafId = null;
let loadedVideoKey = null;
const audioElMap = new Map(); // audioClipId -> { key, el }
const undoStack = [];
const redoStack = [];
const MAX_HISTORY = 40;
let draggedClipId = null;

function snapshotState() {
  return JSON.stringify({
    clips: appState.clips,
    overlays: appState.overlays,
    audios: appState.audios,
    subtitle: appState.subtitle,
    formato: appState.formato,
    progressBar: appState.progressBar,
    fade: appState.fade,
  });
}

function pushUndo() {
  undoStack.push(snapshotState());
  if (undoStack.length > MAX_HISTORY) undoStack.shift();
  redoStack.length = 0;
  updateUndoButtons();
}

function restoreSnapshot(raw) {
  const s = JSON.parse(raw);
  appState.clips = s.clips || [];
  appState.overlays = s.overlays || [];
  appState.audios = s.audios || [];
  appState.subtitle = s.subtitle || null;
  appState.progressBar = Boolean(s.progressBar);
  appState.fade = Boolean(s.fade);
  setAspect(s.formato || "original");
  document.getElementById("proj-progress-bar").checked = appState.progressBar;
  document.getElementById("proj-fade").checked = appState.fade;
  renderOverlaysList();
  renderTimeline();
  syncInspector();
  syncMonitorToPlayhead(false);
  updateUndoButtons();
}

function undoAction() {
  if (!undoStack.length) return;
  redoStack.push(snapshotState());
  restoreSnapshot(undoStack.pop());
  toast("Desfeito (Ctrl+Z)");
}

function redoAction() {
  if (!redoStack.length) return;
  undoStack.push(snapshotState());
  restoreSnapshot(redoStack.pop());
  toast("Refeito (Ctrl+Y)");
}

function updateUndoButtons() {
  const u = document.getElementById("btn-undo");
  const r = document.getElementById("btn-redo");
  if (u) u.disabled = undoStack.length === 0;
  if (r) r.disabled = redoStack.length === 0;
}

/* ===== Áudio sincronizado da faixa A1 ===== */
function encodeMediaPath(path) {
  return String(path).split("/").map(encodeURIComponent).join("/");
}

function stopAllTrackAudios() {
  for (const entry of audioElMap.values()) {
    try { entry.el.pause(); } catch (_) {}
  }
}

function preloadAudioTracks() {
  for (const a of appState.audios) {
    const key = `${a.folder}::${a.file}`;
    let entry = audioElMap.get(a.id);
    if (!entry || entry.key !== key) {
      if (entry) { try { entry.el.pause(); } catch (_) {} }
      const el = new Audio(`/api/media/${a.folder}/${encodeMediaPath(a.file)}`);
      el.preload = "auto";
      el.load();
      entry = { key, el };
      audioElMap.set(a.id, entry);
    }
  }
}

function syncAudioTracks(shouldPlay, forceSeek = false) {
  const activeIds = new Set(appState.audios.map((a) => a.id));
  for (const [id, entry] of audioElMap.entries()) {
    if (!activeIds.has(id)) {
      try { entry.el.pause(); } catch (_) {}
      audioElMap.delete(id);
    }
  }

  for (const a of appState.audios) {
    const key = `${a.folder}::${a.file}`;
    let entry = audioElMap.get(a.id);
    if (!entry || entry.key !== key) {
      if (entry) { try { entry.el.pause(); } catch (_) {} }
      const el = new Audio(`/api/media/${a.folder}/${encodeMediaPath(a.file)}`);
      el.preload = "auto";
      entry = { key, el };
      audioElMap.set(a.id, entry);
    }
    const el = entry.el;
    el.volume = Math.min(1, Math.max(0, Number(a.volume ?? 1)));
    const localT = appState.playhead - (Number(a.t_start) || 0);
    const maxDur = Number(a.duration) || (Number.isFinite(el.duration) ? el.duration : 9999);

    if (shouldPlay && localT >= 0 && localT < maxDur) {
      if (el.readyState >= 1 && !el.seeking) {
        const drift = Math.abs((el.currentTime || 0) - localT);
        if (forceSeek || drift > 0.65) {
          try { el.currentTime = localT; } catch (_) {}
        }
      } else if (forceSeek && el.readyState === 0) {
        el.onloadedmetadata = () => {
          try { el.currentTime = Math.max(0, appState.playhead - (Number(a.t_start) || 0)); } catch (_) {}
          if (appState.isPlaying) el.play().catch(() => {});
        };
      }
      if (el.paused) {
        el.play().catch((err) => {
          console.warn("Erro ao reproduzir áudio A1:", err);
        });
      }
    } else {
      if (!el.paused) el.pause();
      if (forceSeek && localT >= 0 && localT < maxDur && el.readyState >= 1 && !el.seeking) {
        try { el.currentTime = localT; } catch (_) {}
      }
    }
  }
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window._t);
  window._t = setTimeout(() => el.classList.add("hidden"), 3200);
}

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtSize(b) {
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(0)} KB`;
  return `${(b / (1024 * 1024)).toFixed(1)} MB`;
}

function fmtTime(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const m = Math.floor(s / 60);
  const r = (s % 60).toFixed(1).padStart(4, "0");
  return `${String(m).padStart(2, "0")}:${r}`;
}

function clipOutDur(c) {
  return Math.max(0.1, (c.end - c.start) / (c.speed || 1));
}

function totalTimelineDur() {
  return appState.clips.reduce((acc, c) => acc + clipOutDur(c), 0);
}

function getPxPerSec() {
  return Number(document.getElementById("tl-zoom").value) || 45;
}

/* ===== Navegação Rail ===== */
function switchRail(name) {
  document.querySelectorAll(".rail-btn").forEach((b) => b.classList.toggle("active", b.dataset.rail === name));
  document.querySelectorAll(".drawer-pane").forEach((p) => p.classList.toggle("active", p.id === `rail-${name}`));
}

function switchMediaFolder(folder) {
  appState.activeFolder = folder;
  document.querySelectorAll(".subtab").forEach((b) => b.classList.toggle("active", b.dataset.folder === folder));
  renderMediaGrid();
}

/* ===== Projetos Editáveis (.edproj.json) ===== */
function buildProjectPayload() {
  const name = document.getElementById("project-name").value.trim() || "meu_video_v1";
  const dims =
    appState.formato === "vertical"
      ? { width: 1080, height: 1920 }
      : appState.formato === "horizontal"
        ? { width: 1920, height: 1080 }
        : appState.formato === "quadrado"
          ? { width: 1080, height: 1080 }
          : { width: 1080, height: 1920 };
  return {
    version: 1,
    meta: {
      name,
      formato: appState.formato,
      width: dims.width,
      height: dims.height,
      fps: 30,
      progress_bar: appState.progressBar,
      fade: appState.fade,
    },
    tracks: {
      video: appState.clips.map((c) => ({
        folder: c.folder,
        video: c.video,
        duration: c.duration,
        start: c.start,
        end: c.end,
        speed: c.speed,
        volume: c.volume,
        keyframes: c.keyframes || [],
      })),
      overlays: appState.overlays.map((o) => ({
        kind: o.kind,
        text: o.text,
        subtext: o.subtext || "",
        color: o.color || "blue",
        animation: o.animation || "none",
        x_pct: o.x_pct ?? 50,
        y_pct: o.y_pct ?? (o.kind === "hook" ? 8 : o.kind === "text" ? 78 : 9),
        t_start: o.t_start,
        t_end: o.t_end,
      })),
      audio: appState.audios.map((a) => ({
        label: a.label,
        folder: a.folder,
        file: a.file,
        t_start: a.t_start,
        duration: a.duration,
        volume: a.volume ?? 1.0,
      })),
      subtitles: appState.subtitle,
    },
  };
}

async function saveCurrentProject() {
  const payload = buildProjectPayload();
  const fname = `${payload.meta.name.replace(/[^\w\-]+/g, "_")}.edproj.json`;
  const res = await fetch(`/api/projects/${encodeURIComponent(fname)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    appState.currentProjectFile = fname;
    toast(`Projeto salvo em projetos/${fname}`);
    await refreshOverview();
  } else {
    toast("Erro ao salvar projeto.");
  }
}

async function loadProject(filename) {
  const res = await fetch(`/api/projects/${encodeURIComponent(filename)}`);
  if (!res.ok) return toast("Erro ao carregar projeto.");
  const data = await res.json();
  const meta = data.meta || {};
  const tracks = data.tracks || {};

  appState.currentProjectFile = filename;
  document.getElementById("project-name").value = meta.name || filename.replace(".edproj.json", "");
  setAspect(meta.formato || (meta.height > meta.width ? "vertical" : "horizontal"));
  appState.progressBar = Boolean(meta.progress_bar);
  appState.fade = Boolean(meta.fade);
  document.getElementById("proj-progress-bar").checked = appState.progressBar;
  document.getElementById("proj-fade").checked = appState.fade;

  appState.clips = (tracks.video || []).map((c) => ({
    ...c,
    id: nextId++,
    keyframes: c.keyframes || [],
  }));
  appState.overlays = (tracks.overlays || []).map((o) => ({
    ...o,
    id: nextId++,
    x_pct: o.x_pct ?? 50,
    y_pct: o.y_pct ?? (o.kind === "hook" ? 8 : o.kind === "text" ? 78 : 9),
  }));
  appState.audios = (tracks.audio || []).map((a) => ({ ...a, id: nextId++ }));
  appState.subtitle = tracks.subtitles || null;
  undoStack.length = 0;
  redoStack.length = 0;
  updateUndoButtons();
  preloadAudioTracks();
  appState.audios.forEach((a) => fetchWaveform(a.folder, a.file));
  loadSubtitleFile();

  appState.selectedType = appState.clips.length ? "clip" : null;
  appState.selectedId = appState.clips[0]?.id || null;
  loadedVideoKey = null;

  populateDropdowns();
  renderOverlaysList();
  seekTimeline(0);
  renderTimeline();
  syncInspector();
  toast(`Projeto "${meta.name}" aberto na timeline!`);
}

function newEmptyProject() {
  appState.currentProjectFile = null;
  appState.clips = [];
  appState.overlays = [];
  appState.audios = [];
  appState.subtitle = null;
  appState.selectedType = null;
  appState.selectedId = null;
  document.getElementById("project-name").value = "novo_projeto";
  renderOverlaysList();
  renderTimeline();
  syncInspector();
  syncMonitorToPlayhead(false);
  toast("Novo projeto em branco criado.");
}

async function exportProject() {
  if (appState.clips.length === 0) return toast("Adicione pelo menos 1 clipe na timeline.");
  const payload = buildProjectPayload();
  const fname = appState.currentProjectFile || `${payload.meta.name.replace(/[^\w\-]+/g, "_")}.edproj.json`;
  const res = await fetch(`/api/projects/${encodeURIComponent(fname)}/render`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    appState.currentProjectFile = fname;
    toast("Projeto salvo e exportação MP4 iniciada!");
    switchRail("fila");
    await refreshOverview();
  } else {
    const err = await res.json();
    toast(err.detail || "Erro ao exportar projeto.");
  }
}

function renderProjectsList() {
  const el = document.getElementById("projects-list");
  if (!appState.projects.length) {
    el.innerHTML = `<div class="insp-empty-msg">Nenhum projeto salvo ainda. Clique em <b>💾 Salvar Projeto</b> no topo.</div>`;
    return;
  }
  el.innerHTML = appState.projects
    .map(
      (p) => `
      <div class="proj-card">
        <div class="proj-head">
          <span>${esc(p.name)}</span>
          <button class="chip chip-accent" onclick="loadProject('${esc(p.filename)}')">Abrir</button>
        </div>
        <div class="proj-meta">${p.clips} clipes · ${p.overlays} pílulas · ${p.audios} áudios · ${esc(p.modified)}</div>
      </div>`
    )
    .join("");
}

function renderToolsStatus() {
  const el = document.getElementById("tools-status-list");
  el.innerHTML = (appState.tools || [])
    .map(
      (t) => {
        const badgeCls = t.opt_in ? "tag-queued" : t.ready ? "tag-done" : "tag-queued";
        const badgeTxt = t.opt_in ? (t.repo ? "Opt-in" : "Opt-in (ausente)") : t.ready ? "Ativo" : "Repo local";
        return `
      <div class="tool-card">
        <div class="tool-head">
          <span>${esc(t.name)}</span>
          <span class="tag ${badgeCls}">${badgeTxt}</span>
        </div>
        <div class="tool-role">${esc(t.role)}</div>
      </div>`;
      }
    )
    .join("");
}

/* ===== Mídia ===== */
function renderMediaGrid() {
  const grid = document.getElementById("media-grid");
  const files = appState.folders[appState.activeFolder] || [];
  if (!files.length) {
    grid.innerHTML = `<div style="grid-column:1/-1;color:var(--muted);text-align:center;padding:20px;">Pasta vazia.</div>`;
    return;
  }
  grid.innerHTML = files
    .map((f) => {
      const thumb =
        f.kind === "video"
          ? `/api/thumb/${appState.activeFolder}/${encodeURIComponent(f.name)}`
          : f.kind === "image"
            ? f.url
            : null;
      const ico = f.kind === "audio" ? "🎵" : f.kind === "subtitle" ? "💬" : "📄";
      const addAction =
        f.kind === "video"
          ? `addClipToTimeline('${appState.activeFolder}', '${esc(f.name)}')`
          : f.kind === "audio"
            ? `addAudioToTimeline('${appState.activeFolder}', '${esc(f.name)}')`
            : f.kind === "subtitle"
              ? `setSubtitleFile('${appState.activeFolder}', '${esc(f.name)}')`
              : "";
      return `
      <div class="media-card" draggable="${f.kind === "video"}" data-folder="${appState.activeFolder}" data-name="${esc(f.name)}" data-kind="${f.kind}" ondragstart="onMediaDragStart(event)">
        <div class="media-thumb">
          ${thumb ? `<img src="${thumb}" loading="lazy" alt="" />` : `<span class="kind-icon">${ico}</span>`}
          <button class="media-del-btn" onclick="event.stopPropagation(); deleteMediaFile('${appState.activeFolder}', '${esc(f.name)}')">×</button>
          ${addAction ? `<button class="media-add-btn" onclick="event.stopPropagation(); ${addAction}">+</button>` : ""}
        </div>
        <div class="media-meta">
          <div class="media-name" title="${esc(f.name)}">${esc(f.name)}</div>
          <div class="media-size">${fmtSize(f.size)}</div>
        </div>
      </div>`;
    })
    .join("");
}

function onMediaDragStart(e) {
  const c = e.currentTarget;
  e.dataTransfer.setData("application/json", JSON.stringify({ folder: c.dataset.folder, name: c.dataset.name, kind: c.dataset.kind }));
}

async function uploadToActiveFolder(fileList) {
  if (!fileList?.length) return;
  const fd = new FormData();
  for (const f of fileList) fd.append("files", f);
  toast(`Enviando ${fileList.length} arquivo(s)...`);
  const res = await fetch(`/api/files/${appState.activeFolder}`, { method: "POST", body: fd });
  if (res.ok) {
    toast("Importado com sucesso!");
    await refreshOverview();
  }
}

async function deleteMediaFile(folder, name) {
  if (!confirm(`Excluir "${name}"?`)) return;
  const res = await fetch(`/api/files/${folder}/${encodeURIComponent(name)}`, { method: "DELETE" });
  if (res.ok) {
    toast(`"${name}" excluído.`);
    await refreshOverview();
  }
}

/* ===== Clipes, Áudios, Overlays e Keyframes ===== */
async function addClipToTimeline(folder, name) {
  const res = await fetch(`/api/probe/${folder}/${encodeURIComponent(name)}`);
  if (!res.ok) return toast("Erro ao ler vídeo.");
  pushUndo();
  const info = await res.json();
  const clip = {
    id: nextId++,
    folder,
    video: name,
    duration: info.duration || 1,
    start: 0,
    end: info.duration || 1,
    speed: 1.0,
    volume: 1.0,
    keyframes: [],
  };
  appState.clips.push(clip);
  appState.selectedType = "clip";
  appState.selectedId = clip.id;
  if (appState.clips.length === 1) seekTimeline(0);
  fetchWaveform(folder, name);
  renderTimeline();
  syncInspector();
  toast(`"${name}" adicionado em V1.`);
}

async function addAudioToTimeline(folder, name) {
  const res = await fetch(`/api/probe/${folder}/${encodeURIComponent(name)}`);
  const info = res.ok ? await res.json() : { duration: 5 };
  appState.audios.push({
    id: nextId++,
    label: name,
    folder,
    file: name,
    t_start: Number(appState.playhead.toFixed(2)),
    duration: info.duration || 5,
    volume: 1.0,
  });
  preloadAudioTracks();
  fetchWaveform(folder, name);
  renderTimeline();
  toast(`Áudio "${name}" adicionado em A1.`);
}

function setSubtitleFile(folder, file) {
  appState.subtitle = { folder, file };
  populateDropdowns();
  loadSubtitleFile();
  renderTimeline();
  toast(`Legenda "${file}" ativada no projeto.`);
}

function onSubtitleChange() {
  const val = document.getElementById("tl-legenda-srt").value;
  if (!val) {
    appState.subtitle = null;
    appState.subtitleData = null;
    const wrap = document.getElementById("sub-editor-wrap");
    if (wrap) wrap.classList.add("hidden");
    updateMonitorSubtitle();
  } else {
    const [folder, file] = val.split("::");
    appState.subtitle = { folder, file };
    loadSubtitleFile();
  }
  renderTimeline();
}

async function loadSubtitleFile() {
  const wrap = document.getElementById("sub-editor-wrap");
  if (!appState.subtitle || !appState.subtitle.file) {
    appState.subtitleData = null;
    if (wrap) wrap.classList.add("hidden");
    updateMonitorSubtitle();
    return;
  }
  try {
    const url = `/api/subtitles/${appState.subtitle.folder}/${encodeMediaPath(appState.subtitle.file)}`;
    const res = await fetch(url);
    if (!res.ok) return;
    appState.subtitleData = await res.json();
    if (wrap) wrap.classList.remove("hidden");
    const st = appState.subtitleData.style || {};
    document.getElementById("sub-fontsize").value = st.fontsize || 78;
    document.getElementById("sub-fs-val").textContent = st.fontsize || 78;
    document.getElementById("sub-marginv").max = Math.round((st.play_res_y || 1080) * 0.85);
    document.getElementById("sub-marginv").value = st.margin_v || 180;
    document.getElementById("sub-mv-val").textContent = st.margin_v || 180;
    renderSubtitleEditorList();
    renderTimeline();
    updateMonitorSubtitle();
  } catch (_) {}
}

function updateSubtitleStyle() {
  if (!appState.subtitleData) return;
  const fs = Number(document.getElementById("sub-fontsize").value) || 78;
  const mv = Number(document.getElementById("sub-marginv").value) || 180;
  document.getElementById("sub-fs-val").textContent = fs;
  document.getElementById("sub-mv-val").textContent = mv;
  appState.subtitleData.style = { ...(appState.subtitleData.style || {}), fontsize: fs, margin_v: mv };
  updateMonitorSubtitle();
}

function renderSubtitleEditorList() {
  const listEl = document.getElementById("sub-cues-list");
  const countEl = document.getElementById("sub-count");
  if (!listEl || !appState.subtitleData) return;
  const q = (document.getElementById("sub-search")?.value || "").trim().toLowerCase();
  const cues = appState.subtitleData.cues || [];
  if (countEl) countEl.textContent = cues.length;

  const filtered = cues
    .map((c, idx) => ({ c, idx }))
    .filter(({ c }) => !q || String(c.text).toLowerCase().includes(q));

  listEl.innerHTML = filtered
    .slice(0, 260)
    .map(
      ({ c, idx }) => `
      <div class="sub-cue-row" data-cue-idx="${idx}">
        <div class="sub-cue-times">
          <button class="chip" title="Ir para este tempo" onclick="seekTimeline(${c.start + 0.02})">▶</button>
          <input type="number" step="0.05" value="${c.start}" onchange="editCueField(${idx}, 'start', Number(this.value))" />
          <span class="insp-sub">→</span>
          <input type="number" step="0.05" value="${c.end}" onchange="editCueField(${idx}, 'end', Number(this.value))" />
          <button class="chip" title="Excluir" onclick="deleteSubtitleCue(${idx})">×</button>
        </div>
        <input class="sub-cue-text" type="text" value="${esc(c.text)}" oninput="editCueField(${idx}, 'text', this.value)" />
      </div>`
    )
    .join("");
}

function editCueField(idx, field, val) {
  if (!appState.subtitleData?.cues?.[idx]) return;
  appState.subtitleData.cues[idx][field] = val;
  renderTimeline();
  updateMonitorSubtitle();
}

function addSubtitleCueAtPlayhead() {
  if (!appState.subtitleData) return toast("Selecione ou gere uma legenda primeiro.");
  const t0 = Number(appState.playhead.toFixed(2));
  const t1 = Number((t0 + 1.0).toFixed(2));
  appState.subtitleData.cues.push({ start: t0, end: t1, text: "NOVA LEGENDA", color: "" });
  appState.subtitleData.cues.sort((a, b) => a.start - b.start);
  renderSubtitleEditorList();
  renderTimeline();
  updateMonitorSubtitle();
}

function deleteSubtitleCue(idx) {
  if (!appState.subtitleData?.cues) return;
  appState.subtitleData.cues.splice(idx, 1);
  renderSubtitleEditorList();
  renderTimeline();
  updateMonitorSubtitle();
}

async function saveSubtitles() {
  if (!appState.subtitle || !appState.subtitleData) return toast("Nenhuma legenda ativa para salvar.");
  const url = `/api/subtitles/${appState.subtitle.folder}/${encodeMediaPath(appState.subtitle.file)}`;
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      style: appState.subtitleData.style,
      cues: appState.subtitleData.cues,
    }),
  });
  if (res.ok) {
    toast("Legendas salvas! Ao exportar MP4, as alterações serão aplicadas.");
  } else {
    toast("Erro ao salvar legendas.");
  }
}

function updateMonitorSubtitle() {
  const el = document.getElementById("monitor-subtitle-live");
  if (!el) return;
  const cues = appState.subtitleData?.cues || [];
  const st = appState.subtitleData?.style || {};
  const active = cues.find((c) => appState.playhead >= c.start && appState.playhead <= c.end);
  if (!active || !active.text) {
    el.classList.add("hidden");
    return;
  }
  el.textContent = active.text;
  el.style.color = active.color || st.primary_color || "#FFFFFF";
  const mv = Number(st.margin_v || 180);
  const resY = Number(st.play_res_y || 1080);
  el.style.bottom = `${Math.max(3, Math.min(86, (mv / resY) * 100))}%`;
  const fs = Number(st.fontsize || 78);
  el.style.fontSize = `${Math.max(12, Math.min(34, fs * 0.28))}px`;
  el.classList.remove("hidden");
}

function startMonitorSubtitleDrag(e) {
  if (!appState.subtitleData) return;
  e.preventDefault();
  e.stopPropagation();
  const stage = document.getElementById("stage-frame");
  const rect = stage.getBoundingClientRect();
  const st = appState.subtitleData.style || {};
  const resY = Number(st.play_res_y || 1080);
  const startY = e.clientY;
  const origMv = Number(st.margin_v || 120);
  let moved = false;

  const onMove = (ev) => {
    const dy = startY - ev.clientY; // arrastar para cima aumenta bottom/margin_v
    if (!moved && Math.abs(dy) < 2) return;
    moved = true;
    const deltaMv = (dy / Math.max(1, rect.height)) * resY;
    const newMv = Math.round(Math.max(20, Math.min(resY * 0.85, origMv + deltaMv)));
    appState.subtitleData.style = { ...st, margin_v: newMv };
    const sl = document.getElementById("sub-marginv");
    if (sl) sl.value = newMv;
    const lb = document.getElementById("sub-mv-val");
    if (lb) lb.textContent = newMv;
    updateMonitorSubtitle();
  };

  const onUp = () => {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
    if (moved) {
      saveSubtitles();
    }
  };
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

function addOverlayAtPlayhead(kind) {
  pushUndo();
  const t0 = Number(appState.playhead.toFixed(1));
  const t1 = Number((t0 + 4).toFixed(1));
  const ov = {
    id: nextId++,
    kind,
    text: kind === "hook" ? "TÍTULO HOOK!" : kind === "pill" ? "PASSO IMPORTANTE" : "Texto na tela",
    subtext: kind === "hook" ? "ASSISTA ATÉ O FIM!" : "",
    color: kind === "hook" ? "red" : "blue",
    animation: "none",
    x_pct: 50,
    y_pct: kind === "hook" ? 8 : kind === "text" ? 78 : 9,
    t_start: t0,
    t_end: t1,
  };
  appState.overlays.push(ov);
  appState.selectedType = "overlay";
  appState.selectedId = ov.id;
  renderOverlaysList();
  renderTimeline();
  syncInspector();
  updateMonitorOverlays();
}

function renderOverlaysList() {
  const el = document.getElementById("overlays-list");
  if (!appState.overlays.length) {
    el.innerHTML = `<div class="insp-empty-msg">Nenhuma pílula ou hook ainda. Clique nos botões acima para adicionar na agulha.</div>`;
    return;
  }
  el.innerHTML = appState.overlays
    .map(
      (o) => `
      <div class="ov-list-item ${appState.selectedType === "overlay" && appState.selectedId === o.id ? "selected" : ""}" onclick="selectOverlay(${o.id})">
        <div class="proj-head">
          <span>${esc(o.text)}</span>
          <span class="tag tag-queued">${esc(o.kind)}</span>
        </div>
        <div class="proj-meta">${fmtTime(o.t_start)} → ${fmtTime(o.t_end)} · cor: ${esc(o.color)}</div>
      </div>`
    )
    .join("");
}

function selectOverlay(id) {
  appState.selectedType = "overlay";
  appState.selectedId = id;
  const ov = appState.overlays.find((o) => o.id === id);
  if (ov) seekTimeline(ov.t_start + 0.1);
  renderOverlaysList();
  renderTimeline();
  syncInspector();
}

function updateSelectedOverlay() {
  const ov = appState.overlays.find((o) => o.id === appState.selectedId);
  if (!ov) return;
  ov.kind = document.getElementById("ov-kind").value;
  ov.text = document.getElementById("ov-text").value;
  ov.subtext = document.getElementById("ov-subtext").value;
  ov.color = document.getElementById("ov-color").value;
  ov.animation = document.getElementById("ov-anim").value || "none";
  ov.t_start = Math.max(0, Number(document.getElementById("ov-start").value) || 0);
  ov.t_end = Math.max(ov.t_start + 0.2, Number(document.getElementById("ov-end").value) || ov.t_start + 3);
  document.getElementById("ov-sub-wrap").classList.toggle("hidden", ov.kind !== "hook");
  renderOverlaysList();
  renderTimeline();
  updateMonitorOverlays();
}

function deleteSelectedOverlay() {
  pushUndo();
  appState.overlays = appState.overlays.filter((o) => o.id !== appState.selectedId);
  appState.selectedType = null;
  appState.selectedId = null;
  renderOverlaysList();
  renderTimeline();
  syncInspector();
  updateMonitorOverlays();
}

/* ===== Keyframes ◆ (Zoom + Movimento Horizontal X e Vertical Y) ===== */
function getInterpolatedTransform(clip, localTime) {
  const kfs = (clip.keyframes || []).slice().sort((a, b) => a.t - b.t);
  if (!kfs.length) return { scale: 1.0, x: 0, y: 0 };
  const norm = (k) => ({ scale: Number(k.scale ?? 1), x: Number(k.x ?? 0), y: Number(k.y ?? 0) });
  if (localTime <= kfs[0].t) return norm(kfs[0]);
  if (localTime >= kfs[kfs.length - 1].t) return norm(kfs[kfs.length - 1]);
  for (let i = 0; i < kfs.length - 1; i++) {
    const a = kfs[i], b = kfs[i + 1];
    if (localTime >= a.t && localTime <= b.t) {
      const p = (localTime - a.t) / Math.max(0.001, b.t - a.t);
      const na = norm(a), nb = norm(b);
      return {
        scale: na.scale + (nb.scale - na.scale) * p,
        x: na.x + (nb.x - na.x) * p,
        y: na.y + (nb.y - na.y) * p,
      };
    }
  }
  return { scale: 1.0, x: 0, y: 0 };
}

function applyVideoTransform(tf) {
  document.getElementById("monitor-video").style.transform = `translate(${tf.x}%, ${tf.y}%) scale(${tf.scale})`;
}

function previewClipTransform() {
  const scale = (Number(document.getElementById("insp-zoom").value) || 100) / 100;
  const x = Number(document.getElementById("insp-x").value) || 0;
  const y = Number(document.getElementById("insp-y").value) || 0;
  document.getElementById("insp-zoom-label").textContent = `${scale.toFixed(2)}x`;
  document.getElementById("insp-x-label").textContent = `${x}%`;
  document.getElementById("insp-y-label").textContent = `${y}%`;
  applyVideoTransform({ scale, x, y });
}

function resetTransformSliders() {
  document.getElementById("insp-zoom").value = 100;
  document.getElementById("insp-x").value = 0;
  document.getElementById("insp-y").value = 0;
  previewClipTransform();
}

function addKeyframeAtPlayhead() {
  const hit = getClipAtTimelineTime(appState.playhead);
  const clip = appState.selectedType === "clip" ? appState.clips.find((c) => c.id === appState.selectedId) : hit?.clip;
  if (!clip) return toast("Selecione um clipe de vídeo na timeline primeiro.");
  pushUndo();
  if (!clip.keyframes) clip.keyframes = [];

  const clipStart = getClipTimelineStart(clip.id);
  const localT = Number(Math.max(0, Math.min(clipOutDur(clip), appState.playhead - clipStart)).toFixed(2));
  const scale = Number(((Number(document.getElementById("insp-zoom").value) || 100) / 100).toFixed(2));
  const x = Number(document.getElementById("insp-x").value) || 0;
  const y = Number(document.getElementById("insp-y").value) || 0;

  const existing = clip.keyframes.find((k) => Math.abs(k.t - localT) < 0.12);
  if (existing) {
    existing.scale = scale;
    existing.x = x;
    existing.y = y;
  } else {
    clip.keyframes.push({ t: localT, scale, x, y });
  }
  clip.keyframes.sort((a, b) => a.t - b.t);

  syncInspector();
  renderTimeline();
  toast(`◆ Keyframe salvo em ${localT}s (Zoom ${scale}x, X ${x}%, Y ${y}%).`);
}

function applyClipAnimPreset(preset) {
  const clip = appState.clips.find((c) => c.id === appState.selectedId);
  if (!clip) return toast("Selecione um clipe na timeline primeiro.");
  pushUndo();
  const d = Number(clipOutDur(clip).toFixed(2));
  const map = {
    zoom_in: [{ t: 0, scale: 1.0, x: 0, y: 0 }, { t: d, scale: 1.18, x: 0, y: 0 }],
    zoom_out: [{ t: 0, scale: 1.18, x: 0, y: 0 }, { t: d, scale: 1.0, x: 0, y: 0 }],
    pan_right: [{ t: 0, scale: 1.22, x: -8, y: 0 }, { t: d, scale: 1.22, x: 8, y: 0 }],
    pan_left: [{ t: 0, scale: 1.22, x: 8, y: 0 }, { t: d, scale: 1.22, x: -8, y: 0 }],
    tilt_up: [{ t: 0, scale: 1.22, x: 0, y: 8 }, { t: d, scale: 1.22, x: 0, y: -8 }],
    tilt_down: [{ t: 0, scale: 1.22, x: 0, y: -8 }, { t: d, scale: 1.22, x: 0, y: 8 }],
  };
  clip.keyframes = map[preset] || [];
  syncInspector();
  renderTimeline();
  syncMonitorToPlayhead(false);
  toast(`Animação "${preset}" aplicada ao clipe!`);
}

function removeKeyframe(idx) {
  const clip = appState.clips.find((c) => c.id === appState.selectedId);
  if (!clip || !clip.keyframes) return;
  clip.keyframes.splice(idx, 1);
  syncInspector();
  renderTimeline();
}

function getClipTimelineStart(clipId) {
  let c = 0;
  for (const item of appState.clips) {
    if (item.id === clipId) return c;
    c += clipOutDur(item);
  }
  return 0;
}

/* ===== Monitor & Playback ===== */
function setAspect(fmt) {
  appState.formato = fmt;
  document.querySelectorAll(".aspect-btn").forEach((b) => b.classList.toggle("active", b.dataset.fmt === fmt));
  document.getElementById("stage-frame").className = `stage-frame ratio-${fmt}`;
}

function toggleProgressBar(enabled) {
  appState.progressBar = enabled;
  updateMonitorOverlays();
}

function getClipAtTimelineTime(t) {
  let cursor = 0;
  for (const c of appState.clips) {
    const dur = clipOutDur(c);
    if (t >= cursor && t <= cursor + dur + 0.001) {
      const localOffset = Math.max(0, t - cursor);
      const sourceTime = Math.min(c.end, c.start + localOffset * (c.speed || 1));
      return { clip: c, clipStart: cursor, clipDur: dur, localOffset, sourceTime };
    }
    cursor += dur;
  }
  return null;
}

function updateMonitorOverlays() {
  const total = Math.max(0.1, totalTimelineDur());
  const pbar = document.getElementById("monitor-progress-bar");
  pbar.classList.toggle("hidden", !appState.progressBar);
  if (appState.progressBar) {
    document.getElementById("monitor-progress-fill").style.width = `${Math.min(100, (appState.playhead / total) * 100)}%`;
  }

  const layer = document.getElementById("monitor-overlays-layer");
  const active = appState.overlays.filter((o) => appState.playhead >= o.t_start && appState.playhead <= o.t_end);
  layer.innerHTML = active
    .map((o) => {
      const animCls = o.animation && o.animation !== "none" ? `anim-${esc(o.animation)}` : "";
      const selCls = appState.selectedType === "overlay" && appState.selectedId === o.id ? "selected-ov" : "";
      const xPct = o.x_pct ?? 50;
      const yPct = o.y_pct ?? (o.kind === "hook" ? 8 : o.kind === "text" ? 78 : 9);
      const posStyle = `left:${xPct}%;top:${yPct}%;`;
      if (o.kind === "hook") {
        return `<div class="live-hook live-overlay-item ${animCls} ${selCls}" style="${posStyle}" data-ov-id="${o.id}" onmousedown="startMonitorOverlayDrag(event, ${o.id})">
          <div class="live-hook-top">${esc(o.text)}</div>
          ${o.subtext ? `<div class="live-hook-card">${esc(o.subtext)}</div>` : ""}
        </div>`;
      }
      if (o.kind === "text") {
        return `<div class="live-textbox live-overlay-item ${animCls} ${selCls}" style="${posStyle}" data-ov-id="${o.id}" onmousedown="startMonitorOverlayDrag(event, ${o.id})">${esc(o.text)}</div>`;
      }
      return `<div class="live-pill live-overlay-item c-${esc(o.color)} ${animCls} ${selCls}" style="${posStyle}" data-ov-id="${o.id}" onmousedown="startMonitorOverlayDrag(event, ${o.id})"><span class="pdot"></span><span>${esc(o.text)}</span></div>`;
    })
    .join("");
}

function startMonitorOverlayDrag(e, ovId) {
  e.preventDefault();
  e.stopPropagation();
  const ov = appState.overlays.find((o) => o.id === ovId);
  if (!ov) return;
  appState.selectedType = "overlay";
  appState.selectedId = ovId;
  renderOverlaysList();
  renderTimeline();
  syncInspector();

  const stage = document.getElementById("stage-frame");
  const rect = stage.getBoundingClientRect();
  const startX = e.clientX;
  const startY = e.clientY;
  const origX = ov.x_pct ?? 50;
  const origY = ov.y_pct ?? (ov.kind === "hook" ? 8 : ov.kind === "text" ? 78 : 9);
  let moved = false;

  const onMove = (ev) => {
    if (!moved) {
      pushUndo();
      moved = true;
    }
    const dxPct = ((ev.clientX - startX) / Math.max(1, rect.width)) * 100;
    const dyPct = ((ev.clientY - startY) / Math.max(1, rect.height)) * 100;
    ov.x_pct = Number(Math.max(10, Math.min(90, origX + dxPct)).toFixed(1));
    ov.y_pct = Number(Math.max(2, Math.min(90, origY + dyPct)).toFixed(1));
    const el = stage.querySelector(`[data-ov-id="${ovId}"]`);
    if (el) {
      el.style.left = `${ov.x_pct}%`;
      el.style.top = `${ov.y_pct}%`;
    }
  };

  const onUp = () => {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
  };
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

function syncMonitorToPlayhead(autoPlay = false) {
  const videoEl = document.getElementById("monitor-video");
  const emptyEl = document.getElementById("monitor-empty");
  const badge = document.getElementById("active-clip-badge");

  if (!appState.clips.length) {
    emptyEl.classList.remove("hidden");
    videoEl.removeAttribute("src");
    videoEl.style.transform = "scale(1)";
    badge.textContent = "Sem clipes";
    updateMonitorOverlays();
    return;
  }
  emptyEl.classList.add("hidden");

  const hit = getClipAtTimelineTime(appState.playhead) || getClipAtTimelineTime(0);
  if (!hit) return;

  const tf = getInterpolatedTransform(hit.clip, hit.localOffset);
  applyVideoTransform(tf);
  badge.textContent = `${hit.clip.video} (${hit.clip.speed}x)`;

  const key = `${hit.clip.folder}::${hit.clip.video}`;
  if (loadedVideoKey !== key) {
    loadedVideoKey = key;
    videoEl.src = `/api/media/${hit.clip.folder}/${encodeMediaPath(hit.clip.video)}`;
    videoEl.onloadedmetadata = () => {
      videoEl.playbackRate = hit.clip.speed || 1;
      const vVol = Math.min(1, Math.max(0, hit.clip.volume ?? 1));
      videoEl.volume = vVol;
      videoEl.muted = vVol <= 0.001;
      videoEl.currentTime = hit.sourceTime;
      if (appState.isPlaying || autoPlay) videoEl.play().catch(() => {});
    };
  } else {
    videoEl.playbackRate = hit.clip.speed || 1;
    const vVol = Math.min(1, Math.max(0, hit.clip.volume ?? 1));
    videoEl.volume = vVol;
    videoEl.muted = vVol <= 0.001;
    if (Math.abs(videoEl.currentTime - hit.sourceTime) > 0.14) videoEl.currentTime = hit.sourceTime;
    if (autoPlay && videoEl.paused) videoEl.play().catch(() => {});
  }
  updateMonitorOverlays();
}

function updatePlayheadUI() {
  const px = getPxPerSec();
  document.getElementById("tl-playhead").style.left = `${GUTTER + appState.playhead * px}px`;
  document.getElementById("tc-now").textContent = fmtTime(appState.playhead);
  document.getElementById("tc-total").textContent = fmtTime(totalTimelineDur());
  updateMonitorOverlays();
  updateMonitorSubtitle();
}

function seekTimeline(t) {
  appState.playhead = Math.max(0, Math.min(totalTimelineDur(), t));
  updatePlayheadUI();
  syncMonitorToPlayhead(appState.isPlaying);
  syncAudioTracks(appState.isPlaying, true);
}

function stepTimeline(d) {
  seekTimeline(appState.playhead + d);
}

function togglePlay() {
  if (!appState.clips.length) return toast("Abra um projeto ou adicione um clipe.");
  const videoEl = document.getElementById("monitor-video");
  if (appState.isPlaying) {
    appState.isPlaying = false;
    videoEl.pause();
    stopAllTrackAudios();
    cancelAnimationFrame(rafId);
    document.getElementById("btn-play").textContent = "▶";
  } else {
    if (appState.playhead >= totalTimelineDur() - 0.05) appState.playhead = 0;
    appState.isPlaying = true;
    document.getElementById("btn-play").textContent = "⏸";
    syncMonitorToPlayhead(true);
    syncAudioTracks(true, true);
    tickPlayback();
  }
}

function tickPlayback() {
  if (!appState.isPlaying) return;
  const videoEl = document.getElementById("monitor-video");
  const hit = getClipAtTimelineTime(appState.playhead);
  if (!hit) return togglePlay();
  if (!videoEl.paused) {
    const localElapsed = (videoEl.currentTime - hit.clip.start) / (hit.clip.speed || 1);
    appState.playhead = Math.max(hit.clipStart, hit.clipStart + localElapsed);
    applyVideoTransform(getInterpolatedTransform(hit.clip, localElapsed));
    syncAudioTracks(true, false);
    if (videoEl.currentTime >= hit.clip.end - 0.04) {
      const nextTime = hit.clipStart + hit.clipDur + 0.01;
      if (nextTime >= totalTimelineDur()) {
        appState.playhead = totalTimelineDur();
        updatePlayheadUI();
        return togglePlay();
      }
      appState.playhead = nextTime;
      syncMonitorToPlayhead(true);
      syncAudioTracks(true, false);
    }
    updatePlayheadUI();
  }
  rafId = requestAnimationFrame(tickPlayback);
}

/* ===== Renderização da Timeline ===== */
async function fetchWaveform(folder, name) {
  const key = `${folder}::${name}`;
  if (appState.waveforms[key]) return;
  try {
    const res = await fetch(`/api/waveform/${folder}/${encodeMediaPath(name)}?samples=120`);
    if (res.ok) {
      appState.waveforms[key] = (await res.json()).peaks || [];
      renderTimeline();
    }
  } catch (_) {}
}

function renderTimeline() {
  const px = getPxPerSec();
  const total = Math.max(12, totalTimelineDur() + 5);
  const scrollW = document.getElementById("tl-scroll").clientWidth || 900;
  const laneW = Math.max(scrollW - GUTTER, Math.ceil(total * px));
  document.getElementById("tl-canvas").style.width = `${GUTTER + laneW}px`;

  // Régua
  const ruler = document.getElementById("tl-ruler");
  ruler.innerHTML = "";
  const step = px >= 80 ? 1 : px >= 40 ? 2 : 5;
  for (let t = 0; t <= total; t += step) {
    const tick = document.createElement("div");
    tick.className = "tl-tick";
    tick.style.left = `${t * px}px`;
    tick.textContent = fmtTime(t);
    ruler.appendChild(tick);
  }

  // Faixa T1 (Pílulas / Hooks / Textos — arrastáveis no tempo e com trim nas bordas, 60fps sem recriar DOM)
  const tLane = document.getElementById("lane-text");
  tLane.innerHTML = "";
  appState.overlays.forEach((ov) => {
    const el = document.createElement("div");
    const isSel = appState.selectedType === "overlay" && appState.selectedId === ov.id;
    el.className = `text-block ${isSel ? "selected" : ""}`;
    el.style.left = `${ov.t_start * px}px`;
    el.style.width = `${Math.max(36, (ov.t_end - ov.t_start) * px)}px`;
    el.innerHTML = `<div class="ov-trim ov-trim-l" data-oedge="left"></div><span>${ov.kind === "hook" ? "★ " : ""}${esc(ov.text)}</span><div class="ov-trim ov-trim-r" data-oedge="right"></div>`;
    el.addEventListener("mousedown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      appState.selectedType = "overlay";
      appState.selectedId = ov.id;
      document.querySelectorAll(".text-block.selected").forEach((x) => x.classList.remove("selected"));
      el.classList.add("selected");
      syncInspector();
      const edge = e.target.dataset ? e.target.dataset.oedge : null;
      startOverlayTimeDrag(e, el, ov, edge || "move", px);
    });
    tLane.appendChild(el);
  });

  // Faixa S1 (Legendas .ass / .srt — clicáveis e arrastáveis na timeline!)
  const sLane = document.getElementById("lane-subs");
  if (sLane) {
    sLane.innerHTML = "";
    const cues = appState.subtitleData?.cues || [];
    cues.forEach((cue, idx) => {
      const el = document.createElement("div");
      el.className = "sub-block";
      el.style.left = `${cue.start * px}px`;
      el.style.width = `${Math.max(20, (cue.end - cue.start) * px)}px`;
      el.title = `${cue.text} (${cue.start}s → ${cue.end}s)`;
      el.innerHTML = `<div class="ov-trim ov-trim-l" data-sedge="left"></div><span>${esc(cue.text)}</span><div class="ov-trim ov-trim-r" data-sedge="right"></div>`;
      el.addEventListener("mousedown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const edge = e.target.dataset ? e.target.dataset.sedge : null;
        startSubtitleCueDrag(e, el, cue, idx, edge || "move", px);
      });
      sLane.appendChild(el);
    });
  }

  // Faixa V1 (Vídeo + Filmstrip + Keyframes ◆ + Arrastar para reordenar)
  const vLane = document.getElementById("lane-video");
  vLane.innerHTML = "";
  let cursor = 0;
  appState.clips.forEach((clip, idx) => {
    const dur = clipOutDur(clip);
    const left = cursor * px;
    const width = Math.max(34, dur * px);
    const stripUrl = `/api/filmstrip/${clip.folder}/${encodeMediaPath(clip.video)}`;

    const el = document.createElement("div");
    const isSel = appState.selectedType === "clip" && appState.selectedId === clip.id;
    el.className = `clip-block ${isSel ? "selected" : ""}`;
    el.draggable = true;
    el.style.left = `${left}px`;
    el.style.width = `${width}px`;
    el.style.backgroundImage = `url("${stripUrl}")`;

    const kfHtml = (clip.keyframes || [])
      .map((kf) => `<div class="kf-diamond" style="left:${Math.min(width - 6, Math.max(6, kf.t * px))}px;" title="Keyframe ${kf.t}s (${kf.scale}x)"></div>`)
      .join("");

    el.innerHTML = `
      <div class="trim-handle trim-left" data-edge="left"></div>
      ${kfHtml}
      <div class="clip-label">#${idx + 1} ${esc(clip.video)} · ${dur.toFixed(1)}s</div>
      <div class="trim-handle trim-right" data-edge="right"></div>
    `;
    el.addEventListener("mousedown", (e) => {
      appState.selectedType = "clip";
      appState.selectedId = clip.id;
      syncInspector();
      const edge = e.target.dataset ? e.target.dataset.edge : null;
      if (edge) {
        e.preventDefault();
        e.stopPropagation();
        startTrim(e, clip, edge, px);
      } else {
        renderTimeline();
      }
    });
    el.addEventListener("dragstart", (e) => {
      draggedClipId = clip.id;
      el.classList.add("dragging-clip");
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", String(clip.id));
    });
    el.addEventListener("dragend", () => {
      draggedClipId = null;
      el.classList.remove("dragging-clip");
      document.querySelectorAll(".clip-block.drop-target").forEach((x) => x.classList.remove("drop-target"));
    });
    el.addEventListener("dragover", (e) => {
      if (draggedClipId !== null && draggedClipId !== clip.id) {
        e.preventDefault();
        el.classList.add("drop-target");
      }
    });
    el.addEventListener("dragleave", () => el.classList.remove("drop-target"));
    el.addEventListener("drop", (e) => {
      if (draggedClipId !== null && draggedClipId !== clip.id) {
        e.preventDefault();
        e.stopPropagation();
        el.classList.remove("drop-target");
        const fromIdx = appState.clips.findIndex((c) => c.id === draggedClipId);
        const toIdx = appState.clips.findIndex((c) => c.id === clip.id);
        if (fromIdx !== -1 && toIdx !== -1) {
          pushUndo();
          const [moved] = appState.clips.splice(fromIdx, 1);
          appState.clips.splice(toIdx, 0, moved);
          renderTimeline();
          syncMonitorToPlayhead(false);
          toast("Ordem dos clipes atualizada!");
        }
      }
    });
    vLane.appendChild(el);
    cursor += dur;
  });

  // Faixa A1 (Áudios / Narrações — arrastável horizontalmente em 60fps)
  const aLane = document.getElementById("lane-audio");
  aLane.innerHTML = "";
  if (appState.audios.length) {
    appState.audios.forEach((a) => {
      const w = Math.max(30, (a.duration || 4) * px);
      const blk = buildWaveBlock(a.t_start * px, w, `🎙 ${a.label} (${a.t_start.toFixed(1)}s)`, appState.waveforms[`${a.folder}::${a.file}`]);
      blk.addEventListener("mousedown", (e) => {
        e.preventDefault();
        e.stopPropagation();
        startAudioTimeDrag(e, blk, a, px);
      });
      aLane.appendChild(blk);
    });
  } else {
    let ac = 0;
    appState.clips.forEach((c) => {
      const d = clipOutDur(c);
      aLane.appendChild(buildWaveBlock(ac * px, Math.max(28, d * px), `${Math.round(c.volume * 100)}%`, appState.waveforms[`${c.folder}::${c.video}`]));
      ac += d;
    });
  }

  updatePlayheadUI();
}

function startSubtitleCueDrag(downEvt, el, cue, idx, mode, px) {
  const startX = downEvt.clientX;
  const oS = cue.start, oE = cue.end;
  let moved = false;
  el.style.cursor = "grabbing";

  const onMove = (ev) => {
    const dx = ev.clientX - startX;
    if (!moved && Math.abs(dx) < 3) return;
    moved = true;
    const dt = dx / px;
    if (mode === "move") {
      const dur = oE - oS;
      cue.start = Number(Math.max(0, oS + dt).toFixed(2));
      cue.end = Number((cue.start + dur).toFixed(2));
    } else if (mode === "left") {
      cue.start = Number(Math.max(0, Math.min(oE - 0.08, oS + dt)).toFixed(2));
    } else if (mode === "right") {
      cue.end = Number(Math.max(oS + 0.08, oE + dt).toFixed(2));
    }
    el.style.left = `${cue.start * px}px`;
    el.style.width = `${Math.max(20, (cue.end - cue.start) * px)}px`;
    updateMonitorSubtitle();
  };

  const onUp = () => {
    el.style.cursor = "grab";
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
    if (!moved) {
      seekTimeline(cue.start + 0.02);
      switchRail("legendas");
    } else {
      renderSubtitleEditorList();
      renderTimeline();
      saveSubtitles();
    }
  };
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

function startOverlayTimeDrag(downEvt, el, ov, mode, px) {
  const startX = downEvt.clientX;
  const oS = ov.t_start, oE = ov.t_end;
  let moved = false;
  el.style.cursor = "grabbing";

  const onMove = (ev) => {
    const dx = ev.clientX - startX;
    if (!moved && Math.abs(dx) < 3) return;
    if (!moved) { pushUndo(); moved = true; }
    const dt = dx / px;
    if (mode === "move") {
      const dur = oE - oS;
      ov.t_start = Number(Math.max(0, oS + dt).toFixed(2));
      ov.t_end = Number((ov.t_start + dur).toFixed(2));
    } else if (mode === "left") {
      ov.t_start = Number(Math.max(0, Math.min(oE - 0.3, oS + dt)).toFixed(2));
    } else if (mode === "right") {
      ov.t_end = Number(Math.max(oS + 0.3, oE + dt).toFixed(2));
    }
    el.style.left = `${ov.t_start * px}px`;
    el.style.width = `${Math.max(36, (ov.t_end - ov.t_start) * px)}px`;
    document.getElementById("ov-start").value = ov.t_start;
    document.getElementById("ov-end").value = ov.t_end;
    updateMonitorOverlays();
  };
  const onUp = () => {
    el.style.cursor = "grab";
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
    if (!moved) {
      seekTimeline(ov.t_start + 0.1);
    }
    renderOverlaysList();
    renderTimeline();
  };
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

function startAudioTimeDrag(downEvt, blk, aud, px) {
  const startX = downEvt.clientX;
  const orig = aud.t_start || 0;
  let moved = false;
  blk.style.cursor = "grabbing";
  const tagEl = blk.querySelector(".audio-tag");

  const onMove = (ev) => {
    const dx = ev.clientX - startX;
    if (!moved && Math.abs(dx) < 3) return;
    if (!moved) { pushUndo(); moved = true; }
    aud.t_start = Number(Math.max(0, orig + dx / px).toFixed(2));
    blk.style.left = `${aud.t_start * px}px`;
    if (tagEl) tagEl.textContent = `🎙 ${aud.label} (${aud.t_start.toFixed(1)}s)`;
  };
  const onUp = () => {
    blk.style.cursor = "grab";
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
    if (moved) {
      renderTimeline();
      syncAudioTracks(appState.isPlaying, true);
      toast(`Áudio movido para ${aud.t_start.toFixed(1)}s`);
    }
  };
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

function buildWaveBlock(leftPx, widthPx, label, peaks) {
  const wrap = document.createElement("div");
  wrap.className = "audio-block";
  wrap.style.left = `${leftPx}px`;
  wrap.style.width = `${widthPx}px`;
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(60, Math.min(1000, Math.round(widthPx)));
  canvas.height = 44;
  const ctx = canvas.getContext("2d");
  const pts = peaks?.length ? peaks : Array.from({ length: 50 }, (_, i) => 0.15 + 0.25 * Math.abs(Math.sin(i * 0.45)));
  const bw = canvas.width / pts.length;
  ctx.fillStyle = "rgba(52, 211, 153, 0.75)";
  pts.forEach((p, i) => {
    const h = Math.max(3, p * (canvas.height - 8));
    ctx.fillRect(i * bw, (canvas.height - h) / 2, Math.max(1, bw - 1), h);
  });
  const tag = document.createElement("div");
  tag.className = "audio-tag";
  tag.textContent = label;
  wrap.appendChild(canvas);
  wrap.appendChild(tag);
  return wrap;
}

function startTrim(downEvt, clip, edge, px) {
  const startX = downEvt.clientX;
  const oS = clip.start, oE = clip.end;
  let pushed = false;
  const onMove = (ev) => {
    if (!pushed) { pushUndo(); pushed = true; }
    const dt = ((ev.clientX - startX) / px) * (clip.speed || 1);
    if (edge === "left") clip.start = Math.max(0, Math.min(clip.end - 0.2, Number((oS + dt).toFixed(2))));
    else clip.end = Math.min(clip.duration, Math.max(clip.start + 0.2, Number((oE + dt).toFixed(2))));
    renderTimeline();
    syncInspector();
  };
  const onUp = () => {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
  };
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

/* ===== Inspetor Direito ===== */
function syncInspector() {
  const cBox = document.getElementById("insp-clip");
  const oBox = document.getElementById("insp-overlay");
  const eBox = document.getElementById("insp-empty");
  cBox.classList.add("hidden");
  oBox.classList.add("hidden");
  eBox.classList.add("hidden");

  if (appState.selectedType === "clip") {
    const c = appState.clips.find((x) => x.id === appState.selectedId);
    if (!c) return eBox.classList.remove("hidden");
    cBox.classList.remove("hidden");
    document.getElementById("insp-clip-name").textContent = c.video;
    document.getElementById("insp-clip-range").textContent = `${c.start.toFixed(1)}s → ${c.end.toFixed(1)}s · Final: ${clipOutDur(c).toFixed(1)}s`;
    document.getElementById("insp-in").value = c.start.toFixed(1);
    document.getElementById("insp-out").value = c.end.toFixed(1);
    const vp = Math.round((c.volume ?? 1) * 100);
    document.getElementById("insp-volume").value = vp;
    document.getElementById("insp-vol-label").textContent = `${vp}%`;
    document.querySelectorAll(".speed-pill").forEach((b) => b.classList.toggle("active", Number(b.dataset.speed) === Number(c.speed)));
    const kfEl = document.getElementById("kf-list");
    kfEl.innerHTML = (c.keyframes || [])
      .map((k, idx) => `<div class="kf-row"><span>◆ ${k.t}s · ${k.scale ?? 1}x · X:${k.x ?? 0}% Y:${k.y ?? 0}%</span><button class="chip" onclick="removeKeyframe(${idx})">×</button></div>`)
      .join("");
  } else if (appState.selectedType === "overlay") {
    const o = appState.overlays.find((x) => x.id === appState.selectedId);
    if (!o) return eBox.classList.remove("hidden");
    oBox.classList.remove("hidden");
    document.getElementById("ov-kind").value = o.kind;
    document.getElementById("ov-text").value = o.text;
    document.getElementById("ov-subtext").value = o.subtext || "";
    document.getElementById("ov-sub-wrap").classList.toggle("hidden", o.kind !== "hook");
    document.getElementById("ov-color").value = o.color || "blue";
    document.getElementById("ov-anim").value = o.animation || "none";
    document.getElementById("ov-start").value = o.t_start;
    document.getElementById("ov-end").value = o.t_end;
  } else {
    eBox.classList.remove("hidden");
  }
}

function setClipSpeed(s) {
  const c = appState.clips.find((x) => x.id === appState.selectedId);
  if (!c) return;
  c.speed = Number(s) || 1;
  syncInspector();
  renderTimeline();
}

function setClipVolume(pct) {
  const c = appState.clips.find((x) => x.id === appState.selectedId);
  if (!c) return;
  c.volume = (Number(pct) || 0) / 100;
  document.getElementById("insp-vol-label").textContent = `${pct}%`;
  renderTimeline();
}

function setClipBounds() {
  const c = appState.clips.find((x) => x.id === appState.selectedId);
  if (!c) return;
  const s = Math.max(0, Number(document.getElementById("insp-in").value) || 0);
  const e = Math.min(c.duration, Number(document.getElementById("insp-out").value) || c.duration);
  if (e > s + 0.1) {
    c.start = s;
    c.end = e;
    syncInspector();
    renderTimeline();
  }
}

function splitAtPlayhead() {
  const hit = getClipAtTimelineTime(appState.playhead);
  if (!hit) return toast("Posicione a agulha sobre um clipe.");
  const { clip, sourceTime } = hit;
  if (sourceTime <= clip.start + 0.15 || sourceTime >= clip.end - 0.15) return toast("Mova a agulha para o meio do clipe.");
  pushUndo();
  const idx = appState.clips.findIndex((c) => c.id === clip.id);
  const left = { ...clip, id: nextId++, end: Number(sourceTime.toFixed(2)), keyframes: [] };
  const right = { ...clip, id: nextId++, start: Number(sourceTime.toFixed(2)), keyframes: [] };
  appState.clips.splice(idx, 1, left, right);
  appState.selectedType = "clip";
  appState.selectedId = right.id;
  syncInspector();
  renderTimeline();
}

function duplicateSelected() {
  if (appState.selectedType !== "clip") return;
  const idx = appState.clips.findIndex((c) => c.id === appState.selectedId);
  if (idx === -1) return;
  pushUndo();
  const copy = { ...appState.clips[idx], id: nextId++, keyframes: [...(appState.clips[idx].keyframes || [])] };
  appState.clips.splice(idx + 1, 0, copy);
  appState.selectedId = copy.id;
  syncInspector();
  renderTimeline();
}

function moveSelected(dir) {
  if (appState.selectedType !== "clip") return;
  const idx = appState.clips.findIndex((c) => c.id === appState.selectedId);
  const t = idx + dir;
  if (idx === -1 || t < 0 || t >= appState.clips.length) return;
  pushUndo();
  const [item] = appState.clips.splice(idx, 1);
  appState.clips.splice(t, 0, item);
  renderTimeline();
}

function deleteSelected() {
  if (appState.selectedType === "overlay") return deleteSelectedOverlay();
  const idx = appState.clips.findIndex((c) => c.id === appState.selectedId);
  if (idx === -1) return;
  pushUndo();
  appState.clips.splice(idx, 1);
  appState.selectedId = appState.clips[Math.max(0, idx - 1)]?.id || null;
  appState.selectedType = appState.selectedId ? "clip" : null;
  syncInspector();
  renderTimeline();
  syncMonitorToPlayhead(false);
}

async function copyIaPrompt() {
  const pedido = document.getElementById("ia-pedido").value.trim() || "Melhore o ritmo e as pílulas deste projeto.";
  const prompt = `Edite o arquivo de projeto projetos/${appState.currentProjectFile || document.getElementById("project-name").value + ".edproj.json"}:\n${pedido}\n(Clipes: ${appState.clips.length}, Pílulas: ${appState.overlays.length}, Formato: ${appState.formato})`;
  try {
    await navigator.clipboard.writeText(prompt);
    toast("Prompt copiado! Cole (Ctrl+V) no chat.");
  } catch (_) {
    window.prompt("Copie o prompt:", prompt);
  }
}

/* ===== Sync Backend ===== */
function populateDropdowns() {
  const vozSel = document.getElementById("voz-select");
  if (!vozSel.options.length && appState.vozes.length) {
    vozSel.innerHTML = appState.vozes.map((v) => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join("");
  }
  const legSel = document.getElementById("leg-video");
  const prevLeg = legSel.value;
  const brutos = (appState.folders.brutos || []).filter((f) => f.kind === "video" || f.kind === "audio");
  legSel.innerHTML = brutos.length
    ? brutos.map((f) => `<option value="${esc(f.name)}">${esc(f.name)}</option>`).join("")
    : `<option value="">(Importe em Brutos)</option>`;
  if (prevLeg && brutos.some((f) => f.name === prevLeg)) legSel.value = prevLeg;

  const srtSel = document.getElementById("tl-legenda-srt");
  const srts = [
    ...(appState.folders.exportacao || []).filter((f) => f.kind === "subtitle").map((f) => ({ ...f, folder: "exportacao" })),
    ...(appState.folders.brutos || []).filter((f) => f.kind === "subtitle").map((f) => ({ ...f, folder: "brutos" })),
  ];
  srtSel.innerHTML =
    `<option value="">Nenhuma</option>` +
    srts.map((f) => `<option value="${f.folder}::${esc(f.name)}">${esc(f.name)}</option>`).join("");
  if (appState.subtitle) srtSel.value = `${appState.subtitle.folder}::${appState.subtitle.file}`;
}

function renderJobs() {
  const list = document.getElementById("jobs-list");
  const jobs = appState.jobs || [];
  const running = jobs.filter((j) => j.status === "running" || j.status === "queued").length;
  document.getElementById("jobs-indicator").classList.toggle("running", running > 0);
  document.getElementById("status-text").textContent = running > 0 ? `Renderizando (${running})...` : "Pronto";

  if (!jobs.length) {
    list.innerHTML = `<div class="insp-empty-msg">Nenhuma tarefa executada ainda.</div>`;
    return;
  }
  const labels = { queued: "Fila", running: "Rodando", done: "Pronto", error: "Erro" };
  list.innerHTML = jobs
    .map(
      (j) => `<div class="job-item"><div class="job-top"><span>${esc(j.title)}</span><span class="tag tag-${j.status}">${labels[j.status] || j.status}</span></div><pre class="job-log">${esc((j.logs || []).slice(-10).join("\n") || "Iniciando...")}</pre></div>`
    )
    .join("");
}

async function refreshOverview() {
  try {
    const res = await fetch("/api/overview");
    if (!res.ok) return;
    const data = await res.json();
    appState.folders = data.folders;
    appState.projects = data.projects || [];
    appState.tools = data.tools || [];
    appState.vozes = data.vozes || [];
    appState.jobs = data.jobs || [];
    renderProjectsList();
    renderToolsStatus();
    renderMediaGrid();
    populateDropdowns();
    renderJobs();
  } catch (_) {}
}

/* ===== Init ===== */
(function init() {
  document.querySelectorAll(".aspect-btn").forEach((btn) => btn.addEventListener("click", () => setAspect(btn.dataset.fmt)));

  const dropUpload = document.getElementById("drop-upload");
  dropUpload.addEventListener("dragover", (e) => { e.preventDefault(); dropUpload.classList.add("dragover"); });
  dropUpload.addEventListener("dragleave", () => dropUpload.classList.remove("dragover"));
  dropUpload.addEventListener("drop", (e) => { e.preventDefault(); dropUpload.classList.remove("dragover"); if (e.dataTransfer.files?.length) uploadToActiveFolder(e.dataTransfer.files); });

  const vLane = document.getElementById("lane-video");
  vLane.addEventListener("dragover", (e) => { e.preventDefault(); vLane.classList.add("dragover"); });
  vLane.addEventListener("dragleave", () => vLane.classList.remove("dragover"));
  vLane.addEventListener("drop", (e) => {
    e.preventDefault();
    vLane.classList.remove("dragover");
    try {
      const item = JSON.parse(e.dataTransfer.getData("application/json"));
      if (item.kind === "video") addClipToTimeline(item.folder, item.name);
    } catch (_) {}
  });

  const ruler = document.getElementById("tl-ruler");
  const seekEvt = (e) => { const r = ruler.getBoundingClientRect(); seekTimeline(Math.max(0, e.clientX - r.left) / getPxPerSec()); };
  ruler.addEventListener("mousedown", (e) => {
    seekEvt(e);
    const onMove = (ev) => seekEvt(ev);
    const onUp = () => { window.removeEventListener("mousemove", onMove); window.removeEventListener("mouseup", onUp); };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });

  document.getElementById("form-voz").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await fetch("/api/jobs/voz", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        nome: document.getElementById("voz-nome").value.trim() || "narracao",
        texto: document.getElementById("voz-texto").value.trim(),
        voz: document.getElementById("voz-select").value,
        velocidade: document.getElementById("voz-velocidade").value,
      }),
    });
    if (res.ok) { toast("Gerando voz e legenda..."); switchRail("fila"); refreshOverview(); }
  });

  document.getElementById("form-legendar").addEventListener("submit", async (e) => {
    e.preventDefault();
    const video = document.getElementById("leg-video").value;
    if (!video) return toast("Importe um vídeo em Brutos primeiro.");
    const res = await fetch("/api/jobs/legendar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        video,
        modelo: document.getElementById("leg-modelo").value,
        estilo: document.getElementById("leg-estilo").value,
        formato: appState.formato,
        queimar: document.getElementById("leg-queimar").checked,
      }),
    });
    if (res.ok) { toast("Whisper transcrevendo..."); switchRail("fila"); refreshOverview(); }
  });

  document.getElementById("form-motion").addEventListener("submit", async (e) => {
    e.preventDefault();
    const titulo = document.getElementById("mot-titulo").value.trim();
    const res = await fetch("/api/tools/motion-card", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        nome: titulo.toLowerCase().replace(/[^\w]+/g, "_") || "vinheta",
        titulo,
        subtitulo: document.getElementById("mot-sub").value.trim(),
        cor_destaque: document.getElementById("mot-cor").value,
        duracao: Number(document.getElementById("mot-dur").value) || 3.5,
        formato: appState.formato === "original" ? "vertical" : appState.formato,
      }),
    });
    if (res.ok) { toast("Gerando vinheta Motion em Brutos/..."); switchRail("fila"); refreshOverview(); }
  });

  window.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      if (e.shiftKey) redoAction();
      else undoAction();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
      e.preventDefault();
      redoAction();
      return;
    }
    if (e.code === "Space") { e.preventDefault(); togglePlay(); }
    else if (e.key === "s" || e.key === "S") { e.preventDefault(); splitAtPlayhead(); }
    else if (e.key === "k" || e.key === "K") { e.preventDefault(); addKeyframeAtPlayhead(); }
    else if (e.key === "Delete") { e.preventDefault(); deleteSelected(); }
  });

  renderTimeline();
  refreshOverview();
  setInterval(refreshOverview, 2500);
})();
