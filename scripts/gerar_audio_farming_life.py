"""
Gera a narracao PT-BR corrida, empolgada e carismatica (estilo PiñaColadaSad)
para o resumo/comentario de Farming Life in Another World EP01.
Voz: pt-BR-AntonioNeural (rate="+10%", pitch="+3Hz").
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
OUT_MP3 = ASSETS_DIR / "farming_life_comentario_ep01_narracao.mp3"
OUT_TIMINGS = ASSETS_DIR / "farming_life_timings.json"

VOZ = "pt-BR-AntonioNeural"
RATE = "+10%"
PITCH = "+3Hz"

BLOCOS = [
    (
        "bloco01_hook",
        "Imagina passar anos preso num hospital... e quando você morre, Deus te joga no meio de uma floresta cheia de monstros só com uma enxada!",
    ),
    (
        "bloco02_deus",
        "É exatamente assim que começa a nova vida do Hiraku! Depois de 39 anos sofrendo de doença, Deus pede desculpas, devolve um corpo cem por cento saudável e entrega a Ferramenta Agrícola Suprema — um item apelão que vira qualquer ferramenta que ele imaginar!",
    ),
    (
        "bloco03_floresta",
        "Só que tem um detalhe: ele acorda completamente sozinho no meio da floresta mais perigosa do mundo! Sem água, sem casa e sem comida. Mas em vez de entrar em pânico, o cara literalmente cava uma casa dentro de uma árvore gigante e faz até um poço e um banheiro!",
    ),
    (
        "bloco04_enxada",
        "E o mais bizarro? Quando ele usa essa enxada mágica na terra, qualquer plantação nasce quase na hora — sem cansar o corpo! Ele planta repolho, espinafre e legumes em tempo recorde... e quando aparece um coelho gigante ou um javali monstro pra invadir a horta? Vira churrasco no mesmo segundo!",
    ),
    (
        "bloco05_lobos",
        "E pra fechar o primeiro episódio com chave de ouro, dois lobos infernais gigantes aparecem feridos na porta dele! Em vez de correr, o Hiraku acende fogueira, cuida da família inteira e ganha os dois guarda-costas mais leais da floresta: Kuro e Yuki!",
    ),
    (
        "bloco06_cta",
        "Cara, essa mistura de sobrevivência relaxante, protagonista absurdo de forte sem nem perceber e construção de vila do zero vicia demais! Você já assistiu Farming Life ou vai maratonar agora? Comenta aí e já se inscreve pra parte dois!",
    ),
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


async def synth(texto: str, out_path: Path) -> float:
    import edge_tts

    last_err = None
    for attempt in range(1, 5):
        try:
            comm = edge_tts.Communicate(text=texto, voice=VOZ, rate=RATE, pitch=PITCH)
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
    pause = 0.22

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        timings = []
        cursor = 0.0
        inputs = []
        fc = []
        concat_labels = []

        for idx, (bid, texto) in enumerate(BLOCOS):
            mp3 = tmp / f"{bid}.mp3"
            dur = await synth(texto, mp3)
            b_dur = round(dur + pause, 3)
            timings.append(
                {
                    "id": bid,
                    "texto": texto,
                    "speech_dur": round(dur, 3),
                    "block_dur": b_dur,
                    "t_start": round(cursor, 3),
                    "t_end": round(cursor + b_dur, 3),
                }
            )
            inputs.extend(["-i", str(mp3)])
            fc.append(
                f"[{idx}:a]apad=whole_dur={b_dur:.3f},atrim=duration={b_dur:.3f},"
                f"asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]"
            )
            concat_labels.append(f"[a{idx}]")
            cursor += b_dur
            print(f"[TTS] {bid}: fala={dur:.2f}s | bloco={b_dur:.2f}s | {timings[-1]['t_start']:.2f}s -> {timings[-1]['t_end']:.2f}s")

        fc.append(f"{''.join(concat_labels)}concat=n={len(BLOCOS)}:v=0:a=1[afinal]")
        cmd = [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[afinal]", "-c:a", "libmp3lame", "-b:a", "192k", str(OUT_MP3)]
        subprocess.run(cmd, check=True, capture_output=True)

        total_dur = round(probe_dur(OUT_MP3), 3)
        payload = {"voice": VOZ, "rate": RATE, "pitch": PITCH, "total_duration": total_dur, "blocks": timings}
        OUT_TIMINGS.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[TTS] OK! Total: {total_dur:.2f}s -> {OUT_MP3}")


if __name__ == "__main__":
    asyncio.run(main())
