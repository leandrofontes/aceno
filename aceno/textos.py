from __future__ import annotations

import os
from urllib.parse import urlsplit

from . import NOME, SLOGAN
from .contratos import Acao, TipoAcao

_PT: dict[str, str] = {
    "geral.fechar": "Fechar",
    "geral.cancelar": "Cancelar",
    "geral.salvar": "Salvar",
    "geral.apagar": "Apagar",
    "geral.nenhum": "Nenhum",
    "geral.ms": "{valor} ms",
    "geral.imediato": "Imediato",
    "geral.porcento": "{valor}%",
    "geral.falha_ao_salvar": "Ainda não consegui salvar os ajustes: o arquivo está preso ou o disco está cheio. Vou tentar de novo.",

    "menu.nome": "Menu principal",
    "menu.inicio": "Início",
    "menu.gestos": "Gestos",
    "menu.perfis": "Perfis",
    "menu.calibracao": "Calibração",
    "menu.ajustes": "Ajustes",
    "menu.apoiar": "Apoiar no Ko-fi",
    "menu.ligar": "Ligar gestos",
    "menu.pausar": "Pausar gestos",
    "menu.retomar": "Retomar gestos",

    "situacao.parado": "Câmera desligada",
    "situacao.iniciando": "Ligando a câmera…",
    "situacao.ativo": "Câmera ligada, perfil {perfil}",
    "situacao.pausado": "Gestos pausados",
    "situacao.sem_camera": "A câmera não respondeu",
    "situacao.erro": "Algo deu errado",
    "situacao.simulando": "Modo de teste",
    "camera.parado": "Desligada",
    "camera.iniciando": "Ligando…",
    "camera.ativo": "Ligada",
    "camera.pouca_luz": "Ligada, pouca luz",
    "camera.pausado": "Ligada, em pausa",
    "camera.sem_camera": "Sem resposta",
    "camera.erro": "Parada",

    "modo.sem_mao": "Sem mão",
    "modo.mouse": "Mouse",
    "modo.tela": "Tela",
    "modo.pausa": "Pausado",
    "modo.dica.sem_mao": "Mostre a mão para a câmera",
    "modo.dica.mouse": "Mão aberta move o cursor. Junte o polegar e o indicador para clicar",
    "modo.dica.tela": "Dois dedos: mova para os lados, para cima ou para baixo",
    "modo.dica.pausa": "Punho fechado. Abra a mão para continuar",

    "inicio.titulo.parado": "Pronto para começar",
    "inicio.dica.parado": "Ligue os gestos e mostre a mão para a câmera",
    "inicio.titulo.iniciando": "Ligando a câmera",
    "inicio.dica.iniciando": "Leva só alguns segundos",
    "inicio.titulo.pausado": "Gestos pausados",
    "inicio.dica.pausado": "Nada acontece no computador até você retomar",
    "inicio.titulo.sem_camera": "A câmera não respondeu",
    "inicio.dica.sem_camera": "Estou tentando de novo. Confira se ela está conectada e se outro programa não a está usando",
    "inicio.titulo.erro": "Os gestos pararam",
    "inicio.dica.erro": "Tive um erro interno. Tente de novo; se continuar, a pasta do registro, em Ajustes, ajuda a descobrir o motivo",
    "inicio.titulo.sem_mao": "Procurando sua mão",
    "inicio.dica.pouca_luz": "O ambiente está escuro. Acenda uma luz para os gestos ficarem mais precisos",
    "inicio.titulo.mouse": "Modo Mouse",
    "inicio.titulo.tela": "Modo Tela",
    "inicio.titulo.pausa": "Em pausa",
    "inicio.titulo.arrastando": "Arrastando",
    "inicio.dica.arrastando": "Afaste os dedos para soltar",
    "inicio.desligar": "Desligar câmera",
    "inicio.tentar": "Tentar de novo",
    "inicio.agora": "Agora",
    "inicio.camera": "Câmera",
    "inicio.programa": "Programa",
    "inicio.perfil": "Perfil",
    "inicio.modo": "Modo",
    "inicio.editar": "Editar gestos deste perfil",
    "inicio.ultimos": "Últimos gestos",
    "inicio.vazio": "Os gestos reconhecidos aparecem aqui.",
    "inicio.simulado": "teste",
    "inicio.lembrete": "O essencial",
    "tempo.agora": "agora",
    "tempo.segundos": "há {n} s",
    "tempo.minutos": "há {n} min",

    "indicador.teste": "Teste: {gesto}",
    "indicador.erro": "Abra o Aceno para tentar de novo",
    "falha.abrir": "Não consegui abrir {nome}",
    "falha.outra": "Não consegui fazer “{nome}”",
    "falha.dica": "Confira a ação deste gesto",

    "gestos.perfil": "Perfil",
    "gestos.lista": "Lista de gestos",
    "gestos.anteriores": "Ver gestos anteriores",
    "gestos.proximos": "Ver próximos gestos",
    "gestos.ligado": "Usar este gesto",
    "gestos.acao": "Ação em {perfil}",
    "gestos.escolher_acao": "Escolher a ação",
    "gestos.por_programa": "Em cada programa",
    "gestos.outro_programa": "Outro programa…",
    "gestos.confirmacao": "Tempo para confirmar",
    "gestos.sensibilidade": "Sensibilidade",
    "gestos.intervalo": "Espera até repetir",
    "gestos.leitura": "Como a mão é lida",
    "gestos.testar": "Testar na câmera",
    "gestos.parar_teste": "Parar o teste",
    "gestos.gravar": "Adicionar gesto",
    "gestos.todos": "Todos os gestos",
    "gestos.origem.geral": "Vale para todos os programas sem perfil próprio.",
    "gestos.origem.igual": "Igual ao perfil Geral.",
    "gestos.origem.proprio": "Personalizado neste perfil.",
    "gestos.voltar_geral": "Voltar ao Geral",
    "gestos.fixo.titulo": "Este gesto é fixo",
    "gestos.fixo.mover": "A mão aberta sempre move o cursor. Aqui você ajusta como ele responde, em todos os programas.",
    "gestos.fixo.clique": "Encostar os dedos clica. Duas vezes seguidas é o clique duplo, e segurar arrasta.",
    "gestos.fixo.direito": "Encostar o polegar no dedo médio abre o menu do botão direito.",
    "gestos.fixo.pausa": "O punho fechado sempre pausa. É o jeito rápido de parar tudo sem usar o teclado.",
    "gestos.mostrando": "Exemplo do movimento. Mostre a mão para comparar",
    "gestos.testando": "Teste ligado: nada é acionado no computador",
    "gestos.reconhecido": "Reconhecido: {acao}",
    "gestos.igual": "Sua mão está igual ao gesto",
    "gestos.outro": "Lido como {gesto}",
    "gestos.corrigir.esticar": "Estique o {dedo}",
    "gestos.corrigir.dobrar": "Dobre o {dedo}",
    "gestos.corrigir.encostar": "Encoste o polegar no {dedo}",
    "gestos.duas_maos": "Mostre as duas mãos",
    "gestos.desligado": "Desligado",
    "gestos.apagar": "Apagar gesto",
    "gestos.apagar.texto": "O gesto “{nome}” será apagado de todos os perfis. Não dá para desfazer.",
    "gestos.renomear": "Nome do gesto",
    "dedo.0": "Polegar",
    "dedo.1": "Indicador",
    "dedo.2": "Médio",
    "dedo.3": "Anelar",
    "dedo.4": "Mínimo",
    "dedo.esticado": "Esticado",
    "dedo.dobrado": "Dobrado",
    "dedo.pinca": "Pinça",
    "dedo.sem": "Sem mão",

    "gesto.mover": "Mover cursor",
    "gesto.mover.dica": "Mão aberta",
    "gesto.clique": "Clicar",
    "gesto.clique.dica": "Pinça com o indicador. Segure para arrastar",
    "gesto.direito": "Clique direito",
    "gesto.direito.dica": "Pinça com o dedo médio",
    "gesto.deslizar_esquerda": "Deslizar à esquerda",
    "gesto.deslizar_esquerda.dica": "Dois dedos, mão para a esquerda",
    "gesto.deslizar_direita": "Deslizar à direita",
    "gesto.deslizar_direita.dica": "Dois dedos, mão para a direita",
    "gesto.rolar": "Rolar",
    "gesto.rolar.dica": "Dois dedos, mão para cima ou para baixo",
    "gesto.zoom": "Zoom",
    "gesto.zoom.dica": "Dois dedos nas duas mãos, afaste ou aproxime",
    "gesto.pausa": "Pausar",
    "gesto.pausa.dica": "Punho fechado",
    "gesto.joia": "Joinha",
    "gesto.joia.dica": "Polegar para cima",
    "gesto.tres_dedos": "Três dedos",
    "gesto.tres_dedos.dica": "Indicador, médio e anelar",
    "gesto.quatro_dedos": "Quatro dedos",
    "gesto.quatro_dedos.dica": "Mão aberta com o polegar dobrado sobre a palma",
    "gesto.rock": "Rock",
    "gesto.rock.dica": "Indicador e mínimo",
    "gesto.proprio.dica": "Gesto gravado por você",

    "acao.titulo": "Ação de “{gesto}”",
    "acao.aba.prontas": "Prontas",
    "acao.aba.atalho": "Atalho",
    "acao.aba.teclas": "Teclas",
    "acao.aba.abrir": "Programa ou site",
    "acao.continuo.dica": "Se o gesto não funcionar num programa mais antigo, experimente “Roda do mouse, clique a "
                          "clique”. Se ele usa teclas próprias, escolha-as na aba Teclas.",
    "acao.teclas.dica": "Escolha uma tecla ou combinação para cada sentido. Ela se repete enquanto a mão anda.",
    "acao.teclas.zoom.mais": "Ao afastar as mãos",
    "acao.teclas.zoom.menos": "Ao aproximar as mãos",
    "acao.teclas.rolar.mais": "Mão para cima",
    "acao.teclas.rolar.menos": "Mão para baixo",
    "acao.aba.sequencia": "Sequência",
    "acao.abas": "Tipo de ação",
    "acao.usar": "Usar esta ação",
    "acao.atalho.dica": "Clique em Gravar e aperte a combinação. Para atalhos com a tecla Windows ou Alt + Tab, "
                        "marque as teclas abaixo e grave só a última.",
    "acao.atalho.gravar": "Gravar",
    "acao.atalho.gravando": "Aperte as teclas…",
    "acao.atalho.vazio": "Nenhuma tecla ainda",
    "acao.atalho.campo": "Atalho escolhido",
    "acao.abrir.dica": "Escolha um programa, um arquivo ou cole o endereço de um site.",
    "acao.abrir.campo": "Endereço ou caminho",
    "acao.abrir.exemplo": "Ex.: youtube.com ou C:\\Programas\\app.exe",
    "acao.abrir.procurar": "Procurar no computador",
    "acao.abrir.invalido": "Não encontrei esse arquivo. Para sites, comece com https://",
    "acao.abrir.janela": "Escolher programa ou arquivo",
    "acao.sequencia.dica": "Os atalhos são enviados na ordem, um depois do outro.",
    "acao.sequencia.adicionar": "Adicionar atalho",
    "acao.sequencia.vazia": "Grave o primeiro atalho e toque em Adicionar.",
    "acao.sequencia.subir": "Mover para cima",
    "acao.sequencia.descer": "Mover para baixo",
    "acao.sequencia.tirar": "Tirar da sequência",
    "grupo.basico": "Geral",
    "grupo.navegar": "Páginas e fotos",
    "grupo.janelas": "Janelas",
    "grupo.midia": "Mídia e volume",
    "grupo.tela": "Tela",
    "grupo.edicao": "Edição",

    "gravar.titulo": "Adicionar gesto",
    "gravar.nome": "Nome do gesto",
    "gravar.exemplo": "Ex.: Mão de lado",
    "gravar.dica": "Escolha uma posição parada e fácil de repetir. Só a posição dos dedos é guardada, nunca a imagem.",
    "gravar.comecar": "Começar",
    "gravar.de_novo": "Gravar de novo",
    "gravar.prepare": "Prepare a mão",
    "gravar.parada": "Mantenha a mão parada",
    "gravar.sem_mao": "Não vi sua mão. Tente de novo mais perto do centro da câmera.",
    "gravar.instavel": "A mão se mexeu durante a gravação. Tente de novo segurando firme.",
    "gravar.pronto": "Ficou bom. Dê um nome e salve.",
    "gravar.parecido": "Parecido com “{gesto}”, os dois podem se confundir. Melhor gravar outra posição.",
    "gravar.ocupada": "Essa posição já é usada por “{gesto}”. Grave outra posição.",
    "gravar.ja_existe": "Essa posição já vem pronta no Aceno: “{gesto}”. É só usar e escolher o que ela faz.",
    "gravar.usar": "Usar “{gesto}”",
    "gravar.salvar_mesmo": "Salvar mesmo assim",
    "gravar.salvo": "Gesto “{nome}” salvo. Agora escolha a ação dele.",
    "gravar.limite": "Você já tem {limite} gestos gravados, que é o máximo. Apague um para gravar outro.",
    "gravar.sem_nome": "Gesto {n}",

    "perfis.titulo": "Perfis",
    "perfis.dica": "O perfil muda sozinho conforme o programa que está na frente",
    "perfis.novo": "Novo perfil",
    "perfis.importar": "Importar",
    "perfis.nome": "Nome do perfil",
    "perfis.novo_nome": "Perfil {n}",
    "perfis.geral.explica": "O Geral vale para todos os programas que não têm perfil próprio. Os outros perfis partem dele.",
    "perfis.programas": "Programas",
    "perfis.sem_programas": "Nenhum programa ainda. Sem isso, o perfil não entra em uso sozinho.",
    "perfis.todos": "Todos os outros programas",
    "perfis.adicionar": "Adicionar programa",
    "perfis.tirar": "Tirar {programa}",
    "perfis.exportar": "Exportar",
    "perfis.apagar": "Apagar perfil",
    "perfis.apagar.texto": "O perfil “{nome}” e os gestos personalizados nele serão apagados. Não dá para desfazer.",
    "perfis.gestos.0": "Igual ao Geral",
    "perfis.gestos.1": "1 gesto personalizado",
    "perfis.gestos.n": "{n} gestos personalizados",
    "perfis.gestos.geral": "{n} gestos ligados",
    "perfis.em_uso": "Em uso agora",
    "perfis.editar_gestos": "Editar gestos",
    "perfis.filtro": "Perfil do Aceno (*.json)",
    "perfis.exportado": "Perfil exportado.",
    "perfis.importado": "Perfil “{nome}” importado.",
    "perfis.falha_exportar": "Não consegui gravar o arquivo nessa pasta.",
    "perfis.falha_importar": "Não consegui importar este perfil. Nada foi alterado.",
    "perfis.limite": "Você já tem {limite} perfis, que é o máximo. Apague um para continuar.",
    "perfis.limite_gestos": "Não cabe: o Aceno guarda até {limite} gestos gravados. Apague alguns e importe de novo.",
    "perfis.arquivo_invalido": "Este arquivo não é um perfil do Aceno ou está danificado.",
    "perfis.confirmar_importar": "Importar “{nome}”?",
    "perfis.perigosas": "Este perfil abre programas ou sites, ou aperta teclas que podem rodar comandos. Importe só se você confia em quem o enviou.",
    "perfis.programa_em_outro": "{programa} já estava em “{perfil}” e passou para este perfil.",
    "programas.titulo": "Adicionar programa",
    "programas.abertos": "Abertos agora",
    "programas.procurando": "Procurando…",
    "programas.nenhum": "Nenhum outro programa aberto.",
    "programas.escolher": "Escolher outro arquivo .exe",
    "programas.filtro": "Programas (*.exe)",

    "calibracao.titulo": "Calibração",
    "calibracao.dica": "Ajusta o alcance do movimento ao seu lugar. Leva menos de um minuto",
    "calibracao.passo.1": "Alcance",
    "calibracao.passo.2": "Pinça",
    "calibracao.passo.3": "Pronto",
    "calibracao.intro.titulo": "Antes de começar",
    "calibracao.intro.texto": "Sente como você costuma usar o computador, com a mão visível para a câmera. "
                              "Você vai passar a mão pelos quatro lados e fazer três pinças. Nada é acionado enquanto isso.",
    "calibracao.comecar": "Começar",
    "calibracao.area.titulo": "Passe a mão pelos cantos",
    "calibracao.area.texto": "Com a mão aberta, vá até onde for confortável em cima, embaixo e dos dois lados. "
                             "Não precisa esticar o braço.",
    "calibracao.area.abra": "Abra a mão para continuar",
    "calibracao.area.pronto": "Usar este alcance",
    "calibracao.area.pequeno": "O movimento ainda está curto. Vá um pouco mais longe nos quatro lados.",
    "calibracao.area.refazer": "Recomeçar",
    "calibracao.pinca.titulo": "Faça três pinças",
    "calibracao.pinca.texto": "Encoste o polegar no indicador e solte, três vezes. Se não contar, aumente a sensibilidade.",
    "calibracao.pinca.contagem": "{n} de 3",
    "calibracao.pinca.pular": "Continuar assim mesmo",
    "calibracao.fim.titulo": "Calibração pronta",
    "calibracao.fim.texto": "O cursor alcança a tela toda dentro da área marcada. Salve para começar a usar.",
    "calibracao.salvar": "Salvar calibração",
    "calibracao.salva": "Calibração salva.",
    "calibracao.cancelada": "Nada foi alterado.",
    "calibracao.padrao": "Voltar ao alcance padrão",
    "calibracao.atual": "A área marcada é o alcance atual: ela cobre a tela toda",
    "calibracao.lado.0": "Esquerda",
    "calibracao.lado.1": "Em cima",
    "calibracao.lado.2": "Direita",
    "calibracao.lado.3": "Embaixo",

    "ajustes.titulo": "Ajustes",
    "ajustes.dica": "Tudo é salvo na hora",
    "ajustes.camera": "Câmera e mão",
    "ajustes.qual_camera": "Câmera",
    "ajustes.camera_n": "Câmera {n}",
    "ajustes.procurando": "Procurando câmeras…",
    "ajustes.procurar_cameras": "Procurar câmeras de novo",
    "ajustes.mao": "Mão que controla",
    "ajustes.direita": "Direita",
    "ajustes.esquerda": "Esquerda",
    "ajustes.calibrar": "Calibrar o alcance",
    "ajustes.cursor": "Cursor",
    "ajustes.velocidade": "Velocidade",
    "ajustes.devagar": "Mais devagar",
    "ajustes.rapido": "Mais rápido",
    "ajustes.suavidade": "Suavidade",
    "ajustes.direto": "Responde na hora",
    "ajustes.suave": "Sem tremer",
    "ajustes.pinca": "Sensibilidade da pinça",
    "ajustes.pinca.firme": "Dedos bem juntos",
    "ajustes.pinca.leve": "Clica com folga",
    "ajustes.inverter": "Inverter rolagem",
    "ajustes.inverter.dica": "Desligado, a mão para cima sobe a barra de rolagem",
    "ajustes.tela": "Na tela",
    "ajustes.indicador": "Indicador flutuante",
    "ajustes.indicador.dica": "Mostra o modo e o último gesto sobre qualquer programa",
    "ajustes.posicao": "Posição do indicador",
    "ajustes.superior_esquerdo": "Em cima, à esquerda",
    "ajustes.superior_direito": "Em cima, à direita",
    "ajustes.inferior_esquerdo": "Embaixo, à esquerda",
    "ajustes.inferior_direito": "Embaixo, à direita",
    "ajustes.mao_3d": "Mão 3D sobre a tela",
    "ajustes.mao_3d.dica": "Uma mão translúcida acompanha o cursor. Usa mais a placa de vídeo",
    "ajustes.windows": "Início",
    "ajustes.iniciar_ligado": "Ligar a câmera ao abrir",
    "ajustes.iniciar_ligado.dica": "Se desligar, o Aceno abre e espera você ligar os gestos",
    "ajustes.com_windows": "Iniciar com o Windows",
    "ajustes.com_windows.dica": "Abre direto na bandeja, sem mostrar a janela",
    "ajustes.com_windows.falha": "O Windows não deixou mudar esse ajuste.",
    "ajustes.tutorial": "Rever o tutorial",
    "ajustes.versao": "Versão {versao}",
    "ajustes.atualizacao": "Avisar sobre versões novas",
    "ajustes.atualizacao.dica": "Consulta só o número da versão no GitHub",
    "ajustes.privacidade": "Privacidade",
    "ajustes.privacidade.texto": "Nenhuma imagem da câmera é gravada ou enviada. O Aceno usa só a posição de 21 pontos "
                                 "da mão, calculada no seu computador. A única conexão é a consulta de versão, que você "
                                 "pode desligar.",
    "ajustes.codigo": "Código do Aceno",
    "ajustes.registro": "Algo não funciona?",
    "ajustes.registro.texto": "O Aceno anota os erros num arquivo no seu computador, sem imagens nem nomes de arquivos. "
                              "Você pode anexá-lo ao pedir ajuda.",
    "ajustes.registro.abrir": "Abrir pasta do registro",
    "ajustes.registro.falha": "Não consegui abrir a pasta do registro.",
    "ajustes.apoio.texto": "O Aceno é gratuito e de código aberto. Se ele ajuda no seu dia, você pode apoiar.",

    "atualizar.procurar": "Procurar atualização",
    "atualizar.procurando": "Procurando…",
    "atualizar.em_dia": "Você já tem a versão mais nova.",
    "atualizar.nova": "Versão {versao} disponível",
    "atualizar.instalar": "Instalar {versao}",
    "atualizar.pagina": "Ver a versão {versao}",
    "atualizar.pergunta": "Instalar a versão {versao}?",
    "atualizar.texto": "O download tem {tamanho} MB e vem da página oficial no GitHub. O Aceno fecha e abre de novo no final.",
    "atualizar.baixando": "Baixando… {valor}%",
    "atualizar.reabrindo": "Pronto. Abrindo a versão nova…",
    "atualizar.troca_incompleta": "A troca parou no meio. Antes de fechar o Aceno, abra a pasta dele e renomeie "
                                 "Aceno.exe.novo para Aceno.exe.",
    "atualizar.nao_abriu.titulo": "A versão nova não abriu",
    "atualizar.nao_abriu": "Ela já está instalada, mas o Windows não deixou abri-la agora. O Aceno vai fechar. Abra-o de "
                           "novo pelo ícone; se não abrir, veja se o antivírus o bloqueou.",
    "atualizar.fechar": "Fechar o Aceno",
    "atualizar.nenhuma": "Nenhuma versão publicada ainda.",
    "atualizar.github": "O GitHub não respondeu como esperado. Tente mais tarde.",
    "atualizar.sem_internet": "Não consegui conectar. Confira a internet.",
    "atualizar.incompleta": "A versão publicada está incompleta. Tente mais tarde.",
    "atualizar.corrompida": "O download veio diferente do original e foi descartado.",
    "atualizar.falhou": "O download falhou. Confira a internet.",
    "atualizar.sem_permissao": "Sem permissão para trocar o programa nessa pasta. Mova o Aceno para outra pasta.",

    "tutorial.pular": "Pular tutorial",
    "tutorial.passo": "Passo {n} de {total}",
    "tutorial.0.titulo": "Suas mãos no comando",
    "tutorial.0.texto": "Em cerca de um minuto você aprende a mover, clicar e rolar sem tocar no mouse.",
    "tutorial.0.privacidade": "Nenhuma imagem é gravada ou enviada. A câmera serve só para achar a posição da mão, "
                              "aqui no seu computador.",
    "tutorial.0.botao": "Ligar a câmera e começar",
    "tutorial.1.titulo": "Mova com a mão aberta",
    "tutorial.1.texto": "Leve o ponto do meio da palma até cada marca. É esse ponto que move o cursor.",
    "tutorial.2.titulo": "Clique com uma pinça",
    "tutorial.2.texto": "Encoste o polegar no indicador e solte. Faça duas vezes. Se segurar, você arrasta.",
    "tutorial.3.titulo": "Role com dois dedos",
    "tutorial.3.texto": "Estique só o indicador e o médio e mova a mão para cima ou para baixo. A barra de rolagem vai junto.",
    "tutorial.3.invertida": "Estique só o indicador e o médio e mova a mão para cima ou para baixo. A barra de rolagem vai no "
                            "sentido contrário, como você escolheu em Ajustes.",
    "tutorial.4.titulo": "Tudo pronto",
    "tutorial.4.texto": "Para pausar a qualquer momento, feche o punho. O Aceno continua na bandeja, perto do relógio, "
                        "quando você fecha a janela.",
    "tutorial.4.botao": "Começar a usar",
    "tutorial.treino": "É só um treino: nada é acionado no computador.",
    "tutorial.procurando": "Mostre a mão para a câmera",
    "tutorial.muito_bem": "Muito bem",
    "tutorial.contagem": "{n} de {total}",
    "tutorial.proximo": "Próximo",
    "tutorial.pular_passo": "Pular este passo",

    "bandeja.abrir": "Abrir o Aceno",
    "bandeja.sair": "Sair",
    "bandeja.aviso.titulo": "O Aceno continua ligado",
    "bandeja.aviso": "Ele fica aqui na bandeja. Clique no ícone para abrir ou sair.",
    "bandeja.nova_versao": "Versão {versao} disponível. Clique para ver.",
}

