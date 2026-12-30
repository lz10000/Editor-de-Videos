---
name: editor-video-3d-router
description: Guia de roteamento de ferramentas (Manim, HyperFrames, Three.js, CadQuery, Blender, Ilustrações IA e Avatares Opt-in) para produção de vídeos editáveis no Editor Web Studio (.edproj.json).
---

# Roteamento de Ferramentas de Vídeo & 3D (Editor Web Studio)

Este workspace (`C:\Editor de videos`) separa rigorosamente **geração de cenas** e **montagem editável**.

## Regra de Ouro de Editabilidade (obrigatória para TODAS as ferramentas)
- **NUNCA embuta** hooks, pílulas de tópico, barra de progresso verde ou legendas dentro dos MP4s gerados por Manim, HyperFrames, Blender, Three.js ou módulos de avatar.
- **Faixa `V1` (Vídeo):** cada cena deve ser salva como um MP4 individual em `projetos/assets/cenas_<slug>/` e adicionada como clipe separado no `.edproj.json`.
- **Faixa `T1` (Overlays):** todos os hooks, pílulas e textos/CTAs ficam no `.edproj.json` (editáveis em texto, cor, posição `X/Y` e animação de entrada `Slide Down`, `Slide Up`, `Slide Left`, `FadeIn`).
- **Faixa `A1` (Áudio):** narração (`edge-tts`) salva separadamente em `projetos/assets/<slug>_narracao.mp3`.
- **Legendas:** arquivo `.ass` ou `.srt` (`openai-whisper`) vinculado externamente em `tracks.subtitles`.
- **Keyframes `◆`:** movimentos de câmera (Zoom, X, Y) sobre ilustrações estáticas devem ser aplicados via `keyframes` no `.edproj.json`, nunca gravados no MP4.

---

## Quando usar cada ferramenta

| Ferramenta | Melhor uso | Saída padrão |
|---|---|---|
| **Ilustração IA + Keyframes `◆`** | Aberturas (hooks), conceitos abstratos, capas científicas/editorial sem texto na arte. | `projetos/assets/img_<slug>/*.png` → MP4 estático em `cenas_<slug>/` + keyframes no `.edproj.json`. |
| **Manim** | Diagramas vetoriais, matemática, física, setas, ondas, equações, grades e explicações passo a passo. | MP4 1080×1920 (ou 16:9) em `projetos/assets/cenas_<slug>/`. |
| **HyperFrames** | Cards modernos, comparações, gráficos animados, linhas do tempo, UI animada, tipografia editorial (HTML/CSS/GSAP). | MP4 via `npx hyperframes render` em `projetos/assets/cenas_<slug>/`. |
| **Three.js (dentro do HyperFrames)** | Cenas 3D leves em WebGL (esferas, grades espaço-tempo, partículas, produtos 3D interativos) sincronizadas com a timeline do HyperFrames (`node_modules/three`). | MP4 via `npx hyperframes render` em `projetos/assets/cenas_<slug>/`. |
| **CadQuery (`.venv-3d`)** | Peças mecânicas/industriais paramétricas e modelos CAD precisos (`STEP` / `STL`). Use `scripts/renderizar_3d.py cadquery`. | `projetos/assets/modelos_3d/*.step` ou `*.stl`. |
| **Blender CLI + `mcp-for-blender`** | Renderização 3D fotorrealista, iluminação de estúdio, câmeras orbitando peças CAD/produtos. Use `scripts/renderizar_3d.py blender --slug <slug> --cena <nome>`. | MP4 limpo em `projetos/assets/cenas_<slug>/`. |

---

## Módulos `[Opt-in]` de Avatar / Foto Falando (Sob Demanda)

Repositórios locais opcionais: **LivePortrait**, **SadTalker**, **Ditto TalkingHead** e **GaussianTalker**.

- **Acionamento estritamente opt-in:** NUNCA use esses módulos por padrão. Só acione quando o usuário pedir explicitamente um avatar ou foto falando no prompt.
- **Isolamento obrigatório:** nunca instale PyTorch/CUDA nem checkpoints desses repositórios dentro do `.venv` principal do Editor Web Studio; use sempre ambientes isolados (`.venv-liveportrait`, `.venv-sadtalker`, etc.) e mantenha pesos em pastas ignoradas pelo Git (`checkpoints/`, `pretrained_weights/`).
- **Requisito de GPU/VRAM:** verifique `nvidia-smi` antes de baixar pesos. Em GPUs com <= 4 GB VRAM (ex.: MX330 2 GB), avise o usuário sobre a limitação local (CPU lento ou necessidade de nuvem/GPU dedicada 8–24 GB).
- **Formato de saída:** sempre exportar o clipe final do avatar como MP4 separado em `projetos/assets/cenas_<slug>/` para entrar na faixa **`V1`** do `.edproj.json` (sem legendas ou pílulas queimadas).
