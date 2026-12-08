<p align="center">
  <img src="assets/logo.png" alt="mauri logo" width="180" />
</p>

# mauri

> **Projeto de estudo** — Motor e CLI nativo de motion graphics em **Python + `skia-python` + FFmpeg**, criado especificamente para dar a **agentes de IA** a capacidade de gerar animações editoriais sem Chromium, navegador headless nem dependências pesadas.

## Por que o `mauri` existe?
Ferramentas de vídeo programático baseadas em web (HTML/React + Puppeteer/Chromium) consomem muita RAM, demoram para renderizar e abrem espaço para quebras de layout quando geradas por LLMs.

O `mauri` troca o navegador por um **pipeline 100% nativo**:
1. **Cena declarativa (YAML/JSON)** validada por Pydantic.
2. **Motor 2D nativo (Google Skia)** rasterizando frames em paralelo na CPU com fundo pré-assado em cache.
3. **Pipe direto pro FFmpeg** (aceleração de hardware `h264_videotoolbox` no macOS ou canal alpha `ProRes 4444` / `VP9`).

## Fluxo pensado para Agentes de IA

```text
YAML/JSON  ->  mauri check  ->  mauri preview --smart  ->  mauri render
               (geometria)      (contact sheet em <1s)     (MP4 / Alpha + Áudio)
```

- **`mauri check`**: valida matematicamente *clipping*, invasão de *safe area* e sobreposições em milissegundos.
- **`mauri preview --smart`**: escolhe automaticamente os timestamps mais importantes da timeline e monta um contact-sheet PNG em menos de 1 segundo para o agente revisar visualmente.
- **`mauri render`**: renderiza o vídeo inteiro ou apenas um trecho (`--from / --to`), com suporte a áudio (`--audio`) e fundo transparente (`--alpha`).

## Exemplos

Todos os exemplos abaixo foram renderizados em **1920×1080 @ 60fps** em um Mac Apple Silicon (8 workers + `h264_videotoolbox`), sem navegador ou Chromium:

### 1. Combo Radial — `motion_puro` (fundo `paper_dark_red`)
Cards arredondados com ícones SVG em layout hexagonal e entrada sequencial com *easing* `ease_out_back`, zero texto.

<p align="center">
  <img src="assets/demos/02_combo_radial.gif" alt="Exemplo Combo Radial — motion_puro" width="640" />
</p>

| Cena | Modo | Resolução | Frames | Preview (6 frames) | Render Final (MP4) | Velocidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [`examples/02_combo_radial.yaml`](examples/02_combo_radial.yaml) | `motion_puro` | 1920×1080 @ 60fps (`4.0s`) | 240 | **0,74s** | **7,32s** | **32,8 fps** (8 workers) |

---

### 2. Camisa + Etiqueta + Chips de Tamanho — `motion_puro` (fundo `paper_light`)
Ilustração vetorial SVG com sombra projetada, etiqueta `FREE SIZE` entrando em pêndulo (`swing`) com pivô na ponta e fileira de chips (`PP`, `P`, `M`, `G`, `GG`) com mudança de estado e risco diagonal animado.

<p align="center">
  <img src="assets/demos/03_tamanhos_tag.gif" alt="Exemplo Camisa e Tamanhos — motion_puro" width="640" />
</p>

| Cena | Modo | Resolução | Frames | Preview (6 frames) | Render Final (MP4) | Velocidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [`examples/03_tamanhos_tag.yaml`](examples/03_tamanhos_tag.yaml) | `motion_puro` | 1920×1080 @ 60fps (`6.0s`) | 360 | **0,72s** | **8,05s** | **44,7 fps** (8 workers) |

---

### 3. Colagem Editorial com Áudio — `motion_imagem` (fundo `paper_light` + `scanlines`)
Imagem gerada por IA recortada em PNG transparente + linhas horizontais sutis (`scanlines`) + câmera *slow zoom-in* + palavra-chave `FEMINISMO` sincronizada ao milissegundo com a narração via `faster-whisper` (`t=3.98s`).

<p align="center">
  <img src="assets/demos/04_feminismo_collage.gif" alt="Exemplo Colagem Feminismo — motion_imagem" width="640" />
</p>

| Cena | Modo | Resolução | Frames | Preview (6 frames) | Render Final (MP4 + áudio) | Velocidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [`examples/04_feminismo_collage.yaml`](examples/04_feminismo_collage.yaml) | `motion_imagem` | 1920×1080 @ 60fps (`4.97s`) | 298 | **0,54s** | **7,66s** | **38,9 fps** (8 workers) |

---

### 4. Buraco Negro Desenhado à Mão — `whiteboard_sketch` *(experimento)*
> **Aviso:** o `mauri` **não foi criado originalmente para fazer animações estilo whiteboard (desenho à mão)** — o foco dele é motion graphics editorial declarativo. Este experimento foi adicionado para mostrar que a mesma base nativa (**Python + `skia-python` + FFmpeg + recorte chroma-key**, zero Chromium) consegue ir além e renderizar cenas mais complexas.

Traços vetoriais procedurais com textura de grafite pré-assada na geometria (zero *flicker*) + mão fotorrealista com antebraço longo gerada por IA e recortada em PNG transparente (`chroma-key` + *despill*), acompanhando os traços com inércia suave e sombra projetada dinâmica.

<p align="center">
  <img src="assets/demos/06_whiteboard_blackhole.gif" alt="Exemplo Buraco Negro Desenhado à Mão — whiteboard_sketch experimental" width="640" />
