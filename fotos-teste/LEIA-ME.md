# Conjunto de aferição — piso tátil, IFC Camboriú (set/2026)

Sete fotos de campo, batidas em celular, sem instrução de enquadramento. É o
primeiro conjunto real do projeto e serve a dois testes diferentes.

## O gabarito

`gabarito.csv` traz a resposta humana para cada foto: 1 = sim, 0 = não, vazio
= não dá para dizer pela foto. Foi preenchido olhando as imagens, não pelo
sistema — é contra ele que a camada de visão é medida.

**piso-05 é o controle negativo.** Não há piso tátil nenhum ali: é passeio de
pedra intertravada, textura de material, não sinalização. Se o VLM disser que
há piso tátil nessa foto, é falso positivo puro — o erro grave da regra nº5,
porque afirma sinalização de segurança onde não existe. Essa única linha vale
mais que as outras seis juntas.

## Como rodar a aferição da visão

Precisa da chave do Gemini no `.env`. Na raiz do projeto:

    python3 ferramentas/aferir_visao.py rodar fotos-teste/ \
            --gabarito fotos-teste/gabarito.csv

O relatório separa falso positivo de falso negativo de propósito: dizer que
existe rampa onde não existe não pesa o mesmo que deixar de ver uma que existe.

## O que cada foto exercita

| Foto | Ambiente | O que testa |
| --- | --- | --- |
| piso-01 | interno, saguão | contraste alto, luz difusa |
| piso-02 | interno, corredor | piso tátil grafite escuro (LRV 9,6) |
| piso-03 | interno, close | piso tátil grafite escuro (LRV 8,8) |
| piso-04 | externo coberto | sombra de coluna sobre o piso adjacente |
| piso-05 | externo, passeio | **ausência de piso tátil** — controle negativo |
| piso-06 | externo, sol forte | piso tátil sem contraste de cor + sombra dura |
| piso-07 | externo, sol forte | piso tátil avermelhado + sombra de árvore |

## Resultado da rodada 01 (contraste LRV)

Registrado no Notion, página **Diário de Diagnósticos**. Resumo: das seis
fotos com piso tátil, duas viraram critério direto, duas ficam a uma
confirmação de distância e duas foram corretamente recusadas — a dispersão
delas não cai abaixo do teto em nenhum tamanho de janela de amostragem, o que
é limite do método, não ajuste pendente.
