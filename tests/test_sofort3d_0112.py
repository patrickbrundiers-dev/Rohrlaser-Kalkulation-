"""Sofortige 3D-Vorschau beim STEP-Import (Entwicklungsauftrag Patrick 01.12.2026, sofort3d.py, step_vorschau3d.py).

Geprüft (Abschnitte 4, 6, 7, 8 und 10 des Auftrags):
- Vorschau-Prozess: grobes, dann feines Netz; Lage und Größe wie die exakte STEP-Geometrie (Hüllquader innerhalb der
  Sehnenabweichung); je Körper eine Farbe; Zoll-Datei in mm; IGES; fehlerhafte und leere Dateien melden statt Absturz
- Zwischenspeicher: Schlüssel aus dem Inhalt (gleicher Inhalt unter anderem Namen = Treffer, anderer Inhalt = kein
  Treffer), beschädigter Eintrag wird verworfen und neu gerechnet, Ergebnis gleich
- Messwerte bitgleich, wenn die Vorschau gleichzeitig läuft
- 3D-Ansicht: Vorschau = nur Bild (Messen/Teil messen gesperrt), Netz tauschen behält den Blick
- VorschauLauf: Generation (Meldungen eines beendeten Laufs zählen nicht), beenden räumt Prozess und Ordner weg
- Importfenster (Angebot): zeigt die Vorschau, Zustände, Abbrechen meldet canceled, close beendet die Vorschau;
  AngebotSeite._messen mit Vorschau liefert dieselben Messwerte
- STEP-Viewer: Vorschau während der Messung, danach die gemessenen Teile (nicht mehr nur Bild)

Aufruf: python tests/test_sofort3d_0112.py   (QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

import step_vorschau3d  # noqa: E402
from rohrlaser import sofort3d, step, vorschau_netz  # noqa: E402

app = QApplication.instance() or QApplication([])
ORDNER = HIER.parent / "programm"
BEFEHL = step.messprogramm(ORDNER)
assert BEFEHL, "STEP-Messung fehlt"
K07 = HIER / "step_konturen" / "K07_U80x40x4_Lage.step"
I05 = HIER / "step_importengine" / "I05_Baugruppe_48Teile.step"
ZOLL = HIER / "step_import" / "I01_RE60x40x2_L1000_Zoll.step"
DEFEKT = HIER / "step_import" / "I05_defekt.step"
LEER = HIER / "step_import" / "I06_leer.step"
TMP = Path(tempfile.mkdtemp(prefix="test_sofort3d_"))


def vorschau(dateien, ziel, cache=None, stufen="grob,fein"):
    p = subprocess.run(BEFEHL + ["--vorschau", str(ziel), "--stufen", stufen]
                       + (["--cache", str(cache)] if cache else []) + [str(d) for d in dateien],
                       capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert p.returncode == 0, p.stderr[-2000:]
    zeilen = [sofort3d.zeile_lesen(z) for z in p.stdout.splitlines()]
    return [z for z in zeilen if z]


def huelle(netz):
    p = netz["p"]
    xs, ys, zs = p[0::3], p[1::3], p[2::3]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def exakt(pfad):
    form = step_vorschau3d.lesen(pfad)
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(form, box, False, False)
    a, b = box.CornerMin(), box.CornerMax()
    return (a.X(), a.Y(), a.Z(), b.X(), b.Y(), b.Z())


# ------------------------------------------------------------------ Vorschau-Prozess
z = vorschau([K07, I05], TMP / "v1", TMP / "cache")
stufen = [(d["nr"], d["stufe"]) for d in z]
assert stufen == [(1, "grob"), (1, "fein"), (2, "grob"), (2, "fein")], z
for d in z:
    kopf, netz = vorschau_netz.netz_lesen(d["netz"])
    assert netz["vorschau"] == d["stufe"] and netz["global"] and kopf["dreiecke"] == d["dreiecke"] > 0, d
    assert not d["speicher"], d
fein, grob = vorschau_netz.netz_lesen(z[3]["netz"])[1], vorschau_netz.netz_lesen(z[2]["netz"])[1]
assert step_vorschau3d.dreiecke_von(fein) > step_vorschau3d.dreiecke_von(grob), "fein hat mehr Dreiecke"
assert z[2]["koerper"] == 48 and len(grob["t"]) == 12, (z[2], list(grob["t"]))       # je Körper eine Farbe F0..F11
print(f"OK: Vorschau grob/fein für K07 und I05 (48 Körper), {z[2]['dreiecke']} → {z[3]['dreiecke']} Dreiecke")

# Lage und Größe wie die STEP-Geometrie (innerhalb der Sehnenabweichung; Rundung 0,01 mm)
for pfad, d in ((K07, z[1]), (I05, z[3]), (ZOLL, vorschau([ZOLL], TMP / "v2")[1])):
    kopf, netz = vorschau_netz.netz_lesen(d["netz"])
    h, e = huelle(netz), exakt(pfad)
    tol = kopf["abweichung_mm"] + 0.02
    assert all(abs(a - b) <= tol for a, b in zip(h, e)), (pfad.name, h, e, tol)
    print(f"OK: {pfad.name}: Hüllquader der Vorschau = STEP (±{tol:.2f} mm), Länge "
          f"{max(e[3] - e[0], e[4] - e[1], e[5] - e[2]):.1f} mm")
h = huelle(vorschau_netz.netz_lesen(vorschau([ZOLL], TMP / "v3", stufen="grob")[0]["netz"])[1])
assert 990 < max(h[3] - h[0], h[4] - h[1], h[5] - h[2]) < 1010, h        # Zoll-Datei in mm (L1000)
print("OK: Zoll-Datei in mm")

# Fehlerhafte und leere Datei: Meldung statt Absturz; anderes Format: Hinweis
for pfad in (DEFEKT, LEER):
    d = vorschau([pfad], TMP / "v4")
    assert len(d) == 1 and d[0].get("fehler") and not d[0].get("netz"), (pfad.name, d)
tubx = TMP / "teil.tubx"
tubx.write_text("<x/>", encoding="utf-8")
d = vorschau([tubx], TMP / "v4")
assert d and "nur für STEP und IGES" in d[0]["fehler"], d
print("OK: fehlerhafte/leere Datei und anderes Format werden gemeldet")

# IGES
from OCP.IGESControl import IGESControl_Writer  # noqa: E402
iges = TMP / "T04.igs"
w = IGESControl_Writer("MM", 1)
w.AddShape(step_vorschau3d.lesen(HIER / "step" / "T04_RE60x40x3_Gehrung.step"))
w.ComputeModel()
assert w.Write(str(iges))
d = vorschau([iges], TMP / "v5", stufen="grob")
assert d and d[0].get("netz") and d[0]["dreiecke"] > 0, d
print("OK: IGES-Vorschau")

# ------------------------------------------------------------------ Zwischenspeicher
z2 = vorschau([K07, I05], TMP / "v6", TMP / "cache")
assert all(d["speicher"] for d in z2), z2
for a, b in zip(z, z2):
    assert vorschau_netz.netz_lesen(a["netz"])[1] == vorschau_netz.netz_lesen(b["netz"])[1], a["stufe"]
kopie = TMP / "anderer_name.step"
shutil.copy(K07, kopie)
assert vorschau([kopie], TMP / "v7", TMP / "cache")[0]["speicher"], "gleicher Inhalt = Treffer"
geaendert = TMP / "K07_geaendert.step"
geaendert.write_bytes(K07.read_bytes().replace(b"ENDSEC;", b"ENDSEC;\n/* geaendert */", 1))
assert not vorschau([geaendert], TMP / "v7", TMP / "cache")[0]["speicher"], "anderer Inhalt = kein Treffer"
schl = step_vorschau3d.schluessel(K07, "grob")
assert schl != step_vorschau3d.schluessel(K07, "fein") and schl == step_vorschau3d.schluessel(kopie, "grob")
eintrag = TMP / "cache" / (step_vorschau3d.VORSILBE + schl) / "netz.bin"
eintrag.write_bytes(eintrag.read_bytes()[:-40])         # beschädigt
assert step_vorschau3d.speicher_laden(TMP / "cache", schl) is None and not eintrag.parent.exists()
d = vorschau([K07], TMP / "v8", TMP / "cache", stufen="grob")
assert not d[0]["speicher"] and vorschau_netz.netz_lesen(d[0]["netz"])[1] == vorschau_netz.netz_lesen(z[0]["netz"])[1]
assert vorschau([K07], TMP / "v9", TMP / "cache", stufen="grob")[0]["speicher"]
print("OK: Zwischenspeicher (Inhalt statt Name, beschädigter Eintrag neu gerechnet, gleiches Netz)")

# Format: unvollständige Netze werden nie gezeigt
assert not vorschau_netz.netz_gueltig(dict(p=[0, 0, 0], t={"F0": [0, 0, 1]}))
assert not vorschau_netz.netz_gueltig(dict(p=[0, 0, float("nan")] * 3, t={"F0": [0, 1, 2]}))
assert vorschau_netz.netz_gueltig(dict(p=[0, 0, 0, 1, 0, 0, 0, 1, 0], t={"F0": [0, 1, 2]}))
kaputt = TMP / "kaputt.bin"
kaputt.write_bytes(b"nicht zlib")
assert vorschau_netz.netz_lesen(kaputt) is None
print("OK: Netzprüfung")

# ------------------------------------------------------------------ Messwerte bitgleich mit Vorschau daneben
K01 = HIER / "step_konturen" / "K01_RE60x40x3_Konturen.step"


def messen(mit_vorschau):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        v = subprocess.Popen(BEFEHL + ["--vorschau", str(t / "v"), str(K01)], stdout=subprocess.DEVNULL) \
            if mit_vorschau else None
        subprocess.run(BEFEHL + ["--ausgabe", str(t / "m.txt"), "--json", str(t / "m.json"), "--netze", str(t / "n"),
                                 str(K01)], check=True, capture_output=True, env=dict(os.environ, PYTHONHASHSEED="0"))
        if v:
            v.wait(60)
        js = json.loads((t / "m.json").read_text(encoding="utf-8"))
        js.pop("erzeugt", None)
        return js, (t / "m.txt").read_text(encoding="utf-8")


assert messen(False) == messen(True), "Messwerte mit Vorschau daneben anders"
print("OK: Messwerte bitgleich, wenn die Vorschau gleichzeitig läuft")

# ------------------------------------------------------------------ 3D-Ansicht: nur Bild, Blick bleibt
from rohrlaser.ansicht3d import Ansicht3DMitKnoepfen  # noqa: E402

aw = Ansicht3DMitKnoepfen()
aw.resize(600, 400)
a = aw.ansicht
aw.setzen(grob, "Vorschau")
assert a.nur_bild() and not aw.leiste.messen.isEnabled() and not aw.leiste.teil.isEnabled()
a.messen_setzen(True)
assert not a.messen, "Messen in der Vorschau gesperrt"
a.drehen(1, 1)
a.zoomen(2.0)
vorher = a.kamera()
aw.setzen(fein, "Vorschau", kamera_behalten=True)
assert a.kamera() == vorher, (a.kamera(), vorher)
assert abs(max(a.modell.max) - max(huelle(grob)[3:])) < 10       # gleiches Modell, nur feiner
gemessen = dict(fein)
gemessen.pop("vorschau")
aw.setzen(gemessen, "gemessen")
assert not a.nur_bild() and aw.leiste.messen.isEnabled() and a.kamera() != vorher   # neues Modell: neuer Blick
print("OK: 3D-Ansicht: Vorschau nur Bild (Messen gesperrt), Netztausch behält den Blick")

# Große Vorschau schattiert (erstes Bild schneller), danach wieder die Darstellung des Benutzers
from rohrlaser.ansicht3d import MIT_KANTEN, SCHATTIERT  # noqa: E402

a.darstellung_setzen(MIT_KANTEN)
gross = dict(p=[0, 0, 0, 100, 0, 0, 0, 100, 0], t={"F0": [0, 1, 2] * (sofort3d.SCHATTIERT_AB + 1)}, vorschau="grob")
sofort3d.zeigen(aw, gross, "Vorschau")
assert a.darstellung == SCHATTIERT
sofort3d.zeigen(aw, grob, "Vorschau", kamera_behalten=True)
sofort3d.ende(aw)
assert a.darstellung == MIT_KANTEN and aw.leiste.darstellung.currentText() == MIT_KANTEN
sofort3d.zeigen(aw, grob, "Vorschau")
assert a.darstellung == MIT_KANTEN, "kleines Modell: Darstellung bleibt"
print("OK: große Vorschau schattiert, danach Darstellung des Benutzers")


# ------------------------------------------------------------------ VorschauLauf: Generation, beenden
def warten(bedingung, s=120):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        schleife = QEventLoop()
        QTimer.singleShot(30, schleife.quit)
        schleife.exec()
    return bedingung()


erhalten = []
lauf1 = sofort3d.VorschauLauf(BEFEHL, [I05])
lauf1.netz_da.connect(lambda nr, st, n, k: erhalten.append((1, st)))
lauf1.beenden()                       # gleich ersetzt (zweite Datei geöffnet)
assert not lauf1.ordner.exists() and not lauf1.laeuft()
lauf2 = sofort3d.VorschauLauf(BEFEHL, [K07])
lauf2.netz_da.connect(lambda nr, st, n, k: erhalten.append((2, st)))
assert lauf2.nummer > lauf1.nummer
assert warten(lambda: (2, "fein") in erhalten), erhalten
assert all(x[0] == 2 for x in erhalten), erhalten
ordner = lauf2.ordner
lauf2.beenden()
assert not ordner.exists()
print("OK: VorschauLauf: nur der aktuelle Lauf meldet, beenden räumt Prozess und Ordner weg")

# ------------------------------------------------------------------ Importfenster (Angebot)
fe = sofort3d.ImportFenster("STEP-Dateien werden gemessen …", "Abbrechen", 0, 1, None)
assert fe.balken.maximum() == 0, "eine Datei: Balken ohne erfundene Prozent"
fe.vorschau_starten(BEFEHL, [str(I05)])
assert fe.zustand.text() == sofort3d.EINLESEN
assert warten(lambda: fe.gezeigt == (1, "fein")), (fe.gezeigt, fe.meldungen)
assert fe.ansicht.ansicht.nur_bild() and fe.erstes_bild_s is not None and fe.isVisible()
assert fe.zustand.text() == sofort3d.FEIN
abbruch = []
fe.canceled.connect(lambda: abbruch.append(1))
fe.reject()                                       # Esc
assert abbruch == [1] and fe.wasCanceled()
lauf = fe.lauf
fe.close()
assert not lauf.ordner.exists() and not fe.isVisible()
fe2 = sofort3d.ImportFenster("x", "Abbrechen", 0, 3, None)
assert fe2.balken.maximum() == 3                  # mehrere Dateien: Fortschritt über die Dateien
fe2.vorschau_starten(BEFEHL, [str(TMP / "teil.tubx")])
assert fe2.zustand.text() == sofort3d.OHNE and fe2.lauf is None
fe2.close()
print(f"OK: Importfenster: Vorschau nach {fe.erstes_bild_s:.2f} s, Zustände, Abbrechen, Aufräumen")

# AngebotSeite._messen mit Vorschau: gleiche Messwerte wie ohne
from rohrlaser.angebot_fenster import AngebotSeite  # noqa: E402


class _F:
    stumm = False
    step_drop_laeuft = True


class _Db:
    def __init__(self, vorschau_an):
        self.an = vorschau_an

    def einstellung(self, name):
        return None if self.an else "nein"


class _Stub(QWidget):
    def __init__(self, an):
        super().__init__()
        self.f, self.db = _F(), _Db(an)


def angebot_messen(an):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        stub = _Stub(an)
        befehl = BEFEHL + ["--ausgabe", str(t / "m.txt"), "--json", str(t / "m.json"), str(I05)]
        assert AngebotSeite._messen(stub, befehl, 1, t / "m.txt", vorschau=(BEFEHL, [str(I05)])) is True
        return (t / "m.txt").read_text(encoding="utf-8")


assert angebot_messen(True) == angebot_messen(False)
print("OK: Angebot: Messung mit Importfenster und Vorschau liefert dieselben Messwerte")

# ------------------------------------------------------------------ STEP-Viewer
from rohrlaser.step_viewer_fenster import StepViewer  # noqa: E402

v = StepViewer(None, None, programmordner=ORDNER)
v.show()
assert v.oeffnen(I05)
assert warten(lambda: v.ansicht.ansicht.nur_bild() or v.mes is not None), "keine Vorschau"
vorschau_gesehen = v.ansicht.ansicht.nur_bild()
assert warten(lambda: v._lauf is None and v.mes is not None, 600), "Messung nicht fertig"
assert not v.ansicht.ansicht.nur_bild() and v._vorschau is None
assert vorschau_gesehen and v.anzeige.get("vorschau_s") is not None, v.anzeige
assert v.anzeige["vorschau_s"] < v.anzeige["erstes_bild_s"], v.anzeige
print(f"OK: STEP-Viewer: Vorschau nach {v.anzeige['vorschau_s']:.2f} s, gemessenes Modell nach "
      f"{v.anzeige['erstes_bild_s']:.2f} s")
v.close()

shutil.rmtree(TMP, ignore_errors=True)
print("Alle Tests der sofortigen 3D-Vorschau bestanden.")
