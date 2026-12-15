#!/usr/bin/env bash
# Ajoute un raccourci « GribouilleGED » sur le bureau (Linux Mint / Cinnamon et autres environnements XDG).
# Usage : sudo cp ce script quelque part, puis :  ./ajouter-au-bureau.sh [utilisateur]
set -euo pipefail

TARGET_USER="${1:-${SUDO_USER:-$USER}}"
HOME_DIR="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
DESKTOP="$HOME_DIR/Desktop"
[ -d "$DESKTOP" ] || DESKTOP="$HOME_DIR"
mkdir -p "$DESKTOP"
cp /usr/share/applications/gribouilleged.desktop "$DESKTOP/gribouilleged.desktop"
chmod +x "$DESKTOP/gribouilleged.desktop"
chown "$TARGET_USER:$TARGET_USER" "$DESKTOP/gribouilleged.desktop"
if command -v gio >/dev/null 2>&1; then
    gio set "$DESKTOP/gribouilleged.desktop" metadata::trusted true 2>/dev/null || true
fi
echo "Raccourci créé : $DESKTOP/gribouilleged.desktop"
echo "Sous Cinnamon : clic droit sur l'icône du bureau → « Autoriser le lancement » si demandé."
