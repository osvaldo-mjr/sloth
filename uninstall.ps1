# Removes what install.ps1 and the program put on this computer: the running program, "start with Windows",
# the Start menu shortcut, the environment, the downloaded voice files, what the second voice added when it was
# installed (its process, its environment and its files), the settings and the last reading, and the project
# folder itself when it was installed under %LOCALAPPDATA%\Programs\Sloth. The owner's own pronunciations file
# is kept. It asks nothing and needs no administrator rights. Windows PowerShell 5.1.
#
# Every message is in Portuguese when the user's Windows display language is Portuguese and in English
# otherwise; SLOTH_LANG set to pt or en overrides that, as it does for the program. This file is UTF-8 with
# a byte order mark, so its Portuguese is written as it is read.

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

function Remove-Path([string]$Path, [string]$Label, [System.Collections.Generic.List[string]]$Removed, [System.Collections.Generic.List[string]]$Left) {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    try {
        Remove-Item -LiteralPath $Path -Recurse -Force
        $Removed.Add($Label)
    } catch {
        $Left.Add("$Label ($Path)")
    }
}

function Uninstall-Sloth {
    $root = $PSScriptRoot
    $removed = New-Object 'System.Collections.Generic.List[string]'
    $left = New-Object 'System.Collections.Generic.List[string]'

    # A running Sloth is found by its command line, and only one that runs from this folder's own .venv.
    $venv = Join-Path $root '.venv'
    $found = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object {
        $_.CommandLine -and
        $_.CommandLine.IndexOf('-m sloth', [StringComparison]::OrdinalIgnoreCase) -ge 0 -and
        $_.CommandLine.IndexOf($venv, [StringComparison]::OrdinalIgnoreCase) -ge 0
    }
    foreach ($p in $found) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        $removed.Add(((T 'o Sloth que estava aberto (processo {0}) foi fechado' 'the Sloth that was open (process {0}) was closed') -f $p.ProcessId))
    }
    # The second voice's process, by its own .venv: it may outlive for a moment the Sloth that started it.
    $voiceVenv = Join-Path $root 'voices\chatterbox\.venv'
    $voiceFound = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
        $_.CommandLine -and
        $_.CommandLine.IndexOf("$voiceVenv\", [StringComparison]::OrdinalIgnoreCase) -ge 0
    }
    foreach ($p in $voiceFound) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        $removed.Add(((T 'a voz Chatterbox que estava carregada (processo {0}) foi encerrada' 'the Chatterbox voice that was loaded (process {0}) was ended') -f $p.ProcessId))
    }
    if ($found -or $voiceFound) { Start-Sleep -Seconds 1 }

    # "Start with Windows": through the program's own code when the environment is still there, and the
    # registry value directly in any case, so a half-removed install does not leave it behind. Whether it was
    # there to begin with is read first, because the program's own code may be the one that removes it.
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $hadStartup = [bool](Get-ItemProperty -Path $runKey -Name 'Sloth' -ErrorAction SilentlyContinue)
    $python = Join-Path $venv 'Scripts\python.exe'
    if (Test-Path -LiteralPath $python) {
        try {
            & $python -c "from sloth.win.startup import set_enabled; set_enabled(False)"
        } catch { }
    }
    $startupGone = $true
    if (Get-ItemProperty -Path $runKey -Name 'Sloth' -ErrorAction SilentlyContinue) {
        try {
            Remove-ItemProperty -Path $runKey -Name 'Sloth' -ErrorAction Stop
        } catch {
            $startupGone = $false
            $left.Add((T '"Abrir com o Windows" (valor Sloth em HKCU\Software\Microsoft\Windows\CurrentVersion\Run)' '"Start with Windows" (the Sloth value in HKCU\Software\Microsoft\Windows\CurrentVersion\Run)'))
        }
    }
    if ($hadStartup -and $startupGone) { $removed.Add((T '"Abrir com o Windows" foi desligado' '"Start with Windows" was turned off')) }

    # What the installer made so that Windows says Sloth and not Python: the name on the notices, one key of the
    # current user's, and the launcher, which an install made from a checkout would otherwise keep.
    Remove-Path 'HKCU:\Software\Classes\AppUserModelId\Sloth.Reader' (T 'o nome do Sloth nos avisos do Windows' 'the name Sloth on Windows notices') $removed $left
    Remove-Path (Join-Path $root 'Sloth.exe') (T 'o Sloth.exe' 'Sloth.exe') $removed $left

    Remove-Path (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Sloth.lnk') (T 'o atalho "Sloth" do menu Iniciar' 'the "Sloth" shortcut in the Start menu') $removed $left
    Remove-Path (Join-Path $env:LOCALAPPDATA 'Sloth') (T 'os arquivos de voz, também os da Chatterbox se ela estava instalada, e os registros de funcionamento (a pasta %LOCALAPPDATA%\Sloth)' 'the voice files, Chatterbox''s too if it was installed, and the logs (the folder %LOCALAPPDATA%\Sloth)') $removed $left
    # Before the project folder, and by itself: an install made from a checkout keeps that folder.
    Remove-Path $voiceVenv (T 'as bibliotecas da voz Chatterbox (a pasta voices\chatterbox\.venv)' 'the Chatterbox voice''s libraries (the voices\chatterbox\.venv folder)') $removed $left
    Remove-Path $venv (T 'as bibliotecas (a pasta .venv)' 'the libraries (the .venv folder)') $removed $left

    $data = Join-Path $env:APPDATA 'Sloth'
    Remove-Path (Join-Path $data 'config.json') (T 'as configurações (config.json)' 'the settings (config.json)') $removed $left
    Remove-Path (Join-Path $data 'ultima-leitura.txt') (T 'a última leitura (ultima-leitura.txt)' 'the last reading (ultima-leitura.txt)') $removed $left

    # The folder of an install made from the web goes too. It cannot go from inside itself: leave first.
    $installed = Join-Path $env:LOCALAPPDATA 'Programs\Sloth'
    $inProgramsFolder = ($root.TrimEnd('\') -ieq $installed.TrimEnd('\'))
    if ($inProgramsFolder) {
        # Set-Location moves only PowerShell's own location, not the process's: without the second line the
        # process keeps the folder in use and Windows refuses to delete it.
        Set-Location $env:TEMP
        [Environment]::CurrentDirectory = $env:TEMP
        Remove-Path $root (T 'a pasta do programa' 'the program folder') $removed $left
    }

    Write-Host ''
    if ($removed.Count -gt 0) {
        Say (T 'Foi removido:' 'Removed:')
        foreach ($item in $removed) { Say "  - $item" }
    } else {
        Say (T 'Não havia nada para remover.' 'There was nothing to remove.')
    }
    if ($left.Count -gt 0) {
        Write-Host ''
        Write-Host (T 'Não consegui remover (talvez algo ainda esteja aberto; feche e rode de novo):' 'I could not remove (something may still be open; close it and run this again):') -ForegroundColor Yellow
        foreach ($item in $left) { Write-Host "  - $item" -ForegroundColor Yellow }
    }
    if ($inProgramsFolder -and (Test-Path -LiteralPath $root)) {
        Write-Host ((T 'Sobrou a pasta {0}; pode apagá-la à mão.' 'The folder {0} was left behind; you can delete it by hand.') -f $root) -ForegroundColor Yellow
    } elseif (-not $inProgramsFolder) {
        Say ((T 'A pasta do projeto ({0}) não foi apagada; apague-a à mão se quiser.' 'The project folder ({0}) was not deleted; delete it by hand if you want.') -f $root)
    }

    # The libraries in each .venv are links into uv's cache, so removing it frees almost nothing. uv, its cache
    # and any Python it downloaded stay: the person may use uv for other things, so they are not touched.
    Write-Host ''
    Say (T 'Continuam no computador, porque você pode usar o uv para outras coisas:' 'These stay on the computer, because you may use uv for other things:')
    Say (T '  - o uv e o cache dele (cerca de 2 GB, ou cerca de 7 GB se a voz Chatterbox foi instalada; é onde as bibliotecas realmente ficam)' '  - uv and its cache (about 2 GB, or about 7 GB if the Chatterbox voice was installed; it is where the libraries really are)')
    Say (T '  - o Python que o uv tenha baixado (o 3.12 e, com a voz Chatterbox, o 3.11)' '  - any Python that uv downloaded (3.12 and, with the Chatterbox voice, 3.11)')
    Say (T 'Para apagar tudo isso, no PowerShell:' 'To delete all of it, in PowerShell:')
    Say '  uv cache clean'
    Say '  Remove-Item -Recurse -Force (uv python dir)'
    Say '  Remove-Item "$env:USERPROFILE\.local\bin\uv.exe", "$env:USERPROFILE\.local\bin\uvx.exe", "$env:USERPROFILE\.local\bin\uvw.exe"'
    Say (T '(rode os comandos nessa ordem: o uv precisa existir para limpar o próprio cache.)' '(run the commands in this order: uv has to exist to clean its own cache.)')

    $mine = Join-Path $data 'pronuncias.txt'
    Write-Host ''
    if (Test-Path -LiteralPath $mine) {
        Say ((T 'Guardei o seu arquivo de pronúncias: {0}' 'I kept your pronunciations file: {0}') -f $mine)
    } else {
        Say ((T 'Se um dia você ensinar pronúncias, o arquivo fica em {0} e a desinstalação não o apaga.' 'If you ever teach pronunciations, the file will be {0} and uninstalling does not delete it.') -f $mine)
    }
}

try {
    Uninstall-Sloth
} catch {
    Write-Host ((T 'Não deu certo: {0}' 'It did not work: {0}') -f $_.Exception.Message) -ForegroundColor Red
    exit 1
}
