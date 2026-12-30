"""
Atualiza a serie "A Historia do Esquilo Nozinho" (Partes 1 a 4):
1) Narracao 100% Portugues do Brasil (pt-BR-FranciscaNeural, ritmo calmo -10%, tom suave -3Hz
   + equalizacao quente de estúdio) — zero sotaque de Portugal.
2) Animacoes vivas em todas as 16 ilustracoes (1080x1920 @ 24fps):
   - Folhas de outono caindo e girando suavemente
   - Coruja Velho Pardo piscando os olhos naturalmente nas cenas em que aparece acordada
   - Esquilos se mexendo (movimento organico suave por deformacao gaussiana: respiracao, pulinhos, balanco de cauda)
   - Ondulacao sutil na agua do lago, fumaca da chamine e brilho de lanterna
   - Movimento suave de camera (respiracao Ken Burns) + fade in/out
3) Legendas infantis (.ass) bem distribuidas na largura da tela (sem aglomerar no centro),
   usando o texto oficial em PT-BR alinhado ao tempo exato de cada cena.
4) Atualiza os 4 .edproj.json e renderiza exportacao/esquilo_nozinho_parte1..4.mp4.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "projetos" / "assets"
IMG_DIR = ASSETS_DIR / "img_esquilo_nozinho"
TIMINGS_FILE = ASSETS_DIR / "esquilo_nozinho_timings.json"
RENDER_PROJ_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

VOICE_PTBR = "pt-BR-FranciscaNeural"
VOICE_RATE = "-10%"
VOICE_PITCH = "-3Hz"
FPS = 24
W, H = 1080, 1920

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

# Mapa visual de animacoes por cena (coordenadas normalizadas 0..1 na imagem original)
SCENE_ANIM: dict[str, dict[str, Any]] = {
    "p1_c1": {
        "squirrels": [
            {"cx": 0.46, "cy": 0.34, "rx": 0.16, "ry": 0.12, "ax": 6, "ay": 10, "freq": 0.85, "phase": 0.0},
            {"cx": 0.27, "cy": 0.28, "rx": 0.11, "ry": 0.10, "ax": 12, "ay": 6, "freq": 1.15, "phase": 1.2},
        ],
        "water": (0.66, 0.82),
        "leaves": 16,
    },
    "p1_c2": {
        "squirrels": [
            {"cx": 0.46, "cy": 0.72, "rx": 0.21, "ry": 0.14, "ax": 9, "ay": 10, "freq": 0.75, "phase": 0.0},
            {"cx": 0.74, "cy": 0.60, "rx": 0.15, "ry": 0.11, "ax": 8, "ay": 8, "freq": 0.82, "phase": 1.8},
            {"cx": 0.15, "cy": 0.55, "rx": 0.11, "ry": 0.09, "ax": 7, "ay": 7, "freq": 0.90, "phase": 3.1},
            {"cx": 0.45, "cy": 0.50, "rx": 0.11, "ry": 0.08, "ax": 6, "ay": 6, "freq": 0.88, "phase": 4.4},
        ],
        "water": (0.36, 0.97),
        "leaves": 16,
    },
    "p1_c3": {
        "owl_eyes": [(0.415, 0.457, 0.025, 0.015), (0.482, 0.460, 0.022, 0.015)],
        "squirrels": [
            {"cx": 0.42, "cy": 0.54, "rx": 0.10, "ry": 0.07, "ax": 3, "ay": 6, "freq": 0.55, "phase": 0.0},
            {"cx": 0.50, "cy": 0.74, "rx": 0.12, "ry": 0.08, "ax": 6, "ay": 9, "freq": 0.95, "phase": 0.6},
            {"cx": 0.68, "cy": 0.67, "rx": 0.10, "ry": 0.08, "ax": 6, "ay": 8, "freq": 1.05, "phase": 2.1},
            {"cx": 0.84, "cy": 0.71, "rx": 0.12, "ry": 0.08, "ax": 7, "ay": 8, "freq": 0.90, "phase": 3.7},
        ],
        "lantern": (0.295, 0.415),
        "leaves": 15,
    },
    "p1_c4": {
        "squirrels": [
            {"cx": 0.51, "cy": 0.46, "rx": 0.11, "ry": 0.08, "ax": 2, "ay": 6, "freq": 0.45, "phase": 0.0},
            {"cx": 0.34, "cy": 0.66, "rx": 0.18, "ry": 0.12, "ax": 11, "ay": 16, "freq": 1.45, "phase": 0.4},
            {"cx": 0.86, "cy": 0.47, "rx": 0.09, "ry": 0.08, "ax": 5, "ay": 7, "freq": 1.0, "phase": 2.0},
        ],
        "leaves": 16,
    },
    "p2_c1": {
        "owl_eyes": [(0.372, 0.397, 0.032, 0.020), (0.476, 0.408, 0.026, 0.019)],
        "squirrels": [
            {"cx": 0.37, "cy": 0.53, "rx": 0.13, "ry": 0.09, "ax": 3, "ay": 6, "freq": 0.50, "phase": 0.0},
            {"cx": 0.68, "cy": 0.56, "rx": 0.18, "ry": 0.13, "ax": 12, "ay": 15, "freq": 1.35, "phase": 0.8},
            {"cx": 0.78, "cy": 0.78, "rx": 0.18, "ry": 0.08, "ax": 6, "ay": 7, "freq": 0.95, "phase": 2.4},
        ],
        "lantern": (0.645, 0.325),
        "leaves": 15,
    },
    "p2_c2": {
        "squirrels": [
            {"cx": 0.67, "cy": 0.73, "rx": 0.19, "ry": 0.13, "ax": 9, "ay": 10, "freq": 1.1, "phase": 0.0},
            {"cx": 0.83, "cy": 0.66, "rx": 0.12, "ry": 0.11, "ax": 13, "ay": 6, "freq": 1.3, "phase": 1.4},
        ],
        "smoke": (0.51, 0.13),
        "leaves": 15,
    },
    "p2_c3": {
        "squirrels": [
            {"cx": 0.38, "cy": 0.54, "rx": 0.21, "ry": 0.15, "ax": 8, "ay": 10, "freq": 0.95, "phase": 0.0},
            {"cx": 0.24, "cy": 0.45, "rx": 0.12, "ry": 0.11, "ax": 12, "ay": 7, "freq": 1.25, "phase": 1.5},
            {"cx": 0.84, "cy": 0.50, "rx": 0.10, "ry": 0.08, "ax": 5, "ay": 7, "freq": 1.05, "phase": 3.0},
        ],
        "leaves": 16,
    },
    "p2_c4": {
        "squirrels": [
            {"cx": 0.52, "cy": 0.73, "rx": 0.20, "ry": 0.11, "ax": 13, "ay": 14, "freq": 1.5, "phase": 0.0},
            {"cx": 0.20, "cy": 0.56, "rx": 0.13, "ry": 0.09, "ax": 5, "ay": 7, "freq": 0.85, "phase": 1.6},
            {"cx": 0.56, "cy": 0.52, "rx": 0.22, "ry": 0.08, "ax": 5, "ay": 7, "freq": 0.90, "phase": 2.9},
        ],
        "water": (0.40, 0.74),
        "leaves": 15,
    },
    "p3_c1": {
        "owl_eyes": [(0.535, 0.379, 0.024, 0.018), (0.610, 0.376, 0.026, 0.019)],
        "squirrels": [
            {"cx": 0.63, "cy": 0.48, "rx": 0.12, "ry": 0.08, "ax": 3, "ay": 6, "freq": 0.50, "phase": 0.0},
            {"cx": 0.53, "cy": 0.80, "rx": 0.17, "ry": 0.11, "ax": 11, "ay": 15, "freq": 1.4, "phase": 0.5},
            {"cx": 0.22, "cy": 0.69, "rx": 0.15, "ry": 0.09, "ax": 6, "ay": 8, "freq": 0.9, "phase": 2.1},
            {"cx": 0.81, "cy": 0.70, "rx": 0.14, "ry": 0.09, "ax": 6, "ay": 8, "freq": 0.95, "phase": 3.5},
        ],
        "leaves": 16,
    },
    "p3_c2": {
        "owl_eyes": [(0.298, 0.460, 0.024, 0.017), (0.367, 0.461, 0.020, 0.016)],
        "squirrels": [
            {"cx": 0.30, "cy": 0.54, "rx": 0.10, "ry": 0.07, "ax": 3, "ay": 5, "freq": 0.50, "phase": 0.0},
            {"cx": 0.47, "cy": 0.61, "rx": 0.13, "ry": 0.09, "ax": 6, "ay": 8, "freq": 0.95, "phase": 1.1},
            {"cx": 0.71, "cy": 0.61, "rx": 0.12, "ry": 0.09, "ax": 6, "ay": 8, "freq": 1.0, "phase": 2.2},
            {"cx": 0.80, "cy": 0.78, "rx": 0.14, "ry": 0.10, "ax": 10, "ay": 14, "freq": 1.4, "phase": 0.3},
        ],
        "lantern": (0.508, 0.435),
        "leaves": 15,
    },
    "p3_c3": {
        "owl_eyes": [(0.745, 0.278, 0.020, 0.014), (0.799, 0.278, 0.020, 0.014)],
        "squirrels": [
            {"cx": 0.78, "cy": 0.33, "rx": 0.08, "ry": 0.06, "ax": 2, "ay": 5, "freq": 0.5, "phase": 0.0},
            {"cx": 0.27, "cy": 0.58, "rx": 0.19, "ry": 0.13, "ax": 9, "ay": 11, "freq": 1.05, "phase": 0.6},
            {"cx": 0.17, "cy": 0.50, "rx": 0.11, "ry": 0.10, "ax": 12, "ay": 6, "freq": 1.3, "phase": 1.9},
        ],
        "leaves": 16,
    },
    "p3_c4": {
        "owl_eyes": [(0.448, 0.376, 0.028, 0.019), (0.544, 0.379, 0.025, 0.018)],
        "squirrels": [
            {"cx": 0.44, "cy": 0.49, "rx": 0.12, "ry": 0.09, "ax": 3, "ay": 6, "freq": 0.5, "phase": 0.0},
            {"cx": 0.76, "cy": 0.79, "rx": 0.14, "ry": 0.10, "ax": 11, "ay": 15, "freq": 1.45, "phase": 0.4},
            {"cx": 0.72, "cy": 0.63, "rx": 0.11, "ry": 0.08, "ax": 6, "ay": 7, "freq": 0.95, "phase": 2.0},
            {"cx": 0.86, "cy": 0.67, "rx": 0.11, "ry": 0.08, "ax": 6, "ay": 7, "freq": 1.0, "phase": 3.3},
        ],
        "leaves": 16,
    },
    "p4_c1": {
        "owl_eyes": [(0.309, 0.422, 0.023, 0.016), (0.378, 0.420, 0.021, 0.016)],
        "squirrels": [
            {"cx": 0.32, "cy": 0.50, "rx": 0.10, "ry": 0.07, "ax": 3, "ay": 5, "freq": 0.5, "phase": 0.0},
            {"cx": 0.64, "cy": 0.64, "rx": 0.22, "ry": 0.15, "ax": 13, "ay": 16, "freq": 1.4, "phase": 0.2},
            {"cx": 0.84, "cy": 0.56, "rx": 0.13, "ry": 0.13, "ax": 14, "ay": 8, "freq": 1.55, "phase": 1.6},
        ],
        "leaves": 18,
    },
    "p4_c2": {
        "squirrels": [
            {"cx": 0.44, "cy": 0.38, "rx": 0.10, "ry": 0.08, "ax": 4, "ay": 7, "freq": 0.8, "phase": 0.0},
            {"cx": 0.56, "cy": 0.59, "rx": 0.25, "ry": 0.13, "ax": 10, "ay": 12, "freq": 1.35, "phase": 0.9},
        ],
        "leaves": 14,
    },
    "p4_c3": {
        "owl_eyes": [(0.128, 0.593, 0.028, 0.020)],
        "squirrels": [
            {"cx": 0.34, "cy": 0.33, "rx": 0.13, "ry": 0.07, "ax": 11, "ay": 12, "freq": 1.5, "phase": 0.0},
            {"cx": 0.72, "cy": 0.69, "rx": 0.16, "ry": 0.07, "ax": 6, "ay": 8, "freq": 1.0, "phase": 1.7},
        ],
        "leaves": 14,
    },
    "p4_c4": {
        "squirrels": [
            {"cx": 0.48, "cy": 0.38, "rx": 0.21, "ry": 0.14, "ax": 11, "ay": 14, "freq": 1.35, "phase": 0.0},
            {"cx": 0.29, "cy": 0.37, "rx": 0.10, "ry": 0.09, "ax": 12, "ay": 6, "freq": 1.5, "phase": 1.3},
        ],
        "leaves": 18,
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


async def synth_ptbr_calm(texto: str, out_mp3: Path) -> float:
    """Gera narracao 100% PT-BR feminina calma com FranciscaNeural."""
    comm = edge_tts.Communicate(texto, VOICE_PTBR, rate=VOICE_RATE, pitch=VOICE_PITCH)
    await comm.save(str(out_mp3))
    return probe_dur(out_mp3)


def make_leaf_sprites() -> list[Image.Image]:
    """Desenha 6 folhas de outono em estilo aquarela (carvalho/bordo) com nervuras."""
    palettes = [
        ((216, 114, 42, 235), (146, 62, 20, 230)),
        ((232, 168, 46, 235), (160, 102, 22, 230)),
        ((186, 68, 38, 235), (118, 36, 18, 230)),
        ((158, 146, 56, 230), (96, 88, 30, 225)),
        ((224, 136, 54, 235), (148, 76, 24, 230)),
        ((198, 92, 44, 230), (124, 48, 22, 225)),
    ]
    sprites = []
    for fill_c, vein_c in palettes:
        sz = 96
        im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # Silhueta de folha de carvalho/outono
        pts = [
            (48, 8),
            (62, 22), (72, 26), (64, 38), (76, 48), (62, 58), (68, 68),
            (52, 76), (48, 88), (44, 76),
            (28, 68), (34, 58), (20, 48), (32, 38), (24, 26), (34, 22),
        ]
        d.polygon(pts, fill=fill_c, outline=vein_c)
        # Nervura central + galhos
        d.line([(48, 14), (48, 88)], fill=vein_c, width=3)
        d.line([(48, 32), (64, 26)], fill=vein_c, width=2)
        d.line([(48, 32), (32, 26)], fill=vein_c, width=2)
        d.line([(48, 50), (68, 46)], fill=vein_c, width=2)
        d.line([(48, 50), (28, 46)], fill=vein_c, width=2)
        d.line([(48, 66), (62, 64)], fill=vein_c, width=2)
        d.line([(48, 66), (34, 64)], fill=vein_c, width=2)
        im = im.filter(ImageFilter.GaussianBlur(0.5))
        sprites.append(im)
    return sprites


def blink_amount(t: float) -> float:
    """Retorna 0.0 (olho aberto) ate 1.0 (olho fechado) com piscadas naturais."""
    period = 3.4
    local = t % period
    # Piscada principal suave (~0.32s)
    if 1.1 <= local <= 1.44:
        p = (local - 1.1) / 0.34
        return math.sin(p * math.pi) ** 1.3
    # Piscada dupla ocasional a cada 3 ciclos
    cycle = int(t // period)
    if cycle % 3 == 1 and 1.56 <= local <= 1.84:
        p = (local - 1.56) / 0.28
        return math.sin(p * math.pi) ** 1.3
    return 0.0


def apply_owl_blink(arr: np.ndarray, eyes: list[tuple[float, float, float, float]], amt: float) -> None:
    """Aplica palpebra natural da cor das penas sobre os olhos da coruja (in-place em arr HxWx3)."""
    if amt <= 0.03:
        return
    h, w, _ = arr.shape
    for (ex, ey, erx, ery) in eyes:
        cx = int(ex * w)
        cy = int(ey * h)
        rx = max(8, int(erx * w))
        ry = max(6, int(ery * h))
        y0 = max(0, cy - ry - 4)
        y1 = min(h, cy + ry + 4)
        x0 = max(0, cx - rx - 4)
        x1 = min(w, cx + rx + 4)
        if y1 <= y0 or x1 <= x0:
            continue

        # Amostra a cor media das penas logo acima do olho
        sy0 = max(0, cy - int(ry * 1.9))
        sy1 = max(sy0 + 1, cy - int(ry * 1.05))
        sx0 = max(0, cx - rx // 2)
        sx1 = min(w, cx + rx // 2 + 1)
        lid_color = arr[sy0:sy1, sx0:sx1].mean(axis=(0, 1))
        lash_color = lid_color * 0.32

        yy, xx = np.mgrid[y0:y1, x0:x1]
        dx = (xx - cx) / float(rx)
        dy = (yy - cy) / float(ry)
        ellipse = dx * dx + dy * dy

        # Linha inferior da palpebra descendo conforme amt (0 -> topo, 1 -> fundo)
        lid_bottom = -1.05 + 2.15 * amt
        # Curva suave da palpebra
        curve = lid_bottom - 0.18 * (dx * dx)

        in_eye = ellipse <= 1.05
        covered = in_eye & (dy <= curve)
        # Borda macia
        soft = np.clip((1.05 - ellipse) * 3.5, 0.0, 1.0)
        lid_alpha = np.where(covered, soft * min(1.0, amt * 1.4), 0.0)

        # Linha fina escura dos cilios/palpebra
        lash = in_eye & (np.abs(dy - curve) < 0.16)
        lash_alpha = np.where(lash, soft * min(1.0, amt * 1.5), 0.0)

        patch = arr[y0:y1, x0:x1].astype(np.float32)
        patch = patch * (1.0 - lid_alpha[..., None]) + lid_color[None, None, :] * lid_alpha[..., None]
        patch = patch * (1.0 - lash_alpha[..., None]) + lash_color[None, None, :] * lash_alpha[..., None]
        arr[y0:y1, x0:x1] = np.clip(patch, 0, 255).astype(np.uint8)


def render_living_scene(cid: str, img_png: Path, out_mp4: Path, dur: float, motion_idx: int, leaf_sprites: list[Image.Image]) -> None:
    """
    Renderiza cena 1080x1920 @ 24fps com:
    - Movimento organico dos esquilos (warp gaussiano suave sem bordas)
    - Coruja piscando os olhos naturalmente
    - Folhas de outono caindo e girando
    - Ondulacao de agua / fumaca / brilho de lanterna
    - Respiracao suave de camera + fade in/out
    """
    ffmpeg = shutil.which("ffmpeg")
    cfg = SCENE_ANIM.get(cid, {"leaves": 14})
    squirrels = cfg.get("squirrels", [])
    owl_eyes = cfg.get("owl_eyes", [])
    water = cfg.get("water")
    lantern = cfg.get("lantern")
    smoke = cfg.get("smoke")
    n_leaves = int(cfg.get("leaves", 15))

    # Resolucao de trabalho 540x960 -> upscale lanczos 1080x1920 (nitido em aquarela e ~4x mais rapido)
    WW, WH = 540, 960
    src_im = Image.open(img_png).convert("RGB")
    # Preenche 9:16 com cover sem distorcer
    sw, sh = src_im.size
    scale = max(WW / sw, WH / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    src_im = src_im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - WW) // 2
    top = (nh - WH) // 2
    src_im = src_im.crop((left, top, left + WW, top + WH))
    base_arr = np.asarray(src_im, dtype=np.uint8)

    # Pre-calcula pesos gaussianos de cada esquilo/regiao (uma unica vez por cena!)
    yy_grid, xx_grid = np.mgrid[0:WH, 0:WW].astype(np.float32)
    sq_weights: list[tuple[np.ndarray, float, float, float, float]] = []
    for sq in squirrels:
        cx = sq["cx"] * WW
        cy = sq["cy"] * WH
        rx = max(20.0, sq["rx"] * WW)
        ry = max(20.0, sq["ry"] * WH)
        dist2 = ((xx_grid - cx) / rx) ** 2 + ((yy_grid - cy) / ry) ** 2
        w_map = np.exp(-1.35 * dist2).astype(np.float32)
        # Escala amplitude para resolucao de trabalho (720/1080 = 0.667)
        ax = float(sq["ax"]) * (WW / 1080.0)
        ay = float(sq["ay"]) * (WH / 1920.0)
        sq_weights.append((w_map, ax, ay, float(sq["freq"]), float(sq["phase"])))

    water_mask = None
    if water:
        wy0, wy1 = int(water[0] * WH), int(water[1] * WH)
        wm = np.zeros((WH, WW), dtype=np.float32)
        if wy1 > wy0:
            ramp = np.sin(np.linspace(0, math.pi, wy1 - wy0)).astype(np.float32)
            wm[wy0:wy1, :] = ramp[:, None]
        water_mask = wm

    # Configura folhas caindo
    rng = random.Random(1000 + motion_idx * 37)
    leaves = []
    for _ in range(n_leaves):
        leaves.append(
            {
                "sprite": rng.randrange(len(leaf_sprites)),
                "x0": rng.uniform(-40, WW + 40),
                "y0": rng.uniform(-WH, WH),
                "vy": rng.uniform(55.0, 115.0),
                "sway_amp": rng.uniform(22.0, 58.0),
                "sway_freq": rng.uniform(0.55, 1.25),
                "phase": rng.uniform(0, 2 * math.pi),
                "rot0": rng.uniform(0, 360),
                "vrot": rng.uniform(-55.0, 55.0),
                "scale": rng.uniform(0.32, 0.72),
            }
        )

    # Particulas de luz dourada sutil
    motes = [
        (
            rng.uniform(30, WW - 30),
            rng.uniform(0, WH),
            rng.uniform(12, 28),
            rng.uniform(10, 26),
            rng.uniform(0, 2 * math.pi),
            rng.randint(3, 6),
        )
        for _ in range(18)
    ]

    # Particulas de fumaca (para p2_c2)
    smoke_puffs = []
    if smoke:
        for i in range(9):
            smoke_puffs.append((i / 9.0, rng.uniform(-12, 12), rng.uniform(0.8, 1.3)))

    total_frames = max(24, int(round(dur * FPS)))

    # Inicia FFmpeg recebendo rawvideo RGB24 em 720x1280 e fazendo upscale lanczos para 1080x1920
    fade_out_st = max(0.0, dur - 0.45)
    vf = (
        f"scale={W}:{H}:flags=lanczos,setsar=1,"
        f"fade=t=in:st=0:d=0.45,fade=t=out:st={fade_out_st:.2f}:d=0.45,format=yuv420p"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WW}x{WH}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-vf",
        vf,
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
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        for f_idx in range(total_frames):
            t = f_idx / float(FPS)
            p = f_idx / float(max(1, total_frames - 1))

            # 1. Campo de deslocamento (esquilos se mexendo + agua + camera suave)
            dx = np.zeros((WH, WW), dtype=np.float32)
            dy = np.zeros((WH, WW), dtype=np.float32)

            for (w_map, ax, ay, freq, phase) in sq_weights:
                ang = 2.0 * math.pi * freq * t + phase
                # Movimento vivo e organico (seno + harmonico suave)
                sx = ax * math.sin(ang)
                sy = ay * (math.sin(ang * 1.0 + 0.4) + 0.35 * math.sin(ang * 2.0))
                dx -= w_map * sx
                dy -= w_map * sy

            if water_mask is not None:
                wave = 2.6 * np.sin(yy_grid * 0.09 + t * 2.8) + 1.4 * np.sin(yy_grid * 0.17 - t * 1.9)
                dx += water_mask * wave.astype(np.float32)

            # Camera suave (respiracao Ken Burns sem distorcer)
            mode = motion_idx % 4
            if mode == 0:
                zoom = 1.02 + 0.065 * p + 0.006 * math.sin(t * 0.9)
                pan_x = 10.0 * math.sin(t * 0.45)
                pan_y = 14.0 * (1.0 - p) - 10.0 * p
            elif mode == 1:
                zoom = 1.07 + 0.015 * math.sin(t * 0.8)
                pan_x = -20.0 * (1.0 - p) + 20.0 * p
                pan_y = 8.0 * math.sin(t * 0.5)
            elif mode == 2:
                zoom = 1.085 - 0.06 * p + 0.005 * math.sin(t * 0.85)
                pan_x = -10.0 * math.sin(t * 0.42)
                pan_y = -12.0 * (1.0 - p) + 12.0 * p
            else:
                zoom = 1.03 + 0.055 * p
                pan_x = 18.0 * (1.0 - p) - 18.0 * p
                pan_y = -8.0 * math.sin(t * 0.5)

            # Coordenadas amostradas com camera + warp
            map_x = (xx_grid - WW * 0.5) / zoom + WW * 0.5 + pan_x + dx
            map_y = (yy_grid - WH * 0.5) / zoom + WH * 0.5 + pan_y + dy

            # Amostragem rapida vetorizada em NumPy (int32 index direto - super rapido e sem blur excessivo)
            ix = np.clip(np.rint(map_x).astype(np.int32), 0, WW - 1)
            iy = np.clip(np.rint(map_y).astype(np.int32), 0, WH - 1)
            frame_arr = base_arr[iy, ix].copy()

            # 2. Coruja piscando os olhos (acompanhando a transformacao da camera!)
            if owl_eyes:
                b_amt = blink_amount(t)
                if b_amt > 0.03:
                    cam_eyes = []
                    for (ex, ey, erx, ery) in owl_eyes:
                        # Projeta coordenada original para a tela sob zoom/pan
                        sx = ((ex * WW - WW * 0.5 - pan_x) * zoom + WW * 0.5) / WW
                        sy = ((ey * WH - WH * 0.5 - pan_y) * zoom + WH * 0.5) / WH
                        cam_eyes.append((sx, sy, erx * zoom, ery * zoom))
                    apply_owl_blink(frame_arr, cam_eyes, b_amt)

            # 3. Camada de overlays suaves (folhas caindo, brilho de lanterna, fumaca, poeira de luz)
            frame_im = Image.fromarray(frame_arr, mode="RGB")
            if lantern or smoke or motes:
                ov = Image.new("RGBA", (WW, WH), (0, 0, 0, 0))
                od = ImageDraw.Draw(ov)

                if lantern:
                    lx = int(((lantern[0] * WW - WW * 0.5 - pan_x) * zoom + WW * 0.5))
                    ly = int(((lantern[1] * WH - WH * 0.5 - pan_y) * zoom + WH * 0.5))
                    flick = 0.78 + 0.22 * math.sin(t * 7.5) * math.cos(t * 3.1)
                    r1 = int(44 * flick)
                    r2 = int(22 * flick)
                    od.ellipse((lx - r1, ly - r1, lx + r1, ly + r1), fill=(255, 214, 110, int(48 * flick)))
                    od.ellipse((lx - r2, ly - r2, lx + r2, ly + r2), fill=(255, 238, 165, int(72 * flick)))

                if smoke:
                    sx_base = ((smoke[0] * WW - WW * 0.5 - pan_x) * zoom + WW * 0.5)
                    sy_base = ((smoke[1] * WH - WH * 0.5 - pan_y) * zoom + WH * 0.5)
                    for (p0, drift, spd) in smoke_puffs:
                        age = (p0 + t * 0.24 * spd) % 1.0
                        px = sx_base + drift * age + 14.0 * math.sin(age * 4.5 + t * 1.4) + 26.0 * age
                        py = sy_base - age * 150.0
                        rad = 10.0 + age * 28.0
                        alpha = int(math.sin(age * math.pi) * 92)
                        if alpha > 2:
                            od.ellipse((px - rad, py - rad, px + rad, py + rad), fill=(210, 224, 240, alpha))

                for (mx0, my0, mvy, mamp, mphase, mrad) in motes:
                    my = (my0 - mvy * t) % WH
                    mx = mx0 + mamp * math.sin(t * 0.7 + mphase)
                    ma = int(55 + 45 * math.sin(t * 1.8 + mphase))
                    od.ellipse((mx - mrad, my - mrad, mx + mrad, my + mrad), fill=(255, 244, 194, ma))

                if lantern or smoke:
                    ov = ov.filter(ImageFilter.GaussianBlur(3))
                frame_im.paste(ov, (0, 0), ov)

            # Folhas de outono caindo e girando suavemente (paste direto com alpha - super rapido)
            for lf in leaves:
                ly = (lf["y0"] + lf["vy"] * t) % (WH + 120) - 60
                lx = lf["x0"] + lf["sway_amp"] * math.sin(t * lf["sway_freq"] + lf["phase"])
                rot = lf["rot0"] + lf["vrot"] * t + 18.0 * math.sin(t * lf["sway_freq"] + lf["phase"])
                sp = leaf_sprites[lf["sprite"]]
                nsz = max(16, int(sp.width * lf["scale"] * 0.8))
                leaf_im = sp.resize((nsz, nsz), Image.Resampling.BILINEAR).rotate(rot, resample=Image.Resampling.BILINEAR, expand=True)
                frame_im.paste(leaf_im, (int(lx - leaf_im.width / 2), int(ly - leaf_im.height / 2)), leaf_im)

            proc.stdin.write(frame_im.tobytes())
    finally:
        proc.stdin.close()

    stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg falhou em {cid}: {stderr_out[-500:]}")


def _render_scene_worker(args: tuple[str, str, str, float, int]) -> str:
    cid, img_str, out_str, dur, motion_idx = args
    refresh_path()
    sprites = make_leaf_sprites()
    render_living_scene(cid, Path(img_str), Path(out_str), dur, motion_idx, sprites)
    print(f"  [OK] {cid} ({dur:.2f}s) animado!", flush=True)
    return cid


def ass_time(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    return f"{cs // 360000}:{(cs % 360000) // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def split_clean_subtitle_blocks(text: str, max_line_chars: int = 38) -> list[str]:
    """
    Divide o texto oficial em PT-BR em blocos bem distribuidos na largura da tela:
    1 ou 2 linhas equilibradas (ate ~38 caracteres por linha), respeitando pontuacao
    e nunca amontoando palavras curtas no centro.
    """
    # Quebra primeiro em frases/clausulas naturais
    sentences = [s.strip() for s in re.split(r"(?<=[.!?:;])\s+", text.strip()) if s.strip()]
    blocks: list[str] = []

    for sent in sentences:
        words = sent.split()
        # Agrupa em blocos de ate ~70 chars (que cabem confortavelmente em 2 linhas largas)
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

    # Formata cada bloco em 1 linha (se <= max_line_chars) ou 2 linhas equilibradas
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
            l1 = " ".join(words[:best_idx])
            l2 = " ".join(words[best_idx:])
            formatted.append(f"{l1}\\N{l2}")
    return formatted


def gerar_legendas_alinhadas(scenes: list[dict[str, Any]], out_ass: Path) -> None:
    """
    Gera arquivo .ass com texto 100% fiel ao roteiro em PT-BR (zero erros do Whisper),
    distribuido proporcionalmente pelo peso de caracteres dentro do tempo real de fala de cada cena,
    com margem ampla e fonte limpa na faixa inferior.
    """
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


async def main_async() -> None:
    refresh_path()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg nao encontrado.")

    leaf_sprites = make_leaf_sprites()
    pause = 0.45
    all_meta = {}

    for p_idx, (slug, info) in enumerate(PARTES.items()):
        out_mp3 = ASSETS_DIR / f"{slug}_narracao.mp3"
        cenas_dir = ASSETS_DIR / f"cenas_{slug}"
        cenas_dir.mkdir(parents=True, exist_ok=True)

        print(f"[Audio PT-BR] Gerando voz feminina calma 100% brasileira ({VOICE_PTBR}) para {slug}...")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            scenes = []
            cursor = 0.0
            inputs = []
            fc = []
            labels = []

            for idx, (cid, texto) in enumerate(info["cenas"]):
                mp3 = tmp / f"{cid}.mp3"
                dur = await synth_ptbr_calm(texto, mp3)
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
                # Equalizacao quente e calma de contacao de historias
                fc.append(
                    f"[{idx}:a]highpass=f=75,lowshelf=f=210:g=2.5,highshelf=f=6800:g=-2.5,"
                    f"apad=whole_dur={s_dur:.3f},atrim=duration={s_dur:.3f},"
                    f"asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{idx}]"
                )
                labels.append(f"[a{idx}]")
                cursor += s_dur

            fc.append(f"{''.join(labels)}concat=n={len(info['cenas'])}:v=0:a=1,loudnorm=I=-16:TP=-1.5:LRA=11[afinal]")
            cmd = [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[afinal]", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)]
            subprocess.run(cmd, check=True, capture_output=True)

        total = round(probe_dur(out_mp3), 3)
        all_meta[slug] = {
            "titulo": info["titulo"],
            "voice": f"{VOICE_PTBR} (calma {VOICE_RATE}, {VOICE_PITCH}, 100% PT-BR)",
            "total_duration": total,
            "audio": out_mp3.name,
            "scenes": scenes,
        }
        print(f"[Audio PT-BR] {slug}: {total:.2f}s pronto!")

        # Renderiza as 4 cenas da parte em paralelo (4 nucleos)
        tasks = []
        video_clips = []
        for idx, sc in enumerate(scenes):
            cid = sc["id"]
            dur = float(sc["scene_dur"])
            img_png = IMG_DIR / f"{cid}.png"
            out_mp4 = cenas_dir / f"{cid}.mp4"
            tasks.append((cid, str(img_png), str(out_mp4), dur, p_idx * 4 + idx))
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
        print(f"[Anim Viva] Renderizando 4 cenas de {slug} em paralelo (folhas + coruja + esquilos)...")
        with ProcessPoolExecutor(max_workers=4) as ex:
            list(ex.map(_render_scene_worker, tasks))

        out_ass = BASE_DIR / "exportação" / f"{slug}.ass"
        print(f"[Legendas] Gerando legendas amplas e alinhadas em {out_ass.name}...")
        gerar_legendas_alinhadas(scenes, out_ass)

        proj = {
            "version": 1,
            "meta": {
                "name": slug,
                "formato": "vertical",
                "width": 1080,
                "height": 1920,
                "fps": FPS,
                "progress_bar": False,
                "fade": False,
            },
            "tracks": {
                "video": video_clips,
                "overlays": [],
                "audio": [
                    {
                        "label": f"Narracao PT-BR Calma ({info['titulo']})",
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
    print("[OK] TODAS AS 4 PARTES ATUALIZADAS: VOZ 100% PT-BR CALMA + LEGENDAS AMPLAS + ANIMACOES VIVAS!")


if __name__ == "__main__":
    asyncio.run(main_async())
