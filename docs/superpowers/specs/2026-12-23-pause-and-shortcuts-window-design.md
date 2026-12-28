# Pause, a shortcuts window, and three reading rules

Date: 2026-12-23. Asked for by the owner after a day of use.

## Why

- A reading can only be stopped, and stopping loses the place. The owner wants to pause and go on.
- There are now three shortcuts and the only way to change one is to edit `config.json` by hand.
- After saving a pronunciation the fields stay filled, which reads as "not saved yet".
- A word taught to the table is not recognised in its plural.
- What is inside parentheses or quotation marks is read as if it were part of the sentence around it. The voice cannot
  lower its tone the way a person does, so nothing tells the listener an aside began or ended.

## Goals

1. One shortcut pauses a reading and the same one goes on with it.
2. A window where each shortcut is changed by pressing the new combination.
3. Saving a pronunciation empties the fields and says what was saved.
4. A table word is also found with an `s` after it.
5. An aside in parentheses and a quotation are announced in words.

## Not goals

- No pause button in the tray or in a window; the shortcut is the control.
- No settings window for anything other than the shortcuts.
- No reading rule a person writes (regular expressions in a file). Decided against on 2026-12-23: a pattern needs
  logic and a test, and the pronunciations window already takes a phrase.
- No English reading rules. Sloth reads Portuguese; where a written form is ambiguous the Brazilian reading wins.

## 1. Pause

- New setting `pause_hotkey`, default `ctrl+alt+p`, validated like the other two.
- Pressed while a reading sounds: the sound stops within 0.1 s and the reading keeps its place.
- Pressed while paused: the reading goes on **from the start of the segment that was sounding**, not from the middle
  of a word. A pause that fell inside the silence after a segment goes on with the next segment.