IDIOMAS = {"pt": _PT}
_atual = _PT


def t(chave: str, **dados) -> str:
    texto = _atual[chave]
    return texto.format(**dados) if dados else texto


def tem(chave: str) -> bool:
    return chave in _atual


def titulo_da_janela() -> str:
    return f"{NOME} – {SLOGAN}"


def slogan() -> str:
    return SLOGAN


def nome_gesto(gesto_id: str, proprios=()) -> str:
    proprio = next((g for g in proprios if g.id == gesto_id), None)
    return proprio.nome if proprio else _atual.get(f"gesto.{gesto_id}", gesto_id)


def dica_gesto(gesto_id: str) -> str:
    return _atual.get(f"gesto.{gesto_id}.dica", _atual["gesto.proprio.dica"])


def _atalho(valor: str) -> Acao:
    return Acao(TipoAcao.ATALHO, valor)


ACOES_PRONTAS: tuple[tuple[str, str, str, Acao], ...] = (
    ("navegar", "pagina", "Seta direita", _atalho("right")),
    ("navegar", "seta_esquerda", "Seta esquerda", _atalho("left")),
    ("navegar", "seta_direita", "Avançar página", _atalho("alt+right")),
    ("navegar", "desfazer", "Voltar página", _atalho("alt+left")),
    ("navegar", "seta_baixo", "Descer uma tela", _atalho("pagedown")),
    ("navegar", "seta_cima", "Subir uma tela", _atalho("pageup")),
    ("navegar", "atualizar", "Atualizar página", _atalho("f5")),
    ("navegar", "janela", "Próxima aba", _atalho("ctrl+tab")),
    ("navegar", "janela", "Aba anterior", _atalho("ctrl+shift+tab")),
    ("navegar", "fechar", "Fechar aba", _atalho("ctrl+w")),
    ("midia", "midia", "Tocar ou pausar", _atalho("playpause")),
    ("midia", "seta_direita", "Próxima faixa", _atalho("nexttrack")),
    ("midia", "seta_esquerda", "Faixa anterior", _atalho("prevtrack")),
    ("midia", "volume", "Aumentar volume", _atalho("volumeup")),
    ("midia", "volume", "Diminuir volume", _atalho("volumedown")),
    ("midia", "volume", "Silenciar", _atalho("volumemute")),
    ("janelas", "janela", "Trocar de janela", _atalho("alt+tab")),
    ("janelas", "perfis", "Ver todas as janelas", _atalho("win+tab")),
    ("janelas", "inicio", "Mostrar área de trabalho", _atalho("win+d")),
    ("janelas", "seta_baixo", "Minimizar janela", _atalho("win+down")),
    ("janelas", "seta_cima", "Maximizar janela", _atalho("win+up")),
    ("tela", "calibracao", "Capturar parte da tela", _atalho("win+shift+s")),
    ("tela", "camera", "Capturar a tela toda", _atalho("win+printscreen")),
    ("tela", "zoom", "Tela cheia", _atalho("f11")),
    ("tela", "privacidade", "Bloquear o computador", _atalho("win+l")),
    ("edicao", "sequencia", "Copiar", _atalho("ctrl+c")),
    ("edicao", "sequencia", "Colar", _atalho("ctrl+v")),
    ("edicao", "desfazer", "Desfazer", _atalho("ctrl+z")),
    ("edicao", "confere", "Confirmar (Enter)", _atalho("enter")),
    ("edicao", "fechar", "Cancelar (Esc)", _atalho("esc")),
)
ACAO_NENHUMA = ("basico", "nenhuma", "Nenhuma", Acao())
ACOES_CONTINUAS: tuple[tuple[str, str, str, Acao], ...] = (
    ("basico", "rolagem", "Rolar a página", Acao(TipoAcao.ROLAGEM)),
    ("basico", "zoom", "Zoom", Acao(TipoAcao.ZOOM)),
    ("basico", "volume", "Volume", Acao(TipoAcao.VOLUME)),
    ("basico", "mouse", "Roda do mouse, clique a clique", Acao(TipoAcao.RODA)),
)

