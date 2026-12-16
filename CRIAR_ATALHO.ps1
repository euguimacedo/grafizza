# Cria (ou recria) os atalhos "Grafizza" (sem janela preta) na Area de Trabalho,
# no Menu Iniciar e na pasta que contem a pasta do programa.
# O icone e copiado com um nome que muda a cada versao (grafizza_<hash>.ico):
# assim o Windows e obrigado a mostrar o desenho novo em vez do que guardou na memoria.
param([switch]$Silencioso)
$ErrorActionPreference = "Stop"
function Msg($t) { if (-not $Silencioso) { Write-Host $t } }

$raiz = $PSScriptRoot
$pythonw = Join-Path $raiz ".venv\Scripts\pythonw.exe"
$icone = Join-Path $raiz "grafizza\static\grafizza.ico"
if (-not (Test-Path $pythonw)) { Msg "Ambiente nao instalado. Rode INSTALAR.bat primeiro."; exit 1 }

# copia versionada do icone (fica em dados\, que as atualizacoes nunca apagam)
$hash = (Get-FileHash $icone -Algorithm SHA1).Hash.Substring(0, 8).ToLower()
$pastaIcone = Join-Path $raiz "dados\icone"
New-Item -ItemType Directory -Force -Path $pastaIcone | Out-Null
$iconeVersao = Join-Path $pastaIcone "grafizza_$hash.ico"
if (-not (Test-Path $iconeVersao)) { Copy-Item $icone $iconeVersao -Force }
Get-ChildItem $pastaIcone -Filter "grafizza_*.ico" | Where-Object { $_.FullName -ne $iconeVersao } |
    ForEach-Object { try { Remove-Item $_.FullName -Force } catch {} }

$shell = New-Object -ComObject WScript.Shell
$destinos = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))
$pai = Split-Path $raiz -Parent
if ($pai -and (Split-Path $pai -Parent)) { $destinos += $pai }   # nao cria na raiz do disco (C:\)

foreach ($pasta in $destinos) {
    if (-not $pasta) { continue }
    $caminho = Join-Path $pasta "Grafizza.lnk"
    try {
        if (Test-Path $caminho) { Remove-Item $caminho -Force }
        $lnk = $shell.CreateShortcut($caminho)
        $lnk.TargetPath = $pythonw
        $lnk.Arguments = "-m grafizza"
        $lnk.WorkingDirectory = $raiz
        $lnk.IconLocation = "$iconeVersao,0"
        $lnk.Description = "Grafizza - Producao de Adesivos"
        $lnk.Save()
        Msg "Atalho criado em: $pasta"
    } catch {
        Msg "Nao foi possivel criar atalho em: $pasta"
    }
}

# pede ao Windows para recarregar os icones (Windows 10/11)
try { Start-Process -FilePath "$env:SystemRoot\System32\ie4uinit.exe" -ArgumentList "-show" -WindowStyle Hidden -Wait } catch {}
Set-Content -Path (Join-Path $pastaIcone "atalho_versao.txt") -Value $hash -Encoding ASCII
Msg "Pronto. Se o icone antigo ainda aparecer, aperte F5 na Area de Trabalho."
