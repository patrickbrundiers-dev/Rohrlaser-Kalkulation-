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


from rohrlaser import zusatz_fenster as zf  # noqa: E402


def fenster_ok(aendern=None):
    """Gemeinsames Fenster (Z3) auf dem Reiter Zusatzarbeiten öffnen, im Reiter Bohrungen und Gewinde alles
    bestätigen, zurück zu den Zusatzarbeiten, optional ändern, OK (früher Weg B3: „Bohrungen prüfen …“ aus dem
    offenen Zusatz-Fenster)."""
    def bedienen(d):
        assert d.reiter.currentIndex() == zf.OFFEN          # Senkung ist offen
        d.reiter.setCurrentIndex(zf.ZUSATZ)
        d.reiter.setCurrentIndex(zf.BOHRUNGEN)
        d.bohr.alle_bestaetigen()
        d.reiter.setCurrentIndex(zf.ZUSATZ)
        assert "Senken" in d.zusatz.gewaehlt(), d.zusatz.gewaehlt()     # Folge der Bohrungsprüfung sofort sichtbar
        if aendern:
            aendern(d.zusatz)
        d._ok()
    assert s.zusatz_fenster(r, dialog=bedienen)


fenster_ok()
namen = [e["name"] for e in rechnen.zusatz_liste(s.positionen[r])]
assert namen == ["Entgraten", "Senken"], namen
ok("Z0/Z3 B3: Bohrungen im selben Fenster bestätigt, dann OK: Senken bleibt erhalten")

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
ok("Z0/Z3 B3: im Fenster entfernte Zusatzarbeit fällt weg, bestätigte Senkung bleibt")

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
# Z5: „Einzeln prüfen …“ im einfachen Modus öffnet das gemeinsame Fenster auf dem Reiter Offen
assert not fenster.einfach.pruef_knopf.isHidden()
gesehen5 = []
assert not fenster.einfach.einzeln_pruefen(dialog=lambda d: gesehen5.append((d.reiter.currentIndex(), len(d.offene())))
                                           or d.reject())
assert gesehen5 == [(zf.OFFEN, 5)], gesehen5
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

# ------------------------------------------------------------------ Z3 gemeinsames Fenster, Reiter Offen
vorbereiten()
r = zeile(pos[2])


def offen_ansehen(d):
    texte = [t for _a, t, _s in d.offene()]
    assert d.reiter.currentIndex() == zf.OFFEN and d.reiter.tabText(zf.OFFEN) == "Offen (2)", texte
    assert any("Senkung" in t and "Einnietmuttern" in t for t in texte), texte      # eine Entscheidung, nicht zwei
    assert not any(t.startswith(NIET) for t in texte), texte
    d.reject()


assert not s.zusatz_fenster(r, dialog=offen_ansehen)
assert s._position_frisch(pos[2]["id"]).get("zusatz") is None, "Abbrechen speichert nichts"


def senkung_ja(d):
    i = next(k for a, t, k in d.offene() if a == "bohr" and "Senkung" in t)
    d.entscheiden("bohr", i, True)
    assert d.reiter.tabText(zf.OFFEN) == "Offen (1)" and not any(NIET in t for _a, t, _s in d.offene())
    d._ok()
    assert list(d.ergebnis) == [pos[2]["id"]], d.ergebnis
    assert set(d.ergebnis[pos[2]["id"]]) <= {"arbeitsgaenge", "bohrbild", "gewinde", "zusatz", "schneidweg", "innen", "einstiche",
                               "gravur", "konturen", "kontur_grenzen", "konturklassen", "gewinde_vorschlag"}, d.ergebnis


assert s.zusatz_fenster(r, dialog=senkung_ja)
q = s._position_frisch(pos[2]["id"])
namen = [e["name"] for e in rechnen.zusatz_liste(q)]
assert "Senken" in namen and NIET not in namen, namen
assert NIET in str(q.get("arbeitsgaenge") or "")
assert [z["status"] for z in bb.lesen(q["bohrbild"]) if z["art"] == "Senkung"] == [bb.BESTAETIGT]
ok("Z3 Reiter Offen: Senkung oder Einnietmuttern als eine Karte; ✓ Senkung = Senken, Einnietmuttern abgelehnt; "
   "Abbrechen speichert nichts")

# doppeldeutige Bohrung (Gewindeerkennung F1a): einzeln entscheiden, „Alle übernehmen“ lässt sie aus
vorbereiten()
db.position_aendern(pos[2]["id"], "bohrbild", bb.schreiben([dict(m8, doppelsinn="Kernloch M8 oder Durchgang M6")]))
s.neu_laden()
r = zeile(pos[2])


