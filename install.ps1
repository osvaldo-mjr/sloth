# Installs Sloth for the current user: checks for an NVIDIA card, makes sure uv is there, installs the
# libraries, downloads and checks the voice files, has the voice say one sentence on the card, turns on "start with
# Windows", makes the Start menu shortcut and starts the program. When the second voice, Chatterbox, was
# installed before, it runs that voice's own installer again (voices\chatterbox\install.ps1), so an update
# reaches both; otherwise it ends by saying that voice exists and how to add it. Windows PowerShell 5.1, no
# administrator rights. Running it twice is harmless.
#
# Every message a person reads is in Portuguese when the user's Windows display language is Portuguese
# and in English otherwise; SLOTH_LANG set to pt or en overrides that, as it does for the program.
#
# This file is pure ASCII on purpose: piped from the web, a byte order mark or an accent would be read
# wrong by Windows PowerShell 5.1. So the helper T takes each message twice, the Portuguese written as
# HTML entities and the English as it is, and gives back the one in the chosen language.
#
#   irm https://raw.githubusercontent.com/osvaldo-mjr/sloth/main/install.ps1 | iex
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 [-Source <zip URL or local zip path>] [-NoStart]
#
# The second form is for a copy on disk: a stock Windows blocks .ps1 files until the policy is bypassed
# for that one run (no administrator rights needed). The first form is not a file, so it is not blocked.
#
# The whole body is one script block so that nothing (preferences, functions, variables) is left behind
# in the person's window when this is piped into iex. Parameters are read from $args inside it.