- Pressed when nothing is being read: nothing happens. No tone, no notice.
- The reading shortcut while paused does what it does while reading: it stops the reading for good. A new reading
  started from anywhere (the window's hear buttons included) replaces a paused one, as it replaces a sounding one.
- While paused the sound device is given back, as after a stop.
- A reading left paused for the idle time (`idle_minutes`) is stopped, so the engine is unloaded as it would be after a
  stop. Nothing is said about it.
- `reader.reading` stays true while paused: a paused reading is still the reading.
- When `pause_hotkey` names the combination of the reading shortcut or of the pronunciation shortcut, the earlier one
  keeps it and the later one is said and not started. Order: reading, pronunciation, pause. As built, the one notice
  for this is `HOTKEY_SAME_AS_ANOTHER`, which names the shortcut and what each of the two that hold it does.
- As built: a go-on takes effect within 50 ms; an error of the engine met while paused is said after going on, in
  the order it would have had while sounding; with `idle_minutes` at 0 a pause is a stop.

## 2. The shortcuts window

- Tray item "Atalhos" / "Shortcuts", below "Abrir pronúncias".
- Same Tk thread, same look and same DPI handling as the pronunciations window; opening one does not close the other.
  What both windows need is used by both, not copied.
- Three rows, in this order, each with what the shortcut does, the combination it has now, and a "Mudar" / "Change"
  button:
  1. Ler a seleção, ou parar a leitura / Read the selection, or stop the reading
  2. Pausar e continuar a leitura / Pause and go on with the reading
  3. Abrir as pronúncias na palavra selecionada / Open the pronunciations on the selected word
- "Mudar" puts the row in a waiting state ("Aperte a nova combinação…" / "Press the new combination…"). The next key
  pressed together with at least one of Ctrl, Alt or Shift becomes the row's combination, written the way
  `parse_combo` reads it. Esc leaves the row as it was. A key alone, with no modifier, is refused with a sentence.
- A combination is applied at once, not on closing: the setting is saved one key at a time (`save_setting`) and the
  running shortcut is replaced without restarting the program.
- Refused, with a sentence in the window and the old combination kept and still working:
  - the combination another row already has;
  - a combination another program holds (the registration fails).
- "Restaurar os padrões" / "Restore the defaults" puts the three back, each under the same checks.
- While a row waits for a combination, the three shortcuts themselves must not fire on the keys being pressed.
- A combination is shown as people write it: `Ctrl+Shift+Espaço` / `Ctrl+Shift+Space`, `Ctrl+Alt+P`.
- When the window cannot be built, the tray item opens `config.json` in the editor, as the pronunciations item falls
  back to its file.
- As built:
  - Shift alone is accepted only with F1 to F24. Shift with a letter is how a capital is typed, and registered
    system-wide it would swallow every one of them.
  - A refusal about the key itself (a key alone, Shift with a typing key, a key `parse_combo` does not read, the
    Windows key, the copy chord) keeps the row waiting. A refusal about who has the combination ends the wait.
  - The waiting row's button reads "Cancelar" / "Cancel", and the other buttons are off while it waits. The wait also
    ends when the window is closed or the program loses the keyboard, so the shortcuts never stay off unattended.
  - While a row waits the three listeners are stopped, which is also what lets the window see the keys: Windows never
    delivers a registered combination to a window.
  - The notices at the start (`HOTKEY_TAKEN`, `HOTKEY_FAILED`, `HOTKEY_SAME_AS_ANOTHER`) send the person to this
    window, and name a shortcut by what it does, not by its key in `config.json`.
  - Both windows are `Toplevel`s of one hidden root on one thread (`window_thread.py`), drawn with one look
    (`window_look.py`).

## 3. Saving a pronunciation empties the fields

- After a save that worked: both fields empty, no row selected, the list read again (the saved word is in it), the
  cursor in the word field, and the status line says what was saved: "Guardado: application" / "Saved: application".
- A save that was refused keeps the fields as they were, as today.
- Remove is unchanged.

## 4. Plural

- A table word is also matched with an `s` right after it, and is then said as its spoken form followed by `s`:
  `application = apliqueichon` reads `applications` as `apliqueichons`.
- A line for the plural itself wins over the rule.
- The capitals rule is the word's: `API` (all capitals, matched only as written) is matched in `APIs`, not in `apis`.
- Only when the spoken form ends in a letter; a spoken form that ends in punctuation has no plural.
- Only an added `s`. `processes` and Portuguese plurals are a line the person writes.
- As built: a written form that already ends in `s` has no plural, or `bytes` would also answer for `bytess`.

## 5. Parentheses, quotation marks and dashes

How a person reads them aloud: with a pause and a change of tone. Saying "abre aspas ... fecha aspas" is what
newsreaders and people dictating do; the voice cannot change its tone on request, so words are the mark.

- **Parentheses, always in words.** `O arquivo (config.json) fica na pasta.` is said
  `O arquivo, abre parênteses, config.json, fecha parênteses, fica na pasta.` The commas are the breath; none is
  doubled beside punctuation that is already there, and none is left before a full stop.
  Not an aside, left as written: a parenthesis glued to the word before it (`f(x)`, `arquivo(s)`, `print()`), a list
  marker (`a)`, `1)`), an empty pair, a pair that does not close in the same paragraph. As built, also a pair that
  numbers an item along a sentence (`(a)`, `(1)`, `(12)`, `(iv)`: one letter, one or two digits, a small Roman
  numeral), and a smiley (`:)`).
- **Quotation marks, in words only around a quotation.** Four words or more between the marks is said
  `abre aspas, ..., fecha aspas`. Fewer (a word, a button's name, a term) stays as it is today. Marks: `"…"`, `“…”`,
  `«…»`, and `'…'` / `‘…’` only when they wrap whole words (an apostrophe inside a word is no mark). A mark with no
  partner in the same paragraph is left as written. Inches (`15"`) are no mark.
- **Dashes, a pause and no word.** A spaced `—` or `–` inside a sentence is a breath, and one that opens a line of
  dialogue is dropped. A dash does not say whether it opens or closes, so it is never named. Whether the voice
  already breathes at a dash is measured before anything is rewritten; a hyphen is never touched.
  As measured on 2026-12-23 (two sentences, `pf_dora`, speed 1.3; the figures are at the top of
  `src/sloth/speech/asides.py`): the voice breathes at a spaced em dash as at a comma, so `—` is left as written; an
  en dash is not in the voice's alphabet and said nothing, so a spaced `–` becomes a comma, except between two numbers
  (`10 – 20`).
- Known to read badly still: a list marker inside an aside (`(passos: 1) abrir 2) fechar)`) closes the aside early.

## What is left to the builder

Names of functions and files, how the Tk thread serves two windows, how a running shortcut is replaced, how the
player holds a reading, and the wording of the refusals, in both languages.

## Changed on 2026-12-28: a paused reading is not lost

Two decisions above were reversed after the owner lost a paused reading while teaching a word.

- A word heard in the pronunciations window no longer replaces the reading. The reading, sounding or paused, gives the
  sound up and keeps its place, and the pause shortcut goes on with it, during the word or after it. The reading
  shortcut still ends it for good, and a new reading still replaces it.
- A reading left paused for the idle time is no longer stopped. Its thread ends and the engine is unloaded as before,
  and what it had left to say is kept: going on loads the engine again and synthesizes from the segment the pause
  cut. With `idle_minutes` at 0 a pause therefore still keeps the place.

The reading goes on as it was prepared: a pronunciation saved while it waited is used from the next reading.
