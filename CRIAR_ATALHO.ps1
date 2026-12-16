# Cria atalhos "Grafizza" (sem janela preta) na Area de Trabalho, no Menu Iniciar
# e na pasta que contem a pasta do programa.
$ErrorActionPreference = "Stop"
$raiz = $PSScriptRoot
$pythonw = Join-Path $raiz ".venv\Scripts\pythonw.exe"
$icone = Join-Path $raiz "grafizza\static\grafizza.ico"
if (-not (Test-Path $pythonw)) {
    Write-Host "Ambiente nao instalado. Rode INSTALAR.bat primeiro."
    exit 1
}
$shell = New-Object -ComObject WScript.Shell
$destinos = @(
    [Environment]::GetFolderPath("Desktop"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "")
)
$pai = Split-Path $raiz -Parent
if ($pai -and ((Split-Path $pai -Parent) -ne $null) -and ((Split-Path $pai -Parent) -ne "")) {
    $destinos += $pai
}
foreach ($pasta in $destinos) {
    try {
        $lnk = $shell.CreateShortcut((Join-Path $pasta "Grafizza.lnk"))
        $lnk.TargetPath = $pythonw
        $lnk.Arguments = "-m grafizza"
        $lnk.WorkingDirectory = $raiz
        $lnk.IconLocation = "$icone,0"
        $lnk.Description = "Grafizza - Producao de Adesivos"
        $lnk.Save()
        Write-Host "Atalho criado em: $pasta"
    } catch {
        Write-Host "Nao foi possivel criar atalho em: $pasta"
    }
}
