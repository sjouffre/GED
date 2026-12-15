# GribouilleGED — un GED simple et en français

**GribouilleGED** est un logiciel de gestion documentaire (GED) pensé pour les personnes
qui ne sont pas informaticiennes : interface entièrement en français, sans jargon,
grosses commandes explicites, et installation simple sur **Windows 8+** et **Debian/Ubuntu**.

Il fonctionne sur de petites configurations (quelques centaines de Mo de RAM suffisent) :
les documents restent des fichiers ordinaires dans un dossier, et une petite base locale
indexe leurs noms, vos notes et le texte extrait des scans.

## Fonctionnalités (correspondance avec le cahier des charges)

| Besoin exprimé | Dans Classeur |
|---|---|
| Interface intuitive, en français, sans jargon | Toutes les fenêtres, menus et messages sont en français ; un « Guide rapide » est dans le menu Aide |
| Classeurs, dossiers et sous-dossiers jusqu'à 7 niveaux | Arborescence limitée à 7 niveaux, enforced et testé (`classeur/vault.py`, `MAX_DEPTH = 7`) |
| Couleur et forme des dossiers | 9 couleurs + 5 formes (Classique, Rond, Hexagone, Losange, Arrondi), icônes dessinées à la volée, choisies au clic droit |
| Grossissement des lettres (petits écrans, malvoyants) | Curseur « taille du texte » en bas à droite, de 70 % à 200 %, appliqué à toute l'interface et mémorisé |
| Classement par date, alphabétique, ou 15 derniers dossiers ouverts | Menu « Affichage » : Par nom (A → Z) / Par date / 15 derniers dossiers ouverts (horodatage mémorisé) |
| Formats grand public (.docx, .pdf, .odt, .jpg, .png…) | Import de PDF, Word, OpenDocument, images, texte… ; aperçu visuel (vignette image, 1ʳᵉ page PDF, conversion Office si LibreOffice présent) |
| OCR + moteur de recherche interne | [Tesseract](https://github.com/tesseract-ocr/tesseract) extrait le texte des images et scans ; indexation **FTS5 SQLite** plein texte, insensible aux accents (« impot » trouve « impôt ») et aux préfixes (« fact » trouve « facture ») |
| Aperçus pour reconnaître un document | Volet d'aperçu : image redimensionnée, première page du PDF, conversion Office en arrière-plan, texte du document |
| Notes et éléments complémentaires pour la recherche | « Note personnelle » + **étiquettes** (ex. : impôt, urgent) sur chaque document, indexées, filtrables et retrouvables par la recherche |
| Impression | Bouton **« Imprimer… »** avec **fenêtre d'aperçu avant impression**, puis impression via l'imprimante par défaut |
| Petite configuration | Python + Tkinter (léger), SQLite embarqué, traitements OCR en arrière-plan, vignettes mises en cache |

## Fonctions ajoutées (version 1.1)

1. **Corbeille avec restauration** — « Supprimer » envoie à la corbeille (Affichage → Corbeille) ; restaurez ou supprimez définitivement.
2. **Glisser-déposer** — déplacez un document de la liste sur un dossier de l'arbre ; dépôt de fichiers depuis l'explorateur si `tkinterdnd2` est installé.
3. **Étiquettes colorées filtrables** — champ « Étiquettes » sur chaque document + filtre par étiquette ; cherchables.
4. **Détection de doublons** — empreinte SHA-256 à l'import, alerte « même contenu ».
5. **Export** — clic droit sur un dossier : « Exporter en ZIP… » ou « Fusionner les PDF en un seul… ».
6. **Thème sombre** — Affichage → Thème sombre (mémorisé).
7. **Coffre chiffré AES-256 + verrouillage** — Fichier → créer/restaurer un coffre chiffré (`pyzipper`, optionnel) et/ou verrouiller l'accès par mot de passe (PBKDF2-SHA256).
8. **Statistiques visuelles** — Affichage → Statistiques : barres par classeur et par type de fichier.
9. **Bonus** — extraits de recherche surlignés (« … ») dans les résultats.

## Formats importables

**Tous les fichiers** sont acceptés à l'import (boîte de dialogue « Tous les fichiers »).
Avec aperçu, texte extrait et recherche interne : **PDF, Word (.docx/.doc/.rtf), OpenDocument (.odt/.ods/.odp), PowerPoint (.pptx), Excel (.xlsx), images (.jpg/.jpeg/.png/.gif/.bmp/.webp/.tif/.tiff), texte (.txt/.md/.csv/.log/.json/.xml/.html…)**. Les images et PDF scannés passent par l'OCR Tesseract.

## Installation

### Windows 8.1 / 10 / 11

1. Installer **Python 3.8 à 3.11** depuis python.org (case « Add Python to PATH » cochée).
   Python 3.8 est la dernière version compatible Windows 8/8.1.
2. Deux possibilités :
   - **Installateur** : exécuter `Classeur_1.0.0_setup.exe` (fabriqué avec Inno Setup, voir `packaging/windows/`) ;
   - **Sans installateur** : dézipper `dist/Classeur` et lancer `Classeur.exe`.
3. **Pour la recherche dans les images et scans (OCR)**, installer Tesseract + la langue française :

   ```powershell
   winget install --id UB-Mannheim.TesseractOCR -e
   winget install --id Tesseract-OCR.Tesseract-OCR.langpack.fra -e
   ```

   Sans Tesseract, tout le reste fonctionne (aperçus, recherche dans les PDF texte, Word, etc.).

### Debian / Ubuntu (et dérivés)

Fabriquer le paquet puis l'installer :

```bash
./packaging/debian/build_deb.sh
sudo apt install ./classeur_1.0.0_all.deb
```

Le paquet installe automatiquement `python3-tk`, `python3-pil`, `tesseract-ocr` (+ français)
et `poppler-utils`. Alternative sans paquet : `./packaging/install_linux.sh`.

Lancer ensuite **Classeur** depuis le menu Applications (Bureautique) ou en ligne de commande :

```bash
classeur
```

## Utilisation rapide

1. Créez un **classeur** (menu Fichier → « Nouveau classeur… »).
2. Clic droit dans l'arborescence → « Nouveau sous-dossier… » (jusqu'à 7 niveaux),
   « Changer la couleur… », « Changer la forme… », « Renommer… ».
