; Script Inno Setup pour créer l'installateur Windows de Classeur
; Prérequis : PyInstaller a généré dist\Classeur\ (voir build_windows.bat)
; Compilation : ISCC.exe inno_setup.iss  (ou via Inno Setup Compiler)

#define AppName "Classeur"
#define AppVersion "1.1.0"
#define AppPublisher "Projet Classeur"
#define AppExe "Classeur.exe"

[Setup]
AppId={{B7A3E1C2-4F5D-4E6A-9C8B-2D1F0A3E5C77}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=Classeur_{#AppVersion}_setup
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64
MinVersion=6.2
PrivilegesRequired=admin
WizardStyle=modern
SetupIconFile=
UninstallDisplayName={#AppName}

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Raccourcis :"

[Files]
Source: "..\..\dist\Classeur\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Classeur"; Filename: "{app}\{#AppExe}"
Name: "{group}\Désinstaller Classeur"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Classeur"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Lancer Classeur maintenant"; Flags: nowait postinstall skipifsilent

[Messages]
french.FinishedHeadingLabel=Installation terminée
french.FinishedLabel=Pour activer la recherche dans les images et scans (OCR), installez aussi Tesseract : ouvrez PowerShell en administrateur et tapez : winget install --id UB-Mannheim.TesseractOCR -e ; puis ajoutez la langue française : winget install --id Tesseract-OCR.Tesseract-OCR.langpack.fra -e
