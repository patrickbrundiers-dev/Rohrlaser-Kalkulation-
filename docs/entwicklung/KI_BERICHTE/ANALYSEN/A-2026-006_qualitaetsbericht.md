# QUALITÄTSBERICHT A-2026-006: Anfrageerkennung (Stand P5, 0.9.651)

Auftrag A-2026-006, Freigabe Patrick 03.12.2026 („Plan freigegeben alle Empfehlungen“). Analyse und Plan:
[A-2026-006_anfrageerkennung.md](A-2026-006_anfrageerkennung.md). Alle Daten in diesem Bericht sind erfunden; es gibt
keine Kundendaten im Repository.

## 1. Ergebnis

| Messung | Vorher (Analyse, `9cf780f`) | Nach P0 (0.9.631) | Jetzt (P5) |
|---|---|---|---|
| Prüfskript `werkzeuge/audit_anfrageerkennung.py` (36 Fälle) | 6 ok | 32 ok | **36 ok** |
| Referenzfälle `werkzeuge/anfrage_kennzahlen.py` (20 Fälle): falsch-sicher | – | – | **0** |
| Erfundene Mails `tests/test_mail_fundstellen.py`: Trefferquote | 91,0 % | 91,0 % | 91,0 % |

Ziel Nummer eins aus dem Plan (6.4) ist erreicht: **kein falscher Wert ohne Hinweis** in den Referenzfällen.

## 2. Kennzahlen je Feld (Referenzfälle)

`python werkzeuge/anfrage_kennzahlen.py`

| Feld | richtig | falsch-sicher | gelb, aber falsch | fehlt | zu viel |
|---|---|---|---|---|---|
| Stückzahl | 13 | 0 | 0 | 0 | 0 |
| Werkstoff | 20 | 0 | 0 | 0 | 0 |
| Zusatzarbeiten | 6 | 0 | 0 | 0 | 0 |
| nicht zugeordnete Anforderungen | 2 | 0 | 0 | 0 | 0 |

Die Referenzfälle sind bewusst schwer gewählt (Staffel, Satzbezug, „4 x M8“, „nicht 1.4571“, nur „Edelstahl“,
Änderungsmail, Verneinung, Zustand, „lackiert RAL 9005“, Umfang „nur Pos. 2“, Revision im Dateinamen). Sobald
Patrick anonymisierte echte Fälle liefert (F6), kommen sie in `tests/daten/a2026006_faelle.json`; die Zahlen werden
dann neu erhoben. Auf echten Anfragen läuft die Schattenauswertung nur lokal mit
`werkzeuge/trefferquote_anfragen.py` (nichts verlässt den Rechner).

## 3. Tests je Paket

| Paket | Version | Test |
|---|---|---|
| P0 | 0.9.631 | `tests/test_anfrage_p0.py` |
| P1 Herkunftsmodell | 0.9.647 | `tests/test_anfrage_befund.py`, `tests/test_anfrage_import_master.py` |
| P2 Tabellen/Mengen | 0.9.648 | `tests/test_anfrage_p2.py` |
| P3 Anforderungen | 0.9.649 | `tests/test_anfrage_p3.py` |
| P4 Mailverlauf/Werte/Kennzahlen | 0.9.650 | `tests/test_anfrage_p4.py` |
| P5 Anfrageprüfer | 0.9.651 | `tests/test_anfrage_p5.py` |

Alle in `tests/alle.py`. Unverändert grün: die 44 Tests mit dem STEP-Prüfdialog, `test_formular_tabelle`,
`test_zeichnung_formular_auslesen`, `test_zusatz_erkennung`, `test_ki_auslesen`, `test_mail*`, `test_pdf_art`.

## 4. Grenzen (bekannt, mit Absicht)

- Positionsnummern des Kunden („nur Pos. 2“) filtern nicht automatisch: unsere Positionen sind anders nummeriert;
  der Umfang steht am Vorschlag. Artikelnummern („nur MG-02“) filtern.
