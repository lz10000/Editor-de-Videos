"""
Utilitario 3D do Editor de Videos Studio.

Subcomandos:
1) `cadquery`: executa um script CadQuery no ambiente isolado `.venv-3d` e exporta
   arquivos STEP/STL em `projetos/assets/modelos_3d/`.
2) `blender`: chama o Blender CLI em modo headless (`blender --background --python ...`)
   para renderizar uma cena 3D em MP4 na resolucao do projeto em `projetos/assets/cenas_<slug>/`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODELOS_DIR = BASE_DIR / "projetos" / "assets" / "modelos_3d"
VENV_3D_PYTHON = BASE_DIR / ".venv-3d" / "Scripts" / "python.exe"


def find_blender() -> str:
    found = shutil.which("blender")
    if found:
        return found
    bf = Path("C:/Program Files/Blender Foundation")
    if bf.exists():
        cands = sorted(bf.glob("Blender*/blender.exe"), reverse=True)
        if cands:
            return str(cands[0])
    raise RuntimeError(
        "Blender CLI nao encontrado. Instale em https://www.blender.org/download/ ou adicione ao PATH."
    )


def find_cadquery_python() -> str:
    if VENV_3D_PYTHON.exists():
        return str(VENV_3D_PYTHON)
    return sys.executable


def cmd_cadquery(args: argparse.Namespace) -> None:
    script = Path(args.script).resolve()
    if not script.exists():
        raise FileNotFoundError(f"Script CadQuery nao encontrado: {script}")

    out_dir = Path(args.saida_dir).resolve() if args.saida_dir else MODELOS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    py_bin = find_cadquery_python()
    env = os.environ.copy()
    env["CADQUERY_OUT_DIR"] = str(out_dir)

    cmd = [py_bin, str(script)]
    if args.extra:
        cmd.extend(args.extra)

    print(f"[CadQuery] Executando {script.name} (saida: {out_dir})...")
    proc = subprocess.run(cmd, cwd=str(BASE_DIR), env=env)
    if proc.returncode != 0:
        raise RuntimeError(f"CadQuery falhou com codigo {proc.returncode}")
    print(f"[CadQuery] Concluido. Modelos disponiveis em: {out_dir}")


def cmd_blender(args: argparse.Namespace) -> None:
    blender = find_blender()
    script = Path(args.script).resolve()
    if not script.exists():
        raise FileNotFoundError(f"Script Blender nao encontrado: {script}")

    cenas_dir = BASE_DIR / "projetos" / "assets" / f"cenas_{args.slug}"
    cenas_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = cenas_dir / f"{args.cena.removesuffix('.mp4')}.mp4"

    cmd = [blender, "--background"]
    if args.blend:
        blend_path = Path(args.blend).resolve()
        if not blend_path.exists():
            raise FileNotFoundError(f"Arquivo .blend nao encontrado: {blend_path}")
        cmd.append(str(blend_path))

    cmd.extend(
        [
            "--python",
            str(script),
            "--",
            "--output",
            str(out_mp4),
            "--width",
            str(args.width),
            "--height",
            str(args.height),
            "--fps",
            str(args.fps),
        ]
    )
    if args.extra:
        cmd.extend(args.extra)

    print(f"[Blender] Render headless ({args.width}x{args.height} @ {args.fps}fps) -> {out_mp4}")
    proc = subprocess.run(cmd, cwd=str(BASE_DIR))
    if proc.returncode != 0:
        raise RuntimeError(f"Blender falhou com codigo {proc.returncode}")
    print(f"[Blender] Render concluido: {out_mp4}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Utilitario 3D (CadQuery + Blender headless) para o Editor Studio.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cq = sub.add_parser("cadquery", help="Executa script CadQuery e exporta STEP/STL em projetos/assets/modelos_3d/.")
    p_cq.add_argument("script", help="Caminho do script .py CadQuery.")
    p_cq.add_argument("--saida-dir", help="Pasta de saida (padrao: projetos/assets/modelos_3d/).")
    p_cq.add_argument("extra", nargs=argparse.REMAINDER, help="Argumentos extras repassados ao script.")
    p_cq.set_defaults(func=cmd_cadquery)

    p_bl = sub.add_parser("blender", help="Renderiza cena 3D em MP4 usando Blender em modo headless.")
    p_bl.add_argument("script", help="Caminho do script Python do Blender.")
    p_bl.add_argument("--slug", required=True, help="Slug do projeto (salva em projetos/assets/cenas_<slug>/).")
    p_bl.add_argument("--cena", required=True, help="Nome do arquivo MP4 da cena (ex: cena03_modelo3d).")
    p_bl.add_argument("--blend", help="Arquivo .blend opcional de base.")
    p_bl.add_argument("--width", type=int, default=1080)
    p_bl.add_argument("--height", type=int, default=1920)
    p_bl.add_argument("--fps", type=int, default=30)
    p_bl.add_argument("extra", nargs=argparse.REMAINDER, help="Argumentos extras repassados apos '--'.")
    p_bl.set_defaults(func=cmd_blender)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
