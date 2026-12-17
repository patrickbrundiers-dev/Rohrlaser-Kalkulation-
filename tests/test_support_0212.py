"""Supportpaket Patrick 02.12.2026 (0.9.608, behoben in 0.9.613):

L1 Lesemodus „update_netz.cp312-win_amd64.pyd fremd“: 0.9.608 über den Ordner von 0.9.600 entpackt, das seit #752
   gelöschte Modul blieb liegen (Prüfung und Wegräumen in tests/test_echtheit.py).
L2 Lizenzprotokoll: Entwickler-Sitzung statt „gueltig, Lizenz ?“; Lesemodus vor der Hauptadmin-Anmeldung mit Zusatz.
D1 Rechenmerker „database or disk is full“ (23.11.): ganzer Merker für den Lauf aus, Diagnose ROT „Datenträger voll“.
B1 Schweißbaugruppe mit 136 Teilen: „BG: 3D zeigen“ 20–24 s. Flächenraster nur, wenn eine Naht einen Verlauf hat
   (sonst nicht gebaut); Flaechen und Kanten schneller – gleiche Ergebnisse wie die bisherige Rechnung (Referenz hier
   kopiert).

Aufruf: python tests/test_support_0212.py
"""
import math
import os
import random
import sqlite3
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import baugruppe_ansicht as ba, dauermerker, diagnose, lizenz  # noqa: E402


def ok(text):
    print("OK    ", text)


# ---------------------------------------------------------------- L2 Lizenzprotokoll
class Stelle:
    _protokoll_zustand = lizenz.LizenzStelle._protokoll_zustand

    def __init__(self, ordner, noetig=False):
        self.ordner, self.noetig = ordner, noetig

    def hauptadmin_noetig(self):
        return self.noetig


with tempfile.TemporaryDirectory() as t:
    s = Stelle(t)
    z = lizenz.Zustand("gueltig", "R1", {}, grund="Programmdateien verändert (x fremd)", durchsetzung=True,
                       entwickler=True)
    s._protokoll_zustand(z)
    zeilen = lizenz.protokoll_lesen(t)
    assert len(zeilen) == 1 and "Entwickler-Sitzung, voller Zugriff (Lizenz dieser Installation: Programmdateien " \
        "verändert (x fremd))" in zeilen[0] and "Lizenz ?" not in zeilen[0], zeilen
    ok("Entwickler-Sitzung steht als solche im Lizenzprotokoll (vorher „gueltig, Lizenz ?“)")
    s2 = Stelle(t, noetig=True)
    s2._protokoll_zustand(lizenz.Zustand("lesemodus", "R1", {}, grund="keine Lizenz geladen", durchsetzung=True))
    assert lizenz.protokoll_lesen(t)[-1].endswith("Lesemodus (keine Lizenz geladen) – Hauptadmin-Anmeldung steht aus")
    s2._protokoll_zustand(lizenz.Zustand("admin", "R1", {}, durchsetzung=True, hauptadmin=True))
    assert lizenz.protokoll_lesen(t)[-1].endswith("Zustand: Hauptadmin angemeldet")
    ok("Lesemodus vor der Hauptadmin-Anmeldung mit Zusatz „Hauptadmin-Anmeldung steht aus“")

# ---------------------------------------------------------------- D1 Datenträger voll
assert dauermerker._ist_voll(sqlite3.OperationalError("database or disk is full"))
assert not dauermerker._ist_voll(sqlite3.OperationalError("database is locked"))
alt = (dauermerker._aus, dauermerker._voll, dauermerker._voll_aus)
try:
    dauermerker._voll_melden(Path("A154.db"))
    assert dauermerker.voll() and dauermerker._aus
    befunde = diagnose.befunde(dict(diagnose.stand(), datentraeger_voll=True, cache_aus=True))
    assert befunde and befunde[0][0] == diagnose.ROT and "Datenträger voll" in befunde[0][1], befunde
    assert not any("Merker über den Neustart" in b[1] for b in befunde), befunde
finally:
    dauermerker._aus, dauermerker._voll, dauermerker._voll_aus = alt
ok("voller Datenträger: Merker für den Lauf aus, Diagnose ROT „Datenträger voll“ statt nur GELB")


