# Installs Sloth for the current user: checks for an NVIDIA card, makes sure uv is there, installs the
# libraries, downloads and checks the voice files, tries the voice once on the card, turns on "start with
# Windows", makes the Start menu shortcut and starts the program. Windows PowerShell 5.1, no administrator
# rights. Running it twice is harmless. Every message is in Portuguese because a person reads them.
#
#   irm https://raw.githubusercontent.com/osvaldo-mjr/sloth/main/install.ps1 | iex
#   .\install.ps1 [-Source <zip URL or local zip path>] [-NoStart]

param(
    [string]$Source = 'https://github.com/osvaldo-mjr/sloth/archive/refs/heads/main.zip',
    [switch]$NoStart
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }

function Say([string]$Text) { Write-Host $Text }

function Stop-Install([string]$What, [string]$How) {
    Write-Host ''
    Write-Host "Não deu certo: $What" -ForegroundColor Red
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
        Say "Fechando o Sloth que estava aberto (processo $($p.ProcessId))."
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    if ($found) { Start-Sleep -Seconds 1 }
}

# Somebody who has nothing yet runs this from the web: there is no pyproject.toml beside the script, so the
# project's zip is fetched (or copied, when -Source is a local file) and put in its own folder first.
function Get-ProjectFolder {
    if ($PSScriptRoot -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'pyproject.toml'))) {
        return $PSScriptRoot
    }

    $target = Join-Path $env:LOCALAPPDATA 'Programs\Sloth'
    $work = Join-Path $env:TEMP ('sloth-install-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $work | Out-Null
    try {
        $zip = Join-Path $work 'sloth.zip'
        if ($Source -match '^https?://') {
            Say 'Baixando o projeto...'
            try { Invoke-WebRequest -UseBasicParsing -Uri $Source -OutFile $zip }
            catch { Stop-Install "não consegui baixar $Source ($($_.Exception.Message))" 'Veja a conexão com a internet e rode o comando de novo.' }
        } elseif (Test-Path -LiteralPath $Source -PathType Leaf) {
            Say "Usando o arquivo $Source."
            Copy-Item -LiteralPath $Source -Destination $zip
        } else {
            Stop-Install "não encontrei $Source" 'Confira o endereço ou o caminho do arquivo e rode o comando de novo.'
        }

        $unpacked = Join-Path $work 'unpacked'
        try { Expand-Archive -LiteralPath $zip -DestinationPath $unpacked -Force }
        catch { Stop-Install "o arquivo do projeto não abriu ($($_.Exception.Message))" 'Rode o comando de novo para baixar outra cópia.' }

        $tops = @(Get-ChildItem -LiteralPath $unpacked)
        if ($tops.Count -eq 1 -and $tops[0].PSIsContainer) { $content = $tops[0].FullName } else { $content = $unpacked }
        if (-not (Test-Path -LiteralPath (Join-Path $content 'pyproject.toml'))) {
            Stop-Install 'o arquivo do projeto não tem o que se esperava (falta o pyproject.toml)' 'Rode o comando de novo; se repetir, avise em github.com/osvaldo-mjr/sloth.'
        }

        New-Item -ItemType Directory -Path $target -Force | Out-Null
        Stop-Sloth $target
        Say "Colocando o projeto em $target."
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
        Write-Host 'Este leitor precisa de uma placa de vídeo NVIDIA' -ForegroundColor Red
        return 1
    }
    Say "Placa de vídeo encontrada: $($nvidia[0].Name)."

    $root = Get-ProjectFolder
    Say "Pasta do projeto: $root"
    Push-Location $root
    try {
        Stop-Sloth $root

        # 2. uv, installed for this user with Astral's own script when it is missing.
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Say 'Instalando o uv (o programa que instala as bibliotecas)...'
            try { Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression | Out-Host }
            catch { Stop-Install "não consegui instalar o uv ($($_.Exception.Message))" 'Veja a conexão com a internet e rode o comando de novo.' }
            $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
            if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
                Stop-Install 'o uv foi instalado mas não foi encontrado' 'Feche esta janela, abra outra e rode o comando de novo.'
            }
        }

        # 3. The libraries: about 1.9 GB, most of it NVIDIA's.
        Say 'Instalando as bibliotecas (cerca de 1,9 GB; pode demorar)...'
        uv sync --frozen --no-dev | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Stop-Install 'a instalação das bibliotecas falhou' 'Rode o comando de novo; o que já foi baixado não se perde.'
        }

        # 4. The voice files, which the program downloads and checks itself.
        Say 'Baixando e conferindo os arquivos da voz (cerca de 354 MB)...'
        uv run --no-sync python -m sloth.models | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Stop-Install 'os arquivos da voz não foram baixados ou não passaram na conferência' 'Rode o comando de novo; o que já está certo não é baixado outra vez.'
        }

        # 5. The voice is loaded once on the card, so a card that cannot be used is found now and not later.
        Say 'Testando a voz na placa de vídeo...'
        $probe = Join-Path $env:TEMP 'sloth-probe.py'
        $probeCode = @'
