# A-2026-007 – STEP-Bauteilerkennung verbessern, manuelle Klassifizierung erweitern und Normteilkatalog aufbauen

**Projekt:** Rohrlaser-Kalkulation  
**Auftragnehmer:** Claude  
**Fachliche Freigabe:** Patrick Brundiers  
**Priorität:** Sehr hoch  
**Status:** Code-Audit und Entwicklungsauftrag – zuerst Analyse/Konzept, Umsetzung nach Freigabe  
**Untersuchter Repository-Stand:** `main`, Commit `e1a9c23d7347145a10806103fec7cd82bc17775e` (03.12.2026)  
**Betroffene Bereiche:** STEP-Messung, Bauteilklassifizierung, Norm-/Zukaufteilerkennung, STEP-Prüfdialog, manuelle Artwahl, Lern-/Korrektursystem, Katalogstammdaten und Übernahme in die Kalkulation.

---

## 1. Ziel des Auftrags

Die automatische STEP-Erkennung muss deutlich zuverlässiger werden. Das Programm soll ein importiertes Bauteil korrekt als Fertigungsteil, Halbzeug oder Zukaufteil einordnen und dabei insbesondere diese Gruppen zuverlässig unterscheiden:

1. **Rohre und Profile:** Rundrohr, Quadratrohr, Rechteckrohr, Ovalrohre, Sonderprofile, U-/C-/L-/T-Profile, I-/H-Träger, Flachstahl, Vollmaterial, offene/geschlossene Profile, Biegerohre und Knickrahmen.
2. **Bleche und Kantteile:** ebene Bleche, Laserteile aus Blech, gekantete Bleche, L-/U-/C-/Z-/Hut-/Wannen-/Dach-/S-Kantteile, mehrachsige Kantteile mit mehreren Biegelinien und Grenzfälle zwischen gewalztem Profil und Kantteil.
3. **Drehteile:** glatte Drehteile, Stufenwellen, Bundbuchsen, Drehbund-/Bundgeometrien, Flansche, Absätze, Einstiche und Fasen, Hohl- und Voll-Drehteile sowie kurze dickwandige Buchsen und Hülsen.
4. **Frästeile:** Fräsblöcke, Platten mit Taschen, Winkelblöcke, prismatische Teile mit Bohrungen, Taschen, Absätzen und Fasen sowie gefräste Sonderteile, die aktuell möglicherweise als Rohr, Profil oder Blech eingeordnet werden.
5. **Normteile und sonstige Zukaufteile:** Schrauben, Muttern, Scheiben, Sicherungsringe, Niete, Stifte, Gewindestangen/-bolzen, Gewindeeinsätze, Nietmuttern, Lager, Kugeln, Passfedern, Hülsen/Buchsen, genormte Halbzeuge und kundenspezifische Kaufteile.
6. **Nicht eindeutig erkannte Teile:** unbekannte oder unvollständig messbare Körper, mehrere verschmolzene Einzelteile und mehrdeutige Geometrien.

Neben der automatischen Erkennung muss vor allem die **manuelle Korrektur im STEP-Prüfdialog deutlich erweitert** werden. Patrick muss ein falsch erkanntes Teil gezielt auf die richtige Art und Unterart umstellen können – auch dann, wenn die automatische Erkennung dafür noch keine passende Alternative bereitstellt.

Für Normteile ist zusätzlich ein **zentraler, strukturierter Normteilkatalog** aufzubauen. Die Erkennung darf nicht allein vom Bauteilnamen, einer DIN-/ISO-Nummer oder einer einzelnen geometrischen Eigenschaft abhängen. Sie muss Katalogdaten, Geometrie, Maße, Normmerkmale und die vorhandenen Quellen gemeinsam auswerten.

**Ziel ist eine verlässliche Bauteilklassifizierung, keine bloße Umbenennung.** Bei einer manuellen Umstellung müssen die richtigen Messwerte, Geometriedaten, Werkstoff-/Profilfelder, Artikeltypen, Einkaufskategorien und Kalkulationswege verwendet werden.

---

## 2. Code-Audit – tatsächlich vorhandene Architektur

Die Prüfung erfolgte auf dem oben genannten `main`-Commit. Claude muss vor der Umsetzung den dann aktuellen Repository-Stand erneut feststellen und alle Änderungen seit diesem Commit berücksichtigen.

Untersuchte bzw. maßgebliche Einstiegspunkte:

| Datei | Aufgabe |
|---|---|
| `programm/step_messung/step_arten.py` | Zentrale Entscheidung zwischen Blech, Rohr/Profil und Dreh-/Frästeil |
| `programm/step_messung/step_drehfraes.py` | Geometrische Erkennung von Dreh- und Frästeilen |
| `programm/step_messung/step_ergebnis.py` | Versioniertes Mess-Ergebnisformat |
| `programm/rohrlaser/step.py` | Artgruppen, Alternativen, Umschalten, manuelles Nachtragen und Übernahme |
| `programm/rohrlaser/step_dialog.py` | STEP-Prüfdialog und manuelle Auswahl |
| `programm/rohrlaser/zukaufteile.py` | Erkennung und manuelle Entscheidung Normteil/Zukauf/Fertigung |
| `programm/rohrlaser/importprofil.py` | Artikelbenennung, Normteilbegriffe und kundenspezifische Importprofile |
| `programm/rohrlaser/drehfraes.py` | Datenmodell, Beschreibung und Zukaufartikel für Dreh-/Frästeile |
| `programm/rohrlaser/step_viewer.py` | Bauteilansicht, Korrekturen und gemerkte Entscheidungen |
| `programm/rohrlaser/lernen.py` | Gemeinsame Lernzentrale |
| `programm/rohrlaser/bauteil_analyse.py` | Abgeleitete Bauteilmerkmale und Konfidenz |
| `programm/rohrlaser/step_pruefung.py` | Plausibilitäts- und Sicherheitsinformationen zur Messung |

Wichtige vorhandene Testdateien:

- `tests/test_art_auswahl.py`
- `tests/test_kantteile_vielfalt.py`
- `tests/test_step_kritisch.py`
- `tests/test_step_bleche.py`
- `tests/test_drehfraes.py`
- `tests/test_zukaufteile_step.py`
- `tests/test_normteil_vorab.py`
- `tests/test_normteil_lernen.py`
- `tests/test_blech_editor.py`
- `tests/test_step_referenz.py`

Diese Tests sind zu erhalten und auszubauen. Nicht durch vereinfachte neue Tests ersetzen.

---

## 3. Konkrete Befunde aus dem aktuellen Code

### 3.1 Drei übergeordnete Artgruppen

In `step_arten.py` sind aktuell drei Gruppen definiert: `Blech`, `Rohr/Profil` und `Dreh-/Frästeil`. `gruppe()` ordnet ebene und gekantete Bleche der Blechgruppe zu, Dreh- und Frästeile der Dreh-/Fräsgruppe und die übrigen Messungen der Gruppe Rohr/Profil zu.

Jedes Teil soll in den drei Gruppen gemessen werden oder für eine nicht verfügbare Gruppe einen Grund erhalten. Alternative Messungen werden in `alternative` bzw. `arten` aufbewahrt.

