# Sloth: design

Approved by the owner on 2026-12-22, from a plan page written in Portuguese
(kept on his machine, outside git). This file is that page in English, and it is
the source of truth for why each decision was taken.

## What it is, and why

A small Windows tray program. The owner selects text anywhere, presses
**Ctrl+Shift+Space**, and a neural voice reads it aloud in Brazilian Portuguese.
Pressing again while it speaks stops it. The next press reads the whole selection
from the start. Nothing else happens during a reading.

He reads mostly **prompts and answers of AI assistants**, selected on screen, and
that decides what the program has to be good at: text with headings, bullet and
numbered lists, colons that introduce a list, code blocks, tables and emoji.

It replaces a third-party reader for three reasons:

- **The text preparation is ours.** The reader he used replaces every line break
  with a space, reads emoji by name and spells acronyms. He wants to fix what
  reads badly as he uses it, one case at a time.
- **The voice runs on the video card.** On the processor the same voice took four
  cores while it prepared speech; his NVIDIA card is nearly idle.
- **It is his.** Open on his GitHub from the first push, free, as is, no warranty.

## Goals

1. Select, press, hear, with the first words in about a second.
2. Formatted text reads the way a person would read it aloud: a pause at every
   real line break, list item, heading and paragraph end.
3. Every reading problem he reports becomes a case and a rule, and no new rule
   breaks an old case.
4. Somebody else with an NVIDIA card can install it with one command.

## Not goals (this version)

- No processor mode. NVIDIA only.
- No second language. Everything is read by the Portuguese voice.
  **Noted for a later version, at the owner's request:** detect the language of
  each stretch and speak English with a second voice.
- No pause and resume, no reading of files or documents, no saved audio, no
  cloud voices, no settings window.

## What would make it a failure even if it works

- Anything leaving the computer while it is in use.
- A press of the shortcut that reads aloud something he did not select (what was
  already on the clipboard).
- The clipboard left holding the selection instead of what he had copied before.
- A reading that cannot be stopped at once.
- Reading slowly on the processor without saying so.

## Decisions the owner took

| Question | Answer |
|---|---|
| Shape | One program in the tray, ours, with the voice inside it |
| Voice | Dora (`pf_dora`) to start, and **not tied to her**: the voice is a setting, changed from the tray |
| Hardware | NVIDIA only in this version |
| The reader he uses today | Stays open on another shortcut until Sloth is solid; then he uninstalls it |
| Install | A small installer that downloads the libraries and the model |
| Video memory | The voice leaves the card after **5 minutes** idle and returns on the next press |
| Name | Sloth |
| GitHub | `osvaldo-mjr/sloth`, public from the first push, MIT, a Portuguese README saying free, as is, no warranty |
| English | Portuguese voice for everything in this version; language detection and an English voice later |

## What was measured (2026-12-22, his PC: i7-13700H, RTX 4050 6 GB)

These are measurements with a date on them. Change the thing measured and they
have to be taken again.

- **The stack that works.** Python 3.12.10, `kokoro-onnx` 0.6.1,
  `onnxruntime-gpu` 1.32.0 with the `cuda` and `cudnn` extras (CUDA 13, cuDNN
  9.29, all from PyPI), `espeakng-loader` 0.2.4, model `kokoro-v1.0.onnx`
  (sha256 `7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5`),
  voices `voices-v1.0.bin`
  (sha256 `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d`),
  both from
  `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/`.
  Voice `pf_dora`, language `pt-br`. The session is created with
  `CUDAExecutionProvider` and `arena_extend_strategy = kSameAsRequested`, after
  `onnxruntime.preload_dlls()`. The voices file also carries `pm_alex` and
  `pm_santa` for Portuguese.
- **DirectML cannot run the model** (a ConvTranspose node fails on both
  adapters), which is why the video-card path needs NVIDIA's libraries.
- **Speed.** 17 times faster than the speech it produces. A first chunk of 115
  characters is ready in 0.31 to 0.34 s with the voice loaded.