import sys
try:
    from sloth.paths import models_dir
    from sloth.voice.engine import KokoroEngine
    folder = models_dir()
    engine = KokoroEngine(folder / 'kokoro-v1.0.onnx', folder / 'voices-v1.0.bin')
    engine.load()
    engine.unload()
except Exception as error:
    print('%s: %s' % (type(error).__name__, error))
    sys.exit(1)
'@
        Set-Content -LiteralPath $probe -Value $probeCode -Encoding ASCII
        try {
            uv run --no-sync python $probe | Out-Host
            $probeExit = $LASTEXITCODE
        } finally {
            Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
        }
        if ($probeExit -ne 0) {
            Stop-Install 'Não consegui usar a placa de vídeo' 'O erro está na linha acima. Atualize o driver da NVIDIA e rode o comando de novo.'
        }

        # 6. Start with Windows, the Start menu shortcut, and the program itself.
        Say 'Ligando "Abrir com o Windows"...'
        uv run --no-sync python -c "from sloth.win.startup import set_enabled; set_enabled(True)" | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Stop-Install 'não consegui ligar "Abrir com o Windows"' 'Rode o comando de novo.'
        }

        $pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
        if (-not (Test-Path -LiteralPath $pythonw)) {
            Stop-Install "não encontrei $pythonw" 'Rode o comando de novo.'
        }
        $shortcutPath = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Sloth.lnk'
        Say 'Criando o atalho "Sloth" no menu Iniciar...'
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($shortcutPath)
        $link.TargetPath = $pythonw
        $link.Arguments = '-m sloth'
        $link.WorkingDirectory = $root
        $link.Description = 'Sloth: lê em voz alta o texto selecionado'
        $link.Save()

        if ($NoStart) {
            Say 'Pronto. O Sloth não foi aberto agora (-NoStart); abra pelo atalho "Sloth" no menu Iniciar.'
        } else {
            Say 'Abrindo o Sloth...'
            Start-Process -FilePath $pythonw -ArgumentList '-m', 'sloth' -WorkingDirectory $root
            Say 'Pronto. O Sloth está na bandeja, perto do relógio. Selecione um texto e aperte Ctrl+Shift+Espaço.'
        }
        return 0
    } catch {
        if ($_.Exception.Message -ne 'sloth-install-stopped') {
            Write-Host ''
            Write-Host "Não deu certo: $($_.Exception.Message)" -ForegroundColor Red
            Write-Host 'Rode o comando de novo.' -ForegroundColor Yellow
        }
        return 1
    } finally {
        Pop-Location
    }
}

$sloth_exit = @(Install-Sloth)[-1]
# Run from the web, this text is evaluated inside the person's own window, and "exit" would close it.
if ($PSScriptRoot -and $sloth_exit -ne 0) { exit $sloth_exit }
