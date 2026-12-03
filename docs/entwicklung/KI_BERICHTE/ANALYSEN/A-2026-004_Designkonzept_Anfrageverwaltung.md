# A-2026-004 Paket 2 – Designkonzept und Komponentenplan Anfrageverwaltung

| | |
|---|---|
| Auftrag | A-2026-004, Paket 2 (Designkonzept und Prototyp) |
| Grundlage | [Audit und Funktionsinventar](A-2026-004_Phase0_Audit_Anfrageverwaltung.md), Stand #784 (0.9.625) |
| Vorher-/Nachher-Seite | https://claude.ai/artifact/BehUqxRvQkVYas1mJMbHmw (Vorher: echte Bilder 0.9.625 bei 1366 × 768 mit erfundenen Testanfragen; Nachher: Entwurf, vier Ansichten, Reiter klickbar) |
| Status | **freigegeben 03.12.2026** (alle Empfehlungen, F1–F6 wie empfohlen); kein Programmcode geändert |

## 1. Leitidee

Drei Ebenen, links nach rechts: **Orientierung** (Ansichtsnavigation), **Auswahl** (Arbeitsliste), **Bearbeitung**
(Anfrage). Je Anfrage steht der nächste Schritt sichtbar unter dem Kopf, und es gibt genau eine hervorgehobene
Hauptaktion. Alles kommt aus dem Designsystem „Klar“ (`design.py`, `stil.py`, `bausteine.py`); keine festen Farben
mehr in der Seite, damit Hell, Dunkel und Hoher Kontrast ohne Zutun stimmen.

```text
┌ Anfragen · Outlook: letzter Abruf 16:52 ──────────── [Suchen … Strg+F] [↻ Aktualisieren] [⋯] ┐
├────────────┬──────────────────────────┬─────────────────────────────────────────────────────┤
│ ARBEITSLISTE│ [Bearbeiter▾][Kunde▾]   │ Betreff (groß)                                       │
│ Neu       4 │ [Priorität▾][Weitere▾]  │ A-Nr · Von · Eingang · Letzte Aktivität              │
│ Meine     2 │ [Sortierung: Standard▾] │ [Status][Priorität][Bearbeiter][✓ Antwort bis …]     │
│ Prüfbed.  0 │ Chips: Bearbeiter PB ✕  │┌ Nächster Schritt: Kalkulieren · fällig 04.12. ─────┐│
│ Kalkul.   4 ├──────────────────────────┤│ Fehlt: Wunschtermin           [Rückfrage…][Wartet…]││
│ Warten    0 │ A-…02 Kunde      02.12. │└────────────────────────────────────────────────────┘│
│ Überfäll. 4 │ Betreff                  │ Übersicht · E-Mails 1 · Dateien 2 · Technik · Verlauf│
│ ABLAGE      │ [Kalkulieren][✓ bis 04.12]│  Karten: Kunde/Herkunft · Stand · Hinweise · Nachricht│
│ In Bearb. 4 │ A-…04 …                  │                                                      │
│ Erledigt  0 │ …                        │                                                      │
│ Keine A.  0 │                          ├──────────────────────────────────────────────────────┤
│ Gelöscht  0 │ 4 Anfragen               │ [PB (ich)▾][Bearbeiter ändern][Erledigt] [Weitere ▾][Kalkulieren ↵]│
└────────────┴──────────────────────────┴─────────────────────────────────────────────────────┘
```

## 2. Bereiche im Einzelnen

**Seitenkopf** (`bausteine.seitenkopf`): Titel, Untertitel mit Outlook-Stand (heute `ol_status`), Suche (Strg+F,
150 ms Verzögerung), Aktualisieren (F5), Menü „⋯“ mit Outlook …, Auswertung, Abwesenheit … . Lesefehler und
Outlook-Rückstau als `hinweisband` unter dem Kopf.

**Ansichtsnavigation** (neuer Baustein `ansichtsliste`): Gruppe „Arbeitsliste“ (`ast.FILTER` ohne Erledigt),
Gruppe „Ablage“ (In Bearbeitung, Erledigt, Keine Anfrage, Gelöscht = `ORDNER`). Zähler als Chip, Überfällig mit
Warnstufe. Tastatur Alt+1 … Alt+0. Doppelte Einträge (Neu/Meine/Erledigt) nur einmal, wenn F1 freigegeben; sonst
beide Gruppen vollständig.

**Filter**: sichtbar Bearbeiter, Kunde, Priorität; „Weitere Filter“ klappt eine Fläche auf mit Daten, Mail-Art,
Zeitraum und den 11 Schnellfiltern als Häkchen. Jeder aktive Filter als Chip mit ✕, dazu „Alle zurücksetzen“
(bestehendes `filter_zuruecksetzen`). Filter aus der Startseite erscheint ebenfalls als Chip. „Wichtig zuerst“ wird
ein Eintrag der Sortierauswahl.

