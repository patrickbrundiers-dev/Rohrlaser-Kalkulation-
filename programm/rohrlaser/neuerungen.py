"""Neuerungen je Programmversion, neueste zuerst.

Jede neue Programmversion (__init__.VERSION) bekommt oben einen Eintrag [Version, ausführlich, kurz];
tests/test_anleitung.py prüft das. Die Kurzfassung (eine Zeile) steht in der Bedienungsanleitung, die nur die
letzten Versionen zeigt (Kapitel „Was ist neu“); die vollständige Liste zeigt das Programm unter
Hilfe → Was ist neu … Text mit <b>/<i>; [[marke]] verweist auf ein Kapitel der Bedienungsanleitung.
"""
import re

IN_ANLEITUNG = 5          # so viele Versionen zeigt die Bedienungsanleitung


def als_html(neuerungen=None):
    """Vollständige Liste für das Fenster Hilfe → Was ist neu … ([[marke]] wird zu „(siehe Anleitung)“)."""
    zeilen = []
    for eintrag in neuerungen or NEUERUNGEN:
        text = re.sub(r"\s*\(?(\[\[[a-z0-9_]+\]\]|Kapitel \d+(\.\d+)*)\)?", "", eintrag[1]).replace(" ,", ",")
        zeilen.append(f'<tr><td style="padding:4px 12px 4px 0; white-space:nowrap"><b>{eintrag[0]}</b></td>'
                      f'<td style="padding:4px 0">{text}</td></tr>')
    return "<table>" + "".join(zeilen) + "</table>"


NEUERUNGEN = [
    ["0.9.855", "<b>Neues Design, Austausch</b>: Die Seite Austausch hat jetzt denselben Seitenkopf wie die übrigen "
                "Bereiche (Titel groß, kurze Erklärung daneben).",
     "Austausch: einheitlicher Seitenkopf"],
    ["0.9.854", "<b>Neues Design, Rahmenaufträge</b>: Statt einer Textzeile zeigen oben vier Kacheln die aktiven "
                "Rahmen, das Volumen (grün), den Restwert und die überfälligen Abrufe (rot, sobald einer überfällig "
                "ist), wie auf den Seiten Aufträge und Produktion.",
     "Rahmenaufträge: Kennzahlen als Kacheln"],
    ["0.9.853", "<b>Neues Design, Kunden</b>: Die Seite Kunden hat jetzt denselben Seitenkopf wie die übrigen "
                "Bereiche (Titel groß, kurze Erklärung daneben).",
     "Kunden: einheitlicher Seitenkopf"],
    ["0.9.852", "<b>Neues Design, Produktion</b>: Über den Arbeitsgängen zeigen vier Kacheln, was gerade läuft, wo "
                "ein Problem gemeldet ist (rot), was wartet und wie viele Stunden Arbeit noch offen sind.",
     "Produktion: Kennzahlen auf einen Blick"],
    ["0.9.851", "<b>Neues Design, Aufträge</b>: Über der Auftragsliste zeigen vier Kacheln auf einen Blick, wie viele "
                "Aufträge offen sind (davon in Produktion), wie viele verzögert sind (rot), was diese Woche fällig ist "
                "und den offenen Auftragswert (grün). In der Liste steht der Auftragswert grün, ein überschrittener "
                "Liefertermin rot.",
     "Aufträge: Kennzahlen auf einen Blick"],
    ["0.9.850", "<b>Neues Design, Satz in 3D und Schweißbaugruppe</b>: Wie im Rohr-Editor bekommt die 3D-Ansicht "
                "beim Öffnen den größeren Teil der Mitte, die Tabellen darunter rollen. Der Teiler lässt sich wie "
                "gewohnt verschieben.",
     "Satz in 3D, Baugruppe: größere 3D-Ansicht"],
    ["0.9.849", "<b>Neues Design, Bauteile</b>: Die Bauteilbibliothek (Seite Bauteile und Fenster aus dem Angebot) "
                "ist jetzt dreigeteilt: links die Liste, in der Mitte die große 3D-Ansicht, rechts die Karte "
                "Eigenschaften mit Profil, Länge, Kategorie, Artikel und Bezeichnung des gewählten Teils.",
     "Bauteile: Liste, 3D und Eigenschaften nebeneinander"],
    ["0.9.848", "<b>Neues Design, Editor</b>: Im Rohr-Editor bekommt die 3D-Ansicht mehr Platz, die Skizze darunter "
                "bleibt ganz lesbar. Die Kachel Stückpreis steht dezent grün. In der Statuszeile unten liegen Maus, "
                "Auswahl und Modellmaß nicht mehr übereinander.",
     "Editor: größere 3D-Ansicht, Statuszeile repariert"],
    ["0.9.847", "<b>Neues Design, Angebot</b>: Der Detailbereich rechts neben der Positionsliste zeigt oben ein "
                "3D-Bild der gewählten Position, wenn genug Platz ist. Im Reiter Kalkulation ist der Preisaufbau Zeile "
                "für Zeile jetzt aufklappbar (<i>Preisaufbau im Detail</i>, ab Werk zu).",
     "Angebot: 3D-Bild im Detailbereich, Preisaufbau aufklappbar"],
    ["0.9.846", "<b>Neues Design, Angebotsliste</b>: In der Angebotsliste steht der Verkaufspreis dezent grün, der "
                "Gewinn grün, wenn er positiv ist, und rot, wenn er negativ ist. Angebote anderer Mitarbeiter bleiben "
                "grau.",
     "Angebotsliste: Verkaufspreis grün, Gewinn mit Farbe"],
    ["0.9.845", "<b>Neues Design, Kalkulation</b>: Die Kennzahlen über der Kalkulation sind jetzt Herstellkosten, "
                "Gemeinkosten und Zukauf, Selbstkosten, Verkaufspreis (dezent grün), Gewinn und Marge. Gewinn und "
                "Marge stehen grün, wenn sie positiv sind, und rot, wenn sie negativ sind. Material und Laser stehen "
                "weiter im Balken darunter.",
     "Kalkulation: Kennzahlen nach neuem Design mit Marge"],
    ["0.9.844", "<b>Neues Design, Teil 3</b>: Textfelder, Auswahllisten und Zahlenfelder sind überall gleich hoch "
                "und etwas luftiger (Dichte Normal und Komfortabel; Kompakt bleibt eng).",
     "Eingabefelder überall gleich hoch"],
    ["0.9.843", "<b>Neues Design, Teil 2</b>: Die Startseite hat die Karte <i>Angebotsvolumen</i>: je Monat der "
                "letzten sechs Monate angeboten und beauftragt (netto, eigene Angebote) als Säulen mit Summen "
                "[[dashboard_anpassen]].",
     "Startseite: Diagramm Angebotsvolumen der letzten sechs Monate"],
    ["0.9.842", "<b>Neues Design, Teil 1</b>: In der Seitenleiste gibt es unter Pflege zwei neue Bereiche: "
                "<i>Bauteile</i> (Bauteilbibliothek als Seite) und <i>Stammdaten</i> (alle Stammdaten als Karten, "
                "Öffnen führt zur Seite unter Einstellungen). Der Verkaufspreis steht dezent grün, Gewinn und Marge "
                "grün oder rot nach Vorzeichen, Karten und Kennzahlen haben einen leichten Schatten.",
     "Neue Bereiche Bauteile und Stammdaten, Verkaufspreis grün"],
    ["0.9.841", "<b>Einkaufspreise nur mit Recht</b>: Ohne das Recht „Einkaufspreise anzeigen“ zeigt das Programm "
                "keine Einkaufspreise mehr: Meterpreise, Preise je kg und Tonne, EK der Zukaufartikel und Bleche stehen "
                "als „–“, reine Preisfenster öffnen sich nicht, das Kalkulations-PDF zeigt sie nicht. Das Recht haben "
                "Systemadministrator, Administrator und Kalkulator Pro. Gerechnet wird unverändert [[benutzer_rollen]].",
     "Einkaufspreise nur noch mit Recht „Einkaufspreise anzeigen“ sichtbar"],
    ["0.9.840", "<b>Rechte am Server auch für Staffeln</b>: Staffeln und Stufen eines Angebots ändert am Server nur, "
                "wer Angebote bearbeiten darf, wie Angebot und Positionen. Behoben: Wer Angebote löschen, aber nicht "
                "bearbeiten darf, konnte im Serverbetrieb ein Angebot mit Positionen nicht löschen [[admin_server]].",
     "Server prüft Rechte auch für Staffeln; Löschen ohne Bearbeiten-Recht geht wieder"],
    ["0.9.839", "<b>Rechte für Angebote auch am Server</b>: Im Serverbetrieb prüft jetzt auch der Server, ob ein "
                "Mitarbeiter Angebote anlegen oder bearbeiten darf, nicht nur das Programm. Wer mit einem anderen "
                "Werkzeug (z. B. Excel oder psql) direkt in der Datenbank Angebote oder Positionen ändert, steht "
                "außerdem im Serverprotokoll. Im Programm ändert sich nichts [[admin_server]].",
     "Server prüft die Rechte für Angebote selbst; Änderungen am Programm vorbei im Serverprotokoll"],
    ["0.9.838", "<b>Kein Überschreiben fremder Änderungen in weiteren Bereichen</b>: Reklamationen, Staffeln, Lager "
                "(Bestand, Meldebestand, Reservierungen), Normteilkatalog und Automatiken zählen jetzt wie Angebote und "
                "Stammdaten jede Änderung mit. Speichert ein Kollege dieselbe Reklamation, während sie bei dir offen "
                "ist, meldet das Fenster es beim Speichern, statt seine Eingabe zu überschreiben. Grundlage für den "
                "Serverbetrieb mit vielen Plätzen (nächste Programmgeneration, M2).",
     "Reklamationen: Änderungen von Kollegen werden nicht mehr überschrieben"],
    ["0.9.837", "<b>Serverbetrieb: Handbücher und Abnahme ergänzt</b>: IT-Handbuch mit Notfallkarte, Abnahme-Punkten "
                "für Sicherungskennwort, WAL-Archiv, Ampel, Serverbericht und Wiederherstellen; Windows-Abnahme um "
                "fünf Prüfungen erweitert [[admin_server]].",
     "IT-Handbuch und Abnahme für den robusteren Serverbetrieb ergänzt"],
    ["0.9.836", "<b>PostgreSQL-Version im Blick</b>: Serververwaltung und Serverbericht zeigen die laufende Version "
                "der Datenbank und melden, wenn nach einem Server-Update ein Neustart aussteht. Der Wechsel auf die "
                "nächste Hauptversion (PostgreSQL 17) ist vorbereitet und geprüft (Pflichtsicherung, Probe, "
                "Rückweg), aber noch nicht eingeschaltet [[admin_server]].",
     "PostgreSQL-Version in der Serververwaltung, Weg zu PostgreSQL 17 vorbereitet"],
    ["0.9.835", "<b>Server wiederherstellen</b>: Fällt der Server-Rechner aus, baut der Server-Assistent (Variante "
                "„Server wiederherstellen“) ihn auf einem neuen Rechner aus der Sicherung neu auf, auf Wunsch bis "
                "zu einem Zeitpunkt; Zertifikate und Zugangsdatei bleiben, die Arbeitsplätze verbinden sich ohne "
                "neue Zugangsdatei. In der Serververwaltung prüft „Auf Zeitpunkt zurückholen …“ einen Zeitpunkt und "
                "nennt den Befehl für den Server. Neu im IT-Handbuch: Notfallkarte auf einer Seite [[admin_server]].",
     "Server wiederherstellen aus der Sicherung (Assistent), Zeitpunkt prüfen, Notfallkarte"],
    ["0.9.834", "<b>Ablage prüfen und sauberer Rückweg aus dem Notbetrieb</b>: Die Serververwaltung prüft auf Knopfdruck "
                "die Ablage am Server (fehlende oder veränderte Dateien, Dateien ohne Verweis, Ordner ohne Angebot) "
                "und räumt nur nach Bestätigung auf, ohne zu löschen. PDF und Akte entstehen erst vollständig, dann "
                "unter ihrem Namen. Nach dem Notbetrieb kommen Angebots-PDF und Dateien mit in die Ablage am Server; "
                "offline geänderte Stammdaten, Einstellungen und gelöschte Angebote übernimmt der Verwalter Zeile "
                "für Zeile [[admin_server]].",
     "Ablage prüfen; Notbetrieb bringt Dateien mit, Stammdaten-Liste für den Verwalter"],
    ["0.9.833", "<b>Reiter „Leistung“ in der Serververwaltung</b>: langsamste Abfragen, Tabellen mit vielen toten "
                "Zeilen, zuletzt gelaufene Datenbankpflege, ungenutzte und fehlende Indizes, Verbindungen je Login. "
                "Der Server sammelt die Statistik selbst (pg_stat_statements, bleibt im Server); geändert wird "
                "nichts automatisch [[admin_server]].",
     "Reiter Leistung in der Serververwaltung (Abfragestatistik, Pflege, Indizes)"],
    ["0.9.832", "<b>Schlankerer Spiegel für den Notbetrieb</b>: Jeder Platz holt das volle Abbild der Serverdaten "
                "nur noch einmal am Tag (morgens, je Platz zu einer anderen Zeit) und dazwischen nur die geänderten "
                "Angebote und Stammdaten (meist wenige KB statt des ganzen Abbilds). Der Notbetrieb setzt beides "
                "geprüft zusammen; weniger Last am Server bei vielen Plätzen [[admin_server]].",
     "Teilspiegel: Notbetrieb-Spiegel voll nur einmal am Tag, dazwischen nur Änderungen"],
    ["0.9.831", "<b>Server-Ampel an jedem Platz</b>: Rechts in der Statusleiste zeigt <i>● Server</i> grün, gelb "
                "oder rot, wie es dem Server geht (Sicherung, Platte, Zertifikate, WAL-Archiv, Verbindung). "
                "Mitarbeiter sehen Farbe und einen Satz, Verwalter per Klick die Befunde und den Weg zur Lösung. "
                "Der Server schreibt jede Warnung einmal ins Windows-Ereignisprotokoll (eigene Nummern 410-441), "
                "damit die IT sie mit ihrem Monitoring sieht; bei knapper Platte steht dabei, was Platz belegt "
                "[[admin_server]].",
     "Server-Ampel in der Statusleiste und Warnungen im Windows-Ereignisprotokoll"],
    ["0.9.830", "<b>Laufende Sicherung am Server</b>: Der Server legt sein Änderungsprotokoll (WAL) laufend in ein "
                "Archiv am zweiten Sicherungsziel. Bei einem Plattendefekt fehlen höchstens 5 Minuten statt bis zu "
                "einem halben Tag; zurückgesetzt werden kann auf jeden Zeitpunkt (<i>--server zurueckholen "
                "--zeitpunkt</i>), immer erst geprüft. Einmal je Woche eine Basissicherung mit Probe. Die tägliche "
                "Sicherung läuft nur noch um 22:30 [[admin_server]].",
     "WAL-Archiv und Rücksicherung auf einen Zeitpunkt am Server"],
    ["0.9.829", "<b>Eingaben überstehen Absturz und Neustart</b>: Eingaben, die gerade nicht gespeichert werden können "
                "(Server oder Netz weg), stehen jetzt zusätzlich als Datei auf diesem PC und werden auch nach einem "
                "Absturz oder Neustart nachgetragen, nie doppelt. <b>Notbetrieb ohne Neustart</b>: Fällt der Server "
                "während der Arbeit aus, bietet das Programm nach 2 Minuten <i>Im Notbetrieb weiterarbeiten …</i> an; "
                "das Fenster öffnet sich dann im Notbetrieb neu, ohne das Programm neu zu starten [[admin_server]].",
     "Gemerkte Eingaben als Datei, Notbetrieb ohne Neustart"],
    ["0.9.828", "<b>Grundlage für die nächste Programmgeneration</b>: Neuer Programmcode bekommt einen eigenen, nach "
                "Schichten geordneten Bereich (Oberfläche, Abläufe, Fachlogik, Datenhaltung, Rechenkern). Er wird wie "
                "der bisherige Code übersetzt ausgeliefert und beim Start auf Veränderungen geprüft. Als erstes Muster "
                "sind die gemeinsamen Zahlen-Hilfen umgezogen. Bedienung, Berechnungen und Preise bleiben unverändert.",
     "Interner Umbau für die nächste Programmgeneration, keine sichtbare Änderung"],
    ["0.9.827", "<b>Serverbetrieb robuster</b>: Die regelmäßige Meldung beim Server (alle 15 Sekunden: "
                "Anwesenheit, Reservierungen, Übergaben und Notizen der Kollegen) läuft jetzt im Hintergrund mit eigener "
                "Verbindung. Antwortet der Server kurz nicht, bleibt das Programm bedienbar statt bis zu 30 Sekunden "
                "zu stehen. Am Server gelten je Mitarbeiter Grenzen (höchstens 12 Verbindungen, Sperren höchstens "
                "5 Sekunden abwarten, fremde Abfragen höchstens 60 Sekunden), damit ein Platz die anderen nicht "
                "aufhält [[admin_server]].",
     "Puls im Hintergrund, Grenzen je Mitarbeiter am Server"],
    ["0.9.826", "<b>Serverbericht</b>: In der Serververwaltung (Status) erstellt <i>Serverbericht erstellen …</i> "
                "eine reine Messung des Servers als ZIP: Verbindungen je Mitarbeiter, lange Abfragen, wartende Sperren, "
                "Tabellen, Kennzahlen, Platte und Sicherung, auf Wunsch ohne Namen und Adressen. Am Server-Rechner "
                "zusätzlich mit Spiegel-Abrufen und WAL-Ordner (<i>--server bericht</i>). Grundlage für die nächsten "
                "Schritte zum robusteren Serverbetrieb [[admin_server]].",
     "Serverbericht in der Serververwaltung (nur lesend, als ZIP)"],
    ["0.9.825", "<b>Optimieren mit Endkonturen schneller</b>: Bei Rohren mit verschachtelbaren Endkonturen (Sattel, "
                "Ausklinkung, Gehrung aus der STEP) prüft das Optimieren für jede mögliche Stangenbelegung, wie weit "
                "sich die Enden überlappen dürfen. Diese Tiefe wird jetzt je Ende einmal gemerkt statt bei jeder "
                "Prüfung neu gesucht. Gemessen mit einem Angebot aus 330 Rechteckrohren mit Endkonturen: Optimieren "
                "0,75 s statt 4,3 s, Maschinenvergleich 3,7 s statt 11,4 s. Schnittpläne und Preise bleiben "
                "bitgenau gleich.",
     "Optimieren mit Endkonturen bis 5-mal schneller, Ergebnis gleich"],
    ["0.9.824", "<b>Sich berührende Bohrungen</b>: Zwei Bohrungen, die sich in der STEP genau berühren (Abstand der "
                "Mitten = Summe der Radien), kamen als eine Sonderkontur in Form einer 8 mit einem Einstich. Jetzt "
                "sind es zwei Bohrungen mit je einem Einstich, wie sie geschnitten werden (Preis je Teil etwa +2 %, "
                "von Patrick am 25.12. so entschieden). Überlappen sie sich, bleibt es eine Kontur wie bisher.",
     "Sich berührende Bohrungen aus der STEP als zwei Bohrungen"],
    ["0.9.823", "<b>Material und Abwicklung</b> (Update-Plan 24.12., Paket 5): „Heute zu erledigen“ meldet "
                "Lieferantenpreise mit „gültig ab“ am Stichtag (danach noch 7 Tage), Öffnen springt zum Material. Im "
                "Lieferantenvergleich des Material-Fensters fragt „Materialanfrage an …“ die Abmessung direkt beim "
                "markierten Lieferanten an, mit allen Regeln der Rohr-Materialanfrage. Neu auf der Seite Material: "
                "Dubletten (gleiche Abmessung oder gleicher Werkstoff unter anderer Bezeichnung) mit Vorschau "
                "zusammenführen, rückgängig über die Importhistorie; bestehende Angebote rechnen unverändert. Die "
                "Abwicklung zeigt mit dem Häkchen „Verschneidungen“, wo die anderen Rohre eines Satzes aus einer "
                "STEP-Baugruppe das Rohr schneiden (nur Anzeige) [[material_datenbank]].",
     "Stichtag im Heute-Korb, Materialanfrage aus dem Lieferantenvergleich, Dubletten zusammenführen, Verschneidungen "
     "in der Abwicklung"],
    ["0.9.822", "<b>Genauere Profile und Konturen</b> (Update-Plan 24.12., Paket 3): U-Profile mit Flanschen dicker "
                "als der Steg (Wandstärke max. bzw. UPN-Tabelle) rechnen Schnittlänge und Umfang mit beiden Dicken "
                "(UPN 100: Schnitt 462 → 388 mm, Preis etwa −1 %; gespeicherte Positionen ändern sich erst beim "
                "Neuberechnen der Enden) und zeigen die Flansche in ihrer Dicke. Quadrat- und Rechteckrohre mit "
                "gefasten statt gerundeten Kanten werden aus der STEP erkannt und so gezeigt, gekantete C-Profile "
                "zeigen ihre Biegeradien (beides nur im Bild, Preis gleich). Behoben: Ausklinkungen und Schlitze am "
                "Rohrende waren im 3D an der Stirn zugedeckt, die Ecken an der offenen Seite gerundet.",
     "U-Profil mit Steg/Flansch, Fasen, Kant-C-Radien"],
    ["0.9.821", "<b>Einheitliche Hinweisfarben</b> (Update-Plan 24.12., Paket 2): Gelb hinterlegte Felder "
                "(abweichend, automatisch gesetzt, bitte prüfen) und rote Felder sehen jetzt in allen Fenstern gleich "
                "aus und folgen dem Dunkelmodus. Die Zeichenfarben der Skizzen, Stangen- und Nesting-Bilder sind an "
                "einer Stelle festgelegt (gleiche Farben wie bisher). Behoben: In den Zusatzarbeiten schrumpfte die "
                "Spalte <i>Text</i> bei schmalem Fenster auf wenige Pixel, in der Statuszeile der 3D-Fenster lagen "
                "Texte übereinander.",
     "Hinweisfarben in allen Fenstern gleich"],
    ["0.9.820", "<b>Fehler im Hintergrund werden protokolliert</b> (Update-Plan 24.12., Paket 4): 14 Stellen, an "
                "denen ein Fehler bisher still übergangen wurde (u. a. Anfragen, Auftrag starten, Versand, "
                "Vorschläge), schreiben ihn jetzt ins Protokoll. Das Verhalten bleibt gleich, ein Supportpaket zeigt "
                "aber die Ursache.",
     "Still übergangene Fehler stehen jetzt im Protokoll"],
    ["0.9.819", "<b>Satz in 3D stürzt beim Klick in die Struktur nicht mehr ab</b>: Ein Klick auf ein Teil in der "
                "Liste <i>Struktur</i> (links im Fenster Satz in 3D) baute die Liste noch während des Klicks neu auf; "
                "das konnte das Programm gelegentlich beenden. Die Zeilen bleiben jetzt stehen, nur Texte und "
                "Markierung werden nachgezogen ([[satz_3d]]).",
     "Satz in 3D: kein Absturz mehr beim Klick in die Liste Struktur"],
    ["0.9.818", "<b>Biegezone schon beim Ziehen geprüft</b> (Plan „Jede Kontur im Editor bearbeitbar machen“, S6 "
                "Teil 2 und Abnahme S9): Zieht man beim Biegerohr eine Kontur in einen Bogen, wird sie sofort rot "
                "umrandet („Kontur in der Biegezone“) und fängt am Rand der Zone; mit Alt geht sie trotzdem hinein. "
                "Abnahme von Stufe 2 mit Bericht ([[biegerohre]]).",
     "Biegerohr: Kontur in der Biegezone schon beim Ziehen gemeldet"],
    ["0.9.817", "<b>Im Satz und in der Schweißbaugruppe direkt bearbeiten</b> (Plan „Jede Kontur im Editor "
                "bearbeitbar machen“, S8): Knopf <i>Konturen bearbeiten</i> über dem 3D von „Satz in 3D“ und im Editor "
                "der Schweißbaugruppe. Rohr anklicken, dann Kontur oder Ende: die Griffe des Rohr-Editors sitzen am "
                "Teil in seiner Einbaulage. Nur das gewählte Teil ändert sich; passt eine Durchdringung danach nicht "
                "mehr zum Nachbarteil, wird dieser rot. Mit OK rechnet der Schneidweg-Rechner die Teile neu "
                "([[satz_3d]]).",
     "Konturen im Satz und in der Baugruppe direkt am Teil bearbeiten"],
    ["0.9.816", "<b>Biegerohr im 3D bearbeiten</b> (Plan „Jede Kontur im Editor bearbeitbar machen“, S6): Der "
                "Rohr-Editor zeigt ein Biegerohr im 3D jetzt aus den Eingaben, entlang der Mittellinie gebogen; es "
                "liegt wie die STEP. Konturen lassen sich anklicken und mit den Griffen am gebogenen Rohr ziehen "
                "(Lage am gestreckten Rohr, Winkel), wie beim geraden Rohr. Die gemessene STEP bleibt über "
                "Ansicht → STEP-Modell. Preise und Rechnung unverändert ([[biegerohre]]).",
     "Biegerohr im 3D gebogen mit Griffen bearbeiten"],
    ["0.9.815", "<b>Editor wie die STEP: Restfälle und Rundreise</b> (Plan „Jede Kontur im Editor bearbeitbar“, "
                "S7): Ebene Gehrungen ab 80° zeichnet der Editor wie in der STEP statt gerade, der Rand einer "
                "Senkung am Rundrohr folgt dem Kegel, ein Sattel über die ganze Breite eines Kastenrohrs ist im 3D "
                "genauer, eine Fase am Ende zählt beim Übernehmen nicht als Abweichung, und ein Sattel am Rundrohr "
                "ohne Zylinderfläche in der STEP wird als Rohranschluss erkannt. Bearbeitete Teile (Maß, Lage, "
                "Drehung, Eckpunkt, Gehrung, Gegenrohr) kommen nach STEP-Export und Import genau so zurück. "
                "Schnittlängen und Preise unverändert ([[step]]).",
     "Editor zeichnet Gehrung ab 80°, Senkung am Rundrohr und Sattel wie die STEP"],
    ["0.9.814", "<b>Mehrere Konturen gemeinsam bearbeiten, Messen in der Abwicklung</b> (Plan „Jede Kontur "
                "bearbeitbar“, S4 Teil 2): Umschalt+Klick wählt im Fenster Abwicklung mehrere Konturen (Rohr und "
                "Blech). Zieht man eine, wandern die anderen mit; Rechtsklick richtet sie längs oder am Umfang aus "
                "bzw. verteilt sie gleichmäßig (Blech: waagerecht/senkrecht). Das Häkchen Messen misst mit zwei "
                "Klicks längs, am Umfang und direkt, gefangen auf Mitten und Ecken der Konturen. Rechnung und Preise "
                "unverändert.",
     "Mehrfachauswahl mit Ausrichten/Verteilen und Messwerkzeug in der Abwicklung"],
    ["0.9.813", "<b>Bezugsmaße und Fangpunkte im Editor</b> (Plan „Jede Kontur bearbeitbar“, S4 Teil 1): Die gewählte "
                "Kontur zeigt in der Abwicklung ihre Maßkette (ab Ende A, bis Ende B, zur Teilmitte, zum Nachbarn, "
                "quer ab den Kanten der Fläche; beim Blech zu den Rändern des Zuschnitts). Doppelklick auf eine Zahl "
                "setzt genau dieses Maß. Beim Verschieben fängt die Kontur auf der Teilmitte, auf der Lage anderer "
                "Konturen und auf der Mitte der Fläche (Alt = frei). Im 3D gibt es zusätzlich das Maß zur Teilmitte. "
                "Rechnung und Preise unverändert.",
     "Bezugsmaße mit Doppelklick und Fangpunkte beim Verschieben"],
    ["0.9.812", "<b>Prüfung beim Ziehen einer Kontur</b> (Plan „Jede Kontur bearbeitbar“, S3): Wer im Rohr- oder "
                "Blech-Editor eine Kontur verschiebt oder an einem Griff zieht, sieht sofort, wenn eine Prüfregel "
                "verletzt ist: Steg zum Nachbarn zu schmal, zu nah am Ende, an der freien Kante oder an der "
                "Blechkante, Überlappung. Die Kontur wird rot umrandet, der engste Abstand steht als rotes Maß im "
                "Bild (z. B. „Steg 2,1 mm &lt; 4,5 mm“). Beim Verschieben bleibt sie genau am Mindestabstand "
                "stehen; mit Alt geht es näher, die Warnung bleibt. Gilt in der Abwicklung und im 3D; Rechnung und "
                "Preise unverändert ([[pruefregeln]]).",
     "Prüfregeln schon beim Ziehen einer Kontur, mit Fangen am Mindestabstand"],
    ["0.9.811", "<b>Gegenrohr an offenen Profilen</b> (Plan „Jede Kontur bearbeitbar“, S2 Teil 4): Das Ende eines U-, "
                "L-, C-, T-Profils oder I-/H-Trägers lässt sich auf ein Gegenrohr setzen (Knopf <i>Gegenrohr …</i>). "
                "Die ganze Wand liegt auf dem Gegenrohr, die Schnittlänge zählt den halben Rand wie bei offenen "
                "Profilen üblich: U 60 × 30 × 4 an Rundrohr Ø 88,9 = 121,86 mm wie die STEP, die Abwicklung liegt bis "
                "0,012 mm an ihr. Abwicklung, 3D und Griffe am Ende wie beim Rohr; bestehende Teile rechnen "
                "unverändert ([[schneidweg_rechner]]).",
     "Gegenrohr auch an U-, L-, C-, T-Profilen und I-/H-Trägern"],
    ["0.9.810", "<b>Schneidfolge in der Abwicklung auch für Bleche und STEP-Teile</b> (Plan „Jede Kontur "
                "bearbeitbar“, S5 Teil 3): Im Blech-Editor zeigt die Abwicklung (Skizze und Fenster Abwicklung mit dem "
                "Häkchen <i>Schneidfolge</i>) dieselben Schritte wie die Schneidvorschau im 3D: Nummern, Einstich, "
                "Anfahrweg, Mikrostege und Leerweg liegen genau auf dem Zuschnitt, auch beim gekanteten Teil "
                "(zurückgefaltet). Beim Rohr mit eingeschaltetem STEP-Modell gibt es die Vorschau jetzt auch: die "
                "Schritte kommen aus den Eingaben (Konturen wie die STEP), in der Abwicklung immer, im 3D beim "
                "geschlossenen Querschnitt. Reihenfolge, Zeiten und Preise bleiben unverändert ([[schneidvorschau]]).",
     "Schneidfolge in der Abwicklung auch für Bleche und mit STEP-Modell"],
    ["0.9.809", "<b>Gewinde je Stufe</b> (Plan Zusatzarbeiten je Staffel, Paket H): Im Fenster der Stufe "
                "(Einstellungen → Zusatzarbeiten) und unter Staffeln → Zusatzarbeiten je Stufe … stehen die Gewinde "
                "der Positionen als eigene Zeilen „Gewinde M8“. Ein Preis je Gewinde der Stufe (z. B. 0,90 € für M8 "
                "ab 1000 Stück), auf Wunsch je Position, geht dort dem Preis aus „Bohrungen prüfen“, der Gewindeliste "
                "und den Einstellungen vor; das Einzelangebot der Stufe übernimmt ihn. Gewinde bleiben € je Stück, die "
                "Gewindezeit bleibt gleich; ohne Eingabe rechnet jedes Angebot wie bisher ([[zusatz_staffel]]).",
     "Gewinde: eigener Preis je Stück in jeder Staffelstufe"],
    ["0.9.808", "<b>Ein Schichtplan für Kalkulation und Auslastung</b> (Lückenplan Paket 5, Teil 3): Ist die "
                "Rohrlaser Auslastung verbunden (Fertigung → Auslastung), rechnet die Kalkulation die Stunden je "
                "Maschine und Woche mit deren Schichtplan: Schichten, Samstag, Ausnahmen, Bediener und Wartung "
                "zählen dann auch für die Prognose, den frühesten Liefertermin und die Hinweise „ausgebucht“. "
                "Maschinen, die die Auslastung nicht kennt, und alles ohne Verbindung rechnen wie bisher; der "
                "Maschinenstundensatz und damit die Preise bleiben unverändert ([[auslastung]]).",
     "Verbunden gilt der Schichtplan der Rohrlaser Auslastung auch in der Kalkulation"],
    ["0.9.807", "<b>Eine Auslastung: die Rohrlaser Auslastung als Seite der Kalkulation</b> (Lückenplan Paket 5, "
                "Teil 2): Fertigung → Auslastung hat den Knopf <i>Mit Rohrlaser Auslastung verbinden …</i>. "
                "Verbunden zeigt die Seite die Auslastung selbst mit allen Reitern, denselben Aufträgen, derselben "
                "Plantafel und denselben Zahlen wie im eigenen Programm; geladen wird sie erst beim Öffnen. Die "
                "bisherige Prognose aus Angeboten bleibt zuschaltbar, ohne Verbindung ändert sich nichts "
                "([[auslastung]]).",
     "Fertigung → Auslastung zeigt verbunden die Rohrlaser Auslastung selbst"],
    ["0.9.806", "<b>Ein Fenster für Zusatzarbeiten, Bohrungen und Arbeitsgänge</b> (Plan „Zusatzarbeiten, Bohrungen "
                "prüfen und Vorschläge zusammenführen“, Z6, Abschluss): <i>Arbeitsgänge vorschlagen …</i> öffnet jetzt "
                "das Fenster Zusatzarbeiten für das ganze Angebot, Reiter Offen mit dem Haken <i>Alle Arbeitsgänge "
                "zeigen</i> statt des eigenen Fensters „Arbeitsgänge je Position“; Annehmen und Ablehnen gelten mit "
                "OK. Nach dem STEP-Import führt <i>Offene Punkte prüfen …</i> in der Meldung zum Reiter Offen, mit "
                "derselben Zahl wie der gelbe Knopf ([[arbeitsgaenge]]).",
                "Arbeitsgänge und offene Punkte nach dem Import im Zusatzarbeiten-Fenster"],
    ["0.9.805", "<b>Auslastung nach dem neuen Design</b> (Lückenplan Paket 5, Teil 1): Terminrisiko und Auslastung "
                "in <b>blau / orange / rot</b> statt grün / gelb / rot (auch bei Rot-Grün-Schwäche lesbar), in der "
                "Seite Auslastung der Kalkulation ([[auslastung]]) und in der Rohrlaser Auslastung 3.19. Dort neu: "
                "ein <b>Band</b> über der Plantafel mit Terminrisiko, ausgebuchten Maschinen und dem Weg zu den "
                "Ausweichvorschlägen, ein <b>Seitenfeld</b> rechts statt eines Fensters beim Klick auf einen Balken "
                "(verschieben, Start / Stopp, fertig melden, bearbeiten) und die <b>Woche einer Maschine</b> in der "
                "geplanten Reihenfolge mit Start und Ende ([[schnittstelle_auslastung]]).",
     "Auslastung blau/orange/rot, Band mit Terminrisiko, Seitenfeld und Maschinenwoche in der Rohrlaser Auslastung"],
    ["0.9.804", "<b>Zusatzarbeiten-Fenster in allen Editoren</b> (Plan „Zusatzarbeiten, Bohrungen prüfen und "
                "Vorschläge zusammenführen“, Z4): Rohr-, Blech-, Baugruppen-Editor und Satz in 3D haben unten den Knopf "
                "<i>Zusatzarbeiten …</i>. Er öffnet das gemeinsame Fenster (Offen, Zusatzarbeiten) auf dem "
                "Zwischenstand des Editors, in Baugruppe und Satz für alle Teile oder ein Teil. Gespeichert wird mit "
                "OK des Editors, Abbrechen verwirft es; Bohrungen bleiben in den Eigenschaften des Editors "
                "([[zusatz_3d]]).",
                "Zusatzarbeiten-Fenster auch im Editor (Knopf unten)"],
    ["0.9.803", "<b>Zusatzarbeit im 3D mit Suche</b> (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge "
                "zusammenführen“, Z4): Im Fenster <i>Zusatzarbeit hier anlegen …</i> (Rechtsklick im 3D von Rohr-, "
                "Blech-, Baugruppen- und Satz-Editor) lässt sich die Arbeit jetzt suchen: tippen filtert die Liste, "
                "ohne Treffer bleibt OK gesperrt ([[zusatz_3d]]).",
                "Zusatzarbeit im 3D-Editor mit Suche wählen"],
    ["0.9.802", "<b>Anfragen: Vertriebskarte und „Heute zu erledigen“</b> (Lückenplan): Die Übersicht einer Anfrage "
                "hat die Karte <b>Vertrieb / Angebotsentscheidung</b> mit jedem verknüpften Angebot und seinen "
                "Fassungen: Betrag, Stand beim Kunden (wartet, gewonnen, verloren mit Grund …), gültig bis, "
                "bestätigter Versand, letzter Kontakt und nächste Aktion, auch wenn die Anfrage schon erledigt ist. "
                "Der Knopf <b>Heute</b> öffnet das Fenster <i>Heute zu erledigen</i> mit allem, was ansteht: fällige Anfragen, "
                "Kundenantworten, neue ohne Bearbeiter, Wiedervorlagen, unbestätigten Versand, Bestellungen ohne "
                "Auftrag, fehlende Angaben und fehlende Lieferantenangebote ([[anfragen_seite]]).",
                "Anfrage zeigt den Stand des Angebots beim Kunden; neues Fenster „Heute zu erledigen“"],
    ["0.9.801", "<b>Einfacher Modus: Vorschläge einzeln prüfen</b> (Plan „Zusatzarbeiten, Bohrungen prüfen und "
                "Vorschläge zusammenführen“, Z5): Neben <i>Vorgeschlagene Arbeiten übernehmen</i> steht jetzt "
                "<i>Einzeln prüfen …</i>. Es öffnet dasselbe Fenster Zusatzarbeiten wie der gelbe Knopf im "
                "Pro-Modus, auf dem Reiter Offen mit ✓/✗ je Vorschlag und „für alle“. Der Fenstertitel nennt den "
                "gewählten Geltungsbereich ([[zusatzarbeiten_angebot]]).",
                "Einfacher Modus: Vorschläge einzeln im Zusatzarbeiten-Fenster prüfen"],
    ["0.9.800", "<b>Papierkorb für Angebote</b> (Lückenplan): <b>Löschen</b> in der Angebotsliste legt das Angebot "
                "mit allen Positionen und Staffeln 30 Tage in den Papierkorb, die Meldung bietet <b>Rückgängig</b>. "
                "<i>Vorgang → Papierkorb (gelöschte Angebote) …</i> holt es mit derselben Nummer zurück; endgültig "
                "löschen vor Ablauf nur mit Admin-Rechten ([[angebote]]). Bisher ging ein gelöschtes Angebot nur über "
                "die ganze Datensicherung zurück.",
                "Gelöschte Angebote 30 Tage im Papierkorb, Rückgängig und Wiederherstellen"],
    ["0.9.799", "<b>Zusatzarbeiten-Fenster für mehrere Positionen</b> (Plan „Zusatzarbeiten, Bohrungen prüfen und "
                "Vorschläge zusammenführen“, Z3 zweite Stufe): Auch für markierte Positionen, einen Satz und das "
                "ganze Angebot öffnet jetzt das gemeinsame Fenster. Oben rechts lässt sich der Geltungsbereich "
                "wechseln (diese Position, Markierte, Satz, ganzes Angebot). Im Reiter <b>Offen</b> stehen die "
                "Vorschläge nach Zusatzarbeit gruppiert mit „✓ für alle“; der Reiter <b>Bohrungen und Gewinde</b> "
                "passt jetzt in 1240 px (Grund des Vorschlags unter der Ausführung, ✓/✗ als Symbole). Gespeichert "
                "wird mit einem OK. <i>Einzeln prüfen …</i> am gelben Knopf öffnet dieses Fenster für alle "
                "Positionen mit offenen Punkten. Gerechnet wird wie bisher ([[zusatzarbeiten_angebot]]).",
                "Zusatzarbeiten-Fenster auch für Markierte, Satz und ganzes Angebot"],
    ["0.9.798", "<b>Auftrag: stornierte Lieferung lässt sich neu erfassen</b>: Wurde die einzige Lieferung eines "
                "Auftrags storniert, blieb er auf „Ausgeliefert“ stehen, und „Liefern …“ ging nicht mehr. Jetzt steht "
                "er danach wieder auf „Fertiggestellt“ (mit Grund in der Historie) und die richtige Lieferung lässt "
                "sich erfassen ([[auftraege]]). Gefunden durch neue Klickweg-Tests für Qualität, Auslieferung, Versand "
                "und Rahmenaufträge. <b>Server: Löschprotokoll</b>: Jedes gelöschte Angebot steht im "
                "Serverprotokoll (Datenbankereignisse) mit Kürzel, Nummer und Grund; wer am Programm vorbei direkt in "
                "der Datenbank löscht, erscheint dort mit „ohne Programm“ ([[admin_server]]).",
                "Storno der Lieferung wieder lieferbar; Serverprotokoll zeigt gelöschte Angebote"],
    ["0.9.797", "<b>STEP-Import-Dialog: Abschluss</b> (STEP-Import-Dialog modernisieren, Paket S10): Hinterlegungen "
                "und Farben in Prüfdialog und Importanalyse nutzen die Farben des Designs (auch im Dunkelmodus "
                "lesbar). Werte und Preise wie bisher.",
                "STEP-Import: Farben wie im übrigen Programm"],
    ["0.9.796", "<b>STEP-Import: Bericht als Fenster</b> (STEP-Import-Dialog modernisieren, Paket S9): „Bericht …“ "
                "nach dem Import öffnet ein Fenster mit Kennzahlen, den neuen Positionen mit offenem Status, einer "
                "Zeile je Datei und den Hinweisen; ein Klick springt zur Position. „Text kopieren“ liefert den Bericht "
                "wie bisher als Text. Import, Werte und Preise wie bisher.",
                "STEP-Import: Bericht mit Kennzahlen, Klick springt zur Position"],
    ["0.9.795", "<b>STEP-Import: Nebenfenster wie der Prüfdialog</b> (STEP-Import-Dialog modernisieren, Paket S8): "
                "Zukaufteile, Importanalyse, Klassifizierung, 3D-Ansicht der Positionen und Schnellkalkulation haben "
                "oben Titel und Stand, unten eine Knopfleiste (Aktionen links, Schließen rechts) und statt leerer "
                "Tabellen einen Hinweis. Zukaufteile filtern über Chips mit Zahl, die Schnellkalkulation über dieselben "
                "Chips wie der Prüfdialog. Erkennung, Werte und Preise wie bisher.",
                "STEP-Import: Nebenfenster einheitlich, Chips und Leerhinweise"],
    ["0.9.794", "<b>STEP-Import: ein Startfenster</b> (STEP-Import-Dialog modernisieren, Paket S7): Bei größeren "
                "Importen stehen die Wahl des Importmodus und die Übersicht vor dem Messen jetzt in einem Fenster "
                "„STEP-Import starten“ statt in zwei Fenstern nacheinander. Messung, Werte und Preise wie bisher.",
                "STEP-Import: Moduswahl und Übersicht in einem Startfenster"],
    ["0.9.793", "<b>STEP-Prüfdialog: Detailbereich rechts</b> (STEP-Import-Dialog modernisieren, Paket S4): "
                "Neben der Liste stehen die Reiter 3D, Details, Merkmale und Herkunft. Details zeigt zum gewählten "
                "Teil Erkennung, Art, Maße und den ganzen Hinweis, dazu „Passt“ und „Teil ▾“ mit den Aktionen des "
                "Rechtsklicks; Merkmale und Herkunft der Werte stehen in eigenen Reitern statt nur im Tooltip. Werte "
                "und Preise wie bisher.",
                "STEP-Prüfdialog: Reiter 3D, Details, Merkmale, Herkunft"],
    ["0.9.792", "<b>STEP-Prüfdialog: ruhige Teileliste</b> (STEP-Import-Dialog modernisieren, Paket S3): Art, "
                "Profil, Werkstoff und Stückzahl stehen als Text in der Liste, die Auswahl öffnet sich erst beim Klick "
                "in die Zelle oder mit F2. Die Liste baut sich dadurch deutlich schneller auf (300 Teile: 0,9 statt "
                "3,6 s im Test). Die Kopfzeile einer Baugruppe wählt per Klick Einzelteile, Satz oder "
                "Schweißbaugruppe; ▾ neben dem Dateinamen springt zu jeder Datei (mit offenen Punkten), „Spalten ▾“ "
                "blendet weitere Spalten ein und merkt sich die Wahl je Arbeitsplatz. Werte und Preise wie bisher.",
                "STEP-Prüfdialog: Werte als Text, Auswahl beim Klick, Bauart im Gruppenkopf"],
    ["0.9.791", "<b>Zusatzarbeiten in einem Fenster</b> (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge "
                "zusammenführen“, Z3): Für eine Position haben <i>Zusatzarbeiten …</i> und <i>Bohrungen prüfen …</i> "
                "jetzt ein gemeinsames Fenster mit den Reitern <b>Offen</b> (jeder Vorschlag und jede offene Bohrung "
                "mit ✓/✗, „Alle übernehmen“), <b>Bohrungen und Gewinde</b> und <b>Zusatzarbeiten</b>. Was ein Reiter "
                "ändert, sieht der nächste sofort; gespeichert wird erst mit OK, Abbrechen verwirft alles. Gerechnet "
                "wird wie bisher ([[zusatzarbeiten_angebot]]).",
                "Zusatzarbeiten, Bohrungen und Vorschläge einer Position in einem Fenster"],
    ["0.9.790", "<b>Auftrag: gleichzeitige Übernahme führt zum richtigen Auftrag</b>: Übernehmen zwei Arbeitsplätze "
                "dasselbe Angebot fast gleichzeitig in einen Auftrag, springt das Fenster beim zweiten jetzt immer "
                "in den schon angelegten Auftrag, statt nur eine Meldung zu zeigen ([[auftraege]]). Dazu ist der "
                "wöchentliche Prüflauf wieder verlässlich: Zeitgrenzen gelten unter der Abdeckungsmessung nicht mehr, "
                "und der Abdeckungsbericht entsteht auch bei roten Tests.",
                "Gleichzeitige Auftragsübernahme springt in den vorhandenen Auftrag"],
    ["0.9.789", "<b>Zeitwächter misst genauer</b> (Performance-Plan, Paket 2): Das Protokoll tempo.log nennt jetzt "
                "auch die Speicherbereinigung des Programms, die bei großem Arbeitsspeicher alles kurz anhält, und "
                "zerlegt „Teile übernehmen“ nach dem STEP-Import und „Lieferlängen und Auswertung“ beim Optimieren in "
                "ihre Teilschritte. Damit lässt sich mit dem nächsten Support-Paket sehen, was bei großen Angeboten "
                "die Sekunden kostet. Außerdem rechnet die Kalkulation die Abfallschnitte an Sonderenden (Sattel, Gegenrohr, "
                "gemessener Umriss) nur noch aus den Enden statt aus dem ganzen 3D-Teil: Ergebnis genau gleich, beim "
                "ersten Rechnen eines Angebots etwa dreimal so schnell. Beim Programmstart baut das Hauptfenster seine "
                "Oberfläche nur noch einmal auf statt zweimal (im Testsystem 3,2 s auf 2,7 s), und der Schritt "
                "„Einstellungen, Menüs, Leisten“ steht mit seinen Teilschritten im tempo.log.",
                "tempo.log genauer; Kalkulation mit Sonderenden etwa dreimal so schnell; Start etwas schneller"],
    ["0.9.788", "<b>Gewindeerkennung sicherer</b> (Plan „Gewindeerkennung deutlich verbessern“, Pakete G0 bis G2): Ø "
                "6,6 ist das Durchgangsloch für M6 und wird nicht mehr als M8 vorgeschlagen (Kern-Ø D1 nur noch ± 0,0"
                "2 mm, Einstellung <i>Toleranz Kern-Ø D1</i>). Ein Kernloch, das zugleich Durchgangsloch ist (z. B. Ø"
                " 12: M14 oder Durchgang M10), steht gelb als <i>doppeldeutig</i> in „Bohrungen prüfen“ und bleibt be"
                "i „Alle bestätigen“ offen. Neu meldet die Position und der Angebots-Check, wenn ein Gewinde nicht zu"
                " den Bohrungen der STEP passt (z. B. 6xM8 ohne Kernloch Ø 6,8). Bestehende Angebote rechnen unveränd"
                "ert ([[bohrungen_pruefen]]). <b>Gewinde aus der STEP</b> (Plan „Gewindeerkennung deutlich verbessern"
                "“, Paket G3): Ein dargestelltes Gewinde (Creo, SolidWorks: Zylinderfläche ohne Volumen in der Bohrun"
                "g) wird jetzt der Bohrung auf derselben Achse zugeordnet statt verworfen. In „Bohrungen prüfen“ steh"
                "t das Gewinde dann sicher als <i>im STEP dargestellt</i> (Ø der Darstellung = Nenn-Ø), seine Länge g"
                "eht als Gewindelänge in die Gewindezeit. Bohrungen mit eigener Farbe im STEP stehen mit dem Hinweis "
                "<i>im STEP markiert</i> da. Schneidweg und Konturen bleiben unverändert ([[bohrungen_pruefen]]). <b>"
                "Gewinde aus Zeichnung und Mail genauer</b> (Plan „Gewindeerkennung deutlich verbessern“, Paket G4): "
                "„M8“ aus der Zeichnung hängt sich nur noch an die am besten passenden Bohrungen (Kernloch vor Kern-Ø"
                " D1 vor ± 0,3 mm), nicht mehr an alle M8-Zeilen; ein Hinweis nennt, welche Bohrungen nicht passen (z"
                ". B. Ø 6,6 = Durchgangsloch M6). Hat eine Anfrage nur ein Teil, liest das Programm Gewinde, Flowdril"
                "l und Einnietmuttern mit Größe auch aus dem Mailtext ([[anfragen]]). <b>Gewinde je Kunde gemerkt</b>"
                " (Plan „Gewindeerkennung deutlich verbessern“, Paket G5): Was Sie in „Bohrungen prüfen“ bei einem Ge"
                "winde bestätigen oder ablehnen, merkt sich das Programm je Kunde. Beim nächsten Import desselben Kun"
                "den steht der Grund an der Zeile (<i>Kunde: abgelehnt</i> bzw. <i>Kunde: bestätigt</i>); zuletzt abg"
                "elehnte Gewinde bleiben bei „Alle bestätigen“ offen. Nie automatisch bestätigt, Preise unverändert ("
                "[[lernen]]).",
     "Gewinde: Ø 6,6 kein M8, doppeldeutige Bohrungen, Widerspruch, dargestellte Gewinde, Zeichnung/Mail, je Kunde"],
    ["0.9.787", "<b>STEP-Vorschau mit Gewindestangen schneller</b> (Plan „STEP sofort beim Klick anzeigen“, Rest von "
                "Paket V6): Die 3D-Vorschau liest Gewindestangen wie die Messung ohne Heilung als glatten Zylinder "
                "(Originallage und -maße). Ein Klick auf eine große Baugruppe mit Gewindestangen zeigt das Bild damit "
                "ohne die lange Heilzeit; Messwerte bleiben unverändert ([[step_viewer]]).",
     "STEP-Vorschau: Gewindestangen ohne Heilung"],
    ["0.9.786", "<b>STEP-Viewer: ein Fenster für alle Klicks, Vorschau warm</b> (Plan „STEP sofort beim Klick "
                "anzeigen“, Paket V6): Ein offener STEP-Viewer zeigt jede weitere Datei im selben Fenster; ein zweites "
                "Fenster gibt es mit <i>In neuem Fenster öffnen …</i>. Nach dem ersten Klick bleibt der Vorschau-Prozess "
                "10 Minuten offen, das nächste Vorschaubild kommt ohne Startzeit (im Test 0,04 s statt 1,0 s bis zum "
                "Netz); abschaltbar in den Einstellungen ([[step_viewer]]).",
     "Ein STEP-Viewer-Fenster, nächstes Vorschaubild ohne Startzeit"],
    ["0.9.785", "<b>Erstes 3D-Bild schneller</b> (Plan „STEP sofort beim Klick anzeigen“, Paket V5): Das Vorschaubild "
                "bringt die Flächen der STEP mit; Kanten liegen damit wie im gemessenen Bild an den Flächengrenzen, und "
                "die Kantensuche fürs erste Bild entfällt zum Teil (Baugruppe mit 12.000 Dreiecken 0,44 s statt 0,65 s)."
                " Gemessene Bilder bleiben bitgleich ([[step_viewer]]).",
     "Erstes 3D-Bild schneller gezeichnet"],
    ["0.9.784", "<b>3D-Bild neuer STEP-Dateien vorab</b> (Plan „STEP sofort beim Klick anzeigen“, Paket V4): Das "
                "Programm rechnet die Vorschaubilder eingehender STEP-Dateien im Hintergrund (Anfragen bei der "
                "Vormessung, Austauschordner, Angebots- und ERP-Ablage); der erste Klick zeigt das Bild dann ohne "
                "Wartezeit. Ein Klick hat Vorrang, der Hintergrund wartet; die Vorschaubilder einer Anfrage gehen wie "
                "die Vormessung an alle Plätze ([[anhang_vorschau]]).",
     "Neue STEP-Dateien: 3D-Bild schon beim ersten Klick"],
    ["0.9.783", "<b>STEP-Prüfdialog: ein Knopf Übernehmen und Zusammenfassung</b> (STEP-Import-Dialog "
                "modernisieren, Paket S6): Unten links steht, was übernommen wird (z. B. „8 von 11 Teilen werden "
                "übernommen · 2 Sätze“). Statt drei Übernehmen-Knöpfen gibt es einen Knopf „Übernehmen“ mit Pfeil ▾ "
                "für „Übernehmen und Angebot (PDF)“ (weiter Strg+Eingabe) und „Übernehmen und fertigstellen“. "
                "Werte und Preise wie bisher.",
                "STEP-Prüfdialog: Übernehmen ▾ und Zusammenfassung im Fuß"],
    ["0.9.782", "<b>STEP-Prüfdialog: Werte setzen als Auswahlleiste</b> (STEP-Import-Dialog modernisieren, Paket "
                "S5): Die vier Auswahlfelder und „Für markierte“/„Für alle“ stehen nicht mehr ständig unter der Liste. "
                "Sobald zwei oder mehr Teile markiert sind, erscheint dort „2 Teile ausgewählt“ mit Werkstoff, "
                "Stückzahl, Zusatzarbeit, Art und Profil; ohne Markierung holt der Knopf „Werte setzen …“ die Leiste "
                "(z. B. für „Für alle“). Die Liste hat dadurch eine Zeile mehr Platz. Werte und Preise wie bisher.",
                "STEP-Prüfdialog: Werte setzen erscheint bei Mehrfachauswahl"],
    ["0.9.781", "<b>2D-Abgleich für offene Profile</b> (Plan „Jede Kontur bearbeitbar“, Stufe 2 Paket S5 Teil 2): "
                "Das Prüfwerkzeug schnittweg_2d_step vergleicht jetzt auch L-, U-, C-Profile und Flachstahl mit der "
                "STEP (Lage ausgerichtet wie die Gegenprobe, nur die Außenfläche, Flachstahl-Bohrung einmal); U/L/"
                "Flachstahl bis 0,05 mm. Gefunden und behoben: Die Schneidfolge in 2D sprang am Flachstahl auf der "
                "Schmalseite zurück an den Streifenanfang. Kantprofil C: Lippen und Biegeradien fehlen in der "
                "Abwicklung (gemeldet, folgt). Rechnung und Preise unverändert ([[abwicklung_exakt]]).",
                "2D-Abgleich auch für offene Profile, Flachstahl-Schneidfolge in 2D"],
    ["0.9.780", "<b>Abwicklung genau wie die STEP</b> (Plan „Jede Kontur bearbeitbar“, Stufe 2 Paket S5): Abwicklung, "
                "DXF und Stangenabwicklung legen die Enden im Eckradius an den echten Ort der Außenhaut (Gehrung 30° "
                "am QR 40 × 3: 0,64 → 0,01 mm), zeichnen Kreise fein und legen große Rundrohr-Bohrungen mit "
                "STEP-Umriss richtig (0,2 mm zu breit → 0,06 mm). Neues Prüfwerkzeug vergleicht 2D mit der STEP. "
                "Skizze und Rechnung bleiben gleich ([[abwicklung_exakt]]).",
                "Abwicklung und DXF genauer wie die STEP"],
    ["0.9.779", "<b>Zusatzarbeiten: Vorbereitung für das gemeinsame Fenster</b> (Plan „Zusatzarbeiten, Bohrungen "
                "prüfen und Vorschläge zusammenführen“, Z2): Suchliste, Tabelle „Bohrungen prüfen“ und die Liste der "
                "Arbeitsgänge sind jetzt gemeinsame Bausteine. Sichtbar und an den Preisen ändert sich nichts; die "
                "Fenster sehen genau gleich aus ([[zusatzarbeiten_angebot]]).",
                "Zusatzarbeiten: gemeinsame Bausteine, sichtbar unverändert"],
    ["0.9.778", "<b>Längssicke an Quadrat- und Rechteckrohren</b> (Plan „Jede Rohrgeometrie“ Phase 2, H4): Eine über "
                "die ganze Länge eingeprägte Rinne in einer Seite macht das Rohr nicht mehr zum Fall „Wandstärke nicht "
                "einheitlich“. Es bleibt Quadrat- bzw. Rechteckrohr, Schnitt wie in der STEP, und der Bericht nennt die "
                "Sicke mit Breite und Tiefe: Umformen als Zusatzarbeit prüfen (ohne Preis) ([[step]]).",
                "Längssicke (Prägung) an Quadrat-/Rechteckrohren erkannt und gemeldet."],
    ["0.9.777", "<b>Komplexe Rohrenden sicher eingeordnet</b> (Plan „Jede Rohrgeometrie“ Phase 2, H3): Ein Ende aus "
                "mehreren Flächen, ein Sattel oder ein Freiform-Ende wird jetzt gegen die echte Schnittfläche der STEP "
                "geprüft (Prüfstrahlen alle 0,5 mm längs der Außenkontur). Stimmt die Endkontur überall auf 0,02 mm, "
                "heißt das Ende <i>sicher</i> statt <i>wahrscheinlich</i>. Ein Ende an zwei Rohren (Y- oder K-Knoten) "
                "heißt jetzt <i>Knoten</i>. Maße, Schneidweg und Preise bleiben gleich ([[step_enden_pruefung]]).",
                "Komplexe Rohrenden gegen die Schnittfläche geprüft, Endart Knoten."],
    ["0.9.776", "<b>Schneidweg-Bilanz auch für offene Profile</b> (Plan „Jede Rohrgeometrie“ Phase 2, H2): Beim "
                "Messen von U-, C-, L-, T-, I/H-Profilen, Flachstahl und RP-Profilen prüft das Programm jetzt wie bei "
                "Rohren, dass jede geschnittene Kante zu genau einer Kontur gehört. Stimmt alles, steht unter Erkennung "
                "„schneidweg geprüft“, sonst kommt ein Hinweis. Messwerte und Preise bleiben gleich ([[step]]).",
                "Schneidweg-Bilanz jetzt auch für offene Profile."],
    ["0.9.775", "<b>Spitze einer Kerbe am Rohrende wie in der STEP</b> (Konturen-Matrix): Der Grund einer V-Kerbe oder "
                "Zahnlücke am Ende lag im Editor und im 3D bis 0,1 mm zu kurz, weil das Programm den Umriss des Endes "
                "in einem Raster von 0,05 mm abtastet. Jetzt gilt dort die Ecke aus der STEP. Schnittlänge und Preise "
                "bleiben gleich. Die Konturen-Matrix prüft zusätzlich Quadratrohr scharfkantig, mit kleinem und mit "
                "großem Eckradius und Rechteckrohr mit dünner Wand ([[geometriepruefung]]).",
                "Spitze einer Kerbe am Ende wie in der STEP"],
    ["0.9.774", "<b>Dokumentenspiegel ohne doppelten Platz</b> (Datenhaltung, Messung 17.12.): Liegt der Spiegel der "
                "Angebotsdokumente und Anfrage-Akten unter <i>Sicherung\\Dokumente</i> auf derselben Platte wie die "
                "Ablage, ist jede Datei darin ein Verweis statt einer zweiten Kopie. Vorhandene Kopien werden beim "
                "nächsten Sichern nach Inhaltsvergleich zu Verweisen, ältere Stände mit genau dem Inhalt der jetzigen "
                "Datei fallen weg. Versehentlich gelöschte oder ersetzte Dokumente bleiben rettbar; nur ein Spiegel auf "
                "einer anderen Platte schützt auch vor Plattenausfall. Der Spiegel am Server bleibt unverändert "
                "([[datensicherung]])",
     "Dokumentenspiegel auf derselben Platte als Verweis statt Kopie"],
    ["0.9.773", "<b>Zwei gleiche Rohre an derselben Stelle</b> (Supportpaket 17.12., STEP 2501590-10-40Z): Lagen "
                "zwei Rechteckrohre mit gleichem Querschnitt, aber verschiedenen Konturen übereinander (z. B. Variante "
                "links/rechts), wurde das zweite als <i>Verbundkern</i> gemeldet und nicht kalkuliert. Jetzt sind beide "
                "Rechteckrohre; das zweite hat den Hinweis „zwei Teile übereinander, Anzahl prüfen“ "
                "([[geometriepruefung]]). Alle übrigen STEPs aus dem Supportpaket messen gleich.",
     "Zwei gleiche Rohre an derselben Stelle: kein Verbundkern mehr, Hinweis Anzahl prüfen"],
    ["0.9.772", "<b>Aufgeräumte Farbangaben</b> (UI 3.0, Paket U10): weitere Hinweistexte (Admin-Schutz, Fracht, "
                "PPEASE, Normteilkatalog, Maschinen-Editor, Ausschnitt mit Tiefe) nutzen die gemeinsamen Textfarben "
                "und folgen damit dem Dunkelmodus. Ein zurückgesetzter Hinweis verliert seine Farbe jetzt vollständig. "
                "Berechnungen sind unverändert.",
                "Hinweistexte mit gemeinsamen Farben"],
    ["0.9.771", "<b>Editoren: gleiche Tasten, Menüband ohne gekürzte Texte</b> (UI 3.0, Paket U6): Rohr-, Blech-Editor, "
                "Schweißbaugruppe und Satz in 3D bedienen sich gleich: Strg+Z/Strg+Y, Strg+1 und Strg+2 blenden die "
                "linke bzw. rechte Seite aus und ein, F passt im 3D ein. Ist das Fenster schmal, zeigen einzelne große "
                "Knöpfe im Menüband nur ihr Symbol (Name im Tooltip) statt gekürzter Texte wie „Rüc…gig“; zu schmal "
                "rollt das Band. Alle Editor-Kürzel stehen unter Hilfe → Tastenkürzel. Berechnungen sind unverändert.",
                "Gleiche Tasten in allen Editoren, Menüband ohne gekürzte Texte"],
    ["0.9.770", "<b>Schneller finden</b> (UI 3.0, Paket U9): Die Suche oben rechts (Strg+K) findet jetzt auch "
                "Aufträge nach Nummer, Kunde, Projekt und Status. <i>Hilfe → Tastenkürzel …</i> öffnet mit "
                "<b>Strg+F1</b> eine Tabelle aller Kürzel mit Suchfeld. Ein Rechtsklick in Tabellen ohne eigenes Menü "
                "bietet Kopieren und Alles markieren. Berechnungen sind unverändert.",
                "Strg+K findet Aufträge, Kürzel mit Suche (Strg+F1)"],
    ["0.9.769", "<b>Rechenmerker nach vollem Datenträger wieder an</b> (Supportpaket 17.12.): War die Festplatte "
                "voll, rechnete das Programm bis zum Neustart ohne gespeicherte Zwischenergebnisse (am 17.12. über "
                "vier Stunden). Jetzt zeigt die Statuszeile das einmal, und sobald wieder 1 GB frei ist, merkt das "
                "Programm von selbst wieder ([[angebots_cache]]); eine Merkerdatei wird bei vollem Datenträger nicht "
                "mehr als beschädigt gelöscht. Das <b>Programmende</b> steht mit seinen Schritten (Abgleich, "
                "Sicherung) als eigene Messung im Tempo-Protokoll ([[zeitwaechter]]). Rechenergebnisse bleiben gleich.",
     "Rechenmerker nach vollem Datenträger wieder an, Programmende gemessen"],
    ["0.9.768", "<b>Dialoge in drei Größen, offene Funde behoben</b> (UI 3.0, Paket U8): Dialoge mit Tabelle, "
                "Liste oder Text öffnen mindestens mittelgroß (etwa 720 × 480), mit Reitern oder breiten Tabellen groß "
                "(etwa 1000 × 640), höchstens neun Zehntel des Bildschirms; selbst größer gezogene Fenster bleiben so. "
                "Lange Hinweistexte überdecken das Bild darüber nicht mehr (Schweißnaht, Preisverlauf). Im Fenster "
                "<i>Bauteil aus Text</i> stehen Übernehmen und Abbrechen unten rechts unter beiden Spalten, die linke "
                "Spalte rollt auf niedrigen Bildschirmen. In der Packansicht der Frachtkosten zeigen die Auswahllisten "
                "Variante und Packstück den ganzen Eintrag. Berechnungen sind unverändert.",
                "Dialoge in drei Größen, Texte überdecken nichts mehr"],
    ["0.9.767", "<b>Lager ohne runde Form schneller</b> (Algorithmus 4.0, Paket R2b): Lager mit sicherer "
                "Bezeichnung im Namen (6204 ZZ, UCFL204), die nicht rund sind, werden bis 150 mm nur mit den "
                "Hüllmaßen übernommen statt voll gemessen; sie bleiben sicheres Zukaufteil, ein Hinweis zeigt es.",
     "Lager ohne runde Form nur per Hüllmaß"],
    ["0.9.766", "<b>Gewindestangen schneller einlesen</b> (Algorithmus 3.0, Normteile vor der Heilung): Heißt ein "
                "Bauteil Gewindestange (auch <i>threaded rod</i>, <i>Esparrago</i>, <i>varilla roscada</i>, "
                "<i>tige filetée</i>) und ist das Gewinde als Freiformfläche gezeichnet, setzt der STEP-Import einen "
                "glatten Zylinder in Originallage und -maßen ein, statt das Gewinde minutenlang zu reparieren. Eine "
                "Baugruppe mit 870 Körpern liest in 22 statt 630 Sekunden; alle anderen Körper bleiben genau gleich, "
                "die Stange ist ein sicheres Zukaufteil ([[step_messung]]).",
                "Baugruppen mit gezeichneten Gewindestangen lesen bis 25-mal schneller"],
    ["0.9.765", "<b>STEP sofort beim Klick anzeigen</b> (Plan Patrick 17.12., Pakete V0–V3): Ein Klick auf eine "
                "STEP in der Anhang-Vorschau (Anfragen, Austauschordner, Dokumentenablage) zeigt sofort ein 3D-Bild "
                "(grob, dann fein) statt auf die ganze Messung zu warten; <i>Im STEP-Viewer messen</i> öffnet sie zum "
                "Messen ([[anhang_vorschau]]). Schon gezeigte Dateien kommen direkt aus dem Vorschau-Speicher, ohne "
                "Hilfsprozess. Jede Klickstelle schreibt „Messung STEP-Bild“ ins Tempo-Protokoll ([[step_viewer]]). "
                "Messwerte und Konturen bleiben unverändert.",
     "STEP-Anhänge zeigen sofort ein 3D-Bild"],
    ["0.9.764", "<b>STEP-Prüfdialog öffnet schneller</b> (Performance-Plan, Paket 4): Die 3D-Gegenprobe vor dem "
                "Prüfdialog sucht die nächste Kante der STEP nur noch dort, wo sie überhaupt näher liegen kann. Das "
                "Ergebnis ist genau dasselbe, die Gegenprobe braucht aber etwa die Hälfte der Zeit; offene Profile "
                "(L, U, C, Flachstahl) brauchen am längsten und werden schon ab drei Teilen auf mehrere Prozesse "
                "verteilt.",
                "STEP-Prüfdialog: 3D-Gegenprobe etwa doppelt so schnell, Ergebnis gleich"],
    ["0.9.763", "<b>Gegenrohr am Flachoval</b> (Plan „Jede Kontur bearbeitbar“, Stufe 2 S2): ein Flachoval-Ende "
                "lässt sich auf ein Gegenrohr setzen, mit echter Schnittkurve und Länge (Prüfteil 162,93 mm wie die "
                "STEP), Griffe im Bild ([[editor_griffe]]).",
                "Gegenrohr auch am Flachoval"],
    ["0.9.762", "<b>Zusatzarbeiten: nichts geht mehr verloren</b> (Plan „Zusatzarbeiten, Bohrungen prüfen und "
                "Vorschläge zusammenführen“, Z0): wer im offenen Fenster Zusatzarbeiten <i>Bohrungen prüfen …</i> "
                "öffnete und dort z. B. eine Senkung bestätigte, verlor beim OK des Zusatz-Fensters die eben "
                "gespeicherte Zusatzarbeit Senken (bzw. Flowdrill, Bohren, den neuen Gewinde-Text) wieder. Jetzt "
                "zählt beim OK nur, was im Fenster selbst geändert wurde ([[zusatzarbeiten_angebot]]). "
                "<b>Eine Zählung</b> (Z1): gelber Knopf und einfacher Modus zählen offene Vorschläge und Bohrungen aus "
                "STEP gleich; „Vorgeschlagene Arbeiten übernehmen“ im einfachen Modus übernimmt wie im Pro-Modus alles. "
                "Senkung aus STEP und der daraus erkannte Vorschlag Einnietmuttern sind eine Entscheidung (bestätigen = "
                "Senken, „⇄ stattdessen Einnietmuttern“, ablehnen); beides zugleich wird nicht mehr gerechnet.",
                "Zusatzarbeiten: nichts geht beim OK verloren, eine Zählung, Senkung oder Einnietmutter"],
    ["0.9.761", "<b>Gewinde mit Zeit</b> (Plan „Gewinde als eigene Zusatzarbeit mit Zeiten“): jedes Gewinde "
                "hat eine eigene Zeile mit Größe, Anzahl und Verfahren (schneiden oder nach Flowdrill formen). Daraus "
                "rechnet das Programm die Gewindezeit: Grundzeit + Gewindelänge ÷ Steigung ÷ Drehzahl × "
                "Werkstofffaktor. Sie zählt für Zeiten, Auslastung und Arbeitsvorbereitung; der Preis bleibt € je "
                "Gewinde. Im Fenster Zusatzarbeiten steht eine Gewinde-Tabelle (Verfahren, Zeit, Preis je Gewinde, "
                "nach dem Schweißen); die Editoren zeigen die Gewindezeit, der Rechtsklick im 3D legt Gewinde an, die "
                "Schweißbaugruppe schlägt den Arbeitsgang Gewindeschneiden vor. Auslastung und Arbeitsvorbereitung "
                "nutzen die Zeit; die Kennwerte können die Grundzeiten aus Rückmeldungen nach Freigabe anpassen. "
                "Bohren, Senken, Flowdrill, Einnietmuttern und Reiben bekommen ebenso eine Zeit je Stück. "
                "Neu: Einstellungen → Gewinde "
                "(Zeiten), Drehzahlen in den Stammdaten Gewinde. Ältere festgeschriebene Angebote rechnen "
                "unverändert ([[gewinde_zeit]]).",
                "Gewindezeit je Gewinde berechnet (Preis bleibt € je Stück)"],
    ["0.9.760", "<b>Zusatzarbeiten je Staffelstufe</b>: Preis, Kosten, Fixanteil und Mindestbetrag einer Zusatzarbeit "
                "lassen sich je Stufe ändern (Fenster der Stufe → Einstellungen → Zusatzarbeiten, auch je Position), "
                "alle Stufen auf einmal im neuen Fenster <b>Zusatzarbeiten je Stufe …</b> (Einfügen aus Excel). Im "
                "Fenster Zusatzarbeiten der Position neu: <b>Preis nach Menge</b> (Preisstaffel über alle Positionen, "
                "wirkt in jeder Stufe) und <b>Fix je Auftrag</b>. Allgemeine Zusatzarbeiten mit Menge und Preis je "
                "Stufe; das Einzelangebot übernimmt alles. Ohne Eingabe bleiben alle Preise gleich "
                "([[zusatz_staffel]]).",
                "Zusatzarbeiten je Staffelstufe: Preis, Preis nach Menge, Fix je Auftrag"],
    ["0.9.759", "<b>Bohrung und Langloch aus der STEP sicherer erkannt</b> (Rundreise Editor → STEP → Import): Auf "
                "der ebenen Wand eines Quadrat- oder Rechteckrohrs wurde eine exakte Bohrung oder ein exaktes Langloch "
                "manchmal zur Sonderkontur (z. B. Kernlöcher Ø 5 mitten auf der Wand mit dem Text „auf der Rundung“), "
                "weil die Messung den Umriss auf 0,05 mm ausdünnt und das genau an der Toleranz lag. Jetzt zählt dort "
                "die Ausdünnung nicht mehr mit; echte Abweichungen bleiben Sonderkontur, am Rundrohr bleibt es streng. "
                "Die <b>3D-Gegenprobe</b> vergleicht mit den genauen Linien der STEP und meldet an kleinen Eckradien "
                "mit Gehrung keine Abweichung mehr, die es nicht gibt. Schnittlängen und Preise bleiben gleich "
                "([[geometriepruefung]]).",
                "Bohrung/Langloch aus STEP sicherer erkannt, Gegenprobe genauer"],
    ["0.9.758", "<b>STEP-Prüfdialog übersichtlicher: Statuschips und Offene Punkte</b> (STEP-Import-Dialog "
                "modernisieren, Paket S2): Über der Liste stehen jetzt Chips mit Zahl – Alle, Zu prüfen, Nicht "
                "übernehmbar, Sicher –, ein Klick zeigt nur diese Teile (ersetzt den Haken „Nur zu prüfende“ unten). "
                "„Nächstes prüfen“ und „Passt“ stehen gleich daneben. Die einzelnen Hinweiszeilen (Knickrahmen möglich, "
                "Aufteilen, Profil fehlt, langsame Teile, doppelte Artikelnummern) sind in einem Band „Offene Punkte“ "
                "zusammengefasst ([[erkennung_ampel]]). Erkennung, Positionen und Preise sind unverändert.",
                "STEP-Prüfdialog: Statuschips mit Filter und Band „Offene Punkte“"],
    ["0.9.757", "<b>Stammdaten mit Formular, Einstellungen mit Markierung</b> (UI 3.0, Paket U7): In den "
                "Stammdaten (Werkstoffe, Profile, Preise …) steht ab etwa 1400 Pixel Breite rechts neben der Tabelle "
                "die gewählte Zeile als Formular: eine Zeile je Spalte, die Einheit neben dem Feld, und schon beim "
                "Tippen ein roter Hinweis, wenn der Wert keine Zahl ist oder außerhalb des erlaubten Bereichs liegt. "
                "Gespeichert wird genau wie in der Zelle. In den Einstellungen stehen geänderte Werte fett in Blau, "
                "der Tooltip nennt Standard und Admin-Vorgabe, und <i>Nur geänderte Werte</i> zeigt nur, was vom "
                "Standard abweicht. Berechnungen sind unverändert.",
                "Stammdaten-Formular rechts, geänderte Einstellungen markiert"],
    ["0.9.756", "<b>Vieleckrohr als eigene Profilform</b> (Algorithmus 3.0, Paket Q2, E-4): Sechs-, Achtkant- und "
                "andere regelmäßige Vieleckrohre haben in den Stammdaten die Form <i>Vieleckrohr</i> mit "
                "Schlüsselweite (A), Seitenzahl (B) und Wand, Profil-ID <i>PG6 40x2</i>. Gewicht, Umfang, "
                "Trennschnitt und Hüllkreis rechnen exakt. Der STEP-Import erkennt sie (Innenkontur passend, "
                "Querschnitt auf 1 % geprüft), legt das Profil an und rechnet sie wie ein Kastenrohr; vorher blieben "
                "sie Sonderprofil ohne Profil und damit ohne Preis. Messwerte, Konturen und Schneidweg bleiben "
                "unverändert wie die STEP ([[vieleckprofile]]).",
                "Vieleckrohr (Sechskant, Achtkant) als Profilform mit Preis"],
    ["0.9.755", "<b>Ende an zwei Rohren (Y-/K-Knoten)</b> (Plan „Jede Kontur bearbeitbar“, Stufe 2 S2): im Dialog "
                "Gegenrohr lässt sich ein zweites Gegenrohr eintragen; das Ende wird an der inneren Hülle beider "
                "Rohre geschnitten und mit der echten Länge dieser Kante gerechnet (Prüfteil Eckknoten 137,9 mm wie "
                "die STEP), beide Gegenrohre erscheinen im 3D, Griffe im Bild ([[editor_griffe]]).",
                "Gegenrohr: Ende an zwei Rohren (Y-/K-Knoten)"],
    ["0.9.754", "<b>Ruhigere Vorgangslisten</b> (UI 3.0, Paket U5): In den Aufträgen und bei den Zukaufartikeln stehen "
                "nur noch die täglichen Knöpfe in der Leiste; seltene Schritte (Position ergänzen, Angebot lösen, "
                "Duplizieren, Archivieren, CSV, Normteilkatalog) liegen unter <i>Weitere Aktionen</i>, mit denselben "
                "Rechten und Sperren. Im Versand erscheint ab zwei markierten Aufträgen eine Leiste mit den "
                "Sammelaktionen Verladebereit, Versendet und Palettenscheine drucken. Berechnungen sind unverändert.",
                "Vorgangslisten: weniger Knöpfe, Sammelaktionen im Versand"],
    ["0.9.753", "<b>STEP-Prüfdialog: Regeln vom Fenster getrennt</b> (STEP-Import-Dialog modernisieren, Paket S1): "
                "Die Regeln des Prüfdialogs (Satz oder Einzelteile, Anzahl je Satz, Unterbaugruppe, Satz am Dateinamen, "
                "was beim Übernehmen in die Positionen geschrieben wird) stehen jetzt in einem eigenen Programmteil "
                "ohne Fenster und sind dadurch einzeln geprüft. Das Fenster sieht aus und arbeitet wie vorher; "
                "Erkennung, Positionen und Preise sind bitgleich. Vorbereitung für den neuen Prüfdialog.",
                "STEP-Prüfdialog: Regeln vom Fenster getrennt (sonst unverändert)"],
    ["0.9.752", "<b>Schweißnähte je Knoten im Rahmengenerator</b> (Algorithmus 4.0, Paket R6): <i>Fugen prüfen</i> "
                "nennt je Knoten die Nähte mit Länge der Außenkante und die Summe; ein Spalt an der Kante (z. B. "
                "gleich breite Kastenrohre über dem Kantenradius) steht dabei. Nur Anzeige, gegen OpenCascade geprüft "
                "(T-, X-, Y-Stoß, Sattel, Gehrung).",
     "Fugen prüfen zeigt Nahtlänge und Spalt je Knoten"],
    ["0.9.751", "<b>Griffe an Gegenrohr, Ausklinkung und Schrägschnitt zweiachsig</b> (Plan „Jede Kontur "
                "bearbeitbar“, Stufe 2 S2): im 3D und in der Abwicklung lassen sich Winkel zum Gegenrohr, "
                "Gegenrohr-Ø, Versatz und Drehung bzw. die Winkel über Höhe und Breite direkt an der Schnittlinie "
                "ziehen; die Kante folgt dem Mauszeiger, ein Zug ist ein Schritt für Rückgängig ([[editor_griffe]]).",
                "Enden: Gegenrohr und zweiachsiger Schrägschnitt im Bild bearbeiten"],
    ["0.9.750", "<b>Konturen an offenen Profilen im 3D ausgeschnitten</b>: An U-, C-, L-, T-Profil und I-/H-Träger "
                "war eine Bohrung oder Kontur im 3D (Editor, Viewer) nur als Linie auf der Fläche gezeichnet, die "
                "Wand blieb zu. Jetzt ist das Loch durch die Wand ausgeschnitten, mit Lochwand, wie beim Rohr. Liegt "
                "eine Kontur über einer anderen Wand (Flansch genau über dem Steg), bleibt sie wie bisher eine Linie. "
                "Im STEP-Export geht eine Bohrung im Flansch eines Trägers jetzt durch den ganzen Flansch (vorher nur so tief "
                "wie der Steg dick ist). Rechnung, Schnittlänge und Preise bleiben gleich ([[profile]]).",
                "Konturen an offenen Profilen im 3D ausgeschnitten"],
    ["0.9.749", "<b>Restwand prüfen</b> (Algorithmus 4.0, Paket R5): Die Prüfung <i>Kontur zu nah am Rand</i> nutzt am "
                "Rohr jetzt die Steg-Grenze der Maschine (unter 0,7 × Wand Warnung, bis 1,0 × Wand nur Hinweis) und "
                "prüft zusätzlich den Abstand zur freien Kante offener Profile (Schenkelspitzen von U-, C- und "
                "L-Profilen, Kanten des Flachstahls). Nur Hinweise, Preise unverändert.",
     "Restwand zur Profilkante, Randabstand mit Maschinengrenze"],
    ["0.9.748", "<b>Angebot übersichtlicher</b> (UI 3.0, Paket U4): Das Kopfband oben hat jetzt drei Spalten: links "
                "Nummer, Vorgang und Kunde, in der Mitte die Termine (Angebotsdatum, gültig bis, Lieferzeit, "
                "Bearbeiter, Ihre Anfrage; ein verschicktes Angebot wird gelb kurz vor und rot nach dem Ablauf), rechts "
                "Verkaufspreis und Marge. Unter der Positionsliste steht fest eine Summenzeile (Positionen, Teile, "
                "Gewicht, Verkaufspreis). Im Detailbereich klappt <i>Rechenweg</i> auf, wie sich der Preis je Teil aus "
                "den Kosten, Zuschlägen und Gewinn zusammensetzt. <i>Ausgaben → Alle Ausgaben im Überblick …</i> zeigt "
                "alle Ausgaben in einem Fenster mit Vorschau, was entsteht. Bei 1024 Pixel Breite zwingt das Angebot "
                "das Fenster nicht mehr breiter als den Bildschirm; dafür sind einige Felder in Fertigung, Lager, "
                "Qualität und Nachkalkulation schmaler beschriftet (ganzer Text im Tooltip). Berechnungen sind "
                "unverändert.",
                "Angebot: Termine im Kopf, Summenzeile, Rechenweg, Ausgaben im Überblick"],
    ["0.9.747", "<b>Genauigkeit im Angebot</b> (Algorithmus 4.0, Paket R4): neue Spalte <i>Genauigkeit</i> in der "
                "Positionsliste (Klasse A/B/C/E aus dem STEP-Import, E rot, ausblendbar), Hinweis im Angebots-Check, "
                "wenn eine Position Klasse E hat, und eine Zeile im internen Technischen Kalkulationsblatt. Preise "
                "unverändert.",
     "Spalte Genauigkeit, Hinweis bei Klasse E, Zeile im Kalkulationsblatt"],
    ["0.9.746", "<b>Deutlich weniger Paletten</b> (Frachtkosten-Optimierung, Pakete F2–F4): Lange Teile füllen die "
                "Breite neben kurzen auf (Überstand weiter nur an der 1.200er Seite), eine Lage trägt die nächste, "
                "sobald sie die Breite belegt (Lücken in der Länge erlaubt), und angefangene oberste Lagen mehrerer "
                "Paletten werden zusammengepackt. Beispiele aus dem Betrieb: 4 statt 1 und 12 statt 2 Europaletten "
                "werden jetzt 1 und 2. Der Packeditor zeigt die Untergrenze („2 Packstücke, mindestens 1 nötig“). "
                "Gespeicherte Frachtberechnungen bleiben, bis die Fracht neu berechnet wird ([[packkern]]).",
                "Fracht: deutlich weniger Paletten, Untergrenze im Packeditor"],
    ["0.9.745", "<b>Keine Gitterbox mehr für zu lange Teile</b> (Frachtkosten-Optimierung, Paket F1): Der Vergleich "
                "der Ladungsträger im Frachtrechner bietet Gitterbox, Karton und Palette mit Aufsetzrahmen nur noch "
                "an, wenn jedes Teil hineinpasst (Länge, Querschnitt, Gewicht). Bisher stand dort z. B. eine "
                "Gitterbox bis 1.200 mm für Teile mit 4.000 mm. Ist der eingestellte Standard zu klein, nennt der "
                "Hinweis „passt nicht in …, Sonderladung prüfen“ ([[fracht_rechner]]).",
                "Fracht: Gitterbox/Karton nur, wenn alle Teile hineinpassen"],
    ["0.9.744", "<b>Bohrungen am Rohr ohne Radius gerade</b>: Am Quadrat- und Rechteckrohr ohne Außenradius (z. B. "
                "Aluminium scharfkantig) liefen Bohrungen und Konturen neben der Wandmitte im 3D schräg durch die "
                "Wand, weil der Rand innen zur Mitte hin versetzt war (40 × 2, Bohrung 8 mm neben der Mitte: innen "
                "7,2 mm). Jetzt geht die Kontur senkrecht zur Wand hindurch; bei Radius bis zur Wanddicke ist die "
                "Bohrung außen auch wieder genau so groß wie gezeichnet. Rechnung, Schnittlänge und Preise bleiben "
                "gleich ([[profile]]).",
                "Bohrungen am scharfkantigen Rohr gerade durch die Wand"],
    ["0.9.743", "<b>Ruhigere Meldungen, klare Rückfragen</b> (UI 3.0, Paket U3): alle rund 200 Meldungsfenster laufen "
                "über drei gemeinsame Bausteine. Kurze Hinweise (z. B. „Keine Teile mit 3D-Modell“, „STL gespeichert“) "
                "erscheinen nur noch als Einblendung. Warnungen und Fehler bleiben als Fenster stehen, ihr Text lässt "
                "sich markieren und kopieren, und sie stehen danach unter <i>Meldungen</i> in der Statusleiste. 58 "
                "Rückfragen nennen die Aktion auf dem Knopf (<i>Löschen</i> / <i>Behalten</i>, <i>Übernehmen</i> / "
                "<i>Abbrechen</i>) statt Ja/Nein; bei Löschen, Entfernen, Verwerfen und Zurücksetzen ist <i>Behalten</i> "
                "vorgewählt. Eine gelöschte Anfrage lässt sich direkt mit <b>Rückgängig</b> in der Einblendung "
                "zurückholen. Berechnungen sind unverändert.",
                "Ruhigere Meldungen, Rückfragen mit klaren Knöpfen, Anfrage löschen rückgängig"],
    ["0.9.742", "<b>Griffe für alle Konturarten</b> (Plan „Jede Kontur bearbeitbar“, Stufe 2 Paket S1): auch "
                "Lochfeld (Ø, Teilung quer, Anzahl der Reihen), Senkung (Senk-Ø D), Ausschnitt mit Tiefe (Maße, "
                "Tiefe im 3D senkrecht in die Wand), Durchbruch (Gegenrohr-Ø, Tiefe längs, Winkel), V-Ausschnitt "
                "(Knickwinkel, Freistich) und Text-Gravur (Schrifthöhe) haben jetzt Griffe in der Abwicklung und im "
                "3D, Senkung und Text-Gravur auch im Blech-Editor; ein Zug ist ein Schritt für Rückgängig "
                "([[editor_griffe]]).",
                "Griffe auch für Lochfeld, Senkung, Ausschnitt, Durchbruch, V-Ausschnitt, Text-Gravur"],
    ["0.9.741", "<b>Einheitliche Farben, besser lesbar im Dunkelmodus</b> (UI 3.0, Paket U1): rund 400 einzeln "
                "festgelegte Farben in Hinweisen, Tabellen und Fenstern nutzen jetzt die gemeinsamen Farben des "
                "Programms (Rot für Fehler, Gelb für Warnungen, Grau für Nebentext, Blau für Akzente). Fast gleiche "
                "Farbtöne sind zusammengelegt; im Dunkelmodus erscheinen dadurch viele Hinweistexte, die bisher zu "
                "dunkel oder zu hell standen, in der passenden Dunkelfarbe. Im hellen Modus sieht alles aus wie "
                "vorher. Berechnungen sind unverändert.",
                "Einheitliche Farben, besser lesbar im Dunkelmodus"],
    ["0.9.740", "<b>Genauigkeitsklassen</b> (Algorithmus 3.0, Q0): Prüfdialog und Prüfprotokoll des STEP-Imports "
                "zeigen je Teil, wie genau Profil, Wandstärke, Länge, Schneidweg und Enden gerechnet sind: A analytisch "
                "exakt, B numerisch mit Toleranz (mit Grund, z. B. Ellipse an einer steilen Gehrung), C aus den "
                "STEP-Kanten, D nur Anzeige, E unsicher. Die Klasse wird mit der Position gespeichert; Messwerte und "
                "Preise bleiben gleich ([[geometriepruefung]]).",
                "Genauigkeit A–E je Teil im STEP-Prüfdialog"],
    ["0.9.739", "<b>Optimieren großer Angebote schneller</b> (Performance-Plan, Paket 1, gemessen mit der Rechenprobe "
                "aus dem Support-Paket): Die Kontrolle der ineinandergelegten Endkonturen prüft jetzt nur noch die "
                "Stellen, die überhaupt näher als der bisher kleinste Abstand liegen können. Das Ergebnis ist genau "
                "dasselbe, das Optimieren eines Angebots mit 2860 Teilen braucht aber etwa die Hälfte der Zeit "
                "(nachgerechnet 24 s statt 49 s). Der Zeitwächter nennt beim Gruppieren der Positionen die "
                "Teilschritte, und die Schritte des Programmstarts zählen ohne die Wartezeit an der Anmeldung "
                "([[zeitwaechter]]).",
                "Optimieren großer Angebote etwa doppelt so schnell, Ergebnis gleich"],
    ["0.9.738", "<b>Wandstärke an Rechteck- und Quadratrohren</b> (Supportpaket 16.12.2026): Sind die Ecken innen "
                "enger gerundet als außen (z. B. Außenradius 20, Innenradius 8), lag der kleinste Abstand Außen–Innen "
                "in der Ecke; ein RE 150x100x8 wurde so als RE 150x100x6,3 gemessen und bekam ein neues Profil mit "
                "ganzer Stange. Jetzt gilt die Wand an den geraden Seiten, wenn dort alle Messstellen übereinstimmen; "
                "der Eckabstand steht als Hinweis dabei. Wirklich ungleiche Wände und dünne Stellen an einer Seite bleiben "
                "„unsicher“ ([[step_messung]]). Beim Wechsel von Dichte, Schrift oder Farbschema zeigt das Programm "
                "jetzt die Sanduhr, solange es die offenen Fenster neu gestaltet (mit großen Angeboten bis 11 s).",
                "STEP: Wandstärke von Kastenrohren mit engen Innenecken richtig; Sanduhr beim Ansichtswechsel"],
    ["0.9.737", "<b>Griffe im Blech-Editor</b> (Plan „Jede Kontur bearbeitbar“, P5): die gewählte Innenkontur hat "
                "in der Abwicklung und am gefalteten Blech im 3D dieselben Griffe wie am Rohr (Maße, Drehung, "
                "Eckpunkte eines Polygons ziehen, einfügen und löschen; ein Zug ist ein Schritt für Rückgängig). "
                "Behoben: bei einem Polygon-Zuschnitt, der nicht bei 0/0 beginnt, lagen die Innenkonturen im 3D und "
                "im STEP-Export um diese Ecke versetzt (oder fehlten); die Rechnung war nicht betroffen "
                "([[editor_griffe]]).",
                "Blech: Konturen direkt im Bild bearbeiten, Lage im 3D/STEP korrigiert"],
    ["0.9.736", "<b>Enden im Bild bearbeiten</b> (Plan „Jede Kontur bearbeitbar“, P3): Gehrung und jede Endkontur "
                "(V, U, S, Bogen, Schräg, Stufen, Freiform) haben Griffe auf der Schnittlinie, in der Abwicklung und "
                "im 3D: Tiefe, Breite, Versatz, Radius, Stufen und Punkte direkt ziehen, Punkte einfügen und löschen. "
                "Neu im Rechtsklick-Menü eines Endes: <b>In Freiform-Ende umwandeln</b> macht ein komplexes STEP-Ende "
                "Punkt für Punkt bearbeitbar (höchstens 0,01 mm Abweichung). In der Abwicklung von T-Profil und "
                "I-Träger springt die Schnittlinie am Übergang Flansch – Steg jetzt als Stufe statt als schräge Linie "
                "([[editor_griffe]]).",
                "Enden direkt im Bild bearbeiten, komplexe Enden als Freiform"],
    ["0.9.735", "<b>Eingezogene und abgeflachte Rohrenden</b> (Plan „Jede Rohrgeometrie“, G5): Ein umgeformtes Ende "
                "galt bisher als Kopfplatte, das Rohr war um die Umformung zu kurz. Jetzt misst der STEP-Import das "
                "Rohr in voller Länge (gerades Rohr vor dem Umformen), zeigt die Umformung in 3D und meldet „Ende B "
                "eingezogen …: Umformen als Zusatzarbeit prüfen“ ([[step]]).",
                "Eingezogene/abgeflachte Enden: Rohr volle Länge, Umformung als Zusatzarbeit gemeldet."],
    ["0.9.734", "<b>Punkte im Bild bearbeiten</b> (Plan „Jede Kontur bearbeitbar“, Patrick 15.12.2026): Eckpunkte "
                "von Polygon und Sonderkontur lassen sich im 3D-Modell und in der Abwicklung direkt ziehen, per "
                "Doppelklick auf eine Kante einfügen und per Rechtsklick löschen; beim Ziehen steht das STEP-Original "
                "grau darunter und die Abweichung in mm am Mauszeiger. Neu im Rechtsklick-Menü: <b>In freie Kontur "
                "umwandeln</b> macht aus Bohrung, Langloch oder Rechteck ein Polygon mit gleicher Form "
                "([[editor_griffe]]).",
                "Eckpunkte direkt im Bild, freie Kontur"],
    ["0.9.733", "<b>„Bohrung“ nur für echte Löcher</b> (Plan „Jede Rohrgeometrie“, G4): Eine Zylinderfläche, deren "
                "Achse fast in der Wand liegt oder deren Rand viel länger ist als der Kreis (z. B. eine Bohrung genau "
                "in der Seitenwand eines Profils), hieß bisher Bohrung Ø8 mit 88 mm Schnitt. Jetzt ist sie eine "
                "Sonderkontur mit Hinweis „keine Bohrung, Kontur wie in der STEP“. Schnittlänge unverändert ([[step]]).",
                "Zylinderflächen ohne Loch heißen Sonderkontur statt Bohrung."],
    ["0.9.732", "<b>Rundrohr mit Sicke bleibt Rohr</b> (Plan „Jede Rohrgeometrie“, G4): Ein Rundrohr mit "
                "umlaufendem Wulst oder Einzug (Sicke) war bisher ein Drehteil. Jetzt misst der STEP-Import es als "
                "Rundrohr in voller Länge mit geraden Enden, zeigt die Sicke in 3D und meldet „Sicke … nicht gelasert, "
                "Umformen als Zusatzarbeit prüfen“. Die Sicke wird nie als Anbauteil mit Gravur abgetrennt ([[step]]).",
                "Rundrohr mit Sicke wird als Rohr erkannt, Sicke als Zusatzarbeit gemeldet."],
    ["0.9.731", "<b>Schweißfase an Bohrungen benannt</b> (Plan „Jede Rohrgeometrie“, G4): Geht eine Senkung als Kegel "
                "durch die ganze Wand (Schweißfase an einer Innenkontur), nennt der STEP-Import sie so: „Kegel durch "
                "die ganze Wand (Schweißfase): Laser schneidet die Bohrung innen, die Fase ist Nacharbeit“. "
                "Geschnitten und gerechnet wird wie bisher ([[step]]).",
                "Schweißfase an Bohrungen im Import benannt, Rechnung unverändert."],
    ["0.9.730", "<b>Rohrende an zwei Rohren</b> (Plan „Jede Rohrgeometrie“, G2): Sitzt ein Rohrende auf zwei runden "
                "Gegenrohren zugleich (Y- oder K-Knoten, z. B. Eckknoten an zwei Gurten), erkennt der STEP-Import beide "
                "Gegenrohre und meldet „Ende an zwei Rohren (Y-/K-Knoten), Schnitt wie in der STEP“. Schnittlänge und "
                "Preis bleiben wie gemessen; das Teil kommt zum Prüfen ([[step]]).",
                "Rohrende an zwei Rohren (Y-/K-Knoten) erkannt und gemeldet."],
    ["0.9.729", "<b>Aufgebohrte Rohrenden</b> (Plan „Jede Rohrgeometrie“, G2): Ist ein Rundrohr am Ende innen "
                "aufgebohrt, erkennt der STEP-Import das Ende als geraden Schnitt statt „komplex“ und meldet „innen "
                "aufgebohrt, die Bohrung wird nicht gelasert“. Schnittlänge und Preis bleiben gleich "
                "([[step]]).",
                "Aufgebohrte Rohrenden: gerader Schnitt mit Hinweis statt „komplex“."],
    ["0.9.728", "<b>Griffe für Maße und Drehung</b> (Plan „Jede Kontur bearbeitbar“, Patrick 15.12.2026): Die "
                "gewählte Kontur hat im 3D-Modell und im Fenster Abwicklung dieselben Griffe: Quadrate je Maß "
                "(Ø, Länge, Breite, Höhe, Eckradius), ein Kreis zum Drehen und eine Raute für den Abstand im "
                "Muster. Ziehen ändert das Maß live mit Fangen 0,5 mm, Doppelklick öffnet ein Eingabefeld. "
                "Außerdem liegt eine gedrehte Kontur in Abwicklung und Loch nicht mehr gespiegelt, sondern genau "
                "wie im 3D und in der STEP ([[editor_griffe]]).",
                "Konturen an Griffen ändern und drehen"],
    ["0.9.727", "<b>Konturlinien im 3D genau wie die STEP</b> (Geometrie-Katalog, Paket G1): Jede Konturlinie im 3D "
                "liegt jetzt höchstens 0,02 mm neben der Kante der STEP-Datei. Vorher wurde sie aus den Rechenpunkten "
                "des Netzes gezeichnet und lag bei großen Teilen und langen Ellipsen bis 0,16 mm daneben (129 von 247 "
                "Prüfteilen über 0,02 mm). Wo die Rechenpunkte zu grob sind, zeichnet die Ansicht eine feinere Linie; "
                "der Kantendatensatz zeigt beide Abweichungen. Messwerte, Schneidfolge, Abwicklung und Preise bleiben "
                "unverändert (alle Prüf-STEPs gleich) ([[step_viewer]])",
     "Konturlinien im 3D höchstens 0,02 mm neben der STEP-Kante"],
    ["0.9.726", "<b>Schneidfolge in der Abwicklung</b> (Plan „Jede Kontur bearbeitbar“, Patrick 15.12.2026): Im "
                "Fenster Abwicklung zeigt das Häkchen <b>Schneidfolge</b> dieselben Schritte wie die Schneidvorschau "
                "im 3D, mit Nummer, Einstich, Mikrostegen, Abfallschnitten und Leerweg; ◀ ▶ gehen Schritt für "
                "Schritt in 2D und 3D gleichzeitig. Nur Anzeige, Reihenfolge und Zeiten unverändert "
                "([[schneidvorschau]]).",
                "Schneidfolge auch in der Abwicklung"],
    ["0.9.725", "<b>Abwicklung wie die STEP</b> (Prüfung 2D-Schnittweg, Patrick 15.12.2026): Skizze und Abwicklung "
                "nutzen den gemessenen Eckradius der STEP wie das 3D (vorher Normradius: Enden bis 6 % und Konturen "
                "bis 3 mm am Umfang daneben). Kastenrohr mit Radius unter der Wanddicke: Konturen auf der ebenen Wand "
                "in 2D und 3D nicht mehr zu breit gezeichnet. Offene Profile (U, L, T, I) mit schräger oder gestufter "
                "Endkontur: der Schneidweg zählt die Strecke am freien Schenkelrand nicht mehr mit (bis 15 mm je "
                "Ende weniger). Ausklinkung mit zu kleinem Gegenrohr wird wie gerechnet gerade gezeichnet "
                "([[abwicklung_exakt]]).",
                "Abwicklung wie die STEP (Eckradius), offene Profile mit Endkontur genauer"],
    ["0.9.724", "<b>Langsame Stellen genauer messen</b> (Performance-Plan, Paket 0): Der Zeitwächter schreibt jetzt "
                "auch Rechnungen im Hintergrund mit ihren Schritten ins tempo.log (Optimieren großer Angebote je "
                "Profil, Staffelpreise) und zerlegt den Programmstart in Schritte ([[zeitwaechter]]). Das "
                "Support-Paket legt beim Haken <i>Offenes Angebot beilegen</i> eine <b>Rechenprobe</b> bei: das "
                "Angebot mit den nötigen Stammdaten, Kundenname ersetzt, damit sich langsame Angebote beim Entwickler "
                "genau nachrechnen lassen ([[support_paket]]). Rechenergebnisse unverändert.",
                "Zeitwächter misst Hintergrund und Programmstart, Rechenprobe im Support-Paket"],
    ["0.9.723", "<b>Weniger Speicher, keine doppelten Sicherungen</b> (Datenhaltung, Phase B, Vorgabe Patrick): Eine "
                "Sicherung besteht nur noch aus der geprüften Datendatei (<i>.db</i>); das zusätzliche "
                "PostgreSQL-Abbild <i>.pgdump</i> entfällt, alte Abbilder neben einer geprüften Datendatei entfernt "
                "das Programm. Der zweite Sicherungsordner und der Sicherungsordner im gemeinsamen Ordner werden nur "
                "noch beschrieben, wenn sie auf einer anderen Platte liegen als die Daten. Nach 30 Tagen fallen nur "
                "Kopien und Zwischenstände weg: ältere Fassungen der Angebotsakte (außer denen an den Kunden), alte "
                "Schnittschemata, ältere Fassungen im Austausch, ersetzte Stände im Dokumentenspiegel und lange "
                "unbenutzte Angebotsdateien im Angebots-Cache – jeweils nur, wenn das Original noch da ist. Angebote, "
                "aktuelle und versendete Dokumente und die PPEASE-Ablage bleiben. Neu unter <i>Speicher und "
                "Sicherungen …</i>: <i>Doppelte Dateien zusammenlegen …</i> legt gleiche Kundendateien auf derselben "
                "Platte als Verweis auf das Original ab, mit Vorschau vor dem Zusammenlegen ([[datensicherung]])",
     "Sicherung nur ein Format, zweite Kopie nur auf anderer Platte, Zwischenstände nach 30 Tagen weg"],
    ["0.9.722", "<b>Neu: Speicher und Sicherungen auf einen Blick</b> (Datenhaltung, Phase C): Im Hauptadmin-Menü zeigt "
                "<i>Speicher und Sicherungen …</i>, wo der Platz belegt ist – je Bereich (Datenbank, Sicherungen, "
                "Spiegel, Ablage, Anfrage-Akten, Cache, Protokolle), je Angebot und je Sicherung, dazu mehrfach "
                "gespeicherte Dateien. Das Fenster ist nur lesend und löscht nichts; <i>Bericht speichern …</i> legt "
                "den Bericht (auf Wunsch anonym) in einen Ordner. Hinweise erscheinen, wenn der zweite "
                "Sicherungsordner auf demselben Laufwerk liegt oder die Platte fast voll ist. Das Server-Protokoll "
                "<i>pg_server.log</i> wächst nicht mehr ohne Grenze (beim Start ab 10 MB eine neue Datei), und der "
                "Angebots-Cache wird nach dem Aufräumen wirklich kleiner. Angebote, Sicherungen und Berechnungen "
                "bleiben unverändert ([[datensicherung]])",
     "Speicherübersicht im Hauptadmin, Server-Protokoll begrenzt, Cache schrumpft nach dem Aufräumen"],
    ["0.9.721", "<b>Langes Rohr mit aufgebohrten Enden bleibt Rohr</b> (Supportpaket 14.12.): ein langes Rundrohr, "
                "dessen Bohrung durchgeht und das nur an den Enden kurz innen aufgebohrt ist (z. B. Ø25 × 4, 1790 mm, "
                "Enden innen Ø18,63 × 25,4 mm), wurde als Drehteil „2 Innendurchmesser“ erkannt und musste von Hand "
                "auf Rundrohr gestellt werden. Es wird jetzt gleich als Rundrohr gemessen; die Aufbohrung bitte als "
                "Zusatzarbeit erfassen. Kurze Rohre und Rohre mit Absatz in der Mitte bleiben Drehteile",
     "Langes Rohr mit innen aufgebohrten Enden wird Rundrohr statt Drehteil"],
    ["0.9.720", "<b>Oberfläche geprüft: passt auf kleine Bildschirme, gibt Speicher frei</b> (UI-Funktionsprüfung): "
                "Produktion, Aufträge, Zukaufartikel, Material und die Stammdaten-Tabellen passen jetzt auch bei 1024 "
                "Pixel Breite; Knopfzeilen brechen in eine zweite Zeile um, statt rechts abgeschnitten zu werden. Der "
                "Rahmen- und Gestellgenerator, die PPEASE-Ablage und der Normteilkatalog passen auf einen 1366 × 768-"
                "Bildschirm, die Knöpfe unten bleiben sichtbar. Gekürzte Spaltenköpfe und Hinweistexte in mehreren "
                "Fenstern sind ganz lesbar. Der Rahmen- und Gestellgenerator bleibt nach dem Schließen nicht mehr im "
                "Speicher. Ab 1280 Pixel Breite sieht alles aus wie vorher; Berechnungen sind unverändert",
     "Oberfläche passt auf 1024 px und Laptop-Bildschirme, Rahmengenerator gibt Speicher frei"],
    ["0.9.719", "<b>Nachkalkulation: Soll/Ist klarer</b> (UI 2.0, Phasen C und D): Der Vergleich zeigt bei jeder "
                "Kostenart, woher das Ist kommt (Rückmeldung, von Hand oder wie kalkuliert). Nicht erfasste Werte "
                "stehen grau und kursiv, Summenzeilen fett. Abweichungen haben ▲/▼ und sind grün oder rot. Ein "
                "Doppelklick öffnet den passenden Unterreiter, und darüber stehen die größten Abweichungen. Eingaben "
                "sind in Karten gruppiert, eine ungültige Eingabe wird rot am Feld markiert, und die Teile-Tabelle "
                "zeigt Soll vor Ist. Bei Schweißbaugruppen erscheinen die Details erst mit dem Haken. Die Zahlen "
                "bleiben unverändert",
     "Nachkalkulation: Quelle, Richtung und Farbe im Vergleich, Karten, Fehler am Feld"],
    ["0.9.718", "<b>Kalkulations-PDF kürzer bei vielen Positionen</b>: die <i>Bearbeitungen je Teil</i> stehen bei "
                "langen Listen auf Seiten mit zwei Spalten, das Stangenbild ab seiner zweiten Seite mit zwei Stangen "
                "nebeneinander (kleinere Beschriftung, Position und Länge bleiben lesbar). 200 Positionen: 83 statt "
                "121 Seiten, 50 Positionen: 27 statt 35; Inhalt und Rechnung unverändert, keine zusätzliche "
                "Berechnung [[ausgabe]].",
     "Kalkulations-PDF: lange Listen zweispaltig, ein Drittel weniger Seiten"],
    ["0.9.717", "<b>Menü nach Aufgaben und ruhigere Startseite</b> (UI-Masterplan, Paket P3): Im Knopf <i>☰ Menü</i> ist "
                "das lange Menü Datei jetzt nach Aufgaben geteilt: <i>Datei</i> (neues Angebot, STEP-Viewer, neue "
                "Fassung, Export/Import, Ordner, Beenden), <i>Zusammenarbeit</i> (Benutzer, Abgleich, gemeinsamer "
                "Ordner, Server), <i>Daten und Sicherung</i> (Sicherung, Datenbank, Archiv), <i>Analyse</i> "
                "(Schnellpreis, Auswertungen, Prüfungen, Berichte) und <i>KI</i>. Tastenkürzel und die Suche (Strg+K) "
                "bleiben gleich; Hinweise im Programm nennen den neuen Ort. Startseite: Karte <i>Heute zu tun</i> mit "
                "den Vorgängen als Knöpfe mit Zahl (Klick zeigt die Angebotsliste mit Filter), die Liste der zuletzt "
                "bearbeiteten Angebote ohne Zeilennummern und Gitter, die Datensicherung als kurze Statuszeile (Pfad "
                "im Tooltip). Angebotsliste: die häufigen Vorgänge als Knöpfe mit Zahl über der Liste, ab 1.500 px rechts "
                "ein Detailbereich mit Vorgang, Preis, Terminen und Öffnen (Paket P5). Aufträge, Produktion und Versand "
                "filtern mit Statusknöpfen mit Anzahl statt Reiterzeile bzw. Auswahlliste; Rahmenaufträge mit den "
                "Knöpfen über der Liste. Der Text von Meldungen lässt sich mit der Maus markieren und kopieren. Im Angebot sind die rund 40 Einträge unter "
                "<i>Ausgaben</i> in fünf Gruppen geordnet (Versenden und Abschluss, Dokumente und Export, Material und Einkauf, "
                "Prüfen und Vergleichen, Positionen und Fertigung). Über der Positionsliste ist eine Leiste weniger: die "
                "Schnellzeile steht neben den Spalten-Ansichten, die offenen Punkte in der Knopfleiste. Auf breiten Bildschirmen steht der Detailbereich der Position als "
                "Spalte rechts neben der Liste. Die Unterreiter von Kalkulation und Schnittplan sind Knopfgruppen, die "
                "Spaltenköpfe im Schnittplan stehen ganz da.",
     "Menü nach Aufgaben geteilt, Startseite „Heute zu tun“, Angebotsliste mit Statusknöpfen und Detailbereich"],
    ["0.9.716", "<b>Weniger unnötige Berechnungen</b>: Das Programm rechnet nichts mehr neu, was es mit denselben "
                "Eingaben schon gerechnet hat. Schnittzeiten, Maschinenvergleich und Kalkulation hängen nur noch an "
                "den Feldern, die sie wirklich lesen (Staffelpreise, Versand, PDF-Stand oder Aufschlag lösen keine "
                "neue Schnittzeit aus), dieselbe Rechnung läuft nie zweimal gleichzeitig (Hintergrund und PDF), das "
                "Kalkulations-PDF nimmt die schon gerechneten Schnittzeiten, und Positionswerte werden über die "
                "Staffelstufen wiederverwendet. Beispiel 200 Positionen: Zelle ändern 10,0 s → 3,8 s, Staffelpreise "
                "7,3 s → 1,6 s. Alle Ergebnisse bleiben auf die letzte Stelle gleich. Diagnose: neuer Abschnitt "
                "„Rechnungen je Bedienschritt“ ([[diagnose]]).",
     "Weniger unnötige Berechnungen (Zelle ändern bei 200 Positionen 10 s → 3,8 s), Ergebnisse gleich; Diagnose je "
     "Bedienschritt."],
    ["0.9.715", "<b>Bediener und Helfer</b>: Jede Maschine hat eine Besetzung (Standard 1 Bediener, 0 Helfer); der "
                "ermittelte Stundensatz zählt jede Person mit Lohn × Betreuung, neu mit Helferlohn. Arbeitsschritte "
                "können mehrere Personen und Helfer haben: die Zeit bleibt die verstrichene Zeit, die Kosten zählen "
                "jede Person mit ihrem Satz, die Zeiten zeigen die Personenzeit. Der Angebots-Check weist auf "
                "mögliche Doppelzählung des Bedieners hin. <b>Mannloser Betrieb</b>: neue Betriebsart je Maschine; mit „mannlos "
                "freigegeben“ laufen nur Schneiden, Einstechen, Ecken und Verfahren mannlos (Nebenzeit und Anlaufzeit "
                "bleiben beim Bediener), der Satz ist der Maschinensatz ohne Personalanteil, mit Grenze je Lauf und "
                "der Freigabe des Betriebs. <b>Materialvorbereitung</b>: neue Spalte Verpackung / Schutz im "
                "Materialstamm und Tabelle Materialvorbereitung (z. B. K240 Schutzfolie abziehen, Aluminium aus "
                "Papier auspacken), Zeit je Bund und je Stange, nie je Teil. Ohne neue Angaben rechnet jedes Angebot "
                "wie bisher. <b>Anzeige</b>: Seite Zeiten und Kalkulations-PDF zeigen davon mannlos, Besetzung, "
                "Personenzeit und Materialvorbereitung. <b>Auslastung 3.18.0</b>: mannlose Minuten aus der "
                "Auftragsdatei, ein Bediener betreut eine zweite Maschine mit, wenn es in die Schicht passt, sonst "
                "Warnung [[stundensatz_ermitteln]] [[zeiten]] [[neuteil_mannlos]] [[materialvorbereitung]].",
     "Besetzung je Maschine (Bediener/Helfer), Personen und Helfer je Arbeitsschritt, mannloser Betrieb mit "
     "Freigabe je Maschine, Materialvorbereitung je Bund und Stange, Auslastung 3.18.0 mit mannlosem Betrieb."],
    ["0.9.714", "<b>Eigenes Symbol für jede Funktion</b> (Icon-Design): Menüs, Kontextmenüs (rechte Maustaste), "
                "Knöpfe, Seitenleiste, <i>Meine Werkzeugleiste</i> und das Menüband des 3D-Editors zeigen jetzt zu jeder "
                "Funktion ein passendes Linien-Symbol; dieselbe Funktion sieht überall gleich aus. Vorher hatten die "
                "meisten Menüpunkte keins und z. B. neun verschiedene Ausgaben dasselbe PDF-Symbol; jetzt haben Angebot, "
                "Kalkulation, Werkstattpapiere, Etiketten, Prüfplan je ein eigenes. 135 neue, selbst gezeichnete "
                "Symbole, Farbe folgt Hell/Dunkel sofort. Zeichen wie ▶ ✓ ⚠ an Knöpfen wurden zu Symbolen, der Text "
                "bleibt. Keine Rechnung geändert [[ueberblick]]",
     "Eigenes Symbol für jede Funktion in Menüs, Knöpfen und Editor"],
    ["0.9.713", "<b>Angebots- und Kalkulations-PDF geprüft und verschlankt</b>. <b>Angebots-PDF verschickt nicht "
                "mehr</b>: es bleibt beim Entwurf, eine Hinweisleiste bietet <i>Als verschickt markieren</i> (Post, "
                "ERP); verschickt ist das Angebot außerdem nach bestätigter E-Mail und nach Fertigstellen, ältere "
                "Angaben bleiben [[angebote]]. <b>Angebots-PDF</b>: keine halb leere erste Seite mehr, Folgeseiten "
                "mit „Angebot … · Fortsetzung“, Frachthinweis auch bei manueller Fracht, englisch ohne halb "
                "übersetzte Kundentexte, Bezeichnung „Muster“ sichtbar, Firma und Betreff in den Dateieigenschaften. "
                "<b>Schutzprüfung</b> für alle Kunden-PDFs (Angebot, AB, Staffel-Einzelangebot, Angebotsakte): "
                "interne Begriffe deutsch und englisch und interne Beträge (Selbst-, Herstell-, Einkaufskosten) "
                "werden mit Seite und Umfeld gezeigt; speichern nur mit Begründung. <b>Kalkulations-PDF</b>: jede "
                "Seite „INTERN · NICHT AN KUNDEN“, Kalkulationsstand, Hinweise nach Dringlichkeit mit Position und "
                "nächstem Schritt, keine Wiederholungen, Einzelnachweise als Anhang; Rechenweg des Stundensatzes mit "
                "dem Stand des Angebots. <b>Angebotsakte</b>: Kundenteil wie das Angebot, Technikseite ohne interne "
                "Einzelteile und Platzhalter, Firmenfuß vollständig [[ausgabe]]. Preise und Kalkulation unverändert.",
     "Angebots-PDF setzt nicht mehr Verschickt; Schutzprüfung aller Kunden-PDFs; Kalkulations-PDF INTERN mit "
     "Stand und Hinweisen; Akte-Kundenteil wie das Angebot."],
    ["0.9.712", "<b>Nachkalkulation übersichtlicher</b> (UI 2.0, Phase B): Oben stehen jetzt der Status "
                "(Soll aktuell, Soll veraltet oder noch nicht optimiert) und wie viele Kostenarten erfasst sind. "
                "Rückmeldung, Rest wie geplant und <i>Weitere Aktionen</i> (PDF, Auswertung, Löschen) liegen im Kopf. "
                "Die Eingaben sind auf die Unterreiter Übersicht, Material, Fertigung, Zusatzkosten und "
                "Schweißbaugruppen verteilt. Ein veraltetes Soll wird rot gemeldet. Die Zahlen bleiben unverändert",
     "Nachkalkulation: Status im Kopf, Unterreiter, Weitere Aktionen"],
    ["0.9.711", "<b>Nesting: Wenden auch bei vielen kurzen Teilen, mehr Kennzahlen im Vergleich</b> (Algorithmus "
                "2.0, Paket 4): Lagen über 40 Teile auf einer Stange, prüfte das Wenden nur vier Grundvarianten. "
                "Teile mit komplexem Ende (Sattel, 3D, Ausklinkung) blieben so oft mit diesem Ende hinten liegen, "
                "obwohl Wenden es zum Anschnitt gemacht hätte. Jetzt bekommen diese Teile auch dort den "
                "Einzelvergleich auf ihrer Stange; die Zahl der Stangen ändert sich dadurch nicht. Der Nesting-Arbeitsplatz zeigt "
                "je Strategie <i>Gewendet</i> und <i>Komplexes Ende hinten</i> [[nesting_wenden]]",
     "Nesting: Wenden auch bei über 40 Teilen je Stange, neue Spalten Gewendet und Komplexes Ende hinten"],
    ["0.9.710", "<b>STEP-Import: gleiche Prüfung auf jedem PC</b> (Algorithmus 2.0, Paket 6): Die Kurvenprüfung "
                "(3D-Kante gegen Flächenkurve) brach nach 2 Sekunden ab, die Erreichbarkeit der Nähte nach 20 bzw. "
                "60 Sekunden. Auf einem langsamen oder ausgelasteten PC konnte dieselbe STEP so weniger geprüft "
                "werden. Jetzt zählen die Grenzen Rechenschritte statt Sekunden; alle Prüfdateien laufen wie "
                "bisher vollständig, die Ergebnisse sind unverändert [[baugruppe_erreichbar]]",
     "STEP-Import: Prüfgrenzen in Rechenschritten statt Sekunden"],
    ["0.9.709", "<b>Fertigungsprüfung: Abstand zum schrägen Ende genau</b> (Algorithmus 2.0, Paket 2): „Kontur zu "
                "nah am Rand“ maß bei Gehrung, Sattel, Gegenrohr und Endkontur den Abstand zur Spitze des Endes. Eine "
                "Bohrung auf der kurzen Seite einer 45°-Gehrung, die 2 mm neben dem Schnitt liegt oder sogar im "
                "Abfall, blieb so unbemerkt. Jetzt zählt die echte Schnittlinie an der Stelle der Kontur; gerade "
                "Enden wie bisher [[pruefregeln]]",
     "Fertigungsprüfung: Abstand zum schrägen Ende an der echten Schnittlinie"],
    ["0.9.708", "<b>Rahmengenerator einfach bedienen, eigene Vorlagen, löst Rahmen-Assistent und Rohrzug ab</b> "
                "(Rahmengenerator 2.0): Ohne Koordinaten bauen: <i>Rohr anhängen …</i> setzt das nächste Rohr an die "
                "gewählte Ecke mit Richtung (rechts, links, hoch, runter, nach hinten, nach vorne, auch schräg) und Länge "
                "(außen, Mitte zu Mitte oder ab Rohrkante); Rechtsklick → <i>Punkt auf dem Rohr setzen (Abstand) …</i>; "
                "die blaue Zeile <b>Nächster Schritt</b> sagt, was zu tun ist. Vorlagen erscheinen als Bilder mit "
                "Maßen, jedes Maß hat eine Bedeutung. <i>Als Vorlage speichern …</i> legt eigene Vorlagen an (auf allen "
                "PCs). Neu: Vorlage <b>Quader</b> (gleiche Rohre wie beim Rahmen-Assistenten), Schalter <b>Hochkant</b> "
                "und <b>Knickrahmen</b>. Rahmen-Assistent und Rohrzug aus Punkten stehen deshalb nicht mehr unter Neue "
                "Position; ihre Sätze bleiben über „Konstruktion bearbeiten …“ änderbar [[rahmengenerator_3d]].",
     "Rahmengenerator: Rohr anhängen, eigene Vorlagen, Quader/Hochkant/Knickrahmen; ersetzt Rahmen-Assistent"],
    ["0.9.707", "<b>STEP-Import: Fertigbarkeit auch an offenen Profilen</b> (Algorithmus 2.0, Paket 1): Bohrungen "
                "und Ausschnitte in U-, L-, T-Profilen, Trägern und Flachstahl hatten in der Messung keine Lage am "
                "Umfang; Steg und Abstand zum Ende blieben ungeprüft und das Teil stand gelb mit „nicht vollständig "
                "prüfbar“. Jetzt bekommen sie für die Prüfung einen Umriss an derselben Stelle der Abwicklung wie "
                "im Schneidweg-Rechner und werden wie bei Rohren geprüft. Die Konturen selbst bleiben wie in der "
                "STEP [[fertigbarkeit]]",
     "STEP-Import: Fertigbarkeit auch an offenen Profilen geprüft"],
    ["0.9.706", "<b>Maschine je Position repariert</b> (Fehleranalyse MACH-006): Positionsliste und Angebots-Check "
                "prüften jede Position mit der Maschine des Angebotskopfs. Ein großes Rohr auf der T11 in einem "
                "Angebot mit der LT7 im Kopf stand deshalb auf FEHLER „Metergewicht“ und blockierte das Angebot, "
                "obwohl Optimierung und Kalkulation es richtig auf der T11 einplanten. Jetzt kommen Status, "
                "Schneidzeit, Nutzlänge und Konturklassen von der Maschine der Position. Die Spalte heißt "
                "<b>Maschine</b>, zeigt grau die Kopf-Maschine und fett eine abweichende; gewählt wird nur aus den "
                "Stammdaten. Die Kalkulation zeigt die Maschine je Zeile und die Laserstunden je Maschine "
                "[[maschine_position]].",
     "Maschine je Position: Liste und Angebots-Check mit der Maschine der Position, Spalte Maschine."],
    ["0.9.705", "<b>Oberfläche: Prüfwerkzeuge und Bausteine für die Modernisierung</b> (UI-Masterplan, Pakete P1 und P2): Jedes Fenster des "
                "Programms steht in einem Register mit seinem Umbaupaket, damit beim Umbau keines vergessen wird. "
                "Kleine Korrekturen: Die Knöpfe unter den Arbeitsgängen (Aufträge → Arbeitsvorbereitung) brechen im "
                "kleinen Fenster in eine zweite Zeile um statt abgeschnitten zu werden; das Suchfeld im Austausch "
                "zeigt „Suchen …“ (Erklärung im Tooltip). Neue einheitliche Bausteine (Detailbereich rechts, Statusfilter, "
                "Ergebniskarte, Aufklappbereich) für die nächsten Umbauschritte, noch ohne sichtbare Änderung.",
     "Oberfläche: Fensterregister und neue Bausteine, kleine Layoutkorrekturen"],
    ["0.9.704", "<b>Angebotsspalten je Arbeitsplatz</b>: In der Positionsliste lassen sich die Spalten jetzt am Kopf "
                "an eine andere Stelle ziehen, per Rechtsklick auf den Spaltenkopf jede Spalte ein- oder ausblenden "
                "(STEP-Werte und berechnete Werte als Untermenü) und in der Breite ändern. Reihenfolge, Sichtbarkeit "
                "und Breiten merkt sich das Programm für alle Angebote, nur an diesem Arbeitsplatz: Kollegen mit "
                "derselben Datenbank behalten ihre eigene Ansicht. Ein-/Ausblenden ist dieselbe Wahl wie unter "
                "<i>Weitere Spalten</i> und geht vor der Automatik. <i>Standardansicht wiederherstellen</i> stellt "
                "alles zurück, <i>Spaltenreihenfolge</i> bzw. <i>Spaltenbreiten zurücksetzen</i> nur das eine. "
                "Kalkulation, Schnittplan, Zukauf und Staffeln merken ihre Spalten jetzt je Tabelle getrennt; eine "
                "leere Spalte, die du dort einblendest, bleibt sichtbar. PDF, "
                "Exporte und Angebotsdaten bleiben unverändert [[spalten_waehlen]]",
     "Positionsliste: Spalten verschieben, ein-/ausblenden, Breite – je Arbeitsplatz gemerkt"],
    ["0.9.703", "<b>Rahmen- und Gestellgenerator (3D)</b> (Rahmengenerator 2.0, Phasen 2-5): Neue Position → "
                "<i>Rahmen- und Gestellgenerator (3D)</i> baut Rahmen und Gestelle ohne CAD aus Knoten und Rohren, in "
                "jeder Ebene und unter jedem Winkel: Vorlagen (Rechteck, Trapez, Untergestell, A-Gestell, Portal, "
                "räumliches Gestell, Kastengestell, Triangel, Beispiel PX5 mit Überständen, Rohrstutzen und Bohrungen), "
                "Tabelle oder direkt in 3D ziehen. Gehrung, T-, Kreuz- und Sattelstoß werden gerechnet und an den "
                "echten 3D-Rohren geprüft (Ampel rot/gelb/grün, Fugenprüfung), gespiegelte Ausführung als zweiter Satz, "
                "Stöße stecken. Mit OK werden die Rohre ein Satz mit 3D; Rechtsklick „Konstruktion bearbeiten …“ öffnet "
                "ihn wieder, auch Sätze aus Rahmen-Assistent, Rohrzug und Bauteil aus Text [[rahmengenerator_3d]]. "
                "Außerdem: <b>Maschinenvergleich automatisch</b> ist jetzt standardmäßig aus (wer ihn eingeschaltet "
                "gespeichert hat, behält ihn); Übernahme vieler Rohre ins Angebot lädt nur noch einmal.",
     "Rahmen- und Gestellgenerator (3D); Maschinenvergleich standardmäßig aus"],
    ["0.9.702", "<b>Staffeln: kein doppeltes Rechnen, Abschlussprüfung</b> (Staffelberechnung 2.0, Paket F): Wenn die Staffeln schon im Hintergrund gerechnet werden und gleichzeitig ein aktueller Stand gebraucht wird (z. B. für das Angebots-PDF), wartet das Programm jetzt auf diesen Lauf, statt dieselben Stufen ein zweites Mal zu rechnen. Ein Dauerlauf mit 500 Änderungen hat bestätigt, dass die Ergebnisse gleich bleiben. Gesamt (Pakete B-F): Anzeige bei 100 Stufen 1,3 s → 0,1 s, Rechnen 5,1 s → 3,9 s, Preise bitgleich.",
     "Staffeln: kein doppeltes Rechnen, schneller bei vielen Stufen"],
    ["0.9.701", "<b>Staffeln: zusätzliche Prüfungen der Preisschicht</b> (Staffelberechnung 2.0, Paket E): Neue automatische Prüfungen für Nebenkosten, Mindestpreis, Mindestmarge, gestaffelten Gewinn und Centrundung in den Staffeln. Am Programm und an den Preisen ändert sich nichts.",
     "Staffeln: zusätzliche Prüfungen der Preisschicht (keine Änderung)"],
    ["0.9.700", "<b>Staffeln: Stufenfenster aufgeräumt</b> (Staffelberechnung 2.0, Paket C): Die Kalkulationswerte der Stufe stehen nur noch an einer Stelle, im Reiter Einstellungen. Unten gibt es „Speichern und schließen“, „Speichern und rechnen“ und „Abbrechen“. Fehler in den Mengen (doppelt, leer, Überschneidung mit anderen Stufen) werden sofort rot markiert und erklärt. Preise ändern sich nicht.",
     "Staffeln: Stufenfenster mit klaren Knöpfen und sofortiger Mengenprüfung"],
    ["0.9.699", "<b>Staffeln: übersichtlichere Hauptansicht</b> (Staffelberechnung 2.0, Paket B): Über der Stufentabelle stehen jetzt die wichtigsten Kennzahlen. Die Tabelle zeigt je Stufe zusätzlich € je Einheit, Selbstkosten, Gewinn und Marge und einen Status (aktuell, veraltet, wird gerechnet). Ab 9 Stufen zeigt die Kostenmatrix nur Stufe 1 und die markierte Stufe (Haken „alle Stufen“). Die Preiskurve überlappt ihre Beschriftungen nicht mehr und zeigt Werte beim Darüberfahren. „Staffelpreise rechnen“ rechnet nur veraltete Stufen, über das Menü am Knopf alle. Gewinn gesamt enthält jetzt sichtbar Mindestpreis, Rabatt und Rundung. Preise ändern sich nicht.",
     "Staffeln: Kennzahlen, mehr Spalten, Kurve ohne Überlappung"],
    ["0.9.698", "<b>Staffeln: Anzeige bei vielen Stufen schneller</b> (Staffelberechnung 2.0, Paket D): Die Prüfung der Staffelmengen (welche Stufe wirkt bis zu welcher Menge) lief bei vielen Stufen sehr lange; bei 100 Stufen dauerte das Anzeigen 1,3 s, jetzt 0,1 s. Die Prüfsumme je Stufe wird nur noch einmal gebildet. Preise und Ergebnisse ändern sich nicht (bitgleich geprüft).",
     "Staffeln: Anzeige bei vielen Stufen schneller"],
    ["0.9.697", "<b>Fertigungsprüfung: eine Regeltabelle für Loch und Steg</b> (Algorithmus 2.0, Paket 5): Bisher "
                "warnte die Prüfung jede Bohrung unter 1,0 × Wand und jeden Steg unter 1,5 × Wand, obwohl die "
                "Maschine laut Stammdaten ab 0,7 × Wand sauber schneidet. Jetzt gilt die Grenze der Maschine "
                "(<i>Fertigbarkeit: kleinstes Loch</i> bzw. <i>schmalster Steg</i>, Vorgabe 0,7 × Wand): darunter "
                "bleibt die Warnung, darüber bis 1,0 bzw. 1,5 × Wand kommt nur ein Hinweis „knapp“. Preise ändern "
                "sich nicht. Alte Wirkung: bei der Maschine 1,0 bzw. 1,5 eintragen [[pruefregeln]]",
     "Fertigungsprüfung: Loch/Steg über der Maschinengrenze nur Hinweis"],
    ["0.9.696", "<b>STEP-Import: Vieleckrohre benannt, Prüfsammlung</b> (Algorithmus 2.0, Paket 1): Sechs- und "
                "Achtkantrohre bleiben Sonderprofil, der Hinweis nennt jetzt Seitenzahl, Schlüsselweite und Wand "
                "statt nur „Profil nicht erkannt“; Schneidweg und Konturen wie STEP. Neue Prüfteile (Vieleckrohr, "
                "Kegelrohr, Rohr 1000 km vom Ursprung, gespiegeltes Teil) laufen in jedem Test mit. Für eigene "
                "Kundenteile gibt es das Werkzeug werkzeuge/pruefsammlung.py: misst einen Ordner außerhalb des "
                "Programms, vergleicht mit dem letzten Stand und misst auf Wunsch die Heilungsgrenze 0,01 mm statt "
                "1 mm (nichts geht nach außen) [[step_merkmale]]",
     "STEP-Import: Vieleckrohr benannt, Prüfsammlung für eigene Teile"],
    ["0.9.695", "<b>STEP-Messung prüft sich selbst</b> (Algorithmus 2.0, Paket 3): Jede Gehrung und jeder gerade "
                "Schnitt aus der STEP wird jetzt mit der Formel des Schneidweg-Rechners gegengeprüft (Längenbilanz, "
                "Werkzeug werkzeuge/laengenbilanz.py und Test); so wäre der Ellipsenfehler vor 0.9.694 sofort "
                "aufgefallen. Das Hüllmaß schräger Rundrohr-Enden (für die Konturklasse) hing von der Lage der "
                "Messpunkte ab (RR 42,4 Gehrung 45°: 58,92 statt 59,96 mm) und ist jetzt genau. Die 2D-Abwicklung "
                "neben dem 3D nimmt bei Kastenrohren ohne gemessenen Radius den Norm-Radius wie die Kalkulation. "
                "Misslingt die Berechnung der Abfallschnitte, steht das jetzt im Protokoll [[schneidweg_rechner]]",
     "STEP-Messung: Längenbilanz gegen den Rechner, Hüllmaß Rundrohr genau"],
    ["0.9.694", "<b>Schneidweg genauer</b> (Algorithmus 2.0, Paket 3): Steile Gehrungen am Rundrohr und Ovalrohre "
                "aus der STEP wurden zu lang gemessen (RR 60,3 mit 80°-Gehrung: 730,27 statt 722,37 mm), weil "
                "OpenCascade Ellipsen ohne Genauigkeitsvorgabe mit fester Stützstellenzahl misst; jetzt genau. "
                "Endkonturen (V, U, Bogen, Stufen, Freiform …) und 3D-Enden am Quadrat-/Rechteckrohr mit "
                "Eckradius und am Flachoval waren im Schneidweg-Rechner zu kurz (QR 40 × 3 V-Kerbe 179,74 statt "
                "181,81 mm); jetzt wird die Kurve auf dem gerundeten Mantel gemessen wie in der STEP. Rundrohr, "
                "scharfkantige Profile und alle anderen STEP-Werte bleiben gleich [[schneidweg_rechner]]",
     "Schneidweg: Ellipsen und Endkonturen am Kastenrohr genau"],
    ["0.9.693", "<b>Rahmen- und Gestellgenerator 2.0, Phase 1</b> (Rechenkern, noch ohne eigenes Fenster): Rahmen "
                "und Gestelle werden intern als Gerüst aus Knoten und Rohren mit Gehrungen und Stößen gerechnet und "
                "an den echten 3D-Rohren nachgeprüft (Fugen dicht, nichts dringt ein). Der Rahmen-Assistent und der "
                "Rohrzug liefern damit dieselben Rohre. <b>Fehler behoben</b>: Rahmen-Assistent mit Rundrohr und "
                "Gehrung legte die Gehrungen der Senkrechten quer zur Rahmenebene; jetzt liegt die lange Seite jeder "
                "Gehrung außen an der Ecke [[rahmen_assistent]].",
     "Rahmengenerator 2.0 Phase 1 (Rechenkern); Rahmen-Assistent: Rundrohr-Gehrung richtig ausgerichtet."],
    ["0.9.692", "<b>Supportpaket 11.12.</b> (L-0906-839-07-7, Rechteckrohr 140 × 60 × 4): Die 13 Gewinde M5/M6 "
                "standen als eigene Körper „Flächenmodell nicht geschlossen, nicht messbar“ und zusätzlich als "
                "„Verbundkern in Körper 1“ in der Liste, weil Creo das Sacklochgewinde mit ebenem Gewindegrund "
                "zeichnet. Jetzt grau <i>Gewindedarstellung … kein Teil</i> wie andere dargestellte Gewinde, ohne "
                "Verbundkern; das Rohr selbst misst unverändert. Die Creo-Meldung zur Winkeleinheit "
                "(„(dimensions) not an Entity“) steht nicht mehr an jedem Körper [[step_messung]]. <b>Absturz "
                "und Hänger besser nachvollziehbar</b>: absturz.log bekommt je Programmlauf eine Zeile mit "
                "Startzeit und Version; Abgleich mit dem gemeinsamen Ordner, Systemprüfung beim Start und das "
                "Fenster Zusatzarbeiten stehen als Abschnitte im tempo.log [[zeitwaechter]]",
     "STEP-Import: Creo-Gewinde mit Gewindegrund kein Teil; Absturz-/Tempo-Protokoll genauer"],
    ["0.9.691", "<b>Supportpaket 10.12.</b> (Laserteile Annahmestation): Rahmenrohre, die im CAD als voller Stab "
                "ohne Innenraum gezeichnet sind (QR 50 × 50 mit Rohr-Ecken r 3 und Gehrungen), kamen als "
                "Vierkantstahl ohne Konturen; nach dem Umstellen auf Quadratrohr fehlten die Gehrungen. Jetzt misst "
                "der Import solche Stäbe als Quadrat- bzw. Rechteckrohr mit den Enden wie in der STEP. Die Wand steht "
                "nicht im Modell: Sie wird angenommen, die Zeile ist gelb, vorgeschlagen wird das Profil der "
                "Stammdaten mit gleicher Außenabmessung. Vierkantstahl bleibt in der Spalte Art wählbar "
                "[[bleche]]. <b>Knickrahmen aus der STEP</b> (Türrahmen CI170114): Jedes V wurde doppelt "
                "geschnitten (halbe V der STEP als Sonderkontur plus V des Rahmens) und lag bis 8 mm verschoben, "
                "weil die Schenkel ohne den gebogenen Steg an der Ecke gerechnet wurden. Jetzt ein V je Knick in "
                "der Form genau wie in der STEP (Spitze, Spalt, Freistich), Knicke mit dem Biegeradius der "
                "Stegwand, Schenkel = Außenmaße [[knickrahmen_koerper]]. <b>Kurze Hänger alle paar Sekunden</b> "
                "(Tempo-Protokoll 10.12.: 114 Hänger, bis 4,4 s): Der Abgleich mit dem gemeinsamen Ordner legte "
                "nach jedem Schreibzugriff ab, auch nach Ansicht und Merkern, und las dabei alle gemeinsamen "
                "Stammdaten neu. Jetzt nur bei Änderungen, die in den Ordner gehören; die Stammdaten liest er nur "
                "neu, wenn sie sich geändert haben [[gemeinsamer_ordner]]",
     "STEP-Import: Rohr als Vollkörper wird Quadratrohr; Knickrahmen ohne doppelte V; Abgleich ohne Hänger"],
    ["0.9.690", "<b>Neues Angebot schneller, wenn viele gleichzeitig anlegen</b> (C-2026-008): Für die nächste "
                "Angebotsnummer sucht die Datenbank die höchste vergebene Nummer selbst, statt alle Nummern ins "
                "Programm zu laden, und das Programm sucht sie nur noch einmal statt zweimal. Bei 25 gleichzeitigen "
                "Benutzern und 10.000 Angeboten dauert <i>Neu</i> im Median rund ein Fünftel weniger. Die Nummern "
                "bleiben dieselben: fortlaufend, keine doppelt, eine gelöschte nie wieder",
     "Neues Angebot: Nummernvergabe schneller bei vielen gleichzeitigen Benutzern"],
    ["0.9.689", "<b>Fehler bei Hinweisen werden protokolliert</b> (C-2026-008): Scheitert im Angebots-Check ein "
                "Zusatzhinweis (EK-Preissprünge, Lieferlängen, Fremdleistungen) oder im Terminplan die freie "
                "Laserzeit, steht das jetzt mit Ursache im Protokoll; der Check und das Angebot laufen wie bisher weiter",
     "Angebots-Check: Fehler bei Zusatzhinweisen im Protokoll"],
    ["0.9.688", "<b>Server: Positionen gegen Massenlöschen geschützt</b> (C-2026-008): Im Serverbetrieb lehnt der "
                "Server das Leeren aller Positionen und das Löschen von Positionen mehrerer Angebote auf einmal ab, "
                "wenn der Mitarbeiter nicht Angebote löschen darf – auch über eine eigene Verbindung am Programm "
                "vorbei. Positionen im Angebotsfenster löschen geht wie bisher. Der Schutz wird bei der Datenpflege "
                "am Server eingerichtet",
     "Server: Positionen mehrerer Angebote nur mit Recht „Angebote löschen“ löschen"],
    ["0.9.687", "<b>Kalkulation: Alternativen nie im Materialanteil</b> (C-2026-008): Die Stangenkosten werden nur "
                "auf kalkulierte Positionen verteilt; eine Alternativposition kann den Materialanteil der "
                "Hauptpositionen nicht mehr verändern, auch wenn ein künftiger Programmteil sie mitgibt. Heutige "
                "Angebote rechnen bitgleich wie bisher [[alternativen]]",
     "Kalkulation: Alternativen nie im Materialanteil (Absicherung, Preise unverändert)"],
    ["0.9.686", "<b>STEP ohne Körper wird gemeldet</b> (C-2026-008): Eine STEP-Datei ohne Körper und Flächen (leer "
                "gespeichert oder beschädigt) steht jetzt mit dem Fehlertext „Die Datei enthält keine Körper und keine "
                "Flächen“ im Prüfdialog, wie eine nicht lesbare Datei. Vorher kamen nur 0 Teile ohne Grund. Die Messung "
                "aller anderen Dateien ist unverändert [[importanalyse]]",
     "STEP ohne Körper: Fehlertext statt 0 Teile"],
    ["0.9.685", "<b>Fenster der Staffelstufe speichert alles auf einmal</b> (C-2026-008): Angebotsdaten, Einstellungen, "
                "Materialpreise und Mengen einer Stufe werden in einem Schritt mit Versionsprüfung gespeichert. Hat "
                "ein anderer Platz die Stufe inzwischen geändert, bleibt alles unverändert und das Programm meldet es. "
                "Vorher konnte bei zwei Plätzen ein Mischstand aus beiden Eingaben entstehen [[staffel_angebotsdaten]]",
     "Staffelstufe: Speichern in einem Schritt, kein Mischstand bei zwei Plätzen"],
    ["0.9.684", "<b>Knickrahmen mit Stoß mitten im Schenkel</b> (Supportpaket 09.12., Türrahmen CI170114): Treffen "
                "sich die Rohrenden mitten in einer Seite (Spalt 1 mm oder nur 0,02 mm im Blechmodell), wird der "
                "Rahmen jetzt offen mit den beiden halben Schenkeln übernommen (z. B. 500 / 1338 / 1000 / 1338 / 500, "
                "vier Knicke). Bisher wurde daraus ein endloser Ring mit Stoß in der Ecke, oder eine halbe Seite "
                "fehlte. Ein Schlitz im Rohrende am Stoß steht wie in der STEP auf dem gestreckten Rohr "
                "[[knickrahmen_koerper]]",
     "Knickrahmen: Stoß mitten im Schenkel wie in der STEP"],
    ["0.9.683", "<b>Supportpaket 09.12.</b>: Ein Knickrahmen, der als Blechmodell mit vielen Flächen gezeichnet ist "
                "(Türrahmen aus Inventor, 410 ebene Flächen), wird wieder als Knickrahmen erkannt statt als "
                "„Blech gekantet“ [[offene_rohre]]. Festplatte voll: Abgleich mit Klartext statt Fehler alle 30 "
                "Sekunden, Hinweis bei jedem Start unter 1 GB frei. Neue Einstellung <b>Sicherungen behalten</b> "
                "(z. B. nur die letzten 3) [[datensicherung]]. Rohr-Editor großer Teile schneller (3D und "
                "Fertigungsprüfung, Ergebnis gleich)",
     "Supportpaket: Knickrahmen aus Blechmodell, Festplatte voll, Sicherungen behalten"],
    ["0.9.682", "<b>Satz mit ungleicher Anzahl Sätze im Angebot einzeln</b> (C-2026-008): Ergeben die Positionen eines "
                "Satzes verschiedene Anzahlen Sätze (z. B. 4 und 12), zeigt das Angebot ihre Teile einzeln mit "
                "Stückpreis statt Satzpreis × größte Anzahl. Vorher war die Angebotssumme dann höher als der "
                "Verkaufspreis im Fenster (im Beispiel 2.313 € statt 1.738 €). Der Hinweis „unterschiedliche Anzahl "
                "Sätze“ bleibt [[satz_bearbeiten]]",
     "Angebot: Satz mit ungleicher Anzahl Sätze einzeln, Summe = Fenster"],
    ["0.9.681", "<b>CSV-/ERP-Export wie das Angebots-PDF</b> (C-2026-008): Stehen Rüsten und Programmierung oder der "
                "Mindermengenzuschlag im Angebot als eigene Zeile, stehen sie jetzt auch in der CSV als eigene Zeile, "
                "und die Stückpreise sind dieselben wie im PDF. Vorher fehlten diese Beträge bei <i>Satz als eine "
                "Zeile</i> (im Beispiel bis 3.738 €), und die Summe der Zeilen war kleiner als das Angebot "
                "[[csv_export]]",
     "CSV/ERP-Export: Rüsten/Programmierung und Mindermenge als eigene Zeile, Summe = Angebot"],
    ["0.9.680", "<b>Alternativen rechnen die Technik aus der STEP</b> (C-2026-007 Paket 7): Eine andere Wandstärke "
                "bei gleichem Außenmaß oder ein Werkstoff mit anderem Außenradius rechnet Enden, Konturen, "
                "Konturklassen und Schneidweg aus der STEP-Messung neu – in <i>Ausführungen durchspielen</i> genauso "
                "wie beim Speichern, der Vorschaupreis ist der Preis der Alternative. Konturen bleiben 100 % wie in "
                "der STEP. Neue Spalte <i>Technik (STEP)</i> mit dem Zustand (vollständig, neu aufgebaut, mit "
                "unveränderter Geometrie, nicht berechenbar, Neuberechnung erforderlich) [[alternativen_technik]]",
     "Alternativen: Wandstärke und Werkstoff technisch aus der STEP gerechnet, Vorschau = gespeichert"],
    ["0.9.679", "<b>Staffel als eigenständiges Angebot: Abschluss</b> (Patrick 06.12.2026, C-2026-005 P6-G): Auch "
                "Trefferquote, Auftragschance und Verlustmuster lernen aus Vorgängen (Angebot und Stufen einmal). "
                "Sicherung und Wiederherstellung behalten Einzelangebote samt Kennung; mit 20 Stufen bleibt der "
                "Reiter Staffeln schnell [[staffel_einzelangebot]].",
     "Staffeln: Lernen und Auswertungen je Vorgang, Abnahme P6"],
    ["0.9.678", "<b>Einzelangebote der Stufen im Blick</b> (Patrick 06.12.2026, C-2026-005 P6-F): Tabelle der "
                "Stufen mit Spalten Einzelangebot und Status, Knöpfe <b>PDF der Stufe</b> und <b>E-Mail der Stufe …</b>. "
                "In der Angebotsübersicht stehen …-S1, -S2 eingerückt unter ihrem Angebot (Filter <i>Ohne "
                "Staffel-Einzelangebote</i>). Startseite, Monatsbericht und Kundenwert zählen Angebot und Stufen als "
                "einen Vorgang [[staffel_einzelangebot]].",
     "Staffeln: Einzelangebote eingerückt in der Übersicht, PDF/E-Mail je Stufe, ein Vorgang in Auswertungen"],
    ["0.9.677", "<b>Stufen vergleichen</b> (Patrick 06.12.2026, C-2026-005 P6-E): Reiter Staffeln › Unterreiter "
                "<b>Vergleich</b> zeigt die Stufen nebeneinander (Preis und Selbstkosten je Stück, Gesamt, Gewinn, "
                "Marge, Material, Fertigung, Fracht, Lieferzeit, Zahlung, Einzelangebot und Status) mit dem "
                "Unterschied zur gewählten Stufe in € und %. Nur gespeicherte Ergebnisse, nie geschätzt: ohne Preis "
                "steht „–“ mit Grund [[staffel_wie_angebot]].",
     "Staffeln: Unterreiter „Vergleich“ mit Unterschieden in € und %"],
    ["0.9.676", "<b>Nur eine Stufe beauftragen</b> (Patrick 06.12.2026, C-2026-005 P6-D): Reiter Staffeln › "
                "<b>Stufe beauftragen …</b> erstellt bei Bedarf das Einzelangebot der Stufe und setzt es über das "
                "gewohnte Auftragsfenster auf Beauftragt. Hauptangebot und andere Stufen bleiben unverändert, beide "
                "Versandverläufe vermerken den Auftrag. Eine zweite Stufe nur nach Rückfrage (Teilauftrag); zwei "
                "Stufen nie in einem Auftrag. Ein beauftragtes …-S1 gilt im eigenen Angebot nicht als Wiederholteil "
                "[[staffel_einzelangebot]].",
     "Staffeln: „Stufe beauftragen …“ beauftragt nur die gewählte Stufe"],
    ["0.9.675", "<b>Einzelangebot einer Stufe: PDF, Mail, Versandverlauf</b> (Patrick 06.12.2026, C-2026-005 P6-C): "
                "Das PDF eines Einzelangebots 2026-00042-S2 nennt unter dem Titel „Mengenstaffel S2 zu Angebot "
                "2026-00042“ mit den Mengen (englisch „Quantity break …“). Mail, Betreff und Versandverlauf gehören "
                "nur zum Einzelangebot; die Anfrage des Hauptangebots bleibt offen (Hinweis nach dem Versand). Der "
                "Versandverlauf des Hauptangebots zeigt „Einzelangebot … aus Stufe … erstellt“ [[staffel_einzelangebot]].",
     "Einzelangebot einer Stufe: Zeile „Mengenstaffel S2 zu Angebot …“ im PDF, eigene Mail"],
    ["0.9.674", "<b>Stufe als eigenes Angebot (…-S1, -S2)</b> (Patrick 06.12.2026, C-2026-005 P6-B): Reiter Staffeln › "
                "Stufe markieren › <i>Als Einzelangebot erstellen</i> legt ein normales Angebot 2026-00042-S2 an – Kopf "
                "mit allen Werten der Stufe, Positionen mit ihren Mengen, Material- und Richtpreise, Fracht, "
                "Alternativen und 3D-Daten. Angelegt wird nur, wenn jeder Preis auf den Cent dem Staffelpreis "
                "entspricht; Sonderwerte unter „Erweitert“ nennt eine Meldung. Danach PDF, Mail, Vorgang und Auftrag "
                "wie bei jedem Angebot, das Fenster der Stufe ist gesperrt. <i>Neue Fassung aus Stufe</i> übernimmt "
                "einen geänderten Stand des Hauptangebots als …-S2-2 [[staffel_einzelangebot]].",
     "Staffeln: Stufe als eigenes Angebot 2026-00042-S2 (Preis auf den Cent geprüft)"],
    ["0.9.673", "<b>Staffeln: feste Nummer je Stufe</b> (Patrick 06.12.2026, C-2026-005 P6-A): jede Stufe kann eine "
                "feste Kennung <i>S1</i>, <i>S2</i> … bekommen (Grundlage für das Einzelangebot 2026-00042-S2). Die "
                "Kennung wird sicher vergeben, auch wenn mehrere Plätze gleichzeitig arbeiten, bleibt beim Umsortieren "
                "fest und wird nach dem Löschen einer Stufe nie wieder vergeben. Auch die laufende Nummer neuer Stufen "
                "ist jetzt gegen gleichzeitiges Anlegen gesichert. Datenbank Schema 113 (nur neue Spalte und Index).",
     "Staffeln: feste, sicher vergebene Kennung S1, S2 … je Stufe (Schema 113)"],
    ["0.9.672", "<b>Staffeln als vollständige Einzelangebote, Teil 5 (Fracht je Stufe)</b>: Im Reiter "
                "Angebotsdaten der Stufe stehen jetzt Frachtart, Verteilung und Ziel (PLZ, Land, Entfernung). Mit "
                "einem anderen Ziel hält „Fracht der Stufe berechnen“ Zone, Tarif und Tarifkopie für Ziel und Menge "
                "der Stufe fest, über denselben Frachtweg wie das Angebot. Ohne diese Berechnung zeigt die Stufe einen "
                "Fehler statt still mit dem Ziel des Hauptangebots zu rechnen ([[staffel_angebotsdaten]]).",
     "Staffeln Teil 5: Fracht je Stufe mit eigenem Ziel."],
    ["0.9.671", "<b>STEP-Import: Ketten, Schäkel und Hydraulikzylinder sind Zukaufteile</b> (Abnahme mit einer "
                "Kettenegge): Kettenglieder, Schäkel, Splinte und Gleitbuchsen landeten als offenes Sonderprofil "
                "„mehrere Teile verschmolzen“. Neu ist die Kategorie <i>Kette/Schäkel</i> (deutsch, englisch, "
                "polnisch); Hydraulikzylinder samt Kolbenstange werden als Zukaufteil vorgeschlagen. Teile einer "
                "Baugruppe, die selbst ein Normteil ist (<i>DIN_82101_Shackle</i>), gehören dazu und werden nicht "
                "mehr voll gemessen – die Schäkelbolzen liefen vorher je über 100 s ins Zeitlimit.",
     "Kette, Schäkel, Zylinder als Zukaufteil"],
    ["0.9.670", "<b>Staffeln als vollständige Einzelangebote, Teil 4 (Rechnung)</b>: Jede Stufe rechnet mit allen "
                "eigenen Angaben (Gewinn, Zuschläge, Rüsten, Maschine, Stangenlänge, Rabatt, Mindestwert, Skonto …) "
                "genau wie ein Angebot mit denselben Werten. Neu: Im Reiter Angebotsdaten der Stufe lassen sich die "
                "allgemeinen Zusatzarbeiten des Hauptangebots für das Einzelangebot an- und abwählen; die Summenzeile "
                "nennt das Einzelangebot mit Zusatzarbeiten ([[staffel_angebotsdaten]]).",
     "Staffeln Teil 4: Stufe rechnet wie ein Angebot; allgemeine Zusatzarbeiten je Stufe wählbar."],
    ["0.9.669", "<b>Ausführungen durchspielen (was wäre wenn)</b> (C-2026-007 Paket 6): Rechtsklick auf eine Position › "
                "<i>Alternativen</i> › <i>Ausführungen durchspielen …</i> rechnet andere Werkstoffe, Abmessungen, "
                "Oberflächen oder Stückzahlen nur zum Ansehen durch – mit Preis je Stück, Differenz, Selbstkosten und "
                "Angebotssumme – ohne etwas zu speichern. Markierte Ausführungen werden auf Knopfdruck zu "
                "Alternativen mit genau demselben Preis [[was_waere_wenn]]",
     "Was wäre wenn: Ausführungen einer Position durchrechnen und als Alternativen übernehmen"],
    ["0.9.668", "<b>Alternativpositionen im Angebots-PDF</b> (C-2026-007 Paket 5): Offene und ausgewählte Alternativen "
                "stehen im Angebot bei ihrer Hauptposition – Vorgabe als Zeile „Alternative 10A – Edelstahl: Werkstoff "
                "1.4301 … 19,53 €“, wahlweise als eigene Zeilen 10A/10B (Einstellungen → Angebots-PDF) – immer mit "
                "dem Vermerk „nicht in der Angebotssumme“; die Summe bleibt unverändert. Vor dem PDF rechnet das "
                "Programm veraltete Alternativen neu. Die Angebotsakte zeigt sie auf der Kundenseite und intern mit "
                "Selbstkosten, Summe damit und Prüfsumme; die Auftragsbestätigung enthält sie nicht [[alternativen_pdf]]",
     "Alternativen im Angebots-PDF und in der Angebotsakte (nie in der Summe)"],
    ["0.9.667", "<b>Alternativpositionen kaufmännisch</b> (C-2026-007 Paket 4): Ist eine Alternative <i>ausgewählt</i>, "
                "aber noch nicht als Hauptposition übernommen, nennt der Angebots-Check sie, und beim Vorgang "
                "<i>Beauftragt</i> bzw. <i>In Auftrag übernehmen</i> erscheint ein Hinweis – der Auftrag enthält nur die "
                "Hauptpositionen. Änderungen im Fenster <i>Alternativen</i> nimmt <i>Rückgängig</i> in einem Schritt "
                "zurück. Verschickte Angebote bleiben beim Ansehen der Alternativen unverändert [[alternativen_fenster]]",
     "Alternativen: Hinweis bei ausgewählter, nicht übernommener Alternative; Rückgängig für das Fenster"],
    ["0.9.666", "<b>Alternativpositionen 10A, 10B …</b> (Patrick 05.12.2026, C-2026-007 Pakete 2 und 3): Rechtsklick "
                "auf eine Position › <i>Alternativen</i> › <i>Alternative erstellen …</i> legt eine oder mehrere andere "
                "Ausführungen an (Werkstoff, Abmessung/Wandstärke, Oberfläche, Stückzahl), jede mit eigener "
                "Kalkulation und nie in der Angebotssumme. Die Spalte Pos. zeigt <i>10 +A,B</i>. Das Fenster "
                "<i>Alternativen</i> zeigt Preis je Stück, Differenz in € und % und die Angebotssumme mit der "
                "Alternative, der Reiter <i>Vergleich</i> stellt Hauptposition und Alternativen mit Material-, "
                "Fertigungs- und Selbstkosten nebeneinander. Bearbeiten (mit Protokoll), Status, duplizieren, als "
                "Hauptposition übernehmen (bei verschicktem Angebot als neue Fassung), in eigenständige Position "
                "umwandeln und löschen [[alternativen]]",
     "Alternativpositionen erstellen, vergleichen und übernehmen (Rechtsklick › Alternativen)"],
    ["0.9.665", "<b>Alternativpositionen – Grundlage</b> (Patrick 05.12.2026, C-2026-007 Paket 1): Das Programm kann "
                "zu einer Position Alternativen 10A, 10B … speichern, jede als vollständige Kopie mit eigener "
                "Kalkulation. Eine Alternative rechnet genau so, als hätte der Kunde sie statt der Hauptposition "
                "gewählt, zählt aber nie in Schnittplan und Angebotssumme; Auftrag, Material und Auswertungen sehen "
                "nur die Hauptpositionen. Bedienung, Vergleich und PDF folgen in den nächsten Versionen.",
     "Alternativpositionen: Datenmodell und Rechenweg (Bedienung folgt)"],
    ["0.9.664", "<b>Staffeln als vollständige Einzelangebote, Teil 3 (Angebotsdaten je Stufe)</b>: Das Fenster einer "
                "Stufe hat den neuen Reiter <b>Angebotsdaten</b> mit Lieferzeit, Projekt, Zeichen, Sprache, "
                "Ansprechpartner, Lieferadresse, Zahlungsziel, Rabatt, Mindestauftragswert, Maschine, Stangenlänge, "
                "Aufschlägen und Optionen. Leer gilt wie im Hauptangebot, eigene Werte stehen fett und in der "
                "Stufenliste. Rechenwirksame Angaben rechnen die Stufe neu ([[staffel_angebotsdaten]]).",
     "Staffeln Teil 3: Reiter Angebotsdaten je Stufe (Lieferzeit, Sprache, Rabatt, Maschine …)."],
    ["0.9.663", "<b>Staffeln als vollständige Einzelangebote, Teil 2 (Herkunft der Werte)</b>: Im Fenster der Stufe, "
                "Reiter Einstellungen, stehen eigene Werte der Stufe fett; alle anderen gelten wie im Hauptangebot. "
                "Hat sich das Hauptangebot seit dem Anlegen der Stufe geändert, nennt ein roter Hinweis die Felder. "
                "Neu: <b>Werte aus Hauptangebot übernehmen …</b> mit Vorschau (Stufe und Hauptangebot je Feld, eigene "
                "Werte nie vorgehakt) und <b>Auf Hauptangebot zurücksetzen</b> ([[staffel_herkunft]]).",
     "Staffeln Teil 2: eigene Werte fett, Werte aus Hauptangebot übernehmen mit Vorschau, Zurücksetzen."],
    ["0.9.662", "<b>Datenbank: nach kurzem Verbindungsabbruch beim Speichern wieder voll arbeitsfähig</b>: Fiel die "
                "Verbindung zum Server genau während einer Änderung aus und war gleich wieder da (z. B. kurzer "
                "Netz-Aussetzer, Neustart des Servers), konnte jede weitere Aktion mit einem Datenbankfehler "
                "scheitern, bis das Programm neu gestartet wurde. Jetzt gilt die abgebrochene Änderung als verworfen "
                "und das Programm arbeitet über die neue Verbindung normal weiter. Gefunden mit neuen Tests, die die "
                "Rückübertragung aus dem Notbetrieb an jeder Stelle abbrechen (Audit A-2026-010).",
     "Datenbank: nach kurzem Verbindungsabbruch beim Speichern kein Neustart mehr nötig"],
    ["0.9.661", "<b>Packvorschlag schneller</b> (C-2026-004 P5, Patrick 05.12.): Jede Änderung im Packeditor "
                "rechnet spürbar schneller (40 Positionen etwa 55 auf 35 ms), weil Drehlagen und Kandidaten je "
                "Packung nur einmal bestimmt werden. Das Ergebnis ist bitgleich: Ein Fingerabdruck über 400 "
                "Packfälle bleibt unverändert und wird im Test geprüft.",
     "Packvorschlag: Packeditor schneller, Ergebnis unverändert"],
    ["0.9.660", "<b>Fracht: Vertrauensstatus je Betrag</b> (C-2026-004 P2, Patrick 05.12.): Unter der Fracht im "
                "Angebot, am Ende der Staffelspalte Fracht (Tooltip mit Grund) und in der Kalkulation (PDF) steht, wie "
                "belastbar der Betrag ist: Vertragspreis (Kundentarif, Rahmenvertrag), Berechnet (Standard- oder "
                "Sondertarif), Richtwert (Richtwert- oder Beispieltarif), Unvollständig (Fehler, Gewicht oder Maße "
                "fehlen, Packplan passt nicht oder ist beschädigt) oder Manuell bestätigt (Betrag von Hand, Korrektur "
                "mit Begründung) [[pack_rechner]]",
                "Fracht: Status Vertragspreis/Berechnet/Richtwert/Unvollständig/Manuell bestätigt"],
    ["0.9.659", "<b>Server: Einrichten der Dienst-Tabellen abgesichert</b>: Richteten der Server-Dienst und ein "
                "Verwalter (z. B. beim Update) die Tabellen des Dienstes gleichzeitig ein, konnte das selten mit "
                "einem Datenbankfehler abbrechen. Jetzt wartet der zweite, bis der erste fertig ist.",
     "Server: gleichzeitiges Einrichten der Dienst-Tabellen bricht nicht mehr ab"],
    ["0.9.658", "<b>Fracht: ein Weg für Angebot, Staffel, Rechner und Palettenschein</b> (C-2026-004 P1, Patrick "
                "05.12.): Fracht berechnen …, die automatische Fracht und jede Staffelmenge nehmen den eingestellten "
                "Standard-Ladungsträger (Betriebsstandard) vor einer günstigeren Ladung; die günstigere steht als "
                "Hinweis daneben, z. B. „Betriebsstandard gewählt; 2 × GB wäre 155,00 € (günstiger)“. Paket oder "
                "Palette entscheidet weiter der Preis. Gewählte Zusatzleistungen bleiben bei der automatischen "
                "Neuberechnung, Betrag und Text der automatischen Fracht passen nach jeder Änderung zusammen. Gilt "
                "der Packplan nicht (andere Stückzahlen, beschädigt), steht der Grund in Staffel und Fracht. Der "
                "Palettenschein ohne Packplan packt auf den Ladungsträger der Fracht, und eine Kopie des Angebots "
                "übernimmt den Packplan wirksam [[pack_rechner]]",
                "Fracht: Betriebsstandard vor günstigster Ladung, günstigere als Hinweis; Zusatzleistungen bleiben"],
    ["0.9.657", "<b>Staffeln: letzte Lücken der Neuberechnung geschlossen (Audit A-2026-009, A9-01)</b>: Nach einer "
                "anderen Nahtlage der Lieferstange, nach Zusatzarbeiten je Satz im Angebotskopf, nach der Einstellung "
                "<i>Lager aktiv</i> (mit Reststücken) und – bei automatisch berechneter Fracht – nach einem anderen "
                "Angebotsdatum rechnen die Staffelstufen jetzt ebenfalls neu. Jedes Feld des Angebotskopfs ist fest "
                "eingeordnet; reine Texte wie Angebotsnummer, Kunde, Lieferzeit oder Skontofrist lösen weiterhin keine "
                "Neuberechnung aus (siehe [[staffeln_automatisch]]).",
     "Staffeln: auch Nahtlage, Satz-Zusatzarbeiten, Lager aktiv und Frachtdatum machen Stufen veraltet"],
    ["0.9.656", "<b>Staffeln als vollständige Einzelangebote, Teil 1 (Grundlage)</b>: Jede Staffelstufe kann künftig "
                "alle Werte eines normalen Angebots eigen haben (Lieferzeit, Sprache, Ansprechpartner, Maschine, "
                "Stangenlänge, Rabatt, Fracht …); leere Werte gelten wie bisher wie im Hauptangebot. Dafür hat die "
                "Datenbank neue, leere Felder je Stufe (Schema 111); bestehende Staffeln rechnen unverändert. "
                "Behoben: Wurden im Hauptangebot nur Werkszeugnis, Wiederholteile, Verschachtelung, Radien, Rohrart "
                "oder ERP-Preise geändert, rechneten die Staffeln nicht neu und konnten einen alten Preis zeigen. "
                "Einmalig werden betroffene Staffeln nach dem Update neu gerechnet.",
     "Staffeln Teil 1: Grundlage für Einzelangebote je Stufe; Staffeln rechnen nach Werkszeugnis-, Nesting- oder "
     "Rohrart-Änderung neu."],
    ["0.9.655", "<b>Nesting-Vergleich schneller bei gleichem Ergebnis</b>: Bei vielen verschiedenen Teilen in einer "
                "Abmessung rechnete der Nesting-Vergleich 45 s und mehr, fast alles für die Schnittmuster der "
                "Zuschnitt-Variante aus 12-m-Stangen. Die Schnittmuster-Rechnung arbeitet jetzt mit festen Zahlentypen "
                "und ist rund fünf- bis neunmal so schnell (Beispiel 57 Positionen in einem Profil: 10 s statt 45 s); "
                "jede Zahl und jeder Plan bleibt genau gleich. Das hilft auch "
                "beim Optimieren (F9) großer Angebote (siehe [[nesting]]).",
     "Nesting-Vergleich bei vielen Teilen je Abmessung deutlich schneller, gleiches Ergebnis"],
    ["0.9.654", "<b>Fracht: keine Gitterbox mehr für Teile, die nicht hineinpassen</b>: Bei Sätzen kamen Teile in "
                "Gitterboxen, obwohl sie länger als die Box waren. Ursache: Teile ohne Querschnittsmaße (z. B. aus "
                "einem Satz ohne erkanntes Profil) und Schweißbaugruppen ohne Abmessungen wurden nur nach Gewicht "
                "gepackt, die Länge spielte bei der Wahl des Ladungsträgers keine Rolle, und die Gitterbox war im "
                "Vergleich oft die günstigste. Jetzt zählt die bekannte Länge (bei einer Baugruppe das längste "
                "Einzelteil): zu lange Teile gehen auf Langgut, der Hinweis in der Packliste nennt die berücksichtigte "
                "Länge [[packkern]]",
                "Fracht: zu lange Teile ohne Querschnittsmaße nie mehr in der Gitterbox"],
    ["0.9.653", "<b>Windows-Meldung bei offenen Anfragen nur noch einmal</b> (Patrick 04.12.): Die Meldung unten "
                "rechts in Windows kam bei offenen Anfragen sehr oft wieder. Die Erinnerung an fällige Anfragen "
                "verließ sich auf einen Tagesmerker, und nach einer neu aufgebauten Liste galten längst offene "
                "Anfragen wieder als neu. Jetzt merkt sich jeder Rechner jede gezeigte Windows-Meldung je Anfrage "
                "(neue Anfrage, Antwort des Kunden, fällig, Virusfund), auch über einen Neustart: neu und Antwort "
                "einmal, fällig höchstens einmal am Tag. Das Feld über der Taskleiste bleibt unverändert "
                "([[anfragen]]).",
                "Windows-Meldung bei offenen Anfragen nur noch einmal"],
    ["0.9.652", "<b>Fehler aus dem Support-Paket vom 04.12. behoben</b>: Das Programm stürzte im Fenster "
                "<i>Materialpreise aus ERP-CSV</i> ab, wenn in der Prüfliste ein Profil, Werkstoff oder eine Oberfläche "
                "gewählt wurde (das Auswahlfeld wurde gelöscht, während es noch seine Wahl meldete); jetzt wird erst "
                "danach gemerkt und neu gerechnet. Im Fenster <b>Satz in 3D</b> färbt ein Klick auf ein Teil oder eine "
                "Längsnaht nur noch um: Kanten und Rundungen werden übernommen statt für den ganzen Satz neu gerechnet "
                "(vorher bis 7 s je Klick, siehe [[satz_3d]]). <i>Ausgaben → Angebotsdokument erstellen …</i> zeichnet "
                "die 3D-Bilder der Positionen nur einmal je geöffnetem Angebot (vorher 10–12 s und viel Speicher bei "
                "jedem Öffnen, siehe [[angebotsakte]]). Im Fenster <i>STEP-Import prüfen</i> erscheinen der Knopf "
                "<i>Zukaufteile …</i> und der 3D-Filter nicht mehr kurz als eigene Fenster. Der Angebots-Check nach "
                "einer Pause zeigt im Zeitwächter jetzt jeden Teil einzeln (für das nächste Support-Paket).",
     "Support 04.12.: Absturz ERP-Prüfliste behoben, Satz in 3D und Angebotsdokument schneller"],
    ["0.9.651", "<b>STEP-Prüfdialog als Anfrageprüfer (A-2026-006, Paket P5)</b>: Oben steht eine Zusammenfassung der "
                "Anfragewerte (<i>12 Positionen · 9 mit sicherer Menge · 2 ohne Menge · 1 Widerspruch offen</i>), "
                "eine Auswahl filtert die Teile nach <i>Prüfen</i>, <i>Widerspruch</i>, <i>Fehlt</i> und "
                "<i>Bestätigt</i>. Offene Widersprüche bei Stückzahl, Werkstoff oder Revision nennt das erste "
                "<i>Übernehmen</i> rot und zeigt nur diese Teile; das zweite <i>Übernehmen</i> (oder <i>Passt</i> je "
                "Teil) bestätigt sie – nichts wird gesperrt (siehe [[anfrage_import]]).",
     "Prüfdialog: Filter Prüfen/Widerspruch/Fehlt, Zusammenfassung, Widersprüche einmal bestätigen"],
    ["0.9.650", "<b>Anfragen: Werkstoff-Ausschluss, Änderungsmail und geprüfte Werte (A-2026-006, Paket P4)</b>: "
                "<i>1.4301 (nicht 1.4571!)</i> oder <i>statt S235 jetzt 1.4301</i> ergibt 1.4301; steht nur "
                "<i>Edelstahl</i> oder <i>Alu</i> da, wählt das Programm nicht, sondern fragt mit den passenden "
                "Werkstoffen nach. Ändert die neueste Mail eine frühere Anfrage (<i>statt 10 jetzt 12 Stück</i>), "
                "nennen die Hinweise den Satz. Gelesene Werte werden gegen Einheiten und Stammdaten geprüft (Länge, "
                "ganzzahlige Menge, Menge des Sprachmodells nicht gleich einem Maß), unplausible nicht übernommen. "
                "Neues Werkzeug <i>werkzeuge/anfrage_kennzahlen.py</i> zählt je Feld richtig, falsch-sicher, gelb, "
                "fehlt (siehe [[anfragen_seite]]).",
     "Anfragen: „nicht 1.4571“, nur „Edelstahl“, Änderungsmail und geprüfte Werte"],
    ["0.9.649", "<b>Zusatzarbeiten aus der Anfrage als Anforderungen (A-2026-006, Paket P3)</b>: <i>Bitte nur Pos. 2 "
                "feuerverzinken</i> wird <i>＋ Feuerverzinken (nur Pos. 2) ?</i>, <i>optional gestrahlt</i> wird "
                "<i>＋ Strahlen (optional) ?</i>, <i>nur MG-02 …</i> gilt nur für MG-02. RAL-Farbe, Schichtdicke und "
                "innen/außen gehören zum Verfahren im selben Satzteil. Ein Verfahren ohne passende Zusatzarbeit "
                "(<i>lackiert RAL 9005</i>) wird nicht mehr still als Pulverbeschichten vorgeschlagen, sondern als "
                "<i>Anforderung nicht zugeordnet</i> im Importbericht und in den Anfrage-Hinweisen gemeldet; ebenso "
                "<i>verzinken</i>, wenn Feuer- und galvanisch Verzinken in Frage kommen. Einnietmuttern aus der "
                "Geometrie tragen den Zusatz <i>nicht vom Kunden gefordert</i> (siehe [[zusatz_erkennen]]).",
     "Zusatzarbeiten: Umfang, optional und nicht zugeordnete Anforderungen aus der Anfrage"],
    ["0.9.648", "<b>Anfragetabellen: Menge je Satz/Baugruppe, Gesamtmenge und Revision (A-2026-006, Paket P2)</b>: "
                "Tabellenköpfe über zwei Zeilen (<i>Menge</i> über <i>je BG</i>, <i>Menge</i> über <i>gesamt</i>) und "
                "aus getrennten Stücken (<i>Artikel</i> + <i>Nr.</i>) werden erkannt. Steht eine Gesamtmenge in der "
                "Tabelle, gilt sie; steht nur die Menge je Satz/Baugruppe da, ist die Stückzahl gelb mit der "
                "Gesamtmenge als Hinweis; passt beides nicht zusammen, ebenfalls gelb. Gibt es dieselbe Artikel-Nr. in "
                "mehreren Revisionen, ordnet die Spalte <i>Rev.</i>/<i>Index</i> jede Zeile der passenden Datei zu; "
                "eine andere Revision als in der Datei macht die Menge gelb. Bisher wurde in solchen Tabellen die Menge "
                "je Baugruppe als sichere Stückzahl übernommen (siehe [[anfrage_import]]).",
     "Anfragetabellen: Menge je Satz/BG, Gesamtmenge und Revision richtig zugeordnet"],
    ["0.9.647", "<b>Herkunft der Werte im STEP-Prüfdialog (A-2026-006, Paket P1)</b>: Für Stückzahl, Werkstoff und "
                "Revision merkt sich das Programm jetzt alle gelesenen Angaben mit Quelle und Fundstelle, nicht nur die "
                "geltende: Anfrageformular, Zeile, E-Mail, Zeichnung, Werkstoff aus der STEP und EK-Vorwahl. Der "
                "Tooltip der Spalte <i>Erkennung</i> zeigt je Feld den geltenden Wert, wie sicher er ist und "
                "abweichende Angaben; Rechtsklick auf ein Teil → <b>Herkunft der Werte …</b> zeigt alle Funde mit "
                "Fundstelle. Was Sie im Prüfdialog ändern, gilt als <i>von Hand</i> und geht jeder gelesenen Angabe "
                "vor. Die Herkunft wird mit der Position gespeichert (siehe [[anfrage_import]]).",
     "Prüfdialog: Herkunft von Stückzahl, Werkstoff und Revision mit allen Funden"],
    ["0.9.646", "<b>STEP-Import: Rohre mit „DIN EN 10219“ im Namen bleiben Rohre</b>: Eine Halbzeug-Norm zählt "
                "jetzt auch in der Schreibweise <i>DIN EN 10219</i>, <i>DIN EN 10305</i> oder <i>DIN EN 10058</i> "
                "(vorher wurde das Teil zum Normteil und nicht gelasert). Allgemeine Normen im Bauteilnamen wie "
                "<i>ISO 2768</i>, <i>DIN EN ISO 9013</i> oder <i>ISO 13920</i> machen kein Teil mehr zum Normteil "
                "([[importprofile]]). <b>Art hin und zurück ohne Verlust</b>: Haken, Profil und Werkstoff bleiben je "
                "Art erhalten; Rechtsklick → Art → <i>Letzte Änderung zurücknehmen</i> bzw. <i>Automatische "
                "Erkennung wiederherstellen</i> ([[art_auswahl]]). <b>Fenster Klassifizierung</b>: Rechtsklick → Art → "
                "<i>Klassifizierung …</i> zeigt Klasse – Unterart, Herkunft (automatisch, von Hand, gelernt, Normteil "
                "laut Name, Näherung), alle Klassen mit Grund und den Verlauf. STEP-Viewer: <i>Farben nach Art</i> mit "
                "Legende. Die Importanalyse zeigt die Erkennung als <i>sicher/prüfen/unsicher</i> statt einer "
                "Prozentzahl, die nicht geeicht war. <b>Normteilkatalog</b> (Zukaufartikel → Artikel → <i>Normteilkatalog "
                "…</i>): Familien und Größen mit Maßen, Toleranzen, Aliassen und Verlauf, Import/Export mit Vorschau; "
                "startet leer, Maße nur mit Quelle ([[normteilkatalog]]). Der STEP-Import gleicht jedes Teil mit dem "
                "Katalog ab (Name und Maße mit Toleranz, Stufen exakt bis kein Treffer); ein nur an der Form erkanntes "
                "Normteil ist ohne Katalogtreffer nicht mehr „sicher“, sondern „wahrscheinlich“. "
                "<b>Unterarten</b>: Dreh-, Fräs- und Kantteile zeigen ihre Unterart (Stufenwelle, Drehbund, Bundbuchse, "
                "Fräsblock, Platte mit Taschen, Sonderkantteil …); runde Scheiben mit Bohrung oder Lochkreis stehen als "
                "Ring/Flansch auf „mehrdeutig“. <b>Lernen je Kunde</b>: gelernte Teileart und Zukauf-/Fertigungsteil gelten jetzt je Kunde (Lernzentrale: „Für alle Kunden "
                "freigeben“). Gleiches Teil heißt gleicher Fingerabdruck unabhängig von Lage und Drehung; andere "
                "Bohrungslage oder Spiegelteil zählt als anderes Teil. Früher Gemerktes gilt weiter. "
                "<b>Nachmessen statt Sackgasse</b>: Ein Normteil laut Name wird mit <i>Doch Fertigungsteil</i> aus "
                "seiner STEP-Datei nachgemessen; eine Platte namens „DIN 933“ wird gar nicht erst als Schraube "
                "übersprungen (Form passt nicht: voll gemessen, nur Vorschlag). Ein nicht messbares Dreh-/Frästeil "
                "ist als Näherung aus dem Hüllquader wählbar. Ein <b>Vierkant mit Bohrung</b> ist ein Frästeil, kein "
                "Quadratrohr.",
     "STEP-Import: DIN EN 10219 und allgemeine Normen machen kein Normteil, Art umstellen ohne Datenverlust, "
     "Fenster Klassifizierung, Farben nach Art, Erkennung als Wort statt Prozent, Normteilkatalog mit Abgleich, "
     "Lernen je Kunde, Nachmessung, Vierkant mit Bohrung"],
    ["0.9.645",   "<b>Neues Angebot: keine Fehlermeldung „Angebotsnummer gibt es schon“ mehr</b>: Legten mehrere "
                "Fenster oder Programme auf derselben Datenbank gleichzeitig ein Angebot an, nahmen sie dieselbe "
                "nächste Nummer, und oft scheiterte das Anlegen mit dieser Meldung (im Lasttest mit 25 gleichzeitigen "
                "bis 85 von 100). Jetzt wird die Nummer unter einer kurzen Sperre vergeben: alle Angebote werden "
                "angelegt, die Nummern bleiben eindeutig und fortlaufend. Serverbetrieb und gemeinsamer Ordner "
                "vergeben ihre Nummern wie bisher ([[angebote]]).",
     "Neues Angebot: gleichzeitiges Anlegen auf einer Datenbank ohne Fehler, Nummern fortlaufend"],
    ["0.9.644",   "<b>Serverbetrieb: Systemtabellen und Protokolle geschützt</b> (Systemaudit 03.12.2026): Ein "
                "Mitarbeiter mit Recht „Bearbeiten“ konnte mit einer eigenen Datenbankverbindung am Programm vorbei "
                "die Pflichtversion des Servers umstellen, das Nummernregister leeren und Server- und "
                "Sicherheitsprotokoll löschen. Das lehnt der Server jetzt selbst ab; Nummern und Protokolle lassen "
                "sich nur noch anfügen, die Serverangaben ändert nur ein Verwalter. Im Programm ändert sich für die "
                "Mitarbeiter nichts. Der Schutz wird eingerichtet, sobald ein Verwalter den Server auf diese Version "
                "hebt.",
     "Server: Pflichtversion, Nummernregister und Protokolle nur noch vom Programm bzw. Verwalter änderbar"],
    ["0.9.643",   "<b>Nachkalkulation: Erlös = angebotene Summe</b>: Das Erlös-Soll war bisher der ungerundete "
                "Verkaufspreis der Kalkulation; das Angebot rundet aber je Zeile. Dadurch wich der Erlös um einige Cent "
                "vom Angebot, von der Auftragsbestätigung und vom CSV-Export ab. Jetzt nimmt die Nachkalkulation die "
                "Summe netto des zuletzt verschickten Angebots; ohne Versand bleibt es der Verkaufspreis. Ein neuer "
                "Test prüft für Rohr, Blech, Drehteil und Schweißbaugruppe, dass Kalkulation, PDF, Datenbank, CSV, "
                "Auftragsbestätigung und Nachkalkulation denselben Betrag zeigen ([[nachkalkulation]]).",
     "Nachkalkulation: Erlös-Soll = angebotene Summe netto (wie PDF und Auftragsbestätigung)"],
    ["0.9.642",   "<b>STEP-Messung endet nie mehr ohne Ende</b>: Hing die Messung im Angebot als Ganzes (nicht nur "
                "ein Körper), wartete das Fenster bisher ohne Grenze, bis jemand <i>Abbrechen</i> drückte. Jetzt "
                "beendet das Programm eine Messung, die 30 Minuten lang nichts meldet (mindestens das Dreifache des "
                "Zeitlimits je Körper), schreibt <i>nicht messbar (Zeitlimit)</i> ins Protokoll und übernimmt die "
                "schon gemessenen Dateien wie nach einem Abbruch ([[step]]).",
     "STEP-Messung: hängende Messung endet nach 30 Minuten ohne Rückmeldung von selbst"],
    ["0.9.641",    "<b>Netzschutz ohne Lücken</b> (Systemaudit): Das Programm verbindet sich jetzt immer genau mit der "
                "Adresse, die es vorher geprüft hat; ein Rechnername wird nicht ein zweites Mal aufgelöst. Das gilt "
                "auch für die Verbindung zum Datenbank-Server. Jeder Ordner, den Sie in den Einstellungen eintragen, "
                "muss im Firmennetz liegen; ein alter Eintrag nach außen wird nicht mehr benutzt. Auch der "
                "STEP-Import und die Auslastung halten sich daran ([[it_freigabe]]).",
     "Netzschutz: Verbindung immer zur geprüften Adresse, Netzwerkordner nur im Firmennetz"],
    ["0.9.640", "<b>Rohrlaser Auslastung lässt sich wieder bauen</b> (Auslastung 3.17.1): Das eigene Programm der "
                "Auslastung nahm über die Lizenzprüfung die ganze Benutzerverwaltung der Kalkulation mit, und der Bau "
                "brach deshalb ab. Jetzt bleibt sie draußen; eine Prüfung im Test meldet so etwas künftig schon vor dem "
                "Bau. In der Kalkulation ändert sich nichts.",
     "Bau der Rohrlaser Auslastung repariert (Auslastung 3.17.1)."],
    ["0.9.639",   "<b>Notbetrieb, Serversicherung und Update robuster</b> (Systemaudit): Bricht das Übertragen nach dem "
                "Notbetrieb ab, legt die Wiederholung ein schon übertragenes neues Angebot nicht noch einmal an. Ändert "
                "ein Kollege ein Angebot genau während des Übertragens, wird es nicht überschrieben, sondern als "
                "Konflikt gezeigt. Eine zurückgestellte Uhr verlängert die Offline-Anmeldung nicht. Mit "
                "Sicherungskennwort stehen auch die Zugänge in der Serversicherung nur verschlüsselt da; ein "
                "abgelehntes Zurückholen ändert am Server nichts. Ein Update schreibt jede Datei fest auf die Platte "
                "und stellt bei jedem Abbruch sofort zurück ([[admin_server]]).",
     "Notbetrieb ohne Duplikate, Zugänge in der Sicherung verschlüsselt, Update bei Abbruch sofort zurück"],
    ["0.9.638", "<b>STEP-Viewer: Kantenlinien nachweislich genau</b> (Entwicklungsauftrag C-2026-002, Paket 4): In der "
                "Ebene <i>Alle Kanten</i> wurde eine Kante mit über 400 Punkten bisher einfach ausgedünnt (jeder n-te "
                "Punkt); eine Wendel lag dadurch bis 0,40 mm neben der echten Kurve statt 0,02 mm. Jetzt werden nur "
                "Abschnitte zusammengefasst, die höchstens die Netzvorgabe abweichen, Knicke bleiben, bis 2.000 "
                "Punkte; erst darüber wird reduziert, die erreichte Abweichung gemessen und die Kante unter "
                "<i>Kanten mit Warnung</i> gezeigt. Der Kanten-Datensatz nennt die Genauigkeit der Darstellung. Maße, "
                "Konturen und Schneidfolge sind davon nicht berührt ([[step_viewer]]).",
     "STEP-Viewer zeigt lange Kanten genau, mit Angabe der Abweichung"],
    ["0.9.637", "<b>Kantenprüfung im STEP-Import exakt statt Stichprobe</b> (Entwicklungsauftrag C-2026-002, Pakete 3 "
                "und 3b): Ob die 3D-Kurve einer Kante zu ihrer Flächenkurve passt, wurde an 23 festen Stellen "
                "geprüft; eine Beule von 0,05 mm dazwischen blieb unsichtbar. Jetzt sucht OpenCascade die größte "
                "Abweichung exakt (unter 1 ms je Kante). Schnittkanten werden immer exakt geprüft, auch bei Rohren mit "
                "über 5.000 Kanten (vorher gar nicht); Modellkanten bis 2 s je Körper, danach an 23 Stellen mit "
                "Hinweis. Die Abweichung der 3D-Linie zur Kontur sucht je Abschnitt die größte Stelle. Die Prüfwerte "
                "können dadurch größer werden; Maße, Konturen und Schneidfolge bleiben gleich "
                "([[geometriepruefung]]).",
     "STEP-Kantenprüfung exakt, Schnittkanten auch bei sehr vielen Kanten geprüft"],
    ["0.9.636", "<b>Anfrageverwaltung neu gestaltet</b>: Links die Ansichten in zwei Gruppen (Arbeitsliste, Ablage) mit "
                "Zählern, Alt+1 … Alt+0. Über der Liste nur Suche, Bearbeiter, Kunde, Priorität und Sortierung; alle "
                "weiteren Filter und die Schnellfilter unter „Filter ▾“, jeder aktive Filter als Chip mit ✕. Jede "
                "Anfrage als Eintrag mit Nummer, Kunde, Betreff und Kennzeichen („Tabelle“ schaltet auf Spalten "
                "zurück), Rechtsklick mit allen Aktionen. Rechts: Kopf mit Betreff, letzter Aktivität und Kennzeichen, "
                "Band „Nächster Schritt“ mit den passenden Knöpfen, Übersicht in Karten (Kunde und Herkunft, Stand, "
                "Hinweise, Anhänge, Nachricht) und Reiter mit Zählern (E-Mails – neu –, Dateien, Technik, Verlauf). "
                "Unten eine Leiste: Bearbeiter, die zwei passenden Aktionen, „Weitere Aktionen ▾“ und rechts blau "
                "Übernehmen ↵ bzw. Kalkulieren ↵. Abwesenheit … steht im Menü ⋯. Die Seite ist schmaler (passt bei "
                "125 % Skalierung in 1.366 px Breite) und Laden, Suche und „Wichtig zuerst“ sind schneller. Außerdem "
                "neu: ausgeschaltete Module sind überall unsichtbar – "
                "Seitenleiste, Menüs, Befehlspalette, Reiter und Einstellungen. [[anfragen]]",
     "Anfrageverwaltung neu: Ansichten links, Filter-Chips, Einträge, Detail in Karten, Aktionsleiste; "
     "ausgeschaltete Module unsichtbar"],
    ["0.9.635", "<b>STEP-Import zeigt, woher die gemessene Geometrie kommt</b> (Entwicklungsauftrag C-2026-002, "
                "Pakete 2 und 2b): Das Prüfprotokoll der Importanalyse nennt je Körper die <b>Herkunft</b>: Leser und "
                "Heilung, Genauigkeit laut Datei, Toleranz danach, die Meldungen der Heilung beim Einlesen (etwa "
                "korrigierte Flächenrichtung), das Nähen bei Flächenmodellen und bei einer Reparatur-Probe die "
                "angewendeten Schritte. Neu prüft die Reparatur-Probe außerdem jede Kante einzeln: <b>Klasse 1</b> "
                "(automatisch sicher) gibt es nur noch, wenn sich keine Kante um mehr als 0,001 mm verschiebt – eine "
                "verschobene Bohrung fiel bisher nicht auf, weil die Hülle gleich bleibt. Nur dann misst der Import "
                "einen ungültigen Körper mit der reparierten Kopie; alle übrigen Maße bleiben gleich "
                "([[geometriepruefung]]).",
     "STEP-Prüfprotokoll mit Herkunft der Geometrie, Reparatur-Probe prüft jede Kante"],
    ["0.9.634", "<b>Offene Anfragen über der Taskleiste: mehr als ein Hinweis</b>: Das Feld steht jetzt dauerhaft "
                "im Vordergrund (auch wenn das Programm vorn ist und nach einem Klick) und lässt sich mit der Maus "
                "verschieben; die Stelle bleibt je Arbeitsplatz gemerkt. Im Feld „3 offene Anfragen · "
                "1 für Sie · 1 überfällig“ sind die Teile einzeln anklickbar (Ordner Neu, Meine Anfragen, "
                "Überfällig). Der Pfeil klappt eine Kurzliste der offenen Anfragen auf (Kunde, Betreff, Alter); ein "
                "Klick öffnet genau diese Anfrage. Neue Anfragen stehen 30 Sekunden als „+1 neu“ im Feld. „×“ bzw. "
                "Rechtsklick: ausblenden bis zur nächsten Anfrage, 1 Stunde Ruhe, Ruhe bis morgen oder Anzeige "
                "abschalten. Zahlen fett, gut lesbar hell und dunkel.",
     "Anfragen-Feld dauerhaft und verschiebbar: Teile anklickbar, Kurzliste, „+1 neu“, Ruhe-Zeiten"],
    ["0.9.633", "<b>Große STEP-Dateien wirklich schneller eingelesen</b> (Entwicklungsauftrag C-2026-002, Paket 1b): Ab "
                "20 MB sollte das Einlesen seit 0.9.135 zwei langsame Prüfungen auf sich kreuzende Kanten weglassen. "
                "Das wirkte mit der aktuellen OpenCascade-Version nie, weil die Einstellung beim Öffnen der Datei "
                "zurückgesetzt wurde. Jetzt wird sie danach gesetzt, mit allen übrigen Heilungswerten unverändert. Ist "
                "die so gelesene Form nicht gültig (z. B. eine Kontur, die sich selbst kreuzt), liest das Programm die "
                "Datei mit voller Heilung neu, damit die Maße wie bisher bleiben. Gemessen: 26-MB-Rohr mit 6.000 "
                "Bohrungen gesamt 447 s → 346 s, Messwerte bitgleich; alle 170 Prüfdateien bitgleich. Die 3D-Vorschau "
                "liest genauso. Die Importanalyse zeigt, wie gelesen wurde ([[geometriepruefung]]).",
     "Große STEP-Dateien ab 20 MB schneller eingelesen, gleiche Messwerte"],
    ["0.9.632", "<b>Laserzeit nach der echten Wanddicke je Schnitt</b>: Die Schneiddaten galten bisher für die größte "
                "Wand des Profils, beim Träger also überall die Flanschdicke. Jetzt misst der STEP-Import an jedem "
                "Ende und an jeder Kontur die Dicke an der Stelle; weicht sie um mehr als 0,3 mm ab, läuft der "
                "Abschnitt mit Vorschub und Einstich seiner Dicke (dünner schneller, dicker langsamer, 3D: Dicke ÷ "
                "cos Winkel). Beispiel IPE 200 1000 mm mit zwei Stegbohrungen: 63,7 → 56,3 s, UPN 100: 32,5 → "
                "30,8 s. Rohre mit gleicher Wand und ältere Angebote ohne neue Messung bleiben gleich. Spalte jetzt "
                "„davon Wanddicke je Schnitt“.",
     "Laserzeit je Schnitt nach der echten Wanddicke aus der STEP"],
    ["0.9.631", "<b>Anfrageerkennung zuverlässiger (A-2026-006, Paket P0)</b>: Eine falsche Stückzahl erscheint nicht "
                "mehr als sicher. <i>10/25/50 Stück</i> in einer Zeile ist eine Staffel (erste Menge gelb), <i>4 x M8</i> "
                "die Anzahl Gewinde und keine Stückzahl, eine Länge nach der Abmessung nie die Menge; Mengen mit Bezug "
                "auf Sätze oder Baugruppen sind gelb mit Hinweis und Gesamtmenge (siehe [[anfrage_import]]). Aus der Mail "
                "„Rohr 40x40x2, 25 Stk“ wird keine Staffel 2/25 mehr angelegt. Zusatzarbeiten werden nicht mehr aus "
                "verneinten Angaben („Verzinken ist nicht erforderlich“, „Pulverbeschichtung entfällt“, auch in der "
                "Mail), aus einem beschriebenen Zustand („bereits verzinkt“) oder aus „Bitte richten Sie …“ "
                "vorgeschlagen. Sehr lange Anfragetexte werden nie mehr still gekürzt. Anfrageformulare: Tabellenköpfe "
                "wie <i>Mat.-Nr.</i>, <i>Qty.</i>, <i>Menge (Stk)</i>, <i>Werkstoff-Nr.</i>, <i>Rev.</i> und "
                "<i>Länge</i> werden erkannt, mehrere Tabellen auf einer Seite gelesen (siehe [[formular_auslesen]]). "
                "<b>Werkstoff</b>: die Angabe des Kunden (Formular, Zeichnung, Mail) geht vor dem Werkstoff aus der "
                "STEP und der EK-Vorwahl; eine Abweichung ist gelb mit beiden Werten statt still verworfen.",
     "Anfrageerkennung: keine falsche Menge als sicher, keine Staffel aus Abmessungen, Verneinung bei Zusatzarbeiten, "
     "Werkstoff des Kunden vor STEP/EK mit Widerspruch"],
    ["0.9.630", "<b>Anfragen: kein Datenverlust beim Wiederanlauf, Versand erst nach Bestätigung</b>: Bricht das "
                "Anlegen einer Anfrage ab (Absturz, Netz weg, auch beim Bestätigen in der Datenbank), stellt der "
                "nächste Abruf die Akte vollständig fertig; Zwischenstände werden nie mehr gelöscht, nur nach "
                "<i>_eingang_rest</i> verschoben. Ein Angebot zählt erst als versendet, wenn der Versand bestätigt "
                "ist (Gesendete Elemente oder von Hand); danach wartet die Anfrage neutral auf die Rückmeldung, ohne "
                "Frist. Eine Wiedervorlage setzt man bei Bedarf selbst. Eine Antwort des Kunden zeigt <i>Rückmeldung "
                "des Kunden … bearbeiten</i>. Der Zähler <i>Erledigt</i> zählt jetzt im gewählten Zeitraum wie die "
                "Liste ([[anfragen_outlook]]).",
     "Anfragen: Wiederanlauf ohne Datenverlust, Versand nur nach Bestätigung, Rückmeldung ohne Frist"],
    ["0.9.629", "<b>Anfragen: Arbeitsliste, gleiche Sicherheitszeichen, Rückstau sichtbar</b>: Neue Leiste "
                "<i>Arbeitsliste</i> mit Neu, Meine, Prüfbedürftig, Kalkulation, Warten, Überfällig und Erledigt, "
                "jeweils mit Zahl. Kunde, Mail-Art und erkannte Werte zeigen überall dieselben Zeichen ✓ sicher, "
                "? prüfen, ! unsicher. Die Outlook-Zeile nennt Mails, die noch im Posteingang warten, und den "
                "nächsten Versuch für Mails mit Fehler ([[anfrage_arbeitsliste]]).",
     "Anfragen: Arbeitsliste mit Zählern, Sicherheitszeichen ✓ ? !, Rückstau aus Outlook sichtbar"],
    ["0.9.628", "<b>Anfragen aus Outlook: schneller bei vielen Mails</b>: Jeder Abruf las bisher jede schon "
                "angelegte Anfrage neu ein, nur um zu prüfen, ob sich in Outlook die Mitarbeiter-Kategorie geändert "
                "hat. Mit vielen Anfragen wurde dadurch jeder Abruf langsamer. Jetzt wird nur noch die Anfrage "
                "gelesen, deren Kategorie sich wirklich geändert hat. Außerdem las die Prüfung auf doppelte Mails "
                "bei jeder neuen Mail die Dateien aller Anfragen; bei einem großen Rückstau dauerte ein Abruf "
                "dadurch zuletzt viele Sekunden. Jetzt merkt sich das Programm die Mail-Kennungen je Anfrage "
                "(10.000 Mails im Test: rund 5 statt 31 Minuten) ([[anfragen_outlook]]).",
     "Outlook-Abruf: unveränderte Anfragen werden nicht mehr neu gelesen, Doppelprüfung bei Rückstau schneller"],
    ["0.9.627", "<b>Packeditor: Packstücke von Hand zusammenstellen</b>: In der Packliste des Frachtrechners öffnet "
                "<i>Packplan bearbeiten …</i> ein Fenster, in dem Teile einer Position auf ein anderes oder neues "
                "Packstück verschoben (auch per Ziehen), Packstücke geteilt, zusammengeführt oder entfernt und offene "
                "Teile einsortiert werden. Rechts je Packstück Ladungsträger, Außenmaß und Brutto von Hand, "
                "Sonderladung mit Bemerkung und Sicherung (z. B. Kantenschutz), dazu Bündel. Unten stehen je Position "
                "bestellt, gepackt und offen sowie die Fracht live; jede Änderung wird vorher geprüft, kein Teil geht "
                "verloren, Rückgängig und Bestätigen/Sperren inklusive. Der Plan wird mit der Fracht im Angebot "
                "gespeichert und gilt für Fracht, Packmittelkosten und Palettenschein (vorher nahm der Palettenschein "
                "die Änderungen von Hand nicht mit). Ändert sich eine Stückzahl, gilt er sichtbar als veraltet und die "
                "Fracht rechnet automatisch, bis er angepasst ist. Außerdem: Teile länger als die Europalette bleiben "
                "darauf, Packliste und Fracht zeigen aber deutlich „Überlänge … Langgut prüfen“ [[packplan]]",
                "Packeditor für Packstücke von Hand, Packplan gilt für Fracht und Palettenschein, Hinweis Überlänge"],
    ["0.9.626", "<b>Kalkulation und Rohrlaser Auslastung mit gemeinsamem Versionsstand</b> (Vorbereitung für die "
                "Auslastung als Modul in der Kalkulation): Hilfe → Über zeigt jetzt zusätzlich die Version des "
                "Auslastungskerns mit Commit und Build, z. B. „Auslastung 3.16.0 · Commit 1a2b3c4“. Dieselbe Angabe "
                "steht in der Rohrlaser Auslastung im Reiter Hilfe. Beide Programme werden aus demselben Stand gebaut; "
                "ein Versionsmanifest im Programm hält das fest. Sonst ändert sich an der Bedienung nichts.",
     "Hilfe → Über zeigt die Version des Auslastungskerns (gemeinsamer Stand mit der Rohrlaser Auslastung)."],
    ["0.9.625", "<b>Anfragen: keine liegen gebliebenen Anfragen</b>: Jede offene Anfrage zeigt im Kopf ihre nächste "
                "Aktion (Übernehmen, Kalkulieren, Angebot senden, Nachfassen) mit Zuständigem, Frist in Arbeitstagen "
                "und Eskalation, oder ausdrücklich, worauf sie wartet (Kunde, intern, Lieferant) mit Wiedervorlage. "
                "Neu: Knopf <i>Wartet …</i>, Schnellfilter <i>Wartet</i> und <i>Eskaliert</i>, <i>Abwesenheit …</i> "
                "mit Vertretung: die Vertretung sieht die Anfragen des Kollegen unter <i>Meine</i> "
                "([[anfrage_aufgabe]]).",
     "Anfragen: nächste Aktion oder Wartezustand je Anfrage, Abwesenheit mit Vertretung"],
    ["0.9.624", "<b>Aufträge: dasselbe Angebot an zwei Plätzen</b>: Mit getrennten Datenbanken und gemeinsamem "
                "Ordner konnten zwei Kollegen dasselbe Angebot je in einen eigenen Auftrag übernehmen; danach fehlten "
                "Aufträge der Kollegen dauerhaft. Jetzt behält der früher angelegte Auftrag das Angebot, der andere "
                "zeigt einen Konflikt zum Klären, und alle Aufträge bleiben sichtbar. Mit gemeinsamer Datenbank "
                "kommt statt eines Datenbankfehlers die Meldung, in welchen Auftrag der Kollege es übernommen hat, "
                "mit Sprung dorthin ([[auftraege]]).",
     "Aufträge: dasselbe Angebot an zwei Plätzen = Konflikt mit fester Regel, keine fehlenden Aufträge mehr"],
    ["0.9.623", "<b>Anfragen: Kalkulieren legt nie aus Versehen zwei Angebote an</b>: Ein Doppelklick oder zwei "
                "Kollegen gleichzeitig auf <i>Kalkulieren</i> derselben Anfrage ergaben zwei Angebote; brach es nach "
                "dem Anlegen ab, fehlte der Verweis in der Anfrage. Jetzt wird die Übergabe vorher reserviert: der "
                "zweite Klick meldet, wer gerade übergibt, und nach einem Abbruch verknüpft der nächste Klick das "
                "schon angelegte Angebot. Ein weiteres Angebot (Variante) bleibt erlaubt. Verweise von Angeboten auf "
                "Anfragen gehen beim gleichzeitigen Speichern nicht mehr verloren ([[anfragen]]).",
     "Anfragen: Kalkulieren reserviert die Übergabe, kein doppeltes Angebot nach Doppelklick oder Abbruch"],
    ["0.9.622", "<b>Anfragen: zwei Mails mit gleichem Betreff werden nicht mehr still zusammengelegt</b>: Schickte "
                "ein Kunde kurz nacheinander zwei Mails mit gleichem Betreff (z. B. zweimal „Anfrage“ mit "
                "verschiedenen Zeichnungen), legte der Outlook-Abruf die zweite automatisch in die erste Anfrage. "
                "Jetzt kommt nur technisch dieselbe Mail (gleiche Message-ID oder "
                "sekundengleiche Sendezeit, z. B. zusätzlich weitergeleitet) "
                "automatisch zusammen. Sonst entstehen zwei Anfragen, die sich unter „Gehört vielleicht zu“ mit "
                "Begründung gegenseitig vorschlagen; zusammenführen geht mit einem Klick ([[anfragen]]).",
     "Anfragen: gleicher Betreff kurz nacheinander = zwei Anfragen mit Vorschlag statt still zusammengelegt"],
    ["0.9.621", "<b>Anfragen: keine Mail geht mehr verloren, wenn das Anlegen der Anfrage abbricht</b>: Brach das "
                "Anlegen einer Anfrage mittendrin ab (Absturz, Netz- oder Serverausfall), blieb die Mail bisher für "
                "immer gesperrt und wurde nie zur Anfrage. Jetzt entsteht die Anfrage in einem Schritt: die Dateien "
                "liegen zuerst in einem Vorbereitungsordner, erst danach gilt die Anfrage als angelegt. Ein "
                "Abbruch davor hinterlässt nichts, der nächste Abruf legt sie neu an; ein Abbruch danach wird beim "
                "nächsten Abruf fertiggestellt. Alte gesperrte Mails aus früheren Versionen werden nach 15 Minuten "
                "freigegeben und angelegt. Mehrere Arbeitsplätze, die dieselbe Mail gleichzeitig holen, bekommen "
                "weiterhin genau eine Anfrage.",
     "Anfragen: Abbruch beim Anlegen sperrt keine Mail mehr, nächster Abruf stellt fertig"],
    ["0.9.620", "<b>STEP-Import sagt, ob alle Prüfungen gelaufen sind</b> (Entwicklungsauftrag C-2026-002, Paket 1): Die "
                "Geometrieprüfung in der Importanalyse nennt je Körper den <b>Prüfumfang</b>. Wurde eine Prüfung "
                "ausgelassen – etwa der Vergleich 3D-Kurve gegen Flächenkurve bei Rohren mit über 5.000 Kanten –, steht "
                "„eingeschränkt geprüft“ mit Grund im Protokoll, statt dass die Zeile grün bleibt; im STEP-Viewer gilt "
                "die Kante dann als ungeprüft. Oben je Datei steht, wie gelesen wurde (vollständige Heilung, "
                "beschleunigt oder ohne Baugruppenstruktur), aus dem Leser zurückgelesen. Messwerte, Konturen, "
                "Schneidwege und Preise bleiben unverändert ([[geometriepruefung]]).",
     "STEP-Import: Prüfumfang je Körper und Einlesemodus je Datei sichtbar"],
    ["0.9.619", "<b>Halfenschiene im STEP-Import erkannt</b>: Eine Halfenschiene (Ankerschiene mit dicken, schrägen "
                "Lippen, z. B. 39,5 × 23 mit Schlitz 18) kam als „C-Profil 39,5x23x2,6“ mit unsicherer Wandstärke und "
                "musste von Hand umgestellt werden. Jetzt heißt sie <i>Halfenschiene 40/22</i> (Größen 28/15 bis 72/48, "
                "siehe [[step]]), die Wandstärke gilt als sicher, und ein Rechteckrohr steht dafür nicht mehr zur Wahl. "
                "Ausschnitte über den Schlitz (Ø24 in beiden Lippen) fehlten im Schneidweg; jetzt je Lippe ein "
                "Ausschnitt mit Schnittlänge und Einstich (beim Teil 90 mm 242,7 → 334,4 mm Schneidweg). Die Laserzeit rechnet "
                "die Schnitte durch die dicken Lippen (je Ende Breite minus Schlitz und die Ausschnitte im Schlitz) mit "
                "Vorschub und Einstich der Lippendicke, den Rest mit der Wand; bisher lief die ganze Schiene mit der "
                "Lippendicke (Beispiel 200 mm mit Ø24: Schneidzeit 16,8 → 11,2 s; Spalte „davon Anschlag doppelt / "
                "Lippen“). "
                "Dazu zeigt der Zeitwächter den Maschinenvergleich und die einzelnen Schritte der Automatik nach dem "
                "Import als eigene Abschnitte, damit lange Wartezeiten genau zugeordnet werden (Supportpaket 03.12.). "
                "Aus dem zweiten Supportpaket: Dargestellte Gewinde (Zylinderfläche ohne Volumen in Muttern oder "
                "Bohrungen) stehen grau als <i>Gewindedarstellung … kein Teil</i> statt rot „nicht messbar“; eine "
                "Scheibe Ø50 × 20 mit Fasen am Außenrand ist Drehteil statt Flachstahl; „Teile übernehmen“ mit acht "
                "gleichen Muttern dauerte 13,6 s, weil für jede Kopie 50 Drehlagen durchgerechnet wurden, die bei "
                "Dreh- und Normteilen nichts ändern können (jetzt 3,7 s).",
     "Halfenschiene im STEP-Import erkannt, Ausschnitte im Schlitz im Schneidweg; Gewindedarstellung kein Teil, Scheibe mit Fase als Drehteil, Teile übernehmen schneller; Zeitwächter mit Maschinenvergleich und Automatik-Schritten."],
    ["0.9.618", "<b>Offene Anfragen: eine Meldung statt alle paar Minuten, dazu eine kleine Anzeige über der "
                "Taskleiste</b>: Lagen offene Anfragen im Anfrage-Ordner, kam dieselbe Windows-Meldung „Neue Anfrage“ "
                "immer wieder. Ursache: Konnte das Programm eine Anfrage einmal kurz nicht lesen (Netzlaufwerk, Datei "
                "gerade von einem anderen Rechner geschrieben), vergaß es, dass sie schon gemeldet war. Jetzt meldet es "
                "jede neue Anfrage und jede Antwort des Kunden genau einmal. Neu: unten rechts über der Taskleiste steht "
                "dauerhaft „3 offene Anfragen · 1 für Sie · 1 überfällig“, solange das Programm nicht vorn ist; ein "
                "Klick öffnet die Seite Anfragen, „×“ blendet sie aus, bis eine weitere Anfrage kommt "
                "([[zeile_sperre]]).",
     "Anfragen nur einmal melden, kleine Anzeige offener Anfragen über der Taskleiste"],
    ["0.9.617", "<b>Fix gemeinsamer Ordner</b>: Prüften zwei Abläufe gleichzeitig, ob der gemeinsame Ordner "
                "erreichbar ist, meldete der zweite fälschlich „nicht erreichbar“ (z. B. beim Vergeben von "
                "Angebotsnummern). Er wartet jetzt auf das Ergebnis der laufenden Prüfung ([[admin_server]]).",
     "Fix: gemeinsamer Ordner bei gleichzeitiger Prüfung nicht mehr fälschlich „nicht erreichbar“"],
    ["0.9.616", "<b>Notbetrieb bei Server- oder Netzausfall</b> (Plan B): Im Serverbetrieb legt jeder Arbeitsplatz im "
                "Hintergrund einen Spiegel der Serverdaten ab. Ist der Server weg, startet das Programm mit "
                "<i>Im Notbetrieb arbeiten</i> (Anmeldung ohne Server 14 Tage gültig): STEP, 3D, Nesting, Kalkulation "
                "und Speichern gehen lokal, neue Angebote bekommen eine vorläufige Nummer. Ist der Server zurück, "
                "werden die Änderungen übertragen; am Server inzwischen geänderte Angebote werden nie überschrieben, "
                "sondern als Konflikt zur Entscheidung angezeigt. Der riskante Knopf <i>Lokal arbeiten</i> (alte "
                "Daten von vor dem Umstellen) entfällt. Statusanzeige unten rechts, Warnung vor vollem Laufwerk, "
                "kein minutenlanges Hängen mehr bei einem Netzriss ([[admin_server]]).",
     "Notbetrieb bei Server-/Netzausfall: Spiegel, Offline-Anmeldung 14 Tage, Übertragen mit Konfliktprüfung"],
    ["0.9.615", "<b>Angebot per E-Mail: Versandstatus</b>: „In Outlook öffnen“ gilt nicht mehr als Versand, sondern "
                "als „an Outlook übergeben“ (E-Mail-Datei: „Entwurf“). Oben im Angebot steht dann <b>✉ Versand "
                "bestätigen</b>; mit klassischem Outlook bestätigt das Programm den Versand auch selbst aus den "
                "Gesendeten Elementen (nur lesen). Erst der bestätigte Versand zählt für Nachfassen und "
                "Reaktionszeit und legt die Anfrage nach Erledigt ([[angebot_mail]]). <b>Serverbetrieb</b>: Status "
                "und Verlauf der Anfragen stehen in der Datenbank am Server (Dateien weiter in der Ablage); die "
                "vorhandenen Anfragen übernimmt das Programm einmal geprüft, die Ordner bleiben als Rückweg.",
                "Angebot per E-Mail: Versand erst nach Bestätigung; Serverbetrieb: Anfragen in der Datenbank"],
    ["0.9.614", "<b>Der Server rechnet nicht mehr</b> (Patrick 02.12.2026): STEP-/IGES-Messung, Vormessung neuer "
                "Anfragen, 3D-Vorschau, Abwicklung und Kalkulation laufen nur noch am Arbeitsplatz, auch im "
                "Serverbetrieb. Die Einstellung „lange Rechnungen am Server“ und das Fenster „Rechnen am Server“ "
                "sind weg, der Zwischenspeicher der Messung liegt immer neben der Datenbank dieses PCs. Am Server "
                "bleibt der Server-Dienst für Lebenszeichen, Anmeldeschutz, Server-Update und Datenübernahme (Aufgabe "
                "„Rohrlaser-Server Dienst“, Befehl <i>--server dienst-laufen</i>); Rechenaufträge nimmt er nicht an. "
                "Server-Setup und Server-Update bringen kein Messprogramm mehr auf den Server. Alte Reste (Tabellen, "
                "Ordner STEP-Cache und _Rechnen) bleiben liegen, bis ein Verwalter sie mit <i>--server altlasten "
                "--loeschen</i> nach einer Sicherung wegräumt ([[admin_server]]).",
     "Server rechnet nicht mehr, STEP-Messung und Kalkulation nur am Arbeitsplatz"],
    ["0.9.613", "<b>Supportpaket 02.12.: kein Lesemodus mehr durch Reste alter Versionen</b>: Nach dem Entpacken von "
                "0.9.608 über den alten Ordner blieb <i>update_netz…pyd</i> liegen, die Prüfung der Programmdateien "
                "meldete sie als fremd und das Programm lief im Lesemodus. Reste gelöschter Module zählen jetzt nicht "
                "mehr und werden beim Start und beim Update weggeräumt ([[lizenz]]). Schweißbaugruppe mit vielen "
                "Teilen öffnet schneller (Flächen an den Nähten nur, wenn eine Naht einen Verlauf hat; Kanten und "
                "Flächen schneller gerechnet, bitgleich). Voller Datenträger beim Merker steht ROT in der Diagnose. "
                "Prüfdialog und 3D der Baugruppe melden im Zeitwächter ihre Abschnitte.",
     "Kein Lesemodus durch Reste alter Versionen, Schweißbaugruppe schneller"],
    ["0.9.612", "<b>Server: nur Firmennetz, auch für Datenbank und Ablage</b>: Das Programm prüft jetzt auch die "
                "Verbindung zum Datenbank-Server, die Ablage am Server und das zweite Sicherungsziel vorher: liegen "
                "sie außerhalb des Firmennetzes, wird nicht verbunden. Der Server gibt Anmeldungen nie mehr für "
                "„alle“ oder öffentliche Netze frei (auch nicht aus einer alten Einstellung), der Assistent nimmt für "
                "die Firewall kein „Any“ mehr an, die Serversuche antwortet nur im Firmennetz, und die "
                "Serververwaltung warnt, wenn der Server-Rechner eine öffentliche Adresse hat. Das IT-Handbuch listet, "
                "was der Server von selbst tut (nichts davon geht nach außen) ([[it_freigabe]]).",
     "Server: Datenbank, Ablage, Sicherungsziel und Freigaben nur im Firmennetz."],
    ["0.9.611", "<b>IGES aus SolidWorks: Teile getrennt, Rohrbögen richtig</b>: Das Programm näht die Flächen einer "
                "IGES-Datei je IGES-Ebene (SolidWorks legt jedes Teil auf eine eigene Ebene). Sich berührende Teile "
                "wachsen nicht mehr zu einem Körper zusammen. Rohrbögen bleiben beim Nähen ein Bogen und werden als "
                "Biegerohr gemessen (vorher voller Ring, 5–11 Minuten ohne Maße). Bühler-Bühne: 397 Teile alle mit "
                "Maßen in knapp 10 Minuten statt 216 Mischkörpern in 22 Minuten.",
     "IGES je Ebene genäht, Rohrbögen als Biegerohr"],
    ["0.9.610", "<b>Abwicklungskern schneller und genauer</b>: Die STEP-Messung rechnet Flächeninhalt, Volumen und die "
                "Bewertung der Rohrenden nur noch einmal (reine Messzeit der 170 Prüfteile etwa 19 % kürzer, Ergebnisse "
                "in jeder Stelle gleich). Beim Rundrohr liegt jede Kontur jetzt exakt über den Kreis am Umfang (u = "
                "Radius × Winkel); eine Bohrung genau auf 0° steht bei 0 statt am Ende des Umfangs. Schnitte durch "
                "Freiform- und Ovalrohre rechnet OpenCascade jetzt genau nach: der Querschnitt ist in jeder Lage im "
                "Raum gleich und trifft den Sollwert (vorher bis 0,7 % daneben). Neu: Solltests aus Formeln und eine "
                "Drehprobe [[abwicklungskern]].",
     "Abwicklungskern schneller, Rundrohr exakt, Freiform-Schnitte genau"],
    ["0.9.609", "<b>Sofortige 3D-Vorschau beim STEP-Import</b>: Das Bauteil ist jetzt schon während der Messung in "
                "3D zu sehen, im Fenster <i>STEP-Import</i> und im STEP-Viewer. Ein eigener kleiner Prozess liest die "
                "Datei und zeigt zuerst ein grobes, dann ein feineres Modell, ohne dass der Blick springt (48 Teile: "
                "nach 1,5 s statt 6,2 s; 486 Körper: nach 8 s statt 58 s). Die Vorschau ist nur ein Bild: Messen ist "
                "darin gesperrt, alle Werte kommen weiter allein aus der Messung, und die Messwerte bleiben gleich. "
                "Wiederholte Importe holen die Vorschau aus dem Zwischenspeicher. Abschaltbar unter "
                "<i>Einstellungen → STEP-Import</i> [[step]].",
     "STEP-Import: 3D-Vorschau sofort, während gemessen wird"],
    ["0.9.608", "<b>Server-Zertifikate automatisch und sicher verwaltet</b>: Der Server legt seine Zertifikate im "
                "Unterordner <i>Zertifikate</i> des Server-Ordners ab (Zertifizierungsstelle 10 Jahre, "
                "Server-Zertifikat 5 Jahre, eigene Zertifizierungsstelle oder Firmen-PKI). Arbeitsplätze prüfen "
                "jetzt auch den Namen des Servers; der Server ergänzt beim Start seinen Rechnernamen und seine "
                "Adressen selbst, weitere mit <i>zertifikate --adresse</i>. Beim Verbinden ist der "
                "<b>Server-Code</b> Pflicht (Anfang des Fingerabdrucks, steht am Server). Die Serververwaltung "
                "zeigt den Zertifikatsstatus und warnt 90 Tage vor Ablauf; <i>zertifikate --erneuern</i> erneuert "
                "ohne Änderung an den Arbeitsplätzen. Die Konfigurationssicherung enthält die privaten Schlüssel "
                "nur noch verschlüsselt mit dem <i>Sicherungskennwort</i>. Verbindungsfehler nennen die Ursache "
                "(abgelaufen, Name fehlt, fremde Zertifizierungsstelle, Datei fehlt) ([[admin_server]]).",
     "Server-Zertifikate: Server-Code, Namensprüfung, Ablaufwarnung, Erneuern, verschlüsselte Schlüsselsicherung"],
    ["0.9.607", "<b>IGES aus SolidWorks wird wieder gelesen</b>: Eine IGES-Datei, deren Kopf mit „SolidWorks IGES "
                "file“ beginnt, galt wegen des Wortes „solid“ als STL-Netz und wurde abgelehnt. Jetzt wird zuerst das "
                "IGES-Format geprüft. Außerdem werden <b>Doppelflächen ohne Volumen</b> (doppelt geschriebene "
                "Ringflächen an Rohrenden) nicht mehr gemessen: sie stehen mit Hinweis in der Liste. Bei einer "
                "Edelstahl-Bühne mit 216 Körpern spart das etwa 4 Minuten [[importprofile]].",
     "SolidWorks-IGES wird gelesen; Doppelflächen ohne Volumen werden nicht gemessen."],
    ["0.9.606", "<b>STEP-Dateien der Problemteile im Supportpaket</b>: Beim Übernehmen aus dem STEP-Prüfdialog legt "
                "das Programm von jedem Teil, dessen Art von Hand geändert wurde oder das nicht messbar war, eine Kopie "
                "der STEP-Datei zur Seite (die neuesten 30, höchstens 200 MB). Beim Erstellen des Supportpakets fragt "
                "ein Haken <i>STEP-Dateien der Problemteile mitsenden</i> (Vorgabe an, abwählbar, weil es Kundendaten "
                "sind), damit die Fehler genau nachgestellt werden können [[support_paket]].",
     "Supportpaket: STEP-Dateien der Problemteile mitsenden"],
    ["0.9.605", "<b>Schweißbaugruppen: Automatik für jeden Arbeitsgang</b>: Bohren, Gewinde und Senken rechnen mit "
                "dem Preis je Stück der Zusatzarbeit, Fräsen aus Fläche und Abtrag, Oberflächen mit dem Preis je m² "
                "bzw. kg aus den Regeln, Montage und Verpacken aus Teilen und Gewicht. Zeit oder Preis von Hand (z. B. "
                "aus einem Lieferantenangebot) überschreibt die Automatik, der automatische Wert bleibt sichtbar; "
                "„Auf automatisch zurücksetzen“ im Fenster <i>Details …</i>. Verputzen ändert sich je Variante "
                "[[baugruppe_prozesskette]].",
                "Schweißbaugruppen: Automatik und Werte von Hand je Arbeitsgang"],
    ["0.9.604", "<b>Fehler aus dem Supportpaket vom 01.12.2026</b>: Ein Rundrohr mit Sattelschnitt (Ø101,6 × 2,11, "
                "Anschluss an ein großes Rohr) wurde im STEP-Import als <i>Drehteil, Sackbohrung</i> erkannt, weil die "
                "Innenbohrung im CAD aus einer langen und einer kurzen Fläche bestand. Jetzt zählt die Bohrung als "
                "Ganzes, das Teil bleibt Rohr [[drehfraesteile]]. Das Fenster <i>Material …</i> meldet seine Schritte dem "
                "Zeitwächter (ein Öffnen dauerte einmal 51 s ohne Hinweis wo), und die Diagnose misst die Dauer der "
                "Hintergrundaufgaben bis zu ihrem echten Ende statt bis zum Öffnen des Berichts [[diagnose]].",
     "STEP: Rohr mit Sattelschnitt nicht mehr als Drehteil; Diagnose und Zeitwächter genauer"],
    ["0.9.603", "<b>Keine Verbindung ins Internet, Updates nur aus der Update-Datei</b>: Das Programm verbindet sich "
                "nur noch mit diesem PC und dem Firmennetz. Updates für Arbeitsplatz, Server und Auslastung kommen "
                "nur aus einer signierten <i>.rlupdate</i>-Datei (USB-Stick, Netzlaufwerk) oder dem Update-Ordner im "
                "Firmennetz: <b>Hilfe → Update aus .rlupdate installieren …</b> oder die Datei auf das Update-Center "
                "ziehen. Vor dem Einspielen zeigt ein Prüfdialog Version, Signatur, Herausgeber, Erstellungsdatum, "
                "Komponente, Update-ID und Umfang. Die Suche beim Start, der Download-Knopf, der Browser-Link und "
                "„Aus dem Internet bereitstellen“ sind entfallen. <b>Server</b>: <i>Server aktualisieren …</i> "
                "nimmt nur noch eine Update-Datei, der Server prüft sie selbst noch einmal, sichert, tauscht unter "
                "einer Sperre (nie zwei Updates gleichzeitig) und stellt bei einem Fehler alles zurück; direkt am "
                "Server geht dasselbe mit <i>update --datei</i>. Ein <b>Netzschutz</b> weist jede Verbindung nach "
                "außen ab und schreibt sie ins Protokoll; abgeschaltet sind auch Live-Frachttarife, OCI-/Shop-"
                "Abfragen und Links ins Internet. Beim ersten Start werden alte Internet-Einstellungen einmal "
                "umgestellt. Programm, Hilfe und Update-Datei enthalten keine Download-Adressen mehr "
                "([[updates]], [[it_freigabe]]).",
     "Updates nur aus .rlupdate (Desktop, Server, Auslastung), keine Verbindung ins Internet, Netzschutz"],
    ["0.9.602", "<b>Schweißbaugruppen: Fertigungsvarianten und Fertigungsfolge</b>: Der neue Reiter "
                "<i>Fertigungsvarianten</i> rechnet eine Baugruppe als A geschweißt roh, B mit mechanischer "
                "Bearbeitung, C mit Oberfläche und D komplett nebeneinander, dazu eigene Varianten: Preis je "
                "Baugruppe, Abstand zu A, eigene Fertigung, Fremdleistung, Status und auf Knopfdruck der Preis bei "
                "1 bis 100 Stück. Erst <i>Für das Angebot übernehmen</i> legt eine Variante fest, ohne bleibt alles "
                "wie bisher. Arbeitsgänge haben eine Prozessgruppe und eine Reihenfolge mit Prüfung (z. B. Bohren "
                "nach der Beschichtung); eine Fremdleistung ohne Preis meldet sich, statt mit 0 € zu rechnen "
                "[[baugruppe_varianten]]. Neu im Fenster <i>Details …</i> je Arbeitsgang: Oberfläche mit €/m², €/kg, "
                "€/Stück oder Pauschale, Mindestbetrag je Los als Untergrenze, Transport, Maskieren, Preisstand; "
                "Mechanik mit Aufspannungen, Bedienanteil, Werkzeug und Prüfzeit; Vergleich intern gegen extern. "
                "Fläche von Hand, maskiert, innen und Stirnflächen in den Stammdaten; Ausführung im Angebotstext, "
                "Variantentabelle in der Angebotsakte, Nachkalkulation je Prozessgruppe "
                "[[baugruppe_prozesskette]].",
                "Schweißbaugruppen: Fertigungsvarianten A–D, Oberfläche, Mechanik, intern/extern"],
    ["0.9.601", "<b>Sicher erkannte Normteile werden im STEP-Import nicht mehr gemessen</b>: Jedes Teil bis 150 mm "
                "mit bekannter Norm im Namen bekommt nur noch Art, Hüllmaße, Volumen und 3D-Ansicht – jetzt auch "
                "Scheiben (DIN 125, DIN 127) und Sicherungsringe (DIN 471, DIN 472), die vorher voll als Blech "
                "gemessen wurden. Neu erkannt werden <b>Wälzlager an der Bezeichnung</b> (6204 ZZ, 6303-2RSH, "
                "UCFL204, Katalognamen von INA/FAG und SKF): Ringe, Dichtscheiben und Gehäuse stehen als sicheres "
                "Zukaufteil <i>Lager</i> in der Liste. Eine nackte Nummer (6204) reicht nicht. Eine Baugruppe mit "
                "870 Körpern ist damit in 15 statt 23 Minuten gemessen [[importprofile]].",
     "STEP-Import: sicher erkannte Normteile (auch Scheiben, Ringe, Lager laut Bezeichnung) werden nicht gemessen"],
    ["0.9.600", "<b>Alle Seiten im Angebot im selben Stil</b> wie Stangenbild und Nesting-Arbeitsplatz: "
                "<i>Zeiten &amp; Arbeitskosten</i>, <i>Zusatzarbeiten</i>, <i>Auswertung</i> und <i>Nachkalkulation</i> haben "
                "oben eine Kennzahlleiste (dieselben Zahlen wie bisher in den Summenzeilen), Erklärungen stehen als blaues "
                "Hinweisband, Tabellen ohne Zeilennummern mit linksbündigem Kopf und ohne Gitter; Positionen und "
                "Kalkulation behalten den Zeilenkopf zum Auf- und Zuklappen [[zeiten]] [[nachkalkulation]]. Die Rechnung "
                "ist unverändert.",
     "Seiten im Angebot einheitlich: Kennzahlleisten, Hinweisbänder, gleiche Tabellen"],
    ["0.9.599", "<b>3D-Schnittbearbeitung für alle Konturen, Zerschneiden an zusammengesetzten Enden</b>. Das "
                "Häkchen am Ende heißt jetzt <i>Ende in 3D</i> und ist auch ohne Gehrung wählbar, wenn die "
                "Schnittfläche in der STEP schräg steht (z. B. Schlitz mit parallelen Flanken in der Rundung eines "
                "Ovalrohrs): der Kopf schwenkt um den gemessenen Winkel, vorher war das Häkchen gesperrt bzw. ergab "
                "„Gehrung in 3D ohne Gehrungswinkel“. Die Spalte <i>3D</i> der Konturtabelle gilt für jede "
                "geschnittene Konturart mit Neigung längs/quer, nicht mehr nur für Bohrungen; bei einer Sonderkontur "
                "mit schräger Schnittfläche stellt sie zwischen Rand außen (3D) und Innenkante 90° (2D) um "
                "[[schneidweg_rechner]]. Ein Ende mit Nasen, Freistichen oder Schlitz bis zum Ende zählt in der "
                "Schneidvorschau und der Laserzeit als ein Schnitt: der Abfall im Schlitz wird zerschnitten (vorher "
                "wurde nur das erste Teilstück angesehen, es geschah nichts), die Konturen <i>Teil von Ende</i> "
                "laufen ohne eigenen Schritt und ohne Kopfheben mit. Ein langer Schlitz bis zum Ende bekommt zwei "
                "Trennschnitte: einen in der Mitte und einen direkt an seiner Mündung (Außenkante der Kontur). Jeder "
                "Trennschnitt hat einen eigenen Einstich (roter Punkt in der Vorschau), zusätzlich zum Einstich der "
                "Kontur selbst. Diese Einstiche zählen jetzt auch in der Anzahl mit: Editor, Schneidweg-Rechner und "
                "Kalkulation zeigen z. B. <i>9 Einstiche (7 Konturen und Enden + 2 Abfallschnitte/Mikrostege)</i>, "
                "ihre Einstichzeit steht im Posten Einstechen (vorher im Posten Abfall zerteilen, die Summe der "
                "Laserzeit ist gleich). In der Schneidvorschau ist jeder Abfallschnitt ein eigener Schritt mit Nummer "
                "und Leerweg direkt vor seiner Kontur; Mikrostege bleiben bei ihrer Kontur und zählen nur als "
                "Einstich. <b>Schneidfolge mit so wenig Drehungen wie nötig</b>: innerhalb der "
                "bestehenden Regeln (100 mm, lange Ausschnitte zuletzt) erst alle Konturen einer Seite, dann drehen; "
                "Anfangs- und Endschnitt stechen auf der Seite der ersten bzw. letzten Kontur ein. Am Beispielteil 2 "
                "statt 4 Drehungen.",
     "3D für alle Konturen und Enden mit schräger Schnittfläche; Abfall im Schlitz am Ende wird zerschnitten"],
    ["0.9.598", "<b>STEP-Import bei Rohren mit runden Ecken aus Punktlinien viel schneller</b>: Die Prüfung "
                "<i>Schnitt auf 0</i> baute das volle Profil bisher über eine Differenzrechnung. Bestehen die Ecken "
                "des Querschnitts aus sehr vielen kurzen Stücken (manche CAD-Systeme schreiben Eckradien so), dauerte "
                "das je Teil über eine halbe Stunde. Das Profil entsteht jetzt in einem Zug; eine Baugruppe aus dem "
                "Supportfall brauchte 37 Minuten und ist jetzt in unter 3 Minuten gemessen. Die Messwerte bleiben "
                "gleich [[null_schnitt]].",
     "STEP-Import: Rohre mit Ecken aus Punktlinien in Minuten statt über einer halben Stunde"],
    ["0.9.597", "<b>Server aktualisieren zeigt den Fortschritt</b>: Beim Laden der Update-Pakete steht im Fenster "
                "<i>Server aktualisieren</i>, wie viele MB schon geladen sind, statt die ganze Zeit 0 %. Der "
                "Server-Dienst meldet sich auch während eines langen Auftrags weiter (Update, große Messung); vorher "
                "zeigte die Serververwaltung in dieser Zeit fälschlich „Der Server-Dienst antwortet seit … min "
                "nicht“ [[admin_server]].",
     "Server-Update mit Fortschritt in MB, kein Fehlalarm „antwortet nicht“ während langer Aufträge"],
    ["0.9.596", "<b>Stangen und Nesting in einer Gestaltung</b>: Stangenbild-Übersicht, Detail, Abmessungs-Fenster "
                "und Nesting-Arbeitsplatz nutzen jetzt dieselbe <b>Stangentabelle</b> (Nr., Abmessung, Länge, "
                "Belegungsbalken, Teile, Belegt bis, Rest inkl. Greiferrest, Ausnutzung, Status; sortierbar, Suche, "
                "Abmessung, <i>Nur auffällige</i>) und dasselbe <b>Stangen-Detail</b> mit Kennzahlleiste und "
                "Teiletabelle [[stangenbild]]. Das Detail steht neben der Tabelle; das Fenster beim Überfahren mit der "
                "Maus und seine Einstellung entfallen. Der Nesting-Arbeitsplatz hat oben eine Kennzahlleiste mit "
                "Status-Marken, die Empfehlung als Hinweisband und seltene Aktionen unter <i>Weitere Aktionen</i> "
                "[[nesting]]. Ausnutzung grün ab 85 %, gelb ab 60 %. Rechnung und Nesting-Ergebnisse sind unverändert; "
                "die Übersicht ist bei 2.000 Stangen gut doppelt so schnell.",
     "Stangenbild, Abmessungs-Fenster und Nesting-Arbeitsplatz einheitlich: gleiche Stangentabelle und Detail"],
    ["0.9.595", "<b>Update-Center: Update-Datei herunterladen</b>. Bisher gab es im Programm keinen Weg zur Update-Datei "
                "<i>Rohrlaser-Update.rlupdate</i>. Der neue Knopf <b>Update-Datei herunterladen …</b> lädt den neuesten "
                "freigegebenen Stand herunter, prüft Prüfsumme und Signatur und speichert die Datei im gewählten "
                "Ordner (USB-Stick, Netzlaufwerk); danach lässt sie sich gleich einspielen. Ein abgebrochener Download "
                "wird fortgesetzt. Darunter steht derselbe Download als Link für den Browser [[update_center]].",
     "Update-Center: Knopf „Update-Datei herunterladen …“ (geprüft, mit Ordnerwahl) und Download-Link"],
    ["0.9.594", "<b>STEP-Import: Geometrieart, nicht prüfbare Konturen, alle Kanten im Viewer</b>. Die Importanalyse "
                "zeigt je Datei, ob sie echte Flächen (B-Rep), nur Facetten oder nur ein Dreiecksnetz enthält. "
                "Facettierte Dateien heißen <i>Maße netzbegrenzt</i> und sind nie mehr still <i>korrekt</i>; eine "
                "reine Netzdatei brachte die Messung zum Absturz und ist jetzt <i>nicht messbar</i> mit Hinweis "
                "[[geometriepruefung]]. Schnittkonturen, die die Fertigbarkeit nicht prüfen kann (offene Profile ohne "
                "Umriss, Schneidbarkeit 4), machen das Teil gelb mit „nicht vollständig prüfbar“ [[fertigbarkeit]]. "
                "Der STEP-Viewer hat ein Auswahlfeld für <i>Alle Kanten</i>, <i>Ungeprüfte Kanten</i> und <i>Kanten "
                "mit Warnung</i>; ein Klick auf eine Kante zeigt Kurvenart, Länge, Rolle und Toleranz.",
     "STEP: Geometrieart der Datei, Fertigbarkeit „nicht prüfbar“, Kantenebenen und Kanten-Inspektor im Viewer"],
    ["0.9.593", "<b>STEP-Import: jede Kante nachweisbar</b>. Für jedes Rohr legt die Messung zu jeder Kante der STEP "
                "einen Datensatz an (Kurvenart wie Kreis, Ellipse oder B-Spline, Länge, Flächen, Toleranz, Rolle). "
                "Die Importanalyse zeigt im Prüfprotokoll, ob alle Kanten erfasst sind, welche Kurvenarten vorkommen "
                "und wie genau die 3D-Linien der Konturen liegen; je Datei die Kanten laut STEP gegen die gelesenen "
                "[[geometriepruefung]]. Messwerte und Preise bleiben gleich.",
     "STEP: Kantenkatalog je Rohr (jede Kante mit Kurvenart, Rolle, Toleranz), Abdeckung im Prüfprotokoll"],
    ["0.9.592", "<b>Materialanfrage-Mail überarbeitet</b>: In Rohranfragen steht nie mehr die Artikelnummer des "
                "Kundenartikels, sondern – falls vorhanden – <i>Unsere Artikel-Nr.</i> des Einkaufsartikels der "
                "Rohrabmessung aus dem ERP-Import (auch in der Materialliste als PDF). Mit dem internen Einkauf "
                "kommt keine zweite Begrüßung mehr: die Anrede des Empfängers ersetzt die der Vorlage, auch ohne "
                "Komma. <i>Mit freundlichen Grüßen</i> entfällt, wenn Outlook seine Signatur einsetzt (die hat den "
                "Gruß schon). Bei Blechteilen wiederholt <i>für Artikel …</i> die Art.-Nr. nicht mehr "
                "[[materialanfrage]].",
     "Materialanfrage-Mail: EK-Artikelnummer statt Kundenartikel bei Rohr, eine Begrüßung, kein doppelter Gruß"],
    ["0.9.591", "<b>Mess-Tafel nennt Zeit und Kosten der Kontur</b>: Ein Klick im 3D auf eine Kontur oder ein Rohrende "
                "zeigt im Editor jetzt neben der Schnittlänge auch die <b>Bearbeitung</b> – Sekunden und € je Teil "
                "mit dem Anteil an der ganzen Bearbeitung, dieselben Zahlen wie im Strukturbaum "
                "[[ansicht_3d_bedienung]]. <b>STEP-Datei geändert?</b> Beim Einlesen merkt sich das Programm eine "
                "Prüfsumme der Datei; <i>STEP neu einlesen</i> sagt damit, ob die gemerkte Datei seitdem "
                "unverändert ist oder geändert wurde. Preise und Zeiten ändern sich dadurch nicht.",
     "Mess-Tafel zeigt Zeit und Kosten der angeklickten Kontur; STEP neu einlesen meldet geänderte Datei"],
    ["0.9.590", "<b>Konturen-Matrix erweitert</b> um Steckverbindungen aus der Praxis: T-Nase mit Hinterschnitt am "
                "Ende, T-Schlitz und Haken-Schlitz als Gegenstück, Bajonett-Schlitz mit Stufen, Lochbild mit vielen "
                "Bohrungen und Langlöchern, Zahnende – für alle sieben Profilarten gegen die STEP geprüft (116 "
                "Testteile). Gefunden und behoben: ein <b>L-Profil mit Nase oder Schlitz am Ende</b> wurde <i>Blech "
                "gekantet, 5 Kantungen</i> statt L-Profil [[profile]].",
     "Konturen-Matrix: Steckverbindungen, Bajonett, Lochbild für alle Profilarten; L-Profil mit Nase erkannt"],
    ["0.9.589", "<b>STEP in falscher Einheit wird sofort gemeldet</b>: Eine Datei, in der ein Rohr 60 × 40 mm als "
                "60 × 40 <i>Meter</i> steht, wurde bisher minutenlang gemessen und als plausibles Rohr "
                "60.000 × 40.000 mm gezeigt. Jetzt prüft der STEP-Import vor der Messung die Größe jedes Körpers: Ist "
                "er größer als alles, was gefertigt wird (über 10 m³ Material oder über 100 m Raumdiagonale), wird "
                "er nicht gemessen und steht rot im Prüfdialog mit dem Grund <i>Maße unplausibel: Hülle … mm, "
                "Einheit laut Datei: m – Einheit der Datei prüfen und neu exportieren</i>. Die Prüfdatei braucht "
                "damit 1 s statt 60 s. Echte große Teile sind nicht betroffen [[erkennung_ampel]].",
     "STEP in falscher Einheit (Maße in Metern): sofort rot mit Hinweis statt minutenlanger Messung"],
    ["0.9.588", "<b>Supportpaket komplett durchgesehen</b>: Die <b>Kundensuche</b> (<i>Kunde für das Angebot "
                "wählen</i>) hing bei rund 3.000 Kunden bis 50 Sekunden je Taste; jetzt sofort. Ursache war das "
                "Neu-Füllen von Tabellen mit Spaltenbreite nach Inhalt, das ist im ganzen Programm behoben "
                "[[kunden]]. Der <b>einfache Modus</b> direkt nach dem Öffnen eines Angebots meldet keinen Fehler "
                "mehr, sondern zeigt <i>Angebot wird geladen …</i>. Die Seite <b>Austausch</b> liest Angebots- und "
                "PPEASE-Ablage höchstens 30 Sekunden, neueste Ordner zuerst (vorher über zwei Stunden) [[austausch]]. "
                "Aus der Prüfsammlung: gewalzte <b>UPN</b> mit geneigten Flanschen sind U-Profile mit Normprofil, "
                "dickwandige Rohre werden nicht mehr <i>Drehteil, Sackbohrung</i> [[profile]]. "
                "<b>Konturen-Matrix</b>: jede Profilart (Rund-, Quadrat-, Rechteck-, Flachovalrohr, L-, U-Profil, "
                "Flachstahl) mit denselben kritischen Konturen gegen die STEP geprüft; Nasen mit Freistich am Ende "
                "liegen jetzt auch an L-, U-Profil und Flachstahl im Editor wie in der STEP (vorher 8–11 mm "
                "<i>Abweichung</i>, Freistiche der Flachstahl-Unterseite an der falschen Kante).",
     "Supportpaket: Kundensuche sofort, Austausch schneller, UPN erkannt, Konturen-Matrix für alle Profilarten"],
    ["0.9.587", "<b>Rechte Maustaste auf ein Angebot</b>: <i>ERP-Nummer eingeben …</i> speichert die "
                "Angebotsnummer aus dem ERP-System am Angebot; sie steht in der neuen Spalte <i>ERP-Nr.</i> der "
                "Angebotsübersicht, die Suche findet sie, und die Dokumentenablage nutzt dieselbe Nummer. Dazu "
                "<i>In Auftrag umwandeln (beauftragt) …</i> und <i>Absage mit Grund …</i> direkt im Menü, im "
                "Experten- und im einfachen Modus [[angebot_rechtsklick]]. Das Programm sagt jetzt überall "
                "<b>ERP</b> statt PPEASE; den eigenen Namen (z. B. PPEASE) tragen Sie unter <i>Einstellungen → "
                "ERP-Ablage → ERP-System: Name im Programm</i> ein [[ppease_ablage]].",
     "Rechtsklick: ERP-Nummer (eigene Spalte), In Auftrag umwandeln, Absage mit Grund; ERP-Name einstellbar"],
    ["0.9.586", "<b>Zusatzarbeiten-Vorschläge wieder lesbar</b>: In der Spalte <i>Gewinde · Zusatzarbeiten</i> standen "
                "bei einem Vorschlag nur noch ✓ und ✗ und davor <i>＋ …</i>, weil die Spalte nur für den Text "
                "eingepasst wurde und die Knöpfe ihm den Platz nahmen. Jetzt wird die Spalte samt ✓/✗ eingepasst und "
                "der Text nicht mehr umgebrochen, z. B. <i>＋ Feuerverzinken ?</i> ✓ ✗. Im Menü des gelben Knopfs "
                "<i>N Vorschläge</i> steht über <i>✓ für alle übernehmen</i> / <i>✗ für alle ablehnen</i> wieder fett "
                "der Name der Zusatzarbeit mit Teilen und Positionen (die Überschriften waren unsichtbar). Im einfachen Modus steht "
                "neben <i>Vorgeschlagene Arbeiten übernehmen</i>, was vorgeschlagen ist [[zusatz_erkennen]].",
     "Zusatzarbeiten-Vorschläge: Name wieder neben ✓/✗ und im Menü „für alle“ sichtbar, im einfachen Modus aufgelistet"],
    ["0.9.585", "<b>Ovalrohre aus der STEP vollständig</b> (Supportpaket): Ein als Flachoval, Halbflachoval oder "
                "Elliptisch erkanntes Rohr bekommt jetzt seine Abmessung (<i>FO 40x20x1,5</i>, <i>HFO …</i>, "
                "<i>EL …</i>), die der Import in den Stammdaten anlegt; vorher blieb das Profil leer. Beim Flachoval "
                "liegen Bohrungen, Ausschnitte und komplexe Enden im Rohr-Editor und im 3D genau wie in der STEP "
                "(vorher auf dem Hüllrechteck, bis 20 mm daneben), die 3D-Gegenprobe prüft es beim Übernehmen. "
                "Halbflachoval und Elliptisch zeigen im Editor das 3D der STEP [[ovalprofile]].",
     "Ovalrohre aus der STEP: Abmessung wird angelegt, Flachoval-Konturen im Editor wie in der STEP"],
    ["0.9.584", "<b>Das Nesting wendet Teile selbst</b>: Wo es besser ist, legt die Stangenoptimierung ein Teil mit "
                "Ende B vorn auf die Stange, z. B. teilen sich dann zwei Teile mit je einem geraden Ende einen Schnitt, "
                "Gehrungen legen sich ineinander oder ein Sattel wird zum Anschnitt statt zum Abschnittsschnitt "
                "(im Beispiel mit 16 Gehrungsteilen eine Stange weniger). Schnittplan und Werkstattpapiere zeigen "
                "<i>gewendet (Ende B vorn)</i>, die Auswertung die Ersparnis. Bewertet wird je Stange: passt, kein "
                "komplexer Abschnittsschnitt, wenig wenden, Material; Gewichte und Schalter unter Verschachtelung "
                "[[nesting_wenden]]. Positionen mit <i>Wenden erlaubt = nein</i> bleiben wie in der STEP. Im "
                "Rohr-Editor lässt sich Ende A je Teil wählen (automatisch, getauscht, wie in der Datei); die Wahl "
                "bleibt bei jedem Neu-Einlesen [[step_enden_editor]].",
     "Nesting wendet Teile selbst (Ende B vorn), Ende A/B je Teil im Editor wählbar"],
    ["0.9.583", "<b>3D-Ansicht und Nesting-Arbeitsplatz nur einmal offen</b>: Ein zweiter Klick, während das Fenster "
                "lädt oder rechnet, holt das offene nach vorn statt ein weiteres zu öffnen. Geschlossene Fenster geben "
                "ihren Speicher sofort frei; vorher blieben sie samt 3D-Szene bis zum Schließen des Angebots im "
                "Speicher (im Test rund 390 MB nach sechs Fenstern). Läuft das Programm zweimal und öffnen beide "
                "gleichzeitig eine 3D-Ansicht, schaltet das nicht mehr fälschlich auf die Software-Darstellung um.",
     "3D-Ansicht und Nesting nur einmal offen, Speicher nach dem Schließen frei"],
    ["0.9.582", "<b>Befunde aus dem Performance-Test</b>: Der Server-Dienst hält eine Verbindung zur Datenbank, statt "
                "bei jeder Runde zwei neue aufzubauen (vorher rund 1.400 Anmeldungen je Stunde und 15 MB "
                "Server-Protokoll am Tag). Die Messung <i>Programmstart</i> zählt die Zeit nicht mehr mit, in der ein "
                "Anmelde- oder Rückfragefenster auf eine Eingabe wartet. Angebotsliste, Reiterwechsel und der Abgleich "
                "mit dem Server melden ihre Schritte im Zeitwächter einzeln, und ein neuer Höchststand des "
                "Arbeitsspeichers nennt die Aktion dazu, damit langsame Stellen am eigenen PC sichtbar werden "
                "[[zeitwaechter]].",
     "Server-Dienst mit einer Verbindung; Startmessung ohne Wartezeit; genauere Zeit- und Speichermessung."],
    ["0.9.581", "<b>Ende A und Ende B unabhängig von der Lage in der Datei</b>: Die STEP-Messung macht das "
                "aufwändigere Ende zu Ende A (Gehrung, Schrägschnitt, Sattel oder Ausklinkung vor gerade); Ende B ist "
                "der Abschnittsschnitt. Bisher hing das davon ab, wie das Teil in der Datei lag (im Rotationstest 23 "
                "von 52 Lagen vertauscht). Beim Rundrohr ist eine ebene Schräge jetzt immer eine Gehrung. Konturen und "
                "Lage bleiben genau wie in der STEP; schon angelegte Positionen ändern sich nicht. Einstellung "
                "<i>Messung: Ende A/B</i> (geometrie oder datei wie bisher) [[step_enden]]. Neu sind Prüfwerte je Ende "
                "(Klasse, Tiefe, Vertrauen mit Grund): widerspricht sich die Erkennung, steht beim Teil ein Hinweis "
                "und der Prüfstatus ist „prüfen“ [[step_enden_pruefung]].",
     "Ende A/B aus der Geometrie: aufwändigeres Ende ist Ende A, unabhängig von der Lage in der Datei"],
    ["0.9.580", "<b>Serverbetrieb schneller beim Anlegen von Angeboten</b>: Ein neues Angebot an einem Platz verwirft "
                "nicht mehr die geladenen Stammdaten aller anderen Plätze (der Merker fürs Teilen zählte als "
                "Stammdatenänderung). Im Lasttest mit 10 Plätzen dauert <i>Angebot anlegen</i> 37 statt 269 ms. Der "
                "Lasttest mit einem einzigen Platz besteht jetzt (keine Notiz an sich selbst), und Server-Befehle ohne "
                "Adminrechte melden klar, wenn der Server-Ordner nicht lesbar ist [[admin_server]].",
     "Serverbetrieb: Angebot anlegen bei vielen Plätzen deutlich schneller, Lasttest mit 1 Platz"],
    ["0.9.579", "<b>Systemaudit: Rechte am Server nicht umgehbar</b>: Am zentralen Server greifen die Einzelrechte "
                "jetzt immer, auch bei Datenübernahme-Einstellungen; Tabellen, Trigger und Funktionen ändern nur "
                "noch Verwalter. Der Server selbst liest und schreibt die Programmdaten nie mehr als Superuser, so "
                "führt kein Weg über eigene Trigger zu vollen Rechten. Rechenaufträge laufen nur mit erlaubten "
                "Angaben und Dateien aus der Ablage, Übertragungen nur vom Login eines Verwalters. <i>status</i> "
                "meldet einen laufenden Server richtig, auch wenn der Datenordner nur für den Dienst lesbar ist "
                "[[admin_server]].",
     "Systemaudit: Serverrechte nicht umgehbar, kein Weg zum Superuser, Rechenaufträge geprüft"],
    ["0.9.578", "<b>Befunde aus dem Test des Serverbetriebs</b>: Im Serverbetrieb geht jede Ausgabe in die Ablage am "
                "Server, auch bei Angeboten aus der lokalen Zeit; ihr bisheriger Ordner kommt einmal mit (nichts "
                "überschrieben, lokal bleibt er), und <i>Lokale Daten auf den Server übertragen</i> kopiert die "
                "Angebotsordner gleich mit [[admin_server]]. Nimmt der Rechner-Dienst die Sicherung vor dem Update "
                "nicht an, sichert der Arbeitsplatz nach 2 Minuten selbst (geprüft) statt 10 Minuten zu warten und "
                "in den Lesemodus zu fallen; der Dienst macht seine Aufträge auch, wenn ein anderer Teil der Runde "
                "scheitert. Der Server-Assistent schützt Schlüssel und Zugangsdaten im Server-Ordner (nur SYSTEM, "
                "Administratoren, Dienst und Aufgaben-Konto) und prüft das im Funktionstest. Bricht die Verbindung zum Server während einer Aktion ab, kommt statt "
                "„Unerwarteter Fehler“ die Meldung <i>Verbindung zum Server unterbrochen</i> mit <i>Noch einmal</i>, "
                "<i>Weiter</i> und <i>Beenden</i>; Hintergrundarbeiten schreiben es nur ins Protokoll.",
     "Serverbetrieb: Ausgaben immer in die Server-Ablage, Notsicherung vor Update, Server-Ordner abgesichert, "
     "Meldung bei Verbindungsabbruch."],
    ["0.9.577", "<b>Update-Datei rund 40 % kleiner</b>: Die Pakete sind jetzt mit LZMA statt Deflate gepackt, gleiche "
                "Dateien von Hauptprogramm und STEP-Import liegen nur noch einmal darin, die Bilder der "
                "Bedienungsanleitung und Kurzanleitung sind mit Farbtabelle gespeichert (gleich gut lesbar, zusammen "
                "rund 75 MB kleiner), und PostgreSQL kommt ohne StackBuilder, Testprogramme und fremdsprachige "
                "Meldungstexte. <i>Rohrlaser-Update.rlupdate</i> schrumpft dadurch von etwa 465 MB auf rund 300 MB. "
                "Signatur und Prüfsummen werden wie bisher geprüft. Das erste Online-Update danach lädt einmal alle "
                "Pakete neu, danach wieder nur die geänderten [[update_center]].",
     "Update-Datei rund 40 % kleiner (LZMA, doppelte Dateien einmal, Anleitungsbilder mit Farbtabelle)"],
    ["0.9.576", "<b>Server vom Arbeitsplatz aus aktualisieren</b>: <i>Datei → Serververwaltung … → Status → Server "
                "aktualisieren …</i> (Verwalter). Der Server holt das signierte Online-Update selbst, sichert vorher "
                "seine Daten mit Rücksicherungsprobe, tauscht jede geänderte Programmdatei (auch über mehrere "
                "Versionen, nie auf eine ältere) und startet seinen Dienst neu; der Arbeitsplatz zeigt den "
                "Fortschritt und wartet auf die neue Version. Mit Entwickler-Ausweis zusätzlich <i>Update-Datei "
                "wählen …</i> (.rlupdate, am Server ebenso "
                "geprüft). Aufträge an den Server nimmt er nur von einem Login mit Verwalterrecht an.",
     "Neu: Server vom Arbeitsplatz aus aktualisieren (online; Update-Datei im Entwicklermodus)."],
    ["0.9.575", "<b>Lokale Daten per Knopf auf den Server</b>: Nach dem Verbinden mit dem Server bringt <i>Datei → "
                "Datenbank … → Lokale Daten auf den Server übertragen …</i> (nur Verwalter) alle bisherigen Daten "
                "dieses PCs ohne Export und ohne Befehl auf den Server, auch 200 und mehr Angebote. Ist der Server "
                "leer, kommt alles (Angebote, Kunden, Stammdaten, Einstellungen) in einer Transaktion hinüber und wird "
                "Tabelle für Tabelle verglichen; stehen dort schon Angebote, kommen die eigenen Angebote dieses PCs "
                "dazu, und eine schon vergebene Nummer wird nie überschrieben, sondern gemeldet. Der Server sichert "
                "vorher seinen Stand (Rückweg), das Fenster zeigt den Fortschritt je Angebot und am Ende einen "
                "Bericht. Einstellungen dieses Arbeitsplatzes und Benutzers (Ordner, Thema) bleiben die dieses "
                "Platzes und überschreiben nie die anderer.",
     "Neu: Lokale Daten per Knopf auf den Server übertragen (200+ Angebote, Fortschritt, Vergleich, Rückweg)."],
    ["0.9.574", "<b>Server-Setup, Befunde aus dem Echttest</b>: Lehnt Windows im Schritt <i>Aufgabenplanung</i> das "
                "Passwort ab, fragt <i>Wiederholen</i> Dienstkonto und Windows-Passwort neu ab (vorher lief die "
                "Wiederholung mit dem alten Passwort). Bei einem Microsoft-Konto weist der Assistent darauf hin, das "
                "Passwort des Microsoft-Kontos statt der PIN zu nehmen und <i>nur Windows Hello-Anmeldung</i> "
                "auszuschalten. Neu für Test- oder Einzelplatz: <i>Aufgaben nur bei Anmeldung</i>, ohne gespeichertes "
                "Passwort. Ein neues Server-Setup hält den Windows-Dienst <i>Rohrlaser-Datenbank</i> vor dem Kopieren "
                "an und startet ihn danach wieder (vorher <i>DeleteFile Code 5, Zugriff verweigert</i>). Der Assistent legt "
                "gleich die Programmdaten an (vorher fehlten die Server-Tabellen bis zur ersten Anmeldung im "
                "Programm), und <i>Zustand prüfen</i> verlangt ein Lebenszeichen des Server-Dienstes. Als Adresse schlägt er den "
                "Windows-Rechnernamen vor und prüft, ob sich jede Adresse auflösen lässt. <i>Mit dem Server "
                "verbinden …</i> unter <i>Datenbank</i> ist jetzt immer zu sehen und erklärt, dass vorher <i>Als "
                "Admin freischalten …</i> nötig ist. Bei einem Fehler führt <i>Angaben ändern …</i> zurück zu den Angaben "
                "und danach weiter ab dem misslungenen Schritt; der Assistent startet ohne neues Setup über Startmenü, "
                "Desktop oder <i>Server-Assistent.cmd</i>. Befehle <i>Server …</i> zeigen ihre Ausgabe jetzt immer (auch in "
                "<i>%TEMP%\\Rohrlaser-Server-Befehl.txt</i>), und die Sicherung vor <i>Daten importieren</i> im "
                "Serverbetrieb bricht nicht mehr an Server-Tabellen ohne Leserecht ab.",
     "Server-Setup: Passwort beim Wiederholen neu, Microsoft-Konto, Programmdaten, Lebenszeichen, Dienst beim Update"],
    ["0.9.573", "<b>Lizenz-Werkzeug im Design des Programms</b> (nur Patrick): folgt Windows hell oder dunkel, "
                "Erinnerung als lesbares Hinweisband statt hellem Text auf Orange, markierte Zeilen (abgelaufen, "
                "läuft ab, gesperrt) mit passender Schrift und Zeichen, Tabelle ohne Querscrollen, blauer Hauptknopf "
                "<i>Lizenz erstellen …</i>, seltene Aktionen unter <i>Weitere Aktionen</i> [[lizenz_werkzeug_fenster]].",
                "Lizenz-Werkzeug im Programm-Design, gut lesbar im Dunkelmodus"],
    ["0.9.572", "<b>Befunde aus Nesting- und Funktionstest</b>: Eine Stangenlänge über der max. Stangenlänge der "
                "Maschine meldet das Programm beim Eingeben. Haben Positionen einen FEHLER, zeigt das Kopfband rot "
                "<i>N Positionen mit FEHLER</i> statt <i>Optimiert</i>, die Marge rot mit <i>(unvollständig)</i> und "
                "<i>⚠ Angebot (PDF)</i>. Der Verkaufspreis im Kopf ist jetzt genau die Summe im Angebots-PDF "
                "(Stückpreise auf Cent, Differenz unter <i>Rundung</i>); Auftragsbestätigung und Auftrag übernehmen "
                "dieselben Positionspreise. Ist ein PDF noch geöffnet, speichert das Programm unter <i>… (2).pdf</i>. "
                "Nach <i>Beauftragt</i> nennen die Fenster ihren Schritt. Im Nesting-Arbeitsplatz heißt es "
                "<i>bewiesen optimal: 10 Stangen sind das Minimum</i>, der Lademinimum-Hinweis nennt alle Stangen; "
                "<i>Meldungen (N neu)</i> zählt nur neue Meldungen. Preisleiter: Untergrenzen vor Skonto; Zielpreis "
                "genau getroffen. Fracht: mehr als 10 Pakete (Einstellung) gehen auf Europalette; die Zone des "
                "Absenders heißt <i>Abgangszone</i>; Versandart <i>Paket</i> stellt im Frachtrechner auf Kartons um; der "
                "Preisvergleich sagt, welcher Tarif übernommen wird und was günstiger wäre; Packmittel haben "
                "Richtpreise (Europalette 15 €). Materialanfrage: E-Mail-Datei nur speichern, Gruß am Ende.",
     "Warnung Stange zu lang, Kopfband rot bei FEHLER, eine Summe in Kopf/PDF/Auftrag, gesperrtes PDF, klare "
     "Schritte nach Beauftragt, Nesting-Texte, Preisleiter mit Skonto, Palette statt vieler Pakete"],
    ["0.9.571", "<b>Befunde aus dem Oberflächentest</b>: Aufträge im Status <i>Ausgeliefert</i> oder "
                "<i>Abgeschlossen</i> zählen nicht mehr in Auslastung und Terminrisiko (auch auf der Startseite). "
                "Die Kachel <i>Gewinn</i> in der Kalkulation zeigt dieselbe Marge vom Warenwert wie Kopf und "
                "Seitenleiste. In der Angebotsliste heißt die Spalte <i>Status</i> jetzt <i>Kalkulation</i> (Stand "
                "der Kalkulation), der Vorgang steht wie bisher in <i>Vorgang</i>. Drei- und vierzeilige Spaltenköpfe "
                "werden ganz gezeigt; Einstellungen, Austausch und Wiedervorlage schneiden keine Texte mehr ab, Textfelder in den Einstellungen nutzen den freien Platz und Listen sind so hoch wie ihr Inhalt; "
                "Frachtkosten und Zukaufartikel haben denselben Rand wie die übrigen Bereiche, und ohne Empfänger-PLZ "
                "steht keine Versandzone mehr da. Für die IT: <i>--step DATEI … --ergebnis DATEI</i> prüft den "
                "STEP-Import ohne Fenster und schreibt das Ergebnis als JSON.",
     "Auslastung ohne abgeschlossene Aufträge, eine Marge überall, Spalte Kalkulation, Köpfe und Texte ganz lesbar, "
     "STEP-Prüfung ohne Fenster"],
    ["0.9.570", "<b>Entwickler-Anmeldung ohne USB-Stick</b>: Der Entwickler-Ausweis ist jetzt im Programm "
                "eingebaut. Der Entwickler meldet sich an jeder Installation, auch nach einer Neuinstallation, nur mit "
                "seinem Passwort an. Im Programm steht dafür kein Passwort, nur der verschlüsselte und signierte "
                "Ausweis.", "Entwickler-Anmeldung an jeder Installation ohne USB-Stick"],
    ["0.9.568", "<b>Server-Setup</b> ([[admin_server]]): Das Programmpaket bringt jetzt ein PostgreSQL mit "
                "Verschlüsselung (OpenSSL) mit. Das bisherige konnte keine Verschlüsselung, dadurch brach die "
                "Einrichtung des zentralen Servers bei Schritt 2 ab. Fehlt sie trotzdem einmal, sagt das Programm "
                "das klar, bevor es etwas anlegt. Ein abgebrochener erster Start wird beim nächsten Lauf im selben "
                "Server-Ordner fertig angelegt. Gibt es die Gruppe für die Freigabe nicht (Rechner ohne Domäne), "
                "gibt der Assistent die Ablage für angemeldete Benutzer frei statt abzubrechen, und er warnt, wenn "
                "das Netz als „Öffentlich“ eingestuft ist. Außerdem: kein Fehlereintrag mehr beim Beenden für ein "
                "Update.",
     "Server-Setup: PostgreSQL mit Verschlüsselung, Einrichtung bricht nicht mehr ab."],
    ["0.9.567", "<b>Installation des Servers</b> ([[admin_server]]): Arbeitsplätze finden den Server im Netz "
                "(<i>Im Netz suchen</i> bzw. Adresse prüfen), sehen Fingerabdruck und Version, bekommen einen Namen und "
                "testen die Verbindung vor der Anmeldung. Der Einrichtungs-Assistent am Server kennt die Arten Standard, "
                "Benutzerdefiniert, Erweitert und Update, prüft am Ende alles wie ein Arbeitsplatz, fasst jeden Schritt "
                "zusammen und wiederholt nach einem Fehler ab genau diesem Schritt. Deinstallieren sichert zuerst und "
                "lässt die Daten stehen. <b>Update des Servers</b>: umgestellt wird nur nach einer guten, frischen "
                "Sicherung (sonst macht der Server-Dienst sie zuerst), jedes Update steht im Serverprotokoll, und "
                "<i>rollback</i> am Server holt den Stand vor dem Update zurück. Für die IT gibt es neben dem "
                "IT-Handbuch fünf Handbücher: Server-Installation, Arbeitsplatz, Administration, Fehlersuche und "
                "Notfall.",
     "Server im Netz finden, Assistent mit Varianten, Funktionstest und Wiederholen, sichere Deinstallation; "
     "Update nur mit Pflichtsicherung, Protokoll und Rückweg."],
    ["0.9.566", "<b>Serververwaltung</b> ([[admin_server]]): Verwalter sehen unter <i>Datei → Serververwaltung …</i> "
                "den Zustand des Servers (CPU, Arbeitsspeicher, Platte, Laufzeit, Datenbank, Sicherung), alle Benutzer "
                "mit letzter Anmeldung und Sperren, die Sitzungen mit Abmelden, die Anmelde-Historie, alle "
                "Arbeitsplätze mit Version und Problemen (umbenennen, deaktivieren), Protokolle nach Bereich und die "
                "Sicherungen mit <i>Jetzt sichern</i>, das der Server-Dienst sofort ausführt.",
     "Neues Fenster Serververwaltung für Verwalter: Status, Benutzer, Sitzungen, Arbeitsplätze, Protokolle, Sicherungen."],
    ["0.9.565", "<b>Server-Kern im Dauerbetrieb</b> ([[admin_server]]): Die zentrale Datenbank nimmt Anmeldungen "
                "nur noch aus dem Firmennetz an, der Verwalter-Login nur am Server-Rechner selbst. Nach 5 falschen "
                "Passwörtern sperrt der Server das Kürzel (nach 20 die Adresse) für 1 bis 60 Minuten, ohne zu "
                "verraten, ob ein Passwort stimmt. Verwalter sehen alle Sitzungen und können einen Mitarbeiter "
                "abmelden; sein Programm schließt sich mit Hinweis. Der Server-Dienst meldet CPU, Arbeitsspeicher, "
                "Plattenplatz und Laufzeit, die Datenbank läuft auf Wunsch als Windows-Dienst mit Neustart nach "
                "Absturz; der Einrichtungs-Assistent richtet beides mit ein.",
     "Server: nur Firmennetz, Sperre nach Fehlversuchen, Sitzungen abmelden, Systemwerte, Windows-Dienst."],
    ["0.9.564", "<b>Entwickler-Übersicht</b> ([[benutzer_rollen]]): Nach der Anmeldung mit dem Entwickler-Ausweis "
                "gibt es das Menü <i>Entwickler</i> mit der Übersicht (Strg+Alt+E): Programmversion, Datenbank, "
                "Server, Sitzungen, Arbeitsplätze, Lizenzen mit Modulen, Konten, Rechte je Rolle, Protokolle und "
                "Übernahme der Benutzer, ohne Passwörter. Eine abgelaufene oder fehlende Lizenz blockiert den "
                "Entwickler nicht mehr. Ein hinterlegter Ausweis ist gegen Ändern gesichert (einmal neu hinterlegen), "
                "und auch im Lesemodus zählen Fehlversuche weiter. Im Lizenz-Werkzeug stellt <i>Entwickler-Ausweis "
                "…</i> den Ausweis direkt auf den USB-Stick aus oder, mit <i>Für das Programm</i>, zum Einbauen ins Programm: "
                "dann reicht an jeder Installation das Passwort, ohne Stick ([[lizenzen2_werkzeug]]).",
     "Entwickler-Übersicht, Entwickler-Ausweis im Lizenz-Werkzeug, Sicherheit der Anmeldung verbessert."],
    ["0.9.563", "<b>Rechte im Programmkern</b> ([[benutzer_rollen]]): Jede Änderung an den Daten prüft das "
                "Einzelrecht des angemeldeten Benutzers, nicht nur die Oberfläche (Knopf, Menü, Kürzel, Import). "
                "Ohne Recht kommt eine Meldung mit dem Namen des Rechts und ein Eintrag im Sicherheitsprotokoll. "
                "Niemand gibt sich selbst mehr Rechte; geänderte Rechte gelten sofort; nach dem Abmelden nur sehen. "
                "Die alte Rechtetabelle der Bereiche liest jetzt dieselben Einzelrechte."
                " "
                "<b>Lizenz und Arbeitsplätze</b> ([[admin_rechte]], [[lizenzen2_werkzeug]]): Lizenzen 2.0 "
                "können die Zahl gleichzeitig angemeldeter Benutzer begrenzen, die Kulanz nach Ablauf festlegen, als "
                "Testlizenz gelten und nur an produktiven oder nur an Testinstallationen gelten. Neue Benutzer- und "
                "Testlizenzen gibt es nur noch als Lizenz 2.0, alte Lizenzdateien gelten weiter. Auf der Seite "
                "<i>Arbeitsplätze und Rechte</i> lässt sich ein Rechner sperren (dort meldet sich niemand mehr an) "
                "und die Installation als Produktiv oder Test kennzeichnen; das Anmeldefenster zeigt Installation, "
                "Arbeitsplatz und Lizenzstand, Testinstallationen mit orangem Rahmen. Mit Server prüft der Server die "
                "Einzelrechte selbst (eigene Rechtegruppen je Recht, auch an der Oberfläche vorbei), und der "
                "Entwickler meldet sich dort mit seinem Ausweis an (Einmal-Passwort für 12 Stunden über den Rechner "
                "am Server, [[mehrere_arbeitsplaetze]]).",
     "Rechte im Programmkern und am Server, Arbeitsplatz sperren, Lizenz 2.0 mit Benutzerzahl und Testlizenz."],
    ["0.9.562", "<b>Hauptbereiche und Editoren aufgeräumt</b> ([[dialog_rahmen]]): In <i>Versand</i> stehen nur noch "
                "Palettenschein, Verladebereit und Versendet als Knöpfe, in <i>Fertigung</i> Etiketten, Scannen und "
                "Auslastung; alles andere (Verladeliste, Lieferdatum, Archivieren, Stangen melden, Restplan, Teil "
                "suchen, Fertigungslos, Materialbedarf …) unter <i>Weitere Aktionen</i>. In allen Editoren ist die "
                "Hauptaktion unten blau (<i>In Position übernehmen</i>, <i>OK</i> …); Umwandeln und Auflösen (Satz in "
                "3D, Satz, Schweißbaugruppe) sowie DXF und Zeichnung im Blech-Editor stehen unter <i>Weitere "
                "Aktionen</i> (DXF und Zeichnung auch im Menüband unter Ausgabe). Im Rohr- und Blech-Editor wachsen "
                "die Seitenleisten auf großen Bildschirmen mit: Merkmalsnamen und Eigenschaften sind ganz lesbar. Es "
                "fällt keine Aktion weg.",
     "Hauptbereiche und Editoren: Hauptaktion blau, Seltenes unter Weitere Aktionen."],
    ["0.9.561", "<b>Alle Dialoge mit Inhalt im neuen Rahmen</b> ([[dialog_rahmen]]): Der Aufbau aus 0.9.558 (oben Titel "
                "und Erklärung, Aktionen über der Tabelle, Seltenes und Folgenreiches unter <i>Weitere Aktionen</i>, "
                "unten rechts Hauptaktion und Schließen) gilt jetzt für alle Dialoge mit Tabelle, Liste, Text oder "
                "Reitern, z. B. Prüfregeln, KI-Zentrale und Produktionsdaten-Intelligenz. Kurze Rückfragen, Meldungen "
                "und die Editoren bleiben wie sie sind.",
     "Neuer Dialog-Rahmen in allen Dialogen mit Inhalt."],
    ["0.9.559", "<b>Neues Anmeldefenster und Benutzer wechseln</b> ([[benutzer_rollen]]): Sobald ein Benutzer ein "
                "Passwort oder eine PIN hat, meldet sich beim Start jeder an. Der zuletzt angemeldete Benutzer ist "
                "vorgewählt (gemerkt wird nur sein Kürzel), niemand wird automatisch angemeldet. Auf Wunsch fragt das "
                "Programm zusätzlich einen Einmalcode aus der Authenticator-App ab. <i>Datei › Benutzer wechseln</i> "
                "(Strg+Alt+W) schließt offene Fenster mit Rückfrage und meldet ab; nach 30 Minuten ohne Eingabe "
                "sperrt das Programm, weiter nur mit dem eigenen Passwort (sofort: Strg+Alt+L). Fehlversuche bremsen "
                "die Anmeldung auch über einen Neustart hinweg. Der Entwickler meldet sich mit einem signierten "
                "Ausweis vom USB-Stick an (ohne eingebautes Passwort, ohne Rechnerbindung); der alte Zugang mit "
                "festem Prüfwert ist entfernt. Im Hintergrund: eigene Tabellen für Sitzungen, Anmeldeversuche, "
                "Arbeitsplätze und Sicherheitsprotokoll; beim ersten Start sichert das Programm die Datenbank und "
                "übernimmt jeden Benutzer mit genau seinen bisherigen Rechten ins neue Rollenmodell.",
     "Neues Anmeldefenster, Benutzer wechseln, Sperre nach 30 Minuten ohne Eingabe."],
    ["0.9.558", "<b>Dialoge einheitlich aufgebaut</b> ([[dialog_rahmen]]): Lernzentrale, Angebots-Cache, "
                "Automatik-Protokoll, Preis-Simulator, Diagnose, Sicherung wiederherstellen, Archiv, Referenzangebote "
                "und Kostentreiber haben oben Titel und Erklärung, darüber die Aktionen für markierte Zeilen "
                "(höchstens drei, der Rest unter <i>Weitere Aktionen</i>, Folgenreiches abgesetzt am Ende) und unten "
                "rechts Schließen bzw. die Hauptaktion. Keine Aktion fällt weg.",
     "Dialoge mit Titelkopf, Aktionen über der Tabelle, Schließen unten rechts."],
    ["0.9.557", "<b>Einfacher Modus 2.0</b>: Der Einfache Modus ist ruhiger und führt jetzt in fünf Schritten in der "
                "Reihenfolge der Arbeit: <i>Anfrage und Kunde</i> (Kundensuche mit Vervollständigung, neuer Kunde "
                "direkt im Schritt, Projekt, Ansprechpartner, Zeichen, Lieferzeit), <i>Bauteile</i>, <i>Material und "
                "Fertigung</i> (Werkstoff mit Suche, Preis in der Zeile, Maschine, Zusatzarbeiten, Fracht aufklappbar), "
                "<i>Kalkulation</i> (Kennzahlleiste, Preisbalken, Preis je Position, Marge) und <i>Angebot</i> "
                "(Zusammenfassung, Prüfliste und Vorschau der ersten PDF-Seite im Programm). Die Schrittleiste zeigt "
                "je Schritt ✓ oder !, der Status-Chip im Kopf sagt „Bereit zur Ausgabe“ oder was fehlt, rechts steht "
                "die Zusammenfassung mit Angebotssumme, Marge und offenen Punkten (auf kleinen Bildschirmen als "
                "Zeile). Alles im Designsystem „Klar“, normale Knopfgrößen, Hilfe über „?“. Rechenkern und "
                "Pro-Modus sind unverändert ([[einfacher_modus]]).",
     "Einfacher Modus 2.0: fünf Schritte vom Kunden bis zur PDF-Vorschau, Stand je Schritt ([[einfacher_modus]])."],
    ["0.9.555", "<b>X in Dialogen schließt wieder</b> ([[support_paket]]): Unter Windows war das Schließen-X in fast "
                "allen Dialogen grau und ohne Wirkung. Beim Entfernen des ?-Knopfs fiel der Schließen-Knopf mit weg. "
                "Jetzt hat jeder Dialog wieder ein aktives X, Minimieren und Maximieren bleiben. Außerdem gibt das "
                "Programm geschlossene Dialoge wieder frei, statt sie bis zum Programmende im Speicher zu halten, "
                "und <i>Diagnose</i>, <i>Zwischenspeicher</i> und <i>Referenzen prüfen</i> öffnen nicht mehr doppelt, "
                "sondern holen das offene Fenster nach vorn. Wird ein Dialog minimiert, der das Programm "
                "solange sperrt, geht das Hauptfenster mit in die Taskleiste und kommt beim Öffnen zusammen mit "
                "dem Dialog zurück, statt gesperrt stehen zu bleiben.",
     "X in Dialogen wieder aktiv; Dialoge öffnen nicht doppelt."],
    ["0.9.554", "<b>Server-Setup mit Einrichtungs-Assistent</b> (Serverversion): <i>NexTube-Server-Setup.exe</i> "
                "installiert das Programm auf dem Server-Rechner und startet einen Assistenten. Er fragt Server-Ordner, "
                "Firma, Adressen, ersten Administrator, Firewall, Freigabe der Ablage, Sicherungszeiten, NAS-Ziel und "
                "Dienstkonto ab und richtet alles in einem Durchgang ein, inklusive erster Sicherung mit Probe. Am Ende "
                "zeigt er Zugangsdatei und Fingerabdruck. Ein neues Server-Setup stoppt den Server, tauscht das "
                "Programm und startet ihn wieder.",
     "Server-Einrichtung ohne Befehle in der Eingabeaufforderung."],
    ["0.9.553", "<b>Serversicherung lückenlos</b> (Serverversion): Jede Sicherung enthält jetzt auch die Ablage und die "
                "Server-Einstellungen (Zertifikate, Zugangsdatei). Mit <i>sicherungsziel --pfad</i> geht jede gute "
                "Sicherung zusätzlich auf ein NAS, Datei für Datei per SHA-256 geprüft. Gesichert wird um 12:30 und "
                "22:30 Uhr; war der Server aus, wird nachgeholt. Aufbewahrt werden 14 Tage, 8 Wochen und 12 Monate. "
                "<i>zurueckholen</i> holt die Ablage mit zurück, <i>--mit-zertifikat</i> stellt einen neuen Server "
                "komplett her. Ergebnisse stehen im Windows-Ereignisprotokoll. Neu: <i>IT-Handbuch_Server.pdf</i>.",
     "Sicherung übersteht Bedienfehler, Plattenausfall und neuen Server-Rechner."],
    ["0.9.552", "<b>Neues Logo auch in Windows</b>: Nach dem Update zeigte Windows in den Eigenschaften der "
                "Programmdatei, im Explorer und in der Taskleiste noch das alte Symbol, weil Windows Symbole je Datei "
                "zwischenspeichert. Beim ersten Start einer neuen Version meldet NexTube Windows die geänderte "
                "Programmdatei und lässt die Symbole neu einlesen (ohne Adminrechte). Eine angeheftete Verknüpfung "
                "zeigt das neue Logo spätestens nach dem nächsten Anmelden.",
     "Logo NexTube auch in Eigenschaften und Taskleiste."],
    ["0.9.551", "<b>Menü › Hilfe und Ansicht bleiben vollständig</b>: Nach dem ersten Öffnen von <i>Menü › Hilfe</i> "
                "waren alle Hilfe-Punkte weg und das Untermenü verschwand; dabei gingen auch Punkte aus <i>Ansicht</i> "
                "verloren (z. B. <i>Einfacher Modus</i>), und der Knopf <i>⇄ Experten-Pro-Modus</i> meldete einen "
                "unerwarteten Fehler. Das Menü baut jetzt um, ohne Punkte zu löschen. Das Support-Paket enthält neu "
                "<i>fenster.txt</i> (offene Fenster, aktives Menü, Knöpfe der Titelleiste).",
     "Menü › Hilfe funktioniert dauerhaft; Umschalten Einfach/Experte ohne Fehler."],
    ["0.9.550", "<b>Hilfe und Tooltips unter Windows repariert</b> ([[vorgaben]]): Tooltips und die Hilfe im Modus "
                "<i>nur Tooltip</i> standen ohne Rand in der Fensterfarbe da und zeigten oft nur die erste Zeile, "
                "Reste blieben über Tabellen stehen. Jetzt mit Rand und Innenabstand im Theme, immer ganz, lange Texte "
                "umgebrochen; ein Klick auf <b>Hilfe</b> zeigt den Text sofort. Knöpfe, Haken und Auswahlfelder "
                "(z. B. <i>＋ Neue Zusatzarbeit …</i>, <i>STEP-Dateien in den Ordner des Angebots kopieren</i>) "
                "erscheinen nicht mehr losgelöst über dem Hauptfenster.",
     "Hilfe/Tooltips vollständig, keine losgelösten Knöpfe mehr über dem Fenster."],
    ["0.9.549", "<b>Zusatzarbeiten: Zeit aus dem Preis</b> ([[zusatz_global]]): Eigene Zusatzarbeiten an der Position "
                "ohne Zeitaufwand in der Verwaltung bekommen ihre Zeit aus Preis ÷ Stundensatz (Einstellung "
                "<i>Zusatzarbeiten: Stundensatz für die Zeit</i>, Vorgabe 60 €/h). Die Zeit steht unter Zeiten und im "
                "Arbeitsplan; Fremdleistungen bleiben ohne Zeit, Preise ändern sich nicht.",
     "Eigene Zusatzarbeiten: Zeit aus Preis ÷ Stundensatz."],
    ["0.9.548", "<b>NexTube Auslastung 3.14.0 baut wieder</b>: Das eigene Programm Rohrlaser-Auslastung.exe nimmt aus "
                "der Kalkulation nur noch die Teile mit, die es braucht (Datenspeicher, Lizenz, Design, Update); "
                "Server- und Rechenteile der Kalkulation bleiben draußen.",
     "Auslastung-Paket wieder schlank (nur benötigte Teile der Kalkulation)"],
    ["0.9.547", "<b>Rohrlaser Auslastung 3.14.0 heißt jetzt NexTube Auslastung</b>: eigenes Icon, Name im Fenster, "
                "Lizenzprotokoll und Prüfung des Moduls Auslastung aus Lizenz 2.0 (ohne das Modul nur ansehen). "
                "Programmdatei, Datenordner und Online-Update bleiben gleich.",
     "Auslastung 3.14.0 heißt NexTube Auslastung (Icon, Lizenzprotokoll, Modul Auslastung)"],
    ["0.9.546", "<b>Serverversion (Stufe 6): Serversicherung mit Rücksicherungsprobe</b>: <i>--server sichern</i> "
                "(täglich per Aufgabenplanung) sichert den Server mit festem Stand und spielt jede Sicherung zur Probe "
                "wieder ein; nur eine Sicherung, die Zeile für Zeile gleich zurückkommt, gilt als gut. Jeder "
                "Arbeitsplatz zeigt unter <i>Datei → Datenbank …</i> die letzte Sicherung, Verwalter werden gewarnt, "
                "wenn sie fehlt, älter als 36 Stunden ist oder die Probe fehlschlug. <i>--server zurueckholen</i> "
                "setzt den Server geprüft auf eine Sicherung zurück (auch auf einen neuen Server-Rechner, mit allen "
                "Zugängen); <i>--server aufgaben</i> richtet Start, Rechner und tägliche Sicherung in der "
                "Windows-Aufgabenplanung ein ([[admin_server]]).",
     "Serverversion Stufe 6: Serversicherung mit Rücksicherungsprobe, Zurückholen, Aufgabenplanung"],
    ["0.9.545", "<b>Serverversion (Stufe 5): bisherige Daten verlustfrei in den Server, Lastprobe</b>: Am "
                "Server-Rechner übernimmt <i>--server uebernehmen</i> eine Export-Datei oder Sicherung des Haupt-PCs "
                "in einer Transaktion und vergleicht danach jede Tabelle Zeile für Zeile mit der Datei; weicht etwas "
                "ab, kommt der vorherige Stand zurück. Kopien der Angebote von Kollegen werden deren Angebote, der "
                "Server sichert seinen Stand vorher. <i>--server dazunehmen</i> holt die eigenen Angebote weiterer "
                "PCs dazu, <i>--server vergleichen</i> prüft nur. <i>--server lasttest</i> lässt 25 Arbeitsplätze "
                "gleichzeitig arbeiten und zeigt die Antwortzeiten ([[admin_server]]).",
     "Serverversion Stufe 5: Übernahme der bisherigen Daten mit Zeilenvergleich, Lastprobe mit 25 Plätzen"],
    ["0.9.544", "<b>Serverversion (Stufe 4b): Zusammenarbeit am Server</b>: <i>An Kollegen übergeben</i>, "
                "<i>Übernahme anfragen</i> und <i>Notiz an Kollegen</i> laufen im Serverbetrieb direkt über die "
                "Datenbank: der Kollege ist sofort der Bearbeiter, Meldungen und Rückfragen kommen innerhalb von 15 "
                "Sekunden an, Notizen sind an jedem Arbeitsplatz des Empfängers gleich erledigt. <i>Meine Angebote</i> "
                "zeigt die Angebote, deren Bearbeiter man ist; die Kollegen sind die Zugänge am Server. Anfragen aus "
                "E-Mails lassen sich wie im Ordnerbetrieb zuweisen ([[admin_server]]).",
     "Serverversion Stufe 4b: Übergeben, Übernahme anfragen, Notizen, Meine Angebote und Zuweisen am Server"],
    ["0.9.543", "<b>Serverversion (Stufe 4): Rechnen am Server</b>: Große STEP-Importe und die Vormessung neuer "
                "Anfragen rechnet im Serverbetrieb der Rechner am Server (am Server-Rechner mit <i>--server rechnen"
                "</i> starten). Das Ergebnis liegt im gemeinsamen Zwischenspeicher der Messung in der Ablage am "
                "Server: einmal gemessen, an jedem Platz sofort da, mit demselben Ergebnis wie am Platz. Ohne "
                "Rechner oder wenn er ausgelastet ist, misst der Arbeitsplatz selbst. Einstellung <i>Serverbetrieb: "
                "lange Rechnungen</i> (automatisch, am Server, an diesem Arbeitsplatz) ([[admin_server]]).",
     "Serverversion Stufe 4: lange STEP-Messungen am Server, gemeinsamer Mess-Zwischenspeicher"],
    ["0.9.542", "<b>Neues Designsystem, Schritt 4 und 5</b>: Das Fenster <i>Material je Abmessung</i> zeigt oben eine "
                "Kennzahlleiste und rechts zur markierten Abmessung Meterpreis mit Herkunft, Gewicht, Einkauf, "
                "Verschnitt, Stangen und die Ausnutzung als Balken mit Ampel, dazu Schnittplan, Preise und "
                "Lieferantenvergleich. <b>Einstellungen</b>: Kopf mit Erklärung, <i>Grund · Erweitert · Experte</i> als "
                "Knopfreihe, Seitentitel groß. Jeder Bereich (Angebote, Aufträge, Versand …) beginnt mit einer "
                "Kopfzeile mit Name und kurzer Erklärung ([[seitenkopf_bereiche]]). Im <b>Einfachen Modus</b> zeigen "
                "erledigte Schritte ein ✓. Alle Zahlen bleiben gleich.",
     "Neues Designsystem, Schritt 4 und 5: Materialfenster, Einstellungen, Kopf je Bereich"],
    ["0.9.541", "<b>Serverversion (Stufe 3): Dateiablage am Server</b>: Angebotsordner (PDF, CSV, STEP), Anfragen, "
                "Anfrage-Akten, die Seite <i>Austausch</i>, Updates und Vorgaben liegen im Serverbetrieb in einer "
                "Freigabe am Server (<i>Ablage am Server</i>, der Verwalter trägt sie unter <i>Datei → Datenbank …"
                "</i> oder am Server mit <i>--server ablage</i> ein). Was ein Kollege ablegt, ist sofort bei allen "
                "da, ohne Abgleich. Auftrags- und Rahmenauftragsnummern vergibt jetzt ebenfalls der Server (nie "
                "doppelt). <i>Datei → Datenbank …</i> zeigt, ob die Ablage erreichbar ist. Die lokale Betriebsart "
                "bleibt unverändert ([[admin_server]]).",
     "Serverversion Stufe 3: gemeinsame Dateiablage am Server, Auftragsnummern zentral"],
    ["0.9.540", "<b>Neues Designsystem, Schritt 3</b> (Angebot): Oben im Angebot steht ein Kopfband mit Nummer, Vorgang, "
                "Stand, Kunde, Verkaufspreis, Marge mit Ampel und Deckungsbeitrag, dazu <i>Angebot (PDF)</i> und der "
                "Knopf <i>Übersicht</i>. Die Übersicht rechts ist ab Werk aus und lässt sich damit zurückholen. Im "
                "Reiter Kalkulation zeigen sechs Kennzahlen und ein Balken, woraus sich der Preis zusammensetzt. "
                "<b>Fenster:</b> Fenster mit Inhalt öffnen maximiert, kurze Rückfragen bleiben klein; jedes Fenster "
                "hat Minimieren, Maximieren und Schließen und merkt sich Größe, Lage und „maximiert“ je Benutzer und "
                "Arbeitsplatz (Ansicht → <i>Fenster mit Inhalt maximiert öffnen</i>, <i>Fenstergrößen "
                "zurücksetzen</i>, [[fenster_merken]]).",
     "Neues Designsystem, Schritt 3: Kopfband im Angebot; Fenster mit Inhalt maximiert"],
    ["0.9.539", "<b>Serverversion (Stufe 2): Zusammenarbeiten am Server</b>: Wer ein Angebot öffnet, reserviert es; "
                "Kollegen sehen in der Angebotsliste „● XY bearbeitet“ und öffnen es nur zum Ansehen. Änderungen "
                "erscheinen bei allen innerhalb von etwa einer Sekunde. Bricht ein PC ab (Absturz, Netz weg), wird "
                "die Reservierung nach 90 s frei; mit <i>Übernehmen …</i> geht es sofort (wird protokolliert). "
                "<i>Kollegen am Server</i> zeigt, wer angemeldet ist und woran gearbeitet wird. Benutzer und Rechte "
                "aus der Benutzerverwaltung gelten direkt als Zugänge am Server (Passwort statt PIN), der "
                "Änderungsverlauf nennt das Kürzel. Die lokale Betriebsart bleibt unverändert.",
     "Serverversion Stufe 2: Mehrbenutzer mit Reservierung und Live-Anzeige"],
    ["0.9.538", "<b>Neuer Name: NexTube</b>. Das Programm heißt jetzt NexTube und hat ein eigenes Icon (Fenster, "
                "Taskleiste, Programmdatei, Hilfe → Über, Anleitung). Daten, Ordner, Programmdatei und Online-Update "
                "bleiben unverändert; das nächste Setup benennt die Verknüpfungen um. Die Auslastung heißt NexTube "
                "Auslastung. <b>Lizenz 2.0: Module und Lizenzprotokoll</b>: Jede Lizenz enthält die Basis (Rohr-Kalkulation, "
                "Angebote, STEP-Import, PDF, Fracht). Dazu kommen je nach Lizenz die Module Blech, Baugruppen, Auftrag, "
                "Vertrieb, Einkauf, Auslastung und KI. Funktionen eines nicht enthaltenen Moduls sind ausgeblendet, "
                "Daten bleiben. Bisherige Lizenzen enthalten alle Module. Neu unter <i>Hilfe → Lizenz …</i> ist "
                "<b>Lizenzprotokoll …</b>: Es zeigt Aktivierung, Freigabe, Sperrliste und jeden Lizenzwechsel an diesem "
                "Rechner (auch im Supportpaket). Im Lizenz-Werkzeug werden die Module per Haken gewählt.",
     "Neuer Name NexTube mit Icon; Lizenz 2.0: Module je Lizenz und Lizenzprotokoll"],
    ["0.9.537", "<b>Importengine 2.0</b>: TRUMPF-LST, BPF und ARTUBE werden genauer und schneller zum 3D-Teil. "
                "Werkzeuge der Konturen entstehen direkt mit gemeinsamen Kanten statt genäht (LST 10186133 P10 hing "
                "über 20 min, jetzt 2,6 min; P20 jetzt wie die STEP statt 718 mm³ zu wenig). Fenster und Kerben "
                "aus zwei offenen Schnitten mit Haltestegen werden als Öffnung erkannt (P30: Volumen wie STEP statt "
                "24.114 mm³ zu viel); Schnittlänge und Einstiche aus dem NC-Programm bleiben gleich. Ein "
                "Fertigungsauftrag mit mehreren Programmen wird nicht mehr als Baugruppe ausgewertet (P30 war "
                "„Verbundkern“ in P10). STEP-Import rund 12 % schneller bei gleichen Messwerten (Nahtsuche). Das Format zählt jetzt am Inhalt, "
                "nicht nur an der Endung (STEP als .txt, ZIP als .step, IGES als .stp, Fertigungsauftrag ohne "
                "Schneidweg), mit Hersteller und Softwareversion im Hinweis ([[trumpf_programm]]).",
     "Importengine 2.0: LST/BPF/ArTube genauer und schneller, Format am Inhalt"],
    ["0.9.536", "<b>Neues Designsystem, Schritt 2</b> (Hauptfenster): Oben links steht statt fünf Menüs ein Knopf "
                "<i>☰ Menü</i> mit allen Menüs, das lange Menü Datei nach Themen geteilt (Datei, Daten und Abgleich, "
                "Auswertung und Prüfung, KI). Tastenkürzel und Alt+Buchstabe gelten weiter; die alte Leiste gibt es "
                "unter <i>Ansicht → Klassische Menüleiste</i>. Rechts oben eine breitere Suche (Strg+K). Die "
                "Seitenleiste zeigt Zähler für neue Anfragen, fällige Wiedervorlagen und erhaltene Lieferantenangebote. "
                "Die Startseite begrüßt mit Datum; Beispiel-Stammdaten meldet ein Hinweisband. <i>Meine "
                "Werkzeugleiste</i> ist ab Werk aus (wer sie angepasst hat, behält sie).",
     "Neues Designsystem, Schritt 2: Knopf Menü, Suche, Zähler, Startseite"],
    ["0.9.534", "<b>Packmittelmanagement und Palettentausch</b> ([[fracht_tausch]]): Je Dienstleister und Packmittel "
                "steht jetzt, ob er tauscht (vollständig, teilweise, gar nicht, gegen Zuschlag, gegen Pfand, nur bei "
                "Rücklieferung), mit Zuschlag je Stück oder Lieferung, Freimenge, Mindestmenge, Kunde und Gültigkeit. "
                "Ohne Regel tauscht er nicht: nicht getauschte Europaletten und Gitterboxen kosten ihren neuen "
                "<b>Wiederbeschaffungswert</b> (z. B. 3 × 22 € = 66 €). Je Stück genau eine Abrechnung, Pfand, "
                "Tauschzuschlag und Wiederbeschaffung nie doppelt. Packmittelkosten erscheinen je Kostenart getrennt, "
                "dazu eine Kostenaufschlüsselung Logistik; der Preisvergleich rechnet den Tausch je Anbieter mit und "
                "empfiehlt keinen Dienstleister, der eine Transportbedingung (Länge, Höhe, Gewicht, Hebebühne, "
                "Gefahrgut) nicht erfüllt. Fracht lässt sich mit Begründung von Hand korrigieren. Packmittelkosten aus "
                "der Packliste sind jetzt Vorgabe (ohne Packmittelpreise gilt die Tabelle Verpackung). Neue Paletten: "
                "Europalette, Halbpalette, Einweg- und Industriepalette. Ältere Angebote rechnen unverändert.",
     "Palettentausch je Dienstleister, Wiederbeschaffung nicht getauschter Packmittel"],
    ["0.9.532", "<b>Lizenz-Werkzeug: Lizenzen 2.0 verwalten</b> (nur für Patrick): Der neue Knopf <b>Lizenzen 2.0 "
                "(Lizenzschlüssel) …</b> öffnet eine Übersicht aller Lizenzen mit belegten Plätzen, Ablauf und Status "
                "(gelb: läuft bald ab, rot: abgelaufen) und darunter die Plätze der markierten Lizenz. Knöpfe für neue "
                "Lizenz, Anfrage beantworten, Freigabe verbuchen, Platz deaktivieren, Verlängern, Ändern/Übertragen und "
                "Sperren. Beim Verlängern bleibt der Lizenzschlüssel gleich, die Plätze ziehen mit.",
     "Lizenz-Werkzeug: Übersicht Lizenzen 2.0 mit allen Aktionen"],
    ["0.9.527", "<b>Lizenz 2.0: Aktivierung mit Lizenzschlüssel</b>: Unter <i>Hilfe → Lizenz …</i> lässt sich das "
                "Programm jetzt mit einem Lizenzschlüssel (<i>LZ-…</i>) aktivieren, ganz ohne Internet. Das Programm "
                "erstellt eine Aktivierungsanfrage als Datei oder Code, Patricks Antwort kommt über <b>Aktivierung "
                "einfügen …</b> oder <b>Lizenzdatei laden …</b> zurück. Lizenzen gibt es als Einzelplatz, Mehrplatz "
                "und Server mit Zahl der Plätze. Jeder Rechner hat einen eigenen, mit Windows geschützten "
                "Geräteschlüssel, deshalb läuft ein kopierter Lizenzordner auf einem anderen Rechner nicht. Eine neue "
                "Festplatte oder Windows neu installiert schließt niemanden aus; <b>Platz freigeben …</b> meldet einen "
                "Rechner vor einem PC-Wechsel ab. Bisherige Lizenzdateien gelten weiter ([[lizenz_aktivieren]]).",
     "Lizenz 2.0: Aktivierung mit Lizenzschlüssel ohne Internet, Plätze freigeben"],
    ["0.9.526", "<b>Neues Designsystem, Schritt 1</b> (Oberfläche „Klar“): Farben, Rahmen und Abstände kommen aus einer "
                "Stelle. Ruhigere Arbeitsfläche, weiße Eingabefelder mit feinem, rundem Rahmen, schlichtere "
                "Tabellenköpfe, modernere Menüs, Hinweise und Bildlaufleisten. Funktionen und Berechnungen sind "
                "unverändert; die weiteren Schritte (Kopfleiste mit Befehlssuche, Angebot mit Kopfband, "
                "Materialfenster, Einstellungen) folgen.",
     "Neues Designsystem „Klar“, Schritt 1: ruhigere Flächen, moderne Eingabefelder"],
    ["0.9.523", "<b>Serverversion (Stufe 1)</b>: Neben der lokalen Datenbank je PC gibt es die Betriebsart "
                "<i>Zentraler Server</i>: alle Arbeitsplätze arbeiten mit einer PostgreSQL-Datenbank auf einem Rechner im "
                "Firmennetz (verschlüsselt, eigenes Kürzel und Passwort je Mitarbeiter, Nummern zentral ohne Doppelte, "
                "Einstellungen je Firma, Arbeitsplatz oder Benutzer). Einrichten mit <i>start.py --server einrichten</i>, "
                "verbinden unter Datei → Datenbank. Die lokale Betriebsart bleibt unverändert (Kapitel 30.6).",
     "Serverversion Stufe 1: zentrale Datenbank als Betriebsart"],
    ["0.9.522", "<b>Windows-Updates und Neustarts</b>: Startet Windows für Updates neu, während das Programm offen ist, "
                "schließt es jetzt Datenbank, PostgreSQL und Datensperre selbst sauber. Endete der letzte Lauf "
                "trotzdem unerwartet (Stromausfall, Absturz), meldet das Programm das beim nächsten Start und legt "
                "halb geschriebene Dateien nach <i>Sicherung\\Unvollstaendig</i> (nichts wird gelöscht); eine "
                "halbe Sicherung verhindert die Tagessicherung nicht mehr. PostgreSQL startet auch mit einer "
                "liegengebliebenen Sperrdatei, mit zurückgesetzten Ordnerrechten und mit einer nicht mehr lesbaren "
                "Zugangsdatei (Datenordner von einem anderen PC, Windows neu aufgesetzt). Hat ein Grafiktreiber das "
                "Programm beim 3D beendet, zeichnet 3D bis zur nächsten Version mit Software. Ein nach dem Neustart "
                "noch getrenntes Netzlaufwerk (z. B. Z:) wird für den gemeinsamen Ordner über den Netzwerkpfad "
                "erreicht. Das Paket bringt die Laufzeit für PostgreSQL selbst mit.",
     "Windows-Updates und Neustarts: sauberes Beenden, Selbstheilung beim Start"],
    ["0.9.519", "<b>Einfacher bedienen</b>: Der Rechtsklick auf Positionen ist aufgeräumt (oben die täglichen Aktionen, "
                "Seltenes in den Untermenüs <i>Prüfen und anzeigen</i>, <i>Teil ändern</i>, <i>Kennzeichnen</i>, "
                "<i>Satz und Baugruppe</i>, <i>Reihenfolge</i>; Löschen abgesetzt unten, ab drei Positionen bzw. bei "
                "einem ganzen Satz mit Rückfrage). Die Einstellungen zeigen zuerst nur die "
                "<i>Grundeinstellungen</i>; <i>Erweitert</i> und <i>Expertenbereich</i> über das Feld über der Suche "
                "(je Arbeitsplatz gemerkt, die Suche findet immer alles, alle Werte gelten weiter). PPEASE-Ablage "
                "<i>verschiebt</i> jetzt Mail, Anhänge, Kundendateien und Angebotsakte in den PPEASE-Angebotsordner "
                "(keine doppelten Daten, Original erst nach geprüfter Kopie gelöscht, Programmdateien bleiben); das "
                "Programm findet die Dateien über die PPEASE-Nummer wieder.", "Einfacher bedienen"],
    ["0.9.516", "<b>Supportpaket 26.11.</b>: Der Kundenimport stürzte im Prüfschritt ab, sobald ein neuer Kunde mit "
                "Kundennummer in der Datei stand (Fehlermeldung „multiple values for keyword argument kundennr“); "
                "behoben. <i>Fracht berechnen …</i> und <i>Packvorschlag</i> hingen bei sehr großen Angeboten "
                "(40.000 Teile) je etwa 23 s: der Packkern rechnet jetzt gut doppelt so schnell mit genau "
                "demselben Ergebnis, und dieselbe Ware wird nicht noch einmal gepackt.",
     "Supportpaket: Kundenimport-Absturz, Packvorschlag großer Sendungen schneller"],
    ["0.9.515", "<b>Software-Audit</b>: Der Rechenkern (Kalkulation, Optimieren, Staffeln, Preisherkunft, STEP-Übernahme, "
                "Nesting-Abwicklung) lädt keine Teile der Oberfläche mehr nach und lässt sich dadurch unabhängig prüfen; "
                "ein neuer Test rechnet dieselben Angebote in sechs Threads gleichzeitig und verlangt bitgleiche Ergebnisse. "
                "77 doppelte Hilfsfunktionen sind zusammengeführt, nicht mehr benutzter Code ist entfernt, die "
                "Positionsnummer einer neuen Position wird in derselben Transaktion vergeben. Bedienung und Rechenergebnisse "
                "bleiben unverändert.",
     "Software-Audit: Rechenkern ohne Oberfläche, Paralleltest, Aufräumen"],
    ["0.9.514", "<b>Gesamtprüfung, Teil 2</b>: Eine Konturzeile mit einem ungültigen Zahlenwert (z. B. aus einer "
                "beschädigten Importdatei) meldet jetzt <i>Maß ist keine gültige Zahl – Kontur prüfen</i>, statt einen "
                "ungültigen Schneidweg still in Zeit und Preis zu übernehmen; die übrigen Zeilen rechnen weiter "
                "([[schneidweg_rechner]]).",
     "Gesamtprüfung 2: Meldung bei ungültigen Zahlen in Konturen"],
    ["0.9.513", "<b>Gesamtprüfung Rechenkerne</b>: Die Stangenoptimierung merkt sich beim Auflösen schwacher Stangen, "
                "welche Teile auf welche Stange nicht passen, und prüft sie nicht erneut. Große Serien mit schrägen "
                "Enden rechnen dadurch bis zu 30-mal schneller (10.000 Teile 158 s → 5 s, 4.000 Teile 28 s → 1,6 s), "
                "der Schnittplan bleibt bitgleich ([[optimieren]]). Eine Konturzeile mit mehr als 100.000 Konturen "
                "(z. B. Lochfeld mit falscher Reihenzahl) meldet jetzt einen Fehler, statt den Speicher zu füllen. "
                "37 RP-Profile der Bibliothek zeigten keine Kontur (Rundung im Bibliotheksformat); jetzt haben alle "
                "141 Profile ihren Querschnitt in Skizze, 3D und Zeichnung.",
     "Gesamtprüfung: Stangenoptimierung bis 30× schneller, Kontur-Grenze, alle RP-Profile mit Kontur"],
    ["0.9.512", "<b>Packkern 3.0: Ladung berechnen und in 2D/3D ansehen</b> ([[packkern]]): Neue Frachtberechnungen "
                "packen Lage für Lage mit Reihen längs und quer, Überstand nur an der langen Seite (Vorgabe 50 mm je "
                "Stirnseite, lange Teile bis zur max. Teillänge 6.500 mm mittig), die kurze Seite nie, mit "
                "Sicherheits- und Mindestabstand, Gewicht und Höhe. Gleiche Artikel bleiben zusammen, Lücken werden "
                "mit passenden Teilen gefüllt, gleich große U-Profile verzahnt und gleiche Winkel gestapelt (nie Rohr in Rohr), je Packstück nur ein Grundwerkstoff, neue Lagen nur auf volle Lagen. "
                "Vier Varianten (sortenrein, Platz, wenigste Packstücke, ausgewogen) mit Kennzahlen, die beste gilt. "
                "Jede Packung wird geometrisch geprüft. Neuer Reiter <i>Ladung 2D/3D</i> im Frachtrechner: "
                "Draufsicht je Lage, 3D mit Palette, Gitterbox und echten Querschnitten, Klick auf ein Teil, Lage oder "
                "Position von Hand verschieben. Grenzen auch je Packmittel. Ältere Angebote packen unverändert.",
     "Packkern 3.0: Überstand an der langen Seite, Varianten A–D, Ladung in 2D/3D"],
    ["0.9.511", "<b>Fracht und Verpackung 2.0</b> ([[fracht_vergleich]], [[fracht_packmittel]]): <i>Tarifvorlagen "
                "laden</i> legt Listenpreise von DHL (2026 und ab 2027, national und EU), GLS und Hermes mit Quelle und "
                "Preisstand an, dazu <b>Tariflücken</b> ohne Preise für MBE, UPS, FedEx, DPD, Cargoboard und "
                "Speditionen: sie werden nie automatisch gewählt, ein Angebot kommt per CSV hinein. Paketregeln je "
                "Paket (Größenklasse, Gurtmaß, Volumengewicht, Sperrgut), Packmittel mit Außenmaß, Preis, Kauf/Miete/"
                "Tausch, Sicherung, Packzeit und <b>Palette mit Aufsetzrahmen</b> (Rahmenzahl automatisch). Im "
                "Frachtrechner neu die Reiter <i>Preisvergleich</i> (günstigster, schnellster, Preis-Leistung, "
                "Richtwerte gekennzeichnet, Anbieter übernehmen) und <i>Packliste und Packmittelkosten</i>. Im Angebot "
                "Fracht <i>nach Volumen</i> oder als <i>eigene Position</i>, Verpackung aus der Packliste mit Haken. "
                "Live-Preise über UPS, FedEx, DHL Express und Cargoboard nur mit eigenem Zugang und eingeschalteter "
                "Einstellung (Vorgabe aus). Bestehende Angebote rechnen unverändert.",
     "Fracht 2.0: Tarifvorlagen und Tariflücken, Paketregeln, Packmittel mit Aufsetzrahmen, Preisvergleich, Fracht "
     "als eigene Position"],
    ["0.9.510", "<b>Outlook-Import: Kundenbindung, Stückzahlen und STEP-Zuordnung</b> ([[anfrage_import]]): Der "
                "Kunde einer Anfrage (automatisch eindeutig erkannt oder von Hand) gilt bis zum Auftrag; Abweichungen "
                "aus Mail/Formular sind nur ein Hinweis. Kundenwechsel: offene Angebote der Anfrage wechseln nach "
                "Rückfrage mit, beauftragte nie automatisch; ein Wechsel im Angebot schreibt die Anfrage nach. "
                "Stückzahlen auch aus „Menge: 20“, „Stückzahl 20“, „50x benötigt“, „12 pcs“, je Position mit "
                "Fundstelle, Warnung bei Widerspruch Mail/PDF und rot „nicht erkannt“ statt einer erfundenen Zahl. "
                "Neues zentrales Modul für Artikelnummer und Revision (123456_REV02, -02, _002, _A, Rev_A, V02, "
                "_final, _neu, _Bearbeitet): Zuordnung über die Grundnummer, Revision getrennt an der Position "
                "gespeichert, mehrere Versionen werden angezeigt statt still zugeordnet.",
     "Kunde bleibt gebunden, Stückzahlen mit Fundstelle, STEP-Zuordnung mit Revision (_REV02, -02, _002)"],
    ["0.9.508", "<b>Echte Innenkante bei 3D-Schnitten an den Enden</b> ([[nesting]]): Beim Verschachteln beliebiger "
                "Endkonturen nimmt ein ebener Schnitt (Gehrung oder schräg in zwei Richtungen) mit "
                "3D-Schnittbearbeitung die Innenkante jetzt dort an, wo die Schnittebene die Innenwand trifft, wie in "
                "der STEP. Bisher lag sie pauschal Wand × tan(Winkel) vor der Außenkante. Bei 45° an 3 mm Wand rücken "
                "die Teile dadurch im Mittel gut 2 mm näher zusammen, nie näher als sicher. Ohne 3D bleibt alles wie "
                "bisher (Innenkante 90°). Geprüft gegen die STEP-Testteile R02 und R03.",
     "Verschachteln: echte Innenkante bei 3D-Gehrungen statt Wand × tan"],
    ["0.9.506", "<b>Einfacher Modus: Fracht und Marge</b> ([[einfach_fracht_marge]]): Im Schritt <i>Bearbeitung</i> "
                "gibt es die Karte <i>Frachtkosten</i> mit Frachtart, Betrag, Verteilung (je Stück oder nach "
                "Gewicht), <i>Fracht berechnen …</i> (Paket oder Palette, Tarif, wie im Expertenmodus) und "
                "<i>Fracht automatisch berechnen</i>. Im Schritt <i>Ergebnis</i> stellt <i>Marge einstellen</i> den "
                "Gewinn so ein, dass die eingetragene Marge vom Warenwert genau erreicht wird (wie <i>Auf Zielmarge "
                "setzen</i> in der Preisleiter), dazu Knöpfe für Ziel- und Mindestmarge. Beides nutzt dieselben "
                "Angebotsfelder und dieselbe Rechnung wie der Expertenmodus.",
     "Einfacher Modus: Frachtkosten hinzufügen und Marge einstellen"],
    ["0.9.505", "<b>Fasen-Enden und schräge Konturen: mit 3D wie in der STEP</b> ([[step]]): Der Import misst Tiefe, "
                "Höhe und Winkel einer Fase am Rohrende und bei Sonderkonturen mit schräger Schnittfläche auch den Rand "
                "auf der Innenwand. Ist die 3D-Schnittbearbeitung gewählt, zeigt der Editor beides wie in der STEP und "
                "rechnet es als 3D-Schnitt (Fase durch die ganze Wand: Kopf um den Fasenwinkel; schräge Kontur: Zeile "
                "Kontur 3D mit dem gemessenen Schwenk). Ohne 3D wird die Innenkante mit 90° durch die Wand projiziert: "
                "Fasen nicht gelasert, Ende gerade; schräge Konturen mit Umriss und Schnittlänge der Innenkante.",
     "Fasen-Enden und schräge Konturen mit 3D wie in der STEP, ohne 3D Innenkante 90°"],
    ["0.9.503", "<b>3D-Maus in jeder Belegung</b> ([[mausbelegung_3d]]): In allen 3D-Fenstern (Rohr- und Blech-Editor, "
                "STEP-Viewer, Baugruppe, Satz, Nesting-3D, Vorschauen) dreht jetzt <b>links ziehen</b> und verschiebt "
                "<b>rechts ziehen</b>, egal welche Mausbelegung eingestellt ist; das Mausrad zoomt immer. Vorher tat die "
                "rechte Taste mit der Belegung <i>wie Inventor</i> nichts, obwohl unten „rechte verschieben“ stand. Die "
                "Zeile unten im 3D nennt jetzt die Tasten der eingestellten Belegung. Mausräder und Touchpads, die nur "
                "waagrecht oder in Pixeln melden, zoomen ebenfalls.",
     "3D: links dreht, rechts verschiebt in jeder Mausbelegung; Hinweis nennt die Tasten"],
    ["0.9.501", "<b>Freimachungen erkennen</b> ([[schneidweg_rechner]]): Rechteck-Ausschnitte mit runden "
                "Freimachungen an den Ecken heißen jetzt z. B. <i>Rechteck 60 × 20, Freimachung 4 × Ø10 mittig</i> "
                "(Kreis um die Ecke) oder <i>… versetzt</i> (Kreismitte um den Radius längs einer Seite neben der "
                "Ecke). Eine Ausklinkung am Ende mit Freimachungen in den inneren Ecken heißt z. B. <i>Ausklinkung "
                "20 × 30, Freimachung 2 × Ø10 mittig (erkannt, Umriss wie STEP)</i>. Erkannt wird nur, wenn Rechteck "
                "und Kreise den gemessenen Umriss überall auf 0,1 mm treffen; geschnitten wird weiter der Umriss der "
                "STEP.",
     "Rechteck-Ausschnitte und Ausklinkungen mit Freimachung Ø d mittig/versetzt erkannt"],
    ["0.9.498", "<b>Nesting-Kern: neue Strategien und schnellerer Vergleich</b> ([[nesting]]): Neu sind "
                "<i>N Gleiche Teile nacheinander</i> (volle Stangen je Artikel, Reste am Stangenende mit der besten "
                "Füllung), <i>S Satzweise schneiden</i> (Satz aus den Mengen erkannt, Satz nur am Stangenende geteilt) "
                "und <i>X Automatisch</i>. X bewertet alle Pläne nach Material, Beladungen, Artikelwechseln, "
                "Zwischenlager und Schneidzeit, die Gewichte sind einstellbar. Gleiche Pläne stehen im Vergleich in "
                "einer Zeile, übertroffene sind grau. Neue Spalten: Schnitte, Artikelwechsel, Zwischenlager, "
                "Maschinenzeit. Die Präzisionsoptimierung P rechnet nur noch, wo sie etwas ändern kann. Gemessen an "
                "20 Fällen: A bis H und P liefern genau dieselben Pläne wie vorher, große Aufträge rechnen 40 bis "
                "46 % schneller (Baugruppe 6/12 m: 4,8 → 2,9 s, 500 Teile 6/12 m: 2,8 → 1,5 s).",
     "Neue Strategien Gleiche Teile, Satzweise, Automatisch; gleiche Pläne zusammengefasst, bis 46 % schneller"],
    ["0.9.494", "<b>EK-CSV-Import und Kundenlisten-Import mit Assistent</b> ([[ek_import_assistent]], [[kunden_csv]]): "
                "beide Importe laufen jetzt auf einer gemeinsamen Importbasis (Kodierung, Trennzeichen, Dezimalformat, "
                "mit oder ohne Kopfzeile, Spaltennamen deutsch und englisch, Importprofile auch bei anderer "
                "Spaltenreihenfolge, Vorschau ohne Datenbankänderung, Importlauf mit Rückgängig, Fehlerbericht). "
                "<b>EK-Import in 6 Schritten</b>: Datei/Lieferant/Format, Spalten, Materialerkennung in drei Stufen "
                "(exakt automatisch, wahrscheinlich zum Bestätigen, kein Treffer = neues Material), Preisprüfung je "
                "Lieferant mit € und % (Markierung ab Einstellung, Vorgabe 10 %; ein anderer Lieferant wird nie "
                "überschrieben), Vorschau, Abschluss. <i>RR 50/50/3</i> = 50x50x3, Mengeneinheiten mm/Stück/kg, "
                "fremde Währung als Fehler, keine Profil-Dublette in anderer Schreibweise. <b>Kundenimport in 5 "
                "Schritten</b>: Spalten (Firma, Customer, Mail, ZIP, City, VAT ID …; <i>Name</i> nur als Vorschlag), "
                "Dublettenprüfung über Kundennummer, Name, E-Mail, Telefon, Anschrift und USt-ID mit den Optionen "
                "aktualisieren / neu anlegen / überspringen / manuell zuordnen, nur leere Felder ergänzen oder "
                "überschreiben, Ansprechpartner, Liefer-/Rechnungsadresse und Rabatt. Kundennummern werden nie "
                "vergeben und nie geändert; Angebote und Aufträge bleiben verknüpft. Kalkulationen rechnen unverändert.",
     "Importassistenten: EK-CSV (6 Schritte, Preisprüfung je Lieferant) und Kundenliste (5 Schritte, Dubletten)"],
    ["0.9.493", "<b>Rolle und Schneidbarkeit je Kontur</b> ([[importanalyse]]): Die Importanalyse zeigt zu jeder "
                "Kontur, ob sie Anfangsschnitt, Endeschnitt, Anschlusskontur, Innenkontur, Durchbruch, Ausschnitt, "
                "Freiformkontur oder nicht eindeutig ist, und wie sicher sie geschnitten wird (1 eindeutig, "
                "2 wahrscheinlich, 3 problematisch, 4 nicht sicher, mit Grund). Problematische Konturen findet "
                "<i>Nächstes zu prüfen</i>. Neu ist auch die <b>Schneidweg-Bilanz</b>: Jede geschnittene Kante muss "
                "zu genau einer Kontur gehören, sonst nennt ein Hinweis fehlende oder doppelte Kanten. Dazu kommen "
                "10 Referenzteile mit Sollmaßen aus der Konstruktion als Test. Der <b>STEP-Viewer</b> ([[step_viewer]]) "
                "färbt nach Rolle (Anfang und Ende verschieden) oder Schneidbarkeit. Konturen lassen sich je Rolle "
                "ein- und ausblenden. Unter dem 3D zeigt er die Abwicklung, und die Auswahl ist in 3D, Abwicklung "
                "und Liste gleich. Die Rolle lässt sich per Rechtsklick von Hand ändern. Messwerte und Preise bleiben "
                "gleich.",
     "Rolle und Schneidbarkeit (1–4) je Kontur, Schneidweg-Bilanz, STEP-Viewer mit Abwicklung und Farben je Rolle."],
    ["0.9.492", "<b>Erkennung von Endkonturen und Sonderkonturen</b> ([[schneidweg_rechner]], [[nesting]]): Komplexe "
                "Enden aus der STEP werden mit ihrer Konturart erkannt (V-Spitze, V-Kerbe, U-Kerbe, U-Zunge, Bogen "
                "konvex/konkav, S-Kurve, Schräg, Stufen) samt Maßen, wenn sie den gemessenen Umriss überall auf 0,1 mm "
                "treffen; der Umriss der STEP bleibt maßgebend, <i>Endkontur …</i> öffnet die erkannte Kontur zum "
                "Bearbeiten. Sonderkonturen in der Wand bekommen ihre Form als Bemerkung: Kreis, Langloch und Rechteck "
                "(mit Eckradius) in beliebiger Lage, Dreieck, Quadrat, Sechseck und andere Vielecke, sonst Freiform mit "
                "Geraden und Bögen. Endkonturen rechnen an Quadrat- und Rechteckrohren mit dem echten Eckradius. Die "
                "Verschachtelung nimmt bei 2D-Schnitten keinen Zuschlag für den Schwenk mehr an (gemessene Enden "
                "rücken bis zu 3 mm näher zusammen). Prüfsatz und Werkzeug <i>werkzeuge/kontur_erkennung.py</i>: "
                "24 von 24 Enden und 14 von 14 Sonderkonturen richtig.",
     "Konturart komplexer STEP-Enden und Form von Sonderkonturen erkannt, Verschachtelung 2D genauer"],
    ["0.9.491", "<b>Fasen an den Rohrenden wie in der STEP</b> ([[step]]): Im Editor und in der 3D-Ansicht "
                "liegt das Ende mit Fase jetzt wie in der STEP (vorher gerade an der längsten Stelle, bis 3 mm "
                "daneben). Der Import misst Tiefe, Höhe und Winkel der Fase. Geht sie durch die ganze Wand und ist die "
                "3D-Schnittbearbeitung am Teil aktiviert, wird sie als 3D-Schnitt gerechnet (Kopf um den Fasenwinkel "
                "geschwenkt); sonst wird sie wie bisher nicht gelasert.",
     "Fasen-Enden im Editor wie in der STEP, Fase durch die ganze Wand mit 3D als 3D-Schnitt"],
    ["0.9.490", "<b>Einheitliche Maßschreibweise</b> ([[massschreibweise]]): Material- und Profilabmessungen stehen "
                "überall kompakt ohne Leerzeichen, z. B. <i>50x50x3</i>, <i>Ø60x3</i>, <i>40x20x2,5</i> statt "
                "„50 x 50 x 3“ – in Anzeigen, Angebots- und Werkstatt-PDFs, Angebotsakte, E-Mails, Materialanfragen und "
                "CSV-/Excel-Exporten (auch PPEASE). Gespeicherte Daten bleiben unverändert, formatiert wird bei der "
                "Ausgabe; Suche und Zuordnung finden alte und neue Schreibweise. Werkstoffe, Ø als Durchschnitt und "
                "Rechnungen mit × bleiben, Rechenwerte ändern sich nicht.",
     "Abmessungen überall kompakt (50x50x3, Ø60x3), Suche findet beide Schreibweisen"],
    ["0.9.489", "<b>Supportpaket 25.11.: BLM-Programme mit Fasen, Schnitt auf 0, Transportschiene</b> "
                "([[blm_programm]], [[null_schnitt]]): BPF/ARTUBE vom LT7 mit Fasen-Enden (3D-Kopf) ließen sich nicht "
                "lesen (<i>BPF-Datei beschädigt</i>, ein Behälter von 2 KB stand in einem eigenen Block) und hingen "
                "beim Ausschneiden; jetzt in 10 s, Volumen wie das BLM-Programm (307.774 statt 307.763 mm³). Endet "
                "ein Schnitt genau in der Ebene der Innenwand („auf 0“, Transportschiene QR 100×5), misst der Import "
                "ihn mit 0,1 mm Aufmaß – mit Hinweis am Teil, Einstellung auf der neuen Seite <i>STEP-Import: "
                "Messung und Toleranzen</i>. Die Transportschiene aus der Kundendatei hatte im Editor Ende A mit "
                "1273 mm und kein Ende B; jetzt beide 636,75 mm wie die von Hand geänderte Datei. Absturz des "
                "Info-Panels beim Wechsel der Seite behoben.",
     "BPF/ARTUBE mit Fasen-Enden, Schnitt auf 0 mit 0,1 mm Aufmaß, Enden der Transportschiene richtig"],
    ["0.9.488", "<b>Endkonturen universell + Konturverschachtelung</b> ([[schneidweg_rechner]], [[nesting]]): Rohrenden "
                "lassen sich mit beliebigen Konturen schneiden, nicht nur gerade oder auf Gehrung: Schräg (auch "
                "asymmetrisch), V-Spitze, V-Kerbe, U-Kerbe, U-Zunge, S-Kurve, Bogen konvex/konkav, Stufen, Freiform "
                "(Seitenansicht oder direkt auf der Abwicklung) und Kombinationen – an Rund-, Quadrat- und Rechteckrohr, "
                "in allen Editoren (Knopf <i>Endkontur …</i>, Menüband unter <i>Gegenrohr</i>, Rechtsklick auf das Ende). Vorschau mit "
                "Abwicklung, nicht schneidbare Stellen rot/gelb, exakte Schnittlänge auf dem Mantel. Die Optimierung "
                "legt jetzt beliebige Endkonturen ineinander, nicht nur ebene Gehrungen: mit Mindestabstand im Raum "
                "(2 × Schnittverlust + Abstand + Sicherheitsabstand), unabhängiger Kollisionsprüfung, gedreht nur wie "
                "erlaubt. Neue Strategie <b>P Präzisionsoptimierung</b>; Vergleich <i>ohne Konturverschachtelung</i> "
                "mit Einsparung in Stangen, m, € und %. Einstellungen <i>Verschachtelung: beliebige Endkonturen ineinanderlegen</i> und "
                "<i>Verschachtelung Endkonturen: Sicherheitsabstand</i>. Angebote ohne Endkonturen rechnen genau wie bisher.",
     "Endkonturen (V, U, S, Bogen, Stufen, Freiform) + Konturverschachtelung in der Optimierung, Strategie P"],
    ["0.9.487", "<b>PPEASE-Text bei mehreren Gewinden richtig</b> ([[csv_export]]): Stand in einer Position mehr als "
                "ein Gewinde (<i>6xM5; 4xM10</i>), enthielt die CSV für PPEASE ein Semikolon im Text. PPEASE beachtet "
                "die Anführungszeichen der CSV nicht, trennte dort eine neue Spalte ab, und alle folgenden Spalten "
                "rutschten: Im Zusatztext stand <i>181.4301 EN10217-7Länge: 2245mm</i> statt <i>Quadratrohr "
                "100x100x5 …</i> (Angebot 2026-00167). Jetzt enthält kein Feld der PROfirst/PPEASE-Datei mehr ein "
                "Semikolon, Anführungszeichen oder einen Zeilenumbruch (<i>Gewinde 6xM5, 4xM10</i>, in den "
                "Arbeitsgängen <i>Gewinde [6xM5 / 4xM10]</i>). Bitte betroffene Angebote noch einmal als CSV "
                "ausgeben. <b>Update im Firmennetz</b>: Bricht der Download ab und lehnt das Netz das Weitermachen "
                "mit HTTP 403 ab, lädt das Programm die Datei einmal von vorn, statt aufzugeben. <b>Nesting-"
                "Arbeitsplatz</b>: erneutes Öffnen ohne Änderung rechnet den Strategievergleich nicht noch einmal.",
     "PPEASE-Text bei mehreren Gewinden richtig, Update lädt nach 403 von vorn, Nesting-Vergleich mit Merker"],
    ["0.9.486", "<b>Einfacher Modus</b> ([[einfacher_modus]]): eine zweite, aufgeräumte Oberfläche neben dem "
                "Experten-Pro-Modus. Sie führt in sechs Schritten durch die Kalkulation: Neue Kalkulation (STEP, "
                "CAD, vorhandenes Bauteil, Angebot öffnen), Bauteile mit 3D-Vorschau, Material mit Preis und "
                "Verfügbarkeit, Bearbeitung und Zusatzkosten, Ergebnis mit Marge und Ampel, Angebot mit Kunde, "
                "Mengen, PDF und Speichern. Fehlende oder unsichere Werte erscheinen als Hinweis mit Knopf statt "
                "angenommen zu werden; <b>? Hilfe</b> erklärt jeden Schritt. Wahl unter <i>Einstellungen → "
                "Darstellung und Bedienoberfläche</i>, je Benutzer bzw. Arbeitsplatz, bleibt nach dem Neustart; "
                "umschalten jederzeit ohne Datenverlust per Knopf in der Statusleiste oder Strg+Alt+M. Beide Modi "
                "nutzen denselben Rechenkern und dieselben Daten; der Expertenmodus bleibt unverändert.",
     "Einfacher Modus: geführte Kalkulation in 6 Schritten, je Benutzer wählbar, Expertenmodus unverändert"],
    ["0.9.485", "<b>Generalüberholung, Paket 3: Dunkelmodus besser lesbar</b>: Alle 68 Ansichten (Hauptreiter, "
                "Reiter des Angebots, alle Einstellungsseiten) wurden in Hell und Dunkel auf Lesbarkeit gemessen. Zwei "
                "Stellen hatten im Dunkelmodus weiße Schrift auf Hellblau (2,0 bzw. 2,6 : 1): der Knopf <i>Weiter ▸</i> "
                "im Arbeitsablauf des Angebots und die gewählte Spaltenansicht (<i>Alle</i>, <i>Erfassen</i> …). Sie "
                "haben jetzt dunkle Schrift (6,9 bzw. 8,8 : 1). Hell und Hoher Kontrast sind unverändert ([[einstellungen]]).",
     "Generalüberholung 3: Dunkelmodus besser lesbar"],
    ["0.9.484", "<b>CAD-Kern 3.0</b>: Große STEP-Dateien werden beim zweiten Mal viel schneller eingelesen. Das "
                "Programm merkt sich die gelesenen und geheilten Körper (Einstellung <i>STEP-Zwischenspeicher</i>, "
                "neue Vorgabe <i>ja, mit gelesenen Körpern</i>). Beispiel Baugruppe mit 870 Körpern: Einlesen 297 s "
                "beim ersten Mal, danach 0,2 s. Gleiche Teile und Nahtstellen in sehr großen Baugruppen werden "
                "schneller gefunden, mit gleichem Ergebnis.",
     "CAD-Kern 3.0: große STEP-Dateien beim zweiten Einlesen in Sekunden"],
    ["0.9.483", "<b>Austauschordner 2.0, Paket C</b> ([[austausch]]): STEP-Dateien öffnen mit einem Klick im "
                "<b>STEP-Viewer</b> des Programms. LST, BPF und ArTube gleichen Namens stehen als <i>Zugehörige "
                "Programme</i> neben der STEP. Neuer Knopf <b>Dateien im Austausch</b> bei Kunde, Angebot und "
                "Auftrag, er findet auch Dateien mit der Angebots- oder PPEASE-Nummer im Pfad. Outlook-Mails (MSG, "
                "EML): <i>Anhänge auspacken</i> legt die Anhänge daneben, mit der Zuordnung der Mail, ohne Doppel und "
                "ohne Überschreiben. Die Rechte im Austauschordner stehen jetzt als Tabelle je Rolle in <i>Benutzer "
                "und Rollen</i> und gehen mit den Admin-Vorgaben an alle Plätze. Ist das Netzlaufwerk weg, meldet "
                "das Hochladen das klar, statt Ordner woanders anzulegen. Nach einem Netzausfall mitten im Hochladen "
                "sperrt kein Rest mehr die Datei.",
     "Austausch: STEP-Viewer, zugehörige LST/BPF, Dateien im Austausch bei Kunde/Angebot/Auftrag, Mail-Anhänge, "
     "Rechtetabelle"],
    ["0.9.482", "<b>Rechenkern 2.0, Teil 2: Import robuster, Speicher sparsamer</b>: Ist in einer STEP-Baugruppe ein "
                "Körper beschädigt, fehlt er nicht mehr still: bei jedem Körper steht <i>STEP-Leser meldet: 1 von 48 "
                "Volumenkörpern der Datei nicht lesbar (beschädigt?) …</i>, die übrigen Körper werden wie bisher "
                "gemessen ([[step]]). Stürzt das Lesen einer stark beschädigten Datei ab, sagt die Meldung jetzt, "
                "dass die Datei vermutlich beschädigt ist und neu exportiert werden sollte. Die gemerkten "
                "Schnittpläne brauchen weniger Arbeitsspeicher (500 Rechenrunden: 140 statt 153 MB, kein "
                "Speicherleck). Beim Schließen offener Profile entfällt eine doppelte Rechnung. Alle Zahlen bleiben "
                "gleich.",
     "Beschädigte Körper in Baugruppen gemeldet; Schnittplan-Merker sparsamer; alle Werte gleich"],
    ["0.9.481", "<b>Schnellimport STEP (ohne 3D), optional</b> ([[step]]): neuer Importmodus <i>Schnellkalkulation</i> "
                "neben dem vollständigen CAD-Import. Gleiche Messung und genau gleiche Kalkulation, aber statt des "
                "Prüfdialogs mit 3D eine kompakte Ergebnisübersicht (Schneidweg, Konturen, Einstiche, Bearbeitungen, "
                "Zusatzarbeiten, Genauigkeit je Teil, Kalkulationsstatus); 3D lässt sich später je Position per "
                "Rechtsklick <i>3D aus STEP nachladen …</i> holen. Spart bis 68 % Arbeitsspeicher, aber nur etwa 5 % "
                "Zeit, deshalb ist er eine Funktion und standardmäßig aus (Einstellungen → Funktionen → "
                "<i>Schnellimport STEP (ohne 3D)</i>, danach Seite <i>STEP-Import: Schnellimport</i>). Die "
                "Kantteil-Gegenprobe ist in beiden Modi 35 % schneller (gleiche Ergebnisse).",
                "Schnellimport STEP ohne 3D als optionale Funktion (Vorgabe aus), Kantteil-Gegenprobe schneller"],
    ["0.9.480", "<b>STEP-Import: langsame Teile nie halbfertig übernehmen</b> ([[step]]): Ein Teil, das noch gemessen "
                "wird, lässt sich im Prüfdialog nicht mehr <i>von Hand nachtragen</i> (das gab ein Rohr mit Länge aus "
                "dem Hüllmaß, aber ohne Bohrungen – z. B. 30 Bohrungen und nur 2 s Laserzeit). Beim Warten auf "
                "langsame Teile zeigt das Fenster Teile und Wartezeit; <i>Nicht mehr warten …</i> fragt <i>Zurück "
                "zur Liste</i> oder <i>Ohne diese Teile übernehmen</i>. Ohne sie fehlen diese Teile im Angebot und "
                "stehen in der Meldung, statt mit falschem Schneidweg übernommen zu werden.",
                "STEP-Import: noch laufende Teile nie halbfertig übernehmen (kein Rohr ohne Bohrungen mehr)"],
    ["0.9.479", "<b>Generalüberholung, Paket 2: schnellerer Start und flüssigere Bedienung</b>: Das Hauptfenster "
                "baut die 29 Seiten der Einstellungen erst, wenn Sie eine davon öffnen ([[einstellungen]]); der "
                "Aufbau des Hauptfensters dauert im Test 1,25 statt 2,1 s. "
                "Statt sieben einzelner Ereignisfilter (Darstellung, Mausrad, Enter-Taste, Zeitwächter, Fensterlage, "
                "Admin-Sperre, Fenstergrößen) gibt es einen gemeinsamen, der jedes Ereignis nur an die Teile gibt, die "
                "es brauchen: Fenster mit vielen Feldern bauen sich spürbar schneller auf. Alle Rechenergebnisse "
                "bleiben gleich (Fingerabdruck aller Positionen geprüft).",
     "Generalüberholung 2: Start und Bedienung schneller"],
    ["0.9.478", "<b>Anfragen löschen und Zusammenführen ohne Wiederkehr</b> ([[anfragen_sammeln]]): Nach dem "
                "Zusammenführen und Kalkulieren erschienen die übernommenen Anfragen wieder als neu, weil ihre "
                "Originale im Anfrage-Ordner liegen blieben. Jetzt kommen sie nach .uebernommen und werden nie neu "
                "angelegt. Neu ist <i>Löschen …</i> mit dem Ordner <i>Gelöscht</i> und <i>Wiederherstellen</i>. Outlook: Kam dieselbe Mail ein "
                "zweites Mal (Inhalt schon in der Anfrage), gehörte sie keiner Anfrage, blieb im Eingang liegen und "
                "wurde nie verschoben. Jetzt wandert sie mit der Anfrage nach In Bearbeitung und Erledigt.",
     "Anfragen löschen; zusammengeführte kommen nicht wieder als neu; Outlook verschiebt auch doppelte Mails"],
    ["0.9.477", "<b>Austauschordner 2.0</b> ([[austausch]]): neue Seite <b>Austausch</b> unter Arbeiten, der "
                "gemeinsame Ordner als Datei- und Projektverwaltung im Programm. Liste oder Kacheln mit Vorschau, "
                "Suche über alle Bereiche (auch Kommentare und Dateiinhalt), Filter nach Typ, Mitarbeiter, Kunde, "
                "Status und Zeitraum, Favoriten, zuletzt verwendet, gespeicherte Suchen. Hochladen per Knopf oder "
                "Ziehen mit Fortschritt; gleicher Name wird nie überschrieben (neue Version, beide behalten oder "
                "überspringen). Automatische Zuordnung zu Angebot, Auftrag, PPEASE-Nr., Anfrage und Kunde, unsichere "
                "Treffer als Vorschlag zum Bestätigen. Verantwortlich, Status, Priorität, Fällig, Aufgabe, "
                "Kommentare mit @Kürzel, Verlauf, Versionen mit Wiederherstellen, Papierkorb (endgültig nur Admin), "
                "Archiv, Bearbeitungssperre mit „in Bearbeitung von …“, Übersicht mit Kacheln und einstellbare "
                "Benachrichtigungen ohne Flut. Ohne Server: Dateien im gemeinsamen Ordner, Angaben über den Abgleich.",
     "Neue Seite Austausch: gemeinsame Dateien mit Zuordnung, Aufgaben, Versionen und Papierkorb"],
    ["0.9.476", "<b>Rechenkern 2.0, Teil 1: schneller bei genau gleichen Ergebnissen</b>: Staffeln rechnen die "
                "Schnittzeit je Position nur noch einmal für alle Stufen, denn sie hängt nicht von der Stückzahl ab "
                "(Staffeln etwa 15–20 % schneller). Beim STEP-Import rechnen die Booleschen "
                "Operationen auf allen Prozessorkernen (U-Profile mit vielen Konturen etwa 1,3× schneller, alle 126 "
                "Prüf-STEPs zusammen 11 %). Jede Zahl bleibt gleich. Neu in der Diagnose: <b>Leistung je "
                "Verarbeitungsschritt</b> mit Median, 95-%-Wert, CPU, Arbeitsspeicher und Anzahl je Schritt "
                "(STEP-Import mit Teilschritten, Optimieren, Kalkulation, Staffeln, PDF …) ([[diagnose]]).",
     "Staffeln und STEP-Import schneller (bitgleich); Leistung je Schritt in der Diagnose"],
    ["0.9.474", "<b>Nesting: Stangenabwicklung und 3D auf CAD/CAM-Niveau</b> ([[nesting]]): neue Hauptansicht "
                "<i>Abwicklung</i> je Materialstange, maßstäblich mit echtem Umfang (Eckradien, Seiten bzw. Grad), "
                "jedes Teil an seinem Platz aus dem Nesting mit Drehung und Wenden, Gehrungen, Bohrungen, Langlöcher "
                "und Gravuren an der richtigen Stelle am Umfang, Endbeschnitt, Schnittfugen, Rest und Greiferrest. "
                "Zoom, Messen, Ebenen ein/aus, waagerecht/senkrecht, Umfang 1:1. <i>3D</i> zeigt die echten "
                "STEP-Teile auf der Stange (sonst aus den Eingaben, nie gestreckt), <i>Technisch</i> die Koordinaten "
                "jedes Schnitts und jeder Kontur. Links die Stangenliste zum Blättern, rechts Infopanel für Stange "
                "und Teil; die letzte Ansicht bleibt gemerkt. Modern gestaltet: Umschalter mit Symbolen (Strg+1–5), "
                "Ebenen-Menü, ruhige Teilfarben in allen Ansichten, Hervorhebung mit Tooltip, Raster, Legende, "
                "Maßpfeile; 3D zoomt auf das gewählte Teil und zeigt Positionsschilder; Koordinatentabelle und Bild "
                "verbunden, Abwicklung als PDF/DXF; Infokarten mit Teilvorschau; Stangenliste mit Belegungsbalken. "
                "Verschnitt zwischen den Teilen (Gehrungsdreiecke, Fugen) rot in Abwicklung und 3D, mit Fläche und "
                "gleichwertiger Länge je Stange. Der 1. Schnitt (Besäumschnitt, Endbeschnitt) ist in Abwicklung, 3D, "
                "Koordinatentabelle und DXF eingezeichnet.",
     "Nesting: Abwicklung je Stange, 3D mit echten STEP-Teilen, Technische Ansicht, moderne Ansichten, PDF/DXF."],
    ["0.9.473", "<b>Eigener STEP-Viewer</b> ([[step_viewer]]): <i>Datei → STEP-Viewer</i> (Strg+Umschalt+O) oder "
                "Rechtsklick auf eine Position → <i>Im STEP-Viewer öffnen …</i> zeigt eine STEP-Datei ohne Angebot: "
                "Format (AP203/AP214/AP242), Einheit und Baugruppe sofort, danach alle Bauteile nach Art, 3D mit "
                "allen Ansichten, Darstellungen und Messwerkzeugen, die Erkennung je Teil (Profil, Wand, Länge, "
                "Schneidweg, Einstiche, Normteil mit Grund) und <b>jede Kontur farbig nach Art</b>. Eine Kontur in "
                "der Liste oder im 3D anklicken zeigt ihre Berechnungswerte; die Summe ist genau der Schneidweg, den "
                "die Position übernimmt, mit Gegenprobe über die 3D-Linien. Art von Hand ändern (auf Wunsch für "
                "künftige Importe gemerkt), ins Angebot übernehmen, dunkler CAD-Hintergrund, Analysestufe "
                "<i>Experte</i> mit feinerem 3D-Netz (Messwerte bleiben gleich) und gemessene Ladezeiten. Die "
                "STEP-Messung liefert dazu je 3D-Linie die Konturnummer; alle Messwerte bleiben bitgleich.",
     "Eigener STEP-Viewer: Konturen farbig mit Berechnungswerten, Erkennung korrigierbar, Experten-Netz"],
    ["0.9.472", "<b>Generalüberholung, Paket 1: schneller und aufgeräumter</b>: Die Datendatei öffnet schneller "
                "(beim Start rund 600 Datenbank-Anweisungen weniger, 0,6 → 0,3 s im Test), weil die Trigger des "
                "Änderungsprotokolls stehen bleiben statt bei jedem Öffnen neu angelegt zu werden. Speichern, "
                "Kopieren und Importe brauchen je Anweisung einen Weg weniger zur Datenbank (Angebot mit 50 "
                "Positionen kopieren 132 → 103 ms); ein Fehler verwirft weiter nur die eine Anweisung. Die "
                "<b>Startseite</b> zeigt die Schnellzugriffe wieder in voller Höhe und mehreren Spalten (nach dem "
                "Öffnen eines Angebots waren sie flach gedrückt). <b>Leere Tabellen</b> zeigen in der Mitte "
                "<i>Keine Einträge</i> statt einer weißen Fläche ([[spalten_waehlen]]). Der Pfeil an Knöpfen mit "
                "Menü (<i>Letzte Angebote</i>, <i>Favoriten</i>, <i>Meldungen</i>) steht rechts neben dem Text. "
                "Meine Werkzeugleiste räumt beim Wechsel des Reiters ihre alten Knöpfe und Menüs weg (vorher kamen "
                "sie bei jedem Wechsel dazu). Alle Rechenergebnisse bleiben gleich.",
     "Generalüberholung 1: Öffnen und Speichern schneller, Startseite, leere Tabellen, Menüpfeile"],
    ["0.9.471", "<b>Produktionsdaten-Intelligenz</b> ([[lernsystem]]): Das Fenster <i>Datei → "
                "Produktionsdaten-Intelligenz …</i> liest jetzt TRUMPF-LST und BLM-BPF (Ordner oder <i>Dateien "
                "importieren …</i>, im Hintergrund, abbrechbar). Jeder Wert steht mit Einheit, Quelle und Deutung im "
                "Reiter <i>Maschinendaten</i>, z. B. Laser an je Leistungsstufe, Verfahrzeit, Einstiche, Konturen, "
                "Positionierungen, Umspannen und Vollkreise; fehlende Werte werden nicht ergänzt. Neu sind die Reiter "
                "<i>Abgleich</i> (12 Werte Kalkulation gegen Maschine und Ursachen der Zeitabweichung), "
                "<i>Genauigkeit</i> (sehr gut nur mit mindestens 10 gemessenen Teilen), <i>Lernanalyse</i> "
                "(Vorschub je Konturklasse groß/mittel/klein aus der Laser-an-Zeit) und <i>Importprotokoll</i>. "
                "Jeder Lernvorschlag bekommt eine Gegenprobe; ist er nicht besser, geht die Freigabe nur mit "
                "Bestätigung. Die KI nennt im Angebots-Check und bei Preis erklären die Datenbasis je Position. "
                "Maschinenprogramme werden nie verändert, ohne Freigabe ändert sich an der Kalkulation nichts.",
     "Produktionsdaten-Intelligenz: LST + BPF lesen, Abgleich mit Ursachen, Genauigkeit, Zeitmodell je Konturklasse"],
    ["0.9.470", "<b>Nesting-Arbeitsplatz 2.0</b> ([[nesting]]): neuer Aufbau mit Bauteilen, Material und Resten "
                "links, dem Bild in der Mitte (Bearbeiten 2D, Stangenbild wie in der Optimierung, 3D), Kennzahlen "
                "rechts und Optimierungsvergleich, Kosten, Berechnungsprotokoll und CSV-Export unten; Bereiche ein- "
                "und ausblendbar. Teile lassen sich mit der Maus frei auf der Stange, auf eine andere oder eine neue "
                "Stange ziehen (geprüft, Reihenfolge bleibt so), Stangen auflösen und von Hand verschachteln, mit "
                "Rückgängig, Wiederholen und Zurücksetzen je Abmessung oder alles. Das Bild zeigt Gehrungen "
                "ineinander, gemeinsame Schnitte, Schnittfugen, Rest/Verschnitt, Maßkette und Lineal, auch im "
                "Stangenbild des Angebots. Neue Strategien <i>F Wenigste Stangen</i>, <i>G Geringster Verschnitt</i>, "
                "<i>H Schnellrechnung</i>; jede Strategie wird technisch geprüft (unzulässige nie empfohlen); die "
                "Zeile „aktuell“ zeigt den gespeicherten Plan. Schneller: gleiche Zwischenergebnisse je Abmessung "
                "nur einmal (große Baugruppe 6/12 m 20,6 s → 4,4 s, Ergebnis bitgleich); während der Rechnung "
                "Live-Stand. Rechtsklick im Stangenbild öffnet die Stange im Arbeitsplatz; der Reiter Optimierung "
                "schlägt eine bessere Verschachtelung mit gerechnetem Vorteil vor.",
     "Nesting-Arbeitsplatz 2.0: neuer Aufbau, Teile ziehen, von Hand verschachteln, 3D, Machbarkeit, schneller"],
    ["0.9.469", "<b>Staffelpreise = Angebotskalkulation</b>: Jede Staffelstufe kostet jetzt Cent für Cent so viel wie "
                "ein normales Angebot mit derselben Menge. Bisher fehlten in den Staffeln Rabatt, Verpackung, "
                "Finanzierung, Runden und Frachtfrei des Angebots (Staffel z. B. 4,7 % teurer als das Angebot bei "
                "gleicher Menge). Gewinn, Zuschläge, Gaspreise und alle anderen rechenrelevanten Einstellungen "
                "rechnen die Stufen neu, nie mehr veraltete Werte. Neu: Unterreiter <b>Übersicht</b> im Reiter "
                "Staffeln mit Herstellkosten, Material, Maschine, Personal, Zusatz, Gemeinkosten, Gewinn, Netto, "
                "Deckungsbeitrag, Marge und Gegenprobe je Stufe ([[staffel_wie_angebot]]). Das Fenster einer Stufe "
                "ist jetzt aufgebaut und wird bedient wie ein eigenes Angebot: Reiter Positionen, Kalkulation, "
                "Schnittplan, Einstellungen und Übersicht, Summenzeile und <b>Übernehmen und rechnen</b>.",
     "Staffelpreise rechnen wie das Angebot; Stufenfenster wie ein eigenes Angebot"],
    ["0.9.468", "<b>Programmierter Schneidweg und Laserzeit aus der TRUMPF-LST</b> ([[trumpf_programm]]): Das "
                "Programm liest den Schneidweg aus dem NC-Teil der LST wie das Abwicklungsbild der "
                "Programmiersoftware, je Kontur getrennt in Anfahrt, Schnitt, Trennschnitt und Restzerteilung, und "
                "versetzt ihn um die halbe Schnittfuge zur Teilkante. Als Schneidweg gilt jetzt die Schnittlänge am "
                "Material; die <i>Cutting length</i> der LST (mit Anfahrten und Kopfweg um die Ecken) steht als "
                "Maschinenweg im Bericht. Jede Kontur wird groß, mittel oder klein eingeteilt, der Bericht nennt "
                "Anzahl und Länge je Klasse. Eine LST mit einem Teil wird als exaktes 3D-Rohr gebaut und wie eine "
                "STEP-Datei gemessen (auch die TUBX daneben nimmt das Teil aus der LST). <b>Zeiten</b>: Alle Zeiten der "
                "LST werden übernommen: Laser an als reine Laserzeit (Einstiche enthalten), Laser aus als Verfahren "
                "und Drehen, gemessene Zeit vor berechneter. Nur was fehlt (Nebenzeit, Messen, Entnahme, Beladen), "
                "rechnet das Programm wie bisher dazu. Einstellungen unter STEP-Import, "
                "TRUMPF-Programme. LST-Dateien lassen sich jetzt auch wie STEP-Dateien ziehen und im Ablagefeld "
                "wählen. BPF-Programme zeigen ihre Geschwindigkeitsstufen.",
     "TRUMPF-LST: Schneidweg am Material, Konturklassen, 3D-Messung, alle LST-Zeiten übernommen"],
    ["0.9.467", "<b>12 m nur noch mit echtem Kostenvorteil</b> ([[lieferlaengen]]): Eine zentrale Entscheidung "
                "vergleicht 6 m, andere Lieferlängen und 12 m mit Zuschnitt über die Gesamtkosten (Material, "
                "Beladungen, Zuschnitt, Handhabung langer Stangen, verwertbare Reste nur mit Lager und Reststücken). "
                "Neu: das Programm wählt die empfohlene Länge beim Optimieren selbst (abschaltbar), im Angebot und in "
                "jeder Staffel je Menge gleich; von Hand gewählte Längen gelten vor. Der Vergleich zeigt "
                "<i>Materialoptimierung</i>: Rohre 6 m / 12 m, Material-, Verschnitt- und Gesamtkosteneinsparung "
                "(€ und je Teil) mit Empfehlung. Auch der Nesting-Arbeitsplatz nimmt 12-m-Zuschnitte nur noch mit "
                "diesem Kostenvorteil.",
     "12-m-Zuschnitt nur bei Gesamtkostenvorteil, automatisch je Angebot und Staffel"],
    ["0.9.466", "<b>Update-Paket bauen</b>: Das Werkzeug für das Online-Update brach auf Windows nach dem fertigen "
                "Paket ab, wenn im Änderungstext ein Sonderzeichen stand, das die Windows-Konsole nicht darstellen "
                "kann (z. B. ein Pfeil). Jetzt erscheint so ein Zeichen in der Ausgabe als Ersatztext und das "
                "Paket wird fertig gebaut. Am Programm selbst ändert sich nichts.",
     "Update-Paket: kein Abbruch mehr bei Sonderzeichen im Änderungstext (Windows-Konsole)"],
    ["0.9.465", "<b>Keine Hänger mehr nach dem ERP-Einkauf</b> ([[erp_preise]]): Mit vielen eingelesenen Käufen "
                "hat das Programm bei jedem Klick auf <i>Optimieren</i>, <i>Material …</i>, <i>Übernehmen</i>, auf "
                "der Seite Material und im STEP-Import alle EK-Artikel neu erkannt (rund 9 Sekunden je Klick, beim "
                "Einlesen der EK-CSV über eine Minute und beim Anlegen aus dem EK über zwei Minuten). Jetzt wird jede "
                "EK-Bezeichnung nur einmal je Stammdaten-Stand erkannt und die Suche nach dem Profil ist schneller; "
                "das Ergebnis ist genau dasselbe. Die Prüfliste ERP-Artikel zeigt Profil, Werkstoff und Oberfläche "
                "als Text, die Auswahlfelder erscheinen beim Klick auf die Zeile. Gemessen mit 30.000 Käufen und "
                "1.700 Profilen: Erkennung 87 s → 0,8 s, danach 0,05 s; Prüfliste öffnen 1 s. <b>Programmstart</b>: "
                "die Prüfspalte der Stammdaten baute je Zeile alle Auswahllisten neu (mit vielen Profilen viele "
                "Sekunden; Nachbau 17 s → 4,7 s für den Fensteraufbau), die Seite Material liest die Käufe nur "
                "noch einmal. <b>Schweißbaugruppen-Editor</b>: das 3D-Modell mit Kanten wird beim Öffnen nur noch "
                "einmal gebaut statt zweimal. Für das Fenster <i>Schneidweg berechnen</i> und das 3D-Bild stehen "
                "neue Messabschnitte im Zeitwächter (Supportpaket zeigt die Ursache).",
     "Hänger behoben: Optimieren/Material nach ERP-Import (87 s -> unter 1 s), Programmstart, BG-Editor öffnen"],
    ["0.9.464", "<b>BLM-Programme einlesen: ARTUBE und BPF</b> ([[blm_programm]]): ArTube-Projekte (.artube) und "
                "Teileprogramme für BLM/Adige-Rohrlaser (.bpf, z. B. LT7/LT8) gehen wie eine STEP-Datei durch den "
                "STEP-Import – <i>Neue Position → Aus BLM-Programm</i>, Ziehen, Ablagefeld, Ordner, ZIP und Anfragen. "
                "Aus dem BPF kommt der Querschnitt exakt, jede Kontur wird entlang des Schneidwegs ausgeschnitten, Kreise "
                "werden exakte Bohrungen; Anfahrwege zählen nicht, vom CAM geteilte Konturen werden wieder eins. Die "
                "ARTUBE nimmt das BPF daneben, sonst ihr 3D-Netz mit exakt nachgebohrten Bohrungen. Geprüft mit einem "
                "echten Teil: Volumen gleich dem Wert im BLM-Programm.",
     "BLM ArTube (.artube) und BPF-Programme (.bpf) wie STEP einlesen: Profil exakt, Konturen, Bohrungen, 3D"],
    ["0.9.463", "<b>ERP-EK: S355 nicht mehr als Corten</b> ([[erp_preise]]): <i>Profile und Werkstoffe aus dem EK "
                "anlegen</i> (läuft nach jedem Einlesen) hat seit 0.9.459 EK-Artikel mit „S355“ und „EN 10219“ "
                "ohne genaue Güte dem Werkstoff <b>S355J2WH wetterfest</b> zugeordnet statt S355 EN 10219. Jetzt "
                "gilt die Grundgüte; Sondergüten nur, wenn sie in Bezeichnung oder Artikelnummer stehen. Falsch "
                "gemerkte Zuordnungen werden beim ersten Start einmalig vergessen und neu erkannt; Angebote bleiben "
                "unverändert. Gemessen: 10.000 EK-Zeilen (Stahl, Edelstahl, Alu) lesen in rund 5 Sekunden ein.",
     "ERP-EK: S355 EN 10219 nicht mehr als S355J2WH (Corten), falsche Zuordnungen einmalig repariert"],
    ["0.9.462", "<b>Zukaufartikel ohne zentrale Datenbank</b> ([[zukauf_optional]]): Neuer Schalter Einstellungen → "
                "Funktionen → <b>Zentrale Zukaufartikelverwaltung</b>, Vorgabe aus. Dann gehören Zukaufartikel nur "
                "zum Angebot: keine Auswahl aus dem Stamm, STEP-Import, Blech-Editor, Schnellanlage und EK eintragen "
                "legen alles nur im Angebot an, und beim Öffnen, Rechnen und Prüfen wird der Artikelstamm nicht "
                "gelesen. Kategorien, Lieferanten und Materialgruppen bleiben. Neu im Dialog <b>Zukaufteile …</b>: "
                "▲▼ für die Reihenfolge, <b>Mehrere hinzufügen …</b> (Liste, auch aus Excel), <b>Aus anderem "
                "Angebot …</b> (unabhängige Kopie), Spalte EK gesamt und die Summe mit EK, VK netto, MwSt. und "
                "brutto. Umschalten ändert keine Angebote und keine Stammartikel; Kalkulation und PDFs bleiben gleich.",
     "Zukaufartikel nur im Angebot (zentrale Verwaltung optional), Dialog mit Reihenfolge, Mehrere hinzufügen, "
     "Kopie aus anderem Angebot und Summe mit MwSt."],
    ["0.9.461", "<b>Nesting-Arbeitsplatz und Verschachtelung auf CAD/CAM-Niveau</b> ([[nesting]]): im Reiter "
                "Optimierung je Abmessung fünf Strategien gegen den bisherigen Schnittplan (A wenigstes Material, "
                "B geringste Materialkosten, C Reststücke zuerst, D schnellste Fertigung, E ausgewogen in €). "
                "Standard 6 m und 12 m mit Zuschnitt (die ganze 12-m-Stange "
                "wird bezahlt), Stangenbild maßstäblich mit Teilen, Schnitten, Rest und Verschnitt, Teile von Hand "
                "umsetzen (geprüft, nie überbelegt), Einkauf und kalkulatorische Kosten getrennt, lokale Hinweise. "
                "Reststücke nur mit Lager und Reststücken (Vorgabe aus); Lagerposten mit Zustand frei/gesperrt/"
                "Ausschuss und Spalte verwertbar. Ohne Wahl rechnet jedes Angebot genau wie bisher. Das "
                "Kundenangebot zeigt nichts davon.",
     "Nesting-Arbeitsplatz: Strategien A–E je Abmessung, 6 m und 12 m mit Zuschnitt (ganze Stange bezahlt), "
     "Teile von Hand umsetzen ([[nesting]])."],
    ["0.9.460", "<b>Lieferzeit je Material aus dem ERP-Einkauf</b> ([[material_datenbank]]): der EK-Import liest den "
                "Liefertermin (L-Termin); je Material steht die durchschnittliche zugesagte Lieferzeit (Liefertermin "
                "minus Erfassungsdatum, dazu kürzeste und längste) in der Materialübersicht, im Lieferantenvergleich "
                "und im Fenster <i>Material je Abmessung</i>. Dafür die EK-CSV einmal neu einlesen. Im Fenster "
                "<i>Material je Abmessung</i> neu: Spalte <b>ERP-Vorschlag</b> (ein Klick trägt den Kauf als Meterpreis "
                "dieses Angebots ein) und <b>Lieferant (Vorschlag)</b> zum Bedarf. In der <b>Vorschau des ERP-Imports</b> "
                "lassen sich nicht zuordenbare Zeilen von Hand zuordnen (die Artikelnummer wird gemerkt), und sie zeigt, "
                "welche offenen Angebote danach anders rechnen. Im Prüfdialog des STEP-Imports stehen die Werkstoffe "
                "aus dem Materialstamm oben. Behoben: kurze Preislisten mit Semikolon und Dezimalkommas in der "
                "Bezeichnung wurden nicht gelesen.",
     "Lieferzeit je Material aus dem ERP-Einkauf, ERP-Vorschlag und Lieferantenvorschlag im Fenster Material je "
     "Abmessung, Zuordnen in der Import-Vorschau"],
    ["0.9.459", "<b>Neue Seite Material</b> ([[material_seite]]) in der Seitenleiste: jedes Material (Abmessung × "
                "Werkstoff) als eine Zeile mit Gewicht, €/kg, €/m, Handelslängen, Lieferant, Preisstand und "
                "Verwendung. <b>Suche</b> beim Tippen (<i>40x40x2</i>, <i>Rundrohr 42,4x2 S235</i>, <i>1.4301</i>, "
                "<i>V2A</i>), Filter mit Anzahl, Favoriten, Zuletzt, Häufig und eine <b>Preismatrix</b> je Profilart. "
                "Rechts Übersicht, <b>mehrere Lieferanten je Material</b> mit Gültigkeit, Lieferzeit, Mindestabnahme "
                "und Bestellnummer, Alternativen, Verwendung und Verlauf. <b>Vergleich</b> mit Verschnitt bei den "
                "Teilen des offenen Angebots, Preisliste importieren (CSV/Excel), Mehrfach ändern, Duplizieren, "
                "Archivieren, Zuweisen an Positionen (im Angebot: <i>Material suchen und zuweisen …</i>). "
                "<b>Prüfvorschläge</b> laufen lokal ohne Internet und ändern nur nach Übernehmen, nie Güte oder "
                "technische Werte. Im Abmessungs-Fenster: theoretischer Verbrauch gegen Einkauf, Mindestabnahme und "
                "Reststücke (nur Meldung). Festgeschriebene Angebote halten jetzt auch die Dichte fest. "
                "<b>ERP-Einkauf (EK-CSV)</b> direkt auf der Seite: Spalten ERP Ø, letzter Kauf, Abweichung und "
                "Vorschlag, Reiter <b>Preishistorie</b> mit Kurve, Trend und Tabelle je Monat, <b>Preisvorschläge</b> "
                "aus der Historie (nur mit Klick übernommen) ([[material_erp]]). Im Angebot wird ein ERP-Kauf nur noch "
                "<b>direkt eingesetzt</b>, wenn er höchstens 4 Wochen alt ist und die Stangenzahl auf ±2 passt "
                "(einstellbar), sonst nur Vorschlag. <b>Profile und Werkstoffe aus dem EK anlegen</b> mit Norm und "
                "Naht (EN 10219 geschweißt, EN 10210 nahtlos/warm, EN 10305), und beim STEP-Import der Werkstoff je "
                "Profil nach dem Einkauf als <b>Vorauswahl</b>. Bestehende Stammdatenpreise ändern sich nicht von "
                "selbst. <b>Materialdatenbank</b> ([[material_datenbank]]): Die Seite hat jetzt die Bereiche "
                "Dashboard, Materialübersicht, Werkstoffe, Abmessungen, Materialkombinationen, Einkaufspreise, "
                "Lieferanten, ERP-Import, Preisverlauf, Importhistorie und Einstellungen. Neuer <b>Materialstamm</b> je "
                "Abmessung × Werkstoff mit <b>Artikelnummer aus dem ERP</b> (aus beiden Importen), aktiv/inaktiv. "
                "Neuer <b>Import Materialstamm und EK-Preise</b> (CSV oder Excel, Spalten zuordnen, Importprofile, "
                "€/m, €/kg, €/t, €/Stange) mit <b>Vorschau</b> in sieben Gruppen, Übernahme erst nach Bestätigung, "
                "<b>Importhistorie mit Rückgängig</b> und Preisverlauf mit Herkunft. Vorhandene Materialien werden "
                "zuerst über <b>Artikelnummer und Bestellnummer</b> erkannt; unklare Werkstoffe rät das Programm nie. "
                "Lieferanten mit Staffel, Verpackungseinheit und bevorzugtem Lieferanten, dazu "
                "<b>Lieferantenvergleich</b>; Export auch als Excel. Datenbank Schema 103.",
     "Neue Seite Material mit Materialdatenbank: Materialstamm mit Artikelnummern, ERP-Import mit Vorschau und "
     "Rückgängig, Preisverlauf, Lieferantenvergleich, EK-Historie, Preisvorschläge."],
    ["0.9.458", "<b>Kundenverwaltung mit eigenem Menü</b> ([[kunden]]): Reiter und Menü <i>Kunden</i> mit "
                "Kundenübersicht (Tabelle oder Karten, Live-Suche, Filter Status und Gruppe, Export Excel/CSV), "
                "<b>Kundenprofil</b> mit acht Reitern (Kennzahlen Umsatz, Angebote, Aufträge, Quote, offene Angebote; "
                "Stammdaten mit Rechnungs-, Liefer- und Standortadressen; beliebig viele <b>Ansprechpartner</b> mit "
                "Rollen Haupt/Einkauf/Technik/Buchhaltung; Angebote; Aufträge; Dokumente; Historie aller Änderungen; "
                "interne Notizen), mehrstufige Eingabemaske (Kundennummer immer von Hand, Hinweis auf die zuletzt vergebene) und "
                "<b>Dublettenprüfung</b> (Name ohne Rechtsform, USt-ID, E-Mail/Domain, Telefon, Anschrift; nie "
                "automatisch zusammengeführt), Archivieren und Duplizieren. Im Angebotskopf Kundensuche <b>…</b>, "
                "Auswahl von Ansprechpartner und Lieferadresse; beides steht im PDF, in der Angebotsakte und geht in "
                "den Auftrag. Bestehende Kunden werden beim Update ergänzt (nichts geht verloren). "
                "<b>Kunde aus der Anfrage</b> ([[anfragen]]): <i>Kunde ändern …</i> zeigt erkannte Kunden mit Punkten "
                "und Gründen (auch E-Mail der Ansprechpartner, USt-ID, Telefon) und die Gegenüberstellung "
                "<i>Datenbank | Neue E-Mail</i>; übernommen wird nur, was du anhakst. <i>Neuen Kunden anlegen …</i> "
                "füllt die Eingabemaske aus der Signatur (Firma, Anschrift, Telefon, Mobil, Website, USt-ID, "
                "Ansprechpartner mit Position). Datenbank Schema 102.",
     "Kundenverwaltung: Menü Kunden, Kundenprofil, Ansprechpartner, Lieferadressen, Dublettenprüfung, im Angebot "
     "wählbar; Kunde aus der Anfrage mit Gegenüberstellung."],
    ["0.9.457", "<b>Zusatzarbeiten: Zeit aus dem Stundensatz</b> ([[zusatz_global]]): Freie allgemeine "
                "Zusatzarbeiten ohne eigene Zeit bekommen ihre Zeit automatisch: interne Kosten (ohne Kosten: Preis) "
                "je Einheit ÷ Stundensatz. Der Stundensatz steht in Einstellungen → Zuschläge und Preise (Vorgabe 60 €/h). "
                "Die Zeit steht grau in der Spalte Zeit, eine eigene Zeit überschreibt sie. Preise ändern sich nicht.",
     "Zusatzarbeiten: Zeit automatisch aus dem Stundensatz."],
    ["0.9.456", "<b>Anfragen: Rückfrage nachfassen, Wichtig zuerst, breiter lernen, Erkennung je Woche</b> "
                "([[anfrage_stufe2]]). Wartet eine Rückfrage an den Kunden länger als 3 Arbeitstage (einstellbar), "
                "zeigt die Anfrage das in Rot, der Schnellfilter „Nachfassen“ findet sie, und „Erinnerung …“ öffnet "
                "in Outlook eine Antwort mit den Fragen der Rückfrage (gesendet wird nur von dir). Nach der Antwort "
                "steht da, welche fehlenden Angaben jetzt da sind. „Wichtig zuerst“ sortiert nach Frist, Priorität, "
                "Mail-Art, Kunde und Menge und zeigt die Gründe. Das Lernen aus Korrekturen gibt es jetzt auch für "
                "das Sachgebiet und den Bearbeiter, jeweils erst nach Freigabe durch einen Admin. Die Auswertung "
                "zeigt die Erkennung je Woche. <b>Fehler behoben</b>: „Kunde ändern …“, „Neuen Kunden anlegen …“, "
                "„Intern (ohne Kunde)“ und „Angebot verknüpfen …“ in einer Anfrage taten nichts. Eingeschaltete "
                "Schnellfilter sind jetzt deutlich blau, und „Filter zurücksetzen“ stellt alle Filter auf Vorgabe.",
     "Anfragen: Rückfragen nachfassen, Wichtig zuerst, Lernen für Sachgebiet und Bearbeiter, Erkennung je Woche; "
     "Kunde ändern/anlegen geht wieder, Filter zurücksetzen."],
    ["0.9.455", "<b>Zusatzarbeiten flexibel</b> ([[zusatz_global]]): Neuer Unterreiter <b>Kalkulation → Zusatzarbeiten</b> im Angebot "
                "für Leistungen des <b>ganzen Angebots</b> (Bezeichnung, Menge, Einheit Stück/m/m²/h/min/kg/pauschal/%, "
                "Preis je Einheit, Gesamt, Beschreibung; intern Kosten und Zeit). Standardpreis aus der Verwaltung "
                "wird vorgeschlagen und im Angebot festgehalten. Im Kundenangebot stehen sie als eigene Zeilen unter "
                "den Positionen. Je Position neu der Haken <b>Preis = Verkauf</b> für feste Einheitspreise (z. B. "
                "Entgraten 2,50 € je Stück). Warnung bei doppelt hinterlegten Leistungen, Übertragen auf mehrere "
                "Positionen, Darstellung im PDF wählbar: zusammengefasst (wie bisher), detailliert oder nur "
                "Gesamtpreis. Ohne neue Einträge bleiben alle Preise gleich.",
     "Zusatzarbeiten fürs ganze Angebot, feste Einheitspreise je Position, PDF-Darstellung wählbar."],
    ["0.9.454", "<b>Fehler behoben</b>: Das Info-Panel rechts meldete einen unerwarteten Fehler, wenn es sich zeigte, "
                "während ein Angebot gerade geöffnet wurde. Es wartet jetzt, bis das Angebot fertig aufgebaut ist.",
     "Info-Panel: kein Fehler mehr beim Öffnen eines Angebots."],
    ["0.9.453", "<b>CSV für PPEASE wie PROfirst</b> ([[csv_export]]): Ein <b>Satz steht als eine Zeile</b> in der "
                "Positionsdatei (ArtikelNr. = Satzname, Menge = Anzahl Sätze, Stückpreis = Satzpreis wie im PDF); "
                "abschaltbar mit der Einstellung <i>CSV-Export: jeden Satz als eine Zeile</i>. Werkstofftyp, "
                "Artikeltext, Kommentar und Arbeitsgänge enthalten nur noch einfache Zeichen (<i>Rundrohr 54x2</i> "
                "ohne Ø, <i>Oberflaeche</i>), weil PPEASE aus Ø ein <i>?</i> und aus ä ein Leerzeichen machte. "
                "<b>Sicherung</b>: Angebotsdokumente mit sehr langem Pfad (Mails mit langem Betreff) werden jetzt "
                "mitgesichert statt als <i>nicht lesbar</i> gemeldet. Das tempo.log nennt beim Öffnen der Anfragen "
                "und zwischen <i>Messen</i> und dem Prüfdialog jetzt die einzelnen Schritte (für Hänger).",
     "CSV: Satz als eine Zeile wie PROfirst, Texte ohne Ø/Umlaute für PPEASE; Sicherung mit langen Pfaden."],
    ["0.9.452", "<b>STEP-Import messbar</b>: Das tempo.log nennt jetzt auch bei Dateien, die in einem Prozess gemessen "
                "werden, die Zeit je Schritt (Lesen, Umwandeln/Heilen, Struktur, Kopien, Körper messen, Baugruppe "
                "auswerten). <b>Eigenes KI-Modell</b>: <i>Trainingsdaten exportieren</i> nimmt jetzt auch von Hand "
                "eingeordnete STEP-Teile mit (Zukaufteil oder Fertigungsteil, gemerkte Arten); der Prüfsatz prüft sie "
                "als <i>eigene STEP-Teile</i>. Die Maße misst weiter nur der CAD-Kern. Messwerte unverändert.",
     "STEP: Zeit je Schritt im tempo.log; KI-Trainingsdaten mit von Hand eingeordneten STEP-Teilen."],
    ["0.9.451", "<b>STEP-Import: Schritte sichtbar</b>. Das Fortschrittsfenster zeigt jetzt auch den Schritt der "
                "Messung (<i>Datei gelesen</i>, <i>Körper messen</i>, <i>Baugruppe auswerten</i>) und wie viele gleiche "
                "Körper die Messung ihres Vorbilds übernehmen. Im tempo.log steht je Datei, wie lange Lesen, "
                "Umwandeln/Heilen, Nähen, Struktur und Kopiensuche gedauert haben. Messwerte unverändert.",
     "STEP-Import: Schritt der Messung im Fortschritt, Dauer je Schritt im tempo.log."],
    ["0.9.450", "<b>Normteile korrigieren und lernen</b>: <i>Doch Fertigungsteil</i> in der Liste <i>Zukaufteile …</i> "
                "geht jetzt auch für erkannte Normteile, die voll gemessen sind. Was du annimmst oder zurücknimmst, "
                "merkt sich das Programm je Bauteilname und Geometrie und ordnet dieselben Teile beim nächsten Import "
                "gleich so ein (mit Datum im Grund, in der Lernzentrale vergessbar, an allen Plätzen). Unter der "
                "Teileliste zeigt die neue Zeile <b>Kalkulation</b> die Aufteilung in Rohrlaser-Teile, Bleche, "
                "Dreh-/Frästeile, Normteile und ungeklärte Vorschläge. <b>Nahtsuche schneller</b>, Ergebnis identisch: "
                "Berührung zuerst per Schnitt geprüft (MASTER TOWER 379 statt 392 s, Кузов 127 statt 135 s).",
     "STEP: Normteile von Hand zur Fertigung und zurück, Entscheidung gelernt; Zeile Kalkulation; Nahtsuche schneller"],
    ["0.9.449", "<b>Schnittoptimierung rund doppelt so schnell, Ergebnis identisch</b>: Große Angebote optimieren "
                "deutlich schneller (500 Positionen mit 5.224 Teilen 4,6 statt 8,8 Sekunden), jeder Schnittplan Zahl für "
                "Zahl gleich. <b>Ergebnisprüfung</b>: Enthält eine Kalkulation eine ungültige Zahl (NaN/∞), zeigt der "
                "Angebots-Check den FEHLER <i>Rechenfehler</i> statt eines falschen Preises. Bricht eine Kalkulation ab, "
                "rechnet das Programm sie einmal ohne Zwischenspeicher neu. <b>Diagnose</b> nennt Befunde mit "
                "Empfehlung, Datenbank-Antwortzeiten, fehlgeschlagene Berechnungen und laufende Hintergrundaufgaben.",
     "Rechenkerne: Optimieren ~2× schneller (bitgleich), Ergebnisprüfung, Wiederherstellung, Diagnose-Befunde"],
    ["0.9.448", "<b>Normteile in der 3D-Ansicht der Baugruppe</b>: Zukaufteile (Schrauben, Muttern, Niete, Scheiben …) "
                "sind im STEP-Prüfdialog jetzt dunkelgrau mit eigenem Legendeneintrag und bleiben sichtbar. Die Auswahl "
                "neben <i>Zukaufteile …</i> zeigt <i>alle Teile</i>, <i>ohne Zukaufteile</i>, <i>nur Zukaufteile</i> oder "
                "<i>nur unsichere Vorschläge</i> (ersetzt das Häkchen „in 3D ausblenden“). <b>STEP-Import großer "
                "Baugruppen noch schneller</b>, Ergebnis identisch: Die Suche nach gezeichneten Schweißnähten misst die "
                "Abstände nur noch zwischen nahe liegenden Flächen (MASTER TOWER 469 statt 524 Sekunden, Pizza-Ofen 211 "
                "statt 265 Sekunden).",
     "STEP: Normteile im 3D dunkelgrau mit Filter, Schweißnaht-Suche schneller (bitgleich)"],
    ["0.9.447", "<b>STEP-Import schneller, Ergebnis identisch</b>: Große Baugruppen mit vielen Körpern sind "
                "deutlich schneller gemessen (MASTER TOWER mit 1080 Körpern 512 statt 755 Sekunden), weil bei der "
                "Suche nach gezeichneten Schweißnähten nur noch Rohre, Bleche und Profile als Nachbarn genau vermessen "
                "werden. Rohre mit vielen Konturen messen rund 10 % schneller (Schwenkwinkel). Geprüft mit 126 Test-STEPs und 5 "
                "echten Baugruppen: jeder Messwert ungerundet gleich. <b>Normteile laut Name</b> (DIN 933, DIN 7337, "
                "ISO 4032 …, rund und bis 150 mm) werden nur noch als Zukaufteil gemessen, ohne Rohr-/Blechsuche – "
                "gleiche Maße und Einordnung, ein Blindniet 0,06 statt 12,5 Sekunden. Ist die eingebaute "
                "Zukaufteil-Erkennung ausgeschaltet, wird wie bisher alles voll gemessen.",
     "STEP: große Baugruppen bis 1,5× schneller (bitgleich), Normteile laut Name nur als Zukaufteil gemessen"],
    ["0.9.446", "<b>Eigenes KI-Modell: Modellversionen, Prüfsatz und Trainingsdaten</b> ([[ki_modellversionen]]): "
                "Neuer Reiter <i>Modellversionen</i> in der KI-Zentrale. Jede Modellversion steht im Register mit "
                "Prüfsumme, Lizenz, Trainingsdaten und Status; <b>Prüfen</b> startet einen fachlichen Prüfsatz (19 "
                "Aufgaben aus dem Alltag plus eigene Testfälle), <b>Aktivieren</b> geht nur mit bestandener, nicht "
                "schlechterer Prüfung (sonst mit Begründung), <b>Rolle zurücksetzen</b> holt die vorige Version zurück. "
                "<b>Trainingsdaten exportieren</b> schreibt bestätigte Fälle anonymisiert, bereinigt und fest getrennt "
                "(90/10) mit Manifest für das Training auf einem eigenen PC – alles ohne Internet. Unter jeder Antwort "
                "des KI-Assistenten steht jetzt das <b>Vertrauen</b> (hoch/mittel/niedrig mit Grund). Die "
                "KI-Einstellungen gehen über die Admin-Vorgaben (Bereich KI-Plattform) an alle PCs.",
     "KI-Modellversionen mit Prüfsatz, Freigabe, Zurücksetzen und Trainingsdaten-Export; Vertrauen im Assistenten"],
    ["0.9.445", "<b>KI-Modelle schneller und ohne Warten importieren</b> ([[ki]]): Der Import läuft im Hintergrund mit "
                "Fortschritt und <i>Abbrechen</i>, das Programm bleibt bedienbar. Aus einem Netzwerkordner oder OneDrive wird die "
                "Modell-Datei zuerst einmal auf den PC kopiert (Ollama liest sie sonst zweimal über das Netz). Ohne "
                "Markierung überspringt <i>Importieren</i> Modelle, die Ollama schon hat.",
     "KI-Modell-Import im Hintergrund mit Fortschritt, schneller aus Netzwerkordnern"],
    ["0.9.444", "<b>STEP-Import großer Baugruppen mit gezeichneten Schweißnähten schneller</b>: Die Zuordnung "
                "„Schweißnaht als Körper“ prüft jeden Nachbarkörper nur noch einmal und erkennt sicher nahe Punkte "
                "ohne aufwendige Abstandsrechnung. Pizza-Ofen (231 Körper): 186 statt 816 Sekunden, Ergebnis "
                "identisch. Vorher lief die Messung dort ins Zeitlimit, und 155 Schweißnaht-Körper kamen als "
                "„Drehteil“ in die Liste; jetzt stehen sie richtig als Schweißnaht (Körper) im Bericht.",
     "STEP: große Baugruppen mit Schweißnaht-Körpern bis 4× schneller, Nähte richtig erkannt"],
    ["0.9.443", "<b>Plausibilitätsprüfung beim STEP-Import</b> ([[plausibilitaet]]): ungewöhnliche Wandstärke "
                "(nicht in den Stammdaten bzw. kein Normmaß), ungleiche Wand, unpassendes Innenmaß, nicht geschlossene "
                "Körper, Sonderkonturen und ein Name, der eine andere Wand nennt als gemessen, machen das Teil gelb "
                "mit Grund „Plausibilität“ (nie rot). Nur Hinweise aus den Messwerten, kein Maß wird geändert; die "
                "Qualitäts-KI nennt die Befunde je Position. "
                "<b>STEP-Import schneller bei U-, C- und offen gezeichneten Profilen</b> ([[offene_rohre]]). Die "
                "Messung hat jede Boolesche Operation (Teil mit ergänzter Wand vereinen, Stege, Fenster ausschneiden, "
                "Schweißnaht schließen) zweimal gerechnet; jetzt genau einmal. Ein U-Profil 80×40×4 mit Konturen misst "
                "in 11 statt 19 Sekunden. Geprüft an allen 126 Test-STEPs: Profil, Maße, Länge, Konturen und "
                "Schnittlängen bleiben gleich; nur bei drei offen gezeichneten U-Profilen liegen die Stützpunkte der "
                "Konturlinie (Variante „aus dem Rohr“) etwas anders auf derselben Kontur (höchstens 0,04 mm).",
     "STEP-Import: Plausibilitätsprüfung der Messwerte; U-/C-Profile und offene Rohre bis 40 % schneller"],
    ["0.9.442", "<b>Fehler behoben:</b> Die <b>KI-Zentrale</b> ([[ki]]) ging unter Windows nicht auf "
                "(„ArgumentError: int too long to convert“). Ursache war eine Speichermessung, die eine Windows-Einstellung "
                "für das ganze Programm verstellt hatte. Die Messungen sind jetzt voneinander getrennt; schlägt eine fehl, "
                "zeigt die KI-Zentrale den Wert nur als unbekannt.",
     "KI-Zentrale öffnet wieder (Absturz „int too long to convert“ behoben)"],
    ["0.9.441", "<b>Update hängt nicht mehr an eigenen Programmdateien</b> ([[updates]]): Hilfsprozesse für "
                "Schnittpläne und STEP-Gegenprobe werden vor dem Austausch beendet, eigene offene Dateien "
                "(z. B. _internal/base_library.zip) freigegeben. Hält noch ein weiterer Prozess des Programms eine "
                "Datei, fragt das Update: <i>Ja</i> beendet ihn und setzt fort.",
                "Update: Hilfsprozesse beendet, eigene Dateien freigegeben, Rückfrage bei Programm-Resten"],
    ["0.9.440", "<b>Preisleiter, Gewinn und Marge, Wirtschaftlichkeit</b> ([[preisleiter]]): Kacheln <i>Gewinn und "
                "Marge</i> und <i>Wirtschaftlichkeit</i> (Ampel gut, knapp, kritisch) im Angebot; <i>Ausgaben → "
                "Preisleiter …</i> mit Preisuntergrenze, Mindest- und Zielpreis, je Stufe Aufschlag und Marge, "
                "<i>Auf Zielmarge setzen</i>. Neue Einstellung <i>Zielmarge</i>. Die Marge wird an einer Stelle "
                "gerechnet; Rabatt und Rundung zählen jetzt mit. Staffelkurve mit Gesamtpreis, Gewinn und Marge; "
                "Trefferquote je Gewinnhöhe als Hinweis; Angebots-Auswertung mit Ø Gewinn, verlorenem Volumen und "
                "Umsatzpotenzial.",
                "Preisleiter mit Aufschlag und Marge, Ampel, Staffelkurve mit Gewinn, Verkaufsanalyse"],
    ["0.9.439", "<b>Lokale KI: Prüfen, Einkauf und Bedienung</b> ([[ki]]). Neue Fragen im KI-Assistenten: "
                "<i>Preisrisiko</i> des Angebots mit Gründen, Rückfrage oder Kundentext <i>auf Englisch</i> (Entwurf, "
                "Zahlen geprüft), <i>Liefertermin und Engpässe</i> aus der Auslastung, <i>Fehlermeldungen erklären</i> "
                "und <i>Hilfe aus der Anleitung</i>. Befehle wie <i>Alle Bohrungen Ø 8,5 als M10</i> zeigen einen "
                "Vorschlag, <b>Übernehmen</b> speichert ihn. Der Absage-Dialog schlägt den Grund aus der Mail des "
                "Kunden vor, und beim Einlesen von Lieferantenantworten liest das Sprachmodell fehlende Preise (nur "
                "mit Beleg). Alles lokal, alles nur Vorschlag.",
     "KI: Preisrisiko, Englisch, Liefertermin, Fehler erklären, Bohrungs-Befehle, Absagegrund aus Mail"],
    ["0.9.438", "<b>Kalkulieren mit der lokalen KI</b> ([[ki]]). Im KI-Assistenten liest <b>Anfrage auslesen …</b> "
                "Positionen, Anfrage-Nr., Projekt, Kundenvorgaben (Zeugnis 3.1, Verpackung, Liefertermin …) und "
                "Zusatzarbeiten aus PDF, Mail oder eingefügtem Text; <b>Als Angebotsentwurf anlegen</b> macht daraus "
                "ein neues Angebot. Beim Import erkennt das Sprachmodell Zusatzarbeiten im Freitext und Widersprüche "
                "zwischen Zeichnung und Position (nur wörtlich belegte Werte). Neue Fragen: Preis erklären mit Satz "
                "für den Kunden, Vergleich mit früheren Aufträgen, vergessene Positionen gegenüber früheren "
                "Angeboten des Kunden, Rückfrage an den Kunden, Muster aus der Nachkalkulation und Suche wie "
                "<i>alle Angebote mit Edelstahl-Rundrohr über 2 m</i>. Nichts ändert einen Preis.",
     "KI liest Anfragen aus, legt Angebotsentwürfe an und erklärt Preise (alles lokal)."],
    ["0.9.438", "<b>Lokale KI-Plattform</b> ([[ki]]). Neu sind die <b>KI-Zentrale</b> (Datei → KI-Zentrale …) mit "
                "Status, Modellen, CPU/RAM/GPU, offenen Empfehlungen, Lernhistorie mit Zurücknehmen und Vergleich "
                "alt/neu, verdächtigen Lerndaten, Wissenssuche und Protokoll aller KI-Aktionen, und der "
                "<b>KI-Assistent</b> (Strg+Alt+K) für Fragen in normaler Sprache zum Angebot oder zu allen Daten. Im "
                "Angebots-Check gibt es den Link <i>KI-Prüfung …</i>: Zehn Fach-Agenten prüfen das Angebot "
                "technisch und kaufmännisch, der Bericht lässt sich als PDF speichern. Alle Zahlen kommen aus der "
                "Kalkulation, die KI ändert nichts selbst. Ein lokales Sprachmodell (Ollama aus dem Netzwerkordner, "
                "ohne Installation und ohne Admin-Rechte) ist freiwillig. Es läuft nur auf diesem PC bzw. im "
                "Firmennetz, Cloud-Modelle und Internet-Adressen sind gesperrt.",
     "Lokale KI: KI-Zentrale, KI-Assistent (Strg+Alt+K), KI-Prüfung im Angebots-Check, nur im eigenen Netz"],
    ["0.9.437", "<b>Lernsystem aus TRUMPF-Produktionsdaten</b> ([[lernsystem]]): Ordner der gefertigten LST-Dateien "
                "einstellen, dann <i>Datei → Produktionsdaten & Lernsystem …</i>. Das Programm liest jede LST einmal "
                "(im Hintergrund), ordnet die Teile über PPEASE-Nummer, Artikelnummer oder gleiche Merkmale Angebot "
                "und Position zu und vergleicht die an der Maschine gemessene Zeit mit unserer Laserzeit. Passt die "
                "Geometrie nicht, steht das Teil unter „STEP-Messung prüfen“. Ab 10 Teilen aus 3 Programmen schlägt "
                "es Faktoren vor (Maschine × Werkstoffgruppe, Wandbereich; Profil und Merkmale als Hinweis) mit "
                "Preiswirkung; geändert wird nur mit „Freigeben“ (über 15 % mit zweiter Bestätigung), jede Freigabe "
                "lässt sich zurücksetzen. Die Kalibrierung je Baustein lernt mit, das Einstechen getrennt.",
     "Lernsystem: LST-Produktionsdaten, Vergleich und gelernte Faktoren"],
    ["0.9.436", "<b>Keine Linien mehr mitten über Rundrohre</b> in allen 3D-Ansichten (Prüfdialog, Importanalyse, "
     "Editoren). Die Vernetzung um ein Loch erzeugte lange schmale Dreiecke, die als Tangentenkante gezeichnet "
     "wurden. Bei STEP-Teilen gilt jetzt nur der Übergang zwischen zwei Flächen der STEP als Kante; ohne "
     "Flächenkatalog muss die ebene Fläche mindestens 4 mm breit sein. Eckradien am Quadrat-/Rechteckrohr behalten "
     "ihre Tangentenkanten.",
     "3D: keine Längslinien mehr mitten über Rundrohre (Kanten nur zwischen STEP-Flächen)"],
    ["0.9.435", "<b>Rahmenaufträge und Abrufe</b> ([[rahmenauftraege]]). Neue Seite <i>Rahmenaufträge</i> unter "
     "Auftrag: Vertrag mit Gesamtmenge, Laufzeit, Mindest-/Höchstabruf, Lieferorten und Bedingungen; mehrere "
     "Positionen; Abrufe anlegen, verschieben, liefern, stornieren, alles im Protokoll. Wirtschaftlichkeit mit der "
     "zentralen Kalkulation: Los je Abruf, alles in einem Los oder optimierte Lose (mit Lager- und Kapitalkosten), "
     "Material je Los, gesamt oder Beistellung, Preisstaffel 100 bis 5.000 Stück mit Mindestmarge. Preisbindung "
     "(Festpreis, Materialbindung, Gleitklausel): Auswirkung einer Materialpreisänderung, neue Preise nur nach "
     "Freigabe. Übersicht mit Ampel und Filtern, Warnungen zum Vertragsende, Abschlussübersicht, sieben Dokumente "
     "(Kundenangebot ohne interne Zahlen). Im Angebot <i>Vorgang → Rahmenauftrag aus Angebot …</i>. Das Fenster <i>Abruf-/Rahmenangebot</i> rechnet "
     "mit derselben Rechnung: Varianten A/B/C, Materialvergleich, empfohlene Losgröße und Preisstaffel ([[abruf_angebot]]).",
     "Rahmenaufträge mit Abrufen, optimierten Losen, Material, Preisbindung mit Freigabe und Ampel"],
    ["0.9.434", "<b>Angebotsvarianten A–E</b> ([[angebotsvarianten]]): Original und bis zu fünf Varianten nebeneinander "
     "(Gewinn, Aufschläge, Rabatt, Rüst- und Programmierzeit, dazu Was-wäre-wenn bei Material, Stundensätzen und "
     "Zukauf), mit Selbstkosten, Verkaufspreis, Marge und Deckungsbeitrag. Das Angebot bleibt unverändert; eine "
     "Variante lässt sich als neue Fassung übernehmen.",
     "Angebotsvarianten A–E vergleichen und als Fassung übernehmen"],
    ["0.9.434", "<b>Kundenangebot erweitert</b> ([[angebotsakte]]): Kopffeld <i>Projekt / Bauvorhaben</i>, "
     "Konditionen mit Versand, Verpackung und Rabatt, Hinweis auf die AGB (Einstellung) und <b>Termin-Staffel</b>: "
     "Preis je Liefertermin (z. B. Eilfertigung +15 %, 8 Wochen −3 %), Abschläge höchstens bis zur Mindestmarge, "
     "intern mit Marge je Termin.",
     "Kundenangebot: Projekt, Versand/Verpackung/Rabatt, AGB, Preis je Liefertermin"],
    ["0.9.434", "<b>Technisches Kalkulationsblatt</b> als drittes Dokument der Angebotsakte ([[angebotsakte]]): je "
     "Position Schneidwege mit Vorschub, Einstiche, alle Zeitanteile bis zur Laserzeit je Teil und die Kosten je Teil "
     "von Material bis zum Preis, genau aus derselben Kalkulation. Wählbar in <i>Angebotsdokument erstellen</i>, "
     "abgelegt als _Technik.pdf.",
     "Angebotsakte: Technisches Kalkulationsblatt (Zeiten und Kosten je Teil)"],
    ["0.9.434", "<b>Staffeln mit Mindestmarge</b>: Jede Stufe hält die Mindestmarge, größere Mengen werden nie "
     "billiger als erlaubt (Anhebung als eigener Posten). Je Stufe Deckungsbeitrag, Marge und Einsparung gegenüber "
     "der kleinsten Menge, Staffelrabatt [%], Zukauf-EK je Staffel (nur Aufschlag) und Preis von Hand mit Grund, "
     "Bearbeiter und Zeit ([[staffel_mindestmarge]]).",
     "Staffeln: Mindestmarge, Kennzahlen, Rabatt, Zukauf-EK, Preis von Hand"],
    ["0.9.433", "<b>Weitere Prüfregeln beim STEP-Import, Schneidtechnik 2,5D/XY</b> ([[fertigbarkeit]]). Nach dem "
                "Vergleich mit 247TailorSteel prüft der Import zusätzlich: Gravur zu nah an einer Schnittlinie "
                "(Vorgabe 1,5 mm) oder berührt sie, Umfang an keinem der 5 Prüfpunkte (Enden, ¼, ½, ¾) geschlossen "
                "(offenes Profil spannt nicht sicher), Einnietmuttern aus Zeichnung, Formular oder Zusatzarbeit (M4 "
                "bis M8, nur Quadrat-/Rechteckrohr bis 150 mm, Wand 0,5 bis 3 mm, Loch 2 × Wand von Konturen und "
                "Rohrende). Neu ist die Schneidtechnik als Standard der Maschine und je Position (Spalte "
                "Schneidtechnik): bei XY meldet der Import Löcher im Rundrohr über 0,5 × Rohr-Ø, der Angebots-Check "
                "ebenso. Alles nur Hinweis (gelb), das Teil bleibt wie in der STEP; Grenzwerte je Maschine.",
     "STEP-Import prüft Gravurabstand, offenen Umfang, Einnietmuttern; Schneidtechnik 2,5D/XY je Position"],
    ["0.9.432", "<b>Anfragen: Anhänge mit Rolle und Revision, Nachträge als Änderung</b> ([[anhang_analyse]]). Jeder "
     "Anhang zeigt seine Rolle (3D-Modell, Zeichnung, Stückliste, Anfrageformular, Bild, Archiv, "
     "Unbekannt, Beschädigt, Zu groß), den Typ nach Inhalt und die Revision aus dem Dateinamen. Ein "
     "höherer Stand steht als <i>neuer Stand von …</i>, die alte Datei bleibt. STEP und Zeichnung zum "
     "selben Teil werden erkannt. Sagt ein Nachtrag etwas anderes (Stückzahl, Revision, Termin …), zeigt "
     "die Übersicht alt → neu mit Fundstelle; nichts wird automatisch übernommen, <i>Gesehen</i> vermerkt "
     "es im Verlauf. <b>Anfragen: Phasen bis zum Auftrag, Bearbeiter-Vorschlag, zuverlässiger Abruf</b> "
     "([[anfrage_phase]]). Jede Anfrage zeigt ihre Phase: Neu, In Bearbeitung, Technische Prüfung, "
     "Rückfrage, Angebot erstellt, Auftrag erhalten, Produktion, Erledigt oder Nicht relevant, gerechnet "
     "aus Status, Rückfrage, Angebot und Auftrag, von Hand änderbar, alles im Verlauf. Optional ein "
     "eigener Outlook-Ordner je Phase: das Programm verschiebt, Verschieben in Outlook setzt die Phase. "
     "Für neue Anfragen ein Bearbeiter-Vorschlag mit Gründen (Kundenstamm, frühere Anfragen, Sachgebiet, "
     "Auslastung); automatisch nur mit Einstellung. Abrufstatus unter den Filtern, hängende Mails werden "
     "wieder versucht, <i>Erneut verarbeiten</i>, Meldung wenn Outlook nicht erreichbar ist. <b>Anfragen: "
     "Schnellfilter, Lernen aus Korrekturen mit Freigabe, lokale KI</b> ([[anfrage_lernen]]). Neue "
     "Schnellfilter über der Liste: Nicht zugeordnet, Kunde prüfen, Dringend, Angaben fehlen, Unklar, Neue "
     "Anhänge, Doppelt, Überfällig. Korrekturen von Kunde, Bearbeiter und Phase werden wie die Mail-Art "
     "gemerkt; die Auswertung zeigt je Feld die Trefferquote. Aus den Korrekturen lässt sich ein "
     "Wortmodell prüfen; es wirkt erst nach Freigabe durch einen Admin und nur, wenn es im Test mindestens "
     "so gut war wie die Regeln, und lässt sich zurücknehmen. Optional (Vorgabe aus) eine KI auf dem "
     "eigenen Rechner für Vorschläge, nur Werte aus der Mail, nie ein Cloud-Dienst. Erkennung von "
     "Lieferterminanfragen verbessert.",
     "Anfragen: Anhänge/Nachträge, Phasen bis Auftrag, Bearbeiter-Vorschlag, Abrufstatus, Schnellfilter, Lernen mit Freigabe"],
    ["0.9.431", "<b>Bauteil aus Text</b> ([[bauteil_aus_text]]). Neue Position → <i>Bauteil aus Text</i>: "
     "Rohrrahmen, Gestell, Querstreben, Befestigungsplatten, Lasche, L-Winkel oder Flanschring in eigenen Worten "
     "beschreiben, z. B. „Rohrrahmen 1000 x 600 aus 40 x 40 x 3 mit vier Querstreben und zwei "
     "Befestigungsplatten“. Das Programm zeigt Teile, 3D, Annahmen, Hinweise und Fehler, ändert per Satz („Breite "
     "1200“, „6 Querstreben“, „ohne Platten“) mit Verlauf und legt die Teile erst nach „Übernehmen“ als Satz mit 3D "
     "an. Ohne Internet, ohne Cloud. Fehlt eine wichtige Angabe, stellt das Fenster eine <b>Rückfrage</b> mit "
     "Knöpfen (Vorschlag eingesetzt). Neu sind <b>Bohrungen in Rohren</b> („je 2 Bohrungen Ø 9 in den "
     "Querstreben“, „im Handlauf“) als Konturen mit Prüfung, <b>Geländer</b> (Handlauf, Untergurt, Pfosten, "
     "Füllstäbe) und <b>Tischgestelle</b> mit Mittelstrebe. Rechtsklick → <i>Satz per Text ändern …</i> öffnet einen "
     "gespeicherten Satz wieder und ersetzt ihn nach der Änderung (Rückgängig möglich).",
     "Bauteil aus Text: Rahmen, Geländer, Tische, Streben, Platten, Bohrungen und Blechteile aus einer "
     "Beschreibung, mit Rückfragen und späterer Änderung"],
    ["0.9.430", "<b>Materialpreise aus ERP-CSV</b> ([[erp_preise]]): Einkäufe aus dem ERP (Kaufdatum, Menge, "
                "Meterpreis, Artikelnummer, EK-Artikel) laden; Profil, Werkstoff und Oberfläche werden aus der "
                "Bezeichnung erkannt (Prüfliste mit Ampel, Profil anlegen, Zuordnung je ERP-Artikel gemerkt). Die "
                "Käufe werden nur aufgelistet (Durchschnitt, Verlauf, Ausreißer), Stammdaten-Preise bleiben. Im "
                "Angebot nach dem Optimieren je Abmessung der neueste Kauf mit ähnlicher Menge als Meterpreis, mit "
                "Bemerkung „ERP-Preis vom …, 60 m (≈ 10 Stangen à 6 m)“; ohne Kauf der letzten 12 Monate wie bisher. "
                "Preis von Hand geht vor. Funktion ab Werk aus (Seite Funktionen). Mit Patricks echtem ERP-Export "
                "geprüft: Datum Erf., Zusatztext und Preiseinheit werden erkannt, Rohrart und Güte notfalls aus der "
                "Artikelnummer; ohne Norm entscheiden nahtlos/geschweißt, Rohrnormen (DIN 2458, EN 10255 …) und "
                "Güten wie P235GH oder E235+C. Ausreißer werden im Angebot nicht genommen, die Bemerkung nennt den "
                "Durchschnitt der 12 Monate, und die Käufe erscheinen im Preisverlauf als Kurve „ERP-Einkauf“. "
                "S235 EN 10210 gibt es nicht und ist entfernt (Verweise gehen auf S235 EN 10219); neu sind S275 "
                "EN 10219, S195T EN 10255 und P235TR2 EN 10216-1.",
     "Materialpreise aus ERP-CSV: im Angebot der passende Einkaufspreis je Abmessung mit Datum"],
    ["0.9.429", "<b>Exakte Rohrabwicklung mit Bemaßung, DXF und PDF, 3D und 2D verknüpft</b> ([[abwicklung_exakt]]). "
     "Die Abwicklung zeigt die echte Außenhaut: beim Quadrat-/Rechteckrohr mit Eckradius ist der Umfang "
     "2 × (B + H) − 8 r + 2 π r (60 × 40 × 3: 189,7 statt 200 mm), mit Radiuslinien und Seitenbreiten; Konturen "
     "liegen genau wie im 3D und im Schnittkörper. Abwicklungsfenster: DXF (Layer AUSSENKONTUR, INNENKONTUR, KANTE, "
     "RADIUS, GRAVUR, BESCHRIFTUNG), PDF, Original (Import) gestrichelt darüber, Gegenprobe der Konturlänge als "
     "Hinweis. Maus über einer Kontur im 3D hebt sie in Skizze und Abwicklung hervor und umgekehrt; unsicher "
     "erkannte Merkmale aus dem STEP-Import gelb. Abwicklung 1:1 drucken mit echtem Umfang. Neu im Rechtsklick: "
     "<i>Rohr teilen …</i> (eine Rohrposition in zwei, nicht bei STEP-Teilen). Geänderte Rechnung (Patrick "
     "20.11.): Konturen, die beim Quadrat-/Rechteckrohr bis in den Eckradius reichen, zählen mit ihrer Länge auf der "
     "Außenhaut (außen breiter, z. B. 89,4 statt 80 mm); die Rundrohr-Bohrung wird in Abwicklung und 3D so breit "
     "gezeichnet, wie die Rechnung sie zählt (Bolzen Ø d passt durch).",
     "Abwicklung mit echter Außenhaut, DXF/PDF, Hover 3D↔2D, unsichere Merkmale gelb, Rohr teilen"],
    ["0.9.428", "<b>Anfragen: Mail-Art, Sachgebiet und technische Angaben erkennen</b> ([[anfrage_art]]). Jede Mail "
     "wird eingeordnet: neue Anfrage, Angebotsnachfrage, Angebotsänderung, Bestellung, Auftragsänderung, technische "
     "Rückfrage, Reklamation, Lieferterminanfrage, Materialanfrage, allgemeine Mail oder Werbung, mit Sicherheit und "
     "Gründen. Dazu das Sachgebiet (Rohr, Blech, Profil, Schweißbaugruppe, Dreh-/Frästeil, Material) und technische "
     "Angaben mit Fundstelle: Abmessung, Wandstärke, Blechdicke, Stückzahl, Zeichnungs-Nr., Revision, Angebotsfrist, "
     "Verfahren und Anforderungen. In der Liste steht die Art vorn im Betreff (z. B. [Bestellung]), neuer Filter "
     "<i>Mail-Art</i>. Ändern von Hand steht im Verlauf und dient dem Lernen. Werbung wird nur vorgeschlagen, nie von "
     "selbst aussortiert. Alles lokal, ohne KI-Dienst.",
     "Anfragen: Mail-Art (Anfrage, Bestellung, Reklamation …), Sachgebiet und technische Angaben erkennen"],
    ["0.9.427", "<b>Fertigbarkeit beim STEP-Import</b> ([[fertigbarkeit]]). Der Import prüft jedes Rohr gegen die "
                "Konstruktionsregeln der Maschine: Loch oder Schlitz kleiner als 0,7 × Wand, Steg zwischen Konturen "
                "oder zum Rohrende schmaler als 0,7 × Wand, Gravur tiefer als 0,5 mm, Länge und Hüllkreis außerhalb "
                "der Maschine, auf Wunsch Innenecken ohne Radius. Ein Verstoß macht das Teil gelb mit Grund, das Teil "
                "bleibt wie in der STEP. Grenzwerte je Maschine (Stammdaten → Maschinen → Fertigbarkeit beim Import). "
                "Importanalyse mit Spalte Fertigbar und Dateianforderungen (Volumenkörper, Einheit), Hinweis im "
                "Angebots-Check. Rechts neben den Merkmalen zeigt die Importanalyse das Teil in 3D, ein Klick färbt "
                "den Bereich des Merkmals; „Nächstes zu prüfen“ springt zu unsicheren Merkmalen und Regelverstößen. "
                "Gewinde, Senkungen und Fließlöcher aus Modell und Zeichnung werden abgeglichen (bestätigt, Anzahl "
                "abweichend, nur in der Zeichnung).",
     "STEP-Import prüft Loch, Steg, Gravur, Länge und Hüllkreis; Importanalyse mit 3D, Gewinde mit Zeichnung"],
    ["0.9.426", "<b>Explosionsansicht einstellen, von Hand ändern und speichern</b> ([[explosion_3d]]). Neues Fenster "
     "<i>Explosion einstellen …</i>: Stärke bis 3×, Richtung (frei, waagrecht, senkrecht, nur X/Y/Z), nach "
     "Unterbaugruppen, ohne Überlappung, Verbindungslinien zur Einbaulage, Positionsnummern aus der Stückliste und "
     "Beschriftung. Teile mit der Maus ziehen (frei oder entlang einer Achse) oder per Zahl verschieben, fixieren, "
     "zurücksetzen, Rückgängig/Wiederholen. Animation auseinander, zusammen, schrittweise und als "
     "Montagereihenfolge. Mehrere Ansichten mit Namen und Blickrichtung je Baugruppe/Satz. Explosionszeichnung mit "
     "Stückliste als PDF/Bild, auch in die Angebotsakte. Nur Anzeige, Lage im Export bleibt laut STEP.",
     "Explosionsansicht: Richtungen, Ebenen, Teile ziehen, Nummern, Animation, gespeicherte Ansichten, Zeichnung"],
    ["0.9.425", "<b>Importengine: ZIP-Import, Ovalrohre, Kategorien mit Konfidenz, Importanalyse</b> "
                "([[importanalyse]]). Nach dem Vergleich mit Laserhub: ZIP-Archive (auch verschachtelt) werden "
                "entpackt, SolidWorks-, CATIA-, Inventor- und andere Herstellerdateien als „nicht lesbar – bitte als "
                "STEP speichern“ gemeldet, leere, defekte und doppelte Dateien erkannt. Flachoval-, Halbflachoval- und "
                "elliptische Rohre werden erkannt (bisher Sonderprofil). Jedes Teil bekommt eine Kategorie (11 Arten) "
                "und eine Konfidenz in % mit Gründen; der Prüfdialog zeigt oben die Schritte Import bis Kalkulation "
                "und mit <b>Importanalyse …</b> alle Teile, ihre Merkmale mit Lage und Abmessung, Baugruppen mit "
                "gleichen Teilen, Varianten, Schweißverbindungen und Materialbedarf (CSV).",
     "STEP-Import: ZIP, Ovalrohre, Kategorie und Konfidenz je Teil, Fenster Importanalyse"],
    ["0.9.424", "<b>Outlook: Kunde sicher erkennen, Anfragen sammeln und zusammenführen</b> ([[herkunft_kunde]], "
     "[[anfragen_sammeln]]). Bei jeder Anfrage zeigt <i>Herkunft und Kunde</i> den ursprünglichen Absender, die "
     "Weiterleiter, das Postfach und den erkannten Kunden mit Stufe (eindeutig, wahrscheinlich, mehrdeutig, nicht "
     "erkannt) und Begründung. Nur eindeutig setzt den Kunden, sonst steht <i>⚠ Kunde prüfen</i> mit Vorschlag in "
     "der Liste. Interne Anfragen von Kollegen, Sammelpostfächer, mehrfach und als Anlage weitergeleitete Mails werden "
     "erkannt. Korrekturen von Hand stehen im Verlauf, auf Wunsch als Regel. Dieselbe Mail auf zwei Wegen ergibt keine "
     "zweite Anfrage. Neu sind die Reiter <i>Dokumente & Mails</i> (nach Kategorie, Hineinziehen auch aus Outlook) "
     "und <i>Chronik</i>, dazu <i>Zu anderer Anfrage …</i> und <i>Zusammenführen …</i> mit Übersicht, Rückgängig "
     "und Wiederherstellung nach Absturz. Auf intern weitergeleitete Mails wird nie geantwortet: interne Notizen "
     "bleiben intern.",
     "Outlook: Kunde nur eindeutig gesetzt sonst „Kunde prüfen“, interne Anfragen, Dokumente & Mails, Zusammenführen "
     "mit Rückgängig"],
    ["0.9.423", "<b>Fehler aus den Supportpaketen vom 20.11. behoben</b>. Beim Beenden brach die Sicherung mit "
     "„call stack is not deep enough“ ab und das Programm stürzte danach ab: ein Fehler beim Sichern hält das Beenden "
     "nicht mehr auf, er steht nur im Protokoll. Die Lernzentrale öffnet wieder (gemerkte STEP-Teilearten mit Datum). "
     "Anfragen-Seite und Anfragen-Karte der Startseite lesen alle 30 s nur noch, wenn sich im Ordner etwas geändert "
     "hat (vorher hielt das Programm jedes Mal kurz an). STEP-Import ([[drehfraesteile]], [[knickrahmen_koerper]]): "
     "Bolzen mit kleiner Längsbohrung ist Drehteil statt Rohr mit Blech, dicke Platte mit Querbohrungen ist "
     "Frästeil, Knickrahmen mit verschiedenen Knickwinkeln werden erkannt. <b>CSV-Export genau nach der "
     "PROfirst-Vorlage</b> ([[csv_export]]): &lt;Nr&gt;.CSV und &lt;Nr&gt;_HEADER.CSV, Windows-1252, Datum mit Uhrzeit. "
     "<b>TRUMPF-Programme einlesen</b> ([[trumpf_programm]]): LST-Dateien werden Positionen mit Profil, "
     "Länge, Stückzahl, Schneidweg, Einstichen und TRUMPF-Zeit; TUBX wird wie eine STEP-Datei gemessen (3D-Netz, "
     "Bohrungen exakt aus den Modellkanten).",
     "Absturz beim Beenden und Lernzentrale behoben, kein Anhalten alle 30 s, STEP: Bolzen, Platte, Knickwinkel, "
     "CSV-Export nach PROfirst-Vorlage, TRUMPF LST/TUBX einlesen"],
    ["0.9.422", "<b>Suche ohne Groß- und Kleinschreibung</b> ([[angebote]]). Seit dem Umzug auf PostgreSQL "
     "unterschied die Suche in der Angebotsliste (Nummer, Kunde, Kundennummer, Bemerkung, Auftragsnummer, "
     "Kundenreferenz, Artikel, Bezeichnung), im Archiv, im Änderungsverlauf und bei „Teil suchen“ in der Fertigung "
     "Groß- und Kleinbuchstaben. Jetzt finden „müller“, „MÜLLER“ und „Müller“ dasselbe, auch mit Umlauten, ẞ und "
     "Akzenten. Die übrigen Suchfelder und Filter taten das schon.",
     "Suche findet Treffer unabhängig von Groß- und Kleinschreibung (auch Umlaute)"],
    ["0.9.421", "<b>3D-Ansicht: Kanten wie im CAD, Innenkanten und Prüfmodus</b> ([[kanten_3d]]). Kanten gehen nicht "
     "mehr durch die Rohrwand oder durch andere Teile; verdeckte Kanten auf Wunsch hell gestrichelt. Innenkanten "
     "(Innenwand, Wandstärke, Bohrungsränder innen) sind blau. Kanten nur ab einstellbarem Knickwinkel, ohne "
     "Netzlinien. Neue Darstellungen <i>Realistisch</i>, <i>Technisch (CAD)</i> und <i>Prüfmodus Rohrlaser</i>; "
     "gewählte Teile lassen sich durchsichtig schalten (Taste T). Kantenfarbe, -stärke, -winkel und Deckkraft unter "
     "Aussehen → Kanten und Durchsicht. Nur Anzeige, Geometrie und Export bleiben gleich.",
     "3D-Ansicht: keine Kanten durch Wände, Innenkanten blau, Technisch und Prüfmodus Rohrlaser, Teile durchsichtig"],
    ["0.9.420", "<b>Maximiertes Fenster bleibt maximiert</b> ([[arbeitsbereiche]]). Seit 0.9.414 verlangte die "
     "Startseite mit den Schnellzugriffen mehr Höhe als ein Laptop-Bildschirm hat; beim Wechsel der Reiter wuchs das "
     "Fenster dann über den Rand. Die Karten der Startseite liegen jetzt in einem Rollbereich, das Info-Panel ist "
     "neben einem Angebot schmaler, und ein Arbeitsbereich stellt zuerst Leiste und Panel um. Im Angebot brechen "
     "die Knopfleiste oben, die Knöpfe der Staffeln und die Überschrift der Nachkalkulation bei Bedarf um. Ein neuer Test prüft "
     "Start, alle Reiter, Angebot, Info-Panel, Arbeitsbereiche, Hell/Dunkel und Dialoge auf 1280 × 680 Pixel.",
     "Maximiertes Fenster ändert seine Größe nicht mehr (Startseite rollt, Info-Panel schmaler)"],
    ["0.9.419", "<b>Datenbank: Statusanzeige, Wiederverbindung und Aufräumen</b> ([[admin_db_status]]). Die "
     "Statusanzeige zeigt Version, Verbindungen, Größe, langsame Abfragen, Sperren und die letzte Sicherung. Reißt "
     "die Verbindung ab, meldet das Programm das verständlich, verbindet neu und trägt ungespeicherte Eingaben nach. "
     "Die alte SQLite-Schnellprüfung der Hauptdaten ist entfernt; die Hauptdaten liegen nur noch in PostgreSQL.",
     "Datenbank: Statusanzeige, Wiederverbindung, SQLite-Prüfung entfernt"],
    ["0.9.418", "<b>Schweißbaugruppen-Editor 2.0: Gesamtzeit von Hand und lernende Zeitvorschläge</b> "
     "([[bg_gesamtzeit]]). Die ganze Bearbeitungszeit einer Baugruppe lässt sich mit einem Wert festlegen (Minuten "
     "oder Stunden); sie geht vor allem anderen und wird nicht zur berechneten Zeit dazugezählt. Bereiche feiner: "
     "dazu Richten, Schleifen, Qualitätskontrolle, Montage. Jede Änderung steht im <b>Protokoll</b>; ändert sich die "
     "Baugruppe danach, kommt ein Hinweis, die Zeit bleibt. Aus den Zeiten von Hand entstehen <b>Zeitvorschläge aus "
     "vergleichbaren Baugruppen</b> (gleiche Werkstoffgruppe und Verfahren, ähnliche Nahtlänge, Teile, Gewicht; "
     "Ausreißer zählen nicht), übernommen wird nur mit Knopf. Neue <b>Auswertung</b> mit Grafik. Dazu <b>Stückliste</b> der Baugruppe im "
     "Editor (Band Ausgabe) und Arbeitsgänge im Strukturbaum.",
     "Schweißbaugruppe: Gesamtzeit von Hand mit einem Wert, Protokoll, Zeitvorschläge aus vergleichbaren Baugruppen, "
     "Auswertung"],
    ["0.9.417", "<b>Sicherung vollständiger</b> ([[admin_sicherung_inhalt]]): Jede Sicherung enthält jetzt zusätzlich ein "
     "geprüftes PostgreSQL-Abbild und die Angebotsdokumente aus dem Angebotsordner. Beim Wiederherstellen lassen sich "
     "die Dokumente auf denselben Stand bringen, abweichende Dateien werden vorher beiseitegelegt. Klappt ein Teil der "
     "Sicherung nicht, meldet das Programm es sofort.",
     "Sicherung: PostgreSQL-Abbild und Angebotsdokumente, Wiederherstellen mit Dokumenten, Fehlermeldung"],
    ["0.9.416", "<b>Großes 3D-Visualisierungsupdate</b>: <b>Aussehen</b> ([[aussehen_3d]]) mit Material "
     "(Rohstahl, Edelstahl, Aluminium, Lackiert, Gebürstet, Matt), Lichtprofil, Hintergrund und weichem Schatten, "
     "Metall plastischer; zehn <b>Darstellungsarten</b> ([[darstellungen_3d]]) u. a. Flächentypen, Konturen betont, "
     "Verdeckt ausgeblendet; <b>Mausbelegung</b> wie Inventor, SolidWorks oder Creo ([[mausbelegung_3d]]); "
     "<b>Schnitt</b> mit bis zu drei Ebenen und Wandstärke sowie <b>Explosion</b> für Baugruppe und Satz, als Bild "
     "oder PDF ([[schnitt_explosion_3d]]); <b>Profile</b>, Export/Import und <b>Selbsttest</b> "
     "([[profile_3d]]); schneller bei großen Modellen ([[tempo_3d]]). Alles nur Anzeige, in allen Editoren.",
     "3D: Material/Licht, 10 Darstellungen, CAD-Mausbelegung, Schnitt + Explosion, Profile und Selbsttest"],
    ["0.9.415", "<b>Nichts still überschreiben</b> ([[admin_db_versionen]]): Jede Zeile in Angeboten, Positionen und "
     "Stammdaten hat eine Versionsnummer. Hat ein Kollege dieselbe Zeile inzwischen geändert, fragt das Programm, ob "
     "Ihre Eingabe gespeichert oder neu geladen werden soll. Gleichzeitig vergebene Angebotsnummern führen nicht mehr "
     "zum Abbruch, das Programm nimmt die nächste freie.",
     "Datenbank: Versionsnummern je Zeile, Rückfrage statt Überschreiben, sichere Angebotsnummer"],
    ["0.9.414", "<b>Design- und Layout-Update</b>: <b>Meine Werkzeugleiste</b> ([[meine_werkzeugleiste]]) mit eigenen "
     "Knöpfen und Knöpfen passend zur offenen Seite; Konfigurator mit Aktionsbibliothek (rund 75 Funktionen), "
     "Ziehen und Ablegen, eigenem Text, Symbol, Farbe und Tastenkürzel ([[werkzeugleiste_konfigurieren]]); Knöpfe, "
     "die gerade nicht gehen, sind grau und sagen warum. <b>Dashboard anpassen</b> mit Karte Schnellzugriffe und "
     "Zuletzt verwendet ([[dashboard_anpassen]]), <b>Info-Panel rechts</b> zum offenen Angebot ([[info_panel]]), "
     "<b>Arbeitsbereiche</b> Standard, Kalkulation, Angebot, Tablet und eigene ([[arbeitsbereiche]]), "
     "<b>Spalten ein-/ausblenden</b> und verschieben in allen Listen ([[spalten_waehlen]]). Alles je Benutzer; "
     "der Admin kann Vorgaben je Rolle für alle PCs speichern.",
     "Meine Werkzeugleiste, Dashboard anpassen, Info-Panel, Arbeitsbereiche, Spalten ein/aus"],
    ["0.9.413", "<b>Updates auch hinter Firewall und ohne Internet</b> ([[update_center]]): Hilfe → "
     "<b>Update-Center</b> zeigt Stand, Quelle und Verlauf. Updates kommen aus dem Internet, aus einem "
     "<b>Update-Ordner</b> im Firmennetz (der Admin stellt sie einmal bereit, mit Freigabe und Pflicht-Datum) oder aus "
     "einer <b>Update-Datei</b> vom USB-Stick – immer mit derselben Signaturprüfung. Neu: <i>Beim Beenden</i> "
     "einspielen, <i>Vorige Version</i> wiederherstellen, Proxy und Firmenzertifikat einstellbar, <b>Diagnose</b> mit "
     "Bericht für die IT ([[it_freigabe]]).",
     "Update-Center: Updates offline, über Netzwerkordner oder USB, Diagnose für die IT"],
    ["0.9.412", "<b>Systemcheck vor dem Sammel-Update</b> ([[diagnose]]): Ein geschlossenes Angebot gibt seinen "
     "Arbeitsspeicher jetzt vollständig frei (vorher 8 bis 12 MB mehr je Öffnen und Schließen eines Angebots mit 33 "
     "STEP-Teilen, über den Tag wurde das Programm langsamer). Beim Ändern einer Zelle liest das Programm die "
     "Bauteildaten nicht mehr mehrfach ein. Alle Kalkulationen bleiben genau gleich.",
     "Speicher geschlossener Angebote wird freigegeben, Zelle ändern schneller"],
    ["0.9.411", "<b>Datenbank sicherer</b> ([[admin_db_sicherheit]]): Das Programm arbeitet mit einem eigenen Konto "
     "<i>ohne Superuser-Rechte</i>, Einrichtung und Wartung über ein getrenntes Verwalter-Konto. Passwörter werden "
     "je PC zufällig erzeugt und verschlüsselt abgelegt, jede Anmeldung steht im Server-Protokoll. Ältere PCs stellen "
     "beim ersten Start einmal um, die Daten bleiben unverändert.",
     "Datenbank: eigenes Programmkonto ohne Superuser, Passwörter verschlüsselt, Anmeldungen protokolliert"],
    ["0.9.410", "<b>Klick bearbeitet</b> ([[doppelklick]]): In allen Tabellen (Kundenliste, Positionen mit "
     "Artikelnummer und Bezeichnung, Stammdaten, Zeiten, Nachkalkulation, Arbeitsvorbereitung) öffnet ein Klick in "
     "die schon gewählte Zelle sie zum Bearbeiten; bisher ging das nur durch Lostippen oder F2. Doppelklick auf die "
     "Bezeichnung einer Position bearbeitet sie direkt. Zugeklappte Experten-Einstellungen zeigen nur noch ihre "
     "Überschrift. <b>Wiedervorlage ausschaltbar</b> ([[nachfassen]]): Einstellungen → Funktionen → Wiedervorlage "
     "nimmt Liste, Kachel, Filter, Menüpunkt, automatische Wiedervorlagen und Erinnerungen weg.",
     "Klick in die gewählte Zelle bearbeitet sie; Wiedervorlage in den Einstellungen ausschaltbar"],
    ["0.9.409", "<b>Teil messen</b> in allen 3D-Fenstern ([[teil_messen]]): Profilform, Maße, Wand, Eckradien, "
     "Querschnitt und Masse des Rohrs, je Kontur Länge, Ø, Geraden/Bögen, Fläche und Lage, dazu Lochabstände, "
     "Reststege und Abstand zum Ende gegen die Prüfregeln, als Text oder PDF. STEP-Flächen werden <b>exakt</b> "
     "gemessen (Zylinder-Ø, Radien, Flächen aus der STEP), Schnittflächen zeigen die <b>Gehrung</b> mit Drehsinn.",
     "3D: Teil messen (Rohr, Konturen, Fertigung), STEP-Flächen exakt, Gehrung mit Drehsinn"],
    ["0.9.408", "<b>Maße verwalten</b> in allen 3D-Fenstern ([[masse_verwalten]]): jedes stehende Maß mit Name, Art "
     "und Wert; Fenster <i>Maße</i> (Knopf in der Mess-Tafel oder Rechtsklick → Maße) zum Umbenennen, Ein-/Ausblenden "
     "und Löschen einzelner Maße; Kopieren, <b>CSV</b> und <b>Messprotokoll als PDF</b> mit Bild der Ansicht. Beim "
     "Messen wählt <b>Tab</b> einen anderen Fangpunkt, die Fangarten sind einzeln einstellbar.",
     "3D: Maße verwalten, CSV/PDF-Messprotokoll, Tab = anderer Fangpunkt, Fangarten einstellbar"],
    ["0.9.407", "<b>Datenbank nur noch PostgreSQL</b> ([[datenspeicher]]): Die Hauptdaten liegen auf jedem PC in "
     "PostgreSQL, eine SQLite-Datendatei gibt es dafür nicht mehr. Eine ältere Datendatei wird beim ersten Start "
     "einmal automatisch übernommen: vorher Sicherung, danach Prüfung von Anzahlen, Verweisen und den Kalkulationen "
     "der letzten Angebote; die alte Datei kommt nach Sicherung\\Migration. Abgleich über den gemeinsamen Ordner "
     "wie bisher. Datei → Datenbank (PostgreSQL) … zeigt den Stand.",
     "Datenbank nur noch PostgreSQL (ältere Datendatei wird einmal automatisch übernommen)"],
    ["0.9.406", "<b>Direktmessung beim Wählen</b> in allen 3D-Fenstern ([[direktmessung]]): Kante mit Winkel zur "
     "Rohrachse, Kreis mit Ø, R und Umfang, Bogen mit Winkel und Bogenlänge, Fläche mit Umfang, Körper mit Volumen "
     "und Schwerpunkt (offener Körper: kein Volumen). Zwei gewählte Elemente zeigen Abstand bzw. Winkel, Δ je Achse "
     "und den Mindestabstand, zwei Bohrungen den Steg; mehrere Kanten und Flächen die Gesamtlänge und Gesamtfläche. "
     "Alle Fenster rechnen mit einem gemeinsamen Messkern; genäherte Werte stehen mit ≈.",
     "3D: Direktmessung beim Wählen (Volumen, Schwerpunkt, Mindestabstand, Steg, Winkel zur Achse)"],
    ["0.9.405", "<b>Angebots-Cache</b> ([[angebots_cache]]): Kalkulation und Schnittzeiten je Angebot, Fertigungsprüfung "
     "und Sechskant/Senkung je Teil bleiben in <i>Daten/Rechenmerker</i> über den Neustart gemerkt (je Angebot eine "
     "Datei, Prüfsumme über alle Eingaben). Ein Angebot mit 33 STEP-Teilen öffnet nach einem Neustart in 0,8 statt "
     "4,4 s; geändert wird nur, was sich wirklich geändert hat (z. B. neuer Materialpreis: Schnittzeiten bleiben). "
     "Ergebnisse genau gleich. Neu: <i>Hauptadmin → Angebots-Cache …</i> mit Kennzahlen (Trefferquote, eingesparte "
     "Rechenzeit, Größe), Prüfen und reparieren, Neu aufbauen, Löschen, Exportieren, Aufräumen. Mit eingetragenem gemeinsamem Ordner teilen die "
     "Arbeitsplätze Schnittzeiten und allgemeine Ergebnisse (Abgleich jede Minute, beim Start und beim Beenden): ein "
     "Angebot, das ein Kollege schon gerechnet hat, öffnet auf dem eigenen PC in rund 1 statt 7 s.",
     "Angebots-Cache: Öffnen nach Neustart 4,4 → 0,8 s, Ergebnisse über den gemeinsamen Ordner geteilt"],
    ["0.9.404", "<b>Großes UI- und Funktionsupdate</b>: In allen 3D-Fenstern <b>Alle wählen</b> (Strg+A), <b>Auswahl "
     "umkehren</b> (Strg+I) und <b>Auswahlgruppen</b> ([[ansicht_3d_bedienung]]); ein kurzer <b>Rechtsklick</b> öffnet "
     "dort ein Menü mit Einpassen, Blick, Darstellung, Auswahl und Messen. Die <b>Bauteilprüfung</b> meldet doppelte, "
     "überlappende und außerhalb liegende Konturen, fehlende Wandstärken und unplausible Abmessungen "
     "([[pruefregeln]]). <b>Einstellungen</b>: ☆ Favoriten mit eigener Seite, ↺ Standard je Wert und je Seite, "
     "Änderungsverlauf, Plausibilitätsprüfung, Export/Import mit Vorschau und persönliches Profil "
     "([[einstellungen_verwalten]]). Die Positionsvorlagen sind jetzt eine <b>Bauteilbibliothek</b> mit Kategorien, "
     "Favoriten, Suche, Kopieren und 3D-Vorschau ([[positionsvorlagen]]). Der <b>Fassungsvergleich</b> zeigt auch "
     "Geometrie, Arbeitsschritte, Material und Zeiten ([[fassung_vergleich]]). Neues Menü <b>Bearbeiten</b> für "
     "Konturen im Rohr- und Blech-Editor: Drehen, Versatz (Offset), Verlängern/Kürzen, Richtung umkehren, Reihe mit "
     "verschiedenen Abständen, gleiche Konturen wählen, Ellipse und Vieleck einfügen, Artikelnummer gravieren mit 3 mm Sicherheitsabstand ([[kontur_werkzeuge]]). "
     "<b>Freie 360°-Drehung</b> in allen 3D-Fenstern: kein Anschlag mehr beim Kippen, auch über Kopf, Drehen um die "
     "Blickachse, Drehzentrum und Tempo einstellbar ([[navigation_3d]]).",
     "3D: Auswahl umkehren/Gruppen, Rechtsklick-Menü; Bauteilprüfung; Einstellungen mit Favoriten, Verlauf, "
     "Export; Bauteilbibliothek; Konturen drehen/versetzen/Ellipse"],
    ["0.9.403", "<b>Dokumentenablage nach PPEASE-Angebotsnummer</b> ([[ppease_ablage]]): neuer Menüpunkt "
     "<i>Dokumentenablage / PPEASE-Verknüpfung …</i> (Ausgaben, Datei, Angebotsübersicht). Hauptordner einmal "
     "festlegen (lokal, Netzlaufwerk, NAS, Freigabe; Erreichbarkeit und Schreibrechte werden geprüft), PPEASE-Nummer "
     "eingeben, Dokumente anhaken, <b>Dokumente speichern</b>: das Programm findet den vorhandenen Ordner <i>Hauptordner\\2026-44327</i> "
     "(legt nie einen an) und kopiert Angebotsakte, Kalkulation, Schnittschema, STEP, DXF, Materiallisten und Kundenunterlagen in "
     "01_Angebot bis 08_Sonstige_Dokumente (änderbar, eigene Kategorien). Nachspeichern ohne Doppel: gleiche Dateien "
     "werden übersprungen, geänderte nur nach Rückfrage ersetzt (alte Fassung in _Versionen) oder als neue Version "
     "daneben gelegt. Sichere Kopie über Zwischendatei, Sperre gegen gleichzeitiges Speichern, Protokoll jeder "
     "Speicheraktion im Ordner.",
     "Dokumente je PPEASE-Angebotsnummer in einem eigenen Ordner ablegen (Netzlaufwerk, Versionen, Protokoll)."],
    ["0.9.402", "<b>Schneller im Alltag, Ergebnisse gleich</b> ([[diagnose]]): Wechsel zwischen Angebotsliste und "
     "Angebot ohne unnötiges Neuladen (0,8 s → unter 0,01 s), Einstellungen nur einmal aus der Datenbank gelesen "
     "(60–75 % weniger Datenbank-Anweisungen beim Öffnen, Rechnen und PDF), die Anfragen-Liste stockt beim "
     "Aktualisieren alle 30 s nicht mehr (nur geänderte Akten werden gelesen). Schneidfolge und Endabfall bleiben "
     "über den Neustart gemerkt (Daten/Rechenmerker): ein Angebot mit 33 STEP-Teilen öffnet nach einem Neustart in "
     "2,9 statt 4 s. Ein neuer Regressionstest rechnet vor jedem Release 20 feste Angebote und vergleicht jede Zahl.",
     "Schneller: Reiterwechsel, Einstellungen, Anfragen-Takt, Merker über Neustart; Regressionstest"],
    ["0.9.401", "<b>Fehler aus dem Support-Paket vom 19.11. behoben</b>: <i>Ausgaben → Angebotsdokument erstellen …</i> "
     "brach nach Klick auf <i>Erstellen</i> mit „Unerwarteter Fehler“ ab ([[angebotsakte]]) – geht wieder. "
     "<b>Schneller</b> ([[zeitwaechter]]): eine DXF-Zeichnung mit vielen Strichen (Schraffur, Bemaßung) hing beim "
     "Anlegen aus einer Anfrage ohne STEP bzw. bei <i>Aus DXF</i> bis zu anderthalb Minuten, jetzt wenige Sekunden. "
     "Der Prüfdialog nach <i>Messen</i> kommt bei vielen Rohren deutlich früher: die 3D-Gegenprobe überspringt "
     "Punkte, die sicher passen, und rechnet ab 12 Rohren auf mehreren Prozessoren. Ergebnisse unverändert. "
     "<b>Maschinenvergleich abschaltbar</b> ([[funktionen]]): Einstellungen → Funktionen → <i>Maschinenvergleich "
     "automatisch</i> auf <i>nein</i> – dann rechnet das Programm das Angebot nicht mehr von selbst auf jeder Maschine "
     "(Angebots-Check, Automatik nach dem Import, Reiter Optimierung); der Knopf <i>Maschinen vergleichen …</i> bleibt. "
     "<b>Entladen höchstens 5 s je Teil</b> ([[zeitbild]]): lange schwere Teile kamen über die Zeiten je m und je kg "
     "auf über 50 s je Teil; neue Einstellung <i>Entladen je Teil höchstens</i> (Seite Fertigung, Vorgabe 5 s, 0 = ohne "
     "Grenze). <i>Entnahme von Hand</i> über der Entladegrenze rechnet nur noch mit der Einstellung <i>Teile über der "
     "Entladegrenze von Hand entnehmen</i> (Vorgabe nein) – sonst entlädt die Maschine selbst.",
     "Angebotsdokument geht wieder; DXF/Prüfdialog schneller; Maschinenvergleich abschaltbar; Entladen max. 5 s"],
    ["0.9.400", "<b>3D-Editor modernisiert</b> ([[teile_editor]]): <b>Werkzeugleiste</b> direkt über dem 3D "
     "(Verschieben, Auswahl, Messen, Winkel, Schnitt, Eckpunkte, Bohrung, Ausschnitt, Einpassen; Tasten V, S, M, W, Q, "
     "E, B, R, F, Z), links die Reiter <b>Merkmale</b>, <b>Verlauf</b> (jeder Schritt mit Namen, Klick springt dorthin) "
     "und <b>Ebenen</b> (Außenwand, Innenwand, Konturen … ein/aus), unten eine <b>Statuszeile</b> mit Koordinaten "
     "unter der Maus, Auswahl, Modellmaßen und Prüfstatus. Seitenleisten mit Strg+1/Strg+2 aus- und einblenden. Der "
     "Editor sichert seinen Stand bei jeder Änderung und bietet nach einem Absturz <i>Wiederherstellen</i> an; die "
     "Prüfung des 3D-Modells ist schneller. Neu in allen 3D-Fenstern: <b>Achsenkreuz</b> X/Y/Z und <b>Raster</b> "
     "(Blick → Raster). <b>Mehrere Konturen</b> (Strg+Klick) gemeinsam ändern, verschieben, duplizieren, spiegeln "
     "oder entfernen; bei zwei Konturen der Abstand Mitte–Mitte und Kante–Kante.",
     "3D-Editor: Werkzeugleiste, Verlauf, Ebenen, Statuszeile, Mehrfachbearbeitung, Achsenkreuz, Wiederherstellung"],
    ["0.9.399", "<b>Kalkulation nicht doppelt</b> ([[tempo_0411]]): Mit genau denselben Eingaben wird die "
     "Kalkulation nur einmal gerechnet (10 Sekunden gültig), z. B. nach dem STEP-Import für Automatik, Liefertermin und "
     "Angebots-Check. Die Diagnose (Hauptadmin → Diagnose: Rechenzähler) hatte dort drei unnötige Wiederholungen "
     "gezeigt. Ergebnisse unverändert.",
     "Kalkulation mit gleichen Eingaben nur einmal"],
    ["0.9.398", "<b>Neues Angebotsdokument mit Angebotsakte</b>: <i>Ausgaben → Angebotsdokument erstellen …</i> erzeugt "
     "Kundenangebot (Angebot und technische Bauteilübersicht mit 3D-Bildern), interne Kalkulation (Schnittschema aus "
     "der Optimierung, Material, Fertigung, Zukauf, Gesamtkalkulation) oder beides in einem neuen Design, mit "
     "Seitenwahl, Prüfliste und Vorschau. Abgelegt wird mit Version im Unterordner <i>Angebotsakte</i>, ältere "
     "Versionen bleiben erhalten; die Angebotsübersicht öffnet, druckt und erneuert die Akte ([[angebotsakte]]).",
     "Neues Angebotsdokument: Kunde/Intern/Komplett, Angebotsakte mit Versionen"],
    ["0.9.397", "<b>Diagnose für Administratoren</b> ([[diagnose]]): <i>Hauptadmin → Diagnose: Rechenzähler …</i> "
     "zeigt seit dem Programmstart je Rechnung (Kalkulation, Optimieren, Maschinenvergleich) Anzahl, Dauer, langsame "
     "Läufe und unnötige Mehrfachberechnungen mit gleichen Eingaben, dazu Merker-Treffer, Datenbank-Anweisungen, "
     "Fehler und Arbeitsspeicher; Zähler lassen sich zurücksetzen. Das Support-Paket enthält denselben Bericht als "
     "diagnose.txt. Ergebnisse unverändert.",
     "Diagnose: Rechenzähler für Administratoren"],
    ["0.9.396", "<b>Rückgängig in Schweißbaugruppe und Satz in 3D</b>: Strg+Z und Strg+Y (vorn im Band unter "
     "Bearbeiten) nehmen jeden Schritt einzeln zurück, auch Steckverbindungen, Teilen, Knickrahmen, Längsnähte per "
     "Klick und Zurücksetzen ([[baugruppe_ursprung]]). <b>Eckpunkte bearbeiten</b>: Rechtsklick auf ein Polygon "
     "oder eine Sonderkontur am Rohr; Punkte ziehen, einfügen, löschen oder genau eingeben, sich kreuzende Kanten "
     "werden abgelehnt, das Teil bleibt am Rohr stehen ([[teile_editor]]).",
     "Rückgängig in Baugruppe und Satz, Eckpunkte von Konturen bearbeiten"],
    ["0.9.395", "<b>Weniger doppelte Rechnungen, Angebot bleibt nach Änderungen bedienbar</b> ([[tempo_0411]]): Der "
     "Maschinenvergleich wird je Stand des Angebots nur einmal gerechnet – gemeinsam für Angebots-Check, Automatik "
     "nach dem STEP-Import, Reiter Optimierung, Werkstatt-PDF und „Maschinen vergleichen …“; im Angebots-Check nach "
     "einer Änderung läuft er im Hintergrund, der Hinweis auf eine günstigere Maschine kommt ein paar Sekunden "
     "später. Die Lage der Konturen wird je Teil nur einmal gelesen, die Laserzeit je Position im selben Rechenlauf "
     "nur einmal gerechnet. Ergebnisse unverändert (Vergleich mit 33 STEP-Dateien aus einem echten Angebot: "
     "bitgleich). Beispiel 38 Rohre mit vielen Konturen: Zelle ändern 8,1 → 2,3 s auf der Oberfläche, Neuladen "
     "3,3 → 2,2 s, Werkstatt-PDF 4,7 → 3,5 s. <b>Robuster bei beschädigten Werten</b> ([[datensicherung]]): eine "
     "Position mit unbrauchbarem Zahlenwert (keine endliche Zahl, Stückzahl über 100.000 aus Import oder Abgleich) "
     "rechnet wie mit leerem Feld, statt das Optimieren abbrechen zu lassen oder den Arbeitsspeicher zu sprengen; "
     "unter PostgreSQL wird ein ungültiger Messwert jetzt wie unter SQLite leer gespeichert.",
     "Weniger doppelte Rechnungen, Angebot bleibt nach Änderungen bedienbar"],
    ["0.9.394", "<b>Online-Preise der Lieferanten</b> ([[onlinepreise]]): Datei → <b>Online-Preise …</b> vergleicht "
     "die Einkaufspreise je Abmessung über alle Lieferanten auf €/m, €/kg und €/Stange, mit Einstand (Fracht, "
     "Zuschläge), Quelle und Abrufzeit, und übernimmt den günstigsten mit einem Klick in die Stammdaten Preise. Preise "
     "kommen aus Preislisten (CSV/Excel, automatisch aus einem Ordner), über OCI-Punchout (offizielle Shop-"
     "Schnittstelle) oder von Hand nach „Im Shop suchen“. Nur genau passende Abmessung und Güte wird übernommen; "
     "bestehende Angebote ändern sich nicht. Dazu Preisverlauf mit Tiefstpreis und Warnung bei Preissprüngen.",
     "Online-Preise: Preisvergleich, Preislisten, OCI-Punchout, Preisverlauf"],
    ["0.9.391", "<b>3D-Ansicht misst genauer und ist leichter zu bedienen</b>: Klick auf den Rohrmantel liegt genau "
     "auf dem Profil-Ø; die Mess-Tafel nennt die Wandstärke an der Stelle, den Schnittpunkt zweier Kanten und bei "
     "Konturen im Editor die Schnittlänge aus der Rechnung. Werte auf gewölbten, nicht erkannten Flächen stehen mit ≈. "
     "Tasten 1 bis 6 und 0 für die Ansichten, F zum Einpassen, Symbole in der Leiste. Im Rohr- und Blech-Editor "
     "legt <b>Vorher</b> (Taste V) den Stand beim Öffnen gestrichelt über das geänderte Teil. Beim Drehen vereinfacht "
     "die Ansicht je nach Rechner nur so weit wie nötig ([[ansicht_3d_bedienung]]).",
     "3D: Wandstärke, Schnittpunkt, Schnittlänge, Tasten, Einpassen, Vorher-Nachher"],
    ["0.9.390", "<b>3D-Ansicht stabiler</b>: Fehlerhafte 3D-Daten (Punkte ohne gültige Zahl, falsche Nummern) "
     "bringen das Programm nicht mehr zum Absturz; die Ansicht lässt diese Stellen weg und nennt sie oben in Orange. "
     "Geschlossene Rohr- und Blech-Editoren geben ihren Speicher wieder frei (vorher etwa 6 MB je Öffnen, bis das "
     "Angebot geschlossen wurde). Feste Maße bleiben nach einer Änderung am Modell nur, wenn ihre Punkte noch genau "
     "so vorhanden sind. Wird ein STEP-Wert im Editor von Hand geändert, zeigen Vorschaubild, Teilebaum und "
     "3D-Ansicht das geänderte Teil, und die Herkunft im Preis sagt „Geometrie aus STEP, von Hand geändert“ "
     "([[step_3d_ansicht]]).",
     "3D-Ansicht ohne Absturz, Editor gibt Speicher frei, von Hand geänderte STEP-Teile richtig angezeigt"],
    ["0.9.389", "<b>STEP ohne Warten</b>: Die Vormessung einer Anfrage liegt jetzt auch in der Anfrage selbst. "
     "<b>Kalkulieren</b> und die <b>3D-Vorschau</b> einer STEP nehmen sie an jedem Arbeitsplatz und öffnen ohne neues "
     "Messen, nicht nur an dem Platz, der vorgemessen hat ([[anfragen_seite]]).",
     "Kalkulieren und 3D-Vorschau nehmen die Vormessung an jedem Platz"],
    ["0.9.388", "<b>Angebotsliste hervorgehoben</b>: In der Zeile der geöffneten Angebote oben in der Menüzeile "
     "ist die <i>Angebotsliste</i> jetzt ein blauer Knopf mit fetter Schrift, gewählt etwas dunkler. So hebt "
     "sie sich deutlich von den Reitern der offenen Angebote daneben ab ([[angebote]]).",
     "Angebotsliste in der Menüzeile blau hervorgehoben"],
    ["0.9.387", "<b>Materialanfrage</b> ([[materialanfrage]]): Sind Staffel-Stufen angelegt, fragt die Anfrage unter "
     "jedem Rohr auch die <b>Materialmengen der Staffeln</b> an (je Stufe Stangen und Gewicht aus ihrem Schnittplan, "
     "ohne die Stückzahlen der Staffel, abwählbar). Die "
     "<b>Stangenlänge</b> ist je Rohrzeile wählbar (die Zeile wird damit neu geplant, auch 12 m mit Zuschnitt; das "
     "Angebot bleibt). <b>Menge als</b>: Stangen (Vorgabe, ohne Gewicht), Stangen und Gewicht oder Gewicht (kg); 6.000 mm "
     "wird nicht mehr genannt. Reine "
     "Rohrmaterialanfragen gehen <b>nie mit Dateien</b> hinaus.",
     "Materialanfrage: Materialmengen der Staffeln, Stangenlänge wählbar, Menge als Gewicht, Rohr ohne Anhänge"],
    ["0.9.386", "<b>Schneller bei Rohren mit vielen Konturen</b> ([[zeitwaechter]]): Die Schneidfolge (kürzeste Leerwege "
     "zwischen den Konturen) wird je Teil und Maschine nur noch einmal gesucht statt in jeder Kalkulation, im "
     "Maschinenvergleich und bei jedem Neuladen neu; die Gegenprobe Rohr beim Übernehmen rechnet das 3D-Modell nicht "
     "ein zweites Mal und vergleicht den Umriss schneller. Ergebnisse unverändert. Beispiel aus dem Support-Paket "
     "(26 Rechteck- und Quadratrohre): Übernehmen und Automatik etwa halb so lang, Neuladen des Angebots etwa ein "
     "Viertel.",
     "Schneller bei Rohren mit vielen Konturen"],
    ["0.9.385", "<b>Outlook ohne Ordner Neu</b>: neue Anfrage-Mails bleiben im Eingang (z. B. <i>Anfragen</i>), der "
     "Eingang ist zugleich <i>Neu</i>. Es braucht nur noch die Ordner <i>In Bearbeitung</i> und <i>Erledigt</i>. "
     "Zurückgeben schiebt die Mail zurück in den Eingang; Mails aus einem früher angelegten Ordner <i>Neu</i> wandern "
     "von selbst zurück. Keine Mail wird doppelt zur Anfrage ([[anfragen_outlook]]).",
     "Outlook: kein eigener Ordner Neu mehr, neue Mails bleiben im Eingang"],
    ["0.9.384", "<b>Zeichnungen und Anfrageformulare besser auslesen</b> ([[formular_auslesen]]): Senkungen wie "
     "<i>2x Senkung DIN 74 M6</i> werden nicht mehr als Gewinde gerechnet, <i>beidseitig</i> verdoppelt die Anzahl. "
     "Eine Spalte Bemerkung/Bearbeitung im Formular bringt Gewinde, Senkungen und Zusatzarbeiten zum richtigen Teil. "
     "Word- und LibreOffice-Formulare (.docx, .odt) werden gelesen. Weicht die Zeichnung vom Formular ab, gilt das "
     "Formular und die Zeichnung steht gelb daneben. Sicher erkannte Staffeln (<i>50/100/250</i> beim Artikel bzw. "
     "<i>Preise für 10 / 50 / 100 Stk</i> in der Mail) legt der Import gleich als Stufen an.",
     "Zeichnungen/Formulare besser auslesen, Word-Formulare, Staffeln direkt angelegt"],
    ["0.9.383", "<b>Eingeschnittene, gebogene Rohre abwickeln</b> ([[offene_rohre]]): Ein Quadrat- oder Rechteckrohr, "
     "das an den Biegestellen bis auf die Außenwand eingeschnitten und mit Radius gebogen ist, wird als gerades Rohr "
     "gemessen, wie es gelasert wird: gestreckte Länge mit neutraler Faser der Außenwand, Kerben und Ausschnitte als "
     "Kontur wie in der STEP, auch bei Biegungen in verschiedenen Ebenen. Auch ohne Kerbe gebogene Rechteck- und "
     "Quadratrohre werden abgewickelt (Länge auf der Mittellinie). Die Zusatzarbeit <i>Biegen</i> wird mit der Zahl "
     "der Biegungen gelb vorgeschlagen. Vorher kam eine falsche gerade Länge.",
     "Eingeschnittene, gebogene Rohre werden abgewickelt"],
    ["0.9.382", "<b>Support-Paket prüft Verweise</b> ([[support_paket]]): Das Support-Paket enthält jetzt "
     "<i>verweise.json</i> mit der Anzahl der Zeilen, die zu einem nicht mehr vorhandenen Angebot oder einer Position "
     "gehören (z. B. Reklamation, Scan-Rückmeldung, Staffel, Lagerauftrag). Nur Anzahlen, keine Inhalte. So fällt ein "
     "Fehler wie der beim Archivieren (bis 0.9.374) sofort auf. Aus der Systemprüfung (DB-01).",
     "Support-Paket zählt Zeilen ohne Angebot"],
    ["0.9.381", "<b>Fracht bei Staffeln genauer</b> ([[fracht]], [[staffeln]]): Jede Staffelmenge vergleicht "
     "jetzt Paket und Palette und nimmt die günstigste Ladung (alle Kartongrößen und Ladungsträger), z. B. 10 Stück "
     "im Karton, 1.000 Stück auf Gitterboxen statt 34 Kartons. Neue Spalte <b>Fracht</b> im Reiter Staffeln mit "
     "Betrag, Ladung und Fracht je Stück. Behoben: Mit Paketversand bekam keine Stufe einen Preis (die Mengen "
     "wurden auf die Europalette gepackt, für die der Paket-Tarif keinen Preis hat). Das Packen vieler Kartons "
     "ist außerdem deutlich schneller.",
     "Staffeln: Paket oder Palette je Menge, Spalte Fracht; Fehler mit Paketversand behoben"],
    ["0.9.380", "<b>Rohr als gebogenes Blech gezeichnet</b> ([[offene_rohre]]): Ein Quadrat- oder Rechteckrohr, das "
     "im CAD als Blech mit einer Längsnaht ohne Spalt gezeichnet ist (z. B. RE 50 × 30 × 2,6), kam als <i>Blech "
     "gekantet</i>. Die Naht wird jetzt für die Messung geschlossen: Rechteckrohr mit den Ausschnitten als Kontur wie "
     "in der STEP. Ein gebogenes Rohr bekommt einen deutlichen Hinweis und die Länge <i>unsicher</i> statt einer "
     "geraden Länge ohne Warnung. Außerdem wird eine Schweißnaht als eigener Körper nicht mehr als Anbauteil gezählt.",
     "Rohr als Blech gezeichnet wird Rohr; Hinweis bei gebogenem Rohr"],
    ["0.9.379", "<b>Richtpreise kaufmännisch gerundet</b> ([[drehfraes_richtpreis]]): Der Richtpreis für Dreh- und "
     "Frästeile (auch je Staffelstufe), der Preis <i>Fräsen nach Bearbeitung</i> und die Summen der Absage-Auswertung "
     "runden jetzt kaufmännisch wie die Angebotssumme. Vorher rundete das Programm dort einen halben Cent zur geraden "
     "Ziffer (2,675 € → 2,67 € statt 2,68 €). Angebote, die vorher festgeschrieben wurden, rechnen weiter wie "
     "verschickt. Aus der Systemprüfung (CALC-01).",
     "Richtpreise Dreh-/Frästeil kaufmännisch gerundet"],
    ["0.9.378", "<b>Fehlerprotokoll aussagekräftiger</b> ([[fragen]]): Jede Zeile in <i>fehler.log</i> nennt "
     "jetzt die Programmstelle, beim Start stehen Version, Kürzel und Datenspeicher dabei. 19 Stellen, an denen ein "
     "Fehler bisher still übergangen wurde (u. a. Bearbeitungsliste im Kalkulations-PDF, Zusatzformel-Größen, "
     "Nachkalkulation, Preiswächter, Startseiten-Hinweise, Abgleich der Auftragsereignisse), schreiben ihn jetzt als "
     "Warnung ins Protokoll; das Ergebnis bleibt gleich. Passwörter, Notfallcodes und Schlüssel werden im Protokoll "
     "durch *** ersetzt. Aus der Systemprüfung (ERR-01, LOG-01).",
     "Fehlerprotokoll mit Programmstelle, stille Fehler als Warnung, keine Zugangsdaten"],
    ["0.9.377", "<b>Vorschau für Anhänge im Programm</b> ([[anhang_vorschau]]): Ein Klick auf einen Anhang einer "
     "Anfrage (und <i>Ansehen</i> bei den Zeichnungen einer Anfrage ohne STEP) öffnet ein eigenes Vorschaufenster "
     "statt des externen Programms: PDF mit allen Seiten, Bilder, Mails mit ihren Anhängen, <b>Word</b> (.docx), "
     "<b>Excel</b> (.xlsx), DXF-Zeichnungen, STEP in 3D und Textdateien. ◀ ▶ blättern durch die Anhänge, + und − "
     "zoomen. <i>Extern öffnen</i> gibt es als Knopf; Makros laufen in der Vorschau nie.",
     "Anhänge als Vorschau im Programm, auch Word und Excel"],
    ["0.9.376", "<b>Admin-Vorgaben gegen Fälschung signiert</b> ([[admin_rechte]]): Die Vorgaben, die ein Admin für "
     "alle Plätze festlegt (Passwort, geschützte Einstellungen, Admin-Liste), tragen jetzt eine digitale Unterschrift "
     "des Hauptadmins oder des Admins, der sie geändert hat. Ein Platz, der einmal ein vom Hauptadmin unterschriebenes "
     "Paket hatte, nimmt danach nur noch unterschriebene Vorgaben an; ein im gemeinsamen Ordner ausgetauschtes Paket "
     "wird abgelehnt und im Protokoll gemeldet. Passwort und Rechte gehen außerdem nie mehr über den normalen Abgleich. "
     "Vorher reichte Schreibrecht im gemeinsamen Ordner, um an allen Plätzen das Admin-Passwort oder den Gewinn zu "
     "ändern. Gefunden bei der Systemprüfung (SEC-01, SEC-02). Voll wirksam, sobald die Hauptadmin-Lizenz eingerichtet ist.",
     "Admin-Vorgaben signiert, Fälschung im gemeinsamen Ordner wird abgelehnt"],
    ["0.9.375", "<b>Archiv vollständig</b> ([[archiv]]): Beim Archivieren alter Angebote wandern jetzt auch ihre "
     "<b>Reklamationen</b> und <b>Scan-Rückmeldungen</b> mit ins Jahresarchiv. Vorher blieben sie ohne Angebot in der "
     "Datendatei zurück (Reklamationsliste ohne Angebotsnummer, Kosten weiter in der Auswertung). Beim Zurückholen "
     "kommen sie wieder mit, zugeordnet zur richtigen Position. Gefunden bei der Systemprüfung (DB-02).",
     "Archiv: Reklamationen und Scan-Rückmeldungen wandern mit"],
    ["0.9.374", "<b>Bessere Erkennung beim STEP-Import</b> ([[step]]): Ein Rechteckrohr mit einem Schlitz über fast "
     "die ganze Länge, der quer bis in die Eckradien reicht (an den Enden geschlossen), ist jetzt ein "
     "<b>Rechteckrohr</b> mit dem Schlitz als Innenkontur; vorher kam <i>Blech gekantet</i>. Eine in der "
     "Baugruppe als eigener Körper gezeichnete <b>Schweißnaht</b> ist kein Teil mehr (vorher <i>offenes "
     "Sonderprofil</i>), sie steht als <i>Schweißnaht (Körper)</i> im Bericht und wird nicht übernommen. Geschlossene "
     "Rohre werden für die Auswahl <i>Blech</i> nicht mehr abgewickelt (geht nie), das spart weitere Zeit beim "
     "Import. Der Rohr-Editor rechnet das 3D-Modell nur noch einmal (vorher für Ansicht und Laserzeit getrennt) "
     "und öffnet dadurch nochmals schneller.",
     "STEP: Rohr mit langem Schlitz bleibt Rohr, gezeichnete Schweißnaht ist kein Teil"],
    ["0.9.373", "<b>Bewegung auch bei Rohren nur mit Abschnitten</b> ([[laserzeit_berechnet]]): Der Weg vom Anfangs- zum "
     "Endschnitt zählt jetzt unter <b>Bewegung</b> (vorher stand dort 0 s). Bei Teilen mit Konturen fährt der Kopf "
     "diesen Weg schon zwischen den Konturen, deshalb schiebt die Nebenzeit nur noch um den Schnittverlust aus und "
     "nichts zählt doppelt.",
     "Bewegung bei Rohren nur mit Abschnitten berechnet"],
    ["0.9.372", "<b>Outlook-Abruf abgesichert</b> ([[anfragen_outlook]]): Das Programm löscht in Outlook nie etwas. "
     "Eine Mail wird erst verschoben, wenn ihre Kopie gesichert ist. Eine unlesbare Mail wird trotzdem Anfrage "
     "(„Mail nicht lesbar“) und hält die anderen nicht auf. Klappt das Anlegen nicht, wird die Mail beim nächsten Abruf "
     "nachgeholt. Mails ohne Nachrichten-ID werden nach dem Verschieben nicht mehr doppelt angelegt. Termine und "
     "Lesebestätigungen bleiben im Eingang, das Fenster <i>Outlook …</i> nennt ihre Zahl. <b>Intern weitergeleitete "
     "Mails</b>: Absender und Kunde kommen immer aus der Mail des Kunden darin, nie vom Kollegen oder der eigenen "
     "Domain; ist der Kunde nicht erkennbar, bleibt der Absender leer.",
     "Outlook-Abruf: keine Mail geht verloren, Weiterleitungen nie mit eigener Domain"],
    ["0.9.371", "<b>Schneller STEP-Import bei Gravuren</b> ([[step]]): Rohre mit vielen Gravuren (Schrift, "
     "Nummern) brauchten in der Messung minutenlang für die Gegenprüfung als gekantetes Blech; mehrere solche "
     "Teile gleichzeitig liefen ins Zeitlimit und kamen als <i>Frästeil (vereinfacht gemessen)</i>. Die Prüfung "
     "schaut jetzt zuerst, wo überhaupt eine Gegenfläche liegen kann: Rechteckrohr mit Gravur 5,5 min → unter 1 s, "
     "Messwerte gleich. Läuft ein Rohr trotzdem einmal ins Zeitlimit, bleibt es ein <b>Rohr</b> (Profil, Maße, "
     "Wand und Länge aus einem Querschnitt, gelb zum Prüfen); das Frästeil steht nur noch als Auswahl bei der Art. "
     "Der Rohr-Editor öffnet solche Teile etwa 40 % schneller.",
     "STEP-Import: Rohre mit Gravuren in Sekunden statt Minuten, Rohre nie mehr als Frästeil"],
    ["0.9.370", "<b>Schneidfolge ohne weite Rückwege</b> ([[schneidvorschau]]): Hinter dem Kopf bleibt nie eine Kontur "
     "weiter als 100 mm unbearbeitet zurück (Einstellung, 0 = ohne Grenze), in Vorschau und Laserzeit. Lange "
     "Ausschnitte kommen nach den Konturen in ihrem Bereich, mit Hinweis. <b>Kopf heben ab Weg</b> ist wieder 20 mm "
     "(0.9.368 hatte 100 mm vorbelegt; vom Programm gesetzte Werte werden zurückgestellt).",
     "Schneidfolge: max. 100 mm unbearbeitet zurück, lange Ausschnitte zuletzt; Kopf heben wieder ab 20 mm"],
    ["0.9.369", "<b>Outlook-Ordner aus anderen Postfächern</b> ([[anfragen_outlook]]): Zu jedem Ordner, der im "
     "Fenster <i>Outlook …</i> über <b>Wählen …</b> ausgesucht wird, merkt sich das Programm die feste "
     "Outlook-Kennung. Damit klappen auch Ordner eines anderen Postfachs, die nur als freigegebener Ordner sichtbar "
     "sind und nicht als eigenes Postfach in der Ordnerliste stehen.",
     "Outlook-Ordner auch aus freigegebenen Postfächern"],
    ["0.9.368", "<b>Weg des Kopfs sichtbar</b> ([[schneidvorschau]]): Die Schneidvorschau zeichnet den Leerweg so, wie "
     "der Kopf fährt: senkrecht hoch, beim Drehen im Bogen um das Rohr, runter zum nächsten Einstich, mit Pfeilen "
     "und Punkten, wo der Kopf oben ist.",
     "Schneidvorschau zeigt den Weg des Kopfs"],
    ["0.9.367", "<b>Anfragen ohne STEP</b> ([[anfragen_ohne_step]]): Mails nur mit PDF-Zeichnung, nur mit DXF oder "
     "ganz ohne Anhang werden jetzt auch eine Anfrage, mit Kennzeichen <i>📄 nur PDF</i>, <i>DXF ohne STEP</i> bzw. "
     "<i>✉ ohne Anhang</i> und Filter <i>Ohne STEP</i>. <b>Kalkulieren</b> bzw. <b>Öffnen</b> legt ein Angebot ohne "
     "Positionen mit Kunde, Anfrage-Nr. und Wunschtermin aus der Mail an; Mail und Dateien kommen in den "
     "Angebotsordner. Eine gelbe Leiste im Angebot bietet <b>Dateien der Anfrage …</b> (PDF bzw. DXF auf Knopfdruck "
     "als Position), <b>STEP anfragen …</b> (Rückfrage an den Kunden) und, sobald der Kunde die STEP nachreicht, "
     "<b>STEP einlesen</b> in dasselbe Angebot. Aus Zeichnungen entsteht weiterhin nie von selbst eine Position.",
     "Anfragen nur mit PDF oder ohne Anhang: Angebot ohne Positionen, STEP später nachladen"],
    ["0.9.366", "<b>Schneidfolge mit echten Leerwegen</b> ([[laserzeit_berechnet]]): Mit Kopfweg sucht das Programm die "
     "Reihenfolge der Konturen jetzt mit den Leerwegen, wie der Kopf fährt (Heben über die Kante, Froschsprung, "
     "Einschwingen), und nicht mehr nur mit Verfahren und Drehen. Dadurch fallen weniger Kopfhübe an, die "
     "Laserzeit wird bei Teilen mit Konturen auf mehreren Seiten etwas kürzer. Korrektur: beim Rechteckrohr "
     "rechnet das Heben über die Kante jetzt mit der Lage wie im 3D (Breitseite oben).",
     "Schneidfolge sucht mit echten Leerwegen inklusive Kopfhub"],
    ["0.9.365", "<b>Schneidvorschau wie der Kopf fährt</b> ([[schneidvorschau]]): Mit eingetragener Dynamik der "
     "Maschine plant die Vorschau die Reihenfolge nach der Zeit der Leerwege wie die Laserzeit (Kopf heben bei langen "
     "Wegen, Kopf hoch beim Drehen über eine Kante). Leerwege mit Kopf heben sind violett mit Pfeil und Höhe, die "
     "Zeile unten nennt Zeit und Hub.",
     "Schneidvorschau plant Leerwege wie der Kopf fährt, Kopfhübe sichtbar"],
    ["0.9.364", "<b>Richtwerte für alle Rechenwerte</b> ([[richtwerte_aktualisieren]]): Grenzen und Zuschläge der "
     "Maschinen sind vorbelegt (Datenblätter Trumpf TruLaser Tube 5000 fiber und BLM Adige LT7, sonst geschätzt): "
     "kleinstes Profil, schwerste Stange, Lademinimum, Entladegrenze, schwere Stange, Ausrichten, Handling, Abfall "
     "zerteilen, dicke Wand, kleines Rohr und Rüstzuschläge je Profilform und Sonderprofil; beim Update einmal in leere "
     "Felder. Neuer Knopf <b>Richtwerte aktualisieren …</b> auf der Seite Maschinen: Vergleich aktueller Wert ↔ "
     "Richtwert mit Quelle, angehakt nur leere und vom Programm eingetragene Werte, eigene Werte bleiben. "
     "<i>Grundwerte prüfen</i> meldet Nebenzeit und Zeit je Kontur nur noch, wenn sie auch nicht berechnet werden.",
     "Richtwerte für alle Rechenwerte vorbelegt, Knopf „Richtwerte aktualisieren“ mit Vergleich"],
    ["0.9.363", "<b>Aluminium genauer</b> ([[laserzeit_bausteine]]): Faktoren der Laserzeit je Maschine und "
     "Werkstoffgruppe (Edelstahl, Aluminium, Buntmetall) zusätzlich zu allgemein; Aluminium ist mit Schneiden, "
     "Einstechen und Ecken × 2,0 vorbelegt (Erfahrung: CAM-Zeiten bei Aluminium mindestens doppelt). Die Kalibrierung "
     "lernt je Werkstoffgruppe. <b>Zeit je Teil</b> ([[fenster]]): Im Detailbereich unter den Positionen steht "
     "neben Material und Preis die Zeitberechnung je Teil mit jedem Baustein, Laserzeit, umgelegtem Stangenwechsel "
     "und Rüsten und der Maschinenzeit. Festgeschriebene Angebote rechnen wie bisher.",
     "Aluminium-Faktoren (× 2,0) je Werkstoffgruppe, Zeitberechnung je Teil im Detailbereich"],
    ["0.9.362", "<b>Laserzeit noch genauer</b> ([[laserzeit_berechnet]]): Das bewegte Gewicht kommt aus dem "
     "Schnittplan (Rest der Stange je Teil, nicht mehr die halbe Stange), die Drehträgheit aus dem Querschnitt (breite "
     "Profile drehen langsamer). Jede Kontur rechnet Anfahren und Bremsen auf der Bahn (Bahnrechnung); dafür sinkt "
     "der Vorschub-Puffer bei diesen Konturen auf 97 %. Festgeschriebene Angebote rechnen wie bisher.",
     "Restgewicht aus dem Schnittplan, Drehträgheit aus dem Querschnitt, Anfahren und Bremsen je Kontur"],
    ["0.9.361", "<b>Leerwege wie der Laserkopf fährt</b> ([[laserzeit_berechnet]]): Kurze Wege fährt der Kopf unten, "
     "ab 20 mm hebt er während der Fahrt (Froschsprung), vor einer Drehung über die Kante hebt er so weit, dass die "
     "Ecke darunter durchdreht (+ 5 mm Sicherheit). <b>Vorschub-Puffer</b>: der Vorschub der Schneiddaten wird im "
     "Mittel nur zu 90 % erreicht. <b>Dynamik nach Gewicht</b>: Stangen über 30 kg bewegtes Gewicht drehen und "
     "verfahren langsamer (höchstens bis 30 %). Alle Werte vorbelegt und in der Gruppe Dynamik und Kopfweg änderbar; "
     "festgeschriebene Angebote rechnen wie bisher.",
     "Kopfweg (heben bei langen Wegen und über die Kante), Vorschub-Puffer 90 %, langsamer mit schweren Stangen"],
    ["0.9.360", "<b>Maschinen-Editor je Maschine</b> ([[maschinen_editor]]): Die Seite Maschinen zeigt links die "
     "Maschinen, daneben die Gruppen (Allgemein, Stange und Spannen, Konturen und Schnitt, Dynamik, Einstechen, Laden "
     "und Stangenwechsel, Entladen und Nebenzeit, Messen und von Hand, 3D, Stundensatz und Gas, Kalibrierung) und "
     "rechts die Werte der Gruppe mit Rechenweg und Ergebnis (z. B. „Stangenwechsel berechnet: 24,1 s“). Leere Felder "
     "zeigen den Richtwert, ↺ setzt darauf zurück; Werte, die gerade nicht rechnen, nennen den Grund. „Als Tabelle“ "
     "schaltet auf die bisherige Tabelle um.",
     "Maschinen übersichtlich: Liste links, Gruppen und Werte rechts mit Richtwert und Rechenweg"],
    ["0.9.359", "<b>Laserzeit je Baustein kalibrieren</b> ([[laserzeit_bausteine]]): Im Fenster Kalibrieren steht "
     "unten je Maschine ein Faktor für die fünf Bausteine der berechneten Laserzeit (Schneiden, Einstechen, Ecken und "
     "Radien, Verfahren und Drehen, Nebenzeit und Messen). Die Nachkalkulation speichert dazu je Laserteil die Zeit "
     "jedes Bausteins; ab 10 Teilen mit Ist-Laufzeit schlägt das Programm Faktoren vor (alter → neuer Faktor, "
     "Abweichung vorher → nachher). Geändert wird nur mit <b>Faktoren übernehmen</b>, zurücknehmen unter Kennwerte. "
     "Ohne Faktoren rechnet alles wie bisher.",
     "Laserzeit je Baustein (Schneiden, Einstechen, Ecken, Verfahren, Nebenzeit) aus Ist-Zeiten kalibrieren"],
    ["0.9.358", "<b>Schneidvorschau</b> ([[schneidvorschau]]): Knopf <i>Schneidvorschau</i> im Menüband des Rohr- "
     "und Blech-Editors (auch aus Baugruppe, Schweißbaugruppe und Satz in 3D) zeigt im 3D die Reihenfolge, in der "
     "der Laser schneidet: Nummer je Schritt, Einstich, Anfahrweg, Leerweg des Kopfs und Zeit je Schritt; ◀ ▶ "
     "Schritt für Schritt oder <i>Abspielen</i>. <b>Kürzeste Leerwege</b>: Die Konturen folgen so, dass Kopf und "
     "Drehachse möglichst wenig leer fahren; mit Dynamik der Maschine rechnet die Laserzeit in dieser Folge. "
     "Die Vorschau zeigt den <b>Anfahrweg</b> wie die Laserzeit (Wandstärke + Zugabe, sonst Punktanfahrt). <b>Großer Abfall</b> (z. B. Schlitz 200 × 30) wird ab 80 mm mit Mikrostegen zu gleichen Teilen "
     "festgesetzt (jeder Steg = neuer Einstich) oder klein geschnitten (so wenige Querschnitte wie nötig, kein Stück über 80 mm, Einstellung <i>Abfall großer "
     "Ausschnitte</i>). Je Kontur in den Eigenschaften: Platz in der Schneidfolge, Anschnitt, Abfall, Mikrostege "
     "und Stegbreite (leer = nach Dicke: bis 1,5 mm 0,3 mm, ab 2 mm 0,5, ab 4 mm 0,7, ab 6 mm 0,8, ab 10 mm 1,2 mm; "
     "Stege symmetrisch, größter Abstand einstellbar). <b>Einstich</b> mittig auf der Kontur an der Seite zum nächsten "
     "Rohrende. <b>Kritische Enden</b> (Sonderanschnitt tiefer als 20 mm) bekommen Abfallschnitte quer am Umfang, auf Wunsch mit "
     "Mikrostegen auf den Abfallschnitten gesichert (das Teil fällt ganz ab); beides in der Laserzeit. Abfall, "
     "Abfallschnitte und Sichern lassen sich je Teil in dessen Eigenschaften ein-, aus- oder umstellen. Beim Blech auch für die Außenkontur. Alles steht im CAM-Paket (<i>Schneidfolge.csv</i>, "
     "Spalte Mikrostege der Stückliste).",
     "Schneidvorschau mit kürzesten Leerwegen; Anfahrweg Wand + 1 mm; großer Abfall mit Mikrostegen oder klein "
     "geschnitten"],
    ["0.9.357", "<b>Laserzeit: alles berechnet und vorbelegt</b> ([[laserzeit_berechnet]]): Kopfhub je Einstich "
     "(Weg, Eilgang und Beschleunigung Z, Einschwingen), Stangenwechsel aus Laden, Spannen, Vermessen und Einziehen "
     "der Stange, Nebenzeit je Teil aus Ausschieben und <b>Entladen</b> (1 s + 0,3 s je m + 0,1 s je kg), Messen aus "
     "Antastweg und -geschwindigkeit, Arbeit von Hand aus Gewicht und Länge. Der <b>Anfahrweg</b> je Innenkontur ist "
     "Materialstärke + 1 mm, wenn er in die Kontur passt, sonst Punktanfahrt. Alle Richtwerte (auch Dynamik und "
     "Einstechen) stehen jetzt in jeder Datendatei und sind in den Stammdaten → Maschinen änderbar; ein geleertes "
     "Feld rechnet wieder mit dem festen Wert. Festgeschriebene Angebote rechnen wie bisher.",
     "Kopfhub, Stangenwechsel, Nebenzeit, Entladen, Messen, Handarbeit und Anfahrweg berechnet; alle Richtwerte vorbelegt"],
    ["0.9.356", "<b>Anschlussrohre als normale Bohrung</b> ([[schneidweg_rechner]], [[step_messung]]): Ein Loch für ein rechtwinklig "
     "abgehendes Rohr kam aus der STEP oft als Durchbruch mit pinkem Gegenrohr im Teil. Jetzt ist es eine normale "
     "Bohrung (mit Zusatzarbeiten und Preis je Stück): beim Rundrohr, wenn die Achse mittig trifft (mit dem "
     "gemessenen Umriss, genau wie die STEP), beim Quadrat- und Rechteckrohr, wenn das Loch ganz auf einer Fläche "
     "liegt. Schräge oder versetzte Stutzen bleiben Durchbruch. <b>Gravuren besser erkannt</b>: Ein Rundrohr mit "
     "umlaufender Gravur wurde zum Drehteil; eine Ringgravur lag als kurzer Strich bis 60 mm daneben; beim Blech "
     "wurde eine Gravur oben übersehen und eine Gravur unten als Innenkontur geschnitten. Alle drei behoben, die "
     "Gravuren liegen genau wie in der STEP (STEP-JSON 1.29).",
     "Anschlussrohre aus der STEP als normale Bohrung; Gravuren an Rundrohr und Blech richtig erkannt"],
    ["0.9.355", "<b>Rückmeldungen füllen die Nachkalkulation</b> ([[nachkalkulation]]): Beim Abschließen eines "
     "Auftrags übernimmt das Programm die Ist-Zeiten je Arbeitsgang und den Ausschuss aus den Rückmeldungen der "
     "Produktion in die Nachkalkulation der Angebote (Laserzeit, Rüsten, Laufzeit je Teil, Schweißen). Von Hand "
     "Eingetragenes bleibt und geht vor; übernommene Werte sind hellblau. Neuer Knopf <i>Aus Rückmeldungen "
     "übernehmen</i>. So lernt die Kalibrierung aus jedem Auftrag, ohne doppelte Erfassung. "
     "<b>Zeitvorschläge für alle Arbeitsgänge</b> ([[schweiss_stammdaten]]): Das Fenster <i>Kennwerte aus "
     "der Nachkalkulation</i> zeigt jetzt auch je Arbeitsgang (Entgraten, Verpackung, Richten, Biegen …) den Faktor "
     "Ist ÷ Soll aus den Rückmeldungen der Aufträge, ab 3 Aufträgen. Die Freigabe passt die eigenen Zusatzarbeiten "
     "des Arbeitsgangs an (mit Begründung, zurücknehmbar); Rohrlaser, Schweißen und Bohren bleiben Vorschläge. "
     "<b>Bestellpreis zurück in die Kalkulation</b> ([[lieferantenangebote]]): Die gewählte Lieferantenantwort steht "
     "als EK-Meterpreis Ist in der Nachkalkulation, die Auswertung der Aufträge rechnet das Material damit (neue "
     "Spalte <i>Material Ist</i>), und der Angebots-Check meldet, wenn zuletzt mehr als 5 % teurer bestellt wurde "
     "als das Angebot rechnet (<i>Erledigen</i> übernimmt den Preis). "
     "<b>Prüfangebote</b> ([[pruefangebote]]): Bestätigte Angebote lassen sich in der Angebotsliste (rechte "
     "Maustaste) als Prüfangebot markieren. Nach jedem Update rechnet das Programm sie mit ihren Preisen und Zeiten "
     "neu und meldet Abweichungen ab 2 % mit den Kostenarten, die sich bewegt haben (<i>Datei → Prüfangebote "
     "…</i>).",
     "Rückmeldungen füllen die Nachkalkulation; Zeitvorschläge je Arbeitsgang; Bestellpreis in der Kalkulation; "
     "Prüfangebote"],
    ["0.9.354", "<b>Teilefamilie</b> ([[teilefamilie]]): Aus einem Rohr- oder Blechteil mehrere ähnliche Teile in einem "
     "Schritt, z. B. Sprossen in zehn Längen. Man hakt an, was sich ändert (Länge, Stückzahl, Profil, Werkstoff, "
     "Anzahl der Löcher einer Lochreihe), füllt eine Tabelle oder fügt sie aus Excel ein, und jede Zeile wird eine "
     "Position, gerechnet wie aus dem Editor. Konturen am hinteren Ende wandern mit, Lochreihen werden neu verteilt. "
     "Im Angebot (Rechtsklick), im Rohr- und Blech-Editor, in der Schweißbaugruppe und in Satz in 3D; als Vorlage "
     "speicherbar. <b>Vorrichtungskosten vorschlagen</b> ([[schweissbaugruppe]]): Der Editor der Schweißbaugruppe "
     "schlägt den Einmalbetrag einer Vorrichtung aus Anzahl der Teile, Größe und enger Toleranz vor (Werte in den "
     "Stammdaten, Übernehmen mit einem Klick) und meldet, wenn derselbe Kunde dieselbe Baugruppe schon mit "
     "Vorrichtung beauftragt hat: dann mit einem Klick als wiederverwendbar rechnen.",
     "Teilefamilie mit Wertetabelle; Vorrichtungskosten-Vorschlag und Hinweis bei Wiederholauftrag."],
    ["0.9.353", "<b>Radien, Ecken und kleine Konturen aus der Dynamik</b> ([[laserzeit_berechnet]]): An den Ecken von "
     "Quadrat-, Rechteck- und RP-Rohren rechnet das Programm die Zeit aus Drehzahl und Drehbeschleunigung des "
     "Spannfutters (90° drehen) und dem Bogen mit höchstens √(Schneidbeschleunigung × Radius) statt mit fester Zeit je "
     "Ecke. Bohrungen, Langlöcher und Eckradien laufen höchstens mit √(a·r), scharfe Ecken von Innenkonturen kosten "
     "Vorschub ÷ Beschleunigung; die Mehrzeit steht unter <i>davon Ecken</i>. Drehbeschleunigung T11 und LT7 beim "
     "Update einmal 3.000 °/s² statt 800 bzw. 1.000 °/s² (eigene Werte bleiben).",
     "Radien, Ecken und kleine Konturen aus der Dynamik berechnet; Drehbeschleunigung 3.000 °/s²"],
    ["0.9.352", "<b>Outlook: Ordner wählbar, Kategorie = Mitarbeiter</b> ([[anfragen_seite]]): Im Fenster "
     "<i>Outlook …</i> lassen sich Eingang, Neu, In Bearbeitung und Erledigt über die Ordnerauswahl von Outlook frei "
     "wählen, auch in einem anderen Postfach. Eine Outlook-Kategorie steht für einen Mitarbeiter (automatisch, wenn "
     "sie wie Kürzel oder Name heißt, sonst in der Liste zuordnen): in Outlook gesetzt = die Anfrage ist ihm "
     "zugewiesen; im Programm zugewiesen oder übernommen = das Programm setzt die Kategorie an der Mail.",
     "Outlook: Ordner wählbar, Kategorie weist Anfragen Mitarbeitern zu"],
    ["0.9.351", "<b>Gehrung in beide Richtungen</b> ([[editor_griffe]]): Im 3D-Editor stellte der Griff an der "
     "Schnittebene (und die Pfeiltaste) die Gehrung nur auf einer Seite ein, über 0° hinaus blieb das Ende gerade. "
     "Jetzt kippt die Gehrung über 0° auf die Gegenseite; Rechtsklick auf ein Ende bietet <i>Gehrung umdrehen</i> "
     "und <i>Längste Seite</i> oben/rechts/unten/links, <i>gekippt über</i> stellt sich passend ein. Gilt im Rohr-"
     "Editor, auch aus Baugruppe, Schweißbaugruppe und Satz in 3D. Die Schnittebene an Anfang und Ende erscheint nur noch "
     "bei geradem Ende und Gehrung, nicht bei einem Sonderanschnitt. <b>Konturen sauber dargestellt</b>: Beim "
     "Zeichnen ohne Grafikkarte (Software, z. B. Remote-Desktop) schienen Konturen auf der Rückseite als rote "
     "Striche durch die Wand; behoben in allen 3D-Ansichten. <b>Berechnete Schnitte geprüft</b>: Konturen, Gehrungen "
     "in 2D und 3D und die Schnittlängen im 3D-Modell wurden in über 600 Fällen gegen exakt konstruierte Geometrie "
     "geprüft und stimmen. Einzige Unstimmigkeit: Wählte man beim Rechteckrohr die längste Seite von Hand quer zu "
     "<i>gekippt über</i>, rechnete die Schnittlänge über die andere Seite (bis 15 %); <i>gekippt über</i> stellt "
     "sich jetzt passend ein ([[schneidweg_rechner]]).",
     "Gehrung im 3D-Editor in beide Richtungen; Konturen auf der Rückseite scheinen nicht mehr durch; "
     "Schnittlänge bei von Hand gewählter längster Seite"],
    ["0.9.350", "<b>Faktor Laserzeit</b>: Einstellung und Feld im Angebot (Karte Kalkulation, Zeit und Rüsten), "
     "Vorgabe 1,00; rechnet die berechnete Laserzeit hoch (nicht die Schneidzeit von Hand, Zusatz- und Prüfzeiten); "
     "der Tooltip nennt den Wert Ist ÷ Soll aus der Nachkalkulation. <b>Einstechzeit berechnet</b> "
     "([[laserzeit_berechnet]]): aus Wandstärke, Laserleistung und Werkstoff (Edelstahl × 1,75, Aluminium × 1,5, "
     "Buntmetall × 2), mit Einstichüberwachung 25 % kürzer. Neue Maschinenfelder Laserleistung, Grundzeit und "
     "Einstichüberwachung; beim Update einmal Richtwerte (T03 3,2 kW, T11 4 kW mit Überwachung, LT7 3 kW). "
     "Festgeschriebene Angebote rechnen wie bisher.",
     "Faktor Laserzeit im Angebot; Einstechzeit aus Wand, Leistung und Werkstoff berechnet"],
    ["0.9.349", "<b>Schweißbaugruppe öffnet wieder</b> ([[schweissbaugruppe]]): Seit dem Umbau der Knopfzeilen "
     "(Schweißbaugruppe Teil 2) schloss sich das ausgelieferte Programm beim Öffnen oder Anlegen einer "
     "Schweißbaugruppe ohne Meldung. Behoben; harte Abstürze stehen ab jetzt in <i>Daten/Protokoll/absturz.log</i> "
     "und kommen mit ins Support-Paket. <b>Kein Virus-Fehlalarm mehr bei Anfragen</b> ([[anfragen_seite]]): Die "
     "eigene Prüfung der Anhänge mit dem Windows-Virenschutz wertete jede gescheiterte Prüfung als Virus und sperrte "
     "so fast alle Mails und Anhänge. Sie ist jetzt aus (einschaltbar im Fenster <i>Outlook …</i>; der Echtzeitschutz "
     "von Windows prüft die Dateien ohnehin), ein Fund zählt nur noch mit genannter Bedrohung, und die fälschlich "
     "gesperrten Anhänge werden beim Öffnen der Seite Anfragen wieder freigegeben. <i>Sperre aufheben …</i> gibt eine "
     "gesperrte Datei von Hand frei.",
     "Absturz beim Öffnen der Schweißbaugruppe behoben; kein Virus-Fehlalarm mehr bei Anfragen"],
    ["0.9.348", "<b>Prüfdurchgang vor dem Rollout</b> ([[benutzer_rollen]], [[lesemodus]]): Die Knöpfe <i>CSV "
     "exportieren</i> und <i>CSV importieren …</i> bei den Kunden stürzten ab, <i>RP-Profile aus MegaCAD laden …</i> "
     "tat nichts – beide öffnen wieder die Dateiauswahl. Wer laut Rolle Angebote nicht bearbeiten darf (z. B. "
     "Mitarbeiter Produktion), legt auch über Startseite und Menü kein Angebot mehr an und sieht ohne Recht "
     "<i>sehen</i> auf der Startseite keine Angebote und Preise. Im Lesemodus (ab 20.11. ohne gültige Lizenz) kommt "
     "bei gesperrten Änderungen nur der Lesemodus-Hinweis statt eines Fehlerfensters, auch mit PostgreSQL.",
     "Prüfdurchgang: Kunden-CSV, RP-Profile laden, Rechte Werkstatt, Lesemodus-Hinweis"],
    ["0.9.347", "<b>Mehr Platz im Angebot</b> ([[angebot]]): Auf breiten Bildschirmen (drei Spalten) sind "
     "Angebotskopf, Kalkulation und Fracht auch beim Reiter Positionen zunächst auf einen schmalen Streifen "
     "eingeklappt; die Positionen bekommen die ganze Breite. Der Streifen zeigt Angebotsnummer und Kunde, ein oranger "
     "Punkt warnt bei Kundenhinweis oder abweichender Kalkulation. <b>»</b> klappt auf, <b>«</b> wieder ein (auch "
     "Strg+Umschalt+L); die Wahl wird für alle Angebote gemerkt. Neue Angebote ohne Kunden öffnen die Spalte von selbst.",
     "Angebot: Kopf, Kalkulation und Fracht links einklappbar (Strg+Umschalt+L)"],
    ["0.9.346", "<b>Admin-Handbuch</b> ([[admin_datenbank]]): neues Kapitel der Anleitung für den Hauptadmin: wo die "
     "Daten liegen, PC auf PostgreSQL umstellen und zurück, Abgleich mehrerer PCs, Sicherung mit Probe-"
     "Wiederherstellung, Messwerte mit 10.000 Angeboten und was bei Störungen zu tun ist.",
     "Anleitung: Kapitel für Admins zu Datenbank, Abgleich und Sicherung"],
    ["0.9.345", "<b>Mehrere Programme gleichzeitig</b> ([[datenspeicher]]): Öffnen Kalkulation und Auslastung "
     "gleichzeitig dieselben PostgreSQL-Daten, richtet nur eines die Datenbank ein und das andere wartet kurz (vorher "
     "konnte das Öffnen mit einer Meldung abbrechen). Legen zwei Fenster im selben Augenblick ein Angebot an, bekommt "
     "das zweite automatisch die nächste Nummer. Gemessen mit 10.000 Angeboten und bis zu 25 gleichzeitigen Benutzern.",
     "Gleichzeitiges Öffnen und Anlegen ohne Fehlermeldung"],
    ["0.9.344", "<b>Abgleich feldweise</b> ([[abgleich_konflikte]]): Ändern zwei Mitarbeiter verschiedene Felder derselben "
     "Stammdatenzeile (z. B. der eine die Telefonnummer, der andere die Bemerkung eines Kunden), kommen jetzt beide "
     "Änderungen bei allen an; bisher galt die ganze Zeile des Jüngeren. Ein Konflikt entsteht nur noch, wenn beide "
     "dasselbe Feld geändert haben, und die Liste nennt dieses Feld. Neu ist auch der <b>Nummernvorrat</b> "
     "([[mehrere_arbeitsplaetze]]): ist der gemeinsame Ordner weg, bekommt ein neues Angebot eine endgültige Nummer aus "
     "dem Vorrat des PCs (Einstellung, Standard aus).",
     "Abgleich zwischen PCs feldweise, Nummernvorrat für Arbeiten ohne Netz"],
    ["0.9.343", "<b>Umstellen auf PostgreSQL mit Bericht</b> ([[datenspeicher]]): Werte, die PostgreSQL so nicht annimmt "
     "(z. B. Text in einem Zahlenfeld, „12,5“ mit Komma), werden angepasst statt dass das Umstellen scheitert; Zeilen "
     "mit Verweis ins Leere werden übernommen und gemeldet. Alles steht mit altem und neuem Wert im Bericht "
     "<i>Sicherung/Umstellung_PostgreSQL_&lt;Datum&gt;.txt</i>. Jeder Fehler beim Umstellen lässt die Datendatei "
     "unverändert. 10.000 Angebote sind in rund 10 Sekunden umgestellt.",
     "Umstellen auf PostgreSQL mit Bericht über angepasste Werte"],
    ["0.9.342", "<b>Probe-Wiederherstellung</b> ([[datensicherung]]): Einmal je Woche liest das Programm nach der täglichen "
     "Sicherung die neueste Sicherung probeweise ein und vergleicht Angebote, Positionen und alle Tabellen; mit "
     "PostgreSQL zusätzlich in einer Probe-Datenbank, die danach wieder gelöscht wird. Das Ergebnis steht im Dialog "
     "<i>Sicherung wiederherstellen …</i>; misslingt die Probe, meldet das Programm es rot.",
     "Sicherungen werden jede Woche probeweise wiederhergestellt"],
    ["0.9.341", "<b>Schneller</b> ([[datenspeicher]]): Einstellungen werden in einer Abfrage statt einzeln gelesen, "
     "und mit PostgreSQL bleiben unveränderte Trigger beim Öffnen stehen. Öffnen mit PostgreSQL dauert rund 0,4 s statt "
     "1 s, ein neues Angebot anlegen etwa ein Drittel der Zeit; auch mit der SQLite-Datendatei geht es etwas schneller. "
     "PostgreSQL startet jetzt auch in Ordnern mit Windows-Kurznamen (z. B. C:\\Users\\NAME~1).",
     "Schneller: Öffnen und neue Angebote, besonders mit PostgreSQL"],
    ["0.9.340", "<b>Anfragen Paket 6</b> ([[anfragen_seite]]): rechts <i>Erkannt</i> mit Anfrage-Nr., Wunschtermin, "
     "Werkstoff und Staffelmengen samt Fundstelle und sicher/prüfen, dazu was fehlt (z. B. <i>Werkstoff nicht "
     "genannt</i>). <b>Rückfrage …</b> öffnet in Outlook eine Antwort an den Kunden mit den fehlenden Angaben (nie "
     "automatisch gesendet); die Anfrage wartet dann auf den Kunden, die Ampel ruht und läuft nach seiner Antwort "
     "neu. <i>Wiederholteile</i> auch bei Anfragen aus Outlook (gleiche STEP-Datei, bekannte Artikelnummer) mit "
     "Angebot, Datum, Preis und <b>Aus letztem Angebot</b>. Auf der Startseite Kacheln <b>Anfragen überfällig</b>, "
     "<b>heute fällig</b> und <b>Meine Anfragen</b>; ein Klick zeigt genau diese Anfragen.",
     "Anfragen: Erkannt/Fehlt, Rückfrage an den Kunden, Wiederholteile, Kacheln auf der Startseite"],
    ["0.9.339", "<b>Datenspeicher je PC</b> ([[datenspeicher]]): Unter <i>Datei → Datenspeicher (SQLite / "
     "PostgreSQL) …</i> legt der Hauptadmin die Daten eines PCs in ein mitgeliefertes PostgreSQL auf diesem PC – mit "
     "geprüfter Sicherung vorher, Vergleich jeder Tabelle danach und der alten Datendatei als Rückfall. Derselbe "
     "Menüpunkt stellt zurück auf die SQLite-Datendatei. Ohne Umstellen ändert sich nichts.",
     "Datenspeicher je PC: SQLite-Datendatei oder PostgreSQL, umstellbar durch den Hauptadmin"],
    ["0.9.338", "<b>Datenbank-Modernisierung</b> weiter ([[mehrere_arbeitsplaetze]]): Änderungsprotokoll, Abgleich "
     "mit dem gemeinsamen Ordner, Sicherung, Export, Wiederherstellen und Archiv funktionieren jetzt auch mit "
     "PostgreSQL; jede Sicherung bleibt dabei eine normale Datendatei. Für die Arbeit ändert sich nichts, die eigene "
     "Datendatei bleibt SQLite.",
     "Datenbank-Modernisierung: Protokoll, Abgleich, Sicherung und Archiv auch mit PostgreSQL"],
    ["0.9.337", "Beispielpreise der Zusatzarbeiten <i>Montage Verbindungselemente</i> und <i>Bolzenschweißen</i> auf "
     "je 1,00 € (Stück) angehoben ([[verbindungselemente]]); selbst geänderte Preise bleiben. Behoben: <i>Wiederholen</i> nach <i>Rückgängig</i> ging manchmal ins Leere, wenn "
     "zwischen beiden eine Sekunde verstrich.",
     "Beispielpreise Montage Verbindungselemente und Bolzenschweißen 1,00 €"],
    ["0.9.336", "<b>Verbindungselemente</b> ([[verbindungselemente]]): Schrauben, Muttern, Schweißbolzen und "
     "Einpressmuttern unter den Zukaufteilen ergeben gelbe Vorschläge <i>Montage Verbindungselemente</i>, "
     "<i>Bolzenschweißen</i> und <i>Einpressmuttern setzen</i> (€ je Element), Einpressbohrungen im Lochbild eines "
     "Blechs ebenso. Der Angebots-Check weist auf Sätze mit Bohrungen ohne Schraube und auf Rohre ohne Endkappe hin. "
     "Satz in 3D und Schweißbaugruppe zeigen <b>Gewicht und Schwerpunkt</b> (Näherung) und <b>Varianten</b> ohne "
     "Oberfläche bzw. ohne Zukauf.",
     "Verbindungselemente als Vorschlag, Gewicht/Schwerpunkt und Varianten je Satz"],
    ["0.9.335", "<b>Maschine je Position</b> in der <b>Nachkalkulation</b> ([[maschine_position]]): Die Laufzeit je "
     "Teil zählt für die Schneiddaten der Maschine der Position, das Ergebnis nennt die Soll-Laserzeit je Maschine, "
     "und <b>Kalibrieren</b> schlägt die Schneiddaten der richtigen Maschine vor.",
     "Maschine je Position in Nachkalkulation und Kalibrierung"],
    ["0.9.334", "<b>Maschine je Position</b> weiter ([[maschine_position]]): Auslastung und Liefertermin-Vorschlag "
     "rechnen je eingesetzter Maschine, die Schnittstelle zur Rohrlaser Auslastung schickt je abweichender Maschine "
     "einen Teilauftrag „Nummer @ Maschine“, das Fertigungslos lässt Positionen einer anderen Maschine im Auftrag, und "
     "die Werkstattpapiere nennen die Maschine an Material und Stangen.",
     "Maschine je Position in Auslastung, Schnittstelle, Fertigungslos und Werkstattpapieren"],
    ["0.9.333", "<b>Dashboard und Auswertung der Aufträge</b> (Auftragsworkflow, Paket 7): Auf der Startseite eine "
                "zweite Kachelzeile mit offenen, verzögerten, fertigen und diese Woche fälligen Aufträgen (Klick filtert "
                "die Seite Aufträge). Neue Seite <b>Auswertung</b> mit Durchlaufzeit, Termintreue, Ausschussquote, "
                "Produktivität (Soll ÷ Ist), verspäteten Aufträgen, Zeit je Arbeitsgang und Kosten Ist gegen "
                "Kalkulation je Auftrag.",
     "Startseite: Kacheln der Aufträge; Seite Auswertung (Durchlaufzeit, Termintreue, Ausschuss, Produktivität, "
     "Kosten)"],
    ["0.9.332", "<b>Roadmap Phase 2, Paket 2e</b>: <b>Angebot auf Englisch</b> (Haken im Angebotskopf, Kundenvorgabe, "
     "englische Bedingungen und eigene Wörter, [[englisch]]). <b>Normteilbibliothek</b>: Norm, Größe, Länge, "
     "Festigkeit und Oberfläche je Normteil, DIN = ISO gleichwertig, STEP-Import und Preislisten finden das Teil "
     "auch unter anderer Schreibweise ([[normteilbibliothek]]). <b>Preise anfragen …</b> je Lieferant für alle "
     "Normteile ohne Preis ([[normteile_ohne_preis]]). Die <b>Rollen</b> der Benutzerverwaltung sperren "
     "zusätzlich Einstellungsseiten: ohne Recht auf Angebote die Verkaufsvorgaben, ohne AV/Produktion die Fertigungsdaten ([[benutzer_rollen]]). Alles aus, bis es eingestellt ist.",
     "Englisches Angebot, Normteilbibliothek, Sammel-Preisanfrage, Rollen sperren Einstellungsseiten."],
    ["0.9.331", "<b>Benutzer, Rollen und Rechte</b> (Auftragsworkflow, Paket 6): Unter <i>Arbeitsplätze und Rechte</i> "
                "legt der Hauptadmin Benutzer mit Rollen (Administrator, Kalkulation, Arbeitsvorbereitung, "
                "Produktionsleitung, Mitarbeiter Produktion, Qualitätssicherung, Versand) und Passwort oder Werkstatt-PIN "
                "an. Eine Rechtetabelle legt fest, wer welchen Bereich sehen oder bearbeiten darf. <i>Datei → Benutzer "
                "anmelden …</i> wechselt den Benutzer, auf Wunsch fragt das Programm beim Start. Ohne Rollen bleibt alles "
                "wie bisher.",
     "Benutzer mit Rollen, Passwort oder PIN, Rechtetabelle und Anmeldung (ohne Rollen alles wie bisher)"],
    ["0.9.330", "<b>Maschine je Position</b>: Die neue Spalte <b>Maschine abweichend</b> lässt einzelne Positionen auf "
     "einer anderen Maschine laufen als der Rest des Angebots. Sie bekommen eigene Stangen im Schnittplan, die "
     "Schneiddaten und Stundensätze ihrer Maschine, und Rüsten Maschine fällt je Maschine einmal an. Das Angebots-PDF "
     "nennt die Maschine nicht ([[maschine_position]]).",
     "Maschine je Position (Spalte Maschine abweichend)"],
    ["0.9.329", "<b>Roadmap Phase 2, Paket 2d Angebot</b>: <b>Zielpreis …</b> nennt zusätzlich die Hebel (Gewinn, "
     "Eilzuschlag, Fremdleistungen, doppelte Menge) mit Wirkung ([[zielpreis]]). Angebots-Check: <b>Preisband "
     "ähnlicher Teile</b> aus beauftragten und abgelehnten Angeboten, <b>Rabattstaffel</b> je Kunde nach Jahresumsatz "
     "([[kundenvorgaben]]), Lieferzeit der Zukaufteile. <b>Drei Liefertermine mit Preis</b> (Express, Standard, "
     "flexibel) im Check und im Angebots-PDF, <b>Arbeitsplan je Position</b> mit Liegezeit im Werkstattpapier "
     "([[termine_wahl]]). Alles aus, bis es eingestellt ist.",
     "Zielpreis-Hebel, Preisband, Rabattstaffel, drei Liefertermine, Zukauf-Lieferzeit, Arbeitsplan."],
    ["0.9.328", "<b>Aufträge: Qualität und Auslieferung</b> (Auftragsworkflow, Paket 5): Neue Reiter <i>Qualität</i> "
                "(Prüfung je Position mit geprüfter Menge, Gut, Ausschuss, Nacharbeit, Prüfer, Fotos, Sonderfreigabe, "
                "Messprotokoll, Storno; <i>Fertig melden</i>) und <i>Auslieferung</i> (Teillieferungen per Versand, "
                "Abholung oder eigener Lieferung mit Lieferschein, Dokumente, <i>Auftrag abschließen</i> mit Ist-Werten "
                "für die Nachkalkulation). Der Auftragsstatus läuft jetzt selbst weiter: Qualitätskontrolle → Teilweise "
                "fertiggestellt → Fertiggestellt → Ausgeliefert.",
     "Aufträge: Reiter Qualität (Prüfung, Sonderfreigabe, Fertig melden) und Auslieferung (Teillieferungen, "
     "Lieferschein, Abschluss); Status läuft selbst weiter"],
    ["0.9.327", "<b>Anfragen weiter ausgebaut</b> ([[anfragen_seite]]): Die Seite Anfragen zeigt die <b>Ampel</b> mit der "
                "Antwortfrist in Arbeitstagen wie die Startseite und die <b>Vormessung</b> (Teile, Profile, "
                "Richtpreis), auch für Anfragen aus Outlook. Neue Anfragen gehen gleich an den <b>Zuständigen des "
                "Kunden</b> (Kundenstamm). <b>Keine Anfrage …</b> sortiert Werbung oder Rechnungen mit Grund aus, "
                "ohne zu löschen. <b>Angebot per E-Mail</b> antwortet auf die Anfrage-Mail und legt die Anfrage nach "
                "Erledigt. Neues Fenster <b>Auswertung</b>: je Woche, Zeit bis zum Angebot, je Mitarbeiter, "
                "Trefferquote.",
     "Anfragen: Ampel, Vormessung, Zuständig je Kunde, Keine Anfrage, Erledigt nach Angebots-Mail, Auswertung"],
    ["0.9.326", "<b>Roadmap Phase 2, Paket 2c Kalkulation</b>: Zusatzarbeiten mit <b>Werkzeugkosten</b>, "
     "<b>Lernkurve</b> nach Stückzahl, <b>Preisstaffel</b> nach der Menge im Angebot, <b>Fracht und Lieferzeit</b> "
     "der Fremdleistung, <b>Sperrgut-Zuschlag</b> sowie Folge-Vorschlägen und Hinweisen zu Paaren "
     "([[zusatz_mehr]]). Maschinen: <b>Handling-Zuschlag</b> für lange oder schwere Teile. <b>Ausschuss nach Regel</b> "
     "(Werkstoff/Wand), <b>Programmierzeit je schrägem Ende</b>, <b>Bündeln/Umreifen</b> je Packmittel. Angebots-Check: "
     "<b>Sägen statt Lasern</b> als Hinweis ([[angebots_check]]). <b>Bohrungen prüfen</b> zeigt den Preis je "
     "Ausführung. Alles leer ausgeliefert = wie bisher; der Eilzuschlag steht jetzt unter Neue Angebote.",
     "Lernkurve, Staffel, Fracht, Sperrgut, Folge-Regeln, Handling, Ausschuss-Regel, Säge-Vergleich, Bündeln."],
    ["0.9.325", "<b>Ähnliche Teile, Spiegelteile, Schweißfase, Passung und Flächen markieren</b>: Rechtsklick → "
     "<b>Ähnliche Teile und Revisionen …</b> zeigt ähnliche Teile aus früheren Angeboten mit der Preiswirkung jeder "
     "Änderung ([[aehnliche_teile]]). Linke und rechte Teile teilen ein Programm, die Programmierzeit zählt einmal "
     "([[spiegelteile]]). Eine Fase im STEP schlägt <b>Schweißfase je m</b> vor, eine Passung wie „Ø10 H7“ in der "
     "Zeichnung <b>Reiben</b> je Bohrung ([[fase_passung]]). Gewählte Flächen im 3D lassen sich als Sichtfläche, "
     "Abkleben oder Schweißfläche markieren, mit dem Flächeninhalt als Menge ([[flaechen_markieren]])." "<br>" "<b>Kalibrieren aus der Nachkalkulation, Kundenwert, Materialbedarf, stabiler Schnittplan</b>: "
     "Schneiddaten → <b>Kalibrieren …</b> schlägt je Wandstufe und Wandbereich einen Faktor aus den Ist-Zeiten vor, "
     "übernommen nur per Knopf ([[kalibrierung]]); die Kachel Laserzeit zeigt die Bandbreite „erfahrungsgemäß a–b“. "
     "Verbrauchte Stangen aus der Rückmeldung gehen in die Nachkalkulation ([[stangen_rueckmeldung]]). Kunden → "
     "<b>Kundenwert …</b> zeigt Umsatz und DB je Kunde und Jahr ([[kundenwert]]), Fertigung → <b>Materialbedarf …</b> "
     "die Stangen je Woche ([[materialbedarf]]). Das Fertigungslos schlägt eine rüstgünstige Reihenfolge vor "
     "([[fertigungslos]]), und bei kleiner Mengenänderung bleibt der Schnittplan möglichst gleich ([[plan_stabil]]).",
     "Ähnliche Teile und Revisionen, Spiegelteile, Schweißfase je m, Passung → Reiben, Flächen markieren; " "Kalibrieren, Bandbreite Laserzeit, Ist-Stangen, Kundenwert, Materialbedarf je Woche, Rüstreihenfolge, "
     "stabiler Schnittplan"],
    ["0.9.324", "<b>Kosten im 3D, Zusatzarbeit per Rechtsklick, Spalte Sicherheit</b>: Der Knopf <b>Einfärben</b> im "
     "Rohr- und Blech-Editor färbt jedes Merkmal nach seinem Kostenanteil (rot ab 50 %, orange, gelb, grün unter 10 %), "
     "<b>Kosten</b> in Satz in 3D und Schweißbaugruppe jedes Teil ([[kostenfarben]]). Rechtsklick auf eine Bohrung oder "
     "ein Teil im 3D legt eine <b>Zusatzarbeit</b> aus den Stammdaten an, mit OK in der Position ([[zusatz_3d]]). Die "
     "Positionsliste hat die Spalte <b>Sicherheit</b> (z. B. „unsicher 30 %“ mit allen Bausteinen im Tooltip), der "
     "Merkmalsbaum die Sicherheit je Merkmal ([[herkunft_sicherheit]]).",
     "Kostenfarben im 3D, Zusatzarbeit per Rechtsklick im 3D, Spalte Sicherheit"],
    ["0.9.323", "<b>Aufträge</b> (Auftragsworkflow, Paket 1): Ein beauftragtes Angebot wird mit <i>Vorgang → In "
     "Auftrag übernehmen …</i> (gleich nach <i>Beauftragt</i>) zum Auftrag mit eigener Nummer <b>AU-2026-00001</b>. "
     "Vorher zeigt eine Zusammenfassung Positionen, Zeiten, Kosten, Preise, Zeichnungen und CAD-Dateien. Der Auftrag "
     "friert den Stand ein, mehrere Angebote gehen in einen Auftrag, ein Doppelklick legt keinen zweiten an. Die neue "
     "Seite <b>Aufträge</b> zeigt alle Aufträge mit Status, Termin, Wert und Suche, Filter je Status mit Anzahl, "
     "nach Liefertermin und Mitarbeiter; Positionen lassen sich im Auftrag ergänzen. Im Reiter <b>Arbeitsvorbereitung</b> "
     "stehen je Position die Arbeitsgänge, vorbelegt aus der Kalkulation (an-/abwählen, sortieren, ergänzen, "
     "Mitarbeiter, Maschine, Termine), und eine Prüfliste mit Ampel; <i>Produktionsbereit</i> geht nur bei Grün "
     "oder als Sonderfreigabe mit Grund. Neue Seite <b>Produktion</b> ([[produktion]]): Arbeitsgänge beginnen, "
     "unterbrechen, Teilmengen, Ausschuss und Probleme melden, abschließen; Status, Istzeit und Fortschritt "
     "rechnet das Programm aus den Mengen (Reiter <b>Fortschritt</b> am Auftrag). Änderungen stehen mit "
     "Benutzer, vorher und neu in der <b>Historie</b>. Wird das Angebot später geändert, zeigt der Auftrag das an und "
     "übernimmt es nur per Knopf. Bestehende beauftragte Angebote werden einmal als Aufträge übernommen "
     "([[auftraege]]).",
     "Aufträge: Angebot übernehmen mit Zusammenfassung, Nummer AU, Seite Aufträge mit Historie."],
    ["0.9.322", "<b>Schweißbaugruppe Teil 2</b>: Rechts im Fenster stehen Preis, Zeit, <b>Sicherheit</b> (± %), "
     "<i>Preis je BG von Hand</i> und der Kostenbalken jetzt fest oben; <i>Kalkulation: Zeit</i>, <i>Kosten</i> und "
     "<i>Einzelwerte</i> sind zuklappbar (wird gemerkt), die Tabellen brauchen keinen waagerechten Rollbalken mehr. "
     "Neue Regeln der Vorkalkulation: <b>Vorwärmen</b> dicker Stahlnähte, <b>Prüfumfang</b> nach Qualität (als "
     "Zeit oder Fremdleistung) und der Vergleich, ab welcher Stückzahl sich eine <b>Vorrichtung</b> rechnet. Fehlen "
     "neue Regeln in den Stammdaten, meldet die Startseite <i>Neue Schweiß-Richtwerte verfügbar</i> (Doppelklick "
     "lädt sie, vorhandene Werte bleiben). Schweißbaugruppen mit offenen Vorschlägen stehen im Angebots-Check; der "
     "Rechtsklick <b>Alle Schweißbaugruppen nachrechnen</b> aktualisiert alle auf einmal ([[schweissbaugruppe]]).",
     "Schweißbaugruppe: Ergebnis übersichtlicher, Sicherheit des Preises, Vorwärmen, Prüfumfang, neue Richtwerte melden"],
    ["0.9.321", "<b>Datenbank: Sonderbefehle von SQLite ersetzt</b>: Fragen nach dem Aufbau der Datenbank und das "
     "Überschreiben von Einstellungen laufen jetzt über Befehle, die SQLite und PostgreSQL gleich verstehen (Plan "
     "Datenbank-Modernisierung, Schritt 3b). Für Sie ändert sich nichts ([[mehrere_arbeitsplaetze]]).",
     "Datenbank: Sonderbefehle von SQLite ersetzt (ohne sichtbare Änderung)"],
    ["0.9.320", "<b>Oberfläche nachgebessert</b> (Prüfrundgang): Auf großen Bildschirmen steht die linke Spalte "
     "(Angebotskopf, Kalkulation, Fracht) nur beim Reiter Positionen voll; bei Kalkulation, Schnittplan, Staffeln, "
     "Nachkalkulation und STEP-Protokoll bleibt ein schmaler Streifen, ein Klick klappt sie auf, die Tabellen haben "
     "so die ganze Breite. Die Kurzfassung von Kalkulation und Fracht steht dort unter dem Titel statt abgeschnitten "
     "daneben. Der Detailbereich zeigt nach dem Öffnen die erste Position (auf hohen Bildschirmen, [[angebot]]). Im Schnittplan ist die "
     "3D-Vorschau ohne gewählte Position nur eine Kopfzeile, auf der Startseite bekommt die Kundenspalte die Breite, "
     "in Fertigung und Lager kleben die Spaltenköpfe leerer Tabellen nicht mehr zusammen. Rechnung und Daten "
     "bleiben unverändert.",
     "Linke Spalte bei breiten Reitern schmal, Kurztexte unter dem Titel, erste Position im Detailbereich."],
    ["0.9.319", "<b>Roadmap Phase 2, Paket 2b Material</b>: <b>Preisverlauf …</b> zeigt jeden Stand der "
     "Materialpreise mit Datum, Kurve und Durchschnitt über 3/6/12 Monate; neue Tabelle <b>Materialindex</b> "
     "(Legierungszuschlag je Monat auf den Tonnenpreis) ([[lieferlaengen]]). <b>EK-Verlauf …</b> unter "
     "Preisänderungen, Hinweis bei EK-Preissprung ([[zukauf_preise]]). <b>Mindestabnahme</b> des Lieferanten in "
     "Preise und Lieferlängen: Hinweis im Angebots-Check, wahlweise in den Preis. Oberflächen mit <b>Vormaterial "
     "schon veredelt</b>: Vergleich gegen Veredeln nach dem Laser ([[werkstoffe]]). Maschinen: Mehrzeit für "
     "<b>schwere Stangen</b>. Angebots-Check: Gewicht aus STEP-Volumen gegen Profil × Länge ([[angebots_check]]). "
     "Neue Einstellungen stehen auf aus, leere Felder ändern nichts.",
     "Preisverlauf, Materialindex, EK-Verlauf, Mindestabnahme, Vormaterial verzinkt, schwere Stangen, STEP-Gewicht."],
    ["0.9.318", "<b>Anfrage-Mail: Übernahme nur mit Häkchen</b>: Im Prüfdialog hat jeder aus der Mail vorbelegte Wert "
     "(Anfrage-Nr., Wunschtermin, Werkstoff) ein Häkchen mit der Fundstelle im Tooltip. <i>sicher</i> ist angehakt, "
     "<i>prüfen</i> nicht; ohne Häkchen gilt der Wert ohne Mail ([[anfrage_mail]]).",
     "Anfrage-Mail: Werte nur mit Häkchen übernehmen"],
    ["0.9.317", "<b>Materialanfragen über Outlook</b>: Die Materialanfrage nimmt jetzt auch Blech-, Zukauf- und "
     "Dreh-/Frästeile mit Artikelnummer und Zeichnung auf und nennt unter jeder Rohrzeile die Artikelnummern. "
     "Mehrere Lieferanten lassen sich auf einmal anfragen (je Lieferant eine eigene E-Mail); passende stehen oben "
     "(Lieferant des Materials, dann nach <b>Materialgruppe</b>). Neu sind Liefertermin, Angebotsgültigkeit, "
     "zusätzliche Informationen und eine interne Bemerkung, die Materialliste als PDF und Zeichnungen aus dem Ordner "
     "des Angebots als Anhang. Eigene <b>E-Mail-Vorlagen</b> mit Anrede, Text, Gruß und Signatur stehen unter "
     "Einstellungen → E-Mail-Vorlagen; Lieferanten bekommen Materialgruppen, Anrede und Standardvorlage. Der neue Reiter "
     "<b>Materialanfragen</b> zeigt alle Anfragen mit Kennung, Status (Entwurf, Versendet, Angebot erhalten, "
     "Abgeschlossen), Datum, Uhrzeit und wer; „Gesendete in Outlook prüfen“ erkennt versendete Anfragen, eine "
     "eingelesene Antwort setzt „Angebot erhalten“, die Bestellung schließt ab. Erinnerung mit einem Klick, Rückfrage vor "
     "doppeltem Versand. Der <b>interne Einkauf</b> (Einstellungen → Materialanfrage) steht als Empfänger zur Wahl und "
     "verteilt die Anfragen weiter (Rohr und Blech auf Wunsch an zwei Adressen). <b>Blechteile</b> bekommen Zeichnung, Abwicklung (DXF) und STEP als Anhang "
     "(vorhandene Dateien des Kunden oder vom Programm erzeugt). Gesendet wird weiter nur in Outlook "
     "([[materialanfrage]]).",
     "Materialanfragen: Blech/Zukauf, mehrere Lieferanten, Vorlagen, PDF, Zeichnungen, Verlauf mit Status."],
    ["0.9.316", "<b>Anfragen sicherer und vollständiger</b> ([[anfragen_seite]]): Jeder neue Anhang wird im "
                "Hintergrund mit dem Windows-Virenschutz geprüft; ein Fund wird gesperrt (nichts gelöscht), rot "
                "markiert und gemeldet, Kalkulieren ist dann gesperrt. <b>Antworten des Kunden</b> (AW:/RE: mit "
                "gleichem Betreff von derselben Firma oder dieselbe Outlook-Unterhaltung) kommen in die vorhandene "
                "Anfrage statt als neue, mit Meldung an alle. Anfragen, die länger als 24 Stunden neu sind, stehen "
                "rot in der Liste und auf der Startseite; einmal am Tag ab 7 Uhr kommt eine Erinnerung.",
     "Anfragen: Virenprüfung der Anhänge, Kundenantworten zur Anfrage, Erinnerung nach 24 Stunden"],
    ["0.9.315", "<b>Datenbank über die neue Zugriffsschicht</b>: alle Lese- und Schreibzugriffe des Programms laufen jetzt "
     "über die gemeinsame Schicht für SQLite und PostgreSQL (Plan Datenbank-Modernisierung, Schritt 3a). Für Sie "
     "ändert sich nichts: gleiche Datendatei, gleiche Bedienung, gleiche Geschwindigkeit "
     "([[mehrere_arbeitsplaetze]]).",
     "Datenbank über die neue Zugriffsschicht (ohne sichtbare Änderung)"],
    ["0.9.314", "<b>Roadmap Phase 2, Paket 2a</b>: Haken <b>Vorbehalt bei Teilbestellung</b> im Angebotskopf; mit "
     "<i>Teilbestell-Risiko im Angebots-Check ab [%]</i> rechnet der Check jede Position allein und nennt, was allein "
     "bestellt teurer wäre ([[angebotskopf]]). Haken <b>Preis lose Einzelteile nennen</b>: bei Schweißbaugruppen "
     "steht im Angebot zusätzlich der Preis ungeschweißt. Knopf <b>Sinnvolle Stufen …</b> im Reiter Staffeln "
     "schlägt Mengen vor, an denen der Preis spürbar sinkt oder die Stangen voll werden; angelegt wird nur, was "
     "angehakt ist ([[staffeln]]). Bei Wiederholteilen zerlegt <b>Preis erklären …</b> den Unterschied zu damals in "
     "Ursachen, mit Satz für den Kunden ([[wiederholteile]]). Arbeitsgang-Regeln mit <b>Bohrung Ø von/bis</b> und "
     "<b>Wand von/bis</b>, dazu die Übersicht <b>Alle Merkmal-Regeln …</b> ([[abrechnungsregeln]]). Neue "
     "Einstellungen stehen auf aus.",
     "Teilbestell-Risiko, Preis lose Einzelteile, Sinnvolle Stufen, Preis erklären, Merkmal-Regeln mit Bohrungs-Ø."],
    ["0.9.313", "<b>Anfragen direkt aus Outlook</b> ([[anfragen_outlook]]): <b>Outlook …</b> auf der Seite Anfragen "
                "holt die Mails aus dem Outlook-Ordner <i>Anfragen</i> des klassischen Outlook an diesem Rechner, "
                "jede Minute im Hintergrund, ohne Azure und ohne Admin. Jede Mail wird mit allen Anhängen eine "
                "Anfrage und wandert nach <i>Anfragen\\Neu</i>; Übernehmen, Erledigen und Zurückgeben verschieben "
                "die Mail nach <i>In Bearbeitung</i>, <i>Erledigt</i> bzw. <i>Neu</i>, Verschieben in Outlook ändert "
                "die Anfrage. Nur ein Rechner ruft ab, dieselbe Mail ergibt nie zwei Anfragen, neue Anfragen melden "
                "sich unten rechts in Windows. Gesendet oder gelöscht wird nichts.",
     "Anfragen direkt aus dem klassischen Outlook, Ordner in beide Richtungen"],
    ["0.9.312", "<b>Neue Oberfläche, Teil 3</b>: In der Positionsliste zeigt die neue Spalte <b>Arbeitsgänge</b> "
     "Kürzel wie P (Programmierung), L (Laser), G (Gewinde), E (Entgraten); grau sind Vorschläge, orange Punkte zum "
     "Prüfen, Doppelklick öffnet die Zusatzarbeiten. Darunter steht für die gewählte Position ein <b>Detailbereich</b> "
     "mit Arbeitsgängen, Material und Preis je Teil (<i>Ansicht → Detailbereich unter den Positionen</i> blendet ihn "
     "aus). Die Übersicht hat Kacheln für <b>Laserzeit</b>, <b>Arbeitszeit</b> und <b>Deckungsbeitrag</b> "
     "([[angebot]]). Rechnung und Daten bleiben unverändert.",
     "Spalte Arbeitsgänge, Detailbereich je Position, Kacheln Laserzeit/Arbeitszeit/Deckungsbeitrag."],
    ["0.9.311", "<b>Anfragen verwalten</b> ([[anfragen_seite]]): neue Seite <b>Anfragen</b> mit den Ordnern Neu, In "
                "Bearbeitung, Erledigt und Meine, Zählerleiste, Suche und Filter. Jede Anfrage aus dem "
                "Anfrage-Ordner bekommt eine Akte (A-2026-00042) mit Kopie von Mail und Anhängen und einem "
                "vollständigen Verlauf. <b>Übernehmen</b> mit einem Klick (bei zwei gleichzeitig gewinnt genau "
                "einer), <b>Zuweisen</b>, Bearbeiter ändern, Priorität, interne Notizen, Bearbeitungsstand, "
                "<b>Kalkulieren</b> direkt aus der Anfrage (Angebot und Anfrage verknüpft), <b>Als erledigt "
                "markieren</b>, Wieder öffnen; erledigte Anfragen bleiben, Löschen gibt es nicht. Übersicht je "
                "Mitarbeiter mit Bearbeitungsdauer. Vorbereitung für die Outlook-Anbindung.",
     "Seite Anfragen: Neu, In Bearbeitung, Erledigt mit Verlauf, Übernehmen und Kalkulieren"],
    ["0.9.310", "Intern: Die Hauptadmin-Anmeldung zieht im Programm Rohrlaser Auslastung keine Teile der "
                "Kalkulation mehr mit (Auslastung 2.9.2 lässt sich wieder bauen). Bedienung unverändert.",
     "Intern: Rohrlaser Auslastung 2.9.2 mit Hauptadmin-Anmeldung wieder baubar."],
    ["0.9.309", "<b>Neue Oberfläche, Teil 2</b>: Auf großen Bildschirmen (ab Full HD) ist die Angebotsseite "
     "<b>dreispaltig</b>: links Angebotskopf, Kalkulation und Fracht untereinander, in der Mitte die Positionen über "
     "die ganze Höhe, rechts die Übersicht. <i>Ansicht → Angebotsseite</i> stellt automatisch, drei oder zwei "
     "Spalten ein ([[fenster]]). Über der Positionsliste steht die Zahl der <b>offenen Punkte</b>; <b>F7</b> "
     "springt zur nächsten Position mit FEHLER, WARNUNG oder HINWEIS, Umschalt+F7 zur vorherigen "
     "([[rueckgaengig]]). Die <b>Startseite</b> zeigt oben Kennzahl-Kacheln für alle: Entwürfe, verschickte "
     "Angebote, Aufträge und Trefferquote der letzten 90 Tage, fällige Wiedervorlagen ([[start]]). Lange Karten der "
     "<b>Einstellungen</b> (z. B. Funktionen) stehen auf breiten Seiten in zwei Spalten, die Seite rollt weniger "
     "([[einstellungen]]). Rechnung und Daten "
     "bleiben unverändert.",
     "Angebotsseite dreispaltig auf großen Bildschirmen; F7 springt zum nächsten offenen Punkt; Kennzahl-Kacheln auf der Startseite."],
    ["0.9.308", "<b>Roadmap Phase 1 fertig</b>: <b>Gewinn auf Material</b> je Kunde (Kundenvorgaben) und je Angebot "
                "(„wie Gewinn“ oder eigener Satz, [[angebotskopf]]). <b>Werkszeugnis 3.1 verlangt</b> als Haken im "
                "Angebotskopf und als Kundenvorgabe, mit Kosten je Abmessung aus den Einstellungen. <b>Rüsten und "
                "Programmierung als eigene Zeile</b> „einmalig je Auftrag“ statt in den Stückpreisen. "
                "<b>Artikelnummer gravieren</b> als Kundenvorgabe: nach dem STEP-Import automatisch, übrige Teile "
                "meldet der Angebots-Check mit Erledigen ([[positionsgravur]]). <b>Hauptbauteil</b> der "
                "Schweißbaugruppe: steht in Stückliste und Angebot zuerst.",
     "Gewinn auf Material je Kunde, Werkszeugnis 3.1 mit Kosten, Rüsten/Programmierung als eigene Zeile, Gravur als "
     "Kundenvorgabe, Hauptbauteil"],
    ["0.9.307", "<b>Knickrahmen nach ArTube</b>: Schließung am Scheitel <i>abgeschrägt</i> (Grat), <i>Radius "
     "symmetrisch</i> und <i>asymmetrisch</i> (Außenradius, Korrektur) und <b>Verankerung</b> mit Nase und "
     "Aussparung, im Knickrahmen-Fenster, beim Erstellen aus der STEP und je V-Ausschnitt ([[knickrahmen]]). "
     "<b>Lochfeld</b> als <b>Lochkreis</b> oder als <b>Spirale</b> um ein Rundrohr. <b>Maßbezug und Genauigkeit</b> "
     "je Kontur stehen im Prüfplan und in Massbezuege.csv des CAM-Pakets ([[pruefplan]], [[cam_paket]]).",
     "Knickrahmen: Schließungen und Verankerung; Lochkreis und Spirale; Maßbezug und Genauigkeit je Kontur"],
    ["0.9.306", "<b>Palettenschein für den Kunden</b> ([[palettenschein]]): im Fenster Palettenbegleitschein und im "
     "Reiter Versand der Knopf <i>Für den Kunden</i>. Je Palette ein Blatt mit Absender, Empfänger, Ihrer Bestellung, "
     "unserem Auftrag, Lieferdatum, Palette x / n, Inhalt (Pos., Artikelnummer, Bezeichnung, Stück), Stück und "
     "Bruttogewicht; ohne Arbeitsschritte, Auftragsstatus, Hinweis und Bearbeiter. Der Schein für die Halle bleibt "
     "unverändert.",
     "Palettenschein für den Kunden (ohne interne Felder)"],
    ["0.9.305", "<b>Grundlage für die neue Datenbank</b>: eine zentrale Zugriffsschicht, die SQLite und PostgreSQL "
     "gleich bedient, und ein eingebetteter Datenbankserver für den Einzelplatz (Plan Datenbank-Modernisierung, "
     "Schritt 3a). Noch ohne sichtbare Änderung: das Programm arbeitet weiter mit der eigenen Datendatei "
     "([[mehrere_arbeitsplaetze]]).",
     "Grundlage neue Datenbank (noch ohne sichtbare Änderung)"],
    ["0.9.304", "<b>Zukaufartikel direkt in der Position</b>: im Fenster Zukaufteile Bezeichnung, Menge und EK "
     "eintippen, ohne den Artikel vorher im Artikelstamm anzulegen; der Artikel gehört zur Position und wird mit dem "
     "Angebot gespeichert. Jede Zeile ist direkt änderbar (Bezeichnung, Menge, Artikelnr., EK, Aufschlag %, VK je "
     "Einheit rechnet den Aufschlag zurück), Details mit Hersteller, Lieferant, Bezugskosten, Beschreibung und "
     "Bemerkung, Duplizieren, Entfernen und optional <i>Im Artikelstamm merken</i>. Änderungen an Stammartikeln in "
     "der Position gelten nur dort. Ab zwei Zukaufartikeln zeigt die Positionsliste eine aufklappbare Summenzeile, "
     "das Kalkulations-PDF Positionen, Hersteller und <i>ohne Stamm</i>. Die Schnellanlage <i>Neuer "
     "Zukaufartikel …</i> speichert nur noch mit Häkchen im Artikelstamm. Gespeicherte Angebote rechnen unverändert "
     "([[zukauf_angebot]]).",
     "Zukaufartikel direkt in der Position erfassen, ohne Artikelstamm."],
    ["0.9.303", "<b>Hauptadmin-Lizenz ohne Rechner-ID</b> ([[hauptadmin]]): eigene Lizenzart für Patrick, gilt auf "
                "beliebig vielen eigenen Rechnern, unbefristet bis zum Sperren. Beim Start erscheint dann ein "
                "<b>Anmeldefenster</b>; ohne Passwort (oder Notfallcode) öffnet das Programm nicht. Nach 5 "
                "Fehlversuchen Wartezeit (1 Minute, verdoppelt bis 60 Minuten). Passwort ändern im neuen Menü "
                "<b>Hauptadmin</b>, dort auch Datei für weitere Rechner, Rechte, Funktionen, Einstellungen sichern/"
                "wiederherstellen/zurücksetzen und Diagnose. Das Passwort steht nirgends, auch nicht als Hash "
                "(verschlüsselter Admin-Schlüssel, scrypt + AES-GCM, signiert). Kundenlizenzen und Werkstatt-Rechner "
                "unverändert, ohne Anmeldung. Gilt auch in der Rohrlaser Auslastung.",
     "Hauptadmin-Lizenz ohne Rechner-ID mit Anmeldung beim Start, Menü Hauptadmin"],
    ["0.9.302", "<b>Schweißbaugruppe flexibel kalkulieren</b> ([[bg_kalkulation]]): <b>Stückzeit</b> und <b>Rüstzeit</b> "
     "getrennt, beide von Hand übersteuerbar (auch je Bereich Vorbereitung, Heften, Schweißen, Nachbearbeitung, "
     "Weitere), daneben immer automatisch und Abweichung, ↺ zurück; <b>Komplexitätsfaktor</b> mit Gründen; "
     "<b>Schnellkalkulation</b> mit Material und Zukauf pauschal; aufklappbare <b>Kosten je Baugruppe</b> mit "
     "Material, Teilen, Zukauf, Bereichen, Zuschlägen, Verkaufspreis, Deckungsbeitrag und Marge; <b>Preis je BG von "
     "Hand</b> mit Warnung unter Selbstkosten; Gewinn und Zuschlag Fremdleistung im Fenster; <b>Ablauf einsetzen</b> "
     "aus Vorlagen; letzte <b>Ist-Zeit</b> aus der Nachkalkulation im Fenster; Lernvorschlag Schweißbaugruppe gesamt "
     "(nur Vorschlag); Kosten je Satz im Fenster Satz in 3D. Ohne Eingabe rechnet alles wie bisher.",
     "Schweißbaugruppe: Zeit von Hand, Rüst-/Stückzeit, Kostenübersicht mit Marge, Preis von Hand, Ablauf-Vorlagen"],
    ["0.9.301", "<b>Neue Oberfläche, Teil 1</b> (UI-Modernisierung): Die Hauptreiter sind einer <b>Seitenleiste "
     "links</b> gewichen, mit Symbolen und nach Arbeitsbereichen gegliedert (Arbeiten, Auftrag, Pflege, "
     "Einstellungen unten). Ab 1600 Pixel Fensterbreite mit Text, sonst nur Symbole; <i>Ansicht → Seitenleiste</i> "
     "legt die Breite fest. Geöffnete Angebote und die Suche stehen jetzt in der <b>Menüzeile</b>, so beginnt die "
     "Arbeitsfläche zwei Zeilen höher. Reiter im ganzen Programm flacher mit Unterstrich. Knopf und Reiter "
     "<b>Zukaufteile</b> im Angebot erscheinen nur noch, wenn das Angebot Zukaufteile enthält ([[fenster]]).",
     "Seitenleiste links statt Hauptreiter, offene Angebote in der Menüzeile, Zukaufteile nur bei Bedarf."],
    ["0.9.300", "<b>Kalkulation nachvollziehbar</b>: Je Position eine <b>Bearbeitungsliste</b> mit Zeit und Kosten je Bearbeitung, das <b>Zeitbild</b> in 7 Zeitarten, ein <b>Schachtelvergleich</b> in einer Tabelle, <b>Qualitätskosten aus dem Prüfplan</b> und bei Zusatzarbeiten <b>Rüstzeit je Los</b> sowie Personal/Maschine. Neuer Unterreiter <b>Kalkulation → Optimierung</b> (Variante gegen Original, Übernehmen nur als neue Fassung) mit <b>Empfindlichkeit ±10 %</b> für Vorschub, Materialpreis, Stundensatz, Rüstzeit und Zusatzarbeiten. "
     "<b>Herkunft und Sicherheit</b> je Preisbaustein (STEP, Stammdaten, Richtwert, gelernt, Hand, geschätzt) mit Kennzahl „Unsicher“ und Hinweis im Angebots-Check ab 5 % ([[herkunft_sicherheit]]); Schneiddaten mit <b>Quelle und Stand</b>. <b>Stammdaten prüfen</b> über Zeilen hinweg ([[stammdaten_pruefen]]), <b>Regelkatalog</b> der Prüfregeln mit einstellbarer Stufe ([[regelkatalog]]). "
     "<b>Rückfragen nur mit Preiswirkung</b> (Feld „Offene Frage“), Wettbewerbsvergleich als <b>Median</b>, <b>Kostentreiber</b> über alle Aufträge ([[kostentreiber]]), Anfrage-Mail mit <b>Fundstelle und Sicherheit</b> je gelesenem Wert und <b>Warum teurer?</b> für zwei Positionen ([[warum_teurer]]). Es wird nichts geschätzt, was nicht gekennzeichnet ist.",
     "Bearbeitungsliste, Zeitbild, Optimierung, Empfindlichkeit, Herkunft/Sicherheit, Stammdaten prüfen, Regelkatalog, Rückfragen mit Preiswirkung, Kostentreiber, Mail-Fundstellen, Warum teurer"],
    ["0.9.299", "<b>PDF-Ausgaben neu gestaltet</b> ([[pdf_design]]): ein Designsystem mit den Farben des Programms "
     "für alle Dokumente. Angebot, Auftragsbestätigung und <b>Lieferschein</b> sind Geschäftsbriefe (Anschrift im "
     "Fensterbereich, Firmenangaben einmal im Fuß); im Angebot steht die <b>Bezeichnung</b> der Position fett über "
     "Profil und Länge, die Staffelpreise in einer Zeile, die Summe mit Linien. <b>Vorschau</b> vor dem Speichern "
     "von Angebot und AB (abschaltbar). Prüfplan fortlaufend statt einer Seite je Teil, Nachkalkulation ohne "
     "leere Kostenarten, Werkstattpapiere „gem. Schnitt“ ohne Umbruch, kurze Tabellen und Summenzeilen werden "
     "nicht mehr getrennt. Lieferschein: <i>Ihre Bestellung</i> zeigt jetzt die Bestellnummer, <i>Ihre Anfrage</i> "
     "die Anfrage. Alle Beträge unverändert.",
     "PDF-Ausgaben neu gestaltet: Geschäftsbrief, Bezeichnung im Angebot, Vorschau, kompakter Prüfplan."],
    ["0.9.298", "<b>Übersicht vor dem Messen</b>: bei größeren STEP-Importen zeigt ein Fenster vorher Baugruppen, "
     "Bauteile, gleiche Teile, vermutete Zukaufteile, Einheit und die geschätzte Messzeit ([[step]]). "
     "<b>Gewindeeinsätze</b> (Nietmutter, Einpressmutter, Helicoil) sind eine eigene Zukauf-Kategorie. <b>An "
     "Außenwänden trennen</b>: im 3D die Außenwände eines Rohrs anklicken, ein angeschweißtes Rohr oder eine Lasche "
     "wird ein eigenes Teil. <b>Kontur aus Kanten</b>: im Rohr- und Blech-Editor gewählte Kanten werden zu einer "
     "Sonderkontur bzw. einem Polygon genau an ihrer Stelle, geprüft auf geschlossen und ohne Selbstüberschneidung; "
     "<b>Skalieren</b> streckt eine Kontur um ihre Mitte ([[kanten_kontur]]). Im 3D wählt ein <b>erneuter Klick</b> "
     "an derselben Stelle das verdeckte Element dahinter, die Tafel zeigt die Größe einer Fläche bzw. den Ø einer "
     "Zylinderfläche und passende Knöpfe ([[ansicht_3d_bedienung]]). <b>DXF-Import</b>: Bohrungen auf einem "
     "Layer GEWINDE, SENKUNG, AUFBOHREN … oder in einer eingestellten Farbe bekommen gleich die Ausführung Gewinde, "
     "Senkung bzw. Bohren ([[dxf_import]]). <b>DXF speichern</b> schreibt Kurven und dichte Punktfolgen als "
     "echte Bögen, auf 0,01 mm genau ([[blech_dxf]]). <b>STL speichern</b> im Rohr- und Blech-Editor, in der "
     "Schweißbaugruppe und im Satz in 3D schreibt das 3D-Modell als STL ([[stl_export]]). <b>Aus Scan/Bild</b> "
     "im Rohr- und Blech-Editor zeichnet Umriss und Löcher aus einem Scan, Foto oder Raster-PDF nach, mit echten "
     "Bögen und erkannten Bohrungen; Maßstab über die Breite des Teils ([[nachzeichnen]]). <b>Gegenrohr</b> mit "
     "Schweißspalt und Kontakt innen oder außen; <b>Werkzeug aus Körper</b>: ein anderes Teil derselben STEP "
     "schneidet das Rohr, die Kontur entsteht genau an der Stelle ([[werkzeug_koerper]]). <b>Rohrzug aus "
     "Punkten</b>: Neue Position aus den XYZ-Punkten der Mittellinie, gerade Rohre mit Gehrungen an den Knicken "
     "werden eine Schweißbaugruppe mit 3D ([[rohrzug]]).",
     "STEP-Import: Übersicht vor dem Messen, Gewindeeinsätze, Rohr an Außenwänden trennen; Kontur aus Kanten, "
     "Kontur skalieren, verdeckte Elemente wählen, Flächendaten; DXF: Gewinde/Senkung/Bohren aus Layer oder Farbe, "
     "Bögen statt Kurven; STL speichern; Kontur aus Scan/Bild; Gegenrohr mit Spalt und Kontakt, Werkzeug aus Körper; Rohrzug aus Punkten"],
    ["0.9.297", "<b>Roadmap Phase 1</b> (alle neuen Schalter Vorgabe aus): Angebots-Check warnt bei <b>altem Materialpreis</b> (30 Tage, Sprung zur Materialanfrage) und nennt <b>„x Stück mehr passen ohne weitere Stange“</b> mit Stückpreis; <b>Live-Stückpreis</b> im Rohr-Editor. "
     "Im Angebot wahlweise <b>Mindermengenzuschlag als eigene Zeile</b>, <b>Preisaufteilung</b> Material/Bearbeitung, <b>Gültigkeit je Werkstoff-Kategorie</b>, <b>Bearbeitung aus den Merkmalen</b> im Text und <b>Vorbehalt</b> bei ungeprüften STEP-Teilen; offene STEP-Merkmale als Fragen in der Rückfrage-Mail. "
     "<b>Kunden-Stückliste</b> als CSV/Excel einlesen, <b>Kundenpreisliste</b> und <b>Stückliste je Satz/Baugruppe</b> als CSV, <b>Maschine samt Schneiddaten als Datei</b> (Stammdaten → Maschinen → Datei). "
     "Zusatzarbeiten je m <b>Schnittlänge</b> bzw. <b>Kantenlänge außen</b> (Entgraten), neue Zusatzarbeit <b>Reiben</b>, <b>Werkstoff-Gleichnamen</b> (AISI 304 = 1.4301 = X5CrNi18-10) für Mail, Formular und STEP. "
     "STEP-Import: Muttern mit umgedrehten Flächen sind Normteile, eine Lasche an einer Mutter fällt nicht mehr als Anbauteil weg.",
     "Roadmap Phase 1: Preisalter, Mehrmenge, Live-Preis, Mindermenge/Preisaufteilung, Stücklisten, Maschinendatei, Entgraten je m, Reiben, Werkstoff-Gleichnamen"],
    ["0.9.296", "<b>Dynamik-Richtwerte</b> für T03, T11 und LT7 (Eilgang, Beschleunigung, Drehzahl) beim Update in leere Felder eingetragen: Drehen, Leerwege und Ecken rechnen damit aus der Dynamik ([[dynamik]]). "
     "<b>Ovale Profile</b> Flachoval, Halbflachoval und Elliptisch mit Gewicht, Trennschnitt und Umriss ([[ovalprofile]]). "
     "<b>Teil wenden</b>: gewendetes Duplikat einer Position, die Stückzahl wird so aufgeteilt, dass die wenigsten Stangen nötig sind; Prüfregel „Teil löst sich nicht“ ([[teil_wenden]]). "
     "<b>Gravurtext mit Platzhaltern</b> ({Angebot}, {Artikel}, {Nr} 23/1000, {Datum}, {KW} …) mit Grenzen und Gravurtexte.csv im CAM-Paket ([[gravurtext]]); <b>Schrift ausschneiden</b> als Schablonenschrift mit Stegen ([[schrift_ausschneiden]]). "
     "<b>Druckluft</b> als drittes Schneidgas (Einstellung <i>Schneiden mit Druckluft</i>, Vorgabe aus): Schneiddaten mit Druckluft gehen dann vor N₂, mit eigenen Gaskosten ([[kalkulation_genauer]]). "
     "<b>Ist-Zeiten aus CSV</b> in der Nachkalkulation: Laufzeiten der Maschine einlesen, Spalten zuordnen, Teile über Position oder Programmname finden ([[nachkalkulation]]). "
     "<b>Hinweis für den Bediener</b> je Position in Werkstattpapieren, Etikett und CAM-Paket; die CAM-Stückliste zeigt Messungen, Schnittqualität, Kante oxidfrei, Mikrostege und Teil am Stangenende ([[bediener]]). "
     "<b>Teil am Stangenende</b> (aus den Adige-Unterlagen, „Abfallvorstellung“): Kann die Maschine den "
     "Abfall vor dem letzten Teil abtrennen (neues Maschinenfeld <i>Teil am Stangenende</i>), nutzt das letzte Teil "
     "den Greiferrest bis auf den Mindestabfall, wenn sein Ende B gerade ist und im Spannbereich keine Kontur liegt. "
     "Das spart Stangen, und lange Teile bis fast zur ganzen Stangenlänge werden möglich ([[optimieren]]). "
     "<b>Fertigungslos</b>: Im Reiter Fertigung lassen sich mehrere beauftragte Aufträge gemeinsam schneiden; die "
     "Werkstattpapiere zeigen Stangen im Los gegen einzeln, die Preise bleiben ([[fertigungslos]]). Neue "
     "<b>Prüfregeln</b>: großer Ausschnitt, Rundloch im Rundrohr, Kontur auf dem Kantenradius, stark geschwächtes "
     "Teil, Kontur im Spannbereich; neue Maschinengrenzen kleinstes spannbares Profil und Stangengewicht des "
     "Laders ([[pruefregeln]]). <b>Laserzeit genauer</b> (Maschinenfelder, leer = aus): Drehzeit je Seitenwechsel, "
     "Messzyklen, Anfahrweg je Innenkontur, Abfall zerteilen, Active Tilt, langsamer auf dicker Wand mit N₂, "
     "Ausrichten asymmetrischer Profile, Laden von Hand unter dem Lademinimum, Entnahme über der Entladegrenze; "
     "neue Schnittqualität je Position (Standard, Qualität, Schnell, Kleines Rohr) ([[laserzeit_genauer]]). "
     "<b>Ganze Stange ohne Trennschnitt</b>: Teile in Lieferlänge gehen ohne Anschnitt und Trennschnitt "
     "(Maschinenfeld, [[optimieren]]). <b>Kante oxidfrei (N₂)</b> je Position, Hinweis bei O₂-Schnitt vor "
     "Pulver, Lack oder Verzinken ([[oxidfrei]]). 2D/3D-Schnitt: 3D-Parameter je Geometrie nach dem größten "
     "Winkel, Ansatz mit Beschleunigungsgrenze ab 3 mm, Eckzeit für Innenkonturen über die Kante, Hinweis bei "
     "3D-Faktor über 1. <b>Dynamik statt fester Zeiten</b>: Leerwege, Drehen und Ecken aus Eilgang, Drehzahl und "
     "Beschleunigungen der Maschine ([[dynamik]]). Neue Prüfregeln „Naht nicht suchbar“ und „Strahl trifft "
     "Gegenflansch“; 3D-Winkel über dem Schwenkwinkel wahlweise als FEHLER.",
     "Teil am Stangenende (weniger Stangen) und Fertigungslos (Aufträge gemeinsam schneiden)"],
    ["0.9.295", "<b>Ideen aus PROfirst und LogiTRACE</b>: Positionen aus PDF-Zeichnung oder Schnellpreis sind "
     "<b>nur kalkuliert</b> und gehen ohne STEP nicht ins CAM ([[nur_kalkuliert]]); <b>Wenden sperren</b> für "
     "Sichtseiten ([[wenden_sperren]]); die Optimierung nimmt auf Wunsch <b>weniger verschiedene Belegungen</b> "
     "bis z. B. 2 % Mehrverschnitt (Einstellung, Vorgabe aus) ([[belegungen]]). <b>Kundenhinweis</b> groß im Angebotskopf ([[kundenhinweis]]), <b>Ertrag nach "
     "Einkauf und nach Herstellkosten</b> ([[ertrag_einkauf]]), Zusatzarbeiten mit <b>Formel und Wertetabelle</b> "
     "([[zusatz_formel]]). Lager mit <b>Meldebestand</b> ([[meldebestand]]), <b>Stangen melden</b> mit offener Menge "
     "und Restplan ([[stangen_melden]]), <b>Teil in früheren Stangenplänen finden</b> ([[stangenplan_suche]]). "
     "Kantteile gegen <b>Gesenke und Presse</b> prüfen, K-Faktor nach Formel ([[kantbarkeit_presse]]). Dazu "
     "Teilebilder beim Auftrag ([[teilebilder]]), Schnittstelle beim Beauftragen ([[auftrag_skript]]), Füllteile als "
     "Vorschlag ([[fuellteile]]) und Abwicklung 1:1 drucken ([[abwicklung_1zu1]]). Selbst angelegte Teile haben "
     "jetzt auch ein <b>3D-Bild und die 3D-Ansicht</b>, gerechnet aus den Eingaben ([[step_3d_ansicht]]).",
     "3D auch ohne STEP, Nur kalkuliert, Wenden sperren, weniger Belegungen, Kundenhinweis, Ertrag, Formel-Zusatzarbeit, Meldebestand, "
     "Stangen melden, Gesenke, Abwicklung 1:1"],
    ["0.9.294", "<b>STEP-Import schneller und genauer</b>: Die 3D-Gegenprobe gegen die STEP läuft schon vor dem "
     "Prüfdialog. Rohre und Kantteile, die im Editor wie in der STEP liegen, sind nicht mehr gelb; Abweichungen "
     "stehen mit Millimeter-Angabe gleich im Prüfdialog. Mehrachsig gekantete Teile werden im Blech-Editor und beim "
     "STEP-Speichern richtig gefaltet. Baugruppen mit vielen angeschweißten Teilen sind etwa doppelt so schnell "
     "gemessen, das Übernehmen großer Baugruppen bleibt nicht mehr stehen ([[step]]). "
     "<b>Zukaufteile</b> (Schrauben, Muttern, Scheiben, Niete, Stifte …) bekommen Kategorie, Norm und Größe; der "
     "Knopf <b>Zukaufteile …</b> im Prüfdialog listet sie mit 3D-Ansicht, ein Klick übernimmt sie als Position "
     "([[importprofile]]). <b>Rohrimport abgesichert</b>: Abweichungen nennen die Ursache, eine Fase am Rohrende "
     "zählt nicht mehr als Abweichung, Rechtsklick <b>Wie in der STEP übernehmen</b> nimmt ein Teil ohne "
     "Editor-Modell, der Werkstoff aus der STEP wird vorgeschlagen, und der Bericht beginnt mit einem "
     "<b>Importbericht je Datei</b>. Wannen mit Ecklaschen falten richtig. <b>Auswahl im 3D</b>, in allen "
     "3D-Fenstern gleich: Körper, Fläche, Kante oder Punkt wählen (die Art steht im Bild), Strg+Klick, "
     "Fensterauswahl, Filter, Ausblenden, Isolieren und Eigenschaften ([[ansicht_3d_bedienung]]). "
     "<b>Ausschnitt mit Tiefe</b>: eine Ausklinkung, bei der die Tiefe eingestellt wird, im Rohr-Editor auf der "
     "gewählten Fläche (Rechteck, rund, Langloch, Polygon; Richtung umkehrbar; Vorschau im 3D) und im Blech-Editor "
     "an einer Kante. 5 mm Tiefe werden nie von selbst zum Durchbruch; was der Laser nicht schneiden kann, wird "
     "mit Grund abgelehnt ([[ausschnitt_tiefe]]).",
     "STEP-Import: 3D-Gegenprobe vor dem Prüfdialog, weniger gelbe Teile, Kantteile richtig gefaltet, schneller; "
     "Zukaufteile mit Kategorie, Norm und Größe als Liste, per Klick ins Angebot; Abweichung mit Ursache, "
     "Wie in der STEP übernehmen, Werkstoff aus der STEP, Importbericht je Datei; Auswahl im 3D (Körper, Fläche, "
     "Kante, Punkt) mit Ausblenden und Isolieren"],
    ["0.9.293", "<b>Schnittstelle zur Rohrlaser Auslastung</b>: Beauftragte Aufträge gehen mit Positionen, Laser- und "
     "Rüstzeit, Zusatzarbeiten und Stangenbedarf von selbst in den gemeinsamen Ordner, Änderungen und Storno auch. "
     "Die Rückmeldung der Auslastung liefert den frühesten Fertig-Tag für <b>Termin prüfen …</b> und die Ist-Laserzeit "
     "für die Nachkalkulation ([[schnittstelle_auslastung]]).",
     "Schnittstelle zur Rohrlaser Auslastung: Aufträge automatisch übergeben, Liefertermin aus dem echten Plan"],
    ["0.9.292", "<b>Was andere Anbieter haben</b>: Eigene <b>Angebotsregeln</b> (Wenn-Dann) im Angebots-Check, z. B. "
     "Edelstahl ab 4 mm Wand mit Gehrung → Zuschlag 8 %, dazu Hinweis, Warnung, Rückfrage an den Kunden oder „Nicht "
     "anbieten“ ([[angebotsregeln]]). Die <b>Reaktionszeit</b> von der Anfrage bis zum Angebot steht in den "
     "Kennzahlen der Startseite und in der Angebots-Auswertung ([[reaktionszeit]]). Die Auswertung zeigt die "
     "Trefferquote jetzt auch je Profilform, Wand, Länge, Komplexität und Stückzahl ([[absage]]). Offene Anfragen "
     "lassen sich nach „Wichtigste zuerst“ sortieren, und die Startseite meldet Stammkunden, die viel länger als "
     "sonst nicht bestellt haben, mit Nachfass-Mail ([[automatik_einstellungen]]).",
     "Angebotsregeln, Reaktionszeit, Trefferquote nach Teilemerkmalen, wichtigste Anfragen zuerst, stille "
     "Stammkunden"],
    ["0.9.291", "<b>Umwegfaktor gemessen</b>: Die Entfernung nach PLZ rechnet jetzt mit Luftlinie × 1,25 statt 1,35. "
     "Gemessen mit den Straßen-km eines Routenplaners ab Delbrück zu 11 Orten in ganz Deutschland (Lippstadt bis "
     "Freiburg und Malchow): 1,25 liegt im Mittel 5,5 % neben der Straße, 1,35 lag 7,5 % zu weit. Ab Delbrück "
     "z. B. Herford wieder 65 €, Dortmund 80 € statt 100 € ([[fracht_entfernung]]). Wer den Faktor in den "
     "Einstellungen selbst geändert hat, behält seinen Wert.",
     "Umwegfaktor der Entfernung nach PLZ gemessen: 1,25 statt 1,35"],
    ["0.9.290", "<b>Kalkulation genauer</b>: Hat ein Profil keinen eigenen Preis und rechnet deshalb mit einem "
     "Tonnenpreis deutlich unter ähnlichen Profilpreisen, warnt der Angebots-Check (vorher zeigte die Position „OK“: "
     "ein S355-Rohr war 32 € billiger als dasselbe in S235). <b>Erledigen</b> legt den ähnlichen Preis als Profilpreis "
     "an ([[angebots_check]]). Dasselbe Teil in mehreren Positionen wird nur einmal programmiert "
     "([[kalkulationsbasis]]). Abrechnungsregeln haben einen eigenen <b>Mindestbetrag je Angebot</b> "
     "([[abrechnungsregeln]]). Das Kalkulations-PDF zeigt das <b>Schnittschema je Mengenstufe</b> "
     "([[staffeln]]). Ältere festgeschriebene Angebote rechnen wie verschickt.",
     "Kalkulation genauer: Preislücke beim Tonnenpreis, Programmierung einmal, Mindestbetrag je Regel, "
     "Schnittschema je Stufe im PDF"],
    ["0.9.289", "<b>Fracht genauer: Entfernung nach PLZ</b>: Das Programm kennt jetzt den Mittelpunkt aller rund "
     "8.300 deutschen Postleitzahlen (ohne Internet) und rechnet die Entfernung vom Versandort zur vollen Ziel-PLZ "
     "(Luftlinie × Umwegfaktor 1,35, einstellbar unter Einstellungen › Frachtkosten). Die Richtwert-Zone richtet sich "
     "nach diesen km statt nach der zweistelligen PLZ-Region (ab Delbrück z. B. Lippstadt 80 € → 65 €, Warburg "
     "100 € → 80 €), die eigene Anlieferung rechnet mit den echten km (Lippstadt 170 € → 60 €). Im Angebot steht "
     "neben Ziel-PLZ und Land das Feld <b>km</b>: grau der gerechnete Wert, eine eingetragene Zahl gilt statt dessen. "
     "Eigene Zonen und Kunden-Zuordnungen bleiben nach PLZ ([[fracht_entfernung]]).",
     "Fracht genauer: Entfernung aus der vollen PLZ, Zone nach km, Feld km im Angebot"],
    ["0.9.288", "<b>Alles sichtbar auf dem Laptop</b> (Layout-Prüfung): Auf schmalen Bildschirmen (1280 und 1366 px) "
     "passen die Reiter des Angebots jetzt immer ohne Blätterpfeile – die Schrittanzeige rechts daneben kürzt sich "
     "dafür (erledigte Schritte nur ✓, ganz schmal nur die Zeichen und „Weiter ▸“; der volle Text steht im Tooltip). "
     "In der Übersicht trennt der Zeilenumbruch keinen Betrag mehr von „€“. Die Einstellungen nutzen einspaltig die "
     "ganze Breite (Ordnerfelder zeigen den ganzen Pfad). Die Nachkalkulation hält die Eingabespalte breit genug; "
     "auf 0 gerundete Abweichungen stehen als „0,00“ statt „-0,00“. In der 3D-Ansicht liegt die Legende auf einem "
     "hellen Feld, lange Hinweise unter dem 3D-Bild lassen sich rollen statt abgeschnitten zu werden, und lange "
     "Teilenamen im Baugruppen-Editor enden mit „…“ (ganzer Name im Tooltip). Kürzere Platzhalter in Suche und "
     "Fertigung, Auswahlfelder im STEP-Dialog mit vollem Text im Tooltip. Ein neuer automatischer Rundgang prüft "
     "alle Seiten, Einstellungen und Menüfenster bei 1280, 1366 und 1920 px auf abgeschnittene und überlappende "
     "Elemente.",
     "Laptop-Layout: alle Angebotsreiter sichtbar, nichts abgeschnitten, 3D-Legende lesbar"],
    ["0.9.287", "<b>Neue Revision eines Artikels erkennen, Auftragschance als Ampel</b> ([[wiederholteile]]): Kommt "
     "ein Artikel mit gleicher Artikelnummer, aber anderer Geometrie wieder (z. B. aus einer neuen STEP), zeigt die "
     "Übersicht <i>Wiederholteile</i> in Orange, was sich geändert hat: <i>geändert gegenüber 2026-00142: 40 mm "
     "länger, 2 Konturen mehr, Schneidweg +20 %</i>. Der Angebots-Check nennt dazu den Staffelpreis von damals und "
     "bei gleicher Menge den von heute mit Abweichung in %. Die Angebotsliste hat die neue Spalte <i>Chance [%]</i> "
     "für verschickte Angebote: grün ab 50 %, gelb ab 25 %, darunter rot; der Mauszeiger nennt die Begründung "
     "(Kunde, Preisklasse, Alter). Die Spalte bleibt weg, solange es zu wenige entschiedene Angebote gibt oder die "
     "Funktion <i>Auftragschance</i> aus ist. Preise ändern sich dadurch nicht. <b>STEP neu einlesen</b> im "
     "Rohr-Editor ([[schneidweg_rechner]]) nimmt die gemerkte Datei der Position (oder eine neuere Revision im selben "
     "Ordner) und zeigt vor dem Überschreiben eine Vorschau: Konturen unverändert, neu, entfallen, geänderte Enden, "
     "Länge und Profil. Von Hand gesetzte Gewinde, Senkungen, Flowdrill und Gravuren bleiben erhalten. Eine "
     "STEP-Datei lässt sich ins Editor-Fenster ziehen. Blech-, Dreh-/Frästeil-, Baugruppen- und Satz-Editor haben "
     "den Knopf <i>STEP neu einlesen …</i> jetzt auch (Prüfdialog, Position wird ersetzt, Rückgängig möglich). "
     "Bei mehreren Teilen in der Datei zeigt die Teilwahl jedes Teil als 3D-Bild; misst die Datei ein anderes "
     "Profil, stellt <i>Profil aus Datei übernehmen</i> die Position darauf um.",
     "Neue Revision eines Artikels wird erkannt; Auftragschance als Ampel; STEP neu einlesen mit Vorschau"],
    ["0.9.286", "<b>Lieferdatum ab Werk und frei Haus</b> ([[lieferdatum_frei_haus]]): Die Frachtlaufzeit wird "
     "eingerechnet. Ab Werk = versandbereit (so wird geplant), frei Haus = beim Kunden. Laufzeit am Frachttarif "
     "(neues Feld <i>Laufzeit [Arbeitstage]</i>), sonst Vorgabe Inland 1 / Ausland 3 Arbeitstage; 0 bei ab Werk, "
     "Abholung, frei Frachtführer und Eigener Anlieferung. Lieferzeit und Wunschtermin meinen bei frei Haus die "
     "Ankunft: <i>Termin prüfen …</i> rechnet ab Werk rückwärts und nennt das Datum frei Haus. Das Fenster "
     "<i>Beauftragt</i> hat beide Daten gekoppelt, Angebotsliste und Fertigung zeigen <i>ab Werk</i> und "
     "<i>frei Haus</i>, Angebot und Auftragsbestätigung nennen das Datum passend zur Lieferbedingung.",
     "Lieferdatum ab Werk und frei Haus: Frachtlaufzeit je Tarif (sonst 1/3 Arbeitstage) wird eingerechnet."],
    ["0.9.285", "<b>Maschinenauslastung als Grafik</b> ([[auslastung]]). Neue Unterseite <i>Auslastung</i> im Reiter "
     "Fertigung (auch <i>Datei → Maschinenauslastung …</i>): <b>Wochenbalken</b> je Maschine (Rahmen = Kapazität, "
     "gefüllt = Aufträge, ab 80 % gelb, über 100 % rot, schraffiert = verschickte Angebote) und eine <b>Plantafel</b> "
     "mit den Aufträgen auf der Zeitachse; Doppelklick öffnet das Angebot. Neue Sicht <b>eingelastet</b>: Die "
     "Aufträge laufen ab heute nach Liefertermin durch die freien Stunden, Überlast rutscht in die Folgewoche; "
     "daraus kommen <i>Laser fertig</i>, Puffer und das <b>Terminrisiko</b> (knapp, überschritten) je Auftrag. Die "
     "bisherige Rechnung bleibt als Sicht <i>Terminwoche</i>. Dazu die <b>gemessene</b> Auslastung der letzten "
     "vier Wochen aus den Scans <i>Laser Start/Ende</i>, <b>Was wäre, wenn …</b> (Auftrag testweise auf andere "
     "Maschine, Zusatzstunden, Samstag; nichts wird gespeichert), <b>PDF</b> für die Werkstattbesprechung, eine "
     "Kachel <i>Auslastung</i> auf der Startseite und die freie Laserzeit bis zum Termin in <i>Termin prüfen …</i>. "
     "Dazu gibt es die Auslastung als <b>eigenes Programm Rohrlaser Auslastung</b>, das ohne die Kalkulation läuft "
     "(Auftragsnummer, kalkulierte Laufzeit, Liefertermin, tatsächliche Laufzeit nach der Fertigmeldung, "
     "Zusatzfelder; Laufzeit in jeder Schreibweise wie <i>1 Stunde 30 Minuten</i>, <i>90 Minuten</i> oder "
     "<i>1:30</i>; Papierkorb, Reihenfolge von Hand, Sperrtage je Maschine, Terminauskunft, Arbeitsliste als PDF und "
     "Hilfe im Programm); <b>Übergabe …</b> auf der Seite Auslastung schreibt die Aufträge als Datei dafür.",
     "Maschinenauslastung als Grafik: Wochenbalken, Plantafel, Terminrisiko je Auftrag, gemessene Auslastung und "
     "Was-wäre-wenn; dazu als eigenes Programm Rohrlaser Auslastung ([[auslastung]])."],
    ["0.9.284", "<b>Schneller starten und STEP-Import schneller</b>: Die STEP-Messung schneidet bei der Profilsuche "
     "jede Lage nur noch einmal (vorher bis zu siebenmal) und baut für die Prüfung der Nahtzugänglichkeit die "
     "Hilfsdaten je Körper einmal auf statt je Messpunkt. Für Nähte und Anbauteile wird der Abstand zweier Teile nur "
     "noch zwischen nahe liegenden Flächen gemessen, auf allen Kernen (Fahrgestell: 400 s auf unter 50 s) – große "
     "Baugruppen laufen damit nicht mehr ins Zeitlimit und bekommen ihre Nähte. Die Messwerte bleiben genau gleich. "
     "Die Startseite füllt "
     "sich erst, wenn sie gezeigt wird, so öffnet das Programm schneller. Neu im Tempo-Protokoll: Dauer des "
     "Programmstarts und jeder STEP-Messung (Lesen, Auswertung der Baugruppe, langsamste Körper), zusammengefasst "
     "im Support-Paket ([[zeitwaechter]]). Behoben: bei zwei gleich langen Berührungen zweier Teile (z. B. beide "
     "Seiten eines Blechs) lag der Nahtverlauf je nach Programmlauf mal auf der einen, mal auf der anderen Seite; "
     "jetzt immer gleich.",
     "Schneller starten, STEP-Messung schneller bei gleichen Werten, Start- und STEP-Zeiten im Tempo-Protokoll"],
    ["0.9.283", "<b>STEP-Import in den Editor an echten Baugruppen nachgeschärft</b> ([[step]]): 18 Baugruppen mit "
     "2.748 Körpern wurden gemessen, übernommen und im Editor gegen die STEP gelegt. Rohre, die nur ein unsicher "
     "erkanntes Blech oder einen Bolzen berühren, werden jetzt ohne Anhaken übernommen (Ampel gelb, die Anbauteile "
     "stehen wie bisher unter <i>Anbauteile prüfen</i>). Winkel mit Ausklinkung am Ende zeigten bei gespiegelten "
     "Teilen eine Zacke am Schenkelende; die Gegenprobe meldete Winkel mit Gehrung fälschlich als „3 mm neben der "
     "STEP“. Rohre mit sehr dicker Wand (ab einem Viertel des Außenmaßes, z. B. 80 × 80 × 25 oder Ø30 × 10) stehen "
     "auf Gelb mit dem Hinweis <i>Dreh- oder Frästeil?</i>. Flachstahl mit Längsfasen, der in den Stammdaten steht, "
     "braucht kein Anhaken mehr. Eine Meldung des STEP-Lesers zur Datei allein setzt gültige Körper nicht mehr auf "
     "<i>prüfen</i>.",
     "STEP-Import: sichere Rohre mit Anbauteil ohne Anhaken, Winkel-Enden richtig, dickwandige Teile auf Gelb."],
    ["0.9.282", "<b>Schweißbaugruppe: genauer, automatisch, übersichtlicher</b> ([[schweissbaugruppe]]). "
     "<b>Genauer</b> (mit den Regeln aus <i>Richtwerte laden</i>): Ansatzzeit je Naht und Seite (10 s), damit viele "
     "kurze Nähte nicht so billig sind wie eine lange; Schweißlage PA/PB/PF/PE als Vorschlag aus dem Nahtverlauf im "
     "STEP (Rundnaht bis 20 kg wird gedreht); Nahtvorbereitung (Fase) für Stumpf- und Ecknähte ab 4 mm; "
     "Richtwert-Kennwerte mit Abschmelzleistung nach Nahtgröße (<i>Richtwerte laden</i> bietet an, alte Richtwerte "
     "zu staffeln). <b>Automatisch</b>: Mit <i>Vorkalkulation automatisch</i> rechnet die Baugruppe ihre Vorschläge "
     "auch bei geschlossenem Editor neu, wenn sich ein Einzelteil ändert (nur im eigenen Entwurf, mit Meldung und "
     "Preisunterschied; Werte von Hand und bestätigte bleiben); leere Schweiß-Stammdaten laden die Richtwerte "
     "selbst; ungeprüfte Nahtgruppen übernehmen geänderte Kennwerte sofort, geprüfte zeigen <i>in den Stammdaten "
     "geändert</i>. <b>Übersichtlicher</b>: Nahtgruppen in einer Grundansicht ohne Querscrollen (Schalter <i>Alle "
     "Spalten</i>, Feld zur markierten Nahtgruppe mit Rechenweg), ohne STEP klappt die leere 3D-Fläche zu, das "
     "Ergebnis steht rechts als Zeilen mit Kostenbalken, Kachel <i>Vorschläge offen</i>.",
     "Schweißbaugruppe rechnet genauer (Ansatzzeit, Schweißlage aus STEP, Fase, Abschmelzleistung nach Nahtgröße), "
     "hält sich bei Änderungen der Teile selbst aktuell und zeigt die Nahtgruppen ohne Querscrollen."],
    ["0.9.281", "<b>Feinschliff aus der Design-Prüfung</b>: In der Bedienungsanleitung stehen Zeichen wie ▾, ▸, │ oder "
     "N₂ jetzt richtig statt als schwarzes Kästchen. Der Knopf <b>Vorgang</b> zeigt nur noch einen Pfeil. Die offenen "
     "Schritte über dem Angebot sind besser lesbar. Der Hinweis „(n abweichend von den Einstellungen)“ steht vorn in "
     "der Kurzfassung der Kalkulation und wird nicht mehr abgeschnitten. Hilfetexte zeigen ein gezeichnetes i-Symbol "
     "vor <b>mehr</b> und <b>Hilfe</b>. Scheitert das automatische Optimieren, stehen wieder die vorläufigen Preise "
     "da statt „wird berechnet …“.",
     "Anleitung ohne Kästchen, Knopf Vorgang mit einem Pfeil, Schritte lesbarer, Abweichungs-Hinweis vorn."],
    ["0.9.280", "<b>Schneller und zuverlässiger</b> (Performance-Update): Jede Änderung im Angebot rechnet Positionswerte, "
     "Schneiddaten, Stangenpreise und Stangenwerte nur noch einmal (vorher für Positionstabelle und Kalkulation "
     "doppelt, mit gestaffeltem Gewinn dreifach); der Angebots-Check nach der Eingabepause rechnet keine zweite "
     "Kalkulation mehr für die Auslastung. Großes Angebot (500 Positionen, gestaffelter Gewinn): Änderung 0,88 → "
     "0,60 s, Check 0,69 → 0,29 s; alle Preise und Werte bleiben auf den Cent gleich. Das Tempo-Protokoll nennt jetzt "
     "auch im Angebot und im Fenster Schweißbaugruppe, welcher Schritt bremst, und ein <b>Hänger-Schutz</b> schreibt "
     "nach 10 s ohne Reaktion sofort eine Zeile ([[zeitwaechter]]). Beim Start wird die Datendatei kurz geprüft "
     "([[datensicherung]]). <b>Angebots-PDF</b> (großes Angebot mit veraltetem Plan) 12,6 → 5,6 s: die Kalkulation "
     "läuft je Klick höchstens dreimal statt 16-mal. <b>Optimieren</b> rechnet nur geänderte Profilgruppen neu "
     "(großes Angebot nach einer Änderung 6,6 → 1-2 s, [[veraltet]]). <b>Werkstattpapiere</b> 4,5 → 3,3 s. Der "
     "Angebots-Check und das Fenster Schweißbaugruppe rechnen weniger doppelt. Schnittpläne und PDFs bleiben gleich.",
     "Änderungen, Angebots-PDF, Optimieren und Werkstattpapiere schneller (gleiche Ergebnisse), Hänger-Schutz, Datenprüfung beim Start."],
    ["0.9.279", "<b>Mehr Intelligenz</b> ([[lernen]]): Der Angebots-Check vergleicht den Preis je kg jedes Teils mit "
     "früheren Teilen derselben Abmessung und ähnlicher Länge und meldet schon 1,5-fache Abweichungen mit Prozent. "
     "Die Wiedervorlage auf der Startseite zeigt je Angebot die geschätzte Auftragschance und steht nach Chance × "
     "Wert. Aus Zusatzarbeiten, die Sie immer wieder von Hand eintragen, schlägt die Lernzentrale ein Erkennungswort "
     "oder eine Arbeitsgang-Regel vor (<b>Übernehmen</b>, mit Rückgängig). Unter dem Verkaufspreis steht, um wie viel "
     "Sie bei Absagen mit Wettbewerbspreis teurer waren, und der Angebots-Check warnt, wenn die zugesagte Lieferzeit "
     "kürzer ist als Ihre echte Durchlaufzeit aus dem Fertigungsstatus. Alles lässt sich unter Einstellungen → "
     "Funktionen → <b>Intelligenz</b> in vier Schaltern einzeln ausschalten; Gelerntes bleibt dabei gespeichert. "
     "Dazu: Die Lernzentrale schlägt <b>Kundenvorgaben</b> vor, wenn die letzten drei Angebote eines Kunden dieselbe "
     "Maschine, Lieferzeit oder Materialvorgabe haben, und eine neue <b>Programmierzeit-Vorgabe</b>, wenn Sie sie "
     "regelmäßig überschreiben. Der Angebots-Check nennt <b>Reklamationen</b> zu Wiederholteilen und meldet, wenn "
     "nachkalkulierte Aufträge des Kunden am Laser deutlich länger brauchten. Nehmen Sie selbst Angewendetes zweimal "
     "zurück, <b>verlernt</b> das Programm es. Startseite und Monatsbericht zeigen, wo Sie auffällig oft verlieren.",
     "Preis-Plausibilität nach Länge, Auftragschance, Regel-Vorschläge, Wettbewerbsabstand, Lieferzeit aus Ist."],
    ["0.9.278", "<b>Angebots-Check: Erledigen</b> ([[angebots_check]]): Punkte, die das Programm selbst lösen kann "
     "(Schnittplan optimieren, Staffelpreise rechnen, aktuelle Preise übernehmen), haben den Knopf <b>Erledigen</b>, "
     "mehrere <b>Alles Automatische erledigen</b>. Ungeprüfte STEP-Teile lassen sich der Reihe nach bestätigen "
     "(<b>Passt, nächstes</b>).",
     "Angebots-Check: Erledigen; ungeprüfte STEP-Teile der Reihe nach bestätigen."],
    ["0.9.278", "<b>Rechtsklick im Prüfdialog</b> ([[erkennung_ampel]]): Passt, Nur dieses Teil aufteilen und Art "
     "direkt am Teil. <b>Preisliste</b> ([[normteile_ohne_preis]]): Lieferant wählbar, abweichende vorhandene Preise "
     "alt → neu zum Prüfen.",
     "Prüfdialog-Rechtsklick mit Passt/Aufteilen/Art; Preisliste mit Lieferant und Preisaktualisierung."],
    ["0.9.278", "<b>Rohr mit angeschweißtem Blech</b> ([[drehfraesteile]]): Kopfplatte oder Lasche mit dem Rohr zu "
     "einem Körper verschmolzen: das Teil ist ein Rohr mit Anbauteil (ein Rundrohr mit Kopfplatte war vorher ein "
     "Drehteil), steht gelb und <b>Aufteilen</b> trennt es in Rohr und Blech als eigene Positionen.",
     "Rohr mit Kopfplatte/Lasche: Rohr statt Drehteil, Aufteilen trennt Rohr und Blech."],
    ["0.9.278", "<b>Passt für gleiche Teile</b> ([[erkennung_ampel]]): <b>Passt (N gleiche)</b> bestätigt dasselbe gelbe "
     "Teil in allen Zeilen und Dateien auf einmal. Unter <i>Werte setzen</i> lassen sich auch <b>Art</b> und "
     "<b>Profil</b> für markierte bzw. alle Zeilen setzen.",
     "Passt (N gleiche); Art und Profil für markierte Zeilen setzen."],
    ["0.9.278", "<b>Gemerkte Art mit Datum</b> ([[step]]): kommt ein Teil wieder, dessen Art von Hand geändert wurde, "
     "steht es grün mit <i>Art wie am TT.MM.JJJJ von Hand gewählt</i>.",
     "Von Hand gewählte Art beim nächsten Import grün mit Datum."],
    ["0.9.278", "<b>Angebots-Check: ungeprüfte STEP-Teile</b> ([[angebots_check]]): Hinweis <i>N Teile aus dem "
     "STEP-Import ungeprüft (gelb)</i> und <i>vereinfacht gemessen</i> mit Sprung zur Position.",
     "Angebots-Check nennt ungeprüfte gelbe und vereinfacht gemessene Teile."],
    ["0.9.278", "<b>Normteil-Preise aus CSV</b> ([[normteile_ohne_preis]]): <b>Preise aus CSV …</b> liest die "
     "Preisliste des Lieferanten, ordnet sie den Normteilen ohne Preis zu (Artikelnummer, Norm + Gewinde + Länge, "
     "Bezeichnung) und trägt die Preise zum Prüfen ein; gespeichert wird mit <b>Preise speichern</b>.",
     "Normteil-Preise aus der Lieferanten-CSV übernehmen."],
    ["0.9.277", "<b>Stangenoptimierung direkt in der Staffel</b> ([[staffeln]]): Im Reiter Staffeln hat das Ergebnis die "
     "Unterreiter <b>Kosten</b> und <b>Stangen</b>; Stangen zeigt die Stangenoptimierung der markierten Stufe "
     "(je Abmessung Stangen, Verschnitt, Ausnutzung, €/m, Materialkosten und das Stangenbild), grau daneben "
     "dieselbe Abmessung im Angebot. Das Fenster der Stufe hat dafür den Reiter <b>Stangen</b>.",
     "Stangenoptimierung je Stufe direkt im Reiter Staffeln und im Fenster der Stufe, mit Vergleich zum Angebot."],
    ["0.9.276", "<b>Kalkulation und Zeiten in der Staffel</b> ([[staffel_kalkulation]]): Ein Doppelklick auf eine Stufe "
     "zeigt neben den Einstellungen die Reiter <b>Kalkulation</b> (Summenzeile, Preis der Stufe je Satz bzw. Position "
     "mit dem Grund jeder Abweichung, Tabelle je Bauteil kompakt oder mit allen Spalten), <b>Zeiten</b> (alle "
     "Arbeitsschritte, Maschinen-, Personal- und Durchlaufzeit, Laserzeit je Satz bzw. Position) und <b>Wirksame "
     "Werte</b> (Wert und Quelle Stufe/Angebot, €/m, Lieferlänge, Stundensätze). Im Reiter Staffeln zeigt die Gruppe "
     "<b>Zeiten</b> die Laser- und Arbeitszeit je Stufe. Vorhandene Staffeln werden dafür einmal neu gerechnet.",
     "Stufe öffnen zeigt Kalkulation, Zeiten und wirksame Werte wie im Angebot."],
    ["0.9.275", "<b>Das Programm lernt</b> ([[lernen]]): Lehnen Sie einen Zusatzarbeit-Vorschlag beim selben Kunden in drei "
     "Angeboten hintereinander ab (✗) bzw. übernehmen ihn (✓), lehnt der nächste STEP-Import ihn gleich ab bzw. "
     "übernimmt ihn, mit Einblendung und Rückgängig im Automatik-Protokoll. Bei Wiederholteilen übernimmt der Import "
     "die Werte, die im früheren Angebot von Hand eingetragen waren (Schneidzeit, Programmierzeit, Einstiche, Gewinde, "
     "Naht), nie den Preis. Neben dem Verkaufspreis steht die Trefferquote des Kunden als Hinweis. Alles Gelernte "
     "zeigt <b>Datei → Lernzentrale …</b>; dort lässt es sich einzeln vergessen. Gelerntes geht über den gemeinsamen "
     "Ordner an die Kollegen; reife Kennwert-Vorschläge aus der Nachkalkulation meldet die Startseite.",
     "Das Programm lernt aus ✓/✗ bei Zusatzarbeiten und Werten von Hand; Lernzentrale, Trefferquote."],
    ["0.9.274", "<b>Prüfdialog ohne Querscrollen</b> ([[erkennung_ampel]]): die Spalte Hinweis zeigt nur ein "
     "Stichwort, der ganze Text steht im Infofeld unter der 3D-Ansicht; Länge, Schneidweg und Konturen stehen dort "
     "und sind als Spalten ausgeblendet (Rechtsklick auf die Kopfzeile blendet sie ein), die übrigen Spalten passen "
     "sich der Fensterbreite an.",
     "Prüfdialog passt ohne Querscrollen ins Fenster, Hinweis als Stichwort."],
    ["0.9.274", "<b>Profil im Prüfdialog anlegen</b> ([[erkennung_ampel]]): fehlt ein gemessenes Profil in den "
     "Stammdaten, legt der Knopf <b>Profil anlegen</b> über der Liste es gleich an (Form und Maße aus der Messung); "
     "die Teile sind danach nicht mehr gelb.",
     "Fehlendes Profil direkt im Prüfdialog anlegen."],
    ["0.9.274", "<b>Gelbe Teile der Reihe nach prüfen</b> ([[erkennung_ampel]]): <b>Nächstes prüfen</b> (F8) springt "
     "zum nächsten gelben Teil, <b>Passt</b> (Leertaste) hakt es an, macht es grün und geht weiter.",
     "Nächstes prüfen (F8) und Passt (Leertaste) im Prüfdialog."],
    ["0.9.274", "<b>Zeitlimit 600 s, sonst vereinfacht</b> ([[step]]): die Vorgabe für das Zeitlimit je Körper ist "
     "600 s (alte Vorgabe 120 s wird einmalig angehoben, eigene Werte bleiben). Braucht ein Körper trotzdem länger, "
     "wird er vereinfacht gemessen (Hüllmaß, Volumen, als Frästeil/Zukauf, gelb) statt gar nicht.",
     "Zeitlimit 600 s; zu langsame Körper vereinfacht statt gar nicht gemessen."],
    ["0.9.274", "<b>Aufteilen auch für Bolzen</b> ([[drehfraesteile]]): angeschweißte Bolzen, Stehbolzen und "
     "Gewindestangen machen einen Körper gelb <i>mehrere Teile</i> und lassen sich mit <b>Aufteilen</b> abtrennen "
     "(glatt Rundstahl/Drehteil, mit Gewinde Normteil); Sechskant mit Schaft bleibt eine Schraube.",
     "Aufteilen trennt auch Bolzen, Gewindestangen und Schrauben ab."],
    ["0.9.274", "<b>Normteile ohne Preis</b> ([[normteile_ohne_preis]]): neuer Unterreiter der Zukaufartikel mit "
     "allen Normteilen ohne EK; Preise in der Zeile eintragen und auf einmal speichern. Der Angebots-Check nennt "
     "Normteile ohne Preis und springt dorthin.",
     "Normteile ohne Preis gesammelt nachtragen (Zukaufartikel)."],
    ["0.9.273", "<b>Angebotsliste mit Anfrage-Nr. und Gewinn</b> ([[angebote]]): neue Spalten <b>Anfrage-Nr.</b> "
     "(Anfrage des Kunden aus dem Angebotskopf, auch über die Suche) und <b>Gewinn [%]</b> (fester Gewinn des Angebots "
     "bzw. der wirksame gestaffelte Satz). <b>Gestaffelter Gewinn im Angebot</b> ([[gewinn_gestaffelt]]): das Feld "
     "<i>Gewinn [%]</i> zeigt jetzt „gestaffelt · 30,0 %“ statt des festen Gewinns der Einstellungen, mit den Stufen "
     "im Tooltip; Knopf <b>Gestaffelt</b> nimmt einen festen Gewinn wieder weg. Bugfix: die Kurzzeile der Kalkulation "
     "zeigt keine leeren Felder mehr (z. B. „Rabatt  %“).",
     "Angebotsliste mit Anfrage-Nr. und Gewinn; gestaffelter Gewinn im Angebot richtig angezeigt."],
    ["0.9.272", "<b>Alle Editoren gleich aufgebaut</b> ([[teile_editor]]): die <b>Schweißbaugruppe</b> und <i>Satz "
     "in 3D</i> haben jetzt denselben Rahmen wie Rohr- und Blech-Editor: oben das Menüband (Konstruktion, Ansicht, "
     "Ausgabe), links Strukturbaum bzw. Teile, in der Mitte die 3D-Ansicht mit den Reitern darunter, rechts das "
     "Ergebnis, unten Kacheln und Prüfmeldungen (Klick springt zur Zeile). Der Strukturbaum und das 3D sind immer "
     "sichtbar, kein eigener Reiter mehr; alle Editoren öffnen maximiert.",
     "Schweißbaugruppe und Satz in 3D aufgebaut wie Rohr- und Blech-Editor."],
    ["0.9.272", "<b>Normteile mit Preis</b> ([[importprofile]]): erkannte Kugeln, Schrauben und Muttern in einer "
     "Schweißbaugruppe oder einem Satz kommen angehakt als <b>Zukaufteil</b> hinein. Der Preis kommt aus den "
     "Zukaufartikeln der Kategorie <b>Normteile</b> (gleiche Bezeichnung); fehlt der Artikel, wird er ohne EK "
     "angelegt und die Position steht gelb <i>EK fehlt</i>, bis der Preis eingetragen ist.",
     "Normteile in Baugruppen und Sätzen als Zukauf mit Preis aus der Normteil-Liste."],
    ["0.9.272", "<b>Aufteilen</b> ([[drehfraesteile]]): ein Körper aus mehreren verschmolzenen Teilen (gelb, z. B. "
     "Platte mit angeschweißter Mutter) lässt sich im Prüfdialog mit dem Knopf <b>Aufteilen</b> über der Liste an "
     "Sechskant bzw. Kugel trennen. Beide Teile werden einzeln gemessen, Lage wie in der STEP; die Mutter wird "
     "Normteil.",
     "Verschmolzene Mutter/Kugel im Prüfdialog abtrennen (Aufteilen)."],
    ["0.9.272", "<b>Langsame Teile im Hintergrund</b> ([[step]]): messen nur noch einzelne Körper, die schon länger "
     "als 20 s laufen, öffnet der Prüfdialog gleich mit allen übrigen Teilen. Die langsamen stehen als <i>Messung "
     "läuft noch</i> da und rücken von selbst nach; OK wartet nötigenfalls auf sie.",
     "Prüfdialog wartet nicht mehr auf einzelne langsame Teile."],
    ["0.9.272", "<b>Prüfsammlung wächst von selbst</b> ([[support_paket]]): eine im STEP-Prüfdialog von Hand geänderte "
     "Art merkt sich das Programm (Kennwerte der Messung und Vorschaubild, keine STEP-Datei und keine Namen); das "
     "Support-Paket nimmt sie mit, daraus werden neue Erkennungsregeln.",
     "Von Hand geänderte Arten kommen ins Support-Paket (ohne STEP-Dateien)."],
    ["0.9.272", "<b>Weniger Rückfragen</b> ([[meldungen]]): Stammdaten-Zeilen löschen, Richtwerte "
     "Schweißen und Fracht laden, Vorlagen (Baugruppe, Kontur, Schneidweg) überschreiben oder löschen und den "
     "Preisstand eines Zukaufartikels im Angebot aktualisieren geschehen sofort, die Einblendung bietet "
     "<b>Rückgängig</b>. Große STEP-Dateien werden ohne Frage gemessen (Größe und Dauer in der Fortschrittsanzeige), "
     "nach einem Abbruch kommen die gemessenen Dateien gleich in den Prüfdialog, die Erstmusterprüfung bietet die "
     "Meldung nach dem Prüfplan mit <i>Übernehmen</i> an.",
     "11 Rückfragen durch Rückgängig bzw. Übernehmen ersetzt."],
    ["0.9.271", "<b>STEP-Erkennung nach der Prüfsammlung</b> ([[drehfraesteile]]): 53 typische Teile aus Baggerschaufel, "
     "Dach und Anlage wurden bestätigt, die 21 erkannten Fehler sind behoben. Kugeln und Schrauben/Gewindestangen mit "
     "Sechskant sind <b>Normteile</b> (erst nach Anhaken übernommen), Ringe mit Kalotten und Hülsen mit Boden sind "
     "Drehteile. Winkel ohne Normmaß oder mit Biegeradius und abwickelbare Sonderprofile sind Kantteile; die gespiegelte "
     "Kopie eines Kantteils wird jetzt auch als Kantteil erkannt. Flachstahl mit Ausschnitten oder kürzer als 3 × Breite, "
     "Brennteile mit Schweißfasen und Platten mit Einpressmuttern sind Bleche, ein kurzer Klotz mit Bohrung ist ein "
     "Frästeil. Ein Körper aus <b>mehreren verschmolzenen Teilen</b> steht gelb und wird nicht übernommen. "
     "Modellierte Gewinde misst der Import vorab als Drehteil statt minutenlang ein Profil zu suchen (0003-400-001: "
     "22 statt 58 Minuten), die Länge von Drehteilen mit gegenläufigen Zylinderachsen stimmt wieder (Rolle 10 mm kam "
     "als 2534 mm), und der Zeitwächter nennt beim Übernehmen aus dem STEP die langsamen Abschnitte "
     "([[zeitwaechter]]).",
     "STEP: Normteile, Ringe, Kantteile, Bleche und verschmolzene Teile richtig; Gewinde schnell; Drehteil-Länge."],
    ["0.9.270", "<b>Blech-EK je Satz und je Schweißbaugruppe</b> ([[satz_bearbeiten]]): den kompletten Einkaufspreis "
     "der Bleche (ebenso Vollmaterial, Dreh-/Frästeile) gibt es jetzt in allen Editoren: im Fenster <i>Satz "
     "bearbeiten</i>, in <i>Satz in 3D</i> und im Editor der <b>Schweißbaugruppe</b> als <b>Einkauf je Baugruppe</b>. "
     "Der Betrag wird nach Gewicht auf die Teile umgelegt (× Anzahl Sätze bzw. Baugruppen). Neu im Rechtsklick: "
     "<i>Blech-EK je Satz/Baugruppe …</i>. Gibt es keine passenden Zukaufteile, sagt die Zeile, warum kein Feld da ist.",
     "Blech-EK komplett je Satz und je Schweißbaugruppe, in allen Editoren und per Rechtsklick."],
    ["0.9.269", "<b>Einfacher bedienen</b>: oben rechts steht das Feld <b>Suchen … (Strg+K)</b>; es findet jetzt auch "
     "die Knöpfe der offenen Seite ([[befehlspalette]]). Die Schrittanzeige im Angebot ist anklickbar, der Knopf "
     "<b>Weiter: …</b> führt den nächsten Schritt aus. Die <b>Lieferzeit</b> steht in einem Feld: einfach "
     "„3 Wochen“, „10 AT“, „KW 48“ oder „15.11.“ schreiben ([[lieferzeit]]). Sechs Rückfragen sind weg (Schneidweg "
     "ersetzt die STEP-Werte, Zielpreis, Zukauf-Preisstand, Änderungsverlauf, Ursprung zurücksetzen): es passiert "
     "sofort, die Einblendung bietet <b>Rückgängig</b> ([[rueckgaengig]]). Fehlermeldungen sagen in Klartext, was "
     "los ist und was zu tun ist (z. B. Datei in einem anderen Programm geöffnet). Neue Arbeitsplätze bekommen einmal "
     "die Liste <b>Erste Schritte</b> (Hilfe → Erste Schritte …, [[erste_schritte]]). Keine abgeschnittenen Texte mehr "
     "bei 1366 × 768; die 3D-Leiste bricht um, das Prüfmeldungsfeld im Editor ist ohne Meldung nur eine Zeile hoch.",
     "Suchfeld, Weiter-Knopf, Lieferzeit in einem Feld, Rückgängig statt Rückfrage, Fehler in Klartext, Erste Schritte."],
    ["0.9.268", "<b>STEP genauer</b> ([[step]]): Flachstahl mit Längsfasen an den Kanten (z. B. die Schneidkante einer "
     "Baggerschaufel) galt bisher als glattes Rechteck, die Fasen fielen weg. Jetzt meldet der Import „Querschnitt mit "
     "Längsfasen“ mit den Maßen, das Teil steht gelb, und Skizze und 3D zeigen den Querschnitt wie in der STEP. "
     "Zuschnitte von Blechen und Kantteilen mit kleinen gerundeten Ecken galten als Rechteck, der Schneidweg im "
     "Blech-Editor lag bis 1 % zu hoch. Jetzt gilt ein Zuschnitt nur noch als Rechteck, wenn auch der Umfang passt; "
     "sonst rechnet der Editor mit der Kontur aus der STEP.",
     "STEP: Flachstahl mit Längsfasen und Zuschnitte mit runden Ecken wie in der STEP."],
    ["0.9.267", "<b>Einzelteile, Satz und Schweißbaugruppe umwandeln</b> ([[umwandeln]]): per Rechtsklick werden markierte "
     "Einzelteile ein Satz (Name und Anzahl Sätze im Fenster, Vorschlag = größter gemeinsamer Teiler der Stückzahlen), "
     "ein Satz eine Schweißbaugruppe (Editor mit allen Teilen, Anzahl Baugruppen = Anzahl Sätze) und beides wieder "
     "zurück. Aus einer Baugruppe wird ein Satz mit denselben Teilen und Stückzahlen; Nähte, Arbeitsgänge und "
     "Vorrichtungen merkt sich das Programm und setzt sie beim Zurückwandeln wieder ein. Dieselben Knöpfe stehen in "
     "Satz in 3D, Satz bearbeiten und im Editor der Schweißbaugruppe. Preise, Zusatzarbeiten, Konturen und Lage der "
     "Teile bleiben gleich.",
     "Einzelteile ↔ Satz ↔ Schweißbaugruppe per Rechtsklick umwandeln."],
    ["0.9.266", "<b>Fehler behoben, gemeinsamer Ordner</b> ([[mehrere_arbeitsplaetze]]): sobald ein gemeinsamer Ordner eingetragen war, kam "
     "alle 15 Sekunden „Unerwarteter Fehler: 'dict' object is not callable“; Lebenszeichen und Sofort-Schreiben "
     "liefen dann nicht mehr. Der Takt läuft jetzt wieder fehlerfrei.",
     "Gemeinsamer Ordner: Fehler alle 15 Sekunden behoben."],
    ["0.9.265", "<b>STEP-Import schneller</b> ([[step]]): als Satz oder Schweißbaugruppe prüft das Programm bei gleichen "
     "Teilen, wie jede Kopie eingebaut ist (gedreht, gewendet). Bei vielen gleichen Kleinteilen (z. B. 173 Schrauben im "
     "Pizzaofen) dauerte das über eine halbe Stunde. Jetzt wird jede Kopie nur einmal gesucht und aussichtslose Drehungen "
     "werden früh verworfen: 5-mal so schnell, die Lage ist dieselbe. Gedreht eingebaute Kopien gleicher Bleche, Kantteile, "
     "Dreh- und Frästeile werden nicht mehr einzeln gemessen, sie übernehmen die Messung des ersten Teils (Pizzaofen: "
     "Messung 4 statt 9 Minuten); Rohre und Profile werden weiter einzeln gemessen. Behoben: große Baugruppen mit "
     "Kantteilen (z. B. 0003-400-001) blieben beim Import hängen, wenn ein Kantteil eine Auswahl mit weiterer Auswahl "
     "hatte; ein solches Teil kommt jetzt mit, notfalls mit Fehlermeldung statt endlosem Warten. Das Zeitlimit je Körper "
     "gilt beim Abschluss großer Baugruppen je Schritt, der Abschluss begann sonst immer wieder von vorn.",
     "STEP-Import großer Baugruppen mit vielen gleichen Teilen deutlich schneller."],
    ["0.9.264", "<b>STEP-Import stabiler</b>: ein Rohr mit Anbauteil längs, dessen Innenkontur in der STEP als Ellipse mit "
     "gleichen Radien gespeichert ist, brachte die Messung zum Absturz (Anhänger-Dach). Jetzt wird es normal gemessen. "
     "<b>Flachstahl mit runden oder abgerundeten Enden</b> (z. B. Lasche mit Radius, Ecken R10): das Ende stand im "
     "Schneidweg-Rechner gerade und dafür zwei falsche Sonderkonturen quer über dem Teil. Jetzt ist es ein komplexes "
     "Ende mit dem Umriss wie in der STEP.",
     "STEP-Import stabiler (Anhänger-Dach), Flachstahl mit runden Enden wie in der STEP."],
    ["0.9.263", "<b>Kantteile aus der STEP</b> ([[bleche]]): die Biegezone wird echt abgerollt. Ein Fenster oder "
     "Ausschnitt quer über einer Kante, ein Freischnitt oder eine Bohrung in der Biegung steht jetzt mit ihrem "
     "Umriss im Zuschnitt (vorher ein Schlitz bis zum Rand, ohne Schenkel im Blech-Editor) und ist als <i>über "
     "Biegung</i> gekennzeichnet. <b>Ellipsen</b> in Blechen heißen Ellipse mit Achsen statt Polygon. Ein gekantetes C mit flachen Schenkel-Enden "
     "vorne und hinten ist ein Kantteil (vorher U-Profil); leicht angekantete Bleche (2°–30°) haben die richtige "
     "Kantrichtung (vorher teils Z statt Wanne, 2°/5° Flachstahl), seitliche Stecknasen sind in der Außenkontur. Dicke Platten mit Senkungen sind Bleche (vorher Frästeil), ein C-Halter mit eingerollten Enden ist ein Kantteil "
     "(vorher Sonderprofil), ein warmgewalzter Winkel mit ganz gerundeten Schenkelenden ist ein L-Profil (vorher offenes "
     "Sonderprofil, nicht kalkuliert). "
     "Kantteile mit <b>eingeprägten Taschen</b> sind Kantteile (vorher kein Zuschnitt), die Prägung ist im Zuschnitt "
     "geschlossen. <b>IGES-Import</b> ([[step]]): .igs/.iges gehen überall wie STEP, Flächen werden genäht, "
     "Biegungen und Bohrungen echt erkannt. <b>Fehler behoben</b>: große Baugruppen (z. B. Palettenwagen, "
     "Formenregal) brachen beim Import ab.",
     "IGES-Import; Kantteile: Ausschnitt über der Biegung richtig abgewickelt, Ellipsen, Prägungen"],
    ["0.9.262", "<b>Fehler behoben</b> im Fenster STEP-Import prüfen: Eine <b>Regel des Kunden</b> ([[profil_regeln]]) "
     "mit anderer Profilform (z. B. Quadrat- statt Rechteckrohr) ließ beim Zurückstellen auf das gemessene Profil die "
     "Form der Regel stehen; die Position bekam dann den Hinweis <i>Profil fehlt in Stammdaten</i> und neu gerechnete "
     "Enden mit kürzerem Schneidweg als in der STEP. Jetzt gilt wieder die gemessene Form, das Teil wird genau wie ohne "
     "Regel übernommen. Der Haken <b>Nur zu prüfende</b> ([[erkennung_ampel]]) geht von selbst aus, wenn nichts mehr "
     "zu prüfen ist (vorher blieb die Liste leer).",
     "Fehler behoben: Regel des Kunden zurückstellen, Haken Nur zu prüfende"],
    ["0.9.261", "<b>Regeln des Kunden</b> ([[profil_regeln]]): wählt man im STEP-Import für ein Teil ein anderes Profil "
     "als das gemessene, gilt das beim nächsten Import desselben Kunden automatisch für alle Teile mit diesem "
     "gemessenen Profil (gelb mit Hinweis <i>Regel des Kunden</i>; das gemessene Profil wählen stellt zurück und "
     "löscht die Regel). Der <b>Zeitwächter</b> ([[zeitwaechter]]) schreibt jetzt auch den Arbeitsspeicher mit, das "
     "Support-Paket nennt den höchsten Stand. Intern: Prüfsammlung für echte STEP-Dateien und gleich lange Testteile.",
     "Regeln des Kunden aus Profil-Korrekturen, Arbeitsspeicher im Zeitwächter"],
    ["0.9.260", "<b>Ampel nach dem STEP-Import</b> ([[erkennung_ampel]]): im Fenster STEP-Import prüfen zeigt ein "
     "Farbpunkt je Teil, wie sicher Art, Profil und Konturen erkannt sind (grün sicher, gelb prüfen, rot nicht "
     "übernehmbar), mit Grund im Tooltip, Zusammenfassung unter der Liste und Haken <i>Nur zu prüfende</i>. "
     "<b>Startseite</b>: <i>N Fehler seit gestern</i> mit Knopf <i>Support-Paket …</i> und, sobald genug "
     "Nachkalkulationen da sind, <i>Laserzeit Ist gegen Soll</i> je Maschine. <b>Referenzangebote</b> "
     "([[referenzangebote]]): bis zu fünf Angebote festhalten (<i>Ausgaben</i>) und nach einem Update unter "
     "<i>Hilfe → Referenzangebote prüfen …</i> nachrechnen. Die automatischen Tests laufen in drei Teilen "
     "gleichzeitig (schneller zum Update).",
     "Ampel nach dem STEP-Import, Fehler und Laserzeit auf der Startseite, Referenzangebote"],
    ["0.9.259", "<b>Mehr Platz für die Positionsliste</b> ([[mehr_platz]]): auf einem Laptop (1366 × 768) "
     "13 statt 9 sichtbare Zeilen. Angebotskopf, Kalkulation und Fracht stehen zugeklappt in einer Zeile, die "
     "Knopfleiste passt in eine Zeile (Ablagefeld <i>STEP / DXF</i>). <b>»</b> im Titel klappt die Übersicht ein; "
     "rechts bleibt ein schmaler Streifen mit Farbpunkt und Verkaufspreis, <b>«</b> oder ein Klick holt sie zurück "
     "(gemerkt). <b>Spalten-Ansichten</b> ([[spalten_ansichten]]): über der Liste <i>Alle · Erfassen · Prüfen · "
     "Preis</i> zeigen nur die Spalten für den Arbeitsschritt; <i>STEP-Werte</i> und <i>Berechnete Werte</i> stehen "
     "jetzt im Menü <i>Weitere Spalten</i>. <b>Nichts doppelt</b>: Meldungen nur in der Einblendung, der grüne Kasten <i>Optimierung "
     "abgeschlossen</i> entfällt (Schrittanzeige), <i>▸ Alle zuklappen</i> kürzer, <i>Angebots-Check …</i> im Menü "
     "Ausgaben nur bei eingeklappter Übersicht, <i>Arbeitsgänge vorschlagen …</i> nicht mehr im Rechtsklick.",
     "Mehr Platz: Kopf und Knopfleiste je eine Zeile, Übersicht einklappbar, Spalten-Ansichten, nichts doppelt"],
    ["0.9.258", "<b>Zeitwächter</b> ([[zeitwaechter]]): jede Stelle, an der das Programm länger als 0,5 s nicht "
     "reagiert, steht mit Dauer, Ort und der Bedienung davor in <i>Daten/Protokoll/tempo.log</i>. Das "
     "<b>Support-Paket</b> enthält die Datei und eine Zusammenfassung der häufigsten langsamen Stellen. Die "
     "automatische Prüfung achtet jetzt darauf, dass eine Eingabe im Angebot nie neu optimiert und die Kalkulation "
     "nur einmal rechnet. Dazu <b>schneller</b>: die Anzeige nach jeder Änderung spart die Schnittplan-Auswertung je "
     "Gruppe, die Prüfung gleicher Spalten und bei Angeboten ohne Fracht die Positionswerte (500 Positionen: Zelle "
     "ändern 0,83 → 0,73 s), der Reiter Nachkalkulation rechnet die Kalkulation einmal statt dreimal.",
     "Zeitwächter: langsame Schritte im Protokoll und im Support-Paket; Anzeige nach Änderungen schneller"],
    ["0.9.257", "<b>Wieder schneller</b> ([[tempo_0411]]): Seit 0.9.235 rechnete jede Änderung im Angebot deutlich mehr "
     "als nötig. Die Suche nach Wiederholteilen lief nach jeder Änderung neu, sogar bei einer Stückzahl, und doppelt; "
     "jetzt nur noch, wenn sich andere Angebote oder Artikelnummer, Profil, Werkstoff, Länge oder Konturen ändern, "
     "und sie vergleicht nur Teile mit passender Länge. Der Angebots-Check in der Übersicht rechnet Maschinenvergleich "
     "und Kalkulationsbasis erst nach etwa 1 s Ruhe (der Check vor dem PDF immer sofort). Der Grundwerte-Check nutzt "
     "die schon gerechnete Kalkulation, "
     "der Vorgang wird ohne das ganze Angebot gelesen. Im gemeinsamen Ordner verglich die Suche nach Konfliktkopien "
     "jede Datei mit jeder (bei 1.000 Nummern-Dateien rund 7 s, zweimal bei jedem Schreiben nach einer Änderung); "
     "jetzt Bruchteile einer Sekunde. Gemessen: Stückzahl ändern bei 200 Angeboten 0,5 s statt 2,0 s, Angebot öffnen "
     "0,9 s statt 1,4 s. Alle Ergebnisse bleiben gleich.",
     "Wieder schneller: Ändern im Angebot, Öffnen, Schreiben in den gemeinsamen Ordner"],
    ["0.9.256", "<b>Einzelteile aufgeräumt</b> ([[saetze_abheben]]): Einzelteile stehen unter einem grauen Band "
     "<i>Einzelteile</i> mit Positionen, Stück, Gewicht, Preis und offenen Vorschlägen; zugeklappte Sätze, Baugruppen "
     "und Einzelteile sind nur noch das Band, der Status zeigt nur sein Symbol, der Zeilenkopf keine zweite Nummer. "
     "<b>Vorschläge für alle Teile</b> ([[zusatz_erkennen]]): der gelbe Knopf übernimmt oder lehnt jede "
     "Zusatzarbeit für alle Teile auf einmal ab, ✓/✗ direkt in der Zelle, <i>Einzeln prüfen</i> zeigt nur offene Punkte. "
     "<b>✓/✗ für jede Zusatzarbeit</b> ([[zusatz_unterzeilen]]): in den Zeilen unter der Position bestätigen oder "
     "entfernen, auch Gewinde; offene Gewinde, Senkungen und Flowdrill aus der STEP bestätigen oder ablehnen, einzeln "
     "oder für alle Teile.",
     "Einzelteile mit Band; Zusatzarbeiten, Gewinde und Bohrungen für alle Teile bestätigen oder ablehnen"],
    ["0.9.255", "<b>Schweißbaugruppen</b> ([[vorkalkulation_baugruppe]]): Außennähte (Stumpf- und Ecknaht) bekommen "
     "in der Vorkalkulation immer mindestens <i>Naht verschleifen</i>, Kehlnähte in der Innenecke nicht. Scheitert "
     "die STEP-Messung an einem Teilepaar, bleiben die übrigen Nahtkandidaten erhalten (vorher gingen alle verloren, "
     "auch bei Unterbaugruppen), mit Hinweis <i>Nahtkandidaten unvollständig</i>. Gleiche Teile in mehreren "
     "Unterbaugruppen bekommen beim STEP-Import je Unterbaugruppe eine eigene Position, statt alle direkt an der "
     "Baugruppe zu hängen.",
     "Außennähte immer verschleifen; gleiche Teile je Unterbaugruppe eine Position; Nahtkandidaten robuster"],
    ["0.9.254", "<b>Art immer wählbar: Blech, Rohr/Profil oder Dreh-/Frästeil</b> ([[art_auswahl]]): kurze dicke "
     "Kantteile (z. B. Winkel 40 × 40 × 8 mit Biegeradius) wurden als Frästeil erkannt, die Biegeradien zählten sogar "
     "als Bohrungen. Jetzt entscheidet eine zentrale Regelliste die Art und nennt den Grund in der Hinweisspalte; ein "
     "Kantteil mit Biegeradien wird nie Frästeil. Jedes Teil wird in allen drei Arten gemessen, die Spalte Art im "
     "Prüfdialog bietet immer alle drei an (nicht messbare ausgegraut mit Grund), Preis und 3D rechnen sofort neu "
     "(Dreh-/Frästeile goldgelb). Die Wahl merkt sich das Programm für das gleiche Teil. Nach dem Übernehmen: "
     "Rechtsklick bzw. Knopf in den Editoren <i>Art ändern …</i>. Dazu: <b>Richtpreis Dreh-/Frästeil "
     "überschreiben</b> wie beim Blech ([[drehfraes_richtpreis]]) mit eigenen Werten je Teil, und der Editor zeigt "
     "das Teil <b>in 3D wie in der STEP</b> (echte Form und Lage, goldgelb).",
     "Art Blech / Rohr / Dreh-Frästeil immer wählbar, Kantteile nie Frästeil, Richtpreis Dreh-/Frästeil überschreibbar, Dreh-/Frästeil-Editor mit 3D wie STEP"],
    ["0.9.253", "<b>Sätze übersichtlicher</b> ([[saetze_abheben]]): jeder Satz und jede Schweißbaugruppe hat ein "
     "<b>Kopfband</b> mit Anzahl, Teilen, Fläche, Gewicht und Preis je Satz. Klick aufs Band markiert den ganzen Satz, "
     "Doppelklick öffnet <i>Satz bearbeiten</i>. Jeder Satz hat eine eigene, kräftigere Farbe (sechs Farben reihum statt "
     "zwei blasser). Die Spalte Satz ist ausgeblendet (über Weitere Spalten), Status <i>OK</i> nur als Häkchen, "
     "Positionsart nur bei Bedarf, und der Knopf <b>Übersicht</b> blendet die rechte Spalte aus.",
     "Sätze mit Kopfband, Summen und eigener Farbe; Übersicht ausblendbar"],
    ["0.9.252", "<b>Zusatzarbeit für ganzen Satz repariert</b> ([[zusatz_satz]]): Rechtsklick auf eine "
     "Schweißbaugruppe oder eines ihrer Einzelteile brachte bisher die Meldung „Bitte eine Position markieren, die in "
     "einem Satz steht“. Jetzt öffnet sich das Fenster für alle Einzelteile der Baugruppe (Stück je Baugruppe, Fläche "
     "und Gewicht je Baugruppe). Die Kopfzeile eines zugeklappten Satzes steht bei <i>Zusatzarbeiten …</i> für den "
     "ganzen Satz, und im Reiter <i>Kalkulation</i> gibt es jetzt ein Rechtsklick-Menü.",
     "Zusatzarbeit für ganzen Satz auch bei Schweißbaugruppen, zugeklappten Sätzen und in der Kalkulation"],
    ["0.9.251", "<b>Gewinde aus dem Blech-Editor</b> ([[blech_richtwerte]]): Bohrungen, die im Blech-Editor die "
     "Ausführung <i>Gewinde schneiden</i> haben, kommen beim Übernehmen bestätigt ins Bohrbild der Position und kosten "
     "€ je Stück aus Einstellungen › Gewinde zusätzlich zum Blech-EK (nicht im Richtpreis). Vorher wurden sie nur "
     "gezählt und nicht berechnet.",
     "Bleche: im Editor gewählte Gewinde werden berechnet"],
    ["0.9.250", "<b>Richtpreis für Dreh- und Frästeile</b>: neue Dreh-/Frästeile aus dem STEP-Import bekommen einen "
     "geschätzten EK aus Rohling (Lagermaß, €/kg), <b>Arbeitsgängen</b> mit Zeiten aus Schnittwerten (Schruppen, "
     "Schlichten, Bohren, Einstechen, Planfräsen, Taschen …), Rüsten und Programmieren auf die Stückzahl verteilt, "
     "Zusätzen €/Stück und Aufschlag des Lieferanten, mit Hinweis <i>Fremdangebot einholen</i>. "
     "<b>Machbarkeitsprüfung</b> als Ampel (tiefe Bohrung, schlankes Teil, dünne Wand, kleiner Innenradius, tiefe "
     "Tasche, Maschinengröße) und <b>Skizze</b> Rohling/Fertigteil im Dialog <i>Richtpreis Dreh-/Frästeil …</i>; "
     "Zeiten von Hand änderbar, Staffeln rechnen je Stufe neu; Werte unter Einstellungen → Dreh- und Frästeile "
     "([[drehfraes_richtpreis]]). Neu <b>Fräsen nach Bearbeitung …</b> (Rechtsklick): Teil oder Schweißbaugruppe "
     "danach planfräsen, bohren, Gewinde, reiben, Taschen; Preis je Stück als Zusatzarbeit, eigene Maschine oder "
     "Lohnfertiger ([[fraesen_nach]]). STEP-Import erkennt jetzt auch <b>Flansche mit Lochkreis</b>, <b>Ringe mit "
     "Lasche</b> und <b>gebohrte Verteilerblöcke</b> als Dreh-/Frästeil; Messing CW…; Rohling bei Alu/Messing als "
     "Rund-/Flachmaterial. Eigene Tabelle <b>Dreh-/Fräs-Werkstoffe</b> (Gruppe, Dichte, Stangenpreis €/kg, "
     "Zerspanbarkeit %) wie bei den Blechen ([[drehfraes_werkstoffe]]).",
     "Richtpreis für Dreh-/Frästeile mit Arbeitsgängen, Machbarkeit und Skizze; Fräsen nach Bearbeitung"],
    ["0.9.249", "STEP-Import: <b>Dreh- und Frästeile</b> (Welle mit Absätzen, Bolzen mit Einstich oder Fase, Buchse, "
     "Block mit Tasche, ausgefräster Winkel) werden erkannt und <b>Zukaufteile</b> ohne EK statt gelaserter Rohre "
     "oder Profile, mit Kategorie Drehteile bzw. Frästeile; gleiche Teile aus früheren Anfragen nehmen den vorhandenen "
     "Artikel ([[drehfraesteile]]). <b>Bleche</b>: dicke schmale flache Teile sind jetzt auch Bleche, Flachstahl steht "
     "nur noch zur Wahl, wenn die Größe passt; der <b>Werkstoff</b> der Bleche passt sich den Rohren der Datei an, "
     "sonst S235 ([[bleche]]). <b>Kantteile mit Biegeradien</b> sind Blech gekantet, außer ihre Maße sind ein "
     "<b>Standard-Kantprofil</b>: U-Stahl (rund-/scharfkantig nach unserer Liste), Kant-C und Kant-L stehen jetzt in "
     "den Stammdaten ([[profile]]). Ein offen gezeichnetes Rohr gilt nur mit ganzen Außenmaßen als Rohr, "
     "wenn das Rohr genau so groß ist wie das Teil, ein C mit Lippen nur bis 20 mm Schlitz; sonst Kantteil, das Rohr in "
     "der Spalte Art wählbar ([[offene_rohre]]). <b>Kantteile</b>: Hut, Z, Dachwinkel, Sicke, Saum und mehrachsige "
     "Halter sicher Blech gekantet, Grund in der Hinweisspalte, Abwicklung schräg im Raum richtig. <b>Winkel</b>: "
     "mit Biegeradius (außen = innen + Dicke) immer Kantteil, scharfkantig oder nur innen Radius immer L-Profil; "
     "die 3D-Ansicht zeigt die gewählte Art (Kantteil blau, Profil mit Anfangs-/Endschnitt). <b>Zukaufteile</b> im Import nur bei Schweißbaugruppe angehakt, sonst von Hand; "
     "im Fenster Satz bearbeiten <b>Einkauf je Satz</b> für Bleche, Vollmaterial und Dreh-/Frästeile, nach Gewicht "
     "umgelegt ([[satz_bearbeiten]]). Sicherere Erkennung: Rolle mit Radius, Flansch mit Absatz, Teile schräg im Raum, "
     "gleichschenkliger Kant-Winkel; eine Testreihe mit über 50 gebauten Teilen prüft das.",
     "Dreh- und Frästeile als Zukauf, Kantprofile Standard, Zukauf-Haken, Einkauf je Satz"],
    ["0.9.248", "<b>Automationen</b> ([[automatik]]): Neue Anfragen werden im Hintergrund <b>vorgemessen</b> (Teile, "
     "Profile, Richtpreis) und stehen nach einer <b>Ampel</b> für die Antwortfrist sortiert. <b>Nachträge</b> legt das "
     "Programm selbst in den Angebotsordner (gelbe Leiste <i>Übernehmen</i> im Angebot), <b>Bestellungen</b> erkennt es "
     "und gleicht sie mit dem Angebot ab (<i>Bestellung prüfen …</i>), <b>Wiederholanfragen</b> ohne STEP werden aus "
     "dem Teilekatalog ein neues Angebot, fehlende Kundendaten kommen aus der Signatur. <b>Auftrag starten</b>: "
     "Häkchen im Fenster Beauftragt für AB, Materialbestellung, Werkstattpapiere, CAM und Etiketten. "
     "<b>Lieferantenantwort einlesen</b> (Mail/PDF), <b>Material bestellen</b> beim gewählten Lieferanten mit "
     "Wareneingang auf der Startseite, <b>Preiswächter</b> für offene Angebote, <b>Nachkalkulation vorbelegt</b> beim "
     "Versand. Beim Angebot: <b>Übernehmen und fertigstellen</b> (PDF, Outlook-Antwort, Verschickt, Wiedervorlage, "
     "nächste Anfrage), günstigste Maschine, Lieferzeit nach Auslastung, Beistellung und Oberfläche aus der Mail, "
     "Rückfrage vorbereitet, Lernen aus Nacharbeit, Anfragen automatisch zuweisen. Alles steht unter <i>Datei → "
     "Automatik-Protokoll …</i> und lässt sich zurücknehmen.",
     "Automationen: Anfragen vormessen und Ampel, Nachtrag/Bestellung zuordnen, Auftrag starten, Angebot fertigstellen"],
    ["0.9.247", "<b>Weitere Zusatzarbeiten rund um den Rohrlaser</b> ([[zusatz_rohrlaser]]) fest in der Auswahl, mit "
     "Beispielpreis und Erkennungswörtern: Innengrat entfernen, Schweißfase anfasen, Schlacke/Spritzer innen "
     "entfernen, <b>Trennmittel innen</b> gegen Spritzer, Richten, <b>Drehen/Fräsen</b>, <b>Brünieren</b>, "
     "Ölen/Konservieren, Grundieren, Endkappen/Stopfen einsetzen, Einpressmuttern setzen, Etikettieren/Beschriften, "
     "Erstmusterprüfbericht und Prüfbericht 3.1. Bestehende Dateien bekommen sie einmalig dazu.",
     "14 weitere Zusatzarbeiten (u. a. Brünieren, Trennmittel innen, Drehen/Fräsen)"],
    ["0.9.246", "Sätze und Schweißbaugruppen übersichtlicher: Schweißbaugruppen sind <b>grün</b> hinterlegt (⚙ Name · "
     "Anzahl in der Spalte Satz), die <b>Kalkulation</b> steht in der Reihenfolge der Positionsliste mit Baugruppe "
     "und Einzelteilen darunter und lässt sich am Zeilenkopf zuklappen, <b>Alle Gruppen zuklappen</b> klappt alle "
     "Sätze und Baugruppen auf eine Zeile (je Angebot gemerkt) ([[saetze_abheben]]). Der Status steht in einer Zeile, "
     "die Unterzeile <i>Programmieren</i> nur noch mit echten Arbeitsschritten. Die Übersicht rechts schneidet "
     "Beträge bei schmalem Fenster nicht mehr ab, die Balken <i>Kosten je Baugruppe</i> überlappen nicht mehr. Im "
     "Editor der Schweißbaugruppe zeigt die Teileliste nur die Teile der Baugruppe (<b>Alle Positionen zeigen</b>, "
     "Suche), die Nahtgruppen haben eine Spalte <b>Rechenweg</b>, und die <b>Vorkalkulation automatisch</b> "
     "(Heftpunkte, Positionieren, Wenden) ist jetzt Vorgabe ([[schweissbaugruppe]]). Nahtlänge genauer: aus STEP "
     "zählen zwei parallele Rohre nur die Längsnähte, ein Rohr, das über ein schmaleres Rohr übersteht, nur die "
     "aufliegenden Wände, eine Lasche ohne Stirnseiten (Spalte <i>Aufteilung der Länge</i>); ohne STEP rechnet "
     "<b>Länge aus</b> die Länge aus einem Teil (rundum, Längsnaht, 2 Seiten); neue Spalte <b>geschweißt %</b> für "
     "Stichnähte. <b>Positionieren</b> nach Stückgewicht (Basisteil = schwerstes Teil, Faktor bis 1, 5, 20 kg, "
     "darüber Kran; Richtwerte laden) ([[naht_laenge]]).",
     "Sätze/Baugruppen grün und zuklappbar, Kalkulation gruppiert, Rechenweg Naht, Nahtlänge genauer, Stichnaht, "
     "Positionieren nach Gewicht"],
    ["0.9.245", "<b>Bleche mit Richtwerten, die man ändern kann</b> ([[blech_richtwerte]]): Der Blech-Editor zeigt "
     "Gewicht, Material, €/kg, Schneidweg, Einstiche, Laserzeit, Stundensatz, Kantungen, Rüsten und Aufschlag als "
     "Tabelle; ein <i>eigener Wert</i> gilt nur für dieses Teil (↺ zurück), der Richtpreis wird immer daraus "
     "berechnet. Bleche aus der STEP rechnen mit Gewicht aus dem Volumen und dem gemessenen Schneidweg. Neue Spalte "
     "<b>EK Blech</b> im Angebot: Angebotspreis des Lieferanten per Klick eintragen, er gilt statt des Richtpreises "
     "(leer = Richtpreis). <b>Tafelbelegung</b> als Bild im Editor und gemeinsam je Werkstoff/Dicke in der neuen "
     "Übersicht <i>Bleche</i> (nur Ansicht). Prüfdialog zeigt Gewicht und Richtpreis je Blech. Innenkonturen rot auf der Tafelbelegung. <b>Gewinde in "
     "Blechen</b>: Kernlöcher aus der STEP werden Gewinde-Vorschläge (Bohrungen prüfen); bestätigt kosten sie € je "
     "Stück aus Einstellungen › Gewinde zusätzlich zum Blech-EK.",
     "Bleche: Richtwerte änderbar, Angebotspreis per Klick, Tafelbelegung als Bild, Gewinde erkannt"],
    ["0.9.244", "<b>Bohrungsart nachträglich ändern</b>: In <i>Bohrungen prüfen</i> hat jede Bohrung die Spalte "
     "<b>Ausführung</b> (Gewinde schneiden, Flowdrill + Gewinde formen, Einnietmutter, Senkung, Bohren, nur lasern) "
     "mit ★-Vorschlag nach Gewindegröße, Wandstärke und Werkstoff und dem Grund (z. B. „Wand 2 mm = 1,6 Gänge M8 – "
     "zu wenig“). Laser-Ø, Schneidweg, Einstiche, Gewinde und Zusatzarbeiten (€/Stück) folgen der Ausführung; die "
     "STEP-Kontur bleibt (Hinweis „weicht von STEP ab“). <b>Alle M8 → …</b> und <b>★ Vorschläge übernehmen</b>, auch "
     "für das ganze Angebot; in allen Editoren als Eigenschaft <i>Ausführung</i>, beim Blech die Arbeit im "
     "Richtpreis ([[bohrung_ausfuehrung]]).",
     "Bohrungsart ändern (Gewinde ↔ Flowdrill ↔ Einnietmutter …) mit ★-Vorschlägen"],
    ["0.9.243", "<b>Auf Ursprung zurücksetzen</b> in allen Editoren: Rohr- und Blech-Editor haben im Menüband neben "
     "Rückgängig den Knopf <b>Zurücksetzen</b> mit <i>Alles wie beim Öffnen</i> und <i>Alles wie aus STEP/DXF "
     "importiert</i> (auch gelöschte Konturen kommen zurück); dasselbe im Editor der Schweißbaugruppe und im Fenster "
     "Satz in 3D. Mit Rückfrage, Strg+Z holt den Stand davor. Den Importstand merkt sich die Position ab jetzt beim "
     "Einlesen ([[teile_editor]], [[baugruppe_ursprung]]).",
     "Zurücksetzen auf Ursprung (wie beim Öffnen / wie aus STEP) in allen Editoren"],
    ["0.9.242", "<b>Zusatzarbeit für ganzen Satz</b> ([[zusatz_satz]]): Rechtsklick auf eine Position eines Satzes → "
     "<i>Zusatzarbeit für ganzen Satz …</i> belegt alle Positionen des Satzes auf einmal, z. B. mit Pulverbeschichten "
     "oder Verzinken. Das Fenster und der Tooltip der Spalte Satz zeigen <b>Fläche (m²) und Gewicht (kg) je Satz</b> "
     "und für alle Sätze, die Tabelle € je Satz. Gerechnet wird weiter je Teil (Summe gleich). <b>Bleche</b> haben "
     "beim Pulverbeschichten jetzt ihre Fläche (beide Seiten ohne Löcher) statt 0 m².",
     "Zusatzarbeit für ganzen Satz mit Fläche und Gewicht je Satz; Bleche mit Fläche beim Pulvern"],
    ["0.9.241", "<b>Angebote vergleichen</b> ([[angebotsvergleich]]): unter <i>Datei → Angebote vergleichen …</i> oder "
                "mit zwei markierten Angeboten in der Angebotsliste (rechte Maustaste → <i>Vergleichen …</i>) zwei "
                "Angebote Position für Position gegenüberstellen. Quellen: Angebote aus der Liste, der eigene "
                "CSV-Export (auch als ZIP) oder eine fremde CSV, z. B. ein Konkurrenz- oder Lieferantenangebot, mit "
                "Spaltenzuordnung, die sich je Quelle als Vorlage speichern lässt. Zuordnung der Positionen über "
                "Artikelnummer, Bezeichnung mit Abmessung und Länge oder Position, der Rest von Hand. Differenz B − A "
                "je Stück, in % und auf die Mengen von A, Hinweise zu Menge, Werkstoff, Länge, Zeit, Herstellkosten "
                "und Marge; markiert ab 5 % oder 50 € (Einstellungen → Automatik und Prüfung). Ausgabe als PDF und "
                "CSV; in den Angeboten wird nichts gespeichert. Abschaltbar unter Einstellungen → Funktionen.",
     "Angebote vergleichen: zwei Angebote aus Liste oder CSV Position für Position, mit PDF und CSV"],
    ["0.9.240", "<b>STEP-Import: Enden mit Hinterschnitt</b> ([[schneidweg_rechner]]): T-Schlitz, Schlüsselloch-Schlitz, "
     "Schwalbenschwanz, Haken und Bohrungen halb über das Ende stehen jetzt genau wie in der STEP im Editor (vorher "
     "0,4 bis 3 mm daneben). Eine Bohrung bis an die Rundung oder in einer dichten Lochreihe (Steg 0,5 mm) wurde als "
     "Fließloch mit Schnittlänge 0 erkannt – jetzt gelaserte Bohrung bzw. Sonderkontur.",
     "STEP: Enden mit Hinterschnitt wie STEP, Bohrung an der Rundung kein Fließloch mehr"],
    ["0.9.239", "STEP-Import aus einer E-Mail mit <b>vielen Teilen</b>: Die PDFs der Anfrage stehen im Prüfdialog ab vier "
     "Dateien in <b>einer Zeile</b> (<i>26 PDF-Dateien: 1 mit Formular, 25 Zeichnungen</i>), <b>Einzeln anzeigen</b> "
     "klappt sie mit Bildlauf auf. Die Teileliste mit ihren Auswahlfeldern bleibt immer mindestens acht Zeilen hoch, "
     "das Fenster passt auf 1366×768 ([[anfragen]]). Steht <i>Satz</i> bzw. <i>geschweißt</i>/<i>SBG</i> im "
     "Datei- oder Baugruppennamen der STEP, sind <b>Als Satz</b> bzw. <b>als Schweißbaugruppe</b> schon gewählt "
     "(abwählbar, [[step_satz]]). <b>Zeichnungen</b>: Gewinde (<i>4x M8</i>), Flowdrill, Einnietmuttern, Senkungen "
     "und Blindniete werden mit Anzahl aus dem Zeichnungstext gelesen; Gewinde/Flowdrill hängen sich gelb an die "
     "passende Bohrung (Bohrungen prüfen), Einnietmuttern und Zusatzarbeiten-Wörter werden Vorschläge, Abweichungen "
     "zum STEP ein Hinweis ([[anfragen]]).",
     "Prüfdialog bei vielen Teilen/PDFs übersichtlich; Satz/Schweißbaugruppe am Namen vorgewählt; Gewinde, "
     "Flowdrill, Nieten aus der Zeichnung"],
    ["0.9.238", "<b>STEP-Import: jede Kontur wie in der STEP</b> ([[schneidweg_rechner]]): Jede Bohrung, jedes "
     "Langloch und Rechteck wird gegen den gemessenen Umriss geprüft und sonst eine Sonderkontur mit dem Umriss der "
     "STEP. Zwei überlappende Bohrungen gleichen Ø (lagen als eine Bohrung bis 3 mm daneben), Bohrungen auf der "
     "Rundung von Quadrat-/Rechteckrohren (0,9 mm) und Sechskante in Flachstahl/Winkel (wurden Langloch) stimmen "
     "jetzt. <b>Bleche</b>: Rechteck mit Eckradius bekommt den Radius, Rechteck mit Fasen wird Polygon, Polygone "
     "auf 0,02 mm, Lage auf 0,01 mm, keine Kontur geht verloren, neue <i>Blech-Gegenprobe</i> mit Hinweis.",
     "STEP: jede Kontur gegen den Umriss geprüft (Doppelbohrung, Bohrung auf Rundung, Bleche mit Radius/Fasen)"],
    ["0.9.237", "<b>Zusatzarbeiten erkennen und wählen</b>: Jede Zusatzarbeit hat Erkennungswörter (z. B. „verzinkt; "
     "fvz; tZn“). Stehen sie in Bezeichnung, Artikelnummer, STEP-Name, Anfrage-Mail oder Zeichnung, erscheint "
     "gelb „＋ Feuerverzinken ?“ in der Positionsliste; der gelbe Knopf übernimmt alle oder einzeln, RAL-Farbe als Text "
     "([[zusatz_erkennen]]). Neues <b>Auswahlfenster</b> mit Suche, Häkchen, Gruppen (häufig, beim Kunden, Kategorie), "
     "€ je Teil und ohne Doppel; <b>Rechtsklick → Zusatzarbeit hinzufügen</b> mit den häufigsten. <b>＋ Neue "
     "Zusatzarbeit …</b> als Kurzformular mit Vorlagen (Eloxieren, Richten, Prüfbericht 3.1 …): Admin legt sie in den "
     "Einstellungen an, sonst gilt sie nur in diesem Angebot und der Admin übernimmt sie später ([[zusatz_neu]]). "
     "<b>Einnietmuttern</b>: Sechskantlöcher und Senkungen im Teil schlagen <i>Einnietmuttern setzen</i> mit der "
     "Anzahl je Teil vor.",
     "Zusatzarbeiten erkennen (gelbe Vorschläge, Einnietmuttern aus Sechskantlöchern/Senkungen), neues "
     "Auswahlfenster, Schnellmenü, Kurzformular mit Vorlagen"],
    ["0.9.236", "Prüfung der Kalkulationsbasis: <b>Grundwerte prüfen …</b> unter Stammdaten → Maschinen und im "
     "Angebots-Check zeigt leere Nebenzeiten, Beispiel-Stundensätze und doppelt gezählte Zuschläge mit der Wirkung in € "
     "([[kalkulationsbasis]]). <b>Schneiddaten</b> zwischen zwei Wandstufen werden interpoliert (2,6 mm nicht mehr mit "
     "den 3-mm-Werten). <b>Wiederholteile</b> mit Programm rechnen nur 1 min Programmierung. Neu einstellbar: weniger "
     "Rüstzeit, wenn sich nur die Wand ändert, <b>Gewinn auf Material</b> getrennt, mittlere Last für den Strom im "
     "ermittelten Stundensatz. Ausschuss rechnet im Hundert. Festgeschriebene Angebote bleiben unverändert.",
     "Grundwerte prüfen, Schneiddaten interpoliert, Wiederholteile, Gewinn auf Material"],
    ["0.9.235", "Weitere Vorschläge für Kalkulation und Ablauf: <b>Maschinen vergleichen</b> im Kopf "
     "([[maschinen_vergleich]]), <b>Sperrtage je Maschine</b> ([[sperrtage]]), <b>Fassungsvergleich</b> "
     "([[fassung_vergleich]]), <b>Teilekatalog je Kunde</b> ([[teilekatalog]]). <b>Preisregeln</b> (alle aus, bis man "
     "sie einschaltet): Runden von Stück- oder Gesamtpreis, Kundenkonditionen Rabatt, frachtfrei ab Warenwert und "
     "Mindestauftragswert, Verpackung aus den Stammdaten, Finanzierung über das Zahlungsziel ([[preisregeln]]), "
     "Neuteil-Zuschlag und mannlose Laufzeit je Maschine ([[neuteil_mannlos]]). <b>Preisuntergrenze und Zielpreis "
     "rückwärts</b> ([[zielpreis]]), Hinweise zu Auslastung und Marktpreis aus Absagen ([[kalk_hinweise]]), "
     "<b>Vier-Augen-Freigabe</b> ([[freigabe]]), <b>Rückfrage an Kunden</b> ([[rueckfrage]]), <b>Positionsvorlagen</b> "
     "([[positionsvorlagen]]), <b>Offene Angebote prüfen</b> und <b>Monatsbericht</b> ([[offene_pruefen]]), "
     "<b>Lieferantenangebote</b> mit Bewertung ([[lieferantenangebote]]), <b>Lieferschein</b> mit Teillieferung und "
     "Werkszeugnissen ([[lieferschein]]), <b>Laserzeit per Scan</b> für die Nachkalkulation ([[laserzeit_scan]]).",
     "Maschinenvergleich, Preisregeln, Zielpreis, Freigabe, Rückfrage, Vorlagen, Lieferschein, Lieferantenangebote, "
     "Scan-Zeit"],
    ["0.9.234", "Neun Verbesserungen für Kalkulation und System: <b>Gleitklausel Material</b> bei Abruf-Angeboten "
     "([[gleitklausel]]): festgeschriebene gegen aktuelle Materialpreise, ab ±5 % fällig, nur Material gleitet, "
     "Übernehmen mit Vermerk im Versandverlauf. <b>Eilzuschlag</b> ([[eilzuschlag]]): Feld im Kopf und Vorschlag aus "
     "<i>Termin prüfen …</i> nach Arbeitstagen zu früh (15 %/30 %). <b>CO₂-Bilanz</b> intern im Preisaufbau und "
     "Kalkulations-PDF ([[co2_bilanz]], Funktion, Vorgabe aus). <b>Wiederholteile</b> zeigen, wie der letzte "
     "Auftrag lief, der Angebots-Check weist auf große Abweichungen hin ([[wiederholteil_nachkalk]]). "
     "<b>Ertrag je Laserstunde je Kunde</b> in der Angebots-Auswertung ([[ertrag_laserstunde]]). <b>Prüfplan / "
     "Messprotokoll</b> als PDF mit ISO 2768 und Zusatzarbeit Erstmusterprüfung ([[pruefplan]]). <b>Support-Paket</b> "
     "als ZIP ([[support_paket]]). <b>Datenschutz</b>: Datenauskunft als PDF, Kunden anonymisieren (nur Admin), "
     "Frist für abgelehnte Angebote (Vorgabe aus) ([[datenschutz]]). <b>Übergabe an CAM</b>: Ordner mit STEP je "
     "Teil, Stückliste und Schnittplan ([[cam_paket]]).",
     "Gleitklausel, Eilzuschlag, CO₂, Wiederholteil-Rückblick, Ertrag/Laserstunde, Prüfplan, Support-Paket, "
     "Datenschutz, CAM-Ordner"],
    ["0.9.233", "<b>STEP-Import: Rechteck mit Eckradius bleibt Rechteck</b> ([[schneidweg_rechner]]): Ein "
                "Rechteckausschnitt mit gerundeten Ecken (z. B. R3) kam bisher als <i>Sonderkontur</i> und war im "
                "Editor nicht mit Maßen änderbar. Jetzt wird er eine Zeile <i>Rechteck</i> mit dem Eckradius aus der "
                "gemessenen Schnittlänge, wenn der Umriss damit auf 0,05 mm wie in der STEP liegt; über eine Rohrecke "
                "bleibt er Sonderkontur. Dritte Probe mit 18 weiteren Teilen (Sechskant-, Schlüssel- und Kreuzloch, "
                "Lochkranz, Langloch über Ecke und nah am Ende, gedrehte und Freiform-STEP): alle wie in der STEP.",
     "STEP: Rechteck mit Eckradius wird Rechteck-Zeile mit Radius statt Sonderkontur"],
    ["0.9.232", "Zwei Fehler im Windows-Programm 0.9.231 behoben: <b>Etiketten mit QR-Code</b> ([[etiketten]]) brachen "
     "mit „No module named reportlab.graphics.barcode.code128“ ab, weil ein Teil der Barcode-Bausteine im "
     "Programmpaket fehlte. Der <b>STEP-Import</b> ([[step]]) brach bei Rohren mit großem rundem Loch (Durchbruch für "
     "einen Stutzen) mit „No module named numpy“ ab; die Prüfung des Durchbruchs gegen die STEP rechnet jetzt ohne "
     "numpy, genauso genau. Der Selbsttest jedes Windows-Pakets erzeugt nun ein Etiketten-PDF und importiert ein "
     "Rohr mit Stutzen-Durchbruch, ein Test prüft, dass jedes benutzte Modul im Paket ist.",
     "Etiketten mit QR-Code und STEP-Import mit Stutzen-Durchbruch: Abbrüche im Windows-Programm behoben."],
    ["0.9.231", "<b>Fehler-Durchgang</b>: Die <b>Optimierung</b> überspringt volle Stangen und schon geprüfte gleiche "
     "Teile ([[optimieren]]); der Schnittplan bleibt Stange für Stange gleich, aber große Stückzahlen gehen viel "
     "schneller (20.000 gleiche Teile vorher über 10 Minuten, jetzt unter 1 Sekunde; 6.000 gemischte Teile mit "
     "Gehrungen vorher rund 80 s, jetzt etwa 7 s). Rechtsklick unter den Positionen ohne Markierung und dann "
     "<i>Baugruppe bearbeiten …</i> zeigt einen Hinweis statt einer Fehlermeldung. <i>inf</i>, <i>nan</i> oder "
     "<i>1e999</i> in Zahlen- und Rechenfeldern werden abgelehnt ([[eingaben]]), statt einen Preis „nan“ zu "
     "ergeben.",
     "Fehler-Durchgang: Optimierung großer Stückzahlen viel schneller, zwei Abstürze behoben"],
    ["0.9.230", "<b>Gemeinsamer Ordner</b> ([[ordner_einrichten]]): rote Leiste oben, solange der Ordner nicht "
                "erreichbar ist (seit wann, Änderungen bleiben hier); ist er wieder da, gleicht das Programm gleich ab "
                "und meldet die endgültigen Nummern. <b>Datei → Arbeitsplatz einrichten (Assistent) …</b>: Ordner, "
                "Kürzel, erster Abgleich in drei Schritten. <b>Datei → Gemeinsamen Ordner umziehen …</b> (Admin): "
                "alles kopieren und prüfen, die Kollegen stellen mit einem Klick um. Schneller schreiben: unveränderte "
                "Daten bleiben liegen, nur geänderte Stammdaten-Zeilen werden neu geschrieben.",
     "Leiste bei Ordner-Ausfall; Assistent für neue Arbeitsplätze; Ordner umziehen (Admin); schneller schreiben"],
    ["0.9.229", "<b>Gleichzeitig ändern</b> ([[zeile_sperre]]): Ändert ein Kollege gerade dieselbe Stammdaten-Zeile "
                "(Kunde, Material, Preis …), fragt das Programm „Trotzdem ändern?“ (weiche Sperre, 2 Minuten nach "
                "seiner Änderung). <b>Windows-Meldung</b> unten rechts bei Übergaben, Anfragen, Notizen und fälligen "
                "Wiedervorlagen, wenn das Programm nicht vorn ist; Klick öffnet das Angebot. Abschaltbar unter "
                "Einstellungen → Mein Arbeitsplatz → Gemeinsamer Ordner.",
     "Weiche Sperre für gleichzeitig geänderte Stammdaten-Zeilen; Windows-Meldung bei Nachrichten der Kollegen"],
    ["0.9.228", "<b>Verlauf: wer hat was geändert</b> ([[aenderungsverlauf]]): <i>Vorgang → Verlauf …</i> in der "
                "Angebotsliste zeigt je Angebot, wer wann welches Feld von welchem auf welchen Wert geändert hat (Kopf, "
                "Positionen, Staffeln), über alle Arbeitsplätze im gemeinsamen Ordner; <i>Kollegen im gemeinsamen "
                "Ordner → Verlauf Stammdaten …</i> dasselbe für Kunden, Material, Preise und gemeinsame "
                "Einstellungen. <b>Alten Wert zurückholen</b> für eigene Angebote und eigene Änderungen, der Admin "
                "auch für die Stammdaten der Kollegen. Der Verlauf reicht 12 Monate zurück.",
     "Verlauf je Angebot und für Stammdaten (wer, wann, vorher, nachher); alten Wert zurückholen"],
    ["0.9.227", "<b>Angebot per E-Mail</b> ([[angebot_mail]]): <i>Ausgaben → Angebot per E-Mail …</i> erstellt das PDF "
                "und öffnet in Outlook die E-Mail an den Kunden mit Anhang, als Antwort auf die Anfrage-Mail, wenn sie "
                "im Angebotsordner liegt; Vorlagen unter Einstellungen → Angebot per E-Mail, Vermerk im Versandverlauf. "
                "<b>Termin prüfen …</b> im Angebotskopf ([[termin_auslastung]]): frühester Liefertermin nach freier "
                "Maschinenkapazität und Material-Lieferzeit, auch beim Beauftragen. <b>Schnellpreis</b> "
                "([[schnellpreis]]): Datei → Schnellpreis … (Strg+Alt+P) gibt einen Richtpreis mit kleiner Staffel "
                "für Telefonanfragen, „Als Angebot übernehmen“. <b>Laufzeit je Teil</b> in der Nachkalkulation "
                "([[laufzeit_teil]]): ergibt die Ist-Laserzeit und schlägt Vorschübe je Schneiddaten-Zeile "
                "(Werkstoff, Wandstärke) vor.",
     "Angebot per E-Mail (Outlook, Antwort auf die Anfrage); Termin nach Auslastung; Schnellpreis; Laufzeit je Teil"],
    ["0.9.226", "<b>PDF-Anfrageformular besser ausgewertet</b> ([[anfragen]]): Positionstabellen liest das Programm "
                "über die Lage der Wörter (PDF mit Text und Scan) – Menge aus der Mengenspalte, Zellen über zwei "
                "Zeilen, <i>1.000 Stk</i> = 1000, Positionsnummern und Längen nie als Menge; nennt das Formular nur "
                "<i>MG-01</i>, passt die Menge zur STEP <i>MG-01 Stiel</i> (gelb). Die <b>Anfrage-Nr.</b> steht auch "
                "in Kopftabellen oder heißt <i>Beleg-Nr.</i>, <i>Vorgang</i>, <i>Unser Zeichen</i>; ein Datum zählt "
                "nie. Neu: <b>Werkstoff je Position</b> aus dem Formular (nur eindeutig, gelb mit Quelle).",
     "PDF-Formular: Tabellen über die Lage, Anfrage-Nr. aus Kopftabellen, Werkstoff je Position"],
    ["0.9.225", "<b>U-Profile als Standard</b> ([[profile]]): Die U-Profile nach DIN 1026-1 von UPN 30x15 bis UPN 200 "
                "stehen in den Stammdaten Profile (Steg, Flansch, Normfläche und Gewicht je Meter, ohne Preis); "
                "<i>UNP 100</i> oder <i>U 100</i> beim Tippen findet UPN 100, auch in der Schnellzeile. "
                "<b>Wandstärke ändern …</b> ([[wand_aendern]]): Rechtsklick auf Positionen oder im Fenster Material "
                "…, andere Wandstärke bei gleichem Außenmaß, fehlendes Profil wird angelegt. <b>Rohrart je "
                "Abmessung</b> ([[rohrart_angebot]]): im Fenster Material … geschweißt, nahtlos, stranggepresst oder "
                "neu <i>Naht innen geschabt</i>, steht in Materialanfrage, Angebot und Werkstattpapieren.",
     "U-Profile UPN 30x15 bis 200 als Standard, Wandstärke ändern, Rohrart je Abmessung (auch Naht innen geschabt)"],
    ["0.9.224", "<b>Outlook-Import: intern weitergeleitete Mails</b> ([[anfrage_mail]]): Leitet ein Kollege eine "
                "Kundenanfrage weiter (WG:/FW:, im Text, als .msg/.eml-Anhang oder mehrfach), kommen Kunde, "
                "Ansprechpartner, Signatur (neuer Kunde mit Adresse), Anfragedatum, Staffelmengen, Zusatzarbeiten, "
                "Termin und Bemerkung aus der Mail des Kunden statt vom Kollegen; ein späterer Nachtrag direkt vom "
                "Kunden kommt dazu. Der Prüfdialog zeigt <i>Intern weitergeleitet von …</i> und die Notiz des "
                "Kollegen; ein Termin oder Werkstoff in der Notiz gilt (Hinweis auf den Kundenwert). Neu unter "
                "Einstellungen → Firma: <i>Weitere eigene E-Mail-Domains</i>; die Adressen der Arbeitsplätze im "
                "gemeinsamen Ordner zählen automatisch als intern, die eigene Firma wird nie als Kunde angelegt.",
     "Outlook-Import: intern weitergeleitete Mails erkannt, Kunde und Anfragetext vom ursprünglichen Absender"],
    ["0.9.223", "<b>STEP-Import: weitere kritische Konturen wie in der STEP</b> ([[schneidweg_rechner]]): Ein Langloch "
                "quer um ein Rundrohr stand als Rechteck im Editor (1,9 mm daneben), eine außermittige Bohrung im "
                "Rundrohr und eine Schrägbohrung in einer ebenen Wand als Kreis statt Ellipse (0,6–0,9 mm). Weicht der "
                "gemessene Umriss mehr als 0,05 mm vom Langloch, Rechteck oder Kreis ab, kommt die Zeile jetzt als "
                "<i>Sonderkontur</i> mit dem Umriss der STEP; mit 3D-Schnittbearbeitung bleibt die schräge Bohrung "
                "eine geneigte Bohrung. Ein scharfkantiges U, das so in den Stammdaten steht, bleibt auch mit "
                "Ausklinkung am Flanschende U-Profil statt Kantteil. Die <i>Gegenprobe beim Übernehmen</i> prüft "
                "jetzt auch offene Profile (L, U, C, Flachstahl). Ältere Importe: STEP neu einlesen.",
     "STEP-Import: Langloch quer im Rundrohr, außermittige und schräge Bohrungen wie STEP; Gegenprobe auch für L/U/C"],
    ["0.9.222", "<b>Mitarbeiter ausgeschieden</b> ([[mitarbeiter_ausgeschieden]]): In <i>Datei → Kollegen im "
                "gemeinsamen Ordner …</i> trägt der Admin einen Kollegen mit <b>Ausgeschieden …</b> aus: seine Angebote "
                "übernimmt der Admin oder ein Kollege (für alle oder je Angebot), sein Ordner kommt ins Archiv des "
                "gemeinsamen Ordners und wird nicht mehr gelesen; die Nummern bleiben. <b>Lizenzen der Plätze</b>: "
                "<i>Gemeinsamen Ordner prüfen</i> meldet aktive Plätze ohne gültige Lizenz und dieselbe Lizenz an "
                "mehreren Kürzeln; der Admin sieht das in der Statusleiste.",
     "Ausgeschiedene Mitarbeiter austragen (Angebote verteilen, Ordner ins Archiv); Lizenzhinweise der Plätze"],
    ["0.9.221", "<b>Kollegen im gemeinsamen Ordner</b> ([[kollegen_uebersicht]]): <i>Datei → Kollegen im gemeinsamen "
                "Ordner …</i> zeigt je Mitarbeiter, ob er gerade da ist, Rechner, Version, letzten Abgleich, Zahl der "
                "Angebote, gerade geöffnete Angebote, offene Übergaben/Notizen an ihn und seine PC-Uhr; "
                "<b>Notiz an …</b> direkt aus der Liste. <b>Schneller abgleichen</b> ([[mehrere_arbeitsplaetze]]): "
                "Ein Lebenszeichen alle 30 Sekunden zeigt den Kollegen fast sofort, wer woran arbeitet; Änderungen "
                "gehen gleich nach der Eingabe in den Ordner, der automatische Abgleich läuft jede Minute "
                "(vorher alle 2 Minuten).",
     "Übersicht der Kollegen; Lebenszeichen alle 30 s; Änderungen gleich in den Ordner; Abgleich jede Minute"],
    ["0.9.220", "<b>Gemeinsamen Ordner prüfen</b> ([[ordner_pruefen]]): <i>Datei → Gemeinsamen Ordner prüfen …</i> "
                "zeigt, ob der gemeinsame Ordner richtig arbeitet: erreichbar, Geschwindigkeit, Uhr, eigenes Kürzel, "
                "Programmversion und letzter Abgleich der Kollegen, Konfliktkopien von OneDrive/SharePoint, doppelt "
                "reservierte Nummern, abgebrochene Schreibvorgänge und vorläufige Nummern, jeweils mit <i>Was tun</i>. "
                "Eine falsch gehende PC-Uhr wird bei jedem Abgleich gegen die Uhr des Ordners gemessen und "
                "herausgerechnet, damit sie keinen Konflikt mehr falsch entscheidet. Eigene Konfliktkopien räumt der "
                "Abgleich in den lokalen Ordner Konfliktkopien. Die Statusleiste warnt bei falscher Uhr und doppelten "
                "Nummern.",
     "Gemeinsamen Ordner prüfen; falsche PC-Uhr wird herausgerechnet; Konfliktkopien aufgeräumt"],
    ["0.9.219", "<b>Anzahl Sätze und Stück je Satz ändern</b> ([[satz_bearbeiten]]): Doppelklick auf die Spalte Satz "
                "oder <i>Rechtsklick → Satz bearbeiten (Anzahl Sätze) …</i> öffnet ein Fenster mit der Anzahl Sätze "
                "(− / +) und Stück je Satz je Position; die Stückzahlen rechnen sich live mit, OK ist ein Schritt für "
                "Rückgängig. In der Liste ziehen die Spalten mit: Stück je Satz geändert → Stückzahl folgt, Stückzahl "
                "einer Satzposition geändert → Stück je Satz folgt (geht es nicht ganz auf, bleibt alles wie getippt "
                "mit Hinweis). Dasselbe Feld <i>Anzahl Sätze</i> im Fenster Satz in 3D; der Blech-Editor folgt der "
                "gleichen Regel.",
     "Anzahl Sätze mit − / + ändern, Stück je Satz und Stückzahl ziehen mit"],
    ["0.9.218", "<b>Durchbruch für einen Stutzen aus der STEP</b> ([[schneidweg_rechner]]): Ein rundes Loch in der "
                "Rohrwand für ein abgehendes Rohr (rechtwinklig, schräg, mit Versatz, in beliebiger Lage am Umfang) "
                "kommt jetzt als <i>Durchbruch</i> mit Gegenrohr Ø, Winkel, Versatz, Seite und Lage in den Editor "
                "statt als Bohrung – genau wie in der STEP (vorher im Rundrohr bis 5 mm daneben). Im 3D-Editor "
                "lassen sich Ø, Winkel und Versatz direkt rechts ändern. Kleine Löcher bleiben Bohrungen.",
     "Stutzen-Loch aus der STEP als Durchbruch, genau wie in der STEP und im 3D-Editor änderbar"],
    ["0.9.217", "<b>Rohranschluss aus der STEP erkennen und im 3D bearbeiten</b> ([[schneidweg_rechner]]): Ein Ende, "
                "das mit Sattel- bzw. Fischmaulschnitt auf einem runden Gegenrohr sitzt (rechtwinklig, schräg, mit "
                "Versatz, in beliebiger Lage am Umfang), kommt jetzt als <i>Gegenrohr</i> mit Ø, Winkel, Versatz und "
                "Drehung in den Editor statt als nicht änderbares komplexes Ende – Rund-, Quadrat- und Rechteckrohr, "
                "Ende A und B, genau wie in der STEP. Im 3D-Editor stehen beim gewählten Ende die Felder Ø, Winkel, "
                "Versatz und Drehung direkt rechts; die Schnittkurve wird sofort neu gerechnet. Der Gegenrohr-Dialog "
                "hat beim Rundrohr das neue Feld <i>Drehung um die Rohrachse</i>.",
     "Rohranschluss (Sattel/Fischmaul) aus der STEP als Gegenrohr, im 3D-Editor änderbar"],
    ["0.9.216", "<b>Lizenzpflicht ab 20.11.2026</b> ([[lesemodus]]): Bis zum 19.11. zeigt das Programm ohne gültige "
                "Lizenz nur den Hinweis mit dem Termin, ab dem 20.11.2026 schaltet es in den Lesemodus (ansehen, "
                "exportieren, sichern und Updates gehen weiter, Daten bleiben erhalten). <b>Schutz der "
                "Programmdateien</b>: Beim Start prüft das Programm seine eigenen Dateien gegen die signierte "
                "Dateiliste des Updates; sind sie verändert, gilt dasselbe wie ohne Lizenz. Bricht die Lizenzprüfung "
                "unerwartet ab, startet das Programm ab dem 20.11. im Lesemodus statt ohne Prüfung. Das "
                "Lizenz-Werkzeug liegt nicht mehr im öffentlichen Download.",
     "Lizenzpflicht ab 20.11.2026; Programm prüft beim Start seine eigenen Dateien"],
    ["0.9.215", "<b>Position als neue Position kopieren</b> ([[position_kopieren]]): <i>Rechtsklick → Position "
                "duplizieren</i> (Strg+Umschalt+D) legt eine Kopie mit allen Eingaben, Technik, Zusatzarbeiten, "
                "Gravur, Zukauf, 3D und Staffeln an, mit eindeutiger Artikelnummer direkt hinter dem Original; "
                "Schweißbaugruppe mit allen Teilen, erste Satzzeile mit dem ganzen Satz. <i>Positionen aus anderem "
                "Angebot übernehmen …</i> (auch unter Neue Position) holt Positionen aus jedem Angebot, auch von "
                "Kollegen oder festgeschrieben, ans Ende; das andere Angebot bleibt unverändert.",
     "Position duplizieren (Strg+Umschalt+D) und Positionen aus anderem Angebot übernehmen"],
    ["0.9.214", "<b>Kalkulations-PDF überarbeitet</b> ([[ausgabe]]): Seite 1 bleibt nicht mehr leer, Kostenarten und "
                "neue <b>Kennzahlen</b> (Stundensatz von Hand/ermittelt, Zeitbasis, Gewinn, Preis je kg, Ertrag je "
                "Maschinenstunde, Fracht, Abruf) stehen nebeneinander; der doppelte Kasten „Rüsten und Mengen“ ist "
                "weg. Neu: Datum, Kunden-Nr. und Stundensatz im Kopf, Kachel Selbstkosten, Gewinn in %, greifende "
                "Gewinnstufe, Schneidgas in m³, Fracht mit Art und Umlage, Warnungen der Preis-Gegenprobe, Rechenweg "
                "des ermittelten Stundensatzes, Abschnitte Abruf-/Rahmenangebot, Zukaufteile und Staffelpreise, "
                "Schneiddaten je Teil. Die Positionstabelle steht in zwei Teilen (Kosten je Teil, Preisaufbau) mit "
                "Bezeichnung und den fehlenden Spalten (Schweißen, Fremdleistung, Gas, Ausschuss, Schrott, Lagerzins), "
                "Zahlen brechen nicht mehr um. Die Rechnung selbst ist unverändert.",
     "Kalkulations-PDF: Kennzahlen, Stundensatz, Gewinnstufe, Fracht, Abruf, Staffeln, Zukaufteile; Seite 1 nicht mehr leer"],
    ["0.9.213", "<b>Vorbereitet für die Server-Synchronisation</b> ([[server_vorbereitung]]): Angebote und Positionen "
                "haben eine feste Kennung (bleibt bei der endgültigen Nummer und beim Kollegen gleich), ein "
                "Änderungsprotokoll merkt sich jede Änderung an Stammdaten, gemeinsamen Einstellungen und Angeboten, "
                "und Ordner, Nummern und gemeinsame Dateien laufen über eine gemeinsame Schnittstelle. Für die Arbeit "
                "ändert sich nichts: gemeinsamer Ordner, Dateien und Abgleich bleiben gleich.",
     "Vorbereitung Server-Synchronisation: feste Kennungen, Änderungsprotokoll, eine Stelle für den Austausch"],
    ["0.9.212", "<b>Hauptadmin und weitere Admins</b> ([[admin_rechte]]): Neue Seite <i>Allgemein → Arbeitsplätze und "
                "Rechte</i> mit allen Arbeitsplätzen (Name und Kürzel vom ersten Start, Rechner, Lizenz mit Ampel, "
                "Version, zuletzt da). Der Hauptadmin (Passwort der Admin-Lizenz) gibt dort Mitarbeitern das Recht "
                "<b>Admin</b> mit Startpasswort, sperrt Admins oder vergibt ein neues Startpasswort. Ein Admin schaltet "
                "sich mit seinem eigenen Passwort frei, an jedem Arbeitsplatz mit gültiger Lizenz, und ändert alle "
                "Seiten mit 🔒, aber nicht Admin-Schutz und Rechte. Der Verlauf zeigt, welcher Admin was geändert hat.",
     "Hauptadmin und weitere Admins mit eigenem Passwort, Seite Arbeitsplätze und Rechte"],
    ["0.9.211", "<b>Admin-Schutz für Einstellungen</b> ([[passwort]]): Der Reiter Einstellungen öffnet für alle; "
                "Seiten mit 🔒 (Vorschlag: Preise, Gewinn, Kosten, Maschinen, Schneiddaten, Firma, Funktionen, "
                "Frachtkosten …) ändert nur der Admin, andere sehen die Werte grau. <b>Als Admin freischalten …</b> "
                "mit dem Admin-Passwort geht an jedem Arbeitsplatz und gilt bis <b>Admin sperren</b>, Programmende "
                "oder 15 Minuten ohne Eingabe. Welche Seiten geschützt sind, legt der Admin unter Allgemein → "
                "Admin-Schutz mit Häkchen fest. Was der Admin dort einstellt, gilt als Admin-Vorgaben an jedem "
                "Arbeitsplatz (gemeinsamer Ordner, für einen späteren Server vorbereitet); ein Nicht-Admin kann es "
                "nicht überschreiben. Das bisherige Passwort für den ganzen Reiter entfällt. <b>Frachtdaten</b> "
                "(Zonen, Tarife, Paletten, Zuschläge, Dienstleister, Historie) stehen jetzt unter Einstellungen → "
                "Fracht ([[frachtkosten]]); im Reiter Frachtkosten bleibt der Rechner mit <b>Frachtdaten pflegen "
                "…</b>. Bitte alle Arbeitsplätze gleichzeitig updaten.",
     "Admin-Schutz für Einstellungen (gilt an allen Arbeitsplätzen); Frachtdaten unter Einstellungen → Fracht"],
    ["0.9.210", "<b>Aufgeschnittene Rohre aus der STEP</b> ([[offene_rohre]]): Rechteckrohr mit großem Ausschnitt über "
                "Oberseite und Seitenwände (Trapez), der die Seitenwände nur teilweise wegnimmt, galt als V-Ausschnitt "
                "eines Knickrahmens und stand im Editor bis 16 mm neben der STEP – jetzt Sonderkontur genau wie "
                "gezeichnet; ein V ist es nur noch, wenn die Seitenwände bis an die Stegwand durchgeschnitten sind "
                "([[knickrahmen]]). Quadrat-/Rechteckrohr, oben zwischen den Enden offen und mit Fenster in einer "
                "Seitenwand: die Rohrachse lag im Schwerpunkt des offenen Stücks (13 mm daneben), jetzt aus den "
                "geschlossenen Querschnitten. Ebenso behoben: Quadratrohr mit Gehrung an beiden Enden und Fenster "
                "(3 mm daneben), Schlitz über den Eckradius ins Ende (0,5 mm), Winkel/U mit Ausklinkung am Ende (freies "
                "Schenkelende schräg). Teile-Editor: ein komplexes Ende aus der STEP heißt nicht mehr „gerade“. "
                "<b>Gegenprobe beim Übernehmen</b> ([[schneidweg_rechner]]): das 3D-Modell des Editors wird mit den "
                "Linien der STEP verglichen, ab 0,1 mm Abweichung bekommt die Position einen Hinweis.",
     "Aufgeschnittene Rohre im Editor genau wie in der STEP, Gegenprobe Editor gegen STEP beim Übernehmen"],
    ["0.9.209", "<b>STEP-Export gegen die Mutter-STEP geprüft</b> ([[step_mutter]]): Nach jedem STEP speichern "
                "(Rohr-Editor, Blech-Editor, Schweißbaugruppe, Satz in 3D) vergleicht das Programm jeden Körper mit "
                "dem Körper der eingelesenen Kundendatei – genau gleich, örtlich geändert (Schlitze/Nasen der "
                "Steckverbindung, 2D-Gehrung, im Editor geändert) oder <b>ACHTUNG: liegt nicht dort</b> (Warnung). "
                "Behoben: gleiche Rohre, die gedreht oder gewendet eingebaut sind (gegenüberliegende Seiten eines "
                "Rahmens mit Gehrungen), lagen in 3D und im STEP-Export gespiegelt; ältere Angebote: STEP neu einlesen.",
     "STEP-Export wird mit der Mutter-STEP verglichen (Warnung bei falscher Lage); gespiegelte Gehrungsrahmen behoben"],
    ["0.9.208", "<b>Abruf-/Rahmenangebot</b> ([[abruf_angebot]]): Haken im Angebotskopf mit Jahresmenge und "
                "Abrufmenge von–bis, Laufzeit und Material. Die Stückzahlen sind der kleinste Abruf; Programmierung "
                "und Musterteile werden auf die kleinste Jahresmenge verteilt, Rüsten und Fracht zählen je Abruf. "
                "Material wahlweise je Abruf mit Materialklausel oder für die Jahresmenge bevorratet mit Lagerzins. "
                "Knopf „Abrufstufen anlegen“ im Reiter Staffeln (Mitte und größter Abruf), im Angebots-PDF ein Block "
                "„Rahmenbedingungen“ aus Textbausteinen der Einstellungen. Schema 70.",
     "Abruf-/Rahmenangebot: Jahresmenge in Abrufen, Einmalkosten auf die Jahresmenge, Rahmenbedingungen im PDF"],
    ["0.9.207", "<b>Bedienungsanleitung, Kurzanleitung und Präsentation auf dem Stand 0.9.206</b>: neue "
                "Bildschirmfotos für Preis-Simulator ([[preis_simulator]]), Maschinenauslastung je Woche "
                "([[auslastung]]), Reklamationen ([[reklamation]]), Stundensatz ermitteln ([[stundensatz_ermitteln]]) "
                "und Etiketten mit QR-Code ([[etiketten]]); der Preis-Simulator steht jetzt bei „Angebote verwalten“ "
                "neben der Angebots-Auswertung. Am Programm ändert sich nichts.",
     "Anleitung und Kurzanleitung mit neuen Bildern, Preis-Simulator bei „Angebote verwalten“"],
    ["0.9.206", "<b>Gewinn gestaffelt nach Auftragswert</b> ([[gewinn_gestaffelt]]): in den Einstellungen "
                "(Seite <i>Gewinn gestaffelt</i>) bis zu 4 Grenzen und 5 Sätze, z. B. 30 % bis 500 €, 20 % bis 2.000 €, 12 % bis "
                "10.000 €, darüber 8 %. Auftragswert = Selbstkosten des Angebots ohne Zukaufteile und Fracht; ein "
                "Satz für alle Positionen; an den Grenzen kein Preissprung nach unten. Ab Werk aus; ein eigener "
                "Gewinn im Angebot oder in der Staffel-Stufe gilt statt der Stufen, festgeschriebene Angebote bleiben "
                "gleich.",
     "Gewinn gestaffelt nach Auftragswert (bis 5 Stufen, Vorgabe aus)"],
    ["0.9.205", "<b>Paket und lange Teile auf der Europalette</b>: Der Packvorschlag im Frachtrechner rechnet jetzt "
                "auch <b>Paketversand</b> mit drei Kartons (S 400 × 300 × 200 mm bis 10 kg 10,49 €, M 600 × 400 × "
                "400 mm bis 20 kg 18,99 €, L 1.200 × 200 × 200 mm bis 31,5 kg 23,99 €, Richtwert DHL) und nimmt das "
                "Paket, wenn es günstiger als jede Palette ist; die Packliste zeigt jeden Karton mit Draufsicht und "
                "Seitenansicht. Kartons und Preise sind unter <i>Paletten und Ladehilfsmittel</i> bzw. Tarif "
                "RW-PAKET änderbar. Europalette und Einwegpalette nehmen Teile bis 3.000 mm, Überstand nur längs "
                "über die 1.200er Seite, quer nie ([[pack_rechner]]).",
     "Frachtrechner: Paketversand mit Kartons S/M/L, Europalette bis 3.000 mm mit Überstand längs."],
    ["0.9.204", "<b>Pack-Logik im Frachtrechner</b>: Der Knopf <i>Aus Angebot laden …</i> (Frachtkosten › Fracht "
                "kalkulieren) übernimmt die Ware eines Angebots und packt sie nach Maßen und Stückzahl wie der "
                "Palettenschein, statt nur Gewicht ÷ 800 kg. Der Packvorschlag probiert jetzt alle Ladungsträger "
                "(Europalette, Gitterbox, Industrie-, Sonderpalette …, lange Teile auf Langgut) und nimmt den "
                "günstigsten Frachtpreis, z. B. eine Sonderpalette 2,40 m statt Europalette + Langgut. Die neue "
                "<b>Packliste</b> zeigt den Vergleich und je Palette Draufsicht, Seitenansicht mit Höhe und den "
                "Aufbau; auch im Fenster <i>Fracht berechnen …</i> eines Angebots ([[pack_rechner]]).",
     "Frachtrechner: Ware aus Angebot laden, günstigste Ladungsträger, Packliste mit Skizze."],
    ["0.9.203", "<b>Fracht im Nahbereich günstiger</b>: Die Richtwerte für den Palettenversand haben zwei neue Ringe, "
                "<i>bis 50 km</i> (1 Palette 65 €) und <i>50–100 km</i> (80 €); bisher kostete alles bis 200 km "
                "100 €. Ab Delbrück z. B. Paderborn, Bielefeld und Herford 65 €, Münster und Osnabrück 80 €. Neu ist "
                "die Versandart <b>Eigene Anlieferung</b> (eigener Lkw, bis 200 km): 20 € je Sendung plus 1,00 € je "
                "gefahrenem km, die Entfernung im Frachtrechner eintragen (20 km = 60 €). Beim ersten Start werden "
                "geladene Richtwerte einmalig neu geladen (vorher Datensicherung <i>vor_Fracht_Nahbereich</i>), "
                "eigene Tarife und Einträge bleiben. Angebote mit gespeicherter Frachtberechnung behalten ihre "
                "Tarifkopie, bis die Ziel-PLZ neu eingegeben wird; festgeschriebene Angebote bleiben unverändert "
                "([[fracht_richtwerte]]).",
     "Fracht: Nahbereich bis 50 km 65 €, bis 100 km 80 €; Versandart Eigene Anlieferung (€/km)."],
    ["0.9.202", "<b>Einstellungen aufgeräumt</b>: Statt einer langen Seite <i>Vorgaben</i> mit allen Einstellungen "
                "hat jedes Thema eine eigene Seite neben den passenden Stammdaten, z. B. <i>Zuschläge und Preise</i>, "
                "<i>Neue Angebote</i>, <i>Blech-Richtpreis</i>, <i>STEP-Import</i>, <i>Versand und Paletten</i>. "
                "Alles, was nur für diesen Arbeitsplatz gilt (Name, Farbschema, Ordner, Signatur), steht auf <i>Mein "
                "Arbeitsplatz</i>. Titel ohne doppelte Vorsilbe (voller Titel im Tooltip), selten geänderte Toleranzen "
                "und Faktoren eingeklappt; die Suche findet weiter alles und öffnet die richtige Seite "
                "([[vorgaben]]). <b>Funktionen ein- und ausschalten</b>: Auf der neuen Seite <i>Funktionen</i> lassen "
                "sich 15 Bereiche abschalten, z. B. Bleche, Zukaufteile, Frachtkosten, Schweißbaugruppen, "
                "Nachkalkulation, Reklamationen oder Musterteile. Ausschalten blendet nur aus, Daten und Rechnung "
                "bleiben; nach dem Update ist alles eingeschaltet ([[funktionen]]). Werte mit „0 = aus“ wie Nachfassen, "
                "automatisch optimieren, Mindestmarge oder Standard-Staffeln haben einen Schalter davor, der den "
                "letzten Wert behält.",
     "Einstellungen nach Themen auf eigenen Seiten; Funktionen ein- und ausschalten."],
    ["0.9.201", "<b>Schneiddaten mit Schneidtabellen abgeglichen</b>: Die Richtwerte für T11 und LT7 sind mit "
                "veröffentlichten Schneidtabellen verglichen; die Bemerkung jeder Zeile nennt jetzt die Herkunft "
                "(Herstellerwert oder Schätzung). Stahl mit N₂ 3–4 mm langsamer (LT7 3.500 / 2.500, T11 4.000 / 3.000 "
                "mm/min), Edelstahl LT7 3 mm 5.000 und 4 mm 4.500, T11 6 mm 2.200 mm/min, Einstechzeiten Edelstahl "
                "nach Herstellertabelle (0,2 bis 2,0 s). T11 endet an der Grenze der TruLaser Tube 5000 fiber 4 kW "
                "(Stahl 10, Edelstahl und Alu 6 mm); dickere Wände zeigen eine Warnung statt einer Zeit "
                "([[maschinen_schneiddaten]]). Unveränderte Standardzeilen werden beim ersten Start angepasst "
                "(mit Sicherung), eigene Werte bleiben; festgeschriebene Angebote rechnen unverändert.",
     "Schneiddaten mit Schneidtabellen abgeglichen, Herkunft je Zeile, Warnung über der Maschinengrenze."],
    ["0.9.200", "<b>Kalkulation genauer</b> ([[kalkulation_genauer]]): neue Maschinenfelder <i>Nebenzeit je Teil</i> "
                "(Ausschieben/Entnehmen), <i>Schneidgas N₂/O₂ [€/h]</i> (Gaskosten je Laserstunde nach dem Gas der "
                "Schneiddaten; genauer über <i>Düse Ø</i> und <i>Gasdruck</i> in den Schneiddaten und <i>Gaspreis "
                "€/m³</i> in den Einstellungen: das Programm rechnet den Gasverbrauch in m³ je Teil) und <i>Rüstzuschlag je weiterer Profilform</i>; in den Einstellungen <i>Ausschuss</i> "
                "(auf Material und Laserzeit) und <i>Schrotterlös Verschnitt</i> (Gutschrift). Alles leer = Preise wie "
                "bisher. <b>Preiseinheit für Kleinteile</b> (optional, ab Werk aus; Einstellung <i>Preis je 100 Stück "
                "unter</i>, z. B. 0,10 €): darunter steht der Preis je 100 Stück im "
                "Angebot und in den Staffeln, ohne Rundungsverlust. <b>Preis-Plausibilität</b> im Angebots-Check: "
                "Preis unter Material, Preis je kg gegen früher verschickte Angebote derselben Abmessung, Ertrag je "
                "Laserstunde. <b>Stundensatz ermitteln</b> je Maschine ([[stundensatz_ermitteln]]): aus Anschaffung, "
                "Nutzungsdauer, Raum, Instandhaltung, Wartung, Strom, Verschleiß und Bediener; ein Satz von Hand "
                "enthält Gas und Strom (Gas nur mit <i>Gas zusätzlich zum Stundensatz</i>); <i>Schneidgas rechnen</i> = nein "
                "schaltet das Gas für alle Maschinen aus. Angebot und Staffel "
                "rechnen Gewinn und Fracht jetzt an einer gemeinsamen Stelle; ein "
                "Test prüft bei jedem Update, dass eine Stufe mit den Mengen des Angebots dessen Preis ergibt.",
     "Kalkulation genauer: Nebenzeit, Schneidgas aus Düse und Druck, Ausschuss, Schrotterlös, Profilwechsel; Preis je 100 Stück; "
     "Preis-Plausibilität; Stundensatz ermitteln"],
    ["0.9.199", "<b>Optimieren mit fester Schweißnaht an mehreren Positionen</b>: Hatten mehrere Positionen einer "
                "Abmessung eine feste Naht (oder Gehrungen), konnte die Optimierung ein Teil doppelt und ein anderes "
                "gar nicht einplanen; die Kontrolle meldete dann „Teile fehlen oder doppelt“. Ursache war ein "
                "Zwischenspeicher, der Teile nach der Reihenfolge der Schnittmuster vertauschte – behoben, die "
                "Kontrolle bleibt. <b>Schweißnaht …</b> für mehrere Positionen: verschiedene Nahtwinkel bleiben je "
                "Position, solange der Winkel nicht geändert wird; die Querschnittslage gilt nur für Rechteckrohre, "
                "bei Quadrat- und Rechteckrohr liegt die Naht immer auf einer Seitenmitte, und die Optimierung "
                "rechnet mit derselben Seite wie Spalte und Prüfung ([[schweissnaht]]).",
     "Optimieren mit fester Naht an mehreren Positionen: kein Teil mehr doppelt/fehlend; Nahtwinkel je Position."],
    ["0.9.198", "<b>STEP-Import mit größeren Gravuren schneller und richtig</b>: Schrift oder Markierungen, die im "
                "CAD als <b>eigene dünne Körper</b> (bis 0,5 mm, oft je Zeichen ein Körper) oder als lose Flächen auf "
                "dem Rohr liegen, werden jetzt Gravur des Rohrs – mit allen Konturen (auch innen in „O“, „A“, „B“), "
                "genau wie in der STEP, wie eingeprägte Schrift. Früher wurde jedes Zeichen als Blech vermessen "
                "(24 Zeichen mehrere Minuten, jetzt wenige Sekunden), als Anbauteil ohne Innenkonturen gezählt oder bei Flächen "
                "gar nicht als Gravur erkannt. Erhabene Schrift bis 0,5 mm gilt nicht mehr als Anbauteil-Verdacht "
                "(rund dreimal schneller), und bei sehr viel eingeprägter Schrift sind die Querschnitte schneller. "
                "Behoben: <b>lange Gravur mit Stecknasen vorne und hinten</b> – im Editor war das halbe Teil "
                "weggeschnitten (der Querschnitt durch die Schrift galt als Profil, die Wand wurde Teil der Enden, "
                "Messung mehrere Minuten). Jetzt Enden, Wand und Schneidweg wie ohne Gravur, wenige Sekunden "
                "([[step_messung]]).",
     "STEP: Schrift als eigener Körper oder Fläche wird Gravur des Rohrs (statt Minuten nur Sekunden)."],
    ["0.9.197", "<b>Reihenfolge der Positionen ändern</b>: markierte Positionen mit <b>Alt+↑ / Alt+↓</b>, "
                "Rechtsklick (Nach oben, Nach unten, An den Anfang, Ans Ende) oder durch Ziehen am Zeilenkopf "
                "verschieben; Schweißbaugruppen wandern mit ihren Teilen, Sätze ganz. Kalkulation, Angebots-PDF und "
                "Werkstattpapiere folgen, aufsteigende Positionsnummern bleiben aufsteigend, Staffeln je Position und "
                "ein aktueller Schnittplan ziehen mit; <i>Positionsnummern neu vergeben</i> zählt 10, 20, 30 … "
                "([[reihenfolge]]). <b>Artikelnummer im STEP-Import ändern</b>: Spalte <i>Artikelnummer ✎</i> mit "
                "Doppelklick, F2 oder Rechtsklick; gleiche Nummer an zwei Teilen rot mit Hinweis, schon im Angebot "
                "gelb, leeres Feld = wieder die Nummer aus der STEP ([[importprofile]]).",
     "Reihenfolge der Positionen verschieben (Alt+↑/↓, Ziehen); Artikelnummer im STEP-Import ändern."],
    ["0.9.196", "<b>Schneiddaten auf Standard zurücksetzen mit Vorschau</b>: Der Knopf <i>Auf Standard zurücksetzen "
                "…</i> öffnet einen Dialog: alle Maschinen, eine Maschine oder nur die markierten Zeilen, wahlweise "
                "eigene Zeilen (z. B. je Werkstoff) behalten. Die Vorschau zeigt jeden Wert jetzt → Standard, welche "
                "eigenen Zeilen entfallen und welche Standardzeilen fehlen; vorher legt das Programm eine "
                "Datensicherung an, die letzte Rückfrage steht auf Nein. Werte, die vom Standard abweichen, sind in "
                "der Tabelle orange, der Tooltip nennt den Standard ([[schneiddaten_standard]]). "
                "<b>Schneidzeit genauer</b>: Anfangs- und Endschnitt aus dem Schneidweg-Rechner und aus "
                "<i>Bohrungen prüfen</i> zählen wie beim STEP-Import nach ihrem Hüllmaß (bisher immer Vorschub groß, "
                "die Einsparung gemeinsamer Schnitte zog aber mit der Klasse des Endes ab); Innenkonturen für "
                "Programmierzeit und Regeln ohne die Enden. Standard <i>Zeit je Ecke</i> nach Wandstärke, 0,2 s + 0,05 s je mm (leere Richtwertzeilen "
                "werden einmalig gefüllt). Neues Maschinenfeld <i>Zeit je Kontur (Anfahren/Drehen)</i>, leer = 0 "
                "([[schneidzeit_genauer]]). Festgeschriebene Angebote rechnen unverändert.",
     "Schneiddaten zurücksetzen mit Vorschau und Sicherung; Schneidzeit: Enden, Ecken, Anfahren genauer."],
    ["0.9.195", "<b>Zeitraum in der Angebotsliste</b>: Neben dem Vorgang wählt man, welche Angebote die Liste zeigt "
                "– mit Datum oder Änderung in den letzten 30, 60, 100, 150 oder 365 Tagen oder alle (Vorgabe 150 Tage, "
                "Einstellungen → Angebot, nur dieser Arbeitsplatz). Fällige Wiedervorlagen, beauftragte und noch nicht "
                "versendete Aufträge und geöffnete Angebote bleiben immer sichtbar, die Suche findet alle. Unter der "
                "Liste steht, wie viele ältere ausgeblendet sind, mit „Alle zeigen“ ([[angebote]]).",
     "Angebotsliste: Zeitraum 30/60/100/150/365 Tage oder alle, Suche findet weiter alle."],
    ["0.9.194", "<b>Teuerungszuschlag je Werkstoff</b>: Bei den Werkstoffen gibt es neu die Spalten "
                "<i>Teuerungszuschlag je</i> (% oder €/kg), <i>Teuerungszuschlag</i> und <i>Teuerung Stand</i>. "
                "Der Zuschlag kommt auf den Materialpreis aus Lieferlängen, Preisen oder Tonnenpreis, nicht auf "
                "Oberflächen-Aufpreise und Preise von Hand. Der Tooltip des Materialpreises nennt ihn, der "
                "Angebots-Check meldet einen Zuschlag ohne Stand oder älter als 3 Monate, festgeschriebene Angebote "
                "behalten ihren Zuschlag ([[teuerungszuschlag]]). Neu ist auch der <b>Preis-Simulator</b> "
                "(Datei → Preis-Simulator …): Was wäre, wenn Material einer Kategorie oder Stundensätze teurer "
                "werden? Er zeigt für alle offenen Angebote den Verkaufspreis vorher/nachher, mit Admin-Rechten "
                "auch die Marge bei gleichem Preis, ohne etwas zu speichern ([[preis_simulator]]). Beim Vorgang "
                "<b>Abgelehnt</b> fragt das Programm nach dem <b>Absagegrund</b> (optional Preis des Wettbewerbs); "
                "<i>Datei → Angebots-Auswertung …</i> zeigt die Trefferquote je Kunde, Werkstoff-Kategorie, "
                "Preisklasse und Absagegrund ([[absage]]). Für beauftragte Angebote gibt es die "
                "<b>Auftragsbestätigung (PDF)</b> im Menü <i>Ausgaben</i>: Layout und Preise des Angebots, "
                "Bestellnummer des Kunden, Liefertermin mit KW, Nummer wie das Angebot oder eigener Nummernkreis "
                "AB-2026-00001 ([[auftragsbestaetigung]]). <b>Etiketten mit QR-Code</b> je Position "
                "(Ausgaben bzw. Reiter Fertigung, A4-Bogen oder Etikettendrucker) und <b>Rückmeldung per Scan</b>: "
                "Reiter Fertigung → Scannen …, Arbeitsschritt wählen, scannen; der Unterreiter Rückmeldungen zeigt "
                "je Position, was geschnitten, entgratet und verpackt ist ([[etiketten]]). "
                "<b>Maschinenauslastung je Woche</b> (Datei bzw. Reiter Fertigung): Laserstunden der Aufträge gegen "
                "den Schichtkalender (Stunden je Tag und Maschine, Samstag, Feiertage, Betriebsruhe), auf Wunsch mit "
                "verschickten Angeboten nach Trefferquote ([[auslastung]]). <b>Reklamationen</b> je Auftrag und "
                "Position (Ausgaben → Reklamation erfassen …) mit Fehlerart, Ursache, Maßnahme und Kosten; die Kosten "
                "stehen als eigene Kostenart in der Nachkalkulation, Datei → Reklamationen … zeigt offene und die "
                "Quote je Fehlerart, Kunde und Werkstoff ([[reklamation]]).",
     "Teuerungszuschlag je Werkstoff; Preis-Simulator; Absagegrund mit Trefferquote; Auftragsbestätigung als PDF; "
     "QR-Etiketten mit Rückmeldung per Scan; Maschinenauslastung je Woche; Reklamationen."],
    ["0.9.193", "<b>Prüfung Performance, System, Daten, Optik</b> (Berechnung und Import unverändert): Am "
                "<b>Laptop</b> (Angebotsseite niedriger als 760 Punkte) sind die Karten oben flacher, Kalkulation und "
                "Fracht stehen zugeklappt nebeneinander, so sind mehr Positionen sichtbar ([[angebot]]). "
                "Zugeklappte Zeilen enden mit „…“ statt abgeschnitten, der Tooltip zeigt alles. Einblendungen stehen "
                "links neben der Übersicht und verdecken keine Preise ([[meldungen]]). In den Zeiten der Übersicht "
                "stehen Zeit und Betrag mit Abstand. Leere Listen in Fertigung, Versand und Lager zeigen einen "
                "Hinweis ([[fertigung]]). Eine seltene Fehlermeldung beim Schließen eines Angebots ist behoben.",
     "Laptop: mehr Positionen sichtbar, „…“ statt abgeschnitten, Einblendung neben der Übersicht, Hinweis in leeren Listen."],
    ["0.9.192", "<b>Enter schließt kein Fenster mehr</b>: In allen Dialogen übernimmt Enter nur die Eingabe im "
                "Feld (Text, Zahl, Rechnung, Datum, Auswahl), in Tabellen geht es eine Zeile weiter. Übernehmen "
                "und schließen nur mit dem Knopf oder gezielt mit <b>Strg+Enter</b>. Ausnahmen: reine Ja/Nein-"
                "Fragen, Dateiauswahl und Suchen und ausführen ([[eingaben]]).",
     "Enter schließt in keinem Dialog das Fenster; Strg+Enter übernimmt."],
    ["0.9.191", "<b>PDF-Dokumente ohne Überlappungen</b>: Alle Ausgaben (Angebot, Werkstattpapiere, Kalkulation, "
                "Nachkalkulation, Palettenschein, Verladeliste) mit langen Texten geprüft und korrigiert – langer "
                "Briefkopf in der Fußzeile bis zu drei Zeilen statt über die Seitenzahl, Stundensatz in der "
                "Kalkulation nicht mehr über der Gesamtzeit, Artikeltext im Palettenschein mit „…“ statt über der "
                "Stückzahl, Einheit „pausch.“ ohne Umbruch, Kopfangaben oben bündig und langer Kundenname breiter, "
                "zu lange Tabellenwerte umbrochen. Dazu: Stangenbild mit drei Stangen je Seite (Werkstattpapiere rund "
                "20 % kürzer), Summe und Konditionen im Angebot zusammen, lange Artikelnummern kleiner und lesbarer "
                "([[ausgabe]]).",
     "PDFs: keine Überlappungen bei langen Texten, Stangenbild kompakter, Summe und Konditionen zusammen."],
    ["0.9.190", "<b>Staffeln rechnen sich nach Änderungen selbst neu</b>: Sind im Angebot Stufen angelegt, rechnet "
                "das Programm sie nach jeder Änderung am Angebot (Positionen, Stückzahl, Material, Zusatzarbeiten, "
                "Editoren, Rückgängig, Stammdaten, Einstellungen) 1,5 s nach der letzten Eingabe im Hintergrund neu, "
                "vor dem Angebots-PDF sofort. Stufen legt es weiterhin nie selbst an; Mengen und Werte der Stufen "
                "bleiben unverändert ([[staffeln_automatisch]]).",
     "Angelegte Staffeln werden nach Änderungen am Angebot automatisch neu gerechnet."],
    ["0.9.189", "<b>Gehrung auf 2D umstellen</b>: Wird im Editor das Häkchen <i>3D-Schnittbearbeitung</i> "
                "abgewählt, gilt jede Gehrung sofort als 2D, auch wenn am Ende noch <i>Gehrung in 3D</i> stand: "
                "3D-Ansicht, Skizze, Zeichnung/PDF und STEP-Export zeigen die lange Seite um Wand · tan(Winkel) "
                "kürzer, die Innenkante bleibt maßhaltig, die Schnittlänge gleich. Eine in 3D übernommene ebene "
                "STEP-Gehrung wird beim Umstellen auf 2D ebenso kürzer. Neu auch für offene Profile und Flachstahl: "
                "der Schenkel, der zur langen Seite zeigt, wird um seine Dicke · tan(Winkel) kürzer "
                "([[schneidweg_rechner]]).",
     "Gehrung auf 2D umstellen: lange Seite überall um Wand · tan(Winkel) kürzer, auch offene Profile."],
    ["0.9.188", "<b>DXF-Import robuster</b> für Bleche und Rohre: Papierbereich (Layout), Schriftfelder mit Attributen, "
                "Mehrfach-Blöcke, Linientyp „VonLayer“, Sonderzeichen und Splines aus Stützpunkten werden gelesen. "
                "Kleine Lücken (bis 0,5 mm) werden geschlossen, doppelte Linien und Bohrungen zählen einmal, Teile mit "
                "gemeinsamer Kante werden beide erkannt. Gleiche Bleche werden ein Teil mit Stückzahl. Kreise auf der "
                "Außenkante, sich schneidende Konturen und Zoll ohne Einheit meldet das Prüffenster "
                "([[dxf_import]]). Im Rohr-Schriftfeld wird auch „Werkstoff: S235JR“ gelesen. <b>Rohr oder Blech</b> wird "
                "sicherer erkannt: mehr Profiltexte (SHS, RHS, CHS, Profilrohr, QR40x40x3, mit Norm), eine "
                "Rohrzeichnung braucht einen Beleg (Bemaßung, verdeckte Kanten, Schraffur, Profiltext), sonst fragt "
                "das Zuordnungsfenster und bietet „Als Blech importieren“.",
     "DXF-Import robuster: Layout, Attribute, Lücken, doppelte Linien, gleiche Teile, Rohr oder Blech sicherer."],
    ["0.9.187", "<b>STEP-Import für typische Laserteile robuster</b> (Testreihe nach Beispielbildern: Profile mit "
                "Lochbildern auf mehreren Seiten, Kerben, Ausklinkungen, C-Profile, Kantteile): <b>offene Profile</b> "
                "(U, C, L, Kantprofil) zeigen Ausklinkungen am Ende (auch T-förmig), Kerben im Schenkel und "
                "V-Ausschnitte mit dem echten Umriss wie in der STEP statt als Kreis; eine breite Kerbe über drei "
                "Wände eines Rechteckrohrs lag im Editor auf der falschen Seite; schräg liegende Langlöcher und "
                "Rechtecke werden Sonderkontur mit Umriss. <b>Senkungen</b> auch, wenn der Kegel durch die ganze Wand "
                "geht, und Zylindersenkungen – geschnitten wird nur der Bohrungs-Ø (auch bei Blechen). <b>Gewinde</b>: "
                "Vorschlag auch nach dem Kern-Ø nach ISO (M8 = 6,647) und für ausmodellierte Gewinde "
                "([[bohrungen_pruefen]]).",
     "STEP: offene Profile mit echtem Umriss, Senkung durch die Wand, Gewinde nach ISO-Kern-Ø und ausmodelliert."],
    ["0.9.186", "<b>Fehlende Abmessung gleich anlegen</b>: Steht eine getippte Abmessung (z. B. RE 70x30x3) nicht in "
                "den Stammdaten, bietet ein Menü unter dem Feld <i>Abmessung … neu anlegen …</i> an – in der "
                "Schnellzeile, in der Profilspalte und in der Kopfzeile des Rohr-Editors (Neue Position). Das Fenster "
                "ist aus der Eingabe vorbelegt (Form, Maße, Profil-ID, kg/m), fragt bei C-Profil und Trägern ohne "
                "Normtabelle die Fläche ab, und die Position wird danach mit der neuen Abmessung angelegt. Kein "
                "Materialpreis wird geraten ([[abmessung_neu]]).",
     "Unbekannte Abmessung in Schnellzeile, Profilspalte oder Rohr-Editor: Menü „neu anlegen …“, vorbelegt."],
    ["0.9.185", "<b>Viele Angebote, Teil 2</b>: <b>Wiederholteile</b> sucht über einen Index nur passende Positionen "
                "und stuft im Hintergrund ein, das Angebot bleibt auch bei Tausenden Angeboten flüssig "
                "([[wiederholteile]]). Der Reiter <b>Versand</b> rechnet erst, wenn er gezeigt wird; Aufträge ohne "
                "Palettenschein, deren Liefertermin über 90 Tage zurückliegt, stehen automatisch unter Archiviert "
                "([[versand]]). <b>Sicherungen gestaffelt</b>: 7 Tage, 4 Wochen, 12 Monate, vor Updates nur die letzten 3; "
                "die tägliche Sicherung läuft im Hintergrund, der Schnittplan wird gepackt gespeichert (Datendatei etwa "
                "40 % kleiner, [[datensicherung]]). Neu: <b>Datei → Alte Angebote archivieren …</b> und <b>Archiv "
                "durchsuchen …</b>, eine Archivdatei je Jahr, Angebote lassen sich jederzeit zurückholen ([[archiv]]). <b>"
                "Abgleich mit den Kollegen bei vielen Angeboten schnell</b>: Das Programm packt nur noch Angebote "
                "neu, die seit dem letzten Abgleich geändert wurden, und legt im gemeinsamen Ordner je Mitarbeiter einen "
                "Ordner mit einer Datei je Monat an; über das Netz geht nur der geänderte Monat (bei 1.000 Angeboten "
                "0,1 statt 6,6 Sekunden). Alte Einzeldateien werden weiter gelesen. Bitte alle Arbeitsplätze "
                "aktualisieren, ältere Programme sehen die neuen Ordner nicht ([[gemeinsamer_ordner]]).",
     "Viele Angebote: Wiederholteile schneller, Versand-Reiter, gestaffelte Sicherungen, Archiv alter Angebote, Abgleich nur geänderte Angebote je Monat."],
    ["0.9.184", "<b>Musterteile</b>: Positionen lassen sich als <b>Muster</b> markieren (Spalte <i>Muster</i>, "
                "Rechtsklick „Muster an/aus“, Häkchen in Rohr-, Blech-, Baugruppen-Editor und Satz in 3D). Muster "
                "stehen im Angebot mit 0,00 € und dem Vermerk „Muster – im Serienpreis enthalten“; ihre Kosten "
                "(Selbstkosten mit normalem Gewinn, Zukauf nur mit Aufschlag) werden nach Wert auf die "
                "Serienpositionen umgelegt, so entsteht nie eine Minusmarge. Muster laufen als eigener Lauf mit "
                "eigenem Rüsten, Material nach belegter Länge. Je Angebot umschaltbar auf eine eigene Zeile "
                "„Musterkosten einmalig“ (ohne Serienposition automatisch). Staffelpreise legen die Muster je "
                "Stufe einmal um; das Angebots-PDF nennt, dass die Muster berechnet werden, wenn keine Serie "
                "folgt ([[musterteile]]).",
                "Musterteile: 0 € im Angebot, Kosten auf die Serie umgelegt, keine Minusmarge"],
    ["0.9.183", "<b>Viele Angebote</b>: Staffeln, Mengenstufen und STEP-Protokoll eines Angebots findet die Datendatei "
                "jetzt über einen Index. Öffnen, Rückgängig, Löschen und der Abgleich mit den Kollegen bleiben auch bei "
                "Tausenden Angeboten gleich schnell; die Indizes entstehen beim ersten Start von selbst ([[datensicherung]]).",
     "Datendatei: schneller bei vielen Angeboten (Indizes)."],
    ["0.9.182", "<b>Eigene Abrechnungsregeln für Zusatzarbeiten</b>: Die Arbeitsgang-Regeln setzen jetzt auch, "
                "<i>wie</i> abgerechnet wird und <i>wann</i> eine Zusatzarbeit automatisch gilt. Je Regel Zuordnung "
                "(Vorschlag, automatisch, nur Preis), Abrechnung, Preis je Einheit, Menge (z. B. Innen- + "
                "Außenfläche), Faktor und Mindestbetrag je Teil, neue Bedingungen Abmessung von/bis und Teileart "
                "Rohr/Profil bzw. Blech; die genaueste Regel gewinnt. Automatische Zusatzarbeiten werden gerechnet, "
                "stehen gelb mit „(automatisch)“ in Positionsliste und Unterzeilen und lassen sich unter "
                "„Arbeitsgänge vorschlagen …“ abwählen. Neu vorbelegt: <b>Strahlen</b> nach kg Fertigteil mit drei "
                "Beispielregeln (aus). Zusatzarbeiten haben neu Menge aus, Faktor und Mindestbetrag je Teil; der "
                "Aufpreis einer Oberfläche geht auch je kg oder je m². Gewinde, Senken, Flowdrill und Bohren "
                "bleiben € je Stück; alte und festgeschriebene Angebote rechnen unverändert ([[abrechnungsregeln]]).",
     "Eigene Abrechnungsregeln: Preis je Werkstoff/Profil, automatisch zuordnen, Strahlen €/kg, Aufpreis je kg."],
    ["0.9.181", "<b>Mehr im gemeinsamen Ordner</b> ([[gemeinsamer_ordner_mehr]]): <b>Anfragen</b> liegen im Unterordner "
                "<i>Anfragen</i> (wenn kein eigener Anfrage-Ordner eingetragen ist) und lassen sich mit <i>Zuweisen …</i> "
                "einem Kollegen geben; alle sehen <i>für MK</i>, beim Kollegen steht sie fett ([[anfragen]]). Neue "
                "<b>Angebotsordner</b> (PDF, CSV, STEP) entstehen im Unterordner <i>Angebote</i>, so öffnet jeder "
                "denselben Ordner; ältere bleiben in der eigenen Ablage. <b>Notizen an Kollegen</b> (Vorgang ▾ → "
                "<i>Notiz an Kollegen …</i>, wahlweise mit Wiedervorlage) stehen auf seiner Startseite unter "
                "<i>Heute</i> mit <i>Erledigt</i> und <i>Antworten …</i>. Die <b>Sicherung beim Beenden</b> kommt "
                "zusätzlich nach <i>Sicherungen/Kürzel</i>. Alles einzeln abschaltbar (Einstellungen → Benutzer).",
     "Anfragen zuweisen, Angebotsordner, Notizen und Sicherung im gemeinsamen Ordner"],
    ["0.9.180", "<b>Löschschutz für optimierte Angebote</b>: Neue Einstellung <i>Angebot → Löschschutz: optimierte "
                "Angebote nicht löschbar</i> (Vorgabe aus). <i>immer</i> schützt jedes Angebot, das "
                "einmal optimiert wurde, <i>nur von Hand</i> nur die von Hand optimierten. "
                "Geschützte Angebote lassen sich in der Angebotsliste nicht löschen; der Hinweis nennt den Ausweg "
                "(Vorgang <i>Abgelehnt</i> oder <i>Kopieren</i>). Positionen bleiben löschbar, mit Admin-Rechten "
                "fragt das Programm nach und löscht trotzdem. Ältere Angebote mit <i>Optimiert am</i> gelten als "
                "optimiert ([[angebote]]).",
     "Löschschutz: einmal optimierte Angebote nicht mehr löschbar (Einstellung, Vorgabe aus; Admin darf)."],
    ["0.9.179", "<b>Mehrere Mails zur selben Anfrage</b>: Mails vom selben Kunden mit derselben Anfrage-Nr. oder "
                "demselben Betreff (ohne AW:/WG:) innerhalb von 3 Tagen sind eine Anfrage, auch ein Nachtrag ohne "
                "STEP. Bei verschiedenen Angaben gilt die neueste Mail, die ältere steht als Hinweis im Prüfdialog "
                "(Stückzahl gelb mit Tooltip). Kommt eine STEP-Datei neu, gilt die neueste Version; die alte bleibt "
                "als <i>Name (alt)</i> liegen und wird nicht importiert. Ein Nachtrag zu einem schon übernommenen "
                "Angebot wird auf der Startseite genannt ([[anfrage_mail]]).",
     "Mehrere Mails je Anfrage: zusammengefasst, neueste gilt, alte STEP als „(alt)“."],
    ["0.9.178", "<b>Zusammenarbeit über den gemeinsamen Ordner</b>: Das Programm gleicht jetzt <b>alle 2 Minuten "
                "von selbst</b> ab (nur wenn sich etwas geändert hat; Einstellung <i>Automatischer Abgleich alle [min]</i>), "
                "rechts in der Statusleiste steht <i>⇄ abgeglichen 14:32</i>. <b>Wer arbeitet woran</b>: hat ein "
                "Kollege sein Angebot offen, steht <i>● geöffnet</i> hinter seinem Kürzel ([[wer_arbeitet_woran]]). "
                "Angebote lassen sich <b>an einen Kollegen übergeben</b> (Vorgang ▾, mit Notiz, zurücknehmbar) und "
                "beim Bearbeiter die <b>Übernahme anfragen</b>; er wird gefragt und kann übergeben oder ablehnen "
                "([[angebot_uebergeben]]). <b>Konflikte</b> (dieselben Stammdaten bei zwei Kollegen verschieden "
                "geändert) zeigt <i>Datei → Abgleich-Konflikte …</i>; die verlorene Fassung lässt sich "
                "wiederherstellen ([[abgleich_konflikte]]).",
     "Gemeinsamer Ordner: Abgleich alle 2 Minuten, sehen wer woran arbeitet, Angebote übergeben/anfragen, Konflikte"],
    ["0.9.177", "<b>Schweißbaugruppe: a-Maß, Heftpunkte und Schweißzeit genauer</b>: Die a-Maß-Regel schlägt mindestens "
                "3 mm und mindestens √(dickere Wand) − 0,5 vor (EN 1993-1-8), nie mehr als die dünnere Wand. Liegt "
                "ein a-Maß zwischen zwei Kennwertzeilen, rechnet die Schweißzeit den Wert dazwischen (nach a²); dicke "
                "Nähte werden mehrlagig mit Zeit je Zusatzlage. Heftpunkte zählen beide Enden mit, rundum nach dem "
                "Umfang, Edelstahl und Aluminium enger; die Heftzeit wächst mit der Wanddicke. Neue Regeln unter "
                "Einstellungen → Schweiß-Vorkalkulation (Richtwerte laden ergänzt sie) ([[vorkalkulation_baugruppe]]).",
     "Schweißbaugruppe: a-Maß mit Mindestmaß, Kennwerte dazwischen, mehrlagig, Heftpunkte genauer."],
    ["0.9.176", "<b>Schweißbaugruppe: Erreichbarkeit der Nähte aus STEP</b>: Die STEP-Messung prüft je Naht, ob der "
                "Brenner hinkommt (andere Teile im Weg, enge Ecken). Die Vorkalkulation schlägt daraus die "
                "<b>Zugänglichkeit</b> je Nahtgruppe und die <b>Wendevorgänge</b> vor (gelb, mit Begründung). Nähte, "
                "die gar nicht erreichbar sind, zeigt das 3D orange, der Status warnt "
                "([[baugruppe_erreichbar]]).",
     "Schweißbaugruppe: Zugänglichkeit und Wenden aus der Erreichbarkeit im STEP."],
    ["0.9.175", "<b>Schweißbaugruppe: Serieneffekt, Rüsten je Los, Lernen der Vorkalkulation</b>: In den Stammdaten der "
                "Baugruppe senkt ein <b>Serieneffekt</b> (% je Verdopplung, mit Untergrenze) die Zeit für Schweißen "
                "und eigene Arbeitsgänge je Staffelstufe; die <b>Losgröße</b> lässt Rüstzeiten je Los anfallen "
                "([[baugruppe_serie]]). Die Nachkalkulation nimmt freiwillig <i>davon Rüsten / Positionieren / "
                "Verputzen</i> auf, daraus schlägt das Programm Faktoren für die Regeln der Vorkalkulation vor. Die "
                "Zeiten zeigen Schweißen und Arbeitsgänge getrennt.",
     "Schweißbaugruppe: Serieneffekt, Rüsten je Los, Vorkalkulation lernt aus der Nachkalkulation."],
    ["0.9.174", "<b>Schweißbaugruppe: Werkstoff und Nachbehandlung</b>: Nahtgruppen haben die Spalte <b>Werkstoff</b> "
                "(Faktor auf die Lichtbogenzeit, Richtwert Edelstahl 1,3); die Vorkalkulation schlägt ihn aus den "
                "Teilen vor. Neu vorgeschlagen werden <i>Beizen / Passivieren</i> bei Edelstahl, <i>Richten</i> bei "
                "viel Naht je kg und dünner Wand und eine <i>Sichtprüfung</i> – mit Regeln unter Einstellungen → "
                "Schweiß-Vorkalkulation (Richtwerte laden ergänzt sie) ([[vorkalkulation_baugruppe]]).",
     "Schweißbaugruppe: Faktor Werkstoff, Vorschläge Beizen, Richten, Sichtprüfung."],
    ["0.9.173", "<b>Schweißbaugruppe: Mengen aus den Einzelteilen</b>: Arbeitsgänge nach Gewicht, Fläche oder Länge "
                "(Verzinken €/kg, Pulvern €/m², Prüfen je Teil) rechnen ihre Menge selbst – neue Spalte <b>Menge "
                "aus</b> mit Gewicht, Oberfläche, Länge, Naht oder Teile; ändert sich ein Teil, ändert sich der Preis "
                "mit. Über der Tabelle stehen Gewicht, Außenfläche, Nahtlänge und Anzahl Teile je Baugruppe. Das "
                "Gewicht für das Wenden kommt ohne Eintrag in den Stammdaten aus der Summe der Teile "
                "([[baugruppe_mengen]]).",
     "Schweißbaugruppe: Menge aus Gewicht, Oberfläche, Länge, Naht oder Teile automatisch."],
    ["0.9.172", "<b>E-Mail und Anfrageformular schlauer</b>: Ist der Absender unbekannt, legt das Programm den "
                "Kunden mit Adresse, Ansprechpartner und Telefon aus Signatur bzw. Formular an – mit der Bemerkung "
                "<i>Kunde prüfen</i> (bei Abbruch wieder entfernt). Das Anfrageformular wird wie die Mail ausgewertet "
                "(Lieferzeit, Werkstoff). Robuster: ältere Outlook-Mails nur mit RTF-Text, <i>winmail.dat</i>, "
                "beschädigte Anhänge. Intelligenter: bei Antworten zählt die neueste Nachricht, Lieferzeit auch als "
                "Dauer (<i>in 3 Wochen</i>), Kunde über den Firmennamen in der Domain; Hinweise zu Mengenstaffel, "
                "Zusatzarbeiten und doppelter Anfrage-Nr. ([[anfrage_mail]]). <b>PDF: Zeichnung oder Formular</b>: "
                "Jede Seite eines PDFs (auch Scans) wird eingeordnet; Zeichnungen liefern nur ihr Schriftfeld "
                "(Stückzahl, Werkstoff für das passende STEP-Teil, gelb), nie Positionen; die Einordnung lässt sich "
                "im Prüfdialog umschalten ([[anfragen]]). <b>ZIP-Dateien</b> im Anfrage-Ordner oder aufs "
                "Programm gezogen werden ausgepackt. Texterkennung bei mehreren Scans deutlich schneller.",
     "Mail/Formular: neue Kunden („Kunde prüfen“), RTF/winmail.dat; PDF Zeichnung/Formular je Seite; ZIP auspacken."],
    ["0.9.171", "<b>Artikelnummer aus der STEP-Datei besser</b>: Schreibt das CAD-System eine eigene "
                "<b>Teilenummer</b> in die STEP-Datei, wird sie die Artikelnummer und die Benennung die Bezeichnung. "
                "Namen werden bereinigt: CAD-Zusätze (<i>Rohr:1</i>, <i>Teil1&lt;1&gt;</i>), Dateiendungen "
                "(<i>.SLDPRT</i>), Kopie-Zusätze (<i>Kopie von</i>, <i> - Kopie</i>, <i> (1)</i>) und die "
                "<b>Revision</b> (<i>_Rev B</i>, <i>_v2</i>, <i>Index C</i>, steht dann in der Bezeichnung) fallen "
                "weg. CAD-Standardnamen wie <i>Teil1</i>, <i>Part1</i>, <i>Body1</i> gelten wie kein Name (dann der "
                "Dateiname). Steht eine Nummer im Namen (<i>Strebe links 4711-020</i>), wird sie erkannt. Im "
                "<b>Prüfdialog</b> zeigt der Tooltip auf dem Teil die Herkunft der Nummer, unsichere Nummern sind "
                "gelb, und ein Doppelklick ändert die Artikelnummer ([[importprofile]]).",
     "Artikelnummer aus STEP: Teilenummer, Bereinigung, Revision, Nummer im Namen, im Prüfdialog änderbar"],
    ["0.9.170", "<b>12-m-Zuschnitt genauer</b>: Für die Werkstücke aus einer 12-m-Stange probiert die Optimierung "
                "neben Beladelänge und 12 m ÷ 2 … 6 jetzt alle 250 mm ab der nötigen Länge als Obergrenze aus (bis "
                "300 Teile je Abmessung). Bei gemischten Teilelängen spart das Lieferstangen, z. B. 3 statt 4 "
                "12-m-Stangen ([[lieferlaengen]]).",
     "12-m-Zuschnitt: feineres Raster der Werkstücklängen, spart bei gemischten Teilen Stangen."],
    ["0.9.169", "<b>Teil länger als die Stange</b>: Passt ein Teil nicht auf die 6-m-Stange des Angebots, wohl aber "
                "auf eine längere Lieferlänge (z. B. 12 m, beim Lieferanten auf Beladelänge zugeschnitten) oder auf "
                "eine von Hand vorgegebene Stange, zeigt die Position keinen FEHLER mehr. Die Optimierung plant die "
                "Gruppe dann automatisch mit der günstigsten passenden Lieferlänge, auch bei ausgeschaltetem "
                "Längenvergleich ([[lieferlaengen]]). Neu im Fenster 12-m-Lösung ansehen: <b>Vorschlag Mischen</b>, "
                "z. B. 10 × 12 m + 1 × 6 m statt 11 × 12 m, wenn das günstiger ist (nur zum Ansehen, der Schnittplan "
                "bleibt, nur bei eingeschaltetem Längenvergleich) mit Link <i>Stangenbelegung ansehen …</i>. "
                "Stangenbild-Übersicht: das Detail-Fenster wechselt mit der Maus auf die nächste Stange und schließt "
                "von selbst, wenn die Maus die Stangen verlässt ([[stangenbild]]).",
     "Zu langes Teil ohne FEHLER bei 12 m; Vorschlag 12 m + 6 m; Stangen-Popup folgt der Maus."],
    ["0.9.168", "<b>CSV-Dateien robuster</b>: Der <b>Kunden-Import</b> liest jetzt auch Dateien aus Excel für Mac, "
                "Unicode-Text (UTF-16), Komma- und Tab-Dateien, <i>sep=;</i> und Titelzeilen, stürzt bei kaputten "
                "Dateien nicht mehr ab und nennt bei jedem Fehler Zeile und Spalte (Buchstabe und Titel); Export → "
                "Import zeigt nie Fehler für unveränderte Kunden. Der <b>Kunden-Export</b> schützt führende Nullen, "
                "+49-Telefonnummern und Ähnliches vor Excel und schreibt unter Windows keine doppelten Zeilenenden "
                "mehr (auch Zukauf-, PLZ- und Fertigungs-CSV) ([[kunden_csv]]). Im <b>Angebots-CSV</b> stehen in "
                "Zahlenspalten nur noch Zahlen: Lieferzeit in Wochen (2 statt „ca. 2 Wochen“), Marge Netto% und "
                "Verschnitt ohne %-Zeichen, Schneidgas N2/O2 ([[csv_export]]).",
     "CSV robuster: Kunden-Import mit Zeile/Spalte, Excel-Schutz; Angebots-CSV Lieferzeit als Zahl."],
    ["0.9.165", "<b>E-Mail aus Outlook auslesen</b>: Eine ganze Mail (*.msg aus Outlook oder *.eml) im "
                "Anfrage-Ordner oder auf die Startseite gezogen reicht – das Programm packt STEP-Dateien, Formulare, "
                "ZIP-Archive und weitergeleitete Mails aus und belegt vor: Kunde über die Absenderadresse bzw. "
                "Domain, Anfrage-Nr. aus Betreff und Text, Wunschtermin als Lieferzeit (KW oder Datum), interne "
                "Bemerkung mit Absender und Betreff, Werkstoff (nur eindeutig) und Stückzahlen je Artikel. Der "
                "Prüfdialog zeigt oben, was aus der Mail kommt ([[anfrage_mail]]).",
     "Outlook-Mail (.msg/.eml) auslesen: Anhänge, Kunde, Anfrage-Nr., Lieferzeit, Werkstoff, Stückzahlen."],
    ["0.9.164", "<b>Sätze heben sich ab</b>: In der Positionsliste stehen die Positionen eines Satzes zusammen und "
                "sind je Satz farbig hinterlegt (abwechselnd blau und violett, auch im Dunkelmodus). Die Spalten "
                "Satz und Stück je Satz stehen gleich hinter Pos.; die erste Position zeigt fett Name und Anzahl "
                "Sätze. Eine Klammer am Zeilenkopf (▾ │ └) zeigt, was zusammengehört; Klick auf ▾ klappt den Satz "
                "zu. Im Reiter Kalkulation (kompakt und alle Spalten) gibt es die Spalte Satz mit derselben Farbe "
                "([[saetze_abheben]]).",
     "Sätze farbig und zusammen in Positionsliste und Kalkulation, Klammer am Zeilenkopf, zuklappbar."],
    ["0.9.163", "<b>STEP-Import und Editor robuster</b> (Testreihe über alle Testteile und die bisherigen STEP-Dateien): "
                "<b>Flowdrill</b> (Fließlochbohrung) fehlte im Editor, steht jetzt mit Kernloch Ø an der gemessenen "
                "Stelle; <b>Senkung</b> zeigt im 3D den Senkrand wie die STEP. <b>Offene Profile</b>: Gehrungen an U-, "
                "L- und Flachprofilen lagen teils auf der falschen Seite (bis 50 mm), Rechteck-Ausschnitte und "
                "Langlöcher waren nur ein Kreis; beides jetzt wie in der STEP. <b>C-Profil</b> mit der gemessenen "
                "Abkantung ([[schneidweg_rechner]]).",
     "STEP-Import robuster: Flowdrill im Editor, Gehrungen und Ausschnitte an offenen Profilen, C-Profil mit Lippe."],
    ["0.9.162", "<b>Kleine Löcher trotzdem schneiden</b>: Für Bohrungen kleiner als 0,7 × Wandstärke gibt es neben "
                "<i>Gravur Ø0,5</i> und <i>Loch Ø0,5</i> (markieren und aufbohren) die dritte Wahl <i>Ø schneiden "
                "(ohne Bohren)</i>: der Laser schneidet den vollen Lochdurchmesser, Zeit und Preis kommen aus dem "
                "Schneidweg, es gibt keine Zusatzarbeit Bohren und keine Warnung. Je Bohrung im Fenster Bohrungen "
                "prüfen wählbar, Vorgabe für STEP-Import und alle Editoren in der Einstellung <i>Bohrung kleiner "
                "als 0,7 × Wandstärke am Laser</i> ([[bohrungen_pruefen]]).",
     "Bohrung < 0,7 × Wand: 3. Option „Ø schneiden (ohne Bohren)“."],
    ["0.9.161", "<b>Wettbewerbsvergleich umgesetzt</b>: <b>Lager</b> (Einstellung, Vorgabe aus) mit Bestand, "
                "Zugang, Korrektur, Journal und – nur wenn eingeschaltet – <b>Reststücken</b>; im beauftragten Angebot "
                "<i>Material aus Lager …</i> plant, reserviert ohne Doppelbelegung und bucht den Verbrauch "
                "([[lager]]). <b>Nachkalkulation</b> mit Fracht und Ausschuss, gespeichertem Soll-Stand und "
                "<i>Auswertung aller Aufträge …</i>; Kennwert-Vorschläge für die Laserzeit nur nach Freigabe "
                "([[nachkalk_auswertung]]). <b>STEP-Merkmale prüfen …</b>: Status je Merkmal (sicher / prüfen / "
                "nicht erkannt), Rohdaten und Korrekturen ([[step_merkmale]]). <b>Arbeitsgänge vorschlagen …</b> "
                "nach eigenen Regeln, gerechnet erst nach Annehmen ([[arbeitsgaenge]]). <b>Varianten vergleichen …</b> "
                "mit Zielgröße ([[varianten]]). Reiter <b>Fertigung</b>: Freigabe mit festgehaltenem Stand, Status je "
                "Auftrag, Durchlaufzeiten, Export, Materialverbrauch je Charge ([[fertigung]]).",
     "Lager mit optionalen Reststücken, Nachkalkulation-Auswertung, STEP-Merkmale, Arbeitsgänge, Varianten, Fertigung."],
    ["0.9.160", "<b>Gehrung in 2D: lange Seite kürzer</b>: Bei einer Gehrung, die in 2D (90° zur Oberfläche) "
                "geschnitten wird, ist jetzt die Innenkante maßhaltig; die Spitze wird um Wand · tan(Winkel) kürzer "
                "(3 mm bei Wand 3 und 45°), damit innen nichts über die Gehrung ragt. <b>STEP</b>: Gehrungen, die in "
                "der Datei schon 2D geschnitten sind, werden als Gehrung erkannt (nicht mehr komplexes Ende). "
                "Größere Ausschnitte: ein langes Fenster im Rohr lag im Editor bis 6 mm daneben, eine Stufe am "
                "Rundrohr-Ende 1,3 mm; beides liegt jetzt genau wie in der STEP ([[schneidweg_rechner]]).",
     "Gehrung 2D mit maßhaltiger Innenkante, 2D-Gehrungen aus der STEP erkannt, große Ausschnitte genau."],
    ["0.9.159", "<b>Rüsten als Betrag in €</b> (je Angebot bzw. je Abmessung): Aus dem Betrag wird jetzt auch die "
                "<b>Rüstzeit</b> gerechnet, Betrag ÷ Stundensatz (z. B. 30 € bei 90 €/h = 20 min). Sie steht im Reiter "
                "<i>Zeiten & Arbeitskosten</i>, in den Werkstattpapieren und in der Nachkalkulation; der Preis bleibt "
                "genau der eingegebene Betrag ([[angebotskopf]]).",
     "Rüsten in €: Rüstzeit = Betrag ÷ Stundensatz."],
    ["0.9.158", "<b>STEP-Import in den Editor genau wie die STEP</b>: Gehrungen mit einem Schlitz an der Spitze, "
                "Ausklinkungen und andere komplexe Enden lagen im Rohr-Editor als gerades Ende (bis 80 mm daneben), "
                "der Schlitz fehlte. Jetzt stehen alle Enden in Editor, Skizze und 3D wie in der STEP; ein Schlitz, "
                "der ins Ende läuft, ist eine eigene Zeile „Teil von Ende B“ (offen zum Ende, kein eigener Einstich, "
                "Schneidweg unverändert). Schrägschnitt zweiachsig: gemessene Richtung bleibt im Editor, Spitze auf "
                "der gerundeten Ecke ([[schneidweg_rechner]]). Ältere Importe: STEP neu einlesen.",
     "STEP-Import: Gehrungen, Ausklinkungen und Schlitze im Editor genau wie in der STEP."],
    ["0.9.157", "<b>Rohr mit großem Ausschnitt</b>: Ein Rund-, Quadrat- oder Rechteckrohr, das an beiden Enden als "
                "Ring gezeichnet ist und dazwischen fast über die ganze Länge offen (Längsausschnitt, Sattel mit "
                "Schlitz, Kerben am Rand), wird wieder als Rohr erkannt (war <i>offenes Sonderprofil</i>). Der "
                "Ausschnitt ist Innenkontur genau wie in der STEP, die Ringe der Zeichnung bleiben unverändert. Ein "
                "Ausschnitt, der an einen Sattel anschließt, gilt nicht mehr als Fließloch ([[offene_rohre]]).",
     "Rohr mit großem Ausschnitt und geschlossenen Enden wird als Rohr erkannt."],
    ["0.9.156", "<b>Zusatzarbeiten unter der Position</b>: Mit dem Häkchen <b>Zusatzarbeiten unter Position</b> "
                "(Vorgabe an) steht unter jeder Position je Arbeitsschritt eine eingerückte Zeile mit Menge, Preis je "
                "Einheit, Zeit, € je Teil, € der Position und eigen/Fremdleistung, in der Reihenfolge der Werkstatt: "
                "Programmieren, Gewinde, Nachbearbeitung, Montage mit Zukaufteilen, Oberfläche, Prüfung, Verpackung. "
                "Gravur extra und andere Laserzeit-Arbeiten stecken im Laserschneiden und erscheinen nicht. Auch in "
                "der kompakten Kalkulation; Doppelklick öffnet die Zusatzarbeiten ([[zusatz_unterzeilen]]).",
     "Häkchen „Zusatzarbeiten unter Position“: je Arbeitsschritt eine Zeile unter der Position."],
    ["0.9.155", "<b>Schweißnaht und Gravur auch bei Spalt</b>: Liegt zwischen Blech und Rohr (oder zwei anderen Teilen "
                "einer Baugruppe) ein Spalt bis 3 mm (Einstellung), erkennt der STEP-Import die Naht und graviert den "
                "Umriss genau unter das Blech; Vorschläge und Anbauteile tragen das Spaltmaß und sind zum Prüfen "
                "markiert, die Teile werden nie verschoben. Neu: WARNUNG bei Spalt über 2 mm (Einstellung) und für "
                "Teile ohne Naht zu einem anderen Teil. Der Spalt kostet mehr Schweißgut: Nahtgruppen rechnen mit a + Spalt "
                "(gelb bis „a-Maß und Spalt bestätigen“), auch eine im 3D gezeichnete Naht findet das Teil auf der "
                "anderen Seite des Spalts. Rohr durch ein Blech gesteckt: Naht rundum, beidseitig ([[naht_spalt]]). Neu im Reiter Nahtgruppen: "
                "<b>Aus Zeichnung …</b> liest a-Maße (DIN EN ISO 2553) und Stückliste aus PDF, DXF oder Scan "
                "([[zeichnung_baugruppe]]).",
     "Schweißnaht und Gravur auch bei Spalt zwischen Blech und Rohr."],
    ["0.9.154", "<b>Hell- und Dunkelmodus optisch verbessert</b>: Im Dunkelmodus sind Rahmen von Eingabefeldern, "
                "Auswahllisten und Häkchenkästchen wieder sichtbar, Hauptknöpfe kräftig blau mit gut lesbarer weißer "
                "Schrift, die Herkunft der Merkmale im Teile-Editor und die Legende der Kostenbalken nicht mehr dunkel "
                "auf dunkel. Im Stangenbild steht die Positionsnummer auf hellen Teilfarben in dunkler Schrift. Der "
                "Hellmodus hat eine ruhige, einheitlich kühlgraue Fensterfläche ([[einstellungen]]).",
     "Dunkelmodus: sichtbare Rahmen und Häkchen, lesbare Hauptknöpfe; Hellmodus einheitlich kühlgrau; Stangenbild "
     "lesbare Positionsnummern."],
    ["0.9.153", "<b>Angebot aus STEP schneller</b>: Der Prüfdialog zeigt alle Dateien in einer Liste (Pfeile "
                "springen zur Datei), den Hinweis gleich hinter dem Teil und passt auf 1366 px. Oben stehen Kunde und "
                "<b>Anfrage-Nr.</b> (Vorschlag aus dem Ordnernamen). Unter <i>Werte setzen</i> gibt es eine "
                "<b>Zusatzarbeit für alle</b> (z. B. Feuerverzinken), auch fürs Importprofil des Kunden "
                "([[importprofile]]). <b>Bohrungen prüfen</b> öffnet für alle Positionen ein Fenster "
                "([[bohrungen_pruefen]]). <b>Fehler behoben</b>: Zusatzarbeiten für mehrere markierte Positionen "
                "überschrieben Gewinde, Senken und Flowdrill der anderen; jetzt ändert sich nur das Gemeinsame "
                "([[zusatzarbeiten_angebot]]). Die Spalte <b>Gewinde · Zusatzarbeiten</b> steht hinter der "
                "Artikelnummer; bis zum automatischen Optimieren steht „wird berechnet …“ statt eines Preises ohne "
                "Material. <b>Rüsten</b> wahlweise als fester Betrag in € je Angebot bzw. je Abmessung statt Minuten "
                "([[angebotskopf]]).",
     "STEP-Prüfdialog mit allen Dateien, Anfrage-Nr. und Zusatzarbeit für alle; Bohrungen aller Positionen in einem "
     "Fenster; Fehler Zusatzarbeiten bei Mehrfachauswahl behoben; Rüsten wahlweise in €."],
    ["0.9.152", "<b>Preisregeln nach der Prüfung der Preisberechnung</b> (26.10.2026): Zukaufteile und Bleche "
                "bekommen <b>keinen Gewinn</b> mehr, nur ihren Aufschlag; der Gewinn rechnet auf die Selbstkosten "
                "ohne Zukaufteile. Der <b>Mindestpreis</b> gilt für die Ware ohne Fracht nach Abzug des Skontos "
                "([[mindestpreis]]). Der <b>Satzpreis</b> wird aus den ungerundeten Stückpreisen gebildet und ist "
                "damit gleich dem Staffelpreis derselben Menge. Die <b>Mindestmarge</b> misst den Gewinn am "
                "Warenwert. <b>Pauschale je Abmessung</b>: Vorgabe 0 € (Rüsten je Abmessung deckt sie). Rüsten "
                "Maschine wird nach Maschinenzeit, der Stangenwechsel nach Stangenanteil verteilt (Summen gleich). "
                "<b>Zuschnittkosten</b> beim Lieferanten gehen in die Stangenkosten ein. Die <b>Fracht</b> einer "
                "Schweißbaugruppe trägt die Baugruppe als ein Packstück (keine Meldung „Gewicht fehlt“ mehr). "
                "Festgeschriebene Angebote rechnen wie verschickt.",
     "Preisregeln: Zukauf ohne Gewinn, Mindestpreis für die Ware, Satzpreis wie Staffel, Fracht bei Baugruppen."],
    ["0.9.151", "<b>Aufschlag Bleche</b> und <b>Aufschlag Zukaufteile</b> je Angebot (Karte Kalkulation, unter "
                "Zuschlag Fremdleistung): Vorgabe je 10 % aus den Einstellungen, % auf den Einstand aller Bleche bzw. "
                "aller übrigen Zukaufteile des Angebots; ersetzt dort Artikel-, Kategorie- und Standardaufschlag, ein "
                "Positionsaufschlag geht vor. Die Zeilen stehen nur da, wenn das Angebot Bleche bzw. Zukaufteile hat; "
                "ältere Angebote rechnen wie bisher ([[angebotskopf]]).",
     "Aufschlag Bleche und Zukaufteile je Angebot (Vorgabe 10 %)."],
    ["0.9.150", "<b>Stangen von Hand vorgeben</b>: Im Fenster <i>Material …</i> hat jede Abmessung die Spalte "
                "<b>Stangen vorgegeben</b>. Dort lassen sich mehrere Stangenlängen mit Stückzahl eintragen (z. B. "
                "3 × 6.000 + 2 × 4.500 mm). Die Optimierung plant dann nur mit genau diesen Stangen, mit möglichst "
                "wenig Stangenlänge; Teile, die nicht mehr passen, stehen unter <i>nicht eingeplant</i>. Staffelpreise "
                "rechnen ohne Vorgabe ([[stangen_vorgabe]]). Außerdem meldet ein von Hand eingetragener Meterpreis "
                "nichts mehr im Status: der berechnete Preis ist nur Vorgabe ([[meterpreis]]). Das <b>Stangenbild</b> "
                "öffnet jetzt in der <i>Übersicht</i>; bleibt die Maus 1 Sekunde auf einer Stange, zeigt ein kleines "
                "Fenster ihre Detail-Ansicht (Kennzahlen, Teile, Abwicklung), Esc schließt es; die Wartezeit ist unter "
                "Einstellungen › Ansicht einstellbar ([[stangenbild]]).",
     "Stangen von Hand vorgeben; Meterpreis von Hand ohne Meldung; Stangenbild: Übersicht als Standard, Details per "
     "Maus"],
    ["0.9.149", "<b>Konturen: bei 90° zur Oberfläche gilt die Innenkante</b>: Wird eine Kontur senkrecht zur Oberfläche "
                "geschnitten (2D), hat sie innen genau die Maße der Zeichnung bzw. der STEP; der Strahl steht an jedem "
                "Punkt 90° zur Oberfläche, außen ist die Kontur auf dem Rundrohr und in der Rundung der Ecke "
                "(Quadrat-/Rechteckrohr, Kontur nah am Rand) deshalb breiter. 3D-Ansicht, Schnittkörper, Abwicklung, "
                "STEP-Export und Schnittlänge rechnen so. Mit <b>Schnittrichtung parallel (3D)</b> wird daraus die "
                "ebene Bearbeitung: ebene Schnittfläche, außen wie gezeichnet, Ansicht und Schnittlänge stellen sich "
                "beim Umschalten sofort um. Die Schnittrichtung gibt es jetzt auch beim Quadrat- und Rechteckrohr "
                "([[teile_editor]]).",
     "Konturen bei 90° zur Oberfläche: Innenkante maßhaltig, außen breiter; parallel (3D) = ebene Bearbeitung, auch "
     "am Eckradius."],
    ["0.9.148", "<b>Virtuelles Bauteil weiter genutzt</b>: Winkel/U aus größerem Profil und offen gezeichnete Rohre "
                "lassen sich als <b>STEP mit Stegen bzw. Ringen</b> speichern (Rechtsklick oder STEP speichern im "
                "Schneidweg-Rechner, Lage wie die Kundendatei). Je Position wählbar, ob die Stege <b>bleiben</b> "
                "(Vorgabe) oder <b>abgetrennt</b> werden (Zusatzarbeit „Stege abtrennen“ €/Stück). Zeichnung und "
                "Werkstattpapiere zeigen die Stege rot mit Hinweis; das <b>Gewicht</b> je Teil kommt aus dem "
                "gemessenen Volumen statt aus dem Metergewicht des größeren Profils ([[offene_rohre]]). Behoben: ein "
                "virtueller Winkel/U lag in Satz und Baugruppe um einige Millimeter verschoben, jetzt exakt wie in "
                "der STEP. "
                "Auch STEP speichern im Fenster <b>Satz in 3D</b> und im Editor der "
                "Schweißbaugruppe schreibt Winkel/U aus größerem Profil und offen gezeichnete Rohre als exakten "
                "Körper mit Stegen bzw. Ringen 2 mm (abgetrennt: wie gezeichnet) ([[step_baugruppe]]). Neue Prüfregel "
                "<b>Virtuelles Bauteil prüfen</b> warnt, wenn das gemessene Mehrvolumen der Stege nicht zum Profil "
                "passt ([[pruefregeln]]). Zusatzarbeiten in €/kg rechnen mit dem Gewicht aus dem Volumen, in €/m² "
                "mit der anteiligen Fläche. Die Stecknasen sind gegen das 3D-Modell nachgemessen: der Schneidweg "
                "stimmt auf 0,1 mm.",
     "Virtuelles Bauteil: STEP-Export (auch im Satz), Stege bleiben/abtrennen, Zeichnung, Gewicht, Prüfregel"],
    ["0.9.147", "<b>Online-Update im Firmennetz robuster</b>: Bricht der Download ab (Firewall, Proxy, "
                "Virenscanner), versucht das Programm es selbst bis zu sechsmal und macht an der Abbruchstelle "
                "weiter; ein späterer Versuch setzt das schon Geladene fort. Die Meldung nennt die wahrscheinliche "
                "Ursache (Sperrseite eines Proxys, HTTP 403, fremdes Zertifikat, fehlende Schreibrechte der portablen "
                "Version), jeder Versuch steht mit Proxy-Angabe im Protokoll ([[updates]]). <b>Neue Kopie findet die "
                "alten Daten</b>: Startet eine neu entpackte oder neu installierte Version ohne Daten, zeigt sie die "
                "zuletzt benutzten Daten (frühere portable Kopie oder installierte Version) an und übernimmt sie mit "
                "einem Klick samt Lizenz und Angebots-Ablage ([[datensicherung]]).",
     "Update: Download setzt nach Abbruch fort; neue Kopie übernimmt die alten Daten per Klick"],
    ["0.9.146", "<b>Teile im 3D anklicken</b>: Im Fenster Satz in 3D und im Editor der Schweißbaugruppe (Reiter "
                "Strukturbaum und 3D) wählt ein Klick auf ein Teil es aus, auch nahe an einer Kante; Strg+Klick nimmt "
                "weitere dazu oder weg. Liste und Baum gehen mit. Im Editor der Schweißbaugruppe stehen unter dem 3D "
                "<b>Knickrahmen erstellen …</b> und <b>Steckverbindung hinzufügen</b> für die gewählten Rohre "
                "([[baugruppe_baum]]). Beim Stecksystem zeigt eine Zeile im Reiter Steckverbindungen Aufnahme und "
                "Stecker blau im 3D, ein Klick auf ein Rohr markiert seine Verbindungen ([[satz_3d]]). "
                "<b>Doppelklick</b> wählt die ganze Gehrungskette, <b>Rechtsklick</b> öffnet ein Menü (Knickrahmen "
                "erstellen/lösen, Steckverbindung hinzufügen/tauschen/entfernen, Nur Gewähltes). Der "
                "<b>Rahmen-Assistent</b> zeigt den Rahmen im 3D und hat die Ecke <i>Knickrahmen</i>: der Rahmen wird "
                "gleich ein geknicktes Rohr ([[rahmen_assistent]]). Ein Klick in ein Feld einer Tabelle markiert "
                "jetzt auch die Zeile.",
     "Knickrahmen und Stecksystem: Teile im 3D per Klick, Doppelklick und Rechtsklick wählen; Rahmen-Assistent mit 3D"],
    ["0.9.145", "<b>STEP mit mehreren Teilen nicht mehr automatisch als Satz</b>: Im Dialog STEP-Import prüfen wird "
                "eine Baugruppe jetzt als Einzelpositionen übernommen. Das Feld <i>Anzahl</i> oben erhöht nur die "
                "Stückzahl aller Teile der Datei. Ein Satz entsteht nur mit dem Knopf <b>Als Satz</b>; dann zählt "
                "<i>Anzahl</i> als Anzahl Sätze und die Spalte zeigt Stück je Satz ([[step]]).",
     "STEP mit mehreren Teilen: Einzelpositionen, Anzahl erhöht Stückzahl, Satz nur mit Knopf „Als Satz“"],
    ["0.9.144", "<b>Winkel aus größerem Profil als virtuelles Bauteil</b>: Wird für einen Winkel oder ein U ein "
                "größeres Profil gleicher Form gewählt (z. B. L 33×30×6 aus L 60×40×6), misst das Programm jetzt das "
                "Teil plus je einen Steg 2 mm des größeren Profils an den Enden wie ein echtes Bauteil. Enden, "
                "Längsschnitte und Querschnitte stimmen damit genau, auch bei Gehrungen und Ausklinkungen am "
                "gekürzten Schenkel; im 3D sind die Stege rot. Gilt im Prüfdialog und beim Profilwechsel in der "
                "Positionstabelle ([[offene_rohre]]). Außerdem wartet das automatische Optimieren, solange Sie eine Zelle "
                "bearbeiten, damit die Eingabe nicht unterbrochen wird.",
     "Winkel/U aus größerem Profil: Teil mit Stegen 2 mm als virtuelles Bauteil gemessen"],
    ["0.9.143", "<b>Staffeln nie automatisch rechnen</b>: Staffelpreise werden nur noch mit dem Knopf "
                "<b>Staffelpreise rechnen</b> (Reiter Staffeln) gerechnet, nicht mehr im Hintergrund nach Änderungen "
                "und nicht vor dem Angebots-PDF. Veraltete Stufen haben keinen Preis und fehlen im Angebot; der "
                "Angebots-Check warnt davor. Das Angebots-PDF legt auch keine Standard-Staffeln mehr an, das macht "
                "nur der Knopf <b>Standard-Staffeln</b> ([[staffeln]]).",
     "Staffeln: nur noch auf Knopfdruck rechnen, nie automatisch"],
    ["0.9.142", "<b>STEP-Import: vier Fehler behoben</b>: Ein geschlossenes Rohr mit vielen Langlöchern (z. B. QR "
                "40x40x2) wurde als Kantteil erkannt; jetzt ist ein geschlossenes Rohr immer ein Rohr, alle Schnitte "
                "werden übernommen ([[bleche]]). Im Rohr-Editor fehlte der Umriss komplexer Enden (Ausklinkung wurde "
                "gerade gezeigt) und der Eckradius aus der STEP (Konturen lagen bei anderem Radius bis über 1 mm "
                "daneben); beides bleibt jetzt erhalten. Haben verschiedene Teile denselben Bauteilnamen, wurde beim "
                "Übernehmen nur eines übernommen; jetzt bekommt jedes weitere Teil die Nummer mit -2, -3 … "
                "([[importprofile]]).",
     "STEP-Import: Rohr nie Kantteil, Ausklinkung und Radius im Editor wie STEP, alle Positionen übernommen."],
    ["0.9.141", "<b>Schnittschema je Staffel</b>: Im Reiter <i>Staffeln</i> zeigt das Ergebnis je Stufe und "
                "Abmessung die Stangen (Anzahl × Lieferlänge, Ausnutzung) und ihre Kosten inkl. Verschnitt. Der neue "
                "Knopf <b>Schnittschema …</b> (oder Doppelklick) öffnet den Schnittplan der Stufe mit Stangen, Meter, "
                "Verschnitt, €/m und Materialkosten je Abmessung und dem Stangenbild. So ist der Materialpreis jeder "
                "Staffel nachvollziehbar. Gespeicherte Staffelpreise werden dafür einmal neu gerechnet ([[staffeln]]).",
     "Staffeln: Schnittschema je Stufe mit Stangen, Verschnitt und Materialkosten"],
    ["0.9.140", "<b>Rohrteil aus einer PDF-Zeichnung (Test)</b>: Mit der Einstellung <i>Testfunktion "
                "PDF-Zeichnungen</i> bietet <i>Neue Position</i> den Typ <i>Aus PDF-Zeichnung (Test)</i>. Profil, Länge, "
                "Werkstoff, Benennung, Artikel und Stückzahl kommen aus dem Text der Zeichnung (auch Scan oder Foto), "
                "der Rohr-Editor öffnet damit. Ist das PDF direkt aus dem CAD gespeichert, liest das Programm auch die "
                "Linien wie bei einer DXF: Enden, Bohrungen und Ausschnitte kommen mit. Englische Schriftfelder werden "
                "gelesen; fehlt das Profil im Text, kommt es aus den Maßen am Querschnitt und die Wandstärke wird aus "
                "den passenden Profilen gewählt ([[pdf_zeichnung]]).",
     "Testfunktion: Rohrteil aus einer PDF-Zeichnung, auch mit Enden und Konturen aus den Linien."],
    ["0.9.139", "<b>Blech-Editor: Konturen im 3D aus dem Material geschnitten</b>: Bohrungen, Senkungen, "
                "Langlöcher, Rechtecke und Polygone sind in der 3D-Ansicht echte Löcher mit Lochwand durch die "
                "Blechdicke, auch im gekanteten Teil und in der Biegung; bisher waren sie nur rote Linien auf der "
                "geschlossenen Fläche. Gravuren und Konturen, die über den Rand reichen oder sich überschneiden, "
                "bleiben Linien ([[blech_editor]]).",
     "Blech-Editor: Konturen im 3D als echte Löcher"],
    ["0.9.138", "<b>Schweißbaugruppen-Editor schneller</b>: Der Reiter <i>Strukturbaum und 3D</i> rechnete die "
                "Schweißnaht-Raupen bei jedem Klick im Baum neu und beim Öffnen doppelt; das Programm stand dabei je "
                "Klick mehrere Sekunden. Jetzt werden die Raupen einmal gerechnet und gemerkt, auch für das nächste "
                "Öffnen derselben Baugruppe, und die Suche der Flächen an der Naht prüft nur noch Dreiecke in der Nähe. "
                "Bei einem Satz mit 15 Teilen dauern sechs Klicks im Baum 5 s statt 33 s, der 3D-Reiter öffnet beim "
                "zweiten Mal in 2 s statt 9 s. Das Bild bleibt genau gleich ([[baugruppe_baum]]).",
     "Schweißbaugruppen-Editor: 3D und Klicks im Strukturbaum viel schneller"],
    ["0.9.137", "<b>Winkel aus größerem Profil: Stege 2 mm jetzt auch beim Profilwechsel</b>: Wird ein Winkel, U oder C "
                "auf ein größeres Profil gleicher Form gestellt (z. B. L 33×30×6 → L 60×40×6), rechnet das Programm die "
                "Längsschnitte zwischen den Stegen 2 mm an den Enden jetzt auch, wenn das Profil erst nach dem "
                "Übernehmen in der Positionstabelle oder im Rohr-Editor geändert wird. Fehlt das größere Profil in den "
                "Stammdaten, wird es mit den Maßen aus dem Namen angelegt statt mit den gemessenen "
                "([[offene_rohre]]).",
     "Winkel/U/C auf größeres Profil gestellt: Stege 2 mm auch nach dem Übernehmen, Profil mit Maßen aus dem Namen"],
    ["0.9.136", "<b>Scans und Fotos als Anfrageformular</b>: Gescannte PDFs, Faxe und Handyfotos (JPG, PNG, TIFF) "
                "liest die mitgelieferte Texterkennung Tesseract (Deutsch/Englisch) schon im Hintergrund, die Liste "
                "zeigt <i>liest Formular …</i>. Anfragenummer, Kunde und Stückzahlen wie beim PDF mit Text; leicht "
                "verwechselbare Zeichen (0/O, 4/A …) gleichen sich aus, unsichere Mengen sind gelb ([[anfragen]]).",
     "Scans, Faxe und Fotos als Anfrageformular (Texterkennung Tesseract)."],
    ["0.9.135", "<b>Große STEP-Dateien viel schneller eingelesen</b>: Ab 20 MB lässt der STEP-Import beim Einlesen zwei "
                "Prüfungen auf sich kreuzende Kanten weg, die mit der Zahl der Bohrungen quadratisch wachsen. Ein Rundrohr "
                "mit 7.000 Bohrungen wird so in etwa 13 min statt über 80 min eingelesen; "
                "Volumen und Messwerte bleiben gleich (geprüft mit 1.000 und 3.000 Bohrungen). Kleinere Dateien werden "
                "unverändert eingelesen ([[step]]).",
     "Große STEP-Dateien (ab 20 MB) viel schneller eingelesen, gleiche Messwerte"],
    ["0.9.134", "<b>Anfrageformular lesen</b>: Liegt bei einer neuen Anfrage ein PDF mit Text, liest das Programm "
                "die <b>Anfragenummer</b> (kommt in <i>Ihre Anfrage / Zeichen</i>, Unterordner heißt "
                "<i>Kunde – Anfragenummer</i>), den <b>Kunden</b> aus der Kundenliste und die <b>Stückzahlen</b> je "
                "Artikelnummer bzw. STEP-Dateiname. Unsicher erkannte Mengen sind im Prüfdialog gelb ([[anfragen]]).",
     "Anfrageformular (PDF mit Text): Anfragenummer, Kunde und Stückzahlen werden übernommen."],
    ["0.9.133", "<b>Neue Anfragen aus dem Anfrage-Ordner</b>: STEP-Dateien und Anfrageformulare in einen Ordner "
                "legen (Einstellungen → Ablage → <i>Anfrage-Ordner</i>); die Startseite zeigt sie unter <b>Neue "
                "Anfragen</b>. Ein Unterordner ist eine Anfrage, lose Dateien mit weniger als 10 Minuten Abstand "
                "auch. Öffnen macht daraus ein Angebot aus STEP und verschiebt die Dateien danach in den "
                "Angebotsordner; mehrere Anfragen eines Kunden lassen sich zusammen öffnen, Kollegen sehen <i>in "
                "Bearbeitung</i> ([[anfragen]]).",
     "Neue Anfragen aus dem Anfrage-Ordner auf der Startseite, Öffnen als Angebot, Dateien in den Angebotsordner"],
    ["0.9.132", "<b>Design-Prüfung</b>: Die Fußzeile der PDFs wird bei langen Firmendaten kleiner bzw. zweizeilig und "
                "läuft nicht mehr in „Seite x von y“. In den Werkstattpapieren steht die Spalte <i>Lage</i> mittig "
                "und breiter. Die <b>Übersicht</b> rechts wird so breit wie ihr Inhalt und schneidet keine Beträge "
                "mehr ab; die <b>Staffelkurve</b> zeigt die Preise auf hellem Grund neben der Linie und den größten "
                "Preis an der Achse. Der <b>Angebots-Check</b> warnt, wenn ein Staffelpreis dem Angebotspreis "
                "widerspricht ([[angebots_check]]).",
     "Design-Prüfung: PDF-Fußzeile, Spalte Lage, Übersicht nicht abgeschnitten, Staffelkurve, Check Staffel gegen Angebotspreis"],
    ["0.9.131", "<b>Angebotskopf und Kalkulation kompakter</b>: Bearbeiter neben der Bemerkung, der Satz „Im Angebot: "
                "Lieferzeit …“ nur noch ohne Lieferzeit (sonst als Tooltip); die Fracht steht auf breiten Bildschirmen "
                "rechts neben der Kalkulation, der Haken Mindestauftragswert unter Verkauf und Gewinn. <i>Rüstzeit je "
                "Maschine</i> fällt bei 0 min weg, <b>Stangenwechsel je Stange</b> ist je Angebot änderbar (gelb bei "
                "Abweichung, Stangenwechsel SN bleibt) ([[angebotskopf]]). Das Ablagefeld neben <i>Neue "
                "Position</i> nimmt <b>STEP und DXF</b> per Ziehen oder Klick an, auch gemischt; <i>STEP importieren "
                "…</i> steht nur noch im Menü (Strg+I) ([[step]]).",
     "Kopf und Kalkulation kompakter, Stangenwechsel je Angebot, Ablagefeld für STEP und DXF."],
    ["0.9.130", "<b>Fehlersuche</b>: Die <b>Schnellzeile</b> liest Profilmaße mit Leerzeichen (<i>RR 42,4 x 2</i>, "
                "<i>QR 40 x 40 x 3</i>) und <i>1250 x 20</i> als Länge × Stück; ein mehrdeutiger Werkstoff (<i>S235</i>) "
                "nimmt den der letzten Position, die Vorgabe bzw. den zuletzt benutzten, sonst Hinweis "
                "<i>mehrdeutig</i> ([[schnellzeile]]). Halbschalen (Teile je Rohrumfang): Meterpreise und Fenster "
                "Abmessung zählen die Teilemeter nach Rohrstücken. Der <b>Notfallcode</b> gilt nach dem spätesten "
                "gesehenen Datum, eine zurückgestellte Uhr macht einen alten Code nicht wieder gültig "
                "([[lizenz_laden]]). Vollmaterial aus STEP: Hinweis <i>Bohrungen/Gewinde nicht ausgewertet, bitte "
                "prüfen</i> ([[vollmaterial]]).",
     "Fehlersuche: Schnellzeile (Leerzeichen, Länge × Stück, S235), Halbschalen-Meter, Notfallcode, Vollmaterial-Hinweis"],
    ["0.9.129", "<b>Schnittkörper im 3D</b>: Jede Kontur ist zusätzlich ein halb durchsichtiger Körper, so tief wie "
                "sie schneidet – eine Wand, beide Wände (durchgehend bis unter die Gegenwand), je Kopie bei allen "
                "Seiten, eine schräge Bohrung entlang ihrer Neigung, eine Gravur so tief wie angegeben, beim Blech "
                "durch die Dicke. Farbe je Konturart, die Maus darüber zeigt Kontur und Tiefe, die gewählte Kontur ist "
                "kräftiger, ein Klick ins Loch wählt sie. Vorgabe an, abschaltbar mit <b>Schnittkörper</b> (Leiste "
                "unter dem 3D, Blick-Menü, Rechtsklick → Darstellung); gilt für Rohr- und Blech-Editor, "
                "Schweißbaugruppe und Satz in 3D ([[ansicht_3d_bedienung]]). Unbekannte Konturen (Sonderkontur) "
                "sind pink und haben die Form aus der importierten STEP-Datei, V-Ausschnitte der Knickrahmen braun; "
                "die Körper stehen außen und innen je 2 mm über. <b>Konturen genau wie die STEP</b>: Konturen über "
                "gerundete Ecken und Bohrungen auf den Seiten vorne/unten/hinten lagen bis zu einigen mm neben der "
                "STEP, jetzt auf Hundertstel genau; der Eckradius kommt aus der STEP-Datei, komplexe Enden haben im 3D "
                "ihren gemessenen Verlauf, Rundrohre stehen im 3D wie die STEP. Schon importierte Teile mit <b>STEP "
                "neu einlesen …</b> korrigieren.",
     "Schnittkörper im 3D; Konturen und Enden aus der STEP auf Hundertstel genau"],
    ["0.9.128", "<b>Eingaben intuitiver</b>: Ja/Nein-Einstellungen sind Schalter, Ja/Nein-Spalten der Tabellen "
                "Häkchen in der Zelle (ein Klick, Leertaste, J/N). Wenige Möglichkeiten (Thema, Dichte, "
                "Eingaberichtung …) stehen als Knopfreihe da; feste Auswahllisten der Einstellungen nehmen keine "
                "Tippfehler mehr an. In allen Zahlenfeldern und Zahlenspalten darf man rechnen (<i>6000/4</i>), der "
                "alte Wert ist beim Hineinklicken markiert, eine unfertige Rechnung rot umrandet ([[eingaben]]). "
                "Fenster passen auf den Bildschirm (auch gemerkte Größen am Laptop), das offene Fenster bleibt vor dem "
                "Hauptfenster ([[fenster_merken]]).",
     "Schalter, Knopfreihen, Rechnen im Feld, Fenster passen und bleiben vorne"],
    ["0.9.127", "<b>Abwicklung als Fenster</b>: Rohr- und Blech-Editor haben oben rechts im Menüband den Knopf "
                "<b>Abwicklung</b>; er zeigt die Abwicklung groß in einem eigenen Fenster, das jeder Eingabe folgt. "
                "<b>Esc</b> schließt nur dieses Fenster, der Editor bleibt offen ([[teile_editor]]). Fehler behoben: "
                "<b>Enter</b> nach einer Eingabe schloss den Editor (auch Baugruppe und Satz in 3D); jetzt bestätigt "
                "Enter nur die Eingabe.",
     "Abwicklung im eigenen Fenster (Esc schließt nur das Fenster); Enter schließt den Editor nicht mehr"],
    ["0.9.126", "<b>3D drehen um den Mauszeiger</b>: In allen 3D-Ansichten (Teile-Editor Rohr und Blech, "
                "Schweißbaugruppe, Satz in 3D, STEP-Prüfdialog, 3D-Ansicht der Positionen) dreht die linke Maustaste "
                "jetzt um den Punkt des Modells unter dem Mauszeiger; ein kleiner Kreis zeigt ihn beim Drehen. Neben "
                "dem Modell gedrückt, dreht die Ansicht wie bisher um die Modellmitte. Das Mausrad zoomt zur "
                "Mausposition ([[step_3d_ansicht]]).",
     "3D: Drehpunkt unter dem Mauszeiger, Zoom zur Mausposition"],
    ["0.9.125", "<b>STEP-Baugruppe: Teile genau an ihrer Stelle</b>: Beim STEP speichern einer Baugruppe oder eines "
                "Satzes lagen quadratische Bleche verdreht und versetzt, Flachstahl als Blech teils 40 mm daneben. Das "
                "Ausrichten am 3D-Netz der STEP-Messung prüft jetzt die Achsen der Einbaulage, der Datei und der Kanten, "
                "rechnet mit dem genauen Flächenschwerpunkt und führt nach; Umlaute in den Teilenamen stimmen "
                "([[step_baugruppe]]). <b>Nasen nie in die Außenwand</b>: <i>Alle Stöße stecken</i> prüft jede Nase "
                "auf der Wand der Aufnahme; passt sie nicht, werden die Nasen um 90° gedreht oder es bleibt eine Nase, "
                "an Ecken je Träger eine Nase, um 90° versetzt; Lage x = Mitte des Steckers. Gleiche Teile, die andere "
                "Nasen oder Schlitze brauchen, werden in eigene Positionen geteilt; nur gedreht eingebaute gleiche "
                "Rohre bleiben eine Position ([[steckverbindung]]).",
     "STEP-Baugruppe: Bleche genau an ihrer Stelle; Stecknasen nie in die Außenwand, Ecken je Träger eine Nase."],
    ["0.9.124", "<b>DXF-Import Rohr mit Patricks Bauteil 1 verbessert</b>: Die Striche des Schnittverlaufs (A–A) "
                "machten die Draufsicht zu lang; deshalb wurde die Vorderansicht verworfen und die Gehrung als "
                "Ausklinkung gelesen, Bohrungen lagen 12 mm daneben. Jetzt: Gehrung 30° richtig, Fenster mit Eckradius, "
                "Ø 50 durch beide Wände an der richtigen Stelle, schräge Bohrung als Bohrung mit Neigung "
                "([[dxf_rohr]]).",
     "DXF-Import Rohr: Schnittverlauf, Gehrung, schräge Bohrung"],
    ["0.9.123", "<b>Performance-Update</b> (Belastungstest Rundrohr 84 × 2 mit 200, 1.000 und 7.000 Bohrungen): Das "
                "3D-Modell aus den Eingaben rechnet bei vielen Bohrungen ein Mehrfaches schneller und wird gemerkt "
                "(1.000 Bohrungen: 24 s → 5 s); der Rohr-Editor öffnet dreimal so schnell, eine Änderung braucht keine "
                "18 s mehr für die Ergebnistabelle. Satz in 3D und Baugruppe: ein Klick rechnet die Teile nicht neu. "
                "<b>STEP speichern</b> zieht nicht überlappende Bohrungen in einem Durchgang ab (1.000 Bohrungen: über "
                "5 min → 20 s), zeigt bei langen Exporten Dauer und Abbrechen, das Zeitlimit wächst mit den Bohrungen "
                "([[step_export]]). Positionsliste, Vorschaubilder, Werkstattpapiere und Stangenbild schneller; "
                "Staffeln und Nachkalkulation füllen sich erst beim Öffnen des Reiters. Behoben: Angebots-PDF mit "
                "einem Satz, der nicht auf eine Seite passt (Fehler beim Erzeugen); der Satz bricht jetzt um, die "
                "Spaltenköpfe stehen auf jeder Seite. Neu: <b>Systemvoraussetzungen</b> in der Anleitung und "
                "<b>Hilfe → Systemprüfung …</b>, einmal nach Installation bzw. Update mit Hinweis, wenn der Rechner "
                "unter dem Minimum liegt ([[systemvoraussetzungen]]). Alle Preise, Zeiten und Messwerte bleiben gleich.",
     "Performance-Update: 3D, Rohr-Editor, STEP speichern viel schneller; Systemvoraussetzungen und Systemprüfung"],
    ["0.9.122", "<b>Abwicklung mit ausgeschnittenen Konturen</b>: In der Abwicklung der Skizze (Schneidweg-Rechner, "
                "Teile-Editor, Zeichnung) sind Bohrungen, Rechtecke, Langlöcher und andere Konturen jetzt als Loch im "
                "Material zu sehen; das Material ist etwas kräftiger hinterlegt, Gravuren bleiben Linien. Eine "
                "Text-Gravur steht in Skizze und Abwicklung als echte Schrift statt als Rechteck. Im Blech-Editor sind "
                "die Konturen ebenso ausgeschnitten "
                "([[schneidweg_rechner]]).",
     "Abwicklung: Konturen als ausgeschnitten dargestellt"],
    ["0.9.121", "<b>Vollmaterial als Zukaufartikel</b>: neue Artikeltypen <b>Rundstahl</b> und <b>Vierkantstahl</b> "
                "(Ø bzw. Kante, Länge, Werkstoff); Gewicht aus der Dichte, EK je Stück = Gewicht × Preis je kg "
                "(Vorgabe Tonnenpreis des Werkstoffs), Kategorie <i>Vollmaterial</i> ([[vollmaterial]]). Der "
                "STEP-Import übernimmt Rund- und Vierkantstahl als Zukaufteil-Positionen (Gruppe <i>Vollmaterial</i> im "
                "Prüfdialog, [[bleche]]), von Hand über <b>Neue Position → Zukaufteil</b> mit Art Rundstahl bzw. "
                "Vierkantstahl. Gesägt wird über die neue Zusatzarbeit <b>Sägen</b> (€ je Schnitt); Zusatzarbeiten an "
                "Zukaufteil-Positionen werden jetzt mitgerechnet ([[zukauf_positionen]]).",
     "Rund- und Vierkantstahl als Zukaufartikel (EK aus €/kg, STEP-Import, Zusatzarbeit Sägen)."],
    ["0.9.120", "<b>Admin-Passwort in der Admin-Lizenz</b>: Das Lizenz-Werkzeug fragt beim Ausstellen einer Admin-Lizenz "
                "das Admin-Passwort ab (mindestens 10 Zeichen) und legt es verschlüsselt in die signierte Lizenz; nur "
                "dieses gilt dann beim Start. Ändern = Admin-Lizenz neu ausstellen (Verlängern …); nach dem Laden nimmt der "
                "Rechner die alte Admin-Lizenz nicht mehr an. Ältere Admin-Lizenzen "
                "ohne Passwort nutzen weiter das Passwort der Einstellungen. Das Passwort der Einstellungen lässt sich "
                "nur noch mit Admin-Rechten setzen, ändern oder entfernen. Passwort vergessen: Notfallcode aus dem "
                "Lizenz-Werkzeug für die Rechner-ID, gilt heute und morgen ([[lizenz_laden]]).",
     "Admin-Passwort in der Admin-Lizenz, Einstellungs-Passwort nur mit Admin-Rechten, Notfallcode"],
    ["0.9.119", "<b>Größte Nasenbreite der Steckverbindung</b>: Die Nase bleibt auf der geraden Wandfläche des "
                "Steckers (Wandbreite − 2 × Eckradius) mit einem Rand je Seite (neue Einstellung, Vorgabe 2 mm); ein "
                "breiterer Wert wird automatisch gekürzt und im Text der Verbindung genannt ([[steckverbindung]]).",
     "Steckverbindung: Nase höchstens gerade Wandfläche − 2 × Rand"],
    ["0.9.118", "<b>Gravur der Anbauteile im 3D und im STEP</b>: Das 3D aus den Eingaben (Rohr-Editor, 3D der "
                "Position) zeigt die Gravur aufgeschweißter Bolzen, Laschen und Bleche an ihrer Stelle, wie sie unter "
                "Anbauteile prüfen gewählt ist. STEP speichern schneidet sie als Rille 0,1 mm ins Rohr. Gilt für Teile, "
                "die ab dieser Version eingelesen werden ([[anbauteile]]).",
     "Gravur der Anbauteile im 3D aus den Eingaben und als Rille im STEP"],
    ["0.9.117", "<b>Offen gezeichnete Rohre aus dem Rohr</b>: Ein Quadrat- oder Rechteckrohr, das der Kunde als "
                "gekantetes Blech mit einer offenen Seite gezeichnet hat (U offen, C mit Schlitz, U mit Lasche), und "
                "Halbschalen eines Rundrohrs erkennt der STEP-Import und rechnet sie aus dem geschlossenen Rohr: an "
                "Ende A und B bleibt je ein Ring 2 mm des ganzen Rohrs stehen (Radius aus der STEP, an allen Ecken "
                "gleich), dazwischen wird die offene Seite als Fenster ausgeschnitten. Rohrgröße = nächstgrößeres "
                "Normrohr, die Datei bleibt unverändert. Nichts fällt weg: ragen scharfe Schenkelenden über die "
                "Rohrecken, wird das nächstgrößere Rohr genommen, bei dem der Radius erst danach beginnt. Halbschalen: "
                "passen mehrere in einen Umfang (5 mm Luft), werden sie einzeln freigeschnitten, Rohrstücke = Stück ÷ "
                "je Umfang (neues Feld Teile je Rohrumfang). Ein anderes Rohr in der Profil-ID rechnet Enden und "
                "Fenster um; ein Winkel, U oder C aus einem größeren Profil gleicher Form (z. B. L 33×30×6 aus L "
                "60×40×6) bekommt gekürzte Schenkel mit Stegen 2 mm an den Enden, aus einem Rohr Ringe und Fenster. Immer Rohr; ohne Normmaß oder über der Maschinengrenze automatisch Kantteil, Kantteil und "
                "U/C immer zur Auswahl. Die Ringe sind im 3D rot und laufen wie die Nachbarwände (auch Gehrungen). Ein "
                "Spalt bis 2 mm wird ganz geschlossen ([[offene_rohre]]).",
     "Offen gezeichnete Rohre und Halbschalen im STEP: aus dem Rohr mit Ringen 2 mm an den Enden"],
    ["0.9.116", "<b>Bedienung schneller</b>: Neues Angebot aus STEP in einem Fenster: Kunde oben im Prüfdialog, "
                "fehlende Profile und doppelte Artikel als Häkchen statt Rückfragen, Knopf <b>Übernehmen und Angebot "
                "(PDF)</b> ([[angebot_aus_step]]). Hinweise als Einblendung ohne OK-Klick, Löschen im Angebot ohne "
                "Rückfrage mit <b>Rückgängig</b> in der Einblendung, Bericht im Meldungsverlauf ([[meldungen]]). "
                "Rechtsklick zeigt nur die passenden Einträge, <b>Für markierte setzen …</b> ändert Werkstoff und "
                "Oberfläche mehrerer Positionen ([[rechtsklick]]). <b>◀ Vorige / Nächste ▶</b> in Schneidweg-Rechner, "
                "Blech-Editor und Baugruppe ([[blaettern]]). Fenstergröße und Teiler gemerkt, offene Angebote nach "
                "dem Neustart wieder offen, zuletzt benutzte Profile und Werkstoffe oben in den Listen "
                "([[fenster_merken]]). <b>Schnellzeile</b> über der Positionsliste: „QR 40x3 S235 1250 20“ + Eingabe "
                "legt die Position an, auch mehrere Zeilen aus E-Mail oder Excel ([[schnellzeile]]). Der "
                "Prüfdialog <b>lernt</b>: Korrekturen per Häkchen ins Importprofil des Kunden ([[importprofile]]).",
     "STEP-Anfrage in einem Fenster, Rückgängig statt Rückfragen, Blättern, Schnellzeile, Prüfdialog lernt"],
    ["0.9.115", "<b>Rahmen-Assistent</b>: Neue Position → Rahmen-Assistent legt einen Rechteckrahmen oder Quader aus "
                "Quadrat-, Rechteck- oder Rundrohr ohne STEP-Datei an. Aus Außenmaß, Profil und Ecken (Gehrung, stumpf, "
                "stumpf mit Steckverbindungen) entstehen die Rohre als Positionen eines Satzes mit Einbaulage und Stößen, "
                "so dass Satz in 3D, Vorschläge, Steckverbindungen und Montagefolge wie bei einer STEP-Datei arbeiten "
                "([[rahmen_assistent]]).",
     "Rahmen-Assistent: Rechteckrahmen und Quader aus Rohr ohne STEP"],
    ["0.9.114", "<b>Montagefolge und Montageblatt</b>: Knopf Montage über dem 3D (Schweißbaugruppe, Satz in 3D) baut "
                "die gesteckten Teile Schritt für Schritt auf, mit Text je Schritt (Teil, Marke, Steckrichtung), und "
                "zieht sie als Explosionsansicht auseinander. Die Werkstattpapiere haben je Baugruppe bzw. Satz mit "
                "Steckverbindungen ein Montageblatt mit Skizze und Schritten zum Abhaken ([[montagefolge]]).",
     "Montagefolge im 3D mit Explosion, Montageblatt in den Werkstattpapieren"],
    ["0.9.113", "<b>Montagemarken und Steckbarkeit</b>: Steckverbindungen bekommen auf Wunsch eine Zahl, die neben "
                "die Schlitze der Aufnahme und auf das Ende des Steckers graviert wird (Knopf Marken nummerieren, "
                "Einstellung für neue Verbindungen, Vorgabe aus). Steckbarkeit prüfen sucht eine Reihenfolge, in der "
                "sich alle Teile stecken lassen, und meldet Schlitze über Konturen und feste Längsnähte auf Schlitzen "
                "oder Nasen ([[montagemarken]]).",
     "Montagemarken an Schlitz und Nase, Steckbarkeit prüfen"],
    ["0.9.112", "<b>DXF-Import für verschiedene Zeichnungen</b>: Rohrzeichnungen nach USA (Drittwinkel), senkrecht "
                "gezeichnete Rohre, Blattrahmen, mehrere Teile auf einem Blatt und Profiltexte wie Ø42,4x2 werden "
                "erkannt. Ist das Programm unsicher, zeigt ein Zuordnungsfenster die Ansichten zum Zuordnen; die "
                "Projektion merkt es sich je Zeichnungsstil ([[dxf_rohr]]). Außerdem bleibt eine Gravur über einer Biegung "
                "im STEP des Kantteils erhalten.",
     "DXF-Import robust: USA-Projektion, gedreht, mehrere Teile, Zuordnungsfenster"],
    ["0.9.111", "<b>Vorschläge mit Ersparnis</b>: Im Fenster Satz in 3D und im Editor der Schweißbaugruppe findet "
                "das Programm Knickrahmen, Steckverbindungen aus den Stößen der STEP-Datei und eine günstige Lage der "
                "Längsnaht (frei von Konturen, Schlitzen und Nasen, bevorzugt innen) selbst. Je Vorschlag steht, was "
                "er spart oder kostet (Ecknähte, Positionieren, Knicken, Laserzeit), nur aus vorhandenen Werten; "
                "anhaken und übernehmen ([[vorschlaege]]). Nahtgruppen aus den STEP-Vorschlägen verlieren die Ecken "
                "eines neuen Knickrahmens.",
     "Vorschläge Knickrahmen, Steckverbindung, Längsnaht mit Ersparnis"],
    ["0.9.110", "<b>Baugruppe und Satz als STEP</b>: STEP speichern im Editor der Schweißbaugruppe und im Fenster "
                "Satz in 3D schreibt alle Teile als STEP-Baugruppe mit echten Volumenkörpern in der Einbaulage, "
                "gleiche Teile einmal definiert, Unterbaugruppen wie im Strukturbaum. Rohre mit Schlitzen und Nasen, "
                "Bleche eben oder gekantet ([[step_baugruppe]]).",
     "Baugruppe und Satz als STEP-Baugruppe speichern"],
    ["0.9.109", "<b>Gekantete Bleche als STEP</b>: STEP speichern im Blech-Editor schreibt jetzt auch Kantteile und "
                "mehrachsig gekantete Bleche aus dem STEP-Import (Schale, Kasten) als echten Volumenkörper. "
                "Innenradius wie eingegeben, Außenmaße wie die Schenkel; Bohrungen und Konturen werden mitgebogen, "
                "auch in der Biegezone ([[step_export]]).",
     "STEP speichern auch für gekantete Bleche"],
    ["0.9.108", "<b>Rohrteil aus einer DXF-Zeichnung</b>: Zeichnungen mit Vorderansicht, Draufsicht und Schnitt werden "
                "ein Rohrteil im Rohr-Editor (<i>Neue Position → Aus DXF</i>, DXF aufs Angebot ziehen oder im "
                "Rohr-Editor <i>DXF importieren</i>). Maßstab je Ansicht aus der Bemaßung, Profil aus dem Schnitt, "
                "Länge, Gehrungen, Bohrungen, Langlöcher, Rechtecke und Ausklinkungen auf der richtigen Wand; "
                "Bezeichnung, Artikel und Werkstoff aus dem Schriftfeld. Mit STEP speichern wird daraus eine "
                "maßhaltige STEP-Datei ([[dxf_rohr]]).",
     "Rohrteil aus DXF-Zeichnung (Ansichten) in den Rohr-Editor"],
    ["0.9.107", "<b>STEP speichern</b> im Rohr- und Blech-Editor (Menüband <i>Ausgabe</i>): das Teil als STEP-Datei "
                "mit echtem Volumenkörper, wie im 3D-Modell. Rohr mit echtem Außenradius, Gehrung, 3D-Schnitt, "
                "Sattel, Bohrungen als Zylinder, Langlöcher und Rechtecke mit echten Bögen, Ausklinkungen, Nasen der "
                "Steckverbindung und Gravuren als Rille 0,1 mm tief mit 0,5 mm Abstand; ebene Bleche (auch aus dem "
                "DXF-Import) mit echten Bögen ([[step_export]]).",
     "STEP speichern: Rohr und ebenes Blech als Volumenkörper"],
    ["0.9.106", "<b>DXF-Import erkennt Ansichten</b>: Zeichnungen mit mehreren Ansichten ergeben keine Scheinteile "
               "mehr. Bemaßung auf Layer MASSE, verdeckte Kanten und Schraffur fallen weg (weitere Layer in der "
               "Einstellung). Die Isometrie ist nicht angehakt, die Seitenansicht eines Blechs liefert die Dicke, "
               "Teile unter 5 mm (Maßpfeile) und Konturen mit offenen Linien sind nicht angehakt, mit Grund. Eine "
               "<b>Rohrzeichnung</b> (Schnitt mit Wand und Ansicht) wird erkannt und mit Profil und Länge gemeldet, "
               "statt sie in Bleche zu zerlegen; der Rohr-Import folgt ([[dxf_import]]).",
     "DXF-Import: Ansichten, Isometrie, Maßpfeile und Rohrzeichnungen erkannt"],
    ["0.9.105", "<b>Nasen der Steckverbindung in der Abwicklung</b>: In der Abwicklung der Stange (Stangen-Detail und "
                "Werkstattpapiere) und in der Abwicklung des Rohr-Editors stehen die Nasen jetzt als Laschen über "
                "den Schnitt hinaus; vorher war das Ende gerade gezeichnet (Stangenbild).",
     "Nasen der Steckverbindung in der Abwicklung der Stange sichtbar."],
    ["0.9.104", "<b>Reiter Versand abschaltbar</b>: Einstellungen › Versand › <i>Reiter Versand und "
                "Palettenbegleitschein verwenden</i> = nein blendet den Reiter Versand und alle Wege dorthin aus "
                "(Menüeinträge <i>Palettenbegleitschein …</i>, Hinweis bei Beauftragt, Palettenscheine in den "
                "Werkstattpapieren, Suche Strg+K); wieder auf ja ist alles zurück, die Daten bleiben ([[versand]]).",
     "Reiter Versand per Einstellung ein- und ausschaltbar"],
    ["0.9.103", "<b>3D-Ansichten: Blick, Perspektive, Darstellung, exaktes Messen</b> – in allen 3D-Fenstern gleich "
               "(Teile-Editor, Positionen, STEP-Prüfdialog, Teilebaum, Schweißbaugruppe, Satz in 3D) mit Leiste und "
               "Ansichtswürfel. <i>Blick</i>: Isometrie, Vorn, Hinten, Oben, Unten, Ende A, Ende B, Auf Auswahl, um "
               "90° drehen (Strg + Pfeiltasten). <i>Perspektivisch</i> umschaltbar (Vorgabe orthogonal, je Benutzer "
               "gemerkt). Neue Darstellungen <i>Drahtgitter</i> und <i>Verdeckt gestrichelt</i>, Tangentenkanten an "
               "Rundungen. <b>Messen mit exakten Kernwerten</b>: fängt Kreismitte, Kantenmitte, Ecke und Fläche aus "
               "der echten Geometrie (Bohrung Ø 8 = 8,000), Abstand mit Δ längs/quer/hoch, Fläche–Fläche, "
               "Kante–Kante, Punkt–Fläche und Winkel in der kopierbaren Mess-Tafel. [[ansicht_3d_bedienung]]",
     "3D-Ansichten: sechs Seiten, Perspektive, Drahtgitter, verdeckte Kanten, Messen mit exakten Kernwerten."],
    ["0.9.102", "<b>Nasen der Steckverbindung im Rohr-Editor</b>: Die Schnittebene an einem Ende mit Nasen stand "
                "an der Spitze der Nasen und verdeckte sie, als wären sie abgeschnitten. Sie steht jetzt am Schnitt, "
                "die Nasen ragen sichtbar darüber hinaus. [[editor_griffe]]",
     "Nasen der Steckverbindung nicht mehr von der Schnittebene verdeckt."],
    ["0.9.101", "<b>Knickrahmen mit gerundeter Ecke</b>: Ist die Außenkante am Knick gerundet (Knick mit Radius statt "
               "scharfer Kante), hielt der STEP-Import die Gehrungen der Schenkel für eine Fase, und der Knickrahmen "
               "war „nicht verbindbar“. Die Eckenden kommen jetzt aus der Eckgeometrie ([[knickrahmen_koerper]]).",
     "Knickrahmen aus einem Körper auch mit gerundeter Außenkante am Knick verbindbar."],
    ["0.9.100", "<b>Knickrahmen im Editor der Schweißbaugruppe</b>: wie im Fenster Satz in 3D Rohre mit Gehrung "
                "markieren und <i>Knickrahmen erstellen …</i>. Die Nahtvorschläge an den Ecken fallen weg, der Stoß "
                "bleibt; mit OK wird der Rahmen eine Position der Baugruppe. [[knickverbindung]]",
     "Knickrahmen auch im Editor der Schweißbaugruppe erstellen."],
    ["0.9.99", "<b>Knickrahmen im Fenster Satz in 3D</b>: Rohre mit Gehrung markieren und <i>Knickrahmen erstellen "
               "…</i> – wie im STEP-Prüfdialog, auch wenn der Satz schon im Angebot steht. Mit OK wird der Rahmen "
               "eine Position (gestreckt, V-Ausschnitte, Zusatzarbeit Knicken, gefaltet im 3D); die Rohre fallen weg "
               "bzw. zählen je Satz weniger, gleiche Rahmen werden eine Position. [[satz_3d]]",
     "Knickrahmen auch im Fenster Satz in 3D erstellen."],
    ["0.9.98", "<b>Knickrahmen aus einem Körper sicherer erkannt</b>: Hatte ein Rahmen Bohrungen oder Ausschnitte nur "
               "in einer Wand (z. B. eine Lochreihe oben an einem Schenkel), lag die berechnete Rahmenebene minimal "
               "schief und der STEP-Import erkannte den Knickrahmen nicht. Die Ebene kommt jetzt genau von der "
               "Rahmenwand ([[knickrahmen_koerper]]).",
     "Knickrahmen aus einem Körper auch mit einseitigen Bohrungen erkannt."],
    ["0.9.97", "<b>Programmcode geschützt</b>: Der eigene Programmcode wird jetzt zu Maschinencode übersetzt "
               "ausgeliefert, in Programm und Online-Updates steckt kein lesbarer Quelltext mehr ([[updates]]). Neu "
               "sind die <b>Lizenzbedingungen</b>: Das Setup zeigt sie vor dem Installieren, im Programm stehen sie "
               "unter <i>Hilfe → Lizenzbedingungen …</i> ([[lizenz]]). Setup und ZIP gibt es zusätzlich im "
               "<b>Download-Bereich</b> des Update-Repositorys ([[start]]). Das erste Update danach ist größer, weil "
               "alle Programmdateien neu sind.",
     "Programmcode übersetzt, Lizenzbedingungen, Download-Bereich ([[updates]], [[lizenz]])."],
    ["0.9.96", "<b>Dunkelmodus verbessert</b>: Eingabezellen sind im Dunkelmodus blaugrau statt olivbraun, berechnete "
               "Zellen etwas dunkler, sodass beides gut zu unterscheiden ist. Das Feld „STEP-Dateien hierher ziehen“, "
               "die Skizzen und Zeichnungen in Rohr-, Blech-, Naht- und Profil-Editor und die 3D-Ansicht sind jetzt "
               "auch dunkel; Zeichnungen im PDF bleiben weiß. <b>Wie Windows</b> erkennt den Windows-Dunkelmodus "
               "zuverlässig über die Windows-Einstellung, und Hell bleibt hell, auch wenn Windows dunkel ist (vorher "
               "mischten sich weiße Karten mit dunklen Fenstern). Farbschema, Schriftgröße und Dichte wirken sofort, "
               "ohne Neustart. Spaltenköpfe lassen Platz für den Sortierpfeil und werden nicht mehr abgeschnitten "
               "(z. B. „Programmierzei…“) ([[einstellungen]]).",
     "Dunkelmodus: blaugraue Eingabezellen, dunkle Skizzen und 3D, Wie Windows zuverlässig, Wechsel sofort"],
    ["0.9.95", "<b>Satz in 3D</b>: Ein Satz aus Rohrlaserteilen, der keine Schweißbaugruppe ist (z. B. ein Rahmen "
               "als Stecksystem), steht im neuen Fenster <i>Satz in 3D …</i> (Rechtsklick auf eine Position) in der "
               "Einbaulage der STEP-Datei. Dort "
               "legen Sie Steckverbindungen an wie in der Schweißbaugruppe: zwei Rohre markieren (auch per Klick im "
               "3D) oder <i>Alle Stöße stecken</i>; Schlitze und Nasen stehen sofort im Modell. <b>Längsnaht per "
               "Klick</b>: <i>Längsnaht wählen</i> und die Fläche eines Rohrs anklicken – auch im 3D der "
               "Schweißbaugruppe. [[satz_3d]]",
     "Satz in 3D: Steckverbindungen für Sätze ohne Schweißbaugruppe, Längsnaht per Klick auf die Fläche."],
    ["0.9.94", "<b>3D der Schweißbaugruppe wie im Rohr-Editor</b>: Leiste mit Blick, Ansichtswürfel, Darstellung "
               "(auch Durchsichtig), <i>Nur Gewähltes</i>, <i>Nähte</i> ein/aus, Messen und Winkel. Die Rohre stehen "
               "so im 3D, wie sie gerechnet werden: aus den Eingaben, mit den Schlitzen und Nasen der "
               "Steckverbindungen. Schweißnähte als Raupe (Kehlnaht als Dreieck mit dem a-Maß, Stumpfnaht flach); "
               "fehlt der Nahtverlauf, kommt er aus dem Stoß der Rohre. Auch im Teile-Editor sind die Nasen jetzt "
               "modelliert. [[baugruppe_baum]]",
     "3D der Schweißbaugruppe wie im Rohr-Editor: Nasen und Schlitze im Modell, Nähte als Raupe."],
    ["0.9.93", "<b>3D-Editor: Gegenrohr, Lochfeld, Fase, Schrift</b>: Ein Rohrende lässt sich auf ein "
               "<b>Gegenrohr</b> setzen – rund oder rechteckig, schräg, mit Versatz, auf Rund-, Quadrat- und "
               "Rechteckrohr; das Programm rechnet die echte Schnittkurve, im 3D steht das Gegenrohr pink. Neu als "
               "Konturen: <b>Durchbruch</b> (Loch für ein Rohr, das durch die Wand geht, auch schräg und beidseitig) und "
               "<b>Lochfeld</b> (Raster aus Bohrungen oder Langlöchern in einer Zeile, Reihen quer, versetzt). Rechteck "
               "und Ausklinkung bekommen gefaste Ecken (Rechtsklick → Ecken). Text-Gravuren erscheinen im 3D als echte "
               "Schrift. Die Ausklinkung auf Rundrohr ist jetzt richtig herum gezeichnet "
               "([[schneidweg_rechner]], [[teile_editor]]).",
     "3D-Editor: Gegenrohr (schräg, Versatz, eckig), Durchbruch, Lochfeld, Fase, Schrift im 3D."],
    ["0.9.92", "<b>Lizenz-Werkzeug des Herstellers</b>: zeigt je Lizenz den Status (läuft ab, abgelaufen, gesperrt), "
               "erinnert 30 Tage vor Ablauf, verlängert eine Lizenz mit einem Klick, hat eine Kundenübersicht und lädt "
               "die Sperrliste direkt zum Update-Server hoch. Am Programm selbst ändert sich nichts.",
     "Lizenz-Werkzeug: Erinnerung, Verlängern, Kundenübersicht, Sperrliste hochladen."],
    ["0.9.91", "<b>Sicherer Release-Ablauf</b>: Vor jeder Veröffentlichung prüft der Build, dass im Paket nur "
               "Programmdateien liegen (keine Daten, Angebote, Lizenzen, Schlüssel, Tests oder Quelltext) und "
               "schreibt eine Release-Zusammenfassung mit allen Prüfsummen. Neu ist ein <b>Vorabkanal</b> für "
               "Test-PCs ([[updates]]).",
     "Release-Prüfung und Vorabkanal für Test-PCs ([[updates]])."],
    ["0.9.90", "<b>DXF-Import für Bleche</b>: im Blech-Editor <i>DXF importieren</i>, im Angebot <i>Neue Position → "
               "Bleche aus DXF</i> oder DXF-Dateien aufs Angebot ziehen. Die Kontur kommt genau wie gezeichnet "
               "(Bögen bleiben Bögen), Bohrung/Langloch/Rechteck nur bei exakter Form. Rahmen und Schriftfeld fallen "
               "weg, mehrere Bleche einer Zeichnung werden einzelne Positionen, Maßstab aus Bemaßung oder Schriftfeld. "
               "Werkstoff und Dicke werden aus Dateiname und Texten vorgeschlagen; Biegelinien machen ein Kantteil "
               "([[dxf_import]]). <b>STEP-Import</b>: ein Rechteckrohr mit Gehrungen an beiden Enden wurde manchmal als "
               "gekantetes Blech erkannt (und die anstoßenden Rohre bekamen es als Anbauteil); geschlossene Rohre "
               "bleiben jetzt Rohr. <b>3D</b>: Kann die Maschine des Angebots 3D, ist die 3D-Schnittbearbeitung bei Teilen "
               "mit Gehrung oder schräger Bohrung von selbst an (im Rohr-Editor und im STEP-Prüfdialog, je Teil "
               "abwählbar); senkrechte Schnitte bleiben 2D. Fehler „NoneType … __round__“ beim Knickrahmen mit "
               "schräger Innenwand in 3D behoben. <b>Schweißnaht im 3D</b>: eine feste Nahtlage zeigt der Rohr-Editor "
               "(und die 3D-Ansicht der Position) als rote Linie über die ganze Länge. <b>Schnittflächen 2D/3D</b>: in 2D "
               "steht der Strahl überall senkrecht zum Mantel (Innenkante unter der Außenkante, so auch im 3D "
               "gezeichnet); in 3D schwenkt der Kopf je Stelle nur so weit wie nötig, über 45° (Grenze der Maschine) "
               "steht er auf 45° – diese Stücke sind gelb, die Position bekommt eine WARNUNG mit Ende und Länge, die "
               "Schneidzeit rechnet je Stück mit seinem Winkel.",
     "DXF-Import: genaue Kontur, Rahmen weg, mehrere Bleche, Werkstoff/Dicke vorgeschlagen ([[dxf_import]])."],
    ["0.9.89", "<b>Palettenbegleitschein und Versand im Programm</b> (ersetzt das Palettenschein-Tool): neuer Reiter "
               "<b>Versand</b> mit allen beauftragten Aufträgen, Filtern (überfällig, heute, diese Woche, "
               "verladebereit, versendet, archiviert), Sammeldruck, Verladeliste und Status. Je Auftrag rechnet das "
               "Programm die <b>Anzahl der Paletten</b> lagenweise aus Teilmaßen, Höhe (1,2 m) und Gewicht (1,5 t): "
               "jede Position zuerst einzeln, angefangene Paletten zusammen, wenn Platz ist; die Packliste zeigt den "
               "Aufbau je Palette. Je Palette ein Schein A4 quer mit <i>Inhalt dieser Palette</i>, Arbeitsschritte "
               "aus dem Angebot vorgeschlagen, PDF im Angebotsordner und hinten an den Werkstattpapieren. Der "
               "Packvorschlag der Fracht rechnet genauso. Arbeitstage und Liefertermin-Vorschlag ohne Feiertage des "
               "Bundeslands ([[versand]], [[paletten_rechnung]]).",
     "Reiter Versand mit Palettenbegleitschein und genauer Palettenanzahl"],
    ["0.9.88", "Fehler behoben: Die Werkstatt-PDF mit Stangenbild brach bei der Strichpunkt-Linie ab.",
     "Werkstatt-PDF mit Stangenbild wieder fehlerfrei."],
    ["0.9.87", "<b>Updates nur noch signiert</b>: Das Programm spielt nur noch Updates ein, deren Dateiliste mit dem "
               "Schlüssel des Herstellers digital signiert ist. Eine veränderte oder fremde Dateiliste lehnt es ab "
               "und bleibt auf der bisherigen Version ([[updates]]).",
     "Updates nur noch mit gültiger Signatur ([[updates]])."],
    ["0.9.86", "<b>Kontur-Vorlagen im Teile-Editor</b>: markierte Konturen (z. B. ein Bohrbild mit seinen Abständen) "
               "unter einem Namen speichern, wahlweise nur für den Kunden, und in andere Rohre oder Bleche einsetzen; "
               "das Menü zeigt jede Vorlage mit Bild. <i>Aus Position</i> zeigt je Position ein Vorschaubild. In der "
               "<b>3D-Ansicht der Positionen</b> öffnet ein Doppelklick auf das Teil (oder <i>Im Editor öffnen</i>) "
               "die Position im Editor. <b>Fix</b>: In der Darstellung <i>Mit Kanten</i> liefen bei Rohren mit Ausschnitt "
               "(z. B. Knickrahmen) viele Längslinien über das ganze Rohr; die Wand hat jetzt keine offenen Stöße mehr "
               "([[teile_editor]], [[step_3d_ansicht]]).",
     "Kontur-Vorlagen mit Bild, je Kunde; 3D-Ansicht der Positionen öffnet den Editor ([[teile_editor]])."],
    ["0.9.85", "<b>Blech zeichnen im Teile-Editor</b>: Außenkontur mit Klicks in der Abwicklung zeichnen, Eckpunkte am "
               "Griff ziehen, Rechtsklick rundet oder fast eine Ecke; Innenkonturen, Biegelinien und Außenkanten mit "
               "der Maus ziehen (Biegelinie ändert die Schenkel). Langloch, Rechteck und Polygon haben einen "
               "<i>Drehwinkel</i> ([[blech_editor]]).",
     "Blech: Außenkontur zeichnen, Ecken runden/fasen, Konturen und Biegelinien ziehen, Drehwinkel ([[blech_editor]])."],
    ["0.9.84", "<b>Messen und Querschnitt im Teile-Editor</b>: Messen fängt auch Konturmitten, <i>Winkel</i> misst "
               "aus drei Punkten, fertige Maße bleiben im 3D stehen bis <i>Maße löschen</i>. <i>Querschnitt</i> "
               "zeigt das Rohr an einer Stelle x quer geschnitten mit allen Konturen, die dort durch die Wand gehen; "
               "die Stelle ist im 3D markiert. <b>Knickrahmen</b>: der Freistich an der Spitze des V-Ausschnitts "
               "nimmt jetzt im 3D Material weg (vorher blieb der Teil des Kreises innerhalb des V stehen) "
               "([[teile_editor]], [[knickrahmen]]).",
     "Messen: Konturmitten, Winkel, Maße bleiben; Querschnitt an Stelle x ([[teile_editor]])."],
    ["0.9.83", "<b>Stangenbild wie in Lantek</b>: Umschalter <i>Stangenmuster</i> / <i>Übersicht</i> / <i>Detail</i> im "
               "Reiter Stangenbild und im Abmessungs-Fenster. Die Übersicht zeigt jede Stange als dünne Zeile, nach "
               "Abmessung gruppiert; ein Klick öffnet das Detail mit Kennzahlen, den Teilen als Kacheln und der "
               "<b>Abwicklung der ganzen Stange</b> (alle Konturen an ihrem Platz, Naht SN). Die Abwicklung steht "
               "auch in den Werkstattpapieren unter jedem Stangenmuster. Im Reiter Schnittplan links ein "
               "<b>Teilebaum</b> mit Benötigt/Eingeplant/Offen, Status-Punkt und 3D-Vorschau ([[optimieren]]).",
     "Stangen-Übersicht, Stangen-Detail mit Abwicklung, Teilebaum mit 3D im Schnittplan ([[optimieren]])."],
    ["0.9.82", "<b>Schneller bei großen Angeboten</b>: <b>Optimieren</b> rechnet ab etwa 1.500 Teilen die "
     "Profilgruppen auf mehreren Prozessorkernen gleichzeitig (500 Positionen: 10 s statt 28 s, mit Vergleich der "
     "Lieferlängen 17 s statt 45 s), der Schnittplan ist derselbe. Die <b>Suche in der Angebotsliste</b> filtert, "
     "sobald man kurz mit dem Tippen aufhört, statt bei jeder Taste (1.000 Angebote: 0,3 s statt 4,6 s). Tabellen "
     "messen die Spaltenbreite an den sichtbaren und höchstens 100 Zeilen; ein sehr langer Eintrag weiter unten "
     "kann gekürzt sein und steht ganz im Tooltip ([[optimieren]]).",
     "Optimieren großer Angebote auf mehreren Kernen, schnellere Suche in der Angebotsliste ([[optimieren]])."],
    ["0.9.81", "<b>Eigenschaften je Kontur wie in AlmaCAM</b> (Teile-Editor, Rohr): Bezug der Lage (Mitte oder "
               "Kante, ab Ende A oder B; ab B bleibt der Abstand bei neuer Teilelänge), Drehwinkel der Kontur, Wände "
               "(beide durchgehend, alle vier Seiten, am Umfang verteilt – jede Kopie zählt im Schneidweg und ist in "
               "Skizze und 3D zu sehen) und beim Rundrohr die Schnittrichtung parallel zur Konturachse (3D) "
               "([[teile_editor]]).",
     "Kontur: Bezug der Lage, Drehwinkel, beide Wände/am Umfang, Schnitt parallel ([[teile_editor]])."],
    ["0.9.80", "<b>Update abgesichert</b>: Das Programm prüft die Dateiliste eines Updates, bevor es sie benutzt "
               "(nur https von der offiziellen Adresse, keine Pfade außerhalb des Programmordners, Prüfsummen, "
               "Größengrenzen, freier Speicherplatz) und schützt vor manipulierten Paketen. Bricht ein Update hart "
               "ab, stellt der nächste Start die bisherige Version wieder her. Die Dateiliste wird digital "
               "signiert; die Pflicht zur Signatur folgt mit dem nächsten Update ([[updates]]).",
     "Update geprüft und signiert, Wiederherstellung nach abgebrochenem Update ([[updates]])."],
    ["0.9.79", "<b>Kalkulation je Teil einzeln</b>: Reiter Kalkulation und Kalkulations-PDF zeigen je Teil jede "
               "Kostenart in einer eigenen Spalte statt zusammengefasst (Laser schneiden und Gewinde, Rüsten "
               "Maschine, Rüsten je Abmessung und Stangenwechsel, die drei Zuschläge, Programmierung, Pauschale je "
               "Abmessung, Angebotsaufschlag, Zukaufteile, Gewinn und Fracht); die Spalten einer Zeile ergeben den "
               "Preis je Teil.",
     "Kalkulation je Teil: jede Kostenart in eigener Spalte."],
    ["0.9.78", "<b>3D-Ansicht schöner</b>: Licht wie auf blankem Metall mit Glanzlicht und Fülllicht, "
               "Hintergrund mit Verlauf; Rundungen bleiben glatt, Kanten scharf. Ohne Grafikkarte (Software, "
               "Remote-Desktop) gilt dasselbe Licht ([[step_3d_ansicht]]).",
     "3D-Ansicht im Metall-Look mit Glanz- und Fülllicht ([[step_3d_ansicht]])."],
    ["0.9.77", "<b>Zeichnung des Blechteils als PDF</b>: Im Blech-Editor (unten und im Menüband unter <i>Ausgabe</i>) "
               "schreibt <i>Zeichnung als PDF …</i> eine maßstäbliche Zeichnung: Abwicklung bzw. Zuschnitt mit "
               "Außenmaßen und Biegelinien, beim Kantteil die Seitenansicht, dazu die Biegungen (Lage, Winkel, "
               "Richtung, Radius, Ausgleich) und die Innenkonturen mit Lage ([[blech_zeichnung]]).",
     "Zeichnung des Blechteils als PDF ([[blech_zeichnung]])"],
    ["0.9.76", "<b>Vorkalkulation automatisch</b> je Schweißbaugruppe: Häkchen im Editor, vorbelegt aus der "
               "Einstellung. Bei ja übernimmt die Baugruppe alle Nahtvorschläge aus dem STEP (a-Maß nach Regel) und "
               "schlägt Schweißen, Heften, Verputzen, Rüsten, Positionieren und Wenden bei jeder Änderung neu vor; "
               "Werte von Hand und bestätigte bleiben ([[vorkalkulation_baugruppe]]).",
     "Vorkalkulation automatisch je Schweißbaugruppe, Vorgabe aus der Einstellung ([[vorkalkulation_baugruppe]])."],
    ["0.9.75", "<b>CSV-Export als einzelne Dateien</b>: <i>Ausgaben → CSV-Export</i> fragt nach dem Ordner (Start: "
               "zuletzt gewählter Ordner) und speichert <i>&lt;Nr&gt; Angebotskopf.csv</i> und <i>&lt;Nr&gt; "
               "Angebotspositionen.csv</i> einzeln statt als ZIP. In der Schrittanzeige wird <b>④ Verschickt</b> "
               "erst grün, wenn auch der CSV-Export gemacht ist ([[csv_export]]).",
     "CSV-Export einzeln in wählbaren Ordner; „Verschickt“ erst nach CSV-Export grün."],
    ["0.9.74", "<b>Steckverbindung anlegen</b>: Im Editor der Schweißbaugruppe gibt es den Reiter "
               "<i>Steckverbindungen</i>. <b>Steckverbindung hinzufügen</b> verbindet die zwei markierten Rohre "
               "(Aufnahme und Stecker), mit Lage x, Seite, Nasen, Nasenbreite, Spiel, Überstand, Wänden und Winkel; die "
               "Spalte <i>Schlitz und Nasen</i> zeigt das Ergebnis oder was fehlt. Beim Speichern bekommt die Aufnahme "
               "die Schlitze, der Stecker die Nasen; Schneidweg, Einstiche und Länge werden neu gerechnet. Entfernen "
               "nimmt beides wieder heraus. Im Teile-Editor bleiben Schlitze und Nasen beim Übernehmen erhalten. <b>Alle Stöße "
               "stecken</b> legt bei Baugruppen aus dem STEP-Import alle Verbindungen auf einmal an: Der Import merkt "
               "sich jedes Rohrende auf einem anderen Rohr mit Lage, Seite und Winkel (STEP-JSON 1.18); bei gleichen "
               "Teilen kommen Schlitze und Nasen nur einmal ([[steckverbindung_anlegen]]).",
     "Steckverbindungen im Editor der Schweißbaugruppe anlegen, „Alle Stöße stecken“ aus STEP "
     "([[steckverbindung_anlegen]])"],
    ["0.9.73", "<b>Beauftragt mit Auftragsnummer und Liefertermin</b>: <i>Vorgang ▾ → Beauftragt</i> fragt die "
               "Auftragsnummer des Kunden und den Liefertermin ab (Vorschlag aus der Lieferzeit); beides steht in "
               "der Angebotsliste und lässt sich suchen. <b>Eingabe wie in Excel</b> in der Positionsliste: "
               "Eingabe springt weiter (nach unten oder rechts, Einstellung), ↓ in der letzten Zeile legt eine "
               "Position an, <b>Strg+D</b> übernimmt den Wert von oben, im Profil-Feld findet „40x3“ das Profil "
               "„QR 40x40x3“ ([[excel_eingabe]]).",
     "Beauftragt mit Auftragsnummer und Termin; Positionsliste: Eingabe, ↓, Strg+D wie in Excel."],
    ["0.9.72", "<b>Knickrahmen: Knick verschieben</b> im Teile-Editor (Pfeile ziehen) oder in der Tabelle gab den "
               "FEHLER „V-Ausschnitte wurden von Hand geändert“. Jetzt folgen die Schenkel dem Knick, die gestreckte "
               "Länge bleibt ([[knickrahmen]]).",
     "Knickrahmen: Knick verschieben führt die Schenkel mit ([[knickrahmen]])."],
    ["0.9.71", "<b>Steckverbindung (Rechenkern)</b>: Zwei Rohre einer Schweißbaugruppe können mit Nasen und Schlitzen "
               "ineinanderstecken. Die Aufnahme bekommt je Nase einen Schlitz (Rechteck, Spiel je Seite), das Ende des "
               "Steckers die Nasen (je Nase zwei Flanken, Teil um die Nasenlänge länger). Auch Rundrohr (Bogen-Nase, "
               "Sattel) und schräge Stöße ab 30°. Neue Einstellungen unter Steckverbindung, Prüfregel <i>Nase zu "
               "schmal</i> und FEHLER <i>Steckverbindung ohne Gegenstück</i> in der Baugruppe "
               "([[steckverbindung]]). Anlegen im Dialog folgt im nächsten Schritt.",
     "Steckverbindung: Schlitze und Nasen rechnen ([[steckverbindung]])."],
    ["0.9.70", "<b>Teile-Editor: echte Ausschnitte im 3D</b>: Bei Rund-, Quadrat- und Rechteckrohr sind Bohrungen, "
               "Langlöcher, Rechtecke, Ausklinkungen, Schlitze, Polygone, V-Ausschnitte und Sonderkonturen ausgeschnitten, "
               "mit roter Lochwand durch die Wandstärke; Ausschnitte am Ende fehlen auch in der Stirnfläche. Gravur und "
               "Flowdrill bleiben Linien. <b>Klick auf eine Fläche</b> im 3D wählt: Lochwand = Kontur, Stirnfläche = "
               "Ende, Rohrwand = <b>Profil und Teil</b> mit Profil, Abmessung, Wandstärke, Werkstoff und Teilelänge "
               "([[teile_editor]]). <b>Rundungen glatt</b>: Rundrohr, Eckradien und Lochwände sehen in der 3D-Ansicht "
               "(OpenGL) rund aus statt gestreift; Kanten bleiben scharf.",
     "Teile-Editor: Konturen im 3D echt ausgeschnitten, Flächen anklickbar, Profil-Einstellungen, glatte Rundungen ([[teile_editor]])."],
    ["0.9.69", "<b>Artikelnummer gravieren</b> als Hilfe beim Schweißen: im Editor der Schweißbaugruppe Haken "
               "<i>Artikelnr. gravieren</i> und Schrifthöhe je Teil, <i>Alle gravieren</i>; Einstellung ja/nein "
               "gibt den Haken vor (auch beim STEP-Import), Schrifthöhe 10 mm. Rohre: die Gravur zählt in die "
               "Laserzeit. Bleche: Zeile <i>Text-Gravur</i> im Blech-Editor, Lage automatisch in der größten freien "
               "Fläche (mindestens 0,5 mm Abstand), verschiebbar, mit Feld <i>Vorschub Gravur</i> in den "
               "Blechlaser-Richtwerten ([[positionsgravur]]).",
     "Artikelnummer auf Rohre und Bleche der Schweißbaugruppe gravieren ([[positionsgravur]])."],
    ["0.9.68", "<b>3D der Baugruppe</b>: Steckt ein Teil öfter in der Baugruppe, als die STEP-Datei Körper dafür hat "
               "(Menge von Hand erhöht oder Unterbaugruppe aus eigener Datei), nennt die Zeile unter der Ansicht "
               "jetzt die Teile mit „1 von 4 Stück“ ([[baugruppe_baum]]).",
     "3D der Baugruppe: Hinweis, wenn nicht alle Stück eines Teils im 3D stehen ([[baugruppe_baum]])."],
    ["0.9.67", "<b>Neue Fassung offline</b>: Fassungen eines Angebots mit vorläufiger Nummer (V-PB-1-2) bekommen "
     "beim Abgleich bzw. vor dem Angebots-PDF dieselbe endgültige Nummer wie das erste Angebot, mit ihrem Zusatz "
     "(2026-00042-2); <i>Ersetzt durch …</i> und die Grundnummer werden mitgeändert ([[mehrere_arbeitsplaetze]]).",
     "Fassungen vorläufiger Nummern bekommen die endgültige Nummer mit Zusatz ([[mehrere_arbeitsplaetze]])."],
    ["0.9.66", "<b>Teile-Editor: am 3D-Modell bearbeiten</b> wie im CAM-Programm. Die gewählte Kontur hat Pfeile "
               "zum Ziehen (längs und quer um den Umfang, auch auf die Nachbarfläche), das Maß steht dabei am "
               "Mauszeiger; <b>Fangen</b> auf Raster (5 mm, Rundrohr 15°), Teilmitte und Flächenmitte, Alt = frei. "
               "<b>Maße am Modell</b> (ab A, bis B, zur Nachbarkontur) mit Doppelklick ändern, Rechnungen wie L/2 gehen. "
               "<b>Schnittebenen</b> an den Enden mit Griff für den Gehrungswinkel. <b>Pfeiltasten</b> verschieben um "
               "den Rasterschritt (Umschalt ×10). <b>Rechtsklick</b>: Duplizieren, Spiegeln, Gegenseite, Auf "
               "STEP-Wert, Entfernen, Messen von hier. <b>Darstellung</b> Schattiert, Mit Kanten, Durchsichtig und "
               "<i>nur Gewähltes</i>; Gewähltes ist grün. Der Editor öffnet immer maximiert ([[editor_griffe]]).",
     "Teile-Editor: Konturen und Gehrung direkt am 3D-Modell ziehen, Maße am Modell, Rechtsklick-Menü, "
     "Darstellungsarten ([[editor_griffe]])."],
    ["0.9.64", "<b>Werkstoffliste für den Rohrlaser</b>: 17 neue Werkstoffe (u. a. EN 10210 warmgefertigt, "
               "DX51D+Z275 sendzimirverzinkt, P235TR1, P235GH nahtlos, S420MH/S460MH, S355J2WH wetterfest, 1.4541, "
               "1.4016, 1.4003, 1.4462 Duplex, EN AW-6061/6005A) und die Kategorie <b>Buntmetall</b> (CuZn37, "
               "Cu-DHP) mit Faser-Richtwerten. Neue Felder je Werkstoff: <b>Rohrart</b> (nahtlos/stranggepresst = "
               "keine Nahtvorgabe, kein Stangenwechsel SN), <b>Schneidgas</b> (nur N₂/nur O₂), <b>Vorschub-Faktor</b> "
               "auf die Schneiddaten der Kategorie, <b>Laser</b> (nur Faser warnt auf T03) und <b>Laser-Hinweis</b> "
               "(Tooltip, Angebots-Check, Kalkulation, Werkstattpapiere). Bestehende Dateien bekommen die neuen "
               "Werkstoffe einmalig dazu, eigene bleiben unverändert ([[werkstoffe]]).",
     "Werkstoffliste für den Rohrlaser: 17 neue Werkstoffe, Buntmetall, Schneidgas, Vorschub-Faktor, Rohrart "
     "([[werkstoffe]])."],
    ["0.9.63", "<b>Teile-Editor: Gruppe Knicke</b>: Bei einem Knickrahmen zeigt der Merkmalsbaum des Schneidweg-Rechners "
               "die Knicke (Knickwinkel, Lage, Stegwand) und den Rahmen mit seiner Herkunft (STEP oder manuell). Ein "
               "Klick zeigt den V-Ausschnitt in Tabelle, Skizze und 3D ([[knickrahmen]]).",
     "Teile-Editor: Gruppe Knicke für Knickrahmen ([[knickrahmen]])."],
    ["0.9.62", "<b>Außenradius bei Quadrat- und Rechteckrohr</b>: neues Feld in den Profilen (leer = Vorgabe nach "
               "EN 10219: 2 × Wand bis 6 mm, 2,5 × bis 10 mm, darüber 3 ×; 0 = scharfkantig). Er kürzt die "
               "Schnittlänge der Enden (QR 40 × 40 × 3 gerade 149,7 statt 160 mm, schräg mit elliptischen Ecken) und "
               "die Außenfläche; Skizze und 3D-Modell zeigen runde Ecken. Im Schneidweg-Rechner (Eigenschaften des "
               "Teils) lässt er sich für das Angebot ändern; er gilt dann für alle Positionen mit gleichem Profil und "
               "Werkstoff ([[profile]], [[teile_editor]]). Bei Werkstoff <b>Aluminium</b> ist die Vorgabe 0 "
               "(scharfkantig), solange Stammdaten oder Angebot nichts anderes festlegen.",
     "Außenradius für Quadrat- und Rechteckrohr, im Angebot je Profil und Werkstoff ([[profile]])."],
    ["0.9.61", "<b>Eigener Ordner je Angebot</b>: Alles, was das Programm zu einem Angebot speichert (Angebot, "
               "Kalkulation, Werkstattpapiere, Nachkalkulation, Zeichnungen, CSV-Export, Materialanfrage, STEP-Messung), "
               "kommt in den Ordner <i>Nummer Kunde</i> in der Ablage; Fassungen als Unterordner <i>Fassung 2</i>. Neuer "
               "Knopf <b>Ordner öffnen</b> in der Übersicht und im Menü Ausgaben. Auf Wunsch kopiert der STEP-Import die "
               "STEP-Dateien in den Unterordner <i>STEP</i> (Haken im Prüfdialog, Vorgabe in den Einstellungen). Lose "
               "Dateien in der Ablage werden einmalig in den Ordner ihres Angebots verschoben ([[angebotsordner]]).",
     "Eigener Ordner je Angebot, Knopf Ordner öffnen, STEP-Dateien optional mitkopieren ([[angebotsordner]])."],
    ["0.9.60", "<b>Knickrahmen aus einem Körper</b>: Ist ein geknickter Rahmen aus Quadrat- oder Rechteckrohr in "
               "der STEP-Datei ein einziger Körper, erkennt ihn der Import (auch gestreckt gezeichnet mit "
               "V-Ausschnitten). Er teilt ihn an den Ecken, misst jeden Schenkel und zeigt eine Zeile <i>Knickrahmen (n Knicke) aus einem Körper</i>. Übernommen wird sie wie "
               "eine Knickverbindung: gestrecktes Rohr, V-Ausschnitte, Bohrungen an ihrer Stelle, Zusatzarbeit Knicken. "
               "Rechtsklick → <i>Knickrahmen bearbeiten …</i> ([[knickrahmen_koerper]]).",
     "Knickrahmen aus einem STEP-Körper wird erkannt ([[knickrahmen_koerper]])."],
    ["0.9.58", "<b>Teile-Editor neu aufgebaut</b> (Schneidweg-Rechner und Blech-Editor) wie ein CAM-Programm: "
     "oben ein <b>Menüband</b> (Konstruktion, Ansicht, Ausgabe), in der Mitte das <b>3D-Modell</b> mit "
     "Ansichtswürfel und die Skizze, rechts die <b>Eigenschaften</b> des gewählten Merkmals mit Maßbild, unten "
     "Kennzahlen und der Zähler der Prüfmeldungen. Das Rohr hat jetzt auch ohne STEP-Datei ein 3D-Modell, das jede "
     "Eingabe sofort zeigt. Maßfelder rechnen (z. B. 1200/2+15, 3x25, L-40); Duplizieren mit Strg+D, Entfernen mit "
     "Entf. Die Tabelle bleibt über Ansicht → Tabelle erreichbar ([[teile_editor]]).",
     "Teile-Editor mit Menüband, 3D-Modell, Eigenschaften und Rechenfeldern ([[teile_editor]])."],
    ["0.9.57", "<b>Naht im 3D zeichnen</b>: Im Baugruppen-Editor (Reiter <i>Strukturbaum und 3D</i>) lässt sich eine "
               "Schweißnaht direkt am Modell zeichnen: <i>Naht zeichnen</i>, Punkte entlang der Naht anklicken, "
               "<i>Als Nahtgruppe übernehmen</i>. Länge, beteiligte Teile, Unterbaugruppe und Wanddicke ermittelt das "
               "Programm ([[baugruppe_baum]]).",
     "Schweißnaht im 3D der Baugruppe von Hand zeichnen ([[baugruppe_baum]])."],
    ["0.9.56", "<b>Schweißnähte in 3D</b>: Im Baugruppen-Editor zeigt der Reiter <i>Strukturbaum und 3D</i> die "
               "Schweißnähte als Linien am Modell: Nahtgruppen schwarz, offene Nahtvorschläge magenta, die gewählte "
               "Nahtgruppe rot. Den Nahtverlauf liefert der STEP-Import ab dieser Version; ältere Importe neu "
               "einlesen ([[baugruppe_baum]]).",
     "Schweißnähte in der 3D-Ansicht der Baugruppe ([[baugruppe_baum]])."],
    ["0.9.55", "<b>Knickverbindung aus Einzelrohren</b>: Ist ein Rahmen in der STEP-Datei aus einzelnen Rohren mit "
               "Gehrung gezeichnet, schlägt der Prüfdialog einen Knickrahmen vor (auch: Rohre markieren, Rechtsklick). "
               "Daraus wird eine Position mit gestrecktem Rohr, V-Ausschnitten, den Bohrungen aller Rohre an ihrer "
               "Stelle und der Zusatzarbeit Knicken; die Nahtkandidaten an den Knicken fallen weg. Neu im Fenster "
               "Knickrahmen: <b>Innenwand schräg (3D)</b>, Vorgabe aus ([[knickverbindung]], [[knickrahmen]]).",
     "Knickverbindung aus STEP-Einzelrohren, Innenwand schräg (3D) wählbar ([[knickverbindung]])."],
    ["0.9.53", "<b>Online-Update zuverlässiger</b>: Nach <i>Jetzt aktualisieren</i> lädt das Programm die neuen "
               "Dateien, schließt dann alles (Fenster, STEP-Messung, Abgleich, Sicherung, Datendatei) und tauscht "
               "erst danach aus. Ist eine Datei noch geöffnet, wartet es bis zu 30 s und nennt dann Datei und Grund "
               "mit <i>Wiederholen</i> oder <i>Abbrechen</i>; bei Abbruch oder Fehler bleibt die alte Version. Ist nur die "
               "Anleitung gesperrt, wird sie beim nächsten Start getauscht. Die "
               "Bedienungsanleitung öffnet sich aus einer Kopie im Datenordner und blockiert das Update nicht mehr "
               "([[updates]]).",
     "Update: erst alles schließen, dann austauschen; gesperrte Dateien abwarten, Wiederholen/Abbrechen "
     "([[updates]])."],
    ["0.9.52", "<b>Strukturbaum und 3D</b> im Editor der Schweißbaugruppe: Baum aus Baugruppe, Unterbaugruppen, "
     "Einzelteilen und Nahtgruppen, rechts die ganze Baugruppe in 3D in Einbaulage. Klick auf eine Unterbaugruppe, "
     "ein Teil oder eine Nahtgruppe hebt die Teile hervor; ein Teil auf eine Unterbaugruppe ziehen ordnet es neu zu. "
     "Der STEP-Import merkt sich dafür die Lage aller gleichen Körper ([[baugruppe_baum]]).",
     "Strukturbaum mit 3D im Baugruppen-Editor, Teile per Ziehen zuordnen ([[baugruppe_baum]])."],
    ["0.9.51", "<b>STEP per Drag &amp; Drop</b>: Der Windows-Explorer bleibt beim Ziehen von STEP-Dateien ins "
               "Programm nicht mehr hängen, bis die Positionen im Angebot stehen; er ist gleich nach dem Loslassen "
               "wieder frei. Das Programm kommt nach vorne und zeigt die Messung sofort. Ein weiterer Drop während "
               "eines laufenden Imports wird mit Hinweis abgelehnt. Große Ordner stocken beim Darüberziehen nicht "
               "mehr ([[step]]).",
     "STEP per Drag & Drop: Explorer bleibt frei, Programm kommt nach vorne ([[step]])."],
    ["0.9.50", "<b>Vorkalkulation der Schweißbaugruppe</b>: <b>Vorkalkulation rechnen</b> im Baugruppen-Editor "
     "schlägt Heftpunkte und Nacharbeit je Nahtgruppe, die Positionierhilfe je Einzelteil (Steckverbindung, "
     "Vorrichtung, Gravur, frei) und die Arbeitsgänge Rüsten Schweißplatz, Teile positionieren, Wenden / Umspannen "
     "und Verputzen vor. Gelb = Vorschlag mit Rechnung im Tooltip, <b>Vorschläge bestätigen</b> übernimmt sie, Werte "
     "von Hand bleiben. Die Regeln stehen unter Einstellungen → Schweiß-Vorkalkulation (neu leer, Richtwerte per "
     "Knopf); wahlweise rechnet das Programm die Vorschläge gleich beim STEP-Import "
     "([[vorkalkulation_baugruppe]]).",
     "Vorkalkulation der Schweißbaugruppe: Rüsten, Positionieren, Heften, Verputzen als Vorschläge "
     "([[vorkalkulation_baugruppe]])."],
    ["0.9.49", "<b>Knickrahmen</b> im Schneidweg-Rechner: Rahmen aus einem Quadrat- oder Rechteckrohr, an jeder Ecke "
               "ein V-Ausschnitt, nur die Stegwand bleibt stehen. <b>Knickrahmen …</b> nimmt die Schenkel (z. B. "
               "500; 300; 500; 300), Knickwinkel und Stegwand und setzt die V-Ausschnitte, die Gehrung am Stoß und die "
               "<b>gestreckte Länge</b> (Außenmaße − Ausgleich nach DIN 6935 je Knick + Knickzugabe). Neue Konturart "
               "<i>V-Ausschnitt</i>, neue Zusatzarbeit <i>Knicken</i> (€ je Knick), neue Prüfregeln <i>Schenkel zu "
               "kurz</i>, <i>Kontur im Knickbereich</i>, <i>Wand zu dick zum Knicken</i> ([[knickrahmen]]).",
     "Knickrahmen: V-Ausschnitte, gestreckte Länge, Zusatzarbeit Knicken, Prüfregeln ([[knickrahmen]])."],
    ["0.9.48", "<b>Nachfassen und Wiedervorlage</b>: Verschickte Angebote ohne Antwort stehen nach 10 Tagen "
               "(Einstellung) auf der Startseite unter Wiedervorlage und im neuen Filter <i>Wiedervorlage fällig</i>, "
               "mit Grund. <b>Nachfassen vermerken …</b> trägt Anruf oder E-Mail in den Versandverlauf ein, die Tage "
               "zählen dann neu. <b>Wiedervorlage …</b> setzt ein eigenes Datum, auch für Entwürfe ([[nachfassen]]).",
     "Nachfassen: automatische Wiedervorlage, Nachfassen vermerken, eigenes Wiedervorlage-Datum ([[nachfassen]])."],
    ["0.9.47", "<b>Gemeinsamer Nummernkreis</b>: Angebotsnummern ohne Kürzel, <b>2026-00001</b>, 2026-00002 … für "
     "alle Mitarbeiter gemeinsam; der Zähler läuft über den Jahreswechsel weiter. Jede Nummer wird im gemeinsamen "
     "Ordner reserviert, so kommt keine doppelt vor, auch wenn zwei gleichzeitig ein Angebot anlegen. Ist der Ordner "
     "nicht erreichbar, gibt es eine vorläufige Nummer (V-PB-1), die endgültige kommt beim nächsten Abgleich; "
     "Angebots-PDF und Materialanfrage erst mit endgültiger Nummer. Das Kürzel bleibt als Bearbeiter, ältere "
     "Nummern bleiben ([[mehrere_arbeitsplaetze]]).",
     "Gemeinsamer Nummernkreis 2026-00001 ohne Kürzel, keine Nummer doppelt ([[mehrere_arbeitsplaetze]])."],
    ["0.9.46", "<b>Neue Fassung</b>: <i>Datei → Neue Fassung des Angebots</i> oder der Haken im Dialog Kopieren legt "
               "das Angebot mit gleicher Nummer und Zusatz -2, -3 … an: gleicher Kunde, heutiges Datum, aktuelle "
               "Preise, Positionen und Staffeln. Die alte Fassung steht auf <b>Ersetzt durch …</b> und zählt in "
               "keinem Vorgang mehr; Filter <i>Ersetzt (alte Fassungen)</i> ([[neue_fassung]]).",
     "Neue Fassung -2, -3 statt Kopie; alte Fassung „Ersetzt“."],
    ["0.9.45", "<b>Neues Angebot aus STEP</b>: STEP-Dateien oder einen Ordner auf die Angebotsliste oder die "
               "Startseite ziehen oder <i>Datei → Neues Angebot aus STEP …</i>: Das Programm schlägt den Kunden aus dem Ordnernamen vor "
               "(sonst den Kunden des letzten Angebots mit Importprofil), legt das Angebot mit den Kundenvorgaben an "
               "und startet gleich den STEP-Import ([[angebot_aus_step]]).",
     "Neues Angebot direkt aus STEP-Dateien oder Ordner, Kunde aus dem Ordnernamen."],
    ["0.9.44", "<b>Angebots-Check</b> vor dem Versand: Die Übersicht zeigt laufend alle offenen Punkte mit "
               "<b>Hinspringen</b> (Positionen mit FEHLER oder WARNUNG, Kunde, Fracht, Zukauf ohne Einkaufspreis, "
               "Hinweise der Kalkulation, Mindestmarge, Mindestauftragswert, Stammdaten geändert, Kunde ohne E-Mail, "
               "Lieferzeit, Kundenreferenz). Vor dem Angebots-PDF und vor <i>Verschickt</i> kommt höchstens "
               "<b>eine</b> Rückfrage; ein veralteter Schnittplan wird ohne Rückfrage neu optimiert. FEHLER lassen "
               "sich nur mit Begründung übergehen, sie steht im Versandverlauf. Neue Einstellung <i>Mindestmarge</i> "
               "([[angebots_check]]).",
     "Angebots-Check: eine Rückfrage vor dem PDF, Hinspringen, FEHLER nur mit Begründung ([[angebots_check]])."],
    ["0.9.43", "<b>Kundenvorgaben</b>: Einstellungen → Kundenvorgaben hält je Kunde Maschine, Stangenlänge, Gewinn, "
               "Lieferzeit, Material neuer Positionen und eigene Standard-Staffeln (0 = keine). Ein neues Angebot "
               "für den Kunden und das Wählen des Kunden im Angebot übernehmen sie; von Hand geänderte Kopfwerte "
               "bleiben, die Statuszeile nennt, was übernommen wurde ([[kundenvorgaben]]).",
     "Kundenvorgaben je Kunde: Maschine, Gewinn, Lieferzeit, Material, Staffeln."],
    ["0.9.42", "<b>Schneller nach jeder Änderung</b>: Die Stammdaten werden nur neu gelesen, wenn sie sich geändert "
               "haben (auch Abgleich mit Kollegen, Wiederherstellen, andere Programme), und der Optimierungsstand wird "
               "je Anzeige nur einmal geprüft. Ein Angebot zeigt Änderungen dadurch rund ein Drittel schneller an "
               "([[optimieren]]).",
     "Schneller nach jeder Änderung: Stammdaten zwischengespeichert ([[optimieren]])."],
    ["0.9.41", "<b>Automatisch optimieren</b>: Entwürfe bis 100 Positionen (und unter 500 Teilen) optimieren sich etwa "
               "0,8 Sekunden nach jeder Änderung selbst, F9 ist meist nicht mehr nötig. Einstellung <i>Automatisch "
               "optimieren: Entwürfe bis Positionen (0 = aus)</i>; verschickte Angebote, fremde Angebote und der "
               "Lesemodus bleiben unverändert, ein Fehler steht nur in der Statuszeile ([[optimieren]]).",
     "Entwürfe bis 100 Positionen optimieren sich nach jeder Änderung selbst."],
    ["0.9.40", "<b>Wiederholteile erkennen</b>: Wurde ein Teil schon angeboten (auch von Kollegen), zeigt die Übersicht "
               "im Angebot wie oft, zuletzt wann und wo, den damaligen Stückpreis aus den Staffelpreisen und ob es "
               "beauftragt war; Treffer über gleiche Artikelnummer (sicher beim selben Kunden) oder gleiche Geometrie. "
               "<b>Werte übernehmen …</b> holt Schneidzeit von Hand, Programmierzeit, Zusatzarbeiten, Gewinde und Naht "
               "einzeln wählbar; der Preis wird nie übernommen ([[wiederholteile]]).",
     "Wiederholteile mit altem Preis und Werte übernehmen ([[wiederholteile]])."],
    ["0.9.39", "<b>Biegerohre</b> im STEP-Import: gebogene Rundrohre (Geraden und Bögen) werden erkannt. Das "
     "Programm rechnet die gestreckte Länge (Geraden + Faktor neutrale Faser × Bögen, Einstellung unter STEP-Import, "
     "Vorgabe 1,0) und setzt die Bohrungen an die richtige Stelle am geraden Rohr. Die Biegedaten (LRA und XYZ) "
     "stehen im Teile-Editor, die Skizze zeigt die Biegezonen. Neue Prüfregeln <i>Kontur in der Biegezone</i> und "
     "<i>Gerade zwischen Biegungen zu kurz</i>, neue Zusatzarbeit <i>Biegen</i> (€ je Biegung, Menge aus dem Import). "
     "Prüfstatus immer prüfen ([[biegerohre]]).",
     "Biegerohre: gestreckte Länge, Konturen am geraden Rohr, Biegedaten, Biegezonen, Zusatzarbeit Biegen "
     "([[biegerohre]])."],
    ["0.9.38", "<b>Spaltenbreiten bleiben</b>: Von Hand gezogene Spalten behalten ihre Breite auch nach einem Neustart "
               "(je Tabelle, nur an diesem Arbeitsplatz); Rechtsklick auf den Spaltenkopf → <b>Spaltenbreiten "
               "zurücksetzen</b> passt wieder alles an. Die Hauptknöpfe (Neue Position, STEP importieren, Optimieren, "
               "Angebot (PDF) …) und die Startseite tragen schlichte <b>Symbole</b> vor dem Text ([[positionen]]).",
     "Gezogene Spaltenbreiten bleiben über den Neustart; Symbole an den Hauptknöpfen."],
    ["0.9.37", "<b>Material … mit Zusatzfenstern</b>: Doppelklick auf <b>Stangen</b> öffnet die Abmessung in einem "
               "eigenen Fenster mit Stangenbild, Schnittmustern, Meter- und Gewichtsbilanz und der Liste aller Teile "
               "(Länge, Stück, Enden, Naht, eingeplant, auf Stangen, Material und Verkaufspreis je Teil). Doppelklick "
               "auf Material € oder €/m zeigt den Preis-Aufbau mit Herkunft des Meterpreises, auf den Querschnitt die "
               "Profil-Info mit passenden Maschinen. Rechtsklick: 12-m-Lösung, Materialanfrage und Schnittplan nur "
               "für diese Abmessung, Positionen markieren ([[abmessung_fenster]]).",
     "Material …: Doppelklick öffnet Abmessung, Preis-Aufbau und Profil-Info ([[abmessung_fenster]])."],
    ["0.9.36", "<b>Suchen und ausführen</b>: <b>Strg+K</b> (Menü Ansicht) findet von überall Angebote, Kunden, "
               "Profile, Werkstoffe, Einstellungen und Menübefehle; Enter öffnet oder führt aus ([[befehlspalette]]). "
               "<b>Startseite mit Karte Heute</b>: eigene Angebote je Vorgang mit Summe (Klick zeigt die "
               "Angebotsliste mit diesem Filter), <b>Wiedervorlage</b> verschickter Angebote, deren Gültigkeit bald "
               "endet, und mit Admin-Lizenz die Kennzahlen der letzten 90 Tage mit Trefferquote ([[start]]). Im "
               "Angebot zeigt der <b>Kostenwasserfall</b> unter dem Preisaufbau, welcher Posten den Preis treibt; im "
               "Reiter Staffeln zeigt die <b>Staffelkurve</b> den Preis je Einheit über die Mengen ([[staffeln]]).",
     "Strg+K sucht und führt aus; Startseite mit Wiedervorlage und Pipeline; Kostenwasserfall und Staffelkurve."],
    ["0.9.35", "<b>Mehrere STEP-Dateien als eine Schweißbaugruppe</b>: Im Prüfdialog des STEP-Imports lässt sich eine "
     "Datei mit <i>in Baugruppe „…“</i> als Unterbaugruppe in die Schweißbaugruppe einer anderen Datei einhängen; "
     "<i>Sätze</i> gilt dann als Stück je übergeordneter Baugruppe ([[step]], [[schweissbaugruppe]]). Im Angebot "
     "eines Kollegen öffnet der Baugruppen-Editor nur zum Ansehen.",
     "STEP-Import: mehrere Dateien als eine Schweißbaugruppe ([[step]])."],
    ["0.9.34", "<b>Gewinn auf alle Kosten</b>: Der Gewinn rechnet jetzt auf die <b>Selbstkosten</b> = Herstellkosten + "
               "Programmierung + Pauschale je Abmessung + Angebotsaufschlag + Zukaufteile, nicht mehr nur auf die "
               "Herstellkosten. Die Fracht kommt ohne Gewinn danach, das Skonto wie bisher zuletzt auf den Preis mit "
               "Gewinn. Preisaufbau, Kalkulation-PDF und Staffelpreise zeigen die neue Zeile <i>Selbstkosten</i> und "
               "„Gewinn (… % auf Selbstkosten …)“. Mit gleichem Gewinn-% steigen die Preise (Prüfangebote +1,6 bis "
               "+8 %). Verschickte, festgeschriebene Angebote rechnen weiter wie bisher, bis <b>Aktuelle Preise "
               "übernehmen …</b> ([[gewinn_basis]]). <b>Zeiten aufgeschlüsselt</b>: In der Übersicht klappen "
               "Maschine und Personal per ▸ ihre Arbeitsschritte mit Zeit und Kosten auf; Schweißbaugruppen und "
               "Schweißen als Zusatzarbeit zählen jetzt als Personalzeit, die Rüstzeit steht als „davon Rüsten“, "
               "dazu Arbeitszeit gesamt, Durchlaufzeit und Ø je Teil ([[zeiten]]).",
     "Gewinn auf die Selbstkosten (alle Kosten außer Fracht), Skonto danach; Zeiten nach Maschine und Personal "
     "aufgeschlüsselt ([[gewinn_basis]], [[zeiten]])."],
    ["0.9.33", "<b>Schweißbaugruppen lernen aus der Nachkalkulation</b>: Unter Einstellungen → Schweiß-Kennwerte "
     "schlägt <i>Kennwerte aus Nachkalkulation …</i> je Verfahren und Nahtart einen Faktor Ist ÷ Soll vor (Median, "
     "Ausreißer ausgeschlossen); geändert wird erst nach Freigabe mit Begründung, jede Freigabe lässt sich "
     "zurücknehmen. Dazu wahlweise Schweißzusatz und Schutzgas je Verfahren, ein a-Maß-Vorschlag nach Regel "
     "(0,7 × Wanddicke, zu bestätigen) für Kehlnähte aus STEP, farbige Abweichungen in der Nachkalkulation "
     "mit Verlauf je Vorlage und eine gruppierte Positionsliste (Einzelteile unter ihrer Baugruppe, zuklappbar) "
     "([[schweiss_stammdaten]], [[schweissbaugruppe]]).",
     "Kennwerte aus der Nachkalkulation, Schweißzusatz/Gas, a-Maß nach Regel ([[schweiss_stammdaten]])."],
    ["0.9.32", "<b>Dunkel, Hoher Kontrast, Schriftgröße</b>: Unter Vorgaben, Gruppe Ansicht, lassen sich Farbschema "
               "(Hell, Dunkel, Hoher Kontrast, Wie Windows), Schriftgröße (90 bis 150 %) und Dichte (kompakt, normal, "
               "komfortabel) wählen; gilt ab dem nächsten Start, nur an diesem Arbeitsplatz. Kurze Hinweise erscheinen "
               "jetzt unten rechts und verschwinden von selbst, <b>Meldungen (N)</b> in der Statusleiste zeigt die "
               "letzten noch einmal ([[einstellungen]], [[fragen]]). <b>Aufgeräumte Bedienung</b>: Im Angebot eine "
               "Knopfleiste in drei Gruppen; rechts nur <b>Angebot (PDF)</b>, alle weiteren Ausgaben (Werkstattpapiere, "
               "Kalkulation, Materialanfrage, CSV-Export, Ablage) im Menü <b>Ausgaben</b>; Positionen löschen über "
               "Rechtsklick oder Entf. Über den Reitern zeigt eine Schrittanzeige ① erfasst → ② optimiert → ③ geprüft → "
               "④ verschickt. Geöffnete Angebote stehen in einer eigenen Reiterzeile unter <b>Angebote</b>. Die Einstellungen haben links eine Navigation nach Themen mit <b>Suchfeld</b>; in den "
               "Vorgaben steht die Einheit im Feld (z. B. „15,00 min“) und „0 = aus“ als Text im Feld ([[ausgabe]]).",
     "Farbschema Dunkel/Hoher Kontrast, Schriftgröße; Knopfleiste mit Menü Ausgaben, Schrittanzeige, "
     "Einstellungen mit Navigation und Suche ([[einstellungen]])."],
    ["0.9.31", "<b>Schneller durch den Ablauf</b>: <b>Standard-Staffeln</b> (Vorgabe Menge × 1, × 2, × 5, in den "
               "Einstellungen änderbar) legt ein Knopf im Reiter Staffeln an, und das erste Angebots-PDF ohne Stufe "
               "macht es selbst ([[staffeln]]). <b>Stückzahl ändern …</b> setzt die Stückzahl markierter oder aller "
               "Positionen × Faktor oder auf einen Wert ([[rueckgaengig]]). In der Nachkalkulation übernimmt "
               "<b>Rest wie geplant</b> alle leeren Ist-Werte aus dem Soll, die Angebotsliste filtert "
               "<i>Nachkalkulation offen</i> ([[nachkalkulation]]). Neue Tastenkürzel: F8 Staffelpreise, "
               "Strg+Umschalt+P Werkstattpapiere, Strg+Umschalt+K Kalkulation, Strg+Umschalt+M Materialanfrage, "
               "Strg+Umschalt+S Stückzahl ändern.",
     "Standard-Staffeln, Stückzahl ändern, Nachkalkulation „Rest wie geplant“ und neue Tastenkürzel."],
    ["0.9.30", "<b>Schweißplan und Baugruppen in Kalkulation und CSV</b>: Die Werkstattpapiere haben je "
     "Schweißbaugruppe eine Seite Schweißplan (Struktur, Einzelteile, Nahtgruppen, Arbeitsgänge und Vorrichtungen "
     "zum Abhaken, Vorgabezeit, ohne Preise); die Kalkulation-PDF zeigt je Baugruppe Nahtgruppen und Arbeitsgänge "
     "mit Zeit, Kosten und Herkunft; der CSV-Export (ZIP) enthält Schweissbaugruppen.csv ([[schweissbaugruppe]]).",
     "Schweißplan in den Werkstattpapieren, Baugruppen in Kalkulation-PDF und CSV ([[schweissbaugruppe]])."],
    ["0.9.29", "<b>Übersichtlicher</b>: Der Angebotskopf braucht 5 statt 8 Zeilen, die Positionsliste wird höher. "
               "Der Status hat ein Symbol (Haken, i, Dreieck, Kreuz), Eingabefelder sind nur noch hell gelb, der "
               "Verkaufspreis steht groß in der Übersicht. Die Staffel-Tabelle schneidet keine Texte mehr ab. Leere "
               "Spalten Bearbeiter und Nachkalkuliert blendet die Angebotsliste aus; die Startseite zeigt die "
               "Stammdaten-Tabellen nur aufgeklappt. Lange Hinweise in Dialogen zeigen den ersten Satz, der Rest "
               "steht hinter <b>ⓘ mehr</b> ([[angebot]]).",
     "Angebot kompakter, Status mit Symbol, Verkaufspreis groß ([[angebot]])."],
    ["0.9.28", "<b>Baugruppen-Vorlagen</b>: Im Editor einer Schweißbaugruppe lassen sich Struktur, Nahtgruppen und "
     "Arbeitsgänge als Vorlage speichern und in neue Baugruppen einsetzen (Kennwerte aus den aktuellen Stammdaten). "
     "Neu im Rechtsklick-Menü: <b>Baugruppe in anderes Angebot kopieren …</b> mit allen Einzelteilen "
     "([[schweissbaugruppe]]).",
     "Baugruppen-Vorlagen und Baugruppe in anderes Angebot kopieren ([[schweissbaugruppe]])."],
    ["0.9.27", "<b>Teile-Editor</b>: Schneidweg-Rechner und Blech-Editor haben einen gemeinsamen Rahmen. Links "
     "stehen die Merkmale des Teils (Enden, Innenkonturen, Biegungen, Schweißnaht, Gravur) mit ihrer Herkunft STEP, "
     "manuell oder Vorgabe; geänderte STEP-Werte lassen sich auf die Messung zurücksetzen. Unten stehen die "
     "Prüfmeldungen, ein Klick zeigt die Stelle in Tabelle, Skizze und 3D-Ansicht. Dazu Rückgängig/Wiederholen "
     "(Strg+Z/Strg+Y), Messen Punkt–Punkt in der 3D-Ansicht und beim Rohr ein Reiter 3D mit dem Netz aus dem "
     "STEP-Import; ein Klick auf eine Kontur in 3D wählt ihre Zeile ([[teile_editor]]).",
     "Teile-Editor: Merkmale mit Herkunft, Prüfmeldungen mit Klick, Rückgängig, Messen in 3D ([[teile_editor]])."],
    ["0.9.26", "<b>Bedienungsanleitung Teil C bildlastig</b>: Einstellungen, Mehrere Arbeitsplätze, Stammdaten, "
     "Zukaufartikel, Frachtkosten sowie Updates und Datensicherung zeigen wie Teil A und B zuerst das Bild mit einem "
     "kurzen Satz oder Schritten; die Einzelheiten stehen im Kasten <i>Genauer</i>. Die Stammdaten haben eigene "
     "Abschnitte je Tabelle (Kunden, Profile, Werkstoffe und Oberflächen, Preise und Lieferlängen, Maschinen und "
     "Schneiddaten). Die Kurzanleitung enthält jetzt auch Teil C ([[stammdaten]]).",
     "Anleitung Teil C mit Bildern und Kästen „Genauer“, Kurzanleitung mit Teil C ([[stammdaten]])."],
    ["0.9.20", "<b>Passwort verschlüsselt</b>: Das Passwort der Einstellungen (zugleich Admin-Passwort beim Start) steht "
               "nicht mehr lesbar in der Datendatei, sondern nur als Prüfwert. Das bisherige Passwort gilt weiter. Das "
               "Feld unter Vorgaben, Gruppe Zugang, bleibt deshalb leer; neues Passwort eintippen ändert es, "
               "<b>Entfernen</b> schaltet es ab ([[passwort]]). Dazu laufen die Programmtests jetzt gemeinsam und "
               "schneller.",
     "Passwort der Einstellungen verschlüsselt gespeichert ([[passwort]])."],
    ["0.9.19", "<b>Schweißbaugruppen schneller und übersichtlicher</b>: Der Status großer Angebote mit Baugruppen "
     "rechnet die Sollwerte nur noch einmal je Stand (500 Teile rund fünfmal schneller); Nahtgruppen ohne Kennwert "
     "oder a-Maß sind im Editor gelb markiert, Richtwerte als Etikett; der Doppelklick auf den Status springt zur "
     "betroffenen Zeile; beschädigte Baugruppendaten nennen Ort und Grund; neuer <b>Kostenbalken</b> je Baugruppe in "
     "der Übersicht und im Editor ([[schweissbaugruppe]]).",
     "Baugruppen: schnellerer Status, gelbe Nahtgruppen, Sprung zur Zeile, Kostenbalken ([[schweissbaugruppe]])."],
    ["0.9.18", "<b>Fertigungsprüfung</b>: Rohr-, Profil- und Blechteile werden auf zu kleine Bohrungen, zu schmale "
     "Stege, Konturen zu nah am Ende bzw. an der Blechkante, Gravuren über eine Kante, zu kurze Teile und die "
     "Kantbarkeit geprüft. Der Befund steht mit der Lage am Teil im Status, im Schneidweg-Rechner und im "
     "Blech-Editor. Jede Regel ist im Unterreiter Prüfregeln (Fertigung) abschaltbar, mit Grenzwert und Stufe; neu "
     "bei den Maschinen: Kürzestes Teil ([[pruefregeln]]).",
     "Fertigungsprüfung mit Regeltabelle ([[pruefregeln]])."],
    ["0.9.17", "<b>Tafelausnutzung</b>: Das Material eines Blechteils kommt aus dem Tafelbedarf der Stückzahl "
     "(Hüllrechtecke mit Steg auf den Tafelformaten, die letzte Tafel nur mit der belegten Fläche) statt aus einem "
     "festen Verschnitt; größere Lose und Staffelpreise werden dadurch günstiger. Tafelformate, Randabstand und Steg "
     "stehen in den Einstellungen ([[blech_tafel]]).",
     "Blech-Material aus dem Tafelbedarf je Stückzahl ([[blech_tafel]])."],
    ["0.9.16", "<b>Kantbarkeit prüfen</b>: Der Blech-Editor weist bei Kantteilen auf zu kurze Schenkel (nach "
               "V-Öffnung), zu kleine Innenradien, Bohrungen zu nah an der Biegelinie und fehlende Freischnitte an "
               "Biegeecken hin; die Regeln stehen unter Einstellungen ([[blech_kantbarkeit]]).",
     "Blech-Editor: Hinweise zur Kantbarkeit ([[blech_kantbarkeit]])."],
    ["0.9.15", "<b>Admin-Passwort beim Start</b>: Mit Admin-Lizenz fragt das Programm beim Start das Admin-Passwort "
               "ab (= Passwort der Einstellungen). Nach Abbrechen oder dreimal falsch startet es ohne Admin-Rechte wie "
               "mit einer Benutzerlizenz; <i>Hilfe → Lizenz …</i>, <b>Admin freischalten …</b> holt sie nach. "
               "Benutzerlizenzen gelten jetzt in der Regel 3 statt 6 Monate ([[lizenz]]).",
     "Admin-Lizenz: Passwort beim Start; Benutzerlizenzen 3 Monate ([[lizenz]])."],
    ["0.9.14", "<b>K-Faktor-Tabelle</b>: Der Blech-Editor nimmt den K-Faktor jeder Biegung aus der neuen Tabelle "
               "<i>K-Faktoren (Abwicklung)</i> nach Kategorie, Blechdicke und Innenradius ÷ Dicke (Beispielwerte nach "
               "DIN 6935; Innenradius = Dicke wie bisher 0,33). Der Editor zeigt die genutzten K-Faktoren "
               "([[blech_stammdaten]]).",
     "Blech-Editor: K-Faktor je Biegung aus der K-Faktor-Tabelle ([[blech_stammdaten]])."],
    ["0.9.13", "<b>DXF der Abwicklung</b>: Der Blech-Editor speichert den Zuschnitt mit <b>DXF speichern …</b> als "
               "DXF-Datei (R12) mit Layern für Außenkontur, Innenkonturen, Biegelinien nach oben und unten, Gravur "
               "und Beschriftung; Rundungen als echte Bögen. Layernamen unter Einstellungen ([[blech_dxf]]).",
     "Blech-Editor: Abwicklung als DXF mit Layern ([[blech_dxf]])."],
    ["0.9.12", "<b>3D-Ansicht mit Grafikkarte</b>: Die 3D-Ansicht zeichnet jetzt mit OpenGL, wenn der Rechner das kann. "
               "Auch große Baugruppen bleiben beim Drehen fein und flüssig. Über Remote-Desktop und wenn OpenGL nicht "
               "klappt, zeichnet sie wie bisher. Einstellbar unter Vorgaben, Ansicht ([[step_3d_ansicht]]).",
     "3D-Ansicht mit Grafikkarte (OpenGL), Rückfall wie bisher ([[step_3d_ansicht]])."],
    ["0.9.11", "<b>Schweißbaugruppen: Nachkalkulation und Nahtkandidaten</b>: Der Reiter Nachkalkulation zeigt je "
                "Baugruppe Soll und Ist für Schweißen und Arbeitsgänge [h], Material/Einmalbeträge und "
                "Fremdleistungen [€], Abweichungsgrund und die Schweißzeit je Meter Naht ([[nachkalkulation]]). "
                "Aus STEP erkannte Nahtkandidaten stehen im Editor als Vorschläge und werden erst mit <i>Markierte "
                "übernehmen</i> Nahtgruppen ([[schweissbaugruppe]]).",
     "Schweißbaugruppen: Nachkalkulation je Baugruppe, Nahtkandidaten aus STEP als Vorschläge."],
    ["0.9.10", "<b>STEP-Import schneller</b>: Gleiche Teile einer Baugruppe (im CAD nur verschoben, z. B. acht gleiche "
              "Stützen) werden nur einmal gemessen, und eine große Datei wird auf mehrere Messprozesse verteilt. Eine "
              "Baugruppe mit 200 Körpern braucht statt 85 s etwa 30 s, mit 3 Prozessen etwa 15 s; die Messwerte "
              "bleiben gleich. Die 3D-Ansicht großer Baugruppen bleibt beim Drehen flüssig ([[step]]).",
     "STEP-Import schneller: gleiche Teile einmal messen, große Dateien verteilt, 3D flüssiger ([[step]])."],
    ["0.9.9", "<b>Schweißbaugruppe aus STEP</b>: Im Prüfdialog des STEP-Imports legt das Häkchen <i>als "
               "Schweißbaugruppe</i> (neben <i>Sätze</i>) den Satz als Schweißbaugruppe an: Unterbaugruppen mit Menge "
               "aus der STEP-Struktur, Teile zugeordnet; Nahtgruppen und Arbeitsgänge im Editor ergänzen ([[step]]).",
     "STEP-Import: Satz wahlweise als Schweißbaugruppe mit Unterbaugruppen aus der Datei."],
    ["0.9.8", "<b>STEP: Nahtkandidaten</b>: Bei Baugruppen erkennt die Messung, welche Teile sich berühren, und "
              "schlägt je Stelle eine Schweißnaht vor (Länge, Kehl-, Stumpf- oder Ecknaht, Wanddicke). Die "
              "Vorschläge stehen im Messergebnis mit Status <i>prüfen</i> und sind die Grundlage für die "
              "Schweißbaugruppen ([[step]]).",
     "STEP: Nahtkandidaten bei Baugruppen ([[step]])."],
    ["0.9.7", "<b>Kompakte Übersicht in der Kalkulation</b>: Der Reiter Kalkulation zeigt je Bauteil auf einen Blick "
               "Profil, Stückzahl, Länge, Material, Oberfläche, Laserzeit berechnet und genutzt (je Teil, dazu je "
               "Position in Minuten) und den Verkaufspreis je Teil und Position; Doppelklick springt zur Position. "
               "Häkchen <i>Kompakt</i> aus zeigt wie bisher alle Spalten ([[kalkulation]]).",
     "Kalkulation kompakt: Profil, Stück, Länge, Material, Oberfläche, Laserzeit berechnet/genutzt, VK je Bauteil "
     "([[kalkulation]])."],
    ["0.9.6", "<b>Schweißbaugruppen im Angebot</b>: eine Zeile je Baugruppe mit Zeichnung, Werkstoff und "
               "Oberfläche; Einzelteile nur mit dem Häkchen <i>Stückliste im Angebot zeigen</i>. Einmalkosten "
               "(Rüsten, Vorrichtungen) zählen in den Staffeln wie Rüsten; mit dem Häkchen <i>Einmalkosten als eigene "
               "Zeile im Angebot</i> stehen sie als eigene Zeile und in den Staffeln als <i>zzgl. einmalig</i> "
               "([[schweissbaugruppe]]).",
     "Schweißbaugruppe als eine Angebotszeile, Stückliste und Einmalkosten wahlweise getrennt."],
    ["0.9.5", "<b>STEP: Bauteilnamen, Normteile, Importprofile</b>: Die Messung liest die Baugruppenstruktur und "
              "die Bauteilnamen aus der STEP-Datei. Der Bauteilname wird die Artikelnummer (Einstellung "
              "<i>Artikelnummer aus</i>; ohne Namen wie bisher der Dateiname). Normteile wie Schrauben, Muttern und "
              "Scheiben sind im Prüfdialog abgewählt. Neuer Unterreiter <i>Importprofile (STEP)</i>: je Kunde "
              "Benennung, Muster für die Artikelnummer, eigene Normteil-Begriffe, Werkstoff und Vorgaben. Die "
              "Struktur (Unterbaugruppen mit Menge) steht im Messergebnis für die Schweißbaugruppen "
              "([[importprofile]]).",
     "STEP: Artikel aus Bauteilnamen, Normteile abgewählt, Importprofile je Kunde ([[importprofile]])."],
    ["0.9.4", "<b>Lizenzen ladbar</b>: Das Programm kennt jetzt Patricks Schlüssel, Lizenzdateien lassen sich unter "
              "<i>Hilfe → Lizenz …</i> laden. <b>E-Mail an Patrick …</b> geht direkt an patrick.brundiers@gmail.com. "
              "Weiterhin keine Sperre ohne Lizenz ([[lizenz]]).",
     "Lizenzdateien lassen sich laden, E-Mail mit Rechner-ID an Patrick ([[lizenz]])."],
    ["0.9.3", "<b>CSV-Export neu</b>: Knopf <b>CSV-Export</b> rechts bei der Ausgabe mit <i>Kopf + Positionen "
               "(ZIP)</i>, <i>Nur Angebotskopf</i> und <i>Nur Angebotspositionen</i>. Angebotskopf.csv (26 Spalten, "
               "eine Zeile) und Angebotspositionen.csv (40 Spalten, eine Zeile je Position) im vorgegebenen Format: "
               "Semikolon, UTF-8 mit BOM, CRLF, Dezimalpunkt (79.98), Zeiten HH:MM:SS; ZIP heißt Angebot_&lt;Nr&gt;.zip "
               "([[csv_export]]). Der bisherige CSV-Export der Kalkulation entfällt; alle Werte stehen weiter im "
               "Kalkulations-PDF.",
     "CSV-Export Angebotskopf.csv + Angebotspositionen.csv (einzeln oder als ZIP) im festen Spaltenformat"],
    ["0.9.2", "<b>Schweißbaugruppen</b>: neue Positionsart <i>Schweißbaugruppe</i>. <i>Neue Position → "
               "Schweißbaugruppe</i> öffnet den Editor mit Struktur und Teilen (Unterbaugruppen mit Menge, markierte "
               "Positionen vorgewählt), Nahtgruppen, Arbeitsgängen und Vorrichtungen (Einmalkosten je Auftrag, "
               "anteilig oder wiederverwendbar), Stammdaten und Übersicht; gerechnet wird bei jeder Eingabe. Die "
               "Einzelteile bleiben normale Positionen, die Baugruppe rechnet nur ihre eigenen Leistungen dazu; Satz "
               "und Stückzahlen der Teile folgen der Baugruppe. <b>Aus Zusatzarbeiten …</b> übernimmt eine "
               "Zusatzarbeit als Arbeitsgang ([[schweissbaugruppe]]). Neue Unterreiter Schweißverfahren, "
               "Schweiß-Kennwerte und Schweiß-Faktoren; <b>Richtwerte laden</b> trägt fehlende Zeilen ein, eigene "
               "bleiben ([[schweiss_stammdaten]]). Angebote ohne Baugruppe rechnen genau wie bisher.",
     "Schweißbaugruppen: Editor, Nahtgruppen, Arbeitsgänge, Richtwerte laden ([[schweissbaugruppe]])."],
    ["0.9.1", "<b>STEP-Import robuster</b>: Die Messung zeigt Datei, Körper und Restzeit. Ein Körper, der länger als "
              "das Zeitlimit braucht (Vorgabe 120 s) oder abstürzt, wird ausgelassen und als <i>nicht gemessen</i> "
              "gemeldet, der Rest der Datei wird gemessen. Schon gemessene Dateien kommen sofort aus dem "
              "<i>Zwischenspeicher</i>. Nach <b>Abbrechen</b> lassen sich die fertigen Dateien übernehmen. Neue Karte "
              "<i>STEP-Import</i> in den Einstellungen mit Prozessen, Zeitlimit, Zwischenspeicher und Toleranzen "
              "([[einstellungen]]).",
     "STEP-Import: Zeitlimit je Körper, Zwischenspeicher, Teilergebnis bei Abbruch ([[einstellungen]])."],
    ["0.9.0", "<b>Lizenz</b>: neuer Menüpunkt <i>Hilfe → Lizenz …</i> mit Zustand, <b>Rechner-ID</b> (Kopieren, "
              "fertige E-Mail an Patrick) und <b>Lizenzdatei laden …</b> (auch per Drag & Drop). Eine Lizenz gilt "
              "offline für einen Rechner, Benutzerlizenzen meist 6 Monate; vor Ablauf erscheint ein Hinweis unten "
              "rechts. Ohne gültige Lizenz gilt später der <i>Lesemodus</i>: alles ansehen, exportieren und sichern, "
              "aber nichts ändern; Daten gehen nie verloren. <b>Noch keine Sperre</b>: Diese Version zeigt ohne Lizenz "
              "nur einen Hinweis. Bitte die Rechner-ID an Patrick senden ([[lizenz]]).",
     "Lizenz: <i>Hilfe → Lizenz …</i> mit Rechner-ID und Lizenzdatei laden, vorerst nur Hinweis ([[lizenz]])."],
    ["0.8.40", "<b>Profil geändert: Schneidwege gehen mit</b>: Wählt man für ein STEP-Teil ein anderes Profil (im "
               "Prüfdialog oder später im Angebot), rechnen Bohrungen, Langlöcher und Rechtecke mit ihren Maßen neu, "
               "Sonderkonturen und Gravuren werden auf den neuen Querschnitt übertragen; der Bericht nennt "
               "<i>Schneidweg alt → neu</i>. Nicht umrechenbare Zeilen bleiben gemessen und sind gelb. Von Hand "
               "nachgetragene Teile behalten die gemessenen Konturen ([[step]]).",
     "Profilwechsel: Konturen und Schneidweg für das neue Profil umgerechnet ([[step]])."],
    ["0.8.39", "<b>Rohr-Editor: Sonderkontur und Gravur</b>: Konturen über mehrere Wände und freie Formen aus dem "
               "STEP-Import stehen als <i>Sonderkontur</i> mit ihrem echten Umriss in Skizze und Abwicklung, auch über "
               "die Ecke. Prägungen sind <i>Gravur</i>-Zeilen mit Lage und Tiefe, grün gezeichnet und nicht im "
               "Schneidweg. Komplexe Enden zeigen in der Abwicklung ihren gemessenen Verlauf ([[schneidweg_rechner]]).",
     "Rohr-Editor: Sonderkontur mit echtem Umriss, Gravur grün ([[schneidweg_rechner]])."],
    ["0.8.38", "<b>Blech-Editor mit 3D-Ansicht</b>: Unter der Skizze steht das gekantete Teil dreidimensional "
               "(drehen, zoomen), mit Konturen und Biegelinien. Mehrachsig gekantete Teile aus dem STEP-Import "
               "(Schale, Kasten) kommen als Zuschnitt mit Außenkontur und Kantungen, scharfkantige L-/U-Teile ohne "
               "passendes Profil in den Stammdaten als Kantteil ([[blech_editor]]).",
     "Blech-Editor: 3D-Ansicht, mehrachsig gekantete Teile mit Abwicklung ([[blech_editor]])."],
    ["0.8.37", "<b>STEP-Import erkennt mehr</b>: Gekantete Bleche werden abgewickelt, auch scharfkantige und "
               "mehrachsige (Schale, Kasten): Zuschnitt, Schenkel, Biegelinien, Innenkonturen und Schneidweg kommen "
               "aus der Abwicklung ([[bleche]]). Konturen über mehrere Wände und freie Formen heißen "
               "<i>Sonderkontur</i> und haben ihren echten Umriss; Vertiefungen bis 0,5 mm sind <i>Gravur</i> statt "
               "Sackbohrung ([[step_messung]]). Gekreuzte Rohre werden nicht mehr als Verbundkern gemessen.",
     "STEP-Import: Kantteile abgewickelt, Sonderkontur mit Umriss, Gravur nach Tiefe ([[step_messung]])."],
    ["0.8.36", "<b>Schweißen als Zusatzarbeit</b>: neue Abrechnung €/h; je Position die Schweißzeit in Sekunden je "
               "Teil eintragen, gerechnet wird Sekunden ÷ 3600 × Stundensatz <i>Schweißen</i> (75 €/h, unter "
               "Stundensätze änderbar), z. B. 48 s = 1,00 € je Teil. Ohne Sekunden warnt der Status "
               "([[zusatzarbeiten_angebot]]). <b>Mindestauftragswert je Angebot ausschaltbar</b>: Häkchen "
               "<i>Mindestauftragswert anwenden</i> in der Karte Kalkulation dieses Angebots, Vorgabe an; der Betrag "
               "bleibt in den Einstellungen ([[mindestpreis]]).",
     "Schweißen nach Zeit (Sekunden je Teil × 75 €/h) und Mindestauftragswert je Angebot abschaltbar "
     "([[zusatzarbeiten_angebot]], [[mindestpreis]])."],
    ["0.8.35", "<b>Bohrungen im Rundrohr</b>: Beim 2D-Schnitt zeigt der Strahl zur Rohrmitte, das Loch ist außen "
               "breiter als in der Konstruktion. Schneidweg-Rechner und STEP-Import rechnen jetzt diese Kontur auf "
               "der Außenhaut (z. B. Ø 10 in 40 × 2: 33,4 statt 31,4 mm), auch für Senkungen. Schräge Bohrungen in "
               "3D bleiben unverändert ([[schneidweg_rechner]]).",
     "Bohrungen im Rundrohr: Schneidweg mit dem breiteren Außenumfang beim 2D-Schnitt ([[schneidweg_rechner]])."],
    ["0.8.34", "<b>Bedienungsanleitung bildlastiger</b>: Teil A und B zeigen zuerst Bilder mit roten Nummern und "
               "Bildfolgen Schritt 1, 2, 3, darunter ein bis zwei Sätze; Einzelheiten stehen kleiner unter "
               "<i>Genauer</i>. Neu die <b>Kurzanleitung</b> (nur Bilder von Teil A und B, <i>Hilfe → Kurzanleitung "
               "(PDF)</i>). „Was ist neu“ zeigt in der Anleitung nur noch die letzten Versionen, alle stehen unter "
               "<i>Hilfe → Was ist neu …</i>.",
     "Anleitung mit mehr Bildern und Kästen „Genauer“, neue Kurzanleitung (<i>Hilfe → Kurzanleitung (PDF)</i>), "
     "alle Neuerungen unter <i>Hilfe → Was ist neu …</i> ([[neu]])."],
    ["0.8.33", "<b>3D nur, wenn die Schnittfläche nicht senkrecht zur Rohroberfläche steht</b>: der STEP-Import misst "
               "je Ende und Kontur den Winkel zwischen Schnittfläche und Oberfläche. Gehrungen, die überall senkrecht "
               "zur Wand stehen (wie ein 2D-Laser schneidet), bleiben auch mit 3D-Häkchen 2D; schräge Langlöcher und "
               "Ausschnitte bekommen „3D prüfen“. Texte im Rohr-Editor und Prüfdialog klargestellt.",
     "3D-Schnitt nur, wenn die Schnittfläche nicht senkrecht zur Rohroberfläche steht; senkrechte Gehrungen "
     "bleiben 2D."],
    ["0.8.32", "<b>Schneidweg-Rechner</b>: neue Konturart <i>Flowdrill</i> (Kernloch-Ø, nur markiert) und Spalte "
               "<i>Gewinde</i> je Bohrung (automatisch, kein Gewinde oder Auswahl). Von Hand eingegebene Gewinde, "
               "Senkungen, Flowdrill und Bohren kommen sofort bestätigt mit Preis je Stück in die Position, so "
               "einfach wie beim STEP-Import ([[schneidweg_rechner]]).",
     "Schneidweg-Rechner: Flowdrill und Gewinde je Bohrung; von Hand Eingegebenes kommt gleich bestätigt in die "
     "Position ([[schneidweg_rechner]])."],
    ["0.8.31", "<b>Mehrere Arbeitsplätze</b>: Name und Kürzel je Benutzer, das Kürzel steht vorn in der "
               "Angebotsnummer (PB-2026-0001); Bearbeiter im Angebotskopf und als Ansprechpartner im Angebots-PDF. "
               "Über einen <b>gemeinsamen Ordner</b> sieht jeder die Angebote der Kollegen (nur ansehen, als Kopie "
               "übernehmen) und alle teilen die Stammdaten; Abgleich beim Start, beim Beenden und mit dem Knopf "
               "<i>Abgleichen</i> ([[mehrere_arbeitsplaetze]]).",
     "Mehrere Arbeitsplätze: Kürzel in der Angebotsnummer, Angebote und Stammdaten über einen gemeinsamen Ordner teilen ([[mehrere_arbeitsplaetze]])."],
    ["0.8.30", "<b>RP-Profile kalkuliert</b>: Schnitt durch den Anschlag mit den Schneiddaten der doppelten Wand, "
               "neue Spalte <i>Zeit je Ecke</i> in den Schneiddaten (RP nach Kontur, Quadrat-/Rechteckrohr 4 Ecken), "
               "Maschinenfelder <i>RP-/Sonderprofile spannbar</i>, <i>Rüstzuschlag Sonderprofil</i> und "
               "<i>Mindestabstand Düse</i> mit Warnungen ([[rp_profile]]). <b>STEP-Import</b>: anderes Profil gewählt "
               "→ WARNUNG mit STEP- und Profilwerten, Anfangs- und Endschnitt werden für das gewählte Profil neu "
               "gerechnet. <b>Schneidweg-Rechner</b>: Schrägschnitt zweiachsig (über Höhe und Breite) und 3D-Enden "
               "aus dem STEP-Import (mehrere Ebenen, Ausklinkung) ([[schneidweg_rechner]]).",
     "RP-Profile werden kalkuliert ([[rp_profile]]); Profilwechsel im STEP-Import; Schneidweg-Rechner mit Schrägschnitt über zwei Achsen ([[schneidweg_rechner]])."],
    ["0.8.29", "<b>Schneller</b>, ohne Änderung an Bedienung und Ergebnissen: große Angebote öffnen und rechnen "
               "deutlich schneller (Angebots-PDF mit Staffeln bei 200 Positionen 5 s statt 22 s, Optimieren 3 s statt "
               "8 s), der Programmstart ist kürzer und die STEP-Messung großer Baugruppen etwa 12 % schneller. Preise, "
               "Zeiten und Messwerte bleiben gleich.",
     "Große Angebote, Programmstart und STEP-Messung deutlich schneller; Bedienung und Ergebnisse unverändert."],
    ["0.8.28", "Anbauteile im Angebot: Spalte <b>Anbauteile</b> der Positionen mit Doppelklick auf <i>Anbauteile "
              "prüfen</i>, Status und Freigabe-Hinweis, Gravur Anbauteile getrennt ausgewiesen (Kalkulation, "
              "Preisaufbau, PDF, Schneidweg-Rechner), Einstellung <i>Prüfzeit je Teil mit unsicher erkannten "
              "Anbauteilen</i>. Im STEP-Prüfdialog die Option <b>Anbauteile nicht ins Angebot übernehmen</b> "
              "(Vorgabe an): angeschweißte eigene Körper einer Baugruppe werden keine eigenen Positionen "
              "([[anbauteile]]).",
     "Anbauteile (Kopfplatten, Muttern …) aus dem STEP-Import getrennt im Angebot ([[anbauteile]])."],
    ["0.8.27", "<b>Fasen im STEP-Import</b>: Fasen an den Rohrenden werden erkannt und nicht gelasert; Hinweis im "
               "Bericht, Länge und Schneidweg an der längsten Stelle (gerader Schnitt). Bisher zählte eine Fase als "
               "Innenkontur und das Ende als „nicht erkannt“.",
     "Fasen an Rohrenden: Hinweis im STEP-Import, gerechnet wird mit der längsten Länge."],
    ["0.8.26", "Gewinde, Senken, Flowdrill und Bohren rechnen nur noch mit einem <b>Preis je Stück</b>, ohne "
               "Zeiten. Die Preise kommen aus den Einstellungen und lassen sich je Position im Fenster Bohrungen "
               "prüfen ändern (Spalten Gewinde [€/Stk] und Arbeit [€/Stk]); Senken, Flowdrill und Bohren sind "
               "jetzt Festpreise (0,40 / 0,60 / 0,40 €), Gewinde ohne Preis bekommen einmalig Zeit × Stundensatz "
               "als Preis ([[bohrungen_pruefen]])."],
    ["0.8.25", "<b>Fenster Material …</b> im Angebot: je Abmessung Querschnitt, Materialeinsatz (Stangen, Meter, kg, €) "
               "und Meterpreis, Werkstoff, Lieferlänge, Oberfläche und Eigen-/Kundenmaterial zum Ändern ([[material_fenster]]). "
               "<b>Kalkulation-PDF</b> übersichtlicher: Anteil der Kostenarten, Materialeinsatz je Abmessung, Spalten "
               "ohne Wert ausgeblendet, Stangenbild am Ende. Handling Kundenmaterial in €/m statt €/kg. "
               "Träger, T- und U-Profile im Angebotstext mit Normbezeichnung (IPE, HEA, HEB, UPN …)."],
    ["0.8.24", "STEP-Import erkennt <b>RP-Profile</b> per Fingerabdruck (Bibliothek und selbst geladene), schneidet "
               "die Doppellage des Anschlags nur einmal, misst <b>Mehrkammerprofile</b> und meldet "
               "<b>Verbundprofile</b> mit Kern ([[step_messung]]). Die Skizze im Schneidweg-Rechner zeigt die "
               "RP-Kontur."],
    ["0.8.23", "Konturen aus der STEP-Datei sitzen an der richtigen Stelle: Bleche bringen jede Innenkontur mit "
               "Lage (x/y im Zuschnitt), Art und Maßen in den Blech-Editor, eine freie Außenkontur als Polygon "
               "([[blech_editor]]). U-, C-, L-, T-Profile, Träger und Flachstahl: jede Kontur auf ihrer Fläche (Steg, "
               "Flansch, Schenkel) mit Versatz quer statt alle auf der ersten Fläche. Quadrat- und Rechteckrohre mit Eckradius: Versatz quer jetzt genau, vorher bis zu "
               "einigen mm daneben; ältere Teile mit <i>STEP neu einlesen …</i> korrigieren ([[schneidweg_rechner]])."],
    ["0.8.22", "Programmierung als Zeit statt fester 8,50 € je Position: <b>5 min je Position + 0,5 min je "
               "Innenkontur</b> × Stundensatz <i>Programmierung</i>, je Position in der Spalte <i>Programmierzeit "
               "[min]</i> änderbar, sichtbar in Zeiten &amp; Arbeitskosten, in den Staffel-Stufen und im "
               "Kalkulation-PDF. Alle Angebote rechnen neu, nur bereits verschickte behalten ihren Betrag "
               "([[stundensaetze]])."],
    ["0.8.21", "<b>Naht der Lieferstange im Angebot</b> statt in den Stammdaten: je Profil und Werkstoff im Fenster "
               "Schweißnaht oder in der Materialanfrage, Vorgabe aus den Teilen, kein Hinweis mehr ohne Eintrag "
               "([[schweissnaht]]); die Materialanfrage nennt die Seite („Schweißnaht auf der Breitseite“) und hat "
               "einen eigenen, immer sichtbaren Knopf <b>Materialanfrage (E-Mail)</b> ([[materialanfrage]])."],
    ["0.8.20", "<b>RP-Profile</b> (Rohre mit Anschlag aus doppeltem Blech): neue Profilform <i>RP-Profil</i>, die "
               "Bibliothek RP-ROHRE ist mitgeliefert, eigene MegaCAD-Makros lassen sich laden, Querschnitt, Gewicht "
               "und Schnittlänge kommen aus der Kontur ([[rp_profile]])."],
    ["0.8.19", "<b>STEP-Import mit 3D</b>: Häkchen <i>3D-Schnittbearbeitung aktivieren</i> im Prüfdialog; "
               "Gehrungen und schräge Bohrungen (mit gemessener Neigung längs/quer) werden in 3D übernommen, ohne "
               "Häkchen erscheint bei schrägen Bohrungen „3D prüfen“."],
    ["0.8.18", "<b>Rohr-Editor mit 3D</b>: Häkchen <i>3D-Schnittbearbeitung aktivieren</i>, je Ende <i>Gehrung in "
               "3D</i>, je Bohrung <i>3D</i> mit Neigung längs und quer (Schnellauswahl ±45°/±30°/0°). Schräge "
               "Bohrungen als Ellipse in Rechnung und Skizze, Winkel über der Maschinengrenze werden begrenzt und "
               "gemeldet."],
    ["0.8.17", "<b>3D-Greifmaß</b> in der Optimierung: hat das letzte Teil einer Stange eine 3D-Bearbeitung am Ende, "
               "bleibt dahinter das Greifmaß der Maschine frei (statt des Greiferrests, wenn größer, nie zusätzlich); "
               "ein Teil ohne 3D kommt nach Möglichkeit ans Ende. Stangenbild und Werkstattpapiere zeigen es mit "
               "<i>3D</i>, ein Teil, das mit dem Greifmaß nicht auf die Stange passt, bekommt einen FEHLER."],
    ["0.8.16", "Grundlage für die <b>3D-Schnittbearbeitung</b> mit geschwenktem Laserkopf: neue Maschinenwerte "
               "<i>3D: Bearbeitung verfügbar</i> (Vorgabe nein), Schwenkwinkel min./max. (±45°), Greifmaß (300 mm), "
               "Zusatzzeit und Faktor. Gehrungen in 3D und schräge Bohrungen rechnen mit den Schneiddaten der "
               "wirksamen Dicke Wand ÷ cos(Winkel); die Kalkulation zeigt die <i>Mehrzeit 3D</i> getrennt. Winkel "
               "über der Grenze werden begrenzt (WARNUNG), 3D auf einer Maschine ohne 3D ist ein FEHLER. Die Eingabe "
               "im Schneidweg-Rechner und das Greifmaß in der Optimierung folgen."],
    ["0.8.15", "Rohr / Profil als neue Position: Profilform vorwählen (die Liste zeigt dann nur Profile dieser Form), "
               "fehlendes Profil direkt mit <b>Neu …</b> anlegen (Form und Maße, Profil-ID, Querschnitt und Gewicht "
               "automatisch) ([[neue_position]]). Schneidweg-Rechner: die längste Seite einer Gehrung steht auf "
               "<b>automatisch</b> und wird aus <i>gekippt über</i> angenommen; die Skizze zeigt sie, die Optimierung "
               "dreht das Teil passend ([[schneidweg_rechner]])."],
    ["0.8.14", "STEP-Import: Rohre mit gegenüberliegenden Langlöchern (z. B. RE 40x30x3) werden wieder gemessen statt "
     "<i>nicht übernehmbar</i>. Nicht übernehmbare Teile zeigt die 3D-Baugruppe <b>magenta</b>, die Zeile nennt Grund "
     "und Hüllmaß, Anklicken hebt das Teil hervor; mit <b>Von Hand nachtragen</b> (Profilform, Profil-ID) wird es "
     "doch übernommen. Die Spalte Art ist bei jeder Zeile wählbar ([[step]]). Ebene flache Teile kommen als <b>Blech</b>, "
     "Flachstahl ist in der Spalte Art wählbar (Einstellung <i>ebene flache Teile vorgeben als</i>); Bleche mit "
     "Senkungen werden erkannt ([[bleche]])."],
    ["0.8.13", "Optimieren mit Gehrungen ineinander und großen Gruppen deutlich schneller (Beispiel 830 Teile mit "
              "Gehrungen: wenige Sekunden statt mehrerer Minuten), gleiche Ergebnisse. Vergleich mit 12 m nur noch, wenn "
              "in den Einstellungen eingeschaltet (Vorgabe aus, [[lieferlaengen]]). Gehrungen ohne angegebene "
              "Richtung werden bei frei drehbaren Teilen trotzdem ineinandergelegt, der Schneidweg-Rechner weist "
              "darauf hin ([[schneidweg_rechner]])."],
    ["0.8.12", "Bohrungen prüfen schlägt wie die Gewinde jetzt auch die Arbeitsschritte vor: <b>Senken</b> für "
               "Senkungen, <b>Flowdrill</b> für Fließlochbohrungen und <b>Bohren</b> für Bohrungen kleiner als 0,7 × "
               "Wandstärke (Laser markiert nur, danach aufbohren). Nach dem Bestätigen stehen sie mit der Anzahl je "
               "Teil als Zusatzarbeit in der Position; die drei Zusatzarbeiten werden einmalig in den Stammdaten "
               "angelegt. Gilt für STEP-Import und Schneidweg-Rechner ([[bohrungen_pruefen]])."],
    ["0.8.11", "STEP-Import: Einstellung <b>STEP-Import: Standardordner</b> (dort startet der Dateidialog, sonst im "
               "zuletzt benutzten Ordner) und gut sichtbares <b>Ablagefeld</b> für Drag &amp; Drop neben "
               "<i>STEP importieren …</i>, im leeren Angebot groß statt der Positionsliste ([[step]])."],
    ["0.8.10", "Zwei Stangenwechselzeiten je Maschine: <b>Stangenwechsel</b> (Vorgabe 24 s) und <b>Stangenwechsel "
              "SN</b> (29 s) für Stangen, auf denen ein Teil eine feste Schweißnaht-Lage hat ([[schweissnaht]])."],
    ["0.8.9", "Selbst angelegte Positionen bekommen ein <b>Vorschaubild</b> vor der Artikelnummer: Rohr/Profil als "
              "Draufsicht mit Gehrungen und Innenkonturen, Blech-/Kantteil als Zuschnitt. Ändert sich das Teil (oder "
              "die STEP-Datei), wird das Bild neu gezeichnet; Doppelklick aufs Bild öffnet den Schneidweg-Rechner "
              "bzw. den Blech-Editor ([[schneidweg_rechner]], [[blech_editor]]). STEP-Import: Bleche wählen "
              "Blech-Werkstoffe statt Rohr-Werkstoffen, neue Blechartikel bekommen den Blech-Richtpreis als EK, und "
              "Doppelklick aufs Bild eines Blechs öffnet den Blech-Editor statt der 3D-Ansicht "
              "([[blechartikel]])."],
    ["0.8.8", "STEP-Import: Spalte <b>Anbauteile</b> im Prüfdialog, Fenster <b>Anbauteile prüfen</b> (Art, "
              "Bearbeitung, Gravur, Bestätigen/Ausschließen, Messung ohne Trennung) und 3D-Vorschau Original/"
              "Rohrgeometrie/Gravurkonturen ([[anbauteile]])."],
    ["0.8.7", "STEP-Import trennt <b>Anbauteile</b> (aufgeschweißte Bolzen, Laschen, Bleche, Muttern, Kopfplatten) "
              "vom Rohr: Profil, Länge und Schneidweg nur vom Rohr, Anbauteile mit Lage und Gravur (Bolzen Kreuz, "
              "sonst Umriss), unsichere Fälle zum Prüfen ([[anbauteile]])."],
    ["0.8.6", "Schneidweg-Rechner und Blech-Editor neu aufgeteilt: Die Konturtabellen haben Platz für mehrere Zeilen "
              "ohne Rollen, Skizze und Ergebnis stehen nebeneinander (Rohr) bzw. rechts (Blech), die Fenster öffnen "
              "bildschirmgroß ([[schneidweg_rechner]], [[blech_editor]])."],
    ["0.8.5", "Staffeln: Im Fenster der Stufe Sätze und Positionen per Häkchen wählen (neue Stufe: alle angehakt). "
              "Blechteile aus dem Blech-Editor je Stufe mit dem EK aus dem Einkauf ab Stückzahl, sonst mit dem "
              "Richtpreis für die Stückzahl der Stufe neu gerechnet ([[staffeln]])."],
    ["0.8.4", "Mausrad ändert keine Werte mehr: Über Zahlen- und Datumsfeldern, Auswahllisten und Schiebereglern "
              "rollt das Rad immer die Seite oder Tabelle, auch in Dialogen und Tabellenzellen ([[mausrad]])."],
    ["0.8.3", "Stangenbild und Werkstattpapiere: Schweißnaht als roter Strich auf jedem Teil, dazu je Stange "
              "Querschnitt mit rotem Punkt und Anzahl gedrehter Teile; Gehrungen ineinander mit grünen Schnittkanten, "
              "gespartes Material einmal je Stange (in Rest und Ausnutzung enthalten); Tooltip je Teil "
              "([[optimieren]])."],
    ["0.8.2", "<b>Neue Position</b> fragt zuerst den Typ: Rohr / Profil öffnet den Schneidweg-Rechner mit Kopfzeile "
              "(Artikel, Profil, Werkstoff, Länge, Stückzahl), Blech / Kantteil den neuen <b>Blech-Editor</b> mit "
              "Abwicklung und Richtpreis als EK ([[blech_editor]]; eigene Blech-Werkstoffe und Blechlaser-Richtwerte "
              "unter Einstellungen, getrennt vom Rohrlaser), Zukaufteil die Schnellanlage, Leere Zeile wie bisher "
              "([[neue_position]])."],
    ["0.8.1", "Schneidweg-Rechner: Werte aus dem STEP-Import auch bei älteren Positionen (Enden, Bohrungen, Konturen, "
              "Gravur), <b>STEP neu einlesen …</b>, Schweißnaht wählbar, Rechteck-/Quadratrohr bei Naht und Seite nur "
              "0°/90°/180°/270°, beschriftete Enden und Maße je Konturart, Maße und Naht in der Skizze, "
              "<b>Zeichnung als PDF …</b>; Doppelklick auf das kleine STEP-Bild öffnet den Rechner "
              "([[schneidweg_rechner]])."],
    ["0.8.0", "Staffelpreise in Stufen: jede Stufe ist ein eigener Auftrag mit Mengen für einen oder mehrere Sätze "
              "und Positionen, gemeinsam optimiert und kalkuliert; gleiche Mengen wie im Angebot ergeben dessen "
              "Preise. Fenster je Stufe mit den Einstellungen des Angebots, Materialpreis €/m je Abmessung und "
              "Mengen ([[staffeln]]); alte Staffeln werden der Größe nach auf Stufen verteilt (Schema 36). "
              "Angebot mit sieben statt zehn Reitern: Zeiten & Arbeitskosten liegt unter Kalkulation, Stangenbild und "
              "Auswertung unter Schnittplan ([[optimieren]]); Übersicht zeigt den Preisaufbau Schritt für Schritt bis "
              "zum Verkaufspreis, Gruppen per Klick aufklappbar; Status, Optimierung und Kalkulation prüfen Positionen "
              "mit einer gemeinsamen Prüffunktion (ungültige Stückzahl mit Nachkommastellen jetzt FEHLER im Status)."],
    ["0.7.0", "Verbesserungen aus dem Prüfbericht: Warnungen bei Satz mit ungleicher Anzahl Sätze, nicht erkannten "
              "Gewinden und negativen Werten; Hinweis zu Staffelpreisen im Angebots-PDF (Kasten); Angebots-PDF schreibt "
              "alle Preisgrundlagen fest und zeigt Abweichungen vom verschickten Stand ([[preise_festschreiben]]); "
              "„Prüfen vor Freigabe“ in der Übersicht; Status gleich nach der Positionsnummer; Kalkulationswerte zu "
              "Beginn zugeklappt; Vorgang (Entwurf, Verschickt, Beauftragt, Abgelehnt), Gültig bis und Filter in der "
              "Angebotsliste ([[angebote]]); Optimierung großer Angebote im Hintergrund mit Abbruch und etwa dreimal "
              "schneller; Herkunft des Materialpreises im Tooltip ([[meterpreis]]); Gewinde aus der Liste im Dialog "
              "Zusatzarbeiten; Fehlerprotokoll Daten/Protokoll/fehler.log. Android-App und Handy-Export entfernt."],
    ["0.6.38", "Datei → Stammdaten fürs Handy exportieren …: Stammdaten und Einstellungen als Datei für die "
               "Android-App (Testversion), dort nur zum Ansehen und für den Stangenrechner ([[datensicherung]])."],
    ["0.6.37", "Mehr Doppelklick: Status führt zur Lösung (Dialog oder Zelle zum Eintragen), Schneidweg/Einstiche/"
               "STEP-Werte öffnen den Schneidweg-Rechner, Artikel mit 3D die 3D-Ansicht, Schnittplan, Stangenbild und "
               "STEP-Protokoll springen zur Position, Kunde im Angebotskopf öffnet den Kunden, Kundenliste zeigt die "
               "Angebote des Kunden ([[doppelklick]])."],
    ["0.6.36", "STEP-Import erkennt Senkungen und Flowdrill (Fließlochbohrungen). Gewinde, Senkungen und Flowdrill "
               "werden per Doppelklick auf die Position im Fenster Bohrungen prüfen bestätigt oder abgelehnt; Senk-Ø "
               "auf Wunsch als Gravur, Flowdrill als Gravur oder Loch Ø0,5 ([[bohrungen_pruefen]])."],
    ["0.6.35", "Materialanfrage: Zuschnitt der 12-m-Stange je Zeile („geschnitten auf …“, abwählbar), Anforderungen "
               "je Werkstoff zum Ankreuzen (Prüfbescheinigung, Herkunft EU, Maßtoleranzen), Betreff und Text als "
               "Vorlage in den Einstellungen, Signatur aus Outlook bzw. eigene Signatur ([[materialanfrage]])."],
    ["0.6.34", "Frachtkosten, Zukauf und Dialoge mit kurzen Hilfetexten (ⓘ mehr, wie [[stammdaten]]); Zukauf-Formular "
               "mit Abschnitten zum Auf- und Zuklappen ([[zukauf]])."],
    ["0.6.33", "Einstellungen übersichtlicher: Hilfetexte kurz mit ⓘ mehr oder nur als Tooltip (Einstellung), "
               "Prüfung OK grau statt grün, Filter „Nur Fehler und Warnungen“ ([[stammdaten]]); Vorgaben als "
               "Karten, bei breitem Fenster zweispaltig ([[vorgaben]])."],
    ["0.6.32", "Startseite als Übersicht (Neues Angebot, zuletzt bearbeitete Angebote, Stammdaten, Sicherung); "
               "Angebotsliste mit farbigem Status und Verkaufspreis ([[angebote]])."],
    ["0.6.31", "Angebot übersichtlicher: Übersicht rechts über die ganze Höhe, Angebotskopf und Fracht klappen auf "
               "eine Zeile zu ([[angebot]]); Kalkulation ohne leere Spalten mit 2 Nachkommastellen "
               "([[kalkulation]]), Schnittplan zeigt Gleiches einmal und gleich die erste Stange, Auswertung "
               "„Alle Teile eingeplant“."],
    ["0.6.30", "Einheitliches Aussehen wie die PDFs (dunkelblaue Akzente, Reiter, Tabellenköpfe mit Linie, "
               "Zebra-Zeilen); Angebot passt auf 1366-px-Bildschirme ([[ausgabe]]); Spaltenköpfe nicht mehr "
               "abgeschnitten, Staffel-Kostentabelle mit lesbarem Zeilenabstand, Nachkalkulation zeigt alle "
               "Stangengruppen."],
    ["0.6.29", "Schneidweg-Rechner: <b>maßstäbliche Skizze</b> mit Draufsicht, Seitenansicht, Ansicht von A und "
               "<b>Abwicklung</b> für alle Profilformen, Bemaßung, Zoom; Konturen anklicken (Zeile wird markiert) "
               "und mit der Maus verschieben. Neu je Kontur: Seite bzw. Winkel, Versatz quer und Abstand für Muster; "
               "neue Konturarten Senkung und Ausklinkung am Ende; Vorlagen speichern und laden, Konturen aus einer "
               "anderen Position kopieren. Der STEP-Import legt die gemessenen Konturen im Rechner ab: sie erscheinen "
               "in Tabelle und Skizze und lassen sich bearbeiten ([[schneidweg_rechner]])."],
    ["0.6.28", "Zeichnungen je Position wieder entfernt (Spalte, Ziehen von Dateien auf eine Position, automatisches "
               "Anhängen der STEP-Datei). Bereits in den Ordner des Angebots kopierte Zeichnungen löscht das Programm "
               "beim ersten Start einmalig; andere Dateien im Ordner bleiben. Die "
               "Materialanfrage per Outlook bleibt, ohne Zeichnungsanhang ([[materialanfrage]])."],
    ["0.6.27", "Reiter Kunden: <b>CSV exportieren</b> und <b>CSV importieren …</b> mit Vorschau, Prüfung, Wahl "
               "„nur neue anlegen“ und Datensicherung vorher ([[kunden_csv]])."],
    ["0.6.26", "STEP-Import von Baugruppen: im Prüfdialog steht eine Datei mit mehreren Teilen als Baugruppe, die "
               "3D-Ansicht zeigt sie zusammengebaut (Lage aus der STEP, gleiche Teile gleiche Farbe), und sie wird "
               "standardmäßig ein Satz (Sätze = 1) ([[step]])."],
    ["0.6.25", "Frachtzonen: <b>Auf Standard zurücksetzen …</b> stellt die Standardzonen und PLZ-Zuordnungen der "
               "Richtwerte wieder her, mit Rückfrage und Datensicherung vorher ([[fracht_zonen_standard]])."],
    ["0.6.24", "Schnittplan, Stangenbild und Werkstattpapiere zeigen Drehung, Schweißnaht und ineinanderliegende "
               "Gehrungen (schräge Kanten), die Auswertung den Vergleich ohne Drehen ([[optimieren]])."],
    ["0.6.23", "Optimierung legt Gehrungen ineinander: Teile werden um die eigene Achse gedreht, nie gewendet; feste "
               "oder unbekannte Schweißnaht sperrt die Drehung ([[optimieren]], [[schweissnaht]])."],
    ["0.6.22", "Gehrungen mit Richtung: der STEP-Import misst, an welcher Seite ein schräges Ende am längsten ist "
               "([[step_messung]]), im Schneidweg-Rechner wird sie gewählt ([[schneidweg_rechner]]). Grundlage für "
               "das Ineinanderlegen von Gehrungen in der Optimierung."],
    ["0.6.21", "Schweißnaht je Position: Vorgabe (keine, feste Position, unbekannt), Winkel am Querschnitt (Blick von "
               "Ende A, 0° oben, 90° rechts), Querschnittslage bei Rechteckrohr, Breit- oder Schmalseite; Profil mit "
               "<i>Naht der Lieferstange</i> und Prüfung im Status ([[schweissnaht]])."],
    ["0.6.20", "Bedienungsanleitung neu gegliedert: Teil A Erste Schritte mit neuem Schnellstart in 10 Schritten "
               "([[schnellstart]]), Teil B Ein Angebot rechnen (jetzt bis zur Nachkalkulation), Teil C Einrichten und "
               "pflegen, Anhang; jedes Kapitel beginnt mit dem Kasten <i>Wofür / Wo im Programm</i>. Aussehen wie das "
               "Angebots-PDF (dunkelblau, ohne Gitterlinien). Ergänzt: Spalten der Zukauf-CSV ([[zukauf_csv]])."],
    ["0.6.19", "Schneiddaten: neue Rohr-Richtwerte für die Faserlaser (dünne Wände höchstens 8.000 mm/min, Stahl mit "
               "N₂ bis 4 mm, T11 erst ab 3 mm schneller als LT7); unveränderte Richtwert-Zeilen älterer Dateien "
               "werden einmalig angepasst ([[stammdaten]]). Konturklassen zählen zusätzlich nach Hüllmaß ÷ "
               "Wandstärke (klein bis 3 ×, mittel bis 8 × Wand, je Maschine änderbar), die strengere Klasse gilt; "
               "Kontur kleiner als 0,7 × Wand gibt eine Warnung (ggf. nur gravieren und aufbohren) ([[konturklassen]])."],
    ["0.6.18", "Schneiddaten: Schaltfläche <i>Auf Standard zurücksetzen …</i> stellt für eine Maschine oder alle "
              "(T03, T11, LT7) nach Sicherheitsabfrage die mitgelieferten Richtwerte wieder her "
              "([[schneiddaten_standard]])."],
    ["0.6.17", "Werkstattpapiere, Kalkulation und Nachkalkulation im Design des Angebots ([[ausgabe]]): Firmenname, "
              "kleines Logo, Listen ohne Gitter. Werkstattpapiere mit Kästchen zum Abhaken und fetter Kopfzeile je "
              "Stangenmuster; Kalkulation mit Kennzahlen oben und ohne Kostenarten mit 0,00 €; Nachkalkulation mit "
              "Kennzahlen und farbigen Abweichungen (rot = teurer, grün = günstiger)."],
    ["0.6.16", "Angebots-PDF moderner: ohne Gitterlinien, Briefkopf mit Firmenlogo (neue Einstellung <i>Firmenlogo</i>), "
              "Anschrift links und Angebotsdaten rechts, Summenblock mit Gesamtbetrag, Konditionen zeilenweise. "
              "Staffelpreise stehen jetzt in ihrer Position („Ab 50 Stk. je“) statt als eigene Tabelle; einmalige "
              "Rüstkosten sind im Stufenpreis enthalten ([[ausgabe]], [[staffeln]])."],
    ["0.6.15", "Lieferlängen: Die Restlänge einer zugeschnittenen 12-m-Stange kommt an die letzte Stange (bis zur "
              "Beladelänge), das spart einen Sägeschnitt; sonst ist sie Abfall. Der Vergleich öffnet sich groß über den "
              "Knopf <i>12-m-Lösung ansehen …</i> im Reiter Auswertung, den es nur bei einer sinnvollen Lösung gibt. "
              "Händler-Mehrlänge im Materialpreis (Einstellungen, Vorgabe +50 mm je Stange bis 6,5 m, +100 mm "
              "darüber), nicht in der Längenplanung. Neue Einstellung <i>Puffer je "
              "zugeschnittener Stange</i> (Vorgabe 50 mm): Zuschnitte nicht mehr auf den Millimeter genau. Material "
              "zählt weiter die ganzen Lieferstangen, nach Länge auf alle Teile verteilt ([[lieferlaengen]])."],
    ["0.6.14", "Spaltenbreite und Zeilenhöhe automatisch in allen Tabellen: Spalten passend zum Inhalt (Höchstbreite), "
              "lange Texte umgebrochen bis drei Zeilen, kurze Zeilen bleiben einzeilig; von Hand gezogene Spalten "
              "bleiben ([[angebot]])."],
    ["0.6.13", "Maschinen: neues Feld <i>Min. Stangenlänge Zuschnitt</i> (Vorgabe 2.500 mm, auch für vorhandene "
              "Maschinen). Beim Zuschnitt einer 12-m-Stange wird keine Stange kürzer, damit die automatische "
              "Stangenladung sie nimmt; eine kürzere wird verlängert, der Mehrbedarf ist Verschnitt ([[lieferlaengen]])."],
    ["0.6.12", "Windows-Tastenkürzel: Strg+Z/Strg+Y (Rückgängig/Wiederholen im Angebot, bis 100 Schritte), "
              "Strg+C/V/X für Zellen und Blöcke aus Excel, Entf löscht mit Rückfrage, Strg+N, Strg+F, Strg+S, Strg+P, "
              "Strg+I, F5, F9, Strg+W, Strg+Tab, Strg+Bild↓/↑; neue Menüs Bearbeiten und Ansicht, "
              "<i>Hilfe → Tastenkürzel …</i> ([[rueckgaengig]], [[tastenkuerzel]])."],
    ["0.6.11", "Lieferlängen: Schnittplan, Stangenbild und Werkstattpapiere zeigen zugeschnittene 12-m-Stangen als "
              "ihre Stücke (eigene Stangen mit Endbeschnitt und Greiferrest), ohne den Zuschnitt; gerechnet wird weiter "
              "mit den 12-m-Stangen ([[lieferlaengen]])."],
    ["0.6.10", "Zeichnungen je Position (seit 0.6.28 wieder entfernt) und <b>Material per Outlook anfragen</b>: Stangenbedarf aus der "
              "Optimierung, Lieferant und E-Mail-Adresse, gesendet wird nur in Outlook ([[materialanfrage]])."],
    ["0.6.9", "Frachtkosten: <b>Richtwerte laden</b> für den Palettenversand (Marktpreise 10/2026 + 10 % Puffer, "
              "Maut und Diesel enthalten, Zonen nach Entfernung vom Versandort, schwere Paletten, Langgut, Inseln; "
              "[[fracht_richtwerte]]). Automatische Fracht übernimmt die volle PLZ des Kunden."],
    ["0.6.8", "Online-Update: erscheint zwischen Suche und Update eine noch neuere Version, nimmt das Programm diese "
              "statt mit <i>HTTP Error 404</i> abzubrechen; die Pakete des vorigen Stands bleiben länger liegen "
              "([[updates]])."],
    ["0.6.7", "Übersicht im Angebot ohne die Kennzahlen Gesamtlänge und Stangen, weil diese Summen über "
              "verschiedene Abmessungen nicht aussagekräftig sind. Stangen je Abmessung zeigt das Stangenbild."],
    ["0.6.6", "Schneidweg-Rechner ausgebaut: Gehrung bei allen Profilen über Höhe oder Breite, Ausklinkung "
              "(Sattelschnitt) auf ein Rundrohr, Polygon aus Koordinaten, Skizze mit Lage der Konturen, "
              "Gewinde-Vorschlag aus den Bohrungen ([[schneidweg_rechner]])."],
    ["0.6.5", "Mindestpreis: gilt immer aus den Einstellungen für alle Angebote, auch ältere (dort stand bisher 0 €), "
              "und wird bei jeder Änderung geprüft; im Angebot nicht mehr änderbar ([[mindestpreis]]). Zuschlag "
              "Material und Zuschlag Fertigung ebenso nur noch in den Einstellungen, dort einmalig auf 0 % gesetzt."],
    ["0.6.4", "Vorschub Gravur der Richtwerte auf 3.000 mm/min gesenkt (bisher Faser 15.000, CO₂ 10.000); ältere "
              "Datendateien werden einmalig angepasst, von Hand geänderte Werte bleiben ([[stammdaten]])."],
    ["0.6.3", "Schneidweg-Rechner für Teile ohne STEP-Datei: Gehrungen, Bohrungen, Langlöcher, Rechtecke, Schlitze "
              "und sonstige Konturen eingeben, Schneidweg, Einstiche, Konturklassen und Schneidzeit sofort sehen und "
              "in die Position übernehmen (Rechtsklick auf die Position, [[schneidweg_rechner]])."],
    ["0.6.2", "Kundenmaterial: Spalte <i>Material</i> je Position (Eigenmaterial / Kunde beigestellt), Vorgabe im "
              "Angebotskopf, eigene Stangengruppe ohne Materialkosten, optional Handling je kg, Hinweis mit "
              "Stangenbedarf im Angebot ([[kundenmaterial]])."],
    ["0.6.1", "Angebot: Kalkulationswerte, die von den Einstellungen abweichen, sind gelb markiert und aufgelistet "
              "(auch Stundensätze), Preisänderung nach jeder Änderung in der Statuszeile, <i>Vorgaben aus "
              "Einstellungen</i> nennt jede Änderung ([[angebot]])."],
    ["0.6.0", "Angebot: eigene <b>Lieferzeit</b> je Angebot (Arbeitstage, Wochen, KW, Datum oder Text, [[lieferzeit]]), "
              "<b>Ihre Anfrage / Zeichen</b> im Kopf und im PDF, <b>Mindestpreis</b> 200 € netto: Stückpreise "
              "werden anteilig angehoben, Hinweis „Mindestauftragswert“ ([[mindestpreis]])."],
    ["0.5.17", "Angebot: Der Angebotstext jeder Position steht zeilenweise (Profil, Länge, Material, Oberfläche, je "
               "Zusatzarbeit und Zukaufteil eine Zeile <i>inkl. …</i>) statt hintereinander ([[ausgabe]])."],
    ["0.5.16", "Programm und Setup sind mit dem eigenen Zertifikat <i>Patrick Brundiers</i> signiert; neue Datei "
               "<i>Windows-Vertrauen-einrichten.cmd</i> (ohne Adminrechte) gibt Setup/ZIP frei und trägt das Zertifikat "
               "ein, Anleitung zu „Zulassen“ vor dem Entpacken ([[windows_warnungen]], [[windows_vertrauen]])."],
    ["0.5.15", "Angebot: Spalte <i>Materialpreis [€/m]</i> zeigt den berechneten Meterpreis grau und lässt ihn wie die "
               "Schneidzeit günstiger oder teurer überschreiben ([[meterpreis]])."],
    ["0.5.14", "Lieferlängen: 6-m- gegen 12-m-Stangen vergleichen, 12 m nur als vom Lieferanten geschnittene "
               "Werkstücke bis zur Beladelänge, Übernahme per Klick, Staffeln wählen selbst ([[lieferlaengen]])."],
    ["0.5.13", "Maschinen T03 (Trumpf, CO₂ 3,2 kW), T11 (Trumpf, Faser 4 kW) und LT7 (Adige, Faser 3 kW) statt RL-1/RL-2, "
               "neue Schneiddaten-Richtwerte je Laser, Prüfspalte warnt bei unplausiblen Vorschüben; beim Umbenennen "
               "einer Maschine ziehen Angebote und Standard-Maschine mit ([[stammdaten]])."],
    ["0.5.12", "Schneidzeit mit der größten Wandstärke (neues Feld <i>Wandstärke max.</i> bei den Profilen, "
               "Normprofile mit der Flanschdicke) und mehrere Einstiche je Anfangs-/Endschnitt: I-/H-Träger und "
               "U-Profil 4, T-Profil 2 ([[optimieren]])."],
    ["0.5.11", "Einkaufspreis fehlender Zukaufteile direkt im Angebot eintragen (<i>Zukaufteile … → EK eintragen …</i>), "
               "gespeichert ab der Stückzahl der Position ([[zukauf_positionen]])."],
    ["0.5.10", "Automatische Fracht rechnet nach jeder Änderung am Angebot sofort neu und schreibt den Betrag ins "
               "Feld Frachtkosten ([[fracht_angebot]])."],
    ["0.5.9", "STEP-Import: bei Grenzfällen ist die Art im Prüfdialog wählbar (Flachstahl oder Blech, Profil oder "
              "Kantteil) ([[step]])."],
    ["0.5.8", "Fracht automatisch berechnen mit Ziel-PLZ und Land, zweistellige Postleitzahlen in den Frachtzonen "
              "([[fracht]]). STEP-Import: Standard-Werkstoff für Rohre und Profile, Stückzahl 1 bei Einzelteilen."],
    ["0.5.7", "Konturklassen: Konturliste je Position, Neu-Einteilung, Enden nach Hüllmaß ([[konturklassen]])."],
    ["0.5.6", "Konturklassen: Zeitanteile je Klasse, Warnung bei widersprüchlichen Konturwerten."],
    ["0.5.4 – 0.5.5", "Bleche aus dem STEP-Import werden eigene Zukaufteil-Positionen ([[zukauf_positionen]])."],
    ["0.5.3", "Online-Update ohne Anmeldung aus einem öffentlichen Update-Verzeichnis ([[updates]]); Blechartikel "
              "mit Maßen, Werkstoff und fehlendem Einkaufspreis ([[blechartikel]])."],
    ["0.5.2", "STEP-Import erkennt I-/H-Träger und T-Profile."],
    ["0.5.1", "STEP-Import erkennt Bleche und grenzt sie vom Flachstahl ab ([[bleche]])."],
    ["0.5.0", "Preise je Angebot festschreiben ([[preise_festschreiben]]), Schnittmuster-Optimierung, "
              "kaufmännische Rundung im Angebot."],
]
