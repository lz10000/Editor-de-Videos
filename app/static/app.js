const GUTTER = 86;

const appState = {
  folders: { brutos: [], referencia: [], exportacao: [] },
  vozes: [],
  jobs: [],
  activeFolder: "brutos",
  formato: "original",
  // Timeline multi-clipe: [{ id, folder, video, duration, start, end, speed, volume }]
  clips: [],
  selectedId: null,
  playhead: 0, // tempo na sequencia final (segundos)
  isPlaying: false,
  waveforms: {}, // key -> peaks[]
};

let nextClipId = 1;
let rafId = null;
let loadedVideoKey = null;

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(window._t);
  window._t = setTimeout(() => el.classList.add("hidden"), 3200);
}

function esc(str) {
  return String(str)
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
  return Number(document.getElementById("tl-zoom").value) || 70;
}

/* ===== Navegação Rail & Mídia ===== */
function switchRail(name) {
  document.querySelectorAll(".rail-btn").forEach((b) => b.classList.toggle("active", b.dataset.rail === name));
  document.querySelectorAll(".drawer-pane").forEach((p) => p.classList.toggle("active", p.id === `rail-${name}`));
}

function switchMediaFolder(folder) {
  appState.activeFolder = folder;
  document.querySelectorAll(".subtab").forEach((b) => b.classList.toggle("active", b.dataset.folder === folder));
  renderMediaGrid();
}

