# BERICHT C-2026-001 Paket 0 + technische Voranalyse: Anfrageverwaltung

| Feld | Inhalt |
|---|---|
| Auftrag | C-2026-001 (Analyse A-2026-001 inkl. Q2, PR #773), Auftrag Patrick im Projekt-Thread 03.12.2026 05:18 UTC |
| Umfang | **nur** Paket 0 (Testbasis) und technische Voranalyse; keine Umsetzung der Pakete 1–5 |
| Bearbeitet von / am | Claude / 03.12.2026 |
| Stand des Codes | `main` = 43670a2 (0.9.618, Schema 109), Branch `claude/project-thread-bbgttu` |
| Produktcode geändert | nein. Neu nur `werkzeuge/testumgebung.sh` (Testumgebung) und dieser Bericht |
| Freigabestatus C-2026-001 | in der Auftragsdatei „offen“. Paket 0 und Analyse laufen auf Patricks ausdrücklichen Auftrag; Paket 1 ff. erst nach Freigabe |

## 1. Zusammenfassung

1. **Testbasis:** Die vier Testfehler aus A-2026-001 sind **reine Umgebungsfehler** und jetzt reproduzierbar nachgestellt:
   ohne `olefile`/`PySide6` scheitern sie genau wie beschrieben, mit vollständiger Umgebung (Python 3.12, feste
   Paketversionen, PostgreSQL 16, libEGL) sind alle vier grün, ebenso **39 von 39** Testdateien im Umfeld Anfragen,
   Outlook, Kunden, Versand, Nachfassen, Aufträge, Notbetrieb. Neu: `werkzeuge/testumgebung.sh` richtet diese Umgebung
   mit einem Befehl ein und prüft sie.
2. **Q2-Installationsliste unvollständig:** Es fehlen `cadquery-ocp` (sonst hängt `test_mail.py` 12 min an einer
   unsichtbaren Meldung, `test_anfrage_import_master.py` bricht ab), `libegl1` und die feste Python-Version 3.12. Q2
   installierte die Pakete ohne Versionsangabe, also nicht reproduzierbar.
3. **Zwei Produktfehler nachgestellt** (beide schon vor diesem Auftrag vorhanden, beide Wiederanlauf-Themen):
   - **F-1 (hoch):** Bricht das Anlegen einer Anfrage-Akte nach dem Doppel-Schlüssel ab (Absturz, Netz-/DB-Fehler),
     bleibt der Schlüssel leer reserviert. **Dieselbe Mail wird danach nie mehr zur Akte**, jeder Wiederanlauf liefert
     still `(None, False)`.
   - **F-2 (mittel, Betriebsart „PostgreSQL je PC + gemeinsamer Ordner“):** Legen zwei Plätze aus demselben Angebot je
     einen Auftrag an, bricht das Einlesen der Kollegen-Ereignisse mit `UniqueViolation` ab. Die Ereignisse sind dann
     gespeichert, die Sicht aber nicht neu aufgebaut; beim nächsten Abgleich gilt nichts mehr als neu. **Der Auftrag des
     Kollegen fehlt auf diesem Platz dauerhaft und ohne Meldung.**
4. **Die Transaktionsstrategie aus PR #773 (A-2026-001 9.1, C-2026-001 Paket 2) trägt nicht:** Ein `pending`-Eintrag,
   der in derselben Transaktion wie das Fachobjekt geschrieben wird, verschwindet bei jedem Rollback mit; nach einem
   Absturz gibt es nie ein `pending` zum Heilen. Zudem lässt sich das Anlegen eines Angebots aus einer Anfrage (STEP-
   Messung, Prüfdialog, Minuten) gar nicht in eine Datenbank-Transaktion fassen. Empfohlen wird stattdessen ein
   **vorab bestätigter Vorgangsschlüssel mit Lease** (Reservierung), **das Fachobjekt trägt den Schlüssel**, ein
   **idempotenter Abschluss** und feste **Wiederanlaufregeln** (Abschnitt 5). Für die Akten-Anlage reicht ein
   **einziger Commit-Punkt** mit Vorbereitungsordner. Beides geht ohne Schemaänderung.
5. **Entscheidungen für Patrick** stehen in Abschnitt 8.

## 2. Testbasis (Paket 0)

### 2.1 Vorgefundene Umgebung (Cloud-Container)

| Punkt | Befund | Workflow `paket.yml` |
|---|---|---|
| Python | System 3.13.18; 3.12.3 vorhanden, aber ohne Pakete | 3.12 (`ubuntu-24.04`, `/usr/bin/python3`) |
| Python-Pakete | `olefile`, `PySide6`, `reportlab`, `psycopg`, `cadquery-ocp` fehlen | `requirements.txt` + `programm/requirements.txt` (feste Versionen) |
| PostgreSQL | 16 unter `/usr/lib/postgresql/16/bin` vorhanden | `postgresql-16` |
| Qt-Systembibliotheken | `libEGL.so.1` fehlt | `libegl1 libxkbcommon0 …` |
| Benutzer | root (`initdb` verweigert root) | Runner-Benutzer |

### 2.2 Reproduzierbare Umgebung

Neu: [`werkzeuge/testumgebung.sh`](../../../../werkzeuge/testumgebung.sh)

```bash
werkzeuge/testumgebung.sh einrichten     # venv /opt/rl-venv mit Python 3.12, alle drei requirements-Dateien (feste Versionen),
                                         # fehlende Systempakete (libegl1, libxkbcommon0, libgl1, libfontconfig1, poppler-utils, postgresql-16)
werkzeuge/testumgebung.sh pruefen        # nur prüfen, was fehlt
werkzeuge/testumgebung.sh alle --nur test_outlook_kein_verlust test_anfragen_sammeln test_kundenerkennung test_nachfassen
werkzeuge/testumgebung.sh test tests/test_nachfassen.py
```

Läuft als root automatisch als `nobody` (`runuser`), immer über `werkzeuge/mit_pg.py` (eigener PostgreSQL-Prüfserver je
Lauf, nie Produktivdaten). Versionen kommen ausschließlich aus den eingecheckten requirements-Dateien, das Skript legt
keine eigenen fest. Nicht enthalten: Tesseract und Xvfb (nur für OCR- bzw. OpenGL-Tests nötig, nicht für diesen Auftrag).
Geprüft: `pruefen` meldet nach dem Einrichten „Testumgebung vollständig.“

### 2.3 Ergebnisse der vier Tests

| Fall | Test | ohne Pakete (System-Python 3.13) | vollständige Umgebung, direkt | vollständige Umgebung, `tests/alle.py` über `mit_pg.py` | Klassifikation |
|---|---|---|---|---|---|
| T1 | `test_outlook_kein_verlust.py` | rot, `:65` K2 (neue Akte statt Mail im Eingang) | grün, 9/9 Fälle K1–K9 | OK 0,4 s | **Umgebungsfehler** (`olefile` fehlt → `.msg` unlesbar) |
| T2 | `test_anfragen_sammeln.py` | rot, `:72` S1 (Anhang aus `.msg` fehlt) | grün, 11/11 Fälle S1–S10 | OK 0,3 s | **Umgebungsfehler** (`olefile`) |
| T3 | `test_kundenerkennung.py` | rot, `:61` `m is not None` | grün, 15/15 Fälle E1–E15 | OK 0,4 s | **Umgebungsfehler** (`olefile`) |
| T4 | `test_nachfassen.py` | rot, `:12` `No module named 'PySide6'`; danach `libEGL.so.1` fehlt | grün, 7/7 Fälle | OK 7,5 s | **Umgebungsfehler** (`PySide6`, `libegl1`) |

Rohausgaben in Anhang A. **Kein Produktfehler, kein Testfehler.** Eine Parseränderung ist nicht begründet.

### 2.4 Umfeld-Regression (Ausgangsstand vor Paket 1)

`tests/alle.py --nur` mit 39 Testdateien: `test_anfrage*`, `test_anfragen*`, `test_outlook*`, `test_kundenerkennung`,
`test_kunden_*`, `test_kundenverwaltung*`, `test_mail*`, `test_mehrere_mails`, `test_nachfassen`, `test_versandstatus_0212`,
`test_angebot_mail`, `test_auftrag*`, `test_cockpit`, `test_notbetrieb`.

| Lauf | Ergebnis |
|---|---|
| 1 (ohne `cadquery-ocp`) | 37 OK, 2 FEHLER: `test_mail.py` (nach 720 s abgebrochen, hing), `test_anfrage_import_master.py` (`No module named 'OCP'`) |
| 2 (die 2 roten, mit `cadquery-ocp`) | 2 OK (`test_mail.py` 14,6 s, `test_anfrage_import_master.py` 9,0 s) |
| Gesamt | **39 von 39 grün** |

Der Hänger in `test_mail.py` Z. 243 ist ein **Umgebungsfehler mit Testschwäche**: Ohne STEP-Messung öffnet
`AngebotSeite.step_messen` (`angebot_fenster.py:11042`) eine modale Meldung „STEP-Import.exe wurde nicht gefunden“,
die unter `QT_QPA_PLATFORM=offscreen` niemand schließt (per `py-spy` belegt). Empfehlung (klein, eigener PR): Tests mit
Fenster sollten bei fehlender Messung mit Fehler enden statt warten. Kein Produktfehler.

Nicht gelaufen: der volle Lauf `tests/alle.py` (nicht verlangt; keine Produktänderung), `ruff` (keine Python-Datei geändert).

## 3. Festgestellte Fehler

| Nr | Art | Schwere | Fundstelle | Nachweis |
|---|---|---|---|---|
| F-1 | Produktfehler | hoch | `anfragen_db.py:230-271`, `anfragen_akten.py:745-780`, `outlook_anfragen.py:741-760` | Probe B (Anhang B), nachgestellt |
| F-2 | Produktfehler | mittel (nur Betriebsart B) | `auftraege.py:190-205`, `:315-324`, `:1028-1042` | Probe C (Anhang C), nachgestellt |
| F-3 | Produktlücke | mittel | `anfragen_seite.py:1635-1690`, `anfragen_karte.py:236-270` | aus dem Code abgeleitet |
| F-4 | Produktfehler | niedrig | `datenbank.py:3228-3238` | aus dem Code abgeleitet (Vermutung zur Häufigkeit) |
| F-5 | Schwäche | niedrig | `anfragen_db.py:93-102`, `:282-293` | aus dem Code abgeleitet |
| F-6 | fachliches Risiko | mittel | `mail_zuordnung.py:317-336` | aus dem Code abgeleitet (Häufigkeit Vermutung) |
| F-7 | Bedienung | niedrig | `auftraege.py:585-622` | aus dem Code abgeleitet |
| T-1 | Testlücke | mittel | `tests/test_outlook_kein_verlust.py` Z. 91-104 (K4) | K4 ersetzt `anlegen` ganz, ein Abbruch **mitten** im Anlegen ist nicht getestet |
| T-2 | Testschwäche | niedrig | `tests/test_mail.py` Z. 243 | modale Meldung hält den Lauf an (2.4) |
| U-1…U-4 | Umgebung | – | siehe 2.3/2.4 | behoben durch `werkzeuge/testumgebung.sh` |

**F-1 Akte bleibt nach Abbruch für immer gesperrt.** `DbAblage.anlegen` arbeitet in vier getrennten Transaktionen:
(1) Doppel-Schlüssel mit leerer Nummer, (2) Nummer reservieren, Ordner anlegen, Dateien kopieren, (3) Akte + Schlüssel
setzen, (4) Ereignis „eingegangen“. Aufgeräumt wird nur bei `OSError` in Schritt 2. Bei Absturz, Netzabbruch zum Server
oder einem Datenbankfehler in Schritt 2/3 bleibt `anfrage_schluessel (schluessel, nr='')` stehen. Jeder spätere Versuch
mit derselben Mail findet den Schlüssel, `schluessel_akte` liefert `None`, `anlegen` gibt `(None, False)` zurück.
`outlook_anfragen` (`:741-760`) behandelt das weder als Erfolg noch als Fehler: Kam der erste Versuch als Ausnahme
zurück, steht die Mail dauerhaft in der Fehlerliste („wartet“), wird aber nie zur Akte; brach der Prozess ab, fehlt
auch dieser Eintrag (ob die Mail dann je wieder angeboten wird, hängt vom Outlook-Stand ab, nicht nachgestellt). Probe B: drei Versuche, Ergebnis `None False` bei Versuch 2 und 3; zurück bleiben ein
leerer Schlüssel, eine verbrauchte Nummer `A-2026-00001` und ein verwaister Ordner. Die Ordnerablage hat dieselbe Lücke
(leere `.akte`-Datei nach Absturz). Auch Schritt (4) kann allein fehlen (Akte ohne „eingegangen“).

**F-2 Doppelauftrag über zwei Plätze (Betriebsart B).** In „PostgreSQL je PC + gemeinsamer Ordner“ hat jeder Platz eine
eigene Datenbank; der eindeutige Index `auftrag_angebote_einmal (angebot)` schützt nur lokal. Übernehmen zwei Plätze
dasselbe (abgeglichene) Angebot je in einen Auftrag, entsteht beim Einlesen der Kollegen-Ereignisse in `_anwenden` eine
Verletzung dieses Index (`ON CONFLICT (auftrag, angebot)` greift nicht, verletzt ist der andere Index). Weil
`ereignisse_einlesen` die Ereignisse vorher bestätigt und `aufbauen` getrennt läuft, bleibt ein halber Stand: Probe C
zeigt 4 Ereignisse, aber 1 Auftrag in der Sicht; das zweite Einlesen meldet 0 neue und baut nichts mehr auf. `teilen`
meldet einmalig „Aufträge der Kollegen nicht lesbar“ (`teilen.py:1627-1631`), danach nichts mehr. Im Serverbetrieb (eine
zentrale Datenbank) tritt das nicht auf.

**F-3 Angebot aus Anfrage nicht idempotent.** „Kalkulieren“ (`anfragen_seite.py:1635`), „Öffnen“
(`anfragen_karte.py:236`) und „aus dem letzten Angebot“ (`anfragen_seite.py:2369`) legen ein neues Angebot an
(`db.angebot_neu`) und verknüpfen danach getrennt: Ereignis `angebot` in der Akte (zweite Verbindung) und
`zusatz.anfrage_akte` im Angebot (Hauptverbindung). Fehler beim Verknüpfen werden mit `except Exception: pass`
verschluckt. Folgen: Doppelklick oder zwei Plätze erzeugen zwei Angebote; ein Abbruch nach dem Anlegen hinterlässt ein
Angebot ohne Verweis in der Akte. Hinweis: Mehrere Angebote zu einer Anfrage sind fachlich erlaubt (Liste
`stand["angebote"]`, Varianten, „weiteres Angebot“); ein harter Unique-Schlüssel `(akte_nr, art)` wie in C-2026-001
vorgeschlagen wäre deshalb falsch. Geschützt werden muss die **Wiederholung desselben Versuchs**, nicht das zweite
Angebot.

**F-4 Verlorene Aktualisierung `zusatz`.** `zusatz_setzen` liest das JSON, ändert es im Speicher und schreibt es ganz
zurück, ohne Sperre. Verknüpfen zwei Plätze gleichzeitig verschiedene Anfragen mit demselben Angebot, kann ein Eintrag in
`anfrage_akte` verloren gehen (Vermutung: selten).

**F-5 Ereignis-Kennung nicht wiederholbar.** `kennung(e)` ist die Prüfsumme des ganzen Ereignisses einschließlich Zeit und
laufender Nummer; ein wiederholter gleicher Vorgang erzeugt eine neue Kennung, `UNIQUE (nr, kennung)` fängt nur
bitgleiche Kopien (Übernahme aus Ordnern). Die laufende Nummer `COUNT(*)+1` je Kürzel ist bei demselben Kürzel an zwei
Plätzen nicht eindeutig (nur Anzeige, die Reihenfolge kommt aus `id`).

**F-6 Automatisches Zusammenlegen per Heuristik.** `mail_zuordnung.dublette` legt eine neue Mail ohne Rückfrage in eine
vorhandene Akte, wenn ursprünglicher Absender und Kern-Betreff gleich sind und höchstens 10 min dazwischen liegen. Zwei
echte, getrennte Anfragen desselben Kunden mit Betreff „Anfrage“ innerhalb von 10 min werden so eine Akte (Häufigkeit
in Praxisdaten: Vermutung, nicht gemessen). Das ist der Kern von Paket 1.

**F-7 Doppelauftrag im Serverbetrieb: richtige Wirkung, falsche Meldung.** Zwei gleichzeitige `auftraege.uebernehmen`
für dasselbe Angebot: der Index verhindert den zweiten Auftrag, der Verlierer bekommt aber einen rohen Datenbankfehler
(`Doppelt`) statt „Angebot ist schon im Auftrag …“ mit Sprung dorthin.

## 4. Technische Bestandsaufnahme

### 4.1 Transport-Deduplizierung (eine Mail = eine Akte)

- Schlüssel je Mail `outlook-<sha256(EntryID bzw. Ersatzschlüssel)>` (`outlook_anfragen.py:171`), Tabelle
  `anfrage_schluessel` bzw. Datei `_schluessel/<…>.akte`, Anlage exklusiv (Primärschlüssel / `O_EXCL`).
- Zweiter Zustellweg derselben Mail: Internet-Message-ID (`mail_zuordnung.dublette`, erste Regel), Antworten über
  `In-Reply-To`/`References`/Konversation (`anfragen_akten.antwort_zu`, `:1699`).
- Anfrage-Ordner: Schlüssel = SHA-256 der Leitdatei (`anfragen_akten.aus_ordner`, `:1756`).
- Ein Abruf-Platz mit Lease (`outlook_anfragen._marke`), Fehlerliste mit Wiederholung (`_fehler_merken`).
- Bewertung: technisch sauber, **außer dem Wiederanlauf (F-1)**. Die Message-ID-Regel ist rein technisch und darf
  automatisch bleiben.

### 4.2 Geschäftsvorgangs-Deduplizierung

- Automatisch: Heuristik Absender + Kern-Betreff + 10 min (F-6), läuft im selben Zweig wie die Message-ID-Regel.
- Als Vorschlag: `gleiche_step`, Zusammenführen mit Übersicht und Rückgängig (`anfragen_sammeln`, S4/S7), Wiederholteile.
- Bewertung: Die Trennung Transport/Vorgang fehlt genau an einer Stelle: die Heuristik muss vom automatischen in den
  Vorschlagsweg (Paket 1).

### 4.3 Übergabe Anfrage → Angebot

| Schritt | Ort | Transaktion |
|---|---|---|
| Übernehmen (falls neu) | `DbAblage.uebernehmen` | eigene, atomar (Sperre `uebernahme_<gen>` + Ereignis) ✔ |
| Angebot anlegen | `Datenbank.angebot_neu` | eigene (Hauptverbindung), Nummer mit Wiederholung bei Kollision ✔ |
| STEP messen, Positionen | Angebotsfenster | viele, Minuten, mit Benutzerdialogen |
| Ereignis `angebot` in der Akte | `angebot_verknuepfen` | eigene (zweite Verbindung) |
| `zusatz.anfrage_akte` | `zusatz_setzen` | eigene, read-modify-write (F-4) |
| Versandstatus | `angebot_mail` → `angebot_vorbereitet/gemailt` | je Akte eigene; nur „bestätigt“ erledigt |

Keine Idempotenz je Versuch, kein Wiederanlauf (F-3).

### 4.4 Übergabe Angebot → Auftrag

`auftraege.uebernehmen`: Vorprüfung `von_angebot`, dann **eine** Transaktion (Ereignis `angelegt` + `angebot_uebernommen`,
Sicht nachgezogen), eindeutiger Index `auftrag_angebote (angebot)`. Im Serverbetrieb parallel- und absturzsicher (F-7
nur Meldung). Betriebsart B: F-2. Die Anfrage selbst kennt den Auftrag nur abgeleitet (`anfrage_phase.py:45-90`).

### 4.5 PostgreSQL-Transaktionen

- `KompatVerbindung` (`db_verbindung.py:795ff.`): außerhalb einer Transaktion autocommit; ändernde Anweisung öffnet
  `BEGIN`; `with con:` = Commit bzw. Rollback; jede Anweisung in einem `SAVEPOINT anweisung` (Fehler verwirft nur die
  Anweisung, wie SQLite). Isolationsstufe PostgreSQL-Vorgabe READ COMMITTED.
- `INSERT OR IGNORE` wird zu `ON CONFLICT DO NOTHING`; `rowcount == 1` dient überall als „ich habe gewonnen“. Das ist
  unter READ COMMITTED korrekt (der Zweite wartet auf den Index-Eintrag des Ersten und sieht dann den Konflikt).
- Anfrage-Akten nutzen eine **zweite Verbindung** (`db.con.zweite()`, `anfragen_db.ablage`) zur selben Datenbank wie
  Angebote und Aufträge. Eine gemeinsame Transaktion Akte + Angebot ist daher heute nicht möglich, ließe sich im
  Serverbetrieb aber herstellen (gleiche Datenbank, eine Verbindung).
- Übernahme der Ordnerakten: `pg_advisory_lock(73103)`, nur ein Platz. Mitarbeiter-Logins dürfen kein DDL (SA-01):
  neue Tabellen nur über die Datenpflege (`server_einrichten`).

### 4.6 Mehrplatzfähigkeit

| Betriebsart | Akten | Angebote/Aufträge | Schutz gegen Doppel |
|---|---|---|---|
| A Serverbetrieb (seit #768) | PostgreSQL zentral (`DbAblage`), Dateien in der Server-Ablage | PostgreSQL zentral | Primärschlüssel/Unique in einer Datenbank |
| B PostgreSQL je PC + gemeinsamer Ordner | Ordner (`OrdnerAblage`) im gemeinsamen Ordner | je PC, Abgleich über Ordner (Ereignisse je Kürzel) | Akten: `O_EXCL`-Dateien; Aufträge: **keiner** über Plätze (F-2) |
| Notbetrieb (Ausfall in A) | lokaler Spiegel (`notbetrieb.py`) | lokaler Spiegel | Rückübertragung mit Konflikt, nie still überschreibend |

Jede Idempotenzlösung muss in A und B funktionieren; in B gibt es keine gemeinsame Datenbank, nur den Ordner.

## 5. Empfohlene Idempotenz- und Wiederanlaufstrategie

### 5.1 Warum die Strategie aus PR #773 nicht trägt

A-2026-001 9.1 / C-2026-001 Paket 2: „In **einer** DB-Transaktion: Intent `pending` schreiben, Unique prüfen,
Fachobjekt anlegen, Intent `committed`; bei Restart `pending` ohne Fachobjekt neu starten, `pending` mit Fachobjekt
heilen.“

1. Innerhalb einer Transaktion ist `pending` für andere Verbindungen nie sichtbar (READ COMMITTED) und wird bei Absturz,
   Verbindungsabbruch oder Fehler mit allem anderen zurückgerollt. Nach einem Wiederanlauf existiert also **nie** ein
   `pending`-Eintrag; beide Heilregeln greifen nie. Gelingt die Transaktion, steht sofort `committed`. Der Zwischenzustand
   ist wirkungslos.
2. Eine einzige Transaktion **wäre** bereits idempotent genug, wenn alles in sie passt: Unique-Index + Rollback reichen.
   Genau so arbeitet `auftraege.uebernehmen` (4.4). Einen Status braucht es nur, wenn der Vorgang **länger als eine
   Transaktion** dauert oder **Seiteneffekte außerhalb der Datenbank** hat (Dateien, Outlook, Fenster).
3. Die Übergabe Anfrage → Angebot passt nicht in eine Transaktion: STEP-Messung, Prüfdialog und Benutzereingaben dauern
   Minuten; eine so lange offene Transaktion hielte Sperren auf dem Server und ginge bei Netzabbruch komplett verloren.
4. Ein harter Unique-Schlüssel `(akte_nr, uebergabe_art, fachschluessel)` verbietet legitime weitere Angebote (F-3),
   außer der Fachschlüssel ist der Versuch selbst.
5. Betriebsart B hat keine gemeinsame Datenbank; eine reine DB-Lösung deckt sie nicht ab.

### 5.2 Grundsatz

**Idempotenz gehört an den Versuch (Vorgangsschlüssel), die Sichtbarkeit an einen eigenen, vorher bestätigten Eintrag,
und das Fachobjekt trägt den Schlüssel selbst.** Dann ist nach jedem Abbruch eindeutig feststellbar, was schon passiert
ist, ohne dass ein Status mit dem Fachobjekt zusammen verloren gehen kann.

Bausteine:

1. **Vorgangsschlüssel** `uebergabe_id` (UUID; v7 wegen Sortierbarkeit) je Benutzerabsicht, erzeugt beim ersten Klick,
   bei Wiederholung derselben Absicht (Doppelklick, Wiederanlauf) wiederverwendet.
2. **Reservierung in eigener, sofort bestätigter Transaktion T1** mit Besitzer (Kürzel, Platz) und **Lease** (Ablaufzeit
   nach Serveruhr `now()`, nicht nach PC-Uhr). Sie ist für alle Plätze sichtbar und überlebt jeden späteren Rollback.
3. **Fachobjekt trägt den Schlüssel** in derselben Transaktion, in der es entsteht (Angebot: `zusatz.uebergabe_id` beim
   `INSERT`; Akte: im Kopf). Das ist der Anker für „gibt es das schon?“.
4. **Abschluss T2** idempotent: Verknüpfungen schreiben mit Kennungen, die aus `uebergabe_id` abgeleitet sind (nicht aus
   Zeit/laufender Nummer), Reservierung per Vergleich-und-Setzen auf `abgeschlossen`
   (`UPDATE … WHERE uebergabe_id=? AND zustand='reserviert'`).
5. **Wiederanlauf** (beim Start, beim nächsten Klick auf dieselbe Akte, im Takt der Anfragen-Seite) nach festen Regeln
   (5.4).
6. **Seiteneffekte außerhalb der DB** (Outlook verschieben/kategorisieren, Dateien verschieben, Ablage ERP) als
   **Ausgang (Outbox)**: im selben Commit wie T2 nur als Auftrag vermerken, ausgeführt danach, idempotent und
   wiederholbar. Die Verschiebe-Warteschlange von Outlook folgt diesem Muster bereits weitgehend.

### 5.3 Zustände

```
            T1 (commit)                Fachobjekt mit uebergabe_id (commit)          T2 (commit)
 (keine) ──────────────► reserviert ─────────────────────────────────────────► abgeschlossen
                             │  Lease abgelaufen, kein Fachobjekt mit uebergabe_id
                             └────────────────────────────────────────────────► verworfen (Slot frei)
```

### 5.4 Wiederanlaufregeln

| Vorgefunden | Fachobjekt mit `uebergabe_id`? | Handlung |
|---|---|---|
| keine Reservierung | – | normal starten (T1) |
| `reserviert`, Lease gültig, eigener Platz | – | weiterarbeiten (Doppelklick: Fenster des laufenden Vorgangs zeigen) |
| `reserviert`, Lease gültig, anderer Platz | – | Meldung „wird gerade von KM übergeben (seit 08:12)“, nichts anlegen |
| `reserviert`, Lease abgelaufen | ja | **heilen:** T2 nachholen (Verknüpfung, Zusatz, Ausgang), Zustand `abgeschlossen` |
| `reserviert`, Lease abgelaufen | nein | per Vergleich-und-Setzen übernehmen (`… WHERE lease_bis < now()`), genau ein Platz gewinnt; dann neu starten **mit derselben** `uebergabe_id` oder `verworfen` |
| `abgeschlossen` | ja | „bereits übergeben: Angebot 2026-00412“, Sprung zum Angebot |
| `abgeschlossen` | nein (gelöscht) | Hinweis, kein stilles Neuanlegen |

Lease-Dauer: lange Vorgänge (Kalkulieren) mit Verlängerung, solange das Fenster offen ist (Takt 60 s, Lease 5 min);
Notbetrieb: Reservierungen nur im zentralen Stand, im Notbetrieb nur lesen oder mit Konflikt bei Rückübertragung.

### 5.5 Anwendung auf die drei Stellen

**a) Akte anlegen (behebt F-1, Paket 1, ohne Schema).** Ein einziger Commit-Punkt statt vier Transaktionen:

1. Dateien in einen Vorbereitungsordner `Anfragen_Akten/_eingang/<uuid>/` kopieren, Liste/Prüfsummen bilden, `kopf.json`
   mit `uuid` schreiben (alles ohne DB, beliebig wiederholbar).
2. **Eine** Transaktion: Schlüssel `INSERT … ON CONFLICT DO NOTHING` (verloren → Vorbereitungsordner löschen, vorhandene
   Akte liefern), Nummer reservieren, Akte (`anfrage_akten`), Schlüssel mit Nummer, Ereignis „eingegangen“ (Kennung aus
   `uuid`). Commit.
3. Vorbereitungsordner in den Aktenordner umbenennen (`rename`, gleiches Laufwerk).
4. Wiederanlauf: Akte ohne Ordner und Vorbereitungsordner mit gleicher `uuid` → umbenennen; Vorbereitungsordner ohne
   Akte und älter als 1 h → löschen. Alte leere Schlüssel (`nr=''`) aus der heutigen Version: Übernahme per
   Vergleich-und-Setzen, wenn keine Akte und älter als 15 min.

Ordnerablage (Betriebsart B) analog: Schlüsseldatei erst **nach** dem Umbenennen mit der Nummer schreiben; eine leere
Schlüsseldatei mit Alter > 15 min gilt als verwaist und wird per `O_EXCL`-Übernahmedatei geklärt.

**b) Angebot aus Anfrage (F-3, Paket 2).** Variante A (empfohlen, ohne Schema):

