"""Supportpaket Patrick 30.11.2026 (0.9.584), komplett durchgesehen – Funde, die im aktuellen Stand noch auftraten:

1. „Kunde für das Angebot wählen“: 51 s Hänger je Taste (rund 3.000 Kunden). Ursache: Tabellen mit Spaltenbreite „nach
   Inhalt“ rechnen beim Ersetzen jeder Zelle alle Zeilen neu – betrifft jedes Neu-Füllen per setRowCount + setItem
   (über hundert Stellen). tabellen_tempo rechnet die Breite einmal am Ende.
2. Einfacher Modus direkt nach dem Öffnen eines Angebots: „'AngebotSeite' object has no attribute 'positionen'/'kopf'“.
3. „Austausch einlesen“ lief über zwei Stunden (großer PPEASE-Hauptordner, 12 Ebenen tief).
4. Prüfsammlung (Korrekturen von Hand): UPN 120 und UPN 220 mit geneigten Flanschen waren „offenes Sonderprofil“;
   dickwandiges Rohr Ø60,3 × 8,8 wurde „Drehteil, Sackbohrung“ (Ring-Stirnfläche so groß wie eine Scheibe Ø Innen).

Aufruf: python tests/test_supportpaket_3011.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QHeaderView, QLabel, QTableWidget, QTableWidgetItem  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)

APP = QApplication.instance() or QApplication([])


def tabellen():
    from rohrlaser import tabellen_tempo
    tabellen_tempo.einschalten()
    tabellen_tempo.einschalten()            # zweimal schadet nicht

    def tabelle():
        t = QTableWidget(0, 6)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        t.show()
        return t

    def fuellen(t, n, text):
        t.setRowCount(n)
        for r in range(n):
            for c in range(6):
                t.setItem(r, c, QTableWidgetItem(f"{text}{r}·{c}"))
    t = tabelle()
    fuellen(t, 500, "a")
    APP.processEvents()
    t.selectRow(7)
    t0 = time.perf_counter()
    fuellen(t, 500, "Firma Metalltechnik ")       # vorher rund 50 s
    APP.processEvents()
    dauer = time.perf_counter() - t0
    assert unter(dauer, 3.0), dauer
    k = t.horizontalHeader()
    assert [k.sectionResizeMode(c) for c in range(6)] == [QHeaderView.ResizeToContents] * 5 + [QHeaderView.Stretch]
    assert t.currentRow() == 7 and t.item(499, 0).text() == "Firma Metalltechnik 499·0"
    breit = t.columnWidth(0)
    neu = tabelle()                     # gleiche Breiten wie beim ersten Füllen einer leeren Tabelle
    fuellen(neu, 500, "Firma Metalltechnik ")
    APP.processEvents()
    assert abs(neu.columnWidth(0) - breit) <= 1, (neu.columnWidth(0), breit)
    print(f"OK     Tabelle 500 × 6 neu füllen: {dauer:.2f} s (vorher ~50 s), Breiten und Auswahl wie vorher")


def einfacher_modus():
    from rohrlaser.einfach_seite import EinfachBereich
    f = SimpleNamespace(seite=object(), _marke=("alt",), titel=QLabel(), untertitel=QLabel(), status_chip=QLabel(),
                        daten=None)
    EinfachBereich.aktualisieren(f)         # Angebot noch ohne positionen/kopf: kein Fehler, Hinweis
    assert f._marke is None and f.untertitel.text() == "Angebot wird geladen …" and f.daten is None
    print("OK     Einfacher Modus: Angebot noch im Aufbau zeigt „wird geladen“ statt AttributeError")


def austausch():
    from rohrlaser import austausch_dateien as ad
    with tempfile.TemporaryDirectory() as tmp:
        w = Path(tmp)
        for i in range(40):
            (w / f"2026-{44000 + i}" / "01_Angebot").mkdir(parents=True)
            (w / f"2026-{44000 + i}" / "01_Angebot" / "a.pdf").write_bytes(b"x")
        info = {}
        alle = ad.einlesen(w, ad.PPEASE, frist=1e-9, info=info)
        assert info.get("unvollstaendig") and len(alle) < 40 * 3, len(alle)
        info = {}
        alle = ad.einlesen(w, ad.PPEASE, frist=60, info=info)
        assert not info and len(alle) == 40 * 3
        assert alle[0].name == "2026-44039", alle[0].name      # neueste Nummer zuerst
        assert ad.FRIST_GROSS <= 60
    print("OK     Austausch: große Ordner höchstens FRIST_GROSS, neueste zuerst, Hinweis „nur teilweise“")


def erkennung():
    import erzeuge_testteile as et
    import step_messen
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from rohrlaser import step

    def upn(h, b, s, t, r1, r2, lg):
        yi, ya = t + 0.08 * (b / 2 - s), t - 0.08 * b / 2         # Flansch innen 8 % geneigt (DIN 1026-1)
        pts = [(0, 0), (b, 0), (b, ya), (s, yi), (s, h - yi), (b, h - ya), (b, h), (0, h)]
        return et.profil(pts, lg, {(s, yi): r1, (s, h - yi): r1, (b, ya): r2, (b, h - ya): r2})
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        teile = {"UPN120": upn(120, 55, 7, 9, 9, 4.5, 2340), "UPN220": upn(220, 80, 9, 12.5, 12.5, 6.5, 1500),
                 "RR60x8_8_Querbohrung": et.bohrung_quer(et.rundrohr(60.3, 8.8, 100), 10, 50)}
        for n, f in teile.items():
            w = STEPControl_Writer()
            w.Transfer(f, STEPControl_AsIs)
            w.Write(str(tmp / f"{n}.step"))
        step_messen.main(["--ausgabe", str(tmp / "m.csv")] + [str(tmp / f"{n}.step") for n in teile])
        je = {m["artikel"]: m for m in step.lies_messwerte(tmp / "m.csv")}
    for n, pid in (("UPN120", "UPN 120"), ("UPN220", "UPN 220")):
        assert (je[n]["profilform"], je[n]["profil_id_vorschlag"]) == ("U-Profil", pid), \
            (n, je[n]["profilform"], je[n]["profil_id_vorschlag"])
    r = je["RR60x8_8_Querbohrung"]
    assert "Sackbohrung" not in str(r.get("art_grund")), r.get("art_grund")
    print("OK     Erkennung: UPN 120/220 mit geneigten Flanschen = U-Profil (Normprofil); dickes Rohr ohne „Sackbohrung“")


if __name__ == "__main__":
    tabellen()
    einfacher_modus()
    austausch()
    erkennung()
    print("Alle Supportpaket-Tests 30.11. bestanden.")
