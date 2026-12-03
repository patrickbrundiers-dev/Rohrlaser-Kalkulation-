; Server-Setup (Inno Setup 6) für den zentralen Rohrlaser-Server (Patrick 27.11.2026): dieselben Programmdateien wie
; das ZIP, installiert für alle Benutzer mit Administratorrechten nach C:\Program Files\NexTube Server, dazu das
; IT-Handbuch. Am Ende startet der Einrichtungs-Assistent (--server-assistent, server_assistent.py), der Datenbank,
; Firewall, Freigabe, Aufgabenplanung, zweites Sicherungsziel und die erste Sicherung in einem Durchgang einrichtet.
; Eine neue Version installiert über die alte (gleicher Ordner): die geplanten Aufgaben zeigen weiter auf dieselbe
; .exe, Server-Ordner und Daten liegen außerhalb und bleiben unberührt. Vorher stoppt das Setup den Server.
; Aufruf im Build (paket.yml):
;   ISCC.exe /DVersion=0.9.553.123 /DQuelle=dist\Rohrlaser-Angebotskalkulation /DAusgabe=. programm\installer\server.iss

#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef Quelle
  #define Quelle "..\..\dist\Rohrlaser-Angebotskalkulation"
#endif
#ifndef Ausgabe
  #define Ausgabe "..\..\dist"
#endif
#define Name "NexTube Server"
#define Exe "Rohrlaser-Angebotskalkulation.exe"
; Name wie server_dienst.DIENST_NAME (Datenbank als Windows-Dienst, Assistent Schritt „Windows-Dienst“)
#define Dienst "Rohrlaser-Datenbank"