# ---------------------------------------------------------------- B1 Flächen und Kanten
def flaechen_ref(netz, ohne=("SN", "SV", "SH", "SX")):
    """Flaechen.__init__ bis 0.9.611 (Referenz)."""
    p = netz.get("p") or []
    dreiecke, raster, huellen = [], {}, []
    for art, idx in (netz.get("t") or {}).items():
        if art in ohne:
            continue
        for i in range(0, len(idx) - 2, 3):
            a, b, c = (tuple(p[3 * idx[i + j]:3 * idx[i + j] + 3]) for j in range(3))
            kreuz = ba._kreuz(ba._sub(b, a), ba._sub(c, a))
            n = ba._einheit(kreuz)
            if n is None:
                continue
            nr = len(dreiecke)
            dreiecke.append((a, b, c, n, math.sqrt(ba._dot(kreuz, kreuz)) / 2))
            mn, mx = [min(a[k], b[k], c[k]) for k in range(3)], [max(a[k], b[k], c[k]) for k in range(3)]
            huellen.append((mn[0], mn[1], mn[2], mx[0], mx[1], mx[2]))
            lo = [math.floor(mn[k] / ba.ZELLE) for k in range(3)]
            hi = [math.floor(mx[k] / ba.ZELLE) for k in range(3)]
            for x in range(lo[0], hi[0] + 1):
                for y in range(lo[1], hi[1] + 1):
                    for z in range(lo[2], hi[2] + 1):
                        raster.setdefault((x, y, z), []).append(nr)
    return dreiecke, raster, huellen


rnd = random.Random(212)
for versuch in range(20):
    pkt = []
    for _ in range(rnd.randint(3, 400)):
        basis = [rnd.uniform(-500, 500) for _ in range(3)]
        pkt += basis + [basis[k] + rnd.uniform(-8, 8) for k in range(3)]
        if rnd.random() < 0.3:          # lange, dünne Dreiecke über viele Zellen und entartete
            pkt += [basis[0] + rnd.uniform(-300, 300), basis[1], basis[2] + rnd.uniform(-1e-9, 1e-9)]
        else:
            pkt += [basis[k] + rnd.uniform(-8, 8) for k in range(3)]
    while len(pkt) % 9:
        pkt.append(0.0)
    n = len(pkt) // 3
    dreier = list(range(n - n % 3))         # je drei Punkte nah beieinander (kleine und lange, dünne Dreiecke)
    netz = dict(p=pkt, t={"A": dreier[:len(dreier) // 2 // 3 * 3], "SN": [0, 1, 2],
                          "I": dreier[len(dreier) // 2 // 3 * 3:]})
    f = ba.Flaechen(netz)
    assert (f.dreiecke, f.raster, f.huellen) == flaechen_ref(netz), versuch
    for _ in range(20):
        q = tuple(rnd.uniform(-500, 500) for _ in range(3))
        f.an(q)
ok("Flächen an den Nähten: gleiche Dreiecke, Hüllen und Raster wie bisher (20 zufällige Netze)")

aufrufe = []
netz = dict(p=[0.0] * 9, t={"A": [0, 1, 2]})
assert ba.naehte_einsetzen(netz, [], lambda: aufrufe.append(1)) == 0 and not aufrufe
assert ba.naehte_einsetzen(netz, [("SN", [], "Kehlnaht", 3)], lambda: aufrufe.append(1)) == 0 and not aufrufe
assert "l" in netz and "ln" in netz
ok("ohne Nahtverlauf baut die Baugruppe kein Flächenraster (vorher Sekunden bei großen Baugruppen)")

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import ansicht3d  # noqa: E402

app = QApplication.instance() or QApplication([])


# Netz ohne Flächenkatalog (wie die Baugruppe): Tangentenkanten gehen über breite(); Rundrohr-Streifen neben Platten
pkt, idx = [], []
for k in range(24):
    w0, w1 = 2 * math.pi * k / 24, 2 * math.pi * (k + 1) / 24
    for z0, z1 in ((0, 200), (200, 400)):
        ecken = [(30 * math.cos(w0), 30 * math.sin(w0), z0), (30 * math.cos(w1), 30 * math.sin(w1), z0),
                 (30 * math.cos(w1), 30 * math.sin(w1), z1), (30 * math.cos(w0), 30 * math.sin(w0), z1)]
        for tri in ((0, 1, 2), (0, 2, 3)):
            for j in tri:
                idx.append(len(pkt) // 3)
                pkt += list(ecken[j])
for tri in (((-30, -30, 0), (30, -30, 0), (30, 30, 0)), ((-30, -30, 0), (30, 30, 0), (-30, 30, 0)),
            ((30, -30, 0), (90, -30, 0), (90, 30, 0)), ((30, -30, 0), (90, 30, 0), (30, 30, 0))):
    for q in tri:
        idx.append(len(pkt) // 3)
        pkt += list(q)
m = ansicht3d.Modell(dict(p=pkt, t={"A": idx}))
kanten, glatte, klassen = m._kanten_rechnen_roh()
assert kanten and glatte, (len(kanten), len(glatte))
ok(f"Kanten der Baugruppe ohne Flächenkatalog: {len(kanten)} Kanten, {len(glatte)} glatte Übergänge")

print("Alle Prüfungen bestanden.")