function renderMediaGrid() {
  const grid = document.getElementById("media-grid");
  const files = appState.folders[appState.activeFolder] || [];
  if (files.length === 0) {
    grid.innerHTML = `<div style="grid-column:1/-1;color:var(--muted);text-align:center;padding:24px 8px;">Pasta vazia. Clique acima ou arraste arquivos aqui.</div>`;
    return;
  }

  grid.innerHTML = files
    .map((f) => {
      const thumbUrl = f.kind === "video"
        ? `/api/thumb/${appState.activeFolder}/${encodeURIComponent(f.name)}`
        : f.kind === "image"
          ? f.url
          : null;
      const ico = f.kind === "audio" ? "🎵" : f.kind === "subtitle" ? "💬" : "📄";
      const thumbHtml = thumbUrl
        ? `<img src="${thumbUrl}" loading="lazy" alt="" />`
        : `<span class="kind-icon">${ico}</span>`;

      const addBtn =
        f.kind === "video"
          ? `<button class="media-add-btn" title="Adicionar na timeline" onclick="event.stopPropagation(); addClipToTimeline('${appState.activeFolder}', '${esc(f.name)}')">+</button>`
          : f.kind === "audio"
            ? `<button class="media-add-btn" title="Usar na faixa de áudio A1" onclick="event.stopPropagation(); setExtraAudio('${appState.activeFolder}', '${esc(f.name)}')">+</button>`
            : f.kind === "subtitle"
              ? `<button class="media-add-btn" title="Usar legenda .srt" onclick="event.stopPropagation(); setExtraSrt('${appState.activeFolder}', '${esc(f.name)}')">+</button>`
              : "";

      return `
      <div class="media-card" draggable="${f.kind === "video"}" data-folder="${appState.activeFolder}" data-name="${esc(f.name)}" data-kind="${f.kind}" ondragstart="onMediaDragStart(event)">
        <div class="media-thumb">
          ${thumbHtml}
          <button class="media-del-btn" title="Excluir" onclick="event.stopPropagation(); deleteMediaFile('${appState.activeFolder}', '${esc(f.name)}')">×</button>
          ${addBtn}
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
  const card = e.currentTarget;
  e.dataTransfer.setData(
    "application/json",
    JSON.stringify({ folder: card.dataset.folder, name: card.dataset.name, kind: card.dataset.kind })
  );
}

async function uploadToActiveFolder(fileList) {
  if (!fileList || fileList.length === 0) return;
  const fd = new FormData();
  for (const f of fileList) fd.append("files", f);
  toast(`Enviando ${fileList.length} arquivo(s)...`);
  const res = await fetch(`/api/files/${appState.activeFolder}`, { method: "POST", body: fd });
  if (res.ok) {
    toast("Arquivo(s) importado(s)!");
    await refreshOverview();
  } else {
    toast("Erro ao enviar arquivo.");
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

function setExtraAudio(folder, name) {
  const sel = document.getElementById("tl-audio-extra");
  sel.value = `${folder}::${name}`;
  onAudioTrackChange();
  toast(`Áudio "${name}" adicionado na faixa A1.`);
}

function setExtraSrt(folder, name) {
  const sel = document.getElementById("tl-legenda-srt");
  sel.value = `${folder}::${name}`;
  renderTimeline();
  toast(`Legenda "${name}" ativada na faixa T1.`);
}

/* ===== Timeline Multi-Clipe ===== */
async function addClipToTimeline(folder, name) {
  const res = await fetch(`/api/probe/${folder}/${encodeURIComponent(name)}`);
  if (!res.ok) return toast("Não foi possível ler o vídeo.");
  const info = await res.json();
  const clip = {
    id: nextClipId++,
    folder,
    video: name,
    duration: info.duration || 1,
    start: 0,
    end: info.duration || 1,
    speed: 1.0,
    volume: 1.0,
  };
  appState.clips.push(clip);
  appState.selectedId = clip.id;

  if (appState.clips.length === 1) {
    document.getElementById("project-name").value = `${name.replace(/\.[^.]+$/, "")}_editado`;
    document.getElementById("tl-texto-ini").value = 0;
    document.getElementById("tl-texto-fim").value = Math.max(5, Math.ceil(info.duration || 10));
    seekTimeline(0);
  }
  fetchWaveform(folder, name);
  renderTimeline();
  syncInspector();
  toast(`"${name}" adicionado na timeline.`);
}

async function fetchWaveform(folder, name) {
  const key = `${folder}::${name}`;
  if (appState.waveforms[key]) return;
  try {
    const res = await fetch(`/api/waveform/${folder}/${encodeURIComponent(name)}?samples=120`);
    if (res.ok) {
      const data = await res.json();
      appState.waveforms[key] = data.peaks || [];
      renderTimeline();
    }
  } catch (_) {}
}

function onAudioTrackChange() {
  const val = document.getElementById("tl-audio-extra").value;
  if (val && val.includes("::")) {
    const [folder, name] = val.split("::");
    fetchWaveform(folder, name);
  }
  renderTimeline();
}

function getClipAtTimelineTime(t) {
  let cursor = 0;
  for (const c of appState.clips) {
    const dur = clipOutDur(c);
    if (t >= cursor && t <= cursor + dur + 0.001) {
      const localOffset = Math.max(0, t - cursor);
      const sourceTime = Math.min(c.end, c.start + localOffset * (c.speed || 1));
      return { clip: c, clipStart: cursor, clipDur: dur, sourceTime };
    }
    cursor += dur;
  }
  return null;
}

function syncMonitorToPlayhead(autoPlay = false) {
  const videoEl = document.getElementById("monitor-video");
  const emptyEl = document.getElementById("monitor-empty");
  const badge = document.getElementById("active-clip-badge");

  if (appState.clips.length === 0) {
    emptyEl.classList.remove("hidden");
    videoEl.removeAttribute("src");
    badge.textContent = "Sem clipes";
    updateMonitorOverlay();
    return;
  }
  emptyEl.classList.add("hidden");

  const hit = getClipAtTimelineTime(appState.playhead) || getClipAtTimelineTime(0);
  if (!hit) return;

  const key = `${hit.clip.folder}::${hit.clip.video}`;
  badge.textContent = `${hit.clip.video} (${hit.clip.speed}x)`;

  if (loadedVideoKey !== key) {
    loadedVideoKey = key;
    videoEl.src = `/api/media/${hit.clip.folder}/${encodeURIComponent(hit.clip.video)}`;
    videoEl.onloadedmetadata = () => {
      videoEl.playbackRate = hit.clip.speed || 1;
      videoEl.volume = Math.min(1, hit.clip.volume ?? 1);
      videoEl.currentTime = hit.sourceTime;
      if (appState.isPlaying || autoPlay) videoEl.play().catch(() => {});
    };
  } else {
    videoEl.playbackRate = hit.clip.speed || 1;
    videoEl.volume = Math.min(1, hit.clip.volume ?? 1);
    if (Math.abs(videoEl.currentTime - hit.sourceTime) > 0.12) {
      videoEl.currentTime = hit.sourceTime;
    }
    if (autoPlay && videoEl.paused) videoEl.play().catch(() => {});
  }
  updateMonitorOverlay();
}

function updatePlayheadUI() {
  const px = getPxPerSec();
  const total = totalTimelineDur();
  document.getElementById("tl-playhead").style.left = `${GUTTER + appState.playhead * px}px`;
  document.getElementById("tc-now").textContent = fmtTime(appState.playhead);
  document.getElementById("tc-total").textContent = fmtTime(total);
  updateMonitorOverlay();
}

function updateMonitorOverlay() {
  const el = document.getElementById("monitor-overlay");
  const txt = document.getElementById("tl-texto").value.trim();
  const pos = document.getElementById("tl-texto-pos").value;
  const ini = Number(document.getElementById("tl-texto-ini").value) || 0;
  const fim = Number(document.getElementById("tl-texto-fim").value) || 0;
  const inRange = appState.clips.length === 0 || (appState.playhead >= ini && appState.playhead <= fim);
  if (txt && inRange) {
    el.textContent = txt;
    el.className = `monitor-overlay pos-${pos}`;
  } else {
    el.className = "monitor-overlay hidden";
  }
}

function seekTimeline(t) {
  const total = totalTimelineDur();
  appState.playhead = Math.max(0, Math.min(total, t));
  updatePlayheadUI();
  syncMonitorToPlayhead(false);
}

function stepTimeline(delta) {
  seekTimeline(appState.playhead + delta);
}

function togglePlay() {
  if (appState.clips.length === 0) return toast("Adicione um vídeo na timeline primeiro.");
  const videoEl = document.getElementById("monitor-video");
  if (appState.isPlaying) {
    appState.isPlaying = false;
    videoEl.pause();
    cancelAnimationFrame(rafId);
    document.getElementById("btn-play").textContent = "▶";
  } else {
    if (appState.playhead >= totalTimelineDur() - 0.05) {
      appState.playhead = 0;
    }
    appState.isPlaying = true;
    document.getElementById("btn-play").textContent = "⏸";
    syncMonitorToPlayhead(true);
    tickPlayback();
  }
}

function tickPlayback() {
  if (!appState.isPlaying) return;
  const videoEl = document.getElementById("monitor-video");
  const hit = getClipAtTimelineTime(appState.playhead);
  if (!hit) {
    togglePlay();
    return;
  }

  if (!videoEl.paused) {
    const localElapsed = (videoEl.currentTime - hit.clip.start) / (hit.clip.speed || 1);
    appState.playhead = Math.max(hit.clipStart, hit.clipStart + localElapsed);
    if (videoEl.currentTime >= hit.clip.end - 0.04) {
      const nextTime = hit.clipStart + hit.clipDur + 0.01;
      if (nextTime >= totalTimelineDur()) {
        appState.playhead = totalTimelineDur();
        updatePlayheadUI();
        togglePlay();
        return;
      }
      appState.playhead = nextTime;
      syncMonitorToPlayhead(true);
    }
    updatePlayheadUI();
  }
  rafId = requestAnimationFrame(tickPlayback);
}

/* ===== Renderização da Timeline (Régua + Filmstrip + Waveform) ===== */
function renderTimeline() {
  const px = getPxPerSec();
  const total = Math.max(10, totalTimelineDur() + 4);
  const scrollW = document.getElementById("tl-scroll").clientWidth || 900;
  const laneW = Math.max(scrollW - GUTTER, Math.ceil(total * px));
  document.getElementById("tl-canvas").style.width = `${GUTTER + laneW}px`;

  // Régua
  const ruler = document.getElementById("tl-ruler");
  ruler.innerHTML = "";
  const step = px >= 90 ? 1 : px >= 50 ? 2 : 5;
  for (let t = 0; t <= total; t += step) {
    const tick = document.createElement("div");
    tick.className = "tl-tick";
    tick.style.left = `${t * px}px`;
    tick.textContent = fmtTime(t);
    ruler.appendChild(tick);
  }

  // Faixa V1 (Vídeo com filmstrip)
  const vLane = document.getElementById("lane-video");
  vLane.innerHTML = "";
  let cursor = 0;
  appState.clips.forEach((clip, idx) => {
    const dur = clipOutDur(clip);
    const left = cursor * px;
    const width = Math.max(28, dur * px);
    const stripUrl = `/api/filmstrip/${clip.folder}/${encodeURIComponent(clip.video)}`;

    const el = document.createElement("div");
    el.className = `clip-block ${clip.id === appState.selectedId ? "selected" : ""}`;
    el.style.left = `${left}px`;
    el.style.width = `${width}px`;
    el.style.backgroundImage = `url("${stripUrl}")`;
    el.innerHTML = `
      <div class="trim-handle trim-left" data-edge="left"></div>
      <div class="clip-label">#${idx + 1} ${esc(clip.video)} · ${dur.toFixed(1)}s (${clip.speed}x)</div>
      <div class="trim-handle trim-right" data-edge="right"></div>
    `;
    el.addEventListener("mousedown", (e) => {
      appState.selectedId = clip.id;
      syncInspector();
      const edge = e.target.dataset ? e.target.dataset.edge : null;
      if (edge) {
        e.stopPropagation();
        startTrim(e, clip, edge, px);
      } else {
        renderTimeline();
      }
    });
    vLane.appendChild(el);
    cursor += dur;
  });

  // Faixa A1 (Áudio com Waveform real)
  const aLane = document.getElementById("lane-audio");
  aLane.innerHTML = "";
  const extraAudioVal = document.getElementById("tl-audio-extra").value;
  if (extraAudioVal && extraAudioVal.includes("::")) {
    const [f, n] = extraAudioVal.split("::");
    const w = Math.max(120, Math.max(totalTimelineDur(), 6) * px);
    aLane.appendChild(buildWaveBlock(0, w, `🎙 ${n}`, appState.waveforms[extraAudioVal]));
  } else if (appState.clips.length > 0) {
    let ac = 0;
    appState.clips.forEach((clip) => {
      const dur = clipOutDur(clip);
      const w = Math.max(28, dur * px);
      const key = `${clip.folder}::${clip.video}`;
      aLane.appendChild(buildWaveBlock(ac * px, w, `${Math.round(clip.volume * 100)}%`, appState.waveforms[key]));
      ac += dur;
    });
  }

  // Faixa T1 (Texto / Legenda)
  const tLane = document.getElementById("lane-text");
  tLane.innerHTML = "";
  const txt = document.getElementById("tl-texto").value.trim();
  const srt = document.getElementById("tl-legenda-srt").value;
  if (txt) {
    const ini = Math.max(0, Number(document.getElementById("tl-texto-ini").value) || 0);
    const fim = Math.max(ini + 0.5, Number(document.getElementById("tl-texto-fim").value) || 5);
    const el = document.createElement("div");
    el.className = "text-block";
    el.style.left = `${ini * px}px`;
    el.style.width = `${Math.max(40, (fim - ini) * px)}px`;
    el.textContent = `T: ${txt}`;
    tLane.appendChild(el);
  }
  if (srt) {
    const w = Math.max(120, Math.max(totalTimelineDur(), 6) * px);
    const el = document.createElement("div");
    el.className = "text-block";
    el.style.left = "0px";
    el.style.width = `${w}px`;
    el.style.background = "rgba(99, 102, 241, 0.22)";
    el.style.borderColor = "rgba(99, 102, 241, 0.7)";
    el.style.color = "#c7d2fe";
    el.textContent = `SRT: ${srt.split("::")[1]}`;
    tLane.appendChild(el);
  }

  updatePlayheadUI();
}

function buildWaveBlock(leftPx, widthPx, label, peaks) {
  const wrap = document.createElement("div");
  wrap.className = "audio-block";
  wrap.style.left = `${leftPx}px`;
  wrap.style.width = `${widthPx}px`;

  const canvas = document.createElement("canvas");
  canvas.width = Math.max(60, Math.min(1200, Math.round(widthPx)));
  canvas.height = 44;
  const ctx = canvas.getContext("2d");
  const pts = peaks && peaks.length ? peaks : Array.from({ length: 60 }, (_, i) => 0.15 + 0.25 * Math.abs(Math.sin(i * 0.45)));
  const barW = canvas.width / pts.length;
  ctx.fillStyle = "rgba(52, 211, 153, 0.75)";
  pts.forEach((p, i) => {
    const h = Math.max(3, p * (canvas.height - 8));
    ctx.fillRect(i * barW, (canvas.height - h) / 2, Math.max(1, barW - 1), h);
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
  const origStart = clip.start;
  const origEnd = clip.end;

  function onMove(ev) {
    const dt = ((ev.clientX - startX) / px) * (clip.speed || 1);
    if (edge === "left") {
      clip.start = Math.max(0, Math.min(clip.end - 0.2, Number((origStart + dt).toFixed(2))));
    } else {
      clip.end = Math.min(clip.duration, Math.max(clip.start + 0.2, Number((origEnd + dt).toFixed(2))));
    }
    renderTimeline();
    syncInspector();
  }
  function onUp() {
    window.removeEventListener("mousemove", onMove);
    window.removeEventListener("mouseup", onUp);
  }
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onUp);
}

/* ===== Ferramentas de Corte & Inspetor ===== */
function getSelectedClip() {
  return appState.clips.find((c) => c.id === appState.selectedId) || null;
}

function syncInspector() {
  const clip = getSelectedClip();
  const box = document.getElementById("insp-clip");
  const empty = document.getElementById("insp-empty");
  if (!clip) {
    box.classList.add("hidden");
    empty.classList.remove("hidden");
    return;
  }
  box.classList.remove("hidden");
  empty.classList.add("hidden");
  document.getElementById("insp-clip-name").textContent = clip.video;
  document.getElementById("insp-clip-range").textContent =
    `${clip.start.toFixed(1)}s → ${clip.end.toFixed(1)}s · Final: ${clipOutDur(clip).toFixed(1)}s`;
  document.getElementById("insp-in").value = clip.start.toFixed(1);
  document.getElementById("insp-out").value = clip.end.toFixed(1);
  const volPct = Math.round((clip.volume ?? 1) * 100);
  document.getElementById("insp-volume").value = volPct;
  document.getElementById("insp-vol-label").textContent = `${volPct}%`;
  document.querySelectorAll(".speed-pill").forEach((b) =>
    b.classList.toggle("active", Number(b.dataset.speed) === Number(clip.speed))
  );
}

function setClipSpeed(speed) {
  const c = getSelectedClip();
  if (!c) return;
  c.speed = Number(speed) || 1;
  syncInspector();
  renderTimeline();
}

function setClipVolume(pct) {
  const c = getSelectedClip();
  if (!c) return;
  c.volume = (Number(pct) || 0) / 100;
  document.getElementById("insp-vol-label").textContent = `${pct}%`;
  renderTimeline();
}

function setClipBounds() {
  const c = getSelectedClip();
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
  if (!hit) return toast("Posicione a agulha sobre um clipe para dividir.");
  const { clip, sourceTime } = hit;
  if (sourceTime <= clip.start + 0.15 || sourceTime >= clip.end - 0.15) {
    return toast("Mova a agulha para o meio do clipe para dividir.");
  }
  const idx = appState.clips.findIndex((c) => c.id === clip.id);
  const left = { ...clip, id: nextClipId++, end: Number(sourceTime.toFixed(2)) };
  const right = { ...clip, id: nextClipId++, start: Number(sourceTime.toFixed(2)) };
  appState.clips.splice(idx, 1, left, right);
  appState.selectedId = right.id;
  syncInspector();
  renderTimeline();
  toast(`Corte feito em ${fmtTime(appState.playhead)}.`);
}

function duplicateSelected() {
  const idx = appState.clips.findIndex((c) => c.id === appState.selectedId);
  if (idx === -1) return;
  const copy = { ...appState.clips[idx], id: nextClipId++ };
  appState.clips.splice(idx + 1, 0, copy);
  appState.selectedId = copy.id;
  syncInspector();
  renderTimeline();
}

function moveSelected(dir) {
  const idx = appState.clips.findIndex((c) => c.id === appState.selectedId);
  const target = idx + dir;
  if (idx === -1 || target < 0 || target >= appState.clips.length) return;
  const [item] = appState.clips.splice(idx, 1);
  appState.clips.splice(target, 0, item);
  renderTimeline();
}

function deleteSelected() {
  const idx = appState.clips.findIndex((c) => c.id === appState.selectedId);
  if (idx === -1) return;
  appState.clips.splice(idx, 1);
  appState.selectedId = appState.clips[Math.max(0, idx - 1)]?.id || null;
  syncInspector();
  renderTimeline();
  syncMonitorToPlayhead(false);
}

function applyTextPreset(txt, pos) {
  document.getElementById("tl-texto").value = txt;
  document.getElementById("tl-texto-pos").value = pos;
  if (txt) {
    const ini = Number(document.getElementById("tl-texto-ini").value) || 0;
    const fim = Number(document.getElementById("tl-texto-fim").value) || 0;
    if (appState.playhead < ini || appState.playhead > fim) {
      setTextFullVideo();
      return;
    }
  }
  renderTimeline();
  updateMonitorOverlay();
}

function setTextOnPlayhead() {
  const start = Number(appState.playhead.toFixed(1));
  const end = Number((start + 5).toFixed(1));
  document.getElementById("tl-texto-ini").value = start;
  document.getElementById("tl-texto-fim").value = end;
  renderTimeline();
  updateMonitorOverlay();
}

function setTextFullVideo() {
  const total = Math.max(5, Math.ceil(totalTimelineDur() || 10));
  document.getElementById("tl-texto-ini").value = 0;
  document.getElementById("tl-texto-fim").value = total;
  renderTimeline();
  updateMonitorOverlay();
}

function setIaPreset(kind) {
  const el = document.getElementById("ia-pedido");
  if (kind === "publicitario") {
    el.value = "Transforme este vídeo em um anúncio dinâmico vertical (9:16), gere uma narração publicitária com voz PT-BR e adicione legendas automáticas chamativas.";
  } else if (kind === "explicativo") {
    el.value = "Edite como vídeo explicativo limpo, gere legendas automáticas com Whisper e melhore o ritmo removendo pausas longas.";
  } else if (kind === "silencios") {
    el.value = "Remova automaticamente os silêncios/pausas longas do vídeo usando FFmpeg e exporte a versão enxuta em exportação/.";
  }
}

async function copyIaPrompt() {
  const pedido = document.getElementById("ia-pedido").value.trim() || "Edite este vídeo deixando mais dinâmico, com voz e legendas automáticas.";
  const clipList = appState.clips.length
    ? appState.clips.map((c, i) => `  ${i + 1}. ${c.folder}/${c.video} (${c.start}s -> ${c.end}s, ${c.speed}x, vol ${Math.round(c.volume * 100)}%)`).join("\n")
    : "  (nenhum clipe na timeline ainda; veja os arquivos em videos brutos/)";
  const prompt = [
    `Pedido de edição no projeto "${document.getElementById("project-name").value}":`,
    pedido,
    "",
    `Formato selecionado: ${appState.formato}`,
    `Clipes na timeline:\n${clipList}`,
  ].join("\n");

  try {
    await navigator.clipboard.writeText(prompt);
    toast("Prompt copiado! Cole (Ctrl+V) no chat do Antigravity.");
  } catch (_) {
    prompt("Copie o prompt abaixo:", prompt);
  }
}

/* ===== Exportar Timeline ===== */
async function exportTimeline() {
  if (appState.clips.length === 0) {
    return toast("Adicione pelo menos um vídeo na timeline antes de exportar.");
  }
  const audioVal = document.getElementById("tl-audio-extra").value;
  const srtVal = document.getElementById("tl-legenda-srt").value;
  const payload = {
    nome: document.getElementById("project-name").value.trim() || "video_editado",
    clipes: appState.clips.map((c) => ({
      folder: c.folder,
      video: c.video,
      start: c.start,
      end: c.end,
      speed: c.speed,
      volume: c.volume,
    })),
    formato: appState.formato,
    fade: document.getElementById("tl-fade").checked,
    texto_overlay: document.getElementById("tl-texto").value.trim() || null,
    texto_posicao: document.getElementById("tl-texto-pos").value,
    texto_inicio: Number(document.getElementById("tl-texto-ini").value) || 0,
    texto_fim: Number(document.getElementById("tl-texto-fim").value) || 5,
    audio_extra_folder: audioVal ? audioVal.split("::")[0] : null,
    audio_extra: audioVal ? audioVal.split("::")[1] : null,
    legenda_folder: srtVal ? srtVal.split("::")[0] : null,
    legenda_srt: srtVal ? srtVal.split("::")[1] : null,
    estilo_legenda: document.getElementById("leg-estilo").value || "publicitario",
  };

  const res = await fetch("/api/jobs/editar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    toast("Exportação iniciada! Acompanhe na aba Fila.");
    switchRail("fila");
    await refreshOverview();
  } else {
    const err = await res.json();
    toast(err.detail || "Erro ao exportar.");
  }
}

/* ===== Sync Backend (Arquivos, Vozes, Jobs) ===== */
function populateDropdowns() {
  const vozSel = document.getElementById("voz-select");
  if (vozSel.options.length === 0 && appState.vozes.length) {
    vozSel.innerHTML = appState.vozes.map((v) => `<option value="${esc(v.id)}">${esc(v.label)}</option>`).join("");
  }

  const legSel = document.getElementById("leg-video");
  const prevLeg = legSel.value;
  const brutos = (appState.folders.brutos || []).filter((f) => f.kind === "video" || f.kind === "audio");
  legSel.innerHTML = brutos.length
    ? brutos.map((f) => `<option value="${esc(f.name)}">${esc(f.name)}</option>`).join("")
    : `<option value="">(Importe um vídeo em Brutos)</option>`;
  if (prevLeg && brutos.some((f) => f.name === prevLeg)) legSel.value = prevLeg;

  const audSel = document.getElementById("tl-audio-extra");
  const prevAud = audSel.value;
  const audios = [
    ...(appState.folders.exportacao || []).filter((f) => f.kind === "audio").map((f) => ({ ...f, folder: "exportacao" })),
    ...(appState.folders.brutos || []).filter((f) => f.kind === "audio").map((f) => ({ ...f, folder: "brutos" })),
  ];
  audSel.innerHTML =
    `<option value="">Nenhum áudio extra</option>` +
    audios.map((f) => `<option value="${f.folder}::${esc(f.name)}">${esc(f.name)}</option>`).join("");
  if (prevAud) audSel.value = prevAud;

  const srtSel = document.getElementById("tl-legenda-srt");
  const prevSrt = srtSel.value;
  const srts = [
    ...(appState.folders.exportacao || []).filter((f) => f.kind === "subtitle").map((f) => ({ ...f, folder: "exportacao" })),
    ...(appState.folders.brutos || []).filter((f) => f.kind === "subtitle").map((f) => ({ ...f, folder: "brutos" })),
  ];
  srtSel.innerHTML =
    `<option value="">Nenhuma</option>` +
    srts.map((f) => `<option value="${f.folder}::${esc(f.name)}">${esc(f.name)}</option>`).join("");
  if (prevSrt) srtSel.value = prevSrt;
}

function renderJobs() {
  const list = document.getElementById("jobs-list");
  const jobs = appState.jobs || [];
  const running = jobs.filter((j) => j.status === "running" || j.status === "queued").length;
  const pill = document.getElementById("jobs-indicator");
  pill.classList.toggle("running", running > 0);
  document.getElementById("status-text").textContent = running > 0 ? `Renderizando (${running})...` : "Pronto";

  if (jobs.length === 0) {
    list.innerHTML = `<div style="color:var(--muted);font-size:12px;">Nenhuma tarefa executada ainda.</div>`;
    return;
  }

  const labels = { queued: "Fila", running: "Rodando", done: "Pronto", error: "Erro" };
  list.innerHTML = jobs
    .map((j) => {
      const log = (j.logs || []).slice(-10).join("\n") || "Iniciando...";
      return `
      <div class="job-item">
        <div class="job-top">
          <span>${esc(j.title)}</span>
          <span class="tag tag-${j.status}">${labels[j.status] || j.status}</span>
        </div>
        <pre class="job-log">${esc(log)}</pre>
      </div>`;
    })
    .join("");
}

async function refreshOverview() {
  try {
    const res = await fetch("/api/overview");
    if (!res.ok) return;
    const data = await res.json();
    appState.folders = data.folders;
    appState.vozes = data.vozes;
    appState.jobs = data.jobs;
    renderMediaGrid();
    populateDropdowns();
    renderJobs();
  } catch (_) {}
}

/* ===== Eventos Globais ===== */
(function init() {
  // Proporção do monitor
  document.querySelectorAll(".aspect-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      appState.formato = btn.dataset.fmt;
      document.querySelectorAll(".aspect-btn").forEach((b) => b.classList.toggle("active", b === btn));
      const frame = document.getElementById("stage-frame");
      frame.className = `stage-frame ratio-${appState.formato}`;
    });
  });

  // Upload por drag & drop na aba Mídia
  const dropUpload = document.getElementById("drop-upload");
  dropUpload.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropUpload.classList.add("dragover");
  });
  dropUpload.addEventListener("dragleave", () => dropUpload.classList.remove("dragover"));
  dropUpload.addEventListener("drop", (e) => {
    e.preventDefault();
    dropUpload.classList.remove("dragover");
    if (e.dataTransfer.files?.length) uploadToActiveFolder(e.dataTransfer.files);
  });

  // Drag & drop de vídeos da Mídia para a faixa V1
  const vLane = document.getElementById("lane-video");
  vLane.addEventListener("dragover", (e) => {
    e.preventDefault();
    vLane.classList.add("dragover");
  });
  vLane.addEventListener("dragleave", () => vLane.classList.remove("dragover"));
  vLane.addEventListener("drop", (e) => {
    e.preventDefault();
    vLane.classList.remove("dragover");
    const raw = e.dataTransfer.getData("application/json");
    if (!raw) return;
    try {
      const item = JSON.parse(raw);
      if (item.kind === "video") addClipToTimeline(item.folder, item.name);
    } catch (_) {}
  });

  // Arrastar agulha na régua
  const ruler = document.getElementById("tl-ruler");
  const seekEvt = (e) => {
    const rect = ruler.getBoundingClientRect();
    const x = Math.max(0, e.clientX - rect.left);
    seekTimeline(x / getPxPerSec());
  };
  ruler.addEventListener("mousedown", (e) => {
    seekEvt(e);
    const onMove = (ev) => seekEvt(ev);
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });

  // Formulários Voz e Whisper
  document.getElementById("form-voz").addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      nome: document.getElementById("voz-nome").value.trim() || "narracao",
      texto: document.getElementById("voz-texto").value.trim(),
      voz: document.getElementById("voz-select").value,
      velocidade: document.getElementById("voz-velocidade").value,
    };
    const res = await fetch("/api/jobs/voz", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      toast("Gerando narração e legenda...");
      switchRail("fila");
      refreshOverview();
    }
  });

  document.getElementById("form-legendar").addEventListener("submit", async (e) => {
    e.preventDefault();
    const video = document.getElementById("leg-video").value;
    if (!video) return toast("Importe um vídeo em Brutos primeiro.");
    const payload = {
      video,
      modelo: document.getElementById("leg-modelo").value,
      estilo: document.getElementById("leg-estilo").value,
      formato: appState.formato,
      queimar: document.getElementById("leg-queimar").checked,
    };
    const res = await fetch("/api/jobs/legendar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      toast("Whisper transcrevendo vídeo...");
      switchRail("fila");
      refreshOverview();
    }
  });

  // Atalhos de teclado
  window.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) return;
    if (e.code === "Space") {
      e.preventDefault();
      togglePlay();
    } else if (e.key === "s" || e.key === "S") {
      e.preventDefault();
      splitAtPlayhead();
    } else if (e.key === "Delete") {
      e.preventDefault();
      deleteSelected();
    }
  });

  renderTimeline();
  refreshOverview();
  setInterval(refreshOverview, 2500);
})();