- Serverbetrieb: Reservierung als Zeile in der vorhandenen Tabelle `anfrage_sperren` (`nr`, `name='uebergabe:<uebergabe_id>'`,
  `inhalt` = JSON {zustand, kürzel, platz, lease_bis, angebot_uid}). Die laufende Reservierung je Akte findet eine
  Abfrage `WHERE nr=? AND name LIKE 'uebergabe:%'`.
- Ordnerablage: Datei `uebergabe_<uebergabe_id>.sperre` im Aktenordner per `O_EXCL`, Zustand als Inhalt, Übernahme
  nach Lease-Ablauf über eine zweite `O_EXCL`-Datei (wie `sperre_aufheben`).
- `angebot_neu(…, zusatz={"uebergabe_id": …, "anfrage_akte": nr})` in derselben Transaktion wie das `INSERT` (zu prüfen:
  `zusatz` als Kopffeld beim Anlegen).
- T2: Ereignis `angebot` mit `kennung = sha256(uebergabe_id)`, `zusatz` per gesperrtem Lesen-Ändern-Schreiben
  (`SELECT … FOR UPDATE` bzw. Zusammenführen statt Ersetzen, behebt F-4), Reservierung `abgeschlossen`.
- Im Serverbetrieb T2 auf **einer** Verbindung (Hauptverbindung) für Akte und Angebot, damit Verknüpfung in beide
  Richtungen atomar ist; in B zwei Schritte, Wiederanlauf heilt.
