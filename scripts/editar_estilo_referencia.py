"""
Editor automatico no estilo da referencia (`referencia de estilo/Download.mp4`).

Replica a identidade visual e o ritmo da referencia:
- Formato vertical 9:16 (1080x1920, 30fps)
- Barra de progresso verde animada no topo
- Hook gigante amarelo + card branco inclinado na abertura
- Pilulas brancas arredondadas com bolinha e borda colorida para cada etapa
- Legendas gigantes palavra por palavra (ASS) com destaque colorido em palavras-chave
- Narracao limpa e ritmada em PT-BR (Edge TTS) sincronizada cena por cena com o video real
"""

from __future__ import annotations

import asyncio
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
RAW_VIDEO = BASE_DIR / "videos brutos" / "Video de configuração da maquina.mp4"
OUT_DIR = BASE_DIR / "exportação"
OUT_VIDEO = OUT_DIR / "Configuracao_Maquina_Delaave_Estilo_Ref.mp4"
OUT_ASS = OUT_DIR / "Configuracao_Maquina_Delaave_Estilo_Ref.ass"

W, H = 1080, 1920
VOZ = "pt-BR-AntonioNeural"
VELOCIDADE = "+12%"

# Palavras que ganham cor de destaque na legenda (formato ASS &HBBGGRR&)
PALAVRAS_DESTAQUE = {
    "DELAAVE": "&H0000E5FF&",     # amarelo
    "ADMIN": "&H0000E5FF&",
    "1": "&H0000E5FF&",
    "2": "&H0000E5FF&",
    "3": "&H0000E5FF&",
    "VEND": "&H0055E622&",        # verde
    "COIN": "&H0000E5FF&",
    "2700": "&H0000E5FF&",
    "CARD": "&H0055E622&",        # verde
    "SELF-SERVICE": "&H004444FF&",# vermelho
    "BLOQUEIA": "&H0000A5FF&",    # laranja
    "LOGOFF": "&H0000A5FF&",      # laranja
    "INVISÍVEL": "&H0055E622&",   # verde
    "LAVADORA": "&H0000E5FF&",    # amarelo
    "MODE": "&H0055E622&",        # verde
    "NUNCA": "&H004444FF&",       # vermelho
    "PARAR": "&H004444FF&",       # vermelho
    "SALVA": "&H0055E622&",       # verde
}

CORES_PILULA = {
    "blue": ((37, 99, 235), (37, 99, 235)),
    "green": ((22, 163, 74), (22, 163, 74)),
    "red": ((220, 38, 38), (220, 38, 38)),
    "orange": ((234, 88, 12), (234, 88, 12)),
}