**Befund:** Die vorhandene Mehrfachmessung ist eine gute Grundlage. Die drei Gruppen sind aber nur eine grobe Klassifizierung. Fachlich wichtige Unterarten – insbesondere Kantteil, Drehbund, Buchse, Welle, Flansch, Fräsblock, Vollmaterial und Normteil – sind nicht alle gleichwertig als eigenständige manuelle Auswahl verfügbar.

**Auftrag:** Vorhandene Mehrfachmessung erhalten und das Modell um eine feinere Bauteilklasse/Unterart und eine getrennte Beschaffungs-/Fertigungsentscheidung erweitern. Kein paralleles zweites Erkennungssystem entwickeln.

### 3.2 Regelwerk: Erste passende Regel entscheidet

In `step_arten.py` enthält `REGELN` unter anderem Biegerohr/Knickrahmen, Kantteil mit Biegeradien, Rohr mit verschmolzenem Blech, Dreh-/Frästeil und Messung. Die erste zutreffende Regel bestimmt die aktuelle Art. Weitere Korrekturen erfolgen über `NACHREGELN`, unter anderem Flachstahl → Blech, Sonderprofil → Kantteil, Winkel ohne Normmaß → Kantteil und Klotz → Frästeil.

**Risiko:** Bei konkurrierenden Treffern kann eine frühe Regel eine später passendere Interpretation verdrängen.

**Auftrag:** Jede Regel mit Voraussetzungen, Ausschlüssen, Reihenfolge und Testfällen dokumentieren. Kandidaten und Gegenargumente erfassen. Bei mehreren plausiblen Treffern Alternativen samt Gründen aufbewahren. Regelreihenfolge anhand einer Referenzsammlung validieren. Eine Regel muss begründen, warum ein Teil als Rohr, Profil, Blech/Kantteil, Drehteil oder Frästeil eingeordnet wurde.

### 3.3 Kantteil-Erkennung

`tests/test_kantteile_vielfalt.py` und `tests/test_step_kritisch.py` enthalten bereits Fälle für L-/U-/C-Geometrien, scharfkantige und gerundete Winkel, Biegeradien, ungleiche Schenkel, Hut-/Z-/Dach-/Wannen-/S-Formen, mehrachsige Halter und Chassis.

Die Fachregeln unterscheiden unter anderem gewalzte L-Profile von Kantteilen anhand von Radien, Blechdicke, Abwickelbarkeit und vorhandenen Profilstammdaten.

**Verbesserungsbedarf:** komplexe Kantteile mit mehreren Biegeachsen, Sicken, Rückkantungen, kurzen Schenkeln, wechselnden Radien, Ausklinkungen und fehlgeschlagener Abwicklung. Kantteile können durch viele ebene Flächen wie Frästeile oder offene Sonderprofile wirken.

**Auftrag:** Kantteil-Erkennung anhand vollständiger Geometrie und Abwickelbarkeit bewerten. Biegeachsen, Blechdicke, Innen-/Außenradien, Wandkontinuität und Abwicklung gemeinsam heranziehen. Ein Teil mit fehlerhafter oder unvollständiger Abwicklung nicht als sicher erkanntes Kantteil ausgeben. Gefaltete 3D-Geometrie gegen das STEP-Netz prüfen.

### 3.4 Drehteil- und Drehbund-Erkennung

`step_drehfraes.py` bewertet die Drehsymmetrie von Flächen um eine gemeinsame Achse und berücksichtigt Zylinder, Kegel, Radien, Stirnflächen, Außen-/Innendurchmesser, Absätze, Einstiche, Sackbohrungen und bestimmte Querbearbeitungen. Im Code liegen feste Grenzwerte wie `DREH_ANTEIL`, `DREHFRAES_ANTEIL`, `GEDRUNGEN`, `BUCHSE_WAND`, `WINKEL_TOL` und `ACHS_TOL`.

**Besonderer Schwerpunkt: Drehbund und Bundgeometrien.** Zu unterscheiden sind Drehbund, Bundbuchse, Stufenwelle, Flansch, Ring, Buchse, gedrehte Teile mit Querbohrung und Rohr mit angeschweißter Lasche/Kopfplatte.

**Auftrag:** Drehbund-/Flanschgeometrien als eigene Testgruppe ergänzen. Hauptachse und vollständige Drehsymmetrie bestimmen; Außen- und Innenstufen getrennt auswerten; umlaufende Bunde, Absätze, Einstiche, Fasen und Radien erkennen. Querbohrungen und Schlüsselflächen als Zusatzmerkmale behandeln. Ein Rohr mit aufgeschweißtem Blech/Flansch darf nicht allein wegen des Anbaus zum Drehteil werden. Mehrdeutige Geometrien behalten beide Messvarianten.

### 3.5 Frästeil-Erkennung

Die Erkennung bewertet unter anderem Anteil ebener Flächen, Freiformflächen, Hüllmaße, gedrungene Form, offene Profile, Wanddicke, Taschen, Absätze, Bohrungen und Fasen. Ein Frästeil kann als alternative Messung zu einem Rohr-/Profil- oder Blechkandidaten erzeugt werden. Der erzwungene Messpfad kann Werte aus dem Hüllquader verwenden und kennzeichnet das mit „von Hand gewählt“.

**Risiken:** Kantteile mit vielen ebenen Flächen, dickwandige Profile, gebohrte Fräsblöcke, Hohlkörper und verschmolzene Baugruppen.

**Auftrag:** Volumenfüllgrad, Wandkontinuität, Hohlräume, Taschen, Achsen, Flächenarten, Bauteilstruktur und Blechabwicklung gemeinsam bewerten. Eine Hüllquader-Näherung ausdrücklich als Näherung kennzeichnen und nie als vollständig gemessene Geometrie ausgeben.

### 3.6 Normteil-Erkennung im Ist-Zustand

`zukaufteile.py` erkennt Norm- und Zukaufteile anhand mehrerer Wege:
- bekannte DIN-/ISO-Normen im Namen,
- Lagerbezeichnungen,
- Begriffe aus der Normteilliste,
- geometrische Formmerkmale,
- eigene Importprofil-Begriffe,
- gelernte manuelle Entscheidungen.

Die Kategorien umfassen unter anderem Schrauben, Muttern, Scheiben, Sicherungsringe, Niete, Stifte, Gewindeeinsätze, Gewindestangen/-bolzen, Hülsen/Buchsen, Lager, Kugeln und Passfedern. Halbzeugnormen sollen nicht allein wegen des Begriffs DIN/ISO/EN ein Rohr oder Profil zum Normteil machen.

**Wichtiger Befund:** `zukaufteile.sicher_laut_name()` weist darauf hin, dass Teile mit einer sicher erkannten Norm im Bauteilnamen bereits im Messprogramm über `step_geometrie.normteil_laut_name` von der vollständigen Geometriemessung ausgenommen werden können. `zukaufteile.kann_fertigung()` erlaubt die Rückkehr zur Fertigung nur bei handangenommenen Zukaufteilen oder Normteilen, die vollständig vermessen wurden. Bei nur namenbasiert erkannten Normteilen fehlen deshalb unter Umständen die benötigten Geometriemaße.

