# English read by an English voice

Asked by the owner on 2026-12-23: "Vamos fazer a leitura em inglês com voz em inglês". The day before, in his own
words, the idea was "quando o texto fosse todo em inglês, chamaria a voz em inglês". The first design
(`2026-12-22-sloth-design.md`) left this for later; this is that later.

## Why

He reads English every day: documentation, answers, error messages. Today the Portuguese voice reads it with the
Portuguese phonemizer, which is hard to follow. The model that is already installed speaks English.

## What was measured before designing (2026-12-23)

- The installed `voices-v1.0.bin` holds 54 voices. 28 are English: 20 American (`af_*`, `am_*`) and 8 British (`bf_*`,
  `bm_*`). Nothing has to be downloaded.
- The same model session serves every language; only the voice vector and the phonemizer's language change. An English
  segment costs no second model and no more video memory.
- The English phonemizer (`en-us`) reads `10,000`, `2.5%`, `3:30 PM`, `15:30`, `2 GB`, `v2.1` and `e.g.` in a way a
  listener follows. It reads `$9,000` as "dollar nine thousand", `12/25/2026` as "twelve slash twenty five slash…" and
  `2026-12-23` as "two thousand twenty six dash twelve dash twenty three".
- "open parenthesis", "close parenthesis", "quote" and "end quote" phonemize as the words they are.

## Goals

- A passage written in English is read by an English voice, with the English phonemizer, with no key pressed and no
  setting changed.
- A selection that mixes the two languages is read each passage in its own.
- Portuguese reading does not change: every existing case and test passes as it is, with English reading turned on.

## Non-goals

- No other language. Two: Portuguese and English.
- No English pronunciation table and no English number rules beyond the two below. English grows as Portuguese did:
  he reports what reads badly, and each report becomes a rule and a case.
- No switching of voice inside a paragraph. An English sentence quoted inside a Portuguese paragraph is read by the
  Portuguese voice, as today, and an English word in a Portuguese sentence is what his pronunciation table is for.

## Anti-goals