- „Weiteres Angebot“ bleibt erlaubt: neue Absicht = neue `uebergabe_id`, mit Hinweis „zu dieser Anfrage gibt es schon
  Angebot … von …“.

**c) Angebot → Auftrag.** Serverbetrieb bleibt (eine Transaktion + Index), nur F-7: Verletzung des Index in
„Angebot ist schon im Auftrag … (Sprung)“ übersetzen. Betriebsart B (F-2): `_anwenden` darf beim Aufbau nicht abbrechen;
deterministische Regel „erster Auftrag (kleinste `am`, dann `uid`) behält das Angebot, der spätere wird als Konflikt
markiert und angezeigt“ (beide Plätze kommen zum selben Ergebnis), Aufbau und Einlesen in einer Transaktion, Hinweis an
beide Bearbeiter. Kein Schema nötig.

### 5.6 Pflichttests (Paket 1/2)

1. Abbruch nach jedem Schritt von `anlegen` (vor/nach Commit, vor/nach Umbenennen) in `DbAblage` und `OrdnerAblage`:
   Wiederanlauf liefert genau eine Akte, keine verwaiste Nummer ohne Akte bleibt sichtbar (schließt T-1).
2. 25 Verbindungen legen gleichzeitig dieselbe Mail an: genau eine Akte (wie `test_anfragen_db_0212`).
3. Zwei Plätze klicken „Kalkulieren“ auf dieselbe Akte: einer arbeitet, der andere bekommt „wird gerade übergeben“.
4. Abbruch nach `angebot_neu`, vor T2: Wiederanlauf heilt (Verknüpfung in Akte und Angebot), kein zweites Angebot.
5. Lease abgelaufen ohne Angebot: genau ein Platz übernimmt (Vergleich-und-Setzen), gleiche `uebergabe_id`.
6. Betriebsart B: zwei Plätze, zwei Aufträge für ein Angebot → beide Plätze zeigen denselben Gewinner und einen
   Konflikt, Einlesen bricht nicht ab (schließt F-2, Probe C als Test).