**Auftrag:** Normteil-Erkennung nicht länger nur über Namen/Normbezeichnungen betreiben. Ein strukturiertes, pflegbares Normteilkatalog-Modul einführen (siehe Kapitel 6). Bei Umstufung eines nur namenbasiert erkannten Normteils auf Fertigungsteil die STEP-Geometriemessung gezielt nachholen. Ohne vollständige Messung darf die Umstellung nicht den Eindruck erwecken, das Teil sei technisch vollständig analysiert.

### 3.7 Manuelle Artwahl ist vorhanden, aber zu grob

Im `step_dialog.py` werden die vorhandene Art, Alternativmessungen, die drei Hauptgruppen, andere Profilformen und einige Sonderfälle angeboten. Nicht messbare Alternativen werden mit Grund angezeigt, aber deaktiviert.

`step.art_setzen()` wechselt zwischen Blech, Rohr/Profil und Dreh-/Frästeil. Die bisherige Messung bleibt im Pool. Zugehörige Eingaben wie Übernahmehaken, Profil, Werkstoff und Blech-Zukaufartikel werden beim Artwechsel zurückgesetzt, damit keine unpassenden Daten mitgenommen werden.

**Lücken und Risiken:**
- Unterarten wie Drehbund, Buchse, Stufenwelle, Flansch, Fräsblock und Sonderkantteil sind nicht als umfassende, direkte Auswahl verfügbar.
- Eine Art kann nur gewählt werden, wenn eine Messvariante vorhanden ist; nicht messbare Varianten bleiben deaktiviert.
- Die manuelle Auswahl muss auch einen kontrollierten Nachmess-/Näherungspfad ermöglichen.
- Ein Wechsel der Hauptgruppe kann Werte löschen, die der Benutzer anschließend erneut eingeben muss.
- Gelernte Artentscheidungen beruhen auf einem geometrischen Schlüssel aus Hüllmaßen, Volumen, Flächen- und Kantenzahl. Das ist nützlich, muss aber auf Kollisionen bei ähnlichen Teilen geprüft werden.

**Auftrag:** Einen vollständigen manuellen Klassifizierungsdialog bereitstellen, siehe Kapitel 7. Originalmessung, Alternativen und Benutzereingaben müssen reversibel erhalten bleiben.

### 3.8 Lernen aus Entscheidungen ist vorhanden, aber muss präziser werden

`step.py` enthält `ART_GELERNT`, `art_schluessel()`, `arten_gelernt_anwenden()` und `arten_gelernt_merken()`. `zukaufteile.py` besitzt mit `GELERNT`, `lern_schluessel()`, `gelernt_anwenden()`, `entscheidungen()` und `merken()` ein eigenes Lernsystem für die Unterscheidung Zukaufteil/Fertigungsteil samt Normteilkategorie. `step_viewer.korrekturen_merken()` schreibt Entscheidungen in die gemeinsamen Einstellungen.

**Auftrag:** Lernsysteme nicht blind ausweiten. Kollisionen des Geometrieschlüssels, Namensabhängigkeit, fehlende Kundenzuordnung, manuelle Art-/Unterartkorrektur, Lernhistorie und Rücknahme prüfen. Eine einzelne manuelle Korrektur darf nicht ungeprüft eine globale Regel für andere Teile erzeugen. Benutzer muss sehen können, welche gelernte Regel angewendet wurde, und sie zurücknehmen können.

---

## 4. Zielarchitektur: technische Geometrie, Klassifizierung und Beschaffung trennen

Das Datenmodell muss drei voneinander unabhängige Fragen beantworten:

1. **Was ist das Bauteil geometrisch?** Zum Beispiel Rohr, Kantteil, Drehbund, Fräsblock oder Sechskantmutter.
2. **Wie soll es gefertigt/bearbeitet werden?** Zum Beispiel Rohrlaser, Blechlaser, Abkanten, Drehen, Fräsen, Montage oder nicht durch uns gefertigt.
3. **Wie wird es beschafft/kalkuliert?** Zum Beispiel eigenes Halbzeug, Zukaufartikel, Normteil aus Katalog oder kundenseitig beigestellt.

Eine Geometrieklasse darf nicht automatisch die Beschaffungsart festlegen. Beispielsweise kann eine Buchse selbst gefertigt oder als Zukaufteil eingekauft werden. Eine Schraube bleibt geometrisch eine Schraube, auch wenn sie in einer Baugruppe enthalten ist.

Vorgeschlagenes fachliches Modell (an bestehende Datenstrukturen anpassen, nicht blind als neues JSON übernehmen):

```python
{
    "geometrieklasse": "Drehteil",
    "unterart": "Drehbund",
    "erkennung": {
        "quelle": "STEP-Geometrie + Normteilkatalog",
        "status": "prüfen",
        "gruende": ["umlaufender Bund erkannt", "Hauptachse eindeutig"],
        "alternativen": ["Frästeil", "Rohr/Profil"]
    },
    "fertigungsart": "Drehen",
    "beschaffungsart": "Zukaufteil",
    "normteil": {
        "katalog_id": None,
        "norm": None,
        "groesse": None,
        "status": "nicht zugeordnet"
    },
    "manuell": {
        "ueberschrieben": False,
        "ursprungswert": None,
        "bestaetigt_von": None,
        "datum": None
    }
}
```

Jede erkannte/überschriebene Klassifizierung benötigt:
- automatisch erkannte Klasse und Unterart,
- manuell bestätigte Klasse und Unterart, falls vorhanden,
- Quelle und Begründung,
- Messqualität und offene Prüfungen,
- alle verfügbaren Messvarianten,
- Katalogtreffer und Alternativtreffer,
- nachvollziehbare Änderungs-/Bestätigungshistorie.

---

## 5. Erkennungssystem für alle Bauteilgruppen verbessern

### 5.1 Kandidaten statt nur einer frühen Entscheidung

Für jedes messbare Teil alle sinnvollen Kandidaten sammeln. Die automatische Auswahl kann weiterhin einen Hauptvorschlag ausgeben, muss aber die konkurrierenden Kandidaten und deren Gründe verfügbar halten.

Pro Kandidat mindestens:
- Klasse und Unterart,
- Messvariante, die für diese Einstufung verwendet wurde,
- erkannte Geometriemerkmale,
- erfüllte Regeln,
- Gegenargumente/Ausschlüsse,
- fehlende Messwerte,
- Prüfstatus,
- Quelle und Algorithmusversion.

Eine Prozentzahl nur dann anzeigen, wenn die Werte tatsächlich kalibriert wurden. Bis dahin verständliche Zustände wie „sicher“, „wahrscheinlich“, „prüfen“, „mehrdeutig“ und „nicht messbar“ verwenden.

### 5.2 Rohre und Profile

- Profilform anhand Querschnitt und Wandstruktur bestimmen.
- Normprofile gegen die Profilstammdaten prüfen, aber nicht allein aufgrund ähnlicher Außenmaße zuordnen.
- Hohlräume/Kammern, Wanddicke, offene Seiten und Querschnittsverlauf berücksichtigen.
- Biegerohre und Knickrahmen von geraden Rohrstücken unterscheiden.
- Flachstahl, Vollmaterial und Sonderprofile nicht vorschnell als Bleche klassifizieren.
- Rohr mit Flansch, Lasche, Kopfplatte oder sonstigem Anbau von einem massiven Dreh-/Frästeil unterscheiden.
- Ein Profil mit Taschen/Bohrungen nicht allein dadurch zum Frästeil erklären.

