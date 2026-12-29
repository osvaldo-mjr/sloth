# SPDX-License-Identifier: GPL-3.0-only
"""The voice itself: loads Chatterbox Multilingual V3 onto the video card with one reference voice, and turns a text
into samples.

This is the combination that was measured on 2026-12-29 (docs/superpowers/specs/2026-12-29-second-voice-design.md) and
accepted by ear: the borrowed token loop over half-precision weights, 4 flow steps, and speed by shortening the mel.
Change a figure here only with a new measurement. It holds about 2.6 GB of the card's memory while it is loaded.
"""

from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from chatterbox.models.s3tokenizer import drop_invalid_tokens
from chatterbox.models.tokenizers.tokenizer import ChineseCangjieConverter
from chatterbox.mtl_tts import S3_TOKEN_RATE, S3GEN_SR, ChatterboxMultilingualTTS, punc_norm

from capricore.multilingual_graph import MultilingualT3Graph
from errors import NoCard, NothingToSay
from protocol import Speak, say

DEVICE = "cuda"
LIMIT = 500  # tokens, 20 s of speech: Sloth hands a voice 240 characters at most
CAPACITY = 800  # cache slots: the conditioning and a 240-character text take under 300, the speech up to LIMIT
STEPS = 4
WARM_UP = "Só para aquecer."


def load(weights: Path, reference: Path) -> Speak:
    if not torch.cuda.is_available():
        raise NoCard
    leave_out_chinese()
    model = ChatterboxMultilingualTTS.from_local(weights, DEVICE, t3_model="v3")
    model.prepare_conditionals(str(reference))
    model.t3.to(dtype=torch.float16)
    model.conds.t3 = model.conds.t3.to(device=DEVICE, dtype=torch.float16)
    torch.cuda.empty_cache()
    graph = MultilingualT3Graph(model.t3, capacity=CAPACITY, max_tokens=LIMIT)

    def speak(text: str, language: str, speed: float) -> np.ndarray:
        return _speak(model, graph, text, language, speed)

    say(speak, WARM_UP, "pt", 1.0)  # the first call pays for setting the card up
    return speak


def leave_out_chinese() -> None:
    """The tokenizer loads a Chinese word segmenter whatever the language, and that segmenter downloads its model into
    the user's folder the first time. Only a text in Chinese goes through it, and the tokenizer already allows for
    there being none, so it is never loaded."""
    ChineseCangjieConverter._init_segmenter = lambda converter: None


def _speak(model, graph, text: str, language: str, speed: float) -> np.ndarray:
    """`ChatterboxMultilingualTTS.generate`, step by step, with the borrowed loop, fewer flow steps and a speed."""
    tokens = model.tokenizer.text_to_tokens(punc_norm(text), language_id=language).to(DEVICE)
    tokens = torch.cat([tokens, tokens], dim=0)  # the loop always runs two rows, for guidance
    tokens = F.pad(tokens, (1, 0), value=model.t3.hp.start_text_token)
    tokens = F.pad(tokens, (0, 1), value=model.t3.hp.stop_text_token)
    with torch.inference_mode():
        speech = graph.generate(t3_cond=model.conds.t3, text_tokens=tokens, max_new_tokens=LIMIT, temperature=0.8,
                                cfg_weight=0.5, repetition_penalty=1.2, min_p=0.05, top_p=1.0)
        speech = drop_invalid_tokens(speech[0]).to(DEVICE)
        count = int(speech.shape[-1])
        if count < 2:  # the last token's sound is dropped below, so one token is no speech either
            raise NothingToSay
        mels = model.s3gen.flow_inference(speech, ref_dict=model.conds.gen, n_cfm_timesteps=STEPS, finalize=True)
        mels = mels.to(dtype=model.s3gen.dtype)
        if speed != 1.0:
            mels = F.interpolate(mels, size=int(mels.shape[2] / speed), mode="linear")
        wav, _ = model.s3gen.hift_inference(mels, None)
        wav[:, :len(model.s3gen.trim_fade)] *= model.s3gen.trim_fade
        wav = wav.squeeze(0).detach().cpu().numpy()
        # generate() drops the last token's sound: about 40 ms of noise before the end
        wav = wav[:int((count - 1) * (S3GEN_SR // S3_TOKEN_RATE) / speed)]
        wav = model.watermarker.apply_watermark(wav, sample_rate=model.sr)
    if not len(wav):
        raise NothingToSay
    return np.asarray(wav, dtype=np.float32)
