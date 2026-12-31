# Sloth

<img src="src/sloth/data/icon/sloth-128.png" width="96" height="96" alt="Sloth's icon: a sloth asleep on a wave of sound">

Reads aloud the text you select with a neural voice (Kokoro) that runs on an NVIDIA graphics card: Brazilian Portuguese in the voice Dora, and a passage written in English in an English voice, Heart to start with. A second voice, Chatterbox, more natural and much heavier on the card, can be added (see "A second voice: Chatterbox" below). You select text in any program, press **Ctrl+Shift+Space** and listen; press it again to stop.

**Free, as is, no warranty.**

It was made for one person's use and is here as it is: it may not suit your case, it may have defects, and nobody promises to fix them. The license is MIT, and its text is in `LICENSE`, with one exception: the folder `voices/chatterbox`, which holds the optional second voice, is under GPL-3.0-only (see "Licenses of the second voice" below).

**The voices speak Portuguese and English.** A passage in Portuguese is read by the Portuguese voice and a passage in English by the English one (see "English passages" below), or both by Chatterbox when it is the voice chosen; a passage in any other language is read as Portuguese. What you read on screen follows the Windows display language: the tray menu, the pronunciations and shortcuts windows, the notices and the installer's and uninstaller's messages are in Portuguese when Windows is in Portuguese, and in English for any other language. Where this README names something you see on screen, it quotes the English label with the Portuguese one beside it.

## What you need

- Windows 11.
- An NVIDIA graphics card. There is no mode for the processor. It was tested on one machine only: an RTX 4050 with 6 GB.
- About 2.3 GB to download and store: about 1.8 GB of libraries (most of it NVIDIA's) and 354 MB for the voice.
- For the second voice, only if you want it: about 3 GB of the card's memory free while it is loaded, about 6 GB more to download and about 8.5 GB more on disk (see "A second voice: Chatterbox" below).
- Internet only during installation. No administrator rights needed.
- Nothing from Microsoft to install first. The libraries need Microsoft's Visual C++ runtime, which a newly installed Windows does not have; it comes with them (the `msvc-runtime` package, Microsoft's own signed files) and stays inside Sloth's folder.
- An install folder with no accented characters in its path. The program lives in `%LOCALAPPDATA%\Programs\Sloth`, inside your Windows user folder. If that folder's name has an accent or another special character (for example `C:\Users\João`), the library that turns text into speech cannot read its own data and the program closes on the first reading. So the installer checks this at the start and, in that case, stops and says that this version cannot be installed in that folder.

While it is in use, Sloth opens no network connection. Only the installers use the network, Sloth's and the second voice's, and the process the second voice runs in opens no connection either. One of the libraries it uses to run the model (onnxruntime) has its own telemetry, and Sloth turns it off as soon as it loads the library. The library's documentation warns that a start-up event may be sent before that happens, and Sloth does not control it.

## Install

Open PowerShell (the one that comes with Windows) and run:

```
irm https://raw.githubusercontent.com/osvaldo-mjr/sloth/main/install.ps1 | iex
```

The installer checks that there is an NVIDIA card and that the folder path is usable, installs `uv` if it is missing, downloads the libraries and the voice (checking each file), has the voice say one sentence on the card (without playing it), makes `Sloth.exe` (see below), turns on **Start with Windows** (*Abrir com o Windows*), creates the **Sloth** shortcut in the Start menu and opens the program. If a step fails, it says which one and how to run it again; running it twice does no harm. If the second voice was added before, the installer updates it too; if not, it ends with the command that adds it.

The program lives in `%LOCALAPPDATA%\Programs\Sloth`.

Sloth is written in Python, so by itself Windows would call it "Python": in the list of apps that start with Windows, on the shortcut and on its notices. To have the name Sloth and its icon there, the installer makes `Sloth.exe`, a launcher that only opens Sloth. It is compiled on your own machine, from `src/sloth/data/launcher.cs`, with the C# compiler that comes with Windows, so no program made elsewhere is downloaded; it is not signed. If it cannot be made, or if an antivirus removes it later, Sloth works the same through `pythonw`: run the installer again to put things back. Task Manager still lists the running process as Python.