### 5.3 Bleche und Kantteile

- Ebenes Blech von Vollmaterial, Flachstahl, Rohrwand und Fräsplatte unterscheiden.
- Blechdicke nicht aus einer einzelnen Fläche ableiten, sondern über mehrere Wandbereiche plausibilisieren.
- Kantungen, Biegelinien, Biegeachsen, Radien und Abwicklung auswerten.
- Kantteile mit mehreren Biegeachsen und Rückkantungen erfassen.
- Gefaltete 3D-Darstellung gegen die STEP-Geometrie prüfen.
- Fehler, fehlende Flächen oder nicht abwickelbare Geometrien sichtbar kennzeichnen.

### 5.4 Drehteile und Drehbund

- Hauptdrehachse robust bestimmen.
- Zylindrische, konische und toroidale Flächen der Achse zuordnen.
- Stufen, Bund, Absatz, Einstich, Fase, Radius, Innenbohrung und Sackbohrung getrennt klassifizieren.
- Drehteil mit Querbohrung von einem Frästeil unterscheiden.
- Drehbund mit angeschweißtem Flansch und Rohr mit Kopfplatte abgrenzen.
- Maße für Außendurchmesser, Innendurchmesser, Bunddurchmesser, Bundbreite und Gesamtlänge erfassen.

### 5.5 Frästeile

- Volumenkörper, Hüllquader und Volumenfüllgrad zusammen auswerten.
- Taschen, Absätze, Durchgangs-/Sackbohrungen, Querbohrungen und Freiformflächen erfassen.
- Hohlteile/Kantteile und verschmolzene Baugruppen als Gegenprüfung berücksichtigen.
- Maße Länge/Breite/Höhe sowie Bohrungs-/Taschenmerkmale ausgeben.
- Hüllquader-Näherung klar von vollständiger Geometriemessung trennen.

### 5.6 Mehrkörper- und verschmolzene Geometrien

- STEP-Baugruppenstruktur und Körperzuordnung erhalten.
- Verschmolzene Normteile, angeschweißte Bolzen, Muttern, Laschen und Kopfplatten erkennen, ohne sie versehentlich als eigenes Fertigungsteil oder als Teil des Grundkörpers falsch zu verbuchen.
- Verdacht auf mehrere Teile in einem Körper sichtbar kennzeichnen.
- Nicht ungefragt automatisch zerlegen oder Einzelteile verlieren.

---

## 6. Neuer zentraler Normteilkatalog – verbindlicher Entwicklungsumfang

### 6.1 Grundentscheidung

Es ist ein eigener, strukturierter **Normteilkatalog** als Stammdatenmodul in der Rohrlaser-Kalkulation aufzubauen.

**Die Normteilerkennung darf künftig nicht ausschließlich vom Namen, einer Normnummer oder der Form abhängen.** Der Katalog wird zur fachlichen Referenz, mit der die erkannte STEP-Geometrie abgeglichen wird.

Der Katalog muss auch dann einen Kandidaten finden können, wenn der STEP-Dateiname beispielsweise nur `Part17`, `Body3`, eine interne Artikelnummer oder gar keinen aussagekräftigen Namen enthält.

### 6.2 Katalogstruktur

Jeder Katalogeintrag soll – soweit für die jeweilige Normteilfamilie relevant – mindestens folgende Daten führen:

| Feld | Inhalt |
|---|---|
| Katalog-ID | Eindeutige interne, unveränderliche ID |
| Kategorie | Schraube, Mutter, Scheibe, Stift, Niet, Lager, Sicherungsring, Gewindeeinsatz usw. |
| Unterkategorie | Zum Beispiel Sechskantschraube, Zylinderschraube, Senkschraube, Bundmutter, Flanschmutter |
| Normfamilie | DIN, EN, ISO oder Hersteller-/Werksnorm |
| Normnummer | Nummer und ggf. Teil/Blatt |
| Normausgabe/Stand | Version bzw. Gültigkeitsstand, soweit bekannt |
| Normbezeichnung | Lesbare, normalisierte Bezeichnung |
| Aliasnamen | Schreibweisen und gebräuchliche Kurzbezeichnungen |
| Größenparameter | Zum Beispiel M6, Ø10, SW13, Länge 30 mm |
| Geometrieparameter | Durchmesser, Innen-/Außenmaß, Höhe, Breite, Schlüsselweite, Gewindelänge, Bundmaß usw. |
| Toleranzen | Erlaubte Maßbereiche bzw. Vergleichstoleranzen pro Parameter |
| Geometrieklasse | Erwartete Grundform und wesentliche Merkmale |
| Material/Varianten | Optional, z. B. Stahl, Edelstahl, Festigkeitsklasse, Werkstoff, Oberfläche |
| Referenzgeometrie | Optionaler Fingerabdruck oder geprüfte Referenz-STEP-Datei |
| Artikel-/Lieferantenzuordnung | Interne Artikelnummern und Lieferantenartikel, sofern vorhanden |
| Aktivstatus | Aktiv, veraltet, ersetzt, gesperrt |
| Datenherkunft | Quelle, Importdatum, Bearbeiter, Lizenz-/Nutzungsnachweis |

Ein Normteil kann mehrere Varianten und Größen besitzen. Normfamilie und konkrete Größe müssen getrennte Datensätze oder eindeutig verknüpfte Varianten sein.

### 6.3 Start-Kategorien des Katalogs

Mindestens folgende Familien als Katalogstruktur vorsehen:

**Schrauben und Bolzen**
- Sechskantschrauben,
- Zylinderschrauben mit Innensechskant,
- Senkschrauben,
- Linsenkopf-/Flachrundschrauben,
- Gewindestifte,
- Stiftschrauben/Gewindebolzen,
- Passschrauben,
- Bundschrauben und Flanschschrauben.

**Muttern**
- Sechskantmuttern,
- niedrige Sechskantmuttern,
- hohe Muttern,
- selbstsichernde Muttern,
- Flanschmuttern,
- Hutmuttern,
- Vierkantmuttern,
- Nietmuttern und Einpressmuttern,
- Gewindeeinsätze.

**Scheiben und Ringe**
- normale Unterlegscheiben,
- große Scheiben,
- Karosseriescheiben,
- Federringe, Sicherungsscheiben,
- Sicherungsringe innen/außen,
- Distanz- und Passscheiben.

**Stifte und Niete**
- Zylinderstifte,
- Kegelstifte,
- Spannstifte,
- Kerbstifte,
- Blindniete,
- Vollniete,
- Nietbolzen.

**Weitere Norm- und Kaufteile**
- Lager und Wälzlager,
- Kugeln,
- Passfedern,
- Hülsen und Buchsen,
- Gewindestangen,
- Schmiernippel und weitere häufige Verbindungselemente.

Der Katalog soll erweiterbar sein. Diese Startliste ist keine Beschränkung auf nur diese Kategorien.

### 6.4 Geometrische Referenzmerkmale je Normteilfamilie

Der Katalog darf nicht nur Textinformationen enthalten. Für die automatisierte Erkennung sind je Kategorie typische Geometrieparameter und Merkmale zu hinterlegen.

