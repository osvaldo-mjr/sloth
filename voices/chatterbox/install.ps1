# SPDX-License-Identifier: GPL-3.0-only
# Adds the second voice, Chatterbox, to a Sloth that is already installed: checks the card and the free disk,
# closes Sloth, installs the voice's own libraries, downloads and checks the model and the sample voice, has the
# voice say one sentence on the card (never played), says how to choose it and opens Sloth again if it was open.
# Windows PowerShell 5.1, no administrator rights. Running it twice is harmless, and is how the voice is updated:
# Sloth's own install.ps1 runs it again when the voice is there.
#
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 [-NoStart]
#
# -NoStart leaves Sloth closed at the end.
#
# Every message is in Portuguese when the user's Windows display language is Portuguese and in English
# otherwise; SLOTH_LANG set to pt or en overrides that, as it does for the program. This file is UTF-8 with
# a byte order mark, so its Portuguese is written as it is read.
#
# No native program's stderr is redirected here: with the preference below, Windows PowerShell 5.1 would turn
# its ordinary lines into errors that end the script.

param([switch]$NoStart)

$ErrorActionPreference = 'Stop'

# 'pt' when the user's display language is Portuguese (any country), 'en' for any other; SLOTH_LANG set to
# pt or en wins, and any other value of it is ignored.
function Get-MessageLanguage {
    $forced = ([string]$env:SLOTH_LANG).Trim().ToLowerInvariant()
    if ($forced -eq 'pt' -or $forced -eq 'en') { return $forced }
    try { if ((Get-UICulture).Name -like 'pt*') { return 'pt' } } catch { }
    return 'en'
}
$messageLanguage = Get-MessageLanguage

# Each message is given in both languages; the one in the chosen language comes back.
function T([string]$Portuguese, [string]$English) {
    if ($messageLanguage -eq 'en') { return $English }
    return $Portuguese
}

function Say([string]$Text) { Write-Host $Text }

function Warn([string]$Text) { Write-Host $Text -ForegroundColor Yellow }

function Stop-Install([string]$What, [string]$How) {
    Write-Host ''
    Write-Host ((T 'Não deu certo: {0}' 'It did not work: {0}') -f $What) -ForegroundColor Red
    if ($How) { Warn $How }
    throw 'sloth-install-stopped'
}