& {
    param(
        [string]$Source = 'https://github.com/osvaldo-mjr/sloth/archive/refs/heads/main.zip',
        [switch]$NoStart
    )

    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }

    # 'pt' when the user's display language is Portuguese (any country), 'en' for any other; SLOTH_LANG
    # set to pt or en wins, and any other value of it is ignored.
    function Get-MessageLanguage {
        $forced = ([string]$env:SLOTH_LANG).Trim().ToLowerInvariant()
        if ($forced -eq 'pt' -or $forced -eq 'en') { return $forced }
        try { if ((Get-UICulture).Name -like 'pt*') { return 'pt' } } catch { }
        return 'en'
    }
    $messageLanguage = Get-MessageLanguage

    function T([string]$Portuguese, [string]$English) {
        if ($messageLanguage -eq 'en') { return $English }
        return [System.Net.WebUtility]::HtmlDecode($Portuguese)
    }

    function Say([string]$Text) { Write-Host $Text }

    function Stop-Install([string]$What, [string]$How) {
        Write-Host ''
        Write-Host ((T 'N&atilde;o deu certo: {0}' 'It did not work: {0}') -f $What) -ForegroundColor Red
        if ($How) { Write-Host $How -ForegroundColor Yellow }
        throw 'sloth-install-stopped'
    }

    # A running Sloth is found by its command line, and only one that runs from this folder's own .venv:
    # the owner may run other Python tray programs, and those are never touched.
    function Stop-Sloth([string]$Root) {
        $venv = Join-Path $Root '.venv'
        $found = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object {
            $_.CommandLine -and
            $_.CommandLine.IndexOf('-m sloth', [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
            $_.CommandLine.IndexOf($venv, [StringComparison]::OrdinalIgnoreCase) -ge 0
        }
        foreach ($p in $found) {
            Say ((T 'Fechando o Sloth que estava aberto (processo {0}).' 'Closing the Sloth that was open (process {0}).') -f $p.ProcessId)
            Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        }
        if ($found) { Start-Sleep -Seconds 1 }
    }

    # True when the script sits in a project folder (pyproject.toml beside it): it installs in place then.
    function Test-RunsFromCheckout {
        return [bool]($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'pyproject.toml')))
    }

    # The folder the project will live in, known before anything is downloaded.
    function Get-InstallFolder {
        if (Test-RunsFromCheckout) { return $PSScriptRoot }
        return (Join-Path $env:LOCALAPPDATA 'Programs\Sloth')
    }

    # Somebody who has nothing yet runs this from the web: there is no pyproject.toml beside the script, so
    # the project's zip is fetched (or copied, when -Source is a local file) and put in its own folder first.
    function Get-ProjectFolder {
        if (Test-RunsFromCheckout) { return $PSScriptRoot }

        $target = Get-InstallFolder
        $work = Join-Path $env:TEMP ('sloth-install-' + [Guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $work | Out-Null
        try {
            $zip = Join-Path $work 'sloth.zip'
            if ($Source -match '^https?://') {
                Say (T 'Baixando o projeto...' 'Downloading the project...')
                try { Invoke-WebRequest -UseBasicParsing -Uri $Source -OutFile $zip }
                catch { Stop-Install ((T 'n&atilde;o consegui baixar {0} ({1})' 'I could not download {0} ({1})') -f $Source, $_.Exception.Message) (T 'Veja a conex&atilde;o com a internet e rode o comando de novo.' 'Check the internet connection and run the command again.') }
            } elseif (Test-Path -LiteralPath $Source -PathType Leaf) {
                Say ((T 'Usando o arquivo {0}.' 'Using the file {0}.') -f $Source)
                Copy-Item -LiteralPath $Source -Destination $zip
            } else {
                Stop-Install ((T 'n&atilde;o encontrei {0}' 'I could not find {0}') -f $Source) (T 'Confira o endere&ccedil;o ou o caminho do arquivo e rode o comando de novo.' 'Check the address or the path of the file and run the command again.')
            }

            $unpacked = Join-Path $work 'unpacked'
            try { Expand-Archive -LiteralPath $zip -DestinationPath $unpacked -Force }
            catch { Stop-Install ((T 'o arquivo do projeto n&atilde;o abriu ({0})' 'the project file did not open ({0})') -f $_.Exception.Message) (T 'Rode o comando de novo para baixar outra c&oacute;pia.' 'Run the command again to download another copy.') }

            $tops = @(Get-ChildItem -LiteralPath $unpacked)
            if ($tops.Count -eq 1 -and $tops[0].PSIsContainer) { $content = $tops[0].FullName } else { $content = $unpacked }
            if (-not (Test-Path -LiteralPath (Join-Path $content 'pyproject.toml'))) {
                Stop-Install (T 'o arquivo do projeto n&atilde;o tem o que se esperava (falta o pyproject.toml)' 'the project file does not hold what was expected (pyproject.toml is missing)') (T 'Rode o comando de novo; se repetir, avise em github.com/osvaldo-mjr/sloth.' 'Run the command again; if it happens again, report it at github.com/osvaldo-mjr/sloth.')
            }

            New-Item -ItemType Directory -Path $target -Force | Out-Null
            Stop-Sloth $target
            Say ((T 'Colocando o projeto em {0}.' 'Putting the project in {0}.') -f $target)
            Copy-Item -Path (Join-Path $content '*') -Destination $target -Recurse -Force
        } finally {
            Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
        }
        return $target
    }

    function Install-Sloth {
        # 1. The card comes first: without an NVIDIA adapter nothing is downloaded or created.
        $nvidia = @(Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match 'NVIDIA' })
        if ($nvidia.Count -eq 0) {
            Write-Host (T 'Este leitor precisa de uma placa de v&iacute;deo NVIDIA' 'This reader needs an NVIDIA graphics card') -ForegroundColor Red
            return 1
        }
        Say ((T 'Placa de v&iacute;deo encontrada: {0}.' 'Graphics card found: {0}.') -f $nvidia[0].Name)

        # The speech library cannot read its data from a path with an accent or any other character outside
        # ASCII (it ends the program at the first reading), so that folder is refused before anything is made.
        $folder = Get-InstallFolder
        if ($folder -match '[^\x00-\x7F]') {
            Write-Host ''
            Write-Host ((T 'O nome da pasta onde o Sloth ficaria tem uma letra com acento ou outro caractere especial: {0}' 'The name of the folder Sloth would be installed in has an accented letter or another special character: {0}') -f $folder) -ForegroundColor Red
            Write-Host (T 'A biblioteca que transforma o texto em fala n&atilde;o consegue funcionar a partir de uma pasta assim, ent&atilde;o esta vers&atilde;o n&atilde;o pode ser instalada nela.' 'The library that turns text into speech cannot work from a folder like that, so this version cannot be installed in it.') -ForegroundColor Yellow
            return 1
        }

        $pushed = $false
        try {
            $root = Get-ProjectFolder
            Say ((T 'Pasta do projeto: {0}' 'Project folder: {0}') -f $root)
            Push-Location $root
            $pushed = $true

            Stop-Sloth $root

            # 2. uv, installed for this user with Astral's own script when it is missing.
            if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
                Say (T 'Instalando o uv (o programa que instala as bibliotecas)...' 'Installing uv (the program that installs the libraries)...')
                # Astral's script ends with "exit", so it runs in a child of its own, as Astral documents:
                # inside this window it would close it.
                $childShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
                try {
                    & $childShell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex' | Out-Host
                    $uvExit = $LASTEXITCODE
                } catch { Stop-Install ((T 'n&atilde;o consegui instalar o uv ({0})' 'I could not install uv ({0})') -f $_.Exception.Message) (T 'Veja a conex&atilde;o com a internet e rode o comando de novo.' 'Check the internet connection and run the command again.') }
                if ($uvExit -ne 0) {
                    Stop-Install (T 'n&atilde;o consegui instalar o uv' 'I could not install uv') (T 'O motivo est&aacute; nas linhas acima. Veja a conex&atilde;o com a internet e rode o comando de novo.' 'The reason is in the lines above. Check the internet connection and run the command again.')
                }
                $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
                if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
                    Stop-Install (T 'o uv foi instalado mas n&atilde;o foi encontrado' 'uv was installed but could not be found') (T 'Feche esta janela, abra outra e rode o comando de novo.' 'Close this window, open another one and run the command again.')
                }
            }

            # 3. The libraries: about 1.8 GB, most of it NVIDIA's.
            Say (T 'Instalando as bibliotecas (cerca de 1,8 GB; pode demorar)...' 'Installing the libraries (about 1.8 GB; this may take a while)...')
            uv sync --frozen --no-dev | Out-Host
            if ($LASTEXITCODE -ne 0) {
                Stop-Install (T 'a instala&ccedil;&atilde;o das bibliotecas falhou' 'the installation of the libraries failed') (T 'Rode o comando de novo; o que j&aacute; foi baixado n&atilde;o se perde.' 'Run the command again; what was already downloaded is not lost.')
            }

            # 4. The voice files, which the program downloads and checks itself. Its lines choose their
            # language by the same rule, and SLOTH_LANG reaches it because a child inherits the environment.
            Say (T 'Baixando e conferindo os arquivos da voz (cerca de 354 MB)...' 'Downloading and checking the voice files (about 354 MB)...')
            uv run --no-sync python -m sloth.models | Out-Host
            if ($LASTEXITCODE -ne 0) {
                Stop-Install (T 'os arquivos da voz n&atilde;o foram baixados ou n&atilde;o passaram na confer&ecirc;ncia' 'the voice files were not downloaded or did not pass the check') (T 'Rode o comando de novo; o que j&aacute; est&aacute; certo n&atilde;o &eacute; baixado outra vez.' 'Run the command again; what is already right is not downloaded again.')
            }

            # 5. The voice is loaded once on the card and made to say one sentence (never played), so a card that
            # cannot be used is found now and not at the first reading. Exit 3 is the card; 1 is anything else.
            Say (T 'Testando a voz na placa de v&iacute;deo...' 'Testing the voice on the graphics card...')
            $checkOutput = @(uv run --no-sync python -m sloth.check)
            $checkExit = $LASTEXITCODE
            if ($checkExit -ne 0) {
                $checkOutput | Out-Host
                if ($checkExit -eq 3) {
                    Write-Host ''
                    Write-Host (T 'N&atilde;o consegui usar a placa de v&iacute;deo' 'I could not use the graphics card') -ForegroundColor Red
                    Write-Host (T 'O erro est&aacute; na linha acima. Atualize o driver da NVIDIA e rode o comando de novo.' 'The error is in the line above. Update the NVIDIA driver and run the command again.') -ForegroundColor Yellow
                    throw 'sloth-install-stopped'
                }
                Stop-Install (T 'o teste da voz falhou' 'the voice test failed') (T 'A linha acima diz o motivo. Rode o comando de novo; se repetir, avise em github.com/osvaldo-mjr/sloth.' 'The line above says why. Run the command again; if it happens again, report it at github.com/osvaldo-mjr/sloth.')
            }

            # 6. The name Sloth, where Windows would say Python, the program that runs it. For the list of apps
            # that start with Windows and for the shortcut, Sloth.exe: a launcher made here, with the C# compiler
            # that comes with Windows, which only opens Sloth. Without a compiler, or if making it fails, everything
            # opens through pythonw as before. For the notices, a name Windows is told once.
            $pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
            if (-not (Test-Path -LiteralPath $pythonw)) {
                Stop-Install ((T 'n&atilde;o encontrei {0}' 'I could not find {0}') -f $pythonw) (T 'Rode o comando de novo.' 'Run the command again.')
            }
            $icon = Join-Path $root 'src\sloth\data\icon\sloth.ico'
            $launcher = Join-Path $root 'Sloth.exe'
            Remove-Item -LiteralPath $launcher -Force -ErrorAction SilentlyContinue
            $csc = @('Framework64', 'Framework') |
                ForEach-Object { Join-Path $env:WINDIR "Microsoft.NET\$_\v4.0.30319\csc.exe" } |
                Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
            if ($csc) {
                Say (T 'Criando o Sloth.exe...' 'Making Sloth.exe...')
                try {
                    & $csc /nologo /target:winexe /optimize+ "/win32icon:$icon" "/out:$launcher" (Join-Path $root 'src\sloth\data\launcher.cs') | Out-Host
                    if ($LASTEXITCODE -ne 0) { Remove-Item -LiteralPath $launcher -Force -ErrorAction SilentlyContinue }
                } catch { Write-Host $_.Exception.Message -ForegroundColor Yellow }
            }
            $hasLauncher = Test-Path -LiteralPath $launcher
            if (-not $hasLauncher) {
                Write-Host (T 'N&atilde;o consegui criar o Sloth.exe. O Sloth funciona igual; s&oacute; que o Windows vai mostrar "Python" na lista de aplicativos que abrem com ele.' 'I could not make Sloth.exe. Sloth works the same; only Windows will show "Python" in its list of startup apps.') -ForegroundColor Yellow
            }
            uv run --no-sync python -c "from sloth.win import identity; identity.register()" | Out-Host
            if ($LASTEXITCODE -ne 0) {
                Write-Host (T 'N&atilde;o consegui dizer ao Windows o nome do Sloth. Ele funciona igual; s&oacute; que os avisos v&atilde;o aparecer como "Python".' 'I could not tell Windows the name Sloth. It works the same; only its notices will appear as "Python".') -ForegroundColor Yellow
            }

            # 7. Start with Windows, the Start menu shortcut, and the program itself. After the launcher, which
            # "Start with Windows" names when it is there.
            Say (T 'Ligando "Abrir com o Windows"...' 'Turning on "Start with Windows"...')
            uv run --no-sync python -c "from sloth.win.startup import set_enabled; set_enabled(True)" | Out-Host
            if ($LASTEXITCODE -ne 0) {
                Stop-Install (T 'n&atilde;o consegui ligar "Abrir com o Windows"' 'I could not turn on "Start with Windows"') (T 'Rode o comando de novo.' 'Run the command again.')
            }

            $shortcutPath = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Sloth.lnk'
            Say (T 'Criando o atalho "Sloth" no menu Iniciar...' 'Creating the "Sloth" shortcut in the Start menu...')
            $shell = New-Object -ComObject WScript.Shell
            $link = $shell.CreateShortcut($shortcutPath)
            if ($hasLauncher) {
                $link.TargetPath = $launcher
                $link.Arguments = ''
            } else {
                $link.TargetPath = $pythonw
                $link.Arguments = '-m sloth'
            }
            $link.WorkingDirectory = $root
            $link.Description = T 'Sloth: l&ecirc; em voz alta o texto selecionado' 'Sloth: reads the selected text aloud'
            # Without this a shortcut to pythonw wears Python's icon.
            $link.IconLocation = "$icon,0"
            $link.Save()

            # 8. The second voice, when it was installed before: an update of Sloth updates both. Its installer runs
            # in a child because it ends with "exit". Sloth is still closed, so the card and the libraries are
            # free, and a failure there does not undo the install that just ended well.
            $voiceInstaller = Join-Path $root 'voices\chatterbox\install.ps1'
            $voiceCommand = 'powershell -ExecutionPolicy Bypass -File "{0}"' -f $voiceInstaller
            $hasVoice = Test-Path -LiteralPath (Join-Path $root 'voices\chatterbox\.venv')
            if ($hasVoice) {
                Say (T 'Atualizando a segunda voz, Chatterbox...' 'Updating the second voice, Chatterbox...')
                $voiceExit = 1
                try {
                    & (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe') -NoProfile -ExecutionPolicy Bypass -File $voiceInstaller -NoStart | Out-Host
                    $voiceExit = $LASTEXITCODE
                } catch { Write-Host $_.Exception.Message -ForegroundColor Yellow }
                if ($voiceExit -ne 0) {
                    Write-Host ''
                    Write-Host (T 'O Sloth foi instalado, mas a segunda voz, Chatterbox, n&atilde;o p&ocirc;de ser atualizada; o motivo est&aacute; nas linhas acima. Para tentar de novo s&oacute; com ela:' 'Sloth was installed, but the second voice, Chatterbox, could not be updated; the reason is in the lines above. To try again with that voice alone:') -ForegroundColor Yellow
                    Write-Host "  $voiceCommand" -ForegroundColor Yellow
                }
            }

            if ($NoStart) {
                Say (T 'Pronto. O Sloth n&atilde;o foi aberto agora (-NoStart); abra pelo atalho "Sloth" no menu Iniciar.' 'Done. Sloth was not opened now (-NoStart); open it from the "Sloth" shortcut in the Start menu.')
            } else {
                Say (T 'Abrindo o Sloth...' 'Opening Sloth...')
                if ($hasLauncher) {
                    Start-Process -FilePath $launcher -WorkingDirectory $root
                } else {
                    Start-Process -FilePath $pythonw -ArgumentList '-m', 'sloth' -WorkingDirectory $root
                }
                Say (T 'Pronto. O Sloth est&aacute; na bandeja, perto do rel&oacute;gio. Selecione um texto e aperte o atalho: Ctrl+Shift+Espa&ccedil;o, a menos que voc&ecirc; o tenha mudado nas configura&ccedil;&otilde;es.' 'Done. Sloth is in the tray, near the clock. Select some text and press the shortcut: Ctrl+Shift+Space, unless you changed it in the settings.')
            }
            if (-not $hasVoice) {
                Write-Host ''
                Say (T 'Existe uma segunda voz, Chatterbox, mais natural e mais pesada (cerca de 8,5 GB no disco e 3 GB livres na placa de v&iacute;deo). Para instal&aacute;-la:' 'There is a second voice, Chatterbox, more natural and heavier (about 8.5 GB on disk and 3 GB free on the graphics card). To add it:')
                Say "  $voiceCommand"
            }
            return 0
        } catch {
            if ($_.Exception.Message -ne 'sloth-install-stopped') {
                Write-Host ''
                Write-Host ((T 'N&atilde;o deu certo: {0}' 'It did not work: {0}') -f $_.Exception.Message) -ForegroundColor Red
                Write-Host (T 'Rode o comando de novo.' 'Run the command again.') -ForegroundColor Yellow
            }
            return 1
        } finally {
            if ($pushed) { Pop-Location }
        }
    }

    $code = @(Install-Sloth)[-1]
    # Piped into iex this runs inside the person's own window, and "exit" would close it.
    if ($PSScriptRoot -and $code -ne 0) { exit $code }
} @args
