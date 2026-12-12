"""Rahmen- und Gestellgenerator (3D) im Angebot (Rahmengenerator 2.0, Phase 4):
- Stück-/Zuschnittliste ohne Qt (konstruktion_ausgabe): Enden-Text, Anzahl je Teil, Stangen je Profil
- Neue Position → Rahmen- und Gestellgenerator (3D): Untergestell als Satz (Positionen mit Schneidweg, Netz, Stößen,
  Anzahl Sätze), Konstruktion in den Satzdaten, Bericht mit Stückliste, Satz in 3D zeigt alle Rohre und behält die
  Konstruktion
- Rechtsklick „Konstruktion bearbeiten …“ nur bei solchen Sätzen; Parameter ändern ersetzt die alten Positionen in einem
  Rückgängig-Schritt; fremder Satz wird abgelehnt; „Stöße stecken“ legt die Steckverbindungen in Satz in 3D an

Aufruf: python tests/test_konstruktion_angebot.py (mit Datenbank: werkzeuge/mit_pg.py)
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import konstruktion as ko, konstruktion_ausgabe as ka, konstruktion_vorlagen as kv  # noqa: E402
from rohrlaser import schneidweg as sw  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.konstruktion_dialog import VORLAGEN  # noqa: E402
from rohrlaser.neue_position import RAHMEN3D, TYPEN  # noqa: E402

app = QApplication.instance() or QApplication([])


def ok(t):
    print("OK    ", t)


# ------------------------------------------------------------------ Stückliste ohne Qt
DEMO = {"QR40": dict(form="Quadratrohr", a=40.0, b=40.0, wand=3.0, r=6.0)}
k = kv.demo_untergestell("QR40", d=40.0)
r = ko.berechnen(k, DEMO)
assert r["erg"] is not None, r["befunde"]
zeilen = ka.stueckliste(k, r["erg"], r["elemente"])
assert sum(z["anzahl"] for z in zeilen) == len(k["elemente"]), zeilen
assert sorted(e for z in zeilen for e in z["rohre"]) == sorted(e["id"] for e in k["elemente"]), zeilen
assert all(z["profil_id"] == "QR40" for z in zeilen)
assert ka.ende_text({}) == "gerade" and ka.ende_text({"winkel": 45.0}) == "Gehrung 45°"
assert ka.ende_text({"sattel": 48.3}) == "Sattel Ø48,3"
assert ka.ende_text({"gegen": dict(d=40.0, t=40.0, winkel=-30.0)}) == "auf Rohr 40×40 30° schräg"
zs = ka.zuschnitt([dict(profil_id="P", werkstoff_id="S", laenge=2000.0, anzahl=2),
                   dict(profil_id="P", werkstoff_id="S", laenge=7000.0, anzahl=1)], saetze=3)
assert zs == [dict(profil_id="P", werkstoff_id="S", stueck=9, gesamt=33000.0, stangen=3, rest=5982.0, zu_lang=3)], zs
txt = ka.text(k, r["erg"], r["elemente"], saetze=2)
assert txt[0] == "Stückliste je Satz:" and any(t.startswith("Zuschnitt für 2") for t in txt), txt
ok("Stück- und Zuschnittliste: jedes Rohr genau einmal, Enden als Text, Stangen je Profil (zu lange extra)")

# ------------------------------------------------------------------ im Angebot
assert RAHMEN3D in TYPEN
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "konstruktion.db")
f = Hauptfenster(db, stumm=True)
a = db.angebot_neu(dict(kunde="Test", maschine="T11"))
seite = f.angebot_oeffnen(a)
qr = sorted((p for pid, p in seite.k.profile.items() if (p or {}).get("form") == "Quadratrohr"
             and 30 <= float(p.get("a") or 0) <= 60), key=lambda p: float(p["a"]))
assert qr, "kein Quadratrohr in den Profilen"
PID = next(pid for pid, p in seite.k.profile.items() if p is qr[0])
gesehen = {}


def anlegen(d):
    d.profil.setCurrentText(PID)
    d.vorlage_laden(2)                      # Untergestell
    d.saetze.setValue(2)
    d.name.setText("Gestell")
    gesehen["liste"] = d.stueckliste.toPlainText()
    gesehen["profile"] = set(d.profile)
    d._ok()
    return d.result()


def satz_ansehen(d):
    gesehen["koerper"] = d.zeigen()
    d._ok()
    return d.result()


assert seite.position_neu(RAHMEN3D, dialog=anlegen) == RAHMEN3D
assert "Stückliste je Satz:" in gesehen["liste"], gesehen
pos = [p for p in db.positionen(a) if p.get("satz") == "Gestell"]
k_gesp = db.satz_daten(a)["Gestell"]["konstruktion"]
assert len(k_gesp["elemente"]) == 10 and sum(p["je_satz"] for p in pos) == 10, [p["je_satz"] for p in pos]
assert all(p["stueck"] == 2 * p["je_satz"] and p["profil_id"] == PID and p.get("technik") for p in pos)
assert all(float(p.get("schneidweg") or 0) > 0 for p in pos), [p.get("schneidweg") for p in pos]
netze = db.netze(a)
assert all(p["id"] in netze for p in pos)
assert db.satz_daten(a)["Gestell"]["stoesse"], db.satz_daten(a)["Gestell"]
assert seite.satz_3d(satz="Gestell", dialog=satz_ansehen) and gesehen["koerper"] == 10, gesehen
assert db.satz_daten(a)["Gestell"]["konstruktion"] == k_gesp
ok("Angebot: Untergestell als Satz (10 Rohre, 2 Sätze, Schneidweg, Netz, Stöße), Konstruktion bleibt nach Satz in 3D")

zeile = next(r for r, x in enumerate(seite.positionen) if x.get("satz") == "Gestell")
seite.pos_ansicht.selectRow(zeile)
seite._pos_menue_anpassen()
assert seite.pos_aktionen["Konstruktion bearbeiten …"].isVisible()
assert not seite.pos_aktionen["Satz per Text ändern …"].isVisible()


def breiter(d):
    gesehen["titel"] = d.windowTitle()
    gesehen["saetze_feld"] = d.saetze.value()
    gesehen["kn"] = len(d.k["knoten"])
    zeile_b = next(i for i in range(d.t_par.rowCount()) if d.t_par.item(i, 0).text() == "B")
    d.t_par.item(zeile_b, 1).setText("1500")
    d._ok()
    return d.result()


alt_ids = {p["id"] for p in pos}
laengen_alt = sorted(p["laenge"] for p in pos)
assert seite.konstruktion_generator(satz="Gestell", dialog=breiter) == "Gestell"
assert "bearbeiten" in gesehen["titel"] and gesehen["saetze_feld"] == 2 and gesehen["kn"] == len(k_gesp["knoten"])
jetzt = [p for p in db.positionen(a) if p.get("satz") == "Gestell"]
assert not alt_ids & {p["id"] for p in jetzt} and sum(p["je_satz"] for p in jetzt) == 10
assert sorted(p["laenge"] for p in jetzt) != laengen_alt and max(p["laenge"] for p in jetzt) > 1400, jetzt
assert db.satz_daten(a)["Gestell"]["konstruktion"]["parameter"]["B"] == 1500.0
seite.rueckgaengig()
assert {p["id"] for p in db.positionen(a) if p.get("satz") == "Gestell"} == alt_ids
assert db.satz_daten(a)["Gestell"]["konstruktion"]["parameter"]["B"] == 1200.0
assert seite.konstruktion_generator(satz="gibt es nicht") is None
ok("Konstruktion bearbeiten: nur bei Generator-Sätzen, Sätze und Knoten wieder da, B 1500 ersetzt die alten "
   "Positionen, Rückgängig holt sie samt Konstruktion zurück, fremder Satz abgelehnt")


def gesteckt(d):
    d.profil.setCurrentText(PID)
    d.vorlage_laden(2)
    d.stecken.setChecked(True)
    d.name.setText("Gesteckt")
    d._ok()
    return d.result()


def steck_ansehen(sd):
    gesehen["verbindungen"] = len(sd.bg["steckverbindungen"])
    sd._ok()
    return sd.result()


assert seite.konstruktion_generator(dialog=gesteckt, satz_dialog=steck_ansehen) == "Gesteckt"
assert db.satz_daten(a)["Gesteckt"]["konstruktion"]["stecken"] is True
assert db.satz_daten(a)["Gesteckt"]["konstruktion"] and gesehen["verbindungen"] > 0, gesehen
ok(f"Stöße stecken: Konstruktion merkt es, Satz in 3D legt {gesehen['verbindungen']} Steckverbindungen an")


def geknickt(d):
    d.profil.setCurrentText(PID)
    d.vorlage_laden(0)
    d.stecken.setChecked(True)
    d.knick.setChecked(True)            # schließt Stöße stecken aus
    assert d.k["knick"] and not d.k["stecken"] and not d.stecken.isChecked()
    d.name.setText("Geknickt")
    d._ok()
    return d.result()


def knick_ansehen(sd):
    gesehen["knicke"] = len(sd.knicke)
    sd._ok()
    return sd.result()


vorher_ids = {p["id"] for p in db.positionen(a)}
assert seite.konstruktion_generator(dialog=geknickt, satz_dialog=knick_ansehen) == "Geknickt"
neu_pos = [p for p in db.positionen(a) if p["id"] not in vorher_ids]
kr = [p for p in neu_pos if sw.lesen(p["technik"]).get("knickrahmen")]
assert gesehen["knicke"] == 1 and len(kr) == 1 and len(neu_pos) == 1, [(p["bezeichnung"], p["laenge"]) for p in neu_pos]
assert kr[0]["laenge"] > 2 * (1200 + 800) - 200 and db.satz_daten(a)["Geknickt"]["konstruktion"]["knick"] is True
ok("Knickrahmen (ersetzt die Ecke Knickrahmen des Rahmen-Assistenten): Satz in 3D erstellt den Knickrahmen, eine "
   "Position mit V-Ausschnitten statt der Einzelrohre")

# ------------------------------------------------------------------ Phase 5: PX5 mit gespiegelter Ausführung
rd = sorted((p for pid, p in seite.k.profile.items() if (p or {}).get("form") == "Rundrohr"
             and 30 <= float(p.get("a") or 0) <= 50), key=lambda p: abs(float(p["a"]) - 40))
RD = next(pid for pid, p in seite.k.profile.items() if p is rd[0])


def px5(d):
    d.profil.setCurrentText(RD)
    d.vorlage_laden(next(i for i, t in enumerate(VORLAGEN) if "PX5" in t))
    d.saetze.setValue(2)
    d.name.setText("PX5 rechts")
    d.gespiegelt.setChecked(True)
    d._ok()
    return d.result()


assert seite.konstruktion_generator(dialog=px5) == "PX5 rechts"
for satz in ("PX5 rechts", "PX5 rechts gespiegelt"):
    pos = [p for p in db.positionen(a) if p.get("satz") == satz]
    assert len(pos) in (5, 6) and all(p["stueck"] in (2, 4) for p in pos), (satz, pos)    # 4 Rahmen + Stutzen
    assert sorted(p["laenge"] for p in pos)[-2:] == [760.0, 785.0], [p["laenge"] for p in pos]
    loecher = [k for p in pos for k in sw.lesen(p["technik"]).get("konturen") or ()]
    n = sum(len(sw.lesen(p["technik"]).get("konturen") or ()) * p["stueck"] for p in pos) // 2      # je Satz
    assert n == 4 and all(k["d"] == 12.0 for k in loecher), (n, loecher)
    assert db.satz_daten(a)[satz]["konstruktion"]
ok("PX5: Satz rechts und gespiegelt links je 2 ×, Längen 785/760, Stutzen, je 4 Bohrungen Ø12, beide wieder bearbeitbar")

# ------------------------------------------------------------------ Phase 5: Satz aus Bauteil aus Text übernehmen
from rohrlaser.neue_position import TEXT_BAUTEIL  # noqa: E402


def text_fenster(d):
    d.erstellen("Rohrrahmen 1000 x 600 aus 40 x 40 x 3 mit 2 Querstreben und 2 Befestigungsplatten")
    d._ok()
    return d.result()


assert seite.position_neu(TEXT_BAUTEIL, dialog=text_fenster) == TEXT_BAUTEIL
satz_t = next(p["satz"] for p in reversed(db.positionen(a)) if p.get("satz"))
alt_pos = [p for p in db.positionen(a) if p.get("satz") == satz_t]
rohre_alt = sorted((p["bezeichnung"], p["laenge"], p["stueck"]) for p in alt_pos if p.get("profil_id"))
platten = [p["id"] for p in alt_pos if not p.get("profil_id")]
assert platten and len(rohre_alt) >= 2
zeile = next(r for r, x in enumerate(seite.positionen) if x.get("satz") == satz_t)
seite.pos_ansicht.clearSelection()
seite.pos_ansicht.selectRow(zeile)
seite._pos_menue_anpassen()
assert seite.pos_aktionen["Konstruktion bearbeiten …"].isVisible()


def unveraendert(d):
    gesehen["rot"] = d.rechnung["status"]
    gesehen["n"] = len(d.k["elemente"])
    d._ok()
    return d.result()


assert seite.konstruktion_generator(satz=satz_t, dialog=unveraendert) == satz_t, gesehen
jetzt = [p for p in db.positionen(a) if p.get("satz") == satz_t]
assert sorted((p["bezeichnung"], p["laenge"], p["stueck"]) for p in jetzt if p.get("profil_id")) == rohre_alt
assert [p["id"] for p in jetzt if not p.get("profil_id")] == platten          # Platten bleiben
assert db.satz_daten(a)[satz_t]["konstruktion"]["elemente"]
ok(f"Bauteil aus Text → Konstruktion bearbeiten: {gesehen['n']} Rohre genau übernommen (gleiche Längen und "
   "Stückzahlen), Befestigungsplatten bleiben im Satz")
# ------------------------------------------------------------------ eigene Vorlagen (Patrick 11.12.2026)
import json  # noqa: E402

from PySide6.QtWidgets import QDialog  # noqa: E402

from rohrlaser import konstruktion_einfach as ke, lernen  # noqa: E402

gesehen = {}


def eigene(d):
    assert d.db is db and d.eigen_k.isVisibleTo(d)
    d.vorlage_laden(next(i for i, t in enumerate(VORLAGEN) if "Kasten" in t))
    r = next(i for i in range(d.t_par.rowCount()) if d.t_par.item(i, 0).text() == "A")
    d.t_par.item(r, 2).setText("Abstand Regalboden")                      # Bedeutung selbst ändern
    assert d.als_vorlage_speichern("Regal 3 Böden") == "Regal 3 Böden"
    d.vorlage_laden(0)

    def galerie(g):
        gesehen["namen"] = list(g.namen)
        g.liste.setCurrentRow(len(g.namen) - 1)
        return QDialog.Accepted
    assert d.vorlagen_galerie(galerie) == "Regal 3 Böden"
    assert len(d.k["elemente"]) == 16 and d.k["parameter_text"]["A"] == "Abstand Regalboden"
    return QDialog.Rejected


seite.konstruktion_generator(dialog=eigene)
assert gesehen["namen"][-1] == "Regal 3 Böden" and list(ke.eigene_lesen(db)) == ["Regal 3 Böden"]
assert ke.EIGENE in lernen.EINSTELLUNGEN_GETEILT
dort = json.dumps({"Tisch": dict(konstruktion=ko.neu("x"), geaendert="2026-12-11T18:00:00")})
gemischt = json.loads(lernen.mischen(ke.EIGENE, json.dumps(db.einstellung(ke.EIGENE)), dort))
assert set(gemischt) == {"Regal 3 Böden", "Tisch"}                        # Kollege: beide bleiben
ke.eigene_loeschen(db, "Regal 3 Böden")
assert ke.eigene_lesen(db) == {} and db.einstellung(ke.EIGENE)["Regal 3 Böden"]["geloescht"]
ok("Eigene Vorlagen: speichern mit eigener Bedeutung, in der Bildauswahl laden, über den gemeinsamen Ordner gemischt, "
   "Löschen als Eintrag (kommt nicht vom Kollegen zurück)")

db.schliessen()
print("Rahmen- und Gestellgenerator im Angebot: alle Tests bestanden.")