If you downloaded the project and prefer to run the file, use `powershell -ExecutionPolicy Bypass -File .\install.ps1`. A stock Windows blocks `.ps1` files by default; `-ExecutionPolicy Bypass` allows this one run only and needs no administrator rights.

## Use

1. Select text in any program.
2. Press **Ctrl+Shift+Space**. Reading starts from the beginning of the selection.
3. Press it again during a reading and it stops at once.

To pause a reading, press **Ctrl+Alt+P**; press it again and the reading goes on from the beginning of the sentence it was saying (in a long sentence, of the part of it that was sounding), not from the middle of a word. A pause in the silence between two sentences goes on with the next one. While paused, **Ctrl+Shift+Space** stops the reading for good, and a new reading replaces it. With nothing being read, Ctrl+Alt+P does nothing.

A paused reading keeps its place until you stop it, start another one or close the program. A word you hear in the pronunciations window does not take its place: the reading waits, paused, and Ctrl+Alt+P goes on with it, even while the word is still sounding. A reading that is sounding when you hear a word there is paused the same way. After `idle_minutes` paused (`chatterbox_idle_minutes` with Chatterbox; see Settings), the voice leaves the card's memory and the reading still waits: going on then waits for the voice to load again. What you teach in the window is used from the next reading; the one that was paused goes on as it was prepared.

The program waits up to 1.5 seconds for the shortcut's keys to be released. If they are still held after that, it plays a short tone and reads nothing.

If nothing is selected, or the selection has nothing to say, a short tone plays and nothing is read. The tone comes half a second after the press: that is how long the program in front is given to copy the selection. A reading never waits that long: it starts as soon as the copy arrives.

Some programs copy the selection by themselves and answer nothing when asked to copy: Claude Code's full-screen terminal copies what you select when you let go of the mouse. So when the press copies nothing, and another program put something on the clipboard in the 30 seconds before the press, that is what is read, and the clipboard is left as it is. It also means that, in any program, a press with nothing selected just after a copy of your own reads that copy instead of sounding the tone.

Any of the three shortcuts can be changed in the **Shortcuts** (*Atalhos*) window, from the tray menu (see "Change a shortcut" below).

To fix how a word is said, select it and press **Ctrl+Alt+F**. The pronunciations window opens on that word, with the spelling it has today on the right when it has one, and the keyboard there, ready for you to type a new spelling, hear it and save it (see "Teach a pronunciation" below). It does not stop or start a reading. A selection of more than one line or more than 40 characters is not taken as a word: the window opens with the left field empty. With nothing selected, or with its keys still held after 1.5 seconds, it opens as the menu item opens it, and no tone plays. Like a reading, it takes what another program copied in the 30 seconds before the press when the press itself copies nothing.

### Three things to know

1. **Sloth copies the selection with Ctrl+C.** In a terminal, with nothing selected, Ctrl+C interrupts whatever is running there. If that gets in your way, change the copy key to `ctrl+insert`, which terminals do not treat as an interrupt (see `copy_chord` under Settings).
2. **Some programs copy even with no selection.** VS Code copies the line the cursor is on and Excel copies the active cell; Sloth reads whatever comes.
3. **After a press that found nothing to read, anything you copy in the next second is undone.** Sloth is putting the clipboard back to what it held before, in case the copy it asked for arrives late.

The program lives in the tray, near the clock. To open it again after closing it, use the **Sloth** shortcut in the Start menu. The tray menu has:

- **Speed** (*Velocidade*): starts at 1.3.
- **Voice** (*Voz*): the voice that reads Portuguese, among the Portuguese voices the Kokoro model includes, and, once it is installed, **Chatterbox (more natural, heavier on the graphics card)** (*Chatterbox (mais natural, usa mais a placa de vídeo)*), which reads both languages.
- **Voice for English** (*Voz para inglês*): the voice that reads a passage written in English, among the 28 American and British voices the model includes, the one in use marked. The first entry, **None: read everything with the Portuguese voice** (*Nenhuma: ler tudo com a voz em português*), turns English reading off. It applies to Kokoro only: with Chatterbox chosen, this submenu is one line that says **Chatterbox reads English itself** (*A Chatterbox lê o inglês ela mesma*).
- **Open pronunciations** (*Abrir as pronúncias*): opens the window where you teach the voice how to say a word (see below).
- **Shortcuts** (*Atalhos*): opens the window where you change the three shortcuts (see below).
- **See the last reading** (*Ver a última leitura*): what was copied and what was said.
- **Start with Windows** (*Abrir com o Windows*): turns it on and off.
- **Quit** (*Sair*).

The text is prepared before it is read: a pause at each line break, list item, heading and paragraph; list markers are not read and numbers are; emoji and decorations are not read; a block of code becomes "trecho de código" ("code snippet"), or "code block" in an English passage; a table is read row by row.

The voice cannot lower its tone for an aside as a person does, so some marks are said in words. In a Portuguese passage, an aside in parentheses is announced as "abre parênteses ... fecha parênteses" ("open parenthesis ... close parenthesis"); `f(x)`, `file(s)`, a list marker such as `a)` or `(1)`, and a smiley are left alone. Quotation marks are never said: what stands between them is read as it is, whether a word, a button name or a whole sentence. A dash is a breath and is never named.

### English passages

The language is told block by block: a paragraph, a heading, a list item or a table row is read whole in one language, so the voice changes only where the text already pauses, never inside a paragraph. An English sentence quoted inside a Portuguese paragraph is read by the Portuguese voice. With Chatterbox chosen the languages are told apart in the same way, and the one voice reads both.

A block is told by the small words each language cannot do without ("the, of, and, is, with" against "o, de, que, não, para"), and accented letters count for Portuguese. An English noun in a Portuguese sentence is not one of those words, so "fiz o deploy do build no GitHub" stays Portuguese. Portuguese wins a doubt: English needs clear evidence. A block too short to say, such as a heading of two words, a short list item or a block of code, takes the language of its neighbours: the block before it, or, for a heading, the block after it, which is what a heading belongs to. A selection of one to three words is read in Portuguese.

An English passage has the same things taken out as a Portuguese one: emoji, decorations, markdown, addresses and list markers. What is said in words is said in English: an amount of money ("$9,000" is "9000 dollars", "$2.5M" is "2.5 million dollars", and euros, pounds and reais alike), a date, month first ("12/25/2026" and "2026-12-25" are "December 25, 2026"), an aside in parentheses ("open parenthesis ... close parenthesis") and a block of code ("code block"). Clock times, sizes and other numbers are left as written, which the English voice reads right. There is no English pronunciation table: the pronunciations you teach are Portuguese spellings, and they apply to Portuguese passages only.

To read everything with the Portuguese voice, as before English was read, choose **None** in **Voice for English**, or set `english_voice` to `""`. This is for Kokoro: Chatterbox always reads an English passage as English.

### A second voice: Chatterbox

Kokoro is fast and light, and sounds like a machine. Chatterbox Multilingual V3, by Resemble AI, sounds more natural and asks much more of the card. It is optional: Sloth installs and works without it. Its authors retired it in August 2026: their README calls it retired research that is no longer maintained, kept as an archive.

Every figure in this section was measured on one machine, an RTX 4050 Laptop with 6 GB and Windows 11, with the card shared with other programs. Another card will give other figures.

