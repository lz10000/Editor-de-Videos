"""
Servidor web local (FastAPI) para administrar pastas, rodar producoes
de video (voz + legendas + FFmpeg) e acompanhar logs em tempo real.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
SCRIPT_PATH = BASE_DIR / "scripts" / "produzir_video.py"
TIMELINE_SCRIPT_PATH = BASE_DIR / "scripts" / "editar_timeline.py"
PROJECT_RENDER_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

FOLDERS: dict[str, Path] = {
    "brutos": BASE_DIR / "videos brutos",
    "referencia": BASE_DIR / "referencia de estilo",
    "exportacao": BASE_DIR / "exportação",
    "projetos": BASE_DIR / "projetos",
}

for p in FOLDERS.values():
    p.mkdir(parents=True, exist_ok=True)

VOZES = [
    {"id": "antonio", "label": "Antonio (Masculina PT-BR)"},
    {"id": "francisca", "label": "Francisca (Feminina PT-BR)"},
    {"id": "thalita", "label": "Thalita (Multilíngue PT-BR)"},
    {"id": "donato", "label": "Donato (Masculina PT-BR)"},
    {"id": "fabio", "label": "Fabio (Masculina PT-BR)"},
    {"id": "giovanna", "label": "Giovanna (Feminina PT-BR)"},
    {"id": "humberto", "label": "Humberto (Masculina PT-BR)"},
    {"id": "leila", "label": "Leila (Feminina PT-BR)"},
]

app = FastAPI(title="Editor de Vídeos Studio")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def classify_file(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in {".mp4", ".mov", ".mkv", ".webm", ".avi"}:
        return "video"
    if ext in {".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac"}:
        return "audio"
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return "image"
    if ext in {".srt", ".vtt", ".ass"}:
        return "subtitle"
    if ext in {".txt", ".md", ".json"}:
        return "text"
    return "other"


def list_folder_files(folder_key: str) -> list[dict[str, Any]]:
    folder_path = FOLDERS[folder_key]
    items: list[dict[str, Any]] = []
    for entry in sorted(folder_path.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not entry.is_file() or entry.name == ".gitkeep":
            continue
        stat = entry.stat()
        items.append(
            {
                "name": entry.name,
                "folder": folder_key,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%d/%m/%Y %H:%M"),
                "kind": classify_file(entry.name),
                "url": f"/api/media/{folder_key}/{quote(entry.name)}",
            }
        )
    return items


def build_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if sys.platform == "win32":
        extra_paths: list[str] = []
        try:
            import winreg

            for root, subkey in (
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                (winreg.HKEY_CURRENT_USER, r"Environment"),
            ):
                try:
                    with winreg.OpenKey(root, subkey) as key:
                        val, _ = winreg.QueryValueEx(key, "Path")
                        if val:
                            extra_paths.append(val)
                except OSError:
                    pass
        except Exception:
            pass
        winget_links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links"
        if winget_links.exists():
            extra_paths.append(str(winget_links))
        if extra_paths:
            env["PATH"] = ";".join(extra_paths) + ";" + env.get("PATH", "")
    return env


def find_binary(name: str) -> str:
    env = build_subprocess_env()
    found = shutil.which(name, path=env.get("PATH", ""))
    if found:
        return found
    raise HTTPException(
        status_code=500,
        detail=f"Executável '{name}' não encontrado no PATH. Instale o FFmpeg (winget install Gyan.FFmpeg).",
    )


# Atualiza PATH do processo atual para que subprocessos encontrem FFmpeg/FFprobe recem-instalados
os.environ["PATH"] = build_subprocess_env().get("PATH", os.environ.get("PATH", ""))


def run_job_thread(job_id: str, cmd: list[str], expected_outputs: list[str]) -> None:
    start_ts = time.time()
    with JOBS_LOCK:
        job = JOBS[job_id]
        job["status"] = "running"
        job["started_at"] = datetime.now().strftime("%H:%M:%S")
        job["logs"].append(f"$ {' '.join(cmd)}")

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=build_subprocess_env(),
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = line.rstrip()
            if clean:
                with JOBS_LOCK:
                    JOBS[job_id]["logs"].append(clean)

        code = proc.wait()
        elapsed = round(time.time() - start_ts, 1)

        existing_outputs = []
        for fname in expected_outputs:
            fpath = FOLDERS["exportacao"] / fname
            if fpath.exists():
                existing_outputs.append(
                    {
                        "name": fname,
                        "kind": classify_file(fname),
                        "url": f"/api/media/exportacao/{quote(fname)}",
                    }
                )

        with JOBS_LOCK:
            job = JOBS[job_id]
            job["status"] = "done" if code == 0 else "error"
            job["exit_code"] = code
            job["duration_sec"] = elapsed
            job["finished_at"] = datetime.now().strftime("%H:%M:%S")
            job["outputs"] = existing_outputs
            if code == 0:
                job["logs"].append(f"[Concluído com sucesso em {elapsed}s]")
            else:
                job["logs"].append(f"[Erro: processo terminou com código {code}]")
    except Exception as exc:
        elapsed = round(time.time() - start_ts, 1)
        with JOBS_LOCK:
            job = JOBS[job_id]
            job["status"] = "error"
            job["duration_sec"] = elapsed
            job["finished_at"] = datetime.now().strftime("%H:%M:%S")
            job["logs"].append(f"[Exceção]: {exc}")


def create_job(title: str, job_type: str, cmd: list[str], expected_outputs: list[str]) -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:8]
    job = {
        "id": job_id,
        "title": title,
        "type": job_type,
        "status": "queued",
        "created_at": datetime.now().strftime("%H:%M:%S"),
        "started_at": None,
        "finished_at": None,
        "duration_sec": None,
        "exit_code": None,
        "outputs": [],
        "logs": [],
    }
    with JOBS_LOCK:
        JOBS[job_id] = job

    t = threading.Thread(target=run_job_thread, args=(job_id, cmd, expected_outputs), daemon=True)
    t.start()
    return job


class VozRequest(BaseModel):
    nome: str = "narracao"
    texto: str
    voz: str = "antonio"
    velocidade: str = "+0%"
    tom: str = "+0Hz"


class LegendarRequest(BaseModel):
    video: str
    modelo: str = "small"
    idioma: str = "pt"
    queimar: bool = True
    estilo: str = "explicativo"
    formato: str = "original"


class ProduzirRequest(BaseModel):
    video: str
    nome: str | None = None
    texto: str | None = None
    voz: str = "antonio"
    velocidade: str = "+0%"
    tom: str = "+0Hz"
    usar_whisper: bool = False
    modelo: str = "small"
    idioma: str = "pt"
    estilo: str = "publicitario"
    formato: str = "original"
    manter_audio_original: bool = False
    volume_original: float = 0.15


class ClipeTimeline(BaseModel):
    folder: str = "brutos"
    video: str
    start: float
    end: float
    speed: float = 1.0
    volume: float = 1.0


class SegmentoTimeline(BaseModel):
    start: float
    end: float
    speed: float = 1.0


class EditarTimelineRequest(BaseModel):
    folder: str = "brutos"
    video: str | None = None
    nome: str | None = None
    clipes: list[ClipeTimeline] | None = None
    segmentos: list[SegmentoTimeline] | None = None
    formato: str = "original"
    volume: float = 1.0
    fade: bool = False
    texto_overlay: str | None = None
    texto_posicao: str = "topo"
    texto_inicio: float = 0.0
    texto_fim: float = 5.0
    audio_extra_folder: str | None = None
    audio_extra: str | None = None
    volume_extra: float = 1.0
    legenda_folder: str | None = None
    legenda_srt: str | None = None
    estilo_legenda: str = "publicitario"


def safe_filename(name: str) -> str:
    clean = Path(name).name.strip()
    if not clean or clean in {".", ".."}:
        raise HTTPException(status_code=400, detail="Nome de arquivo inválido.")
    return clean


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/overview")
def overview() -> dict[str, Any]:
    with JOBS_LOCK:
        jobs_list = list(reversed(list(JOBS.values())))
    return {
        "folders": {key: list_folder_files(key) for key in ("brutos", "referencia", "exportacao")},
        "projects": list_projects_summary(),
        "tools": get_tools_status(),
        "vozes": VOZES,
        "jobs": jobs_list,
    }


def list_projects_summary() -> list[dict[str, Any]]:
    proj_dir = FOLDERS["projetos"]
    items: list[dict[str, Any]] = []
    for f in sorted(proj_dir.glob("*.edproj.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8-sig"))
            tracks = data.get("tracks", {})
            items.append(
                {
                    "filename": f.name,
                    "name": data.get("meta", {}).get("name", f.stem),
                    "clips": len(tracks.get("video", [])),
                    "overlays": len(tracks.get("overlays", [])),
                    "audios": len(tracks.get("audio", [])),
                    "modified": datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m/%Y %H:%M"),
                }
            )
        except Exception:
            pass
    return items


def _has_blender(env_path: str) -> bool:
    if shutil.which("blender", path=env_path):
        return True
    bf = Path("C:/Program Files/Blender Foundation")
    return bf.exists() and any(bf.glob("Blender*/blender.exe"))


def get_tools_status() -> list[dict[str, Any]]:
    env_path = build_subprocess_env().get("PATH", "")
    return [
        {
            "id": "ffmpeg",
            "name": "FFmpeg",
            "role": "Cortes, keyframes, filtros, render MP4",
            "ready": shutil.which("ffmpeg", path=env_path) is not None,
            "repo": (BASE_DIR / "FFmpeg").exists(),
        },
        {
            "id": "edge-tts",
            "name": "Edge TTS",
            "role": "Geração de voz neural PT-BR + word-sync",
            "ready": True,
            "repo": (BASE_DIR / "edge-tts").exists(),
        },
        {
            "id": "elevenlabs",
            "name": "ElevenLabs TTS",
            "role": "Vozes ultra-realistas (eleven_v4) via ELEVENLABS_API_KEY (.env)",
            "ready": bool(os.environ.get("ELEVENLABS_API_KEY")),
            "repo": True,
        },
        {
            "id": "rembg",
            "name": "rembg (Recorte IA)",
            "role": "Isolamento de personagens para recorte de papel / stop-motion",
            "ready": (BASE_DIR / "rembg").exists(),
            "repo": (BASE_DIR / "rembg").exists(),
        },
        {
            "id": "whisper",
            "name": "Whisper",
            "role": "Transcrição e legendas automáticas (.srt/.ass)",
            "ready": True,
            "repo": (BASE_DIR / "whisper").exists(),
        },
        {
            "id": "hyperframes",
            "name": "HyperFrames",
            "role": "Motion graphics HTML/CSS/JS → MP4",
            "ready": shutil.which("npx", path=env_path) is not None and (BASE_DIR / "hyperframes").exists(),
            "repo": (BASE_DIR / "hyperframes").exists(),
        },
        {
            "id": "manim",
            "name": "Manim",
            "role": "Animações explicativas, gráficos e diagramas",
            "ready": shutil.which("manim", path=env_path) is not None or (BASE_DIR / ".venv" / "Scripts" / "manim.exe").exists(),
            "repo": (BASE_DIR / "manim").exists(),
        },
        {
            "id": "youtube",
            "name": "YoutubeExplode / YT",
            "role": "Baixar vídeos e áudios do YouTube para Brutos ou Referência",
            "ready": (BASE_DIR / ".venv" / "Scripts" / "yt-dlp.exe").exists() or shutil.which("dotnet", path=env_path) is not None,
            "repo": (BASE_DIR / "YoutubeExplode").exists(),
        },
        {
            "id": "mcp-for-blender",
            "name": "mcp-for-blender (3D)",
            "role": "Renderização e cenas 3D via Blender CLI headless",
            "ready": _has_blender(env_path) and (BASE_DIR / "mcp-for-blender").exists(),
            "repo": (BASE_DIR / "mcp-for-blender").exists(),
        },
        {
            "id": "cadquery",
            "name": "CadQuery (3D CAD)",
            "role": "Modelagem paramétrica STEP/STL em ambiente isolado (.venv-3d)",
            "ready": (BASE_DIR / ".venv-3d" / "Scripts" / "python.exe").exists() and (BASE_DIR / "cadquery").exists(),
            "repo": (BASE_DIR / "cadquery").exists(),
        },
        {
            "id": "threejs",
            "name": "Three.js (3D Web)",
            "role": "Cenas 3D WebGL dentro de composições HyperFrames",
            "ready": (BASE_DIR / "node_modules" / "three" / "package.json").exists(),
            "repo": (BASE_DIR / "node_modules" / "three" / "package.json").exists(),
        },
        {
            "id": "liveportrait",
            "name": "LivePortrait [Opt-in]",
            "role": "Animação facial / foto falando (sob demanda; requer GPU >= 6GB VRAM)",
            "ready": False,
            "opt_in": True,
            "repo": (BASE_DIR / "LivePortrait").exists(),
        },
        {
            "id": "sadtalker",
            "name": "SadTalker [Opt-in]",
            "role": "Avatar falante 2D a partir de foto + áudio (sob demanda)",
            "ready": False,
            "opt_in": True,
            "repo": (BASE_DIR / "SadTalker").exists(),
        },
        {
            "id": "ditto-talkinghead",
            "name": "Ditto TalkingHead [Opt-in]",
            "role": "Talking-head em tempo real (sob demanda; requer GPU >= 8GB VRAM)",
            "ready": False,
            "opt_in": True,
            "repo": (BASE_DIR / "ditto-talkinghead").exists(),
        },
        {
            "id": "gaussiantalker",
            "name": "GaussianTalker [Opt-in]",
            "role": "Avatar 3D Gaussian Splatting (sob demanda; requer GPU >= 12GB VRAM)",
            "ready": False,
            "opt_in": True,
            "repo": (BASE_DIR / "GaussianTalker").exists(),
        },
    ]


def _parse_ass_time(ts: str) -> float:
    m = re.match(r"(\d+):(\d+):(\d+)[.,](\d+)", ts.strip())
    if not m:
        return 0.0
    h, mn, s, frac = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
    div = 100.0 if len(frac) == 2 else 1000.0
    return round(h * 3600 + mn * 60 + s + int(frac) / div, 3)


def _fmt_ass_time(sec: float) -> str:
    cs_total = max(0, int(round(float(sec) * 100)))
    h = cs_total // 360000
    m = (cs_total % 360000) // 6000
    s = (cs_total % 6000) // 100
    cs = cs_total % 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _fmt_srt_time(sec: float) -> str:
    ms_total = max(0, int(round(float(sec) * 1000)))
    h = ms_total // 3_600_000
    m = (ms_total % 3_600_000) // 60_000
    s = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _ass_bgr_to_hex(bgr: str) -> str:
    m = re.search(r"&H[0-9A-Fa-f]{2}([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})&?", bgr or "")
    if not m:
        return "#FFFFFF"
    return f"#{m.group(3)}{m.group(2)}{m.group(1)}".upper()


def _hex_to_ass_bgr(hex_col: str) -> str:
    c = (hex_col or "#FFFFFF").lstrip("#")
    if len(c) != 6:
        return "&H00FFFFFF&"
    return f"&H00{c[4:6]}{c[2:4]}{c[0:2]}&".upper()


@app.get("/api/subtitles/{folder}/{filename:path}")
def api_get_subtitles(folder: str, filename: str) -> dict[str, Any]:
    fpath = resolve_safe_path(folder, filename)
    raw = fpath.read_text(encoding="utf-8-sig", errors="replace")
    ext = fpath.suffix.lower()
    style = {"fontsize": 78, "margin_v": 180, "primary_color": "#FFFFFF", "play_res_x": 1080, "play_res_y": 1920}
    cues: list[dict[str, Any]] = []

    if ext == ".ass":
        for line in raw.splitlines():
            if line.startswith("PlayResX:"):
                style["play_res_x"] = int(line.split(":", 1)[1].strip() or 1080)
            elif line.startswith("PlayResY:"):
                style["play_res_y"] = int(line.split(":", 1)[1].strip() or 1920)
            elif line.startswith("Style:"):
                parts = line.split(":", 1)[1].split(",")
                if len(parts) >= 22:
                    try:
                        style["fontsize"] = int(float(parts[2].strip()))
                        style["primary_color"] = _ass_bgr_to_hex(parts[3].strip())
                        style["margin_v"] = int(float(parts[21].strip()))
                    except ValueError:
                        pass
            elif line.startswith("Dialogue:"):
                parts = line.split(":", 1)[1].split(",", 9)
                if len(parts) >= 10:
                    t0 = _parse_ass_time(parts[1])
                    t1 = _parse_ass_time(parts[2])
                    raw_txt = parts[9]
                    col_match = re.search(r"\\c(&H[0-9A-Fa-f]+&)", raw_txt)
                    cue_color = _ass_bgr_to_hex(col_match.group(1)) if col_match else ""
                    clean_txt = re.sub(r"\{[^}]*\}", "", raw_txt).replace("\\N", "\n").strip()
                    cues.append({"start": t0, "end": t1, "text": clean_txt, "color": cue_color})
    else:
        blocks = re.split(r"\r?\n\r?\n", raw.strip())
        for blk in blocks:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            if len(lines) >= 2:
                time_line = lines[1] if "-->" in lines[1] else (lines[0] if "-->" in lines[0] else "")
                if "-->" in time_line:
                    a, b = time_line.split("-->", 1)
                    txt_lines = lines[2:] if time_line == lines[1] else lines[1:]
                    clean_txt = re.sub(r"<[^>]+>", "", "\n".join(txt_lines)).strip()
                    cues.append({"start": _parse_ass_time(a), "end": _parse_ass_time(b), "text": clean_txt, "color": ""})

    return {"folder": folder, "file": filename, "format": ext.lstrip("."), "style": style, "cues": cues}


@app.post("/api/subtitles/{folder}/{filename:path}")
def api_save_subtitles(folder: str, filename: str, payload: dict[str, Any]) -> dict[str, Any]:
    fpath = resolve_safe_path(folder, filename)
    ext = fpath.suffix.lower()
    style = payload.get("style") or {}
    cues = payload.get("cues") or []

    if ext == ".ass":
        rx = int(style.get("play_res_x") or 1080)
        ry = int(style.get("play_res_y") or 1920)
        fs = int(style.get("fontsize") or 78)
        mv = int(style.get("margin_v") or 180)
        prim = _hex_to_ass_bgr(style.get("primary_color") or "#FFFFFF")
        header = (
            "[Script Info]\nScriptType: v4.00+\n"
            f"PlayResX: {rx}\nPlayResY: {ry}\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding\n"
            f"Style: RefWord,Arial Black,{fs},{prim},&H0015CCFA,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,7,4,2,60,60,{mv},1\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )
        lines = [header]
        for c in cues:
            txt = str(c.get("text", "")).strip().replace("\n", "\\N")
            if not txt:
                continue
            t0 = _fmt_ass_time(float(c.get("start", 0.0)))
            t1 = _fmt_ass_time(max(float(c.get("start", 0.0)) + 0.08, float(c.get("end", 0.5))))
            col_tag = f"\\c{_hex_to_ass_bgr(c['color'])}" if c.get("color") else ""
            anim = "{\\fscx88\\fscy88\\t(0,70,\\fscx100\\fscy100)" + col_tag + "}"
            lines.append(f"Dialogue: 0,{t0},{t1},RefWord,,0,0,0,,{anim}{txt}\n")
        fpath.write_text("".join(lines), encoding="utf-8")
    else:
        lines = []
        idx = 1
        for c in cues:
            txt = str(c.get("text", "")).strip()
            if not txt:
                continue
            t0 = _fmt_srt_time(float(c.get("start", 0.0)))
            t1 = _fmt_srt_time(max(float(c.get("start", 0.0)) + 0.08, float(c.get("end", 0.5))))
            lines.append(f"{idx}\n{t0} --> {t1}\n{txt}\n")
            idx += 1
        fpath.write_text("\n".join(lines), encoding="utf-8")

    return {"saved": filename, "count": len(cues)}


@app.get("/api/projects")
def api_list_projects() -> list[dict[str, Any]]:
    return list_projects_summary()


@app.get("/api/projects/{filename}")
def api_get_project(filename: str) -> dict[str, Any]:
    fname = safe_filename(filename)
    if not fname.endswith(".edproj.json"):
        fname += ".edproj.json"
    fpath = FOLDERS["projetos"] / fname
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    return json.loads(fpath.read_text(encoding="utf-8-sig"))


@app.post("/api/projects/{filename}")
def api_save_project(filename: str, payload: dict[str, Any]) -> dict[str, Any]:
    fname = safe_filename(filename)
    if not fname.endswith(".edproj.json"):
        fname += ".edproj.json"
    fpath = FOLDERS["projetos"] / fname
    fpath.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"saved": fname, "path": str(fpath)}


@app.post("/api/projects/{filename}/render")
def api_render_project(filename: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    fname = safe_filename(filename)
    if not fname.endswith(".edproj.json"):
        fname += ".edproj.json"
    fpath = FOLDERS["projetos"] / fname
    if payload:
        fpath.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Projeto não encontrado.")
    data = json.loads(fpath.read_text(encoding="utf-8-sig"))
    nome = safe_filename(data.get("meta", {}).get("name") or fname.replace(".edproj.json", ""))
    cmd = [sys.executable, str(PROJECT_RENDER_SCRIPT), str(fpath.resolve())]
    return create_job(f"Projeto: {nome}.mp4", "projeto", cmd, [f"{nome}.mp4"])


class MotionCardRequest(BaseModel):
    nome: str = "vinheta_motion"
    titulo: str
    subtitulo: str = ""
    cor_fundo: str = "#0f172a"
    cor_destaque: str = "#06b6d4"
    duracao: float = 4.0
    formato: str = "vertical"


@app.post("/api/tools/motion-card")
def api_generate_motion_card(req: MotionCardRequest) -> dict[str, Any]:
    """Gera uma vinheta / card animado pronto para a timeline (salvo em videos brutos/)."""
    nome = safe_filename(req.nome or "vinheta_motion").removesuffix(".mp4")
    out_mp4 = FOLDERS["brutos"] / f"{nome}.mp4"
    w, h = (1080, 1920) if req.formato == "vertical" else (1920, 1080) if req.formato == "horizontal" else (1080, 1080)
    dur = max(1.5, min(15.0, float(req.duracao)))

    # Gera via script Python usando Pillow + FFmpeg com animacao suave (zoom-in + fade)
    gen_script = f"""
