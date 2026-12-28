"""
Servidor web local (FastAPI) para administrar pastas, rodar producoes
de video (voz + legendas + FFmpeg) e acompanhar logs em tempo real.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
SCRIPT_PATH = BASE_DIR / "scripts" / "produzir_video.py"

FOLDERS: dict[str, Path] = {
    "brutos": BASE_DIR / "videos brutos",
    "referencia": BASE_DIR / "referencia de estilo",
    "exportacao": BASE_DIR / "exportação",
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
        try:
            import winreg

            paths: list[str] = []
            for root, subkey in (
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                (winreg.HKEY_CURRENT_USER, r"Environment"),
            ):
                try:
                    with winreg.OpenKey(root, subkey) as key:
                        val, _ = winreg.QueryValueEx(key, "Path")
                        if val:
                            paths.append(val)
                except OSError:
                    pass
            if paths:
                env["PATH"] = ";".join(paths) + ";" + env.get("PATH", "")
        except Exception:
            pass
    return env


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
        "folders": {key: list_folder_files(key) for key in FOLDERS},
        "vozes": VOZES,
        "jobs": jobs_list,
    }


@app.post("/api/files/{folder}")
async def upload_files(folder: str, files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if folder not in FOLDERS:
        raise HTTPException(status_code=404, detail="Pasta não encontrada.")
    saved: list[str] = []
    dest_dir = FOLDERS[folder]
    for f in files:
        fname = safe_filename(f.filename or "arquivo")
        dest = dest_dir / fname
        content = await f.read()
        dest.write_bytes(content)
        saved.append(fname)
    return {"uploaded": saved}


@app.get("/api/media/{folder}/{filename}")
def get_media(folder: str, filename: str) -> FileResponse:
    if folder not in FOLDERS:
        raise HTTPException(status_code=404, detail="Pasta não encontrada.")
    fpath = FOLDERS[folder] / safe_filename(filename)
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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.server:app", host="127.0.0.1", port=8000, reload=False)