</p>
*(GIF acima em ~3× timelapse para visualização rápida no README; o MP4 final tem `36,4s` em 1080p @ 60fps.)*

| Cena | Modo | Resolução | Frames | Preview (6 frames) | Render Final (MP4) | Velocidade |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [`examples/whiteboard_blackhole/`](examples/whiteboard_blackhole/) | `whiteboard_sketch` *(exp.)* | 1920×1080 @ 60fps (`36.42s`) | 2.186 | **0,48s** | **89,07s** | **24,5 fps** (8 workers, CPU) |

Veja o código completo e as instruções para criar outros vídeos no mesmo estilo em [`examples/whiteboard_blackhole/README.md`](examples/whiteboard_blackhole/README.md) e [`STYLE_GUIDE.md`](STYLE_GUIDE.md).

---

## Modos de Criação

Veja detalhes completos em [`STYLE_GUIDE.md`](STYLE_GUIDE.md):

1. **`motion_puro`** — SVGs, formas geométricas e texto mínimo (ou nenhum), sobre fundo branco/papel (`paper_light`) ou vermelho escuro (`paper_dark_red`):
   - `examples/01_proporcao.yaml` — Grade de pictogramas em cascata
   - `examples/02_combo_radial.yaml` — Cards com ícones SVG em layout radial
   - `examples/03_tamanhos_tag.yaml` — Ilustração vetorial + etiqueta com pivô + chips com risco diagonal
2. **`motion_imagem`** — Uma ou mais imagens recortadas (PNG sem fundo, geradas por IA como padrão ou fotos reais) com movimento, textura/linhas leves e texto pontual sincronizado com áudio:
   - `examples/04_feminismo_collage.yaml` — Colagem editorial com `scanlines` e palavra-chave sincronizada com narração

## Fluxo `motion_imagem` (Cloudflare Workers AI & outros fornecedores)

O `mauri` **não** acopla provedores de geração de imagem dentro do CLI — ele permanece enxuto e focado em renderização nativa. Para criar cenas no modo `motion_imagem`, o agente de IA pluga qualquer gerador de imagem externo (como **Cloudflare Workers AI** usando `@cf/leonardo/lucid-origin` ou `@cf/black-forest-labs/flux-1-schnell`, ou futuramente **OpenAI `gpt-image-1`** via `.env`):

<p align="center">
  <img src="assets/demos/fluxo_motion_imagem.gif" alt="Fluxo motion_imagem — Workers AI / IA -> Chroma-Key PNG -> mauri -> Vídeo Editorial" width="640" />
</p>

*(Diagrama acima gerado pelo próprio `mauri` em [`examples/05_fluxo_motion_imagem.yaml`](examples/05_fluxo_motion_imagem.yaml).)*

1. **Geração em fundo verde (`#00FF00`):** o agente chama um gerador externo (ex.: um Worker próprio na Cloudflare com Workers AI ou API de outro fornecedor) pedindo o assunto centralizado sobre fundo verde chapado (*chroma-key*), sem verde nas roupas/objetos.
2. **Recorte automático (*chroma-key* + *despill*):** um script rápido em Python (`numpy` + `Pillow`) remove o fundo verde, limpa qualquer resíduo de cor nas bordas e salva o PNG transparente (`RGBA`) já com *tight crop*.
3. **Composição no `mauri`:** o YAML referencia o PNG via `type: image` (com `shadow`, `scanlines` ou `grid`, câmera *slow zoom-in* e texto curto sincronizado com áudio via `faster-whisper`).
4. **Validação & Render:** o agente roda `mauri check` → `mauri preview --smart` → `mauri render --audio`. Em testes reais com Workers AI (`lucid-origin`), o ciclo inteiro (gerar imagem + recortar + renderizar 1080p/60fps) leva **~11 a 15 segundos**.

---

## Instalação & Uso Rápido

Requer **Python 3.12+**, [`uv`](https://docs.astral.sh/uv/) e `ffmpeg`.

```bash
uv sync

# 1. Checar geometria e timeline
uv run mauri check examples/01_proporcao.yaml

# 2. Gerar contact-sheet inteligente (<1s)
uv run mauri preview examples/01_proporcao.yaml -o out/preview.png --frames 6

# 3. Renderizar vídeo 1080p @ 60fps
uv run mauri render examples/01_proporcao.yaml -o out/01_proporcao.mp4

# 4. Renderizar apenas um trecho com áudio sincronizado
uv run mauri render examples/04_feminismo_collage.yaml -o out/04_final.mp4 --audio audio.m4a

# 5. Exportar overlay com fundo transparente
uv run mauri render cena_overlay.yaml -o out/overlay.mov --alpha

# 6. Consultar temas, fontes, ícones embutidos e JSON Schema
uv run mauri schema
```

## Fontes embutidas
- **Oswald** (`Oswald-Bold`, `Oswald-Medium`) — títulos e números de impacto
- **Montserrat** (`Montserrat-Regular`, `Montserrat-SemiBold`, `Montserrat-Bold`) — legendas e badges mínimos

## Próximos passos (Roadmap)
- Documentar e manter exemplos de integração externa para agentes de IA no modo `motion_imagem` (geradores de imagem externos + chroma-key/recorte para PNG transparente, sem acoplar provedores ao CLI do `mauri`).
- Cache de DOM SVG por worker para renderização acima de tempo real.
- Guias/skills para agentes de IA criarem e revisarem cenas automaticamente usando `check` + `preview --smart`.
