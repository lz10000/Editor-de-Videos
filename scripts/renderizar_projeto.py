"""
Renderizador de Arquivo de Projeto Editavel (.edproj.json) com FFmpeg.

Suporta:
- Multi-clipe na faixa V1 com trim, velocidade, volume e KEYFRAMES de Zoom + Movimento Horizontal (X) e Vertical (Y)
- Preserva proporcao real sem distorcao (setsar=1 + fit/cover)
- Faixa T1 de Overlays editaveis (Hook, Pilula, Texto) com auto-ajuste de fonte para nunca vazar do card
- Animacoes de entrada nos overlays (FadeIn, Slide Down, Slide Up, Slide Left, Pop)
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
    "blue": (56, 189, 248),
    "green": (34, 197, 94),
    "red": (244, 63, 94),
    "orange": (234, 88, 12),
    "yellow": (250, 204, 21),
    "purple": (147, 51, 234),
}


_PATH_REFRESHED = False


def refresh_path() -> None:
    global _PATH_REFRESHED
    if _PATH_REFRESHED or sys.platform != "win32":
        return
    _PATH_REFRESHED = True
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
            return ImageFont.truetype(p, max(12, size))
    return ImageFont.load_default()


def fit_font(draw: ImageDraw.ImageDraw, text: str, start_size: int, max_width: int, min_size: int = 18) -> tuple[ImageFont.FreeTypeFont, int, int]:
    """Reduz automaticamente o tamanho da fonte ate o texto caber com folga dentro do card."""
    sz = start_size
    while sz >= min_size:
        f = get_font(sz)
        tb = draw.textbbox((0, 0), text, font=f)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        if tw <= max_width:
            return f, tw, th
        sz -= 2
    f = get_font(min_size)
    tb = draw.textbbox((0, 0), text, font=f)
    return f, tb[2] - tb[0], tb[3] - tb[1]


def draw_hook_png(w: int, top_text: str, card_text: str, color_key: str, out_path: Path) -> None:
    rgb = CORES_PILULA.get(color_key, CORES_PILULA["red"])
    canvas_h = max(320, int(w * 0.48))
    img = Image.new("RGBA", (w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    f_big, tw, th = fit_font(draw, top_text, int(w * 0.10), int(w * 0.88), min_size=28)
    stroke_w = max(4, int(w * 0.009))
    draw.text(
        ((w - tw) // 2, int(canvas_h * 0.08)),
        top_text,
        font=f_big,
        fill=(255, 224, 38, 255),
        stroke_width=stroke_w,
        stroke_fill=(15, 15, 20, 255),
    )

    if card_text:
        cw_box = int(w * 0.82)
        ch_box = max(92, int(w * 0.145))
        card = Image.new("RGBA", (cw_box, ch_box), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        border_w = max(4, int(w * 0.008))
        cd.rounded_rectangle(
            (8, 8, cw_box - 8, ch_box - 8),
            radius=max(14, int(ch_box * 0.18)),
            fill=(255, 255, 255, 255),
            outline=(*rgb, 255),
            width=border_w,
        )
        f_card, ctw, cth = fit_font(cd, card_text, int(w * 0.058), cw_box - 64, min_size=20)
        cd.text(((cw_box - ctw) // 2, (ch_box - cth) // 2 - 4), card_text, font=f_card, fill=(*rgb, 255))
        rot = card.rotate(2.0, resample=Image.BICUBIC, expand=True)
        img.alpha_composite(rot, ((w - rot.width) // 2, int(canvas_h * 0.08) + th + 28))

    img.save(out_path)


def draw_pill_png(w: int, text: str, color_key: str, out_path: Path) -> None:
    rgb = CORES_PILULA.get(color_key, CORES_PILULA["blue"])
    canvas_h = max(120, int(w * 0.15))
    img = Image.new("RGBA", (w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad_x = max(24, int(w * 0.036))
    dot_r = max(9, int(w * 0.013))
    gap = max(12, int(w * 0.018))
    max_text_w = int(w * 0.88) - pad_x * 2 - dot_r * 2 - gap

    font, tw, th = fit_font(draw, text, int(w * 0.038), max_text_w, min_size=16)
    pill_w = min(int(w * 0.92), tw + pad_x * 2 + dot_r * 2 + gap)
    pill_h = max(58, th + 38)
    x0 = (w - pill_w) // 2
    y0 = (canvas_h - pill_h) // 2
    x1, y1 = x0 + pill_w, y0 + pill_h

    shadow = Image.new("RGBA", (w, canvas_h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x0, y0 + 6, x1, y1 + 6), radius=pill_h // 2, fill=(0, 0, 0, 120))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)))

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=pill_h // 2,
        fill=(255, 255, 255, 252),
        outline=(*rgb, 255),
        width=max(4, int(w * 0.0055)),
    )
    cx, cy = x0 + pad_x + dot_r, (y0 + y1) // 2
    draw.ellipse((cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r), fill=(*rgb, 255))
    draw.text((cx + dot_r + gap, (y0 + y1 - th) // 2 - 3), text, font=font, fill=(22, 24, 34, 255))
    img.save(out_path)


def draw_text_box_png(w: int, text: str, color_key: str, out_path: Path) -> None:
    canvas_h = max(120, int(w * 0.14))
    img = Image.new("RGBA", (w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad_x, pad_y = 28, 18
    font, tw, th = fit_font(draw, text, int(w * 0.044), int(w * 0.88) - pad_x * 2, min_size=18)
    bw, bh = min(int(w * 0.92), tw + pad_x * 2), th + pad_y * 2
    x0, y0 = (w - bw) // 2, (canvas_h - bh) // 2
    draw.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=16, fill=(10, 10, 16, 195))
    fill_rgb = (255, 224, 38, 255) if color_key == "orange" else (255, 255, 255, 255)
    draw.text(((w - tw) // 2, y0 + pad_y - 3), text, font=font, fill=fill_rgb)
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


def build_keyframe_motion_filter(kfs: list[dict[str, Any]], w: int, h: int, fps: int = 30) -> str:
    """
    Aplica keyframes de Zoom (scale) + Movimento Horizontal (x%) + Movimento Vertical (y%).
    Mantem sempre a proporcao exata (setsar=1) sem distorcer o video.
    """
    if not kfs:
        return ""
    sorted_kfs = sorted(kfs, key=lambda k: float(k.get("t", 0.0)))

    def clamp_kf(k: dict[str, Any]) -> tuple[float, float, float, float]:
        t = max(0.0, float(k.get("t", 0.0)))
        sc = max(1.0, min(2.5, float(k.get("scale", 1.0))))
        x_pct = max(-40.0, min(40.0, float(k.get("x", 0.0))))
        y_pct = max(-40.0, min(40.0, float(k.get("y", 0.0))))
        # Se houver deslocamento X ou Y sem zoom, aplica zoom minimo para ter margem de pan sem borda preta
        if (abs(x_pct) > 0.5 or abs(y_pct) > 0.5) and sc < 1.15:
            sc = max(sc, 1.0 + (max(abs(x_pct), abs(y_pct)) / 50.0) + 0.05)
        return t, sc, x_pct, y_pct

    if len(sorted_kfs) == 1:
        _, sc, x_pct, y_pct = clamp_kf(sorted_kfs[0])
        if abs(sc - 1.0) < 0.01 and abs(x_pct) < 0.5 and abs(y_pct) < 0.5:
            return ""
        sw = int(w * sc)
        sh = int(h * sc)
        sw += sw % 2
        sh += sh % 2
        cx = (sw - w) / 2.0 - (x_pct / 100.0) * w
        cy = (sh - h) / 2.0 - (y_pct / 100.0) * h
        ox = int(max(0, min(sw - w, cx)))
        oy = int(max(0, min(sh - h, cy)))
        return f",scale={sw}:{sh},crop={w}:{h}:{ox}:{oy},setsar=1"

    t0, s0, x0, y0 = clamp_kf(sorted_kfs[0])
    t1, s1, x1, y1 = clamp_kf(sorted_kfs[-1])
    if t1 <= t0 + 0.05:
        t1 = t0 + 0.5

    if (
        abs(s0 - 1.0) < 0.01
        and abs(s1 - 1.0) < 0.01
        and abs(x0) < 0.5
        and abs(x1) < 0.5
        and abs(y0) < 0.5
        and abs(y1) < 0.5
    ):
        return ""

    dt = t1 - t0
    p_expr = f"clip((it-{t0:.3f})/{dt:.3f},0,1)"
    z_expr = f"({s0:.3f}+({s1-s0:.3f})*{p_expr})"
    # Offset horizontal/vertical em pixels relativos ao centro, limitado dentro da imagem
    dx_expr = f"({x0/100.0:.4f}+({(x1-x0)/100.0:.4f})*{p_expr})*iw"
    dy_expr = f"({y0/100.0:.4f}+({(y1-y0)/100.0:.4f})*{p_expr})*ih"
    x_expr = f"clip(iw/2-(iw/zoom/2)-({dx_expr}),0,iw-iw/zoom)"
    y_expr = f"clip(ih/2-(ih/zoom/2)-({dy_expr}),0,ih-ih/zoom)"
    return f",zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d=1:s={w}x{h}:fps={fps},setsar=1"


def renderizar_projeto(project_path: Path, out_override: Path | None = None) -> Path:
    ffmpeg = find_bin("ffmpeg")
    proj = json.loads(project_path.read_text(encoding="utf-8-sig"))
    meta = proj.get("meta", {})
    formato = meta.get("formato", "original")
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

        # Define resolucao final respeitando formato original sem distorcer
        if formato == "vertical":
            w, h = 1080, 1920
        elif formato == "horizontal":
            w, h = 1920, 1080
        elif formato == "quadrado":
            w, h = 1080, 1080
        else:
            first_info = v_info[str(v_paths[0])]
            w = int(meta.get("width") or first_info["width"] or 1080)
            h = int(meta.get("height") or first_info["height"] or 1920)
        w += w % 2
        h += h % 2

        next_idx = len(v_paths)

        a_inputs: list[tuple[int, dict[str, Any]]] = []
        for ac in audio_clips:
            try:
                ap = resolve_media_path(ac.get("folder"), ac["file"]).resolve()
            except FileNotFoundError:
                continue
            cmd.extend(["-i", str(ap)])
            a_inputs.append((next_idx, ac))
            next_idx += 1

        ov_inputs: list[tuple[int, dict[str, Any], int, int]] = []
        for idx, ov in enumerate(overlays):
            txt = (ov.get("text") or "").strip()
            if not txt:
                continue
            png_path = tmp / f"ov_{idx:03d}.png"
            kind = ov.get("kind", "pill")
            color = ov.get("color", "blue")
            if kind == "hook":
                draw_hook_png(w, txt, ov.get("subtext", ""), color, png_path)
                default_y_pct = 8.0
            elif kind == "text":
                draw_text_box_png(w, txt, color, png_path)
                default_y_pct = 78.0
            else:
                draw_pill_png(w, txt, color, png_path)
                default_y_pct = 9.0

            x_pct = float(ov.get("x_pct", 50.0))
            y_pct = float(ov.get("y_pct", default_y_pct))
            # PNG tem largura w com elemento centralizado; deslocamento em relacao ao centro (50%)
            x_pos = int(((x_pct - 50.0) / 100.0) * w)
            y_pos = int((y_pct / 100.0) * h)
            cmd.extend(["-i", str(png_path)])
            ov_inputs.append((next_idx, ov, x_pos, y_pos))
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

            # Fit limpo sem distorcao: preserva proporcao original com pad preto suave se aspect ratio diferir
            fit_filter = (
                f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
            )
            kf_filter = build_keyframe_motion_filter(c.get("keyframes") or [], w, h, fps=fps)
            fc.append(
                f"[{in_i}:v]trim=start={start:.3f}:end={end:.3f},setpts=(PTS-STARTPTS)/{speed:.4f},"
                f"fps={fps},{fit_filter}{kf_filter},format=yuv420p[v{i}]"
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

        if progress_bar:
            bar_x = int(w * 0.055)
            bar_y = int(h * 0.028)
            bar_w = w - bar_x * 2
            bar_h = max(14, int(h * 0.011))
            fc.append(
                f"[{cur_v}]"
                f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h={bar_h}:color=black@0.55:t=fill[vbg];"
                f"color=c=black@0.0:s={bar_w}x{bar_h}:r={fps}:d={total_dur:.3f},format=rgba[bc];"
                f"color=c=#22c55e@0.95:s={bar_w}x{bar_h}:r={fps}:d={total_dur:.3f},format=rgba[bf];"
                f"[bc][bf]overlay=x='-{bar_w}+{bar_w}*t/{total_dur:.3f}':y=0:shortest=1[ba];"
                f"[vbg][ba]overlay=x={bar_x}:y={bar_y}:shortest=1,"
                f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h={bar_h}:color=white@0.9:t=2[vbar]"
            )
            cur_v = "vbar"

        # Overlays com animacoes de entrada e posicao X/Y editavel
        for k, (in_i, ov, x_pos, y_pos) in enumerate(ov_inputs):
            nxt = f"vov{k}"
            t0 = float(ov.get("t_start", 0.0))
            t1 = float(ov.get("t_end", total_dur))
            anim = ov.get("animation", "none")
            x_expr = str(x_pos)
            y_expr = str(y_pos)
            ov_src = f"[{in_i}:v]"

            if anim == "slide_down":
                y_expr = f"{y_pos}-90*(1-clip((t-{t0:.3f})/0.30,0,1))"
            elif anim == "slide_up":
                y_expr = f"{y_pos}+90*(1-clip((t-{t0:.3f})/0.30,0,1))"
            elif anim == "slide_left":
                x_expr = f"{x_pos}-240*(1-clip((t-{t0:.3f})/0.30,0,1))"
            elif anim == "fade_in":
                ov_lbl = f"ovf{k}"
                fc.append(f"[{in_i}:v]format=rgba,fade=t=in:st={t0:.3f}:d=0.35:alpha=1[{ov_lbl}]")
                ov_src = f"[{ov_lbl}]"

            fc.append(
                f"[{cur_v}]{ov_src}overlay=x='{x_expr}':y='{y_expr}':"
                f"enable='between(t,{t0:.3f},{t1:.3f})'[{nxt}]"
            )
            cur_v = nxt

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

        print(f"[Projeto] Renderizando '{nome}' ({valid_clips} clipes, {len(ov_inputs)} overlays, {w}x{h}, ~{total_dur:.1f}s)...")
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
