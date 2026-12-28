"""
Renderizador de Arquivo de Projeto Editavel (.edproj.json) com FFmpeg.

Suporta:
- Multi-clipe na faixa V1 com trim (start/end), velocidade, volume e KEYFRAMES (scale/zoom, x, y)
- Faixa T1 de Overlays editaveis: Hook, Pilula arredondada colorida e Texto livre
- Barra de progresso verde animada (opcional)
- Faixa A1 de multiplos audios/narracoes posicionados no tempo (t_start)
- Legendas (.ass ou .srt)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BASE_DIR = Path(__file__).resolve().parent.parent
FOLDERS = {
    "brutos": BASE_DIR / "videos brutos",
    "referencia": BASE_DIR / "referencia de estilo",
    "exportacao": BASE_DIR / "exportação",
    "projetos": BASE_DIR / "projetos",
}

CORES_PILULA = {
    "blue": (37, 99, 235),
    "green": (22, 163, 74),
    "red": (220, 38, 38),
    "orange": (234, 88, 12),
    "purple": (147, 51, 234),
}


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


def resolve_media_path(folder: str | None, rel_path: str) -> Path:
    p = Path(rel_path)
    if p.is_absolute() and p.exists():
        return p
    if folder and folder in FOLDERS:
        cand = FOLDERS[folder] / rel_path
        if cand.exists():
            return cand
    cand2 = BASE_DIR / rel_path
    if cand2.exists():
        return cand2
    raise FileNotFoundError(f"Midia nao encontrada: {folder}/{rel_path}")


def probe_media(path: Path) -> dict[str, Any]:
    ffprobe = find_bin("ffprobe")
    proc = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "duration": float(data.get("format", {}).get("duration", 0.0) or 0.0),
        "width": int(v.get("width", 1080)) if v else 1080,
        "height": int(v.get("height", 1920)) if v else 1920,
        "has_audio": a is not None,
    }


def get_font(size: int) -> ImageFont.FreeTypeFont:
    for p in ("C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def draw_hook_png(w: int, top_text: str, card_text: str, color_key: str, out_path: Path) -> None:
    rgb = CORES_PILULA.get(color_key, CORES_PILULA["red"])
    img = Image.new("RGBA", (w, 520), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    f_big = get_font(max(64, int(w * 0.102)))
    tb = draw.textbbox((0, 0), top_text, font=f_big)
    tw = tb[2] - tb[0]
    draw.text(
        ((w - tw) // 2, 55),
        top_text,
        font=f_big,
        fill=(255, 224, 38, 255),
        stroke_width=10,
        stroke_fill=(15, 15, 20, 255),
    )

    if card_text:
        cw_box = int(w * 0.80)
        ch_box = 165
        card = Image.new("RGBA", (cw_box, ch_box), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle((10, 10, cw_box - 10, ch_box - 10), radius=24, fill=(255, 255, 255, 255), outline=(*rgb, 255), width=9)
        f_card = get_font(max(40, int(w * 0.06)))
        cb = cd.textbbox((0, 0), card_text, font=f_card)
        cd.text(((cw_box - (cb[2] - cb[0])) // 2, (ch_box - (cb[3] - cb[1])) // 2 - 6), card_text, font=f_card, fill=(*rgb, 255))
        rot = card.rotate(2.0, resample=Image.BICUBIC, expand=True)
        img.alpha_composite(rot, ((w - rot.width) // 2, 210))

    img.save(out_path)


def draw_pill_png(w: int, text: str, color_key: str, out_path: Path) -> None:
    rgb = CORES_PILULA.get(color_key, CORES_PILULA["blue"])
    img = Image.new("RGBA", (w, 160), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font = get_font(max(28, int(w * 0.038)))
    tb = draw.textbbox((0, 0), text, font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]

    pad_x, dot_r, gap = 42, 14, 20
    pill_w = min(w - 50, tw + pad_x * 2 + dot_r * 2 + gap)
    pill_h = 92
    x0, y0 = (w - pill_w) // 2, 32
    x1, y1 = x0 + pill_w, y0 + pill_h

    shadow = Image.new("RGBA", (w, 160), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 7, x1, y1 + 7), radius=pill_h // 2, fill=(0, 0, 0, 120))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(7)))

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((x0, y0, x1, y1), radius=pill_h // 2, fill=(255, 255, 255, 252), outline=(*rgb, 255), width=6)
    cx, cy = x0 + pad_x + dot_r, (y0 + y1) // 2
    draw.ellipse((cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r), fill=(*rgb, 255))
    draw.text((cx + dot_r + gap, (y0 + y1 - th) // 2 - 4), text, font=font, fill=(22, 24, 34, 255))
    img.save(out_path)


def draw_text_box_png(w: int, text: str, color_key: str, out_path: Path) -> None:
    img = Image.new("RGBA", (w, 150), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = get_font(max(32, int(w * 0.044)))
    tb = draw.textbbox((0, 0), text, font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    pad_x, pad_y = 32, 20
    bw, bh = min(w - 40, tw + pad_x * 2), th + pad_y * 2
    x0, y0 = (w - bw) // 2, (150 - bh) // 2
    draw.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=18, fill=(10, 10, 16, 190))
    fill_rgb = (255, 224, 38, 255) if color_key == "orange" else (255, 255, 255, 255)
    draw.text(((w - tw) // 2, y0 + pad_y - 4), text, font=font, fill=fill_rgb)
    img.save(out_path)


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


def build_keyframe_scale_filter(kfs: list[dict[str, Any]], w: int, h: int) -> str:
    """Converte keyframes de scale/zoom em filtro zoompan suave (ou scale+crop estatico se 1 kf)."""
    if not kfs:
        return ""
    sorted_kfs = sorted(kfs, key=lambda k: float(k.get("t", 0.0)))
    if len(sorted_kfs) == 1:
        sc = max(1.0, min(2.5, float(sorted_kfs[0].get("scale", 1.0))))
        if abs(sc - 1.0) < 0.01:
            return ""
        sw = int(w * sc)
        sh = int(h * sc)
        sw += sw % 2
        sh += sh % 2
        ox = int((sw - w) / 2 - float(sorted_kfs[0].get("x", 0.0)))
        oy = int((sh - h) / 2 - float(sorted_kfs[0].get("y", 0.0)))
        ox = max(0, min(sw - w, ox))
        oy = max(0, min(sh - h, oy))
        return f",scale={sw}:{sh},crop={w}:{h}:{ox}:{oy}"

    # Interpolacao linear entre primeiro e ultimo keyframe via zoompan a 30fps
    k0, k1 = sorted_kfs[0], sorted_kfs[-1]
    t0, t1 = float(k0.get("t", 0.0)), max(float(k0.get("t", 0.0)) + 0.1, float(k1.get("t", 1.0)))
    s0 = max(1.0, min(2.5, float(k0.get("scale", 1.0))))
    s1 = max(1.0, min(2.5, float(k1.get("scale", 1.0))))
    if abs(s1 - s0) < 0.01 and abs(s0 - 1.0) < 0.01:
        return ""
    # zoompan d=1 mantem 1 frame de saida por frame de entrada
    z_expr = f"if(lt(it,{t0:.2f}),{s0:.3f},if(gt(it,{t1:.2f}),{s1:.3f},{s0:.3f}+({s1-s0:.3f})*(it-{t0:.2f})/{t1-t0:.2f}))"
    return f",zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps=30"


def renderizar_projeto(project_path: Path, out_override: Path | None = None) -> Path:
    ffmpeg = find_bin("ffmpeg")
    proj = json.loads(project_path.read_text(encoding="utf-8-sig"))
    meta = proj.get("meta", {})
    w = int(meta.get("width", 1080))
    h = int(meta.get("height", 1920))
    w += w % 2
    h += h % 2
    fps = int(meta.get("fps", 30))
    progress_bar = bool(meta.get("progress_bar", False))
    fade = bool(meta.get("fade", False))

    nome = meta.get("name") or project_path.stem.replace(".edproj", "")
    out_video = out_override or (FOLDERS["exportacao"] / f"{nome}.mp4")
    out_video.parent.mkdir(parents=True, exist_ok=True)

    tracks = proj.get("tracks", {})
    video_clips: list[dict[str, Any]] = tracks.get("video", [])
    overlays: list[dict[str, Any]] = tracks.get("overlays", [])
    audio_clips: list[dict[str, Any]] = tracks.get("audio", [])
    subtitle_cfg: dict[str, Any] | None = tracks.get("subtitles")

    if not video_clips:
        raise ValueError("Projeto sem clipes de video na faixa V1.")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        cmd: list[str] = [ffmpeg, "-y"]

        # Inputs de video (deduplicados)
        v_paths: list[Path] = []
        v_map_idx: dict[str, int] = {}
        v_info: dict[str, dict[str, Any]] = {}
        for c in video_clips:
            p = resolve_media_path(c.get("folder"), c["video"]).resolve()
            k = str(p)
            if k not in v_map_idx:
                v_map_idx[k] = len(v_paths)
                v_paths.append(p)
                v_info[k] = probe_media(p)
                cmd.extend(["-i", str(p)])

        next_idx = len(v_paths)

        # Inputs de audio da faixa A1
        a_inputs: list[tuple[int, dict[str, Any]]] = []
        for ac in audio_clips:
            try:
                ap = resolve_media_path(ac.get("folder"), ac["file"]).resolve()
            except FileNotFoundError:
                continue
            cmd.extend(["-i", str(ap)])
            a_inputs.append((next_idx, ac))
            next_idx += 1

        # Inputs de PNGs de overlays (Hook / Pilula / Texto)
        ov_inputs: list[tuple[int, dict[str, Any], int]] = []
        for idx, ov in enumerate(overlays):
            txt = (ov.get("text") or "").strip()
            if not txt:
                continue
            png_path = tmp / f"ov_{idx:03d}.png"
            kind = ov.get("kind", "pill")
            color = ov.get("color", "blue")
            if kind == "hook":
                draw_hook_png(w, txt, ov.get("subtext", ""), color, png_path)
                y_pos = int(ov.get("y", 105))
            elif kind == "text":
                draw_text_box_png(w, txt, color, png_path)
                y_pos = int(ov.get("y", int(h * 0.72)))
            else:
                draw_pill_png(w, txt, color, png_path)
                y_pos = int(ov.get("y", 125))
            cmd.extend(["-i", str(png_path)])
            ov_inputs.append((next_idx, ov, y_pos))
            next_idx += 1

        fc: list[str] = []
        concat_in: list[str] = []
        total_dur = 0.0
        valid_clips = 0

        for i, c in enumerate(video_clips):
            p = resolve_media_path(c.get("folder"), c["video"]).resolve()
            k = str(p)
            in_i = v_map_idx[k]
            info = v_info[k]
            start = max(0.0, float(c.get("start", 0.0)))
            end = float(c.get("end") or info["duration"])
            if end <= start:
                continue
            speed = max(0.25, min(4.0, float(c.get("speed", 1.0))))
            vol = max(0.0, min(3.0, float(c.get("volume", 1.0))))
            seg_dur = (end - start) / speed
            total_dur += seg_dur
            valid_clips += 1

            kf_filter = build_keyframe_scale_filter(c.get("keyframes") or [], w, h)
            fc.append(
                f"[{in_i}:v]trim=start={start:.3f}:end={end:.3f},setpts=(PTS-STARTPTS)/{speed:.4f},"
                f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
                f"{kf_filter},format=yuv420p[v{i}]"
            )
            if info["has_audio"] and vol > 0.001:
                atempo = build_atempo_chain(speed)
                fc.append(
                    f"[{in_i}:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS,"
                    f"{atempo},volume={vol:.2f},aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]"
                )
            else:
                fc.append(
                    f"anullsrc=r=44100:cl=stereo,atrim=duration={seg_dur:.3f},asetpts=PTS-STARTPTS[a{i}]"
                )
            concat_in.append(f"[v{i}][a{i}]")

        if valid_clips == 0:
            raise ValueError("Nenhum trecho valido para renderizar.")

        fc.append(f"{''.join(concat_in)}concat=n={valid_clips}:v=1:a=1[vcat][acat]")
        cur_v = "vcat"

        # Barra de progresso verde animada (opcional, estilo referencia)
        if progress_bar:
            bar_x, bar_y, bar_w, bar_h = 60, 58, w - 120, 22
            fc.append(
                f"[{cur_v}]"
                f"drawbox=x=0:y=0:w={w}:h=300:color=black@0.26:t=fill,"
                f"drawbox=x=0:y={h-500}:w={w}:h=500:color=black@0.30:t=fill,"
                f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h={bar_h}:color=black@0.55:t=fill[vbg];"
                f"color=c=black@0.0:s={bar_w}x{bar_h}:r={fps}:d={total_dur:.3f},format=rgba[bc];"
                f"color=c=#22c55e@0.95:s={bar_w}x{bar_h}:r={fps}:d={total_dur:.3f},format=rgba[bf];"
                f"[bc][bf]overlay=x='-{bar_w}+{bar_w}*t/{total_dur:.3f}':y=0:shortest=1[ba];"
                f"[vbg][ba]overlay=x={bar_x}:y={bar_y}:shortest=1,"
                f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h={bar_h}:color=white@0.9:t=3[vbar]"
            )
            cur_v = "vbar"

        # Overlays (Hooks, Pilulas, Textos)
        for k, (in_i, ov, y_pos) in enumerate(ov_inputs):
            nxt = f"vov{k}"
            t0 = float(ov.get("t_start", 0.0))
            t1 = float(ov.get("t_end", total_dur))
            fc.append(f"[{cur_v}][{in_i}:v]overlay=x=0:y={y_pos}:enable='between(t,{t0:.3f},{t1:.3f})'[{nxt}]")
            cur_v = nxt

        # Legendas (.ass ou .srt)
        if subtitle_cfg and subtitle_cfg.get("file"):
            try:
                sp = resolve_media_path(subtitle_cfg.get("folder"), subtitle_cfg["file"]).resolve()
                ext = sp.suffix.lower()
                local_sub = tmp / f"sub{ext}"
                shutil.copy2(sp, local_sub)
                if ext == ".ass":
                    fc.append(f"[{cur_v}]ass=sub.ass[vsub]")
                else:
                    fc.append(
                        f"[{cur_v}]subtitles=sub.srt:force_style='FontName=Arial,FontSize=24,Bold=1,"
                        f"PrimaryColour=&H0000E5FF,OutlineColour=&H00000000,Outline=3,Alignment=2,MarginV=48'[vsub]"
                    )
                cur_v = "vsub"
            except FileNotFoundError:
                pass

        if fade and total_dur > 1.2:
            fc.append(f"[{cur_v}]fade=t=in:st=0:d=0.45,fade=t=out:st={total_dur-0.45:.2f}:d=0.45[vfade]")
            cur_v = "vfade"

        # Mixagem da faixa A1 (audios/narracoes posicionados no tempo)
        if a_inputs:
            mix_labels = ["[acat]"]
            for k, (in_i, ac) in enumerate(a_inputs):
                delay_ms = max(0, int(round(float(ac.get("t_start", 0.0)) * 1000)))
                vol = max(0.0, min(3.0, float(ac.get("volume", 1.0))))
                fc.append(
                    f"[{in_i}:a]volume={vol:.2f},aresample=44100,"
                    f"aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[ax{k}]"
                )
                mix_labels.append(f"[ax{k}]")
            fc.append(
                f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0[afinal]"
            )
            a_map = "[afinal]"
        else:
            a_map = "[acat]"

        cmd.extend(
            [
                "-filter_complex",
                ";".join(fc),
                "-map",
                f"[{cur_v}]",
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
                str(out_video.resolve()),
            ]
        )

        print(f"[Projeto] Renderizando '{nome}' ({valid_clips} clipes, {len(ov_inputs)} overlays, {len(a_inputs)} audios, ~{total_dur:.1f}s)...")
        proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            raise RuntimeError(f"FFmpeg falhou com codigo {proc.returncode}")

    print(f"[Projeto] Exportado com sucesso: {out_video}")
    return out_video


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderiza um arquivo de projeto editavel (.edproj.json).")
    parser.add_argument("projeto", help="Caminho do arquivo .edproj.json")
    parser.add_argument("--saida", help="Caminho opcional do MP4 de saida")
    args = parser.parse_args()
    renderizar_projeto(Path(args.projeto), Path(args.saida) if args.saida else None)


if __name__ == "__main__":
    main()
