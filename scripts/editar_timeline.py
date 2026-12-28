"""
Renderizador multi-clipe de timeline com FFmpeg.

Suporta juntar multiplos videos diferentes na mesma sequencia, cada um com
trim (start/end), velocidade e volume proprios, alem de audio/narracao extra,
texto/CTA na tela, fade e legendas (.srt).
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

RESOLUCOES = {
    "horizontal": (1920, 1080),
    "vertical": (1080, 1920),
    "quadrado": (1080, 1080),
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
        "width": int(v_stream.get("width", 1280)) if v_stream else 1280,
        "height": int(v_stream.get("height", 720)) if v_stream else 720,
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
    video_saida = Path(spec["video_saida"])
    video_saida.parent.mkdir(parents=True, exist_ok=True)

    # Suporta formato novo multi-clipe (`clipes`) ou legado (`video_entrada` + `segmentos`)
    clipes: list[dict[str, Any]] = spec.get("clipes") or []
    if not clipes and spec.get("video_entrada"):
        for seg in spec.get("segmentos") or []:
            clipes.append(
                {
                    "path": spec["video_entrada"],
                    "start": seg.get("start", 0.0),
                    "end": seg.get("end", 0.0),
                    "speed": seg.get("speed", 1.0),
                    "volume": spec.get("volume", 1.0),
                }
            )

    if not clipes:
        raise ValueError("Nenhum clipe na timeline para exportar.")

    # Deduplica arquivos de entrada e inspeciona cada um
    unique_paths: list[Path] = []
    path_to_idx: dict[str, int] = {}
    media_info: dict[str, dict[str, Any]] = {}

    for c in clipes:
        p = Path(c["path"]).resolve()
        if not p.exists():
            raise FileNotFoundError(f"Arquivo nao encontrado: {p}")
        key = str(p)
        if key not in path_to_idx:
            path_to_idx[key] = len(unique_paths)
            unique_paths.append(p)
            media_info[key] = inspecionar_midia(p)

    formato = spec.get("formato", "original")
    if formato in RESOLUCOES:
        target_w, target_h = RESOLUCOES[formato]
    else:
        first_info = media_info[str(unique_paths[0])]
        target_w = first_info["width"] or 1280
        target_h = first_info["height"] or 720
        # Garante dimensoes pares para libx264
        target_w += target_w % 2
        target_h += target_h % 2

    fade = bool(spec.get("fade", False))
    fade_dur = float(spec.get("fade_duracao", 0.5))
    texto_overlay = (spec.get("texto_overlay") or "").strip()
    texto_pos = spec.get("texto_posicao", "topo")
    texto_inicio = float(spec.get("texto_inicio", 0.0))
    texto_fim = float(spec.get("texto_fim", 5.0))
    audio_extra_str = spec.get("audio_extra")
    audio_extra = Path(audio_extra_str).resolve() if audio_extra_str else None
    volume_extra = float(spec.get("volume_extra", 1.0))
    legenda_str = spec.get("legenda_srt")
    legenda_srt = Path(legenda_str).resolve() if legenda_str else None
    estilo_legenda = spec.get("estilo_legenda", "publicitario")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        cmd: list[str] = [ffmpeg, "-y"]
        for p in unique_paths:
            cmd.extend(["-i", str(p)])

        extra_idx: int | None = None
        if audio_extra and audio_extra.exists():
            extra_idx = len(unique_paths)
            cmd.extend(["-i", str(audio_extra)])

        fc_parts: list[str] = []
        concat_inputs: list[str] = []
        total_out_dur = 0.0
        valid_count = 0

        for idx, c in enumerate(clipes):
            key = str(Path(c["path"]).resolve())
            in_idx = path_to_idx[key]
            info = media_info[key]

            start = max(0.0, float(c.get("start", 0.0)))
            end = float(c.get("end") or info["duration"])
            if end <= start:
                continue

            speed = max(0.25, min(4.0, float(c.get("speed", 1.0))))
            vol = max(0.0, min(3.0, float(c.get("volume", 1.0))))
            seg_out_dur = (end - start) / speed
            total_out_dur += seg_out_dur
            valid_count += 1

            v_lbl = f"v{idx}"
            a_lbl = f"a{idx}"

            # Normaliza resolucao, fps e sar para concat multi-clipe sem erro
            fc_parts.append(
                f"[{in_idx}:v]trim=start={start:.3f}:end={end:.3f},setpts=(PTS-STARTPTS)/{speed:.4f},"
                f"fps=30,scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h},setsar=1,format=yuv420p[{v_lbl}]"
            )

            if info["has_audio"]:
                atempo = build_atempo_chain(speed)
                fc_parts.append(
                    f"[{in_idx}:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS,"
                    f"{atempo},volume={vol:.2f},aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[{a_lbl}]"
                )
            else:
                fc_parts.append(
                    f"anullsrc=r=44100:cl=stereo,atrim=duration={seg_out_dur:.3f},asetpts=PTS-STARTPTS[{a_lbl}]"
                )

            concat_inputs.append(f"[{v_lbl}][{a_lbl}]")

        if valid_count == 0:
            raise ValueError("Nenhum trecho valido para exportar.")

        fc_parts.append(f"{''.join(concat_inputs)}concat=n={valid_count}:v=1:a=1[vcat][acat]")

        # Filtros finais no video
        v_chain: list[str] = []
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
                f"drawtext={font_opt}text='{esc}':fontcolor=white:fontsize=46:box=1:boxcolor=black@0.58:"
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
        if extra_idx is not None:
            fc_parts.append(
                f"[{extra_idx}:a]volume={volume_extra:.2f},aresample=44100,"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo[aextra]"
            )
            fc_parts.append("[acat][aextra]amix=inputs=2:duration=first:dropout_transition=2[aout]")
            a_map = "[aout]"
        elif fade and total_out_dur > fade_dur * 2:
            out_start = max(0.0, total_out_dur - fade_dur)
            fc_parts.append(
                f"[acat]afade=t=in:st=0:d={fade_dur:.2f},afade=t=out:st={out_start:.2f}:d={fade_dur:.2f}[aout]"
            )
            a_map = "[aout]"
        else:
            a_map = "[acat]"

        cmd.extend(
            [
                "-filter_complex",
                ";".join(fc_parts),
                "-map",
                v_map,
                "-map",
                a_map,
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(video_saida.resolve()),
            ]
        )

        print(f"[Timeline] Renderizando {valid_count} clipe(s) (~{total_out_dur:.1f}s) em {target_w}x{target_h}...")
        proc = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            raise RuntimeError(f"FFmpeg falhou com codigo {proc.returncode}")

    print(f"[Timeline] Exportacao concluida: {video_saida}")
    return video_saida


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderiza um projeto multi-clipe de timeline JSON com FFmpeg.")
    parser.add_argument("spec_json", help="Caminho para o arquivo JSON da timeline.")
    args = parser.parse_args()
    spec = json.loads(Path(args.spec_json).read_text(encoding="utf-8-sig"))
    renderizar_timeline(spec)


if __name__ == "__main__":
    main()