7. Serverbetrieb: zwei parallele `auftraege.uebernehmen` → genau ein Auftrag, Verlierer bekommt Fachmeldung.
8. Notbetrieb: Reservierung während Ausfall → keine Übergabe ohne Rückübertragung/Konflikt.

## 6. Notwendige Datenbankänderungen

**Für Variante A keine.** Genutzt werden vorhandene Tabellen und Spalten (`anfrage_sperren`, `anfrage_ereignisse`,
`anfrage_schluessel`, `angebote.zusatz`), Index-Bedarf entsteht nicht (Abfragen je Akte über den Primärschlüssel
`(nr, name)`).

**Variante B (nur falls Paket 3 ohnehin eine Aufgaben-Tabelle braucht, Paket 6, eigenes Konzept + Freigabe):** Tabelle
`vorgang_uebergaben (uebergabe_id PK, akte_nr, art, zustand, kuerzel, platz, lease_bis timestamptz, ziel_uid,
ziel_nummer, angelegt, abgeschlossen)` mit Teil-Index `UNIQUE (akte_nr, art) WHERE zustand='reserviert'` (höchstens ein
laufender Versuch je Akte und Art) und Spalte `angebote.uebergabe_id` mit eindeutigem Index (statt JSON-Suche). Anlage nur
über die Datenpflege (SA-01), Schema-Hebung 109 → 110, Rückweg: Tabelle bleibt ungenutzt. Vorteil: Abfragen und
Auswertung direkt in SQL; Nachteil: Schema-Sprung, gilt nur im Serverbetrieb, B braucht trotzdem die Dateilösung.

