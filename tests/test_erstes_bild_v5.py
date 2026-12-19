"""Erstes Bild schneller (Plan „STEP sofort beim Klick anzeigen“, Patrick 17.12.2026, Paket V5).

Geprüft:
- der Vorschau-Prozess liefert je Dreieck die STEP-Fläche ("fk"/"tf" wie die Messung): Modell.dreiecke_f vollständig,
  Flächenarten aus dem Katalog, gleiche Zahl Dreiecke wie ohne Katalog
- Körperkanten (ansicht3d.Modell._kanten_rechnen_roh) bitgleich zum Stand vor V5 (Referenz unten unverändert
  kopiert): Vorschaunetze mit und ohne Katalog, gemessene Netze, zwei Kantenwinkel
- Vorschaunetz mit Katalog: Körperkanten und glatte Übergänge werden gefunden

Aufruf: python tests/test_erstes_bild_v5.py
"""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import ansicht3d as a3d  # noqa: E402
from rohrlaser import step, vorschau_netz  # noqa: E402

BEFEHL = step.messprogramm(HIER.parent / "programm")
assert BEFEHL, "STEP-Messung fehlt"
DATEIEN = [HIER / "step_importengine" / "I05_Baugruppe_48Teile.step", HIER / "step_konturen" / "K07_U80x40x4_Lage.step",
           HIER / "step_konturen" / "K01_RE60x40x3_Konturen.step"]
TMP = Path(tempfile.mkdtemp(prefix="test_v5_"))


def alt_kanten(self, grenze):
    """Stand vor V5 (17.12.2026, sum() mit Generatoren), unverändert kopiert: Referenz für bitgleich. Körperkanten und glatte Übergänge (für Umrisslinien) suchen: (kanten, glatte, klassen). grenze: cos des
    Erkennungswinkels (Einstellung Kantenwinkel): flachere Übergänge sind keine Kante, Netzdreiecke in einer
    Fläche nie. klassen je Kante: a3d.KANTE_AUSSEN oder a3d.KANTE_INNEN (nur Innenwand: Innenecken, Lochränder innen,
    Innenkante der Stirnfläche)."""
    kanten, glatte, klassen = [], [], []
    if len(self.dreiecke) > a3d.KANTEN_MAX:
        return kanten, glatte, klassen
    p = self.punkte
    nummer, ebenen = self.ebenen()
    gross = 0.1 * max((e["flaeche"] for e in ebenen), default=0.0)     # „große“ ebene Fläche

    def schl(i):
        return (round(p[i][0], 2), round(p[i][1], 2), round(p[i][2], 2))
    seiten = {}
    for nr, (i, j, k, _, n) in enumerate(self.dreiecke):
        a, b, c = schl(i), schl(j), schl(k)
        for x, y in ((a, b), (b, c), (c, a)):
            if x != y:
                seiten.setdefault((x, y) if x < y else (y, x), []).append(nr)
    flaeche_nr = self.dreiecke_f if len(self.dreiecke_f) == len(self.dreiecke) else None
    breiten, punkte_je = {}, {}

    def breite(e, a, b):
        """Breite der ebenen Fläche e quer zur Kante a-b: Fläche / Ausdehnung längs der Kante."""
        r = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        lg = math.sqrt(sum(c * c for c in r)) or 1.0
        r = tuple(c / lg for c in r)
        key = (id(e), round(r[0], 2), round(r[1], 2), round(r[2], 2))
        if key not in breiten:
            # je Ebene die Punkte nur einmal (Supportpaket 02.12.2026: 3D-Vorrechnen großer Baugruppen 20 s);
            # gleiche Rechnung in gleicher Reihenfolge wie sum(p·r): Ergebnis bitgleich
            pts = punkte_je.get(id(e))
            if pts is None:
                pts = punkte_je[id(e)] = [p[x] for x in {x for d in e["dreiecke"] for x in self.dreiecke[d][:3]}]
            r0, r1, r2 = r
            t = [q[0] * r0 + q[1] * r1 + q[2] * r2 for q in pts]
            breiten[key] = e["flaeche"] / max(max(t) - min(t), 1e-6)
        return breiten[key]
    for (a, b), drei in seiten.items():
        ns = [self.dreiecke[d][4] for d in drei]
        if len(ns) == 2 and flaeche_nr is not None and flaeche_nr[drei[0]] is not None \
                and flaeche_nr[drei[0]] == flaeche_nr[drei[1]]:
            # 20.11.2026 (Patrick: Linien mitten im Rohr): zwei Dreiecke derselben STEP-Fläche (Flächenkatalog
            # der Messung) – nie eine Kante, auch wenn die Vernetzung um ein Loch schmale Dreiecke mit
            # abweichender Normale oder kleine „Ebenen“ neben langen Streifen erzeugt
            glatte.append((a, b, ns[0], ns[1]))
            continue
        if len(ns) == 2:
            cos = sum(ns[0][q] * ns[1][q] for q in range(3))
            e0, e1 = ebenen[nummer[drei[0]]], ebenen[nummer[drei[1]]]
            # Tangentenkante: Übergang einer großen ebenen Fläche in eine Rundung (z. B. Eckradius eines
            # Quadratrohrs), wie die Kanten im CAD
            f0, f1 = sorted((e0["flaeche"], e1["flaeche"]))
            tangente = e0 is not e1 and cos < 0.99995 and f1 >= gross and f1 > 3 * f0
            if tangente and flaeche_nr is None:
                # ohne Flächenkatalog (ältere Messung, Editor): nur wenn die ebene Fläche quer zur Kante
                # deutlich breiter ist als die Facette daneben – sonst ist es ein Streifen derselben Rundung
                # (Rundrohr: lange Facetten neben den kleinen um ein Loch)
                gr, kl = (e1, e0) if e1["flaeche"] >= e0["flaeche"] else (e0, e1)
                w = breite(gr, a, b)
                tangente = w >= a3d.TANGENTE_BREITE and w >= 3 * breite(kl, a, b)
            if cos > grenze and not tangente:
                glatte.append((a, b, ns[0], ns[1]))
                continue
        n = tuple(sum(x[q] for x in ns[:2]) for q in range(3))
        betrag = math.sqrt(sum(c * c for c in n)) or 1.0
        kanten.append((a, b, tuple(c / betrag for c in n)))
        arten = {self.dreiecke[d][3] for d in drei}
        klassen.append(a3d.KANTE_INNEN if "I" in arten and not arten & a3d.AUSSEN_ARTEN else a3d.KANTE_AUSSEN)
    return kanten, glatte, klassen