Beispiele:

**Sechskantschraube:**
- Gewinde-/Schaftdurchmesser,
- Gesamtlänge und Schaftlänge,
- Schlüsselweite,
- Kopfhöhe,
- Kopfform,
- Kopfauflagefläche,
- ggf. Teilgewinde/Vollgewinde, soweit aus dem Modell erkennbar.

**Zylinderschraube:**
- Schaftdurchmesser und Länge,
- Kopfdurchmesser und Kopfhöhe,
- Innensechskant: Schlüsselweite und Tiefe,
- ggf. Gewindeausführung.

**Sechskantmutter:**
- Gewinde-/Bohrungsdurchmesser,
- Schlüsselweite,
- Höhe,
- Fasen,
- ggf. Sicherungs-/Klemmmerkmale.

**Scheibe:**
- Außen-Ø,
- Innen-Ø,
- Dicke,
- ggf. Senkung/Prägung.

**Zylinderstift/Spannstift:**
- Durchmesser,
- Länge,
- Fasen,
- Schlitz-/Federmerkmale, wenn modelliert.

**Lager:**
- Innen-Ø,
- Außen-Ø,
- Breite,
- ggf. Flansch- und Befestigungsmerkmale.

Die tatsächliche Geometrie ist je Familie aus den Norm-/Katalogdaten abzuleiten und durch Testmodelle zu belegen. Keine Maße oder Normwerte frei erfinden.

### 6.5 Mehrstufige Katalog- und Geometrieerkennung

Die Erkennung soll die Quellen kombinieren und ihre Beweiskraft unterscheiden:

1. **Exakte Katalogzuordnung:** Name/Norm/Artikelnummer stimmt eindeutig mit einem aktiven Katalogeintrag überein und die vorhandenen Maße widersprechen nicht.
2. **Geometrischer Katalogtreffer:** Name ist leer oder generisch, aber Geometrieparameter und Maße stimmen innerhalb der hinterlegten Toleranzen mit genau einer Katalogvariante überein.
3. **Kombinierter Treffer:** Name/Norm und Geometrie stützen denselben Eintrag.
4. **Mehrdeutige Kandidaten:** Mehrere Varianten oder Familien passen – Auswahl durch den Benutzer erforderlich.
5. **Nur Formähnlichkeit:** Geometrie wirkt wie eine Schraube, Mutter oder Scheibe, aber Größe/Norm ist nicht eindeutig – nur Vorschlag, kein automatisches Normteil.
6. **Kein Treffer:** Als unbekanntes Bauteil bzw. allgemeines Zukaufteil/Fertigungsteil weiterführen; keine Norm erfinden.

**Wichtig:** Geometrie und Maße müssen den Treffer plausibilisieren. Ein Bauteilname `DIN 933` darf nicht genügen, wenn die Form oder Maße offensichtlich nicht zu der behaupteten Normteilfamilie passen. Umgekehrt darf ein namenloser Körper über Geometrie und Maßvergleich erkannt werden, wenn die Zuordnung eindeutig und reproduzierbar ist.

### 6.6 Maß- und Geometrievergleich

Für die Katalogsuche eine eigene, testbare Matching-Komponente vorsehen.

- STEP-Geometrie möglichst lage-/orientierungsunabhängig vergleichen.
- Maßeinheiten und STEP-Skalierung berücksichtigen.
- Hüllmaße nicht ungeprüft als eindeutige Identifikation verwenden.
- Flächen-/Volumenkennwerte, Zylinder-/Kegelachsen, Bohrungen, Sechskantflächen, Fasen und weitere charakteristische Merkmale einbeziehen.
- Maßtoleranzen pro Normteilparameter hinterlegen; nicht eine pauschale Toleranz auf alle Maße anwenden.
- Geometrische Abweichungen je Parameter ausgeben, damit der Prüfer sieht, warum ein Treffer passt oder nicht.
- Unvollständige oder nur aus dem Hüllquader geschätzte Messdaten dürfen keinen sicheren Katalogtreffer erzeugen.
- Mehrere identische Normteile in einer STEP-Baugruppe korrekt als Instanzen/Mengen desselben Katalogartikels behandeln.
- Ein geometrisch ähnliches Sonderteil darf nicht allein aufgrund einer ähnlichen Außenform als Normteil eingeordnet werden.

### 6.7 Katalogoberfläche und Pflege

Im Programm einen eigenen Stammdatenbereich „Normteilkatalog“ vorsehen.

Funktionen:
- Katalogeinträge suchen und filtern,
- Kategorien und Unterkategorien verwalten,
- Normfamilien und Normnummern verwalten,
- Größenvarianten pflegen,
- Geometrieparameter und Toleranzen bearbeiten,
- Aliasnamen ergänzen,
- interne Artikelnummern und Lieferantenartikel zuordnen,
- Eintrag aktivieren/deaktivieren/als ersetzt markieren,
- Referenz-STEP importieren bzw. zuordnen,
- Katalogeintrag aus einem geprüften manuellen Treffer anlegen,
- Dubletten erkennen und zusammenführen (mit Historie),
- Katalogdaten exportieren und importieren (z. B. CSV/JSON mit Validierung),
- Quelle, Stand und Bearbeiter nachvollziehen.

Eine Katalogänderung darf nicht unkontrolliert rückwirkend bereits bestätigte Angebotspositionen ändern. Katalogänderungen werden versioniert; bestehende Angebote behalten ihren bestätigten Datenstand.

### 6.8 Startbestand und Datenquellen

Claude soll einen realistischen Einführungsplan vorschlagen:
- zuerst die im Betrieb häufig verwendeten Normteilfamilien und Größen erfassen,
- vorhandene Normteil-/Zukaufstammdaten und bisherige STEP-Importe auswerten,
- gängige Normfamilien in einer priorisierten Startliste vorbereiten,
- Katalogdaten nur aus nachvollziehbaren Quellen übernehmen,
- Herkunft, Ausgabe/Stand und Nutzungsrechte dokumentieren.

Keine geschützten Lieferantenkataloge oder vollständigen Normtexte ungeprüft kopieren. Für externe Datenquellen müssen Herkunft und Nutzungsrecht geklärt sein. Der Katalog muss unabhängig davon manuell pflegbar bleiben.

### 6.9 Normteil-Kandidaten im STEP-Prüfdialog

Bei einem Treffer mindestens anzeigen:
- Kategorie und Unterkategorie,
- Norm und Normnummer,
- konkrete Größe,
- Katalogbezeichnung und interne Artikelnummer,
- erkannte Maße gegenüber den Soll-/Toleranzmaßen,
- Treffergrund und Abweichungen,
- Katalogstatus und Datenstand,
- alternative Katalogkandidaten.

Der Benutzer kann:
- Treffer bestätigen,
- anderen Katalogeintrag auswählen,
- als allgemeines Zukaufteil übernehmen,
- als Fertigungsteil klassifizieren,
- Katalogzuordnung verwerfen,
- fehlenden Katalogeintrag anlegen (nur mit erforderlicher Berechtigung).

Eine rein geometrische Formähnlichkeit darf nie als bestätigte Norm ausgegeben werden.

---

