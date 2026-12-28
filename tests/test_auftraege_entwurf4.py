"""Entwurf 4, UI-M4 (Freigabe Patrick 28.12.2026, Konzept 5.4): Aufträge auf einen Blick.

K1 auftraege.kennzahlen: offen, davon in Produktion, verzögert, diese Woche fällig, Auftragswert offen (nur offene)
K2 Seite Aufträge: vier Kacheln über der Liste mit echten Werten, Auftragswert grün (kennzahl_vk), „Verzögert“ rot
   sobald ein Auftrag verzögert ist
K3 Liste: Auftragswert dezent grün, überschrittener Liefertermin rot
P1 auftrag_produktion.kennzahlen: in Bearbeitung, Problem, wartet, Restzeit (Soll × offener Anteil, Stunden)
P2 Seite Produktion: vier Kacheln mit echten Werten, „Problem / Klärung“ rot sobald ein Problem gemeldet ist
R1 Seite Rahmenaufträge (UI-M5): vier Kacheln statt Textzeile, Volumen grün, „Abrufe überfällig“ rot sobald > 0

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_auftraege_entwurf4.py
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import auftraege as au, auftrag_produktion as pr, design, stil  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

app = QApplication.instance() or QApplication([])
fehler = []


def pruefe(bed, text):
    print(("OK     " if bed else "FEHLER ") + text)
    if not bed:
        fehler.append(text)


# K1 ------------------------------------------------------------------------------------------------------------
heute = "2026-12-28"          # Montag
z = [dict(status=au.NEU, verzoegert=False, liefertermin="2026-12-30", wert=1000.0),
     dict(status=au.PRODUKTION, verzoegert=True, liefertermin="2026-12-20", wert=500.5),
     dict(status=au.PRODUKTION, verzoegert=False, liefertermin="2027-01-15", wert=200.0),
     dict(status=au.AUSGELIEFERT, verzoegert=False, liefertermin="2026-12-29", wert=9999.0)]
k = au.kennzahlen(z, heute)
pruefe(k == dict(offen=3, produktion=2, verzoegert=1, woche=1, wert_offen=1700.5), f"K1 Kennzahlen {k}")
pruefe(au.kennzahlen([], heute) == dict(offen=0, produktion=0, verzoegert=0, woche=0, wert_offen=0),
       "K1 ohne Aufträge alles 0")

# K2/K3 ---------------------------------------------------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
db.einstellung_setzen("benutzer_kuerzel", "PB")
from rohrlaser.fenster import Hauptfenster  # noqa: E402
f = Hauptfenster(db, tmp, stumm=True)
i = db.angebot_neu(dict(nummer="2026-97001", kunde="Becker GmbH", kundennr="10023"))
gestern = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
uid = au.uebernehmen(db, [i], kopf=dict(liefertermin=gestern, projekt="Gestell"))
from rohrlaser.auftraege_seite import KACHELN, AuftraegeSeite  # noqa: E402
s = AuftraegeSeite(f)
s.neu_laden()
pruefe([x[0] for x in KACHELN] == list(s.kacheln) == ["offen", "verzoegert", "woche", "wert"], "K2 vier Kacheln")
pruefe(s.kacheln["offen"].wert.text() == "1" and "in Produktion" in s.kacheln["offen"].unter.text(),
       f"K2 offene Aufträge {s.kacheln['offen'].wert.text()}")
pruefe(s.kacheln["verzoegert"].wert.text() == "1" and s.kacheln["verzoegert"].wert.property("vorzeichen") == "minus",
       "K2 verzögerter Auftrag: Kachel rot")
pruefe(s.kacheln["wert"].objectName() == "kennzahl_vk" and s.kacheln["wert"].wert.text().endswith("€"),
       "K2 Auftragswert offen als grüne Kachel")
pruefe(s.tabelle.rowCount() == 1, "K3 ein Auftrag in der Liste")
if s.tabelle.rowCount():
    pruefe(s.tabelle.item(0, 5).foreground().color() == stil.farbe(design.VK_TEXT), "K3 Auftragswert grün")
    pruefe(s.tabelle.item(0, 4).foreground().color() == stil.farbe(design.MINUS_TEXT), "K3 Liefertermin rot")
au.status_setzen(db, uid, au.ABGESCHLOSSEN)
s.neu_laden()
pruefe(s.kacheln["offen"].wert.text() == "0" and s.kacheln["verzoegert"].wert.property("vorzeichen") == "",
       "K2 nach Abschluss: 0 offen, Kachel Verzögert nicht mehr rot")

# P1 ------------------------------------------------------------------------------------------------------------
ag = [dict(status=pr.LAEUFT, sollzeit=120, fortschritt=0.5), dict(status=pr.GESTOERT, sollzeit=60, fortschritt=0),
      dict(status=pr.EINGEPLANT, sollzeit=30, fortschritt=0), dict(status=pr.PAUSE, sollzeit=0, fortschritt=0),
      dict(status=pr.FERTIG, sollzeit=600, fortschritt=1)]
k = pr.kennzahlen(ag)
pruefe(k == dict(laeuft=1, problem=1, wartet=2, rest_h=2.5), f"P1 Kennzahlen Produktion {k}")

# P2 ------------------------------------------------------------------------------------------------------------
from rohrlaser import auftrag_av as av  # noqa: E402
import beispiel_angebot  # noqa: E402
i2 = beispiel_angebot.anlegen(db)
u2 = au.uebernehmen(db, [i2])
f.auftrag_zeigen(u2)
f.auftraege.av.vorschlaege_uebernehmen()
av.freigeben(db, u2, "Test Entwurf 4: Sonderfreigabe der AV")
from rohrlaser.produktion_seite import KACHELN as PK, ProduktionSeite  # noqa: E402
ps = ProduktionSeite(f)
ps.neu_laden()
pruefe([x[0] for x in PK] == list(ps.kacheln) and ps.alle, f"P2 vier Kacheln, {len(ps.alle)} Arbeitsgänge")
pruefe(ps.kacheln["wartet"].wert.text() == str(pr.kennzahlen(ps.alle)["wartet"]) != "0"
       and ps.kacheln["rest"].wert.text().endswith(" h"), "P2 Werte aus den echten Arbeitsgängen")
z0 = ps.alle[0]
pr.rueckmelden(db, z0["auftrag"], z0["position"], z0["ag"], pr.PROBLEM, grund="Material fehlt")
ps.neu_laden()
pruefe(ps.kacheln["problem"].wert.text() == "1" and ps.kacheln["problem"].wert.property("vorzeichen") == "minus",
       "P2 Problem gemeldet: Kachel rot")

# R1 ------------------------------------------------------------------------------------------------------------
from rohrlaser import rahmen_seite, rahmenauftrag as ra  # noqa: E402
rs = rahmen_seite.RahmenSeite(f)
rs.neu_laden()
pruefe(list(rs.kacheln) == [x[0] for x in rahmen_seite.KACHELN] and rs.kacheln["aktiv"].wert.text() == "0"
       and rs.kacheln["volumen"].objectName() == "kennzahl_vk", "R1 vier Kacheln, Volumen als grüne Kachel")
alt_summen = ra.summen
ra.summen = lambda z: dict(alt_summen(z), ueberfaellig=2, rot=1)
try:
    rs.neu_laden()
finally:
    ra.summen = alt_summen
pruefe(rs.kacheln["ueberfaellig"].wert.text() == "2" and rs.kacheln["ueberfaellig"].wert.property("vorzeichen") == "minus"
       and "1 rot" in rs.kacheln["ueberfaellig"].unter.text(), "R1 überfällige Abrufe: Kachel rot, Ampel darunter")
rs.neu_laden()
pruefe(rs.kacheln["ueberfaellig"].wert.property("vorzeichen") == "", "R1 ohne überfällige Abrufe nicht rot")

print(f"\n{len(fehler)} Fehler" if fehler else "\nAlles in Ordnung.")
import qt_beenden  # noqa: E402
qt_beenden.beenden(1 if fehler else 0)
