"""
Atualiza APENAS o audio e legendas da serie "A Historia do Esquilo Nozinho" (Partes 1 a 4)
usando exclusivamente ElevenLabs (SEM edge-tts, SEM pitch-shift, SEM corte de agudos e SEM eco):
- Voz ativa: Bella (premade disponivel em todos os planos: hpp4J3VqNfWAUOO0d1Us)
  (Para usar Mayla da Voice Library quando houver plano pago, basta trocar VOICE_ID para NS7yU4WmAouJsg84X3Mg)
- Audio puro do ElevenLabs com apenas normalizacao limpa para -17 LUFS (true peak -1.5 dBTP)
- Preserva intactos os clipes visuais ja renderizados em projetos/assets/cenas_esquilo_nozinho_parte*/
- Re-sincroniza legendas infantis (.ass) amplas e limpas com os tempos exatos de cada cena
- Atualiza a faixa A1 e os tempos de V1 nos 4 .edproj.json e re-exporta exportacao/esquilo_nozinho_parte1..4.mp4
"""

from __future__ import annotations

import json
import os
import re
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

ASSETS_DIR = BASE_DIR / "projetos" / "assets"
TIMINGS_FILE = ASSETS_DIR / "esquilo_nozinho_timings.json"
RENDER_PROJ_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

# Voz premade quente e calma liberada via API em todos os planos (Bella)
# Obs.: Mayla (NS7yU4WmAouJsg84X3Mg) e da Voice Library e requer plano pago da ElevenLabs.
VOICE_ID = "hpp4J3VqNfWAUOO0d1Us"
VOICE_NAME = "Bella"
MODEL_ID = "eleven_v4"

PARTES = {
    "esquilo_nozinho_parte1": {
        "titulo": "A História do Esquilo Nozinho — Parte 1",
        "cenas": [
            ("p1_c1", "A História do Esquilo Nozinho, Parte 1. Esta é a história sobre o rabo de um esquilinho vermelho muito levado chamado Nozinho. Ele morava com seu irmão Amorinho e muitos primos num bosque lindo, bem na beira de um lago. No meio do lago havia uma ilha cheia de aveleiras e um carvalho oco, onde morava uma coruja muito séria chamada Velho Pardo."),
            ("p1_c2", "Num outono, quando as avelãs estavam maduras e as folhas douradas, Nozinho, Amorinho e todos os esquilinhos desceram até a beira do lago. Fizeram jangadinhas de gravetos e remaram pela água até a Ilha da Coruja, abrindo seus rabos fofinhos para servirem de vela."),
            ("p1_c3", "Ao chegarem, deixaram presentes na soleira da porta do Velho Pardo. Amorinho e os outros esquilinhos fizeram uma reverência bem baixa e perguntaram com toda educação: Velho Senhor Pardo, o senhor nos deixaria colher avelãs na sua ilha?"),
            ("p1_c4", "Mas Nozinho era atrevido demais. Pulava para cima e para baixo cantando: Adivinha, adivinha, rataplã! Um homenzinho de casaco vermelho, vermelhão! O Velho Pardo nem ligou, fechou os olhos e foi dormir. Quer saber o que Nozinho aprontou no dia seguinte? Assista à Parte 2."),
        ],
    },
    "esquilo_nozinho_parte2": {
        "titulo": "A História do Esquilo Nozinho — Parte 2",
        "cenas": [
            ("p2_c1", "A História do Esquilo Nozinho, Parte 2. Na manhã seguinte, os esquilinhos voltaram à Ilha da Coruja e pediram licença com toda educação. Mas Nozinho, que não tinha respeito nenhum, começou a dançar fazendo cócegas no Velho Pardo com uma folhinha e cantando: Velho Senhor Pê! Piti-Pita dentro do muro, Piti-Pita fora do muro!"),
            ("p2_c2", "O Velho Pardo acordou de repente e fechou a porta bem na cara do Nozinho. Logo depois, um fiozinho de fumaça azul subiu pelo alto da árvore, e o esquilinho espiou pelo buraco da fechadura cantando: Uma casa cheia, um buraco cheio, e nem uma tigela você consegue encher!"),
            ("p2_c3", "Enquanto os outros esquilos enchiam os saquinhos de avelãs pela ilha inteira, Nozinho colheu bolinhas de carvalho amarelas e vermelhas e sentou-se num toco de árvore para jogar bolinha de gude, sempre de olho na porta da coruja."),
            ("p2_c4", "No terceiro dia, os esquilos acordaram bem cedo, pescaram sete peixinhos e remaram de volta à ilha. Mas Nozinho não levou presente nenhum e saiu correndo na frente cantando adivinhas. Será que o Velho Pardo vai perder a paciência? Veja na Parte 3."),
        ],
    },
    "esquilo_nozinho_parte3": {
        "titulo": "A História do Esquilo Nozinho — Parte 3",
        "cenas": [
            ("p3_c1", "A História do Esquilo Nozinho, Parte 3. No quarto dia, os esquilinhos levaram presentes embrulhados com cuidado em folhas verdes. Mas Nozinho cantou, travesso como sempre: Farinha da Inglaterra, fruta da Espanha... se adivinhar, te dou um anel brilhante! Só que ele nem tinha anel nenhum."),
            ("p3_c2", "No quinto dia, os esquilos trouxeram mel silvestre bem doce e grudento, colhido lá no topo do morro. E lá veio Nozinho saltitando e cantando: Zum-zum! Bzz! Encontrei porquinhos lindos de pescoço amarelo e costas amarelas!"),
            ("p3_c3", "O Velho Pardo revirou os olhos, bem aborrecido com o atrevimento do Nozinho... mas comeu o mel todinho. Depois, enquanto todos colhiam avelãs, Nozinho sentou-se numa pedra lisa e ficou jogando boliche com uma maçãzinha e pinhas verdes."),
            ("p3_c4", "No sexto dia, os esquilos vieram pela última vez trazendo um ovo fresquinho numa cestinha. Nozinho gritou a adivinha do Humpty Dumpty, e o Velho Pardo abriu um olho bem atento. A paciência da coruja está por um fio... não perca o final na Parte 4."),
        ],
    },
    "esquilo_nozinho_parte4": {
        "titulo": "A História do Esquilo Nozinho — Parte 4 (Final)",
        "cenas": [
            ("p4_c1", "A História do Esquilo Nozinho, Parte 4, o grande final. Nozinho foi ficando cada vez mais atrevido. Dançava para cima e para baixo como um raio de sol, cantando adivinhas sem parar, enquanto o Velho Pardo continuava bem quietinho sem dizer uma palavra."),
            ("p4_c2", "Então Nozinho imitou o som do vento, tomou distância... e pulou bem em cima da cabeça do Velho Pardo! Foi uma esvoaçação, uma confusão enorme e um grito bem alto. Os outros esquilos correram assustados para o meio do mato."),
            ("p4_c3", "Quando voltaram espiando por trás da árvore, o Velho Pardo estava quietinho na porta... mas Nozinho estava preso no bolso dele! Dentro da casa, a coruja o segurou pelo rabo, mas Nozinho puxou com tanta força que o rabo se partiu em dois, e ele fugiu correndo pela janela do sótão."),
            ("p4_c4", "E até hoje, se você encontrar o esquilinho Nozinho numa árvore e lhe fizer uma adivinha, ele vai jogar gravetinhos, bater os pés e gritar bem bravo: Cuc-cuc-currr! E assim termina a história do Esquilo Nozinho. Gostou? Curta e compartilhe para mais historinhas."),
        ],
    },
}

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


