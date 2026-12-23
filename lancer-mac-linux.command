#!/bin/sh
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python est introuvable. Installez-le depuis https://www.python.org/downloads/"
  exit 1
fi
[ -x .venv/bin/python ] || python3 -m venv .venv || exit 1
echo "Préparation, quelques minutes la première fois..."
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || {
  echo "L'installation a échoué. Vérifiez votre connexion internet, puis relancez."; exit 1; }
echo "L'application s'ouvre dans votre navigateur. Fermez cette fenêtre pour l'arrêter."
exec .venv/bin/python -m streamlit run app.py "$@"
