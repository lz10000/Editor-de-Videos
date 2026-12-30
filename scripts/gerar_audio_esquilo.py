"""
Gera as 4 narracoes infantis em voz feminina PT-BR (pt-BR-FranciscaNeural)
para a serie "A Historia do Esquilo Nozinho" (Partes 1, 2, 3 e 4, ~1 min cada).
Salva os MP3s em projetos/assets/ e os tempos exatos em projetos/assets/esquilo_nozinho_timings.json.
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

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "projetos" / "assets"
OUT_TIMINGS = ASSETS_DIR / "esquilo_nozinho_timings.json"

VOZ = "pt-BR-FranciscaNeural"
RATE = "+0%"

PARTES = {
    "esquilo_nozinho_parte1": {
        "titulo": "A História do Esquilo Nozinho — Parte 1",
        "cenas": [
            ("p1_c1", "A História do Esquilo Nozinho, Parte 1! Esta é a história sobre o rabo de um esquilinho vermelho muito levado chamado Nozinho. Ele morava com seu irmão Amorinho e muitos primos num bosque lindo, bem na beira de um lago. No meio do lago havia uma ilha cheia de aveleiras e um carvalho oco, onde morava uma coruja muito séria chamada Velho Pardo."),
            ("p1_c2", "Num outono, quando as avelãs estavam maduras e as folhas douradas, Nozinho, Amorinho e todos os esquilinhos desceram até a beira do lago. Fizeram jangadinhas de gravetos e remaram pela água até a Ilha da Coruja, abrindo seus rabos fofinhos para servirem de vela!"),
            ("p1_c3", "Ao chegarem, deixaram presentes na soleira da porta do Velho Pardo. Amorinho e os outros esquilinhos fizeram uma reverência bem baixa e perguntaram com toda educação: Velho Senhor Pardo, o senhor nos deixaria colher avelãs na sua ilha?"),
            ("p1_c4", "Mas Nozinho era atrevido demais! Pulava para cima e para baixo cantando: Adivinha, adivinha, rataplã! Um homenzinho de casaco vermelho, vermelhão! O Velho Pardo nem ligou, fechou os olhos e foi dormir. Quer saber o que Nozinho aprontou no dia seguinte? Assista à Parte 2!"),
        ],
    },
    "esquilo_nozinho_parte2": {
        "titulo": "A História do Esquilo Nozinho — Parte 2",
        "cenas": [
            ("p2_c1", "A História do Esquilo Nozinho, Parte 2! Na manhã seguinte, os esquilinhos voltaram à Ilha da Coruja e pediram licença com toda educação. Mas Nozinho, que não tinha respeito nenhum, começou a dançar fazendo cócegas no Velho Pardo com uma folhinha e cantando: Velho Senhor Pê! Piti-Pita dentro do muro, Piti-Pita fora do muro!"),
            ("p2_c2", "O Velho Pardo acordou de repente e fechou a porta bem na cara do Nozinho! Logo depois, um fiozinho de fumaça azul subiu pelo alto da árvore, e o esquilinho espiou pelo buraco da fechadura cantando: Uma casa cheia, um buraco cheio, e nem uma tigela você consegue encher!"),
            ("p2_c3", "Enquanto os outros esquilos enchiam os saquinhos de avelãs pela ilha inteira, Nozinho colheu bolinhas de carvalho amarelas e vermelhas e sentou-se num toco de árvore para jogar bolinha de gude, sempre de olho na porta da coruja."),
            ("p2_c4", "No terceiro dia, os esquilos acordaram bem cedo, pescaram sete peixinhos e remaram de volta à ilha. Mas Nozinho não levou presente nenhum e saiu correndo na frente cantando adivinhas! Será que o Velho Pardo vai perder a paciência? Veja na Parte 3!"),
        ],
    },
    "esquilo_nozinho_parte3": {
        "titulo": "A História do Esquilo Nozinho — Parte 3",
        "cenas": [
            ("p3_c1", "A História do Esquilo Nozinho, Parte 3! No quarto dia, os esquilinhos levaram presentes embrulhados com cuidado em folhas verdes. Mas Nozinho cantou, travesso como sempre: Farinha da Inglaterra, fruta da Espanha... se adivinhar, te dou um anel brilhante! Só que ele nem tinha anel nenhum!"),
            ("p3_c2", "No quinto dia, os esquilos trouxeram mel silvestre bem doce e grudento, colhido lá no topo do morro. E lá veio Nozinho saltitando e cantando: Zum-zum! Bzz! Bzz! Encontrei porquinhos lindos de pescoço amarelo e costas amarelas!"),
            ("p3_c3", "O Velho Pardo revirou os olhos, bem aborrecido com o atrevimento do Nozinho... mas comeu o mel todinho! Depois, enquanto todos colhiam avelãs, Nozinho sentou-se numa pedra lisa e ficou jogando boliche com uma maçãzinha e pinhas verdes!"),
            ("p3_c4", "No sexto dia, os esquilos vieram pela última vez trazendo um ovo fresquinho numa cestinha. Nozinho gritou a adivinha do Humpty Dumpty, e o Velho Pardo abriu um olho bem atento! A paciência da coruja está por um fio... não perca o final na Parte 4!"),
        ],
    },
    "esquilo_nozinho_parte4": {
        "titulo": "A História do Esquilo Nozinho — Parte 4 (Final)",
        "cenas": [
            ("p4_c1", "A História do Esquilo Nozinho, Parte 4, o grande final! Nozinho foi ficando cada vez mais atrevido! Dançava para cima e para baixo como um raio de sol, cantando adivinhas sem parar, enquanto o Velho Pardo continuava bem quietinho sem dizer uma palavra."),
            ("p4_c2", "Então Nozinho imitou o som do vento, tomou distância... e pulou bem em cima da cabeça do Velho Pardo! Foi uma esvoaçação, uma confusão enorme e um grito bem alto! Os outros esquilos correram assustados para o meio do mato."),
            ("p4_c3", "Quando voltaram espiando por trás da árvore, o Velho Pardo estava quietinho na porta... mas Nozinho estava preso no bolso dele! Dentro da casa, a coruja o segurou pelo rabo, mas Nozinho puxou com tanta força que o rabo se partiu em dois, e ele fugiu correndo pela janela do sótão!"),
            ("p4_c4", "E até hoje, se você encontrar o esquilinho Nozinho numa árvore e lhe fizer uma adivinha, ele vai jogar gravetinhos, bater os pés e gritar bem bravo: Cuc-cuc-currr! E assim termina a história do Esquilo Nozinho. Gostou? Curta e compartilhe para mais historinhas!"),
        ],
    },
}


_PATH_REFRESHED = False


def refresh_path() -> None:
    global _PATH_REFRESHED
    if _PATH_REFRESHED or sys.platform != "win32":
        return
    _PATH_REFRESHED = True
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


def find_bin(name: str) -> str:
    refresh_path()
    b = shutil.which(name)
    if not b:
        raise RuntimeError(f"{name} nao encontrado no PATH.")
    return b


def probe_dur(p: Path) -> float:
    ffprobe = find_bin("ffprobe")
    proc = subprocess.run(
        [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", str(p)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return float(json.loads(proc.stdout)["format"]["duration"])


async def synth(texto: str, out_path: Path) -> float:
    import edge_tts

    last_err = None
    for attempt in range(1, 5):
        try:
            comm = edge_tts.Communicate(text=texto, voice=VOZ, rate=RATE)
            await comm.save(str(out_path))
            dur = probe_dur(out_path)
            await asyncio.sleep(0.45)
            return dur
        except Exception as exc:
            last_err = exc
            print(f"[TTS] Retry {attempt}/4: {exc}")
            await asyncio.sleep(1.5 * attempt)
    raise RuntimeError(f"TTS falhou: {last_err}")


async def main() -> None:
    ffmpeg = find_bin("ffmpeg")
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    pause = 0.35
    all_meta = {}

    for slug, info in PARTES.items():
        out_mp3 = ASSETS_DIR / f"{slug}_narracao.mp3"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            scenes = []
            cursor = 0.0
            inputs = []
            fc = []
            labels = []
            for idx, (cid, texto) in enumerate(info["cenas"]):
                mp3 = tmp / f"{cid}.mp3"
                dur = await synth(texto, mp3)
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
            total = round(probe_dur(out_mp3), 3)
            all_meta[slug] = {"titulo": info["titulo"], "total_duration": total, "audio": out_mp3.name, "scenes": scenes}
            print(f"[TTS] {slug}: {total:.2f}s -> {out_mp3.name}")

    OUT_TIMINGS.write_text(json.dumps(all_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[TTS] TODAS AS 4 PARTES PRONTAS!")


if __name__ == "__main__":
    asyncio.run(main())