try:
    netze = []
    for d in DATEIEN:
        t = TMP / d.stem
        p = subprocess.run(BEFEHL + ["--vorschau", str(t / "v"), str(d)], capture_output=True, text=True, timeout=300)
        assert p.returncode == 0, p.stderr[-1500:]
        for b in sorted((t / "v").glob("*.bin")):
            kopf, n = vorschau_netz.netz_lesen(b)
            dreiecke = sum(len(v) for v in n["t"].values()) // 3
            assert n.get("fk") and n.get("tf"), "Vorschaunetz ohne Flächenkatalog"
            assert sum(len(v) for v in n["tf"].values()) == dreiecke and set(n["tf"]) == set(n["t"])
            assert all(f.get("a") in ("Ebene", "Zylinder", "Kegel", "Kugel", "Torus", "Freiform") for f in n["fk"])
            m = a3d.Modell(n)
            assert len(m.dreiecke_f) == len(m.dreiecke) and None not in m.dreiecke_f
            ohne = {k: v for k, v in n.items() if k not in ("fk", "tf")}
            assert len(a3d.Modell(ohne).dreiecke) == len(m.dreiecke)
            netze += [(f"{d.name} Vorschau {kopf['stufe']}", n), (f"{d.name} Vorschau {kopf['stufe']} ohne Katalog", ohne)]
        subprocess.run(BEFEHL + ["--ausgabe", str(t / "m.txt"), "--netze", str(t / "n"), str(d)], capture_output=True,
                       timeout=600, check=True)
        for j in sorted((t / "n").glob("*.json"))[:2]:
            n = json.loads(j.read_text(encoding="utf-8"))
            if isinstance(n, dict) and n.get("p"):
                netze.append((f"{d.name} gemessen {j.name}", n))
    assert len(netze) >= 12, len(netze)
    print("OK: Vorschaunetz mit Flächenkatalog wie die Messung")

    for name, n in netze:
        for grenze in (a3d.KANTEN_WINKEL, math.cos(math.radians(60))):
            neu = a3d.Modell(n)._kanten_rechnen_roh(grenze)
            alt = alt_kanten(a3d.Modell(n), grenze)
            assert repr(neu) == repr(alt), f"nicht bitgleich: {name} (Winkel {grenze})"
    print(f"OK: Körperkanten bitgleich zum Stand vor V5 ({len(netze)} Netze, 2 Kantenwinkel)")

    name, n = netze[0]
    m = a3d.Modell(n)
    kanten, glatte, _ = m._kanten_rechnen_roh()
    assert kanten and glatte, name
    print("OK: Kanten im Vorschaunetz mit Katalog")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print("ALLE TESTS BESTANDEN")
