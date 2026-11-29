@echo off
rem Einrichtungs-Assistent des Rohrlaser-Servers ohne neues Setup starten (Patrick 29.11.2026).
rem Mit Administratorrechten (Rechtsklick -> Als Administrator ausfuehren), wie die Verknuepfung im Startmenue.
start "" "%~dp0Rohrlaser-Angebotskalkulation.exe" --server-assistent %*
