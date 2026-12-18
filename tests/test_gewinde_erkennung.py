"""Gewindeerkennung deutlich verbessern, Pakete G0 bis G2 (Plan Patrick 18.12.2026, Freigabe „Alle Empfehlungen“):
- G1: Kern-Ø D1 nur noch ± 0,02 mm (Einstellung step_tol_d1): Ø6,6 (Durchgang M6) ist kein M8 mehr, Ø6,65 (CAD-D1)
  bleibt M8; Kernloch, das zugleich Durchgangsloch ist (Ø12 = M14 / Durchgang M10 grob), wird doppeldeutig und von
  „Alle bestätigen“ ausgelassen; bestehende Bohrbilder rechnen unverändert (groesse, laser_d)
- G2: Gewinde geprüft gegen die Bohrungen (gewinde.widersprueche): Pos. 50 aus Angebot 2026-00260 (6xM8 auf Ø6,6)
  meldet sich im Status der Position und im Angebots-Check; passende Gewinde und Positionen ohne STEP nicht
- G0: werkzeuge/gewinde_quote.py zählt Vorschläge alt/neu und Widersprüche aus einer Rechenprobe

Aufruf: python tests/test_gewinde_erkennung.py
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))

from rohrlaser import angebot_check, bohrbild, gewinde, rechnen, step  # noqa: E402

KERN = list(bohrbild.step_kernloch())


def ok(t):
    print("OK    ", t)


# --- G1: D1 enger ---------------------------------------------------------------------------------------------------
assert bohrbild.TOL_D1 == 0.02
assert bohrbild._gewinde(6.6, KERN) == "M8"             # alter Weg (bestehende Bohrbilder) bleibt
assert bohrbild.gewinde_neu(6.6, KERN) is None          # neu: Ø6,6 ist kein Kern-Ø D1 von M8 (6,647)
assert bohrbild.gewinde_neu(6.65, KERN) == "M8"         # CAD-Gewindebohrung mit D1 (gerundet 6,65)
assert bohrbild.gewinde_neu(6.8, KERN) == "M8" and bohrbild.gewinde_neu(5.0, KERN) == "M6"
assert bohrbild.gewinde_neu(4.92, KERN) == "M6"         # D1 M6 = 4,917
assert step.gewinde_vorschlag("6.6:6|6.8:8|5.0:6", KERN) == "8xM8; 6xM6"
import step_geometrie as sg  # noqa: E402
assert sg.gewinde_vorschlag({6.6: 2}) == "" and sg.gewinde_vorschlag({6.65: 2}) == "2xM8"
assert bohrbild.groesse(dict(art="Bohrung", d=6.6), KERN) == "M8"      # Anzeige/Rechnung bestehender Zeilen gleich
assert bohrbild.laser_d(dict(art="Bohrung", d=6.6, gewinde="M8"), bohrbild.GEWINDE_SCHNEIDEN, KERN) == 6.6
ok("G1 Kern-Ø D1 ± 0,02: Ø6,6 kein M8-Vorschlag mehr, Ø6,65 bleibt M8, bestehende Bohrbilder unverändert")

# --- G1: Doppelsinn ----------------------------------------------------------------------------------------------------
assert bohrbild.durchgang_zu(6.6) == [("M6", "mittel")] and bohrbild.durchgang_zu(12.0) == [("M10", "grob")]
bild = bohrbild.aus_messung(dict(bohrungen="5.0:4|6.6:6|6.8:8|12.0:2|17.5:1"), KERN)
assert [(z["d"], z["gewinde"], bool(z.get("doppelsinn"))) for z in bild] == [
    (5.0, "M6", False), (6.8, "M8", False), (12.0, "M14", True), (17.5, "M20", True)], bild
z12 = bild[2]
assert "Durchgangsloch für M10 (grob" in z12["doppelsinn"] and bohrbild.doppelt(z12)
assert not bohrbild.doppelt(dict(z12, status=bohrbild.ABGELEHNT))
arten = {(x["art"], x["gewinde"]) for x in bohrbild.deutungen(6.6)}
assert arten == {("Durchgang mittel", "M6")}, arten
assert ("Kern-Ø D1", "M8") in {(x["art"], x["gewinde"]) for x in bohrbild.deutungen(6.65)}
ok("G1 Doppelsinn: Ø12 (M14 / Durchgang M10) und Ø17,5 (M20 / Durchgang M16) doppeldeutig, Deutungen je Ø")

# --- G1: Einstellung ---------------------------------------------------------------------------------------------------
from rohrlaser import step_einstellungen  # noqa: E402
from rohrlaser.stammdaten import EINSTELLUNGEN  # noqa: E402
assert step_einstellungen.TOLERANZEN["step_tol_d1"] == (bohrbild, "TOL_D1", 0.02)
assert any(e.name == "step_tol_d1" for e in EINSTELLUNGEN)


class _Db:
    def __init__(self, werte):
        self.werte = werte

    def einstellung(self, name):
        return self.werte.get(name)


step_einstellungen.anwenden(_Db({"step_tol_d1": 0.05}))
assert bohrbild.TOL_D1 == 0.05 and bohrbild.gewinde_neu(6.6, KERN) == "M8"
step_einstellungen.anwenden(_Db({}))
assert bohrbild.TOL_D1 == 0.02 and bohrbild.gewinde_neu(6.6, KERN) is None
ok("G1 Einstellung step_tol_d1 (Vorgabe 0,02, änderbar)")

# --- G2: Widerspruch Gewinde ↔ Bohrung --------------------------------------------------------------------------------
POS50 = dict(pos=50, artikel="Z-51741-5", profil_id="RE 100x80x5", gewinde="6xM6; 6xM8", bohrungen="6xØ5; 6xØ6,6; 8xØ12,2; 4xØ12,5",
             bohrbild=json.dumps([dict(art="Bohrung", d=5.0, anzahl=6, gewinde="M6", status="bestätigt"),
                                  dict(art="Bohrung", d=6.6, anzahl=6, gewinde="M8", status="bestätigt")]))
w = gewinde.widersprueche(POS50)
assert w == ["6xM8: Ø6,6 als M8 bestätigt, Kernloch M8 ist Ø6,8 (Ø6,6 = Durchgangsloch M6)"], w
hand = dict(pos=60, gewinde="6xM8", bohrungen="6xØ5; 6xØ6,6")         # von Hand, ohne Bohrbild
w = gewinde.widersprueche(hand)
assert len(w) == 1 and w[0].startswith("6xM8 eingetragen, im STEP 0 passende Bohrungen (Kernloch M8 ist Ø6,8)") \
    and "Ø6,6 = Durchgangsloch M6" in w[0], w
assert gewinde.widersprueche(dict(gewinde="8xM8", bohrungen="8xØ6,8")) == []
assert gewinde.widersprueche(dict(gewinde="2xM8", bohrungen="2xØ6,65")) == []         # CAD-D1
assert gewinde.widersprueche(dict(gewinde="6xM8")) == []                               # ohne STEP: nichts
assert gewinde.widersprueche(dict(gewinde="4xM8", bohrungen="4xØ6,8; 2x Senkung Ø6,6/12,4")) == []
fl = dict(gewinde="2xM8", bohrungen="1xØ10", bohrbild=json.dumps([dict(art="Fließloch", d=7.3, anzahl=2,
                                                                      gewinde="M8", status="bestätigt")]))
assert gewinde.widersprueche(fl) == []                  # Flowdrill: Kernloch des Kragens, kein Widerspruch
stamm = [dict(gewinde="M8", kernloch=6.9), dict(gewinde="M6", kernloch=5.0)]
assert gewinde.widersprueche(dict(gewinde="2xM8", bohrungen="2xØ6,9"), stamm) == []    # Kernloch der Stammdaten
assert "Kernloch M8 ist Ø6,9" in gewinde.widersprueche(dict(gewinde="2xM8", bohrungen="2xØ6,6"), stamm)[0]
ok("G2 Widerspruch: Pos. 50 (6xM8 auf Ø6,6) gemeldet, passende Gewinde, Flowdrill und Positionen ohne STEP nicht")

pr = rechnen.pruefungen(POS50, gewinde=[dict(gewinde="M6", kernloch=5.0, preis=1), dict(gewinde="M8", kernloch=6.8,
                                                                                         preis=1)])
assert pr.get("gewinde_bohrung", "").startswith("6xM8: Ø6,6 als M8"), pr
assert "gewinde_bohrung" not in rechnen.pruefungen(dict(POS50, gewinde="6xM6"), gewinde=[dict(gewinde="M6", preis=1)])
punkte = angebot_check.punkte(dict(kunde="K"), [POS50, dict(pos=10, profil_id="RE 100x80x5", gewinde="8xM8", bohrungen="8xØ6,8")],
                              ["OK", "OK"], "aktuell", {})
p = [x for x in punkte if "Gewinde passt nicht" in x.text]
assert len(p) == 1 and p[0].art == angebot_check.WARNUNG and p[0].ziel == "pos:0" and "Pos. 50: 6xM8" in p[0].details, p
ok("G2 Status der Position und Angebots-Check melden den Widerspruch (nur Hinweis)")

# --- G1 im Fenster: „Alle bestätigen“ lässt doppeldeutige Zeilen aus ------------------------------------------------
try:
    from PySide6.QtWidgets import QApplication
    from rohrlaser.bohrbild_dialog import BohrbildDialog
    app = QApplication.instance() or QApplication([])  # noqa: F841
    p = dict(pos=10, artikel="X", bohrungen="4xØ5; 2xØ12",
             bohrbild=json.dumps(bohrbild.aus_messung(dict(bohrungen="5.0:4|12.0:2"), KERN)))
    d = BohrbildDialog(None, p, KERN)
    assert "doppeldeutig" in d.tabelle.item(1, 0).text() and "Durchgangsloch" in d.tabelle.item(1, 0).toolTip()
    d.alle_bestaetigen()
    st = [z["status"] for z in d.werte()]
    assert st == [bohrbild.BESTAETIGT, bohrbild.OFFEN], st
    ok("G1 Fenster: doppeldeutige Zeile gelb markiert, „Alle bestätigen“ lässt sie offen")
except ImportError as e:      # ohne Qt im Testlauf
    print("SKIP   Fenster:", e)

# --- G0: Werkzeug ------------------------------------------------------------------------------------------------------
import gewinde_quote  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    rp = Path(tmp) / "angebot" / "rechenprobe.json"
    rp.parent.mkdir()
    rp.write_text(json.dumps(dict(positionen=[POS50])), encoding="utf-8")
    b, wid = gewinde_quote.aus_rechenprobe(rp, KERN)
    s = gewinde_quote.zusammenfassen(b)
    assert s["Vorschlag alt"] == 12 and s["Vorschlag neu"] == 6 and s["Vorschlag geändert"] == 6, s
    assert len(wid) == 1 and "Pos. 50" in wid[0]
    md = gewinde_quote.markdown(b, wid, [])
    assert "| 6,6 | 6 | M8 | – | M8 6× | Durchgang mittel M6 |" in md, md
ok("G0 gewinde_quote: Vorschläge alt/neu, Widersprüche aus der Rechenprobe")
print("Alle Prüfungen bestanden.")
