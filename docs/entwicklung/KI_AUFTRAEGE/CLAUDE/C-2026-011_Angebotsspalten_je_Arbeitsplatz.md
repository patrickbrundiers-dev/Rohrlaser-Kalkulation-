# Entwicklungsauftrag C-2026-011: Individuelle Spaltenanordnung im Angebot – je Arbeitsplatz speichern

| Feld | Inhalt |
|---|---|
| Auftragsnummer | C-2026-011 (von Patrick als „C-2026-008“ geschickt; die Kennung war für die Gesamtprüfung vergeben, C-2026-009/010 ebenfalls) |
| GitHub-Issue | – |
| Analyse / Bericht | [C-2026-011_Angebotsspalten_Arbeitsplatz.md](../../KI_BERICHTE/ANALYSEN/C-2026-011_Angebotsspalten_Arbeitsplatz.md) |
| Erstellt von / am | Patrick (Arbeitsauftrag im Projekt-Thread) / 11.12.2026, übertragen von Claude |
| Verantwortlicher Entwickler | Claude |
| Risikostufe | mittel (Oberfläche Positionsliste, Einstellungen je Arbeitsplatz; keine Rechnung, kein Schema) |
| Freigabestatus | freigegeben von Patrick am 11.12.2026 (Phase 0 zuerst; Phase 1–3 nach eindeutigem Ergebnis von Phase 0 ohne weitere Rückfrage, Projektregel 14.11.; Phase 4 nur als Empfehlung) |

Wortlaut des Auftrags (gekürzt auf die verbindlichen Punkte; vollständig im Projekt-Thread):

- Positionsliste: Spalten per Drag-and-drop verschieben, ein-/ausblenden, Breite ändern; Standardansicht,
  Reihenfolge und Breiten getrennt zurücksetzbar; Design „Klar“, Laptop-tauglich.
- Speicherung automatisch und **strikt je Arbeitsplatz**, auch bei derselben Angebotsdatenbank; nie in Angeboten,
  Positionen oder Snapshots; vorhandene Speicherwege nutzen, keinen neuen Speicherort erfinden.
- Stabile interne Spaltenkennungen statt Titel/Index; alte Titel-Einstellungen nur eindeutig migrieren; unbekannte
  und doppelte Kennungen ignorieren; neue Spalten sinnvoll ergänzen.
- Fachlich nicht verfügbar / automatisch ausgeblendet / vom Benutzer ausgeblendet trennen; Benutzerwahl wird beim
  Neuladen nicht überschrieben.
- Speichern gebündelt; Fehler in der gespeicherten Ansicht dürfen das Öffnen nie verhindern.
- PDF, Export, Berechnung, Angebotsdaten unverändert; keine Netzverbindung.
- Phase 0 Bestandsaufnahme → Phase 1 Positionsliste → Phase 2 Speichern/Wiederherstellen → Phase 3 Komfort →
  Phase 4 weitere Tabellen nur prüfen.
- Testplan: 14 funktionale Tests, Arbeitsplatz A/B mit gemeinsamer Datenbank, Regression und Performance (1, 50,
  200, 1.000 Positionen).
