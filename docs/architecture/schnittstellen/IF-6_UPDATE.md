# IF-6 Update (`.rlupdate`) – Version 1.0

- Dateiliste `Update.json`: SHA-256 und Größe je Datei, Produkt/Komponente, Ed25519-Signatur (Schlüssel fest im
  Programm, `update_schluessel.py`); Pakete inhaltsadressiert (`update_paket.py`).
- `.rlupdate` = Liste + Signatur + Pakete in einer Datei (`update_verteilen.py`); Quellen nur Dateipfade
  (`update.quelle_pruefen` weist jede URL ab).
- Einspielen nach geordnetem Ende, Journal `_update/journal.json`, Rückweg nach Absturz (`update.nach_absturz`).
- Server: `server_fernupdate` (vom Arbeitsplatz über die Ablage, Auftrag `server_update`) oder `--server update`;
  Pflichtsicherung mit Rücksicherungsprobe vorher.
- Auslastung: eigenes Produkt in derselben Technik (`auslastung_update_paket.py`).

Geplant (M7): zentrales Update-Protokoll, Schema-Verträglichkeit in der Dateiliste (Programm eine Version zurück),
Bereitstellung über den Serverdienst.
