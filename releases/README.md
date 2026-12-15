# Téléchargements prêts à l'emploi — Classeur 1.2.2

Deux fichiers binaires sont fournis directement dans ce dossier (et en pièces jointes
de la [Release v1.2.2](https://github.com/sjouffre/GED/releases/tag/v1.2.2)) :

| Fichier | Pour | Installation |
|---|---|---|
| `classeur_1.2.2_all.deb` | Debian / Ubuntu | `sudo apt install ./classeur_1.2.2_all.deb` |
| `Classeur-1.2.2-Windows-portable.zip` | Windows 8.1 / 10 / 11 | dézipper, puis double-clic sur `Lancer-Classeur.bat` (Python 3.8–3.13 requis, voir `LISEZMOI.txt` dans le ZIP) |

Téléchargement direct (sans passer par l'interface GitHub) :
- https://raw.githubusercontent.com/sjouffre/GED/main/releases/classeur_1.2.2_all.deb
- https://raw.githubusercontent.com/sjouffre/GED/main/releases/Classeur-1.2.2-Windows-portable.zip

Pour fabriquer soi-même l'installateur Windows `.exe` autonome (sans Python requis sur
le poste cible) : lancer `packaging/windows/build_windows.bat` sur un PC Windows.

Pour la recherche dans les images/scans (OCR) sous Windows : installer Tesseract
(`winget install --id UB-Mannheim.TesseractOCR -e` + pack de langue `fra`).
