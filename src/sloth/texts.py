"""Every Portuguese sentence the program shows a person: menu labels, notices and the download's lines, as named
constants."""

# Tray menu
MENU_SPEED = "Velocidade"
MENU_VOICE = "Voz"
MENU_PRONUNCIATIONS = "Abrir as pronúncias"
MENU_LAST_READING = "Ver a última leitura"
MENU_STARTUP = "Abrir com o Windows"
MENU_QUIT = "Sair"
MENU_NO_VOICES = "Nenhuma voz disponível"

# Notices (the tray icon's balloon)
TITLE = "Sloth"
NO_GPU = "Não consegui usar a placa de vídeo"
MODEL_MISSING = "Faltam os arquivos da voz. Rode o instalador de novo."
NO_SOUND = "Não consegui usar o som do computador"
READING_FAILED = "Não consegui ler este texto"
HOTKEY_TAKEN = ("O atalho {hotkey} já está em uso por outro programa. Troque o atalho no arquivo "
                "%APPDATA%\\Sloth\\config.json, depois feche e abra o Sloth.")
HOTKEY_FAILED = "Não consegui ligar o atalho {hotkey}. Feche e abra o Sloth."
START_FAILED = ("Não consegui iniciar o Sloth. Feche e abra o Sloth; se acontecer de novo, o motivo está em "
                "%LOCALAPPDATA%\\Sloth\\sloth.log.")
SETTINGS_RESET = "Não consegui ler todas as configurações. Usei os valores padrão onde havia erro."
PRONUNCIATIONS_UNREADABLE = ("Não consegui ler o arquivo de pronúncias. Vou ler sem as suas pronúncias até ele ser "
                             "corrigido.")
NO_LAST_READING = "Ainda não há uma última leitura"
CANNOT_OPEN = "Não consegui abrir o arquivo"

# Downloading the voice's files (`python -m sloth.models`, run by the installer)
MODELS_IN_PLACE = "Os arquivos do modelo já estão no lugar."
MODELS_DOWNLOADING = "Baixando {name} ({megabytes} MB)…"
MODELS_CHECKED = "Conferido."
MODELS_MISMATCH = "O arquivo {name} chegou diferente do esperado e foi descartado."

# The owner's pronunciation file, created on first use
PRONUNCIATIONS_HEADER = (
    "# Aqui você ensina ao Sloth como falar uma palavra.\n"
    "# Escreva uma por linha, assim:  escrito = falado\n"
    "# Linhas que começam com # são ignoradas. Exemplo (tire o # para usar):\n"
    "# RAM = ram\n"
)

# Header of the last-reading file
LAST_READING_HEADER = "# Sloth: última leitura. Cole este arquivo num caso de teste para refazer a leitura."
