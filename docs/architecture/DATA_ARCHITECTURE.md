# Datenarchitektur (M0, Schritt 4)

## 1. Ist (frische Datenbank, Schema 116) [M0]

| Kennzahl | Wert |
|---|---|
| Tabellen | 122 (Schema `public`) |
| Indizes | 294 |
| Trigger | 737 (Änderungsmerker für Abgleich, Verlauf, Rechte am Server) |
| Fremdschlüssel | 6 (bewusst: Zeilen werden über `uid` und Text-Schlüssel zwischen PCs zusammengeführt) |
| bytea-Spalten | `netze.daten`, `angebote.ergebnis`, `angebote_papierkorb.daten` |

Tabellengruppen (Auszug): Angebote (`angebote`, `positionen`, `staffeln`, `staffel_stufen`, `angebot_aenderungen`,
`angebote_papierkorb`, `netze`, `step_protokoll`), Aufträge (`auftrag_*`, `rahmen_*`), Fertigung/Lager
(`rueckmeldungen`, `reklamationen`, `lager_*`, `materialvorbereitung`), Kunden (`kunden*`, `kundenvorgaben`),
Stammdaten (`profile`, `werkstoffe`, `preise`, `preis_verlauf`, `maschinen`, `schneiddaten`, `stundensaetze`,
`zusatzarbeiten`, `gewinde`, `lieferlaengen`, `oberflaechen`, `qualitaetsstufen`, `schweiss_*`, `blech_*`), Material
(`materialstamm`, `materialgruppen`, `material_*`, `online_*`, `erp_*`), Zukauf (`zukauf_*`), Fracht (`fracht_*`,
`verpackung`), Normteile (`normteil_*`), LST (`lst_*`), Abgleich (`teilen_*`, `zeilen_version`), Zugang (`zg_*`),
KI/Lernen (`ki_*`, `gelernt`, `kennwerte_historie`), Austausch (`austausch_*`), Sonstiges (`einstellungen`, `automatik`,
`schema_stand`, `stammdaten_stand`). Im Serverbetrieb zusätzlich `server_*` (Info, Nummern, Aufträge, Vorgänge,
Protokolle). Auslastung: eigener Speicher (SQLite Standard, E-14/SYS-019).

Dateien außerhalb der DB: Angebotsablage (STEP, Mail, PDF, Akte mit Versionen), Anfrage-Akten, STEP-Cache 500 MB,
Angebots-Cache 1 GiB, Sicherungen. Messung am PC: 4 GB bei 200 Angeboten, Ursachen als Kopierfaktoren belegt
(`DATENHALTUNG_UND_SPEICHERANALYSE.md`: Sicherungen doppelt, Dateien bis 8-fach, Akte-Versionen nie gelöscht).

## 2. Ziel

| Bereich | Ziel |
|---|---|
| Hauptdaten | eine zentrale PostgreSQL (Serverbetrieb als Standard ab 10 Benutzern) |
| Lokaler Cache | eingebettetes PostgreSQL je Platz als **Teilspiegel** (Stammdaten + eigene/zuletzt genutzte Vorgänge) + Vorgangs-Warteschlange |
| Versionierung | `zeilen_version` in jeder schreibbaren Tabelle; Stammdaten mit Ständen (gültig ab); Angebote nach Festschreiben unveränderlich (neue Fassung statt Änderung) |
| Audit | zentrales Änderungs- und Sicherheitsprotokoll (wer, wann, was, vorher/nachher), nur anhängend |
| Dateien | zentraler Speicher nach SHA-256 (genau eine Kopie je Inhalt), DB hält Verweise + Metadaten; Vorschauen getrennt |
| bytea | `netze.daten`, `angebote.ergebnis` prüfen: Netze sind neu erzeugbar (Cache), Ergebnis klein halten oder als Datei |
| Indizes | D-02 (Angebotsliste zählt über alle Positionen, `LIKE '%…%'`) mit Zählerspalte oder pg_trgm, nach Messung |
| Sicherung | WAL-Archiv + tägliche Vollsicherung mit Rücksicherungsprobe (S1), verschlüsselt auf Zweitziel; lokal nur Warteschlange + Cache-Metadaten |
| Datenwachstum | Kennzahlen (DB-Größe, Dateispeicher, Sicherungen) im Monitoring mit Warnschwellen |

## 3. Betriebsart „lokal + Ordnerabgleich“

Heute gleichwertig zum Serverbetrieb (E-08). Für 10–50 Benutzer ist sie nicht das Ziel (Konflikte feldweise, kein
zentrales Rechtemodell). Empfehlung (Entscheidung D4): **einfrieren** – bleibt lauffähig für Einzelplatz/kleine
Installationen, bekommt nur Fehlerbehebungen; neue Mehrplatzfunktionen nur im Serverbetrieb. Ein Umstieg
lokal → Server existiert schon (`server_uebernahme`, mit Zeilenvergleich und Rücknahme).
