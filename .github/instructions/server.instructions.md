---
applyTo: "programm/rohrlaser/server_*.py,programm/installer/server.iss,anleitung/erzeuge_it_handbuch.py"
---
# Server (Hochrisiko)

- Der Server verwaltet und synchronisiert Daten (PostgreSQL, Ablage, Freigaben). Er **misst keine STEP und
  kalkuliert nicht**; das bleibt am Arbeitsplatz-PC.
- Nur Firmennetz: keine Verbindung ins Internet, keine eigenen Aktionen nach außen (`tests/test_server_netz_aussen.py`).
- TLS mit `verify-full`, Schlüssel nie im Klartext ablegen oder einchecken.
- Jede Änderung an Server-Teilen passt das IT-Handbuch an (`anleitung/erzeuge_it_handbuch.py`) oder begründet mit
  einer Commit-Zeile `IT-Handbuch: unverändert, weil …`.
- Architekturänderungen nur als Konzept mit Patricks Freigabe.