def doppelt_offen(d):
    texte = [t for a, t, _k in d.offene() if a == "bohr"]
    assert len(texte) == 1 and "doppeldeutig" in texte[0], texte
    d.alle_uebernehmen()
    assert [t for a, t, _k in d.offene() if a == "bohr"] == texte, d.offene()
    d.reject()


assert not s.zusatz_fenster(r, dialog=doppelt_offen)
ok("Z3 doppeldeutige Bohrung: als doppeldeutig gezeigt, „Alle übernehmen“ lässt sie offen")

# Bohrungen prüfen einer Position öffnet das Fenster auf dem Reiter Bohrungen und Gewinde (F5a)
gesehen = []
assert not s.zusatz_fenster(r, zf.BOHRUNGEN, dialog=lambda d: gesehen.append(d.reiter.currentIndex()) or d.reject())
assert gesehen == [zf.BOHRUNGEN]
quelle = (HIER.parent / "programm" / "rohrlaser" / "angebot_fenster.py").read_text(encoding="utf-8")
assert "return self.zusatz_fenster(zeilen[0], zusatz_fenster.BOHRUNGEN)" in quelle
assert "return self.zusatz_fenster(zeilen, satz=satz)" in quelle
assert "return self.zusatz_fenster(mit, zusatz_fenster.BOHRUNGEN)" in quelle
assert "BohrbildSammelDialog(" not in quelle and "ZusatzDialog(" not in quelle, "alte Fenster nur noch eingebettet"
ok("Z3 Einsprünge: „Zusatzarbeiten …“ und „Bohrungen prüfen …“ öffnen das gemeinsame Fenster")

# ------------------------------------------------------------------ Z3 zweite Stufe: mehrere Positionen
vorbereiten()
r2, r3 = zeile(pos[2]), zeile(pos[3])
db.position_aendern(pos[2]["id"], "bohrbild", bb.schreiben([dict(sk)]))
db.position_aendern(pos[3]["id"], "bohrbild", bb.schreiben([dict(sk, anzahl=4)]))
db.position_aendern(pos[3]["id"], "zusatz", json.dumps([ENT]))
db.position_aendern(pos[2]["id"], "zusatz", json.dumps([ENT]))
s.neu_laden()
vorher_andere = {q["id"]: (q.get("zusatz"), q.get("bohrbild")) for q in s.positionen if q["id"] not in
                 (pos[2]["id"], pos[3]["id"])}
bereiche = s._zusatz_bereiche([r2, r3])
assert [t for t, _z, _s in bereiche][:2] == ["Markierte (2 Positionen)", f"Diese Position (Pos. {pos[2]['pos']})"] \
    and bereiche[-1][0].startswith("Ganzes Angebot"), bereiche


def zwei_offen(d):
    assert d.mehrere and d.bereich.currentText() == "Markierte (2 Positionen)", d.bereich.currentText()
    offen = d.offene()
    senk = [(a, t, k) for a, t, k in offen if a == "bohr" and "Senkung" in t]
    assert len(senk) == 2 and {k[0] for _a, _t, k in senk} == {pos[2]["id"], pos[3]["id"]}, offen
    assert all(t.startswith("Pos. ") for _a, t, _k in offen), offen
    d.fuer_alle(senk, True)                     # „✓ für alle 2“ der Gruppe Bohrungen
    assert not any(a == "bohr" for a, _t, _k in d.offene()), d.offene()
    d.reiter.setCurrentIndex(zf.ZUSATZ)         # nur das Gemeinsame: Senken hat je Position eine andere Menge
    assert d.zusatz.anzahl == 2 and d.zusatz.gewaehlt() == ["Entgraten"], d.zusatz.gewaehlt()
    d.zusatz.hinzufuegen("Strahlen")
    d._ok()
    assert set(d.ergebnis) == {pos[2]["id"], pos[3]["id"]}, d.ergebnis


assert s.zusatz_fenster([r2, r3], dialog=zwei_offen)
for q, n in ((pos[2], 2), (pos[3], 4)):
    q = s._position_frisch(q["id"])
    liste = rechnen.zusatz_liste(q)
    assert {"Entgraten", "Senken", "Strahlen"} <= {e["name"] for e in liste}, liste
    assert NIET not in {e["name"] for e in liste}
    assert next(e for e in liste if e["name"] == "Senken")["menge"] == n, liste      # eigene Menge je Position
    assert [z["status"] for z in bb.lesen(q["bohrbild"])] == [bb.BESTAETIGT]
assert {q["id"]: (q.get("zusatz"), q.get("bohrbild")) for q in s.positionen if q["id"] in vorher_andere} \
    == vorher_andere, "andere Positionen bleiben unberührt"
ok("Z3b Markierte: Offen nach Gruppe mit „✓ für alle“, Senken mit eigener Menge, Zusatzarbeit für beide, Rest unberührt")

