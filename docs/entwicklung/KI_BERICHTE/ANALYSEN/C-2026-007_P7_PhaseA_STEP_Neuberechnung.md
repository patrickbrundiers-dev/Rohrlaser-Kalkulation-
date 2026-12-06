# C-2026-007 P7 – Technisch korrekte STEP-Neuberechnung für Alternativpositionen

**Phase A: Analyse und Plan** · Stand 06.12.2026 · Grundlage: main 0.9.668 (P1–P5 gemergt) + P6 (#846)
**Status:** wartet auf Freigabe durch Patrick. Vorher wird kein Code geändert.

## 1. Kurzfassung

Heute rechnet die Vorschau „Ausführungen durchspielen“ bei einer anderen Wandstärke mit gleichem Außenmaß
mit den **Konturen, Enden und Konturklassen der Hauptposition** weiter. Die gespeicherte Alternative rechnet
dagegen nach dem Speichern über `profil_gewechselt` die Enden und Konturen für die neue Wand nach. Daraus folgt:
**Vorschaupreis ≠ gespeicherter Preis**, sobald die Wand wechselt. Beim Werkstoffwechsel rechnet keiner der beiden
Wege die Geometriefelder nach. Das betrifft zum Beispiel den Außenradius: Aluminium ohne Radius im Angebot hat
r = 0, also eine andere Schnittlänge an Enden und Kanten. Vorschau und gespeicherte Alternative sind hier zwar
gleich, aber beide technisch falsch.

Empfehlung: Eine **reine Rechenfunktion ohne Datenbank und ohne Qt** baut die technischen Felder einer Ausführung
aus der STEP-Messung neu auf. Vorschau, Erstellen/Ändern einer Alternative und der bisherige Fensterweg
`profil_gewechselt` nutzen alle drei dieselbe Funktion. Dadurch ist die Vorschau gleich dem gespeicherten Ergebnis
**per Bauart**, und ein Test prüft das bitgleich samt Prüfsumme.

## 2. Antworten auf die sieben Fragen

**1. Wie wird die Wandstärke aus der STEP bestimmt?**
Die Messung (`step.py`) misst den Querschnitt und schreibt `wandstaerke` (Fallback `_wand(m)`). In jede Kontur und jedes
Ende schreibt sie `messprofil = "Form|a|b|Wand"` (`schneidweg.messprofil_text`). Damit weiß jede gemessene Länge,
auf welchem Querschnitt sie entstand. Die Position selbst rechnet danach nur noch mit dem **Profil der Stammdaten**:
`rechnen.wand_position` liefert `wand_schneiden(profil)` für Schneiddaten und Konturklassen, und `_position_werte`
liefert `wand`, `kg_m`, `gewicht`.

**2. Welche Geometrie wird heute kopiert?**
Beim Erstellen einer Alternative wird die ganze Zeile `positionen` kopiert, mit `technik` (Messung, Enden, Konturen),
`schneidweg`, `einstiche`, `a_/b_schnitt`, `a_/b_gerade`, `innen`, `konturen`, `kontur_grenzen`, den Klassen
`klein/mittel/gross_n/_mm` und dem 3D-Netz. Die Vorschau (`alternativen.szenario`) übernimmt dieselben Werte im
Speicher. Ein anderes Außenmaß setzt `geometrie = "nur kalkuliert"`. Bei gleichem Außenmaß ändert sich nichts.

**3. Was wird heute neu berechnet?**
- *Immer, weil live aus Profil und Werkstoff gerechnet*: Metergewicht, Gewicht, Materialpreis, Schneiddaten
  (`rechnen.schneiddaten(maschine, werkstoff, wand)`), Schneidzeit, Einstichzeit, Gas, Stangenplan und Kalkulation.
- *Nur an der gespeicherten Alternative und nur bei einer Profiländerung* (`AlternativenFenster._wand_nachrechnen`
  ruft `profil_gewechselt` auf): die `PROFILWECHSEL_FELDER`, also Enden, Konturen, Konturklassen und Schneidweg, über
  `schneidweg.rechnen`. Bei Winkel/U mit `schenkel_mess` wird zusätzlich die STEP-Datei neu gemessen
  (`_profil_neu_messen`, virtuell mit Stegen), und `technik` und das 3D-Netz werden ersetzt.
- *Nie*: die Geometriefelder bei einem Werkstoffwechsel (Radius), das Volumen virtueller Teile bei einem Wandwechsel
  ohne Neumessung und alles in der Vorschau.

**4. Kann die STEP auf eine andere Wand umgerechnet werden?**
- *Gleiches Außenmaß, geschlossenes Rohr*: Ja, ohne die Datei zu verändern. Die Konturen liegen auf der Außenfläche,
  ihre Lage und Form bleiben 100 % wie in der STEP (Grundregel). Von der Wand hängen nur rechnerische Größen ab:
  Konturklasse (Hüllmaß ÷ Wand), 2D-Länge einer Bohrung im Rundrohr (`dreid.bohrung_2d_rundrohr`), Umrissfaktor
  (`umriss_2d_faktor`), Innenfase 3D und Gehrungs- und 3D-Enden (`ende_neu`). All das rechnet `schneidweg` heute
  schon exakt über `kontur_umstellen` und `ende_neu`, wenn `messprofil` und das Profil voneinander abweichen.
- *Winkel/U/C aus der Messung*: Ja, über eine echte Neumessung der STEP mit dem Zielprofil
  (`step.stege_ziel` + virtuelle Messung). Das dauert Sekunden je Teil.
- *Anderes Außenmaß*: Nein, nicht ohne die Geometrie zu skalieren oder zu verschieben, und das ist verboten. Die
  Ausführung bleibt deshalb „nur kalkuliert“ und wird deutlich als technisch nicht aus der STEP berechenbar markiert.

**5. Welche Konturen und Parameter passen sich an?**
Formelkonturen (Bohrung, Langloch, Rechteck, Schlitz, Ausklinkung, Polygon, Senkung, Flowdrill) rechnen mit ihren
Maßen neu. Sonderkonturen und Gravuren mit Umriss werden auf den neuen Querschnitt übertragen; bei gleichem Außenmaß
bleibt der Umriss praktisch identisch. Enden: gerade, Gehrung, zweiachsig, Gegenrohr und 3D-Flächen werden neu
gerechnet. **Nicht übertragbar** ist eine „sonstige Kontur“ ohne Umriss oder ein offenes Profil ohne Neumessung.
Diese Kontur behält ihre gemessene Länge und wird als *prüfen* markiert. Dadurch wird die Ausführung „Mit
unveränderter Geometrie kalkuliert“ und nicht „vollständig“. Schneiddaten, Einstich, Gas und Zeiten folgen
Werkstoff und Wand ohnehin live.

**6. Kann der Abwicklungskern wiederverwendet werden?**
Ja, vollständig. `schneidweg.rechnen`, `aus_position`, `kontur_umstellen`, `ende_neu` und `ende_3d` sind ohne
Datenbank und ohne Qt aufrufbar. Nur `_profil_neu_messen` hängt am Fenster (`self.step_messen`,
`self._virtuell_messen`, `self.db`). Die Messung selbst (`step.uebernehmen`, Messprozess) wird als eingereichte
Funktion übergeben, damit der Kern testbar bleibt.

**7. Wie wird die Vorschau gleich dem gespeicherten Ergebnis?**
Es gibt eine Funktion `technik_neu(haupt, aenderungen, kopf, k, tabellen, messen=None)`. Sie liefert
`felder` (alle `PROFILWECHSEL_FELDER` plus `technik`), `netz`, `zustand` und `hinweise`. Die drei Wege nutzen sie so:
- `szenario()` setzt die Felder im Speicher (Vorschau),
- `alternativen.erstellen()` und `aendern()` schreiben dieselben Felder in **einem** `with self.con`,
- `profil_gewechselt()` im Angebotsfenster schreibt die Felder für normale Positionen.
Danach rechnen Vorschau und gespeicherte Alternative mit identischen Eingaben über denselben Austauschlauf
(`rechnen_alternative`). Die Prüfsumme (`kennung`) ist damit dieselbe. Test: Vorschau → Übernehmen → gespeicherter
Preis, Bausteine und Kennung sind bitgleich.

## 3. Betroffene Module

| Modul | Änderung |
|---|---|
| `alternativen_technik.py` (neu, ohne Qt/DB) | `technik_neu()`, Zustände, Zwischenspeicher |
| `alternativen.py` | `szenario`, `erstellen`, `aendern` nutzen `technik_neu`; Zustand in `alt_ergebnis`/Hinweis |
| `angebot_fenster.py` | `profil_gewechselt`/`_profil_neu_messen` nutzen den Kern (Verhalten unverändert, Test) |
| `alternativen_dialog.py` | `_wand_nachrechnen` entfällt (Kern rechnet beim Speichern); Spalte/Anzeige „Technik“ in Liste und Was-wäre-wenn, Knopf „Neu berechnen“ |
| `schneidweg.py` | keine fachliche Änderung; höchstens Hilfsfunktion „welche Konturen nicht übertragbar“ |
| `rechnen.py` | keine Änderung (Schneiddaten, Gewicht und Zeiten rechnen schon live) |
| Tests, Anleitung, neuerungen | 16 Tests, Kapitel Alternativen, Version |

Kein Schemawechsel: Der Zustand steht im vorhandenen JSON `alt_ergebnis` bzw. in `alt_protokoll`.

## 4. Zustände in der Oberfläche

| Zustand | Wann |
|---|---|
| **Vollständig berechnet** | Ausführung ändert nichts an der Geometrie (Menge, Oberfläche …) oder alle Felder wurden exakt neu gerechnet |
| **Geometrie erfolgreich neu aufgebaut** | Wand/Werkstoff geändert und alle Enden/Konturen aus der STEP-Messung neu gerechnet (geschlossene Rohre) bzw. STEP neu gemessen (Winkel/U) |
| **Mit unveränderter Geometrie kalkuliert** | Mindestens eine Kontur ist nicht übertragbar und behält ihre gemessene Länge (markiert) |
| **Technisch nicht berechenbar** | Anderes Außenmaß („nur kalkuliert“), Neumessung fehlgeschlagen oder STEP-Datei fehlt |
| **Neuberechnung erforderlich** | Eingaben (Profil, Werkstoff, Radius im Angebot, Maschine, STEP) seit der letzten Berechnung geändert; erkannt über eine Prüfsumme der Eingaben |

## 5. Risiken

1. **Bestehende gespeicherte Alternativen** mit Wandwechsel haben heute schon nachgerechnete Felder; sie bleiben gleich.
   Alternativen mit Werkstoffwechsel und Radius 0 rechnen künftig anders. Sie werden als „Neuberechnung erforderlich“
   markiert und nicht still geändert; eine verschickte Fassung bleibt bitgleich (P4).
2. **Hauptposition unverändert:** `technik_neu` schreibt nie in die Hauptposition; das prüft ein Test.
3. **Neumessung Winkel/U** braucht den Messprozess (Sekunden). In der Vorschau läuft sie im Hintergrund, mit dem
   Zustand „Neuberechnung erforderlich“ bis zum Ergebnis.
4. **Fensterweg `profil_gewechselt`** wird auf den Kern umgestellt. Ein Regressionstest vergleicht die Felder vorher
   und nachher bitgleich an den vorhandenen Test-STEPs.
5. **Grundregel Konturen:** Es werden nur Längen und Klassen gerechnet. Lage und Umriss auf der Außenfläche bleiben
   gleich, und ein Test vergleicht die Konturlagen.

## 6. Leistung

- Geschlossene Rohre: Die Neuberechnung ist reine Formelrechnung (`schneidweg.rechnen`), erwartet im Bereich
  Millisekunden je Ausführung (wird in Phase B gemessen). Ziel: 5 Ausführungen in der Vorschau < 1 s zusätzlich.
- Zwischenspeicher im Speicher je (Hash `technik`, Profil, Werkstoff, Radius, Maschine). Neumessungen von Winkel/U
  liegen auf der Platte je (SHA-256 STEP, Körper, Zielprofil). Eine zweite Vorschau oder das Übernehmen misst nicht
  erneut.
- Messung im Test: Durchspielen mit 5 Ausführungen vorher/nachher, in der Laufzeittabelle des PR.

## 7. Plan Phase B (nach Freigabe)

| Paket | Inhalt |
|---|---|
| P7-1 | Kern `alternativen_technik.technik_neu` + Zustände + Zwischenspeicher; Tests 1–8 |
| P7-2 | `szenario`/`erstellen`/`aendern` und `profil_gewechselt` auf den Kern; Werkstoffwechsel löst Neuberechnung aus; Tests 9–13 (bitgleich Vorschau = gespeichert, Prüfsumme) |
| P7-3 | Oberfläche: Zustandsspalte in Liste und Was-wäre-wenn, Hinweistexte, Knopf „Neu berechnen“; Neumessung im Hintergrund; Tests 14–16, Vorher-Nachher-Bilder |
| P7-4 | Laufzeitmessung, Anleitung, KI-Review (Copilot), Version |

Ein PR (P7-1 bis P7-4 zusammen, Zweig `claude/project-thread-ntiewr-p7`), Entwurf, Merge nur mit Patricks Karte.

### Testplan (16 Tests, wie im Auftrag)

1. Wand 2 → 3 mm, gleiches Außenmaß, Rechteckrohr: Konturklassen neu (Faktor × Wand)
2. Rundrohrbohrung 2D-Länge mit neuer Wand (`bohrung_2d_rundrohr`)
3. Gehrungsende neu (`ende_neu`), 3D-Ende aus Flächen
4. Werkstoff Stahl → Aluminium ohne Radius: r = 0, Schnittlänge neu
5. Werkstoff: Dichte, Gewicht, Materialpreis, Schneiddaten, Schneidzeit, Gas neu
6. Konturlage/Umriss auf der Außenfläche unverändert (Grundregel)
7. Nicht übertragbare Kontur → „Mit unveränderter Geometrie kalkuliert“, Kontur markiert
8. Anderes Außenmaß → „Technisch nicht berechenbar“, keine Skalierung
9. Vorschaupreis = gespeicherter Preis (Wandwechsel), bitgleich
10. dito Werkstoffwechsel
11. Prüfsumme (`kennung`) Vorschau = gespeichert
12. Hauptposition und ihre STEP-Datei unverändert
13. `profil_gewechselt` im Fenster: Felder vor/nach Umbau bitgleich
14. Winkel/U: Neumessung mit Stegen, Zustand „neu aufgebaut“, Zwischenspeicher trifft beim zweiten Mal
15. „Neuberechnung erforderlich“ nach Änderung des Radius im Angebot
16. Leistung: 5 Ausführungen ohne Neumessung < 1 s zusätzlich

## 8. Entscheidungen für Patrick

- **E11 Wandwechsel bei gleichem Außenmaß, geschlossene Rohre:** *(a, empfohlen)* Konturen bleiben 100 % wie in der STEP.
  Längen, Klassen und Enden werden exakt aus der Messung für die neue Wand gerechnet (Zustand „neu aufgebaut“), ohne
  den Volumenkörper neu zu bauen. *(b)* Zusätzlich den Volumenkörper mit versetzter Innenfläche neu erzeugen und
  messen. Das ist langsamer (Sekunden je Teil) und bringt für den Schnitt keinen anderen Wert.
- **E12 Anderes Außenmaß:** *(a, empfohlen)* Die Ausführung wird gerechnet, aber als „Technisch nicht berechenbar“
  markiert (Konturen der STEP nur kalkuliert), so wie heute „nur kalkuliert“. *(b)* Die Ausführung wird gesperrt.
- **E13 Neumessung in der Vorschau:** *(a, empfohlen)* Die Neumessung läuft im Hintergrund, und die Zeile zeigt bis
  dahin „Neuberechnung erforderlich“. *(b)* Die Vorschau wartet, bis die Messung fertig ist.
- **E14 Bestehende Alternativen mit Werkstoffwechsel:** *(a, empfohlen)* Sie werden als „Neuberechnung erforderlich“
  markiert, und neu gerechnet wird beim nächsten Öffnen oder per Knopf. *(b)* Sie werden beim Update still neu
  gerechnet.