$voice = $PSScriptRoot
$root = Split-Path -Parent (Split-Path -Parent $voice)
$weights = Join-Path $env:LOCALAPPDATA 'Sloth\models\chatterbox'
$pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
$runAgain = (T 'Para rodar de novo: {0}' 'To run it again: {0}') -f "powershell -ExecutionPolicy Bypass -File `"$PSCommandPath`""

# A running Sloth is found by its command line, and only one that runs from this folder's own .venv. True when
# there was one.
function Stop-Sloth {
    $venv = Join-Path $root '.venv'
    $found = @(Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object {
        $_.CommandLine -and
        $_.CommandLine.IndexOf('-m sloth', [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
        $_.CommandLine.IndexOf($venv, [StringComparison]::OrdinalIgnoreCase) -ge 0
    })
    foreach ($p in $found) {
        Say ((T 'Fechando o Sloth que estava aberto (processo {0}).' 'Closing the Sloth that was open (process {0}).') -f $p.ProcessId)
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    if ($found.Count -gt 0) { Start-Sleep -Seconds 1 }
    return ($found.Count -gt 0)
}

# The voice's own process, which may outlive the Sloth that started it for a moment.
function Stop-Voice {
    $venv = (Join-Path $voice '.venv') + '\'
    $found = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
        $_.CommandLine -and $_.CommandLine.IndexOf($venv, [StringComparison]::OrdinalIgnoreCase) -ge 0
    })
    foreach ($p in $found) {
        Say ((T 'Encerrando a voz Chatterbox que estava carregada (processo {0}).' 'Ending the Chatterbox voice that was loaded (process {0}).') -f $p.ProcessId)
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    if ($found.Count -gt 0) { Start-Sleep -Seconds 1 }
}

# The card's total and free memory in MiB, or nothing when nvidia-smi is not there or does not say.
function Get-CardMemory {
    if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) { return $null }
    try {
        $line = @(nvidia-smi --query-gpu=memory.total,memory.free --format=csv,noheader,nounits)[0]
        if ($LASTEXITCODE -eq 0 -and "$line" -match '^\s*(\d+)\s*,\s*(\d+)\s*$') {
            return [pscustomobject]@{ Total = [int]$Matches[1]; Free = [int]$Matches[2] }
        }
    } catch { }
    return $null
}

# Stops when the disk has no room for what is still missing: 10 GB for a first install. What an earlier run already
# brought is not asked for again, or a run after a failure, or an update, would be refused for want of room it does
# not need.
function Test-Disk {
    $needed = 0.0
    if (-not (Test-Path -LiteralPath (Join-Path $voice '.venv\Lib\site-packages\torch'))) { $needed += 5.3 }
    $model = @('t3_mtl23ls_v3.safetensors', 's3gen.pt') | Where-Object { -not (Test-Path -LiteralPath (Join-Path $weights $_)) }
    if ($model) { $needed += 3.2 }
    if ($needed -eq 0) { return }

    $drive = [System.IO.Path]::GetPathRoot($env:LOCALAPPDATA)
    $free = (New-Object System.IO.DriveInfo $drive).AvailableFreeSpace / 1GB
    if ($free -lt $needed + 1.5) {
        Stop-Install ((T 'falta espaço no disco {0}: a voz Chatterbox precisa de cerca de {1:0.0} GB, e há {2:0.0} GB livres' 'there is not enough room on the disk {0}: the Chatterbox voice needs about {1:0.0} GB, and {2:0.0} GB are free') -f $drive, $needed, $free) (((T 'Libere espaço até ter pelo menos {0:0.0} GB livres.' 'Make room until at least {0:0.0} GB are free.') -f ($needed + 1.5)) + ' ' + $runAgain)
    }
}

function Install-Voice {
    $wasOpen = $false
    $pushed = $false
    try {
        # 1. Sloth itself, two folders above, and uv, which its installer brought.
        Say (T 'Procurando o Sloth...' 'Looking for Sloth...')
        $installSloth = T 'Instale o Sloth primeiro (o comando está em github.com/osvaldo-mjr/sloth) e depois rode este instalador de novo.' 'Install Sloth first (the command is at github.com/osvaldo-mjr/sloth) and then run this installer again.'
        if (-not (Test-Path -LiteralPath (Join-Path $root 'pyproject.toml')) -or
            -not (Test-Path -LiteralPath (Join-Path $root '.venv\Scripts\python.exe'))) {
            Stop-Install ((T 'o Sloth não está instalado em {0}' 'Sloth is not installed in {0}') -f $root) $installSloth
        }
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { $env:Path = "$env:USERPROFILE\.local\bin;$env:Path" }
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Stop-Install (T 'não encontrei o uv, o programa que instala as bibliotecas' 'I could not find uv, the program that installs the libraries') $installSloth
        }
        Say ((T 'Pasta do Sloth: {0}' 'Sloth folder: {0}') -f $root)

        # 2. The card.
        Say (T 'Procurando a placa de vídeo...' 'Looking for the graphics card...')
        $nvidia = @(Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match 'NVIDIA' })
        if ($nvidia.Count -eq 0) {
            Stop-Install (T 'a voz Chatterbox precisa de uma placa de vídeo NVIDIA' 'the Chatterbox voice needs an NVIDIA graphics card') (T 'Neste computador não há nenhuma, então ela não pode ser instalada.' 'This computer has none, so it cannot be installed.')
        }
        Say ((T 'Placa de vídeo encontrada: {0}.' 'Graphics card found: {0}.') -f $nvidia[0].Name)
        $memory = Get-CardMemory
        # Rounded: a card sold as 6 GB reports a few MB less.
        if ($memory -and [math]::Round($memory.Total / 1024) -lt 6) {
            Warn (T 'Atenção: a placa tem menos de 6 GB de memória, e esta voz só foi medida em uma placa de 6 GB. Pode não funcionar bem.' 'Warning: the card has less than 6 GB of memory, and this voice was measured on a 6 GB card only. It may not work well.')
        }

        # 3. The disk.
        Say (T 'Conferindo o espaço no disco...' 'Checking the room on the disk...')
        Test-Disk

        # 4. Sloth and the voice are closed: the test needs the card's memory, and libraries in use cannot be replaced.
        Say (T 'Conferindo se o Sloth está aberto...' 'Checking whether Sloth is open...')
        $wasOpen = Stop-Sloth
        Stop-Voice
        # Read only now, when what Sloth itself held on the card is free again.
        $memory = Get-CardMemory
        if ($memory -and $memory.Free -lt 3 * 1024) {
            Warn ((T 'Atenção: a placa tem {0:0.0} GB de memória livres agora, e a voz precisa de cerca de 3 GB. O teste do fim pode falhar até que outros programas liberem a placa.' 'Warning: the card has {0:0.0} GB of memory free now, and the voice needs about 3 GB. The test at the end may fail until other programs let go of the card.') -f ($memory.Free / 1024))
        }

        # 5. The libraries, in an environment of the voice's own; uv downloads Python 3.11 by itself.
        Say (T 'Instalando as bibliotecas da voz (cerca de 2,7 GB para baixar e 5,2 GB no disco; pode demorar)...' 'Installing the voice''s libraries (about 2.7 GB to download and 5.2 GB on disk; this may take a while)...')
        Push-Location -LiteralPath $voice
        $pushed = $true
        uv sync --frozen | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Stop-Install (T 'a instalação das bibliotecas da voz falhou' 'the installation of the voice''s libraries failed') ((T 'O motivo está nas linhas acima. O que já foi baixado não se perde.' 'The reason is in the lines above. What was already downloaded is not lost.') + ' ' + $runAgain)
        }
        Set-Location -LiteralPath $root

        # 6. The model and the sample voice, which Sloth downloads and checks itself.
        Say (T 'Baixando e conferindo o modelo e a voz de amostra (cerca de 3,2 GB; o que já está certo não é baixado outra vez)...' 'Downloading and checking the model and the sample voice (about 3.2 GB; what is already right is not downloaded again)...')
        uv run --no-sync python -m sloth.models chatterbox | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Stop-Install (T 'os arquivos da voz não foram baixados ou não passaram na conferência' 'the voice files were not downloaded or did not pass the check') ((T 'Veja a conexão com a internet. Os arquivos que já estão certos não são baixados outra vez.' 'Check the internet connection. The files that are already right are not downloaded again.') + ' ' + $runAgain)
        }

        # 7. The voice says one sentence on the card, never played. Exit 3 is the card; anything else but 0 is not.
        Say (T 'Testando a voz na placa de vídeo, sem tocar som (pode levar um ou dois minutos)...' 'Testing the voice on the graphics card, without playing any sound (it can take a minute or two)...')
        $checkOutput = @(uv run --no-sync python -m sloth.voice.chatterbox_check)
        $checkExit = $LASTEXITCODE
        if ($checkExit -ne 0) {
            $checkOutput | Out-Host
            if ($checkExit -eq 3) {
                Stop-Install (T 'não consegui usar a placa de vídeo' 'I could not use the graphics card') ((T 'A voz precisa de cerca de 3 GB livres na memória da placa. Feche o que estiver usando a placa (jogos, editores de vídeo, outros programas de IA) e rode este instalador de novo; nada é baixado outra vez.' 'The voice needs about 3 GB of free video memory. Close what is using the card (games, video editors, other AI programs) and run this installer again; nothing is downloaded again.') + ' ' + $runAgain)
            }
            Stop-Install (T 'o teste da voz falhou' 'the voice test failed') ((T 'As linhas acima dizem o motivo. Rode este instalador de novo; se repetir, avise em github.com/osvaldo-mjr/sloth.' 'The lines above say why. Run this installer again; if it happens again, report it at github.com/osvaldo-mjr/sloth.') + ' ' + $runAgain)
        }

        # 8. How to choose it.
        Write-Host ''
        Say (T 'Pronto. A voz Chatterbox está instalada.' 'Done. The Chatterbox voice is installed.')
        Say (T 'Para usá-la: no menu do Sloth, na bandeja, perto do relógio, abra "Voz" e escolha "Chatterbox".' 'To use it: in the Sloth menu, in the tray, near the clock, open "Voice" and choose "Chatterbox".')
        Say (T 'Ela leva de meio minuto a um minuto para carregar quando é escolhida. Escolher outra voz devolve a memória da placa.' 'It takes half a minute to a minute to load when it is chosen. Choosing another voice gives the card''s memory back.')
        return 0
    } catch {
        if ($_.Exception.Message -ne 'sloth-install-stopped') {
            Write-Host ''
            Write-Host ((T 'Não deu certo: {0}' 'It did not work: {0}') -f $_.Exception.Message) -ForegroundColor Red
            Warn $runAgain
        }
        return 1
    } finally {
        if ($pushed) { Pop-Location }
        # 9. Sloth is left as it was found, whether or not the voice was installed: it works without it.
        if ($wasOpen) {
            if ($NoStart) {
                Say (T 'O Sloth foi fechado e não foi aberto de novo (-NoStart); abra pelo atalho "Sloth" no menu Iniciar.' 'Sloth was closed and not opened again (-NoStart); open it from the "Sloth" shortcut in the Start menu.')
            } else {
                Say (T 'Abrindo o Sloth de novo...' 'Opening Sloth again...')
                try {
                    Start-Process -FilePath $pythonw -ArgumentList '-m', 'sloth' -WorkingDirectory $root
                } catch {
                    Warn (T 'Não consegui abrir o Sloth; abra pelo atalho "Sloth" no menu Iniciar.' 'I could not open Sloth; open it from the "Sloth" shortcut in the Start menu.')
                }
            }
        }
    }
}

exit @(Install-Voice)[-1]
