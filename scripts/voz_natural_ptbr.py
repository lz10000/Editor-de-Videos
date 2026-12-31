"""
Pipeline de Voz Natural PT-BR (Anti-Robo & 100% Brasileira).
Implementa a skill skills/voz-natural-ptbr/SKILL.md:
- Zero pitch-shift (evita artefatos metalicos/roboticos do vocoder neural)
- Quebra em clausulas naturais de respiracao com pausas organicas variaveis
- Micro-fades nas bordas de frase + cadeia de aquecimento/humanizacao no FFmpeg
- 100% Portugues do Brasil nativo (pt-BR-FranciscaNeural / pt-BR-AntonioNeural)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import edge_tts

PERFIS = {
    "infantil_calma": {
        "voice": "pt-BR-FranciscaNeural",
        "rate": "-3%",
        "pitch": "+0Hz",
        "pause_comma": 0.16,
        "pause_period": 0.40,
        "pause_ellipsis": 0.54,
        "eq_chain": (
            "highpass=f=70,"
            "equalizer=f=200:t=q:w=1.2:g=1.2,"
            "equalizer=f=6500:t=q:w=2.0:g=-1.2"
        ),
    },
    "infantil_thalita": {
        "voice": "pt-BR-ThalitaMultilingualNeural",
        "rate": "-3%",
        "pitch": "+0Hz",
        "pause_comma": 0.16,
        "pause_period": 0.40,
        "pause_ellipsis": 0.54,
        "eq_chain": (
            "highpass=f=70,"
            "equalizer=f=200:t=q:w=1.2:g=1.2,"
            "equalizer=f=6500:t=q:w=2.0:g=-1.2"
        ),
    },
    "explicativo": {
        "voice": "pt-BR-AntonioNeural",
        "rate": "+3%",
        "pitch": "+0Hz",
        "pause_comma": 0.12,
        "pause_period": 0.32,
        "pause_ellipsis": 0.45,
        "eq_chain": (
            "highpass=f=70,"
            "equalizer=f=180:t=q:w=1.2:g=1.8,"
            "equalizer=f=3400:t=q:w=1.8:g=-1.5,"
            "equalizer=f=6500:t=q:w=2.0:g=-1.8,"
            "acompressor=threshold=-19dB:ratio=2.4:attack=12:release=120:makeup=1.6,"
            "aecho=0.90:0.94:16|28:0.04|0.02"
        ),
    },
    "dinamico": {
        "voice": "pt-BR-AntonioNeural",
        "rate": "+6%",
        "pitch": "+0Hz",
        "pause_comma": 0.08,
        "pause_period": 0.24,
        "pause_ellipsis": 0.34,
        "eq_chain": (
            "highpass=f=75,"
            "equalizer=f=170:t=q:w=1.2:g=2.0,"
            "equalizer=f=3500:t=q:w=1.8:g=-1.2,"
            "acompressor=threshold=-18dB:ratio=2.6:attack=10:release=100:makeup=2.0"
        ),
    },
}

_PATH_OK = False


def _refresh_path() -> None:
    global _PATH_OK
    if _PATH_OK or sys.platform != "win32":
        return
    _PATH_OK = True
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


def probe_duration(p: Path) -> float:
    _refresh_path()
    ffprobe = shutil.which("ffprobe")
    proc = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", str(p)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return float(json.loads(proc.stdout)["format"]["duration"])


def split_breath_clauses(texto: str) -> list[tuple[str, str]]:
    """
    Divide o texto em frases/clausulas naturais de respiracao.
    Retorna lista de (trecho, tipo_pausa) onde tipo_pausa in {'ellipsis', 'period', 'comma', 'end'}.
    """
    cleaned = re.sub(r"\s+", " ", texto.strip())
    # Quebra primeiro em sentencas (. ! ? ... :)
    raw_parts = re.split(r"(\.\.\.|[.!?:])\s*", cleaned)
    clauses: list[tuple[str, str]] = []

    i = 0
    while i < len(raw_parts):
        chunk = raw_parts[i].strip()
        punct = raw_parts[i + 1] if i + 1 < len(raw_parts) else ""
        i += 2
        if not chunk:
            continue
        full = chunk + punct
        # Se a sentenca for longa (>110 chars) e tiver virgula no meio, divide para respiracao natural
        if len(full) > 110 and "," in full:
            sub = full.split(",")
            buf = ""
            for j, s in enumerate(sub):
                piece = s.strip()
                if not piece:
                    continue
                is_last = j == len(sub) - 1
                cand = (buf + ", " + piece) if buf else piece
                if not is_last and len(cand) >= 55:
                    clauses.append((cand + ",", "comma"))
                    buf = ""
                else:
                    buf = cand
            if buf:
                kind = "ellipsis" if punct == "..." else ("period" if punct in ".!?:" else "end")
                clauses.append((buf, kind))
        else:
            kind = "ellipsis" if punct == "..." else ("period" if punct in ".!?:" else "end")
            clauses.append((full, kind))

    if clauses:
        last_txt, _ = clauses[-1]
        clauses[-1] = (last_txt, "end")
    return clauses


async def gerar_narracao_natural_ptbr(
    texto: str,
    out_mp3: Path,
    perfil: str = "infantil_calma",
) -> float:
    """
    Sintetiza narracao 100% PT-BR natural e calorosa (sem timbre robotico) e salva em out_mp3.
    Retorna a duracao final em segundos.
    """
    _refresh_path()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg nao encontrado no PATH.")

    cfg = PERFIS.get(perfil, PERFIS["infantil_calma"])
    clauses = split_breath_clauses(texto)
    if not clauses:
        raise ValueError("Texto vazio para narracao.")

    out_mp3.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        inputs: list[str] = []
        fc: list[str] = []
        labels: list[str] = []

        for idx, (clause_txt, pause_kind) in enumerate(clauses):
            raw_mp3 = tmp / f"c_{idx:03d}.mp3"
            comm = edge_tts.Communicate(
                clause_txt,
                cfg["voice"],
                rate=cfg["rate"],
                pitch=cfg["pitch"],
            )
            await comm.save(str(raw_mp3))
            dur = probe_duration(raw_mp3)

            if pause_kind == "ellipsis":
                pad_s = cfg["pause_ellipsis"]
            elif pause_kind == "period":
                pad_s = cfg["pause_period"]
            elif pause_kind == "comma":
                pad_s = cfg["pause_comma"]
            else:
                pad_s = 0.06

            # Remove silencios artificiais longos nas bordas da clausula e aplica micro-fade suave + pausa natural
            fade_out_st = max(0.0, dur - 0.02)
            inputs.extend(["-i", str(raw_mp3)])
            fc.append(
                f"[{idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                f"afade=t=in:st=0:d=0.012,afade=t=out:st={fade_out_st:.3f}:d=0.018,"
                f"apad=pad_dur={pad_s:.3f},asetpts=PTS-STARTPTS[a{idx}]"
            )
            labels.append(f"[a{idx}]")

        fc.append(
            f"{''.join(labels)}concat=n={len(clauses)}:v=0:a=1,"
            f"{cfg['eq_chain']},"
            f"loudnorm=I=-17:TP=-1.5:LRA=9[afinal]"
        )

        cmd = [
            ffmpeg,
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(fc),
            "-map",
            "[afinal]",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(out_mp3),
        ]
        subprocess.run(cmd, check=True, capture_output=True)

    return probe_duration(out_mp3)


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera narracao natural 100% PT-BR (anti-robo).")
    parser.add_argument("--texto", required=True, help="Texto em Portugues do Brasil")
    parser.add_argument("--saida", required=True, help="Caminho do MP3 de saida")
    parser.add_argument("--perfil", default="infantil_calma", choices=list(PERFIS.keys()))
    args = parser.parse_args()
    dur = asyncio.run(gerar_narracao_natural_ptbr(args.texto, Path(args.saida), perfil=args.perfil))
    print(f"[Voz Natural PT-BR] Gerado com sucesso ({dur:.2f}s): {args.saida}")


if __name__ == "__main__":
    main()
