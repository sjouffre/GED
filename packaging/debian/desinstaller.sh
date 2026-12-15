#!/usr/bin/env bash
# Désinstallation guidée de Classeur (Linux Mint / Debian / Ubuntu).
# Usage : sudo /usr/share/doc/classeur/desinstaller.sh
set -euo pipefail

echo "== Désinstallation de Classeur =="
sudo apt remove -y gribouilleged

echo
echo "Le paquet est retiré (menu, lanceur /usr/bin/classeur, icônes)."
echo "Vos documents et réglages sont CONSERVÉS par défaut :"
echo "  - documents : $HOME/Documents/Classeur"
echo "  - réglages + index + sauvegardes : $HOME/.config/classeur"
read -r -p "Supprimer aussi vos documents et réglages ? [o/N] " rep
if [ "$rep" = "o" ] || [ "$rep" = "O" ]; then
    rm -rf "$HOME/Documents/Classeur" "$HOME/.config/classeur"
    rm -f "$HOME/Desktop/gribouilleged.desktop"
    echo "Données supprimées."
else
    echo "Données conservées : vous pouvez réinstaller Classeur plus tard sans rien perdre."
fi
echo "Terminé."
