"""
Gera legendas palavra por palavra (.ass) com openai-whisper a partir da narracao
em projetos/assets/qr_code_recuperacao_narracao.mp3.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
AUDIO_MP3 = BASE_DIR / "projetos" / "assets" / "qr_code_recuperacao_narracao.mp3"
OUT_ASS = BASE_DIR / "exportação" / "qr_code_recuperacao.ass"

DESTAQUES = {
    "30%": "&H004444EF&",          # vermelho (#EF4444 -> BGR)
    "QR": "&H00F8BD38&",           # ciano (#38BDF8)
    "CODE": "&H00F8BD38&",
    "BIT": "&H00F8BD38&",
    "ZERO": "&H0015CCFA&",         # amarelo (#FACC15)
    "UM": "&H005EC522&",           # verde (#22C55E)
    "CANTOS": "&H005EC522&",
    "CÂMERA": "&H00F8BD38&",
    "REED-SOLOMON": "&H0015CCFA&",
    "REED": "&H0015CCFA&",
    "SOLOMON": "&H0015CCFA&",
    "RECONSTRUIR": "&H005EC522&",
    "7%": "&H00F8BD38&",
    "15%": "&H00F8BD38&",
    "25%": "&H0015CCFA&",
    "H": "&H005EC522&",
    "LOGO": "&H00F8BD38&",
    "MATEMÁTICA": "&H0015CCFA&",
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


def ass_time(sec: float) -> str:
    cs_total = max(0, int(round(sec * 100)))
    h = cs_total // 360000
    m = (cs_total % 360000) // 6000
    s = (cs_total % 6000) // 100
    cs = cs_total % 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def main() -> None:
    refresh_path()
    import whisper

    print("[Whisper] Carregando modelo 'small' com word_timestamps=True...")
    model = whisper.load_model("small")
    result = model.transcribe(str(AUDIO_MP3), language="pt", word_timestamps=True, verbose=False)

    words = []
    for seg in result.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if txt:
                words.append({"text": txt, "start": float(w["start"]), "end": float(w["end"])})

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: RefWord,Arial Black,86,&H00FFFFFF,&H0015CCFA,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,8,4,2,60,60,300,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for i, w in enumerate(words):
        upper = w["text"].upper()
        key = upper.strip(".,!?:;\"'")
        color = f"\\c{DESTAQUES[key]}" if key in DESTAQUES else ("\\c&H0015CCFA&" if i % 6 == 3 else "")
        start = w["start"]
        end = max(start + 0.12, w["end"])
        if i + 1 < len(words):
            end = min(end, words[i + 1]["start"] - 0.01)
            if end <= start + 0.05:
                end = start + 0.10
        anim = "{\\fscx86\\fscy86\\t(0,75,\\fscx100\\fscy100)" + color + "}"
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},RefWord,,0,0,0,,{anim}{upper}\n")

    OUT_ASS.parent.mkdir(parents=True, exist_ok=True)
    OUT_ASS.write_text("".join(lines), encoding="utf-8")
    print(f"[Whisper] OK! {len(words)} palavras salvas em {OUT_ASS}")


if __name__ == "__main__":
    main()
