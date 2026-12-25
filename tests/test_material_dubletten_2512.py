"""Update-Plan 24.12.2026 Paket 5.1 (Materialdatenbank-Ausbauplan 5.1): Dubletten im Materialstamm finden und
zusammenführen, mit Vorschau und Rückgängig.

  D1 finden: gleiche Abmessung unter anderer Bezeichnung und gleicher Werkstoff unter anderer ID; RP-/U-/L-Profile mit
     gleichen Hüllmaßen nie; archivierte nicht
  D2 Vorschau ändert nichts; nennt Kopie, „bleibt“ (behaltener hat schon eine Zeile), Inaktiv, ERP, Archiv
  D3 Zusammenführen: fehlende Preise/Lieferlängen/Lieferantenpreise/Materialstamm kopiert, vorhandene bleiben, Zeilen
     der Dublette unverändert (bestehende Angebote rechnen gleich), Dublette archiviert, ERP-Zuordnung umgehängt,
     Lauf in der Importhistorie
  D4 Rückgängig über die Importhistorie stellt alles wieder her
  D5 Fenster: Gruppen, Behalten wählbar, Vorschau, Zusammenführen; Menüeintrag auf der Seite Material

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_material_dubletten_2512.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import material_dubletten as md  # noqa: E402
from rohrlaser import material_import as mi  # noqa: E402
from rohrlaser import materialplattform as mp  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
B, D, W, W2 = "RR 42,4x2,0", "Rundrohr 42.4x2", "S235-10219", "S355-10219"
if W2 not in {z["werkstoff_id"] for z in db.zeilen("werkstoffe")}:
    mp.werkstoff_duplizieren(db, W, W2, werkstoff="S355J2H", werkstoff_nr="1.0576")
db.neu("profile", dict(profil_id=D, form="Rundrohr", a=42.4, wand=2.0, bemerkung="aus ERP"))
db.neu("preise", dict(profil_id=D, werkstoff_id=W, basis="€/kg", preis=1.99, lieferlaenge=6000))       # Konflikt
db.neu("preise", dict(profil_id=D, werkstoff_id=W2, basis="€/kg", preis=2.10, lieferlaenge=6000))      # fehlt bei B
db.neu("lieferlaengen", dict(profil_id=D, werkstoff_id=W, laenge=12000, basis="€/m", preis=3.2))
db.neu(mp.LIEFERANTEN_TABELLE, dict(profil_id=D, werkstoff_id=W, lieferant="Stahl Nord", basis="€/m", preis=3.4,
                                    laenge=6000))
db.neu("materialstamm", dict(profil_id=D, werkstoff_id=W2, aktiv="ja", materialnr="4711", quelle="ERP"))
with db.con:
    db.con.execute("INSERT INTO erp_zuordnung (schluessel, artikelnr, bezeichnung, profil_id, werkstoff_id) "
                   "VALUES (?, ?, ?, ?, ?)", ("art:4711", "4711", "Rundrohr 42,4x2", D, W2))
mp.werkstoff_duplizieren(db, W, "S235JRH EN10219")
mp.werkstoff_duplizieren(db, W, "S235 alt")
mp.archivieren(db, "werkstoffe", "S235 alt")


def stand():
    return {t: sorted((z.get("profil_id"), z.get("werkstoff_id"), str(z.get("preis")), str(z.get("aktiv")),
                       str(z.get(mp.ARCHIV)), str(z.get("laenge"))) for z in db.zeilen(t))
            for t in ("profile", "werkstoffe", "preise", "lieferlaengen", mp.LIEFERANTEN_TABELLE, "materialstamm")}


def erp():
    return db.con.execute("SELECT profil_id FROM erp_zuordnung WHERE schluessel='art:4711'").fetchone()[0]


# ---------------------------------------------------------------------------------------------- D1
gruppen = md.finden(db)
prof = [g for g in gruppen if g["tabelle"] == "profile"]
werk = [g for g in gruppen if g["tabelle"] == "werkstoffe"]
assert [set(g["eintraege"]) for g in prof] == [{B, D}], prof
assert [set(g["eintraege"]) for g in werk] == [{W, "S235JRH EN10219"}], werk      # archivierter Werkstoff nicht
pz = {z["profil_id"]: z for z in db.zeilen("profile")}
assert not any(pz[x]["form"] in ("RP-Profil", "U-Profil", "L-Profil", "C-Profil") for g in prof for x in g["eintraege"])
assert md.profil_schluessel(dict(form="RP-Profil", a=50, b=34, wand=2)) is None
assert md.profil_schluessel(dict(form="Quadratrohr", a=40, wand=3)) == md.profil_schluessel(
    dict(form="Quadratrohr", a=40.0, b=40, wand=3.0))
ok("finden: gleiche Abmessung und gleicher Werkstoff unter anderer Bezeichnung; RP/U/L/C und archivierte nie")

# ---------------------------------------------------------------------------------------------- D2
vorher = stand()
plan = md.planen(db, "profile", B, [D])
arten = sorted(p["aktion"] for p in plan)
assert stand() == vorher and erp() == D
assert arten.count("bleibt") == 1 and arten.count("archivieren") == 1 and arten.count("erp") == 1, arten
assert arten.count("inaktiv") == 1 and arten.count("kopieren") == 4, arten
assert any(p["aktion"] == "bleibt" and "1,45" in p["text"] for p in plan), [p["text"] for p in plan]
ok("Vorschau ändert nichts: 4 Kopien, 1 bleibt (Preis 1,45 beim behaltenen), Materialstamm inaktiv, ERP, Archiv")

# ---------------------------------------------------------------------------------------------- D3
erg = md.zusammenfuehren(db, "profile", B, [D])
assert erg["kopiert"] == 4 and erg["bleibt"] == 1
pr = {(z["profil_id"], z["werkstoff_id"]): z["preis"] for z in db.zeilen("preise")}
assert pr[(B, W)] == 1.45 and pr[(B, W2)] == 2.10 and pr[(D, W)] == 1.99 and pr[(D, W2)] == 2.10, pr
assert any(z["profil_id"] == B and z["laenge"] == 12000 for z in db.zeilen("lieferlaengen"))
assert any(z["profil_id"] == B and z["lieferant"] == "Stahl Nord" for z in db.zeilen(mp.LIEFERANTEN_TABELLE))
st = {(z["profil_id"], z["werkstoff_id"]): z for z in db.zeilen("materialstamm")}
assert st[(B, W2)]["materialnr"] == "4711" and st[(B, W2)]["aktiv"] == "ja" and st[(D, W2)]["aktiv"] == "nein"
pz = {z["profil_id"]: z for z in db.zeilen("profile")}
assert pz[D][mp.ARCHIV] == mp.JA and "Dublette von RR 42,4x2,0" in pz[D]["bemerkung"] and not pz[B][mp.ARCHIV]
assert erp() == B
lauf = mi.laeufe(db)[0]
assert lauf["id"] == erg["lauf_id"] and lauf["art"] == md.ART and lauf["status"] == "zusammengeführt", lauf
assert not [g for g in md.finden(db) if g["tabelle"] == "profile"]
ok("Zusammenführen: fehlende Zeilen kopiert, vorhandene bleiben, Dublette unverändert und archiviert, ERP umgehängt")

# ---------------------------------------------------------------------------------------------- D4
n, meldungen = mi.rueckgaengig(db, erg["lauf_id"])
assert n >= 7 and not meldungen, (n, meldungen)
assert stand() == vorher and erp() == D, "Rückgängig stellt alles wieder her"
assert mi.laeufe(db)[0]["status"].startswith("rückgängig")
ok("Rückgängig über die Importhistorie stellt Preise, Materialstamm, Archiv und ERP-Zuordnung wieder her")

# ---------------------------------------------------------------------------------------------- D5
m = fenster.material
mehr = [a.text() for k in m.findChildren(type(m.archiv_box.parent())) for a in k.actions()]
assert "Dubletten suchen und zusammenführen …" in mehr, mehr
d = m.dubletten(stumm=True)
assert d.zusammenfuehren(frage=False) is None and len(md.finden(db)) == 2      # Preise sind Admin-geschützt
fenster.bereich.sitzung.freischalten()
assert d.windowTitle() == "Dubletten im Materialstamm" and len(d.gruppen) == 2 and d.leer.isHidden()
r = next(i for i, g in enumerate(d.gruppen) if g["tabelle"] == "profile")
d.liste.setCurrentRow(r)
d.behalten.setCurrentText(B)
assert "RR 42,4x2,0</b> bleibt" in d.vorschau.toHtml() or "bleibt" in d.vorschau.toPlainText()
assert "archivieren" in d.vorschau.toPlainText()
e = d.zusammenfuehren(frage=False)
assert e and e["kopiert"] == 4 and len(d.gruppen) == 1 and d.gruppen[0]["tabelle"] == "werkstoffe"
d.behalten.setCurrentText(W)
e2 = d.zusammenfuehren(frage=False)
wz = {z["werkstoff_id"]: z for z in db.zeilen("werkstoffe")}
assert e2 and wz["S235JRH EN10219"][mp.ARCHIV] == mp.JA and not wz[W][mp.ARCHIV]
assert not d.leer.isHidden() and not d.knopf.isEnabled()
ok("Fenster: Gruppen, Behalten, Vorschau, Zusammenführen; Menüeintrag auf der Seite Material")
print("Alle Prüfungen bestanden.")