## 7. Manuelle Klassifizierung im STEP-Prüfdialog vollständig erweitern

### 7.1 Konkrete Auswahlmöglichkeiten

Die manuelle Auswahl muss eine fachliche Unterart neben der übergeordneten Klasse unterstützen.

**Rohr/Profil:**
- Rundrohr,
- Quadratrohr,
- Rechteckrohr,
- Ovalrohr,
- U-/C-/L-/T-Profil,
- I-/H-Träger,
- Flachstahl,
- Rund-/Vierkantvollmaterial,
- Sonderprofil,
- Biegerohr/Knickrahmen.

**Blech/Kantteil:**
- ebenes Blech,
- Laserteil aus Blech,
- Kantteil,
- Sonderkantteil/mehrfach gekantet.

**Drehteile:**
- Drehteil allgemein,
- Drehbund,
- Stufenwelle,
- Bundbuchse,
- Buchse/Hülse,
- Flansch,
- Ring.

**Frästeile:**
- Frästeil allgemein,
- Fräsblock,
- Platte mit Taschen,
- Winkelblock,
- Sonderfrästeil.

**Normteile/Zukaufteile:**
- Auswahl aus dem neuen Normteilkatalog,
- Normteil ohne eindeutige Katalogzuordnung,
- allgemeines Zukaufteil,
- Fertigungsteil.

Diese Auswahl ist dynamisch: Nur fachlich sinnvolle Unterarten anzeigen, aber bei bewusster manueller Entscheidung auch eine abweichende Klasse ermöglichen, sofern die Messdaten dafür vorhanden sind oder nachgemessen werden können.

### 7.2 Manuell auch dann umstellen können, wenn keine Alternativmessung vorhanden ist

Der aktuelle Dialog deaktiviert nicht messbare Varianten. Künftig soll der Benutzer eine solche Variante trotzdem gezielt anfordern können.

Ablauf:
1. Benutzer wählt die gewünschte Klasse/Unterart.
2. Das Programm prüft, ob vollständige Messdaten dieser Art vorhanden sind.
3. Falls ja: vorhandene Messvariante verwenden.
4. Falls nein, aber STEP-Körper/Netz/Quelldatei noch verfügbar: gezielte Nachmessung der gewählten Art starten.
5. Falls die gewählte Messung nicht möglich ist: kontrollierte manuelle Näherung anbieten, klar als Näherung markieren und fehlende Werte auflisten.
6. Falls nicht einmal eine sichere Näherung möglich ist: Änderung nicht als vollständig übernehmen; Teil bleibt als „manuelle Klassifizierung – Messung unvollständig“ sichtbar.

### 7.3 Eigene Maße und Parameter bearbeiten

Je nach Bauteilklasse sollen manuell überschreibbar sein:
- Profilform und Profil-ID,
- Profilabmessungen und Wandstärke,
- Blechdicke, Zuschnittmaße und Abwicklung,
- Drehteil-Durchmesser, Innendurchmesser, Bunddurchmesser, Bundbreite und Länge,
- Frästeil Länge/Breite/Höhe,
- Normteilfamilie, Norm, Größe und Katalogartikel,
- Werkstoff,
- Beschaffungsart (Fertigung, Normteil, Zukaufteil, Beistellung),
- Stückzahl/Instanzen, soweit nicht separat aus der Anfrage gesetzt.

Jede Änderung muss den Benutzer darauf hinweisen, wenn damit gemessene STEP-Werte überschrieben werden. Ursprüngliche Messwerte bleiben erhalten.

### 7.4 Manuelle Überschreibung reversibel halten

- Originalmessung unverändert archivieren.
- Manuelle Werte getrennt von Messwerten speichern.
- Ursprungsart und ursprüngliche Werte anzeigen können.
- „Automatische Erkennung wiederherstellen“ anbieten.
- „Letzte manuelle Änderung zurücknehmen“ anbieten.
- Änderungen mit Benutzer, Datum, alter/neuer Auswahl und Grund protokollieren.
- Beim Neuaufbau des Dialogs, bei Wechsel der Datei, erneuter Vorschau oder erneutem Import bestätigte manuelle Werte nicht verlieren.
- Automatische Erkennung darf manuelle Werte nicht still überschreiben.

### 7.5 Auf mehrere gleiche Teile anwenden

Eine manuelle Änderung kann auf folgende Bereiche angewendet werden:
- nur dieses Teil,
- alle geometrisch identischen Instanzen innerhalb derselben STEP-Baugruppe,
- ausgewählte markierte Teile,
- optional auf zukünftige Importe über eine kontrollierte Lernregel.

Vor Anwendung auf mehrere Teile muss geprüft werden, ob Geometrie und Katalog-/Identitätsmerkmale tatsächlich übereinstimmen. Ein gleicher Dateiname oder ähnliche Hüllmaße reichen nicht.

### 7.6 Sichtbarkeit in der 3D-Ansicht

Nach jeder Änderung:
- 3D-Darstellung aktualisieren,
- Farbe und Legende der gewählten Klasse aktualisieren,
- Maß-/Profilhinweise passend neu berechnen,
- bei Blechen/Kantteilen die Abwicklung bzw. gefaltete Darstellung prüfen,
- bei Dreh-/Frästeilen relevante Achsen und Maße anzeigen,
- bei Normteilen Katalogform und erkannte Maße hervorheben.

Die 3D-Ansicht muss eindeutig zeigen, welches Teil geändert wurde und welche Teile derselben Gruppe betroffen sind.

---

## 8. Lern- und Korrektursystem gezielt erweitern

Vorhandene Lernfunktionen für Art, Profil und Zukauf-/Fertigungsteil weiterverwenden, aber gezielt verbessern.

- Manuelle Unterartkorrekturen (z. B. „Drehteil“ → „Drehbund“) als eigene Korrekturart speichern.
- Normteilkatalogzuordnung getrennt von der allgemeinen Artklassifizierung lernen.
- Korrekturen können kundenspezifisch oder global gelten; Standard ist zunächst kundenspezifisch, globale Übernahme nur ausdrücklich freigeben.
- Geometrieschlüssel auf Verwechslungsrisiken prüfen und durch stabilere Merkmale erweitern.
- Geometrie-Fingerprint muss Orientierung/Translation berücksichtigen und darf nicht allein aus Hüllmaß, Volumen, Flächen-/Kantenzahl bestehen.
- Bei sehr ähnlichen Teilen eine eindeutige Identität nicht vortäuschen.
- Gelernte Entscheidung mit Datum, Benutzer, Quelle und Häufigkeit anzeigen.
- Gelerntes kann deaktiviert, zurückgenommen und korrigiert werden.
- Nach einer manuellen Korrektur eine sichere Lernregel vorschlagen, aber nicht automatisch ohne kontrollierte Freigabe global aktivieren.
- Qualitätsmessung durchführen: Wie oft ist der gelernte Treffer korrekt, wie häufig wird er wieder geändert?

---

## 9. Integration in Artikel, Einkauf und Kalkulation

Jede Art-/Unterartänderung muss durchgängig in den nachfolgenden Programmteilen ankommen.