CENAS: list[dict[str, Any]] = [
    {
        "texto": "Vai configurar a lava tênis Delaave? Olha o passo a passo certo.",
        "clip_start": 0.0,
        "clip_end": 5.0,
        "hook_top": "CONFIGURAR?",
        "hook_card": "PASSO A PASSO!",
        "pill_text": None,
        "pill_color": "blue",
    },
    {
        "texto": "No display da secadora, aperta e segura no canto superior esquerdo.",
        "clip_start": 15.0,
        "clip_end": 22.0,
        "pill_text": "1. ABRIR MENU OCULTO",
        "pill_color": "blue",
    },
    {
        "texto": "Toca em User, digita 1, 2, 3 e entra como Admin.",
        "clip_start": 25.0,
        "clip_end": 34.0,
        "pill_text": "2. LOGIN ADMIN: 1-2-3",
        "pill_color": "blue",
    },
    {
        "texto": "Abre Parameter Setting, vai em System Setting e muda o tipo da máquina para Vend.",
        "clip_start": 50.0,
        "clip_end": 79.0,
        "pill_text": "3. TIPO DA MÁQUINA: VEND",
        "pill_color": "green",
    },
    {
        "texto": "Volta em Factory Parameter, entra em Machine Setting e troca Coin Display para Coin Num.",
        "clip_start": 90.0,
        "clip_end": 107.0,
        "pill_text": "4. DISPLAY: COIN NUM",
        "pill_color": "blue",
    },
    {
        "texto": "Agora em Coin Setting, mantém os valores em 1 e 2700.",
        "clip_start": 115.0,
        "clip_end": 127.0,
        "pill_text": "5. MOEDEIRO: 1 E 2700",
        "pill_color": "green",
    },
    {
        "texto": "Atenção! Em Pay Type não deixa Self-Service. Coloca Card para bloquear tempo extra após o pagamento.",
        "clip_start": 134.0,
        "clip_end": 146.0,
        "pill_text": "USE CARD (NÃO SELF-SERVICE)",
        "pill_color": "red",
    },
    {
        "texto": "Terminou? Faz Logoff para sair do modo admin com segurança.",
        "clip_start": 160.0,
        "clip_end": 169.0,
        "pill_text": "FAÇA LOGOFF NO FINAL",
        "pill_color": "orange",
    },
    {
        "texto": "Dica de ouro: com a secadora rodando, segura o botão invisível no canto superior esquerdo para pular o ciclo sem esperar 45 minutos.",
        "clip_start": 188.0,
        "clip_end": 206.0,
        "pill_text": "DICA: BOTÃO INVISÍVEL",
        "pill_color": "green",
    },
    {
        "texto": "Na lavadora é igual: segura no canto, faz login 1, 2, 3 e muda Model para Vend.",
        "clip_start": 218.0,
        "clip_end": 263.0,
        "pill_text": "LAVADORA: LOGIN E VEND",
        "pill_color": "blue",
    },
    {
        "texto": "Em Coin Setting, coloca pagamento em Mode 1 e deixa todos os valores de ficha em 1.",
        "clip_start": 287.0,
        "clip_end": 313.0,
        "pill_text": "PAGAMENTO: MODE 1",
        "pill_color": "green",
    },
    {
        "texto": "E lembra: na lavadora não dá pra parar no meio. Segura no canto para ir pulando etapa por etapa até finalizar.",
        "clip_start": 325.0,
        "clip_end": 368.0,
        "pill_text": "NÃO PARA NO MEIO",
        "pill_color": "red",
    },
    {
        "texto": "Salva esse vídeo para não errar na próxima configuração!",
        "clip_start": 0.0,
        "clip_end": 4.5,
        "pill_text": "SALVA ESSE VÍDEO!",
        "pill_color": "green",
    },
]


def refresh_path() -> str:
    env_path = os.environ.get("PATH", "")
    if sys.platform == "win32":
        import winreg

        extras: list[str] = []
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
        winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links"
        if winget.exists():
            extras.append(str(winget))
        if extras:
            env_path = ";".join(extras) + ";" + env_path
    os.environ["PATH"] = env_path
    return env_path


def find_bin(name: str) -> str:
    refresh_path()
    b = shutil.which(name)
    if not b:
        raise RuntimeError(f"{name} nao encontrado no PATH.")
    return b


