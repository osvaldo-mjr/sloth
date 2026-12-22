"""Every Portuguese sentence the program shows a person: menu labels and notices, as named constants."""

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
MODEL_MISSING = "Faltam os arquivos da voz. Instale o Sloth de novo ou rode: python -m sloth.models"
NO_SOUND = "Não consegui usar o som do computador"
READING_FAILED = "Não consegui ler este texto"
HOTKEY_TAKEN = "O atalho {hotkey} já está em uso por outro programa. Troque o atalho no arquivo de configurações."
SETTINGS_RESET = "Não consegui ler todas as configurações. Usei os valores padrão onde havia erro."
NO_LAST_READING = "Ainda não há uma última leitura"
CANNOT_OPEN = "Não consegui abrir o arquivo"

# The owner's pronunciation file, created on first use
PRONUNCIATIONS_HEADER = (
    "# Aqui você ensina ao Sloth como falar uma palavra.\n"
    "# Escreva uma por linha, assim:  escrito = falado\n"
    "# Linhas que começam com # são ignoradas. Exemplo (tire o # para usar):\n"
    "# RAM = ram\n"
)

# Header of the last-reading file
LAST_READING_HEADER = "# Sloth: última leitura. Cole este arquivo num caso de teste para refazer a leitura."
