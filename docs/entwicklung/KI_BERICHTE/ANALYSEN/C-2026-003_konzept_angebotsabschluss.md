# Konzept: Angebotsabschluss in der Anfrageverwaltung (C-2026-003, Auftrag C)

Stand 03.12.2026, Claude. **Nur Konzept, keine Umsetzung.** Umgesetzt wird erst nach Patricks ausdrücklicher Freigabe
der Entscheidungen in Abschnitt 8.

## 1. Kurzfassung und Empfehlung

Das Programm hat heute zwei getrennte Welten, die nur lose verbunden sind:

- **Angebot** (Tabelle `angebote`): Vorgang `Entwurf → Verschickt → Beauftragt / Abgelehnt`, dazu „Ersetzt“ (alte
  Fassung) und „abgelaufen“ (nur berechnet aus der Gültigkeit). Der Versandverlauf `versand` hält PDF, Mails,
  Nachfassen, Wiedervorlage und Absagegrund.
- **Anfrage** (Akte mit Verlauf): `Neu → In Bearbeitung → Erledigt`. Sie wird heute **automatisch erledigt, sobald der
  Versand einer Angebots-Mail bestätigt ist** (`angebot_mail.bestaetigen → angebot_gemailt → angebot_versendet`).

**Empfehlung:** Ein Angebot bekommt ein eigenes, kleines Abschlussmodell (offen / angenommen / abgelehnt / ersetzt /
zurückgezogen / abgelaufen). Die Anfrage leitet ihren Zustand daraus ab und wird **erst erledigt, wenn kein Angebot
mehr offen ist, und nur durch eine Entscheidung eines Menschen** (bzw. den bereits bestehenden Auftrag). Nach dem
Versand wartet sie neutral („Angebot versendet – Rückmeldung offen“), ohne Frist. Alles bleibt im Verlauf, jede
Abschlussbuchung ist rückgängig zu machen. Kein Schemawechsel nötig (Vorgang und Versandverlauf gibt es schon,
die Anfrage rechnet aus ihrem Verlauf).

## 2. Ist-Ablauf und vorhandene Daten (geprüft im Code)

| Ort | Feld/Ereignis | Bedeutung heute |
|---|---|---|
| `angebote.vorgang` | leer = Entwurf, `Verschickt`, `Beauftragt`, `Abgelehnt` (`datenbank.VORGAENGE`) | von Hand gesetzt; **Erstellen des Angebots-PDF setzt automatisch „Verschickt“** (`angebot_ausgabe.py`), auch ohne Versand |
| `angebote.ersetzt_durch` | alte Fassung (W10) | Anzeige „Ersetzt“, kein eigener Vorgang |
| `angebote.versand` | Einträge ohne `art` (PDF = „verschickt“), `art=mail` mit Status übergeben/Entwurf/bestätigt/nicht gesendet, `nachgefasst`, `wiedervorlage`, `absage`, `ab`, `bestellung` … | Versand-/Vertriebsverlauf je Angebot |
| `cockpit.wiedervorlagen` | Gültigkeit läuft ab, **automatisches Nachfassen nach `nachfassen_tage`**, Wiedervorlage von Hand | bestehende, freigegebene Regel (Plan A9) auf der Startseite; abschaltbar |
| Anfrage-Verlauf | `angebot_verknuepft`, `angebot_mail_vorbereitet`, `angebot_versendet` (nur bestätigt), `angebot_mail_nicht_gesendet`, `erledigt`, `wieder_geoeffnet`, `warten`, `antwort_erhalten`, Antwort-Mails (`datei_dazu` mit `antwort`) | Stand der Anfrage |
| Auftrag (Paket 2b) | Auftrag aus Angebot, „erster Auftrag gewinnt“ | Angebot wird `Beauftragt` |
| PPEase | PPEase-Angebotsnummer in `zusatz.ppease`, Ablageordner je Nummer (`ppease_ablage.py`) | **keine technische Schnittstelle**, kein Versand- oder Statusrückkanal |

### Nachweisbare PPEase-Ereignisse

Im Repository gibt es keinen Zugriff auf PPEase-Daten (keine API, keine Datenbank, kein Export). Nachweisbar sind nur:

1. Die PPEase-Angebotsnummer, die der Benutzer am Angebot einträgt.
2. Dateien im PPEase-Angebotsordner (vom Programm selbst abgelegt).
3. Eine Mail in Outlooks *Gesendete Elemente*, **wenn** PPEase über Outlook versendet und die Angebotsnummer im
   Betreff steht. Das ist nicht bekannt (Entscheidung E1). Heute sucht das Programm dort nur nach Mails, die es selbst
   vorbereitet hat.

Alles Weitere (Versand gestartet, zugestellt, Fehler, Annahme im ERP) liefert PPEase dem Programm nicht. Das Konzept
nimmt darum nichts davon an.

## 3. Vorgeschlagene Zustandsmodelle

### 3.1 Angebot (fachlicher Abschluss, getrennt vom Versand)

| Zustand | Wann | Gesetzt durch |
|---|---|---|
| **offen** | angelegt bis zur Entscheidung | Standard |
| **angenommen** | Auftrag angelegt (bestehender Weg Paket 2b) | automatisch mit dem Auftrag |
| **abgelehnt** | Kunde sagt ab (mit Grund, bestehendes Absage-Fenster) | Mensch |
| **ersetzt** | neue Fassung (W10) oder ausdrücklich „durch Angebot X ersetzt“ | automatisch bei neuer Fassung, sonst Mensch |
| **zurückgezogen** | eigener Betrieb nimmt das Angebot zurück | Mensch |
| **abgelaufen** | Gültigkeit vorbei **und** keine Entscheidung | nur Anzeige/Vorschlag, nie automatisch gebucht (Entscheidung E4) |

Der Versandstand (nicht übergeben / ausstehend / versendet / nicht gesendet) bleibt eine eigene Achse
(`anfrage_aufgabe.versand`, seit F-2). „Unbeantwortet“ ist kein Zustand, sondern *offen + versendet + keine
Rückmeldung*; daraus entsteht nur dann etwas, wenn ein Mensch eine Wiedervorlage setzt.

Technisch: ohne Schemawechsel über den vorhandenen `vorgang` (`Beauftragt`, `Abgelehnt`) plus zwei neue Werte
`Zurückgezogen` und (optional) `Abgelaufen` in `VORGAENGE`, oder über einen Eintrag `art=abschluss` im
Versandverlauf. Empfehlung: Versandverlauf-Eintrag (`art=abschluss`, `zustand`, `grund`, `von`, `am`,
`rueckgaengig_von`), weil er Verlauf und Rücknahme ohne neue Spalte trägt; `vorgang` wird daraus wie heute gesetzt.

### 3.2 Anfrage (abgeleitet)

```mermaid
stateDiagram-v2
    [*] --> Neu
    Neu --> InBearbeitung: übernehmen
    InBearbeitung --> AngebotOffen: Angebot verknüpft
    AngebotOffen --> VersandAusstehend: Mail übergeben
    VersandAusstehend --> AngebotOffen: nicht gesendet
    VersandAusstehend --> Versendet: Versand bestätigt
    Versendet --> RueckmeldungBearbeiten: Antwort (Outlook / von Hand)
    RueckmeldungBearbeiten --> Versendet: weiter warten (optional mit Wiedervorlage)
    Versendet --> Erledigt: alle Angebote entschieden (Mensch) oder Auftrag
    RueckmeldungBearbeiten --> Erledigt: Entscheidung gebucht
    Erledigt --> InBearbeitung: wieder öffnen / Abschluss rückgängig
```

- **Erledigt** nur, wenn jedes verknüpfte Angebot angenommen, abgelehnt, ersetzt oder zurückgezogen ist, oder wenn
  ein Mensch die Anfrage ausdrücklich erledigt (heute schon möglich).
- **Mehrere Angebote**: jedes für sich. Ein angenommenes Angebot schließt die Varianten *nicht* automatisch; das
  Programm schlägt vor, die übrigen als „ersetzt“ oder „abgelehnt“ zu buchen (ein Klick, Entscheidung E3).

## 4. Fälle

