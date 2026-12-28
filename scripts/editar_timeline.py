"""
Renderizador de timeline com FFmpeg.

Recebe um arquivo JSON com os segmentos cortados/reordenados, velocidade,
volume, fade, texto na tela, audio extra, formato e legenda (.srt) opcional,
e exporta o video final em exportacao/.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ESTILOS_LEGENDA = {
    "explicativo": (
        "FontName=Arial,FontSize=20,Bold=1,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,"
        "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=36"
    ),
    "publicitario": (
        "FontName=Arial,FontSize=24,Bold=1,"
        "PrimaryColour=&H0000E5FF,OutlineColour=&H00000000,BackColour=&H80000000,"
        "BorderStyle=1,Outline=3,Shadow=2,Alignment=2,MarginV=48"
    ),
}


def encontrar_binario(nome: str) -> str:
    caminho = shutil.which(nome)
    if caminho:
        return caminho
    raise RuntimeError(f"{nome} nao encontrado no PATH.")


def inspecionar_midia(arquivo: Path) -> dict[str, Any]:
    ffprobe = encontrar_binario("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(arquivo.resolve()),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe falhou: {proc.stderr}")
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    return {
        "duration": round(duration, 3),
        "width": int(v_stream.get("width", 0)) if v_stream else 0,
        "height": int(v_stream.get("height", 0)) if v_stream else 0,
        "has_audio": a_stream is not None,
    }


def escapar_drawtext(texto: str) -> str:
    return (
        texto.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


def build_atempo_chain(speed: float) -> str:
    # atempo aceita [0.5, 2.0]; encadeia se necessario
    s = max(0.25, min(4.0, float(speed)))
    parts: list[str] = []
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def renderizar_timeline(spec: dict[str, Any]) -> Path:
    ffmpeg = encontrar_binario("ffmpeg")

    video_entrada = Path(spec["video_entrada"])
    video_saida = Path(spec["video_saida"])
    if not video_entrada.exists():
        raise FileNotFoundError(f"Video nao encontrado: {video_entrada}")

    info = inspecionar_midia(video_entrada)
    has_audio = info["has_audio"]

    segmentos = spec.get("segmentos") or []
    if not segmentos:
        segmentos = [{"start": 0.0, "end": info["duration"], "speed": 1.0}]

    formato = spec.get("formato", "original")
    volume = float(spec.get("volume", 1.0))
    fade = bool(spec.get("fade", False))
    fade_dur = float(spec.get("fade_duracao", 0.5))
    texto_overlay = (spec.get("texto_overlay") or "").strip()
    texto_pos = spec.get("texto_posicao", "topo")
    texto_inicio = float(spec.get("texto_inicio", 0.0))
    texto_fim = float(spec.get("texto_fim", 5.0))
    audio_extra_str = spec.get("audio_extra")
    audio_extra = Path(audio_extra_str) if audio_extra_str else None
    volume_extra = float(spec.get("volume_extra", 1.0))
    legenda_str = spec.get("legenda_srt")
    legenda_srt = Path(legenda_str) if legenda_str else None
    estilo_legenda = spec.get("estilo_legenda", "publicitario")

    video_saida.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        cmd: list[str] = [ffmpeg, "-y", "-i", str(video_entrada.resolve())]

        extra_idx: int | None = None
        if audio_extra and audio_extra.exists():
            extra_idx = 1
            cmd.extend(["-i", str(audio_extra.resolve())])

        fc_parts: list[str] = []
        concat_inputs: list[str] = []
        total_out_dur = 0.0

        for idx, seg in enumerate(segmentos):
            start = max(0.0, float(seg.get("start", 0.0)))
            end = float(seg.get("end", info["duration"]))
            if end <= start:
                continue
            speed = max(0.25, min(4.0, float(seg.get("speed", 1.0))))
            total_out_dur += (end - start) / speed

            v_lbl = f"v{idx}"
            fc_parts.append(
                f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=(PTS-STARTPTS)/{speed:.4f}[{v_lbl}]"
            )
            concat_inputs.append(f"[{v_lbl}]")

            if has_audio:
                a_lbl = f"a{idx}"
                atempo = build_atempo_chain(speed)
                fc_parts.append(
                    f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS,{atempo}[{a_lbl}]"
                )
                concat_inputs.append(f"[{a_lbl}]")

        n_segs = len(concat_inputs) // (2 if has_audio else 1)
        if n_segs == 0:
            raise ValueError("Nenhum segmento valido para exportar.")

        if has_audio:
            fc_parts.append(f"{''.join(concat_inputs)}concat=n={n_segs}:v=1:a=1[vcat][acat]")
        else:
            fc_parts.append(f"{''.join(concat_inputs)}concat=n={n_segs}:v=1:a=0[vcat]")

        # Filtros pos-concat no video
        v_chain: list[str] = []
        if formato == "vertical":
            v_chain.append("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920")
        elif formato == "horizontal":
            v_chain.append("scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080")
        elif formato == "quadrado":
            v_chain.append("scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080")

        if fade and total_out_dur > fade_dur * 2:
            out_start = max(0.0, total_out_dur - fade_dur)
            v_chain.append(f"fade=t=in:st=0:d={fade_dur:.2f}")
            v_chain.append(f"fade=t=out:st={out_start:.2f}:d={fade_dur:.2f}")

        if texto_overlay:
            y_expr = {"topo": "h*0.08", "centro": "(h-text_h)/2", "rodape": "h*0.80"}.get(
                texto_pos, "h*0.08"
            )
            esc = escapar_drawtext(texto_overlay)
            font_opt = ""
            for font_cand in (
                Path("C:/Windows/Fonts/arialbd.ttf"),
                Path("C:/Windows/Fonts/arial.ttf"),
                Path("C:/Windows/Fonts/segoeui.ttf"),
            ):
                if font_cand.exists():
                    shutil.copy2(font_cand, tmp_path / "font.ttf")
                    font_opt = "fontfile=font.ttf:"
                    break
            v_chain.append(
                f"drawtext={font_opt}text='{esc}':fontcolor=white:fontsize=44:box=1:boxcolor=black@0.55:"
                f"boxborderw=14:x=(w-text_w)/2:y={y_expr}:"
                f"enable='between(t,{texto_inicio:.2f},{texto_fim:.2f})'"
            )

        if legenda_srt and legenda_srt.exists():
            srt_local = tmp_path / "legenda.srt"
            shutil.copy2(legenda_srt, srt_local)
            style = ESTILOS_LEGENDA.get(estilo_legenda, ESTILOS_LEGENDA["publicitario"])
            v_chain.append(f"subtitles=legenda.srt:force_style='{style}'")

        if v_chain:
            fc_parts.append(f"[vcat]{','.join(v_chain)}[vout]")
            v_map = "[vout]"
        else:
            v_map = "[vcat]"

        # Audio final
        a_map: str | None = None
        if has_audio and extra_idx is not None:
            fc_parts.append(f"[acat]volume={volume:.2f}[aorig]")
            fc_parts.append(f"[{extra_idx}:a]volume={volume_extra:.2f}[aextra]")
            fc_parts.append("[aorig][aextra]amix=inputs=2:duration=first:dropout_transition=2[aout]")
            a_map = "[aout]"
        elif has_audio:
            a_chain = [f"volume={volume:.2f}"]
            if fade and total_out_dur > fade_dur * 2:
                out_start = max(0.0, total_out_dur - fade_dur)
                a_chain.append(f"afade=t=in:st=0:d={fade_dur:.2f}")
                a_chain.append(f"afade=t=out:st={out_start:.2f}:d={fade_dur:.2f}")
            fc_parts.append(f"[acat]{','.join(a_chain)}[aout]")
            a_map = "[aout]"
        elif extra_idx is not None:
            fc_parts.append(f"[{extra_idx}:a]volume={volume_extra:.2f}[aout]")
            a_map = "[aout]"

        cmd.extend(["-filter_complex", ";".join(fc_parts), "-map", v_map])
        if a_map:
            cmd.extend(["-map", a_map, "-c:a", "aac", "-b:a", "192k"])
        else:
            cmd.append("-an")

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(video_saida.resolve()),
            ]
        )

        print(f"[Timeline] Renderizando {n_segs} segmento(s) (~{total_out_dur:.1f}s)...")
        proc = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            raise RuntimeError(f"FFmpeg falhou com codigo {proc.returncode}")

    print(f"[Timeline] Exportacao concluida: {video_saida}")
    return video_saida


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderiza um projeto de timeline JSON com FFmpeg.")
    parser.add_argument("spec_json", help="Caminho para o arquivo JSON da timeline.")
    args = parser.parse_args()
    spec = json.loads(Path(args.spec_json).read_text(encoding="utf-8-sig"))
    renderizar_timeline(spec)


if __name__ == "__main__":
    main()