## 7. Weiterer Umsetzungsplan (zur Freigabe)

| Schritt | Inhalt | Dateien | Schema | Risiko |
|---|---|---|---|---|
| **Paket 1a** Wiederanlauf Akten-Anlage | F-1 nach 5.5a, Altfälle `nr=''` heilen, T-1 schließen, Ausgabe „wartet“ mit Grund | `anfragen_db.py`, `anfragen_akten.py`, `outlook_anfragen.py`, Tests | nein | mittel |
| **Paket 1b** Dedupe-Trennung | F-6: Heuristik nur noch als Vorschlag „ähnliche Anfrage“ mit Begründung, Message-ID bleibt automatisch | `mail_zuordnung.py`, `outlook_anfragen.py`, `anfragen_seite.py`, Tests | nein | mittel |
| **Paket 2a** Übergabe Angebot idempotent | 5.5b Variante A, F-3, F-4, Pflichttests 3–5 | `anfragen_seite.py`, `anfragen_karte.py`, `anfragen_akten.py`, `anfragen_db.py`, `datenbank.py` (nur `zusatz`-Zusammenführen), Tests | nein | mittel |
| **Paket 2b** Auftrag Mehrplatz | 5.5c: F-2 (Konfliktregel), F-7 (Meldung), Pflichttests 6–7 | `auftraege.py`, Tests | nein | mittel (Betriebsart B) |
| Paket 3–5 | wie C-2026-001 | | Paket 3 ggf. ja → eigenes Konzept | |
| klein, getrennt | T-2: Test endet bei fehlender STEP-Messung statt zu hängen | Testhilfe | nein | niedrig |

