---
name: voz-natural-ptbr
description: Guia e pipeline para geração de narração 100% Português do Brasil com sonoridade natural, humana e calorosa (sem timbre robótico e sem sotaque de Portugal) para vídeos no Editor Web Studio.
---

# Voz Natural PT-BR (Anti-Robô & 100% Brasileira)

Use esta skill sempre que precisar gerar narrações em Português do Brasil para histórias infantis, vídeos explicativos ou comentários, garantindo **naturalidade humana**, **respiração orgânica** e **zero sotaque de Portugal**.

## Por que vozes TTS ficam robóticas (e o que NUNCA fazer)
1. **NUNCA altere o `pitch` no Edge-TTS (`pitch="-3Hz"`, `"+3Hz"`):** alterar o pitch desloca a fase do vocoder neural e cria artefatos metálicos/robóticos imediatamente. Mantenha sempre `pitch="+0Hz"`.
2. **NUNCA desacelere demais (`rate="-10%"` ou menor):** esticar a fala neural deforma consoantes e vogais. Para voz calma/infantil use **`rate="-3%"` a `"+0%"`**; para explicativos use `"+2%"` a `"+6%"`.
3. **NUNCA use vozes pré-prontas em inglês da ElevenLabs (`Sarah`, `George`, etc.) para falar PT-BR:** modelos multilíngues em vozes inglesas oscilam aleatoriamente entre português do Brasil e de Portugal no meio das frases.
4. **NUNCA sintetize parágrafos inteiros de uma vez sem respiração:** gere por **frases/cláusulas naturais** com pausas orgânicas entre vírgulas (`0.18–0.24s`), pontos (`0.38–0.48s`) e reticências (`0.55s`).

---

## Vozes recomendadas (100% PT-BR)
| Perfil | Voz | Rate | Pitch | Uso ideal |
|---|---|---|---|---|
| **Contadora de histórias (calma)** | `pt-BR-FranciscaNeural` | `-2%` | `+0Hz` | Livros infantis, contos, documentários suaves |
| **Explicativo / Educativo** | `pt-BR-AntonioNeural` | `+3%` | `+0Hz` | Ciência, tecnologia, tutoriais |
| **Dinâmico / Comentário** | `pt-BR-AntonioNeural` | `+6%` | `+0Hz` | Resumos, curiosidades, Shorts/Reels |

---

## Cadeia de Humanização de Áudio (FFmpeg Studio Warmth)
Aplicada automaticamente por `scripts/voz_natural_ptbr.py`:
- **Corte sub-grave (`highpass=f=65`):** limpa ruídos graves invisíveis.
- **Calor vocal (`equalizer=f=220:t=q:w=1.2:g=2.0`):** dá corpo humano natural à voz.
- **Remoção de médios sintéticos (`equalizer=f=3200:t=q:w=1.8:g=-1.8`):** tira o aspecto "nasal/robótico" típico de TTS.
- **De-esser suave (`equalizer=f=6200:t=q:w=2.0:g=-2.2`):** suaviza "S" e "CH" estridentes.
- **Compressão leve (`acompressor`):** nivela picos mantendo dinâmica natural.
- **Ambiência sutil de sala (`aecho=0.88:0.92:18|32:0.05|0.025`):** adiciona reflexão curta imperceptível de estúdio acolhedor para tirar o som "seco artificial".
- **Normalização (`loudnorm=I=-16:TP=-1.5:LRA=9`):** volume consistente pronto para YouTube/Reels/TikTok.

---

## Como usar via CLI ou Python

### Via Python (importando no script de projeto)
```python
from scripts.voz_natural_ptbr import gerar_narracao_natural_ptbr

dur = await gerar_narracao_natural_ptbr(
    texto="Era uma vez um esquilinho vermelho muito levado chamado Nozinho.",
    out_mp3=Path("projetos/assets/cena01.mp3"),
    perfil="infantil_calma",  # "infantil_calma" | "explicativo" | "dinamico"
)
```

### Via CLI
```powershell
.\.venv\Scripts\python scripts/voz_natural_ptbr.py --perfil infantil_calma --texto "Era uma vez um esquilinho vermelho..." --saida projetos/assets/teste_voz.mp3
```

## Regra de Editabilidade no Editor Web Studio
- Sempre salve a narração final em `projetos/assets/<slug>_narracao.mp3` e vincule na faixa **`A1`** do `.edproj.json` (nunca embutida nos clipes de vídeo da faixa `V1`).
