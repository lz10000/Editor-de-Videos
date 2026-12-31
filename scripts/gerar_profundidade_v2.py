"""
Gera mapas de profundidade 2.5D usando Depth-Anything-V2-Small (24.8M, Apache-2.0)
dentro do ambiente isolado .venv-depth (CPU PyTorch, sem afetar o .venv principal).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

BASE_DIR = Path(__file__).resolve().parent.parent
DAV2_DIR = BASE_DIR / "Depth-Anything-V2"
sys.path.insert(0, str(DAV2_DIR))

from depth_anything_v2.dpt import DepthAnythingV2  # noqa: E402

IMG_DIR = BASE_DIR / "projetos" / "assets" / "img_esquilo_nozinho"
DEPTH_DIR = BASE_DIR / "projetos" / "assets" / "depth_esquilo_nozinho"
CKPT_PATH = DAV2_DIR / "checkpoints" / "depth_anything_v2_vits.pth"


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera mapas de profundidade 2.5D (Depth-Anything-V2 Small).")
    parser.add_argument("--cenas", nargs="*", help="IDs especificos (ex: p1_c2 p1_c4). Vazio = todas as 16.")
    args = parser.parse_args()

    if not CKPT_PATH.exists():
        raise FileNotFoundError(f"Checkpoint nao encontrado: {CKPT_PATH}")

    DEPTH_DIR.mkdir(parents=True, exist_ok=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[Depth-Anything-V2 Small] Carregando modelo em {device}...", flush=True)

    model = DepthAnythingV2(encoder="vits", features=64, out_channels=[48, 96, 192, 384])
    model.load_state_dict(torch.load(str(CKPT_PATH), map_location="cpu", weights_only=True))
    model = model.to(device).eval()

    if args.cenas:
        targets = [IMG_DIR / f"{cid}.png" for cid in args.cenas]
    else:
        targets = sorted(IMG_DIR.glob("p*_c*.png"))

    for img_path in targets:
        if not img_path.exists():
            print(f"  [Aviso] Nao encontrado: {img_path}", flush=True)
            continue
        out_path = DEPTH_DIR / f"{img_path.stem}_depth.png"
        bgr = cv2.imread(str(img_path))
        with torch.no_grad():
            depth = model.infer_image(bgr, input_size=518)
        # Normaliza 0..255 (255 = mais perto da camera, 0 = mais distante)
        d_min, d_max = float(depth.min()), float(depth.max())
        norm = (depth - d_min) / max(1e-6, d_max - d_min)
        depth_u8 = np.clip(norm * 255.0, 0, 255).astype(np.uint8)
        # Suavizacao leve para parallax 2.5D sem degraus bruscos
        depth_u8 = cv2.GaussianBlur(depth_u8, (9, 9), 0)
        cv2.imwrite(str(out_path), depth_u8)
        print(f"  [OK] Mapa de profundidade salvo: {out_path.name}", flush=True)


if __name__ == "__main__":
    main()