| | Kokoro | Chatterbox |
|---|---|---|
| Memory it holds on the card | about 0.3 GB | about 2.6 GB, 2.8 GB at its peak |
| First sound after the press | 0.13 to 0.3 s | about 2 s, up to about 3 s when the text opens with a long sentence (computed from the voice's measured cost, not timed) |

**What it needs.** An NVIDIA card with about 3 GB of memory free while the voice is loaded; about 6 GB to download (about 2.7 GB of libraries and 3.2 GB of model); and about 8.5 GB on disk (5.2 GB of libraries and 3.2 GB of model). Internet only while installing.

**Add it.** With Sloth installed, in PowerShell:

```
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Programs\Sloth\voices\chatterbox\install.ps1"
```

It checks the card and the free disk, closes Sloth if it is open, installs the voice's libraries in an environment of their own, downloads the model and a sample voice (checking each file), has the voice say one sentence on the card (without playing it) and opens Sloth again if it was open. If a step fails, it says which one and how to run it again. It needs no administrator rights, and running it twice does no harm. Running Sloth's own installer again later updates both.

**Choose it.** In the tray menu, **Voice** (*Voz*) lists **Chatterbox (more natural, heavier on the graphics card)** (*Chatterbox (mais natural, usa mais a placa de vídeo)*) once it is installed. Only the chosen voice is on the card: choosing a Kokoro voice ends Chatterbox's process and gives its memory back, and the other way round. Changing between the two stops a reading in progress, and a paused one is dropped.

What comes with it:

- **It takes time to load**: 25 to 40 seconds, and about a minute right after the PC starts. A notice says it is loading, and a reading asked for meanwhile starts when it is ready. It stays loaded for `chatterbox_idle_minutes` without reading (see Settings), 30 to start with.
- **The first sound comes later, and sentences are read whole.** A sentence is heard only once the voice has made all of it, and a sentence made in pieces sounds like pieces. So it is given whole sentences, and one is cut in two cases only, at a comma or another mark of its own and never between two words: a long sentence that opens the reading (over about 110 characters), so the first sound does not wait for all of it, and a later sentence that would not be ready when the one before it ends.
- **Speed.** It is fluid at 1.3 and 1.5 on that card. At 2.0 it is not: the voice cannot keep ahead of the sound.
- **Numbers.** It reads digits badly, so in a Portuguese passage amounts, percentages, decimals and other numbers reach it written in words. An ordinal written `1º` goes as it is written, and numbers in an English passage stay digits.
- **English.** It reads English passages itself, in the same voice. The pronunciations you teach apply to Portuguese passages, as with Kokoro.
- **Watermark.** Everything it says carries Resemble AI's inaudible watermark (Perth), applied by their library.
- **If it cannot start, or stops answering**, a notice says so. Nothing changes voice by itself: choose another one in the menu.

**The voice it speaks with** is taken from a recording of about 10 seconds. The installer downloads the male Portuguese sample the model's authors use in their public demo (`pt_m1.flac`, saved as `reference.flac`). Its license is not stated anywhere we found, which is why it is not in this repository. To use another voice, put a recording of about 10 seconds named `reference.wav` in `%LOCALAPPDATA%\Sloth\models\chatterbox` and choose a Kokoro voice and then Chatterbox again, or quit and reopen Sloth: the recording is read when the voice loads. It must be a voice you have the right to use.

**Remove only this voice.** Choose another voice in the menu, then delete `%LOCALAPPDATA%\Programs\Sloth\voices\chatterbox\.venv` and `%LOCALAPPDATA%\Sloth\models\chatterbox`. A recording of your own that you put there goes with the second folder. The libraries also stay in uv's cache (see "What uninstalling leaves" below).

### Settings

The file is `%APPDATA%\Sloth\config.json`. It is created, with the starting values, the first time Sloth opens. Sloth reads the file once, when it opens: after editing it by hand, **quit and reopen Sloth** (from the tray menu, **Quit** (*Sair*), then the Start menu shortcut). The shortcuts need no editing by hand: the **Shortcuts** window changes them at once and writes them here (see "Change a shortcut" below), and the three keys stay in this table for anyone who prefers the file.

| Key | Values | Starts at |
|---|---|---|
| `speed` | a number from 0.5 to 2.0 (speech speed) | `1.3` |
| `engine` | `"kokoro"` or `"chatterbox"`: the voice that reads; the tray menu writes it | `"kokoro"` |
| `voice` | the name of a Portuguese voice in the Kokoro model | `"pf_dora"` |
| `english_voice` | the name of an English voice in the Kokoro model (`af_` and `am_` are American, `bf_` and `bm_` British), or `""` to read everything with the Portuguese voice | `"af_heart"` |
| `language` | the Portuguese voice's language, as the phonemizer names it; an English voice is read as British English when its name starts with `b` and as American English otherwise | `"pt-br"` |
| `idle_minutes` | 0 or more: minutes without reading before the Kokoro voice leaves the card's memory; a reading left paused this long keeps its place | `5` |
| `chatterbox_idle_minutes` | the same for Chatterbox, which takes longer to load again | `30` |
| `hotkey` | the shortcut that reads the selection and stops the reading, for example `"ctrl+shift+space"`: one key (a letter, a digit, `f1` to `f24`, `space`, `enter`, `tab`, `esc`, `backspace`, `insert`, `delete`, `home`, `end`, `pageup`, `pagedown`, `left`, `up`, `right` or `down`) with at least one of `ctrl`, `alt`, `shift` and `win`; `ctrl+c` and `ctrl+insert` are not accepted | `"ctrl+shift+space"` |
| `pronunciation_hotkey` | the shortcut that opens the pronunciations window on the selected word, written like `hotkey` | `"ctrl+alt+f"` |
| `pause_hotkey` | the shortcut that pauses the reading and goes on with it, written like `hotkey` | `"ctrl+alt+p"` |
| `copy_chord` | `"ctrl+c"` or `"ctrl+insert"`: the keys Sloth sends to copy the selection | `"ctrl+c"` |
| `keep_last_reading` | `true` or `false`: whether to keep the last reading | `true` |
| `pauses_ms` | pauses in milliseconds, each a whole number from 0 to 5000 | see below |

If two of the three shortcuts are the same combination, the one higher in the table keeps it, and a notice says which one is left without a shortcut. That notice, and the one for a shortcut another program already holds, send you to the **Shortcuts** window to choose another.

The pauses in `pauses_ms` are `clause` (between parts of a sentence) 120, `sentence` (end of a sentence) 250, `line` (line break) 350, `item` (list item) 350, `cell` (table cell) 200, `paragraph` 600, `heading` 800 and `end` (end of the text) 0. You can write only the ones you want to change.

Example, to make paragraph pauses shorter:

```
{
  "pauses_ms": { "paragraph": 400 }
}
```

Changes to the speed and the two voices made from the tray menu, and to the shortcuts made in the **Shortcuts** window, are also written to this file, one key at a time, so an edit of your own to the other keys is kept.

The language of the menu and the messages is not in this file: to see the other one, set the environment variable `SLOTH_LANG` to `pt` or `en` before Sloth opens (any other value is ignored).

### Change a shortcut

**Shortcuts** (*Atalhos*) in the tray menu opens a small window with the three shortcuts, each with what it does and the combination it has now:

1. **Read the selection, or stop the reading** (*Ler a seleção, ou parar a leitura*), at first Ctrl+Shift+Space.
2. **Pause and go on with the reading** (*Pausar e continuar a leitura*), at first Ctrl+Alt+P.
3. **Open the pronunciations on the selected word** (*Abrir as pronúncias na palavra selecionada*), at first Ctrl+Alt+F.

Click **Change** (*Mudar*) on a row and press the new combination: a key together with Ctrl, Alt or Shift (or more than one of them). It works at once, with no restart, and is written to `config.json`; the last line says **Saved:** (*Guardado:*) and the combination. While a row waits for the keys, none of the three shortcuts works, so the keys you press reach only the window. Esc, **Cancel** (*Cancelar*), closing the window or switching to another program leaves the row as it was.

These are refused, with the reason on the last line, and the row keeps waiting for another: a key alone; Shift alone with any key but F1 to F24 (Shift+P would take every capital P you type anywhere); a key a shortcut cannot have (the keypad's, punctuation); a combination with the Windows key; and Ctrl+C or Ctrl+Insert, which Sloth itself presses to copy. These are refused too, and the row keeps the combination it had, which goes on working: the combination another row has, and one another program already holds.

**Restore the defaults** (*Restaurar os padrões*) puts the three back to the combinations they start with, each under the same checks.

If the window cannot be drawn on some computer, the menu item opens `config.json` in the editor instead.

### Teach a pronunciation

**Open pronunciations** (*Abrir as pronúncias*) in the tray menu opens a small window; **Ctrl+Alt+F** opens it on the word you selected. When the text has the word on the left, the voice reads what is on the right; this applies to Portuguese passages, and an English passage is read without these pronunciations. The list has your words first, marked **yours** (*tua*), then the ones that come with Sloth, marked **comes with Sloth** (*vem com o Sloth*). Choosing a row puts its word and its spelling in the two fields below it, **Word in the text** (*Palavra no texto*) and **How the voice reads it** (*Como a voz deve ler*).

- **Hear it as it is today** (*Ouvir como está hoje*): the word on the left, said exactly as a reading of Portuguese would say it now, even when the words are English.
- **Hear it this way** (*Ouvir assim*): what is typed on the right, as it is, so you can try spellings by ear before keeping one. Either one takes the sound from a reading in progress without ending it: the reading waits, paused, and Ctrl+Alt+P goes on with it.
- **Save** (*Guardar*), or Enter: keeps the pair. A word that comes with Sloth and is saved becomes yours, and your spelling is the one used. Once it is kept, both fields are emptied, the keyboard goes to the left field for the next word, and the last line says what was saved (**Saved: application**, *Guardado: application*); the word is in the list. A pair that cannot be saved stays in the fields, with the reason on the last line.
- **Remove** (*Remover*): takes your word away. If the word also comes with Sloth, its spelling comes back; a word that only comes with Sloth cannot be removed.

What you save applies from the next reading, with no restart. Esc or closing the window loses nothing: every Save is already on disk. The words of the window follow the Windows display language, like the menu.

The window writes to the file `%APPDATA%\Sloth\pronuncias.txt`, which is yours and can also be edited in a text editor. It has one line per word, in the form `how it is written = how it is said`:

```
RAM = ram
```

Lines that start with `#` are ignored, and the window keeps them, and any other line it does not touch, as they are. Your words take precedence over the pronunciations that come with the program. A word you have not taught is said the way the voice says it. If the window cannot be drawn on some computer, the menu item opens this file in the editor instead.

Capitals: a word written all in capitals matches only in capitals, so `SE` (the state) never takes `se` (the word). Any other word matches in any capitalisation: `GitHub` covers `Github`, `github` and `GITHUB`, so one line is enough, and two lines that differ only in capitals are the same word, the later one winning. Only whole words are replaced, and a longer word is tried before a shorter one.

Plural: a word is also found with an `s` right after it, and is then said as its spelling followed by `s`, so `application = apliqueichon` also reads `applications`. A line for the plural itself takes precedence. Any other plural (`processes`) is a line you write.

## What is left on disk

| What | Where |
|---|---|
| The program and its libraries | `%LOCALAPPDATA%\Programs\Sloth` (the `.venv` folder holds the libraries, and `Sloth.exe` is the launcher) |
| The name on Sloth's notices | the registry key `HKCU\Software\Classes\AppUserModelId\Sloth.Reader` |
| The Kokoro voice (two files) | `%LOCALAPPDATA%\Sloth\models` |
| The second voice's libraries, if you added it | `%LOCALAPPDATA%\Programs\Sloth\voices\chatterbox\.venv` |
| The second voice's model and sample voice, if you added it | `%LOCALAPPDATA%\Sloth\models\chatterbox` (its libraries also keep `.hf` and `cuda-cache` there) |
| Settings | `%APPDATA%\Sloth\config.json` |
| Your pronunciations | `%APPDATA%\Sloth\pronuncias.txt` |
| The last reading | `%APPDATA%\Sloth\ultima-leitura.txt` |

No audio is stored.

The log is `%LOCALAPPDATA%\Sloth\sloth.log`, with up to two older copies (`sloth.log.1` and `sloth.log.2`) beside it, each up to 512 KB. It records what the program did and what went wrong; **it never stores the text that was read**. If something does not work, that is where to look. The second voice's process has a log of its own beside it, `voice-worker.log`: what that process reports, and never the text.

To read the selection, the program copies it as if you had pressed Ctrl+C, then puts back on the clipboard what was there before. That copy enters the Windows clipboard history (Win+V), like any copy. If you sync that history to the cloud, the text that was read goes with it.

## Uninstall

In the program's folder, in PowerShell:

```
cd $env:LOCALAPPDATA\Programs\Sloth
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

A stock Windows blocks `.ps1` files by default; `-ExecutionPolicy Bypass` allows this one run only and needs no administrator rights.

It closes Sloth and turns off **Start with Windows** (*Abrir com o Windows*), and removes the Start menu shortcut, the name on its notices, the voice files and the logs, the libraries, the settings, the last reading and the program's folder. What the second voice added goes too: its process if it is running, its libraries and its files. It asks nothing. Your `pronuncias.txt` file stays, and the end of its output says where it is.

### What uninstalling leaves

`uv` (the program that installs the libraries), its cache and any Python it downloaded (3.12, and 3.11 for the second voice) stay on the computer, because you may use `uv` for other things. The cache is about 2 GB, or about 7 GB if the second voice was installed, and is where the libraries really live: each `.venv` folder only points there, so deleting it frees almost nothing. To remove all of it, in PowerShell, in this order:

```
uv cache clean
Remove-Item -Recurse -Force (uv python dir)
Remove-Item "$env:USERPROFILE\.local\bin\uv.exe", "$env:USERPROFILE\.local\bin\uvx.exe", "$env:USERPROFILE\.local\bin\uvw.exe"
```

The first command needs `uv` to still be installed, which is why it comes before the last one.

## What it uses

This list is only a courtesy: each project's own license applies, not what is written here.

| Project | What for | License |
|---|---|---|
| onnxruntime-gpu | running the model on the card | MIT |
| NVIDIA libraries (CUDA, cuDNN) | running on the card | NVIDIA's own license; the installer downloads them from PyPI, and the second voice's come inside PyTorch, from PyTorch's own address; this project does not redistribute them |
| kokoro-onnx | using the model | MIT |
| Kokoro model | the voices that come with Sloth | Apache-2.0 |
| espeak-ng | turning text into phonemes | GPL-3.0 |
| pystray | the tray icon | LGPL-3.0 |
| tkinter and Tcl/Tk, which come with Python | the pronunciations and shortcuts windows | PSF License; Tcl/Tk's own BSD-style license |
| sounddevice | playing the sound | MIT |
| Pillow | opening the icon's image | MIT-CMU (HPND) |

And, only when the second voice is added:

| Project | What for | License |
|---|---|---|
| Chatterbox Multilingual V3, by Resemble AI | the second voice: its model and its library | MIT |
| PyTorch | running it on the card | BSD-3-Clause |
| The token loop of [pull request #116](https://github.com/CapriChooms/CapriCore/pull/116) of `CapriChooms/CapriCore`, by NaokiSayajin | making it fast enough to read with | GPL-3.0-only |
| Perth, by Resemble AI | the inaudible watermark | MIT |
| Transformers | the language model inside the voice | Apache-2.0 |

### Licenses of the second voice

Sloth is MIT. The folder `voices/chatterbox`, and only that folder, is GPL-3.0-only, because it holds that token loop, borrowed unchanged; the text of that license is in `voices/chatterbox/LICENSE`, and the folder's `README.md` says whose each part is. It is a separate program, with an environment and libraries of its own: Sloth only starts it and exchanges text and samples with it.

## What may come later

English that reads badly becomes a rule and a test case when it is reported, as Portuguese did; an English pronunciation table may come that way. Only Portuguese and English are told apart.

## How it was designed

The full design and the reasons for each decision are in `docs/superpowers/specs/2026-12-22-sloth-design.md`, English reading in `docs/superpowers/specs/2026-12-23-english-voice-design.md`, and the second voice in `docs/superpowers/specs/2026-12-29-second-voice-design.md`.