- Richtige Artikelart und Kategorie erzeugen.
- Richtige Einkaufs-/Zukaufgruppe verwenden.
- Normteilkatalog-ID und Katalogbezeichnung an der Position hinterlegen.
- Werkstoff-/Festigkeits-/Oberflächenvarianten berücksichtigen, soweit bekannt.
- Bei Dreh-/Frästeilen richtige Zukaufposition bzw. Richtpreiskalkulation verwenden.
- Bei Blechen/Kantteilen Blech-Zukauf- bzw. Abwicklungskalkulation verwenden.
- Bei Profilen korrekte Profilstammdaten und Rohrlaser-Berechnung verwenden.
- Normteile nicht als Rohrlaserposition berechnen.
- Keine veralteten Messwerte der vorherigen Art in die neue Kalkulation übertragen.
- Angebotsposition muss erkennen lassen, ob sie automatisch, aus Katalog oder manuell klassifiziert wurde.
- Bereits bestätigte Angebotswerte durch spätere Katalogänderungen nicht rückwirkend unbemerkt verändern.

---

## 10. Teststrategie und Referenzsammlung

### 10.1 Bestehende Tests erhalten

Alle bestehenden Tests zu STEP-Arten, Kantteilen, Blechen, Dreh-/Frästeilen, Normteilen und manuellen Korrekturen weiterführen. Erwartete Werte dürfen nicht geändert werden, nur damit ein neuer Algorithmus grün wird. Eine fachliche Abweichung braucht einen dokumentierten Grund und Patricks Freigabe.

### 10.2 Zusätzliche Testgruppen

**Rohre/Profile:**
- Rund-/Quadrat-/Rechteck-/Ovalrohr,
- U-/C-/L-/T- und I-/H-Profile,
- Vollmaterial und Flachstahl,
- Sonderprofile und mehrkammerige Profile,
- Rohr mit Lasche/Kopfplatte/Flansch,
- Biegerohr und Knickrahmen.

**Bleche/Kantteile:**
- ebene Bleche mit Außen- und Innenkonturen,
- Winkel mit/ohne Biegeradius,
- Hut-, Z-, U-, C-, Wannen- und S-Kantteile,
- mehrachsige Kantteile,
- Sicken, Rückkantungen, Ausklinkungen,
- Kantteil mit fehlgeschlagener oder partieller Abwicklung.

**Drehteile/Drehbund:**
- Stufenwellen,
- Bundwellen,
- Bundbuchsen,
- Flansche,
- Ringe,
- Einstiche/Fasen/Radien,
- Querbohrungen und Schlüsselflächen,
- Rohr mit angeschweißtem Flansch als Gegenprobe.

**Frästeile:**
- Fräsblock,
- Winkelblock,
- Platte mit Taschen,
- Bohrungen aus mehreren Richtungen,
- Hohlkörper,
- Frästeil mit wenig Volumenfüllgrad,
- Gegenproben zu Kantteilen und Profilen.

**Normteilkatalog:**
- Normteil mit korrektem Normnamen und passender Geometrie,
- generischer Name `Part1`/`Body1` bei eindeutiger Kataloggeometrie,
- falscher Normname bei unpassender Geometrie,
- gleiche Geometrie mit mehreren Normkandidaten,
- Größenvariante mit Maßabweichung knapp innerhalb/außerhalb Toleranz,
- ähnliche, aber nicht normgerechte Sondergeometrie,
- Schraube/Mutter/Scheibe/Stift/Lager/Niet/Passfeder,
- Halbzeugnorm, die ausdrücklich kein Normteil ist,
- fehlender Katalogeintrag,
- veralteter/ersetzter Katalogeintrag.

**Manuelle Korrektur:**
- alle Hauptgruppen und Unterarten umstellen,
- nicht gemessene Art gezielt nachmessen,
- nur dieses Teil und mehrere identische Teile ändern,
- automatische Erkennung zurücksetzen,
- manuelle Änderung zurücknehmen,
- speichern, Dialog schließen und erneut öffnen,
- neuen Import desselben Bauteils mit gelernter Regel prüfen,
- STEP-Geometrie darf sich beim reinen Klassifizierungswechsel nicht verändern.

### 10.3 Metriken

Je Klasse/Unterart messen:
- Precision (Anteil korrekter automatischer Vorschläge),
- Recall (Anteil tatsächlich erkannter Teile),
- falsch-positive und falsch-negative Treffer,
- Fehler bei Unterarten,
- falsche Katalogzuordnung,
- falsche Größenvariante,
- manuelle Korrekturquote,
- erneute Korrektur gelernter Entscheidungen.

Kantteile, Drehbunde, Frästeile und Normteile separat ausweisen. Keine zusammengefasste Gesamtquote, die schlechte Einzelklassen versteckt. Zielwerte nach Erhebung einer Baseline mit Patrick festlegen.

### 10.4 Referenzdaten

- Reale STEP-Dateien nur anonymisiert oder ausdrücklich freigegeben verwenden.
- Katalog-Referenzmodelle und Testerwartungen reproduzierbar versionieren.
- Keine Kundendokumente oder personenbezogenen Daten in öffentlichen Tests/Logs.
- Für jeden gefundenen Fehler einen Regressionstest anlegen.

---

## 11. Performance und Robustheit

- Keine doppelte Geometriemessung, wenn Messvarianten bereits vorhanden sind.
- Geometrische Katalogsuche effizient über Vorfilter/Index durchführen.
- Erst grobe Kandidatenfilter, danach aufwendige Flächen-/Volumen-/Achsenvergleiche.
- Große STEP-Dateien und Baugruppen mit vielen Körpern testen.
- Abbruch-/Zeitlimit für aufwendige Alternativmessungen vorsehen, ohne den Hauptimport zu verlieren.
- Fehler einer Alternativmessung isolieren; eine fehlgeschlagene Zusatzmessung darf nicht die gesamte STEP-Datei unbrauchbar machen.
- Cache-Schlüssel müssen Quelldatei, Geometrie und Algorithmus-/Katalogversion berücksichtigen.
- Katalogänderungen müssen den Matching-Cache gezielt invalidieren.
- Keine externe Cloud-KI, keine externe API und keine neue ausgehende Netzwerkkommunikation.

---

## 12. Priorisierte Arbeitspakete

### P0 – Audit und Fehlerbeweise
1. Aktuellen `main`-Stand und alle seit dem Audit geänderten Dateien prüfen.
2. Ist-Datenfluss vom STEP-Leser bis zur Kalkulation dokumentieren.
3. Fehler-/Fehlklassifizierungsfälle sammeln und reproduzieren.
4. Prüfen, wann Normteile aufgrund des Namens nicht vollständig vermessen werden.
5. Geometrieschlüssel und Lernlogik auf Kollisionen prüfen.
6. Manuelle Artwechsel und Datenverlustpfade testen.

### P1 – Datenmodell und manuelle Korrektur
1. Geometrieklasse, Unterart, Fertigungsart und Beschaffungsart sauber trennen.
2. Manuelle Auswahl aller sinnvollen Unterarten ausbauen.
3. Nachmesspfad für bisher nicht gemessene Alternativarten bereitstellen.
4. Manuelle Eingaben reversibel und dauerhaft speichern.
5. 3D-Ansicht und Kalkulation zuverlässig synchronisieren.

