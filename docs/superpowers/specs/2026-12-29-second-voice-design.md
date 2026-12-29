# A second voice: Chatterbox beside Kokoro

Date: 2026-12-29. Status: approved by the owner ("pode fazer", following the recommendations below).

## Why

Kokoro's Dora is fast and light and reads like a machine. On 2026-12-28 and 29 the owner heard Chatterbox
Multilingual V3 (Resemble AI, MIT) read the same passages and judged it far more natural. A trial copy of Sloth read
with it for an afternoon on his own card and, once each reading was cut to the voice's pace, nothing stalled at
speeds 1.3 and 1.5. He wants both voices in the one program, to change between them from the tray whenever he likes:
the natural one for listening, the light one when the card is needed for something else.

## What was measured, and on what

One machine: an RTX 4050 Laptop with 6 GB, Windows 11, the card shared with other programs.

- Stock Chatterbox spends about 1 s of work per second of sound: not usable. A fixed-size cache with CUDA graphs in
  its token loop gains nothing by itself, and half-precision weights alone are slower. **Both together** make 87 to
  101 tokens a second against the 25 a second of speech needs. With 4 flow steps in place of 10 that is 0.37 s of
  work per second of sound with the card to itself, and 0.56 to 0.87 with the card shared, at speeds 1.3 to 1.5.
- The voice process holds about 2.6 GB of video memory (peak 2.8 GB); Kokoro holds about 0.3 GB.
- It loads in 25 to 40 s, and in about a minute right after the PC starts.
- A segment costs 0.80 s + 0.0234 s per character before it can sound (107 calls of real readings). A sentence is
  heard only when it is whole, so a reading is cut for this voice (`speech/pacing.py`).
- At speed 2.0 it is not fluid on this card.
- It reads digits badly, so Portuguese numbers reach it written in words (`speech/number_words.py`).
- His ear accepted: half precision, 4 flow steps, speed by shortening the mel, and the voice reading English itself.

## Decisions

1. **Two engines, one chosen.** The setting `engine` is `"kokoro"` (default) or `"chatterbox"`. Only the chosen one
   is ever loaded; choosing the other unloads the one in use, which gives its video memory back.
2. **The voice lives in a process of its own**, started by Sloth and spoken to over stdin and stdout
   (`voice/worker_engine.py`, protocol unchanged). Its libraries (Python 3.11, PyTorch) never enter Sloth's
   environment.
3. **Licence by folder.** Sloth stays MIT. The fast token loop is GPL-3.0-only code from another project, so the
   voice's program is a separate program in `voices/chatterbox/`, and that folder alone is GPL-3.0-only. Sloth only
   starts it and exchanges text and samples with it.
4. **Optional.** Sloth installs and works without it. The second voice is one more command, for whoever has the
   card and the disk for it.
