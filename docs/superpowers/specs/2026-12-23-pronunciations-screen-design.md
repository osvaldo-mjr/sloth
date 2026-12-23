# The pronunciations screen: design

Approved by the owner on 2026-12-23, from a drawing of the window (kept on his
machine, outside git). He was offered this window alone or a whole settings
window with this as one tab, and chose this window alone.

## What it is, and why

Sloth already replaces a word by a spelling the voice says right: the table
that ships with it (`src/sloth/data/pronuncias.txt`) and the owner's own file
(`%APPDATA%\Sloth\pronuncias.txt`), one `written = spoken` per line. Until now
the only way to teach a word was to open that file in a text editor, guess a
spelling, read some text and listen.

The owner asked for a way to improve how Sloth speaks that does not go through
anybody else: "a place where we list the word and how it is pronounced in our
language", with the program doing the mapping. He first raised connecting
Sloth to an AI account for this and withdrew it the same day. **Nothing leaves
the computer.**

The screen is that place. What it adds to the file is **hearing a spelling
before keeping it**: finding the spelling the voice says right is trial and
error, and the window makes one try cost one click.

## Goals, and what it is not

- Add, change and remove the owner's own pronunciations without a text editor.
- Hear a word as the voice says it today, and hear a candidate spelling, in
  the voice and at the speed of a real reading.
- Not a settings window: speed, voice and start-with-Windows stay in the tray
  menu, the shortcuts stay in `config.json`.
- Not a phonetic editor: a spelling is ordinary letters, as in the file.
- The file stays. It is the one store; the screen reads and writes it, and a
  person who prefers the editor still can. Lines the screen does not
  understand (comments, anything else) are kept as they are.

## Approaches

1. **A window of our own in the tray program, drawn with tkinter** (chosen).
   It comes with Python, so nothing is added to the 1.8 GB install, and it
   runs in the same process, so the hear buttons use the voice already loaded
   on the card.
2. A window in a second process. Rejected: hearing would load the model a
   second time (seconds of wait, 1.7 GB more of video memory) or need the two
   processes to talk to each other.
3. A page in the browser served by the program. Rejected: an open port and a
   browser tab for a list of words.

## The window

Opened by the tray item **Open pronunciations** (*Abrir as pronúncias*), which
used to open the file, or on the selected word by the pronunciation shortcut
(below). Opening it again while it is open brings it to the
front; there is never a second one. Its words follow the Windows display
language like the rest of the program.

```
+- Sloth: pronunciations ---------------------------------- _ [] X -+
| When the text has the word on the left, the voice reads what is   |
| on the right.                                                     |
| +---------------------+------------------------+----------------+ |
| | Word in the text    | How the voice reads it |                | |
| | GitHub              | guit râb               | yours          | |
| | Ctrl                | contrôu                | comes with Sloth |
| | NVIDIA              | envídia                | comes with Sloth |
| +---------------------+------------------------+----------------+ |
| Word in the text           How the voice reads it                 |
| [ GitHub                ]  [ guit râb                ]            |
| [> Hear it as it is today] [> Hear it this way]  [Remove] [Save]  |
| Applies from the next reading.                                    |
+-------------------------------------------------------------------+
```

- **The list** holds the owner's words first, then the ones that ship, each
  group in alphabetical order, with a third column saying which is which.
  Choosing a row puts its word and its spelling in the two fields.
- **Hear it as it is today** says the word in the left field exactly as a
  reading would say it now, saved table and all.
- **Hear it this way** says what is typed in the right field, as it is.
- **Save** writes the pair to the owner's file. A word that ships and is
  changed becomes the owner's, and his spelling is the one used.
- **Remove** takes the owner's line away. If the word also ships, the shipped
  spelling comes back. A shipped word alone cannot be removed.
- The last line says "Applies from the next reading", and is where the window
  says what went wrong: a field left empty, a file that could not be written.
- Enter saves, Esc closes. Closing loses nothing: every Save is already on
  disk.
- Hearing never freezes the window, and stops any reading in progress, as a
  new reading does.
- If the window cannot be drawn on some computer, the tray item opens the file
  in the editor as before.

## Opening it on a word: the pronunciation shortcut

Added on 2026-12-23, asked for by the owner in his words: "a shortcut to select
a word that is said wrong, and with that shortcut it opens the pronunciation
for me to adjust". He chose **Ctrl+Alt+F**.

- The person selects a word anywhere and presses the shortcut. The window opens
  in front with **the word in the left field**, the **right field holding that
  word's spelling when the table already has one** (his own line or a shipped
  one, found by the table's own notion of the same word, `word_key`) and empty
  when it has none, the word's row selected when it is listed, and **the
  keyboard in the right field** with its text selected, ready to type a
  spelling, hear it and save.
- The selection is captured exactly the way a reading captures it: the same
  synthetic copy, the same clipboard put back, the same wait for the
  shortcut's own keys to be let go (here this shortcut's keys, not the
  reading's). What was captured is taken as plain text with the spaces around
  it removed.
- **A large selection is not a word:** more than one line, or more than 40
  characters, opens the window with the left field empty. **Nothing selected**
  (or a copy that could not be sent) also opens the window, as the tray item
  would. The short tone is never played by this shortcut.
- **It does not stop a reading in progress**, does not start one, and does not
  write the last-reading file. One press at a time is decided across both
  shortcuts; the window is opened once the press is decided, so a reading
  never waits for the window to be built.
- The shortcut is a setting, **`pronunciation_hotkey`**, starting at
  `ctrl+alt+f`, in `config.json` beside `hotkey`: read once at start, written
  among the defaults the first time, validated like `hotkey`. A file that lacks
  the key uses the starting value. If the two settings name the same
  combination, the reading keeps it and a notice says this one is the
  reading's. A shortcut another program holds is said with the notice that
  already exists for the reading's, naming this combination, and everything
  else still works.
- Opening the window by the tray item stays as it was: the fields as they
  were, the keyboard in the left field.

A selection all in capitals that a reading says with a line of other capitals
opens on that line: `GITHUB` selected opens with `GitHub` in the left field and
its spelling in the right one. The person came to fix what they heard, and
saving `GITHUB` as selected would add a line for the capitals alone and leave
the one every other capitalisation uses as it was. Typed in the left field,
`GITHUB` is still a word of its own.

## One rule of the table changes: capitals

Until now a word matched only as written, so `GitHub`, `Github` and `github`
were three lines. A person typing one word into a window expects one line.

- **A word written all in capitals matches only in capitals.** Acronyms
  collide with ordinary words: `SE` the state and `se` the conjunction.
- **Any other word matches in any capitalisation.** `GitHub` once covers
  `Github`, `github` and `GITHUB`.

This is the table's rule, so it holds for both files and for a line typed in
an editor. Two lines that differ only in capitals, neither all in capitals,
are the same word: the later one wins, and the owner's wins over the shipped.
Whole words only and longest first are unchanged.

## Left to the builder

The layout in pixels, fonts and theme (it should look like a plain Windows
dialog and be sharp on a scaled display), how the window's thread is kept
apart from the tray's, and the names of the new modules.