def synth_elevenlabs(client: ElevenLabs, texto: str, out_mp3: Path) -> float:
    audio = client.text_to_speech.convert(
        text=texto,
        voice_id=VOICE_ID,
        model_id=MODEL_ID,
        language_code="pt",
        output_format="mp3_44100_128",
        voice_settings=VoiceSettings(stability=0.70, similarity_boost=0.78),
    )
    with open(out_mp3, "wb") as f:
        for chunk in audio:
            f.write(chunk)
    return probe_dur(out_mp3)


def ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    return f"{cs // 360000}:{(cs % 360000) // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def split_clean_subtitle_blocks(text: str, max_line_chars: int = 38) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?:;])\s+", text.strip()) if s.strip()]
    blocks: list[str] = []
    for sent in sentences:
        words = sent.split()
        cur_words: list[str] = []
        cur_len = 0
        for w in words:
            add_len = len(w) + (1 if cur_words else 0)
            if cur_words and (cur_len + add_len > max_line_chars * 2 - 4):
                blocks.append(" ".join(cur_words))
                cur_words = [w]
                cur_len = len(w)
            else:
                cur_words.append(w)
                cur_len += add_len
        if cur_words:
            blocks.append(" ".join(cur_words))

    formatted: list[str] = []
    for blk in blocks:
        if len(blk) <= max_line_chars:
            formatted.append(blk)
        else:
            words = blk.split()
            best_idx = len(words) // 2
            best_diff = 999
            for idx in range(1, len(words)):
                l1 = " ".join(words[:idx])
                l2 = " ".join(words[idx:])
                if len(l1) <= max_line_chars + 4 and len(l2) <= max_line_chars + 4:
                    diff = abs(len(l1) - len(l2))
                    if diff < best_diff:
                        best_diff = diff
                        best_idx = idx
            formatted.append(" ".join(words[:best_idx]) + "\\N" + " ".join(words[best_idx:]))
    return formatted


