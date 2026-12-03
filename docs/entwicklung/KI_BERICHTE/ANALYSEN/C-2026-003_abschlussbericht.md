# C-2026-003 Abschlussbericht: Anfrageverwaltung – Abschlussprüfung, Wiederanlauf-Härtung, Wiedervorlage

Stand 03.12.2026, Branch `claude/anfragen-abschlusspruefung` (PR #786), aufgesetzt auf #784 (Kette #774–#784).
Version 0.9.630 (main + 1 vor dem Merge), kein Release. Keine Schemaänderung, keine Internet-/Cloud-Aufrufe, keine
Änderung an STEP-Import, Abwicklungskern oder Kalkulationslogik. Alle Tests mit erfundenen Daten.

## 1. Kurzfassung

| Thema | Ergebnis |
|---|---|
| F-1 Datenverlust beim Wiederanlauf | behoben; alter Fehler nachgestellt (Datei weg), neuer Code stellt sie her; 7 Absturzfälle + W2b grün |
| F-2 Versand, Wartezeit, Wiedervorlage | behoben; nur bestätigter Versand zählt, neutrale Wartezeit ohne Frist, Wiedervorlage optional; 9 Fälle grün |
| Konzept Angebotsabschluss | nur Dokument (`C-2026-003_konzept_angebotsabschluss.md`), 6 Entscheidungen E1–E6 für Patrick |
| Prüfung Pakete 1–5 | 1 neuer Fehler (Zähler „Erledigt“ ohne Zeitraum) behoben; 4 Lückentests; 9 Codex-Befunde bearbeitet |
| Ende-zu-Ende | Ordnerablage und PostgreSQL grün, inkl. Netzabbruch, zweitem Platz, Antwort in derselben Akte |
| Leistung | Befund P-2 gefunden und in #783 behoben: 10.000er Rückstau 31 → 5 min, alle Mails, 0 Fehler (Abschnitt 6) |

## 2. Fehlerkorrekturen

### F-1 Wiederanlauf beim Anlegen einer Akte (kritisch)

Nachgestellt mit dem Stand von #784: Absturz nach dem Verschieben von `kopf.json`, vor den Dateien. Der nächste
Abruf fand die Akte über den Schlüssel, `eingang_aufraeumen()` hielt den Vorbereitungsordner für verwaist und löschte
ihn: die Anhänge waren weg.

Neu (`anfragen_akten.py`, `anfragen_db.py`):

- `ziel.json` im Vorbereitungsordner ordnet jeden Zwischenstand einer Aktennummer zu, bevor irgendetwas verschoben
  wird; Altfälle ohne `ziel.json` werden über die `eingang_id` im Kopf zugeordnet.
- Reihenfolge: Dateien zuerst (ganzer Ordner oder Datei für Datei mit Prüfsumme), dann Prüfung gegen den Kopf, dann
  Verlauf, Kopf zuletzt. Der Vorbereitungsordner wird nur noch geleert, nie per `rmtree`.
- Widersprüche → `diagnose.txt` + Protokollwarnung, nichts gelöscht. Nie zugeordnete Vorbereitungen nach `ALT_STD`
  nach `_eingang_rest/<Kennung>` mit `grund.txt` (kein automatisches Löschen, Patrick-Entscheidung).
- Sperre je Vorbereitung, damit zwei Plätze nicht gleichzeitig dieselbe fertigstellen.
- PostgreSQL: Fehler im Transaktionsblock (sicher zurückgerollt) und Fehler beim Bestätigen (Ausgang offen) werden
  getrennt; nur im ersten Fall wird die Vorbereitung entfernt (Codex #775).

Rückweg: Revert der Commits `d447cfe7` und `1da7f535`. Keine Schemaänderung, keine Datenmigration; neue Dateien
(`ziel.json`, `diagnose.txt`, `_eingang_rest`) liest der alte Code nicht und stören ihn nicht.

### F-2 Angebotsversand und Wiedervorlage

PPEase hat keine technische Schnittstelle; der tatsächliche Versand ist nur über Outlook belegbar (Gesendete
Elemente bzw. Bestätigung von Hand). Neu (`anfrage_aufgabe.py`, `anfragen_akten.py`, `anfragen_seite.py`):

- Versandstand je Angebot: ausstehend (übergeben, nicht bestätigt), versendet (nur bestätigt, mit Zeit und Weg),
  nicht gesendet (rot, mit Datum). Nur „versendet“ zählt als Versand.
- Nach dem Versand: neutral „Angebot versendet – Rückmeldung offen“, keine Frist, nie überfällig.
- Wiedervorlage nur von Hand über den Link „Wiedervorlage …“ (vorbelegt „Rückmeldung zu Angebot …“), änderbar,
  löschbar, im Verlauf.
- Kundenantwort (Outlook-Antwort-Mail oder „Antwort erhalten“ von Hand) beendet „wartet auf Kunde“ und erzeugt
  „Rückmeldung des Kunden vom … bearbeiten“ (ohne Frist). Gilt auch, wenn die Antwort als Anhang-Nachtrag kommt
  (Codex #781).
- Zwei Angebote (Varianten): der Versand des einen erledigt die Anfrage nicht, solange das andere noch zum Versand
  ansteht.
- Bestehendes Verhalten unverändert: der bestätigte Versand erledigt die Anfrage weiterhin (E5 im Konzept).

Rückweg: Revert `3c7d0ed3`. Keine Schemaänderung; die neuen Verlaufsfelder ignoriert der alte Code.

### Befunde aus der Prüfung (Abschnitt 4) und aus den Codex-Reviews der Kette

| Befund | Stufe | Ergebnis |
|---|---|---|
| Arbeitsliste „Erledigt“: Zähler ohne Zeitraum, Liste mit (Liste 1, Zähler 2) | mittel | behoben `b70d7635`, Test G4 |
| #774 venv mit falscher Python-Version nur Warnung | niedrig | behoben `92772a18` (Fehler statt Warnung) |
| #775 Verbindung reißt beim COMMIT ab → Anhänge weg | hoch | behoben in F-1, Test W2b (alt rot, neu grün) |
| #779 Wiederanlauf nach Abbruch mitten im Import meldet „fertig“ | mittel | behoben `92b0fa29`, Test U5c |
| #779 Prüfdialog länger als 30 min → zweiter Platz kann übernehmen | mittel | behoben `92b0fa29` (Frist wird verlängert, Übernahme gemeldet), Tests U3, U5e |
| #780 Konflikt nach Neuaufbau ohne neue Ereignisse nicht gemeldet | niedrig | behoben `c0e0fe66`, Test M2 |
| #781 Antwort als Nachtrag beendet „wartet auf Kunde“ nicht | mittel | behoben in F-2, Test V7 |
| #781 Abwesenheitsdialog übernimmt Werte des vorigen Mitarbeiters | mittel | behoben `d451aa7c`, Test A6 |
| #781 Abwesenheit vom anderen Platz erst nach bis zu 1 h sichtbar | niedrig | behoben `d451aa7c`, Test A6 (alt rot) |
| #781 versendetes Angebot ohne automatische Frist | – | bewusst so (Patrick-Vorgabe F-2); Vorgabe-Wiedervorlage ist Entscheidung E2 |
| #783 Perzentile anders als `leistung.perzentil` | niedrig | behoben (gemeinsames Verfahren) |
| #784 Zeitraum „Erledigt“ galt auch für aktive Arbeitslisten | mittel | behoben, Test S4 |
| #786 Abbruch nach Verschieben unter freiem Namen, vor dem Kopf | mittel | behoben (`umbenannt.json` vor dem Verschieben), Test F3 |
| #786 verknüpftes, nie vorbereitetes zweites Angebot hält die Anfrage nicht offen | – | bewusst so (überholte Fassungen); Teil der Entscheidungen zum Angebotsabschluss |

## 3. Prüfung der Pakete 1–5 (Abschnitt 4)

Geprüft am kumulierten Quellcode (`anfragen_akten.py`, `anfragen_db.py`, `outlook_anfragen.py`, `anfrage_aufgabe.py`,
`anfrage_status.py`, `anfragen_seite.py`, `auftraege.py`) und an den Tests. „Test“ nennt den Nachweis.

### 4.1 Paket 1a Aktenanlage

| Punkt | Ergebnis | Nachweis |
|---|---|---|
| Absturzpunkte Reservierung, Nummer, Kopieren, Kopf, Dateien, Schlüssel, Eingangsereignis | alle abgedeckt, nach F-1 kein Verlust | F1–F7, W1–W7, W2b |
| Ordner und PostgreSQL getrennt | ja, jeder Fall in beiden Ablagen | F1–F7, W1–W7 |
| Altbestände: leerer Schlüssel, verwaiste Ordner, Kopf ohne `ziel.json` | Zuordnung über `eingang_id`, sonst `_eingang_rest` | F2, W6 |
| Zeitgrenzen und konkurrierende Plätze | junge Vorbereitungen bleiben (`AUFRAEUMEN_MIN`), Sperre je Vorbereitung | F5, F6, W2 |
| Keine Produktivdaten | nur erfundene Mails/Dateien | alle Tests |

### 4.2 Paket 1b Dubletten

| Punkt | Ergebnis | Nachweis |
|---|---|---|
| Transport-Dublette und Ähnlichkeit getrennt | getrennt: Message-ID/Schlüssel legt nie eine zweite Akte an; Ähnlichkeit nur `kopf.aehnlich` | G1, G2, E2E Schritt 5 |
| gleiche Message-ID | dieselbe Akte, neue Outlook-Kennung wird ihr zugeordnet | G1 |
| gleicher Betreff/Absender, andere Message-ID | zwei Akten, nur Vorschlag | E2E Schritt 5, G2 |
| fehlende Message-ID | zwei Akten, nichts verschoben, Vorschlag | G2 |
| Antwort über Conversation-ID, In-Reply-To, AW: | landet in der Akte | G3, E2E Schritt 12, bestehende Tests |
| wechselnde EntryID | keine zweite Akte | G1 |
| Weiterleitung | interne Weiterleitung (WG:) derselben Mail erkennt die eingebettete Message-ID: keine zweite Akte, „zweiter Weg“ im Verlauf | `test_anfragen_dedupe_trennung.py` T1 |

### 4.3 Paket 2a/2b Übergabe

| Punkt | Ergebnis | Nachweis |
|---|---|---|
| mehrere Angebote je Anfrage erlaubt | ja (neue Kennung je Versuch) | U5d |
| Idempotenz je Versuch, nicht je Anfrage | ja | U5b, U5c, U5d |
| Reservierung, Frist, Kennung, Abschluss, Wiederanlauf | ja; neu: Frist wird während des Dialogs verlängert, unvollständiger Import gemeldet | U1–U3, U5a–U5e |
| Verknüpfungsfehler nicht verschluckt | Meldung + Protokoll | U5b |
| gleichzeitige Übergaben | 12 Plätze, genau einer gewinnt | U2 |
| „erster Auftrag gewinnt“ in beiden Betriebsarten | ja; Konflikt mit Fachmeldung und Sprungziel, nie roher DB-Fehler | M1, M4, M5 |
| `zusatz` parallel ohne Verlust | ja (FOR UPDATE) | U4 |
| Serverbetrieb und Betriebsart B getrennt | ja | M1 (Ordner), M4 (Server) |

### 4.4 Paket 3 Aufgaben, Warten, Vertretung

| Punkt | Ergebnis | Nachweis |
|---|---|---|
| genau eine nächste Aktion oder ein Wartezustand je aktiver Anfrage | ja; nach F-2 auch nach dem Versand („Rückmeldung offen“) | A1, V1–V8 |
| Zuständigkeit Neu/Zuweisung/Übernahme/Rückgabe/Wechsel | ja | A1 |
| Vertretung nur im Zeitraum, ohne Vertretung sichtbar | ja | A3, A5 |
| Feiertage und Bundesland | ja (NRW, Weihnachten) | A2 |
| Neustart, zweiter Platz | gleiche Fristen | A4, V9 |
| Warten Kunde/intern/Lieferant mit Wiedervorlage | ja | A2, V6, V7 |
| erledigt/gelöscht/aussortiert keine aktive Aufgabe | ja | A1, S2 |
| neu gefunden | Abwesenheitsdialog und Abwesenheit im Takt (Codex #781) | A6 |

### 4.5 Paket 4 Leistung

Siehe Abschnitt 6.

### 4.6 Paket 5 Arbeitsliste und Sicherheitszeichen

| Punkt | Ergebnis | Nachweis |
|---|---|---|
| sieben Filter fachlich | richtig | S2 |
| Zähler = Liste | ja für den Statusfilter (E2E Schritt 16 an zwei Plätzen); „Erledigt“ mit Zeitraum war falsch, behoben | S2, G4, E2E |
| Kombination mit Suche, Kunde, Bearbeiter, Priorität, Schnellfiltern | Liste wird weiter eingeschränkt, Zähler zeigen den Gesamtstand je Filter (bewusst, siehe Patrick-Entscheidung P4) | Code `sichtbare()` |
| gelöschte/aussortierte nie in aktiven Filtern | ja | S2 |
| unbekannte Sicherheitsstufe | neutral (kein grünes Zeichen), nie „sicher“ | S1 |
| „Prüfbedürftig“ | enthält unsichere Erkennung, ähnliche Mail, Kunde prüfen | S2, E2E Schritt 5 |
| Rückstau: nicht importiert vs. erneuter Versuch | getrennt sichtbar, auch über 50 Mails und nach Neustart | S3, S4 |

## 4. Ende-zu-Ende (Abschnitt 5)

`tests/test_anfragen_ende_zu_ende.py`, nachgebautes Outlook (`tests/outlook_nachbau.py`), je einmal Ordnerablage und
PostgreSQL-Datenbankablage, zwei Plätze (PB, MK).

| Schritt | Ergebnis |
|---|---|
| 1–3 Mail kommt an, gesichert, Akte genau einmal | ja; erster Versuch mit Netzabbruch: Mail bleibt im Outlook-Eingang, nächster Abruf legt genau eine Akte an, zwei weitere Abrufe nichts |
| 4 Kunde und Mail-Art erkannt | ja (Kunde 10002, Art gesetzt) |
| 5 ähnliche Mail nur Vorschlag | eigene Akte, `aehnlich` zeigt die erste, prüfbedürftig |
| 6 + 14 Übernahme, zweiter Platz | PB übernimmt, MK erhält „schon übernommen von PB“ |
| 7 STEP/PDF/DXF unverändert | Bytes und SHA-256 gleich |
| 8 Angebot verknüpft | ja, nächste Aktion „Angebot … senden“ |
| 9 Versand übergeben | „Versand ausstehend“, nicht versendet; Outlook-Ordner „In Bearbeitung“ |
| 10 + 15 bestätigter Versand | versendet; Anfrage erledigt wie bisher; Outlook-Ordner „Erledigt“ |
| 11 ohne Wiedervorlage keine Frist | auch 60 Tage später nichts überfällig |
| 12 Kundenantwort | über In-Reply-To in derselben Akte, `antwort_offen`; nach Wiederöffnen „Rückmeldung des Kunden vom 03.12. bearbeiten“ ohne Frist |
| 13 Auftragsübergabe / Angebotsabschluss | Auftragsübergabe in M1–M5 geprüft; Abschluss nur im Konzept bewertet |
| 16 Verlauf, Zähler, Liste, Outlook-Ordner | Zähler = gefilterte Liste für alle sieben Filter, an beiden Plätzen; Verlauf an beiden Plätzen gleich |

Mit gezielten Abstürzen (echter Prozessabbruch per Kindprozess) wiederholt: F1–F7; mit Netzabbruch: E2E Schritt 2,
W1, W2b; parallel: F6, U2, M4.

## 5. Mehrplatz- und Ausfallbericht

| Lage | Ordnerablage (Betriebsart B) | Serverbetrieb (PostgreSQL zentral) | Notbetrieb (Spiegel, Ordner) |
|---|---|---|---|
| Absturz beim Anlegen | F1–F7: kein Verlust, Aufräumen fertigt fertig | F1–F7, W1, W2: kein Verlust | gleiche Ordnerlogik wie links |
| Verbindung weg beim Bestätigen | – | W2b: Vorbereitung bleibt, Akte vollständig | – |
| zwei Plätze räumen gleichzeitig auf | F6: jede Akte genau einmal | F6 | – |
| zwei Plätze übernehmen | E2E 6/14, U2 (12 Plätze) | E2E 6/14, U2 | – |
| Übergabe in Angebot über Fristende | U3, U5e | U3 | – |
| zwei Aufträge zu einem Angebot | M1 (Ordner, gleiche Sekunde und nacheinander) | M4 (6 Runden gleichzeitig) | – |
| Neustart / zweiter Platz sieht denselben Stand | A4, V9 | A4, V9 | A4 (Notbetrieb liest dieselbe Akte) |
| Abwesenheit am anderen Platz geändert | A6 (Takt 30 s) | A4 | – |

Nicht im Container prüfbar: echtes Netzlaufwerk (SMB, Sperrverhalten, Virenscanner), echter Server über das
Firmennetz, Rückübertragung nach echtem Notbetrieb mit Benutzern.

## 6. Leistungsbericht

Ausführlich: `C-2026-001_paket4_lasttest.md` (in #783). Kurzfassung:

- **Hardware**: Container in der Cloud, Intel Xeon 2,30 GHz, 4 virtuelle Kerne, 15,7 GB RAM, Linux 6.18,
  Python 3.12.3, PostgreSQL 16.15 lokal. Kein Netzlaufwerk, kein Virenscanner.
- **Outlook getrennt**: gemessen ist nur die Programmzeit mit dem nachgebauten Outlook. Die Zeit von Outlook/PowerShell
  (Mails auflisten und sichern) ist nicht enthalten und nur am Firmen-PC messbar.
- **Nachbau korrigiert**: der Nachbau holte beim Nachholen den ganzen Rückstau in einem Abruf; jetzt wie das Skript
  höchstens 50 Mails je Abruf. Frühere Rückstau-Zahlen waren dadurch zu günstig.
- **Befund P-2 (hoch bei Rückstau)**: die Doppelprüfung las je neuer Mail die Dateien aller Akten (Profil: 45 von 57 s).
  Behoben in #783 (Message-IDs je Akte und Stand gemerkt, Test L3).

| Messung (Ordner / Datenbank) | ohne P-2 | mit P-2 |
|---|---|---|
| 2.000er Rückstau gesamt | 77,6 s / 87,9 s | 15,0 s / 19,8 s |
| 10.000er Rückstau gesamt | 1.861 s / 1.689 s | 317 s / 281 s |
| 10.000er Rückstau, Abruf p50 / p95 / p99 | 9,1 / 17,3 / 18,3 s (Ordner) | 1,3 / 3,7 / 4,0 s (Ordner); 1,3 / 2,6 / 3,0 s (Datenbank) |
| je Mail p50 / p95 / p99 (10.000, mit P-2) | – | 11,9 / 21,0 / 29,2 ms (Ordner); 6,5 / 9,8 / 13,6 ms (Datenbank) |
| standard 50 Mails / 95 MB, Abruf | 0,8–1,3 s | 0,8–1,2 s |
| b 5 Mails × 2 × 9,5 MB, je Mail p95 | 41–64 ms | 44–63 ms |

10.000 Mails in 200 Abrufen vollständig, 0 Fehler, keine Mail doppelt. Höchster Speicher des Messprozesses 1,10 GB
(10.000 Akten und Anfragen-Seite geöffnet). F-1 (mehr Schritte beim Anlegen) kostet messbar nichts: 2.000er Rückstau
vor F-1 87,9 s, mit F-1 (ohne P-2) 77,6 s.

**P-3 offen (mittel)**: die Anfragen-Seite mit 10.000 gleichzeitig *neuen* Akten lädt 6,6 s, Suche 5,7 s,
„Wichtig zuerst“ 5,3 s. Im Alltag (einige hundert offene Anfragen) nicht spürbar; Folgeauftrag möglich.

## 7. Restrisiken

| Risiko | Stufe | Begründung / Abhilfe |
|---|---|---|
| Echtes Netzlaufwerk und Virenscanner verhalten sich anders als der Container (Umbenennen, Sperren) | hoch | F-1 fällt bei gesperrtem Umbenennen auf Datei-für-Datei zurück; Echttest an einem Firmen-PC nötig |
| Echtes Outlook (COM) nur nachgebaut | mittel | Abläufe über `outlook_nachbau.py`; Laufzeit und Sonderfälle von Exchange (z. B. wechselnde EntryIDs beim Archivieren) im Echttest bestätigen |
| PPEase meldet keinen Versand | mittel | nur Outlook „Gesendete Elemente“ bzw. Bestätigung von Hand belegt den Versand (E1) |
| Sehr großer Rückstau / sehr viele offene Akten (Abschnitt 6) | mittel | P-2 behoben (10.000 Mails 5 min); Seite mit 10.000 neuen Akten träge (P-3), Abruf läuft im Hintergrund |
| `_eingang_rest` wächst ohne automatisches Aufräumen | niedrig | gewollt (nichts automatisch löschen); IT-Handbuch beschreibt die Prüfung |
| Zähler der Arbeitsliste ohne Such-/Kundenfilter | niedrig | bewusst Gesamtstand; Entscheidung P4 |
| Wiederanlauf mit unvollständigem Import verknüpft das Angebot und meldet es | niedrig | Benutzer ergänzt Positionen; kein automatisches Nachholen (Gefahr doppelter Positionen) |
| Gesamtlauf im Container: `test_ansicht_gl`, `test_schnittkoerper`, `test_blech_zeichnen` rot | niedrig | auch auf main im Container rot (OpenGL/Umgebung), nicht durch diese Änderungen; CI grün |

Kritische Restrisiken: keine bekannt.

## 8. Listen

**Erledigt:** F-1, F-2, Konzept Angebotsabschluss, Prüfung 4.1–4.6, Ende-zu-Ende, Mehrplatz-/Ausfallbericht,
Leistungsbericht mit Befund P-2 (behoben in #783), Zähler „Erledigt“, 9 Codex-Befunde behoben, 4 begründet beantwortet, Anleitung und IT-Handbuch.

**Nicht erledigt:** keine Umsetzung des Angebotsabschlusses (wartet auf Freigabe); P-3 Anfragen-Seite mit sehr vielen
neuen Akten (Vorschlag Folgeauftrag).

**Nicht testbar im Container:** echtes Outlook, echtes PPEase, Netzlaufwerk mit Virenscanner, Firmenserver über das
Netz, Laufzeit auf den Firmen-PCs.

**Patrick-Entscheidung erforderlich:**

- P1 Konzept Angebotsabschluss E1–E6 (u. a. E2 Vorgabe-Wiedervorlage nach Versand, E5 neutrale Wartezeit statt
  sofort erledigt).
- P2 Merge von #786: von Patrick am 03.12. pauschal freigegeben („Alle fertigen PRs mergen“, „Konflikte lösen fertige
  mergen“).
- P3 `_eingang_rest`: weiterhin nie automatisch löschen (Empfehlung) oder nach Frist.
- P4 Zähler der Arbeitsliste: Gesamtstand je Filter (heute, Empfehlung) oder zusätzlich nach Suche/Kunde/Bearbeiter
  eingeschränkt.