_TECLAS = {
    "ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Windows", "left": "Seta esquerda", "right": "Seta direita",
    "up": "Seta para cima", "down": "Seta para baixo", "enter": "Enter", "esc": "Esc", "space": "Espaço", "tab": "Tab",
    "backspace": "Backspace", "delete": "Delete", "insert": "Insert", "home": "Home", "end": "End",
    "pageup": "Page Up", "pagedown": "Page Down", "printscreen": "Print Screen", "playpause": "Tocar/pausar",
    "nexttrack": "Próxima faixa", "prevtrack": "Faixa anterior", "volumeup": "Volume +", "volumedown": "Volume -",
    "volumemute": "Mudo", "apps": "Menu", "add": "+", "subtract": "-", "multiply": "*", "divide": "/",
    "browserback": "Voltar", "browserforward": "Avançar",
}
_APELIDOS = {"control": "ctrl", "ctrlleft": "ctrl", "ctrlright": "ctrl", "escape": "esc", "return": "enter",
             "pgup": "pageup", "pgdn": "pagedown", "winleft": "win", "winright": "win", "prtsc": "printscreen",
             "prtscr": "printscreen", "prntscrn": "printscreen", "del": "delete", "altleft": "alt",
             "shiftleft": "shift"}


def _partes(atalho: str) -> list[str]:
    if atalho.endswith("++"):
        atalho = atalho[:-1] + "add"
    return [_APELIDOS.get(p, p) for p in (q.strip().lower() for q in atalho.split("+")) if p]


