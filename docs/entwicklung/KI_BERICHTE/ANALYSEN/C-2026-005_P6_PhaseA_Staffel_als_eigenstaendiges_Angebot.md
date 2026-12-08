# C-2026-005 P6 – Phase A: Staffel als eigenständiges Angebot

Auftrag: Patrick, 06.12.2026 „ENTWICKLUNGSAUFTRAG C-2026-005 – P6“ (Controlled Development).
Stand der Analyse: main 0.9.664 (06.12.2026 08:10).
Ergebnis: Bericht, Konzepte und Umsetzungsplan. **Kein Code geändert. Stopp bis zu Patricks Freigabe.**

## 1. Ausgangslage

### 1.1 Was schon da ist (P1–P5)

| Paket | Stand | Inhalt |
|---|---|---|
| P1 | gemergt (#824, 0.9.656, Schema 111) | Stufe = Überlagerung des Hauptkopfs (B+). JSON `staffel_stufen.kopf`, Spalten `kennung`, `status`, `versand`, `kopf_vorlage` (leer). Prüfsumme mit allen eigenen Werten, Sperre über Versionsnummer. |
| P2 | gemergt (#827, 0.9.663) | Herkunft je Feld (wie Hauptangebot / individuell / berechnet), „Werte aus Hauptangebot übernehmen“ mit Vorschau, „Zurücksetzen“, Hinweis „Hauptangebot geändert“. |
| P3 | gemergt (#832, 0.9.664) | Reiter „Angebotsdaten“ mit 30 Kopffeldern je Stufe, Speichern mit Sperre. |
| P4 | #837 freigegeben, wartet auf die Merge-Reihe | Stufe rechnet auf den Cent wie ein Angebot mit denselben Werten (29 Felder geprüft, auch andere Maschine). Allgemeine Zusatzarbeiten je Stufe wählbar. |
| P5 | #847 Entwurf | Fracht je Stufe mit eigenem Ziel über denselben Frachtweg (Tarifkopie je Stufe). Ohne Berechnung ein Fehler statt eines falschen Preises. |

**Damit ist erledigt:** Auftragsteil 3 (Kopf je Staffel) zum größten Teil und Teil 4 (Vererbung, Herkunft). Die Rechnung
einer Stufe ist dieselbe wie die eines Angebots (Grundsatz „keine zweite Kalkulation“).

**Was fehlt:** Teil 5 (Lebenszyklus), 6 (Nummer), 7 (PDF), 8 (Versand), 9 (Auftrag), 10 (Vergleich) und 11
(Oberfläche). Die Spalten `kennung`, `status` und `versand` aus Schema 111 sind angelegt, werden aber noch nirgends
benutzt.

### 1.2 Was das normale Angebot heute kann

Das normale Angebot hat dafür schon eine vollständige Kette:

- **PDF:** `ausgabe.angebot` → `pdf.angebot_pdf`
- **Prüfung:** Angebots-Check `angebot_check.punkte`, Vier-Augen-Freigabe `_freigabe_vor_pdf`
- **Festschreiben:** `preise_festschreiben`
- **Versand:** Versandverlauf `versand_merken` (Datum, Netto, Datei, Kennwerte), E-Mail `angebot_mail` mit Outlook-Entwurf, Versandstatus „vorbereitet → bestätigt“ und Empfängern
- **Akte:** Angebotsakte
- **Vorgang:** Entwurf / Verschickt / Beauftragt / Abgelehnt, dazu Absagegrund
- **Auftrag:** Auftragsfenster mit Auftragsnummer, Liefertermin und Schritten nach dem Auftrag; Auftragsbestätigung
- **Fassungen:** `angebot_fassung`, gleiche Nummer mit -2, -3 …, die alte Fassung steht auf „Ersetzt“
- **Weitere:** Fassungsvergleich, Löschschutz, Anfrage-Verknüpfung (Anfrage wird mit bestätigtem Versand erledigt)

Der Auftrag verlangt ausdrücklich „keine parallele zweite Angebotsarchitektur“. Diese Kette ein zweites Mal für
`staffel_stufen` zu bauen (eigenes PDF, eigene Mail, eigener Status, eigener Verlauf, eigener Auftrag) wäre genau das.

## 2. Funktionsvergleich normales Angebot gegen Staffel

| Funktion | Angebot | Staffel heute | Lücke / Weg |
|---|---|---|---|
| Kopf (Konditionen, Lieferung, Kalkulation) | 67 Felder | 52 eigen, 14 gemeinsam, Nummer | fast vollständig, siehe Feldmatrix (Kap. 3) |
| Herkunft der Werte | – | ja (P2) | – |
| Rechnung | Kalkulation | gleiche Kalkulation (P4) | Sonderwerte „Erweitert“ (Kap. 5.4) |
| Fracht | Frachtweg mit Tarifkopie | gleicher Weg je Stufe (P5) | – |
| Allgemeine Zusatzarbeiten | ja | je Stufe wählbar (P4) | – |
| Alternativpositionen | ja (C-2026-007, #839 ff.) | nein | kommt über die Fassung mit (Kap. 5.6) |
| Angebotsnummer | Nummernkreis, eindeutig (Index) | keine | **fehlt** |
| Status / Vorgang | 4 Vorgänge + Ersetzt | Spalte leer | **fehlt** |
| Angebots-Check, Freigabe | ja | nein | **fehlt** |
| PDF | ja | nur als Zeile der Staffeltabelle im Haupt-PDF | **fehlt** |
| E-Mail, Versandstatus, Empfänger | ja | nein | **fehlt** |
| Versandverlauf, eingefrorener Stand | ja (Festschreiben, Fassungen) | nein | **fehlt** |
| Akte, interne Bemerkung | ja | Notiz der Stufe (Spalte `bemerkung`) | Akte fehlt |
| Auftragsübernahme, AB | ja | nein (Menge von Hand ändern) | **fehlt** |
| Fassungsvergleich | ja | nein | **fehlt** |
| Vergleich der Mengen | – | Staffelkurve (Preis, Gesamt, Gewinn, Marge), Übersicht je Stufe | Vergleichstabelle mit Unterschieden fehlt |

## 3. Feldmatrix (alle 67 Kopffelder, Stand main)

Patricks Auftrag nennt 48 Kopffelder. Heute sind es 67. Alle 67 sind in `staffeln.STUFE_KOPF_KLASSE` eingeordnet, ein
Test sichert das ab (P1).

| Gruppe | Felder | Eigen je Stufe | Erbt vom Haupt | Folgt Änderungen | Prüfsumme | PDF der Stufe |
|---|---|---|---|---|---|---|
| Nummer | nummer | nein: eigene Nummer `-S1` (Kap. 5.2) | Basis | – | nein | ja |
| Kunde, Varianten, Abruf, Materialvorgabe, Neu/Wiederholt | kundennr, kunde, varianten, material_vorgabe, abruf …(9), neuteile, wiederholt | nein (E4/E5) | ja | ja | ja (rechnend) | Kunde ja |
| Angebot | datum, bearbeiter, kundenreferenz, projekt, englisch, bemerkung | ja | ja | solange nicht eigen | nein (Text) | ja |
| Ansprechpartner, Lieferadresse | kunde_ansprech(_uid), lieferadresse, liefer_uid | ja | ja | ja | nein | ja |
| Lieferung | lieferzeit_art/_wert/_zusatz, teilbestell_vorbehalt | ja | ja | ja | nein | ja |
| Zahlung | zahlungsziel, skonto, skonto_tage, rabatt, mindestwert, mindestpreis_anwenden, frachtfrei_ab | ja | ja | ja | ja (außer Ziel/Tage) | ja |
| Fracht | fracht, fracht_modus, _umlage, _plz, _land, _km, _sendung, _auto | ja (P5) | ja | ja | ja | ja |
| Kalkulation | maschine, stange, gewinn(_material), Zuschläge, Rüsten, Programmierung, Faktor Laserzeit, Angebotsaufschlag, Eilzuschlag, Handling | ja | ja | ja | ja | über die Preise |
| Optionen | verpackung, zeugnis_31, einmal_zeile, bg_lose, muster_darstellung | ja | ja | ja | ja | ja |

Weitere Punkte aus Patricks Liste:

- **Gültigkeit:** Sie steht nicht im Kopf. Sie kommt aus den Einstellungen nach Werkstoff-Kategorie (`ausgabe.gueltigkeit_tage`). Die Stufe nutzt dieselbe Regel, ihr Ablauf zählt ab dem Datum der Stufe.
- **Währung, Rechnungsadresse:** Sie gehören zum Kunden und sind damit gemeinsam (E4).
- **Angebotsbedingungen, Kundentexte, rechtliche Texte:** Sie stehen in den Einstellungen bzw. im Briefkopf, für alle Angebote gleich und damit auch für die Stufe gleich.
- **Angebotsbezeichnung:** Dafür gibt es das Feld „Projekt / Bauvorhaben“.
- **Interne Bemerkung:** Die Spalte `bemerkung` der Stufe ist schon da (Notiz der Stufe).
- **Versandart:** Sie wird über die Fracht der Stufe festgelegt (P5).

**Ergebnis:** Kein wichtiges Kopffeld fehlt. Für P6 braucht es keine weiteren Kopffelder.

## 4. Kernfrage der Architektur

Für Lebenszyklus, Nummer, PDF, Versand und Auftrag gibt es zwei Wege.

**Weg 1: „Stufe bleibt Überlagerung“.** Alles läuft weiter über `staffel_stufen`: eigener Status, eigener
Versandverlauf, ein PDF-Weg für Stufen, Mail für Stufen, Auftrag aus der Stufe.

- Folge: Nummer, Check, Freigabe, Festschreiben, Fassung, Akte, Anfrage-Verknüpfung, Absage, Löschschutz und Abgleich (PG je PC) müssten alle ein zweites Mal entstehen und gepflegt werden.
- Das widerspricht dem Auftrag („keine zweite Angebotsarchitektur“).
- Fehler würden doppelt auftreten.

**Weg 2 (empfohlen): „Einzelangebot der Stufe“.** Bis zum ersten kaufmännischen Vorgang bleibt die Stufe eine
Überlagerung wie heute (B+, P1–P5). Mit „Als Einzelangebot erstellen“ entsteht daraus ein **echtes Angebot**:

- Es hat die Nummer `2026-00042-S2` und ist mit Hauptangebot und Stufe verknüpft.
- Inhalt: Kopf = Hauptangebot mit allen Werten der Stufe; Positionen mit den Mengen der Stufe; Materialpreise, Zukauf und Fracht der Stufe.
- Ab da gilt für dieses Einzelangebot die **vorhandene** Kette ohne neuen Code: PDF, Check, Freigabe, Mail, Versandverlauf, Akte, Vorgang, Auftrag, Auftragsbestätigung, Fassungen und Absage.

Das ist die Umsetzung von B+, die Patrick in Teil 4 selbst nennt: „Eine eigene Angebotsfassung erst bei einem
definierten kaufmännischen Vorgang erzeugen“. Neu gegenüber der Entscheidung E1 vom 04.12. ist nur der Zeitpunkt:
bisher war die echte Fassung erst beim Auftrag geplant, jetzt schon beim Erstellen des Einzelangebots. Nur so haben
PDF, Versand und Status jeder Stufe denselben sicheren Weg wie ein Angebot.

## 5. Konzepte

### 5.1 Architektur (Weg 2)

```
Hauptangebot 2026-00042 ── Reiter Staffeln ── Stufe S1 (Überlagerung, B+) ──[Als Einzelangebot erstellen]──► Angebot 2026-00042-S1
                                          ├── Stufe S2 (Überlagerung)       ──────────────────────────────► Angebot 2026-00042-S2 → PDF, Mail, Auftrag
                                          └── Stufe S3 (nur gerechnet)
```

- **Erzeugen:** in einer Transaktion `db.staffel_einzelangebot(stufe_id)`, aufgebaut auf `angebot_kopieren` mit fester Nummer, wie `angebot_fassung`. Dabei:
  - Kopf = `staffeln.stufe_kontext` (alle eigenen Werte, Fracht der Stufe, Zusatzarbeiten der Stufe).
  - Positionen: Stückzahl der Stufe; Sätze mit Satzmenge; nicht enthaltene Positionen inaktiv; Musterteile wie in der Stufe.
  - Je Position: Materialpreis der Stufe (`meterpreise`), Zukauf-EK/Blech- und Dreh-/Fräs-Richtpreis der Stufe.
  - Es werden keine gemeinsamen Daten geteilt (Kopie wie Fassung, Alternativen und Netze mit).
- **Prüfung beim Erzeugen:** Der Netto-Preis des Einzelangebots muss auf den Cent dem Staffelpreis der Stufe entsprechen. Stimmt er nicht, wird nichts angelegt und eine Meldung nennt die Abweichung.
- **Hauptangebot unverändert:** Es wird nur gelesen. Ein Test vergleicht den Fingerabdruck des Hauptangebots vorher und nachher.
- **Danach:** Bearbeitet wird im Einzelangebot (ein normales Angebotsfenster). Die Stufe im Hauptangebot zeigt Nummer, Status und Netto des Einzelangebots, ihre Felder sind gesperrt mit dem Hinweis „Einzelangebot S2 erstellt – Änderungen dort“.
  - Ändert sich das Hauptangebot, bekommt das Einzelangebot nichts automatisch: Ein versendeter Stand darf sich nie ändern.
  - Stattdessen gibt es einen Hinweis und „Neue Fassung aus Stufe“ → `2026-00042-S2-2` über die vorhandene Fassungslogik.

### 5.2 Nummern

- Kennung `S1`, `S2` … je Hauptangebot, fest ab der ersten Vergabe. Wird eine Stufe umsortiert oder gelöscht, ändert sich keine vergebene Kennung, und eine gelöschte Kennung wird nie neu vergeben.
- **Vergabe in einer Transaktion:** Die Zeile des Hauptangebots wird gesperrt (`FOR UPDATE` auf PostgreSQL), dann gilt höchste vergebene Kennung + 1. Dazu kommen zwei eindeutige Indizes:
  - `staffel_stufen(angebot_id, kennung)`
  - `angebote(nummer)` (gibt es schon)
- Bei einer gleichzeitigen Vergabe greift so der Index; der zweite Platz bekommt eine klare Meldung und versucht es erneut.
- Die Nummer des Einzelangebots ist `nummer_der_stufe(Haupt, Kennung)`. Ist die Nummer des Hauptangebots noch vorläufig, wird erst `nummer_endgueltig` verlangt (wie beim PDF).
- `fassung_nummer` zählt nur rein numerische Anhänge (`isdigit`), deshalb gibt es keinen Konflikt mit `-S1`.
- **Nebenbefund:** Die Stufennummer `nr` wird heute ohne Sperre vergeben (`MAX(nr)+1`). Das wird im selben Paket mit abgesichert.

### 5.3 Lebenszyklus und Status

Die vorhandenen Vorgänge werden genutzt, damit Angebotsübersicht, Auswertungen und Anfragen nichts Neues lernen
müssen.

| Patricks Zustand | Umsetzung |
|---|---|
| Entwurf | Stufe ohne Einzelangebot bzw. Einzelangebot mit Vorgang leer |
| In Prüfung / Freigegeben | vorhandene Vier-Augen-Freigabe und Angebots-Check des Einzelangebots |
| Versendet | Vorgang „Verschickt“ (PDF bzw. bestätigter Mail-Versand) |
| Rückfrage | **neu** (E10): Wiedervorlage mit Grund, gilt dann für alle Angebote |
| Angenommen / In Auftrag übernommen | Vorgang „Beauftragt“ mit Auftragsnummer |
| Abgelehnt | Vorgang „Abgelehnt“ mit Absagegrund |
| Abgelaufen | aus der Gültigkeit abgeleitet (der Angebots-Check kennt das schon) |
| Ersetzt | vorhandene Fassungslogik |

`staffel_stufen.status` speichert nur „Einzelangebot erstellt“. Angezeigt wird immer der Vorgang des verknüpften
Angebots: eine Quelle, keine doppelte Pflege.

### 5.4 Preise: Sonderwerte „Erweitert“

Ein paar Werte gibt es nur in der Staffel, nicht im Angebot (`STAFFEL_EXTRA`, wirken in der Preisschicht):

- Materialzuschlag, Verlust, Grundpreis
- Arbeitsgang
- Nebenkosten je Einheit und pauschal
- Staffelrabatt
- Zukauf-EK abweichend
- Preis von Hand je Einheit
- Mindestmarge der Staffel

Ein Einzelangebot kann sie nicht abbilden. Ohne Regel wäre sein Preis ein anderer als der Staffelpreis. Vorschlag (E9):

- Hat eine Stufe solche Werte, nennt „Als Einzelangebot erstellen“ sie mit einer klaren Meldung und legt nichts an.
- Der Benutzer überträgt sie in die normalen Felder (z. B. Gewinn, Angebotsaufschlag, Rabatt) oder entfernt sie.
- Ein „Preis von Hand je Position“ im Angebot wäre eine neue Funktion für alle Angebote. Das wäre ein eigenes Paket, nur wenn Patrick es möchte.

### 5.5 PDF und Versand

- **PDF:** Das Einzelangebot nutzt das normale Angebots-PDF. Neu ist nur eine Zeile unter dem Betreff: „Mengenstaffel S2 zu Angebot 2026-00042 (500 Stück)“. Deutsch und Englisch.
  - Die Staffeltabelle fehlt im Einzelangebot (eine Menge).
  - Ein Einzelangebot kann nie als Hauptangebot gedruckt werden: Nummer und Verknüpfungszeile sind fest.
- **Haupt-PDF:** unverändert mit Staffeltabelle (E12). Optional kann je Stufe mit Einzelangebot ein Verweis „siehe 2026-00042-S2“ erscheinen.
- **Mail:** vorhandenes `angebot_mail` des Einzelangebots. Betreff mit S-Nummer, nur das eigene PDF, eigener Versandverlauf und eigene Empfänger.
  - Die Anfrage des Hauptangebots wird mit dem bestätigten Versand der Stufe **nicht** automatisch erledigt (E11). Ein Hinweis nennt sie.
- Kein Versand zieht andere Stufen oder das Hauptangebot mit.

### 5.6 Auftragsübernahme

- **„Stufe beauftragen“** = Vorgang „Beauftragt“ des Einzelangebots, über das vorhandene Auftragsfenster mit Auftragsnummer, Liefertermin und Schritten. Damit ist alles im Auftrag: Positionen, Mengen, Material, Werkstoffe, Zusatzarbeiten, Kalkulationsgrundlagen (Zeitbasis), Fracht, festgeschriebene Preise und Konditionen.
- Gibt es noch kein Einzelangebot, legt „Beauftragen“ es zuerst an (Kap. 5.1) und fragt dann nach dem Auftrag.
- **Schutz gegen mehrere Stufen in einem Auftrag:** Ein Auftrag ist genau ein Angebot, also genau eine Stufe. Ist schon eine Stufe desselben Hauptangebots beauftragt, kommt eine Rückfrage: „S2 ist schon beauftragt. Wirklich zusätzlich S3?“, denn ein Teilauftrag ist möglich (E11).
- Hauptangebot und andere Stufen bleiben unverändert. Im Hauptangebot steht „Staffel S2 beauftragt (Auftrag …)“.
- Protokoll im Versandverlauf beider Angebote: Haupt mit Art „stufe_beauftragt“, Einzelangebot mit Herkunft.
- **Alternativpositionen (C-2026-007):** Sie werden beim Erstellen mitkopiert wie bei jeder Fassung und rechnen dann mit der Menge des Einzelangebots (Austauschlauf, vorhandener Weg).

### 5.7 Vergleichsansicht

Im Reiter Staffeln, neben „Kosten“, „Stangen“ und „Übersicht“, kommt ein Reiter „Vergleich“: eine Tabelle mit den
Stufen als Spalten.

- **Zeilen:** Menge, Preis je Stück, Gesamt netto, Selbstkosten, Deckungsbeitrag, Gewinn, Marge, Material, Fertigung, Zusatzarbeiten, Fracht, Lieferzeit, Zahlungsziel/Skonto, Lieferbedingung, Nummer und Status.
- **Unterschiede** zur gewählten Bezugsstufe in € und %, dazu Veränderung von Stückkosten und Marge.
- **Fehlende Werte:** Stufen ohne Preis oder mit Fehler zeigen „–“ und den Grund, nie einen geschätzten Wert. Die Werte kommen aus den gespeicherten Bausteinen der Stufen; es wird nichts neu gerechnet.
- Die Staffelkurve bleibt.

### 5.8 Oberfläche

**Tabelle der Stufen:** neue Spalten Nummer (`-S2`), Status (Farbe wie die Angebotsübersicht) und Netto. Eine
Knopfleiste über der Tabelle für die gewählte Stufe:

- „Als Einzelangebot erstellen“
- „Einzelangebot öffnen“
- „PDF“
- „E-Mail“
- „Beauftragen“
- „Neue Fassung aus Stufe“

Alles in einem Klick, ohne neue Fenster. Das Fenster der Stufe bleibt für die Bearbeitung vor dem Erstellen.

**Angebotsübersicht:** Einzelangebote stehen eingerückt unter ihrem Hauptangebot, über die Verknüpfung. Der
Filter „Staffel-Einzelangebote ausblenden“ ist anfangs aus.

### 5.9 Datenbank und Migration

- **Schema 112, nur additiv:**
  - `angebote.staffel_von` (JSON: `haupt_id`, `haupt_nummer`, `stufe_id`, `kennung`, `erstellt_am`, `preis_stufe`)
  - eindeutiger Index `staffel_stufen(angebot_id, kennung)` (Kennung leer ist erlaubt)
- **Rückwärtsverträglich:** Ältere Dateien bekommen leere Spalten. Bestehende Angebote und Stufen bleiben unverändert und rechnen bitgleich.
- **Sicherung, Abgleich, Austausch:** Ein Einzelangebot ist ein normales Angebot und läuft durch Sicherung, Wiederherstellung, Abgleich (PG je PC) und Austausch wie jedes Angebot. Die Verknüpfung läuft über die Nummer (`haupt_nummer`), weil IDs je PC verschieden sein können.
- **Zugangsrechte:** neue Schreibfunktionen in `zugang_rechte.py` mit demselben Recht wie „Angebot bearbeiten“ bzw. „Fassung anlegen“. Beauftragen braucht das Auftragsrecht.
- **Server:** nur Infrastruktur, rechnet nie. Die Rechnung des Einzelangebots läuft am Arbeitsplatz.

### 5.10 Performance

- Erstellen = eine Kopie in einer Transaktion (wie eine Fassung, gemessen im Test).
- PDF und Mail laufen erst auf Knopfdruck.
- Die Vergleichstabelle liest nur die gespeicherten Staffelergebnisse.
- Die Liste der Stufen holt Nummer und Status der Einzelangebote mit einer Abfrage je Hauptangebot.
- Die normale Angebotsbearbeitung ändert sich nicht. Hauptangebote ohne Einzelangebote haben null zusätzliche Abfragen.

## 6. Testmatrix (Auftragsteil 13)

| Nr. | Fall | Paket | Test |
|---|---|---|---|
| 1, 2 | geerbter / eigener Kopf | vorhanden | test_staffel_kontext, test_staffel_angebotsdaten |
| 3, 4 | Änderung Haupt / Stufe | vorhanden + P6-B | test_staffel_herkunft, neu: Einzelangebot bleibt nach Änderung des Hauptangebots |
| 5 | unterschiedliche Fracht | P5 | test_staffel_fracht_je_stufe |
| 6, 7 | Lieferzeit, Zahlung je Stufe | P6-B | neu: test_staffel_einzelangebot (Kopf im Einzelangebot und im PDF) |
| 8, 9 | eigene Nummern, parallele Vergabe | P6-A | neu: test_staffel_nummer (zwei Verbindungen, PostgreSQL) |
| 10 | eigene Fassungen | P6-B/E | neu: Fassung aus Stufe, `-S2-2` |
| 11 | PDF jeder Stufe | P6-C | neu: test_staffel_pdf (Text auslesen: Nummer, Verknüpfung, Menge, Preis = Staffelpreis) |
| 12 | Alternativpositionen in der Stufe | P6-B | neu, nach #839 ff. |
| 13, 14 | Mail, Versandprotokoll | P6-C | neu: Betreff, Anhang, Verlauf nur beim Einzelangebot |
| 15–17 | eine Stufe beauftragen, andere und Haupt unverändert | P6-D | neu: Fingerabdruck vorher/nachher |
| 18 | Vergleich | P6-E | neu: Werte = Bausteine, fehlende als „–“ |
| 19, 20 | Migration, Sicherung/Wiederherstellung | P6-A | neu: Schema 111 → 112, Sicherung mit Einzelangebot |
| 21 | Rechte | P6-A | test_zugang_rechte (R1) + Rollen |
| 22 | Regression | jedes Paket | test_staffelpreise, test_staffel_wie_angebot, test_regression_ergebnisse |
| 23 | Stufe = Einzelangebot auf den Cent | P4 + P6-B | test_staffel_einzelangebot_rechnung + Gleichheit beim Erstellen |

## 7. Risiken und Abhängigkeiten

1. **Preisgleichheit beim Erstellen:**
   - Sonderwerte „Erweitert“: Regel E9.
   - Stufen mit mehreren Mengenzeilen (Satz und Position gemischt).
   - Musterteile.
   - Mindestmarge der Staffel.
   - Abhilfe: Prüfung beim Erstellen. Ohne Gleichheit wird nichts angelegt.
2. **Versendeter Stand:** Das Einzelangebot darf sich nach dem Versand nie still ändern. Das ist über die vorhandene Fassungslogik gelöst, nicht über neue.
3. **Übersicht:** Viele Einzelangebote verlängern die Angebotsübersicht. Abhilfe: einrücken und Filter.
4. **Anfragen und Auswertungen:** Einzelangebote zählen in Angebots-Statistiken, z. B. Trefferquote. Vorschlag: In Auswertungen zählt ein Vorgang (Haupt + Stufen) einmal. Betroffen sind `auftrag_auswertung`, `vertrieb`, Verkaufsanalyse.
5. **Parallele Arbeit:** Alternativpositionen #839–#846 sind in der Merge-Reihe. P6-B baut nach deren Merge darauf auf. Fracht P3/P4 (C-2026-004) ändern `stufe_details` nicht.
6. **Versionen:** Jeder PR wird direkt vor dem Merge auf main+1 gezogen, Schema 112 bekommt nur dieses Paket.

## 8. Entscheidungen für Patrick

| Nr. | Frage | Empfehlung |
|---|---|---|
| **E7** | Wann entsteht das echte Einzelangebot? | **Beim Knopf „Als Einzelangebot erstellen“** (spätestens bei PDF, Mail oder Beauftragen). Damit gilt die ganze vorhandene Angebotskette. Bisher (E1) war das erst beim Auftrag geplant. |
| **E8** | Bearbeiten nach dem Erstellen | **Im Einzelangebot.** Die Stufe zeigt Nummer und Status, ihre Felder sind gesperrt. Änderungen am Hauptangebot gehen nur über „Neue Fassung aus Stufe“ hinein. |
| **E9** | Sonderwerte „Erweitert“ (Staffelrabatt, Preis von Hand, Nebenkosten …) | **Erstellen nur ohne diese Werte**, mit klarer Meldung, welche umzustellen sind. „Preis von Hand je Position“ wäre ein eigenes späteres Paket für alle Angebote. |
| **E10** | Zustände „In Prüfung“, „Rückfrage“ | **Vorhandene Vorgänge plus Freigabe und Check.** „Rückfrage“ als Wiedervorlage mit Grund für alle Angebote; kein eigener Statuskatalog nur für Stufen. |
| **E11** | Mehrere Stufen beauftragen, Anfrage | **Zweite Stufe nur mit Rückfrage** (Teilauftrag möglich). Der Versand einer Stufe erledigt die Anfrage nicht automatisch. |
| **E12** | Haupt-PDF | **Unverändert mit Staffeltabelle.** Ein Verweis auf vorhandene Einzelangebote ist optional. |

## 9. Umsetzungsplan (Phase B, nach Freigabe)

Jedes Paket bekommt einen eigenen PR mit Tests, Anleitung, Vorher-Nachher-Bildern, einer Zeitmessung und einem
KI-Code-Review (Codex). Version main+1 direkt vor dem Merge. Die Kette baut auf #837 (P4) und #847 (P5) auf.

| Paket | Inhalt | Umfang | hängt ab von |
|---|---|---|---|
| **P6-A** | Schema 112 (Verknüpfung, eindeutige Kennung), Kennung `S1…` sicher vergeben, Stufennummer mit Sperre, Rechte, Migrationstest | mittel | P5 |
| **P6-B** | „Als Einzelangebot erstellen“: Kopie mit Werten und Mengen der Stufe in einer Transaktion, Gleichheitsprüfung auf den Cent, Regel E9, Hauptangebot unverändert, Stufe gesperrt, „Neue Fassung aus Stufe“ | hoch | P6-A, #839 ff. |
| **P6-C** | PDF-Zeile „Mengenstaffel S2 zu …“ (deutsch/englisch), Mail-Betreff, Anfrage-Regel E11, Versandverlauf; Tests mit Text aus dem PDF | mittel | P6-B |
| **P6-D** | „Stufe beauftragen“ (Auftragsfenster), Schutz gegen zweite Stufe, Protokoll in beiden Angeboten, Anzeige im Hauptangebot | hoch (Auftrag) | P6-B |
| **P6-E** | Vergleichsreiter mit Unterschieden in € und %, ohne geschätzte Werte | mittel | P4 |
| **P6-F** | Oberfläche: Spalten Nummer/Status/Netto, Knopfleiste, Einrückung in der Angebotsübersicht, Auswertungen zählen einen Vorgang | mittel | P6-B…D |
| **P6-G** | Abschluss: Anleitung, Gesamttest Migration/Sicherung, Leistungsmessung mit 20 Stufen, UI-Rundgang, Abnahmeliste | gering | alle |

P6-E kann parallel zu P6-A laufen, weil es nur liest.

**Hochrisiko:** P6-B (Kopie mit Preisgleichheit) und P6-D (Auftrag). Für beide stelle ich vor dem Code den genauen
Ablauf im PR-Text vor.
