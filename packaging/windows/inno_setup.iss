; Script Inno Setup pour créer l'installateur Windows de Classeur
; Prérequis : PyInstaller a généré dist\GribouilleGED\ (voir build_windows.bat)
; Compilation : ISCC.exe inno_setup.iss  (ou via Inno Setup Compiler)

#define AppName "GribouilleGED"
#define AppVersion "1.3.0"
#define AppPublisher "Projet Classeur"
#define AppExe "GribouilleGED.exe"

[Setup]
AppId={{C8B4F2D3-5A6E-4F7B-8D9C-3E2A1B4D6E88}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=GribouilleGED_{#AppVersion}_setup
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64
MinVersion=6.2
PrivilegesRequired=admin
WizardStyle=modern
SetupIconFile=..\..\packaging\windows\gribouilleged.ico
UninstallDisplayName={#AppName}

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Raccourcis :"

[Files]
Source: "..\..\dist\GribouilleGED\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Classeur"; Filename: "{app}\{#AppExe}"
Name: "{group}\Désinstaller Classeur"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Classeur"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Lancer GribouilleGED maintenant"; Flags: nowait postinstall skipifsilent

[Messages]
french.FinishedHeadingLabel=Installation terminée
french.FinishedLabel=Pour activer la recherche dans les images et scans (OCR), installez aussi Tesseract : ouvrez PowerShell en administrateur et tapez : winget install --id UB-Mannheim.TesseractOCR -e ; puis ajoutez la langue française : winget install --id Tesseract-OCR.Tesseract-OCR.langpack.fra -e