**Arbeitsliste** (Model/View statt `QTableWidget`): zweizeiliger Eintrag mit Nr., Kunde, Datum / Betreff /
Chips (Status oder nächste Aktion, Frist mit Zeichen ✓ ! , Priorität ab hoch, Bearbeiter, Dateiarten, Kunde prüfen,
Mail-Art wenn nicht Anfrage). Fett = meine (wie heute). Dichte „kompakt“ zeigt eine Zeile je Anfrage. Kontextmenü mit
denselben Aktionen wie unten, Enter/Doppelklick = Hauptaktion (wie heute), Ziehen von Dateien/Mails auf einen Eintrag
bleibt. Leerzustände: „Keine Anfragen in dieser Ansicht.“ bzw. „Keine Treffer für diese Suche · Filter
zurücksetzen“.

**Detailkopf** (`karte`): Betreff, Nr., Von, Eingang, letzte Aktivität, Chips Status/Phase, Priorität, Bearbeiter,
Antwortfrist. Bleibt beim Reiterwechsel stehen.

**Nächster Schritt** (`hinweisband`-Variante): Text aus `aufg.text`, Frist, Zuständiger, Wartegrund, fehlende
Angaben, Nachfassen; rechts die passenden Knöpfe (Rückfrage …, Wartet … / Warten beenden, Antwort erhalten,
Erinnerung …). Farbe nach Stufe (`aufg.naechste["stufe"]`), immer mit Text. Ohne Frist: „Keine Frist gesetzt“.

**Reiter**
- Übersicht: Karten „Kunde und Herkunft“ (Inhalt von `herkunft_html` als Wertzeilen, Korrektur-Links im Menü
  „Kunde ▾“), „Stand“ (Phase, Mail-Art, Bearbeitungsstand, Angebote mit Summe, Versand), „Hinweise“ (Fehlt,
  Nachträge, Gehört vielleicht zu, Aussortier-/Werbe-Vorschlag, Bearbeiter-Vorschlag, Virus), „Nachricht“ (erste
  Mail, kopierbar), „Notizen“.
- E-Mails: alle Mails der Akte (`_mails`) links, gewählte Mail rechts mit Kopfdaten und Text.
- Dateien: `DokumentePanel` unverändert in der Funktion, Virenstatus und Rolle als Spalten statt im Übersichtstext.
- Technik: Erkannt/Fehlt, technische Angaben, lokale KI, Mail-Art mit Gründen, Vormessung, Wiederholteile, je
  Wert mit Sicherheitszeichen und Fundstelle.
- Verlauf: Chronik und Verlauf zusammen (heute doppelt).

**Aktionsleiste**: Bearbeiter-Auswahl links; je Status zwei bis drei sichtbare Aktionen, „Weitere Aktionen ▾“,
ganz rechts die Hauptaktion. Löschen nur im Menü, abgesetzt, rot, mit dem heutigen Dialog.

| Status | Hauptaktion | sichtbar | im Menü „Weitere Aktionen“ |
|---|---|---|---|
| Neu | Übernehmen | Kalkulieren, Keine Anfrage … | Zuweisen …, Aus letztem Angebot, Notiz, Bearbeitungsstand, Priorität, Phase, Mail-Art, Löschen … |
| In Bearbeitung | Kalkulieren | Bearbeiter ändern, Als erledigt markieren | Aus letztem Angebot, Notiz, Bearbeitungsstand, Priorität, Zurückgeben, Phase, Mail-Art, Löschen … |
| Erledigt / Keine Anfrage | Wieder öffnen | – | Notiz, Löschen … |
| Gelöscht | Wiederherstellen | – | – |

Rückfrage …, Wartet …, Warten beenden, Antwort erhalten sitzen im Band „Nächster Schritt“. Sichtbarkeit und Freigabe
kommen 1:1 aus den Regeln in `_knoepfe` (Lesemodus, „eigen“, Admin, Virus-Sperre); eine gesperrte Aktion bleibt
sichtbar mit Grund im Tooltip (heute nur bei Virus).

**Adaptiv**: Splitter Liste/Detail wie heute (Breite gemerkt). Unter 1.280 px Fensterbreite (F5): Navigation wird
eine Klappliste über der Liste, Detail als eigene Ansicht mit „← Liste“. Mindestgröße 1024 × 640. Keine festen
Mindestbreiten mehr außer Suche (240 px).

## 3. Komponentenplan (PySide6, vorhandene Technik)

Neue Dateien statt weiterem Wachstum von `anfragen_seite.py`:

| Datei | Inhalt | Ersetzt |
|---|---|---|
| `bausteine.py` (Erweiterung) | `ansichtsliste`, `filterchip`, `chipzeile`, `leerzustand`, `aktionsmenue` – allgemein, auch für andere Seiten | – |
| `anfragen_ansicht.py` | Ansichtsnavigation + Filterleiste + Chips; hält den Filterzustand, ruft `sichtbare()` | Leisten in `__init__` 92-220 |
| `anfragen_liste.py` | `AnfragenModell` (QAbstractListModel über `sichtbare()`), `EintragDelegate`, Kontextmenü, Ziehen | `QTableWidget`, `liste_fuellen` |
| `anfragen_detail.py` | Kopfkarte, Band „Nächster Schritt“, Reiter Übersicht/E-Mails/Technik/Verlauf | `kopf`, `inhalt`, `_zeigen`, `_erkannt_html` (Anzeige) |
| `anfragen_aktionen.py` | Aktionsregister: je Aktion `id, text, sichtbar(a), freigabe(a) -> (bool, grund), ausfuehren` → ruft die vorhandenen Methoden von `AnfragenSeite` | Knopfzeilen 259-338, `_knoepfe` |
| `anfragen_seite.py` | bleibt Steuerung: Laden, Takt, Outlook, alle Aktionsmethoden; baut die Teile zusammen | – |

Regeln: keine Fachlogik in den neuen Dateien (nur Anzeige und Weiterleitung); keine neue Abhängigkeit; Daten der
Liste ohne Mail-Lesen (wie heute), Erkennung nur für die gewählte Anfrage; Auswahl über die Anfrage-Nr.

Testschnittstelle (R2 im Audit): `seite.zeilen()` (sichtbare Nummern), `seite.zelle(nr, feld)`,
`seite.kopf_text()`, `seite.aktion(id)` (sichtbar/frei/ausführen). Die bestehenden Tests werden in Paket 3 schrittweise
darauf umgestellt; ihre fachlichen Aussagen bleiben gleich.

## 4. Umsetzungspakete nach Freigabe

| Paket | Inhalt | Risiko | Vorbedingung |
|---|---|---|---|
| 3 | Bausteine, Grundgerüst, Testschnittstelle, alte Leisten noch parallel | mittel | Freigabe, Kette #774-#784 gemergt, Abgleich C-2026-003 |
| 4 | Arbeitsliste Model/View, Filter/Chips, Sortierung, Kontextmenü, Tastatur, Leerzustände | hoch | 3 |
| 5 | Detail: Kopf, nächster Schritt, Reiter | mittel | 3 |
| 6 | Aktionsregister, Leiste, Menüs, Doppelklick-Schutz, Bestätigungen; Vergleichstest Status × Rolle × Lesemodus alt = neu | mittel | 5 |
| 7 | Bilder 1920/1600/1366 + Mindestgröße bei 100/125/150 %, Hell/Dunkel/Kontrast, Messung `werkzeuge/anfragen_last.py --oberflaeche` vorher/nachher, Anleitung | niedrig | 4-6 |

Jedes Paket ein eigener Draft-PR mit Vorher-Nachher-Bildern; Version erst direkt vor dem freigegebenen Merge.

## 5. Ergänzung A – Paket M (Module vollständig ausblenden)

Programmweit, deshalb eigene PR-Reihe, unabhängig vom Redesign:

- **M1 Rundgang-Test** (keine Verhaltensänderung): startet das Hauptfenster je Schalter aus (30 Funktionen,
  7 Lizenzmodule, `auftraege_aktiv`, `versand_aktiv`, `fertigung_aktiv`, `lager_aktiv`, `reste_aktiv`,
  `anfragen_verwaltung`), sammelt alle sichtbaren Einstiege (Seitenleiste, Reiter, Befehlssuche/`aktionen`,
  Werkzeugleiste, Menü Datei, Startseiten-Kacheln, Einstellungsseiten, Kontextmenüs der Hauptseiten) und meldet
  jeden, der zum ausgeschalteten Modul gehört. Ergebnis: vollständige Lückenliste.
- **M2 eine Quelle**: `funktionen.py` wird das zentrale Verzeichnis auch für Aufträge, Versand, Fertigung, Lager,
  Reste und Anfragen (bestehende Einstellungen bleiben die Werte, keine Datenänderung); jede Aktion/Seite trägt ihr
  Modul; `aktionen.sichtbar`, `fenster.rechte_anwenden`, Startseite und Menüs fragen nur noch `funktionen.an`.
  Rollen bleiben zusätzlich.
- **M3 Lücken schließen** inkl. direkter Aufrufe (Kürzel, Links, `_seite_zeigen`), Testmatrix aus A.5 als
  automatischer Test, Umschalten zur Laufzeit.

In der neuen Anfrageverwaltung fragt das Aktionsregister das Modul jeder Aktion (z. B. Phase „Auftrag erhalten“
nur mit Aufträgen, Versand bestätigen nur mit „Angebot per E-Mail“).

## 6. Offene Fragen

F1 bis F6 siehe Audit Abschnitt 7 und die Vorher-/Nachher-Seite. Dazu für Paket M: Reihenfolge M vor oder parallel
zum Redesign (Empfehlung: M1 sofort nach Freigabe, weil es nur misst).
