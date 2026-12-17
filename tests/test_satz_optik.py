"""Prüft „Sätze abheben“ (satzgruppen.py, Patrick 27.10.2026): Positionen eines Satzes stehen zusammen, sind je Satz
getönt (Blau/Violett abwechselnd, Hell und Dunkel), Satz und Stück je Satz stehen gleich hinter Pos., die erste
Position zeigt Name und Anzahl Sätze, der Zeilenkopf eine Klammer ▾ │ └, Klick auf ▾ klappt den Satz zu; die
Kalkulation (kompakt und alle Spalten) hat die Spalte Satz und dieselbe Tönung. Schweißbaugruppen bleiben außen vor.

Aufruf: python tests/test_satz_optik.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import satzgruppen, stil  # noqa: E402
from rohrlaser.angebot_fenster import SICHTBAR  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ ohne Oberfläche
pos = [dict(satz="A", je_satz=2, stueck=8), dict(), dict(satz="B", je_satz=1, stueck=3), dict(satz=" A ", je_satz=1,
                                                                                               stueck=4), dict(satz="B")]
g = satzgruppen.saetze(pos)
assert g == {"A": [0, 3], "B": [2, 4]}, g
assert satzgruppen.saetze(pos, aus={3}) == {"A": [0], "B": [2, 4]}
assert satzgruppen.ordnen(list(range(5)), g) == [0, 3, 1, 2, 4]
i = satzgruppen.info(pos, g)
assert i[0]["ton"] == 0 and i[2]["ton"] == 1 and i[0]["erste"] and i[3]["letzte"] and i[0]["saetze"] == 4
assert 1 not in i
assert satzgruppen.kopf_texte(g) == {0: "▾ 1", 3: "└ 4", 2: "▾ 3", 4: "└ 5"}
assert satzgruppen.kopf_texte(g, {"A"})[0] == "▸ 1"
assert satzgruppen.kopf_texte({"C": [1, 2, 3]})[2] == "│ 3"
assert satzgruppen.zelltext(i[0]) == "▣ A · 4 Sätze" and satzgruppen.zelltext(i[3]) == "A"
assert satzgruppen.zelltext(i[0], zu=True) == "▣ A · 4 Sätze · 2 Positionen"
assert satzgruppen.zelltext(dict(i[2], saetze=1)) == "▣ B · 1 Satz"
assert satzgruppen.anzahl_saetze(dict(satz="C", stueck=3)) == 3        # Stück je Satz leer = 1 wie rechnen
m = satzgruppen.zeilen_markieren(pos, [dict(pos=1), None, dict(pos=3), dict(pos=4), dict(pos=5)])
assert m[1] is None and m[0]["satz"] == "A" and m[0]["satz_ton"] == 0 and m[2]["satz_ton"] == 1 and m[3]["satz_ton"] == 0
viele = [dict(satz=f"S{n}") for n in range(8)]
toene = [satzgruppen.info(viele, satzgruppen.saetze(viele))[n]["ton"] for n in range(8)]
assert toene == [0, 1, 2, 3, 4, 5, 0, 1] and satzgruppen.TOENE == 6 and len(set(satzgruppen.FLAECHEN)) == 8, toene
for f in satzgruppen.FLAECHEN[:satzgruppen.EINZEL]:     # Satz- und BG-Farben kräftig genug (04.11.2026: vorher fast weiß): Abstand zu Weiß
    rgb = [int(f[k:k + 2], 16) for k in (1, 3, 5)]
    assert 255 * 3 - sum(rgb) >= 90, f
ok("Gruppen je Satzname (ohne Baugruppen), Reihenfolge zusammen, Tönung reihum 6 Farben, Klammer ▾ │ └, Zelltext")

assert SICHTBAR[:3] == ["pos", "satz", "je_satz"]
for thema in ("Hell", "Dunkel", "Hoher Kontrast"):
    for text, flaeche in zip(satzgruppen.TEXTE, satzgruppen.FLAECHEN):
        vorne, hinten = stil.umsetzen(text, thema), stil.umsetzen(flaeche, thema)
        assert stil.kontrast(vorne, hinten) >= 4.5, (thema, vorne, hinten)
        assert stil.kontrast(stil.umsetzen(stil.TEXT, thema), hinten) >= 4.5, (thema, hinten)
assert stil.umsetzen(satzgruppen.FLAECHEN[0], "Dunkel") != satzgruppen.FLAECHEN[0]
ok("Satzname und Zeilentext lesbar (≥ 4,5 : 1) in Hell, Dunkel und Hoher Kontrast; Dunkel eigene Töne")

# ------------------------------------------------------------------ Angebotsseite
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
fenster.resize(1600, 1000)
fenster.show()
a = db.angebot_neu(dict(kunde="Test", kundennr="4711"))
for nr, satz, je in ((10, "Gestell", 2), (20, None, None), (30, "Gestell", 1), (40, "Tisch", 4), (50, "Tisch", 2)):
    w = dict(pos=nr, artikel=f"T{nr}", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500 + nr,
             stueck=4 * (je or 1), schneidweg=320, einstiche=2)
    if satz:
        w.update(satz=satz, je_satz=je)
    db.position_neu(a, w)
s = fenster.angebot_oeffnen(a)
assert s.optimieren()
QApplication.processEvents()
m = s.pos_modell
kopf = s.pos_ansicht.verticalHeader()
assert [kopf.logicalIndex(v) for v in range(5)] == [0, 2, 1, 3, 4]       # Satz Gestell zusammen
assert m.headerData(0, Qt.Vertical) == "▾" and m.headerData(2, Qt.Vertical) == "└"
assert m.headerData(1, Qt.Vertical) == "" and m.headerData(3, Qt.Vertical) == "▾"
c = next(c for c in range(m.columnCount()) if m.name(c) == "satz")
assert c <= 4, c        # vorn: Pos., Status, Sicherheit, Genauigkeit (Plan 4.0 R4), dann Satz
# Name und Anzahl stehen im Kopfband (04.11.2026, F3a), die Spalte Satz zeigt nichts mehr doppelt
assert m.data(m.index(0, c)) == "" and m.data(m.index(2, c)) == ""
band = s.kopf_baender
assert set(band) == {0, 1, 3}, band        # 1 = Einzelteil zwischen den Sätzen: eigenes graues Band
assert band[1]["art"] == "einzel" and band[1]["titel"] == "▾ Einzelteile" and band[1]["info"].startswith("1 Position")
assert band[0]["titel"] == "▾ Gestell" and band[0]["info"].startswith("4 Sätze · 2 Positionen · "), band[0]
assert "€ je Satz" in band[0]["info"] and "€ gesamt" in band[0]["info"], band[0]
assert band[3]["titel"] == "▾ Tisch" and band[0]["flaeche"] != band[3]["flaeche"]
u = s.pos_unter
assert u.kopf_hoehe(0) > 0 and u.kopf_hoehe(2) == 0 and s.pos_ansicht.rowHeight(0) >= s.pos_ansicht.rowHeight(2) + \
    u.kopf_hoehe(0) - 2, (s.pos_ansicht.rowHeight(0), s.pos_ansicht.rowHeight(2))
art = next(c for c in range(m.columnCount()) if m.name(c) == "artikel")
bg = [m.data(m.index(r, art), Qt.ItemDataRole.BackgroundRole).color().name() for r in range(5)]
assert bg[0] == bg[2] != bg[1] and bg[3] == bg[4] not in (bg[0], bg[1]), bg
assert m.data(m.index(0, c), Qt.ItemDataRole.EditRole) == "Gestell"       # bearbeiten: nur der Name
s.band_klick(0, "klick", 200)               # Klick aufs Band: alle Positionen des Satzes markiert
assert s._markierte_zeilen() == [0, 2] and s._zusatz_zeilen() == ([0, 2], "Gestell"), s._zusatz_zeilen()
s.band_klick(0, "klick", 10)                # ▾ am Band: zuklappen und wieder auf
assert s.pos_ansicht.isRowHidden(2) and s.kopf_baender[0]["titel"] == "▸ Gestell"
s.band_klick(0, "klick", 10)
assert not s.pos_ansicht.isRowHidden(2)
ok("Positionsliste: Satz zusammen, Kopfband je Satz mit Anzahl, Teilen und Preis, Tönung je Satz; Klick aufs Band "
   "markiert den Satz, ▾ klappt zu")

s._kopf_klick(0)
assert s.pos_ansicht.isRowHidden(2) and not s.pos_ansicht.isRowHidden(0) and not s.pos_ansicht.isRowHidden(3)
assert m.headerData(0, Qt.Vertical) == "▸" and s.kopf_baender[0]["titel"] == "▸ Gestell"
s.neu_laden()                               # bleibt zugeklappt
assert s.pos_ansicht.isRowHidden(2)
s._kopf_klick(0)
assert not s.pos_ansicht.isRowHidden(2) and m.headerData(0, Qt.Vertical) == "▾"
s.pos_ansicht.grab()
ok("Klick auf ▾ klappt den Satz zu (▸, Anzahl Positionen), bleibt nach Neuladen, Klick klappt wieder auf")

k = s.kompakt
ks = next(c for c, sp in enumerate(k.spalten) if sp[1] == "satz")
assert not s.kompakt_ansicht.isColumnHidden(ks)
r0 = next(r for r, z in enumerate(k.zeilen) if z["zeile"] == 0)
r1 = next(r for r, z in enumerate(k.zeilen) if z["zeile"] == 1)
assert k.data(k.index(r0, ks)) == "Gestell" and k.data(k.index(r0, ks), Qt.ItemDataRole.FontRole).bold()
assert k.data(k.index(r0, 0), Qt.ItemDataRole.BackgroundRole) is not None
assert k.data(k.index(r1, 0), Qt.ItemDataRole.BackgroundRole) is None
kk = s.kalk
assert kk.data(kk.index(0, next(c for c, sp in enumerate(kk.spalten) if sp[1] == "satz"))) == "Gestell"
assert kk.data(kk.index(0, 0), Qt.ItemDataRole.BackgroundRole) is not None
ok("Kalkulation kompakt und alle Spalten: Spalte Satz, Satzzeilen getönt, Einzelteile wie bisher")

# Ruhigere Liste und mehr Platz (04.11.2026): Satzspalte aus (über Weitere Spalten), OK nur Symbol, Übersicht ausblendbar
assert s.pos_ansicht.isColumnHidden(c)
st = next(i for i, (a_, _) in enumerate(m.spalten) if a_ == "status")
ok_zeile = next(r for r in range(m.rowCount()) if str(m.roh(r, st)).strip() == "OK")
assert m.data(m.index(ok_zeile, st)) == "" and m.data(m.index(ok_zeile, st), Qt.ItemDataRole.DecorationRole) is not None
assert not s.uebersicht_knopf.isChecked() and s.uebersicht_rahmen.isHidden()     # ab Werk aus (Klar F4)
s.uebersicht_zeigen(True)
assert s.uebersicht_knopf.isChecked() and not s.uebersicht_rahmen.isHidden()
s.uebersicht_knopf.setChecked(False)
assert s.uebersicht_rahmen.isHidden() and db.einstellung("ansicht_uebersicht") is False
s.uebersicht_zeigen(True)
assert not s.uebersicht_rahmen.isHidden() and db.einstellung("ansicht_uebersicht") is True
ok("Satzspalte ausgeblendet, Status OK nur als Symbol, Übersicht rechts ein-/ausblenden und merken")

# ohne Sätze: Spalte Satz der kompakten Kalkulation ausgeblendet, nichts getönt
b = db.angebot_neu(dict(kunde="Test", kundennr="4711"))
db.position_neu(b, dict(pos=10, artikel="E", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=600, stueck=2,
                        schneidweg=320, einstiche=2))
s2 = fenster.angebot_oeffnen(b)
assert s2.optimieren()
assert s2.kompakt_ansicht.isColumnHidden(ks) and not s2.pos_modell.satz
assert s2.pos_modell.headerData(0, Qt.Vertical) == ""
ok("ohne Satz: keine Tönung, keine Klammer, Spalte Satz der kompakten Kalkulation ausgeblendet")
print("Alle Prüfungen bestanden.")
