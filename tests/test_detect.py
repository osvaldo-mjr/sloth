"""Pins which language a block of raw text is in, and that a block which does not say takes its neighbours'."""

import time

import pytest

from sloth.speech.detect import language_of, languages_of

ENGLISH = [
    "The file is saved when you close the window.",
    "Add the shortcuts window to the tray",
    "Run the installer again and restart your computer",
    "The Atalhos window opens from the tray",
    "Fix the crash when the clipboard is empty",
    "This is not working as expected.",
    "Press the shortcut again to stop the reading.",
    "Here is what I changed and why it matters:",
    "You can change the voice from the tray menu at any time.",
    "If the model is not found, the program closes on the first reading.",
    "Make sure that your graphics card is up to date.",
    "Remove the old version before you install the new one.",
    "What does this function return when the list is empty?",
    "There are three ways to start the server.",
    "The installer does not need administrator rights.",
    "Sloth reads the text you select, with a neural voice that runs on your graphics card.",
    "Error: the file could not be opened because it is in use by another program.",
    "Warning: this will delete all of the files in the folder.",
    "Do not close the window while it is downloading.",
    "It was made for one person and it is here as it is.",
    "Click the button to save your changes and go back to the list.",
    "Update the README with the new settings",
    "Merge the branch into main after the tests pass",
    "Use the flag to skip the check when you are in a hurry.",
    "**Note:** the voice is loaded only once, and it stays in memory until you quit.",
    "# How to configure the reader",
    "- Open the settings file and change the speed to 1.2",
    "## What you need to run it",
    "The model has 54 voices, and 28 of them are English.",
    "Thanks for the details. I think the problem is in the second step.",
    "I can't find the file you mentioned, but it should be in the docs folder.",
    "Don't worry, it's only a warning and the program works as before.",
    "See [the guide](https://example.com/guide) for more about how it works.",
    "The command `npm run lan` builds the phone and starts the server on your network.",
    "Which of these would you like me to do first?",
    "We have not tested it on older versions of Windows.",
    "They said the update would be ready by the end of the week.",
    "Choose a voice for English and the tray will remember it.",
    "Open the file and read the first line, then close it.",
    "When the text is long, the reader cuts it into sentences and speaks them one at a time.",
    "Failed to load the model: the file is missing or it is too old.",
    "The first run is slower because the cache has to be built.",
    "How do I turn off the sound when the reading ends?",
    "Both of them were running at the same time, which is why it broke.",
    "Select the text, press the shortcut and listen.",
    "🎉 The build is done and all of the tests are green!",
    "Check that the port is free before you start the server.",
]

PORTUGUESE = [
    "O arquivo foi salvo no disco",
    "Fiz o deploy do build no GitHub e abri um pull request",
    "O hotfix do rollback quebrou o pipeline de staging",
    "Dá um push no branch e roda o lint",
    "Abra o arquivo de configuração e troque a velocidade.",
    "Feito ✅ O leitor usa 1,7 GB de memória RAM da placa.",
    "Faça três coisas:",
    "Mais em kokoro-onnx.",
    "Como configurar o leitor",
    "O programa não abre quando a pasta tem acento no nome.",
    "Você pode trocar a voz pelo menu da bandeja a qualquer momento.",
    "Se o modelo não for encontrado, o programa fecha na primeira leitura.",
    "Depois use o atalho Ctrl+Shift+Espaço para ler o texto.",
    "Abra o GitHub e clique no botão.",
    "Consegui resolver o problema e agora a leitura funciona como antes.",
    "O que acontece quando a lista está vazia?",
    "Existem três maneiras de iniciar o servidor.",
    "O instalador precisa de internet só durante a instalação.",
    "Erro: o arquivo não pôde ser aberto porque está em uso por outro programa.",
    "Cuidado: isso vai apagar todos os arquivos da pasta.",
    "Não feche a janela enquanto o download estiver em andamento.",
    "Clique no botão para salvar as mudanças e voltar para a lista.",
    "Atualiza o README com as novas configurações",
    "Faz o merge do branch na main depois que os testes passarem",
    "Use a opção para pular a verificação quando estiver com pressa.",
    "**Atenção:** a voz é carregada uma vez só e fica na memória até você sair.",
    "# Como instalar",
    "- Abra o arquivo e troque a velocidade para 1,2",
    "## O que você precisa",
    "O modelo tem 54 vozes, e 28 delas são em inglês.",
    "Obrigado pelos detalhes. Acho que o problema está no segundo passo.",
    "Não encontro o arquivo que você citou, mas ele deve estar na pasta docs.",
    "Fica tranquilo, é só um aviso e o programa funciona como antes.",
    "Veja [o guia](https://example.com/guide) para saber mais sobre como funciona.",
    "O comando `npm run lan` monta o celular e inicia o servidor na sua rede.",
    "Qual dessas você quer que eu faça primeiro?",
    "A gente ainda não testou nas versões antigas do Windows.",
    "Eles disseram que a atualização ficaria pronta até o fim da semana.",
    "Escolha uma voz para o inglês e a bandeja vai lembrar.",
    "Quando o texto é longo, o leitor corta em frases e fala uma de cada vez.",
    "Falha ao carregar o modelo: o arquivo está faltando ou é muito antigo.",
    "A primeira execução é mais lenta porque o cache precisa ser montado.",
    "Como faço para desligar o som quando a leitura termina?",
    "Os dois estavam rodando ao mesmo tempo, por isso quebrou.",
    "Selecione o texto, aperte o atalho e escute.",
    "Rodei o linter e o formatter, e o CI passou no primeiro try.",
    "O bug estava no parser: ele não tratava o header vazio.",
    "Subi o container, mas o healthcheck falhou no startup.",
    "Peguei o token da API e coloquei no arquivo de ambiente.",
    "A pull request foi aprovada, falta só fazer o merge.",
    "Isso é um teste de fumaça para ver se tudo funciona",
]

