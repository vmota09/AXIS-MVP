# Ativos de marca — AXIS

Arquivos entregues pelo Claude Design para a identidade visual final
(opção 6a). Guardados aqui como fonte bruta; os ícones prontos para uso no
app já estão processados em `static/icons/` (ver `CLAUDE.md`).

## Atenção — SVGs quebrados

Os quatro arquivos `.svg` (`axis-symbol-on-dark/light.svg`,
`axis-lockup-on-dark/light.svg`) contêm uma tag `<image>` sem atributo
`href`/`xlink:href` apontando para os dados da imagem — ou seja, abrem
como um retângulo de fundo vazio, sem o símbolo. Não são vetores
utilizáveis hoje. Isso não bloqueou o uso no app porque ícone de
navegador/PWA é sempre raster (PNG/ICO) mesmo, mas **se precisar do
símbolo em vetor de verdade** (para material impresso grande, como banner
ou fachada), é preciso pedir de novo ao Claude Design um SVG com o
caminho vetorial embutido (`<path>`), não uma imagem embrulhada em SVG.

## O que tem aqui

- `axis-symbol-white.png` / `axis-symbol-black.png` — símbolo isolado,
  fundo transparente, alta resolução (497×447). Fonte para qualquer
  aplicação nova.
- `axis-symbol-16.png` / `-16-bold.png`, `-32.png` / `-32-bold.png` —
  variantes para tamanhos pequenos; as versões "bold" têm traço reforçado
  e são as que realmente ficam legíveis em favicon (16–32px). Usadas em
  `static/icons/favicon.ico`.
- `axis-symbol-180.png`, `-192.png` — usadas para `apple-touch-icon` e
  ícone de manifest PWA.
- `axis-symbol-512.png` — símbolo isolado sem fundo, 512×512.
- `axis-symbol-512-maskable.png` — já vem com fundo grafite (#101214) e
  margem de segurança (safe zone) aplicada — pronta para ícone adaptável
  do Android, usada como está em `static/icons/icon-512-maskable.png` e
  redimensionada para `icon-192.png`/`icon-512.png`.
