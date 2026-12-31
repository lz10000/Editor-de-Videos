"""
Produz o video vertical viral 9:16 (1080x1920, ~56s) narrando a Cena 3 do Episodio 1
de Harry Potter ("A Cobra no Zoologico", 23:25-26:45):
- Voz GRATUITA ElevenLabs (George / JBFqnCBsd6RMkjVDRZzb, eleven_v4, puro -17 LUFS / -1.5 dBTP)
- 21 cortes dinamicos (2.3s a 3.2s, audio original mutado) em 9:16 sem distorcao:
  * close/medio: crop vertical inteligente focado no personagem/cobra
  * plano aberto: fundo desfocado da propria cena + plano nitido centralizado
- Keyframes ◆ sutis (Zoom, X, Y) no .edproj.json
- Legendas .ass amplas e limpas geradas com openai-whisper a partir da narracao ElevenLabs
- 100% editavel no Editor Web Studio (http://127.0.0.1:8000)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

from elevenlabs import ElevenLabs, VoiceSettings  # noqa: E402

SLUG = "hp_ep01_cena03_cobra_zoologico"
EPISODE = BASE_DIR / "videos brutos" / "Assistir Harry Potter 1ª Temporada Episódio 1.mp4"
ASSETS_DIR = BASE_DIR / "projetos" / "assets"
CENAS_DIR = ASSETS_DIR / f"cenas_{SLUG}"
OUT_MP3 = ASSETS_DIR / f"{SLUG}_narracao.mp3"
OUT_ASS = BASE_DIR / "exportação" / f"{SLUG}.ass"
PROJ_PATH = BASE_DIR / "projetos" / f"{SLUG}.edproj.json"
RENDER_PROJ_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

# Voz premade GRATUITA da ElevenLabs (George - narrador caloroso e envolvente)
VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"
VOICE_NAME = "George"
MODEL_ID = "eleven_v4"

NARRACAO_TEXTO = (
    "O que acontece quando um garoto descobre que consegue conversar com uma cobra gigante no zoológico? "
    "No aniversário do Duda, ninguém deu atenção pra píton que parecia dormindo no terrário. "
    "Mas quando Harry ficou sozinho e pediu desculpas pelo primo, a cobra levantou a cabeça... e respondeu pra ele. "
    "Duda viu o bicho se mexer, empurrou Harry no chão e colou a cara no vidro. "
    "No segundo seguinte, o vidro simplesmente desapareceu. "
    "A cobra gigante escapou na hora, se enrolou no Duda enquanto tia Petúnia gritava em pânico e tio Valter não sabia o que fazer. "
    "Antes de fugir pelo corredor, a serpente ainda parou e agradeceu a Harry. "
    "Em casa, Valter trancou o sobrinho no armário, enquanto Petúnia sussurrava apavorada que estava acontecendo de novo. "
    "Quer a parte quatro? Comenta aí!"
)

# 21 cortes dinamicos da Cena 3 (23:25-26:45), cada corte ~2.3s a 3.0s (nunca > 4.5s)
# (timestamp_inicio_seg, peso_duracao, modo_9x16, x_focus_0_a_1, kf_zoom_ini, kf_zoom_fim, kf_x_ini, kf_x_fim)
CUT_SPECS: list[tuple[float, float, str, float, float, float, float, float]] = [
    # 0-3s HOOK visual: cobra gigante acordando -> cobra enrolada no Duda
    (1455.0, 2.7, "crop", 0.55, 1.00, 1.08, 0.0, 0.0),
    (1525.0, 2.6, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    # Aniversario do Duda no reptilario
    (1415.0, 2.7, "blur_bg", 0.50, 1.04, 1.00, 0.0, 0.0),
    (1425.0, 2.7, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    (1435.0, 2.6, "crop", 0.56, 1.05, 1.00, -1.0, 1.0),
    # Harry sozinho falando com a cobra que responde
    (1450.0, 2.8, "crop", 0.52, 1.00, 1.07, 0.0, 0.0),
    (1465.0, 2.8, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    # Duda empurra Harry no chao e cola a cara no vidro
    (1474.5, 2.8, "crop", 0.45, 1.00, 1.08, 1.0, -1.0),
    (1485.0, 2.8, "crop", 0.44, 1.05, 1.00, -1.0, 1.0),
    # O vidro desaparece e a cobra sai em cima do Duda!
    (1495.5, 2.8, "crop", 0.52, 1.00, 1.08, 0.0, 0.0),
    (1505.5, 2.7, "crop", 0.42, 1.05, 1.00, -1.0, 1.0),
    # Panico total: Petunia gritando, cobra enrolada, Valter desesperado
    (1515.5, 2.8, "crop", 0.52, 1.00, 1.08, 0.0, 0.0),
    (1522.0, 2.8, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    (1528.0, 2.7, "blur_bg", 0.50, 1.05, 1.00, 0.0, 0.0),
    # Cobra foge pelo corredor e agradece a Harry
    (1535.5, 2.9, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    (1545.0, 2.8, "crop", 0.45, 1.00, 1.07, 1.0, -1.0),
    # Em casa: Valter tranca Harry no armario sob a escada
    (1553.0, 2.8, "crop", 0.50, 1.05, 1.00, -1.0, 1.0),
    (1561.0, 2.7, "blur_bg", 0.50, 1.00, 1.05, 0.0, 0.0),
    # Petunia apavorada: "esta acontecendo de novo"
    (1569.5, 2.9, "crop", 0.54, 1.00, 1.07, 0.0, 0.0),
    # Fechamento com Harry no escuro pensando + gancho parte 4
    (1593.0, 2.9, "crop", 0.42, 1.00, 1.08, 0.0, 0.0),
    (1601.5, 2.9, "blur_bg", 0.50, 1.05, 1.00, 0.0, 0.0),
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


def probe_dur(p: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    proc = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", str(p)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return float(json.loads(proc.stdout)["format"]["duration"])


def generate_elevenlabs_audio() -> float:
    ffmpeg = shutil.which("ffmpeg")
    client = ElevenLabs()
    print(f"[ElevenLabs] Gerando narracao pura com voz GRATUITA {VOICE_NAME} ({VOICE_ID} / {MODEL_ID})...", flush=True)

    with tempfile.TemporaryDirectory() as td:
        raw_mp3 = Path(td) / "raw.mp3"
        audio = client.text_to_speech.convert(
            text=NARRACAO_TEXTO,
            voice_id=VOICE_ID,
            model_id=MODEL_ID,
            language_code="pt",
            output_format="mp3_44100_128",
            voice_settings=VoiceSettings(stability=0.62, similarity_boost=0.80),
        )
        with open(raw_mp3, "wb") as f:
            for chunk in audio:
                f.write(chunk)

        OUT_MP3.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(raw_mp3),
                "-af",
                "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,loudnorm=I=-17:TP=-1.5:LRA=9",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                str(OUT_MP3),
            ],
            check=True,
            capture_output=True,
        )
    dur = probe_dur(OUT_MP3)
    print(f"[ElevenLabs] Narracao pronta: {dur:.2f}s ({OUT_MP3.name})", flush=True)
    return dur


def extract_9x16_cuts(total_audio_dur: float) -> tuple[list[dict[str, Any]], float]:
    ffmpeg = shutil.which("ffmpeg")
    CENAS_DIR.mkdir(parents=True, exist_ok=True)

    total_w = sum(c[1] for c in CUT_SPECS)
    durs = [round(total_audio_dur * (c[1] / total_w), 3) for c in CUT_SPECS]
    diff = round(total_audio_dur - sum(durs), 3)
    durs[-1] = round(max(2.0, durs[-1] + diff), 3)

    max_cut = max(durs)
    video_clips: list[dict[str, Any]] = []

    for idx, ((ts_start, _, mode, x_focus, z0, z1, x0, x1), cut_dur) in enumerate(zip(CUT_SPECS, durs)):
        out_clip = CENAS_DIR / f"cut_{idx+1:02d}.mp4"
        if mode == "crop":
            fc = (
                f"[0:v]scale=-2:1920:flags=lanczos,"
                f"crop=1080:1920:(iw-1080)*{x_focus:.2f}:0,fps=30,setsar=1,format=yuv420p[vout]"
            )
        else:
            fc = (
                "[0:v]split=2[bg][fg];"
                "[bg]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                "crop=1080:1920,boxblur=26:6,eq=brightness=-0.10:saturation=1.08[b];"
                "[fg]scale=1080:-2:flags=lanczos[f];"
                "[b][f]overlay=(W-w)/2:(H-h)/2,fps=30,setsar=1,format=yuv420p[vout]"
            )

        cmd = [
            ffmpeg,
            "-y",
            "-ss",
            f"{ts_start:.3f}",
            "-t",
            f"{cut_dur:.3f}",
            "-i",
            str(EPISODE),
            "-filter_complex",
            fc,
            "-map",
            "[vout]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_clip),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        real_d = round(probe_dur(out_clip), 3)
        print(f"  [Corte {idx+1:02d}/{len(CUT_SPECS)}] {ts_start:.1f}s ({real_d:.2f}s, {mode}) -> {out_clip.name}", flush=True)

        video_clips.append(
            {
                "folder": "projetos",
                "video": f"assets/cenas_{SLUG}/{out_clip.name}",
                "duration": real_d,
                "start": 0.0,
                "end": real_d,
                "speed": 1.0,
                "volume": 0.0,
                "keyframes": [
                    {"t": 0.0, "scale": z0, "x": x0, "y": 0.0},
                    {"t": real_d, "scale": z1, "x": x1, "y": 0.0},
                ],
            }
        )

    return video_clips, max_cut


def ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    return f"{cs // 360000}:{(cs % 360000) // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def generate_whisper_ass() -> None:
    import whisper

    print("[Whisper] Transcrevendo narracao ElevenLabs para gerar legendas .ass na area segura 9:16...", flush=True)
    model = whisper.load_model("small")
    res = model.transcribe(str(OUT_MP3), language="pt", word_timestamps=True, verbose=False)

    words = []
    for seg in res.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if txt:
                words.append({"text": txt, "start": float(w["start"]), "end": float(w["end"])})

    chunks: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []
    cur_chars = 0
    for w in words:
        t = w["text"]
        add = len(t) + (1 if cur else 0)
        if cur and (cur_chars + add > 46 or (cur_chars >= 20 and cur[-1]["text"][-1:] in ".!?:;")):
            chunks.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": cur})
            cur = [w]
            cur_chars = len(t)
        else:
            cur.append(w)
            cur_chars += add
    if cur:
        chunks.append({"start": cur[0]["start"], "end": cur[-1]["end"], "words": cur})

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ViralSub,Segoe UI,52,&H00FFFFFF,&H0000E5FF,&H000A0A0A,&H80000000,-1,0,0,0,100,100,0,0,1,5.5,3,2,56,56,280,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for idx, ch in enumerate(chunks):
        ws = [x["text"] for x in ch["words"]]
        full = " ".join(ws)
        if len(full) <= 26 or len(ws) <= 2:
            txt_ass = full.upper()
        else:
            mid = len(ws) // 2
            txt_ass = (" ".join(ws[:mid]) + "\\N" + " ".join(ws[mid:])).upper()
        t0 = ch["start"]
        t1 = max(t0 + 0.35, ch["end"])
        if idx + 1 < len(chunks):
            t1 = min(t1, chunks[idx + 1]["start"] - 0.02)
        lines.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},ViralSub,,0,0,0,,{txt_ass}\n")

    OUT_ASS.parent.mkdir(parents=True, exist_ok=True)
    OUT_ASS.write_text("".join(lines), encoding="utf-8")
    print(f"[Whisper] Legendas .ass salvas ({len(chunks)} blocos): {OUT_ASS.name}", flush=True)


def main() -> None:
    refresh_path()
    total_dur = generate_elevenlabs_audio()
    video_clips, max_cut = extract_9x16_cuts(total_dur)
    generate_whisper_ass()

    proj = {
        "version": 1,
        "meta": {
            "name": SLUG,
            "formato": "vertical",
            "width": 1080,
            "height": 1920,
            "fps": 30,
            "progress_bar": False,
            "fade": False,
        },
        "tracks": {
            "video": video_clips,
            "overlays": [],
            "audio": [
                {
                    "label": f"ElevenLabs {VOICE_NAME} (Cena 3 - Cobra no Zoologico)",
                    "folder": "projetos",
                    "file": f"assets/{OUT_MP3.name}",
                    "t_start": 0.0,
                    "duration": round(total_dur, 3),
                    "volume": 1.0,
                }
            ],
            "subtitles": {
                "folder": "exportacao",
                "file": OUT_ASS.name,
            },
        },
    }
    PROJ_PATH.write_text(json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Projeto] Salvo: {PROJ_PATH}", flush=True)

    print(f"[Render] Exportando exportacao/{SLUG}.mp4 (9:16 1080x1920)...", flush=True)
    subprocess.run([sys.executable, str(RENDER_PROJ_SCRIPT), str(PROJ_PATH)], check=True)
    print(f"[OK] CONCLUIDO! duracao={total_dur:.2f}s | voz=ElevenLabs {VOICE_NAME} ({VOICE_ID}) | maior_corte={max_cut:.2f}s", flush=True)


if __name__ == "__main__":
    main()