import shutil, subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = {w}, {h}
img = Image.new("RGB", (W, H), {req.cor_fundo!r})
draw = ImageDraw.Draw(img)
# Barra de destaque superior e inferior
draw.rectangle((0, 0, W, 18), fill={req.cor_destaque!r})
draw.rectangle((0, H-18, W, H), fill={req.cor_destaque!r})

def font(sz):
    for p in ("C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

ft = font(int(W * 0.085))
fs = font(int(W * 0.042))
t1 = {req.titulo!r}
t2 = {req.subtitulo!r}
b1 = draw.textbbox((0, 0), t1, font=ft)
draw.text(((W - (b1[2]-b1[0]))//2, int(H*0.40)), t1, font=ft, fill=(255,255,255))
if t2:
    b2 = draw.textbbox((0, 0), t2, font=fs)
    draw.text(((W - (b2[2]-b2[0]))//2, int(H*0.52)), t2, font=fs, fill={req.cor_destaque!r})

with tempfile.TemporaryDirectory() as td:
    p = Path(td) / "card.png"
    img.save(p)
    ff = shutil.which("ffmpeg")
    cmd = [
        ff, "-y", "-loop", "1", "-i", str(p),
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-vf", f"zoompan=z='min(1.12,1+0.0012*on)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={int(dur*30)}:s={w}x{h}:fps=30,fade=t=in:st=0:d=0.4,fade=t=out:st={dur-0.4:.2f}:d=0.4",
        "-t", "{dur:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", {str(out_mp4.resolve())!r}
    ]
    subprocess.run(cmd, check=True)
print("Vinheta criada:", {str(out_mp4.resolve())!r})
"""
    cmd = [sys.executable, "-c", gen_script]
    return create_job(f"Vinheta Motion: {nome}.mp4", "motion", cmd, [])


@app.post("/api/files/{folder}")
async def upload_files(folder: str, files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if folder not in FOLDERS:
        raise HTTPException(status_code=404, detail="Pasta não encontrada.")
    saved: list[str] = []
    dest_dir = FOLDERS[folder]
    for f in files:
        fname = safe_filename(f.filename or "arquivo")
        dest = dest_dir / fname
        with open(dest, "wb") as out:
            while True:
                chunk = await f.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
        saved.append(fname)
    return {"uploaded": saved}


@app.get("/api/media/{folder}/{filename:path}")
def get_media(folder: str, filename: str) -> FileResponse:
    if folder not in FOLDERS:
        raise HTTPException(status_code=404, detail="Pasta não encontrada.")
    base = FOLDERS[folder].resolve()
    fpath = (base / filename).resolve()
    try:
        fpath.relative_to(base)
    except ValueError:
        raise HTTPException(status_code=400, detail="Caminho inválido.")
    if not fpath.exists() or not fpath.is_file():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    return FileResponse(fpath)


@app.delete("/api/files/{folder}/{filename}")
def delete_file(folder: str, filename: str) -> dict[str, Any]:
    if folder not in FOLDERS:
        raise HTTPException(status_code=404, detail="Pasta não encontrada.")
    fname = safe_filename(filename)
    if fname == ".gitkeep":
        raise HTTPException(status_code=400, detail="Não é permitido excluir .gitkeep.")
    fpath = FOLDERS[folder] / fname
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    fpath.unlink()
    return {"deleted": fname}


@app.get("/api/jobs")
def list_jobs() -> list[dict[str, Any]]:
    with JOBS_LOCK:
        return list(reversed(list(JOBS.values())))


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Tarefa não encontrada.")
        return dict(job)


@app.post("/api/jobs/voz")
def start_voz(req: VozRequest) -> dict[str, Any]:
    if not req.texto.strip():
        raise HTTPException(status_code=400, detail="Informe o texto da narração.")
    nome = safe_filename(req.nome or "narracao").removesuffix(".mp3")
    out_mp3 = FOLDERS["exportacao"] / f"{nome}.mp3"
    out_srt = FOLDERS["exportacao"] / f"{nome}.srt"
    cmd = [
        sys.executable,
        str(SCRIPT_PATH),
        "voz",
        "--texto",
        req.texto.strip(),
        "--saida",
        str(out_mp3),
        "--srt",
        str(out_srt),
        "--voz",
        req.voz,
        "--velocidade",
        req.velocidade,
        "--tom",
        req.tom,
    ]
    return create_job(f"Voz: {nome} ({req.voz})", "voz", cmd, [f"{nome}.mp3", f"{nome}.srt"])


@app.post("/api/jobs/legendar")
def start_legendar(req: LegendarRequest) -> dict[str, Any]:
    fname = safe_filename(req.video)
    src = FOLDERS["brutos"] / fname
    if not src.exists():
        raise HTTPException(status_code=404, detail=f"Vídeo não encontrado em videos brutos/: {fname}")
    stem = src.stem
    cmd = [
        sys.executable,
        str(SCRIPT_PATH),
        "legendar",
        str(src),
        "--modelo",
        req.modelo,
        "--idioma",
        req.idioma,
        "--estilo",
        req.estilo,
        "--formato",
        req.formato,
    ]
    expected = [f"{stem}.srt"]
    if req.queimar:
        cmd.append("--queimar")
        expected.insert(0, f"{stem}_legendado.mp4")
    return create_job(f"Legendar: {fname} (Whisper {req.modelo})", "legendar", cmd, expected)


@app.post("/api/jobs/produzir")
def start_produzir(req: ProduzirRequest) -> dict[str, Any]:
    fname = safe_filename(req.video)
    src = FOLDERS["brutos"] / fname
    if not src.exists():
        raise HTTPException(status_code=404, detail=f"Vídeo não encontrado em videos brutos/: {fname}")
    nome_base = safe_filename(req.nome) if req.nome and req.nome.strip() else f"{src.stem}_final"
    nome_base = nome_base.removesuffix(".mp4")

    cmd = [
        sys.executable,
        str(SCRIPT_PATH),
        "produzir",
        str(src),
        "--nome",
        nome_base,
        "--voz",
        req.voz,
        "--velocidade",
        req.velocidade,
        "--tom",
        req.tom,
        "--modelo",
        req.modelo,
        "--idioma",
        req.idioma,
        "--estilo",
        req.estilo,
        "--formato",
        req.formato,
    ]
    expected = [f"{nome_base}.mp4", f"{nome_base}.srt"]
    if req.texto and req.texto.strip():
        cmd.extend(["--texto", req.texto.strip()])
        expected.append(f"{nome_base}_voz.mp3")
        if req.usar_whisper:
            cmd.append("--usar-whisper")
    if req.manter_audio_original:
        cmd.extend(["--manter-audio-original", "--volume-original", str(req.volume_original)])

    return create_job(f"Produzir: {nome_base}.mp4 ({req.estilo})", "produzir", cmd, expected)


def resolve_safe_path(folder: str, filename: str) -> Path:
    if folder not in FOLDERS:
        raise HTTPException(status_code=404, detail="Pasta não encontrada.")
    base = FOLDERS[folder].resolve()
    fpath = (base / filename).resolve()
    try:
        fpath.relative_to(base)
    except ValueError:
        raise HTTPException(status_code=400, detail="Caminho inválido.")
    if not fpath.exists() or not fpath.is_file():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    return fpath


@app.get("/api/probe/{folder}/{filename:path}")
def probe_media(folder: str, filename: str) -> dict[str, Any]:
    fpath = resolve_safe_path(folder, filename)
    cmd = [
        find_binary("ffprobe"),
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(fpath.resolve()),
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=build_subprocess_env(),
    )
    if proc.returncode != 0:
        raise HTTPException(status_code=500, detail=f"ffprobe falhou: {proc.stderr}")
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    return {
        "name": fpath.name,
        "folder": folder,
        "duration": round(duration, 3),
        "width": int(v_stream.get("width", 0)) if v_stream else 0,
        "height": int(v_stream.get("height", 0)) if v_stream else 0,
        "has_audio": a_stream is not None,
    }


CACHE_DIR = Path(tempfile.gettempdir()) / "editor_videos_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _cache_key(fpath: Path, suffix: str) -> Path:
    st = fpath.stat()
    h = hashlib.md5(f"{fpath.resolve()}:{st.st_mtime_ns}:{st.st_size}".encode()).hexdigest()[:12]
    return CACHE_DIR / f"{h}_{suffix}"


@app.get("/api/thumb/{folder}/{filename:path}")
def get_thumbnail(folder: str, filename: str) -> FileResponse:
    fpath = resolve_safe_path(folder, filename)
    out = _cache_key(fpath, "thumb.jpg")
    if not out.exists():
        cmd = [
            find_binary("ffmpeg"),
            "-y",
            "-ss",
            "0.5",
            "-i",
            str(fpath.resolve()),
            "-frames:v",
            "1",
            "-vf",
            "scale=240:-1",
            str(out),
        ]
        subprocess.run(cmd, capture_output=True, env=build_subprocess_env())
        if not out.exists():
            cmd[3] = "0"
            subprocess.run(cmd, capture_output=True, env=build_subprocess_env())
    if not out.exists():
        raise HTTPException(status_code=404, detail="Não foi possível gerar miniatura.")
    return FileResponse(out, media_type="image/jpeg")


@app.get("/api/filmstrip/{folder}/{filename:path}")
def get_filmstrip(folder: str, filename: str) -> FileResponse:
    fpath = resolve_safe_path(folder, filename)
    out = _cache_key(fpath, "strip.jpg")
    if not out.exists():
        info = probe_media(folder, filename)
        dur = max(0.5, float(info.get("duration") or 1.0))
        frames = 8
        fps = frames / dur
        cmd = [
            find_binary("ffmpeg"),
            "-y",
            "-i",
            str(fpath.resolve()),
            "-vf",
            f"fps={fps:.4f},scale=-2:68,tile={frames}x1",
            "-frames:v",
            "1",
            "-q:v",
            "5",
            str(out),
        ]
        subprocess.run(cmd, capture_output=True, env=build_subprocess_env())
    if not out.exists():
        return get_thumbnail(folder, filename)
    return FileResponse(out, media_type="image/jpeg")


@app.get("/api/waveform/{folder}/{filename:path}")
def get_waveform(folder: str, filename: str, samples: int = 120) -> dict[str, Any]:
    if folder not in FOLDERS:
        raise HTTPException(status_code=404, detail="Pasta não encontrada.")
    base = FOLDERS[folder].resolve()
    fpath = (base / filename).resolve()
    try:
        fpath.relative_to(base)
    except ValueError:
        raise HTTPException(status_code=400, detail="Caminho inválido.")
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
    samples = max(24, min(300, samples))
    out = _cache_key(fpath, f"wave_{samples}.json")
    if out.exists():
        return json.loads(out.read_text(encoding="utf-8"))

    cmd = [
        find_binary("ffmpeg"),
        "-i",
        str(fpath.resolve()),
        "-ac",
        "1",
        "-ar",
        "4000",
        "-f",
        "s16le",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, env=build_subprocess_env())
    raw = proc.stdout
    peaks: list[float] = []
    if len(raw) >= 2:
        total_pts = len(raw) // 2
        ints = struct.unpack(f"<{total_pts}h", raw[: total_pts * 2])
        chunk = max(1, total_pts // samples)
        for i in range(0, total_pts, chunk):
            seg = ints[i : i + chunk]
            if seg:
                mx = max(abs(x) for x in seg) / 32768.0
                peaks.append(round(mx, 3))
            if len(peaks) >= samples:
                break
    if not peaks:
        peaks = [0.05] * samples
    res = {"peaks": peaks}
    out.write_text(json.dumps(res), encoding="utf-8")
    return res


@app.post("/api/jobs/editar")
def start_editar(req: EditarTimelineRequest) -> dict[str, Any]:
    clipes_resolved: list[dict[str, Any]] = []
    if req.clipes:
        for c in req.clipes:
            if c.folder not in FOLDERS:
                raise HTTPException(status_code=404, detail=f"Pasta inválida: {c.folder}")
            src = FOLDERS[c.folder] / safe_filename(c.video)
            if not src.exists():
                raise HTTPException(status_code=404, detail=f"Vídeo não encontrado: {c.video}")
            clipes_resolved.append(
                {
                    "path": str(src.resolve()),
                    "start": c.start,
                    "end": c.end,
                    "speed": c.speed,
                    "volume": c.volume,
                }
            )
    elif req.video and req.segmentos:
        if req.folder not in FOLDERS:
            raise HTTPException(status_code=404, detail="Pasta de origem não encontrada.")
        src = FOLDERS[req.folder] / safe_filename(req.video)
        if not src.exists():
            raise HTTPException(status_code=404, detail=f"Vídeo não encontrado: {req.video}")
        for s in req.segmentos:
            clipes_resolved.append(
                {
                    "path": str(src.resolve()),
                    "start": s.start,
                    "end": s.end,
                    "speed": s.speed,
                    "volume": req.volume,
                }
            )

    if not clipes_resolved:
        raise HTTPException(status_code=400, detail="Adicione ao menos um clipe na timeline.")

    first_stem = Path(clipes_resolved[0]["path"]).stem
    nome_base = safe_filename(req.nome) if req.nome and req.nome.strip() else f"{first_stem}_editado"
    nome_base = nome_base.removesuffix(".mp4")
    out_video = FOLDERS["exportacao"] / f"{nome_base}.mp4"

    audio_extra_path = None
    if req.audio_extra and req.audio_extra_folder in FOLDERS:
        cand = FOLDERS[req.audio_extra_folder] / safe_filename(req.audio_extra)
        if cand.exists():
            audio_extra_path = str(cand.resolve())

    legenda_path = None
    if req.legenda_srt and req.legenda_folder in FOLDERS:
        cand = FOLDERS[req.legenda_folder] / safe_filename(req.legenda_srt)
        if cand.exists():
            legenda_path = str(cand.resolve())

    spec = {
        "video_saida": str(out_video.resolve()),
        "clipes": clipes_resolved,
        "formato": req.formato,
        "fade": req.fade,
        "texto_overlay": req.texto_overlay,
        "texto_posicao": req.texto_posicao,
        "texto_inicio": req.texto_inicio,
        "texto_fim": req.texto_fim,
        "audio_extra": audio_extra_path,
        "volume_extra": req.volume_extra,
        "legenda_srt": legenda_path,
        "estilo_legenda": req.estilo_legenda,
    }

    spec_dir = Path(tempfile.gettempdir()) / "editor_videos_specs"
    spec_dir.mkdir(parents=True, exist_ok=True)
    spec_file = spec_dir / f"timeline_{uuid.uuid4().hex[:8]}.json"
    spec_file.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

    cmd = [sys.executable, str(TIMELINE_SCRIPT_PATH), str(spec_file)]
    return create_job(
        f"Exportar: {nome_base}.mp4 ({len(clipes_resolved)} clipe(s))",
        "editar",
        cmd,
        [f"{nome_base}.mp4"],
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.server:app", host="127.0.0.1", port=8000, reload=False)
