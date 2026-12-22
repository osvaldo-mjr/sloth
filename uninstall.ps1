# Removes what install.ps1 and the program put on this computer: the running program, "start with Windows",
# the Start menu shortcut, the environment, the downloaded voice files, the settings and the last reading,
# and the project folder itself when it was installed under %LOCALAPPDATA%\Programs\Sloth. The owner's own
# pronunciations file is kept. It asks nothing and needs no administrator rights. Windows PowerShell 5.1.

$ErrorActionPreference = 'Stop'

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
        $removed.Add("o Sloth que estava aberto (processo $($p.ProcessId)) foi fechado")
    }
    if ($found) { Start-Sleep -Seconds 1 }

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
            $left.Add('"Abrir com o Windows" (valor Sloth em HKCU\Software\Microsoft\Windows\CurrentVersion\Run)')
        }
    }
    if ($hadStartup -and $startupGone) { $removed.Add('"Abrir com o Windows" foi desligado') }

    Remove-Path (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Sloth.lnk') 'o atalho "Sloth" do menu Iniciar' $removed $left
    Remove-Path (Join-Path $env:LOCALAPPDATA 'Sloth') 'os arquivos da voz e o registro de funcionamento, sloth.log (a pasta %LOCALAPPDATA%\Sloth)' $removed $left
    Remove-Path $venv 'as bibliotecas (a pasta .venv)' $removed $left

    $data = Join-Path $env:APPDATA 'Sloth'
    Remove-Path (Join-Path $data 'config.json') 'as configurações (config.json)' $removed $left
    Remove-Path (Join-Path $data 'ultima-leitura.txt') 'a última leitura (ultima-leitura.txt)' $removed $left

    # The folder of an install made from the web goes too. It cannot go from inside itself: leave first.
    $installed = Join-Path $env:LOCALAPPDATA 'Programs\Sloth'
    $inProgramsFolder = ($root.TrimEnd('\') -ieq $installed.TrimEnd('\'))
    if ($inProgramsFolder) {
        # Set-Location moves only PowerShell's own location, not the process's: without the second line the
        # process keeps the folder in use and Windows refuses to delete it.
        Set-Location $env:TEMP
        [Environment]::CurrentDirectory = $env:TEMP
        Remove-Path $root 'a pasta do programa' $removed $left
    }

    Write-Host ''
    if ($removed.Count -gt 0) {
        Say 'Foi removido:'
        foreach ($item in $removed) { Say "  - $item" }
    } else {
        Say 'Não havia nada para remover.'
    }
    if ($left.Count -gt 0) {
        Write-Host ''
        Write-Host 'Não consegui remover (talvez algo ainda esteja aberto; feche e rode de novo):' -ForegroundColor Yellow
        foreach ($item in $left) { Write-Host "  - $item" -ForegroundColor Yellow }
    }
    if ($inProgramsFolder -and (Test-Path -LiteralPath $root)) {
        Write-Host "Sobrou a pasta $root; pode apagá-la à mão." -ForegroundColor Yellow
    } elseif (-not $inProgramsFolder) {
        Say "A pasta do projeto ($root) não foi apagada; apague-a à mão se quiser."
    }

    # The libraries in .venv are links into uv's cache, so removing .venv frees almost nothing. uv, its cache
    # and any Python it downloaded stay: the person may use uv for other things, so they are not touched.
    Write-Host ''
    Say 'Continuam no computador, porque você pode usar o uv para outras coisas:'
    Say '  - o uv e o cache dele (cerca de 2 GB, é onde as bibliotecas realmente ficam)'
    Say '  - o Python que o uv tenha baixado'
    Say 'Para apagar tudo isso, no PowerShell:'
    Say '  uv cache clean'
    Say '  Remove-Item -Recurse -Force (uv python dir)'
    Say '  Remove-Item "$env:USERPROFILE\.local\bin\uv.exe", "$env:USERPROFILE\.local\bin\uvx.exe", "$env:USERPROFILE\.local\bin\uvw.exe"'
    Say '(rode os comandos nessa ordem: o uv precisa existir para limpar o próprio cache.)'

    $mine = Join-Path $data 'pronuncias.txt'
    Write-Host ''
    if (Test-Path -LiteralPath $mine) {
        Say "Guardei o seu arquivo de pronúncias: $mine"
    } else {
        Say "Se um dia você ensinar pronúncias, o arquivo fica em $mine e a desinstalação não o apaga."
    }
}

try {
    Uninstall-Sloth
} catch {
    Write-Host "Não deu certo: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