3. Sélectionnez un dossier, puis « Ajouter des fichiers… » (Ctrl+O) ou
   « Ajouter un dossier complet… » pour importer tout un dossier d'un coup.
4. Tapez dans la barre de recherche en haut : un nom, un mot de note, ou du texte
   présent dans un scan. Double-clic sur un résultat pour ouvrir le document.
5. Cliquez sur un document : aperçu à droite, et laissez une **note personnelle**
   sous l'aperçu — elle sera retrouvée par la recherche.
6. Menu « Affichage » pour classer par nom, par date, ou voir les **15 derniers
   dossiers ouverts**. En bas à droite, le curseur **A− / A+** grossit le texte.

Raccourcis : `Ctrl+F` recherche · `Ctrl+N` nouveau classeur · `Ctrl+D` nouveau dossier ·
`Ctrl+O` ajouter des fichiers · `F5` actualiser · `F2` renommer · `Suppr` supprimer le document.

## Où sont les données ?

- **Les fichiers** : dans `Documents\GribouilleGED` (Windows) ou `~/Documents/GribouilleGED` (Linux),
  organisés comme l'arborescence affichée. Vous pouvez copier ce dossier pour sauvegarder.
- **La base (index, notes, couleurs, récents)** : `%APPDATA%\GribouilleGED\classeur.db` (Windows)
  ou `~/.config/gribouilleged/gribouilleged.db` (Linux). Copiez ce fichier avec le dossier de stockage
  pour transférer Classeur sur une autre machine.
- **Réglages (zoom, tri)** : `config.json` à côté de la base.

## Développement

```bash
pip install -r requirements.txt
python -m pytest          # 46 tests : arborescence 7 niveaux, recherche FTS5, OCR, aperçus…
python -m gribouilleged        # lancer l'application
```

Structure :