5. **Idle time of its own**: `chatterbox_idle_minutes`, default 30 (Kokoro's `idle_minutes` stays 5). Loading it
   again costs half a minute, so it is kept longer.
6. **English.** Chatterbox reads English passages itself, told the language of each segment. With any Kokoro voice
   English goes to Kokoro's English voice, as today.
7. **The sample voice is not shipped.** The male Portuguese voice he chose is the clip the model's authors use in
   their public demo; its licence is not stated anywhere we found. The download fetches it from their address; any
   recording of about 10 s works in its place.

## Approaches weighed

- **Rewrite the fast loop under MIT** instead of using the GPL file: weeks of work to re-measure what already
  works, for a licence the owner does not need ("eu não vejo problema em ser GPL").
- **Make all of Sloth GPL**: simpler to state, but it would bind the reader for a part most people will not install.
- **GPL in its own folder** (chosen): the reader keeps its licence, the borrowed code keeps its own, and the line
  between them is a process boundary.

## In Sloth (MIT)

### Settings

`engine: str = "kokoro"`, accepted values `"kokoro"` and `"chatterbox"`; `chatterbox_idle_minutes: float = 30`,
a number of 0 or more. Both are written by `write_defaults` like every other key.

### Which engine reads

- At start the engine is the setting's. When the setting says `chatterbox` and the voice is not installed, this run
  reads with Kokoro, the setting is left as it is, and one notice says so.
- **Installed** means all of: the voice folder's `.venv\Scripts\python.exe`, its `worker.py`, the file `ready` in the
  weights folder (written by the voice's own check after it spoke on this card), and a reference clip.
- Folders: the voice's program is `<project root>\voices\chatterbox\`; its weights are
  `paths.models_dir() / "chatterbox"`. The reference clip is `reference.wav` there when it exists, otherwise
  `reference.flac`.
- The worker is started as
  `[<.venv python>, <worker.py>, "--weights", <weights folder>, "--reference", <clip>]`, its stderr to
  `paths.voice_worker_log()`.

### The tray

- **Voice** lists Kokoro's Portuguese voices as today and, when the second voice is installed, one more entry,
  `Chatterbox`. Exactly one entry is marked. Choosing a Kokoro voice sets `voice` and `engine = "kokoro"`; choosing
  Chatterbox sets `engine = "chatterbox"` and leaves `voice` alone.
- **Voice for English**: with Chatterbox chosen its submenu is one line that cannot be pressed, saying Chatterbox
  reads English itself. `english_voice` is not changed by any of this.
- Choosing another engine stops a reading in progress, drops a paused one, unloads the engine in use, saves the
  setting, and loads the new one in the background. No reading can start in the middle of the change.
- Choosing Chatterbox says once that it is loading and how long that takes. A reading asked for while Chatterbox is
  not loaded says it is loading too; with Kokoro nothing is said, as today.

### A reading

- With Chatterbox: English passages are always detected; every segment goes through `paced(...)` with the live
  speed and pauses; each segment is sent with its language (`pt` or `en`); Portuguese numbers are written in words
  by `WorkerEngine`. The pronunciation table applies to Portuguese as it does for Kokoro.
- With Kokoro: exactly as on `main`.
- The reader's idle time follows the engine in use.
- A worker that cannot start or stops answering becomes one notice that says the Chatterbox voice did not work,
  that it needs about 3 GB of free video memory, and that another voice can be chosen in the menu. Nothing falls
  back by itself.

### What goes

`trial.py` and the two variables `SLOTH_VOICE_PYTHON` and `SLOTH_VOICE_WORKER`. `SLOTH_PROFILE` and
`SLOTH_PRONUNCIATIONS` stay, described as what they are: a way to run a second copy with its own folder.

### The download

`python -m sloth.models chatterbox` downloads into `models_dir() / "chatterbox"`, by the same code and the same
rules as Kokoro's files (size first, sha256 while downloading, nothing downloaded twice). With no argument it does
what it does today.

| Saved as | From | Bytes | sha256 |
|---|---|---|---|
| `ve.pt` | HF | 5698626 | `4b16d836bc598509860f6fa068165a8bb5e9ac84f05582dfcf278a5a372879f1` |
| `t3_mtl23ls_v3.safetensors` | HF | 2143989928 | `5abca8321ede76f8e61f1cc0d19aea6c946b28871017ce8726f8a69203f05953` |
| `s3gen.pt` | HF | 1057165844 | `9b9ff07e60b20c136e2b1b3d7563a24604e8d2c4c267888d1ee929dd0151d2a3` |
| `grapheme_mtl_merged_expanded_v1.json` | HF | 69989 | `69632f47220a788a52ce2661d096453c5655e9bf25289d89a8d832c46ee07dbf` |
| `conds.pt` | HF | 107374 | `6552d70568833628ba019c6b03459e77fe71ca197d5c560cef9411bee9d87f4e` |
| `Cangjie5_TC.json` | HF | 1920163 | `7073fd9de919443ae88e0bd2449917a65fe54898a4413ed1edcc4b67f28bce8c` |
| `reference.flac` | demo | 328191 | `62dca8aa7adcdc3bfa8fc0962ba58407f9f18fab42d5d3b12e0af2b176aff925` |

HF is `https://huggingface.co/ResembleAI/chatterbox/resolve/5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18/<name>` (the
repository's revision on 2026-12-29, MIT). The demo clip is
`https://storage.googleapis.com/chatterbox-demo-samples/mtl_prompts/pt_m1.flac`. The sizes and hashes are those of
the files the measurements were made with.

## The voice's program (`voices/chatterbox/`, GPL-3.0-only)

A separate program with its own `pyproject.toml` and `uv.lock`: Python 3.11, PyTorch 2.6.0 for CUDA 12.4,
Chatterbox from its GitHub archive at commit `cc812d3` (the published package has no V3), every dependency fetched
as an archive so that git is not needed. The lock holds the combination that was measured.

- `capricore/multilingual_graph.py`: the token loop of pull request #116 of `CapriChooms/CapriCore`, by
  NaokiSayajin, at commit `766c96ba0cdb425b283df0d4767a1bf9ea7a76d3`, file
  `integrations/voice_runtime/multilingual_graph.py`, **unchanged** (compared byte for byte on 2026-12-29). The pull
  request was open and unmerged that day. `capricore/inference.py` supplies the two names it imports.
- Synthesis: the model loaded from the weights folder, the reference clip prepared, the loop's weights in half
  precision, the fast loop over them (800 cache slots, 500 tokens at most), 4 flow steps, speed by shortening the
  mel before the vocoder, the library's watermark applied as the library applies it.
- `worker.py --weights <folder> --reference <file>`: the protocol `worker_engine.py` documents. Whatever a library
  prints goes to stderr. An error is reported as where it came from and its type, never its message, which may
  quote the text.
- `check.py --weights <folder> --reference <file>`: loads the voice and makes it say one sentence, never played.
  Exit 0 and the file `ready` written in the weights folder when it worked; 3 when the card could not be used; 1
  for anything else, with one line saying the type.
- Nothing is asked of the network at run time, and nothing is written outside the weights folder and the
  environment if the libraries allow it; what cannot be kept inside is named in the README and in the uninstaller.
- `LICENSE` (the GPL's text), a short `README.md` (what this is, whose each part is, what was changed: nothing in
  the borrowed file), and an SPDX line at the top of every file.

## Installing

- `voices\chatterbox\install.ps1`, run after Sloth is installed: checks the card and the free disk, creates the
  environment, downloads and checks the weights and the clip, runs the check on the card, and says how to choose
  the voice. No administrator rights; running it twice is harmless; messages in Portuguese or English by the same
  rule as the other two scripts. It needs about 6 GB of download and about 8.5 GB of disk.
- `install.ps1` runs it again when the second voice's environment already exists, so an update of Sloth updates
  both, and otherwise ends by saying the second voice exists and how to add it.
- `uninstall.ps1` removes what the second voice added.

## README

What you need for each voice (card, video memory, disk, download), how to add the second voice, how to choose it,
and what comes with it: load time, the wait before the first sound, the speeds it is fluid at and on which card
that was measured, the inaudible watermark in everything it says, numbers and English, another voice from a
recording of one's own (and that it must be a voice one has the right to use), that its authors retired the model
in August 2026, the licence of each part, and what is left on disk.

## Not in this design

Sound that starts inside a sentence; a shorter decoder reference; tuning the pacing figures per machine; writing
English numbers in words; any other language.
