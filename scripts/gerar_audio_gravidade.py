"""
Gera a narracao PT-BR cena por cena com Edge TTS (pt-BR-AntonioNeural),
concatena em projetos/assets/gravidade_invertida_quantica_narracao.mp3
e salva os tempos exatos de cada cena em projetos/assets/gravidade_timings.json.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "projetos" / "assets"
OUT_MP3 = ASSETS_DIR / "gravidade_invertida_quantica_narracao.mp3"
OUT_TIMINGS = ASSETS_DIR / "gravidade_timings.json"

VOZ = "pt-BR-AntonioNeural"
RATE = "+5%"

CENAS_TEXTO = [
    ("cena01", "E se a gravidade pudesse empurrar em vez de puxar? Um físico brasileiro mostrou como."),
    ("cena02", "Pablo Saldanha, da UFMG, junto a pesquisadores de Oxford e da Itália, publicou o estudo na Physical Review A."),
    ("cena03", "A chave é a superposição quântica. Uma massa pode existir em dois lugares ao mesmo tempo: um mais perto e outro mais longe de um objeto."),
    ("cena04", "As duas forças atrativas sofrem interferência quântica. Quando a medição seleciona um estado específico, o resultado líquido vira uma repulsão gravitacional efetiva."),
    ("cena05", "Mas calma: isso não cria máquinas antigravidade. No conjunto total das medições, a gravidade continua sendo sempre atrativa."),
    ("cena06", "O grande prêmio é provar que a gravidade é quântica. Ainda não foi medido, mas Vlatko Vedral aposta num experimento até 2030."),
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


def probe_dur(p: Path) -> float:
    ffprobe = find_bin("ffprobe")
    proc = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", str(p)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return float(json.loads(proc.stdout)["format"]["duration"])


async def synth_scene(texto: str, out_path: Path) -> float:
    import edge_tts

    last_err = None
    for attempt in range(1, 5):
        try:
            comm = edge_tts.Communicate(text=texto, voice=VOZ, rate=RATE)
            await comm.save(str(out_path))
            dur = probe_dur(out_path)
            await asyncio.sleep(0.45)
            return dur
        except Exception as exc:
            last_err = exc
            print(f"[TTS] Retry {attempt}/4: {exc}")
            await asyncio.sleep(1.5 * attempt)
    raise RuntimeError(f"TTS falhou: {last_err}")


async def main() -> None:
    ffmpeg = find_bin("ffmpeg")
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    pause = 0.30

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        timings = []
        cursor = 0.0
        inputs = []
        fc = []
        concat_labels = []

        for idx, (cid, texto) in enumerate(CENAS_TEXTO):
            mp3 = tmp / f"{cid}.mp3"
            dur = await synth_scene(texto, mp3)
            scene_dur = round(dur + pause, 3)
            timings.append(
                {
                    "id": cid,
                    "texto": texto,
                    "speech_dur": round(dur, 3),
                    "scene_dur": scene_dur,
                    "t_start": round(cursor, 3),
                    "t_end": round(cursor + scene_dur, 3),
                }
            )
            inputs.extend(["-i", str(mp3)])
            fc.append(
                f"[{idx}:a]apad=whole_dur={scene_dur:.3f},atrim=duration={scene_dur:.3f},"
                f"asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]"
            )
            concat_labels.append(f"[a{idx}]")
            cursor += scene_dur
            print(f"[TTS] {cid}: fala={dur:.2f}s | cena={scene_dur:.2f}s | {timings[-1]['t_start']:.2f}s -> {timings[-1]['t_end']:.2f}s")

        fc.append(f"{''.join(concat_labels)}concat=n={len(CENAS_TEXTO)}:v=0:a=1[afinal]")
        cmd = [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[afinal]", "-c:a", "libmp3lame", "-b:a", "192k", str(OUT_MP3)]
        subprocess.run(cmd, check=True, capture_output=True)

        total_dur = round(probe_dur(OUT_MP3), 3)
        payload = {"voice": VOZ, "rate": RATE, "total_duration": total_dur, "scenes": timings}
        OUT_TIMINGS.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[TTS] OK! Total: {total_dur:.2f}s -> {OUT_MP3}")


if __name__ == "__main__":
    asyncio.run(main())
