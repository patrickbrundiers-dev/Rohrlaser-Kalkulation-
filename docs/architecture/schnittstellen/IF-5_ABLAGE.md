# IF-5 Programm ↔ Ablage am Server – Version 1.0

- Netzwerkfreigabe am Server-Rechner (`server_betrieb` Serverinfo „ablage“, `--server ablage`), je Platz
  `server_ablage_hier`; Zugriff über `teilen.dateiordner`/`dateiweg`.
- Inhalt: Angebotsordner (STEP, Mail, PDF, Akte mit `Versionen/`), Anfrage-Akten, `_Update` für Server-Updates.
- Schreiben: erst `.neu`, dann umbenennen; Server-Update mit SHA-256-Vergleich.

Geplant (M6): inhaltsadressierter Speicher (SHA-256), Verweise und Metadaten in der Datenbank, Dokumentversionen mit
Bezug auf den Kalkulationsstand, Fristen für Vorschauen und temporäre Dateien.
