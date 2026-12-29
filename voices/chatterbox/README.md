<!-- SPDX-License-Identifier: GPL-3.0-only -->
# The Chatterbox voice

The process that holds Sloth's second voice, Chatterbox Multilingual V3, and speaks one segment at a time. Sloth
starts it (`worker.py`) and exchanges text and samples with it over stdin and stdout; nobody runs it by hand. The
conversation is described at the top of `protocol.py`. `check.py` loads the voice and makes it say one sentence,
unheard, to see whether it works on this computer.

## Licence

**This folder, and only this folder, is under the GNU General Public License, version 3 only** (`LICENSE`). The rest
of the repository is MIT. The reason is one borrowed file, the token loop in `capricore/`, which is GPL-3.0-only. This
is a separate program, with its own environment and its own libraries, and Sloth imports nothing from it.

## Whose each part is

- `capricore/multilingual_graph.py` is by NaokiSayajin: the file `integrations/voice_runtime/multilingual_graph.py` of
  [pull request #116](https://github.com/CapriChooms/CapriCore/pull/116) of `CapriChooms/CapriCore`, at commit
  `766c96ba0cdb425b283df0d4767a1bf9ea7a76d3`. **Nothing in it was changed**: it was compared byte for byte on
  2026-12-29, when the pull request was open and unmerged.
- `capricore/inference.py` is ours. It supplies the two names that file imports from its own application.
- The model and its library are [Chatterbox](https://github.com/resemble-ai/chatterbox) by Resemble AI, under MIT.
  Everything it says carries their inaudible watermark, applied here as their library applies it.
- The rest is Sloth's.

## What it reads and writes

It asks nothing of the network. What its libraries keep goes into the weights folder: `.hf`, and `cuda-cache` for what
the video card's driver compiles. Left alone, Chatterbox would also download a Chinese word segmenter into `.pkuseg` in
the user's folder; only Chinese text needs it, so it is never loaded.

## Tests

They use fake voices and need neither PyTorch nor a video card, so they run in Sloth's own environment, from the root
of the repository:

    uv run pytest voices/chatterbox/tests
