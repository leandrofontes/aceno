# Arquitetura do Aceno

`core/` e `config.py`: rastreamento, filtros e cursor do projeto original
([ai-virtual-mouse-controller](https://github.com/ognistie/ai-virtual-mouse-controller), MIT).

`aceno/contratos.py`: tipos compartilhados. `aceno/motor/`: câmera, gestos, perfis e ações, sem Qt.
`aceno/interface/`: janela, indicador, bandeja e tutorial em PySide6. `aceno/textos.py`: textos em português.

## Comportamento dos gestos

- A postura escolhe o modo. Mão aberta: Mouse. Indicador e médio esticados: Tela. Punho: Pausa.
- Pinça com indicador clica ao encostar; duas pinças rápidas são o duplo clique; segurar arrasta.
- Pinça com o médio é o clique direito. O indicador e o anelar dobram um pouco junto, e isso é aceito;
  se o polegar encosta no indicador e no médio ao mesmo tempo, nada dispara.
- No modo Tela o cursor não se move. O primeiro movimento claro trava o eixo: horizontal desliza
  (um disparo por movimento), vertical rola. Só um novo movimento, depois de parar ou de desfazer a
  postura, dispara de novo. A volta da mão com a postura desfeita nunca dispara.
- Zoom e rolagem são suaves (passos menores que um clique da roda). Programas antigos, como o Visualizador
  de Fotos clássico, só aceitam cliques inteiros: para eles há a ação `RODA`, ou `TECLAS`, com um atalho
  por sentido.
- Dois dedos nas duas mãos: zoom. Tem prioridade sobre deslizar e rolar, e soltar uma das mãos não
  pode virar rolagem até a postura ser refeita.
- Punho não move, não clica e não rola. Perder a mão, pausar, parar ou perder a câmera sempre solta
  botões e teclas pressionados.
- Tempos em milissegundos, nunca em quadros: há webcams de 15 a 60 quadros por segundo.

## Privacidade

Nenhuma imagem é gravada ou enviada. O motor só expõe os 21 pontos da mão. A única conexão de rede é
a consulta de versão no GitHub, que pode ser desligada. O MediaPipe fica fixo na 0.10.31, a última que
roda no Windows sem dependências extras e sem enviar métricas ao Google; um teste impede a troca por engano.