| Fall | Angebot | Anfrage | Verlauf | Rücknahme |
|---|---|---|---|---|
| Annahme → Auftrag | angenommen (bestehender Auftragsweg, erster Auftrag gewinnt) | erledigt, wenn keine weitere offen; Auftrag verlinkt | `abschluss: angenommen, Auftrag A-…` | Auftrag zurücknehmen: heute nur über den Vorgang von Hand; künftig „Abschluss rückgängig“ setzt das Angebot wieder offen |
| Ablehnung | abgelehnt + Grund (Absage-Fenster) | erledigt, wenn keine weitere offen | `abschluss: abgelehnt, Grund` | „Abschluss rückgängig“ → offen, Eintrag bleibt mit Vermerk |
| Unbeantwortet | offen, versendet | wartet neutral, ohne Frist; Wiedervorlage nur von Hand | Wiedervorlage-Ereignisse | – |
| Ersetzung | ersetzt (neue Fassung automatisch) | bleibt offen mit dem neuen Angebot | `abschluss: ersetzt durch …` | Rücknahme setzt alte Fassung wieder offen |
| Rücknahme durch uns | zurückgezogen + Grund | erledigt, wenn keine weitere offen | `abschluss: zurückgezogen` | rückgängig wie oben |
| Ablauf | Vorschlag „abgelaufen“ in Liste und Akte; Buchung nur von Hand | unverändert, bis gebucht | `abschluss: abgelaufen` | rückgängig wie oben |

Jede Buchung trägt Kürzel, Platz, Zeit und Grund; „rückgängig“ ist ein eigenes Ereignis, nichts wird gelöscht.

## 5. Auswirkungen

- **Arbeitsliste/Zähler**: „Warten“ zählt auch „Angebot versendet – Rückmeldung offen“; ein neuer Filter
  „Rückmeldung“ (Antwort eingegangen, noch nicht bearbeitet) ist sinnvoll. „Überfällig“ bleibt nur für Aktionen mit
  echter Frist.
- **Aufgaben** (`anfrage_aufgabe.naechste`): neue Aktion „Abschluss buchen“, wenn der Kunde geantwortet hat; sonst wie
  seit F-2.
- **Reporting**: Annahmequote je Kunde und Absagegründe stimmen erst, wenn „abgelaufen/zurückgezogen“ nicht mehr als
  „Verschickt“ zählen.
- **Auftragserstellung**: unverändert (Paket 2b), zusätzlich Vermerk in der Anfrage.
- **Startseite (cockpit)**: Das automatische Nachfassen nach `nachfassen_tage` ist eine bestehende Regel auf
  Angebotsebene. Sie widerspricht „keine Pflicht-Wiedervorlage“ (Entscheidung E2).

## 6. Migration und Kompatibilität

- Kein Schemawechsel: Abschluss als Eintrag im vorhandenen Versandverlauf, Anfrage rechnet aus dem Verlauf.
- Altdaten: `Beauftragt` = angenommen, `Abgelehnt` = abgelehnt, `ersetzt_durch` = ersetzt; „Verschickt“ ohne
  bestätigten Versand bleibt „offen, Versand unbestätigt“.
- Bereits erledigte Anfragen bleiben erledigt (kein rückwirkendes Öffnen).

## 7. Rückfall

Die neue Regel „erst erledigt bei Entscheidung“ wird über eine Einstellung eingeführt (Vorgabe: wie heute). Ausschalten
stellt das heutige Verhalten wieder her, ohne Daten zu verlieren.

## 8. Entscheidungen für Patrick

| Nr. | Frage | Empfehlung |
|---|---|---|
| E1 | Wie versendet PPEase Angebote: über Outlook (dann in *Gesendete Elemente*) und mit welcher Nummer im Betreff? | Wenn ja: Versand automatisch bestätigen, wenn die PPEase-Nummer im Betreff steht. |
| E2 | Automatisches Nachfassen auf der Startseite (`nachfassen_tage`) behalten? | Vorgabe auf 0 (aus) setzen; Wiedervorlage nur von Hand. |
| E3 | Angenommenes Angebot: übrige Varianten automatisch schließen? | Nein, nur vorschlagen (ein Klick). |
| E4 | Abgelaufene Angebote automatisch buchen? | Nein, nur anzeigen und vorschlagen. |
| E5 | Anfrage nach bestätigtem Versand weiter automatisch erledigen (heute) oder neutral warten bis zur Entscheidung? | Neutral warten; Einstellung, Vorgabe zunächst wie heute. |
| E6 | Erstellt das Angebots-PDF weiterhin automatisch „Verschickt“? | Nein: „Verschickt“ erst bei bestätigtem Versand oder von Hand. |
