# Sloth

Lê em voz alta o texto que você selecionar, em português do Brasil, com uma voz neural (Kokoro, voz Dora) que roda na placa de vídeo NVIDIA. Você seleciona o texto em qualquer programa, aperta **Ctrl+Shift+Espaço** e ouve; apertando de novo, para.

**De graça, como está, sem garantia.**

Foi feito para o uso de uma pessoa só e está aqui como está: pode não servir para o seu caso, pode ter defeitos, e ninguém promete corrigi-los. A licença é a MIT, e o texto dela está em `LICENSE`.

## O que precisa

- Windows 11.
- Uma placa de vídeo NVIDIA. Não existe modo para o processador. Foi testado numa máquina só: RTX 4050 com 6 GB.
- Cerca de 2,3 GB para baixar e guardar: cerca de 1,8 GB de bibliotecas (a maior parte é da NVIDIA) e 354 MB da voz.
- Internet apenas durante a instalação. Não precisa de direitos de administrador.
- Uma pasta de instalação sem acentos no caminho. O programa fica em `%LOCALAPPDATA%\Programs\Sloth`, dentro da pasta do seu usuário do Windows; se o nome dela tem acento ou outro caractere especial (por exemplo `C:\Users\João`), a biblioteca que transforma o texto em fala não consegue ler os próprios dados e o programa se fecha na primeira leitura. Por isso o instalador confere isso logo no começo e, nesse caso, para e avisa: esta versão não pode ser instalada nessa pasta.

Enquanto está em uso, o Sloth não abre nenhuma conexão. Só o instalador usa a rede. Uma das bibliotecas que ele usa para rodar o modelo (onnxruntime) tem uma telemetria própria, e o Sloth a desliga assim que carrega a biblioteca; a documentação dela avisa que um evento de partida pode sair antes desse desligamento, e isso não é algo que o Sloth controle.

## Instalar

Abra o PowerShell (o que vem com o Windows) e rode:

```
irm https://raw.githubusercontent.com/osvaldo-mjr/sloth/main/install.ps1 | iex
```

Ele confere se há uma placa NVIDIA e se o caminho da pasta serve, instala o `uv` se faltar, baixa as bibliotecas e a voz (conferindo cada arquivo), faz a voz dizer uma frase na placa (sem tocar), liga o "Abrir com o Windows", cria o atalho **Sloth** no menu Iniciar e abre o programa. Se algum passo falhar, ele diz qual e como rodar de novo; rodar duas vezes não faz mal.

O programa fica em `%LOCALAPPDATA%\Programs\Sloth`.

Se você baixou o projeto e prefere rodar o arquivo, use `powershell -ExecutionPolicy Bypass -File .\install.ps1`. O Windows novo bloqueia arquivos `.ps1` por padrão; o `-ExecutionPolicy Bypass` libera só esta execução e não precisa de direitos de administrador.

## Usar

1. Selecione um texto em qualquer programa.
2. Aperte **Ctrl+Shift+Espaço**. A leitura começa a partir do início da seleção.
3. Apertando de novo durante a leitura, ela para na hora.

Se nada estiver selecionado, ou se a seleção não tiver nada para dizer, toca um som curto e nada é lido.

### Três coisas que vale saber

1. **O Sloth copia a seleção com Ctrl+C.** Num terminal, sem nada selecionado, o Ctrl+C interrompe o que estiver rodando ali. Se isso atrapalha, troque a tecla de cópia por `ctrl+insert`, que os terminais não tratam como interrupção (veja `copy_chord` em Configurações).
2. **Alguns programas copiam mesmo sem seleção.** O VS Code copia a linha onde está o cursor e o Excel copia a célula ativa; o Sloth lê o que vier.
3. **Depois de um aperto em que não havia nada para ler, o que você copiar no segundo seguinte é desfeito.** O Sloth está devolvendo a área de transferência ao que havia antes, caso a cópia que ele pediu chegue atrasada.

O programa vive na bandeja, perto do relógio. Para abrir de novo depois de fechar, use o atalho **Sloth** no menu Iniciar. O menu da bandeja tem:

- **Velocidade**: começa em 1,3.
- **Voz**: entre as vozes em português que o modelo traz.
- **Abrir as pronúncias**: abre o seu arquivo de pronúncias.
- **Ver a última leitura**: o que foi copiado e o que foi dito.
- **Abrir com o Windows**: liga e desliga.
- **Sair**.

