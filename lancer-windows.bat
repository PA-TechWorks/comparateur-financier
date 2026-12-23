@echo off
cd /d "%~dp0"
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo Python est introuvable. Installez-le depuis https://www.python.org/downloads/
  echo en cochant "Add python.exe to PATH", puis relancez ce fichier.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto erreur
echo Preparation, quelques minutes la premiere fois...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto erreur
echo L'application s'ouvre dans votre navigateur. Fermez cette fenetre pour l'arreter.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
exit /b 0
:erreur
echo L'installation a echoue. Verifiez votre connexion internet, puis relancez.
pause
exit /b 1
