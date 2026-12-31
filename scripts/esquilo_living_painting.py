"""
Motor v2 "Living Painting + Stop-Motion Organico" para A Historia do Esquilo Nozinho:
1) Mapas de profundidade 2.5D gerados pelo Depth-Anything-V2-Small (.venv-depth)
   para parallax 2.5D calmo (fundo se move menos, frente se move mais).
2) Micro-ondulacao organica de aquarela/pincel via cv2.remap (1-2 px suave)
   dando sensacao de pintura viva respirando.
3) Ondulacao senoidal suave na regiao de agua/rio nas cenas com lago/jangadas.
4) Destaque de TODOS os esquilos principais em stop-motion (7 FPS) usando rembg
   (birefnet-general) em alta resolucao SEM cortes em linha reta, com borda creme
   fina e organica (suavizada + sombra leve) integrada a aquarela.
5) Coruja piscando + folhas de outono em 2 planos (fundo e frente, sem folhas
   gigantes cobrindo o rosto dos esquilos).
6) Modo --teste: gera apenas 2 clipes curtos (~8s cada) de p1_c4 e p1_c2 em
   renders_teste/ com audio natural -17 LUFS para aprovacao antes do render total.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from rembg import new_session, remove

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "projetos" / "assets"
IMG_DIR = ASSETS_DIR / "img_esquilo_nozinho"
DEPTH_DIR = ASSETS_DIR / "depth_esquilo_nozinho"
CUTOUTS_V2_DIR = ASSETS_DIR / "cutouts_v2_esquilo"
TEST_DIR = BASE_DIR / "renders_teste"

W, H = 1080, 1920
WW, WH = 720, 1280
FPS = 24
STEP_FPS = 7  # Stop-motion leve e organico (6-8 FPS)

# Configuracao rica por cena: TODOS os esquilos principais (com caixas super folgadas de busca,
# nunca cortando em linha reta), olhos da coruja, regiao de agua/rio, lanterna, fumaca e zonas de rosto
# (para folhas do plano frontal evitarem cobrir rostos!)
SCENE_V2: dict[str, dict[str, Any]] = {
    "p1_c1": {
        "characters": [
            {"id": "nozinho", "region": (0.04, 0.08, 0.78, 0.56), "anchor": (0.44, 0.34), "style": "gentle_play"},
        ],
        "water": (0.64, 0.84),
        "face_zones": [(0.48, 0.27, 0.14)],
    },
    "p1_c2": {
        # TODOS os esquilos principais nas jangadas (sem deixar so 1 destacado!)
        "characters": [
            {"id": "nozinho_frente", "region": (0.02, 0.46, 0.76, 0.99), "anchor": (0.44, 0.74), "style": "raft_bob"},
            {"id": "esquilo_dir", "region": (0.46, 0.42, 0.99, 0.82), "anchor": (0.74, 0.62), "style": "raft_bob_alt"},
            {"id": "esquilo_esq", "region": (0.00, 0.38, 0.36, 0.72), "anchor": (0.14, 0.55), "style": "raft_bob_alt"},
            {"id": "esquilo_meio", "region": (0.24, 0.36, 0.64, 0.64), "anchor": (0.45, 0.50), "style": "raft_bob"},
            {"id": "esquilo_dir_fundo", "region": (0.62, 0.36, 0.99, 0.62), "anchor": (0.81, 0.49), "style": "raft_bob_alt"},
        ],
        "water": (0.33, 0.99),
        "face_zones": [(0.51, 0.66, 0.11), (0.77, 0.56, 0.09), (0.16, 0.52, 0.08)],
    },
    "p1_c3": {
        "owl_eyes": [(0.415, 0.457, 0.025, 0.015), (0.482, 0.460, 0.022, 0.015)],
        "characters": [
            {"id": "sq_esq", "region": (0.26, 0.56, 0.68, 0.88), "anchor": (0.49, 0.74), "style": "bow_play"},
            {"id": "sq_meio", "region": (0.50, 0.52, 0.88, 0.80), "anchor": (0.68, 0.66), "style": "bow_play_alt"},
            {"id": "sq_dir", "region": (0.62, 0.54, 1.00, 0.86), "anchor": (0.84, 0.71), "style": "bow_play"},
        ],
        "lantern": (0.295, 0.415),
        "face_zones": [(0.45, 0.46, 0.11), (0.54, 0.72, 0.09), (0.76, 0.70, 0.10)],
    },
    "p1_c4": {
        # Nozinho pulando + os 2 esquilinhos espiando no tronco a direita!
        "characters": [
            {"id": "nozinho_pulo", "region": (0.00, 0.44, 0.66, 0.86), "anchor": (0.32, 0.66), "style": "happy_hop"},
            {"id": "esquilos_tronco", "region": (0.70, 0.30, 1.00, 0.62), "anchor": (0.86, 0.47), "style": "peek_play"},
        ],
        "face_zones": [(0.36, 0.60, 0.11), (0.50, 0.40, 0.12), (0.85, 0.45, 0.09)],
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


def load_cover_rgb(img_png: Path, tw: int = WW, th: int = WH) -> Image.Image:
    src = Image.open(img_png).convert("RGB")
    sw, sh = src.size
    sc = max(tw / sw, th / sh)
    nw, nh = int(round(sw * sc)), int(round(sh * sc))
    src = src.resize((nw, nh), Image.Resampling.LANCZOS)
    l = (nw - tw) // 2
    t = (nh - th) // 2
    return src.crop((l, t, l + tw, t + th))


def load_cover_gray(img_png: Path, tw: int = WW, th: int = WH) -> np.ndarray:
    src = Image.open(img_png).convert("L")
    sw, sh = src.size
    sc = max(tw / sw, th / sh)
    nw, nh = int(round(sw * sc)), int(round(sh * sc))
    src = src.resize((nw, nh), Image.Resampling.BILINEAR)
    l = (nw - tw) // 2
    t = (nh - th) // 2
    return np.asarray(src.crop((l, t, l + tw, t + th)), dtype=np.float32) / 255.0


def _pick_component_for_anchor(mask_u8: np.ndarray, ax: int, ay: int) -> np.ndarray:
    """Seleciona o componente conectado que contem (ou e mais proximo de) (ax, ay), mantendo membros proximos."""
    num, labels, stats, centroids = cv2.connectedComponentsWithStats(mask_u8, connectivity=8)
    if num <= 1:
        return mask_u8

    h, w = mask_u8.shape
    ax_c = max(0, min(w - 1, ax))
    ay_c = max(0, min(h - 1, ay))

    chosen = int(labels[ay_c, ax_c])
    if chosen == 0:
        # Procura o componente significativo mais proximo do ponto ancora
        best_d = 1e18
        for lbl in range(1, num):
            area = int(stats[lbl, cv2.CC_STAT_AREA])
            if area < 180:
                continue
            cx, cy = centroids[lbl]
            d = (cx - ax_c) ** 2 + (cy - ay_c) ** 2
            if d < best_d:
                best_d = d
                chosen = lbl

    if chosen == 0:
        return np.zeros_like(mask_u8)

    # Mantem o componente escolhido + qualquer membro muito proximo (<= 18px) sem pegar outros personagens distantes
    main_m = np.where(labels == chosen, 255, 0).astype(np.uint8)
    dil = cv2.dilate(main_m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)), iterations=1)
    out = main_m.copy()
    main_area = int(stats[chosen, cv2.CC_STAT_AREA])
    for lbl in range(1, num):
        if lbl == chosen:
            continue
        area = int(stats[lbl, cv2.CC_STAT_AREA])
        if area < 30 or area > main_area * 0.45:
            continue
        comp = labels == lbl
        if np.any(dil[comp] > 0):
            out[comp] = 255
    return out


def prepare_scene_v2(cid: str, session, force: bool = False) -> dict[str, Any]:
    """
    Isola TODOS os esquilos principais da cena usando birefnet-general em alta resolucao,
    SEM cortes em linha reta, reconstruindo o fundo com inpainting e criando borda creme
    fina e organica (suavizada) integrada a aquarela.
    """
    CUTOUTS_V2_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = CUTOUTS_V2_DIR / f"{cid}_meta.json"
    bg_path = CUTOUTS_V2_DIR / f"{cid}_bg.png"

    if not force and meta_path.exists() and bg_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))

    base_im = load_cover_rgb(IMG_DIR / f"{cid}.png", WW, WH)
    base_rgb = np.asarray(base_im, dtype=np.uint8)
    bg_bgr = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2BGR)
    full_inpaint_mask = np.zeros((WH, WW), dtype=np.uint8)

    # Primeiro roda birefnet-general na IMAGEM INTEIRA em alta resolucao (zero corte retangular!)
    print(f"  [birefnet-general] Segmentando imagem inteira de {cid}...", flush=True)
    full_rgba = remove(base_im, session=session)
    full_alpha = np.asarray(full_rgba, dtype=np.uint8)[:, :, 3]
    full_bin = (full_alpha > 60).astype(np.uint8) * 255
    full_bin = cv2.morphologyEx(full_bin, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)

    cfg = SCENE_V2.get(cid, {})
    cutouts_meta = []

    for cdef in cfg.get("characters", []):
        ch_id = cdef["id"]
        ax = int(cdef["anchor"][0] * WW)
        ay = int(cdef["anchor"][1] * WH)
        rx0, ry0, rx1, ry1 = cdef["region"]
        x0 = max(0, int(rx0 * WW))
        y0 = max(0, int(ry0 * WH))
        x1 = min(WW, int(rx1 * WW))
        y1 = min(WH, int(ry1 * WH))

        # Tenta primeiro extrair da mascara da IMAGEM INTEIRA (100% livre de borda retangular!)
        comp_full = _pick_component_for_anchor(full_bin, ax, ay)
        comp_area = int((comp_full > 0).sum())
        reg_area = max(1, (x1 - x0) * (y1 - y0))

        # Se a mascara da imagem inteira fundiu o personagem com o fundo/arvore (>75% da regiao) ou nao pegou (<1.5%),
        # roda birefnet-general na regiao super folgada (com margem generosa para nunca cortar em linha reta!)
        if comp_area < int(0.015 * reg_area) or comp_area > int(1.35 * reg_area):
            print(f"    [birefnet-general] Refinando personagem '{ch_id}' em regiao ampla ({x1-x0}x{y1-y0})...", flush=True)
            sub_im = base_im.crop((x0, y0, x1, y1))
            sub_rgba = remove(sub_im, session=session)
            sub_alpha = np.asarray(sub_rgba, dtype=np.uint8)[:, :, 3]
            sub_bin = (sub_alpha > 55).astype(np.uint8) * 255
            sub_bin = cv2.morphologyEx(sub_bin, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)
            sub_comp = _pick_component_for_anchor(sub_bin, ax - x0, ay - y0)
            char_mask_full = np.zeros((WH, WW), dtype=np.uint8)
            char_mask_full[y0:y1, x0:x1] = sub_comp
        else:
            char_mask_full = comp_full

        if int((char_mask_full > 0).sum()) < 300:
            print(f"    [Aviso] Personagem '{ch_id}' nao detectado claramente, pulando.", flush=True)
            continue

        # Acumula mascara dilatada para inpainting limpo do fundo
        dil_bg = cv2.dilate(char_mask_full, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)), iterations=1)
        full_inpaint_mask = np.maximum(full_inpaint_mask, dil_bg)

        # Recorta apertado apenas DEPOIS da segmentacao completa (com margem de folga para borda organica)
        ys, xs = np.where(char_mask_full > 20)
        pad = 20
        ty0 = max(0, int(ys.min()) - pad)
        ty1 = min(WH, int(ys.max()) + pad + 1)
        tx0 = max(0, int(xs.min()) - pad)
        tx1 = min(WW, int(xs.max()) + pad + 1)

        m_crop = char_mask_full[ty0:ty1, tx0:tx1]
        rgb_crop = base_rgb[ty0:ty1, tx0:tx1]

        # Borda creme FINA e ORGANICA (suavizada para integrar na aquarela, sem sticker grosso!)
        halo_m = cv2.dilate(m_crop, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)), iterations=1)
        halo_alpha = cv2.GaussianBlur(halo_m, (5, 5), 0)
        char_alpha = cv2.GaussianBlur(m_crop, (3, 3), 0)

        h_c, w_c = m_crop.shape
        out_rgba = np.zeros((h_c, w_c, 4), dtype=np.uint8)

        # Halo creme aquarela suave (opacidade ~88% nas bordas)
        cream = np.array([251, 244, 230], dtype=np.float32)
        h_f = (halo_alpha.astype(np.float32) / 255.0)
        c_f = (char_alpha.astype(np.float32) / 255.0)

        out_rgb = cream[None, None, :] * (1.0 - c_f[..., None]) + rgb_crop.astype(np.float32) * c_f[..., None]
        out_a = np.maximum(c_f * 255.0, h_f * 215.0)

        out_rgba[:, :, :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
        out_rgba[:, :, 3] = np.clip(out_a, 0, 255).astype(np.uint8)

        cut_file = CUTOUTS_V2_DIR / f"{cid}_{ch_id}.png"
        Image.fromarray(out_rgba, mode="RGBA").save(cut_file)
        cutouts_meta.append(
            {
                "id": ch_id,
                "file": cut_file.name,
                "x": int(tx0),
                "y": int(ty0),
                "w": int(w_c),
                "h": int(h_c),
                "style": cdef["style"],
            }
        )

    # Reconstroi fundo onde os personagens foram isolados
    if int((full_inpaint_mask > 0).sum()) > 0:
        inpainted = cv2.inpaint(bg_bgr, full_inpaint_mask, 9, cv2.INPAINT_TELEA)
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
    """Folhas delicadas de outono em aquarela (tamanho controlado, nunca gigantes)."""
    palettes = [
        ((232, 122, 38, 240), (124, 48, 16, 245)),
        ((244, 178, 42, 240), (144, 86, 18, 245)),
        ((202, 62, 36, 240), (108, 28, 16, 245)),
        ((224, 144, 46, 235), (126, 62, 20, 240)),
        ((176, 148, 48, 230), (92, 78, 22, 235)),
    ]
    sprites = []
    for fill_c, vein_c in palettes:
        sz = 84
        im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pts = [
            (42, 8),
            (54, 20), (63, 23), (56, 34), (66, 42), (54, 51), (60, 60),
            (46, 66), (42, 76), (38, 66),
            (24, 60), (30, 51), (18, 42), (28, 34), (21, 23), (30, 20),
        ]
        d.polygon([(x + 2, y + 3) for (x, y) in pts], fill=(38, 22, 12, 60))
        d.polygon(pts, fill=fill_c, outline=vein_c)
        d.line([(42, 12), (42, 76)], fill=vein_c, width=2)
        d.line([(42, 28), (56, 23)], fill=vein_c, width=2)
        d.line([(42, 28), (28, 23)], fill=vein_c, width=2)
        d.line([(42, 44), (58, 40)], fill=vein_c, width=2)
        d.line([(42, 44), (26, 40)], fill=vein_c, width=2)
        sprites.append(im)
    return sprites


def blink_amount(t: float) -> float:
    period = 3.2
    local = t % period
    if 1.0 <= local <= 1.34:
        p = (local - 1.0) / 0.34
        return math.sin(p * math.pi) ** 1.3
    cycle = int(t // period)
    if cycle % 3 == 1 and 1.46 <= local <= 1.74:
        p = (local - 1.46) / 0.28
        return math.sin(p * math.pi) ** 1.3
    return 0.0


def apply_owl_blink(arr: np.ndarray, eyes: list[tuple[float, float, float, float]], amt: float) -> None:
    if amt <= 0.03:
        return
    h, w, _ = arr.shape
    for (ex, ey, erx, ery) in eyes:
        cx, cy = int(ex * w), int(ey * h)
        rx, ry = max(8, int(erx * w)), max(6, int(ery * h))
        y0, y1 = max(0, cy - ry - 4), min(h, cy + ry + 4)
        x0, x1 = max(0, cx - rx - 4), min(w, cx + rx + 4)
        if y1 <= y0 or x1 <= x0:
            continue
        sy0, sy1 = max(0, cy - int(ry * 1.9)), max(1, cy - int(ry * 1.05))
        sx0, sx1 = max(0, cx - rx // 2), min(w, cx + rx // 2 + 1)
        lid_color = arr[sy0:sy1, sx0:sx1].mean(axis=(0, 1))
        lash_color = lid_color * 0.32
        yy, xx = np.mgrid[y0:y1, x0:x1]
        dx, dy = (xx - cx) / float(rx), (yy - cy) / float(ry)
        ellipse = dx * dx + dy * dy
        curve = (-1.05 + 2.15 * amt) - 0.18 * (dx * dx)
        in_eye = ellipse <= 1.05
        soft = np.clip((1.05 - ellipse) * 3.5, 0.0, 1.0)
        lid_a = np.where(in_eye & (dy <= curve), soft * min(1.0, amt * 1.4), 0.0)
        lash_a = np.where(in_eye & (np.abs(dy - curve) < 0.16), soft * min(1.0, amt * 1.5), 0.0)
        patch = arr[y0:y1, x0:x1].astype(np.float32)
        patch = patch * (1.0 - lid_a[..., None]) + lid_color[None, None, :] * lid_a[..., None]
        patch = patch * (1.0 - lash_a[..., None]) + lash_color[None, None, :] * lash_a[..., None]
        arr[y0:y1, x0:x1] = np.clip(patch, 0, 255).astype(np.uint8)


def stopmotion_pose(step_idx: int, style: str) -> tuple[float, float, float, float]:
    """Poses sutis e encantadoras de stop-motion (7 FPS) sem exagero."""
    if style == "happy_hop":
        poses = [
            (-4.2, -3,   0, 1.00),
            ( 0.0,  0, -11, 1.02),
            ( 4.8,  4,  -3, 1.01),
            ( 2.0,  2, -14, 1.03),
            (-3.8, -3,  -1, 1.00),
            (-5.2, -5, -10, 1.02),
            ( 3.2,  3,   0, 0.99),
            ( 5.0,  4, -12, 1.02),
        ]
    elif style == "raft_bob":
        poses = [
            (-3.2, -5,  0, 1.00),
            (-1.5, -2, -4, 1.01),
            ( 2.0,  2, -1, 1.00),
            ( 3.5,  5,  2, 1.00),
            ( 1.5,  2, -3, 1.01),
            (-2.0, -3,  1, 1.00),
        ]
    elif style == "raft_bob_alt":
        poses = [
            ( 2.5,  3, -2, 1.00),
            ( 3.5,  5,  1, 1.00),
            ( 1.0,  2, -3, 1.01),
            (-2.5, -3,  0, 1.00),
            (-3.2, -5, -2, 1.00),
            (-1.0, -1,  2, 1.00),
        ]
    elif style == "peek_play":
        poses = [
            (-2.5, -2,  0, 1.00),
            (-4.5, -4, -3, 1.01),
            (-2.0, -2,  0, 1.00),
            ( 2.0,  2, -4, 1.01),
            ( 3.5,  3, -1, 1.00),
            ( 0.0,  0, -2, 1.00),
        ]
    else:
        poses = [
            (-3.5, -3,  0, 1.00),
            (-1.0, -1, -6, 1.01),
            ( 3.5,  3, -1, 1.01),
            ( 1.5,  1, -7, 1.02),
            (-2.5, -2,  1, 0.99),
            ( 4.0,  3, -4, 1.01),
        ]
    return poses[step_idx % len(poses)]


def make_soft_shadow(cut_im: Image.Image) -> Image.Image:
    alpha = cut_im.split()[3]
    sh = Image.new("RGBA", cut_im.size, (34, 22, 14, 0))
    sh.putalpha(alpha.point(lambda p: int(p * 0.28)))
    return sh.filter(ImageFilter.GaussianBlur(6))


def render_living_painting_scene(cid: str, out_mp4: Path, dur: float, motion_idx: int, audio_mp3: Path | None = None) -> None:
    """
    Renderiza cena 1080x1920 @ 24fps com:
    - Parallax 2.5D calmo usando mapa de profundidade do Depth-Anything-V2
    - Micro-ondulacao organica de aquarela/pincel (1-2 px via cv2.remap)
    - Ondulacao senoidal suave na regiao de agua/rio
    - Folhas de outono em 2 planos (fundo atras dos personagens + frente evitando rostos)
    - Todos os esquilos principais em stop-motion (7 FPS) com borda creme fina organica
    - Coruja piscando
    """
    refresh_path()
    ffmpeg = shutil.which("ffmpeg")
    cfg = SCENE_V2.get(cid, {})
    meta = json.loads((CUTOUTS_V2_DIR / f"{cid}_meta.json").read_text(encoding="utf-8"))

    bg_arr = np.asarray(Image.open(CUTOUTS_V2_DIR / meta["bg"]).convert("RGB"), dtype=np.uint8)
    depth_path = DEPTH_DIR / f"{cid}_depth.png"
    if depth_path.exists():
        depth = load_cover_gray(depth_path, WW, WH)
    else:
        depth = np.linspace(0.2, 0.9, WH, dtype=np.float32)[:, None] * np.ones((1, WW), dtype=np.float32)

    # Pre-calcula grades base para cv2.remap (parallax 2.5D + micro-ondulacao de aquarela + rio)
    yy_base, xx_base = np.mgrid[0:WH, 0:WW].astype(np.float32)
    # Ruido suave espacial de baixa frequencia para respiracao organica de pincel/aquarela
    brush_fx = np.sin(yy_base * 0.014 + xx_base * 0.008) * np.cos(xx_base * 0.011)
    brush_fy = np.cos(xx_base * 0.013 - yy_base * 0.009) * np.sin(yy_base * 0.012)

    water_mask = None
    if cfg.get("water"):
        wy0, wy1 = int(cfg["water"][0] * WH), int(cfg["water"][1] * WH)
        wm = np.zeros((WH, WW), dtype=np.float32)
        if wy1 > wy0:
            wm[wy0:wy1, :] = np.sin(np.linspace(0, math.pi, wy1 - wy0)).astype(np.float32)[:, None]
        water_mask = wm

    cutout_objs = []
    for cm in meta.get("cutouts", []):
        cim = Image.open(CUTOUTS_V2_DIR / cm["file"]).convert("RGBA")
        # Profundidade media do personagem para acompanhar o parallax 2.5D com naturalidade!
        cy_m = min(WH - 1, max(0, cm["y"] + cm["h"] // 2))
        cx_m = min(WW - 1, max(0, cm["x"] + cm["w"] // 2))
        d_val = float(depth[cy_m, cx_m])
        cutout_objs.append(
            {
                "img": cim,
                "shadow": make_soft_shadow(cim),
                "x": cm["x"],
                "y": cm["y"],
                "w": cm["w"],
                "h": cm["h"],
                "style": cm["style"],
                "depth": d_val,
            }
        )

    leaf_sprites = make_leaf_sprites()
    rng = random.Random(3000 + motion_idx * 53)

    # Plano 1 (FUNDO - atras dos personagens): folhas menores e mais suaves
    back_leaves = [
        {
            "sprite": rng.randrange(len(leaf_sprites)),
            "x0": rng.uniform(-20, WW + 20),
            "y0": rng.uniform(-WH, WH),
            "vy": rng.uniform(34.0, 62.0),
            "sway_amp": rng.uniform(18.0, 40.0),
            "sway_freq": rng.uniform(0.55, 1.05),
            "phase": rng.uniform(0, 2 * math.pi),
            "rot0": rng.uniform(0, 360),
            "vrot": rng.uniform(-45.0, 45.0),
            "scale": rng.uniform(0.24, 0.38),
        }
        for _ in range(12)
    ]

    # Plano 2 (FRENTE - na frente dos personagens): tamanho medio/delicado, evitando zonas de rosto!
    front_leaves = []
    for k in range(10):
        # Distribui mais para as laterais/topo/base para nao cobrir rostos no centro
        if k % 2 == 0:
            x0 = rng.uniform(10, WW * 0.28)
        else:
            x0 = rng.uniform(WW * 0.72, WW - 10)
        front_leaves.append(
            {
                "sprite": rng.randrange(len(leaf_sprites)),
                "x0": x0,
                "y0": rng.uniform(-WH, WH),
                "vy": rng.uniform(58.0, 95.0),
                "sway_amp": rng.uniform(20.0, 44.0),
                "sway_freq": rng.uniform(0.65, 1.25),
                "phase": rng.uniform(0, 2 * math.pi),
                "rot0": rng.uniform(0, 360),
                "vrot": rng.uniform(-60.0, 60.0),
                "scale": rng.uniform(0.36, 0.54),
            }
        )

    face_zones = cfg.get("face_zones", [])
    owl_eyes = cfg.get("owl_eyes", [])
    total_frames = max(24, int(round(dur * FPS)))
    fade_out_st = max(0.0, dur - 0.40)

    vf = (
        f"scale={W}:{H}:flags=lanczos,setsar=1,"
        f"fade=t=in:st=0:d=0.40,fade=t=out:st={fade_out_st:.2f}:d=0.40,format=yuv420p"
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
    ]
    if audio_mp3 and audio_mp3.exists():
        cmd.extend(["-i", str(audio_mp3), "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-shortest"])
    else:
        cmd.extend(["-map", "0:v:0"])

    cmd.extend(
        [
            "-vf",
            vf,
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
    )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    pose_cache: dict[tuple[int, int], tuple[Image.Image, Image.Image]] = {}

    try:
        for f_idx in range(total_frames):
            t = f_idx / float(FPS)
            p = f_idx / float(max(1, total_frames - 1))

            # 1. Parallax 2.5D calmo (Depth-Anything-V2) + micro-ondulacao organica de aquarela (1.4 px)
            par_x = 11.0 * math.sin(2.0 * math.pi * t / max(6.0, dur) + motion_idx * 0.7)
            par_y = 6.0 * math.cos(2.0 * math.pi * t / max(7.0, dur) + 0.5)
            zoom = 1.035 + 0.025 * math.sin(math.pi * p)

            # Fundo (depth=0) move pouco; frente (depth=1) move mais!
            shift_x = (depth - 0.35) * par_x + 1.5 * brush_fx * math.sin(t * 1.15)
            shift_y = (depth - 0.35) * par_y + 1.3 * brush_fy * math.cos(t * 0.95)

            if water_mask is not None:
                river_wave = 3.2 * np.sin(yy_base * 0.11 + t * 2.9) + 1.5 * np.sin(yy_base * 0.21 - t * 2.0)
                shift_x = shift_x + water_mask * river_wave.astype(np.float32)

            map_x = (xx_base - WW * 0.5) / zoom + WW * 0.5 - shift_x
            map_y = (yy_base - WH * 0.5) / zoom + WH * 0.5 - shift_y
            frame_arr = cv2.remap(
                bg_arr,
                map_x.astype(np.float32),
                map_y.astype(np.float32),
                interpolation=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT,
            )

            # 2. Coruja piscando suavemente
            if owl_eyes:
                b_amt = blink_amount(t)
                if b_amt > 0.03:
                    cam_eyes = [
                        (
                            ((ex * WW - WW * 0.5) * zoom + WW * 0.5) / WW,
                            ((ey * WH - WH * 0.5) * zoom + WH * 0.5) / WH,
                            erx * zoom,
                            ery * zoom,
                        )
                        for (ex, ey, erx, ery) in owl_eyes
                    ]
                    apply_owl_blink(frame_arr, cam_eyes, b_amt)

            frame_im = Image.fromarray(frame_arr, mode="RGB")

            # 3. Folhas PLANO FUNDO (atras dos personagens destacados)
            for lf in back_leaves:
                ly = (lf["y0"] + lf["vy"] * t) % (WH + 120) - 60
                lx = lf["x0"] + lf["sway_amp"] * math.sin(t * lf["sway_freq"] + lf["phase"])
                rot = lf["rot0"] + lf["vrot"] * t
                sp = leaf_sprites[lf["sprite"]]
                nsz = max(14, int(sp.width * lf["scale"]))
                leaf_im = sp.resize((nsz, nsz), Image.Resampling.BILINEAR).rotate(rot, resample=Image.Resampling.BILINEAR, expand=True)
                # Deixa folhas do fundo levemente mais suaves/translucidas
                frame_im.paste(leaf_im, (int(lx - leaf_im.width / 2), int(ly - leaf_im.height / 2)), leaf_im)

            # 4. TODOS os personagens destacados em stop-motion (7 FPS) acompanhando o parallax 2.5D!
            step_idx = int(t * STEP_FPS)
            for c_i, co in enumerate(cutout_objs):
                ang, dx_s, dy_s, sc = stopmotion_pose(step_idx, co["style"])
                # Parallax 2.5D aplicado ao centro do personagem conforme sua profundidade real
                c_par_x = (co["depth"] - 0.35) * par_x
                c_par_y = (co["depth"] - 0.35) * par_y

                cx_orig = co["x"] + co["w"] * 0.5
                cy_orig = co["y"] + co["h"] * 0.5
                cx_cam = (cx_orig - WW * 0.5) * zoom + WW * 0.5 + c_par_x + dx_s
                cy_cam = (cy_orig - WH * 0.5) * zoom + WH * 0.5 + c_par_y + dy_s

                ckey = (c_i, step_idx % 8)
                if ckey not in pose_cache:
                    nw = max(12, int(round(co["w"] * sc)))
                    nh = max(12, int(round(co["h"] * sc)))
                    c_rot = co["img"].resize((nw, nh), Image.Resampling.BILINEAR).rotate(ang, resample=Image.Resampling.BILINEAR, expand=True)
                    s_rot = co["shadow"].resize((nw, nh), Image.Resampling.BILINEAR).rotate(ang, resample=Image.Resampling.BILINEAR, expand=True)
                    pose_cache[ckey] = (c_rot, s_rot)

                c_rot, s_rot = pose_cache[ckey]
                zw = max(12, int(round(c_rot.width * zoom)))
                zh = max(12, int(round(c_rot.height * zoom)))
                c_draw = c_rot.resize((zw, zh), Image.Resampling.BILINEAR)
                s_draw = s_rot.resize((zw, zh), Image.Resampling.BILINEAR)

                px = int(round(cx_cam - zw * 0.5))
                py = int(round(cy_cam - zh * 0.5))
                sh_x = int(5 + max(0, -dy_s) * 0.3)
                sh_y = int(7 + max(0, -dy_s) * 0.45)
                frame_im.paste(s_draw, (px + sh_x, py + sh_y), s_draw)
                frame_im.paste(c_draw, (px, py), c_draw)

            # 5. Folhas PLANO FRENTE (evitando cobrir rostos dos esquilos/coruja!)
            for lf in front_leaves:
                ly = (lf["y0"] + lf["vy"] * t) % (WH + 120) - 60
                lx = lf["x0"] + lf["sway_amp"] * math.sin(t * lf["sway_freq"] + lf["phase"])
                # Verifica se esta muito perto de algum rosto; se sim, desvia suavemente para a borda
                nx, ny = lx / WW, ly / WH
                skip = False
                for (fx_z, fy_z, fr_z) in face_zones:
                    if (nx - fx_z) ** 2 + (ny - fy_z) ** 2 < fr_z * fr_z:
                        skip = True
                        break
                if skip:
                    continue
                rot = lf["rot0"] + lf["vrot"] * t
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Living Painting + Stop-Motion Organico (v2).")
    parser.add_argument("--teste", action="store_true", help="Gera apenas os 2 clipes curtos de teste (~8s): p1_c4 e p1_c2.")
    parser.add_argument("--forcar-recorte", action="store_true", help="Recalcula recortes birefnet-general mesmo se em cache.")
    args = parser.parse_args()

    refresh_path()
    TEST_DIR.mkdir(parents=True, exist_ok=True)

    print("[birefnet-general] Carregando sessao de segmentacao de alta precisao...", flush=True)
    session = new_session("birefnet-general")

    if args.teste:
        test_scenes = [
            ("p1_c4", TEST_DIR / "teste_p1_c4_coruja_8s.mp4", TEST_DIR / "teste_audio_thalita_10s.mp3", 8.0, 0),
            ("p1_c2", TEST_DIR / "teste_p1_c2_jangadas_8s.mp4", TEST_DIR / "teste_audio_francisca_10s.mp3", 8.0, 1),
        ]
        for cid, _, _, _, _ in test_scenes:
            prepare_scene_v2(cid, session, force=args.forcar_recorte)

        for cid, out_mp4, audio_mp3, dur, midx in test_scenes:
            print(f"[Teste v2] Renderizando {out_mp4.name} ({dur:.1f}s)...", flush=True)
            render_living_painting_scene(cid, out_mp4, dur, midx, audio_mp3=audio_mp3)
            print(f"  [OK] Pronto: {out_mp4}", flush=True)
        print("[OK] TESTE RAPIDO CONCLUIDO! Aguardando aprovacao antes do render das 4 partes.", flush=True)


if __name__ == "__main__":
    main()