UNDECIDED = [
    "",
    "   ",
    "Resumo",
    "Settings",
    "Hello world",
    "Voice for English",
    "README.md",
    "config/settings.json",
    "2026-12-23",
    "42",
    "3,5 GB",
    "https://github.com/thewh1teagle/kokoro-onnx",
    "`npm run lan`",
    "def falar(texto): return motor.create(texto, voice=\"pf_dora\")",
    "if (x) { return a or b; }",
    "for (let i = 0; i < n; i++) { total += items[i]; }",
    "🎉🎉🎉",
    "Ctrl+Shift+Space",
    "Open the settings window",
    "Build failed on staging",
    "```\nthe code is the thing\n```",
    "a, as, do, no, me, come, data",
]


@pytest.mark.parametrize("text", ENGLISH)
def test_english_text_is_english(text):
    assert language_of(text) == "en"


@pytest.mark.parametrize("text", PORTUGUESE)
def test_portuguese_text_is_portuguese(text):
    assert language_of(text) == "pt"


@pytest.mark.parametrize("text", UNDECIDED)
def test_text_that_does_not_say_is_undecided(text):
    assert language_of(text) is None


def test_the_lists_are_as_large_as_the_design_asks():
    assert len(ENGLISH) >= 40 and len(PORTUGUESE) >= 40 and len(UNDECIDED) >= 15


def test_an_address_is_not_counted_as_words_of_the_sentence():
    assert language_of("Veja https://example.com/the-file-is-saved-when-you-close-the-window para detalhes") == "pt"


def test_what_stands_between_backticks_is_not_counted():
    assert language_of("O comando `the file is not in the list of the files` falhou no teste") == "pt"


def test_a_fenced_block_is_not_counted():
    assert language_of("Resumo:\n```\nthe file is saved when the window is closed\n```") is None


def test_a_word_both_languages_have_decides_nothing():
    assert language_of("a as do no me come data a as do no me") is None


def test_english_is_never_chosen_when_the_evidence_is_close():
    assert language_of("O build is not ready") != "en"


def test_an_english_sentence_quoted_in_portuguese_stays_portuguese():
    assert language_of('Ele disse "the file is saved" e saiu da sala.') == "pt"


def test_a_heading_takes_the_language_of_what_follows():
    assert languages_of(["Overview", "The file is saved when you close the window.", "Run the installer again and restart it."]) == ["en", "en", "en"]


def test_the_same_heading_over_portuguese_paragraphs_is_portuguese():
    assert languages_of(["Overview", "O arquivo foi salvo quando você fechou a janela.", "Abra o instalador de novo e reinicie."]) == ["pt", "pt", "pt"]


def test_an_empty_text_takes_the_language_before_it():
    english = "The file is saved when you close the window."
    assert languages_of([english, "", english]) == ["en", "en", "en"]


def test_an_undecided_text_prefers_the_decided_text_before_it_over_the_one_after():
    texts = ["The file is saved when you close the window.", "Summary", "O arquivo foi salvo quando você fechou a janela."]
    assert languages_of(texts) == ["en", "en", "pt"]


def test_an_undecided_text_that_leads_what_follows_takes_the_language_after_it():
    texts = ["O arquivo foi salvo quando você fechou a janela.", "Next steps", "The file is saved when you close the window."]
    assert languages_of(texts, leads=[False, True, False]) == ["pt", "en", "en"]


def test_a_text_that_leads_nothing_decided_takes_the_language_before_it():
    texts = ["The file is saved when you close the window.", "Summary", "42"]
    assert languages_of(texts, leads=[False, True, False]) == ["en", "en", "en"]


def test_a_decided_text_that_leads_keeps_its_own_language():
    texts = ["Como instalar o programa", "The file is saved when you close the window."]
    assert languages_of(texts, leads=[True, False]) == ["pt", "en"]


def test_a_list_of_undecided_texts_is_all_portuguese():
    assert languages_of(["Resumo", "", "42", "README.md"]) == ["pt", "pt", "pt", "pt"]


def test_no_texts_give_no_languages():
    assert languages_of([]) == []


def test_a_mixed_selection_gets_each_block_its_own_language():
    texts = ["Fiz o deploy do build no GitHub.", "The file is saved when you close the window.", "Depois feche a janela."]
    assert languages_of(texts) == ["pt", "en", "pt"]


def test_a_very_long_paragraph_is_told_quickly():
    long_english = "The file is saved when you close the window. " * 2500
    long_portuguese = "O arquivo foi salvo quando você fechou a janela. " * 2500
    long_ticks = "`a " * 40000
    started = time.perf_counter()
    assert language_of(long_english) == "en"
    assert language_of(long_portuguese) == "pt"
    language_of(long_ticks)
    language_of("```" * 30000)
    assert time.perf_counter() - started < 1.0