O texto é preparado antes de ser lido: pausa em cada quebra de linha, item de lista, título e parágrafo; marcadores de lista não são lidos e os números sim; emoji e enfeites não são lidos; um bloco de código vira "trecho de código"; uma tabela é lida linha a linha.

Nesta versão a voz lê tudo com a voz em português, inclusive o que estiver em inglês.

### Configurações

O arquivo é `%APPDATA%\Sloth\config.json`. Ele é criado, com os valores de partida, na primeira vez que o Sloth abre. O Sloth lê o arquivo uma vez, ao abrir: depois de editar, **feche e abra o Sloth** (pelo menu da bandeja, **Sair**, e depois o atalho no menu Iniciar).

| Chave | Valores | Começa em |
|---|---|---|
| `speed` | número de 0,5 a 2,0 (velocidade da fala) | `1.3` |
| `voice` | nome de uma voz em português do modelo | `"pf_dora"` |
| `language` | idioma da voz | `"pt-br"` |
| `idle_minutes` | 0 ou mais: minutos sem ler até a voz sair da memória da placa | `5` |
| `hotkey` | o atalho, por exemplo `"ctrl+shift+space"`; `ctrl+c` e `ctrl+insert` não são aceitos | `"ctrl+shift+space"` |
| `copy_chord` | `"ctrl+c"` ou `"ctrl+insert"`: as teclas que o Sloth manda para copiar a seleção | `"ctrl+c"` |
| `keep_last_reading` | `true` ou `false`: guardar ou não a última leitura | `true` |
| `pauses_ms` | pausas em milissegundos, cada uma um número inteiro de 0 a 5000 | veja abaixo |

As pausas de `pauses_ms` são `clause` (entre trechos de uma frase) 120, `sentence` (fim de frase) 250, `line` (quebra de linha) 350, `item` (item de lista) 350, `cell` (célula de tabela) 200, `paragraph` (parágrafo) 600, `heading` (título) 800 e `end` (fim do texto) 0. Pode escrever só as que quiser mudar.

Exemplo, para trocar o atalho por Ctrl+Alt+L e deixar os parágrafos mais curtos:

```
{
  "hotkey": "ctrl+alt+l",
  "pauses_ms": { "paragraph": 400 }
}
```

Alterações de velocidade e de voz feitas pelo menu da bandeja também são gravadas nesse arquivo.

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

O registro de funcionamento é `%LOCALAPPDATA%\Sloth\sloth.log`, com até duas cópias mais antigas (`sloth.log.1` e `sloth.log.2`) ao lado, cada uma de até 512 KB. Ele conta o que o programa fez e o que deu errado; **nunca guarda o texto que foi lido**. Se algo não funcionar, é ali que se olha.

Para ler a seleção, o programa a copia como se você tivesse apertado Ctrl+C e depois devolve à área de transferência o que havia antes. Essa cópia entra no histórico da área de transferência do Windows (Win+V), como qualquer cópia. Se você usa a sincronização desse histórico com a nuvem, o texto lido vai junto.

## Desinstalar

Na pasta do programa, no PowerShell:

```
cd $env:LOCALAPPDATA\Programs\Sloth
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

O Windows novo bloqueia arquivos `.ps1` por padrão; o `-ExecutionPolicy Bypass` libera só esta execução e não precisa de direitos de administrador.

Ele fecha o Sloth, tira o "Abrir com o Windows", o atalho do menu Iniciar, a voz e o registro de funcionamento, as bibliotecas, as configurações, a última leitura e a pasta do programa. Não pergunta nada. O seu arquivo `pronuncias.txt` fica, e o final do texto diz onde está.

### O que a desinstalação deixa

Ficam no computador o `uv` (o programa que instala as bibliotecas), o cache dele e o Python que ele tenha baixado, porque você pode usar o `uv` para outras coisas. O cache tem cerca de 2 GB e é onde as bibliotecas realmente ficam: a pasta `.venv` só aponta para lá, então apagá-la libera quase nada. Para tirar tudo isso, no PowerShell, nesta ordem:

```
uv cache clean
Remove-Item -Recurse -Force (uv python dir)
Remove-Item "$env:USERPROFILE\.local\bin\uv.exe", "$env:USERPROFILE\.local\bin\uvx.exe", "$env:USERPROFILE\.local\bin\uvw.exe"
```

O primeiro comando precisa do `uv` ainda instalado, por isso vem antes do último.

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
