# ANALYSEBERICHT A-2026-006: Anfrageerkennung grundlegend verbessern (Phase 0)

| Feld | Inhalt |
|---|---|
| Auftragsnummer | A-2026-006 (Auftrag Patrick 03.12.2026, „Anfrageerkennung grundlegend verbessern“) |
| GitHub-Issue | – (Auftrag als Datei im Projekt-Thread) |
| Bereich / Risikostufe | Anfrageimport, Formular-/Mail-/Zeichnungs-/STEP-Erkennung, Prüfdialog / **hoch** (Werte gehen in die Kalkulation) |
| Analysiert von / am | Claude / 03.12.2026 |
| Stand des Codes | `main` Commit `9cf780f` (Merge #778), Version 0.9.619 |

**Nur Analyse.** Kein Programmcode geändert. Neu sind nur dieser Bericht, das Prüfskript
`werkzeuge/audit_anfrageerkennung.py` und der Test `tests/test_anfrage_spalte_material.py`. Umsetzung erst nach
Patricks Freigabe (Abschnitt 8).

## 1. Fragestellung und Umfang

Lieferung „vor der Implementierung“ aus Abschnitt 14 des Auftrags:

1. geprüfter Commit → Abschnitt 2,
2. alle Erkennungswege und Übergabepunkte → Abschnitt 3,
3. Nachweis oder Entwarnung zur Spalte `Material` → Abschnitt 4.1,
4. Beispiele für Mengen-, Werkstoff- und Zusatzarbeits-Risiken → Abschnitt 4,
5. Ist-Datenfluss bis zum Prüfdialog → Abschnitt 3.2,
6. Vorschlag gemeinsames Anforderungsmodell → Abschnitt 5,
7. Test- und Metrikplan → Abschnitt 6,
8. priorisierter Umsetzungsplan → Abschnitt 7.

## 2. Vorgehen und geprüfter Stand

- Der Auftrag nennt Revision `43670a2f`. Auf `main` liegen seitdem 7 Commits (bis `9cf780f`, Halfenschiene und
  Supportpaket). Sie ändern **keine** der geprüften Erkennungsdateien:
  `git diff 43670a2f 9cf780f -- formular.py mail.py mail_fundstellen.py ki_auslesen.py zusatz_erkennung.py
  step_material.py anfrage_vorab.py` ist leer. Die Befunde gelten für beide Stände.
- Gelesen: `formular.py`, `pdf_art.py` (Übergabe an die Messwerte), `mail.py` (Werkstoff, Staffel, Zusatz),
  `mail_fundstellen.py`, `anfrage_erkennung.py`, `anfrage_art.py`, `ki_auslesen.py`, `zusatz_erkennung.py`,
  `step_material.py`, `erp_anlegen.vorauswahl`, die Import-Kette in `angebot_fenster.py` (STEP messen bis Prüfdialog),
  die Werkstoff-Anzeige in `step_dialog.py`, `anfrage_lernen.py`, `werkzeuge/trefferquote_anfragen.py`.
- Nachweis: `python werkzeuge/audit_anfrageerkennung.py` ruft die **vorhandenen** Funktionen mit 36 kleinen,
  erfundenen Beispielen auf (Werkstoffe und Zusatzarbeiten aus den mitgelieferten Beispieldaten, ohne Datenbank, Qt,
  Netz oder Sprachmodell) und vergleicht Ist und Soll. Ergebnis auf `9cf780f`: **6 ok, 19 FEHLER, 11 LÜCKE.**
  Das Skript ist die Ausgangsmessung: jede Korrektur muss ihren Fall auf „ok“ bringen.

## 3. Erkennungswege und Datenfluss (Ist)

### 3.1 Erkennungswege und Übergabepunkte

| Nr. | Weg | Modul / Funktion | Liest | Ergebnis / Übergabe | Sicherheit heute |
|---|---|---|---|---|---|
| E1 | Mail-Kopf | `mail.lesen`, `mail.neuester_teil`, `anfrage_kunde` | .msg/.eml, Weiterleitungen, ZIP | Text, Anhänge, Absender | – |
| E2 | Mail-Werte | `mail_fundstellen.auslesen/zusammen` (nutzt `mail.termin/werkstoff/staffel_mengen/zusatz_erwaehnt`, `formular.anfragenummer/kunde`) | Mailtext, Betreff | Anfrage-Nr., Kunde, Termin, Werkstoff, Staffel, Zusatz mit Fundstelle | sicher / prüfen / unsicher |
| E3 | Mail-Art, Technik | `anfrage_art.einordnen/technik` | Mailtext, Dateinamen | Mail-Art, Sachgebiet, Abmessung, Menge, Revision … | sicher / wahrscheinlich / unklar |
| E4 | Anzeige Anfrage | `anfrage_erkennung.erkannt/fehlt` | E2 | „Was fehlt“, Rückfrage-Text | wie E2 |
| E5 | PDF einordnen | `pdf_art.lesen` (pypdfium2, `ocr.py` Tesseract) | PDF, Scan, Bild | je Seite Formular / Zeichnung / unklar, Text, Segmente | – |
| E6 | Formular-Tabelle | `formular.tabelle` (`_zeilen`, `_spalte`, `_woerter`) | Textstücke mit Lage | Zeilen {pos, artikel, werkstoff, menge, me, bezeichnung, bemerkung} | – |
| E7 | Stückzahl | `formular.stueck_aus` (Tabelle, sonst `stueckzahlen` je Zeile, Grundnummer/Revision) | E5/E6, Mailtext | {Teil: (Menge, sicher)} + Fundstelle, Widerspruch | sicher / unsicher |
| E8 | Werkstoff je Teil | `formular.werkstoff_je_teil` → `mail.werkstoff` | Werkstoffspalte bzw. Zeile | {Teil: (Werkstoff-ID, Quelle)} | nur eindeutig |
| E9 | Bearbeitung je Teil | `formular.hinweise_je_teil`, `staffel_je_teil` | Bezeichnung/Bemerkung der Zeile | Text an `_zeichnung_text`, Staffel | gelber Vorschlag |
| E10 | Zeichnung | `pdf_art.zeichnung_zu_teilen` (Schriftfeld, Stückliste) | Zeichnungsseiten | Stück, Werkstoff, Text, Stück je BG | gelb, Formular geht vor |
| E11 | STEP-Werkstoff | `step_material.anwenden` | Material-Einträge der STEP | `_werkstoff` (vorbelegt!), `_werkstoff_text` | eindeutig, sonst Hinweis |
| E12 | EK-Vorwahl | `erp_anlegen.vorauswahl` | EK-Statistik je Profil | `_werkstoff` (vorbelegt!), `_werkstoff_text` | Statistik |
| E13 | Importprofil | `importprofil.anwenden/vorgaben` | Kundenprofil | Artikel aus Bauteilname, Werkstoff-Vorgabe, Zusatz für alle | Vorgabe |
| E14 | Geometrie | `bauteil_analyse`, `zusatz_erkennung.geometrie`, `verbindungselemente.vorschlaege` | Messwerte | Kategorie/Merkmale/Konfidenz, Nietmutter aus Sechskantloch | Konfidenz, gelber Vorschlag |
| E15 | Zusatzarbeiten | `zusatz_erkennung.treffer/erkannt/text_merken` | Bezeichnung, Artikel, STEP-Name, gemerkter Mail-/Zeichnungstext | `arbeitsgaenge.erkannt`, gelb bis Übernehmen | Vorschlag |
| E16 | Zeichnungshinweise | `zeichnung_hinweise.lesen` | Zeichnungs-/Zeilentext | Gewinde, Senkung, Flowdrill, Nietmutter, Anzahl | gelber Vorschlag |
| E17 | Lokale KI | `ki_auslesen` (`modell_json`, `anfrage`, `zeichnung_werte`, `zusatz_ki`, `import_pruefen`), `anfrage_ki_lokal` | Text (max. 8.000 Zeichen ans Modell) | Ergänzungen nur mit wörtlicher Fundstelle | Vorschlag |
| E18 | Anfrage ohne STEP | `ki_auslesen.anfrage`, `anfrage_ohne_step`, `wiederholanfrage` | Mail-/PDF-Text | Positionsentwürfe (Profil, Länge, Menge, Werkstoff) | Vorschlag |
| E19 | Staffel anlegen | `angebot_fenster._staffel_aus_anfrage` → `staffeln.aus_anfrage` | E9 (sicher je Teil) **oder** `mail.staffel_mengen` | **legt Stufen automatisch an** | Regel 17.11.: nur sicher erkannte |
| E20 | Lernen | `anfrage_lernen` (Rückmeldungen, Schattenmodell, Freigabe) | Korrekturen im Programm | Mail-Art-Modell; Felder nur ausgewertet | Admin-Freigabe |

### 3.2 Datenfluss bis zum Prüfdialog

```mermaid
flowchart TD
  M[Mail .msg/.eml] --> E1[E1 mail.lesen / neuester_teil]
  E1 --> E2[E2 mail_fundstellen] --> E4[E4 Anzeige Anfrage: erkannt / fehlt]
  E1 --> E3[E3 anfrage_art]
  E1 -->|Anhänge| E5[E5 pdf_art.lesen + OCR]
  E5 -->|Formularseiten| E6[E6 formular.tabelle]
  E5 -->|Zeichnungsseiten| E10s[Schriftfeld / Stückliste]
  S[STEP-Dateien] --> MESS[STEP messen] --> MW[(messwerte je Körper)]
  MW --> E13[E13 importprofil] --> E11[E11 step_material: setzt _werkstoff] --> E12[E12 EK-Vorwahl: setzt _werkstoff]
  E1 -->|Mailtext| WSM[mail.werkstoff = Vorgabe für alle Teile]
  E12 --> PA[pdf_art.anwenden]
  E6 --> PA
  E1 -->|Mailtext als Formular| PA
  E10s --> PA
  PA -->|E7 Stück, E8 Werkstoff nur wenn _werkstoff leer, E9 Bearbeitung, E10 Zeichnung| MW
  WSM --> PD
  MW --> PD[Prüfdialog step_dialog: gelb = aus Formular/Zeichnung]
  PD -->|Übernehmen| POS[(Positionen)]
  POS --> E15[E15 zusatz_erkennung: gelbe Vorschläge]
  POS --> E19[E19 Staffel-Stufen automatisch]
  E1 -.->|optional, nur lokal| E17[E17 ki_auslesen]
  E17 -.-> PD
```

Wesentlich für die Befunde: Werkstoff wird an **vier** Stellen unabhängig gesetzt (Mail-Vorgabe, STEP, EK-Vorwahl,
Formular/Zeichnung). Wer zuerst `_werkstoff` setzt, gewinnt; nur Formular und Zeichnung tragen eine Quelle
(`_werkstoff_quelle`), und nur dann wird ein Widerspruch geprüft (Befund W1/W2).

## 4. Befunde (nachgewiesen)

Alle Fälle sind mit `python werkzeuge/audit_anfrageerkennung.py` nachstellbar (ID in Klammern). „Sicher“ heißt im
Programm: kein gelber Hinweis im Prüfdialog, der Wert wird beim Übernehmen ohne eigenen Blick übernommen.

### 4.1 Spalte „Material“ (Auftrag 3.1): **Entwarnung, aber Lücken in der Spaltenliste**

Die vermutete Fehlzuordnung tritt **nicht** auf. Der Artikel-Ausdruck in `formular.SPALTEN` verlangt hinter
`material` eine Nummer (`nr|nummer|no|number`); `re.fullmatch` lässt „Material“ allein daher erst beim Werkstoff
zu. Nachweis: `tests/test_anfrage_spalte_material.py` (17 Köpfe, Tabelle mit beiden Spalten, Kette bis
`werkstoff_je_teil` und `stueck_tabelle`), S1–S3 ok.

Echte Lücken derselben Stelle: Köpfe, die gar nicht erkannt werden.

| ID | Kopf | heute | Folge |
|---|---|---|---|
| S4 | `Mat.-Nr.` | keine Spalte | T2: mit `Qty.` zusammen gar keine Tabelle |
| S5 | `Werkstoff-Nr.` | keine Spalte | Werkstoffnummern bleiben ungelesen |
| S6 | `Material grade` | keine Spalte | englische Listen |
| S7/S8 | `Qty.`, `Menge (Stk)` | keine Spalte | T3: die Menge landet in der Nachbarspalte („S235JR 10“ als Werkstoff) |
| S9/S10 | `Rev.`/`Index`, `Länge` | im Modell gar nicht vorhanden | Revision und Länge je Zeile gehen verloren |

Ursache: ein `fullmatch` je Kopf auf eine feste Liste, ohne Normalisierung von Klammern, Einheiten und Punkten und
ohne „nicht eindeutig“. Die Reihenfolge ist für die heutigen Muster unkritisch, wird es aber bei jeder Erweiterung
(Abschnitt 7, P0-4: Regeln je Spalte mit Punkten statt Reihenfolge).

### 4.2 Tabellen über die Lage (Auftrag 3.2)

- **T1 FEHLER:** zweiter Tabellenkopf auf derselben Seite (Baugruppe B): `tabelle()` bricht beim wiederholten Kopf
  ab (`break` nach der ersten Tabelle je Seite). MG-03 fehlt in der Tabelle, die Zwischenzeile „Baugruppe B“ wird
  als Position mit Artikel „B“ gelesen.
- **T2/T3:** siehe 4.1.
- `_woerter()` schätzt die Lage eines Worts bei über Spalten laufenden Textstücken linear nach Zeichenzahl (Näherung
  bei Proportionalschrift und OCR). Kein Fehlerfall gebaut, bleibt Risiko für P2.

### 4.3 Stückzahlen (Auftrag 3.3)

| ID | Zeile | heute (Menge, sicher) | Soll | Ursache |
|---|---|---|---|---|
| M0 | `MG-01 Rohr 40x40x3 S235 25 Stk` | (25, sicher) | ok | – |
| **M1** | `MG-01 Angebot für 10/25/50 Stück` | **(50, sicher)** | Staffel, keine sichere Einzelmenge | `STUECK` greift „50 Stück“, bevor die Staffel geprüft wird |
| **M2** | `MG-01 Rohr 40x40x3 1250 mm, 4 x M8` | **(4, sicher)** | keine Menge | `STUECK` akzeptiert `x` als Einheit: „4 x M8“ = 4 Stück |
| **M3** | `MG-01 10 Stk je Satz, 4 Sätze` | **(10, sicher)** | 40 bzw. „10 je Satz“, prüfen | kein Bezug Satz/BG |
| **M4** | `MG-01 je 2 Stück pro Baugruppe, 15 Baugruppen` | **(2, sicher)** | 30 bzw. „2 je BG“, prüfen | wie M3 |
| M5 | `MG-01 Rohr Ø48,3x2,6 600 10` | (600, unsicher) | 10, prüfen | Länge ohne „mm“ nicht erkannt |

M1–M4 sind die schwersten Befunde dieses Berichts: eine **falsche Menge als sicher**, also ohne gelben Hinweis.
Positiv: Widersprüche zwischen Quellen (`stueck_aus`, `mails_vergleichen`) und Revisionen bei Grundnummern werden schon
heute als unsicher markiert.

### 4.4 Staffel aus der Mail (wird automatisch angelegt)

- **ST2 FEHLER (P0):** `mail.staffel_mengen("Pos. 1: Rohr 40x40x2, 25 Stk⏎Pos. 2: Rohr 30x30x2, 10 Stk")` liefert
  `[2, 25]`: die Wandstärke „2“ aus „40x40x2“ und die Menge „25“ gelten als Staffel. Dieser Wert geht über
  `angebot_fenster._staffel_aus_anfrage` in `staffeln.aus_anfrage` und **legt im neuen Angebot Stufen an**
  (Regel 17.11. „sicher erkannte Staffeln direkt anlegen“), und `anfragen.py` meldet „werden als Staffel-Stufen
  angelegt“. Ursache: der Ausdruck `STAFFEL` schließt ein vorangehendes `x` (Abmessung) nicht aus.
- ST1 (`Bitte Preise für 10, 25, 50 Stk`) ok.

### 4.5 Werkstoff (Auftrag 3.4)

| ID | Fall | heute | Soll |
|---|---|---|---|
| **W1** | STEP-Material S235JR vorbelegt, Formular-Tabelle nennt S355J2H | `_werkstoff` bleibt S235, Formularwert **verworfen**, kein Hinweis | Kundenangabe sichtbar, Widerspruch |
| **W2** | Werkstoff vorbelegt (STEP oder EK-Vorwahl), Zeichnung nennt S355J2H | kein `_werkstoff_zeichnung`, kein Hinweis | Widerspruch sichtbar |
| W3 | Mail „Werkstoff 1.4301 (nicht 1.4571!)“ | mehrdeutig (sicher, aber Verneinung nicht verstanden) | 1.4301 |
| W4 | Mail „Material: Edelstahl“ | nichts erkannt | Gruppe Edelstahl → Rückfrage |
| **W5** | neue Mail 1.4301, ältere Mail S235JR | nur 1.4301, ältere Angabe **still verworfen** | Widerspruch mit Datum/Absender |
| **W6** | Text ohne STEP: „Rohr 40x40x3 S235 oder 1.4301“ | S235 gewählt (erster Treffer) | mehrdeutig, keiner gewählt |

Ursache W1/W2: `step_material.anwenden` und `erp_anlegen.vorauswahl` setzen `_werkstoff` **ohne**
`_werkstoff_quelle`. `pdf_art.werkstoff_setzen` überspringt danach jedes Teil mit `_werkstoff`, und
`zeichnung_zu_teilen` prüft einen Widerspruch nur, wenn `_werkstoff_quelle` gesetzt ist. Damit überstimmt eine
STEP-Materialangabe oder eine **EK-Statistik** die ausdrückliche Werkstoffangabe des Kunden im Formular, und der
Prüfdialog zeigt nichts davon. Ebenso gewinnt die STEP-Angabe gegen einen eindeutig in der Mail genannten Werkstoff
(`step_dialog` nimmt `m.get("_werkstoff", werkstoff)`), und bei einem Werkstoff aus der Mail werden Zeichnungen gar
nicht mehr auf Werkstoff gelesen (`ws_zeilen = None if ws_aus_mail`). Das widerspricht direkt Auftrag 3.4
(„Vorgabe darf eine widersprüchliche Zeichnungsangabe nicht unbemerkt überstimmen“).

Die Gleichwertigkeitsliste `werkstoff_namen` (MAT-015) wird von Mail, Formular, Zeichnung (alle über
`mail.werkstoff`) und STEP (`step_material.vorschlag`) genutzt; durchgängig ist sie also. Es sind aber zwei
verschiedene Zuordnungsfunktionen mit eigenen Regeln (`mail._werkstoff` und `step_material.vorschlag`) plus eine
dritte in `ki_auslesen.werkstoffe_im_text` (W6).

### 4.6 Zusatzarbeiten (Auftrag 3.5)

| ID | Text | heute | Soll |
|---|---|---|---|
| Z0 | „nicht verzinkt“ | [] | ok |
| **Z1** | „Feuerverzinken ist nicht erforderlich“ | Feuerverzinken | [] (Verneinung danach) |
| **Z2** | „Rohre sind bereits verzinkt (Sendzimir)“ | Feuerverzinken | Zustand, keine Forderung |
| **Z3** | „Bitte richten Sie Ihr Angebot an Frau Muster“ | **Richten** | [] |
| **Z4** | „lackiert RAL 9005“ | Pulverbeschichten | unbekannte Anforderung „Lackieren“ |
| Z5 | „Bitte nur Pos. 2 feuerverzinken“ | Feuerverzinken ohne Umfang | Umfang Pos. 2 |
| **Z6** | Mail „Bitte NICHT verzinken“ (`mail.zusatz_erwaehnt`) | Feuerverzinken **und** Galvanisch verzinken | [] |
| **Z7** | Mail „Pulverbeschichtung entfällt“ | Pulverbeschichten | [] |

Zwei getrennte Wortsucher mit verschiedenen Regeln: `zusatz_erkennung.treffer` (Erkennungswörter der Stammdaten,
Verneinung nur direkt davor) und `mail.zusatz_erwaehnt` (7-Buchstaben-Anfang der Katalognamen, **ohne jede
Verneinung**; liefert die Zeile „„verzinken“ erwähnt – Zusatzarbeit … mit „Für alle“ setzen“ und den
mail_fundstellen-Wert). Alles bleibt gelber Vorschlag, gerechnet wird erst nach Übernehmen; das Risiko ist ein
übernommener Fehlvorschlag, kein stiller Preis. Z3 kommt aus dem Erkennungswort „richten“ der Beispieldaten.

### 4.7 Lange Texte und KI (Auftrag 3.6/3.7)

- **K1 FEHLER:** `ki_auslesen.anfrage` kürzt den Text auf 16.000 Zeichen **auch für die Regeln** (nicht nur fürs
  Modell). Eine Position nach langem Verlauf fehlt ohne Hinweis. `modell_json` kürzt ans Modell auf 8.000 Zeichen,
  ebenfalls ohne Hinweis.
- `mail.werkstoff`, `staffel_mengen` und `zusatz_erwaehnt` lesen bevorzugt `neuester_teil` (gut); `mail_fundstellen`
  nimmt dann je Feld den ersten Wert (W5) und meldet keinen Widerspruch.
- KI-Regeln eingehalten: nur lokal (`ki_modelle`, `netzschutz`), Werte nur mit wörtlicher Fundstelle, Zusatzarbeiten
  nur aus dem Katalog, Regelweg läuft ohne Modell vollständig.

### 4.8 Vermutungen (nicht nachgewiesen, Prüfung in P2/P3)

- Kopfzeilen über zwei Zeilen und Köpfe aus mehreren Textstücken („Material“ + „-Nr.“) werden einzeln eingeordnet.
- OCR-Wortlagen (`_woerter`) bei Proportionalschrift.
- Geometrie: Sechskantloch wird als Einnietmutter **mit Anzahl** vorgeschlagen (gelb); fachlich korrekt als Vorschlag,
  im Prüfdialog fehlt aber der Hinweis „aus Geometrie, nicht vom Kunden gefordert“.

## 5. Vorschlag: gemeinsames Anforderungsmodell

Leitlinie aus dem Auftrag: **keinen zweiten Parser bauen**, sondern die vorhandenen Leser als Quellen in ein
gemeinsames Ergebnis schreiben lassen, das der Prüfdialog anzeigt.

### 5.1 Baustein `anfrage_befund.py` (neu, ohne Qt, ohne Schema-Sprung)

```python
@dataclass
class Wert:                      # ein gefundener Wert, egal aus welcher Quelle
    feld: str                    # menge, werkstoff, profil, laenge, revision, oberflaeche, zusatz, termin, …
    wert: object                 # normalisiert (Werkstoff-ID, int, Katalogname, …) oder None bei „fehlt“
    original: str                # Text wie gefunden („10 Stk je Satz“, „S355J2H“)
    quelle: str                  # Datei/Mail („Anfrage.pdf“, „Mail 03.12. 09:14 Meier“)
    fundstelle: str              # Seite/Zeile/Pos. („S. 1 Pos. 2“) + Zitat
    weg: str                     # tabelle, zeile, mail, zeichnung, step, ek, importprofil, geometrie, ki, manuell
    stufe: str                   # sicher | pruefen | mehrdeutig | widerspruch | fehlt | bestaetigt
    grund: str = ""              # warum diese Stufe („Satzbezug“, „zwei Werkstoffe in der Zeile“)
    bezug: str = "position"      # anfrage | position | satz | baugruppe | teil
    kandidaten: tuple = ()       # bei mehrdeutig
    zeit: str = ""               # bei Mail: Datum, Absender

@dataclass
class Positionsbefund:           # je Teil (Schlüssel wie heute: Artikel/Datei, Revision)
    werte: dict[str, list[Wert]] # alle Funde je Feld, nie verworfen
    def gilt(self, feld) -> Wert # Entscheidung nach Feldregel (5.2), Widerspruch wenn Regel nicht entscheidet
```

- **Anbindung:** die vorhandenen Funktionen bleiben; je Weg E7–E16 ein kleiner Adapter, der statt (oder neben)
  `_stueck_*`/`_werkstoff_*` einen `Wert` anhängt. Die heutigen Felder in `messwerte` werden in einer Übergangszeit
  aus `gilt()` befüllt, damit Prüfdialog und Kalkulation unverändert weiterlaufen.
- **Speichern:** im vorhandenen JSON `positionen.step_merkmale` unter `anfrage_befund` (kein neues Schema). Eine
  eigene Tabelle erst, wenn Auswertungen über viele Anfragen nötig werden (Frage F1).
- **Manuelle Werte:** Stufe `bestaetigt` mit Benutzer und Zeit; ein Neu-Lesen ergänzt Funde, ersetzt aber nie einen
  bestätigten Wert, sondern meldet „Quelle geändert“.

### 5.2 Quellenregeln je Feld (Vorschlag)

| Feld | entscheidet | prüft gegen | bei Abweichung |
|---|---|---|---|
| Menge | Stückliste/Formular-Tabelle > Mail (neueste) > Zeichnung | alle anderen | Widerspruch, Position gelb |
| Bezug Menge | ausdrückliche Wörter (je Satz, je BG, gesamt, Staffel) | – | nie „sicher“ ohne Bezug „Position“ |
| Werkstoff | Zeichnung = Formular (Kundenangabe) > Mail (neueste) > STEP-Material > Importprofil > EK-Vorwahl > Einstellung | alle | Widerspruch; Vorgaben überstimmen nie eine Kundenangabe |
| Profil/Abmessung, Länge | STEP-Messung | Zeichnung, Formular | Widerspruch (Messung bleibt Grundregel 100 % STEP) |
| Revision | Dateiname/Zeichnung | Formular | mehrdeutig → keine Auswahl |
| Zusatzarbeit | Kundenforderung (Mail/Formular/Zeichnung) | Geometrie (nur Hinweis) | unbekannter Begriff = eigener Eintrag |
| Termin, Zeugnis, Verpackung | Mail (neueste) | ältere Mails | Widerspruch mit Datum |

### 5.3 Sicherheitsstufen

Die sechs Stufen aus dem Auftrag (4.2) werden auf die vorhandenen abgebildet: `sicher` = heute „sicher“, `pruefen`
= heute „prüfen“/gelb, `mehrdeutig` = heute „unsicher“ bei Werkstoff, neu `widerspruch`, `fehlt` (heute
`_stueck_fehlt`), `bestaetigt`. Keine Prozentzahlen in der Oberfläche, bis sie an Referenzfällen kalibriert sind.

## 6. Test- und Metrikplan

1. **Regressionstests je Befund:** jeder FEHLER-Fall aus dem Prüfskript wird mit seiner Korrektur ein Test in
   `tests/` (Liste in `tests/alle.py`). Das Skript selbst bleibt als Gesamtübersicht.
2. **Referenzsammlung (anonymisiert):** eine neue Datei a2026006_faelle.json in `tests/daten/` mit erfundenen bzw. von Patrick
   freigegebenen, anonymisierten Fällen je Kategorie aus Auftrag 9.1 (Text-PDF, Scan, mehrere Tabellen,
   Material/Material-Nr., Revisionen, Satzmengen, Staffeln, Werkstoffkonflikte, Verneinung, Zustand, RAL, Umfang,
   Weiterleitung, Änderungsmail, unbekannter Begriff, defekter Anhang, KI aus). Formular-PDFs werden wie in
   `tests/test_formular_tabelle.py` mit reportlab erzeugt.
3. **Metriken je Feld und Quelle** (Mail, Text-PDF, OCR-PDF, Zeichnung, STEP getrennt, keine Gesamtquote): Precision,
   Recall, falsch-sicher (falscher Wert ohne Hinweis, wichtigste Zahl), falsche Position, falsche Revision, erkannte
   Widersprüche. Werkzeug: `werkzeuge/trefferquote_anfragen.py` (heute nur Mail-Felder) um Formular, Zeichnung und STEP
   erweitern; es läuft lokal auf Patricks Anfrage-Ordner, gibt nur Zahlen aus, nichts verlässt den Rechner.
4. **Baseline zuerst:** heutiger Stand mit dem Prüfskript (6/36 ok) und, sobald vorhanden, auf Patricks echten
   Anfragen. Zielwerte danach mit Patrick festlegen. Ziel Nummer eins: **falsch-sicher = 0**.
5. **Laufzeit:** Messung des Imports (vorhandenes `werkzeuge/anfrage_messung.py`, `werkzeuge/systemcheck.py`) vor und nach jedem
   Paket; Ergebnisse der Kalkulation bleiben bitgleich, wenn keine Erkennung betroffen ist
   (`tests/test_regression_ergebnisse.py`).

## 7. Priorisierter Umsetzungsplan

Jedes Paket ein eigener Draft-PR mit Tests, Anleitung und Vorher-Nachher-Bild (wo sichtbar).

| Paket | Inhalt | Befunde | Aufwand | Risiko |
|---|---|---|---|---|
| **P0-1** | Menge: `x` nur noch als Einheit mit Mengenwort („4 x“ ohne „Stk“ ist keine Menge); Zeile mit Staffel nie sichere Einzelmenge; Satz/BG-Bezug („je Satz“, „Sätze“, „je BG“) macht die Menge unsicher mit Hinweis | M1–M4 | klein | niedrig |
| **P0-2** | Mail-Staffel: keine Zahl aus einer Abmessung (`…x2,`), nur mit Staffel-Signal oder eigener Zeile | ST2 | klein | niedrig |
| **P0-3** | Werkstoff: STEP und EK-Vorwahl setzen eine Quelle; Formular/Zeichnung/Mail gehen vor Vorbelegung; Abweichung immer als Widerspruch gelb im Prüfdialog; `mail_fundstellen.zusammen` meldet abweichende ältere Werte; mehrere Werkstoffe in einer Zeile = mehrdeutig | W1, W2, W5, W6 | mittel | mittel (Werkstoffvorwahl) |
| **P0-4** | Spaltenköpfe normalisieren (Klammern, Einheiten, Punkte) und Regeln je Spalte mit „nicht eindeutig“; neue Spalten Revision, Länge, Werkstoff-Nr.; mehrere Tabellen je Seite, Zwischenzeilen | S4–S10, T1–T3 | mittel | mittel |
| **P0-5** | Zusatz: eine gemeinsame Verneinungs-/Zustandsprüfung für `zusatz_erkennung` und `mail.zusatz_erwaehnt` (davor und danach im Satz, „entfällt“, „nicht erforderlich“, „bereits“, „vorhanden“); Floskeln („richten Sie“) ausschließen | Z1–Z3, Z6, Z7 | klein | niedrig |
| P0-6 | Hinweis bei gekürztem Text (Regeln lesen den ganzen Text, nur das Modell bekommt einen Auszug) | K1 | klein | niedrig |
| P1 | `anfrage_befund.py` mit Adaptern E7–E16, Feldregeln 5.2, Speichern in `step_merkmale`; Prüfdialog zeigt Quelle/Fundstelle und Widersprüche (Tooltip + aufklappbar) | Auftrag 4, 6 | groß | mittel |
| P2 | Tabellen/Mengen: mehrzeilige Köpfe, Kopf aus mehreren Stücken, Revision+Artikel gemeinsam, Mengen je Satz/BG/gesamt als eigene Werte | Auftrag 3.2, 3.3, 5.4 | mittel | mittel |
| P3 | Zusatzarbeiten als Anforderungen: Forderung/Zustand/Verneinung/optional, Umfang (Position, Seite, innen/außen), Parameter (RAL, Anzahl, Größe), unbekannte Anforderungen sichtbar; Geometrie nur Hinweis | Z4, Z5, Auftrag 3.5, 3.8 | groß | mittel |
| P4 | Mailverlauf strukturiert (neueste Nachricht, Vorgänger, Änderungsmail), KI-Werte gegen Stammdaten/Einheiten prüfen, Metriken + Schattenauswertung, Lernen je Feld mit Freigabe | Auftrag 3.6, 3.7, 8 | groß | mittel |
| P5 | Prüfdialog als Anfrageprüfer: Filter Alle/Prüfen/Widerspruch/Fehlt/Bestätigt, Zusammenfassung, Übernehmen nur mit gesehenen Widersprüchen; Qualitätsbericht | Auftrag 7, 9 | groß | mittel |

**Empfohlene Reihenfolge:** P0-1, P0-2, P0-5, P0-6 zusammen als ein kleiner PR (nur Erkennungsregeln, keine
Oberfläche), dann P0-3, dann P0-4, dann P1. P2–P5 nach Freigabe des Modells.

**Abstimmung mit laufenden Threads:**
- C-2026-003 Anfrageverwaltung (Kette #774–#784): betrifft Akten/Oberfläche der Anfrageverwaltung, nicht die
  Erkennungsmodule. P0 kann parallel laufen; P4 (Mailverlauf) erst nach dem Merge der Kette.
- A-2026-004 UI-Redesign Anfrageverwaltung: Anzeige der erkannten Werte (E4) in der neuen Oberfläche wird dort gebaut;
  P1 liefert das Datenmodell, P5 betrifft den STEP-Prüfdialog (`step_dialog.py`), nicht die Anfrageverwaltung.
- C-2026-002 STEP-Härtung / Wanddicke: berührt `step_dialog.py` (Prüftransparenz). P0-3 und P1/P5 ändern dort die
  Werkstoff-Anzeige: erst nach Merge von #782 beginnen, um Konflikte zu vermeiden.

## 8. Fragen an Patrick (Entscheidungen vor der Umsetzung)

| Nr. | Frage | Empfehlung |
|---|---|---|
| F1 | Wo wird das Anforderungsmodell gespeichert? | A: im vorhandenen JSON `step_merkmale` (kein Schema-Sprung); eigene Tabelle später |
| F2 | Werkstoff-Rangfolge wie in 5.2 (Kundenangabe vor STEP vor EK-Vorwahl, Abweichung immer gelb)? | ja |
| F3 | Mail-Staffel weiter automatisch anlegen, aber nur mit Staffel-Signal und nie aus Abmessungen? | ja (Regel 17.11. bleibt) |
| F4 | Menge mit Satz-/BG-Bezug: Menge je Satz eintragen, gelb mit Gesamtmenge als Hinweis? | ja |
| F5 | Übernehmen bei offenem Widerspruch: sperren oder einmal bestätigen lassen? | einmal bestätigen (Liste der Widersprüche), nicht sperren |
| F6 | Referenzfälle: stellst du 10–20 anonymisierte echte Anfragen bereit (lokal, nicht im Repository)? | ja, für die Baseline auf echten Daten |

## 9. Nächster Schritt

Patrick gibt den Plan (ganz oder paketweise) und die Antworten F1–F6 frei. Danach setzt Claude P0 in kleinen
Draft-PRs um; jeder PR bringt die betroffenen Fälle des Prüfskripts auf „ok“ und ergänzt Regressionstests.

## 10. Umsetzungsstand

Freigabe Patrick 03.12.2026: alle Empfehlungen (P0–P5, F1–F6 wie empfohlen).

- **P0** (0.9.631, #791): Mengen, Mail-Staffel, Werkstoff-Rang, Spaltenköpfe/mehrere Tabellen, Verneinung, kein stilles
  Kürzen. Prüfskript 32 von 36 Fällen ok (offen: Z4, W3, W4, Z5 → P2/P3).
- **P1** (0.9.632): Baustein `programm/rohrlaser/anfrage_befund.py` wie in 5.1, Quellenregeln aus 5.2 in `RANG`
  (gleichrangige Wege in einer Gruppe, von Hand geht immer vor). Ein Adapter `aus_messwerte` liest die heutigen Felder
  der Leser E7–E13 (Formular-Tabelle, Zeile, Mail, Zeichnung, STEP-Material, EK-Vorwahl, Importprofil) und behält
  jeden Fund; die Leser schreiben dazu die gelesenen Werte `_stueck_weg`, `_werkstoff_kunde` und `_werkstoff_mail`, damit
  eine Änderung im Prüfdialog als „von Hand“ erkennbar bleibt. Gespeichert unter `step_merkmale['anfrage_befund']`
  (F1). Prüfdialog: Tooltip der Spalte Erkennung mit Herkunft je Feld, Rechtsklick „Herkunft der Werte …“ mit
  aufklappbaren Einzelheiten. Die Messwerte bleiben die Grundlage der Kalkulation; `gilt()` stimmt mit ihnen überein
  (Test `tests/test_anfrage_befund.py`). Abweichung vom Plan: die Wege E14–E16 (Geometrie, Zusatzarbeiten,
  Zeichnungshinweise) kommen mit P3 in das Modell, weil P3 die Zusatzarbeiten ohnehin als Anforderungen neu fasst.
- **P2** (0.9.648): Anfragetabellen. Zweizeilige Köpfe (`formular._kopf`: Zeile ohne Ziffern aus kurzen Stücken unter
  einer Kopfzeile, übereinander stehende Stücke werden ein Kopf, nur wenn das mehr Spalten ergibt) und Köpfe aus
  getrennten Stücken (`_stuecke_verbinden`: „Artikel“ + „Nr.“, „Menge“ + „(Stk)“). Neue Spalten `menge_je`,
  `anzahl_saetze`, `menge_gesamt` (F4): Gesamtspalte gilt sicher, nur je Satz/BG = gelb mit „× n = gesamt?“, je × Anzahl
  ≠ gesamt = gelb. Revisionsspalte: `_teil_zu_zeile` ordnet bei gleicher Artikel-Nr. über die Revision zu, eine
  abweichende Revision macht die Menge gelb. Im Befund (P1-Modell) die Felder `menge_je`, `anzahl_saetze`,
  `menge_gesamt` und Revision aus der Tabelle (Rang nach Importprofil und Dateiname). Test `tests/test_anfrage_p2.py`;
  Prüfskript unverändert 32 von 36 (die offenen Fälle Z4, Z5, W3, W4 gehören zu P3/P4).
- **P3** (0.9.649): Baustein `programm/rohrlaser/anforderungen.py`: jede Nennung als Anforderung mit Art
  (gefordert/optional/nicht gefordert/Zustand), Umfang (Pos., Artikel „nur MG-02“, innen/außen), Parameter (RAL, µm,
  Gewinde, Anzahl, je Satzteil) und Verfahren (`VERFAHREN`, an der Wortform erkennbar). Ein Erkennungswort eines anderen
  Verfahrens als dem der Zusatzarbeit („lackiert“ bei Pulverbeschichten) und ein Wort ohne Verfahren („RAL“) neben einem
  anderen Verfahren zählen nicht; das Verfahren wird „Anforderung nicht zugeordnet“ (Importbericht, Anfrage-Hinweise,
  `arbeitsgaenge['unbekannt']`), ebenso bei mehreren passenden Zusatzarbeiten. `zusatz_erkennung.treffer` nutzt
  denselben Leser, damit Positionen, Mail und Zeichnung gleich entscheiden. Wege E14–E16 im Befund
  (`anfrage_befund.zusatz_befund`, Feld „zusatz“; Geometrie „nicht vom Kunden gefordert“). Positionsnummern des Kunden
  filtern nicht (unsere Positionen sind anders nummeriert), sie stehen als Umfang am Vorschlag. Test
  `tests/test_anfrage_p3.py`; Prüfskript 34 von 36 (offen W3/W4 → P4).
- **P4** (0.9.650): Werkstoff aus Mail/Formular: ausgeschlossene Werkstoffe („nicht 1.4571“, „statt S235“, „kein V2A“,
  `mail.AUSSCHLUSS`) zählen nicht (W3); nur eine Gruppe („Edelstahl“, „Alu“, „Baustahl“, `mail.werkstoff_gruppe`) ergibt
  (None, Wort, Werkstoffe der Kategorie) = Rückfrage (W4). Mailverlauf strukturiert (`mail.verlauf`: neueste Nachricht,
  Vorgänger mit Zitatkopf, Änderungs-Signal je Nachricht; `mail.aenderungsmail` → Hinweis in der Anfrage). Werte aus
  Regeln und Sprachmodell gegen Einheiten/Stammdaten (`ki_auslesen.werte_pruefen`: Länge 1…12.500 mm, Menge ganzzahlig
  1…100.000, KI-Menge ≠ Maß der Zeile, Profil in den Stammdaten, Werkstoff eindeutig); unplausible Werte werden
  entfernt, Gründe in der Bemerkung des Entwurfs. Kennzahlen je Feld (`werkzeuge/anfrage_kennzahlen.py`, Referenzfälle
  `tests/daten/a2026006_faelle.json`, 20 erfundene Fälle): richtig/falsch-sicher/gelb/fehlt/zu viel, Ende mit Fehler
  bei falsch-sicher > 0; heute 0. Prüfskript 36 von 36. Offen nach F6: Patricks anonymisierte Fälle in dieselbe Datei;
  die Schattenauswertung auf echten Anfragen läuft weiter lokal mit `werkzeuge/trefferquote_anfragen.py` (kein
  Hochladen). Lernen je Feld mit Freigabe bleibt beim vorhandenen Anfrage-Lernen (Bearbeiter/Sachgebiet, Freigabe in
  der Anfrageverwaltung); ein eigenes Lernen je Erkennungsfeld wäre ein neuer Auftrag, weil es Regeln ohne Patricks
  Blick verändern würde.
- **P5** (0.9.651): STEP-Prüfdialog als Anfrageprüfer. Zusammenfassung der Anfragewerte in der Erkennungszeile
  (`anfrage_befund.zusammenfassung`: Positionen, sichere Menge, ohne Menge, Werkstoffkonflikte, offene Widersprüche,
  unklare Revisionen), Filter Alle/Prüfen/Widerspruch/Fehlt/Bestätigt (`klassen`, zusammen mit „Nur zu prüfende“).
  F5: offene Widersprüche bei angehakten Teilen (`offene_widersprueche`) hält das erste „Übernehmen“ an (Hinweis rot,
  Filter Widerspruch, „Übernehmen und PDF/fertigstellen“ zurückgesetzt), das zweite übernimmt; „Passt“ je Teil
  bestätigt ebenfalls. Kein Sperren. Test `tests/test_anfrage_p5.py`; die 44 Tests mit dem Prüfdialog laufen
  unverändert. Qualitätsbericht: `A-2026-006_qualitaetsbericht.md`. Nicht umgesetzt (bewusst): fehlende
  Zeichnungen/STEP und nicht zugeordnete Anhänge stehen weiter in der Anfrageverwaltung (A-2026-004), nicht im
  STEP-Prüfdialog; Kandidatenauswahl je Wert bleibt bei den vorhandenen Auswahllisten (Werkstoff, Profil).

## Anhang: Ausgabe des Prüfskripts (Stand `9cf780f`)

`python werkzeuge/audit_anfrageerkennung.py --md`

| ID | Bereich | Beispiel | Ist (heute) | Soll | Bewertung |
|---|---|---|---|---|---|
| S1 | Spalte | „Material“ | 'werkstoff' | werkstoff | ok |
| S2 | Spalte | „Material-Nr.“ | 'artikel' | artikel | ok |
| S3 | Spalte | „Materialnummer“ | 'artikel' | artikel | ok |
| S4 | Spalte | „Mat.-Nr.“ | None | artikel | LUECKE |
| S5 | Spalte | „Werkstoff-Nr.“ | None | werkstoff | LUECKE |
| S6 | Spalte | „Material grade“ | None | werkstoff | LUECKE |
| S7 | Spalte | „Qty.“ | None | menge | LUECKE |
| S8 | Spalte | „Menge (Stk)“ | None | menge | LUECKE |
| S9 | Spalte | „Rev.“ / „Index“ | (None, None) | revision (Spalte fehlt im Modell) | LUECKE |
| S10 | Spalte | „Länge“ | None | laenge (Spalte fehlt im Modell) | LUECKE |
| T1 | Tabelle | zweiter Tabellenkopf auf derselben Seite (Baugruppe B, Pos. 3 MG-03) | [('MG-01', 'S235JR', '10'), ('MG-02', 'S355J2H', '20'), ('B', None, None)] | MG-01, MG-02 und MG-03; Zwischenzeile nicht als Position | FEHLER |
| T2 | Tabelle | Kopf „Pos. \| Mat.-Nr. \| Werkstoff \| Qty.“ | [] | eine Position MG-01, S235JR, 10 | LUECKE |
| T3 | Tabelle | Kopf „Menge (Stk)“ | [('MG-01', 'S235JR 10', None)] | Werkstoff S235JR, Menge 10 (getrennt) | FEHLER |
| M0 | Menge | „MG-01 Rohr 40x40x3 S235 25 Stk“ | {'MG-01.stp': (25, True)} | 25 sicher | ok |
| M1 | Menge | „MG-01 Angebot für 10/25/50 Stück“ | {'MG-01.stp': (50, True)} | Staffel 10/25/50, keine sichere Einzelmenge | FEHLER |
| M2 | Menge | „MG-01 Rohr 40x40x3 1250 mm, 4 x M8“ (keine Menge genannt) | {'MG-01.stp': (4, True)} | keine Menge (4 = Anzahl Gewinde) | FEHLER |
| M3 | Menge | „MG-01 10 Stk je Satz, 4 Sätze“ | {'MG-01.stp': (10, True)} | 10 je Satz × 4 Sätze = 40, prüfen | FEHLER |
| M4 | Menge | „MG-01 je 2 Stück pro Baugruppe, 15 Baugruppen“ | {'MG-01.stp': (2, True)} | 2 je BG × 15 = 30, prüfen | FEHLER |
| M5 | Menge | „MG-01 Rohr Ø48,3x2,6 600 10“ | {'MG-01.stp': (600, False)} | 10 prüfen (600 = Länge) | FEHLER |
| ST1 | Staffel | „Bitte Preise für 10, 25, 50 Stk“ | [10, 25, 50] | [10, 25, 50] | ok |
| ST2 | Staffel | „Pos. 1: Rohr 40x40x2, 25 Stk⏎Pos. 2: Rohr 30x30x2, 10 Stk“ | [2, 25] | [] (keine Staffel, zwei Positionen) | FEHLER |
| W1 | Werkstoff | STEP-Material S235JR vorbelegt, Formular-Tabelle nennt S355J2H | {'_werkstoff': 'S235-10219', '_werkstoff_step': 'S235JR', '_werkstoff_text': 'Werkstoff laut STEP: S235JR'} | Formularwert sichtbar + Widerspruch STEP ↔ Formular | FEHLER |
| W2 | Werkstoff | Werkstoff vorbelegt (STEP bzw. EK-Vorwahl), Zeichnung nennt S355J2H | {'_werkstoff': 'S235-10219'} | Widerspruch Vorbelegung ↔ Zeichnung sichtbar | FEHLER |
| W3 | Werkstoff | Mail: „Werkstoff 1.4301 (nicht 1.4571!)“ | (None, '1.4301, 1.4571') | 1.4301, ausgeschlossen 1.4571 | LUECKE |
| W4 | Werkstoff | Mail: „Material: Edelstahl“ | (None, '') | Gruppe Edelstahl, mehrdeutig (Rückfrage) | LUECKE |
| W5 | Werkstoff | Mail neu „1.4301“, ältere Mail „S235JR“ (mail_fundstellen.zusammen) | [('1.4301', 'Mail 03.12.')] | 1.4301 gilt (neueste), S235JR als Widerspruch mit Datum sichtbar | FEHLER |
| W6 | Werkstoff | Text ohne STEP: „Rohr 40x40x3 S235 oder 1.4301, 10 Stk“ (ki_auslesen.anfrage) | ['S235-10219'] | mehrdeutig, kein Werkstoff gewählt | FEHLER |
| Z0 | Zusatz | Position: „nicht verzinkt“ | [] | [] | ok |
| Z1 | Zusatz | Position: „Feuerverzinken ist nicht erforderlich“ | [('Feuerverzinken', 'Feuerverzinken')] | [] (nachgestellte Verneinung) | FEHLER |
| Z2 | Zusatz | Position: „Rohre sind bereits verzinkt (Sendzimir)“ | [('Feuerverzinken', 'verzinkt')] | Zustand, keine Forderung | FEHLER |
| Z3 | Zusatz | Mail: „Bitte richten Sie Ihr Angebot an Frau Muster“ | [('Richten', 'richten')] | [] | FEHLER |
| Z4 | Zusatz | Position: „lackiert RAL 9005“ | [('Pulverbeschichten', 'lackiert')] | unbekannte Anforderung „Lackieren“ (+RAL), nicht Pulverbeschichten | FEHLER |
| Z5 | Zusatz | Position: „Bitte nur Pos. 2 feuerverzinken“ | [('Feuerverzinken', 'feuerverzinken')] | Feuerverzinken, Umfang Pos. 2 | LUECKE |
| Z6 | Zusatz | Mail-Hinweis: „Bitte NICHT verzinken“ (mail.zusatz_erwaehnt) | [('Feuerverzinken', 'verzinken'), ('Galvanisch verzinken', 'verzinken')] | [] (verneint) | FEHLER |
| Z7 | Zusatz | Mail-Hinweis: „Pulverbeschichtung entfällt“ | [('Pulverbeschichten', 'pulverbeschichtung')] | [] (verneint) | FEHLER |
| K1 | Länge | Position nach 16.000 Zeichen Mailverlauf (Regeln, ohne KI) | 0 | 1 Position (oder Hinweis „Text gekürzt“) | FEHLER |

36 Fälle: 6 ok, 19 FEHLER, 11 LUECKE