- „verzinken“ ohne Feuer/galvanisch wird nicht geraten, sondern als mehrdeutig gemeldet.
- Eine Werkstoffgruppe („Edelstahl“) wird nie in einen Werkstoff übersetzt.
- Lernen je Erkennungsfeld ist nicht gebaut (siehe Analyse Abschnitt 10, P4).

## Anhang: Prüfskript

`python werkzeuge/audit_anfrageerkennung.py --md`

| ID | Bereich | Beispiel | Ist (heute) | Soll | Bewertung |
|---|---|---|---|---|---|
| S1 | Spalte | „Material“ | 'werkstoff' | werkstoff | ok |
| S2 | Spalte | „Material-Nr.“ | 'artikel' | artikel | ok |
| S3 | Spalte | „Materialnummer“ | 'artikel' | artikel | ok |
| S4 | Spalte | „Mat.-Nr.“ | 'artikel' | artikel | ok |
| S5 | Spalte | „Werkstoff-Nr.“ | 'werkstoff' | werkstoff | ok |
| S6 | Spalte | „Material grade“ | 'werkstoff' | werkstoff | ok |
| S7 | Spalte | „Qty.“ | 'menge' | menge | ok |
| S8 | Spalte | „Menge (Stk)“ | 'menge' | menge | ok |
| S9 | Spalte | „Rev.“ / „Index“ | ('revision', 'revision') | revision (Spalte fehlt im Modell) | ok |
| S10 | Spalte | „Länge“ | 'laenge' | laenge (Spalte fehlt im Modell) | ok |
| T1 | Tabelle | zweiter Tabellenkopf auf derselben Seite (Baugruppe B, Pos. 3 MG-03) | [('MG-01', 'S235JR', '10'), ('MG-02', 'S355J2H', '20'), ('MG-03', 'S235JR', '5')] | MG-01, MG-02 und MG-03; Zwischenzeile nicht als Position | ok |
| T2 | Tabelle | Kopf „Pos. \| Mat.-Nr. \| Werkstoff \| Qty.“ | [('MG-01', 'S235JR', '10')] | eine Position MG-01, S235JR, 10 | ok |
| T3 | Tabelle | Kopf „Menge (Stk)“ | [('MG-01', 'S235JR', '10')] | Werkstoff S235JR, Menge 10 (getrennt) | ok |
| M0 | Menge | „MG-01 Rohr 40x40x3 S235 25 Stk“ | {'MG-01.stp': (25, True)} | 25 sicher | ok |
| M1 | Menge | „MG-01 Angebot für 10/25/50 Stück“ | {'MG-01.stp': (10, False)} | Staffel 10/25/50, keine sichere Einzelmenge | ok |
| M2 | Menge | „MG-01 Rohr 40x40x3 1250 mm, 4 x M8“ (keine Menge genannt) | {} | keine Menge (4 = Anzahl Gewinde) | ok |
| M3 | Menge | „MG-01 10 Stk je Satz, 4 Sätze“ | {'MG-01.stp': (10, False)} | nicht sicher, Hinweis Satzbezug (10 je Satz × 4 = 40) | ok |
| M4 | Menge | „MG-01 je 2 Stück pro Baugruppe, 15 Baugruppen“ | {'MG-01.stp': (2, False)} | nicht sicher, Hinweis Baugruppenbezug (2 × 15 = 30) | ok |
| M5 | Menge | „MG-01 Rohr Ø48,3x2,6 600 10“ | {'MG-01.stp': (10, False)} | 10 prüfen (600 = Länge) | ok |
| ST1 | Staffel | „Bitte Preise für 10, 25, 50 Stk“ | [10, 25, 50] | [10, 25, 50] | ok |
| ST2 | Staffel | „Pos. 1: Rohr 40x40x2, 25 Stk⏎Pos. 2: Rohr 30x30x2, 10 Stk“ | [] | [] (keine Staffel, zwei Positionen) | ok |
| W1 | Werkstoff | STEP-Material S235JR vorbelegt, Formular-Tabelle nennt 1.4301 | {'_werkstoff': '1.4301', '_werkstoff_step': 'S235JR', '_werkstoff_text': 'Werkstoff laut STEP: S235JR', '_werkstoff_vor': 'S235-10219', '_werkstoff_auto_vor': 'STEP', '_werkstoff_widerspruch': 'STEP: S235-10219', '_werkstoff_quelle': 'Anfrageformular Anfrage.pdf Pos. 1', '_werkstoff_kunde': '1.4301'} | Formularwert sichtbar + Widerspruch STEP ↔ Formular | ok |
| W2 | Werkstoff | Werkstoff vorbelegt (STEP bzw. EK-Vorwahl), Zeichnung nennt 1.4301 | {'_werkstoff': '1.4301', '_werkstoff_vor': 'S235-10219', '_werkstoff_auto_vor': 'EK-Einkauf', '_werkstoff_widerspruch': 'EK-Einkauf: S235-10219', '_werkstoff_quelle': 'Zeichnung MG-01.pdf S. 1', '_werkstoff_kunde': '1.4301'} | Widerspruch Vorbelegung ↔ Zeichnung sichtbar | ok |
| W3 | Werkstoff | Mail: „Werkstoff 1.4301 (nicht 1.4571!)“ | ('1.4301', '1.4301') | 1.4301, ausgeschlossen 1.4571 | ok |
| W4 | Werkstoff | Mail: „Material: Edelstahl“ | (None, 'Edelstahl') | Gruppe Edelstahl, mehrdeutig (Rückfrage) | ok |
| W5 | Werkstoff | Mail neu „1.4301“, ältere Mail „S235JR“ (mail_fundstellen.zusammen) | [('1.4301', 'Mail 03.12.', ['Mail 01.12.: S235-10219'])] | 1.4301 gilt (neueste), S235JR als Widerspruch mit Datum sichtbar | ok |
| W6 | Werkstoff | Text ohne STEP: „Rohr 40x40x3 S235 oder 1.4301, 10 Stk“ (ki_auslesen.anfrage) | [None] | mehrdeutig, kein Werkstoff gewählt | ok |
| Z0 | Zusatz | Position: „nicht verzinkt“ | [] | [] | ok |
| Z1 | Zusatz | Position: „Feuerverzinken ist nicht erforderlich“ | [] | [] (nachgestellte Verneinung) | ok |
| Z2 | Zusatz | Position: „Rohre sind bereits verzinkt (Sendzimir)“ | [] | Zustand, keine Forderung | ok |
| Z3 | Zusatz | Mail: „Bitte richten Sie Ihr Angebot an Frau Muster“ | [] | [] | ok |
| Z4 | Zusatz | Position: „lackiert RAL 9005“ | [] | unbekannte Anforderung „Lackieren“ (+RAL), nicht Pulverbeschichten | ok |
| Z5 | Zusatz | Position: „Bitte nur Pos. 2 feuerverzinken“ | [('Feuerverzinken', 'nur Pos. 2')] | Feuerverzinken, Umfang Pos. 2 | ok |
| Z6 | Zusatz | Mail-Hinweis: „Bitte NICHT verzinken“ (mail.zusatz_erwaehnt) | [] | [] (verneint) | ok |
| Z7 | Zusatz | Mail-Hinweis: „Pulverbeschichtung entfällt“ | [] | [] (verneint) | ok |
| K1 | Länge | Position nach 16.000 Zeichen Mailverlauf (Regeln, ohne KI) | 1 | 1 Position (oder Hinweis „Text gekürzt“) | ok |

36 Fälle: 36 ok, 0 FEHLER, 0 LUECKE
