$ErrorActionPreference = "Stop"

$pythonX64 = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
$venvPython = Join-Path $PSScriptRoot ".venv-x64\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonX64)) {
    throw "Python 3.11 x64 est introuvable à $pythonX64. Installez la version Windows 64-bit (pas ARM64)."
}

$architecture = & $pythonX64 -c "import platform; print(platform.machine())"
if ($architecture.Trim() -ne "AMD64") {
    throw "L'interpréteur détecté est $architecture au lieu de AMD64."
}

if (-not (Test-Path -LiteralPath $venvPython)) {
    & $pythonX64 -m venv (Join-Path $PSScriptRoot ".venv-x64")
}

& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -e "$PSScriptRoot[test]"

$localConfig = Join-Path $PSScriptRoot "config.toml"
if (-not (Test-Path -LiteralPath $localConfig)) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "config.example.toml") -Destination $localConfig
}

Write-Host "Environnement Python prêt : $venvPython" -ForegroundColor Green
Write-Host "Architecture : $architecture"

$ollamaExe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
if (-not (Test-Path -LiteralPath $ollamaExe)) {
    Write-Warning "Ollama n'est pas installé. Exécutez : winget install --id Ollama.Ollama --exact --scope user"
} else {
    Write-Host "Ollama détecté : $ollamaExe" -ForegroundColor Green
}

Write-Host "Validation : .\.venv-x64\Scripts\python.exe -m pytest"
Write-Host "Lancement : .\.venv-x64\Scripts\python.exe -m streamlit run app.py"