- Portuguese text read by the English voice. His Portuguese is full of English nouns ("fiz o deploy do build no
  GitHub"); a wrong switch there is worse than the feature not existing. When the text does not say, it is Portuguese.
- Anything sent to the internet, or a new dependency to tell two languages apart.

## Approaches

**How much text decides a language.** Three were weighed.

- The whole selection: one language for all of it. Simplest, and it is what "todo em inglês" literally asks for; but a
  Portuguese answer that quotes an English paragraph, or an English page with a Portuguese note, is read wrong in half.
- Each sentence: follows the text closest. Two voices trade places inside one paragraph, which sounds like two people
  interrupting each other, and a sentence is often too short to decide.
- **Each block (chosen):** a paragraph, a heading, a list item, a table row. Enough words to decide, and a change of
  voice lands where the text already pauses. A selection all in English is the case where every block agrees.

**How the language is told.** Two were weighed.

- A language-identification library (`lingua`, `langdetect`, fastText). Built for many languages, heavy or
  non-deterministic, and one more thing to install.
- **Function words (chosen):** the small words of each language ("the, of, and, is, with" against "o, de, que, não,
  para"), with Portuguese accents as Portuguese evidence. Between exactly these two languages they share almost
  nothing, an English noun in a Portuguese sentence is not one of them, and the code is a word list and a count:
  deterministic, tested by a list of texts, nothing installed.

## Design

### 1. Telling the language: `speech/detect.py` (new)

```python
def language_of(text: str) -> str | None       # "pt", "en", or None when the text does not say
def languages_of(texts: Sequence[str]) -> list[str]  # one of "pt" / "en" per text, never None
```

- `language_of` counts function words of each language (a word that both languages have, such as `a`, `as`, `do`,
  `no`, is on neither list) and Portuguese accented letters. It returns `"en"` only on clear evidence, `"pt"` on clear
  evidence, and `None` otherwise: one to three words, a file name, a number, a line of code, nothing at all.
- It reads the block's raw text, before cleaning. Addresses and what stands between backticks are not words of the
  sentence and are not counted.
- `languages_of` settles each `None` by its neighbours: the nearest decided text before it, else the nearest after it,
  else `"pt"`. So a two-word heading over English paragraphs is English, the same heading over Portuguese ones is
  Portuguese, and a selection of two words is Portuguese, as today.
- The thresholds are the builder's, fixed by tests: a list of real-style texts of both languages and of the mixtures
  his text has. Portuguese wins a doubt.

### 2. A segment knows its language

- `Segment(text, pause, language="pt")`.
- `segments_from_blocks(blocks, pronunciations, english=True)`: with `english` false every block is Portuguese and
  nothing is detected. Otherwise `languages_of` is given one text per block: the block's text, a row's cells joined by
  a space, and `""` for a code block, which therefore takes its neighbours' language.
- A block is cleaned in its language (`clean(text, language)`), cut into sentences with that language's abbreviations
  (`Mr.`, `Mrs.`, `Ms.`, `vs.`, `etc.` do not end an English sentence), and a code block says "trecho de código" or
  "code block".
- The pronunciation table is applied to Portuguese segments only. Its spoken forms are Portuguese spellings
  (`hold = rold`), which an English phonemizer would read as nonsense.
- `prepare(html, text, pronunciations, english=True)` passes it on.

### 3. Cleaning an English passage: `clean(text, language="pt")`

The steps that take things out are the same in both languages: composing, invisible characters, emoji, arrows,
decoration, markdown, addresses ("link example.com"), symbol runs, whitespace, and at the end the dashes and the test
for nothing left to say.

The steps that write Portuguese words (money, dates, clock times, sizes, number separators, `15h30`) run on Portuguese
only. English gets, in `speech/english.py` (new):

- **Money.** `$9,000` is "9000 dollars"; `$1` is "1 dollar"; `$9,000.50` is "9000 dollars and 50 cents"; `$9k` is
  "9 thousand dollars"; `$2.5M` is "2.5 million dollars"; `€50`, `50€`, `£20`, `R$ 9.000,00` and `9,000 USD` are said
  with "euros", "pounds", "reais" and "dollars". The patterns and the reading of the separators are the Portuguese
  rule's own (`_AMOUNT_SIGN_FIRST`, `_AMOUNT_SIGN_LAST`, `_amount_value`), used and not copied; only the words differ.
- **Dates.** `12/25/2026` and `2026-12-25` are "December 25, 2026". Month first, the American way, and day first when
  only that is a real date (`25/12/2026`). The pattern is the Portuguese rule's own. A time after the date stays as
  written, after "at": `2026-12-23 15:30` is "December 23, 2026 at 15:30".

Parentheses and quotations are announced in English, by the same code with other words: "open parenthesis, …, close
parenthesis" and "quote, …, end quote". `parentheses_in_words` and `quotations_in_words` take the two wordings as
arguments; everything else about them (what is an aside, four words or more) is one rule for both languages.

### 4. The voice path

- `Engine.speak(text, speed, voice, language)`: the voice and the phonemizer's language come with each call.
  `Engine.voices(initials)` lists the voices whose names start with one of the letters: `"p"`, `"ab"`.
- The reader is given the voice of each language and asks the engine with the segment's own. A voice changed from the
  tray is used from the next reading, as today.
- The phonemizer's language for English follows the voice's name: `b…` is `en-gb`, anything else `en-us`. For
  Portuguese it stays the `language` setting.
- The `LEAD_IN` in front of every segment was measured with `pf_dora`. It is measured again with the English voice,
  the same way and with no sound played, and kept, changed or made per language by that measurement.

### 5. The setting and the tray

- `english_voice`, a text, `"af_heart"` to start. `""` turns English reading off: everything is read by the Portuguese
  voice, exactly as before this design.
- The tray gets a submenu under the voice's: "Voz para inglês" / "Voice for English". Its first entry is "Nenhuma: ler
  tudo com a voz em português" / "None: read everything with the Portuguese voice", then the 28 names, the chosen one
  marked.

### 6. The record

- The last-reading file and the case files write an English segment as `<text> >> <pause name> en`. A Portuguese line
  is written as today, so every existing case is unchanged.
- New cases in `tests/cases/`: one all in English, one mixed.

## Decisions taken for the owner (his to flip)

| Decision | Taken | The other way |
|---|---|---|
| What decides a language | each block | the whole selection |
| The English voice | `af_heart`, American | any of the 28, from the tray |
| Parentheses and quotations in English | announced, in English words | left to the voice's own breath |
| A selection of one to three English words | Portuguese voice | English when the words are known English |

## As built (2026-12-23)

- **Telling the language.** `languages_of(texts, leads=())`: a text flagged in `leads` belongs to what follows it and
  looks after it first. Headings are flagged, so "Next steps" over English paragraphs is English even after a
  Portuguese paragraph. `language_of` says `"en"` on two English function words, no Portuguese evidence and four words
  or more, or on three English ones that outweigh the Portuguese three to one; `"pt"` on one Portuguese marker beside
  no English one, or two that are not outnumbered. A text with more than 8% of code characters says nothing.
- **Measured on real text that day.** `README.md` read as a selection: 305 segments, all English. Six Portuguese plan
  pages on the owner's disk: every Portuguese segment Portuguese, and the one English paragraph one of them quotes,
  English. Every block of the 13 cases that existed: none English.
- **The shared mechanism has a file of its own**, `speech/money_and_dates.py`: what counts as an amount or a date, with
  no word of any language in it. `rules.py` and `english.py` give it their words. `english.py` could not import the
  patterns from `rules.py`, which imports `english.py` for its steps.
- **English wording beyond the examples.** Pounds take "penny" and "pence", reais "centavo" and "centavos"; with a
  magnitude the currency is plural (`$1M` is "1 million dollars"). `Dr.` is among the English abbreviations.
- **The voice path.** `voice/voices.py` holds `Voice(name, language)` and `voices_for`; the reader is given the two
  voices (`Reader(..., voices)`, `set_voices`) and copies them when a reading starts. The engine holds no voice.
- **The lead-in stays** for English: with `af_heart` the first sound came out longer with it in 9 sentences of 10 and
  never shorter. The figures are in the comment in `voice/engine.py`.
- **The listen buttons of the pronunciations window stay Portuguese**: the table they try is the Portuguese voice's.
- **Known and left.** A long English quotation inside a Portuguese sentence can outweigh the sentence around it and
  take the block to the English voice (`Ele disse "the build is done and it is on the server" e saiu`). English forms
  not covered: `10.000`, `15h30`, `1.2k`, `100ms`, `24/7`, `1/2`, `#1`, `C#`, `~5`, `the 1990s`, `$0.125`.
- **Found beside it, and fixed the same day at the owner's word.** `tests/test_engine_gpu.py::test_a_segment_with_nothing_to_pronounce_raises_nothing_to_say`
  had failed since the lead-in was added on 2026-12-22: with a comma in front, the library always found something to
  say, so `-` gave 0.2 s of sound and no `NothingToSay`. The engine now phonemizes the segment itself, refuses one
  whose phonemes hold no sound, and hands the library the phonemes. The sound is the same: two sentences differed
  from the old path by 6e-08 at most, which is what two runs of the old path differ by.

## Left to the builder

The word lists and thresholds, the reader's internals, the English wording of amounts beyond the examples, and what
the measurements of the lead-in say.
