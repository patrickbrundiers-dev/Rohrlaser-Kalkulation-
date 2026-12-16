"""Gemeinsames Zusatzarbeiten-Fenster (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge zusammenführen“,
Patrick 16.12.2026, Freigabe „Alle Empfehlungen“).

Z0 Befund B3: Im offenen Fenster Zusatzarbeiten „Bohrungen prüfen …“ öffnen und eine Senkung bestätigen speichert
sofort die Zusatzarbeit Senken (und den Gewinde-Text). Das OK des Zusatz-Fensters schrieb danach seinen alten Stand
zurück, Senken war weg. Jetzt zählt beim OK nur, was im Fenster geändert wurde.

Aufruf: python tests/test_zusatz_fenster.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import bohrbild as bb, rechnen, zusatz_dialog as zd  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.zusatz_dialog import ZusatzDialog  # noqa: E402


def ok(t):
    print("OK    ", t)


ENT = dict(name="Entgraten", menge=None, preis=None, text=None)
SENK = dict(name="Senken", menge=2, preis=None, text=None, quelle=bb.QUELLE)

# ------------------------------------------------------------------ Z0 nachgezogen ohne Qt
p = dict(gewinde="2xM8", zusatz=json.dumps([ENT]))
auf = zd.stand_merken(p)
erg = ("2xM8", json.dumps([ENT, dict(name="Strahlen", menge=None, preis=None, text=None)]))
assert zd.nachgezogen(p, auf, erg) is erg, "unveränderte Position: Ergebnis des Fensters wie bisher"
assert zd.nachgezogen(p, None, erg) is erg
p2 = dict(gewinde="2xM8; 4xM6", zusatz=json.dumps([ENT, SENK]))      # inzwischen von „Bohrungen prüfen“ gespeichert
g, z = zd.nachgezogen(p2, auf, erg)
namen = [e["name"] for e in rechnen.zusatz_liste(dict(zusatz=z))]
assert namen == ["Entgraten", "Senken", "Strahlen"], namen
assert g == "2xM8; 4xM6", g                    # Gewinde im Fenster nicht geändert: neuer Stand bleibt
g, z = zd.nachgezogen(p2, auf, ("2xM10", json.dumps([])))
assert g == "2xM10" and [e["name"] for e in rechnen.zusatz_liste(dict(zusatz=z))] == ["Senken"], (g, z)
ok("Z0 nachgezogen: unverändert = Ergebnis des Fensters; sonst nur die Änderungen des Fensters, Senken bleibt")

# ------------------------------------------------------------------ Z0 im Programm (Weg wie Bediener)
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
aid = beispiel_angebot.anlegen(db)
pos = [x for x in db.positionen(aid) if x.get("profil_id") and x.get("art") != "Zukaufteil"]
sk = dict(art="Senkung", d=6.6, D=12.4, anzahl=2, status="offen")
db.position_aendern(pos[2]["id"], "bohrbild", bb.schreiben([sk]))
db.position_aendern(pos[2]["id"], "zusatz", json.dumps([ENT]))
s = fenster.angebot_oeffnen(aid)
r = next(i for i, x in enumerate(s.positionen) if x["id"] == pos[2]["id"])
gew = [(x["gewinde"], x.get("kernloch")) for x in s.tabellen["gewinde"] if x.get("gewinde")]


def bohrungen_bestaetigen():
    liste = bb.aus_position(s.positionen[r], gew, rechnen.wand_position(s.positionen[r], s.k))
    assert s.bohrungen_pruefen([r], werte=([dict(z, status=bb.BESTAETIGT) for z in liste], None))


def fenster_ok(aendern=None):
    """Zusatz-Fenster öffnen, darin „Bohrungen prüfen …“ bestätigen, optional ändern, OK."""
    def exec_(d):
        d.weitere_knoepfe["Bohrungen prüfen …"].click()
        if aendern:
            aendern(d)
        d._ok()
        return 1 if d.ergebnis is not None else 0
    alt = ZusatzDialog.exec
    ZusatzDialog.exec = exec_
    s.bohrungen_pruefen_alt = s.bohrungen_pruefen
    try:
        s.bohrungen_pruefen = lambda zeilen=None, werte=None: (s.bohrungen_pruefen_alt(zeilen, werte) if werte
                                                                 else bohrungen_bestaetigen())
        assert s.zusatzarbeiten([r])
    finally:
        ZusatzDialog.exec = alt
        s.bohrungen_pruefen = s.bohrungen_pruefen_alt


fenster_ok()
namen = [e["name"] for e in rechnen.zusatz_liste(s.positionen[r])]
assert namen == ["Entgraten", "Senken"], namen
ok("Z0 B3: „Bohrungen prüfen …“ aus dem offenen Zusatz-Fenster, dann OK: Senken bleibt erhalten")

# Änderung im Fenster gilt trotzdem: Entgraten entfernen
db.position_aendern(pos[2]["id"], "bohrbild", bb.schreiben([sk]))
db.position_aendern(pos[2]["id"], "zusatz", json.dumps([ENT]))
s.neu_laden()


def entgraten_weg(d):
    d.tabelle.selectRow(0)
    d._entfernen()


fenster_ok(entgraten_weg)
namen = [e["name"] for e in rechnen.zusatz_liste(s.positionen[r])]
assert namen == ["Senken"], namen
ok("Z0 B3: im Fenster entfernte Zusatzarbeit fällt weg, inzwischen bestätigte bleibt")
print("OK: Zusatzarbeiten-Fenster")
