"""
Extrai cortes variados (<= 4.0s cada, audio mutado, sem repetir cenas seguidas)
de `[AO] [E01] Farming Life [1080p] [Dual].mkv` e monta o projeto editavel
`projetos/farming_life_comentario_ep01.edproj.json` (16:9 1920x1080, T1 vazia, sem barra).
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
EPISODE = BASE_DIR / "videos brutos" / "[AO] [E01] Farming Life [1080p] [Dual].mkv"
TIMINGS_FILE = BASE_DIR / "projetos" / "assets" / "farming_life_timings.json"
CENAS_DIR = BASE_DIR / "projetos" / "assets" / "cenas_farming_life_comentario_ep01"
OUT_PROJ = BASE_DIR / "projetos" / "farming_life_comentario_ep01.edproj.json"

# Pool de momentos visuais distintos por bloco (segundos no episodio — nunca consecutivos da mesma cena)
CANDIDATOS_POR_BLOCO: dict[str, list[float]] = {
    "bloco01_hook": [24.5, 272.0, 394.0],
    "bloco02_deus": [295.0, 350.0, 724.0, 396.0, 448.0],
    "bloco03_floresta": [425.0, 528.0, 632.0, 815.0, 903.0],
    "bloco04_enxada": [476.0, 958.0, 1005.0, 877.0, 1032.0, 1134.0],
    "bloco05_lobos": [786.0, 1180.0, 1217.0, 1262.0, 1305.0],
    "bloco06_cta": [40.0, 85.0, 155.0, 1335.0, 1418.0],
}

# Variacoes suaves de enquadramento (Zoom 1.06..1.18 + leve pan X/Y) para keyframes ◆
KF_PATTERNS = [
    ({"t": 0.0, "scale": 1.06, "x": -2, "y": 0}, {"scale": 1.14, "x": 2, "y": -1}),
    ({"t": 0.0, "scale": 1.14, "x": 2, "y": 1}, {"scale": 1.07, "x": -2, "y": 0}),
    ({"t": 0.0, "scale": 1.08, "x": 0, "y": 2}, {"scale": 1.16, "x": 0, "y": -2}),
    ({"t": 0.0, "scale": 1.12, "x": -3, "y": -1}, {"scale": 1.18, "x": 3, "y": 1}),
    ({"t": 0.0, "scale": 1.15, "x": 1, "y": -2}, {"scale": 1.08, "x": -1, "y": 2}),
]


def refresh_path() -> None:
    if sys.platform != "win32":
        return
    extras: list[str] = []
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
                        extras.append(val)
            except OSError:
                pass
    except Exception:
        pass
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links"
    if winget.exists():
        extras.append(str(winget))
    if extras:
        os.environ["PATH"] = ";".join(extras) + ";" + os.environ.get("PATH", "")


def find_bin(name: str) -> str:
    refresh_path()
    b = shutil.which(name)
    if not b:
        raise RuntimeError(f"{name} nao encontrado no PATH.")
    return b


def main() -> None:
    ffmpeg = find_bin("ffmpeg")
    if not EPISODE.exists():
        raise FileNotFoundError(f"Episodio nao encontrado: {EPISODE}")
    if not TIMINGS_FILE.exists():
        raise FileNotFoundError(f"Timings nao encontrados: {TIMINGS_FILE}")

    timings = json.loads(TIMINGS_FILE.read_text(encoding="utf-8-sig"))
    CENAS_DIR.mkdir(parents=True, exist_ok=True)

    video_clips = []
    cut_idx = 0
    max_cut_dur = 0.0

    for block in timings["blocks"]:
        bid = block["id"]
        b_dur = float(block["block_dur"])
        pool = CANDIDATOS_POR_BLOCO[bid]
        # Garante que cada corte fique entre 2.2s e 4.0s (sempre <= 4.5s!)
        n_cuts = max(2, math.ceil(b_dur / 3.8))
        n_cuts = min(n_cuts, len(pool))
        # Se ainda passar de 4.2s, usa mais cortes do pool
        while b_dur / n_cuts > 4.2 and n_cuts < len(pool):
            n_cuts += 1

        seg_dur = round(b_dur / n_cuts, 3)
        remaining = b_dur

        for j in range(n_cuts):
            cut_idx += 1
            dur = round(remaining if j == n_cuts - 1 else seg_dur, 3)
            remaining = round(remaining - dur, 3)
            if dur > 4.5:
                raise RuntimeError(f"Corte {cut_idx} excedeu 4.5s: {dur}s")
            max_cut_dur = max(max_cut_dur, dur)

            src_ts = pool[j % len(pool)]
            fname = f"corte_{cut_idx:02d}_{bid}.mp4"
            out_mp4 = CENAS_DIR / fname

            cmd = [
                ffmpeg,
                "-y",
                "-ss",
                f"{src_ts:.2f}",
                "-i",
                str(EPISODE.resolve()),
                "-t",
                f"{dur:.3f}",
                "-an",
                "-vf",
                "fps=30,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "19",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
            subprocess.run(cmd, check=True, capture_output=True)

            k0, k1_base = KF_PATTERNS[(cut_idx - 1) % len(KF_PATTERNS)]
            kfs = [dict(k0), {"t": dur, **k1_base}]

            video_clips.append(
                {
                    "folder": "projetos",
                    "video": f"assets/cenas_farming_life_comentario_ep01/{fname}",
                    "duration": dur,
                    "start": 0.0,
                    "end": dur,
                    "speed": 1.0,
                    "volume": 0.0,
                    "keyframes": kfs,
                }
            )
            print(f"[Corte {cut_idx:02d}] {fname} | ep@{src_ts:.1f}s | dur={dur:.2f}s | zoom={k0['scale']}->{k1_base['scale']}")

    proj = {
        "version": 1,
        "meta": {
            "name": "farming_life_comentario_ep01",
            "formato": "horizontal",
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "progress_bar": False,
            "fade": False,
        },
        "tracks": {
            "video": video_clips,
            "overlays": [],
            "audio": [
                {
                    "label": "Narração PT-BR (Antonio +10% +3Hz)",
                    "folder": "projetos",
                    "file": "assets/farming_life_comentario_ep01_narracao.mp3",
                    "t_start": 0.0,
                    "duration": float(timings["total_duration"]),
                    "volume": 1.0,
                }
            ],
            "subtitles": {
                "folder": "exportacao",
                "file": "farming_life_comentario_ep01.ass",
            },
        },
    }
    OUT_PROJ.write_text(json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Montagem] OK! {len(video_clips)} cortes | maior corte={max_cut_dur:.2f}s | projeto={OUT_PROJ}")


if __name__ == "__main__":
    main()
