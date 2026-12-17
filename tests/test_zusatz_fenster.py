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
# Codex-Befund #940: Senken stand schon beim Öffnen (Menge 2), „Bohrungen prüfen“ ändert sie auf 4, die Zeile im
# Fenster bleibt unberührt -> genau ein Senken mit der neuen Menge (nicht zusätzlich die alte Zeile, sonst doppelt)
p3 = dict(gewinde=None, zusatz=json.dumps([ENT, SENK]))
auf3 = zd.stand_merken(p3)
p3["zusatz"] = json.dumps([ENT, dict(SENK, menge=4)])
g, z = zd.nachgezogen(p3, auf3, (None, json.dumps([ENT, SENK])))
senken = [e for e in rechnen.zusatz_liste(dict(zusatz=z)) if e["name"] == "Senken"]
assert len(senken) == 1 and senken[0]["menge"] == 4, z
ok("Z0 nachgezogen: inzwischen geänderte Menge bleibt, unberührte alte Zeile kommt nicht doppelt dazu")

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

# ------------------------------------------------------------------ Z1 eine Zählung, Senkung oder Einnietmuttern
from rohrlaser import arbeitsgaenge as ag, bedienmodus as bm, einfach_seite, zusatz_offen  # noqa: E402

NIET = "Einnietmuttern setzen"
m8 = dict(art="Bohrung", d=6.8, anzahl=4, gewinde="M8", status="offen")


def vorbereiten():
    for x in pos[:4]:
        db.position_aendern(x["id"], "bohrbild", None)
        db.position_aendern(x["id"], "zusatz", None)
        db.position_aendern(x["id"], "arbeitsgaenge", None)
        db.position_aendern(x["id"], "gewinde", None)
        db.position_aendern(x["id"], "bezeichnung", "Riegel")
    db.position_aendern(pos[0]["id"], "bezeichnung", "Riegel tZn")                  # 1 Vorschlag Feuerverzinken
    for x in pos[2:4]:                                                              # Senkung + Gewinde aus STEP
        db.position_aendern(x["id"], "bohrbild", bb.schreiben([dict(m8), dict(sk)]))
    s.neu_laden()
    return [next(i for i, q in enumerate(s.positionen) if q["id"] == x["id"]) for x in pos[2:4]]


def zeile(x):
    return next(i for i, q in enumerate(s.positionen) if q["id"] == x["id"])


rr = vorbereiten()
paare = s.offen_paare()
assert sorted(paare) == sorted(rr) and all(v[0] == NIET for v in paare.values()), paare
roh = sum(len(v) for v in s.pos_modell.vorschlaege) + sum(len(ix) for ix in s.bohr_vorschlaege().values())
assert s.offen_anzahl() == roh - 2 == 5, (s.offen_anzahl(), roh)   # Verzinken + 2×(Gewinde, Senkung/Niet)
assert s.vorschlag_knopf.text() == "5 Vorschläge", s.vorschlag_knopf.text()
assert NIET not in s.vorschlaege_je_name(), s.vorschlaege_je_name()
texte = [e[0] for e in s.vorschlag_menue_aktionen() if e]
assert any(t.startswith("    ⇄ stattdessen " + NIET) for t in texte), texte
einfach_seite.umschalten(fenster, bm.EINFACH)
fenster.einfach.seite_setzen(s, bm.MATERIAL)
fenster.einfach.aktualisieren()
k = fenster.einfach.vorschlag_knopf if hasattr(fenster.einfach, "vorschlag_knopf") else None
k = k or next(w for w in fenster.einfach.findChildren(type(s.vorschlag_knopf))
              if w.text().startswith("Vorgeschlagene Arbeiten"))
assert k.text() == "Vorgeschlagene Arbeiten übernehmen (5)", k.text()
einfach_seite.umschalten(fenster, bm.EXPERTE)
ok("Z1 eine Zählung: gelber Knopf und einfacher Modus 5 (Senkung und Einnietmuttern derselben Position einmal)")

# stattdessen Einnietmuttern: Vorschlag übernommen, Senkung abgelehnt, kein Senken
assert s.niet_statt_senkung([rr[0]]) == 1
q = s._position_frisch(pos[2]["id"])
namen = [e["name"] for e in rechnen.zusatz_liste(q)]
assert NIET in namen and "Senken" not in namen, namen
assert [z["status"] for z in bb.lesen(q["bohrbild"]) if z["art"] == "Senkung"] == [bb.ABGELEHNT]
# Senkung bestätigen (✓ für alle): Senken, Einnietmuttern abgelehnt, nicht beides
g = next(g for g in s.bohr_vorschlaege() if g[0] == zusatz_offen.SENKUNG)
assert s.bohr_alle(g, True) == 1
q = s._position_frisch(pos[3]["id"])
namen = [e["name"] for e in rechnen.zusatz_liste(q)]
assert "Senken" in namen and NIET not in namen and NIET in ag.lesen(q)["abgelehnt"], (namen, q.get("arbeitsgaenge"))
assert not s.offen_paare()
ok("Z1 Senkung oder Einnietmuttern: „stattdessen“ rechnet nur Einnietmuttern, „bestätigen“ nur Senken")

# Alle Vorschläge übernehmen: nie beides
vorbereiten()
s.alle_vorschlaege(True)
for x in pos[2:4]:
    namen = [e["name"] for e in rechnen.zusatz_liste(s._position_frisch(x["id"]))]
    assert "Senken" in namen and NIET not in namen, namen
assert "Feuerverzinken" in [e["name"] for e in rechnen.zusatz_liste(s._position_frisch(pos[0]["id"]))]
# ✓ an der Unterzeile der Senkung: ebenso
vorbereiten()
r = zeile(pos[2])
a = next(a for a in (getattr(z, "aktion", None) for z in s.unter_texte[r]) if a and a["art"] == "bohr"
         and a["gruppe"] == zusatz_offen.SENKUNG)
assert s.unter_knopf(r, a, True)
namen = [e["name"] for e in rechnen.zusatz_liste(s._position_frisch(pos[2]["id"]))]
assert "Senken" in namen and NIET not in namen and zeile(pos[2]) not in s.offen_paare(), namen
ok("Z1 „Alle übernehmen“ und ✓ an der Senkung: Senken ohne zusätzliche Einnietmuttern")
print("OK: Zusatzarbeiten-Fenster")