[Setup]
; eigene Kennung: Server und Arbeitsplatz-Installation sind getrennte Einträge unter „Apps“
AppId={{4B7E1C92-3A6D-4F15-8E2B-9D0C5A7F6E21}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppPublisher=Patrick Brundiers
VersionInfoVersion={#Version}
VersionInfoCompany=Patrick Brundiers
VersionInfoProductName={#Name}
VersionInfoDescription={#Name} – Installation
PrivilegesRequired=admin
DefaultDirName={commonpf}\{#Name}
DefaultGroupName={#Name}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Ausgabe}
OutputBaseFilename=NexTube-Server-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Name}
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no
LicenseFile=..\rohrlaser\Lizenzbedingungen.txt
SetupLogging=yes
#ifdef Signieren
SignTool=signieren
#endif

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Files]
; wie das ZIP, ohne Portabel.ini und Daten; IT-Handbuch und Anleitungen liegen schon im Programmordner
; Patrick 02.12.2026: der Server rechnet nie – das Messprogramm STEP-Import (CAD-Kern) kommt nicht auf den Server
Source: "{#Quelle}\*"; DestDir: "{app}"; Excludes: "\Portabel.ini,\Netz-intern.txt,\Daten,\Angebote,\_update,\STEP-Import"; Flags: ignoreversion recursesubdirs createallsubdirs
; Kurzbefehl „Server …“ für die Befehle aus dem IT-Handbuch (statt %RL%)
Source: "Server.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "Server-Assistent.cmd"; DestDir: "{app}"; Flags: ignoreversion

[Tasks]
Name: "desktop"; Description: "Verknüpfung „{#Name} einrichten“ auf dem Desktop"

[Icons]
Name: "{autoprograms}\{#Name} einrichten"; Filename: "{app}\{#Exe}"; Parameters: "--server-assistent"
; Patrick 29.11.2026: Assistent jederzeit starten, ohne das Setup neu zu installieren (eigene Verknüpfung auf dem
; Desktop und Server-Assistent.cmd im Programmordner)
Name: "{autodesktop}\{#Name} einrichten"; Filename: "{app}\{#Exe}"; Parameters: "--server-assistent"; Tasks: desktop
Name: "{autoprograms}\{#Name} – Befehle"; Filename: "{cmd}"; Parameters: "/k ""title {#Name} && echo Befehle: Server --help   Beispiel: Server status --ordner D:\RohrlaserServer"""; WorkingDir: "{app}"
Name: "{autoprograms}\{#Name} – IT-Handbuch"; Filename: "{app}\IT-Handbuch_Server.pdf"
Name: "{autoprograms}\{#Name} – Programm (Lizenz)"; Filename: "{app}\{#Exe}"

[Run]
; Update über eine bestehende Einrichtung: Server wieder starten (gestoppt in PrepareToInstall)
; über die Aufgabenplanung, damit sie wie nach einem Neustart unter dem Dienstkonto laufen
; Windows-Dienst der Datenbank wieder starten, wenn er vor dem Update lief (gestoppt in PrepareToInstall)
Filename: "{sys}\net.exe"; Parameters: "start ""{#Dienst}"""; Check: DienstWarAn; Flags: runhidden waituntilterminated
Filename: "{sys}\schtasks.exe"; Parameters: "/Run /TN ""Rohrlaser-Server starten"""; Check: HatServer; Flags: runhidden waituntilterminated
Filename: "{sys}\schtasks.exe"; Parameters: "/Run /TN ""Rohrlaser-Server Dienst"""; Check: HatServer; Flags: runhidden waituntilterminated
; Einrichtung bis 0.9.612: alte Aufgabe „Rohrlaser-Server Rechner“ startet den Dienst (ohne Rechnen), bis der
; Assistent die Aufgaben neu einrichtet (gibt es sie nicht, schlägt dieser Aufruf still fehl)
Filename: "{sys}\schtasks.exe"; Parameters: "/Run /TN ""Rohrlaser-Server Rechner"""; Check: HatServer; Flags: runhidden waituntilterminated
Filename: "{app}\{#Exe}"; Parameters: "--server-assistent"; Description: "Server jetzt einrichten (Assistent)"; Flags: nowait postinstall skipifsilent; Check: not HatServer
Filename: "{app}\{#Exe}"; Parameters: "--server-assistent"; Description: "Einrichtungs-Assistent öffnen (Server ist schon eingerichtet)"; Flags: nowait postinstall skipifsilent unchecked; Check: HatServer

[Code]
// Der Assistent schreibt Server-Ordner und Port nach Server-Ordner.txt neben die .exe (server_assistent.merken).
// Vor dem Überschreiben wird der Server gestoppt, sonst wären postgres.exe und die DLLs gesperrt; danach startet
// ihn [Run] über die Aufgabenplanung wieder. Die geplanten Aufgaben (Server-Dienst, Sicherung) werden ebenfalls angehalten.
var
  Ordner, Port: String;
  DienstLief: Boolean;

function DienstWarAn(): Boolean;
begin
  Result := DienstLief;
end;

// Echttest 29.11.2026: Der Dienst „Rohrlaser-Datenbank“ hielt pgsql\bin\*.dll offen, das Setup brach mit
// „DeleteFile Code 5, Zugriff verweigert“ ab (ohne Server-Ordner.txt, weil die Einrichtung vorher abgebrochen war).
// Deshalb immer: Dienst anhalten (net stop wartet, bis er steht), dann noch laufende postgres.exe aus DIESEM
// Programmordner beenden (nie ein anderes PostgreSQL auf dem Rechner).
procedure DienstAnhalten();
var
  Code: Integer;
begin
  DienstLief := Exec(ExpandConstant('{sys}\net.exe'), 'stop "{#Dienst}"', '', SW_HIDE, ewWaitUntilTerminated, Code)
                and (Code = 0);
end;

procedure ResteBeenden();
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
       '-NoProfile -NonInteractive -Command "Start-Sleep -Seconds 2; Get-Process postgres,pg_ctl -ErrorAction ' +
       'SilentlyContinue | Where-Object { $_.Path -like ''' + ExpandConstant('{app}') + '\*'' } | ' +
       'Stop-Process -Force -ErrorAction SilentlyContinue"', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function Merker(): Boolean;
var
  Zeilen: TArrayOfString;
begin
  Result := False;
  if LoadStringsFromFile(ExpandConstant('{app}\Server-Ordner.txt'), Zeilen) and (GetArrayLength(Zeilen) >= 2) then
  begin
    Ordner := Trim(Zeilen[0]);
    Port := Trim(Zeilen[1]);
    Result := (Ordner <> '') and (Port <> '');
  end;
end;

function HatServer(): Boolean;
begin
  Result := Ordner <> '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "Rohrlaser-Server Dienst"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "Rohrlaser-Server Rechner"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "Rohrlaser-Server Sicherung"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  DienstAnhalten();
  if Merker() and FileExists(ExpandConstant('{app}\{#Exe}')) then
    Exec(ExpandConstant('{app}\{#Exe}'), '--server stoppen --ordner "' + Ordner + '" --port ' + Port, '', SW_HIDE, ewWaitUntilTerminated, Code);
  ResteBeenden();
end;

// Deinstallation (Paket C 29.11.2026): erst sichern, dann Dienst, Aufgaben, Firewall-Regeln und Freigabe austragen.
// Die Daten (Datenbank, Ablage, Sicherungen) bleiben im Server-Ordner; löschen nur von Hand mit Bestätigung
// (Server deinstallieren --daten-loeschen, IT-Handbuch).
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if (CurUninstallStep = usUninstall) and not Merker() then
  begin
    // Einrichtung nie fertig geworden (kein Server-Ordner.txt): Dienst anhalten und austragen, sonst bleiben die
    // DLLs gesperrt und ein Dienst zeigt ins Leere. Die Daten im Server-Ordner bleiben.
    DienstAnhalten();
    ResteBeenden();
    Exec(ExpandConstant('{sys}\sc.exe'), 'delete "{#Dienst}"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  end;
  if (CurUninstallStep = usUninstall) and Merker() and FileExists(ExpandConstant('{app}\{#Exe}')) then
  begin
    Exec(ExpandConstant('{app}\{#Exe}'), '--server deinstallieren --ordner "' + Ordner + '" --port ' + Port, '', SW_HIDE, ewWaitUntilTerminated, Code);
    if not UninstallSilent() then
      MsgBox('Die Einrichtung des Servers wurde entfernt (Dienst, Aufgaben, Firewall, Freigabe). Die Daten bleiben ' +
             'mit einer frischen Sicherung im Server-Ordner ' + Ordner + '.', mbInformation, MB_OK);
  end;
end;

[InstallDelete]
; Patrick 02.12.2026: Messprogramm einer älteren Server-Installation entfernen (der Server rechnet nie)
Type: filesandordirs; Name: "{app}\STEP-Import"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\STEP-Import"
Type: filesandordirs; Name: "{app}\_update"
Type: files; Name: "{app}\{#Exe}"
Type: files; Name: "{app}\Server-Ordner.txt"
Type: dirifempty; Name: "{app}"
