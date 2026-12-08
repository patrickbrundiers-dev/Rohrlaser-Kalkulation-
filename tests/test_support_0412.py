"""Supportpaket 04.12.2026 (0.9.638, ohne Text):
- S1 „Satz in 3D“: jeder Klick auf ein Teil rechnete glatte Normalen und Körperkanten des ganzen Satzes neu (4 s Klick,
  danach 3 s „3D: Bild zeichnen (OpenGL)“). Gleiche Geometrie, nur andere Farben: die Anzeigedaten werden vom vorigen
  Modell übernommen und sind genau so, wie sie frisch gerechnet wären; andere Geometrie oder andere Innenwand rechnet
  weiter neu.
- S2 Absturz („access violation“) im Fenster „Materialpreise aus ERP-CSV“: eine Wahl in der Prüfliste füllte die Tabelle
  neu und löschte dabei das Auswahlfeld, das gerade sein Signal sendete – jetzt erst nach dem Signal (Test in
  tests/test_erp_preise.py, hier nur der Ablauf im Quelltext).
- S3 „Angebotsdokument erstellen“: 3D-Bilder je Position nur einmal je geöffnetem Angebot gezeichnet (vorher 10–12 s und
  rund 500 MB mehr Speicher je Aufruf), neu bei geändertem Netz; Schritte im Zeitwächter.
- S4 STEP-Import prüfen: Knopf „Zukaufteile (n) …“ und Filter „3D: alle Teile“ nie als eigenes Fenster (geister.py).
- S5 Angebots-Check nach Pause: jeder Teil als eigener Abschnitt im Zeitwächter, Ergebnis unverändert.

Aufruf: python tests/test_support_0412.py
"""
import os
import sys
from pathlib import Path

HIER = Path(__file__).parent
PROGRAMM = HIER.parent / "programm"
sys.path.insert(0, str(PROGRAMM))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import ansicht3d, rohr3d, tempo  # noqa: E402
from rohrlaser import schneidweg as sw  # noqa: E402
from rohrlaser.netz_daten import baugruppe  # noqa: E402

QELLE = PROGRAMM / "rohrlaser"


def ok(t):
    print("OK    ", t)


RR = dict(form="Rundrohr", a=48.3, wand=3)
QR = dict(form="Quadratrohr", a=40, b=40, wand=3, profil_id="QR 40x40x3")
EING = dict(a={}, b={}, konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100)])


def satz_netze():
    """Drei Rohre in Einbaulage (ein Rundrohr mit Rundungen für glatte Normalen, zwei Quadratrohre)."""
    teile = [rohr3d.netz(EING, RR, 400), rohr3d.netz(EING, QR, 300), rohr3d.netz(EING, QR, 250)]
    lagen = [[0, 0, 0, 0, 0, 1, 1, 0, 0], [100, 0, 0, 1, 0, 0, 0, 1, 0], [0, 150, 0, 0, 1, 0, 1, 0, 0]]
    return [dict(n, lage=lage) for n, lage in zip(teile, lagen)]


def vergleich(m, frisch):
    assert m.glatte_normalen() == frisch.glatte_normalen()
    assert sorted(map(repr, zip(m.kanten(), m.kanten_klassen()))) == \
        sorted(map(repr, zip(frisch.kanten(), frisch.kanten_klassen())))
    assert sorted(map(repr, m.glatte_kanten())) == sorted(map(repr, frisch.glatte_kanten()))


# ------------------------------------------------------------------ S1 Satz in 3D: Kanten übernehmen
netze = satz_netze()
n_alle, _ = baugruppe(netze, farben=[0, 1, 2])
n_teil1, _ = baugruppe(netze, hervor={1})
n_teil2, _ = baugruppe(netze, hervor={2})
alt = ansicht3d.Modell(n_alle)
alt.glatte_normalen()
alt.kanten()
assert alt.__dict__.get("_glatt") and alt.kanten()
neu = ansicht3d.Modell(n_teil1)
assert sorted({d[3] for d in neu.dreiecke}) == ["S", "X"]          # nur andere Farben
assert neu.geometrie_uebernehmen(alt)
assert neu.__dict__.get("_glatt") and neu.__dict__.get("_kanten") is not None
vergleich(neu, ansicht3d.Modell(n_teil1))
neu2 = ansicht3d.Modell(n_teil2)
assert neu2.geometrie_uebernehmen(neu)
vergleich(neu2, ansicht3d.Modell(n_teil2))
ok("S1 Satz in 3D: anderes Teil gewählt (nur Farben) – Normalen und Kanten übernommen, gleich wie frisch gerechnet")

kuerzer = satz_netze()
kuerzer[0] = dict(rohr3d.netz(EING, RR, 380), lage=kuerzer[0]["lage"])
n_kurz, _ = baugruppe(kuerzer, hervor={1})
anders = ansicht3d.Modell(n_kurz)
assert not anders.geometrie_uebernehmen(alt)
assert anders.__dict__.get("_kanten") is None and anders.__dict__.get("_glatt", 0) == 0
leer = ansicht3d.Modell(n_teil1)
assert not leer.geometrie_uebernehmen(ansicht3d.Modell(n_alle))     # vorher nichts gerechnet: nichts zu holen
assert not leer.geometrie_uebernehmen(None) and not leer.geometrie_uebernehmen(leer)
# Innenwand (Art I): Kantenklassen hängen an Innen/Außen – andere Zuordnung rechnet neu, gleiche übernimmt
einzel = rohr3d.netz(EING, RR, 400)
assert "I" in einzel["t"]
m_i = ansicht3d.Modell(einzel)
m_i.kanten()
m_i.glatte_normalen()
umgefaerbt = dict(einzel, t={("S" if a == "I" else a): v for a, v in einzel["t"].items()})
assert not ansicht3d.Modell(umgefaerbt).geometrie_uebernehmen(m_i)
gleich = ansicht3d.Modell(dict(einzel))
assert gleich.geometrie_uebernehmen(m_i)
vergleich(gleich, ansicht3d.Modell(einzel))
ok("S1 andere Geometrie, nichts gerechnet oder andere Innenwand-Zuordnung: wird neu gerechnet")

