# IF-9 Programm ↔ ERP (CSV) – Version 1.0

- Anzeigename über Einstellung `erp_name` (z. B. PPEASE), Texte über `erp.t()`; interne Namen `ppease_*`.
- Eingehend: Materialpreise/Käufe (`erp_preise.py`, Tabelle `erp_kaeufe`), Materialstamm (`material_import.py`),
  EK-CSV über die gemeinsame Importbasis (`csv_import.py`, `ek_import_assistent.py`).
- Ausgehend: Angebotskopf/-positionen als CSV (`export.py`), Anlage im ERP (`erp_anlegen.py`), ERP-Ablage.
- Regeln: festgeschriebene Angebote ändern sich durch Preisimporte nicht; vor einer Übernahme Sicherung.
