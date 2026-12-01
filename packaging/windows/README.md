# Packaging Windows

## Prérequis (poste de développement, Windows 8.1+)

1. Python **3.8 à 3.13** — sur Windows 10/11, toutes les versions récentes conviennent
   (recommandé : **Python 3.11**) ; sur Windows 8/8.1, rester sur **Python 3.8**.
   Téléchargement : python.org, cochez « Add Python to PATH ».
2. Inno Setup 6 (jrsoftware.org) — uniquement pour fabriquer l'installateur `.exe`.

## Vérifications effectuées pour Windows 10/11

- Syntaxe validée pour la grammaire Python 3.8 (`ast.parse(feature_version=(3,8))`) :
  le code tourne sur toutes les versions Python supportées par Windows 10/11.
- Tkinter/Tk 8.6 (fourni avec Python) : icônes PNG en mémoire, thèmes, dialogues OK.
- Ouverture des fichiers/dossiers via `os.startfile` (natif Windows).
- Chemins longs (> 260 caractères, possibles avec 7 niveaux de dossiers) : préfixe
  `\\?\` ajouté automatiquement dans le code pour toutes les opérations disque.
  Optionnel : activer aussi les chemins longs au niveau système
  (`HKLM\SYSTEM\CurrentControlSet\Control\FileSystem\LongPathsEnabled = 1`).
- Sorties de Tesseract/PDF décodées en UTF-8 (accents français préservés).
- Base SQLite protégée par un verrou : utilisable depuis le thread d'arrière-plan
  (import/OCR) et le thread d'interface en même temps (testé).
- Inno Setup : `MinVersion=6.2` (Windows 8) — compatible 10/11, installeur 64 bits.

## Points d'attention connus

- **SmartScreen** : l'exécutable n'est pas signé (certificat payant). Windows affiche
  « Application non reconnue » → cliquer sur « Informations complémentaires » puis
  « Exécuter quand même ». Aucun virus : le contenu est vérifiable (code source ouvert).
- **Antivirus** : certains antivirus marquent les bundles PyInstaller en faux positif.
- Tesseract (OCR) et LibreOffice (aperçus Office) restent des logiciels séparés,
  facultatifs, installables par `winget` (voir ci-dessous).

## Construction

Ouvrir `cmd` dans le dossier du projet puis :

```bat
packaging\windows\build_windows.bat
```

Résultats :

- `dist\Classeur\` : application autonome (dossier à distribuer en ZIP) ;
- `packaging\windows\installer\Classeur_1.0.0_setup.exe` : installateur si Inno Setup est présent.

## Sur le poste de l'utilisateur (Windows 8+)

1. Installer l'application (setup ou dézipper `dist\Classeur`).
2. Pour la recherche dans les images et scans (OCR), installer Tesseract :

   ```powershell
   winget install --id UB-Mannheim.TesseractOCR -e
   winget install --id Tesseract-OCR.Tesseract-OCR.langpack.fra -e
   ```

   Sans Tesseract, tout le reste fonctionne normalement (aperçus, recherche sur
   les PDF texte et documents Word/OpenDocument inclus).

## Notes techniques

- Mode « dossier » (et non « un seul fichier ») pour rester rapide au démarrage
  sur les petites configurations.
- Les dépendances lourdes sont exclues du bundle quand elles ne servent pas
  (`pytest`, `http`, `email`…) afin de limiter l'empreinte mémoire.
- Données de l'utilisateur : `%APPDATA%\Classeur\` (base SQLite) et
  `Documents\Classeur\` (les fichiers eux-mêmes).
