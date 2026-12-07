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