- **Video memory.** 1.7 GB with chunks of up to 487 characters; 699 MB with a
  113-character sentence. Dropping the session inside a live process leaves 79 MB.
  Loading it again takes 0.98 s, and 0.48 s more to the first speech.
- **The voice ignores line breaks.** The same list with breaks and with spaces
  produced identical phonemes and identical audio. Inside one utterance a colon
  yields 200 to 250 ms of silence and a period 80 to 260 ms, irregularly. So a
  pause may never depend on punctuation: the program cuts the text and puts
  silence between the pieces.
- **Formatting travels with a copy.** A selection copied in a Chromium browser
  puts `HTML Format` on the clipboard with headings, paragraphs, nested lists,
  ordered lists, `pre`/`code`, tables, `strong` and links. The plain text of the
  same copy loses list markers and numbers and runs code and table into the
  rest. A terminal gives plain text only. **Not yet verified:** what the
  assistant's panel inside VS Code puts on the clipboard.
- **Windows slows a windowless program started at logon.** Its threads are kept
  on the efficient cores. The reader he used fell from 3x real time to 0.8x
  because of it. Opting out is one call:
  `SetProcessInformation(process, ProcessPowerThrottling = 4, {Version 1, ControlMask 1, StateMask 0})`.
- **Install size.** 1,611 MB of NVIDIA libraries, 230 MB of onnxruntime, 354 MB
  of model and voices: 2.3 GB. Whether some NVIDIA library can be left out was
  not tested.
- **Clipboard history** (Win+V) is on for his user and cloud sync is off. A
  copy made on his behalf lands in that history like any Ctrl+C. Accepted, and
  said in the README for whoever has sync on.

## Approaches considered

1. **One tray program with the voice in-process** (chosen). It is what the proof
   ran, it is one thing to install and to start with Windows, and stopping is
   immediate because the audio is ours.
2. **A local speech server plus a small shortcut client.** Reuses an existing
   server, at the price of two things to keep alive, an open local port and
   larger libraries.
3. **Fork the reader he uses today** (MIT) and swap its engine and its text
   cleaning. Inherits a tray and a settings window, and with them twenty-odd
   languages, cloud voices and a document reader nobody here wants to maintain,
   plus chunking built for a slow engine.

## How it works

```
shortcut -> capture -> structure -> rules -> pronunciations -> segments -> voice -> player
```

1. **Shortcut.** A global hotkey, Ctrl+Shift+Space by default and a setting.
   Idle: start a reading. Reading: stop it.
2. **Capture.** Remember what is on the clipboard, copy the selection, read the
   `HTML Format` when there is one and the plain text otherwise, and put the
   earlier content back. If the copy brought nothing new, nothing is read.
3. **Structure.** Two readers, one result: a list of blocks (heading, paragraph,
   list item, code, table row). One reads the copied HTML. The other deduces the
   same from plain text: markers, numbers, fences, blank lines, and lines a
   terminal wrapped at its width, which are joined back.
4. **Rules.** Small, one per thing: emoji and decoration out, markdown leftovers
   out, a link read by its text, a bare address read by its domain.
5. **Pronunciations.** A text file, one `written = spoken` per line. The general
   ones ship with the project; the owner's own live in his user folder and win.
   A change is picked up on the next reading.
6. **Segments.** The blocks are cut into pieces spoken one at a time, each
   followed by a named pause. The names are what the cases assert; the
   milliseconds are settings.
7. **Voice.** Segments are synthesized in order, ahead of the player. A stop
   drops what is left. After 5 idle minutes the session is released, never
   during a reading, and the next press loads it again.
8. **Player.** Plays each piece as it is ready and the silence after it. Nothing
   is written to disk.

Around that: a tray icon with a short menu (speed, voice, open the
pronunciations, see the last reading, start with Windows, quit), a settings
file, and a record of the last reading only.

## Requirements

- **R1** Pressing the shortcut during a reading stops the speech within 0.2 s.
- **R2** With nothing selected, or a selection with nothing to say, a short
  sound plays and nothing is read. What was already on the clipboard is never
  read aloud.
- **R3** With the voice loaded, speech starts within 1 s of the press and reads
  the whole selection from the start at the configured speed.
