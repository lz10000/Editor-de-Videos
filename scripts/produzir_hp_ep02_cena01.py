"""
Produz o video vertical viral 9:16 (1080x1920, ~52s) narrando a Cena 1 do Episodio 2
de Harry Potter ("Gringotes: O Cofre Secreto dos Potter e o Cofre 713", 03:55-08:55):
- Hook inicial destacando o remake ("A nova versao de Harry Potter ta insana...")
- Voz ElevenLabs (George / JBFqnCBsd6RMkjVDRZzb, eleven_v4, puro -17 LUFS / -1.5 dBTP)
- Trilha sonora John Williams - Hedwig's Theme.mp3 com 60% de volume (fade-in/out suave)
  tanto no .edproj.json quanto no MP4 final
- 21 cortes dinamicos (2.2s a 2.8s, audio original mutado) em 9:16 sem distorcao
- Keyframes ◆ sutis (Zoom, X, Y) no .edproj.json + legendas .ass com openai-whisper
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

SLUG = "hp_ep02_cena01_gringotes"
EPISODE = BASE_DIR / "videos brutos" / "Assistir Harry Potter 1ª Temporada Episódio 2 Online em HD - Redecanaisbr8 [Original].mp4"
BGM_FILE = BASE_DIR / "videos brutos" / "John Williams - Hedwig's Theme.mp3"
ASSETS_DIR = BASE_DIR / "projetos" / "assets"
CENAS_DIR = ASSETS_DIR / f"cenas_{SLUG}"
OUT_MP3 = ASSETS_DIR / f"{SLUG}_narracao.mp3"
OUT_ASS = BASE_DIR / "exportação" / f"{SLUG}.ass"
PROJ_PATH = BASE_DIR / "projetos" / f"{SLUG}.edproj.json"
OUT_MP4 = BASE_DIR / "exportação" / f"{SLUG}.mp4"
RENDER_PROJ_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

VOICE_ID = "JBFqnCBsd6RMkjVDRZzb"
VOICE_NAME = "George"
MODEL_ID = "eleven_v4"

NARRACAO_TEXTO = (
    "A nova versão de Harry Potter tá insana — olha como o remake fez o banco de Gringotes e o cofre secreto dos pais do Harry! "
    "Tudo começa quando Hagrid apresenta o garoto aos duendes e embarca num carrinho em alta velocidade pelos túneis subterrâneos, "
    "passando até perto do metrô de Londres. "
    "Quando a porta do cofre se abre, Harry fica sem palavras diante de montanhas de ouro que os pais deixaram pra ele. "
    "Mas a parte mais emocionante vem logo depois: ele só queria saber se sobrou alguma foto da família. "
    "Antes de irem embora, eles descem ainda mais fundo até o cofre 713, guardado por dragões e armadilhas mortais, "
    "onde Hagrid pega um pacote misterioso a mando de Dumbledore. "
    "O que será que tem lá dentro? Comenta parte dois pro encontro com Draco Malfoy!"
)

# 21 cortes dinamicos da Cena 1 do Ep 2 (03:55-08:55), cada corte ~2.2s a 2.8s (nunca > 4.5s)
CUT_SPECS: list[tuple[float, float, str, float, float, float, float, float]] = [
    # 0-3s HOOK visual remake: montanhas de ouro no cofre -> carrinho voando nos tuneis
    (355.0, 2.7, "blur_bg", 0.50, 1.00, 1.07, 0.0, 0.0),
    (309.0, 2.6, "blur_bg", 0.50, 1.00, 1.07, 0.0, 0.0),
    # Gringotes: duende no balcao e salao de marmore
    (235.0, 2.6, "crop", 0.45, 1.00, 1.06, 0.0, 0.0),
    (264.5, 2.6, "crop", 0.48, 1.05, 1.00, -1.0, 1.0),
    (279.5, 2.6, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    # Carrinho em alta velocidade passando pelo metro de Londres!
    (294.5, 2.7, "crop", 0.55, 1.00, 1.07, 0.0, 0.0),
    (311.5, 2.6, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    (324.5, 2.7, "blur_bg", 0.50, 1.05, 1.00, 0.0, 0.0),
    # Chegada ao cofre dos Potter -> montanhas de ouro!
    (339.5, 2.6, "crop", 0.48, 1.00, 1.07, 0.0, 0.0),
    (357.5, 2.8, "blur_bg", 0.50, 1.00, 1.07, 0.0, 0.0),
    (369.5, 2.7, "crop", 0.45, 1.00, 1.08, -1.0, 1.0),
    # Momento emocionante: Harry pergunta se sobrou alguma foto dos pais
    (384.5, 2.7, "crop", 0.44, 1.05, 1.00, 1.0, -1.0),
    (399.5, 2.8, "crop", 0.46, 1.00, 1.08, 0.0, 0.0),
    (414.5, 2.6, "crop", 0.45, 1.05, 1.00, 0.0, 0.0),
    (429.5, 2.6, "crop", 0.55, 1.00, 1.06, -1.0, 1.0),
    # Descida mais profunda: fogo de dragao + Cofre 713!
    (444.5, 2.7, "crop", 0.46, 1.00, 1.07, 0.0, 0.0),
    (459.5, 2.7, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
    (474.5, 2.7, "blur_bg", 0.50, 1.05, 1.00, 0.0, 0.0),
    # Duende Griphook + armadilha mortal + pacote misterioso
    (489.5, 2.7, "crop", 0.65, 1.00, 1.08, 0.0, 0.0),
    (504.5, 2.7, "crop", 0.44, 1.00, 1.07, 1.0, -1.0),
    (519.5, 2.8, "blur_bg", 0.50, 1.00, 1.06, 0.0, 0.0),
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
    print(f"[ElevenLabs] Gerando narracao pura com voz {VOICE_NAME} ({VOICE_ID} / {MODEL_ID})...", flush=True)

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
    ffmpeg = shutil.which("ffmpeg")
    total_dur = generate_elevenlabs_audio()
    video_clips, max_cut = extract_9x16_cuts(total_dur)
    generate_whisper_ass()

    audio_tracks = [
        {
            "label": f"ElevenLabs {VOICE_NAME} (Ep2 Cena 1 - Gringotes)",
            "folder": "projetos",
            "file": f"assets/{OUT_MP3.name}",
            "t_start": 0.0,
            "duration": round(total_dur, 3),
            "volume": 1.0,
        }
    ]
    if BGM_FILE.exists():
        audio_tracks.append(
            {
                "label": "Trilha: Hedwig's Theme (60%)",
                "folder": "brutos",
                "file": BGM_FILE.name,
                "t_start": 0.0,
                "duration": round(total_dur, 3),
                "volume": 0.6,
            }
        )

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
            "audio": audio_tracks,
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

    # Aplica fade-in/out suave na trilha Hedwig's Theme (60%) no MP4 final sem re-encodar o video
    if BGM_FILE.exists():
        v_dur = probe_dur(OUT_MP4)
        fade_st = max(0.0, v_dur - 1.5)
        tmp_mp4 = OUT_MP4.with_name(f"{SLUG}_bgm.mp4")
        fc = (
            f"[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,volume=1.0[narr];"
            f"[2:a]atrim=duration={v_dur:.3f},asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume=0.60,afade=t=in:st=0:d=0.6,afade=t=out:st={fade_st:.2f}:d=1.5[bgm];"
            f"[narr][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        subprocess.run(
            [ffmpeg, "-y", "-i", str(OUT_MP4), "-i", str(OUT_MP3), "-i", str(BGM_FILE), "-filter_complex", fc, "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(tmp_mp4)],
            check=True,
            capture_output=True,
        )
        tmp_mp4.replace(OUT_MP4)

    print(f"[OK] CONCLUIDO! duracao={total_dur:.2f}s | voz=ElevenLabs {VOICE_NAME} ({VOICE_ID}) + Hedwig's Theme (60%) | maior_corte={max_cut:.2f}s", flush=True)


if __name__ == "__main__":
    main()
