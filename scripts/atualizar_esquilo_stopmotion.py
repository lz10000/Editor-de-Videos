"""
Atualiza a serie "A Historia do Esquilo Nozinho" (Partes 1 a 4):
1) Voz 100% PT-BR natural e calorosa (skill voz-natural-ptbr: zero pitch-shift,
   pausas organicas de respiracao e equalizacao quente de estudio — sem som robotico
   e sem sotaque de Portugal).
2) Animacao de Recorte de Papel em Stop-Motion (estilo teatro de papel infantil):
   - Isola o personagem principal (esquilo) com rembg (isnet-general-use)
   - Reconstroi o fundo atras do personagem com OpenCV inpainting (zero fantasma)
   - Cria borda branca/creme de papel recortado a mao + sombra projetada realista na pagina
   - Anima em stop-motion cadenciado (6 FPS sobre video 24 FPS): pulinhos, inclinacao
     brincalhona em torno dos pes e balanco como uma crianca mexendo um bonequinho de papel!
   - Mantem as folhas de outono caindo, a coruja piscando os olhos, fumaca e lanterna!
3) Legendas amplas, limpas e alinhadas ao texto oficial em PT-BR (.ass).
4) Atualiza projetos/esquilo_nozinho_parte1..4.edproj.json e renderiza os 4 MP4s finais.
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

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from rembg import new_session, remove

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from scripts.voz_natural_ptbr import gerar_narracao_natural_ptbr, probe_duration  # noqa: E402

ASSETS_DIR = BASE_DIR / "projetos" / "assets"
IMG_DIR = ASSETS_DIR / "img_esquilo_nozinho"
CUTOUTS_DIR = ASSETS_DIR / "cutouts_esquilo_nozinho"
TIMINGS_FILE = ASSETS_DIR / "esquilo_nozinho_timings.json"
RENDER_PROJ_SCRIPT = BASE_DIR / "scripts" / "renderizar_projeto.py"

FPS = 24
STEP_FPS = 6  # Cadencia classica de stop-motion infantil com recorte de papel!
W, H = 1080, 1920
WW, WH = 540, 960  # Resolucao de trabalho otimizada (~2x mais rapido) com upscale Lanczos 1080x1920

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

# Configuracao de recortes de papel (cutouts) com caixas FOLGADAS para preservar 100% bracos/pernas/cauda
SCENE_CFG: dict[str, dict[str, Any]] = {
    "p1_c1": {
        "cutouts": [{"box": (0.11, 0.14, 0.68, 0.50), "style": "gentle_play"}],
        "leaves": 26,
    },
    "p1_c2": {
        "cutouts": [{"box": (0.09, 0.52, 0.69, 0.96), "style": "raft_bob"}],
        "leaves": 26,
    },
    "p1_c3": {
        "owl_eyes": [(0.415, 0.457, 0.025, 0.015), (0.482, 0.460, 0.022, 0.015)],
        # UMA UNICA caixa bem larga agrupando TODOS os 3 esquilos juntos (zero corte vertical entre eles!)
        "cutouts": [
            {"box": (0.26, 0.54, 1.00, 0.88), "style": "bow_play"},
        ],
        "lantern": (0.295, 0.415),
        "leaves": 24,
    },
    "p1_c4": {
        # Nozinho pulando + os 2 esquilinhos no tronco agrupados em uma unica caixa folgada a direita
        "cutouts": [
            {"box": (0.00, 0.46, 0.64, 0.86), "style": "happy_hop"},
            {"box": (0.70, 0.30, 1.00, 0.64), "style": "peek_play"},
        ],
        "leaves": 26,
    },
    "p2_c1": {
        "owl_eyes": [(0.372, 0.397, 0.032, 0.020), (0.476, 0.408, 0.026, 0.019)],
        "cutouts": [{"box": (0.40, 0.41, 0.98, 0.72), "style": "happy_hop"}],
        "lantern": (0.645, 0.325),
        "leaves": 24,
    },
    "p2_c2": {
        "cutouts": [{"box": (0.43, 0.52, 0.99, 0.92), "style": "peek_play"}],
        "smoke": (0.51, 0.13),
        "leaves": 24,
    },
    "p2_c3": {
        "cutouts": [{"box": (0.08, 0.31, 0.66, 0.71), "style": "gentle_play"}],
        "leaves": 26,
    },
    "p2_c4": {
        "cutouts": [{"box": (0.22, 0.56, 0.76, 0.86), "style": "happy_hop"}],
        "leaves": 24,
    },
    "p3_c1": {
        "owl_eyes": [(0.535, 0.379, 0.024, 0.018), (0.610, 0.376, 0.026, 0.019)],
        "cutouts": [{"box": (0.33, 0.67, 0.76, 0.95), "style": "happy_hop"}],
        "leaves": 26,
    },
    "p3_c2": {
        "owl_eyes": [(0.298, 0.460, 0.024, 0.017), (0.367, 0.461, 0.020, 0.016)],
        "cutouts": [{"box": (0.61, 0.66, 0.99, 0.91), "style": "happy_hop"}],
        "lantern": (0.508, 0.435),
        "leaves": 24,
    },
    "p3_c3": {
        "owl_eyes": [(0.745, 0.278, 0.020, 0.014), (0.799, 0.278, 0.020, 0.014)],
        "cutouts": [{"box": (0.02, 0.38, 0.53, 0.73), "style": "gentle_play"}],
        "leaves": 26,
    },
    "p3_c4": {
        "owl_eyes": [(0.448, 0.376, 0.028, 0.019), (0.544, 0.379, 0.025, 0.018)],
        "cutouts": [{"box": (0.57, 0.67, 0.97, 0.91), "style": "happy_hop"}],
        "leaves": 26,
    },
    "p4_c1": {
        "owl_eyes": [(0.309, 0.422, 0.023, 0.016), (0.378, 0.420, 0.021, 0.016)],
        "cutouts": [{"box": (0.36, 0.41, 0.99, 0.84), "style": "happy_hop"}],
        "leaves": 28,
    },
    "p4_c2": {
        "cutouts": [{"box": (0.43, 0.53, 0.90, 0.77), "style": "gentle_play"}],
        "leaves": 22,
    },
    "p4_c3": {
        "owl_eyes": [(0.128, 0.593, 0.028, 0.020)],
        "cutouts": [{"box": (0.14, 0.25, 0.55, 0.41), "style": "happy_hop"}],
        "leaves": 22,
    },
    "p4_c4": {
        "cutouts": [{"box": (0.18, 0.18, 0.77, 0.57), "style": "happy_hop"}],
        "leaves": 28,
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


def load_cover_720(img_png: Path) -> Image.Image:
    src_im = Image.open(img_png).convert("RGB")
    sw, sh = src_im.size
    scale = max(WW / sw, WH / sh)
    nw, nh = int(round(sw * scale)), int(round(sh * scale))
    src_im = src_im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - WW) // 2
    top = (nh - WH) // 2
    return src_im.crop((left, top, left + WW, top + WH))


def prepare_paper_cutouts_for_scene(cid: str, img_png: Path, session) -> dict[str, Any]:
    """
    Usa rembg para isolar o(s) esquilo(s) da cena, limpa a mascara, reconstroi o fundo
    com OpenCV inpainting e gera a versao 'recorte de papel' (borda creme + sombra suave).
    Salva em cache em projetos/assets/cutouts_esquilo_nozinho/ para reutilizacao rapida.
    """
    CUTOUTS_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = CUTOUTS_DIR / f"{cid}_meta.json"
    bg_path = CUTOUTS_DIR / f"{cid}_bg.png"

    if meta_path.exists() and bg_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))

    base_im = load_cover_720(img_png)
    bg_bgr = cv2.cvtColor(np.asarray(base_im), cv2.COLOR_RGB2BGR)
    full_inpaint_mask = np.zeros((WH, WW), dtype=np.uint8)

    cfg = SCENE_CFG.get(cid, {})
    cutouts_meta = []

    for idx, cdef in enumerate(cfg.get("cutouts", [])):
        bx0, by0, bx1, by1 = cdef["box"]
        x0 = max(0, int(bx0 * WW))
        y0 = max(0, int(by0 * WH))
        x1 = min(WW, int(bx1 * WW))
        y1 = min(WH, int(by1 * WH))

        # VALIDACAO AUTOMATICA ANTI-CORTE DE BORDA:
        # Expande automaticamente a caixa se a mascara alpha (>20) encostar em qualquer borda interna!
        max_expand = 4
        clean_m = None
        cut_arr = None
        for attempt in range(max_expand + 1):
            crop_rgb = base_im.crop((x0, y0, x1, y1))
            cut_rgba = remove(crop_rgb, session=session)
            cut_arr = np.asarray(cut_rgba, dtype=np.uint8)
            alpha = cut_arr[:, :, 3]

            # Limpa mascara PRESERVANDO 100% bracos, pernas, patas e cauda (sem MORPH_OPEN destrutivo!)
            bin_m = (alpha > 52).astype(np.uint8) * 255
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            bin_m = cv2.morphologyEx(bin_m, cv2.MORPH_CLOSE, kernel, iterations=2)

            num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bin_m, connectivity=8)
            if num_labels > 1:
                areas = stats[1:, cv2.CC_STAT_AREA]
                max_area = int(areas.max())
                min_keep = max(40, int(max_area * 0.008))
                clean_m = np.zeros_like(bin_m)
                for lbl in range(1, num_labels):
                    if stats[lbl, cv2.CC_STAT_AREA] >= min_keep:
                        clean_m[labels == lbl] = 255
            else:
                clean_m = bin_m

            # Verifica se alpha > 20 encosta nas bordas internas da caixa de recorte
            touch_l = x0 > 0 and bool(np.any(clean_m[:, :3] > 20))
            touch_r = x1 < WW and bool(np.any(clean_m[:, -3:] > 20))
            touch_t = y0 > 0 and bool(np.any(clean_m[:3, :] > 20))
            touch_b = y1 < int(WH * 0.94) and bool(np.any(clean_m[-3:, :] > 20))

            if not (touch_l or touch_r or touch_t or touch_b):
                break

            sides = [s for s, flag in (("ESQ", touch_l), ("DIR", touch_r), ("TOPO", touch_t), ("BASE", touch_b)) if flag]
            print(f"  [AVISO BORDA] {cid} cut_{idx} (tentativa {attempt+1}): mascara encostou em {sides} — expandindo caixa automaticamente!", flush=True)
            step_x = int(WW * 0.07)
            step_y = int(WH * 0.05)
            if touch_l:
                x0 = max(0, x0 - step_x)
            if touch_r:
                x1 = min(WW, x1 + step_x)
            if touch_t:
                y0 = max(0, y0 - step_y)
            if touch_b:
                y1 = min(WH, y1 + step_y)

        assert clean_m is not None and cut_arr is not None

        # Se a mascara ficou muito pequena (<3% da caixa), pula para evitar artefato
        if int((clean_m > 0).sum()) < int(0.03 * (x1 - x0) * (y1 - y0)):
            continue

        # Adiciona a mascara dilatada ao inpainting do fundo (tira o esquilo original do fundo!)
        dil_bg = cv2.dilate(clean_m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)), iterations=1)
        full_inpaint_mask[y0:y1, x0:x1] = np.maximum(full_inpaint_mask[y0:y1, x0:x1], dil_bg)

        # Cria versao RECORTE DE PAPEL: borda creme de papel cortado a mao (7px) + contorno sutil
        pad = 26
        ch, cw = clean_m.shape
        padded_m = np.zeros((ch + pad * 2, cw + pad * 2), dtype=np.uint8)
        padded_m[pad : pad + ch, pad : pad + cw] = clean_m

        paper_border_m = cv2.dilate(padded_m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)), iterations=1)
        paper_outer_m = cv2.dilate(padded_m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)), iterations=1)

        # Leve suavizacao na borda do papel
        paper_alpha = cv2.GaussianBlur(paper_border_m, (3, 3), 0)
        outer_alpha = cv2.GaussianBlur(paper_outer_m, (3, 3), 0)
        char_alpha = cv2.GaussianBlur(padded_m, (3, 3), 0)

        out_rgba = np.zeros((ch + pad * 2, cw + pad * 2, 4), dtype=np.uint8)
        # Contorno sutil de papel kraft/bege por fora
        out_rgba[:, :, 0] = 216
        out_rgba[:, :, 1] = 204
        out_rgba[:, :, 2] = 184
        out_rgba[:, :, 3] = outer_alpha

        # Borda creme de papel recortado
        p_f = (paper_alpha.astype(np.float32) / 255.0)[..., None]
        cream = np.array([252, 246, 234], dtype=np.float32)
        out_rgba[:, :, :3] = np.clip(out_rgba[:, :, :3] * (1.0 - p_f) + cream * p_f, 0, 255).astype(np.uint8)
        out_rgba[:, :, 3] = np.maximum(out_rgba[:, :, 3], paper_alpha)

        # Personagem original por cima da borda de papel
        padded_rgb = np.zeros((ch + pad * 2, cw + pad * 2, 3), dtype=np.uint8)
        padded_rgb[pad : pad + ch, pad : pad + cw] = cut_arr[:, :, :3]
        c_f = (char_alpha.astype(np.float32) / 255.0)[..., None]
        out_rgba[:, :, :3] = np.clip(out_rgba[:, :, :3] * (1.0 - c_f) + padded_rgb * c_f, 0, 255).astype(np.uint8)

        # Recorta apertado ao redor do recorte de papel (para pivot exato!)
        ys, xs = np.where(out_rgba[:, :, 3] > 20)
        ty0, ty1 = int(ys.min()), int(ys.max()) + 1
        tx0, tx1 = int(xs.min()), int(xs.max()) + 1
        tight_rgba = out_rgba[ty0:ty1, tx0:tx1]

        cut_file = CUTOUTS_DIR / f"{cid}_cut_{idx}.png"
        Image.fromarray(tight_rgba, mode="RGBA").save(cut_file)

        # Posicao exata do recorte no canvas 720x1280
        canvas_x = x0 - pad + tx0
        canvas_y = y0 - pad + ty0
        cutouts_meta.append(
            {
                "file": cut_file.name,
                "x": int(canvas_x),
                "y": int(canvas_y),
                "w": int(tx1 - tx0),
                "h": int(ty1 - ty0),
                "style": cdef["style"],
                "idx": idx,
            }
        )

    # Reconstroi o fundo com OpenCV Inpainting onde estavam os personagens
    if int((full_inpaint_mask > 0).sum()) > 0:
        inpainted = cv2.inpaint(bg_bgr, full_inpaint_mask, 9, cv2.INPAINT_TELEA)
        # Suaviza levemente apenas a area reconstruida para ficar com textura de aquarela
        blur_in = cv2.GaussianBlur(inpainted, (7, 7), 0)
        m_f = (cv2.GaussianBlur(full_inpaint_mask, (9, 9), 0).astype(np.float32) / 255.0)[..., None]
        bg_clean = np.clip(bg_bgr * (1.0 - m_f) + blur_in * m_f, 0, 255).astype(np.uint8)
    else:
        bg_clean = bg_bgr

    Image.fromarray(cv2.cvtColor(bg_clean, cv2.COLOR_BGR2RGB)).save(bg_path)
    meta = {"bg": bg_path.name, "cutouts": cutouts_meta}
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def make_leaf_sprites() -> list[Image.Image]:
    """Folhas de outono vibrantes com contorno delicado de papel/tinta para destacar bem na tela."""
    palettes = [
        ((242, 124, 34, 250), (118, 42, 12, 255)),
        ((252, 186, 38, 250), (138, 80, 14, 255)),
        ((214, 58, 34, 250), (104, 24, 14, 255)),
        ((236, 148, 42, 250), (124, 58, 16, 255)),
        ((186, 158, 46, 245), (86, 74, 18, 255)),
        ((228, 86, 36, 250), (112, 34, 14, 255)),
    ]
    sprites = []
    for fill_c, vein_c in palettes:
        sz = 112
        im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pts = [
            (56, 10),
            (72, 26), (84, 30), (74, 44), (88, 56), (72, 68), (80, 80),
            (61, 88), (56, 102), (51, 88),
            (32, 80), (40, 68), (24, 56), (38, 44), (28, 30), (40, 26),
        ]
        # Sombra leve da folha
        sh_pts = [(x + 3, y + 4) for (x, y) in pts]
        d.polygon(sh_pts, fill=(40, 24, 12, 85))
        # Folha vibrante com contorno escuro nitido
        d.polygon(pts, fill=fill_c, outline=vein_c)
        d.line([(56, 16), (56, 102)], fill=vein_c, width=3)
        d.line([(56, 36), (74, 30)], fill=vein_c, width=2)
        d.line([(56, 36), (38, 30)], fill=vein_c, width=2)
        d.line([(56, 58), (78, 54)], fill=vein_c, width=2)
        d.line([(56, 58), (34, 54)], fill=vein_c, width=2)
        d.line([(56, 76), (72, 74)], fill=vein_c, width=2)
        d.line([(56, 76), (40, 74)], fill=vein_c, width=2)
        sprites.append(im)
    return sprites


def blink_amount(t: float) -> float:
    period = 3.4
    local = t % period
    if 1.1 <= local <= 1.44:
        p = (local - 1.1) / 0.34
        return math.sin(p * math.pi) ** 1.3
    cycle = int(t // period)
    if cycle % 3 == 1 and 1.56 <= local <= 1.84:
        p = (local - 1.56) / 0.28
        return math.sin(p * math.pi) ** 1.3
    return 0.0


def apply_owl_blink(arr: np.ndarray, eyes: list[tuple[float, float, float, float]], amt: float) -> None:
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
        lid_bottom = -1.05 + 2.15 * amt
        curve = lid_bottom - 0.18 * (dx * dx)

        in_eye = ellipse <= 1.05
        covered = in_eye & (dy <= curve)
        soft = np.clip((1.05 - ellipse) * 3.5, 0.0, 1.0)
        lid_alpha = np.where(covered, soft * min(1.0, amt * 1.4), 0.0)
        lash = in_eye & (np.abs(dy - curve) < 0.16)
        lash_alpha = np.where(lash, soft * min(1.0, amt * 1.5), 0.0)

        patch = arr[y0:y1, x0:x1].astype(np.float32)
        patch = patch * (1.0 - lid_alpha[..., None]) + lid_color[None, None, :] * lid_alpha[..., None]
        patch = patch * (1.0 - lash_alpha[..., None]) + lash_color[None, None, :] * lash_alpha[..., None]
        arr[y0:y1, x0:x1] = np.clip(patch, 0, 255).astype(np.uint8)


def stopmotion_pose(step_idx: int, style: str) -> tuple[float, float, float, float]:
    """
    Retorna (angle_deg, dx_px, dy_px, scale) em cadencia stop-motion infantil (6 FPS),
    como uma crianca segurando e brincando com um recorte de papel sobre o livro!
    """
    if style == "happy_hop":
        # Sequencia de pulinhos animados e inclinacoes de papel (ciclo de 8 poses)
        poses = [
            (-5.5, -5,   0, 1.00),
            ( 0.0,  0, -14, 1.03),
            ( 6.0,  6,  -4, 1.01),
            ( 2.5,  3, -18, 1.04),
            (-4.5, -4,  -2, 1.00),
            (-7.0, -7, -12, 1.02),
            ( 4.0,  4,   0, 0.99),
            ( 7.0,  6, -15, 1.03),
        ]
    elif style == "raft_bob":
        # Balanco de barquinho de papel na agua
        poses = [
            (-4.0, -6,  0, 1.00),
            (-2.0, -3, -5, 1.01),
            ( 2.5,  2, -2, 1.00),
            ( 4.5,  6,  2, 1.00),
            ( 2.0,  3, -4, 1.01),
            (-2.5, -3,  1, 1.00),
        ]
    elif style == "bow_play":
        # Reverencia educada de bonequinho de papel
        poses = [
            ( 0.0,  0,  0, 1.00),
            (-4.5, -3,  3, 1.00),
            (-8.5, -5,  6, 0.99),
            (-4.5, -3,  2, 1.00),
            ( 2.0,  2, -5, 1.02),
            ( 4.0,  3, -2, 1.01),
        ]
    elif style == "bow_play_alt":
        poses = [
            ( 3.0,  2, -3, 1.01),
            ( 0.0,  0,  0, 1.00),
            ( 5.5,  4,  4, 0.99),
            ( 8.0,  5,  6, 0.99),
            ( 3.5,  2,  2, 1.00),
            (-2.5, -2, -5, 1.02),
        ]
    elif style == "peek_play":
        # Espiando curioso na fechadura
        poses = [
            (-3.0, -4,  0, 1.00),
            (-6.5, -9, -3, 1.02),
            (-5.0, -7,  0, 1.01),
            ( 1.5,  2, -6, 1.01),
            ( 4.5,  5, -2, 1.00),
            (-2.0, -3, -4, 1.01),
        ]
    else:  # gentle_play
        # Balanco fofo e brincalhao no galho ou toco
        poses = [
            (-4.5, -4,  0, 1.00),
            (-1.5, -1, -8, 1.02),
            ( 4.5,  4, -2, 1.01),
            ( 2.0,  2, -9, 1.02),
            (-3.0, -3,  1, 0.99),
            ( 5.0,  5, -5, 1.01),
        ]
    return poses[step_idx % len(poses)]


def make_paper_shadow(cut_im: Image.Image) -> Image.Image:
    """Cria sombra suave de papel projetada na pagina a partir do canal alpha do recorte."""
    alpha = cut_im.split()[3]
    sh = Image.new("RGBA", cut_im.size, (34, 22, 12, 0))
    sh_alpha = alpha.point(lambda p: int(p * 0.42))
    sh.putalpha(sh_alpha)
    return sh.filter(ImageFilter.GaussianBlur(5))


def render_stopmotion_scene(cid: str, dur: float, motion_idx: int) -> None:
    """
    Renderiza cena 1080x1920 @ 24fps:
    - Fundo limpo reconstruido (com leve respiracao de camera)
    - Coruja piscando os olhos suavemente
    - Personagem isolado em RECORTE DE PAPEL mexendo em STOP-MOTION (6 FPS)
    - Folhas de outono caindo + brilho de lanterna / fumaca
    """
    refresh_path()
    ffmpeg = shutil.which("ffmpeg")
    cfg = SCENE_CFG.get(cid, {"leaves": 15})
    meta = json.loads((CUTOUTS_DIR / f"{cid}_meta.json").read_text(encoding="utf-8"))

    bg_im = Image.open(CUTOUTS_DIR / meta["bg"]).convert("RGB")
    bg_arr = np.asarray(bg_im, dtype=np.uint8)

    cutout_objs = []
    for cm in meta.get("cutouts", []):
        cim = Image.open(CUTOUTS_DIR / cm["file"]).convert("RGBA")
        cutout_objs.append(
            {
                "img": cim,
                "shadow": make_paper_shadow(cim),
                "x": cm["x"],
                "y": cm["y"],
                "w": cm["w"],
                "h": cm["h"],
                "style": cm["style"],
            }
        )

    owl_eyes = cfg.get("owl_eyes", [])
    lantern = cfg.get("lantern")
    smoke = cfg.get("smoke")
    n_leaves = int(cfg.get("leaves", 15))
    leaf_sprites = make_leaf_sprites()

    rng = random.Random(2000 + motion_idx * 41)
    leaves = [
        {
            "sprite": rng.randrange(len(leaf_sprites)),
            "x0": rng.uniform(-25, WW + 25),
            "y0": rng.uniform(-WH, WH),
            "vy": rng.uniform(55.0, 115.0),
            "sway_amp": rng.uniform(24.0, 58.0),
            "sway_freq": rng.uniform(0.65, 1.35),
            "phase": rng.uniform(0, 2 * math.pi),
            "rot0": rng.uniform(0, 360),
            "vrot": rng.uniform(-65.0, 65.0),
            "scale": rng.uniform(0.42, 0.86),
        }
        for _ in range(n_leaves)
    ]

    smoke_puffs = [(i / 9.0, rng.uniform(-12, 12), rng.uniform(0.8, 1.3)) for i in range(9)] if smoke else []

    out_mp4 = ASSETS_DIR / f"cenas_esquilo_nozinho_parte{cid[1]}" / f"{cid}.mp4"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    total_frames = max(24, int(round(dur * FPS)))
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

    # Cache das poses rotacionadas por (cutout_idx, step_pose_idx) para ficar SUPER rapido!
    pose_cache: dict[tuple[int, int], tuple[Image.Image, Image.Image, int, int]] = {}

    try:
        for f_idx in range(total_frames):
            t = f_idx / float(FPS)
            p = f_idx / float(max(1, total_frames - 1))

            # 1. Camera muito suave sobre a pagina do livro (Ken Burns sutil)
            mode = motion_idx % 4
            if mode == 0:
                zoom = 1.015 + 0.045 * p
                pan_x = 6.0 * math.sin(t * 0.4)
                pan_y = 8.0 * (1.0 - p) - 6.0 * p
            elif mode == 1:
                zoom = 1.045 + 0.01 * math.sin(t * 0.6)
                pan_x = -12.0 * (1.0 - p) + 12.0 * p
                pan_y = 5.0 * math.sin(t * 0.45)
            elif mode == 2:
                zoom = 1.06 - 0.045 * p
                pan_x = -6.0 * math.sin(t * 0.4)
                pan_y = -8.0 * (1.0 - p) + 8.0 * p
            else:
                zoom = 1.02 + 0.04 * p
                pan_x = 11.0 * (1.0 - p) - 11.0 * p
                pan_y = -5.0 * math.sin(t * 0.45)

            # Aplica zoom/pan rapido no fundo via OpenCV warpAffine
            M = np.array(
                [
                    [zoom, 0.0, WW * 0.5 * (1.0 - zoom) - pan_x * zoom],
                    [0.0, zoom, WH * 0.5 * (1.0 - zoom) - pan_y * zoom],
                ],
                dtype=np.float32,
            )
            frame_arr = cv2.warpAffine(bg_arr, M, (WW, WH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

            # 2. Coruja piscando os olhos suavemente
            if owl_eyes:
                b_amt = blink_amount(t)
                if b_amt > 0.03:
                    cam_eyes = [
                        (
                            ((ex * WW - WW * 0.5 - pan_x) * zoom + WW * 0.5) / WW,
                            ((ey * WH - WH * 0.5 - pan_y) * zoom + WH * 0.5) / WH,
                            erx * zoom,
                            ery * zoom,
                        )
                        for (ex, ey, erx, ery) in owl_eyes
                    ]
                    apply_owl_blink(frame_arr, cam_eyes, b_amt)

            frame_im = Image.fromarray(frame_arr, mode="RGB")

            # 3. PERSONAGEM EM RECORTE DE PAPEL + STOP-MOTION (6 FPS!)
            step_idx = int(t * STEP_FPS)
            for c_i, co in enumerate(cutout_objs):
                ang, dx_s, dy_s, sc = stopmotion_pose(step_idx, co["style"])
                # Projeta centro/base do recorte pela transformacao da camera
                cx_orig = co["x"] + co["w"] * 0.5
                cy_orig = co["y"] + co["h"] * 0.5
                cx_cam = (cx_orig - WW * 0.5 - pan_x) * zoom + WW * 0.5 + dx_s
                cy_cam = (cy_orig - WH * 0.5 - pan_y) * zoom + WH * 0.5 + dy_s

                cache_key = (c_i, step_idx % 8)
                if cache_key not in pose_cache:
                    # Rotaciona o recorte de papel e sua sombra
                    nw = max(12, int(round(co["w"] * sc)))
                    nh = max(12, int(round(co["h"] * sc)))
                    c_scaled = co["img"].resize((nw, nh), Image.Resampling.BILINEAR)
                    s_scaled = co["shadow"].resize((nw, nh), Image.Resampling.BILINEAR)
                    c_rot = c_scaled.rotate(ang, resample=Image.Resampling.BILINEAR, expand=True)
                    s_rot = s_scaled.rotate(ang, resample=Image.Resampling.BILINEAR, expand=True)
                    pose_cache[cache_key] = (c_rot, s_rot, c_rot.width, c_rot.height)

                c_rot, s_rot, rw, rh = pose_cache[cache_key]
                # Aplica o leve zoom da camera no recorte
                zw = max(12, int(round(rw * zoom)))
                zh = max(12, int(round(rh * zoom)))
                c_draw = c_rot.resize((zw, zh), Image.Resampling.BILINEAR)
                s_draw = s_rot.resize((zw, zh), Image.Resampling.BILINEAR)

                px = int(round(cx_cam - zw * 0.5))
                py = int(round(cy_cam - zh * 0.5))
                # Sombra projetada na pagina (deslocada conforme altura do pulinho!)
                sh_off_x = int(7 + max(0, -dy_s) * 0.35)
                sh_off_y = int(10 + max(0, -dy_s) * 0.55)
                frame_im.paste(s_draw, (px + sh_off_x, py + sh_off_y), s_draw)
                # Recorte de papel por cima!
                frame_im.paste(c_draw, (px, py), c_draw)

            # 4. Lanterna e fumaca
            if lantern or smoke:
                ov = Image.new("RGBA", (WW, WH), (0, 0, 0, 0))
                od = ImageDraw.Draw(ov)
                if lantern:
                    lx = int(((lantern[0] * WW - WW * 0.5 - pan_x) * zoom + WW * 0.5))
                    ly = int(((lantern[1] * WH - WH * 0.5 - pan_y) * zoom + WH * 0.5))
                    flick = 0.78 + 0.22 * math.sin(t * 7.5) * math.cos(t * 3.1)
                    r1, r2 = int(52 * flick), int(26 * flick)
                    od.ellipse((lx - r1, ly - r1, lx + r1, ly + r1), fill=(255, 214, 110, int(48 * flick)))
                    od.ellipse((lx - r2, ly - r2, lx + r2, ly + r2), fill=(255, 238, 165, int(72 * flick)))
                if smoke:
                    sx_b = ((smoke[0] * WW - WW * 0.5 - pan_x) * zoom + WW * 0.5)
                    sy_b = ((smoke[1] * WH - WH * 0.5 - pan_y) * zoom + WH * 0.5)
                    for (p0, drift, spd) in smoke_puffs:
                        age = (p0 + t * 0.24 * spd) % 1.0
                        px_s = sx_b + drift * age + 18.0 * math.sin(age * 4.5 + t * 1.4) + 34.0 * age
                        py_s = sy_b - age * 190.0
                        rad = 12.0 + age * 34.0
                        alpha = int(math.sin(age * math.pi) * 92)
                        if alpha > 2:
                            od.ellipse((px_s - rad, py_s - rad, px_s + rad, py_s + rad), fill=(210, 224, 240, alpha))
                ov = ov.filter(ImageFilter.GaussianBlur(4))
                frame_im.paste(ov, (0, 0), ov)

            # 5. Folhas de outono caindo e girando
            for lf in leaves:
                ly = (lf["y0"] + lf["vy"] * t) % (WH + 150) - 75
                lx = lf["x0"] + lf["sway_amp"] * math.sin(t * lf["sway_freq"] + lf["phase"])
                rot = lf["rot0"] + lf["vrot"] * t + 18.0 * math.sin(t * lf["sway_freq"] + lf["phase"])
                sp = leaf_sprites[lf["sprite"]]
                nsz = max(18, int(sp.width * lf["scale"]))
                leaf_im = sp.resize((nsz, nsz), Image.Resampling.BILINEAR).rotate(rot, resample=Image.Resampling.BILINEAR, expand=True)
                frame_im.paste(leaf_im, (int(lx - leaf_im.width / 2), int(ly - leaf_im.height / 2)), leaf_im)

            proc.stdin.write(frame_im.tobytes())
    finally:
        proc.stdin.close()

    stderr_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"FFmpeg falhou em {cid}: {stderr_out[-500:]}")


def _render_worker(args: tuple[str, float, int]) -> str:
    cid, dur, motion_idx = args
    render_stopmotion_scene(cid, dur, motion_idx)
    print(f"  [OK] {cid} ({dur:.2f}s) stop-motion recorte de papel pronto!", flush=True)
    return cid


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


async def main_async() -> None:
    refresh_path()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg nao encontrado.")

    # Etapa 1: Prepara todos os 16 recortes de papel + fundos inpainted com rembg (uma unica sessao ONNX!)
    print("[rembg] Carregando modelo isnet-general-use para isolar os personagens em recorte de papel...", flush=True)
    session = new_session("isnet-general-use")
    for slug, info in PARTES.items():
        for cid, _ in info["cenas"]:
            print(f"  [rembg] Isolando personagem + reconstruindo fundo em {cid}...", flush=True)
            prepare_paper_cutouts_for_scene(cid, IMG_DIR / f"{cid}.png", session)

    # Carrega timings existentes se ja houver audio suavizado pronto (reaproveita narracao sem regerar)
    existing_meta = {}
    if TIMINGS_FILE.exists():
        try:
            existing_meta = json.loads(TIMINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            existing_meta = {}

    pause = 0.45
    all_meta = {}

    for p_idx, (slug, info) in enumerate(PARTES.items()):
        out_mp3 = ASSETS_DIR / f"{slug}_narracao.mp3"
        cenas_dir = ASSETS_DIR / f"cenas_{slug}"
        cenas_dir.mkdir(parents=True, exist_ok=True)

        if out_mp3.exists() and slug in existing_meta and existing_meta[slug].get("scenes"):
            scenes = existing_meta[slug]["scenes"]
            total = round(probe_duration(out_mp3), 3)
            print(f"[Audio] Reaproveitando narracao suavizada existente de {slug} ({total:.2f}s)!", flush=True)
        else:
            print(f"[Voz Natural PT-BR] Gerando narracao natural (skill voz-natural-ptbr) para {slug}...", flush=True)
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                scenes = []
                cursor = 0.0
                inputs = []
                fc = []
                labels = []

                for idx, (cid, texto) in enumerate(info["cenas"]):
                    mp3 = tmp / f"{cid}.mp3"
                    dur = await gerar_narracao_natural_ptbr(texto, mp3, perfil="infantil_calma")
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

                fc.append(f"{''.join(labels)}concat=n={len(info['cenas'])}:v=0:a=1[afinal]")
                cmd = [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[afinal]", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)]
                subprocess.run(cmd, check=True, capture_output=True)

            total = round(probe_duration(out_mp3), 3)
            print(f"[Voz Natural PT-BR] {slug}: {total:.2f}s pronto!", flush=True)

        all_meta[slug] = {
            "titulo": info["titulo"],
            "voice": "Voz Natural PT-BR (infantil_calma, tom suave)",
            "animation": "Paper-cutout Stop-Motion (6 FPS, membros inteiros) + Folhas Vibrantes + Coruja Piscando",
            "total_duration": total,
            "audio": out_mp3.name,
            "scenes": scenes,
        }

        # Renderiza as 4 cenas da parte em paralelo (4 nucleos)
        tasks = [(sc["id"], float(sc["scene_dur"]), p_idx * 4 + idx) for idx, sc in enumerate(scenes)]
        video_clips = [
            {
                "folder": "projetos",
                "video": f"assets/cenas_{slug}/{sc['id']}.mp4",
                "duration": float(sc["scene_dur"]),
                "start": 0.0,
                "end": float(sc["scene_dur"]),
                "speed": 1.0,
                "volume": 0.0,
                "keyframes": [],
            }
            for sc in scenes
        ]
        print(f"[Stop-Motion] Renderizando 4 cenas de {slug} em paralelo (recorte de papel + folhas + coruja)...", flush=True)
        with ProcessPoolExecutor(max_workers=4) as ex:
            list(ex.map(_render_worker, tasks))

        out_ass = BASE_DIR / "exportação" / f"{slug}.ass"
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
                        "label": f"Voz Natural PT-BR ({info['titulo']})",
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

        print(f"[Projeto] Exportando exportacao/{slug}.mp4 ...", flush=True)
        subprocess.run([sys.executable, str(RENDER_PROJ_SCRIPT), str(proj_path)], check=True)

    TIMINGS_FILE.write_text(json.dumps(all_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[OK] TODAS AS 4 PARTES PRONTAS: VOZ NATURAL PT-BR + STOP-MOTION RECORTE DE PAPEL!", flush=True)


if __name__ == "__main__":
    asyncio.run(main_async())