def nome_atalho(atalho: str) -> str:
    return " + ".join(_TECLAS.get(p, p.upper() if len(p) <= 3 else p.capitalize()) for p in _partes(atalho))


def _igual(a: Acao, b: Acao) -> bool:
    if a.tipo is not b.tipo:
        return False
    if a.tipo is TipoAcao.ATALHO:
        return set(_partes(a.valor)) == set(_partes(b.valor))
    return a.valor == b.valor


def acao_pronta(acao: Acao):
    return next((a for a in (ACAO_NENHUMA, *ACOES_CONTINUAS, *ACOES_PRONTAS) if _igual(a[3], acao)), None)


def nome_acao(acao: Acao) -> str:
    pronta = acao_pronta(acao)
    if pronta:
        return pronta[2]
    if acao.tipo is TipoAcao.ATALHO:
        return nome_atalho(acao.valor)
    if acao.tipo is TipoAcao.SEQUENCIA:
        return ", ".join(nome_atalho(a) for a in acao.valor.split(", "))
    if acao.tipo is TipoAcao.TECLAS:
        return " / ".join(nome_atalho(a) for a in acao.valor.split(", "))
    if acao.tipo is TipoAcao.ABRIR:
        return f"Abrir {_destino(acao.valor)}"
    return ACAO_NENHUMA[2]


