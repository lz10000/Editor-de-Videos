"""
Monta e renderiza a serie infantil completa "A Historia do Esquilo Nozinho"
(Partes 1, 2, 3 e 4, ~1 min cada, 1080x1920, voz feminina Francisca, legendas infantis).

Cada parte gera:
- projetos/assets/cenas_<slug>/cena01..04.mp4 (sem zoom/legendas embutidas)
- exportacao/<slug>.ass (legendas infantis em blocos curtos de 2 linhas via Whisper)
- projetos/<slug>.edproj.json (editavel no Web Studio com keyframes ◆ suaves)
- exportacao/<slug>.mp4 (render final via scripts/renderizar_projeto.py)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
BRAIN_DIR = Path(r"C:\Users\LuizJúnior\.gemini\antigravity\brain\c5ad3cc8-7320-4022-850e-7e799dd30598")
PDF_PATH = BASE_DIR / "videos brutos" / "a-historia-do-esquilo.pdf"
TIMINGS_FILE = BASE_DIR / "projetos" / "assets" / "esquilo_nozinho_timings.json"
IMG_DIR = BASE_DIR / "projetos" / "assets" / "img_esquilo_nozinho"
RENDER_PROJ_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

AI_IMAGES = {
    "p1_c1": BRAIN_DIR / "squirrel_nutkin_scene_1798652568831.jpg",
    "p1_c2": BRAIN_DIR / "squirrel_nutkin_rafts_1798652579762.jpg",
    "p1_c3": BRAIN_DIR / "squirrel_nutkin_owl_doorway_1798652570164.jpg",
    "p1_c4": BRAIN_DIR / "nozinho_owl_storybook_1798652569362.jpg",
    "p2_c1": BRAIN_DIR / "nutkin_tickling_owl_1798652757801.jpg",
    "p2_c2": BRAIN_DIR / "nozinho_peeking_keyhole_1798652766760.jpg",
    "p2_c3": BRAIN_DIR / "squirrel_nutkin_marbles_1798652757906.jpg",
    "p2_c4": BRAIN_DIR / "nozinho_storybook_shore_1798652762793.jpg",
    "p3_c1": BRAIN_DIR / "squirrel_nutkin_owl_gifts_1798652971025.jpg",
    "p3_c2": BRAIN_DIR / "nutkin_honeycomb_storybook_1798652973105.jpg",
    "p3_c3": BRAIN_DIR / "squirrel_bowling_crabapple_1798652973938.jpg",
    "p3_c4": BRAIN_DIR / "squirrel_nutkin_egg_offering_1798652975186.jpg",
    "p4_c1": BRAIN_DIR / "squirrel_nutkin_owl_dance_1798652971000.jpg",
    "p4_c4": BRAIN_DIR / "nozinho_oak_branch_finale_1798652983426.jpg",
}

# Fallback usando as proprias pranchas em aquarela do livro PDF para p4_c2 (pag 27) e p4_c3 (pag 29)
PDF_PLATE_PAGES = {
    "p4_c2": 26,  # 0-indexed -> pagina 27
    "p4_c3": 28,  # 0-indexed -> pagina 29
}

KF_GENTLE = [
    ({"t": 0.0, "scale": 1.0, "x": 0, "y": 0}, {"scale": 1.12, "x": 0, "y": -3}),
    ({"t": 0.0, "scale": 1.10, "x": -3, "y": 0}, {"scale": 1.02, "x": 3, "y": 0}),
    ({"t": 0.0, "scale": 1.0, "x": 2, "y": 2}, {"scale": 1.12, "x": -2, "y": -2}),
    ({"t": 0.0, "scale": 1.10, "x": 0, "y": -2}, {"scale": 1.02, "x": 0, "y": 2}),
]

_PATH_OK = False


def refresh_path() -> None:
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


def crop_to_9x16(im: Image.Image) -> Image.Image:
    im = im.convert("RGB")
    tr = 1080 / 1920
    w, h = im.size
    if w / h > tr:
        nw = int(h * tr)
        left = (w - nw) // 2
        im = im.crop((left, 0, left + nw, h))
    else:
        nh = int(w / tr)
        top = (h - nh) // 2
        im = im.crop((0, top, w, top + nh))
    return im.resize((1080, 1920), Image.Resampling.LANCZOS)


def render_pdf_plate(page_idx: int, out_png: Path) -> None:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(PDF_PATH))
    page = pdf[page_idx]
    pil = page.render(scale=3.0).to_pil().convert("RGB")
    w, h = pil.size
    # Recorta a parte inferior (ilustracao em aquarela pura, removendo o texto do topo e o numero de pagina)
    art = pil.crop((int(w * 0.04), int(h * 0.34), int(w * 0.96), int(h * 0.93)))
    # Enquadra em fundo creme aquarela suave 1080x1920
    bg_color = pil.getpixel((20, 20))
    canvas = Image.new("RGB", (1080, 1920), bg_color)
    # Escala a arte para preencher a largura com folga elegante
    scale = 1080 / art.width
    new_h = int(art.height * scale)
    art_resized = art.resize((1080, new_h), Image.Resampling.LANCZOS)
    y0 = max(140, (1920 - new_h) // 2 - 40)
    canvas.paste(art_resized, (0, y0))
    canvas.save(out_png, "PNG")


def ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    return f"{cs // 360000}:{(cs % 360000) // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def gerar_legendas_infantis(model, mp3_path: Path, out_ass: Path) -> None:
    """Gera legendas em frases curtas de 2 linhas no estilo do video infantil de referencia."""
    res = model.transcribe(str(mp3_path), language="pt", word_timestamps=True, verbose=False)
    words = []
    for seg in res.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if txt:
                words.append({"text": txt, "start": float(w["start"]), "end": float(w["end"])})

    # Agrupa em blocos de 5 a 7 palavras (2 linhas curtas super legiveis para criancas)
    chunks = []
    i = 0
    while i < len(words):
        grp = words[i : i + 6]
        text_list = [x["text"] for x in grp]
        if len(text_list) >= 4:
            mid = len(text_list) // 2
            line = " ".join(text_list[:mid]) + "\\N" + " ".join(text_list[mid:])
        else:
            line = " ".join(text_list)
        chunks.append({"start": grp[0]["start"], "end": grp[-1]["end"], "text": line})
        i += 6

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: KidsSub,Arial Rounded MT Bold,58,&H00E8FFF8,&H0015CCFA,&H00141414,&H80000000,-1,0,0,0,100,100,0,0,1,6,3,2,70,70,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for idx, ch in enumerate(chunks):
        t0 = ch["start"]
        t1 = max(t0 + 0.4, ch["end"])
        if idx + 1 < len(chunks):
            t1 = min(t1, chunks[idx + 1]["start"] - 0.02)
        lines.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},KidsSub,,0,0,0,,{ch['text']}\n")

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text("".join(lines), encoding="utf-8")


def main() -> None:
    refresh_path()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg nao encontrado.")

    IMG_DIR.mkdir(parents=True, exist_ok=True)
    timings = json.loads(TIMINGS_FILE.read_text(encoding="utf-8-sig"))

    # 1. Prepara todas as 16 ilustracoes 1080x1920 PNG
    png_map: dict[str, Path] = {}
    for cid, src in AI_IMAGES.items():
        dst = IMG_DIR / f"{cid}.png"
        crop_to_9x16(Image.open(src)).save(dst, "PNG")
        png_map[cid] = dst
    for cid, p_idx in PDF_PLATE_PAGES.items():
        dst = IMG_DIR / f"{cid}.png"
        render_pdf_plate(p_idx, dst)
        png_map[cid] = dst
    print(f"[Esquilo] 16 ilustracoes 1080x1920 prontas em {IMG_DIR}")

    # 2. Carrega Whisper uma unica vez para legendar as 4 partes
    import whisper

    print("[Whisper] Carregando modelo 'small'...")
    w_model = whisper.load_model("small")

    for slug, pdata in timings.items():
        cenas_dir = BASE_DIR / "projetos" / "assets" / f"cenas_{slug}"
        cenas_dir.mkdir(parents=True, exist_ok=True)
        mp3_path = BASE_DIR / "projetos" / "assets" / pdata["audio"]
        out_ass = BASE_DIR / "exportação" / f"{slug}.ass"

        print(f"[Esquilo] Gerando legendas infantis para {slug}...")
        gerar_legendas_infantis(w_model, mp3_path, out_ass)

        video_clips = []
        for idx, sc in enumerate(pdata["scenes"]):
            cid = sc["id"]
            dur = float(sc["scene_dur"])
            out_mp4 = cenas_dir / f"{cid}.mp4"
            cmd = [
                ffmpeg,
                "-y",
                "-loop",
                "1",
                "-i",
                str(png_map[cid]),
                "-t",
                f"{dur:.3f}",
                "-r",
                "30",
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
            k0, k1_b = KF_GENTLE[idx % len(KF_GENTLE)]
            video_clips.append(
                {
                    "folder": "projetos",
                    "video": f"assets/cenas_{slug}/{cid}.mp4",
                    "duration": dur,
                    "start": 0.0,
                    "end": dur,
                    "speed": 1.0,
                    "volume": 0.0,
                    "keyframes": [dict(k0), {"t": dur, **k1_b}],
                }
            )

        proj = {
            "version": 1,
            "meta": {
                "name": slug,
                "formato": "vertical",
                "width": 1080,
                "height": 1920,
                "fps": 30,
                "progress_bar": False,
                "fade": True,
            },
            "tracks": {
                "video": video_clips,
                "overlays": [],
                "audio": [
                    {
                        "label": f"Narração Infantil ({pdata['titulo']})",
                        "folder": "projetos",
                        "file": f"assets/{pdata['audio']}",
                        "t_start": 0.0,
                        "duration": float(pdata["total_duration"]),
                        "volume": 1.0,
                    }
                ],
                "subtitles": {
                    "folder": "exportacao",
                    "file": f"{slug}.ass",
                },
            },
        }
        proj_path = BASE_DIR / "projetos" / f"{slug}.edproj.json"
        proj_path.write_text(json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8")

        print(f"[Esquilo] Renderizando video final exportacao/{slug}.mp4 ...")
        subprocess.run([sys.executable, str(RENDER_PROJ_SCRIPT), str(proj_path)], check=True)

    print("[Esquilo] SERIE COMPLETA (PARTES 1, 2, 3 E 4) CONCLUIDA!")


if __name__ == "__main__":
    main()