def get_font(size: int) -> ImageFont.FreeTypeFont:
    for p in (
        "C:/Windows/Fonts/ariblk.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def draw_hook_png(top_text: str, card_text: str, out_path: Path) -> None:
    img = Image.new("RGBA", (W, 560), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Titulo gigante amarelo com contorno preto grosso
    f_big = get_font(112)
    bbox = draw.textbbox((0, 0), top_text, font=f_big)
    tw = bbox[2] - bbox[0]
    tx = (W - tw) // 2
    ty = 75
    draw.text(
        (tx, ty),
        top_text,
        font=f_big,
        fill=(255, 224, 38, 255),
        stroke_width=12,
        stroke_fill=(15, 15, 20, 255),
    )

    # Card branco inclinado com borda vermelha (estilo referencia)
    card_img = Image.new("RGBA", (860, 175), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card_img)
    cd.rounded_rectangle((12, 12, 848, 163), radius=26, fill=(255, 255, 255, 255), outline=(220, 38, 38, 255), width=10)
    f_card = get_font(68)
    cb = cd.textbbox((0, 0), card_text, font=f_card)
    cw, ch = cb[2] - cb[0], cb[3] - cb[1]
    cd.text(((860 - cw) // 2, (175 - ch) // 2 - 8), card_text, font=f_card, fill=(220, 38, 38, 255))

    rotated = card_img.rotate(2.2, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(rotated, ((W - rotated.width) // 2, 235))
    img.save(out_path)


def draw_pill_png(text: str, color_key: str, out_path: Path) -> None:
    border_rgb, dot_rgb = CORES_PILULA.get(color_key, CORES_PILULA["blue"])
    img = Image.new("RGBA", (W, 170), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font = get_font(42)
    tb = draw.textbbox((0, 0), text, font=font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]

    pad_x = 46
    dot_r = 15
    gap = 22
    pill_w = min(W - 60, tw + pad_x * 2 + dot_r * 2 + gap)
    pill_h = 98
    x0 = (W - pill_w) // 2
    y0 = 36
    x1 = x0 + pill_w
    y1 = y0 + pill_h

    # Sombra suave
    shadow = Image.new("RGBA", (W, 170), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((x0, y0 + 8, x1, y1 + 8), radius=pill_h // 2, fill=(0, 0, 0, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(8))
    img.alpha_composite(shadow)

    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=pill_h // 2,
        fill=(255, 255, 255, 252),
        outline=(*border_rgb, 255),
        width=7,
    )

    # Bolinha colorida a esquerda
    cx = x0 + pad_x + dot_r
    cy = (y0 + y1) // 2
    draw.ellipse((cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r), fill=(*dot_rgb, 255))

    # Texto escuro bold
    tx = cx + dot_r + gap
    ty = (y0 + y1 - th) // 2 - 5
    draw.text((tx, ty), text, font=font, fill=(22, 24, 34, 255))
    img.save(out_path)


def probe_duration(path: Path) -> float:
    ffprobe = find_bin("ffprobe")
    proc = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    data = json.loads(proc.stdout)
    return float(data["format"]["duration"])


async def gerar_cena_tts(texto: str, out_mp3: Path) -> tuple[float, list[dict[str, Any]]]:
    import edge_tts

    last_err: Exception | None = None
    for tentativa in range(1, 5):
        try:
            comm = edge_tts.Communicate(text=texto, voice=VOZ, rate=VELOCIDADE, boundary="WordBoundary")
            words: list[dict[str, Any]] = []
            with open(out_mp3, "wb") as f:
                async for chunk in comm.stream():
                    if chunk["type"] == "audio":
                        f.write(chunk["data"])
                    elif chunk["type"] == "WordBoundary":
                        start = chunk["offset"] / 10_000_000.0
                        dur = chunk["duration"] / 10_000_000.0
                        words.append({"text": chunk["text"], "start": start, "end": start + dur})

            real_dur = probe_duration(out_mp3)
            await asyncio.sleep(0.45)
            return real_dur, words
        except Exception as exc:
            last_err = exc
            print(f"[RefEdit] Retry TTS ({tentativa}/4) apos erro: {exc}")
            await asyncio.sleep(1.5 * tentativa)

    raise RuntimeError(f"Falha ao gerar TTS apos 4 tentativas: {last_err}")


def ass_time(sec: float) -> str:
    cs_total = max(0, int(round(sec * 100)))
    h = cs_total // 360000
    m = (cs_total % 360000) // 6000
    s = (cs_total % 6000) // 100
    cs = cs_total % 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_ass_subtitles(all_words: list[dict[str, Any]], out_ass: Path) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: RefWord,Arial Black,92,&H00FFFFFF,&H0000E5FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,8,4,2,60,60,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for idx, w in enumerate(all_words):
        raw_txt = w["text"].strip()
        if not raw_txt:
            continue
        upper = raw_txt.upper()
        clean_key = upper.strip(".,!?:;")
        color_tag = ""
        if clean_key in PALAVRAS_DESTAQUE:
            color_tag = f"\\c{PALAVRAS_DESTAQUE[clean_key]}"
        elif idx % 5 == 2:
            # Alternancia sutil igual a referencia (amarelo em palavras ritmicas)
            color_tag = "\\c&H0000E5FF&"

        start = w["start"]
        end = max(start + 0.12, w["end"])
        if idx + 1 < len(all_words):
            end = min(end, all_words[idx + 1]["start"] - 0.01)
            if end <= start + 0.05:
                end = start + 0.10

        anim = "{\\fscx86\\fscy86\\t(0,75,\\fscx100\\fscy100)" + color_tag + "}"
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},RefWord,,0,0,0,,{anim}{upper}\n")

    out_ass.write_text("".join(lines), encoding="utf-8")


async def produzir() -> None:
    ffmpeg = find_bin("ffmpeg")
    if not RAW_VIDEO.exists():
        raise FileNotFoundError(f"Video bruto nao encontrado: {RAW_VIDEO}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        scene_meta: list[dict[str, Any]] = []
        all_words: list[dict[str, Any]] = []
        cursor = 0.0

        print(f"[RefEdit] Gerando narracao PT-BR ({VOZ}, {VELOCIDADE}) para {len(CENAS)} cenas...")
        for i, cena in enumerate(CENAS):
            mp3_path = tmp / f"cena_{i:02d}.mp3"
            dur, words = await gerar_cena_tts(cena["texto"], mp3_path)
            pause = 0.12
            scene_dur = dur + pause

            for w in words:
                all_words.append(
                    {
                        "text": w["text"],
                        "start": cursor + w["start"],
                        "end": cursor + w["end"],
                    }
                )

            overlay_png: Path | None = None
            overlay_y = 140
            if cena.get("hook_top"):
                overlay_png = tmp / f"ov_{i:02d}.png"
                draw_hook_png(cena["hook_top"], cena["hook_card"], overlay_png)
                overlay_y = 110
            elif cena.get("pill_text"):
                overlay_png = tmp / f"ov_{i:02d}.png"
                draw_pill_png(cena["pill_text"], cena["pill_color"], overlay_png)
                overlay_y = 125

            scene_meta.append(
                {
                    "idx": i,
                    "mp3": mp3_path,
                    "dur": scene_dur,
                    "t0": cursor,
                    "t1": cursor + scene_dur,
                    "clip_start": cena["clip_start"],
                    "clip_end": cena["clip_end"],
                    "overlay_png": overlay_png,
                    "overlay_y": overlay_y,
                }
            )
            cursor += scene_dur

        total_dur = cursor
        print(f"[RefEdit] Duracao total sincronizada: {total_dur:.2f}s ({len(all_words)} palavras)")

        # Gera legendas ASS palavra por palavra
        ass_local = tmp / "legendas.ass"
        build_ass_subtitles(all_words, ass_local)
        shutil.copy2(ass_local, OUT_ASS)

        # Monta comando FFmpeg unico:
        # Input 0: video bruto
        # Inputs 1..N: audios mp3 de cada cena
        # Inputs N+1..M: PNGs de hook/pilula de cada cena
        cmd: list[str] = [ffmpeg, "-y", "-i", str(RAW_VIDEO.resolve())]
        audio_input_idxs: list[int] = []
        png_input_idxs: list[tuple[int, dict[str, Any]]] = []

        next_in = 1
        for m in scene_meta:
            cmd.extend(["-i", str(m["mp3"])])
            audio_input_idxs.append(next_in)
            next_in += 1

        for m in scene_meta:
            if m["overlay_png"]:
                cmd.extend(["-i", str(m["overlay_png"])])
                png_input_idxs.append((next_in, m))
                next_in += 1

        fc: list[str] = []
        v_concat: list[str] = []
        a_concat: list[str] = []

        for m, a_in in zip(scene_meta, audio_input_idxs):
            i = m["idx"]
            src_span = max(0.5, m["clip_end"] - m["clip_start"])
            target_dur = m["dur"]
            # Ajusta velocidade do clipe para caber perfeitamente na duracao da fala (entre 0.7x e 4.0x)
            speed = max(0.7, min(4.0, src_span / target_dur))
            fc.append(
                f"[0:v]trim=start={m['clip_start']:.2f}:end={m['clip_end']:.2f},"
                f"setpts=(PTS-STARTPTS)/{speed:.4f},fps=30,"
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"setsar=1,trim=duration={target_dur:.3f},setpts=PTS-STARTPTS,format=yuv420p[v{i}]"
            )
            fc.append(
                f"[{a_in}:a]apad=whole_dur={target_dur:.3f},atrim=duration={target_dur:.3f},"
                f"asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]"
            )
            v_concat.append(f"[v{i}]")
            a_concat.append(f"[a{i}]")

        n = len(scene_meta)
        fc.append(f"{''.join(v_concat)}concat=n={n}:v=1:a=0[vbase]")
        fc.append(f"{''.join(a_concat)}concat=n={n}:v=0:a=1[afinal]")

        # Vinheta sutil no topo e embaixo + barra de progresso verde animada frame a frame
        cur_v = "vbase"
        bar_x, bar_y, bar_w, bar_h = 60, 62, W - 120, 22
        fc.append(
            f"[{cur_v}]"
            f"drawbox=x=0:y=0:w={W}:h=320:color=black@0.28:t=fill,"
            f"drawbox=x=0:y={H-540}:w={W}:h=540:color=black@0.32:t=fill,"
            f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h={bar_h}:color=black@0.55:t=fill"
            f"[vbg]"
        )
        fc.append(
            f"color=c=black@0.0:s={bar_w}x{bar_h}:r=30:d={total_dur:.3f},format=rgba[bar_canvas];"
            f"color=c=#22c55e@0.95:s={bar_w}x{bar_h}:r=30:d={total_dur:.3f},format=rgba[bar_fill];"
            f"[bar_canvas][bar_fill]overlay=x='-{bar_w}+{bar_w}*t/{total_dur:.3f}':y=0:shortest=1[bar_anim];"
            f"[vbg][bar_anim]overlay=x={bar_x}:y={bar_y}:shortest=1,"
            f"drawbox=x={bar_x}:y={bar_y}:w={bar_w}:h={bar_h}:color=white@0.9:t=3[vbar]"
        )
        cur_v = "vbar"

        # Sobrepoe cada pilula / hook no intervalo exato da cena
        for k, (in_idx, m) in enumerate(png_input_idxs):
            nxt = f"vov{k}"
            fc.append(
                f"[{cur_v}][{in_idx}:v]overlay=x=0:y={m['overlay_y']}:"
                f"enable='between(t,{m['t0']:.3f},{m['t1']:.3f})'[{nxt}]"
            )
            cur_v = nxt

        # Queima legendas ASS palavra por palavra
        fc.append(f"[{cur_v}]ass=legendas.ass[vfinal]")

        cmd.extend(
            [
                "-filter_complex",
                ";".join(fc),
                "-map",
                "[vfinal]",
                "-map",
                "[afinal]",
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
                str(OUT_VIDEO.resolve()),
            ]
        )

        print("[RefEdit] Renderizando video final no estilo da referencia...")
        proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            raise RuntimeError(f"FFmpeg falhou com codigo {proc.returncode}")

    print(f"[RefEdit] PRONTO! Video salvo em: {OUT_VIDEO}")


if __name__ == "__main__":
    asyncio.run(produzir())