def gerar_legendas_alinhadas(scenes: list[dict[str, Any]], out_ass: Path) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: KidsSub,Segoe UI,46,&H00FFFDF5,&H0015CCFA,&H00261A12,&H78000000,-1,0,0,0,100,100,0,0,1,4.5,2.5,2,46,46,125,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for sc in scenes:
        t0_scene = float(sc["t_start"])
        speech_dur = float(sc["speech_dur"])
        blocks = split_clean_subtitle_blocks(sc["texto"], max_line_chars=38)
        weights = [max(8, len(b.replace("\\N", " ")) + 4 * b.count(".") + 2 * b.count(",")) for b in blocks]
        total_w = float(sum(weights))
        cur = t0_scene
        for idx, (blk, w_val) in enumerate(zip(blocks, weights)):
            seg_d = speech_dur * (w_val / total_w)
            t_start = cur
            t_end = cur + seg_d
            if idx + 1 < len(blocks):
                t_end = max(t_start + 0.35, t_end - 0.03)
            lines.append(f"Dialogue: 0,{ass_time(t_start)},{ass_time(t_end)},KidsSub,,0,0,0,,{blk}\n")
            cur += seg_d

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text("".join(lines), encoding="utf-8")


def main() -> None:
    refresh_path()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg nao encontrado.")

    client = ElevenLabs()
    pause = 0.42
    all_meta = {}

    for slug, info in PARTES.items():
        out_mp3 = ASSETS_DIR / f"{slug}_narracao.mp3"
        cenas_dir = ASSETS_DIR / f"cenas_{slug}"

        print(f"[ElevenLabs] Gerando voz pura {VOICE_NAME} ({VOICE_ID} / {MODEL_ID}) para {slug}...", flush=True)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            scenes = []
            cursor = 0.0
            inputs = []
            fc = []
            labels = []

            for idx, (cid, texto) in enumerate(info["cenas"]):
                mp3 = tmp / f"{cid}.mp3"
                dur = synth_elevenlabs(client, texto, mp3)
                s_dur = round(dur + pause, 3)
                scenes.append(
                    {
                        "id": cid,
                        "texto": texto,
                        "speech_dur": round(dur, 3),
                        "scene_dur": s_dur,
                        "t_start": round(cursor, 3),
                        "t_end": round(cursor + s_dur, 3),
                    }
                )
                inputs.extend(["-i", str(mp3)])
                fc.append(
                    f"[{idx}:a]apad=whole_dur={s_dur:.3f},atrim=duration={s_dur:.3f},"
                    f"asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]"
                )
                labels.append(f"[a{idx}]")
                cursor += s_dur

            # Audio puro do ElevenLabs — sem pitch-shift, sem corte de agudos e sem eco de sala;
            # apenas normalizacao limpa para -17 LUFS (true peak -1.5 dBTP)
            fc.append(f"{''.join(labels)}concat=n={len(info['cenas'])}:v=0:a=1,loudnorm=I=-17:TP=-1.5:LRA=9[afinal]")
            cmd = [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[afinal]", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)]
            subprocess.run(cmd, check=True, capture_output=True)

        total = round(probe_dur(out_mp3), 3)
        all_meta[slug] = {
            "titulo": info["titulo"],
            "voice": f"ElevenLabs {VOICE_NAME} ({VOICE_ID} / {MODEL_ID}, puro -17 LUFS)",
            "total_duration": total,
            "audio": out_mp3.name,
            "scenes": scenes,
        }
        print(f"[ElevenLabs] {slug}: {total:.2f}s pronto!", flush=True)

        # Preserva os clipes visuais existentes intactos, ajustando apenas trim/speed suave para bater com a narracao
        video_clips = []
        for sc in scenes:
            cid = sc["id"]
            s_dur = float(sc["scene_dur"])
            clip_path = cenas_dir / f"{cid}.mp4"
            clip_dur = probe_dur(clip_path)
            if s_dur <= clip_dur:
                end_t = round(s_dur, 3)
                spd = 1.0
            else:
                end_t = round(clip_dur, 3)
                spd = round(max(0.5, clip_dur / s_dur), 4)
            video_clips.append(
                {
                    "folder": "projetos",
                    "video": f"assets/cenas_{slug}/{cid}.mp4",
                    "duration": round(clip_dur, 3),
                    "start": 0.0,
                    "end": end_t,
                    "speed": spd,
                    "volume": 0.0,
                    "keyframes": [],
                }
            )

        out_ass = BASE_DIR / "exportação" / f"{slug}.ass"
        gerar_legendas_alinhadas(scenes, out_ass)

        proj = {
            "version": 1,
            "meta": {
                "name": slug,
                "formato": "vertical",
                "width": 1080,
                "height": 1920,
                "fps": 24,
                "progress_bar": False,
                "fade": False,
            },
            "tracks": {
                "video": video_clips,
                "overlays": [],
                "audio": [
                    {
                        "label": f"ElevenLabs {VOICE_NAME} ({info['titulo']})",
                        "folder": "projetos",
                        "file": f"assets/{out_mp3.name}",
                        "t_start": 0.0,
                        "duration": total,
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

        print(f"[Projeto] Re-exportando exportacao/{slug}.mp4 (visuais preservados + ElevenLabs {VOICE_NAME})...", flush=True)
        subprocess.run([sys.executable, str(RENDER_PROJ_SCRIPT), str(proj_path)], check=True)

    TIMINGS_FILE.write_text(json.dumps(all_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] TODAS AS 4 PARTES RESTAURADAS COM ELEVENLABS {VOICE_NAME} ({VOICE_ID}) PURO (-17 LUFS)!", flush=True)


if __name__ == "__main__":
    main()
