# Exemplo Experimental: Whiteboard / Esboço à Mão (`whiteboard_blackhole`)

> **Nota importante:** O `mauri` **não foi criado originalmente para fazer animações estilo whiteboard (desenho à mão)** — o foco principal dele é motion graphics editorial declarativo (`motion_puro` e `motion_imagem`). Este exemplo existe para demonstrar que a mesma base nativa (**Python + `skia-python` + FFmpeg + PNG recortado em chroma-key**, sem Chromium) consegue ir além e renderizar cenas mais complexas.

## O que está nesta pasta

- [`geometry.py`](geometry.py): gerador procedural determinístico dos traços do Buraco Negro (`viewBox 800×550`) — horizonte de eventos rabiscado em hachuras cruzadas, disco de acreção inclinado com oclusão, funis de distorção espaço-temporal, planeta sombreado e estrelas.
- [`timeline.py`](timeline.py): pré-assa a textura orgânica de grafite/nanquim **uma única vez na geometria** (eliminando qualquer *flicker* durante o crescimento do traço) e simula frame a frame com `skia.PathMeasure` o avanço dos traços e a cinemática fluida da mão (aceleração/desaceleração humana, inércia suave com *lookahead* nos rabiscos/hachuras curtas e arcos de levantamento entre traços).
- [`renderer.py`](renderer.py): motor Skia 2D que pré-assa o grão de papel em cache, desenha os traços progressivos e compõe a mão fotorrealista ancorada exatamente na ponta da caneta, com sombra projetada dinâmica (`skia.ImageFilters.Blur`) que se afasta e suaviza quando a mão levanta.
- [`cutout_hand.py`](cutout_hand.py): script de recorte *chroma-key* (`#00FF00`) + *despill* + detecção automática das coordenadas `(tip_x, tip_y)` da ponta da caneta.
- [`assets/hand.png`](assets/hand.png) e [`assets/hand_meta.json`](assets/hand_meta.json): mão fotorrealista com **antebraço longo** (enquadramento 16:9) para nunca aparecer cortada mesmo quando desenha no topo da tela.
- [`run.py`](run.py): CLI autocontido (`preview` e `render`) que usa o próprio ambiente do `mauri`.

## Como rodar

A partir da raiz do repositório `mauri`:

```bash
# 1. Gerar contact-sheet rápido (~1s) para inspecionar a composição
uv run python examples/whiteboard_blackhole/run.py preview -o out/preview_whiteboard.png --frames 9

# 2. Renderizar vídeo 1920x1080 @ 60fps
uv run python examples/whiteboard_blackhole/run.py render -o out/whiteboard_blackhole.mp4 --speed 1.3

# 3. Variações úteis
uv run python examples/whiteboard_blackhole/run.py render -o out/whiteboard_calmo.mp4 --speed 1.0
uv run python examples/whiteboard_blackhole/run.py render -o out/whiteboard_sem_mao.mp4 --no-hand
uv run python examples/whiteboard_blackhole/run.py render -o out/whiteboard_alpha.mov --alpha
```

## Como criar vídeos de OUTROS assuntos no mesmo estilo

Você pode reaproveitar **100%** de `timeline.py`, `renderer.py`, `run.py` e `assets/hand.png` para animar qualquer outro desenho (diagramas científicos, mapas mentais, arquitetura, ilustrações técnicas, etc.). Basta trocar `geometry.py`!

### Passo 1 — Produzir os traços (`StrokeSpec`)
No arquivo `geometry.py`, implemente `build_all_strokes() -> list[StrokeSpec]` usando coordenadas no `viewBox 800×550` na **ordem lógica em que um artista desenharia**:
1. Contornos principais primeiro (`style="medium"`, `speed_factor=1.1–1.4`).
2. Grades, linhas secundárias e detalhes internos (`style="thin"`, `speed_factor=1.3–1.6`).
3. Preenchimentos rabiscados / hachuras (`style="scribble"`, `speed_factor=1.5`).
4. Elementos periféricos por último (estrelas, anotações, setas).

Cada `StrokeSpec` aceita comandos simples:
- `("M", x, y)` — mover para ponto inicial
- `("L", x, y)` — linha reta
- `("Q", cx, cy, x, y)` — curva Bézier quadrática
- `("A_DOT", cx, cy, r)` — ponto circular

*(Dica: se você já tiver um SVG pronto, basta converter os `<path>` dele em uma lista de `StrokeSpec` na ordem de desenho desejada.)*

### Passo 2 — (Opcional) Trocar a mão ou a caneta
Se quiser outra mão (lápis grafite, marcador grosso, mão esquerda, outra iluminação):
1. Gere uma foto overhead em **16:9** com **antebraço bem longo** saindo pelo canto inferior direito sobre fundo verde chapado `#00FF00` (sem sombras fortes no fundo, ponta da caneta apontando para cima-esquerda).
2. Recorte e calibre a ponta automaticamente:
   ```bash
   uv run python examples/whiteboard_blackhole/cutout_hand.py \
     nova_mao_raw.jpg \
     examples/whiteboard_blackhole/assets/hand.png \
     examples/whiteboard_blackhole/assets/hand_meta.json
   ```

### Regras de ouro desse estilo (aprendidas na prática)
1. **Braço longo sempre:** nunca use mão quadrada `1:1` com pulso curto — quando a caneta subir pro topo do desenho, o braço vai aparecer cortado dentro da tela.
2. **Nunca aplique `DiscretePathEffect` em tempo real no traço crescendo:** isso faz a linha vibrar (*flicker*) a cada frame. Pré-asse a irregularidade orgânica uma única vez na geometria (como faz `build_skia_path`).
3. **Inércia nos rabiscos, precisão nos contornos:** em traços longos a ponta acompanha de perto; em hachuras/rabiscos curtos (`< 34px` ou `scribble`), use suavização com inércia + *lookahead* para a mão deslizar naturalmente sem tremer.
4. **Inspecione sempre com `preview --frames 9` (~1s)** antes de mandar renderizar o MP4 completo — cheque especialmente os frames mais altos da cena para garantir zero corte de braço e ponta alinhada no traço.
