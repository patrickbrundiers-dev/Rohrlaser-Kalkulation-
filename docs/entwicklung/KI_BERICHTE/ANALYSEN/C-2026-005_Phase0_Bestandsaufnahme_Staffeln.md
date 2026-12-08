# ANALYSE C-2026-005 Phase 0: Staffeln gegen normales Angebot (Bestandsaufnahme, Feldmatrix)

| Feld | Inhalt |
|---|---|
| Auftrag | C-2026-005 ([Auftragsdatei](../../KI_AUFTRAEGE/CLAUDE/C-2026-005_Mengenstaffeln_als_vollstaendige_Einzelangebote.md)) |
| Stand | `main` `1f88e0f` (nach #818), Version **0.9.651**, Schema **110**, `staffeln.VERSION` 6 |
| Auftrag geprüft gegen | `fc59a32` (Stand im Auftrag): seitdem keine Änderung an `staffeln.py`, `staffel_seite.py`, `angebot.py` |
| Verfasser / Datum | Claude / 04.12.2026 |
| Art | nur Analyse, **keine Programmänderung** |
| Konzept | [KONZEPTE/C-2026-005_Konzept_Staffel_als_Einzelangebot.md](../KONZEPTE/C-2026-005_Konzept_Staffel_als_Einzelangebot.md) |

Nummer C-2026-005 vor Anlage geprüft: im Repository nicht vergeben (vorhanden C-2026-001 und C-2026-003 als
Berichte, C-2026-004 läuft im Fracht-Thread ohne Datei im Repository).

## 1. Was die Staffel heute schon kann

Die Staffel ist bereits weit mehr als eine Preistabelle. Nicht neu bauen:

| Fähigkeit | Wo |
|---|---|
| Stufe = eigener Auftrag: alle angehakten Sätze/Positionen gemeinsam optimiert und kalkuliert | `staffeln.stufe_lauf` |
| **Derselbe Rechenkern** wie das Angebot (`rechnen.optimieren`, `rechnen.kalkulation`, Preisschicht des Angebots) | `staffeln.stufe_lauf`, `stufe_bepreisen` |
| Gleichheitsnachweis: gleiche Mengen + keine eigenen Werte = Preis des Angebots auf den Cent | `tests/test_staffel_wie_angebot.py` |
| Eigene Kalkulationswerte je Stufe (Teilmenge von `angebot.KALKULATION`), Fracht als Betrag, Skonto | `EINSTELLUNG_FELDER`, `stufe_kopf`, `stufe_einst` |
| Sonderwerte nur der Staffel (Materialzuschlag, Verlust, Grundpreis, Gemeinkosten, Arbeitsgang, Nebenkosten, Staffelrabatt) als Zu-/Abschlag auf den Kernpreis | `STAFFEL_EXTRA`, `preise`, `stufe_bepreisen` |
| Preis von Hand und Zukauf-Einstand je Mengenzeile mit Protokoll (wer, wann, Grund, berechneter Preis) | `MENGE_PREIS` |
| Materialpreis €/m je Abmessung, Lieferlänge je Stufe | `meterpreise`, `laenge_auto` |
| Blech-/Dreh-Fräs-Richtpreis für die Stückzahl der Stufe | `blech_stand`, `drehfraes_stand` |
| Fracht berechnet für die Menge der Stufe (Paket/Palette, Spalte Fracht) | `fracht_angebot.stufe_details` |
| Musterteile, Abruf-/Rahmenangebot, gestaffelter Gewinn, Mindestmarge, Mindestpreis je Stufe | `stufe_lauf`, `_bepreisen` |
| Prüfsumme je Stufe, Wiederverwendung unveränderter Läufe, Hintergrundrechnung, „veraltet“ | `lauf_kennung`, `_rechnen_alle`, `StaffelSeite.planen` |
| Stufen-Fenster mit Reitern Positionen, Kalkulation, Schnittplan, Einstellungen, Übersicht | `staffel_seite.StufeDialog` |
| Staffelblock im Angebots-PDF, Staffeln in Angebotsakte, Kalkulations-PDF, Materialanfrage | `pdf._staffel_text`, `angebotsakte`, `angebot_ausgabe._anfrage_staffeln` |
| Stufen beim Kopieren, in Fassungen, Rückgängig, Archiv, Teilen mitgenommen | `datenbank.angebot_kopieren`, `verlauf`, `archiv.JE_ANGEBOT`, `ANGEBOTS_TABELLEN` |

Weitere Nutzer derselben Mengenlauf-Logik, die bitgleich bleiben müssen: `teilbestellung.py` (`stufe_rechnen`),
`rahmen_kalk.py`, `bg_prozess.py`, `materialanfrage.staffeln_eintragen`, `angebot_check` (veraltete Stufen,
Widersprüche).

## 2. Datenablage heute

- `staffel_stufen` (Schema 36): je Stufe eine Zeile, Spalten = `staffeln.EINSTELLUNG_FELDER` (31 Felder).
  **Leer = Wert des Hauptangebots, live gekoppelt.** Keine Herkunft, kein Status, keine Nummer, kein Versand.
- `staffeln`: Mengenzeilen (Schlüssel = Satz oder Pos., Menge ab/bis, Zukauf-EK, Preis von Hand) mit `stufe_id`.
- `angebote.staffelpreise` (JSON): letzter Rechenstand aller Stufen (Zeilen, Kennung, Zeitpunkt).

## 3. Feldmatrix Normalangebot gegen Staffel

Legende Spalte „Staffel heute“: **eigen** = Stufe kann abweichen; **gemeinsam** = immer Wert des Hauptangebots
(geht in den Lauf ein); **nur Haupt** = von der Staffel nicht benutzt; **fehlt** = Funktion in der Staffel nicht
vorhanden. Spalte „Soll“: **E** = eigen je Staffel (Vorgabe aus Hauptangebot, Herkunft sichtbar), **G** = bewusst
gemeinsam (Begründung), **N** = Nummernkonzept, **–** = gilt nicht für Staffeln. ⚠ = Abweichung/Lücke.

### 3.1 Angebotskopf (`angebot.KOPF` ohne Kalkulation)

| Feld | Normales Angebot | Staffel heute | Soll je Staffel | Rechenwirkung | PDF-/Auftragswirkung |
|---|---|---|---|---|---|
| `nummer` | Nummernkreis `2026-00042` | ⚠ keine eigene | N: Unterkennung (Konzept Kap. 5) | nein | Kopf, Dateiname, Ablage, Mail |
| `kundennr`, `kunde` | Kunde | gemeinsam (`kundennr` in Prüfsumme, Kundenregeln) | **G**: Staffel = Mengenszenario für denselben Kunden; anderer Kunde = „Kopieren“ | ja (Kundenregeln, Kundenvorgaben) | Kopf |
| `datum` | Angebotsdatum | gemeinsam | **E**: Datum der Stufe = Erstellung ihres Dokuments | indirekt (Fracht-Tarif, KW-Jahr) | Kopf, Gültigkeit |
| `maschine` | Kopfmaschine | ⚠ gemeinsam | **E** | ja (Schneiddaten, Stundensatz, Rüsten, `zeitbasis`) | Kalk-PDF |
| `stange` | Standard-Stangenlänge | ⚠ gemeinsam | **E** | ja (Optimierung) | – |
| `bemerkung` | Angebotsbemerkung | ⚠ Namensgleich, aber Stufe nutzt `bemerkung` als **interne Notiz** | **E** (Angebotsbemerkung), interne Notiz getrennt | nein | PDF |
| `fracht` | Frachtbetrag | eigen (nur fester Betrag, schaltet Modus auf manuell) | **E** | ja | PDF-Fracht |
| `fracht_modus`, `fracht_umlage`, `fracht_auto` | Frachtart, Verteilung | ⚠ gemeinsam | **E** | ja | Frachtzeile |
| `fracht_sendung` | Eingaben + Tarif-Snapshot | ⚠ gemeinsam (Snapshot des Hauptangebots, Menge der Stufe) | **E** (eigener Snapshot nur bei eigener PLZ/Land/Art) | ja | Packliste, Palettenschein |
| `fracht_plz`, `fracht_land`, `fracht_km` | Ziel | ⚠ gemeinsam | **E** | ja | Lieferbedingung |
| `skonto` | Skonto % | eigen | **E** | ja (in Preis eingerechnet) | Zahlungsbedingungen |
| `skonto_tage` | Skontofrist | ⚠ nur Haupt | **E** | nein | Zahlungsbedingungen |
| `zahlungsziel` | Zahlungsziel | ⚠ gemeinsam (Finanzierungskosten) | **E** | ja (`finanzierung`) | Zahlungsbedingungen |
| `kundenreferenz` | Ihr Zeichen | ⚠ nur Haupt | **E** | nein | Kopf, Mail, Materialanfrage |
| `projekt` | Projekt/Bauvorhaben | ⚠ nur Haupt | **E** | nein | Kopf, Akte |
| `varianten` | Varianten A–E (Vergleich) | ⚠ nur Haupt | **G**: Varianten bleiben Werkzeug des Hauptangebots; je Stufe sind die Stufen selbst die Szenarien (Begründung Konzept 4.4) | nur Vergleich | nein |
| `lieferzeit_art`, `_wert`, `_zusatz` | Lieferzeit | ⚠ nur Haupt | **E** | nein | Text, Terminvorschlag Auftrag |
| `material_vorgabe` | Material neuer Positionen | nur Haupt | **G** (Vorgabe für neue Positionen); dazu **neu E**: „Material der Stufe“ (wie Positionen / Kundenmaterial / Eigenmaterial) | ja | Positionstext |
| `bearbeiter` | Kürzel | ⚠ nur Haupt | **E** (Vorgabe Haupt) | nein | Kopf |
| `mindestpreis_anwenden` | Mindestauftragswert an/aus | ⚠ gemeinsam (über `einst`) | **E** | ja | – |
| `muster_darstellung` | Musterkosten umlegen/Zeile | ⚠ gemeinsam | **E** | ja | Musterzeile |
| `abruf`, `abruf_*` (8 Felder) | Abruf-/Rahmenangebot | gemeinsam (Einmalkosten auf Jahresmenge) | **G**: nur am Gesamtangebot (Begründung Konzept 4.5) | ja | Abruftext |
| `verpackung` | Verpackung an/aus | ⚠ gemeinsam | **E** | ja (Preisschicht) | – |
| `neuteile`, `wiederholt` | IDs aus Wiederholteilen | gemeinsam | **G** (technische Eigenschaft der Positionen) | ja | – |
| `zeugnis_31` | Werkszeugnis | ⚠ gemeinsam | **E** | ja (`zeugnis_je_abmessung`) | Text |
| `einmal_zeile` | Rüsten/Programmierung als Zeile | ⚠ gemeinsam, Staffelpreis enthält sie immer | **E** | Darstellung + Stückpreis | eigene Zeile |
| `teilbestell_vorbehalt` | Vorbehalt Teilbestellung | ⚠ nur Haupt | **E** | nein | Bedingungstext |
| `bg_lose` | Preis lose Einzelteile | gemeinsam | **E** | Darstellung | BG-Zeile |
| `englisch` | Sprache | ⚠ nur Haupt | **E** | nein | ganzes Dokument |
| `kunde_ansprech_uid`, `kunde_ansprech` | Ansprechpartner | ⚠ nur Haupt | **E** | nein | Kopf, Mail-Empfänger |
| `liefer_uid`, `lieferadresse` | Lieferadresse | ⚠ nur Haupt | **E** (mit Fracht-PLZ gekoppelt wie im Angebot) | indirekt Fracht | Kopf |

### 3.2 Kalkulation (`angebot.KALKULATION`)

| Feld | Normales Angebot | Staffel heute | Soll | Rechenwirkung | PDF |
|---|---|---|---|---|---|
| `zuschlag_fremdleistung` | ja | eigen | E | ja | – |
| `aufschlag_blech` | ja | ⚠ gemeinsam | E | ja | – |
| `aufschlag_zukauf` | ja | ⚠ gemeinsam | E | ja | – |
| `gewinn` | 0–500 % | eigen (−100…500 % mit „Rabatt erlaubt“) | E (Bereich der Staffel bleibt) | ja | – |
| `gewinn_material` | ja | ⚠ gemeinsam | E | ja | – |
| `ruesten_abmessung` | min | eigen | E | ja | – |
| `ruesten_abmessung_eur`, `ruesten_angebot_eur` | € | ⚠ gemeinsam | E | ja | ggf. Einmalzeile |
| `pauschale_abmessung` | € | eigen | E | ja | – |
| `programmierung_zeit`, `_kontur`, `_teil` | min/€ | eigen | E | ja | ggf. Einmalzeile |
| `faktor_laserzeit` | Faktor | eigen | E | ja | – |
| `angebotsaufschlag` | € | eigen | E | ja | – |
| `handling_beistellung` | €/m | eigen | E | ja | – |
| `eilzuschlag` | % | eigen | E | ja | – |
| `rabatt` | Rabatt % | ⚠ **fehlt**; Spaltenname `rabatt` ist in `staffel_stufen` mit „Rabatt erlaubt“ (ja/nein) belegt | E (Namenskollision lösen, Konzept 6.2) | ja | Rabattzeile |
| `frachtfrei_ab` | € | ⚠ gemeinsam | E | ja | Lieferbedingung |
| `mindestwert` | € | ⚠ gemeinsam | E | ja | – |

### 3.3 Weitere Angebotsdaten (Spalten von `angebote` außerhalb `KOPF`)

| Daten | Staffel heute | Soll | Begründung |
|---|---|---|---|
| `zeitbasis` (Stundensätze-Snapshot) | gemeinsam | G, Maschinenteil folgt der Maschine der Stufe | ein Preisstand je Angebot |
| `preisbasis` (festgeschrieben beim Versand) | gemeinsam | G für den Rechenlauf; **eigener eingefrorener Stand je versendetem Stufendokument** | Versendetes bleibt |
| `laengenwahl`, `nesting`, `naht_stangen`, `radien`, `rohrarten`, `satz_daten`, `erp_preise` | gemeinsam; `stangen_vorgabe`/`stangen_hand` gelten bewusst nicht | G | technische Daten der Positionen |
| `zusatz` → allgemeine Zusatzarbeiten (`zusatz_global`) | ⚠ **bewusst weggelassen** (`zusatz_global.ohne`) | E im Einzelangebot (Vorgabe Haupt) | ein Einzelangebot ohne sie wäre unvollständig |
| `zusatz` → ERP-/PPEASE-Nummer | nur Haupt | N | Konzept Kap. 5 |
| `vorgang`, `versand`, `auftragsnr`, `liefertermin*`, `vk_*` | ⚠ fehlt je Stufe | E (Status, Versand je Stufe); Auftrag über Fassung (Konzept 4.7) | |
| `nachkalkulation` | nur Haupt | – | gilt für den Auftrag (Fassung) |
| Positionen (Geometrie, Material, Arbeitsgänge, Zusatzarbeiten je Position, Zukauf) | gemeinsam, Menge + Aktivierung je Stufe | G | eine technische Wahrheit, Grundregel STEP |

## 4. Funktionen, die heute nicht oder nur teilweise je Staffel funktionieren

1. **Kein eigener Angebotskopf**: 46 der 48 Kopffelder (ohne Kalkulation) sind nicht je Stufe einstellbar, eigen sind nur Frachtbetrag und Skonto (3.1).
2. **8 von 19 Kalkulationsfeldern fehlen** je Stufe: `aufschlag_blech`, `aufschlag_zukauf`, `gewinn_material`,
   `ruesten_abmessung_eur`, `ruesten_angebot_eur`, `rabatt`, `frachtfrei_ab`, `mindestwert`
   (Ausschlussliste in `staffeln.EINSTELLUNG_FELDER`).
3. **Fracht nur als Betrag eigen**; berechnete Fracht nutzt Ziel und Tarif-Snapshot des Hauptangebots
   (`staffeln.stufe_kopf`, `fracht_angebot.stufe_details`).
4. **Kein Einzel-Angebotsdokument**: Staffeln erscheinen nur als Block im Haupt-PDF (`pdf.py` `staffeln()`), der
   Inhalt kommt aus `angebote.staffelpreise`.
5. **Keine Herkunft**: leer = live gekoppelt; kein „individuell“, kein „veraltet weil Hauptangebot geändert“, kein
   „Werte übernehmen“ mit Vorschau, kein „Zurücksetzen“.
6. **Kein Status, keine Nummer, kein Versand, keine Historie je Stufe**; Rückgängig nur über das ganze Angebot
   (`verlauf.py` meldet „Staffeln“).
7. **Keine Auftragsübernahme einer Stufe**: Auftrag/AB arbeiten mit den Mengen des Hauptangebots
   (`angebot_ausgabe.auftragsbestaetigung_pdf`: „bestellte Mengen ohne Staffelpreise“).
8. **Allgemeine Zusatzarbeiten fehlen in der Stufe** (`zusatz_global.ohne` in `stufe_lauf`).
9. **Angebots-Check** prüft nur „Stufe veraltet“ und „Widerspruch Staffelpreis/Angebotspreis“, nicht die Stufe als
   eigenes Angebot (`angebot_check.punkte`).
10. **Keine parallele Bearbeitungssperre je Stufe** (`staffel_stufe_aendern` ohne Version; `angebote` hat eine).

## 5. Befunde nebenbei (nicht beauftragt, nicht geändert)

- **B1 (Vermutung, am Code abgelesen, nicht per Test bestätigt):** Folgende Kopfwerte liest der Rechenkern, sie stehen
  aber nicht in der Prüfsumme der Mengenläufe (`staffeln._gemeinsam`): `zeugnis_31`, `wiederholt`, `nesting`,
  `radien`, `rohrarten`, `erp_preise`. Ändert man nur einen davon im Hauptangebot, könnten Stufen bis zur nächsten
  anderen Änderung mit dem alten Stand stehen. Wird in P1 mit Test geprüft und ggf. behoben (Auftrag Kap. 6 Nr. 9).
- **B2:** Spaltenname `staffel_stufen.rabatt` bedeutet „Rabatt erlaubt“ (ja/nein), `angebote.rabatt` dagegen
  Rabatt in %. `stufe_kopf` überspringt den Text nur, weil er keine Zahl ist. Für P1 relevant.
- **B3:** `staffel_stufen.bemerkung` ist eine interne Notiz der Stufe, `angebote.bemerkung` erscheint im PDF.
- **B4:** Der Auftrag schlägt `A-12345-01` vor; die Fassungen nutzen bereits `2026-00042-2`, `-3` …
  (`datenbank.fassung_nummer`, `nummern.VORLAEUFIG`). Eine Staffel-Kennung `-01` wäre davon nicht unterscheidbar.

## 6. Codepfade, die heute zwingend eine `angebot_id` bzw. das Angebotsfenster brauchen

| Bereich | Einstieg | Bindung |
|---|---|---|
| Rechnen | `rechnen.optimieren`, `rechnen.kalkulation`, `rechnen.einstellungen_angebot` | **keine**: nur `kopf`, `positionen`, `k`, `tabellen`, `einst` |
| PDF-Inhalt | `ausgabe.angebot(kopf, positionen, kalk_zeilen, k, einst, staffelpreise)`, `pdf.angebot_pdf(pfad, kopf, ang, einst)`, `englisch.angebot` | **keine** |
| Angebots-Check | `angebot_check.punkte(kopf, positionen, status, stand, summen, …)` | keine (Daten), Aufruf aus dem Fenster |
| PDF erzeugen, Ablage, Akte | `AngebotAusgabe.angebot_pdf`, `_vor_ausgabe`, `nummer_endgueltig`, `angebotsordner`, `akte_ablage`, `akte_ausgabe` | `self.id`, `self.kopf` des Fensters |
| Versand/Mail | `AngebotAusgabe.angebot_mail`, `angebot_mail.py`, `angebote.versand` | `angebot_id` |
| Status/Vorgang | `datenbank` `vorgang`, `cockpit`, Wiedervorlage/Nachfassen | `angebot_id` |
| Auftrag | `auftrag.abfragen`, `auftrag_start`, `auftragsbestaetigung_pdf`, AV/Produktion/QS | `angebot_id` |
| Festschreiben | `rechnen.preisbasis_aus`, `db.preisbasis_speichern` | Daten bzw. `angebot_id` |
| Historie | `verlauf.py` (ganzes Angebot) | `angebot_id` |
| Archiv/Teilen | `archiv.JE_ANGEBOT`, `datenbank.ANGEBOTS_TABELLEN` | über `angebot_id`, nimmt `staffel_stufen` mit |

Folgerung: Rechnen und PDF-Inhalt lassen sich mit einem Stufen-Kontext ohne Umbau wiederverwenden. Alles, was
schreibt (Versand, Status, Auftrag, Ablage), hängt an der `angebot_id`.

## 7. Vorhandene Tests (Bezug)

`test_staffelpreise.py` (577 Zeilen), `test_staffel_wie_angebot.py` (Gleichheit Stufe = Angebot),
`test_staffel_mindestmarge.py`, `test_fracht_paket_staffel.py`, `test_gewinn_gestaffelt.py`, `test_abruf_angebot.py`,
`test_neue_fassung.py`, `test_angebot_varianten.py`, `test_auftrag.py`, `test_auftragsbestaetigung.py`,
`test_rahmenauftrag.py`, `test_fracht_angebot.py`. In dieser Phase nicht ausgeführt (keine Codeänderung).