### P2 – Normteilkatalog
1. Datenmodell und Datenbankmigration entwerfen.
2. Kategorien, Normfamilien, Varianten und Größen abbilden.
3. Geometrieparameter und Maßtoleranzen je Teilefamilie definieren.
4. Katalogoberfläche und Import/Export entwickeln.
5. Katalog-Matching (Name + Geometrie + Maße) implementieren.
6. Mehrdeutige Treffer und fehlende Katalogeinträge im Prüfdialog behandeln.
7. Normteil, Zukaufteil und Halbzeug voneinander trennen.

### P3 – Erkennungsqualität
1. Regelwerk und Kandidatenbildung verbessern.
2. Kantteil- und Abwicklungsfälle erweitern.
3. Drehbund-/Flansch-/Buchsenfälle erweitern.
4. Frästeil- und Fräsblockfälle erweitern.
5. Mehrkörper- und verschmolzene Geometrien absichern.

### P4 – Lernen und Qualitätssicherung
1. Manuelle Unterartkorrekturen kontrolliert lernen.
2. Katalogzuordnungen getrennt lernen.
3. Fehlzuordnungen zurücknehmen und Regeln deaktivieren können.
4. Referenzsammlung und Qualitätsbericht aufbauen.

### P5 – Abnahme und Dokumentation
1. Alle bestehenden Tests ausführen.
2. Neue Testfälle in `tests/alle.py` registrieren.
3. Performancevergleich vorher/nachher.
4. STEP-Prüfdialog mit Vorher-/Nachher-Screenshots dokumentieren.
5. Bedienungs- und Katalogpflegeanleitung ergänzen.
6. Draft-PR mit Testbericht erstellen.

---

## 13. Verbindliche Regeln

- Keine ungesicherten technischen Angaben stillschweigend übernehmen.
- Keine erfundenen Normen, Größen oder Katalogzuordnungen.
- Eine Formähnlichkeit allein ist kein sicherer Normteiltreffer.
- Normnummer und Bauteilname allein sind kein Beweis, wenn Geometrie/Maße widersprechen.
- Halbzeugnormen nicht mit Normteilen verwechseln.
- Normteil/Zukauf/Fertigung getrennt von der geometrischen Klasse behandeln.
- Keine manuelle Überschreibung verlieren oder automatisch zurücksetzen.
- Keine ungeprüfte Übertragung einer Korrektur auf andere Teile.
- Keine STEP-Geometrie verändern, nur weil die Klassifizierung geändert wird.
- Keine Hüllquader-Näherung als vollständige Messung darstellen.
- Bei fehlenden Messwerten gezielt nachmessen oder klar als unvollständig kennzeichnen.
- Katalogänderungen versionieren und bestätigte Angebotsdaten schützen.
- Keine externe KI oder Cloud-Dienste.
- Bestehende Offline-/Netzwerkschutzregeln bleiben aktiv.

---

## 14. GitHub- und Freigabeprozess

- Auf aktuellem `main` arbeiten und eigenen Branch anlegen.
- Keine direkten Änderungen an `main`.
- Keine fremden Agenten-Branches überschreiben.
- Zuerst Audit und Architekturkonzept vorlegen.
- Größere Änderungen an STEP-Messformat, Datenbank, Erkennungskern und Katalogschema nur nach Patricks Freigabe.
- Umsetzung in kleinen, nachvollziehbaren PRs.
- Tests gemäß Projektstandard ausführen:
  - `python werkzeuge/mit_pg.py -- python tests/alle.py`
  - `ruff check programm tests werkzeuge`
- Neue Tests in `tests/alle.py` registrieren.
- Manuelle Testfälle, Performance und Ergebnisse dokumentieren.
- Datenbankmigration mit Rückwärts-/Wiederherstellungsplan vorlegen.
- Dokumentation und Screenshots ergänzen.
- Draft-PR erstellen; keine Zusammenführung ohne Patricks Freigabe.

---

## 15. Erwartete Lieferung von Claude

### Vor der Implementierung
1. Bestätigung des tatsächlich geprüften Commits.
2. Vollständiges Datenflussdiagramm der STEP-Erkennung.
3. Liste der Regeln, Messvarianten und Entscheidungspunkte.
4. Konkrete Fehlklassifizierungsfälle je Bauteilgruppe.
5. Prüfung der Geometrieschlüssel und gelernten Korrekturen.
6. Konzept für die getrennte Modellierung von Geometrieklasse, Unterart, Fertigungsart und Beschaffungsart.
7. Konzept für manuelle Auswahl, Nachmessung, Wiederherstellung und Historie.
8. Datenmodell und Startumfang des Normteilkatalogs.
9. Geometrie-/Maßmatching pro Normteilfamilie.
10. Vorschlag für Katalogdatenquellen und Nachweis der Nutzungsrechte.
11. Teststrategie, Referenzdatensatz und messbare Qualitätsmetriken.
12. Priorisierten Umsetzungsplan mit Aufwand/Risiken und Datenbankmigration.

### Nach Freigabe
- verbesserter STEP-Klassifizierungskern,
- feinere Bauteil-Unterarten,
- erweiterte manuelle Klassifizierung mit Nachmessung,
- zentraler Normteilkatalog mit Pflegeoberfläche,
- Geometrie- und Maßabgleich mit Katalogvarianten,
- sichere Rückkehr zwischen Normteil/Zukauf/Fertigung,
- kontrolliertes Lern- und Korrektursystem,
- Regressionstests und Referenzfälle,
- Qualitäts- und Performancebericht,
- Dokumentation,
- Draft-PR(s).

---

## 16. Abschließende Arbeitsanweisung

Beginne mit einer gezielten Prüfung der oben genannten Dateien und Tests auf dem aktuellen Repository-Stand. Untersuche insbesondere die Artentscheidung in `step_arten.py`, Dreh-/Frästeil-Erkennung in `step_drehfraes.py`, Normteil-Erkennung in `zukaufteile.py`, die Namens-/Importprofilregeln in `importprofil.py`, die manuelle Auswahl und Datenhaltung in `step_dialog.py` sowie die Lernfunktionen in `step.py`, `step_viewer.py` und `lernen.py`.

**Nicht sofort alles umbauen.** Zuerst konkrete reproduzierbare Fehlerfälle und den vollständigen Datenfluss dokumentieren. Danach das gemeinsame Datenmodell, die manuelle Bedienung und den Normteilkatalog als Architekturkonzept vorlegen.

Der Normteilkatalog ist ein fester Bestandteil dieses Auftrags und keine spätere optionale Erweiterung. Die Normteilerkennung muss künftig auch bei generischen STEP-Namen funktionieren, indem sie die Geometrie und Maße mit dem gepflegten Katalog vergleicht. Gleichzeitig muss sie bei mehrdeutigen Treffern vorsichtig bleiben und darf keine Norm erfinden.

Die manuelle Klassifizierung muss Patrick die Kontrolle über jedes Teil geben: richtige Klasse und Unterart auswählen, gegebenenfalls nachmessen, Messwerte kontrollieren, Änderungen nachvollziehen und bei Bedarf auf die automatische Erkennung zurücksetzen. Erst wenn diese Entscheidungen zuverlässig in 3D-Ansicht, Stammdaten, Einkauf und Kalkulation ankommen, ist die Aufgabe abgeschlossen.
