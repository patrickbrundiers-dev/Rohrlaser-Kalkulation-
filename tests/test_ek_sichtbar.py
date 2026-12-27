"""Einkaufspreise nur mit Recht anzeigen (Desktop Next Generation M2.1 E, Patrick 27.12.2026: „Im Programm
ausblenden“). Fälle E1–E9.

Ohne das Recht „Einkaufspreise anzeigen“ (preise.ek_sehen) zeigt das Programm keine Einkaufspreise; die Rechnung
bleibt bitgleich. Geprüft mit echten Konten: Kalkulator Standard (ohne Recht), Kalkulator Pro und Administrator (mit).
Aufruf: python tests/test_ek_sichtbar.py   (mit PostgreSQL, Oberfläche ohne Bildschirm)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ROHRLASER_ARBEITSPLATZ"] = "PRUEFPLATZ"
tmp = Path(tempfile.mkdtemp(prefix="ek_sichtbar_"))
os.environ["APPDATA"] = str(tmp / "profil")

import pypdfium2 as pdfium  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QTableWidget  # noqa: E402

import beispiel_baugruppe as bsp  # noqa: E402
from rohrlaser import bausteine, ek_anzeige  # noqa: E402
from rohrlaser import rollen as R  # noqa: E402
from rohrlaser import zugang_berechtigung as B  # noqa: E402
from rohrlaser import zugang_daten as D  # noqa: E402
from rohrlaser import zugang_rechte as ZR  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.zugang_anmeldung import Anmeldung  # noqa: E402

app = QApplication.instance() or QApplication([])
fehler = []
PW = "Pruef-Passwort-2026"
gemeldet = []
bausteine.mitteilen = lambda eltern, titel, text, *a, **k: gemeldet.append(titel)


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


db = Datenbank(tmp / "daten" / "rohrlaser.db")
an = Anmeldung(db, None)
for k, n, rolle in (("KS", "Kalkulator Standard", B.KALK_STANDARD), ("KP", "Kalkulator Pro", B.KALK_PRO),
                    ("AD", "Admin", B.ADMIN)):
    assert not R.benutzer_setzen(db, k, n, [R.KALKULATION])
    assert not R.zugang_setzen(db, k, passwort=PW)
    assert not D.konto_speichern(db, k, rollen=[rolle], plus=[], minus=[])


def als(kuerzel):
    an.abmelden()
    if kuerzel:
        assert an.anmelden(kuerzel, PW).ok, kuerzel


def e1():
    mit = [n for r, (n, rechte) in B.ROLLEN.items() if ZR.EK_SEHEN in rechte]
    ohne = [n for r, (n, rechte) in B.ROLLEN.items() if ZR.EK_SEHEN not in rechte]
    for n in ("Systemadministrator", "Administrator", "Kalkulator Pro"):
        assert n in mit, (n, mit)
    for n in ("Kalkulator Standard", "Mitarbeiter", "Nur Lesen"):
        assert n in ohne, (n, ohne)


fall("E1 Recht „Einkaufspreise anzeigen“: Systemadmin, Admin, Kalkulator Pro ja; Standard, Mitarbeiter, Nur Lesen nein",
     e1)


def e2():
    als(None)
    assert ZR.ek_sichtbar(db), "ohne Anmeldung (Einzelplatz ohne Zugangssystem) wie bisher"
    als("KS")
    assert not ZR.ek_sichtbar(db) and ek_anzeige.wert("5,23", db) == ek_anzeige.VERBORGEN
    for k in ("KP", "AD"):
        als(k)
        assert ZR.ek_sichtbar(db) and ek_anzeige.wert("5,23", db) == "5,23", k


fall("E2 ek_sichtbar je Konto, wert() zeigt „–“ ohne Recht", e2)


def e3():
    class Fenster(ek_anzeige.NurMitEk, QDialog):
        def __init__(self):
            super().__init__()
            self.db = db
    als("KS")
    gemeldet.clear()
    f = Fenster()
    assert f.exec() == QDialog.Rejected and not f.isVisible() and gemeldet == [ek_anzeige.TITEL], gemeldet
    f.show()
    assert not f.isVisible()
    t = QTableWidget(2, 4)
    assert ek_anzeige.spalten_ausblenden(t, (1, 3), db) and t.isColumnHidden(1) and t.isColumnHidden(3)
    als("KP")
    assert not ek_anzeige.spalten_ausblenden(t, (1, 3), db) and not t.isColumnHidden(1)
    f.show()
    assert f.isVisible()
    f.close()


fall("E3 reine Preisfenster öffnen ohne Recht nicht (Hinweis statt Fenster), Spalten aus- und wieder einblenden", e3)

# ------------------------------------------------------------------ Angebot mit Zukauf, Rechnung und PDF je Konto
als("AD")
a = bsp.anlegen(db)
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(a)
assert s.optimieren()
erg = {}


def angebot_als(kuerzel):
    als(kuerzel)
    seite = fenster.angebot_oeffnen(a)
    seite.pos_modell._ek_frei = None
    return seite


def e4():
    for k in ("AD", "KS", "KP"):
        seite = angebot_als(k)
        summen = seite._rechnung()[1]
        erg[k] = (summen["verkauf"], summen.get("material"), summen.get("zukauf_einstand"))
    assert erg["AD"] == erg["KS"] == erg["KP"], erg


fall("E4 Rechnung bitgleich mit und ohne Recht (Verkauf, Material, Zukauf-Einstand)", e4)


def e5():
    for k, sicht in (("KS", False), ("KP", True)):
        seite = angebot_als(k)
        m = seite.pos_modell
        c = next(i for i, (art, x) in enumerate(m.spalten) if art == "feld" and getattr(x, "name", "") == "preis_m")
        idx = m.index(0, c)
        anzeige = m.data(idx, Qt.ItemDataRole.DisplayRole)
        assert (anzeige != ek_anzeige.VERBORGEN) == sicht, (k, anzeige)
        assert bool(m.flags(idx) & Qt.ItemIsEditable) == sicht, k


fall("E5 Positionstabelle: Spalte Materialpreis [€/m] ohne Recht „–“ und nicht bearbeitbar", e5)


def e6():
    for k, sicht in (("KS", False), ("AD", True)):
        seite = angebot_als(k)
        seite._ergebnisse_anzeigen()       # nach dem Kontowechsel neu zeigen (wie nach jeder Rechnung)
        zeilen = seite.zukauf.zeilen
        assert zeilen, "Beispielangebot hat Zukaufteile"
        verborgen = all(z["ek"] == ek_anzeige.VERBORGEN and z["einstand"] == ek_anzeige.VERBORGEN for z in zeilen)
        assert verborgen != sicht, (k, zeilen[0])
        assert all(z["vk"] not in (None, ek_anzeige.VERBORGEN) for z in zeilen), "Verkauf bleibt sichtbar"
        assert ("Einstand" in seite.zukauf_info.text()) == sicht, seite.zukauf_info.text()


fall("E6 Zukauf-Übersicht im Angebot: EK und Einstand „–“, Verkauf sichtbar", e6)


def pdf_text(kuerzel):
    seite = angebot_als(kuerzel)
    ziel = tmp / f"kalk_{kuerzel}.pdf"
    seite._ziel = lambda *x: ziel
    assert seite.kalkulation_pdf()
    d = pdfium.PdfDocument(str(ziel))
    text = " ".join(" ".join(d[i].get_textpage().get_text_range().split()) for i in range(len(d)))
    d.close()
    return text


def e7():
    mit, ohne = pdf_text("AD"), pdf_text("KS")
    mat_mit = mit[mit.index("Materialeinsatz je Abmessung"):mit.index("Materialeinsatz je Abmessung") + 900]
    mat_ohne = ohne[ohne.index("Materialeinsatz je Abmessung"):ohne.index("Materialeinsatz je Abmessung") + 900]
    assert "€/m" in mat_mit and "Meterpreis = womit" in mat_mit
    z = mit[mit.index("Zukaufteile", mit.index("Anhang")):]
    z_ohne = ohne[ohne.index("Zukaufteile", ohne.index("Anhang")):]
    assert z.count("–") < z_ohne.count("–"), "EK und Einstand der Zukaufteile ohne Recht „–“"
    assert mat_mit != mat_ohne
    for w in ("Verkaufspreis netto", "Herstellkosten", "INTERN · NICHT AN KUNDEN"):
        assert w in ohne, w


fall("E7 Kalkulations-PDF: Meterpreise und Zukauf-EK ohne Recht „–“, Preise und Kosten bleiben", e7)


def e8():
    from rohrlaser.zukauf_seite import ZukaufFormular
    for k, sicht in (("KS", False), ("KP", True)):
        als(k)
        f = ZukaufFormular(db)
        knopf = f.abschnitte["B  Einkaufspreis"][0]
        assert knopf.parentWidget().isVisibleTo(f) == sicht or (sicht and not f.isVisible()), k
        assert f.ek_sichtbar == sicht
        f.deleteLater()


fall("E8 Zukaufartikel-Formular: Abschnitt Einkaufspreis ohne Recht ausgeblendet", e8)


def e9():
    from rohrlaser.fenster import StammdatenModell
    from rohrlaser.stammdaten import TABELLEN
    t = next(x for x in TABELLEN if x.name == "preise")
    for k, sicht in (("KS", False), ("AD", True)):
        als(k)
        modell = StammdatenModell(db, t, lambda *x, **y: None)
        c = next(i for i, f in enumerate(t.felder) if f.name == "preis")
        assert modell.rowCount(), "Beispieldaten haben Preise"
        anzeige = modell.data(modell.index(0, c), Qt.ItemDataRole.DisplayRole)
        assert (anzeige != ek_anzeige.VERBORGEN) == sicht, (k, anzeige)
        assert bool(modell.flags(modell.index(0, c)) & Qt.ItemIsEditable) == sicht, k


fall("E9 Stammdaten Preise: Spalte Preis ohne Recht „–“ und nicht bearbeitbar", e9)

als(None)
fenster.close()
db.schliessen()
if fehler:
    print("\n".join(fehler))
    sys.exit(1)
print("Alles in Ordnung.")
from qt_beenden import beenden  # noqa: E402

beenden()
