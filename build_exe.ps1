$ErrorActionPreference = "Stop"

python -m pip install -r requirements.txt
python -m pip install -r requirements-build.txt
python -m PyInstaller .\MultiInputSync.spec --clean --noconfirm

New-Item -ItemType Directory -Force -Path .\dist\config | Out-Null
New-Item -ItemType Directory -Force -Path .\dist\logs | Out-Null
Copy-Item .\config\config.json .\dist\config\config.json -Force
Copy-Item .\logs\.gitkeep .\dist\logs\.gitkeep -Force

Write-Host "Build concluido: dist\MultiInputSync.exe"

