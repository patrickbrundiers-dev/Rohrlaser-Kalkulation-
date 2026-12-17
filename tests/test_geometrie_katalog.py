"""Geometrie-Katalog (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Patrick 15.12.2026, Paket G0).

Prüft:
- Katalogdatei tests/daten/geometrie_katalog.json: 55 Einträge mit eindeutiger Nummer, gültigem Status und
  Erwartung; jedes Prüfteil und jeder externe Test/jedes Werkzeug existiert; alles außer Lücken hat Prüfteil oder Test.
- Prüfteile tests/step_katalog: genau die Teile aus tests/erzeuge_katalog_teile.py.
- Bewertung (werkzeuge/geometrie_katalog.py) an festen Messauszügen: Treffer, Sollwert der Schnittlänge, Status.
- Messung der Katalogteile mit richtigem Ergebnis gegen den unabhängig gerechneten Sollwert: Ende an zwei Rohren
  (137,90 mm), Flachoval-Sattel (162,93 mm), Ausschnitt über die Ecke (94,85 mm), aufgebohrte Enden (78,54 mm),
  U-Profil als Sattel an Rundrohr (121,86 mm).
  Die bekannten Lücken (eingezogen, abgeflacht, Schweißfase, Sicke) prüft der Test bewusst nicht fest: sie sollen
  sich mit den Paketen G4/G5 ändern; ihren Stand zeigt der Bericht docs/system-audit/GEOMETRIE_KATALOG_1512.md.

Aufruf: python tests/test_geometrie_katalog.py
"""
import re
import sys
from pathlib import Path

HIER = Path(__file__).parent
WURZEL = HIER.parent
sys.path.insert(0, str(WURZEL / "werkzeuge"))
sys.path.insert(0, str(HIER))
import geometrie_katalog as gk  # noqa: E402

fehler = 0


def fall(name):
    def deko(fn):
        global fehler
        try:
            fn()
            print(f"OK     {name}")
        except AssertionError as e:
            fehler += 1
            print(f"FEHLER {name}: {e}")
        return fn
    return deko


K = gk.laden()


@fall("Katalog: 55 Einträge, Nummern eindeutig, Status und Erwartung gültig")
def _():
    e = K["eintraege"]
    assert len(e) == 55, len(e)
    ids = [x["id"] for x in e]
    assert len(set(ids)) == len(ids), "doppelte Nummer"
    for x in e:
        assert x["plan_status"] in K["status"], x
        assert x.get("erwartet", "erkannt") in ("erkannt", "meldung", "luecke"), x
        if x.get("erwartet", "erkannt") != "luecke":   # eine Lücke darf noch ohne Prüfteil sein (braucht echte STEP)
            assert x.get("pruefteile") or x.get("extern"), f"{x['id']}: weder Prüfteil noch externer Nachweis"


@fall("Katalog: jedes Prüfteil und jeder externe Nachweis existiert")
def _():
    for x in K["eintraege"]:
        for p in x.get("pruefteile") or ():
            if p != "*":
                assert (HIER / f"{p}.step").is_file(), f"{x['id']}: {p}.step fehlt"
        for pfad in re.findall(r"(?:tests|werkzeuge)/[\w./]+\.py", x.get("extern", "")):
            assert (WURZEL / pfad).is_file(), f"{x['id']}: {pfad} fehlt"


@fall("Katalogteile: Ordner = Erzeuger")
def _():
    text = (HIER / "erzeuge_katalog_teile.py").read_text(encoding="utf-8")
    namen = set(re.findall(r'out\["(GK\d\d_[^"]+)"\]', text))
    dateien = {p.stem for p in (HIER / "step_katalog").glob("*.step")}
    assert namen == dateien, (sorted(namen ^ dateien))
    benutzt = {p.split("/")[1] for x in K["eintraege"] for p in x.get("pruefteile") or () if p.startswith("step_katalog/")}
    assert benutzt == dateien, sorted(benutzt ^ dateien)


def _teil(**kw):
    t = {"profil": "Rundrohr", "typ": "Profil", "hinweise": [], "bilanz": {"ok": True, "laenge_kanten": 100.0,
         "laenge_konturen": 100.0}, "kk": {"schnitt_ohne_kontur": 0, "max_abw_linie_mm": 0.01},
         "konturen": [{"art": "Ende A", "form": "gerade", "schnittlaenge": 133.2},
                      {"art": "Ende B", "form": "komplex", "schnittlaenge": 137.9}]}
    t.update(kw)
    return {"teile": [t]}


