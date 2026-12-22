# Sloth

Lê em voz alta o texto que você selecionar, em português do Brasil, com uma voz neural (Kokoro, voz Dora) que roda na placa de vídeo NVIDIA. Você seleciona o texto em qualquer programa, aperta **Ctrl+Shift+Espaço** e ouve; apertando de novo, para.

**De graça, como está, sem garantia.**

Foi feito para o uso de uma pessoa só e está aqui como está: pode não servir para o seu caso, pode ter defeitos, e ninguém promete corrigi-los. A licença é a MIT, e o texto dela está em `LICENSE`.

## O que precisa

- Windows 11.
- Uma placa de vídeo NVIDIA. Não existe modo para o processador. Foi testado numa máquina só: RTX 4050 com 6 GB.
- Cerca de 2,3 GB para baixar e guardar: cerca de 1,8 GB de bibliotecas (a maior parte é da NVIDIA) e 354 MB da voz.
- Internet apenas durante a instalação. Não precisa de direitos de administrador.

Enquanto está em uso, nada sai do computador. Só o instalador usa a rede.

## Instalar

Abra o PowerShell (o que vem com o Windows) e rode:

```
irm https://raw.githubusercontent.com/osvaldo-mjr/sloth/main/install.ps1 | iex
```

Ele confere se há uma placa NVIDIA, instala o `uv` se faltar, baixa as bibliotecas e a voz (conferindo cada arquivo), testa a voz na placa, liga o "Abrir com o Windows", cria o atalho **Sloth** no menu Iniciar e abre o programa. Se algum passo falhar, ele diz qual e como rodar de novo; rodar duas vezes não faz mal.

O programa fica em `%LOCALAPPDATA%\Programs\Sloth`.

Se você baixou o projeto e prefere rodar o arquivo, use `powershell -ExecutionPolicy Bypass -File .\install.ps1`. O Windows novo bloqueia arquivos `.ps1` por padrão; o `-ExecutionPolicy Bypass` libera só esta execução e não precisa de direitos de administrador.

## Usar

1. Selecione um texto em qualquer programa.
2. Aperte **Ctrl+Shift+Espaço**. A leitura começa a partir do início da seleção.
3. Apertando de novo durante a leitura, ela para na hora.

Se nada estiver selecionado, ou se a seleção não tiver nada para dizer, toca um som curto e nada é lido.

O programa vive na bandeja, perto do relógio. Para abrir de novo depois de fechar, use o atalho **Sloth** no menu Iniciar. O menu da bandeja tem:

- **Velocidade**: começa em 1,3.
- **Voz**: entre as vozes em português que o modelo traz.
- **Abrir as pronúncias**: abre o seu arquivo de pronúncias.
- **Ver a última leitura**: o que foi copiado e o que foi dito.
- **Abrir com o Windows**: liga e desliga.
- **Sair**.

O texto é preparado antes de ser lido: pausa em cada quebra de linha, item de lista, título e parágrafo; marcadores de lista não são lidos e os números sim; emoji e enfeites não são lidos; um bloco de código vira "trecho de código"; uma tabela é lida linha a linha.

Nesta versão a voz lê tudo com a voz em português, inclusive o que estiver em inglês.

### Ensinar uma pronúncia

O arquivo `%APPDATA%\Sloth\pronuncias.txt` é seu. Tem uma linha por palavra, no formato `como se escreve = como se fala`:

```
RAM = ram
```

O que você escrever ali vale a partir da próxima leitura, sem reiniciar nada, e vale mais do que as pronúncias que já vêm com o programa. Uma palavra que você não ensinou é dita do jeito que a voz diz.

## O que fica no disco

| O quê | Onde |
|---|---|
| O programa e as bibliotecas | `%LOCALAPPDATA%\Programs\Sloth` (a pasta `.venv` guarda as bibliotecas) |
| A voz (dois arquivos) | `%LOCALAPPDATA%\Sloth\models` |
| Configurações | `%APPDATA%\Sloth\config.json` |
| Suas pronúncias | `%APPDATA%\Sloth\pronuncias.txt` |
| A última leitura | `%APPDATA%\Sloth\ultima-leitura.txt` |

Nenhum áudio é guardado.

Para ler a seleção, o programa a copia como se você tivesse apertado Ctrl+C e depois devolve à área de transferência o que havia antes. Essa cópia entra no histórico da área de transferência do Windows (Win+V), como qualquer cópia. Se você usa a sincronização desse histórico com a nuvem, o texto lido vai junto.

## Desinstalar

Na pasta do programa, no PowerShell:

```
cd $env:LOCALAPPDATA\Programs\Sloth
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

O Windows novo bloqueia arquivos `.ps1` por padrão; o `-ExecutionPolicy Bypass` libera só esta execução e não precisa de direitos de administrador.

Ele fecha o Sloth, tira o "Abrir com o Windows", o atalho do menu Iniciar, a voz, as bibliotecas, as configurações, a última leitura e a pasta do programa. Não pergunta nada. O seu arquivo `pronuncias.txt` fica, e o final do texto diz onde está.

## O que ele usa

Esta lista é só uma cortesia: vale a licença de cada projeto, não o que está escrito aqui.

| Projeto | Para quê | Licença |
|---|---|---|
| onnxruntime-gpu | rodar o modelo na placa | MIT |
| Bibliotecas da NVIDIA (CUDA, cuDNN) | rodar na placa | licença própria da NVIDIA; o instalador as baixa do PyPI e este projeto não as redistribui |
| kokoro-onnx | usar o modelo | MIT |
| Modelo Kokoro | a voz | Apache-2.0 |
| espeak-ng | transformar texto em fonemas | GPL-3.0 |
| pystray | o ícone da bandeja | LGPL-3.0 |
| sounddevice | tocar o som | MIT |
| Pillow | desenhar o ícone | MIT-CMU (HPND) |

## O que pode vir depois

Reconhecer o idioma de cada trecho e ler o inglês com uma segunda voz. Hoje não existe.

## Como foi pensado

O desenho completo e as razões de cada decisão estão em `docs/superpowers/specs/2026-12-22-sloth-design.md`.
