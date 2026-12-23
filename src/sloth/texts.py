"""Every sentence the program shows a person, in Portuguese and in English: menu labels, notices, the download's lines
and the headers of the files written for the owner.

`texts.MENU_SPEED` is that sentence in the language `sloth.win.language` chooses at the moment it is read, so the rest
of the program reads a name and never a language. Each sentence is one `Both`, whose two fields are required: a
sentence written in one language only does not import, and the tests check that both have the same `{placeholders}`.

Only what a person reads lives here. What the voice says stays Portuguese, because the voice is Portuguese; file
names and log lines are not translated.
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
    "MENU_VOICE": Both(pt="Voz", en="Voice"),
    "MENU_PRONUNCIATIONS": Both(pt="Abrir as pronúncias", en="Open pronunciations"),
    "MENU_LAST_READING": Both(pt="Ver a última leitura", en="See the last reading"),
    "MENU_STARTUP": Both(pt="Abrir com o Windows", en="Start with Windows"),
    "MENU_QUIT": Both(pt="Sair", en="Quit"),
    "MENU_NO_VOICES": Both(pt="Nenhuma voz disponível", en="No voices available"),
    "DECIMAL_MARK": Both(pt=",", en="."),  # in the speeds of the menu: 1,3 or 1.3

    # Notices (the tray icon's balloon)
    "TITLE": Both(pt="Sloth", en="Sloth"),
    "NO_GPU": Both(pt="Não consegui usar a placa de vídeo", en="I could not use the graphics card"),
    "MODEL_MISSING": Both(pt="Faltam os arquivos da voz. Rode o instalador de novo.",
                          en="The voice files are missing. Run the installer again."),
    "NO_SOUND": Both(pt="Não consegui usar o som do computador", en="I could not use the computer's sound"),
    "READING_FAILED": Both(pt="Não consegui ler este texto", en="I could not read this text"),
    "HOTKEY_TAKEN": Both(
        pt="O atalho {hotkey} já está em uso por outro programa. Troque o atalho no arquivo "
           "%APPDATA%\\Sloth\\config.json, depois feche e abra o Sloth.",
        en="The shortcut {hotkey} is already used by another program. Change the shortcut in the file "
           "%APPDATA%\\Sloth\\config.json, then quit and reopen Sloth."),
    "HOTKEY_FAILED": Both(pt="Não consegui ligar o atalho {hotkey}. Feche e abra o Sloth.",
                          en="I could not turn on the shortcut {hotkey}. Quit and reopen Sloth."),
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

    # Downloading the voice's files (`python -m sloth.models`, run by the installer)
    "MODELS_IN_PLACE": Both(pt="Os arquivos do modelo já estão no lugar.", en="The model files are already in place."),
    "MODELS_DOWNLOADING": Both(pt="Baixando {name} ({megabytes} MB)…", en="Downloading {name} ({megabytes} MB)..."),
    "MODELS_CHECKED": Both(pt="Conferido.", en="Checked."),
    "MODELS_MISMATCH": Both(pt="O arquivo {name} chegou diferente do esperado e foi descartado.",
                            en="The file {name} did not arrive as expected and was discarded."),

    # The owner's pronunciation file, created on first use. The example is the same in both: the voice is Portuguese.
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