@fall("Bewertung: Treffer, Sollwert und Status")
def _():
    g = K["grenzen"]
    e = {"id": "X1", "plan_status": gk.OK, "pruefteile": ["a"], "treffer": {"profil": ["Rundrohr"]}}
    r = gk.bewerten(e, {"a": _teil()}, g)
    assert (r["E"], r["L"], r["status"]) == ("ok", "ok", gk.OK), r
    r = gk.bewerten(e, {"a": _teil(profil="Quadratrohr")}, g)
    assert r["E"] == "nein" and r["status"] == gk.LUECKE and gk.unerwartet(e, r), r
    e2 = dict(e, soll_schnitt={"ende": "Ende B", "laenge": 137.90})
    assert gk.bewerten(e2, {"a": _teil()}, g)["S"].startswith("ok"), "Soll 137,90 getroffen"
    e3 = dict(e, soll_schnitt={"ende": "Ende B", "laenge": 94.25})
    r = gk.bewerten(e3, {"a": _teil()}, g)
    assert r["S"].startswith("nein") and r["status"] == gk.TEIL, r
    # Linie im 3D über 0,02 mm: eigene Spalte (Paket G1), Status bleibt
    r = gk.bewerten(e, {"a": _teil(kk={"schnitt_ohne_kontur": 0, "max_abw_linie_mm": 0.08})}, g)
    assert r["D3"].startswith("nur Bild") and r["status"] == gk.OK, r
    # Darstellungseintrag (G02, pruefe_3d): dort zählt die angezeigte Linie, genaue Linie (G1) vor Netz-Linie
    e3d = dict(e, pruefe_3d=True)
    r = gk.bewerten(e3d, {"a": _teil(kk={"schnitt_ohne_kontur": 0, "max_abw_linie_mm": 0.08})}, g)
    assert r["status"] == gk.TEIL and gk.unerwartet(e3d, r), r
    r = gk.bewerten(e3d, {"a": _teil(kk={"schnitt_ohne_kontur": 0, "max_abw_linie_mm": 0.08,
                                         "max_abw_linie_genau_mm": 0.019})}, g)
    assert r["D3"] == "ok" and r["status"] == gk.OK, r
    # erwartete Meldung (Grenze) und erwartete Lücke
    em = {"id": "X2", "plan_status": gk.GRENZE, "erwartet": "meldung", "pruefteile": ["a"],
          "treffer": {"hinweis": "netzbegrenzt"}}
    r = gk.bewerten(em, {"a": _teil(hinweise=["Maße netzbegrenzt: …"])}, g)
    assert r["status"] == gk.GRENZE and not gk.unerwartet(em, r), r
    el = {"id": "X3", "plan_status": gk.LUECKE, "erwartet": "luecke", "pruefteile": ["a"],
          "treffer": {"hinweis": "eingezogen"}}
    r = gk.bewerten(el, {"a": _teil()}, g)
    assert r["status"] == gk.LUECKE and not gk.unerwartet(el, r), r
    # Ende am Gegenrohr, Kontur, Merkmal
    assert gk.treffer({"konturen": [{"art": "Ende B", "gegenrohr": True}]}, {"ende_gegenrohr": True})
    assert not gk.treffer({"konturen": [{"art": "Bohrung", "gegenrohr": True}]}, {"ende_gegenrohr": True})
    assert gk.treffer({"konturen": [{"art": "Senkung"}]}, {"kontur": ["Senkung", "Fließloch"]})
    assert not gk.treffer({"biegerohr": False}, {"attr": "biegerohr"})
    # Prüfteil ohne Messung: nicht gemessen, unerwartet
    r = gk.bewerten(e, {}, g)
    assert r["status"] == "nicht gemessen" and gk.unerwartet(e, r), r
    # nicht lesbares Prüfteil: auch bei erwarteter Lücke unerwartet (Codex #914); absichtlich defekte Prüfdatei nicht
    kaputt = {"fehler": "ValueError: STEP-Datei nicht lesbar", "teile": []}
    r = gk.bewerten(el, {"a": kaputt}, g)
    assert r["status"] == "nicht gemessen" and gk.unerwartet(el, r), r
    ea = {"id": "X4", "plan_status": gk.TEIL, "pruefteile": ["*"]}
    r = gk.bewerten(ea, {"a": _teil(), "step_import/I06_leer": kaputt}, g)
    assert r["status"] != "nicht gemessen", r
    r = gk.bewerten(ea, {"a": _teil(), "b": kaputt}, g)
    assert r["status"] == "nicht gemessen" and gk.unerwartet(ea, r), r


@fall("Editor-Spalte (G1b): Gegenprobe des Programms je Eintrag, ohne Wert „–“")
def _():
    import geometrie_katalog_editor as gke
    assert gke.bewerten([]) == {"Ed": "–"}
    assert gke.bewerten([{"ed": None}, {"ed": 0.03}]) == {"Ed": "ok (0.03 mm)"}
    assert gke.bewerten([{"ed": 0.03}, {"ed": 3.0}])["Ed"].startswith("nein 3.00")
    k = {"grenzen": gk.laden()["grenzen"], "eintraege": [{"id": "X9", "gruppe": "Test", "name": "Test", "plan_status": gk.OK,
                                                 "pruefteile": ["a"]}]}
    r = gk.auswerten(k, {"a": _teil()}, {"a": [{"ed": 0.05}]})[0]
    assert r["Ed"] == "ok (0.05 mm)", r
    assert "| Ed |" in gk.markdown(dict(k, stand="x", status=[gk.OK]), [dict(r, status=gk.OK)], {"a": {}}, 1.0)