ansicht3d.renderer_setzen("Software")
a = ansicht3d.Ansicht3D()
a.resize(800, 400)
a.setzen(n_alle)
a.voll.glatte_normalen()
a.voll.kanten()
a.gier = 1.0
a.setzen(n_teil1)
assert a.voll.__dict__.get("_kanten") is not None and a.voll.__dict__.get("_glatt")
vergleich(a.voll, ansicht3d.Modell(n_teil1))
a.setzen(n_kurz)
assert a.voll.__dict__.get("_kanten") is None
ok("S1 Ansicht3D.setzen übernimmt die Anzeigedaten nur bei gleicher Geometrie")

# ------------------------------------------------------------------ S2 ERP-Prüfliste: erst nach dem Signal rechnen
q = (QELLE / "erp_preise_dialog.py").read_text(encoding="utf-8")
assert "self.zuordnung_geaendert(r, spaeter=True)" in q and "QTimer.singleShot(0, self._offene_merken)" in q
ok("S2 ERP-Prüfliste: Wahl im Auswahlfeld wird erst nach dem Signal gerechnet (Ablauf in test_erp_preise.py)")

# ------------------------------------------------------------------ S3 Angebotsakte: 3D-Bilder gemerkt
from rohrlaser import akte_ausgabe  # noqa: E402
from rohrlaser.netz_daten import packen  # noqa: E402


class _Db:
    def __init__(self, netze):
        self._netze = netze

    def netze(self, _aid):
        return self._netze


class _Seite(akte_ausgabe.AkteMixin):
    def __init__(self, netze):
        self.id, self.db, self.kopf, self.k = 1, _Db(netze), {}, None
        self.positionen = [dict(id=11, art="Laserteil"), dict(id=12, art="Laserteil")]


zaehler = {"n": 0}
alt_bild = ansicht3d.vorschaubild


def zaehlend(*args, **kw):
    zaehler["n"] += 1
    return alt_bild(*args, **kw)


ansicht3d.vorschaubild = zaehlend
try:
    roh = {11: packen(netze[0]), 12: packen(netze[1])}
    s = _Seite(roh)
    b1 = s.akte_bilder()
    assert set(b1) == {11, 12} and zaehler["n"] == 2 and all(v[:4] == b"\x89PNG" for v in b1.values())
    b2 = s.akte_bilder()
    assert b2 == b1 and zaehler["n"] == 2                  # zweites Mal: nichts neu gezeichnet
    s.db._netze = {11: roh[11], 12: packen(netze[2])}      # Netz der Position 12 geändert
    b3 = s.akte_bilder()
    assert zaehler["n"] == 3 and b3[11] == b1[11] and b3[12] != b1[12]
    from rohrlaser import visualisierung  # noqa: E402
    alt_licht = visualisierung.licht_werte
    visualisierung.licht_werte = lambda: ("anderes Licht",)     # Lichtprofil in einer anderen 3D-Ansicht gewechselt
    try:
        s.akte_bilder()
    finally:
        visualisierung.licht_werte = alt_licht
    assert zaehler["n"] == 5                               # beide Bilder neu
finally:
    ansicht3d.vorschaubild = alt_bild
q = (QELLE / "akte_ausgabe.py").read_text(encoding="utf-8")
for name in ("Akte: Kalkulation", "Akte: Bearbeitungslisten", "Akte: 3D-Bilder", "Akte: zusammenstellen"):
    assert f'tempo.abschnitt("{name}")' in q, name
ok("S3 Angebotsdokument: 3D-Bilder einmal je Angebot, neu nur bei geändertem Netz; Schritte im Zeitwächter")

# ------------------------------------------------------------------ S4 STEP-Import prüfen: keine Geisterfenster
from PySide6.QtWidgets import QComboBox, QPushButton  # noqa: E402

from rohrlaser import geister  # noqa: E402

geister.einrichten(app)
knopf, filt = QPushButton("Zukaufteile (30) …"), QComboBox()
geister.sichtbar(knopf, True)
geister.sichtbar(filt, True)
assert not knopf.isVisible() and not filt.isVisible()         # ohne Fenster: nie als eigenes Fenster gezeigt
q = (QELLE / "step_dialog.py").read_text(encoding="utf-8")
assert "geister.sichtbar(self.zk_knopf" in q and "geister.sichtbar(self.zk_filter" in q
assert "self.zk_knopf.setVisible(" not in q and "self.zk_filter.setVisible(" not in q
ok("S4 STEP-Import prüfen: Knopf Zukaufteile und 3D-Filter werden erst im Fenster eingeblendet")

# ------------------------------------------------------------------ S5 Angebots-Check: Abschnitte je Teil
q = (QELLE / "angebot_fenster.py").read_text(encoding="utf-8")
teil = q[q.index("    def _freigabe_roh("):q.index("    def _laserzeit_band_text(")]
for name in ("Wiederholteile", "Spiegelteile", "Verbinder", "Angebot mehr", "Plausibilität", "Punkte zusammenstellen"):
    assert f'"{name}"' in teil or f'"Check: {name}"' in teil, name
assert tempo.abschnitt is not None
ok("S5 Angebots-Check nach Pause: jeder Teil als Abschnitt im Zeitwächter")
