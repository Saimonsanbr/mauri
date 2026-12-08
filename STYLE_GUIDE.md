# Guia de Estilos — `mauri`

O `mauri` foi desenhado para dar a **agentes de IA** a capacidade de gerar motion graphics editoriais nativamente, com **pouco texto**, alto impacto visual e estética limpa.

## Paleta de Fundos Oficial
Usar **apenas** estas bases (+ `transparent` para overlays):
1. **`paper_light`** — Off-white / creme bem sutil (`#F2F1EC` ou `#FAF8F0`) com grid fino ou linhas horizontais (`scanlines`), textura de papel e vinheta suave.
2. **`paper_dark_red`** — Vermelho escuro editorial (`#681319`) com grid discreto, textura de papel e vinheta forte.

## Princípio Visual
- **Formas, símbolos e imagens vêm primeiro.** Evitar parágrafos ou blocos grandes de texto.
- Textos entram apenas quando forem **curtos, diretos e pontuais** (ex.: `"1 EM 3"`, `"FREE SIZE"`, `"FEMINISMO"`), usando **Oswald Bold** para títulos/destaques e **Montserrat** para legendas/badges mínimos.

---

## Os 2 Modos do `mauri`

### 1. `motion_puro`
Animações feitas **100% com SVGs, formas geométricas e código declarativo**, com texto mínimo ou nenhum.
- **Referências incluídas:**
  - `examples/01_proporcao.yaml` — Grade de pictogramas com acendimento em cascata + destaque numérico (`paper_light`).
  - `examples/02_combo_radial.yaml` — Composição hexagonal/radial de cards com símbolos SVG sem texto (`paper_dark_red`).
  - `examples/03_tamanhos_tag.yaml` — Ilustração SVG + etiqueta com pivô de balanço + chips com mudança de estado e risco diagonal (`paper_light`).

### 2. `motion_imagem`
Animações centradas em **uma (ou mais) imagem recortada sem fundo (PNG transparente)** — gerada por IA (padrão) ou foto real — combinada com textura/linhas sutis, câmera viva e, quando fizer sentido, uma palavra-chave sincronizada com o áudio.
- **Referência incluída:**
  - `examples/04_feminismo_collage.yaml` — Retrato editorial recortado sem fundo + `scanlines` sutis sobre fundo off-white levemente amarelado + palavra `"FEMINISMO"` sincronizada ao milissegundo com o áudio via `faster-whisper`.

#### Fluxo externo recomendado para Agentes de IA (sem acoplar ao CLI)
O `mauri` **não** inclui comandos de geração de imagem no CLI — ele permanece enxuto e 100% focado em renderização nativa. Para criar cenas no modo `motion_imagem`, o agente de IA pode plugar qualquer gerador de imagens externo (OpenAI `gpt-image-1`, Workers AI, Flux, SDXL, etc.):
1. **Gerar a imagem em fundo verde chapado (chroma-key `#00FF00`)**, pedindo ao modelo de imagem silhueta limpa, zero verde nas roupas/objetos e enquadramento centralizado.
2. **Remover o fundo verde + *despill*** em um script Python rápido (`numpy` + `Pillow`), salvando o recorte final como PNG transparente (`RGBA`) com *tight crop*.
3. **Referenciar o PNG no YAML** via elemento `type: image` (com `anchor: bottom_center`, `shadow: true` e `enter: scale`) e validar com `mauri check` + `mauri preview --smart` antes do `mauri render`.

---

### 3. `whiteboard_sketch` *(Experimental — Desenho à Mão com Caneta Realista)*
Embora o `mauri` não tenha sido projetado originalmente como ferramenta de whiteboard, o experimento em [`examples/whiteboard_blackhole/`](examples/whiteboard_blackhole/) documenta um estilo replicável sobre a mesma base (`skia-python` + `FFmpeg` + PNG recortado) para criar cenas desenhadas à mão de qualquer assunto (ciência, diagramas, mapas mentais, arquitetura, etc.).

#### Regras do estilo `whiteboard_sketch`
- **Fundo:** papel branco limpo (`#FCFCFA`) com micro-grão sutil pré-assado em cache (ou `--alpha` para sobrepor em edição).
- **Traços sem *flicker*:** nunca aplicar `DiscretePathEffect` em tempo real sobre um path que cresce frame a frame. A irregularidade orgânica do lápis/nanquim deve ser **pré-assada uma única vez na geometria** (`build_skia_path`) antes de medir o comprimento com `skia.PathMeasure`.
- **Hierarquia de traço e ordem de desenho:**
  1. Contornos principais (`medium`, `1.9px`, `#222222`, opacidade `0.95`)
  2. Linhas estruturais, grades e detalhes (`thin`, `1.3px`, `#222222`, opacidade `0.85`)
  3. Rabiscos / hachuras densas (`scribble`, `2.2px`, `#181818`)
  4. Elementos periféricos por último (estrelas, setas, anotações)
- **Mão fotorrealista sem corte:** gerar a mão em enquadramento **16:9** com **antebraço bem longo** saindo pelo canto inferior direito sobre fundo verde chapado `#00FF00`, recortar com `cutout_hand.py` (*chroma-key* + *despill*) e calibrar `(tip_x, tip_y)` na ponta exata da caneta.
- **Movimento humano (sem tremedeira):**
  - Aceleração/desaceleração suave (`ease-in/out`) por traço.
  - Em contornos longos, a ponta acompanha o traço de perto; em rabiscos e hachuras curtas (`< 34px` ou `scribble`), aplicar **inércia suave + *lookahead*** para a mão deslizar na direção geral sem vibrar.
  - Sombra projetada dinâmica (`ImageFilters.Blur`) que se afasta e suaviza quando a caneta levanta entre traços distantes.
- **Para testar outros temas:** basta duplicar `examples/whiteboard_blackhole/` e substituir apenas `build_all_strokes()` em `geometry.py`, reaproveitando 100% de `timeline.py`, `renderer.py`, `run.py` e `assets/hand.png`.
