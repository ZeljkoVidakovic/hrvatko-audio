$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

python -m PyInstaller --noconfirm --clean --onefile --windowed --name "HrvatkoMP3Downloader" --collect-all PySide6 main.py

if (-not (Test-Path "dist\HrvatkoMP3Downloader.exe")) {
    throw "PyInstaller did not produce dist\HrvatkoMP3Downloader.exe"
}

$hash = (Get-FileHash "dist\HrvatkoMP3Downloader.exe" -Algorithm SHA256).Hash.ToLower()
"$hash  HrvatkoMP3Downloader.exe" | Set-Content -Encoding ascii "SHA256SUMS.txt"
Write-Host "Built dist\HrvatkoMP3Downloader.exe"
Write-Host "Wrote SHA256SUMS.txt"