# Bereich wechseln: was in „Markierte“ entschieden ist, bleibt beim Wechsel auf „Diese Position“ erhalten
vorbereiten()
db.position_aendern(pos[2]["id"], "bohrbild", bb.schreiben([dict(sk)]))
db.position_aendern(pos[3]["id"], "bohrbild", bb.schreiben([dict(sk, anzahl=4)]))
s.neu_laden()


def wechseln(d):
    k3 = next(k for a, _t, k in d.offene() if a == "bohr" and k[0] == pos[3]["id"])
    d.entscheiden("bohr", k3, False)                    # Senkung an pos[3] abgelehnt
    d.bereich.setCurrentIndex(1)                        # Diese Position (pos[2])
    assert not d.mehrere and d.windowTitle().startswith("Zusatzarbeiten – Pos.")
    i = next(k for a, _t, k in d.offene() if a == "bohr")
    d.entscheiden("bohr", i, True)
    d._ok()
    assert set(d.ergebnis) == {pos[2]["id"], pos[3]["id"]}, d.ergebnis


assert s.zusatz_fenster([r2, r3], dialog=wechseln)
assert [z["status"] for z in bb.lesen(s._position_frisch(pos[3]["id"])["bohrbild"])] == [bb.ABGELEHNT]
assert [z["status"] for z in bb.lesen(s._position_frisch(pos[2]["id"])["bohrbild"])] == [bb.BESTAETIGT]
ok("Z3b Geltungsbereich wechseln: Entscheidungen beider Bereiche werden mit einem OK gespeichert")

# Bohrungen prüfen mit mehreren Positionen: Reiter Bohrungen mit der Sammeltabelle
vorbereiten()
db.position_aendern(pos[2]["id"], "bohrbild", bb.schreiben([dict(sk)]))
db.position_aendern(pos[3]["id"], "bohrbild", bb.schreiben([dict(sk, anzahl=4)]))
s.neu_laden()


def sammel(d):
    from rohrlaser.bohrbild_dialog import BohrbildSammelDialog
    assert d.reiter.currentIndex() == zf.BOHRUNGEN and isinstance(d.bohr, BohrbildSammelDialog)
    d.bohr.alle_bestaetigen()
    d._ok()


assert s.bohrungen_alle_pruefen([r2, r3], dialog=sammel)
for q in (pos[2], pos[3]):
    q = s._position_frisch(q["id"])
    assert "Senken" in {e["name"] for e in rechnen.zusatz_liste(q)}
ok("Z3b Bohrungen mehrerer Positionen: gemeinsames Fenster, Reiter Bohrungen mit Sammeltabelle")

# „für alle“ lässt doppeldeutige Bohrungen aus (Gewindeerkennung F1a)
vorbereiten()
db.position_aendern(pos[2]["id"], "bohrbild", bb.schreiben([dict(sk)]))
db.position_aendern(pos[3]["id"], "bohrbild", bb.schreiben([dict(sk), dict(m8, doppelsinn="Kernloch M8 oder Durchgang M6")]))
s.neu_laden()


def fuer_alle_doppelt(d):
    bohr = [(a, t, k) for a, t, k in d.offene() if a == "bohr"]
    assert len(bohr) == 3 and sum("doppeldeutig" in t for _a, t, _k in bohr) == 1, bohr
    d.fuer_alle(bohr, True)
    rest = [t for a, t, _k in d.offene() if a == "bohr"]
    assert len(rest) == 1 and "doppeldeutig" in rest[0], rest
    d.reject()


assert not s.zusatz_fenster([zeile(pos[2]), zeile(pos[3])], dialog=fuer_alle_doppelt)
ok("Z3b „für alle“ bestätigt eindeutige Bohrungen, die doppeldeutige bleibt offen")

# gelber Knopf „Einzeln prüfen …“: Fenster für alle Positionen mit offenen Punkten, Reiter Offen
rr = vorbereiten()
assert ("Einzeln prüfen …" in [e[0] for e in s.vorschlag_menue_aktionen() if e])
gesehen = []


def gelb(d):
    assert d.windowTitle().startswith("Zusatzarbeiten – Mit offenen Punkten"), d.windowTitle()
    gesehen.append((d.reiter.currentIndex(), sorted(d.ids), len(d.offene())))
    d.reject()


assert not s.offene_pruefen(dialog=gelb)
idx, ids, n = gesehen[0]
assert idx == zf.OFFEN and {pos[0]["id"], pos[2]["id"], pos[3]["id"]} <= set(ids), gesehen
assert n == s.offen_anzahl() == 5, (n, s.offen_anzahl())
ok("Z3b gelber Knopf „Einzeln prüfen …“: Fenster mit allen offenen Positionen, gleiche Zählung wie der Knopf")
print("OK: Zusatzarbeiten-Fenster")
