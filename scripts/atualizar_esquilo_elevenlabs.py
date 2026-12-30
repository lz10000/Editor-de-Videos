"""
Atualiza a serie "A Historia do Esquilo Nozinho" (Partes 1 a 4):
1) Gera nova narracao em voz feminina calma e suave via ElevenLabs (Sarah, eleven_v4)
   lendo ELEVENLABS_API_KEY do .env (via python-dotenv).
2) Anima todas as 16 ilustracoes com movimentos neutros suaves (Ken Burns respiratorio,
   pan horizontal/vertical suave, leve flutuacao e particulas douradas sutis de luz)
   para nenhuma imagem ficar estatica.
3) Re-gera legendas infantis (.ass) com Whisper, atualiza os 4 .edproj.json
   e renderiza os 4 MP4s finais em exportacao/.
"""

from __future__ import annotations

import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

from elevenlabs import ElevenLabs, VoiceSettings  # noqa: E402

ASSETS_DIR = BASE_DIR / "projetos" / "assets"
IMG_DIR = ASSETS_DIR / "img_esquilo_nozinho"
TIMINGS_FILE = ASSETS_DIR / "esquilo_nozinho_timings.json"
RENDER_PROJ_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

# Voz feminina calma e suave pre-made (Sarah - disponivel em todos os planos)
VOICE_ID = "EXAVITQu4vr4xnSDxMaL"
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
        output_format="mp3_44100_128",
        voice_settings=VoiceSettings(stability=0.72, similarity_boost=0.78),
    )
    with open(out_mp3, "wb") as f:
        for chunk in audio:
            f.write(chunk)
    return probe_dur(out_mp3)


def make_particles_overlay(out_png: Path, seed: int) -> None:
    """Cria uma camada sutil de particulas douradas de luz (poeira magica neutra) para flutuar sobre a cena."""
    rng = random.Random(seed)
    img = Image.new("RGBA", (1080, 2400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for _ in range(42):
        x = rng.randint(40, 1040)
        y = rng.randint(40, 2360)
        r = rng.randint(4, 13)
        alpha = rng.randint(45, 125)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 244, 196, alpha))
    img = img.filter(ImageFilter.GaussianBlur(4))
    img.save(out_png, "PNG")


def render_animated_scene(img_png: Path, out_mp4: Path, dur: float, motion_idx: int) -> None:
    """
    Gera um clipe MP4 1080x1920 30fps com movimento neutro suave:
    - Zoom respiratorio + pan horizontal/vertical continuo + leve flutuacao senoidal
    - Particulas sutis de luz dourada subindo devagar
    - Fade in/out suave de 0.45s
    """
    ffmpeg = shutil.which("ffmpeg")
    frames = max(30, int(round(dur * 30)))

    # 4 movimentos neutros suaves e variados (sem cortes bruscos)
    modes = [
        # 0: Zoom-in suave + leve subida + flutuacao horizontal gentil
        (
            f"1.04+0.12*(on/{frames})+0.012*sin(2*PI*on/150)",
            "iw/2-(iw/zoom/2)+18*sin(2*PI*on/210)",
            f"ih/2-(ih/zoom/2)+26*(1-on/{frames})-14*(on/{frames})",
        ),
        # 1: Pan horizontal suave esquerda -> direita + leve respiracao de zoom
        (
            f"1.12+0.03*sin(2*PI*on/180)",
            f"iw/2-(iw/zoom/2)-36*(1-on/{frames})+36*(on/{frames})",
            "ih/2-(ih/zoom/2)+14*sin(2*PI*on/200)",
        ),
        # 2: Zoom-out suave + leve descida
        (
            f"1.15-0.11*(on/{frames})+0.010*sin(2*PI*on/160)",
            "iw/2-(iw/zoom/2)-16*sin(2*PI*on/220)",
            f"ih/2-(ih/zoom/2)-24*(1-on/{frames})+20*(on/{frames})",
        ),
        # 3: Pan horizontal suave direita -> esquerda + leve aproximacao
        (
            f"1.06+0.09*(on/{frames})",
            f"iw/2-(iw/zoom/2)+34*(1-on/{frames})-34*(on/{frames})",
            "ih/2-(ih/zoom/2)-12*sin(2*PI*on/190)",
        ),
    ]
    z_expr, x_expr, y_expr = modes[motion_idx % len(modes)]
    fade_out_st = max(0.0, dur - 0.45)

    with tempfile.TemporaryDirectory() as td:
        p_png = Path(td) / "particles.png"
        make_particles_overlay(p_png, seed=100 + motion_idx)
        fc = (
            f"[0:v]scale=1300:2312:force_original_aspect_ratio=increase,crop=1300:2312,"
            f"zoompan=z='{z_expr}':x='clip({x_expr},0,iw-iw/zoom)':y='clip({y_expr},0,ih-ih/zoom)':"
            f"d={frames}:s=1080x1920:fps=30,setsar=1[base];"
            f"[1:v]format=rgba[pts];"
            f"[base][pts]overlay=x='14*sin(t*0.7)':y='-22*t':shortest=1,"
            f"fade=t=in:st=0:d=0.45,fade=t=out:st={fade_out_st:.2f}:d=0.45,format=yuv420p[vout]"
        )
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(img_png),
            "-loop",
            "1",
            "-t",
            f"{dur:.3f}",
            "-i",
            str(p_png),
            "-filter_complex",
            fc,
            "-map",
            "[vout]",
            "-t",
            f"{dur:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        subprocess.run(cmd, check=True, capture_output=True)


def ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    return f"{cs // 360000}:{(cs % 360000) // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def gerar_legendas_infantis(model, mp3_path: Path, out_ass: Path) -> None:
    res = model.transcribe(str(mp3_path), language="pt", word_timestamps=True, verbose=False)
    words = []
    for seg in res.get("segments", []):
        for w in seg.get("words", []):
            txt = str(w.get("word", "")).strip()
            if txt:
                words.append({"text": txt, "start": float(w["start"]), "end": float(w["end"])})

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

    client = ElevenLabs()
    import whisper

    print("[Whisper] Carregando modelo 'small'...")
    w_model = whisper.load_model("small")

    pause = 0.40
    all_meta = {}

    for p_idx, (slug, info) in enumerate(PARTES.items()):
        out_mp3 = ASSETS_DIR / f"{slug}_narracao.mp3"
        cenas_dir = ASSETS_DIR / f"cenas_{slug}"
        cenas_dir.mkdir(parents=True, exist_ok=True)

        print(f"[ElevenLabs] Gerando voz feminina calma (Sarah / {MODEL_ID}) para {slug}...")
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

            fc.append(
                f"{''.join(labels)}concat=n={len(info['cenas'])}:v=0:a=1,"
                f"asetrate=44100*0.955,aresample=44100,atempo=1.0471,"
                f"equalizer=f=3000:t=q:w=1.6:g=-3.5,highshelf=f=4500:g=-4.0,"
                f"loudnorm=I=-21:TP=-2.0:LRA=9[afinal]"
            )
            cmd = [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[afinal]", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)]
            subprocess.run(cmd, check=True, capture_output=True)

        total = round(probe_dur(out_mp3), 3)
        all_meta[slug] = {"titulo": info["titulo"], "voice": "ElevenLabs Sarah (eleven_v4)", "total_duration": total, "audio": out_mp3.name, "scenes": scenes}
        print(f"[ElevenLabs] {slug}: {total:.2f}s pronto!")

        # Anima cada cena com movimentos neutros suaves (sem imagem estatica!)
        video_clips = []
        for idx, sc in enumerate(scenes):
            cid = sc["id"]
            dur = float(sc["scene_dur"])
            img_png = IMG_DIR / f"{cid}.png"
            out_mp4 = cenas_dir / f"{cid}.mp4"
            print(f"[Anim] Renderizando movimento neutro suave para {cid} ({dur:.2f}s)...")
            render_animated_scene(img_png, out_mp4, dur, motion_idx=p_idx * 4 + idx)
            video_clips.append(
                {
                    "folder": "projetos",
                    "video": f"assets/cenas_{slug}/{cid}.mp4",
                    "duration": dur,
                    "start": 0.0,
                    "end": dur,
                    "speed": 1.0,
                    "volume": 0.0,
                    "keyframes": [],
                }
            )

        out_ass = BASE_DIR / "exportação" / f"{slug}.ass"
        print(f"[Whisper] Sincronizando legendas infantis para {slug}...")
        gerar_legendas_infantis(w_model, out_mp3, out_ass)

        proj = {
            "version": 1,
            "meta": {
                "name": slug,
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
                        "label": f"ElevenLabs Sarah Calma ({info['titulo']})",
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

        print(f"[Projeto] Exportando exportacao/{slug}.mp4 ...")
        subprocess.run([sys.executable, str(RENDER_PROJ_SCRIPT), str(proj_path)], check=True)

    TIMINGS_FILE.write_text(json.dumps(all_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[OK] TODAS AS 4 PARTES ATUALIZADAS COM ELEVENLABS SARAH + ANIMACOES NEUTRAS!")


if __name__ == "__main__":
    main()
