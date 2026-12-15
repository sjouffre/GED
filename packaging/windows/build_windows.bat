@echo off
REM Construction du paquet Windows de Classeur (Windows 8.1+ / 10 / 11, 64 bits)
REM 1) Installer Python 3.8 a 3.11 (https://www.python.org/downloads/windows/) avec "Add to PATH"
REM 2) Ouvrir un terminal dans le dossier du projet, puis lancer ce script.
REM 3) L'installateur final se trouve dans packaging\windows\installer\

cd /d "%~dp0..\.."
python -m pip install --upgrade pip
python -m pip install pillow pymupdf pyinstaller
python -m PyInstaller --clean --noconfirm packaging\windows\gribouilleged.spec --distpath dist --workpath build

where ISCC >nul 2>nul
if %errorlevel%==0 (
  ISCC packaging\windows\inno_setup.iss
) else (
  echo ISCC introuvable : installez Inno Setup (https://jrsoftware.org/isdl.php) pour fabriquer l'installateur .exe
  echo Le dossier dist\GribouilleGED peut déjà être compressé en ZIP et distribué tel quel.
)
pause
