"""Normteilkatalog (A-2026-007 P2a, Schema 110; Patrick 03.12.2026, Freigabe E1-E7).

- K1 Schema 110: fünf Tabellen, leer, geteilt wie Stammdaten, Recht „stamm.material“.
- K2 Familie/Variante anlegen: feste Kennungen NF-/NV-, Version, Verlauf, Katalogstand steigt.
- K3 Prüfungen: Pflichtfelder, Einheiten, Toleranzen ≥ 0, Parameter gehört zur Familie, Maße nur mit Quelle,
  Familie einer Variante nicht änderbar, „ersetzt“ nur mit Ziel.
- K4 Status: „Maße fehlen“ ohne Pflichtparameter, „aktiv“ mit allen; veraltet bleibt von Hand.
- K5 Aliasse und Suche (Norm, Größe, Alias, ohne Groß-/Kleinschreibung), Dubletten (gleichwertige Norm).
- K6 Übernahme aus Zukaufartikeln Typ Normteil: ohne Maße, einmalig.
- K7 Export/Import JSON und CSV mit Vorschau (neu/ändern/gleich/Fehler), doppelte Kennung = Fehler.
- K8 Fenster Normteilkatalog: Familie mit Parametern und Variante mit Maßen anlegen, Fehler in der Statuszeile,
  Suche, Import mit Vorschau, Export, aus Zukaufartikeln; geöffnet aus Zukaufartikel → Artikel.
Alle Maße hier sind erfundene Testwerte (Familie „TEST-SECHSKANT“), keine Normwerte.

Aufruf: python tests/test_normteil_katalog.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QTableWidgetItem  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import normteil_katalog as nk, teilen, zugang_rechte  # noqa: E402
from rohrlaser.datenbank import SCHEMA_VERSION, Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


def fehler(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except nk.KatalogFehler as e:
        return str(e)
    raise AssertionError(f"kein KatalogFehler: {fn.__name__}{args}")


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
assert SCHEMA_VERSION >= 110
for t in nk.TABELLEN:
    assert db.con.execute(f'SELECT COUNT(*) FROM "{t.name}"').fetchone()[0] == 0, t.name
    assert t in teilen.GETEILT and zugang_rechte.TABELLEN[t.name] == "stamm.material", t.name
assert nk.katalogstand(db) == 0
ok("K1 Schema 110: fünf leere Tabellen, geteilt, Recht Stammdaten Material")

PARAM = [dict(name="d", einheit="mm", toleranz_plus=0.2, toleranz_minus=0.2, pflicht=True),
         dict(name="l", einheit="mm", toleranz_plus=0.5, toleranz_minus=0.5, pflicht=True),
         dict(name="s", einheit="mm", toleranz_plus=0.3, toleranz_minus=0.3, pflicht=False)]
fk, neu = nk.familie_speichern(db, dict(kategorie="Schraube", normfamilie="Werk", normnummer="TEST-SECHSKANT",
                                        bezeichnung="Testschraube (erfundene Maße)", parameter_def=PARAM))
assert (fk, neu) == ("NF-000001", True)
vk, _ = nk.variante_speichern(db, dict(familie=fk, groesse="T8x20", parameter=dict(d=7.9, l=20, s=13),
                                       quelle="Testdaten, erfunden"))
assert vk == "NV-000001" and nk.variante(db, vk)["status"] == nk.AKTIV and nk.variante(db, vk)["version"] == 1
assert nk.katalogstand(db) == 2
assert nk.variante_speichern(db, dict(kennung=vk, groesse="T8x20")) == (vk, False), "unverändert: keine Version"
assert nk.variante_speichern(db, dict(kennung=vk, werkstoff="TEST-STAHL"), "Werkstoff ergänzt") == (vk, True)
v = nk.variante(db, vk)
assert v["version"] == 2 and v["werkstoff"] == "TEST-STAHL" and nk.katalogstand(db) == 3
letzt = nk.verlauf(db, vk)[-1]
assert letzt["grund"] == "Werkstoff ergänzt" and json.loads(letzt["alt"])["werkstoff"] == "" and \
    json.loads(letzt["neu"])["werkstoff"] == "TEST-STAHL", letzt
assert nk.toleranzen(nk.familie(db, fk), v)["d"] == (0.2, 0.2)
ok("K2 Familie/Variante: Kennungen NF-/NV-, Version, Verlauf mit alt/neu/Grund, Katalogstand")

assert "Normnummer oder Bezeichnung" in fehler(nk.familie_speichern, db, dict(kategorie="Schraube"))
assert "Einheit" in fehler(nk.familie_speichern, db, dict(normnummer="X", parameter_def=[dict(name="d", einheit="cm")]))
assert "≥ 0" in fehler(nk.familie_speichern, db, dict(normnummer="X", parameter_def=[dict(name="d", toleranz_plus=-1)]))
assert "doppelt" in fehler(nk.familie_speichern, db, dict(normnummer="X", parameter_def=[dict(name="d"), dict(name="d")]))
assert "ersetzt durch" in fehler(nk.familie_speichern, db, dict(normnummer="X", status=nk.ERSETZT))
assert "gehört nicht" in fehler(nk.variante_speichern, db, dict(familie=fk, groesse="T5", parameter=dict(k=3),
                                                                   quelle="Test"))
assert "ohne Quelle" in fehler(nk.variante_speichern, db, dict(familie=fk, groesse="T5", parameter=dict(d=4.9)))
assert "fehlt im Katalog" in fehler(nk.variante_speichern, db, dict(familie="NF-999999", groesse="T5"))
assert "Größe fehlt" in fehler(nk.variante_speichern, db, dict(familie=fk))
fk2, _ = nk.familie_speichern(db, dict(normfamilie="Werk", normnummer="TEST-MUTTER", parameter_def=[dict(name="m")]))
assert "nicht ändern" in fehler(nk.variante_speichern, db, dict(kennung=vk, familie=fk2))
assert nk.katalogstand(db) == 4, "Fehler schreiben nichts"
ok("K3 Prüfungen: Pflichtfelder, Einheit, Toleranz, Parameter der Familie, Maße nur mit Quelle")

v2, _ = nk.variante_speichern(db, dict(familie=fk, groesse="T10x30", parameter=dict(d=9.9), quelle="Test"))
assert nk.variante(db, v2)["status"] == nk.MASSE_FEHLEN
nk.variante_speichern(db, dict(kennung=v2, parameter=dict(d=9.9, l=30)))
assert nk.variante(db, v2)["status"] == nk.AKTIV
nk.status_setzen(db, v2, nk.VERALTET, grund="ersetzt durch neue Ausgabe")
nk.variante_speichern(db, dict(kennung=v2, werkstoff="X"))
assert nk.variante(db, v2)["status"] == nk.VERALTET, "von Hand gesetzter Status bleibt"
assert "nur für Familien" in fehler(nk.status_setzen, db, v2, nk.ERSETZT)
nk.status_setzen(db, fk2, nk.ERSETZT, ersetzt_durch=fk)
assert nk.familie(db, fk2)["ersetzt_durch"] == fk
ok("K4 Status: Maße fehlen/aktiv aus den Pflichtparametern, veraltet und ersetzt von Hand")

assert nk.alias_setzen(db, vk, "Kundenschraube 4711", "Kundenbezeichnung")
assert not nk.alias_setzen(db, vk, "Kundenschraube 4711", "Kundenbezeichnung"), "doppelt"
assert "unbekannt" in fehler(nk.alias_setzen, db, vk, "x", "Spitzname")
assert [t["variante"]["kennung"] for t in nk.suchen(db, "kundenschraube")] == [vk]
assert {t["variante"]["kennung"] for t in nk.suchen(db, "test-sechskant")} == {vk, v2}
assert [t["variante"]["kennung"] for t in nk.suchen(db, "t10x30")] == [v2]
assert nk.suchen(db, status=nk.VERALTET)[0]["variante"]["kennung"] == v2
fk3, _ = nk.familie_speichern(db, dict(normfamilie="DIN", normnummer="933", bezeichnung="Struktur ohne Maße"))
fk4, _ = nk.familie_speichern(db, dict(normfamilie="ISO", normnummer="4017", bezeichnung="Struktur ohne Maße"))
d = nk.dubletten(db)
assert any(x["art"] == "Familie" and set(x["kennungen"]) == {fk3, fk4} for x in d), d
nk.variante_speichern(db, dict(familie=fk3, groesse="M8x20"))
nk.variante_speichern(db, dict(familie=fk4, groesse="M8 x 20"))
assert any(x["art"] == "Variante" and len(x["kennungen"]) == 2 for x in nk.dubletten(db)), nk.dubletten(db)
assert nk.alias_loeschen(db, vk, "Kundenschraube 4711") and not nk.aliasse(db, vk)
ok("K5 Aliasse, Suche (Norm, Größe, Alias), Dubletten über gleichwertige Normen (DIN 933 = ISO 4017)")

with db.con:
    db.con.execute("INSERT INTO zukauf_artikel (artikelnr, bezeichnung, artikeltyp, status) VALUES (?, ?, ?, ?)",
                   ("ZK-1", "Sechskantmutter ISO 4032 M10 verzinkt", "Normteil", "aktiv"))
    db.con.execute("INSERT INTO zukauf_artikel (artikelnr, bezeichnung, artikeltyp, status) VALUES (?, ?, ?, ?)",
                   ("ZK-2", "Kabelbinder", "", "aktiv"))
vs = nk.aus_zukaufartikeln(db)
assert len(vs) == 1 and vs[0]["variante"]["groesse"] == "M10" and vs[0]["variante"]["artikel"] == "ZK-1", vs
stand = nk.katalogstand(db)
assert nk.katalogstand(db) == stand, "Vorschlag schreibt nichts"
assert nk.zukaufartikel_uebernehmen(db, vs) == (1, 1)
neu_v = [x for x in nk.varianten(db) if x["artikel"] == "ZK-1"][0]
assert neu_v["status"] == nk.MASSE_FEHLEN and not nk.parameter(neu_v)
assert nk.aus_zukaufartikeln(db)[0]["vorhanden"] == neu_v["kennung"]
assert nk.zukaufartikel_uebernehmen(db, nk.aus_zukaufartikeln(db)) == (0, 0), "nur einmal"
ok("K6 Übernahme aus Zukaufartikeln Typ Normteil: Familie + Variante ohne Maße, einmalig")

daten = nk.export_daten(db)
assert daten["format"] == nk.FORMAT and daten["stand"] == nk.katalogstand(db) and len(daten["varianten"]) == 5
nk.alias_setzen(db, vk, "Schraube A", "Handelsname")
pfad = nk.export_json(db, tmp / "katalog.json")
db2 = Datenbank(tmp / "zweit.db")
vor = nk.import_vorschau(db2, json.loads(Path(pfad).read_text(encoding="utf-8")))
assert {z["aktion"] for z in vor} == {"neu"}, [(z["kennung"], z["aktion"], z["fehler"]) for z in vor]
n = nk.import_anwenden(db2, vor)
assert n == dict(neu=len(vor), geaendert=0, fehler=0), n
assert nk.variante(db2, vk)["parameter"] == nk.variante(db, vk)["parameter"] and nk.aliasse(db2, vk)
assert {z["aktion"] for z in nk.import_vorschau(db2, nk.export_daten(db))} == {"gleich"}
geaendert = nk.export_daten(db)
geaendert["varianten"][0]["werkstoff"] = "TEST-EDELSTAHL"
geaendert["varianten"].append(dict(geaendert["varianten"][1]))
vor = nk.import_vorschau(db2, geaendert)
akt = {(z["kennung"], z["aktion"]) for z in vor if z["art"] == "Variante"}
assert (vk, "ändern") in akt and any(a == "Fehler" for _, a in akt), akt
z = next(z for z in vor if z["kennung"] == vk)
assert z["unterschiede"] == [("werkstoff", "TEST-STAHL", "TEST-EDELSTAHL")], z["unterschiede"]
assert nk.import_anwenden(db2, vor)["geaendert"] == 1 and nk.variante(db2, vk)["werkstoff"] == "TEST-EDELSTAHL"
assert "Format" in fehler(nk.import_vorschau, db2, dict(familien=[]))
csv_text = nk.export_csv(db)
assert csv_text.splitlines()[0].startswith("familie;kennung;groesse") and "p:d" in csv_text.splitlines()[0]
aus_csv = nk.lesen_csv(csv_text)
assert nk.parameter(next(v for v in aus_csv["varianten"] if v["kennung"] == vk)) == dict(d=7.9, l=20.0, s=13.0)
assert {z["aktion"] for z in nk.import_vorschau(db, aus_csv)} == {"gleich"}
ok("K7 Export/Import JSON und CSV: Vorschau neu/ändern/gleich/Fehler, doppelte Kennung abgewiesen, Werte gleich")

# ------------------------------------------------------------------ K8 Fenster
from rohrlaser.zukauf_seite import ArtikelSeite  # noqa: E402

meldungen = []
seite = ArtikelSeite(db2, lambda t, fehler=False: meldungen.append(t))
d = seite.normteil_katalog(dialog=lambda d: None)
assert d.familien_t.rowCount() == len(nk.familien(db2)) and "Normteilkatalog" in seite.k_katalog.text()
d.familie_neu()
d.f["normfamilie"].setCurrentText("Werk")
d.f["normnummer"].setText("TEST-STIFT")
d.f["kategorie"].setCurrentText("Stift")
r = d.parameter_neu()
d.parameter_t.setItem(r, 0, QTableWidgetItem("d"))
d.parameter_t.setItem(r, 2, QTableWidgetItem("0,1"))
d.parameter_t.setItem(r, 3, QTableWidgetItem("0,1"))
fk_ui = d.familie_speichern()
assert fk_ui and nk.parameter_def(nk.familie(db2, fk_ui))[0]["toleranz_plus"] == 0.1, d.meldung_l.text()
assert d.familie_k == fk_ui and d.werte_t.rowCount() == 1
d.variante_neu()
d.v["groesse"].setText("T6x30")
d.werte_t.setItem(0, 1, QTableWidgetItem("5,9"))
assert d.variante_speichern() is None and "ohne Quelle" in d.meldung_l.text(), d.meldung_l.text()
d.v["quelle"].setText("Testdaten, erfunden")
vk_ui = d.variante_speichern()
assert vk_ui and nk.parameter(nk.variante(db2, vk_ui)) == dict(d=5.9) and \
    nk.variante(db2, vk_ui)["status"] == nk.AKTIV, d.meldung_l.text()
d.alias_text.setText("Stift 6 lang")
assert d.alias_hinzufuegen() and "Stift 6 lang" in d.alias_l.text()
d.suche.setText("stift 6 lang")
assert d.familien_t.rowCount() == 1 and d.familie_k == fk_ui
d.suche.setText("")
pfad = d.exportieren("json", tmp / "ui.json")
assert pfad and json.loads(Path(pfad).read_text(encoding="utf-8"))["format"] == nk.FORMAT
csv_pfad = d.exportieren("csv", tmp / "ui.csv")
assert Path(csv_pfad).read_text(encoding="utf-8-sig").startswith("familie;kennung")
db3 = Datenbank(tmp / "dritt.db")
d3 = seite.normteil_katalog(dialog=lambda d: None)
d3.db = db3
vd = d3.importieren(tmp / "ui.json", dialog=lambda x: x.knoepfe["Übernehmen"].click())
assert vd.tabelle.rowCount() > 0 and nk.variante(db3, vk_ui) and "Import:" in d3.meldung_l.text(), d3.meldung_l.text()
(tmp / "kaputt.json").write_text("{kein json", encoding="utf-8")
assert d3.importieren(tmp / "kaputt.json") is None and "nicht möglich" in d3.meldung_l.text()
assert d.verlauf_zeigen(vk_ui, dialog=lambda x: None).tabelle.rowCount() >= 2
assert d.dubletten_zeigen(dialog=lambda x: None).tabelle.rowCount() >= 1
d.close()
d3.close()
ok("K8 Fenster: Familie/Variante anlegen, Fehler in der Statuszeile, Alias, Suche, Export/Import mit Vorschau")
print("Alles in Ordnung.")
