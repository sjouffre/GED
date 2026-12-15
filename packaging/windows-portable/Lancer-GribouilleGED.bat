@echo off
chcp 65001 >nul
set "PY="
where py >nul 2>nul
if %errorlevel%==0 (
  for %%V in (3.13 3.12 3.11 3.10 3.9 3.8) do (
    py -%%V -c "import tkinter" >nul 2>nul
    if not errorlevel 1 ( set "PY=py -%%V" & goto trouve )
  )
)
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 (
    python -c "import tkinter" >nul 2>nul
    if not errorlevel 1 set "PY=python"
  )
)
if not defined PY (
  echo Python 3.8 à 3.13 est nécessaire (avec tkinter). Téléchargez-le sur https://www.python.org/downloads/windows/
  echo Cochez "Add Python to PATH" pendant l'installation, puis relancez ce fichier.
  pause
  exit /b 1
)
echo Installation des bibliothèques (une seule fois) avec %PY% ...
%PY% -m pip install --user -r requirements.txt
if errorlevel 1 (
  echo Échec de l'installation des bibliothèques. Vérifiez votre connexion Internet.
  pause
  exit /b 1
)
%PY% run_gribouilleged.py
exit /b 0
:trouve
%PY% -m pip install --user -r requirements.txt
%PY% run_gribouilleged.py
exit /b 0