def explicar_falha(acao: Acao) -> tuple[str, str]:
    if acao.tipo is TipoAcao.ABRIR:
        return t("falha.abrir", nome=_destino(acao.valor)), t("falha.dica")
    return t("falha.outra", nome=nome_acao(acao)), t("falha.dica")


_O_QUE_FAZ = {
    "win+r": "abre a janela Executar, que roda qualquer comando", "win": "abre o menu Iniciar",
    "ctrl+esc": "abre o menu Iniciar", "win+s": "abre a pesquisa do Windows", "win+q": "abre a pesquisa do Windows",
    "win+x": "abre o menu de administração do Windows", "win+e": "abre o Explorador de Arquivos",
    "enter": "confirma com Enter", "ctrl+v": "cola o que estiver copiado", "shift+insert": "cola o que estiver copiado",
}
_FAZ = {frozenset(chave.split("+")): texto for chave, texto in _O_QUE_FAZ.items()}


def explicar_acao(acao: Acao) -> str:
    if acao.tipo is TipoAcao.ABRIR:
        site = acao.valor.lower().startswith(("http://", "https://"))
        return f"Abre o site {_destino(acao.valor)}" if site else f"Abre o programa ou arquivo {_destino(acao.valor)}"
    if acao.tipo is TipoAcao.TECLAS:
        ida, volta = (explicar_acao(Acao(TipoAcao.ATALHO, a)) for a in acao.valor.split(", "))
        return f"Num sentido: {ida[:1].lower() + ida[1:]}. No outro: {volta[:1].lower() + volta[1:]}"
    if acao.tipo not in (TipoAcao.ATALHO, TipoAcao.SEQUENCIA):
        return nome_acao(acao)
    feitos, digitado = [], ""
    for atalho in (*acao.valor.split(", "), None):
        partes = _partes(atalho) if atalho else []
        letra = " " if partes == ["space"] else partes[0] if len(partes) == 1 and len(partes[0]) == 1 else ""
        if letra:
            digitado += letra
            continue
        if digitado:
            feitos.append(f"digita “{digitado}”")
            digitado = ""
        if atalho:
            feitos.append(_FAZ.get(frozenset(partes)) or f"aperta {nome_atalho(atalho)}")
    texto = ", depois ".join(feitos)
    return texto[:1].upper() + texto[1:]


