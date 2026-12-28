"""
Pipeline de producao de videos explicativos e publicitarios.

Recursos:
- Geracao de voz (narracao PT-BR) com Edge TTS
- Geracao de legendas automaticas (.srt) com Whisper ou Edge TTS
- Edicao basica, mixagem de audio, queima de legendas estilizadas e exportacao com FFmpeg
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DIR_BRUTOS = BASE_DIR / "videos brutos"
DIR_REFERENCIA = BASE_DIR / "referencia de estilo"
DIR_EXPORTACAO = BASE_DIR / "exportação"

VOZES_PT_BR = {
    "antonio": "pt-BR-AntonioNeural",
    "francisca": "pt-BR-FranciscaNeural",
    "thalita": "pt-BR-ThalitaMultilingualNeural",
    "donato": "pt-BR-DonatoNeural",
    "fabio": "pt-BR-FabioNeural",
    "giovanna": "pt-BR-GiovannaNeural",
    "humberto": "pt-BR-HumbertoNeural",
    "leila": "pt-BR-LeilaNeural",
}

ESTILOS_LEGENDA = {
    # Estilo limpo para videos explicativos (horizontal 16:9)
    "explicativo": (
        "FontName=Arial,FontSize=20,Bold=1,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H80000000,"
        "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=36"
    ),
    # Estilo chamativo para anuncios / Reels / Shorts (amarelo com borda forte)
    "publicitario": (
        "FontName=Arial,FontSize=24,Bold=1,"
        "PrimaryColour=&H0000E5FF,OutlineColour=&H00000000,BackColour=&H80000000,"
        "BorderStyle=1,Outline=3,Shadow=2,Alignment=2,MarginV=48"
    ),
}


def encontrar_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    raise RuntimeError(
        "FFmpeg nao encontrado no PATH. Reinicie o terminal ou instale com: winget install Gyan.FFmpeg"
    )


def resolver_voz(voz: str) -> str:
    return VOZES_PT_BR.get(voz.lower(), voz)


async def gerar_voz_async(
    texto: str,
    saida_audio: Path,
    voz: str = "antonio",
    velocidade: str = "+0%",
    tom: str = "+0Hz",
    saida_srt: Path | None = None,
) -> None:
    import edge_tts

    nome_voz = resolver_voz(voz)
    communicate = edge_tts.Communicate(
        text=texto,
        voice=nome_voz,
        rate=velocidade,
        pitch=tom,
    )

    submaker = edge_tts.SubMaker() if saida_srt else None
    saida_audio.parent.mkdir(parents=True, exist_ok=True)

    with open(saida_audio, "wb") as f_audio:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f_audio.write(chunk["data"])
            elif submaker and chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)

    if submaker and saida_srt:
        saida_srt.parent.mkdir(parents=True, exist_ok=True)
        saida_srt.write_text(submaker.get_srt(), encoding="utf-8")


def formatar_tempo_srt(segundos: float) -> str:
    ms_total = max(0, int(round(segundos * 1000)))
    horas = ms_total // 3_600_000
    minutos = (ms_total % 3_600_000) // 60_000
    segs = (ms_total % 60_000) // 1000
    ms = ms_total % 1000
    return f"{horas:02d}:{minutos:02d}:{segs:02d},{ms:03d}"


def gerar_legenda_whisper(
    arquivo_midia: Path,
    saida_srt: Path,
    modelo: str = "small",
    idioma: str = "pt",
) -> Path:
    import whisper

    print(f"[Whisper] Carregando modelo '{modelo}'...")
    model = whisper.load_model(modelo)
    print(f"[Whisper] Transcrevendo: {arquivo_midia.name}")
    resultado = model.transcribe(str(arquivo_midia), language=idioma, verbose=False)

    linhas: list[str] = []
    for idx, seg in enumerate(resultado.get("segments", []), start=1):
        inicio = formatar_tempo_srt(float(seg["start"]))
        fim = formatar_tempo_srt(float(seg["end"]))
        texto = str(seg["text"]).strip()
        if texto:
            linhas.append(f"{idx}\n{inicio} --> {fim}\n{texto}\n")

    saida_srt.parent.mkdir(parents=True, exist_ok=True)
    saida_srt.write_text("\n".join(linhas), encoding="utf-8")
    print(f"[Whisper] Legenda salva em: {saida_srt}")
    return saida_srt


def exportar_video_com_ffmpeg(
    video_entrada: Path,
    video_saida: Path,
    audio_narracao: Path | None = None,
    legenda_srt: Path | None = None,
    estilo: str = "explicativo",
    formato: str = "original",
    manter_audio_original: bool = False,
    volume_original: float = 0.15,
) -> Path:
    ffmpeg = encontrar_ffmpeg()
    video_saida.parent.mkdir(parents=True, exist_ok=True)

    filtros_video: list[str] = []
    if formato == "vertical":
        filtros_video.append("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920")
    elif formato == "horizontal":
        filtros_video.append("scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080")
    elif formato == "quadrado":
        filtros_video.append("scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080")

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        if legenda_srt and legenda_srt.exists():
            # Copia para nome ASCII simples para evitar erro de escape de caminho no filtro libass no Windows
            srt_local = tmp_path / "legenda.srt"
            shutil.copy2(legenda_srt, srt_local)
            force_style = ESTILOS_LEGENDA.get(estilo, ESTILOS_LEGENDA["explicativo"])
            filtros_video.append(f"subtitles=legenda.srt:force_style='{force_style}'")

        cmd: list[str] = [ffmpeg, "-y", "-i", str(video_entrada.resolve())]

        if audio_narracao:
            cmd.extend(["-i", str(audio_narracao.resolve())])

        if filtros_video:
            cmd.extend(["-vf", ",".join(filtros_video)])

        if audio_narracao:
            if manter_audio_original:
                cmd.extend(
                    [
                        "-filter_complex",
                        f"[0:a]volume={volume_original}[orig];[1:a]volume=1.0[voz];"
                        f"[orig][voz]amix=inputs=2:duration=longest:dropout_transition=2[aout]",
                        "-map",
                        "0:v:0",
                        "-map",
                        "[aout]",
                    ]
                )
            else:
                cmd.extend(["-map", "0:v:0", "-map", "1:a:0", "-shortest"])

        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(video_saida.resolve()),
            ]
        )

        print("[FFmpeg] Renderizando video final...")
        proc = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True)
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
            raise RuntimeError(f"FFmpeg falhou com codigo {proc.returncode}")

    print(f"[FFmpeg] Video exportado em: {video_saida}")
    return video_saida


def ler_texto_roteiro(texto: str | None, arquivo_texto: str | None) -> str:
    if texto:
        return texto.strip()
    if arquivo_texto:
        return Path(arquivo_texto).read_text(encoding="utf-8").strip()
    raise ValueError("Informe --texto ou --arquivo-texto.")


def cmd_voz(args: argparse.Namespace) -> None:
    texto = ler_texto_roteiro(args.texto, args.arquivo_texto)
    saida_audio = Path(args.saida)
    saida_srt = Path(args.srt) if args.srt else saida_audio.with_suffix(".srt")
    asyncio.run(
        gerar_voz_async(
            texto=texto,
            saida_audio=saida_audio,
            voz=args.voz,
            velocidade=args.velocidade,
            tom=args.tom,
            saida_srt=saida_srt,
        )
    )
    print(f"[Edge-TTS] Audio gerado: {saida_audio}")
    print(f"[Edge-TTS] Legenda gerada: {saida_srt}")


def cmd_legendar(args: argparse.Namespace) -> None:
    entrada = Path(args.video)
    if not entrada.exists():
        raise FileNotFoundError(f"Arquivo nao encontrado: {entrada}")

    saida_srt = Path(args.srt) if args.srt else DIR_EXPORTACAO / f"{entrada.stem}.srt"
    gerar_legenda_whisper(entrada, saida_srt, modelo=args.modelo, idioma=args.idioma)

    if args.queimar:
        saida_video = Path(args.saida) if args.saida else DIR_EXPORTACAO / f"{entrada.stem}_legendado.mp4"
        exportar_video_com_ffmpeg(
            video_entrada=entrada,
            video_saida=saida_video,
            legenda_srt=saida_srt,
            estilo=args.estilo,
            formato=args.formato,
        )


def cmd_produzir(args: argparse.Namespace) -> None:
    video = Path(args.video)
    if not video.exists():
        raise FileNotFoundError(f"Video nao encontrado: {video}")

    nome_base = args.nome or f"{video.stem}_final"
    saida_video = DIR_EXPORTACAO / f"{nome_base}.mp4"
    saida_srt = DIR_EXPORTACAO / f"{nome_base}.srt"
    audio_narracao: Path | None = None

    if args.texto or args.arquivo_texto:
        roteiro = ler_texto_roteiro(args.texto, args.arquivo_texto)
        audio_narracao = DIR_EXPORTACAO / f"{nome_base}_voz.mp3"
        asyncio.run(
            gerar_voz_async(
                texto=roteiro,
                saida_audio=audio_narracao,
                voz=args.voz,
                velocidade=args.velocidade,
                tom=args.tom,
                saida_srt=saida_srt if not args.usar_whisper else None,
            )
        )
        print(f"[Edge-TTS] Narracao pronta: {audio_narracao}")
        if args.usar_whisper:
            gerar_legenda_whisper(audio_narracao, saida_srt, modelo=args.modelo, idioma=args.idioma)
    else:
        gerar_legenda_whisper(video, saida_srt, modelo=args.modelo, idioma=args.idioma)

    exportar_video_com_ffmpeg(
        video_entrada=video,
        video_saida=saida_video,
        audio_narracao=audio_narracao,
        legenda_srt=saida_srt,
        estilo=args.estilo,
        formato=args.formato,
        manter_audio_original=args.manter_audio_original,
        volume_original=args.volume_original,
    )


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pipeline de edicao de videos explicativos e publicitarios (Voz + Legendas + FFmpeg)."
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    # Subcomando: voz
    p_voz = sub.add_parser("voz", help="Gera narracao em audio (.mp3) e legenda (.srt) com Edge-TTS.")
    p_voz.add_argument("--texto", help="Texto da narracao.")
    p_voz.add_argument("--arquivo-texto", help="Caminho de arquivo .txt com o roteiro.")
    p_voz.add_argument("--saida", default=str(DIR_EXPORTACAO / "narracao.mp3"), help="Caminho do MP3 de saida.")
    p_voz.add_argument("--srt", help="Caminho do SRT de saida (padrao: mesmo nome do MP3).")
    p_voz.add_argument("--voz", default="antonio", help=f"Voz PT-BR ({', '.join(VOZES_PT_BR.keys())} ou nome completo).")
    p_voz.add_argument("--velocidade", default="+0%", help="Velocidade da fala (ex: +10%%, -5%%).")
    p_voz.add_argument("--tom", default="+0Hz", help="Tom da voz (ex: +2Hz, -2Hz).")
    p_voz.set_defaults(func=cmd_voz)

    # Subcomando: legendar
    p_leg = sub.add_parser("legendar", help="Transcreve video/audio com Whisper e gera legenda (.srt).")
    p_leg.add_argument("video", help="Caminho do video ou audio.")
    p_leg.add_argument("--srt", help="Caminho de saida do arquivo .srt.")
    p_leg.add_argument("--modelo", default="small", help="Modelo Whisper (tiny, base, small, medium, large).")
    p_leg.add_argument("--idioma", default="pt", help="Idioma (padrao: pt).")
    p_leg.add_argument("--queimar", action="store_true", help="Tambem exporta o video com a legenda gravada.")
    p_leg.add_argument("--saida", help="Caminho do video legendado (usado com --queimar).")
    p_leg.add_argument("--estilo", choices=list(ESTILOS_LEGENDA.keys()), default="explicativo")
    p_leg.add_argument("--formato", choices=["original", "horizontal", "vertical", "quadrado"], default="original")
    p_leg.set_defaults(func=cmd_legendar)

    # Subcomando: produzir
    p_prod = sub.add_parser("produzir", help="Fluxo completo: narracao opcional + legendas + exportacao em MP4.")
    p_prod.add_argument("video", help="Caminho do video bruto.")
    p_prod.add_argument("--nome", help="Nome base dos arquivos em exportacao/.")
    p_prod.add_argument("--texto", help="Texto da narracao (se omitido, transcreve o audio do proprio video).")
    p_prod.add_argument("--arquivo-texto", help="Arquivo .txt com o roteiro da narracao.")
    p_prod.add_argument("--voz", default="antonio", help=f"Voz PT-BR ({', '.join(VOZES_PT_BR.keys())}).")
    p_prod.add_argument("--velocidade", default="+0%", help="Velocidade da fala (ex: +8%%).")
    p_prod.add_argument("--tom", default="+0Hz", help="Tom da voz.")
    p_prod.add_argument("--usar-whisper", action="store_true", help="Usa Whisper para legendar a narracao gerada.")
    p_prod.add_argument("--modelo", default="small", help="Modelo Whisper.")
    p_prod.add_argument("--idioma", default="pt", help="Idioma da transcricao.")
    p_prod.add_argument("--estilo", choices=list(ESTILOS_LEGENDA.keys()), default="publicitario")
    p_prod.add_argument("--formato", choices=["original", "horizontal", "vertical", "quadrado"], default="original")
    p_prod.add_argument("--manter-audio-original", action="store_true", help="Mixa audio original baixo por tras da narracao.")
    p_prod.add_argument("--volume-original", type=float, default=0.15, help="Volume do audio original na mixagem.")
    p_prod.set_defaults(func=cmd_produzir)

    return parser


def main() -> None:
    parser = criar_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