- **R4** With the voice released, the same press loads it and speech starts in
  about 2 s.
- **R5** Every real line break, list item, heading and paragraph end becomes a
  pause made by the program. Starting values: 350 ms between lines and items,
  600 ms between paragraphs, 800 ms after a heading. The owner tunes them by ear.
- **R6** A colon at the end of a line or before a list counts as the end of a
  sentence.
- **R7** Emoji and decorative symbols are not read, and neither are their names.
- **R8** A list marker is not read. In a numbered list the number is said
  before the item.
- **R9** A code block is not read: the voice says "trecho de código" and goes
  on. Code inside a sentence is read as it is. A starting behaviour.
- **R10** A table is read row by row, with a short pause between cells. A
  starting behaviour.
- **R11** A pronunciation taught in the file holds from the next reading on,
  with no reinstall and no restart. An acronym or word not yet taught is said
  the way the voice says it.
- **R12** The speed is chosen in the tray, kept, and holds for every later
  reading. It starts at 1.3.
- **R13** After a press the clipboard holds what it held before: text and
  formatting always; images and copied files when Windows lets them be kept.
- **R14** The program sends nothing off the computer while in use.
- **R15** Each thing the owner reports as badly read becomes a case, and no new
  rule goes in if it breaks an old case. The cases run without a video card.
- **R16** The program starts with Windows without asking for administrator
  rights and opts out of Windows' power throttling.
- **R17** The voice leaves the card after 5 minutes without a reading, and never
  during one.
- **R18** If the card cannot be used, the tray says "Não consegui usar a placa
  de vídeo" instead of reading slowly on the processor.
- **R19** Installing is one command, asks for no administrator rights and checks
  every downloaded file. Without an NVIDIA card it says "Este leitor precisa de
  uma placa de vídeo NVIDIA" and installs nothing halfway. Uninstalling removes
  everything it put, except the owner's pronunciation file.
- **R20** The voice is not tied to Dora. It is chosen in the tray among the
  Portuguese voices the model carries, kept, and holds from the next reading
  on. Swapping the model later replaces the voice engine and touches nothing in
  the text preparation.
- **R21** The project is public on GitHub from the first push, under MIT, with
  a Portuguese README that says: free, as is, no warranty.

## What is kept on disk

| File | Where | Content |
|---|---|---|
| Settings | `%APPDATA%\Sloth\config.json` | speed, voice, language, idle minutes, shortcut, pauses, whether to keep the last reading |
| Pronunciations | `%APPDATA%\Sloth\pronuncias.txt` | the owner's own `written = spoken` lines |
| Last reading | `%APPDATA%\Sloth\ultima-leitura.txt` | what was captured and what was spoken, replaced at every reading; can be turned off |
| Model and voices | `%LOCALAPPDATA%\Sloth\models\` | the two downloaded files |

A missing or unreadable file means the starting values and a notice in the
tray, never a program that does not open. No audio is ever stored.

## Conventions

- Code, identifiers, comments and commit messages in English. What a person
  hears is Portuguese. **Changed by the owner on 2026-12-22, after approval:**
  the README is English, and what a person reads on screen (the tray, the
  notices, the installer's and uninstaller's messages) follows the Windows
  display language: Portuguese when it is Portuguese, English for any other.
  The Portuguese sentences quoted in this file (R18, R19) are the Portuguese
  half of that; "No second language" under Not goals is about the voice.
- Every file opens with a paragraph saying what its one job is.
- The text preparation is pure: no I/O, no clock, no video card. That is what
  lets every case run anywhere in milliseconds.
- Commits carry no mention of any coding assistant.

## Left to whoever builds it

Library choices inside a file, the wording of log lines, the tray icon's
drawing, how the plain-text reader scores a wrapped line, and the exact shape of
the settings file, as long as the requirements and the interfaces in the
implementation plan hold.

## Still the owner's

- Tuning the pauses and choosing how RAM is said, by ear.
- Which shortcut the old reader moves to, and the moment Ctrl+Shift+Space
  becomes Sloth's.
- Real use for a few days, and what reads badly in it.
