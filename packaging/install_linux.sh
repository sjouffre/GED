#!/usr/bin/env bash
# Installation manuelle sous Debian/Ubuntu sans paquet .deb :
# installe les dépendances système puis le logiciel en espace utilisateur.
set -euo pipefail

echo "== Dépendances système (demande le mot de passe) =="
sudo apt-get update
sudo apt-get install -y python3 python3-tk python3-pil python3-venv \
    tesseract-ocr tesseract-ocr-fra poppler-utils
sudo apt-get install -y --no-install-recommends libreoffice 2>/dev/null || true

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$HOME/.local/share/gribouilleged-venv"
echo "== Installation Python dans $VENV =="
python3 -m venv "$VENV"
"$VENV/bin/pip" install --upgrade pip
"$VENV/bin/pip" install -r "$ROOT_DIR/requirements.txt"
"$VENV/bin/pip" install "$ROOT_DIR"

mkdir -p "$HOME/.local/bin" "$HOME/.config/autostart" "$HOME/.local/share/applications"
cat > "$HOME/.local/bin/gribouilleged" <<EOF
#!/bin/sh
exec "$VENV/bin/gribouilleged" "\$@"
EOF
chmod +x "$HOME/.local/bin/gribouilleged"

cp "$ROOT_DIR/packaging/debian/gribouilleged.desktop" "$HOME/.local/share/applications/gribouilleged.desktop"
sed -i "s|Exec=/usr/bin/gribouilleged|Exec=$HOME/.local/bin/gribouilleged|" "$HOME/.local/share/applications/gribouilleged.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo
echo "Installation terminée. Lancez « classeur » (menu Applications > Bureautique)"
echo "ou en ligne de commande : ~/.local/bin/gribouilleged"