```
classeur/
  app.py            interface graphique (Tkinter, 100 % français)
  db.py             base SQLite + index de recherche FTS5
  vault.py          arborescence 7 niveaux, stockage des fichiers
  search.py         recherche plein texte, tris, récents
  text_extract.py   extraction du texte (PDF, DOCX, ODT, PPTX, XLSX, TXT…)
  ocr.py            OCR Tesseract (images et PDF scannés)
  preview.py        vignettes et premières pages (Pillow, PyMuPDF ou poppler)
  icons.py          icônes de dossiers colorées selon la forme choisie
  config.py         réglages utilisateur et chemins
packaging/
  windows/          PyInstaller + Inno Setup + script de build
  debian/           paquet .deb (dpkg-deb) + entrée de menu
tests/              tests pytest du cœur
```

## Limites connues

- Pas de synchronisation cloud ni de multi-utilisateur réseau (volontaire : logiciel local et simple).
- L'OCR des très gros scans peut prendre du temps ; il tourne en arrière-plan.
- L'aperçu des fichiers Office nécessite LibreOffice (recommandé sous Linux, optionnel).

## Licence

MIT.

## Nouveautés 1.2.0

- **Aide avec F1** : volet d'aide façon Word, épinglé à droite de la fenêtre (F1 ou menu Aide).
- **Sauvegarde automatique paramétrable** : copie horodatée complète (documents + index) toutes les **10 minutes par défaut** — réglable dans Fichier → Options, avec nombre de sauvegardes conservées, bouton « Sauvegarder maintenant » et dossier `sauvegardes/`.
- **Recherche avancée** : filtre par type de fichier et par période (7/30 jours, 12 mois, année).
- **Historique des 10 dernières recherches** à côté de la barre de recherche.
- **Multi-sélection** (Ctrl+clic) : corbeille/déplacement/extraction sur plusieurs documents d'un coup.
- **Assistant d'import** : suggestion automatique du dossier selon le type de fichier (ex. .xlsx → « Comptabilité »).
- **Export de l'index en CSV** (compatible Excel, UTF-8) : Fichier → « Exporter la liste des documents (CSV)… ».
- **Vérification d'intégrité** : revérifie l'empreinte SHA-256 de chaque fichier et signale ceux modifiés ou absents.
- **Corbeille à vidage automatique** paramétrable (30 jours par défaut, 0 = jamais).
- **Thème « Contraste élevé »** pour l'accessibilité (Affichage → Thème contraste élevé).

Dépendances optionnelles (`requirements-optional.txt`) : `pyzipper` (coffre chiffré), `tkinterdnd2` (dépôt de fichiers depuis l'explorateur).

## Si l'application ne se lance pas (rien ne se passe)

Depuis un menu, les erreurs sont invisibles : lancez depuis un terminal pour voir le message :

```bash
classeur
cat ~/.config/gribouilleged/erreur.log    # journal des erreurs écrit automatiquement
```

Vérifications usuelles :
```bash
python3 -c "import tkinter"            # doit ne rien afficher (paquet python3-tk)
sudo apt install python3-tk            # si le test ci-dessus échoue
ls -l /usr/share/applications/gribouilleged.desktop   # entrée de menu présente ?
```

## Désinstallation

- **Debian/Ubuntu (.deb)** :
  - `sudo apt remove gribouilleged` — retire le programme (vos documents et réglages sont conservés) ;
  - `sudo apt purge gribouilleged` — idem + nettoyage des fichiers de configuration système ;
  - ou le script guidé embarqué : `sudo /usr/share/doc/gribouilleged/desinstaller.sh` (propose aussi de supprimer vos documents) ;
  - pour tout effacer : `sudo apt purge gribouilleged && rm -rf ~/Documents/GribouilleGED ~/.config/gribouilleged`.
- **Windows (installateur .exe)** : Panneau de configuration → Applications → GribouilleGED → Désinstaller (créé automatiquement par l'installateur), ou menu Démarrer → GribouilleGED → « Désinstaller GribouilleGED ». Vos documents dans `Documents\GribouilleGED` ne sont pas supprimés.
- **Windows (ZIP portable)** : supprimez simplement le dossier `GribouilleGED` (et .donnees-gribouilleged si vous utilisiez le mode portable).
