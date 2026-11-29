@echo off
setlocal
rem Befehle des Rohrlaser-Servers (IT-Handbuch Kapitel 5), z. B.:  Server status --ordner D:\RohrlaserServer
rem Die Ausgabe steht zusaetzlich in %TEMP%\Rohrlaser-Server-Befehl.txt; bei einem Fehler wird sie hier gezeigt.
set "RL_BEFEHL_PROTOKOLL=%TEMP%\Rohrlaser-Server-Befehl.txt"
start "" /wait /b "%~dp0Rohrlaser-Angebotskalkulation.exe" --server %*
set RL_CODE=%ERRORLEVEL%
if not "%RL_CODE%"=="0" if exist "%RL_BEFEHL_PROTOKOLL%" (
  echo.
  echo --- Ausgabe des Befehls ^(%RL_BEFEHL_PROTOKOLL%^), Rueckgabewert %RL_CODE% ---
  type "%RL_BEFEHL_PROTOKOLL%"
)
exit /b %RL_CODE%
