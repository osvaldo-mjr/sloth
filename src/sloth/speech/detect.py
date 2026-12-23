"""Tells whether a block of raw text is Portuguese or English, by counting the small words each language cannot do
without; the one question the English voice depends on, and nothing else.

Portuguese wins a doubt, because the owner's Portuguese is full of English nouns and verbs ("fiz o deploy do build") and
a Portuguese passage sent to the English voice is the failure that matters. English needs clear evidence.
"""

import re
from collections.abc import Sequence

# Words of the sentence only: a word that both languages have (a, as, do, no, me, come, data, for, pro, era, um...) is on
# neither list, and an English noun or verb is on neither, which is what keeps "pull request" from voting.
_ENGLISH = frozenset("""
the of and is are was were be been being with that this these those you your yours it its for from on in to not
have has had will would can could should must may might when which what who whom whose where why how if or but by at
an we our they their them he she his her him i my there then than so does did doing done into about after before
over under up out all any each every some more most such only also just very too here again once because while
though although until against between through during without within them us me
it's don't doesn't didn't isn't aren't wasn't weren't can't couldn't won't wouldn't shouldn't i'm i've i'll i'd
you're you've you'll you'd we're we've we'll they're they've they'll that's there's what's here's let's
""".split()) - {"me", "for"}

# Words of Portuguese that English does not have.
_PORTUGUESE = frozenset("""
e o os de da das dos em na nas nos um uma uns umas que não para por com como mais mas foi são está estão ser ter tem têm
seu sua seus suas isso isto esse essa esses essas este esta estes estas aquele aquela ao aos à às pelo pela pelos pelas
muito muita muitos já também quando onde ele ela eles elas eu você vocês nós só se ou até sobre depois antes entre sem
então mesmo mesma ainda cada qual quais nesta neste nessa nesse nisso nisto num numa pra vai vou fiz foram há sempre
todo toda todos todas meu minha meus minhas nosso nossa outro outra outros outras bem aqui lá assim porque porém pois
tudo nada algo alguém ninguém fica ficou fazer faz fazem feito pode podem posso deve devem precisa precisam tinha
tinham está estava estavam são éramos fui foi fomos vão vamos tenho temos quero quer querem acho achei
""".split())

_ACCENT = re.compile("[áàâãçéêíóôõú]", re.IGNORECASE)
_FENCE = re.compile(r"```.*?```", re.DOTALL)
_TICKS = re.compile(r"`[^`\n]*`")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_EDGE = "".join(chr(c) for c in range(33, 48)) + ":;<=>?@[\\]^_`{|}~“”‘’…—–•"
# Characters that code has and sentences do not.
_CODE_CHARS = frozenset("{}[]();=<>|\\")
_CODE_SHARE = 0.08  # a guess that the tests fix: the code lines in them sit above it and the longest prose in them far below


def language_of(text: str) -> str | None:
    """`"pt"`, `"en"`, or `None` when the text does not say: a few words, a file name, a number, code, nothing."""
    prose = _URL.sub(" ", _TICKS.sub(" ", _FENCE.sub(" ", text)))
    if not prose.strip():
        return None
    if sum(c in _CODE_CHARS for c in prose) > _CODE_SHARE * len(prose):
        return None
    portuguese = english = words = 0
    for token in prose.split():
        token = token.strip(_EDGE)
        if not _WORD.fullmatch(token):
            continue
        words += 1
        word = token.lower().replace("’", "'")
        if word in _ENGLISH:
            english += 1
        elif word in _PORTUGUESE or _ACCENT.search(word):
            portuguese += 1
    # Portuguese needs one marker beside no English, or two beside any; English needs two beside no Portuguese in a
    # sentence of four words or more, or three that outweigh Portuguese three to one.
    if portuguese and not english and words >= 2:
        return "pt"
    if english >= 2 and not portuguese and words >= 4:
        return "en"
    if english >= 3 and english >= 3 * portuguese:
        return "en"
    if portuguese >= 2 and portuguese >= english:
        return "pt"
    return None


def languages_of(texts: Sequence[str], leads: Sequence[bool] = ()) -> list[str]:
    """One language per text: an undecided one takes the nearest decided text before it, else after it, else
    Portuguese. `leads` marks, text by text, the ones that belong to what follows them, as a heading does: an undecided
    one of those looks after it first, so "Next steps" over an English paragraph is English whatever came before."""
    found = [language_of(text) for text in texts]
    before: list[str | None] = []
    last: str | None = None
    for language in found:
        last = language or last
        before.append(last)
    after: list[str | None] = [None] * len(found)
    last = None
    for index in range(len(found) - 1, -1, -1):
        last = found[index] or last
        after[index] = last
    return [(after[index] or before[index] if index < len(leads) and leads[index] else before[index] or after[index])
            or "pt" for index in range(len(found))]
