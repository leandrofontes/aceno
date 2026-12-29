# Aceno

**Suas mãos no comando.** Controle o Windows com gestos da mão, usando só a webcam. Gratuito.

![Tela inicial do Aceno, com a mão acompanhada pela webcam](docs/imagens/inicio.png)

## Baixar

1. Baixe o **Aceno.exe** na página de [Releases](../../releases/latest).
2. Abra. Não precisa instalar nada.

> O Windows pode avisar que o aplicativo é desconhecido, porque ele não tem assinatura digital.
> Clique em **Mais informações** e em **Executar assim mesmo**.

## Gestos

| Mão | Faz |
|---|---|
| Aberta | Move o cursor |
| Pinça com o indicador | Clica. Duas rápidas dão duplo clique, segurar e mover arrasta |
| Pinça com o médio | Clique direito |
| Dois dedos, para os lados | Volta ou avança página, foto ou slide |
| Dois dedos, para cima ou para baixo | Rola a página |
| Dois dedos nas duas mãos | Afastar ou aproximar controla o zoom |
| Punho fechado | Pausa |

Joinha, três dedos, quatro dedos e rock vêm desligados. Em **Gestos** você liga, troca a ação de cada um e cria os
seus em **Adicionar gesto**.
Em **Gestos**, a lista **Em cada programa** mostra o que o mesmo gesto faz em cada um: deslizar pode ser a seta no
visualizador de fotos e Page Down no leitor de PDF. **Outro programa…** acrescenta mais um.

![Tela de gestos, com a ação de cada gesto em cada programa](docs/imagens/gestos.png)

## Privacidade

A imagem da webcam é processada no seu computador. Nada é gravado nem enviado. A única conexão é a
procura de versão nova no GitHub, que você pode desligar em **Ajustes**.

## Bom saber

- Luz ajuda muito: no escuro, a webcam fica mais lenta e os gestos menos precisos.
- Deixe a mão inteira aparecendo para a câmera.
- Para controlar programas abertos como administrador, abra o Aceno como administrador.
- Os gestos funcionam no monitor principal.
- Só importe perfis de quem você confia.

## Apoiar

O Aceno é gratuito. Se ele te ajudou, você pode [pagar um café no Ko-fi](https://ko-fi.com/leandrofontes).

## Código-fonte

Para usar o programa, basta o `.exe` acima. Os comandos abaixo são só para quem quer alterar o código
(Python 3.12).

```
python -m pip install -r requirements.txt
python main.py
python main.py --demo
```

`--demo` mostra o programa com mãos simuladas, sem webcam e sem mexer no computador. Para rodar os testes:
`python -m pip install pytest` e `python -m pytest`. A organização do código está em
[docs/ARQUITETURA.md](docs/ARQUITETURA.md).

Para publicar uma versão: altere `VERSAO` em `aceno/__init__.py`, faça o commit e envie a tag
(`git tag v1.0.0` e `git push origin v1.0.0`). O GitHub gera o `.exe` e cria o Release.

## Créditos

O Aceno nasceu do [AI Virtual Mouse Controller](https://github.com/ognistie/ai-virtual-mouse-controller),
de **Guilherme Moraes Franco** (MIT), de onde vêm o rastreamento, os filtros do cursor e a mão 3D.

Também usa [MediaPipe](https://github.com/google-ai-edge/mediapipe) (Apache 2.0),
[OpenCV](https://opencv.org) (Apache 2.0), [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/) (LGPL),
PyAutoGUI (BSD) e as fontes Inter e Outfit (OFL).

## Licença

[MIT](LICENSE)