Je Paket ein Entwurfs-PR mit Version main + 1 direkt vor dem Merge, Anleitung/IT-Handbuch angepasst oder begründet,
Umfeld-Regression (2.4) vor und nach, Merge nur nach Patricks Freigabe je PR. Paket 4 (Benchmarks) braucht Messungen auf
echter Hardware im Firmennetz; im Container nur Funktionsmessung.

## 8. Entscheidungen für Patrick

1. **Freigabe Paket 1a + 1b** (Akten-Anlage absturzsicher, Heuristik nur als Vorschlag), Empfehlung: ja, zuerst 1a.
2. **Variante A (ohne Schemaänderung) für die Übergabe-Idempotenz**, Empfehlung: ja; Variante B nur, wenn Paket 3 eine
   Aufgaben-Tabelle ohnehin braucht.
3. **Fachliche Bestätigung:** Mehrere Angebote zu einer Anfrage bleiben erlaubt (Varianten); geschützt wird nur der
   wiederholte gleiche Versuch und der gleichzeitige Klick zweier Plätze. Empfehlung: ja.
4. **F-2 (Betriebsart B):** Regel „erster Auftrag gewinnt, späterer wird Konflikt“. Empfehlung: ja.

## Anhang A: Rohausgaben der vier Tests

Ohne Pakete (System-Python 3.13, Ausgaben gekürzt auf Fehlerstelle):

