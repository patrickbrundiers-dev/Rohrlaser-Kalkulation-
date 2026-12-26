# IF-8 Programm ↔ klassisches Outlook – Version 1.0

- Technik: PowerShell → COM (`Outlook.Application`) auf dem Arbeitsplatz, ohne Azure/Graph (Patrick ist kein M365-Admin).
- Anfragen (`outlook_anfragen.py`): nur ein abrufender Rechner (Abruf-Marke mit Lease), Mails aus „Anfragen“ als `.msg`
  sichern → Akte (Doppel-Schutz über Internet-Nachrichten-ID), Ordner Neu / In Bearbeitung / Erledigt in beide
  Richtungen, Kategorie = Mitarbeiter. Es wird nie etwas gelöscht oder gesendet.
- Materialanfragen und Angebot per Mail (`materialanfrage*.py`, `angebot_mail.py`): Entwurf in Outlook öffnen.
- Das neue Outlook hat keine COM-Schnittstelle; ein Graph-Weg bleibt Option, wenn ein M365-Admin-Zugang kommt.
