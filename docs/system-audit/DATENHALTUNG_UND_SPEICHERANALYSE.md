# Datenhaltung, Angebotsablage und Sicherungen – Speicheranalyse (Phase A)

Auftrag: „Datenhaltung, Angebotsablage und Sicherungssystem grundlegend optimieren“ (Patrick, 14.12.2026), hier nur
**Phase A (Audit, nur lesend)**. Es wurde nichts am Programm, an Daten, Sicherungen oder Speicherpfaden geändert.

| | |
|---|---|
| Stand | `main` f8d4df0 (Merge #907, 14.12.2026), Programm 0.9.720, Schema 114 |
| Zweig | `claude/project-thread-1lltts`, Arbeitsbaum sauber vor dieser Analyse |
| Geprüft | gesamter Code-Pfad Datenhaltung/Ablage/Sicherung in `programm/rohrlaser` (Fundstellen unten) |
| Neu | `werkzeuge/speicheranalyse.py` (nur lesend), `tests/test_speicheranalyse.py`, dieser Bericht |

## 1. Kurzfassung

1. **Echte Messwerte fehlen noch.** In der Entwicklungsumgebung gibt es keine echten Angebote, Sicherungen oder
   Ablagen. Deshalb stehen hier **keine erfundenen Größen**. Die Ursachen der rund 4 GB sind aus dem Code als
   **Kopierfaktoren** belegt (wie oft dieselben Daten liegen); die Größen liefert das neue Werkzeug auf Patricks PC
   (Abschnitt 6, ein Befehl).
2. **Hauptverdacht 1 – Datenbank-Sicherungen (DH-01, DH-02):** Jede Sicherung ist eine volle Kopie der Datenbank,
   und zwar **zweimal in verschiedenen Formaten** (SQLite-Datei + PostgreSQL-Abbild). Bei der Vorgabe „gestaffelt“
   bleiben im Datenordner dauerhaft rund **22 laufende Sicherungen** (Simulation der Regel, 2 Sicherungen je
   Arbeitstag: Start + Beenden) und zusätzlich **bis zu 10 je Art geschützter Sicherungen** (rund 20 Arten:
   `vor_Schema`, `vor_einstellungen`, `vor_Import` …; nur `vor_update` ist auf 3 begrenzt). Mit zweitem
   Sicherungsordner und gemeinsamem Ordner kommt dieselbe Datenbank noch einmal bis zu ~19 bzw. 7 Mal dazu.
   Datenbankgröße × 40 bis 70 Kopien ist der wahrscheinlich größte Posten.
3. **Hauptverdacht 2 – dieselbe Kundendatei bis zu 8-mal (DH-03, DH-04):** Eine STEP aus einer Mail liegt in der
   Anfrage-Akte zweimal (in der Mail und als ausgepackter Anhang), im Angebotsordner zweimal (Mail unter `Anfrage/`
   und STEP unter `STEP/`), im Dokumentenspiegel der Sicherung beider Bereiche noch einmal, im zweiten
   Sicherungsordner noch einmal, dazu 60 Tage lang jede ersetzte Fassung und die Kopie in der ERP-Ablage.
4. **Hauptverdacht 3 – Angebotsakte (DH-05):** Jedes Angebots-PDF nach einer Kalkulationsänderung erneuert die Akte
   automatisch (Einstellung `akte_automatisch`, Vorgabe „ja“): 4 PDFs (Gesamt enthält dieselben Seiten wie Kunde +
   Intern + Technik), Schnittschema, 3D-Bilder und JSON; die alte Fassung wandert nach `Versionen/` und wird **nie**
   gelöscht.
5. **Gut und unverändert lassen:** Speichern kopiert keine Angebotsstände (kein Autosave, keine Vollkopie je
   Änderung; der Verlauf ist feldweise und 365 Tage), Sicherungen werden nach dem Schreiben geprüft, eine
   wöchentliche Probe-Wiederherstellung gibt es schon, Zwischenspeicher sind begrenzt (Angebots-Cache 1 GiB,
   STEP-Cache 500 MB), PostgreSQL-WAL ist im Normalbereich (Standardwerte).
6. **Vorschlag:** zuerst die Messung (Abschnitt 6), danach Phase B mit den Entscheidungen in Abschnitt 8. Die
   risikoarmen Maßnahmen (M1 bis M5) sparen nach dem Code-Befund voraussichtlich den größten Teil, ohne Angebote,
   Kalkulation oder Geometrie anzufassen; die genaue Zahl liefert erst die Messung.

## 2. Landkarte aller Speicherorte

„Daten“ = Datenordner (portabel `Daten` neben dem Programm, installiert `%LOCALAPPDATA%\Rohrlaser
Angebotskalkulation\Daten`, `orte.py`). „Ablage“ = Angebotsordner (Einstellung `ablageordner`, mit gemeinsamem
Ordner `<gemeinsam>\Angebote`, `dokumente_sicherung.ablage`).

| Ort | Inhalt | Rolle | Grenze / Wachstum | Code |
|---|---|---|---|---|
| `Daten\pg\` | eingebettetes PostgreSQL (Hauptdaten je PC) | Datenbank | wächst mit Angeboten | `pg_lokal.py` |
| `Daten\pg\pg_wal\` | Transaktionsprotokoll | Datenbank | PostgreSQL-Standard (min 80 MB, max ~1 GB), nie von Hand löschen | `pg_lokal._konfiguration` |
| `Daten\pg_server.log` | Server-Meldungen, jede Verbindung (`log_connections/disconnections = on`) | Protokoll | **keine Grenze** (nur angehängt) | `pg_lokal.py:36, 340, 373` |
| `Daten\Sicherung\*.db` | volle Datenbank-Kopie als SQLite-Datei | Sicherung | gestaffelt ≈ 22 laufend + bis 10 je geschützter Art | `datenbank.py:4273–4380, 4498` |
| `Daten\Sicherung\*.pgdump` | zweite volle Kopie (pg_dump -Fc -Z 6) zu jeder `.db` | Sicherung | wie oben | `pg_abbild.py` |
| `Daten\Sicherung\Dokumente\aktuell\` | Spiegel der ganzen Ablage | Sicherung | = Größe der Ablage | `dokumente_sicherung.py` |
| `Daten\Sicherung\Dokumente\alt\<Tag>\` | ersetzte/gelöschte Fassungen | Sicherung | 60 Tage | `dokumente_sicherung.ALT_TAGE` |
| `Daten\Sicherung\Anfragen\…` | Spiegel der Anfrage-Akten (aktuell + 60 Tage alt) | Sicherung | = Größe der Akten | `datenbank._sicherung_zusaetze` |
| `Daten\Sicherung\Archiv\` | Sicherung der Archivdateien | Sicherung | je Archivlauf | `archiv.py:204` |
| `<sicherung_ordner2>\` | dieselben Sicherungen beim Beenden + eigener Dokumentenspiegel | Sicherung | eigene Staffel (≈ 17–19) | `datenbank.sicherungen` |
| `<gemeinsam>\Sicherungen\<Kürzel>\` | Sicherung beim Beenden (ohne Dokumente) | Sicherung | 7 | `SICHERUNGEN_GEMEINSAM` |
| `Daten\Rechenmerker\` | Angebots-Cache je Angebot | Zwischenspeicher | 1 GiB, 180 Tage unbenutzt | `dauermerker.py:54–55` |
| `<gemeinsam>\Rechenmerker\` | Kopien der Angebots-Caches je Platz | Zwischenspeicher | nur beim Löschen eines Angebots aufgeräumt | `dauermerker.teilen_*` |
| `Daten\STEP-Cache\` | Messungen und gelesene Körper | Zwischenspeicher | 500 MB (`step_cache_mb`) | `step_messen.cache_begrenzen` |
| `Daten\Austausch_Cache\` | Vorschauen der Austausch-Plattform | Zwischenspeicher | ohne feste Grenze (klein erwartet) | `austausch_seite.py:790, 1111` |
| `Daten\Teilen\` (+ `Konfliktkopien`) | lokaler Spiegel des gemeinsamen Ordners | Abgleich | je Monat eine Datei | `teilen.py` |
| `Daten\Protokoll\` | Programmprotokoll, Tempo | Protokoll | 1 MB × 3, 0,5 MB × 3 | `protokoll.py:65`, `tempo.py:171` |
| `Daten\Archiv\` | archivierte Angebote (eigene Dateien) | Datenbank | je Jahr | `archiv.py` |
| `Daten\Notbetrieb\Spiegel\` | pg_dump der Serverdatenbank (nur Serverbetrieb) | Sicherung | 2 | `notbetrieb.SPIEGEL_BEHALTEN` |
| `Daten\Notbetrieb\Erledigt\` | ganze Notbetriebs-Datenbanken nach Rückübertragung | Sicherung | **nie gelöscht** | `notbetrieb.py:26, 758` |
| Ablage `<Nr> <Kunde>\` | PDFs, CSV, Mails, Messungen | abgeleitet | je Angebot | `angebotsordner.py` |
| Ablage `…\STEP\` | Kopie der STEP-Dateien | Original | je Import (`step_kopieren`) | `angebotsordner.step_kopieren` |
| Ablage `…\Anfrage\` | Mail und Formulare der Anfrage | Original | je Anfrage | `anfragen.verschieben` |
| Ablage `…\Angebotsakte\PDF\Versionen\` | alle früheren Akte-PDFs | abgeleitet | **nie gelöscht** | `akte_ablage.py` |
| Ablage `…\Fassung n\` | eigener Ordner je Fassung | abgeleitet | je Fassung | `angebotsordner.py` |
| `<gemeinsam>\Anfragen_Akten\…\Dateien\` | Mails + Eingangsdateien | Original | „nie gelöscht“ | `anfragen_akten.py:1–30` |
| `…\Dateien\Anhaenge\` | aus den Mails ausgepackte Anhänge | abgeleitet (Inhalt steckt in der Mail) | je Mail | `anfragen_akten.anhaenge_auspacken` |
| `<gemeinsam>\Austausch\` mit `_Versionen`, `_Papierkorb` | Plattform-Dateien | Original/Sicherung | Papierkorb 30 Tage, Hinweis ab 1 GB Versionen | `austausch_dateien.py` |
| ERP-Ablage `<Nr>\<Kategorie>\` + `_Versionen` | Kopien ausgewählter Dokumente | abgeleitet | Versionen **nie gelöscht** | `ppease_ablage.py` |
| Programm `_vorige\`, `_update\` | vorige Version (1 Stand), Update-Reste | Programm | 1 Stand | `update.py:1170, 1236` |
| Server `Sicherung\*.pgdump` | Serversicherung + Dokumentenspiegel | Sicherung | 14 Tage + 8 Wochen + 12 Monate | `server_sicherung.py:51–58` |

## 3. Befunde aus dem Code

Jeder Befund ist am aktuellen Code geprüft. „Faktor“ = wie oft dieselben Bytes liegen. Größen fehlen absichtlich
(Abschnitt 6).

### DH-01 Jede Sicherung ist zwei volle Datenbank-Kopien (hoch)
`Datenbank.sicherung` (`datenbank.py:4273`) schreibt die Datenbank als SQLite-Datei (`db_verbindung.backup` →
`db_kopie.pg_nach_sqlite`) und legt mit `pg_abbild.erstellen` zusätzlich ein `.pgdump` daneben. Beide sind
vollständig. Die SQLite-Datei ist ungepackt (nur `angebote.ergebnis` ist zlib-gepackt), das Abbild mit Stufe 6
gepackt. Der Grund für beide war ein Weg zurück ohne PostgreSQL; zurückgeholt wird aber ohnehin über SQLite
(`wiederherstellen` wandelt ein `.pgdump` erst in SQLite um).

### DH-02 Viele Sicherungen, bis zu drei Orte (hoch)
- Laufend, gestaffelt (`STAFFEL = 7 Tage, 4 Wochen, 12 Monate`): Simulation der Regel `_gestaffelt_weg` über 400
  Tage ergibt **22 Sicherungen im Dauerzustand** (höchstens 24) bei 2 Sicherungen je Arbeitstag (Tagessicherung beim
  Start `sicherung_heute` + Sicherung beim Beenden `…_beenden.db`), 17 bei einer je Tag.
- Geschützt (`vor_…`): `GESCHUETZT_BEHALTEN = 10` **je Art**, nur `vor_update` = 3. Im Code gibt es rund 20 Arten
  (`vor_Schema_<N>`, `vor_einstellungen`, `vor_Import`, `vor_Kundenimport`, `vor_Materialimport`, `vor_Preisliste`,
  `vor_Archiv`, `vor_Wiederherstellung` …). Bei häufigen Updates mit Schema-Hebung (Schema 67 → 114 seit Ende
  Oktober) füllt sich allein `vor_Schema` auf 10.
- Die Einstellung „Sicherungen behalten“ (`sicherungen_behalten`, Supportpaket 09.12.) begrenzt auf N laufende und
  N je geschützter Art (`min(je_art, fest)`), nicht N insgesamt. Mit 3 bleiben also 3 + 3 × (Anzahl Arten).
- Zweiter Sicherungsordner (`sicherung_ordner2`): beim Beenden dieselbe Sicherung samt **eigenem Dokumentenspiegel**
  mit eigener Staffel. Auf Patricks Laptop lag er laut Supportpaket 09.12. auf demselben Laufwerk C: – dann schützt
  er nicht vor einem Plattenschaden und verdoppelt nur den Platz.
- Gemeinsamer Ordner (`teilen_sicherung`): noch einmal 7 Sicherungen je Platz (ohne Dokumente).
- Formel für den Datenordner: **Sicherung ≈ (22 + geschützte) × (SQLite + .pgdump)**. Mit zweitem Ordner und
  gemeinsamem Ordner zusätzlich ≈ 19 × beides bzw. 7 × beides.

### DH-03 Dokumentenspiegel verdoppelt Ablage und Anfrage-Akten (mittel)
`dokumente_sicherung.spiegeln` ist sauber gebaut (nur Geändertes, atomar über `.neu`, nie löschend in der Ablage).
Er legt aber eine **vollständige Kopie** der Ablage und der Anfrage-Akten in den Sicherungsordner, also auf dasselbe
Laufwerk wie die Daten, und je geänderter Datei 60 Tage lang jede alte Fassung. Mit zweitem Sicherungsordner gibt es
den Spiegel ein zweites Mal. Faktor für Ablage und Akten: 2 (ohne zweiten Ordner) bis 3, plus Änderungen.

### DH-04 Dieselbe Kundendatei bis zu 8-mal (hoch)
Weg einer STEP aus einer Anfrage-Mail (Code: `anfragen_akten.anhaenge_auspacken` Zeile 675, `arbeitskopie` 2531,
`anfragen.verschieben` 572, `angebot_fenster._step_kopieren` 12467):
1. Akte `Dateien\Mail.msg` (Mail mit allen Anhängen) – Original.
2. Akte `Dateien\Anhaenge\teil.stp` – derselbe Inhalt ausgepackt „zum Ansehen“.
3. Angebotsordner `Anfrage\Mail.msg` – die Mail noch einmal (Kalkulieren kopiert sie in `_arbeit_…` und verschiebt
   sie dann).
4. Angebotsordner `STEP\teil.stp` – die STEP noch einmal (beim Import ohne Anfrage zusätzlich, wenn
   `step_kopieren` = ja).
5. + 6. Dokumentenspiegel von Akte und Angebotsordner (DH-03).
7. + 8. zweiter Sicherungsordner (DH-02).
Dazu ersetzte Fassungen 60 Tage und die Kopie in der ERP-Ablage (`ppease_ablage`, Vorgabe Kopieren; Verschieben gibt
es nur von Hand). Das Werkzeug zeigt genau diese Ketten als „Duplikat-Muster“ (gleiche SHA-256, Bereiche je Kopie).

### DH-05 Angebotsakte wächst mit jedem Angebots-PDF (hoch)
`angebot_ausgabe.py:295` ruft nach jedem Angebots-PDF `akte_automatisch` auf; hat sich die Kalkulation seit der
letzten Akte geändert, entsteht eine neue Version (`akte_ausgabe.akte_erzeugen`): `Gesamt.pdf` und getrennt
`Kunde.pdf`, `Intern.pdf`, `Technik.pdf` (Gesamt enthält deren Seiten, also Inhalt doppelt), Schnittschema-PDF,
3D-Bilder (PNG 512 × 352) und `kalkulation_V<n>.json`. Die vorige Fassung wandert nach `PDF\Versionen\` und wird nie
gelöscht (`akte_ablage.py:1–12`). Jede Version geht außerdem in den Dokumentenspiegel (DH-03).

### DH-06 Unbegrenzte Ordner ohne Aufräumregel (mittel)
- Angebotsakte `Versionen` (DH-05), ERP-Ablage `_Versionen` („nie gelöscht“), Austausch `_Versionen` (nur Hinweis
  ab 1 GB).
- `Notbetrieb\Erledigt\<Zeit>` (nur Serverbetrieb): jede erledigte Notbetriebs-Datenbank bleibt als ganzer
  PostgreSQL-Ordner.
- `pg_server.log`: `pg_ctl -l` hängt an, mit `log_connections` und `log_disconnections` = on auch am Einzelplatz;
  keine Rotation (der zentrale Server hat dagegen Tagesdateien mit Überschreiben, `server_dienst.py:539`).
- Geteilte Angebots-Cache-Kopien im gemeinsamen Ordner: je Angebot und Platz eine Datei, aufgeräumt nur, wenn das
  Angebot gelöscht wird (`dauermerker.teilen_aufraeumen`), keine Größengrenze.

### DH-07 Zwischenspeicher: begrenzt, aber Dateien schrumpfen nicht (gering)
Angebots-Cache: 1 GiB gesamt, 180 Tage, veraltete Einträge werden mit `DELETE` entfernt – ohne `VACUUM` bleibt die
SQLite-Datei gleich groß (die Grenze zählt die Dateigröße, wirkt also trotzdem). STEP-Cache: 500 MB, wird nach jeder
Messung begrenzt. Beides ist jederzeit neu rechenbar und damit risikolos.

### DH-08 Datenbank selbst (offen bis zur Messung)
Große Spalten: `angebote.ergebnis` (Schnittplan, zlib), `netze.daten` (3D-Netz je Position), `step_protokoll`,
JSON-Felder der Positionen. Eine Prüfung mit **Testdaten** (28.10.2026) ergab rund 0,2 MB je Angebot; echte Werte
liefert das Werkzeug aus der neuesten Sicherungskopie (Tabellen und Bytes je Tabelle). Keine Bilddateien in der
Datenbank gefunden; Dokumente liegen nur im Dateisystem.

### DH-09 Was gut ist und bleiben soll
- **Kein Autosave, keine Vollkopie je Speichern:** Speichern schreibt Zeilen in PostgreSQL; der Verlauf
  (`aenderungsverlauf.py`) ist feldweise und hält 365 Tage. Fassungen sind eigene Angebote.
- Jede Sicherung wird geprüft (Integrität, Anzahl Angebote/Positionen) und bekommt eine Beschreibung (`.json`:
  Version, Schema, Anzahlen, Prüfsumme). Fehlgeschlagene Kopien werden entfernt, eine halbe Tagessicherung blockiert
  den Tag nicht mehr.
- Wöchentliche **Probe-Wiederherstellung** (`pruef_wiederherstellung.py`): SQLite öffnen + Probe-Datenbank in
  PostgreSQL, Zeile für Zeile verglichen.
- Wiederherstellen sichert vorher den jetzigen Stand und holt passende Dokumente zurück, ohne Neueres zu überschreiben
  (`dokumente_sicherung.zurueckholen`).
- Serverbetrieb: Arbeitsplätze sichern nicht selbst (`sicherung_heute`: `self.server` → keine Kopie), der Server
  sichert zentral (`server_sicherung.py`).

### DH-10 Lücken beim Wiederherstellen (mittel)
- Das `.pgdump` wird nur mit `pg_restore --list` geprüft, nicht probeweise eingespielt (die Wochenprobe nimmt die
  SQLite-Datei).
- Datenbank-Sicherung und Dokumentenspiegel sind nur über `<Sicherung>.dokumente.json` verbunden; der Spiegel selbst
  ist kein fester Stand (aktuell + 60 Tage alt). Eine Sicherung älter als 60 Tage hat keine passenden Dokumente mehr.
- Es gibt kein Manifest über alle Orte (Datenordner, zweiter Ordner, gemeinsamer Ordner) und keine Anzeige, welche
  Dateien ein Restore braucht.

## 4. Ursachen der rund 4 GB (Rechenmodell, noch keine Messung)

Gesamtbedarf auf einem Arbeitsplatz mit den Vorgaben, ausgedrückt in den Größen, die das Werkzeug misst:

| Posten | Faktor aus dem Code | Messgröße |
|---|---|---|
| Datenbank selbst | 1 | `pg\` ohne WAL |
| Datenbank-Sicherungen im Datenordner | ≈ (22 + geschützte) × 2 Formate | SQLite-Kopie, `.pgdump` |
| Zweiter Sicherungsordner (falls gesetzt) | ≈ 19 × 2 Formate + Spiegel | wie oben |
| Gemeinsamer Ordner Sicherungen | 7 × 2 Formate | wie oben |
| Ablage (Angebotsordner) | 1 | Ablage |
| davon Kundendateien | 2 (Mail + ausgepackt) | Ablage `STEP\`, `Anfrage\` |
| davon Angebotsakte | 1 + alle Versionen | `Angebotsakte\` |
| Anfrage-Akten | 1 (darin Anhänge doppelt) | Akten |
| Dokumentenspiegel | 1 × (Ablage + Akten) + 60 Tage Änderungen, je Sicherungsordner | Spiegel |
| Zwischenspeicher | ≤ 1 GiB + ≤ 500 MB + geteilte Kopien | Caches |

Erwartung aus dem Code: Die Sicherungen (DH-01/02) und die Mehrfachablage der Kundendateien und Akten (DH-03 bis
DH-05) machen zusammen den größten Teil aus. Welcher Posten führt, hängt von der Datenbankgröße ab und wird erst
durch die Messung sicher.

## 5. Risiken

- Jede Löschregel für Sicherungen, Akte-Versionen oder Spiegel kann Nachweise kosten: nur mit Patricks
  Aufbewahrungsregeln (Abschnitt 8), nie die letzte gültige Sicherung, rotieren erst nach erfolgreicher neuer Sicherung.
- Deduplizieren der Ablage (Referenzen statt Kopien) berührt Anfragen, Angebotsakte, ERP-Ablage und Wiederherstellung:
  nur mit Migration auf einer Testkopie (Phase D/F).
- PostgreSQL-Dateien, WAL und `VACUUM FULL`: nicht anfassen (Leitplanke 6.5).
- Kundendateien gehören nie ins Repository: das Werkzeug schreibt nur auf Patricks PC; `--anonym` für Berichte, die
  geteilt werden.

## 6. Was Patrick messen muss

Das Werkzeug `werkzeuge/speicheranalyse.py` liest nur. Es löscht, verschiebt und ändert nichts, öffnet nur die
Sicherungskopien (nie die laufende Datenbank) im Nur-Lese-Modus, braucht nur Python ab 3.9 ohne Zusatzpakete und
schreibt ausschließlich in einen neuen Ausgabeordner.

1. **Vorbereitung:** Python von python.org installieren, falls `py --version` nichts zeigt. Die Datei
   `werkzeuge/speicheranalyse.py` aus dem Repository speichern (z. B. nach `C:\RLK-Analyse\`).
2. **Programm beenden** (damit keine Sicherung gerade geschrieben wird).
3. Eingabeaufforderung öffnen und ausführen:
   ```
   cd C:\RLK-Analyse
   py speicheranalyse.py --auto --csv
   ```
   `--auto` findet Datenordner, Ablage, zweiten Sicherungsordner, gemeinsamen Ordner und ERP-Ablage selbst. Fehlt
   ein Ort, mit `--daten`, `--ablage`, `--sicherung2`, `--gemeinsam`, `--ppease`, `--programm` angeben. Dauer: einige
   Minuten (alle Dateien ab 64 KiB, deren Größe mehrfach vorkommt, werden per SHA-256 verglichen).
4. **Ergebnis hochladen:** den Ordner `speicheranalyse_<Zeit>` (`bericht.md`, `ergebnis.json`, ggf. `dateien.csv`)
   hier in den Thread. Mit `--anonym` stehen keine Kunden-, Datei- und Ordnernamen darin.
5. **Wachstum (zweiter Lauf):** nach einem normalen Arbeitstag denselben Befehl noch einmal, dann
   `py speicheranalyse.py --vergleich speicheranalyse_<alt>\ergebnis.json speicheranalyse_<neu>\ergebnis.json`.
   Zeigt das Wachstum je Bereich (neue Angebote, Speichern, Sicherungen).
6. **Serverbetrieb (falls im Einsatz):** am Server `py speicheranalyse.py --daten <Datenordner des Servers>
   --ordner Ablage=<Ablage am Server>`.

Damit sind abgedeckt: Speicherinventar je Bereich (Bytes, MiB, GiB), Rolle (Original, abgeleitet, Sicherung,
Zwischenspeicher, Protokoll …), Dateitypen, größte 100 Dateien, größte 30 Angebotsordner, Mittel/Median/90.
Perzentil/Maximum je Angebot, je Angebot Original/abgeleitet/PDF-Versionen/STEP/Mails/Spiegel, exakte Duplikate mit
Muster, Namensvarianten (nur Hinweis), Sicherungen nach Art/Alter/Größe/Schema, Tabellengrößen der Datenbank,
`pg_wal` getrennt, freier Platz je Laufwerk und die maßgeblichen Einstellungen.

Nicht im Werkzeug, aber für Phase B nötig:
- **Restore-Dauer:** einmal „Sicherung wiederherstellen …“ probeweise auf einem Testplatz oder die letzte
  Wochenprobe (`Daten\Sicherung\pruef_wiederherstellung.json`) mitschicken.
- **Größe einer neuen Sicherung:** Werkzeug vor und nach „Jetzt sichern“ laufen lassen und vergleichen.

Ohne Python als Notbehelf (nur Ordnergrößen) in PowerShell:
```
Get-ChildItem "$env:LOCALAPPDATA\Rohrlaser Angebotskalkulation\Daten" -Directory | ForEach-Object {
  "{0,10:N0} MB  {1}" -f ((Get-ChildItem $_.FullName -Recurse -File -Force | Measure-Object Length -Sum).Sum/1MB), $_.Name }
```

## 7. Priorisierter Maßnahmenplan (zur Freigabe)

Reihenfolge nach Nutzen je Risiko. Nichts davon ist umgesetzt. Einsparung als Anteil der jeweiligen Messgröße;
Zahlen in GiB folgen nach der Messung.

| Nr. | Maßnahme | Phase | Einsparung | Risiko | Aufwand | Rückweg |
|---|---|---|---|---|---|---|
| M1 | **Speicherübersicht im Programm** (Hauptadmin → Speicher): das Werkzeug als Anzeige, ohne Löschknopf; Ordner öffnen, Kandidaten mit Grund anzeigen | C | – (Grundlage) | sehr gering | klein | Revert |
| M2 | **Sicherung nur in einem Vollformat je laufender Sicherung:** SQLite-Kopie gepackt (ZIP) oder nur `.pgdump` für ältere laufende; die jüngste behält beide Formate | C | bis ~50 % der Sicherungsgröße | gering (Restore-Weg bleibt, Probe-Wiederherstellung prüft) | mittel | Schalter, alte Sicherungen bleiben lesbar |
| M3 | **Aufbewahrungsregel neu** (Vorschlag, Patrick legt Zahlen fest): laufend 7 Tage + 4 Wochen + 6 Monate; geschützte Arten **zusammen** höchstens 10 statt 10 je Art, `vor_update` 2; „Sicherungen behalten“ = Gesamtzahl; nie die letzte gültige, rotieren erst nach geprüfter neuer Sicherung | C | grob halbe Anzahl Kopien | gering bis mittel (Nachweise) | klein | Einstellung zurück, nichts sofort gelöscht (Vorschau) |
| M4 | **Zweiter Sicherungsordner auf demselben Laufwerk erkennen und warnen**; dort keinen zweiten Dokumentenspiegel, nur Datenbank | C | 1 × Spiegel + ~19 Kopien | gering | klein | Einstellung |
| M5 | **pg_server.log begrenzen** (beim Start ab z. B. 10 MB umbenennen, eine alte behalten) und `log_connections` nur im Serverbetrieb | C | Größe der Logdatei | sehr gering | klein | Revert |
| M6 | **Angebotsakte:** Teil-PDFs nicht zusätzlich zum Gesamt-PDF ablegen (oder umgekehrt) und unversendete Zwischenfassungen nach Regel zusammenfassen; versendete Fassungen bleiben immer | C | ~50 % je Akte-Version + Versionen | mittel (Ablauf Angebotsakte) | mittel | Einstellung |
| M7 | **Anfrage-Akte:** Anhänge nicht dauerhaft doppelt auspacken (bei Bedarf aus der Mail in den Zwischenspeicher) oder die Mail im Angebotsordner durch einen Verweis auf die Akte ersetzen | C/D | 1 × Anhänge je Anfrage | mittel (Vorschau, Suche, Kalkulieren) | mittel | Schalter |
| M8 | **Zwischenspeicher:** VACUUM beim Aufräumen des Angebots-Caches, Grenze für geteilte Cache-Kopien, Grenze für `Austausch_Cache` | C | klein bis mittel | sehr gering (neu rechenbar) | klein | Revert |
| M9 | **Dokumentenspiegel und Ablage dedupliziert** (SHA-256-Objektablage mit Referenzen, atomar, Referenzzählung, Integritätsprüfung) | D | Mehrfachkopien DH-03/04 | hoch | groß | Migration mit Rückweg, Testkopie |
| M10 | **Wiederherstellungspunkt mit Manifest** (Datenbank + Dokumentenliste + Prüfsummen, alle Orte), Restore-Anzeige „was wird gebraucht“, Probe auch für `.pgdump` | E | – (Sicherheit) | mittel | groß | neues Format neben dem alten |
| M11 | Aufräumregeln für `Notbetrieb\Erledigt`, ERP-/Austausch-`_Versionen` (nur anzeigen + von Hand mit Vorschau) | C | je nach Messung | gering | klein | – |

Vorschlag für den Ablauf nach der Messung: Phase B legt die Zahlen und Regeln fest (Abschnitt 8), Phase C setzt M1
bis M5 und M8 je als eigenen PR um (jeweils mit Messung vorher/nachher durch das Werkzeug), M6/M7 nach Patricks
Entscheidung, M9/M10 als eigene Freigaben (Phase D/E), Migration nur auf einer Testkopie zuerst (Phase F).

## 8. Entscheidungen für Phase B (Patrick)

1. Wie viele Sicherungen sollen bleiben (laufend täglich/wöchentlich/monatlich, vor Updates, vor Importen)? Soll
   „Sicherungen behalten“ die Gesamtzahl sein?
2. Reicht ein Vollformat je älterer Sicherung (M2)?
3. Wo soll der zweite Sicherungsordner liegen (anderes Laufwerk, NAS, USB)? Ohne anderes Laufwerk: abschalten?
4. Angebotsakte: welche Fassungen müssen bleiben (nur versendete? alle?) und welche PDFs werden gebraucht (Gesamt
   oder Teil-PDFs)?
5. Wie lange sollen ersetzte Dokumente im Spiegel bleiben (heute 60 Tage)?
6. Kundendateien: Anhänge in der Akte doppelt behalten oder nur in der Mail (M7)?

## 9. Prüfung dieses Beitrags

- `python tests/test_speicheranalyse.py`: 8 Prüfungen bestanden (nur lesend inkl. SHA-256-Vergleich aller Dateien
  vorher/nachher und keine `-wal/-shm`, Orte aus `zuletzt_benutzt.json` und Einstellungen der Sicherungskopie, 29
  Bereiche, jede Datei genau einmal, je Angebot, Duplikat-Muster, Sicherungen nach Art, anonymer Bericht ohne Namen
  und Pfade, Vergleich zweier Läufe); läuft mit Python 3.11 und 3.13, Syntax geprüft für 3.9.
- `ruff check werkzeuge tests`: ohne Befund.
- Keine Programmänderung, daher keine neue Version und keine Anleitungsänderung.

## 10. Phase B: Plan mit Empfehlungen (14.12.2026, zur Entscheidung)

Patrick hat am 14.12. „Weiter“ geschrieben. Umgesetzt sind seitdem nur Schritte, die nichts löschen (Phase C, 0.9.722):
M1 Speicherübersicht im Programm (Hauptadmin → „Speicher und Sicherungen …“, nur lesend, Bericht speichern), M4
Hinweis bei zweitem Sicherungsordner auf demselben Laufwerk bzw. fast voller Platte, M5 `pg_server.log` beim Start
ab 10 MB neu (eine alte Datei bleibt), M8 Rechenmerker-Dateien schrumpfen nach dem Aufräumen (VACUUM). Alles, was
Aufbewahrung ändert oder Dateien entfernt, wartet auf Patricks Entscheidung zu den Fragen aus Abschnitt 8:

| Frage | Empfehlung | Begründung | Wirkung (geschätzt, Messung offen) |
|---|---|---|---|
| 1 Sicherungen | Gestaffelt bleibt (7 Tage, 4 Wochen, 12 Monate). Geschützte Arten „vor …“ **zusammen** höchstens 10 statt 10 **je** Art; „vor Update“ bleibt 3. „Sicherungen behalten“ = Zahl laufender Sicherungen (wie heute). | Ein Jahr Rückweg bleibt; heute können bis ~200 geschützte Kopien zusammenkommen. | bis ~170 Kopien weniger je Ordner |
| 2 Vollformate (M2) | Sicherungen der letzten 7 Tage behalten SQLite-Kopie **und** `.pgdump`; ältere nur `.pgdump` (PostgreSQL ist die produktive Datenbank, `wiederherstellen` liest `.pgdump`). Vorher Probe-Wiederherstellung aus `.pgdump` automatisch prüfen. | Zwei Vollformate je alter Sicherung sind doppelt; Rückweg bleibt. | Sicherungsordner etwa −40 % |
| 3 Zweiter Ordner | Nicht abschalten. Hinweis (gebaut) zeigt dasselbe Laufwerk an; Ziel NAS oder USB-Platte. | Abschalten wäre Datenverlust-Risiko bei Plattendefekt. | – |
| 4 Angebotsakte (M6) | Alle **versendeten** Fassungen bleiben vollständig. Von nicht versendeten Zwischenständen je Angebot die letzten 3. Die Akte wird nur noch neu geschrieben, wenn sich der Inhalt geändert hat (Prüfsumme). | Rechtlich relevant ist, was beim Kunden ist; Zwischenstände sind reproduzierbar. | stärkster Hebel je Angebot |
| 5 Spiegel | Ersetzte Dokumente 30 statt 60 Tage im Spiegel `alt/`. | Tägliche Sicherung + zweiter Ordner decken den Rest ab. | Spiegel `alt/` etwa −50 % |
| 6 Anhänge (M7) | Erst nach Patricks Messung entscheiden. Vorschlag: Mail bleibt Original, ausgepackte Anhänge bleiben; Kopie in den Angebotsordner nur noch, wenn sie dort fehlt (gleiche Prüfsumme = keine zweite Kopie). | Größe der Doppelungen ist ohne Messung unbekannt. | offen |

Reihenfolge nach Freigabe (jeweils eigener PR, Vorschau „was würde entfernt“ und Bestätigung, nichts ohne Rückweg):
B1 Sicherungen (Fragen 1+2, mit automatischer Probe aus `.pgdump`), B2 Angebotsakte (Frage 4), B3 Spiegel (Frage 5),
B4 Anhänge/Doppelungen (Frage 6, M7/M9) erst nach Messung, B5 Manifest/Wiederherstellung und Aufräumregeln
für `Erledigt` und `_Versionen` (M10/M11). Jeder Schritt zeigt in „Speicher und Sicherungen …“ vorher, was er
entfernen würde; erst die Bestätigung führt ihn aus.

## 11. Phase B umgesetzt (15.12.2026, 0.9.723)

Patrick, 15.12. (Projekt-Chat): „Speichernutzung reduzieren, doppelte Absicherungen und Datenspeicherungen sind
unzulässig. Angebotsdaten nach 30 Tagen entfernen wenn welche vorhanden sind.“ Auf Rückfrage: „Nur Kopien und
Zwischenstände“ und „Nur zweiter Ordner, wenn andere Platte“. Das ersetzt die Empfehlungen aus Abschnitt 10.

| Regel | Umsetzung | Was bleibt immer |
|---|---|---|
| Ein Sicherungsformat | Arbeitsplatz-Sicherung = geprüfte SQLite-Datendatei (`.db` + `.json`); kein `.pgdump` mehr. Alte `.pgdump` neben einer geprüften `.db` entfernt `_abbilder_doppelt_weg` beim nächsten Sichern. Behalten wurde die `.db`, weil Prüfung, Probe-Wiederherstellung (auch nach PostgreSQL über `sqlite_nach_pg`), Aufbewahrung und Sicherungsdialog darauf bauen. | Ein `.pgdump` ohne `.db` bzw. neben einer ungeprüften `.db`; Server-Sicherungen (unverändert `.pgdump`). |
| Zweite Kopie nur auf anderer Platte | `Datenbank.sicherungen` beschreibt `sicherung_ordner2` und `Sicherungen/<Kürzel>` im gemeinsamen Ordner nur, wenn `andere_platte` (Laufwerk ≠ Datenordner). Übergangen = einmal je Lauf Protokoll + Hinweis im Speicherfenster. | Sicherung im Datenordner. |
| Doppelte Dateien | „Doppelte Dateien zusammenlegen …“ (Vorschau, dann Bestätigung): inhaltsgleiche Dateien in Ablage und Anfrage-Akten werden Hardlinks auf die älteste Datei; neue Arbeitskopien der Anfrage-Akte gleich als Verweis. Speicheranalyse zählt Verweise einmal. | Sicherungen, Spiegel, Notbetrieb, PG-Daten, Cache werden nie verknüpft. |
| 30 Tage: Angebotsakte | `aufbewahrung.py`, einmal am Tag im Hintergrund: `PDF/Versionen` (Gesamt/Intern/Technik) und alte Schnittschemata > 30 Tage, nur wenn die aktuelle Datei derselben Art da ist (vor dem Löschen erneut geprüft). | Kunden-Fassungen (können versendet sein), aktuelle Dateien, `Kalkulationsdaten`, PPEASE-Ablage. |
| 30 Tage: Austausch | `_Versionen` in gemeinsamen Dateien, eigenem Ordner, Anfragen, Angebotsablage > 30 Tage, nur mit Original. | PPEASE-Bereich. |
| 30 Tage: Spiegel | `Dokumente\alt\<Tag>`: Stände > 30 Tage weg, wenn die Datei in der Ablage noch da ist. | Stände gelöschter Dateien (einzige Kopie) bis 60 Tage. |
| 30 Tage: Angebots-Cache | `dauermerker.UNBENUTZT_TAGE` 180 → 30. | Rechnet beim nächsten Öffnen neu, Ergebnis gleich. |

Nicht geändert: Angebote in der Datenbank, Kalkulation, Preise, Geometrie, Server, Update/Signatur/Lizenz. Offen:
Messung durch Patrick mit „Speicher und Sicherungen …“ nach dem Update (Vorher/Nachher), M7 (Anhänge) nach Messung.
Tests: `tests/test_aufbewahrung.py` (A1–A6), `tests/test_speicher_fenster.py` S7, `tests/test_sicherung_abbild.py`,
`tests/test_programm.py` / `tests/test_teilen_ordner.py` (zweiter Ordner).