```
test_outlook_kein_verlust.py
OK     K1 die Outlook-Skripte löschen nie etwas, sie verschieben nur zwischen den gewählten Ordnern
  File "tests/test_outlook_kein_verlust.py", line 65, in <module>
    assert ou.wo("<k2@kunde.example>") == "" and [a.betreff for a in erg["neu"]] == ["Anfrage Halter"], erg
AssertionError: {'neu': [Akte(A-2026-00002, neu, '')], 'gefolgt': [], 'verschoben': 0, 'fehler': [], 'anderer': None, 'antworten': [], 'kategorien': 0, 'andere': 0, 'wartet': 0}

test_anfragen_sammeln.py
  File "tests/test_anfragen_sammeln.py", line 72, in <module>
    assert r["neu"] == ["nachtrag.msg", "Stueckliste_G-100.xlsx"] and not r["fehler"], r
AssertionError: {'neu': ['nachtrag.msg'], 'doppelt': [], 'fehler': [], 'akte': Akte(A-2026-00001, neu, '')}

test_kundenerkennung.py
  File "tests/test_kundenerkennung.py", line 61, in m_aus
    assert m is not None
AssertionError

test_nachfassen.py
  File "tests/test_nachfassen.py", line 12, in <module>
    from PySide6.QtWidgets import QApplication  # noqa: E402
ModuleNotFoundError: No module named 'PySide6'
(mit PySide6, ohne libegl1:)  ImportError: libEGL.so.1: cannot open shared object file: No such file or directory
```

Vollständige Umgebung (venv Python 3.12.3, Pakete aus den requirements-Dateien, PostgreSQL 16, als `nobody`):