def _destino(valor: str) -> str:
    if valor.lower().startswith(("http://", "https://")):
        return (urlsplit(valor).hostname or valor).removeprefix("www.")
    return os.path.splitext(os.path.basename(valor.replace("\\", "/")))[0] or valor


def icone_acao(acao: Acao) -> str:
    pronta = acao_pronta(acao)
    if pronta:
        return pronta[1]
    return {TipoAcao.ATALHO: "teclado", TipoAcao.TECLAS: "teclado", TipoAcao.SEQUENCIA: "sequencia", TipoAcao.ABRIR: "abrir"}.get(acao.tipo, "nenhuma")


_PROGRAMAS = {
    "chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge", "firefox.exe": "Firefox", "brave.exe": "Brave",
    "opera.exe": "Opera", "photos.exe": "Fotos", "microsoft.photos.exe": "Fotos", "powerpnt.exe": "PowerPoint",
    "winword.exe": "Word", "excel.exe": "Excel", "explorer.exe": "Explorador de Arquivos", "vlc.exe": "VLC",
    "spotify.exe": "Spotify", "code.exe": "VS Code", "acrobat.exe": "Adobe Acrobat", "acrord32.exe": "Adobe Reader",
    "notepad.exe": "Bloco de Notas", "netflix.exe": "Netflix", "microsoft.media.player.exe": "Media Player",
    "soffice.bin": "LibreOffice", "vivaldi.exe": "Vivaldi", "discord.exe": "Discord", "steam.exe": "Steam",
    "photoviewer.dll": "Visualizador de Fotos",
}


def nome_programa(exe: str) -> str:
    if not exe:
        return _atual["geral.nenhum"]
    return _PROGRAMAS.get(exe.lower()) or os.path.splitext(exe)[0].capitalize()
