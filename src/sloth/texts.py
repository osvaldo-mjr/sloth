"""Every sentence the program shows a person, in Portuguese and in English: menu labels, notices, the pronunciations
and the shortcuts windows (the names of keys among them), the download's lines and the headers of the files written for
the owner.

`texts.MENU_SPEED` is that sentence in the language `sloth.win.language` chooses at the moment it is read, so the rest
of the program reads a name and never a language. Each sentence is one `Both`, whose two fields are required: a
sentence written in one language only does not import, and the tests check that both have the same `{placeholders}`.

Only what a person reads lives here. What the voice says is not: it is said in the language of the passage it reads,
by the cleaning in `sloth.speech`, whatever language the program shows; file names and log lines are not translated.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import NamedTuple

from sloth.win import language


class Both(NamedTuple):
    pt: str
    en: str


SENTENCES: dict[str, Both] = {
    # Tray menu
    "MENU_SPEED": Both(pt="Velocidade", en="Speed"),
    "MENU_VOICE": Both(pt="Voz", en="Voice"),  # the Portuguese voice
    "MENU_ENGLISH_VOICE": Both(pt="Voz para inglês", en="Voice for English"),
    "MENU_NO_ENGLISH_VOICE": Both(pt="Nenhuma: ler tudo com a voz em português",
                                  en="None: read everything with the Portuguese voice"),
    "MENU_PRONUNCIATIONS": Both(pt="Abrir as pronúncias", en="Open pronunciations"),
    "MENU_SHORTCUTS": Both(pt="Atalhos", en="Shortcuts"),
    "MENU_LAST_READING": Both(pt="Ver a última leitura", en="See the last reading"),
    "MENU_STARTUP": Both(pt="Abrir com o Windows", en="Start with Windows"),
    "MENU_QUIT": Both(pt="Sair", en="Quit"),
    "MENU_NO_VOICES": Both(pt="Nenhuma voz disponível", en="No voices available"),
    "MENU_CHATTERBOX": Both(pt="Chatterbox (mais natural, usa mais a placa de vídeo)",
                            en="Chatterbox (more natural, heavier on the graphics card)"),
    "MENU_CHATTERBOX_READS_ENGLISH": Both(pt="A Chatterbox lê o inglês ela mesma",
                                          en="Chatterbox reads English itself"),
    "DECIMAL_MARK": Both(pt=",", en="."),  # in the speeds of the menu: 1,3 or 1.3

    # Notices (the tray icon's balloon)
    "TITLE": Both(pt="Sloth", en="Sloth"),
    "NO_GPU": Both(pt="Não consegui usar a placa de vídeo", en="I could not use the graphics card"),
    "MODEL_MISSING": Both(pt="Faltam os arquivos da voz. Rode o instalador de novo.",
                          en="The voice files are missing. Run the installer again."),
    "CHATTERBOX_CHOSEN": Both(pt="A voz Chatterbox está carregando. Leva de meio minuto a um minuto.",
                              en="The Chatterbox voice is loading. It takes half a minute to a minute."),
    "CHATTERBOX_LOADING": Both(
        pt="A voz Chatterbox ainda está carregando. A leitura começa quando ela estiver pronta.",
        en="The Chatterbox voice is still loading. The reading starts when it is ready."),
    "CHATTERBOX_NOT_INSTALLED": Both(
        pt="A voz Chatterbox não está instalada neste computador. Lendo com a outra voz.",
        en="The Chatterbox voice is not installed on this computer. Reading with the other voice."),
    "CHATTERBOX_FAILED": Both(
        pt="A voz Chatterbox não funcionou. Ela precisa de uns 3 GB livres na placa de vídeo. Você pode escolher outra "
           "voz no menu.",
        en="The Chatterbox voice did not work. It needs about 3 GB of free video memory. You can choose another voice "
           "in the menu."),
    "NO_SOUND": Both(pt="Não consegui usar o som do computador", en="I could not use the computer's sound"),
    "READING_FAILED": Both(pt="Não consegui ler este texto", en="I could not read this text"),
    # The three below send the person to MENU_SHORTCUTS; {hotkey} is written as people write it (`combos.shown`).
    "HOTKEY_TAKEN": Both(
        pt="O atalho {hotkey} já está em uso por outro programa. Escolha outro em Atalhos, no menu do Sloth perto do "
           "relógio.",
        en="The shortcut {hotkey} is already used by another program. Choose another in Shortcuts, in Sloth's menu "
           "near the clock."),
    # {setting} names the same combination as {other}, a setting before it, which keeps it; both are what the
    # shortcut does, as the shortcuts window says it.
    "HOTKEY_SAME_AS_ANOTHER": Both(
        pt="O atalho {hotkey} é de \"{other}\" e também estava em \"{setting}\", que ficou sem atalho. Escolha outro "
           "em Atalhos, no menu do Sloth perto do relógio.",
        en="The shortcut {hotkey} belongs to \"{other}\" and was also set for \"{setting}\", which has no shortcut "
           "now. Choose another in Shortcuts, in Sloth's menu near the clock."),
    "HOTKEY_FAILED": Both(
        pt="Não consegui ligar o atalho {hotkey}. Escolha outro em Atalhos, no menu do Sloth perto do relógio, ou "
           "feche e abra o Sloth.",
        en="I could not turn on the shortcut {hotkey}. Choose another in Shortcuts, in Sloth's menu near the clock, "
           "or quit and reopen Sloth."),
    "START_FAILED": Both(
        pt="Não consegui iniciar o Sloth. Feche e abra o Sloth; se acontecer de novo, o motivo está em "
           "%LOCALAPPDATA%\\Sloth\\sloth.log.",
        en="I could not start Sloth. Quit and reopen Sloth; if it happens again, the reason is in "
           "%LOCALAPPDATA%\\Sloth\\sloth.log."),
    "SETTINGS_RESET": Both(
        pt="Não consegui ler todas as configurações. Usei os valores padrão onde havia erro.",
        en="I could not read all the settings. I used the default values where there was an error."),
    "PRONUNCIATIONS_UNREADABLE": Both(
        pt="Não consegui ler o arquivo de pronúncias. Vou ler sem as suas pronúncias até ele ser corrigido.",
        en="I could not read the pronunciations file. I will read without your pronunciations until it is fixed."),
    "NO_LAST_READING": Both(pt="Ainda não há uma última leitura", en="There is no last reading yet"),
    "CANNOT_OPEN": Both(pt="Não consegui abrir o arquivo", en="I could not open the file"),

    # The pronunciations window (`pronunciation_window`), opened by MENU_PRONUNCIATIONS
    "PRON_TITLE": Both(pt="Sloth: pronúncias", en="Sloth: pronunciations"),
    "PRON_HINT": Both(pt="Quando o texto tiver a palavra da esquerda, a voz lê o que está na direita.",
                      en="When the text has the word on the left, the voice reads what is on the right."),
    "PRON_WORD": Both(pt="Palavra no texto", en="Word in the text"),
    "PRON_SPELLING": Both(pt="Como a voz deve ler", en="How the voice reads it"),
    "PRON_YOURS": Both(pt="tua", en="yours"),
    "PRON_SHIPPED": Both(pt="vem com o Sloth", en="comes with Sloth"),
    "PRON_HEAR_TODAY": Both(pt="▶ Ouvir como está hoje", en="▶ Hear it as it is today"),
    "PRON_HEAR_THIS_WAY": Both(pt="▶ Ouvir assim", en="▶ Hear it this way"),
    "PRON_REMOVE": Both(pt="Remover", en="Remove"),
    "PRON_SAVE": Both(pt="Guardar", en="Save"),
    "PRON_APPLIES": Both(pt="Vale a partir da próxima leitura.", en="Applies from the next reading."),
    "PRON_SAVED": Both(pt="Guardado: {word}", en="Saved: {word}"),  # and the fields are empty again
    "PRON_WORD_EMPTY": Both(pt="Escreva primeiro a palavra, no campo da esquerda.",
                            en="Write the word first, in the field on the left."),
    "PRON_SPELLING_EMPTY": Both(pt="Escreva como a voz deve ler, no campo da direita.",
                                en="Write how the voice should read it, in the field on the right."),
    "PRON_WORD_EQUALS": Both(pt="A palavra não pode ter o sinal =.", en="The word cannot have the = sign."),
    "PRON_WORD_HASH": Both(pt="A palavra não pode começar com #.", en="The word cannot start with #."),
    "PRON_LINE_BREAK": Both(pt="Escreva numa linha só, sem quebra de linha.", en="Write it on one line, with no line break."),
    "PRON_NOTHING_TO_SAY": Both(pt="Nessa palavra não há nada que a voz leia.",
                                en="There is nothing in that word for the voice to read."),
    "PRON_UNREADABLE": Both(pt="Não consegui ler o arquivo de pronúncias. Ele fica como está até ser corrigido.",
                            en="I could not read the pronunciations file. It stays as it is until it is fixed."),
    "PRON_UNWRITABLE": Both(pt="Não consegui guardar no arquivo de pronúncias. Tente de novo.",
                            en="I could not write to the pronunciations file. Try again."),

    # The shortcuts window (`shortcuts_window`), opened by MENU_SHORTCUTS. What each shortcut does, a row each:
    "KEYS_READING": Both(pt="Ler a seleção, ou parar a leitura", en="Read the selection, or stop the reading"),
    "KEYS_PAUSE": Both(pt="Pausar e continuar a leitura", en="Pause and go on with the reading"),
    "KEYS_PRONUNCIATION": Both(pt="Abrir as pronúncias na palavra selecionada",
                               en="Open the pronunciations on the selected word"),
    "KEYS_TITLE": Both(pt="Sloth: atalhos", en="Sloth: shortcuts"),
    "KEYS_HINT": Both(pt="Para trocar um atalho, clique em Mudar e aperte a nova combinação de teclas.",
                      en="To change a shortcut, click Change and press the new key combination."),
    "KEYS_CHANGE": Both(pt="Mudar", en="Change"),
    "KEYS_CANCEL": Both(pt="Cancelar", en="Cancel"),  # the waiting row's button
    "KEYS_RESTORE": Both(pt="Restaurar os padrões", en="Restore the defaults"),
    "KEYS_WAITING": Both(pt="Aperte a nova combinação…", en="Press the new combination…"),
    # The last line: what it says when nothing went wrong, while a row waits, and after a change.
    "KEYS_APPLIES": Both(pt="Um atalho mudado vale na hora.", en="A changed shortcut works at once."),
    "KEYS_WAITING_HINT": Both(pt="Segure Ctrl, Alt ou Shift e aperte a tecla. Esc deixa como estava.",
                              en="Hold Ctrl, Alt or Shift and press the key. Esc leaves it as it was."),
    "KEYS_SAVED": Both(pt="Guardado: {shortcut}", en="Saved: {shortcut}"),
    "KEYS_RESTORED": Both(pt="Os padrões estão de volta.", en="The defaults are back."),
    # A combination refused: the row keeps the one it had, and it works.
    "KEYS_SAME_AS_ROW": Both(pt="{shortcut} já é o atalho de \"{other}\". Ficou como estava.",
                             en="{shortcut} is already the shortcut to \"{other}\". Nothing changed."),
    "KEYS_TAKEN": Both(pt="{shortcut} já está em uso por outro programa. Ficou como estava.",
                       en="{shortcut} is already used by another program. Nothing changed."),
    "KEYS_FAILED": Both(pt="Não consegui ligar {shortcut}. Ficou como estava.",
                        en="I could not turn on {shortcut}. Nothing changed."),
    "KEYS_UNSAVED": Both(pt="Não consegui guardar no arquivo config.json, então ficou como estava.",
                         en="I could not write to the file config.json, so nothing changed."),
    # A key's name in a combination: the others are written alike in both.
    "KEY_SPACE": Both(pt="Espaço", en="Space"),
    "KEY_LEFT": Both(pt="Seta para a esquerda", en="Left arrow"),
    "KEY_UP": Both(pt="Seta para cima", en="Up arrow"),
    "KEY_RIGHT": Both(pt="Seta para a direita", en="Right arrow"),
    "KEY_DOWN": Both(pt="Seta para baixo", en="Down arrow"),
    # A key pressed that cannot be a combination (`combos.read_press`); the row keeps waiting for another.
    "KEYS_NEEDS_MODIFIER": Both(pt="Aperte a tecla junto com Ctrl, Alt ou Shift.",
                                en="Press the key together with Ctrl, Alt or Shift."),
    "KEYS_SHIFT_TYPES": Both(
        pt="Só com Shift, use uma tecla de F1 a F24: com as outras, Shift é para escrever. Junte Ctrl ou Alt.",
        en="With Shift alone, use a key from F1 to F24: with the others, Shift is for typing. Add Ctrl or Alt."),
    "KEYS_NOT_A_KEY": Both(
        pt="Essa tecla não entra num atalho. Servem as letras, os números, F1 a F24, Espaço, Enter, Tab, Backspace, "
           "Insert, Delete, Home, End, Page Up, Page Down e as setas.",
        en="That key cannot be in a shortcut. These can: letters, digits, F1 to F24, Space, Enter, Tab, Backspace, "
           "Insert, Delete, Home, End, Page Up, Page Down and the arrows."),
    "KEYS_WINDOWS_KEY": Both(pt="A tecla do Windows não entra nos atalhos do Sloth.",
                             en="The Windows key cannot be in Sloth's shortcuts."),
    "KEYS_COPY_CHORD": Both(pt="{shortcut} é o que o Sloth aperta para copiar a seleção, então não pode ser um atalho.",
                            en="{shortcut} is what Sloth presses to copy the selection, so it cannot be a shortcut."),

    # Downloading a voice's files (`python -m sloth.models`, run by the installers)
    "MODELS_IN_PLACE": Both(pt="Os arquivos do modelo já estão no lugar.", en="The model files are already in place."),
    "MODELS_DOWNLOADING": Both(pt="Baixando {name} ({megabytes} MB)...", en="Downloading {name} ({megabytes} MB)..."),
    "MODELS_CHECKED": Both(pt="Conferido.", en="Checked."),
    "MODELS_UNKNOWN": Both(pt="Não conheço \"{name}\". Rode sem nada depois de sloth.models, ou com chatterbox.",
                           en="I do not know \"{name}\". Run it with nothing after sloth.models, or with chatterbox."),
    "MODELS_MISMATCH": Both(pt="O arquivo {name} chegou diferente do esperado e foi descartado.",
                            en="The file {name} did not arrive as expected and was discarded."),

    # The check of the second voice (`python -m sloth.voice.chatterbox_check`, run by its installer)
    "CHATTERBOX_PIECE_MISSING": Both(pt="Falta um arquivo da voz Chatterbox: {name}",
                                     en="A file of the Chatterbox voice is missing: {name}"),

    # The owner's pronunciation file, created on first use. The example is the same in both: the table is read by the
    # Portuguese voice alone.
    "PRONUNCIATIONS_HEADER": Both(
        pt="# Aqui você ensina ao Sloth como falar uma palavra.\n"
           "# Escreva uma por linha, assim:  escrito = falado\n"
           "# Linhas que começam com # são ignoradas. Exemplo (tire o # para usar):\n"
           "# RAM = ram\n",
        en="# Here you teach Sloth how to say a word.\n"
           "# Write one per line, like this:  written = spoken\n"
           "# Lines that start with # are ignored. Example (remove the # to use it):\n"
           "# RAM = ram\n"),

    # Header of the last-reading file
    "LAST_READING_HEADER": Both(
        pt="# Sloth: última leitura. Cole este arquivo num caso de teste para refazer a leitura.",
        en="# Sloth: last reading. Paste this file into a test case to redo the reading."),
}


def in_language(chosen: str) -> SimpleNamespace:
    """Every sentence in one language, `"pt"` or `"en"`, as attributes with the same names."""
    if chosen not in language.LANGUAGES:
        raise ValueError(f"not a language of the program: {chosen!r}")
    return SimpleNamespace(**{name: getattr(both, chosen) for name, both in SENTENCES.items()})


def __getattr__(name: str) -> str:
    both = SENTENCES.get(name)
    if both is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(both, language.current())


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(SENTENCES))