```
test_outlook_kein_verlust.py
OK     K1 die Outlook-Skripte löschen nie etwas, sie verschieben nur zwischen den gewählten Ordnern
OK     K2 Kopie nicht gesichert: Mail bleibt im Eingang und kommt beim nächsten Abruf
OK     K3 unlesbare Mail: wird Akte „Mail nicht lesbar“ mit der Mail, die anderen Mails kommen trotzdem
OK     K4 Akte nicht angelegt: Mail bleibt in Neu, Fehler wird gemeldet, beim nächsten Abruf nachgeholt
OK     K5 Mails ohne Nachrichten-ID: Schlüssel aus Eingang, Absender, Betreff (bleibt beim Verschieben gleich)
OK     K6 Termine, Lesebestätigungen usw. bleiben im Eingang, ihre Zahl wird gemeldet
OK     K7 weitergeleitete Mail: Absender und Kunde aus der Mail des Kunden, nie Kollege oder eigene Domain
OK     K8 kein Ordner Neu: neue Mails bleiben im Eingang, nie doppelt, alter Ordner Neu wird in den Eingang geleert
OK     K9 dieselbe Mail zweimal in Outlook: gehört zur Anfrage, wird nicht neu geholt, wandert mit nach Bearbeitung/Erledigt
Alle Tests bestanden.

test_anfragen_sammeln.py
OK     S1 MSG zu bestehender Anfrage: Anhänge ausgepackt, Herkunft (Von/An/Datum/Betreff), Kategorie, Dokument-ID, Protokoll
OK     S2 zehn Mails einer Anfrage zugeordnet, Chronik nach Sendezeit
OK     S3 mehrere PDF/Excel/Bilder: Kategorien vorgeschlagen, änderbar, eigene Kategorie
OK     S5 doppelte Anhänge/Mails beim Hinzufügen erkannt (gleicher Inhalt, anderer Name), nichts doppelt gespeichert
OK     S4 zwei Anfragen zusammengeführt: Übersicht vorher, Mails/Anhänge/Herkunft übernommen, alte Nummer im Verlauf, Vorschlag nur als Vorschlag
OK     S5 doppelter Anhang beim Zusammenführen nur einmal gespeichert
OK     S7 Zusammenführung rückgängig: Hauptanfrage ohne die übernommenen Inhalte, die andere wieder offen
OK     S6 Mail nachträglich einer anderen Anfrage zugewiesen (alte zeigt „verschoben“, Outlook-Zuordnung folgt)
OK     S8 Netzabbruch beim Import: kontrolliert abgebrochen, keine halbe Datei, Fortsetzen ohne Doppel
OK     S9 mehrere Benutzer: Rechte (Bearbeiter/Admin), Sperre gegen gleichzeitiges Zusammenführen, beide fügen hinzu
OK     S10 Absturz mitten im Zusammenführen (nach dem Kopieren bzw. vor dem Abschluss): beim Start vollständig wiederhergestellt, nichts doppelt
Alle Tests bestanden.

test_kundenerkennung.py
OK     E1 .msg: An, CC, Reply-To, Message-ID, In-Reply-To, References; Exchange-Empfänger ohne @ gilt als intern
OK     E2 .eml: dieselben Kopfzeilen
OK     E3 direkte Mail, Adresse beim Kunden: eindeutig, Ansprechpartner, eigenes Postfach, Zuständiger, Kriterien
OK     E4 intern weitergeleitet: Kunde aus der Mail des Kunden, Kollege nur als Weiterleiter, Postfach info@
OK     E5 mehrfach weitergeleitet: Kette Eva → Max → Kunde, Kunde bleibt der Kunde
OK     E6 als Anlage weitergeleitet: Original-Mail mit Empfänger und Message-ID ausgewertet
OK     E7 Sammelpostfach des Kunden: Kunde erkannt, kein Ansprechpartner (Hinweis)
OK     E8 nur die Domain passt: wahrscheinlich, keine Kundennummer, Kunde nur als Vorschlag
OK     E9 Domain plus Firmenname in der Signatur: eindeutig
OK     E10 dieselbe Adresse bei zwei Kunden: mehrdeutig, keine Kundennummer
OK     E11 Freemail-Absender ohne Treffer: nicht erkannt (zur Prüfung)
OK     E12 interne Anfrage: Kollege nie Kunde/Ansprechpartner, genannter Kunde nur Vorschlag, sonst zur Prüfung
OK     E13 Lernregeln: Adresse → Kunde, interne Adresse, sichtbar als Text und löschbar
OK     E14 Abruf: zweiter Weg derselben Mail = keine zweite Anfrage, Antwort über In-Reply-To, Zuordnung im Verlauf
OK     E15 Korrekturen von Hand im Verlauf (auch zurücksetzen), Antwort nie auf die interne Weiterleitung, Kunden-Dubletten vor dem Anlegen
Alle Tests bestanden.

test_nachfassen.py
OK     automatisch 10 Tage nach dem Versand, Nachfassen zählt neu, Wiedervorlage von Hand ersetzt es (auch Entwurf), entfernte Wiedervorlage = wieder automatisch; Beauftragt und Kollegen nicht
OK     0 = aus; Gültigkeit endet bald bleibt ein Grund
OK     Versandverlauf zeigt Nachfassen und Wiedervorlage
OK     Filter „Wiedervorlage fällig“ und Startseite: 20 Tage ohne Antwort (Vorgabe 10)
OK     Nachfassen vermerken (Telefon, persönlich): nicht mehr fällig; Abbrechen vermerkt nichts; keine E-Mail
OK     Wiedervorlage von Hand (auch Entwurf): fällig am Tag, „Keine Wiedervorlage“ entfernt sie
OK     Menüs Vorgang ▾ und Ausgaben; offenes Angebot sieht den neuen Versandverlauf
OK: Nachfassen
```

Gemeinsamer Lauf (`werkzeuge/testumgebung.sh alle --nur …`):

```
OK          0.4 s  test_outlook_kein_verlust.py
OK          0.4 s  test_kundenerkennung.py
OK          0.3 s  test_anfragen_sammeln.py
OK          7.5 s  test_nachfassen.py
4 Tests in 7 s (Summe der Laufzeiten 9 s, 4 gleichzeitig)
Alles in Ordnung.
```

## Anhang B: Probe F-1 (Abbruch beim Anlegen einer Akte)

Skript (nicht eingecheckt, Ablauf zum Nachstellen; Start über `werkzeuge/testumgebung.sh test <skript> <repo>`):

```python
db = Datenbank(tmp / "rohrlaser.db"); con = db.con.zweite(); adb.einrichten(con)
abl = adb.DbAblage(tmp / "akten", "PB", platz="P1", con=con)
orig = abl._neue_nummer
def kaputt(jahr):                      # Abbruch nach Nummernvergabe (Absturz / DB-Fehler simuliert)
    orig(jahr); raise RuntimeError("Absturz simuliert nach Nummernvergabe")
abl._neue_nummer = kaputt
abl.anlegen(kopf, [mail], "mid-123")   # 1. Versuch scheitert
abl._neue_nummer = orig
abl.anlegen(kopf, [mail], "mid-123")   # Wiederanlauf
abl.anlegen(kopf, [mail], "mid-123")   # 3. Versuch
```

Ausgabe:

```
1. Versuch: RuntimeError Absturz simuliert nach Nummernvergabe
Schluessel-Zeile: [('mid-123', '')]
Akten: 0 Nummern-Reservierungen: [('A-2026-00001',)]
Ordner: ['A-2026-00001']
Wiederanlauf mit derselben Mail -> None False
3. Versuch -> None False
```

## Anhang C: Probe F-2 (zwei Aufträge aus einem Angebot, Betriebsart B)

```python
d1 = Datenbank(p1 / "rohrlaser.db"); a = d1.angebot_neu(dict(nummer="2026-PROBE")); uid = au.angebot_uid(d1, a)
d2 = Datenbank(p2 / "rohrlaser.db"); b = d2.angebot_neu(dict(nummer="2026-PROBE"))
d2.con.execute("UPDATE angebote SET uid=? WHERE id=?", (uid, b)); d2.con.commit()   # wie nach dem Abgleich
au1 = au.uebernehmen(d1, [a]); au2 = au.uebernehmen(d2, [b])                        # jeder Platz für sich
au.ereignisse_einlesen(d1, au.ereignisse(d2))                                       # wie ordner_lesen
```

Ausgabe:

```
Auftrag Platz1 54e3ea4c… Platz2 9920cd25… verschieden: True
FEHLER beim Einlesen: Doppelt duplicate key value violates unique constraint "auftrag_angebote_einmal"
Ereignisse in DB1: 4
Auftraege in Sicht DB1: 1
zweites Einlesen neu: 0
Auftraege in Sicht DB1 danach: 1
```
