# Builds dist\EspansoUI.exe (one file, no console). Needs: pip install pyinstaller
Set-Location $PSScriptRoot
py -3.14 -m PyInstaller --noconfirm --clean --onefile --windowed --name EspansoUI `
  --icon assets\app.ico --version-file version_info.txt `
  --add-data "index.html;." app.pyw