@fall("Echte Dateien (G6): Zuordnung zu Katalogeinträgen, Kandidaten, andere Teile, Ordner im Repo abgelehnt")
def _():
    import geometrie_sammlung as gs
    import pruefsammlung
    assert gs.zaehlbar({"gruppe": "Profilarten", "treffer": {"profil": ["Rundrohr"]}})
    assert not gs.zaehlbar({"gruppe": "Enden", "treffer": {"profil": ["Rundrohr"]}})     # B09: nur über das Prüfteil
    assert not gs.zaehlbar({"gruppe": "Darstellung", "treffer": {"typ": ["Profil"]}})
    gerade = {"art": "Ende A", "form": "gerade"}, {"art": "Ende B", "form": "gerade"}
    rr = {"typ": "Profil", "profil": "Rundrohr", "koerper": 1, "konturen": list(gerade),
          "kk": {"max_abw_linie_genau_mm": 0.01}}
    loch = dict(rr, koerper=2, konturen=list(gerade) + [{"art": "Bohrung"}])
    stern = dict(rr, konturen=list(gerade) + [{"art": "Stern"}], kk={"max_abw_linie_genau_mm": 0.05})
    m = {"/x/a.step": {"teile": [rr, loch]}, "/x/b.step": {"teile": [stern, {"typ": "Drehteil"}]},
         "/x/c.step": {"fehler": "kaputt", "teile": []}}
    # Ed je Körper (Codex-Befund): nur das Teil mit Bohrung (Körper 2) liegt über der Grenze
    erg = gs.auswerten(K, m, {"/x/a.step": [{"ed": 0.01, "koerper": "1"}, {"ed": 0.5, "koerper": "2"}]})
    z = {"/".join(r["ids"]): r for r in erg["zeilen"]}
    assert z["A01"]["teile"] == 3 and z["A01"]["dateien"] == 2, z["A01"]
    c01 = next(r for k, r in z.items() if k.startswith("C01"))
    assert c01["teile"] == 1 and c01["auffaellig"] == 1, c01           # Ed 0,5 mm über der Grenze
    assert erg["anzahl"] == {"dateien": 3, "rohre": 3, "kein_rohr": 1, "unlesbar": 1, "gerade_ohne_kontur": 1}, erg
    assert list(erg["ohne_eintrag"]) == ["Rundrohr · Enden gerade/gerade · Stern"], erg["ohne_eintrag"]
    assert erg["kein_rohr"] == {"Drehteil": 1}
    assert any("3D-Linie 0.050" in a for _, _, a in erg["auffaellig"]), erg["auffaellig"]
    text = gs.markdown("x", erg, True)
    assert "| A01 | Rundrohr | 3 | 2 |" in text and "Drehteil: 1" in text and "c.step: kaputt" in text, text
    assert len(erg["auffaellig"]) == 2, erg["auffaellig"]     # a.step nur das Rohr mit Ed 0,5, b.step Stern (3D)
    try:
        pruefsammlung.ordner_pruefen(str(Path(gk.WURZEL) / "tests"))
    except SystemExit as ex:
        assert "Repository" in str(ex)
    else:
        raise AssertionError("Ordner im Repository muss abgelehnt werden")


@fall("Messung: Katalogteile mit richtigem Ergebnis treffen den unabhängigen Sollwert")
def _():
    ids = {"B07", "B08", "B09", "B12", "C08"}
    eintraege = [x for x in K["eintraege"] if x["id"] in ids]
    namen = sorted({p for x in eintraege for p in x["pruefteile"]})
    messungen = gk.messen(namen, prozesse=1)
    for x in eintraege:
        r = gk.bewerten(x, messungen, K["grenzen"])
        assert r["S"].startswith("ok"), f"{x['id']}: {r['S']}"
        assert r["E"] == "ok", f"{x['id']}: Erkennung {r['E']}"
        # B12 offenes Profil: keine Schnittkanten-Bilanz geschlossener Profile („–“), Länge prüft der Sollwert
        assert r["L"] == "ok" or x["id"] == "B12" and r["L"] == "–", f"{x['id']}: Schnittkanten-Bilanz {r['L']}"


if __name__ == "__main__":
    print(f"\n{fehler} Fehler" if fehler else "\nAlle Prüfungen bestanden")
    sys.exit(1 if fehler else 0)
