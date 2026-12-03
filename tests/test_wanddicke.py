"""Laserzeit nach der echten Wanddicke je Schnitt (Patrick 03.12.2026: „Kann man diese Logik auf alle Änderungen in
der Wandstärke einsetzen, dass intelligent die Geschwindigkeit angepasst wird?“ – „Ja, aus der STEP je Schnitt“,
„Alle Empfehlungen“: dünnere Stellen auch schneller, alte Angebote bleiben bis zum Neumessen, Schwelle 0,3 mm).
- W1 IPE 200 mit Stegbohrungen: Enden mit Dickenprofil (Steg 5,6 / Flansch 8,5), Bohrungen im Steg mit Dicke 5,6;
  Schneiddaten bisher für alles 8,5 mm (größte Wand), jetzt Steg und Bohrungen schneller.
- W2 UPN 100: Enden mit Dickenprofil, Schneidzeit kleiner als mit 8,5 mm überall.
- W3 Rechteckrohr mit Schlitz (überall gleiche Wand): keine Dickenfelder, Schneidzeit bitgleich.
- W4 Alte Position ohne gemessene Dicken (F2a): Schneidzeit wie bisher.
- W5 3D (zeit_3d): Dicke je Abschnitt aus dem Dickenprofil, innerhalb 0,3 mm zählt die Wand.
- W6 Profil von Hand geändert (Codex-Befund #790): Dicken eines anderen gemessenen Querschnitts gelten nicht.

Aufruf: python tests/test_wanddicke.py (mit PostgreSQL: werkzeuge/mit_pg.py)
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
import erzeuge_testteile as et  # noqa: E402
import step_messen  # noqa: E402
from formen_baukasten import schreibe  # noqa: E402
from test_halfenschiene import RE_SCHLITZ  # noqa: E402

from rohrlaser import rechnen, schneidweg, step  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

TRAEGER = HIER / "step_traeger"
fehler = []


def pruefe(bed, text):
    print(("OK    " if bed else "FEHLER ") + text)
    if not bed:
        fehler.append(text)


def einlesen(datei):
    t = Path(tempfile.mkdtemp())
    shutil.copy(datei, t / "x.step")
    step_messen.main(["--ausgabe", str(t / "m.txt"), "--json", str(t / "m.json"), "--netze", str(t / "n"),
                      str(t / "x.step")])
    mw = step.lade_netze(step.lies_messwerte(t / "m.txt"), t / "n")
    for x in mw:
        x.update(_saetze=1, _stueck=1, _uebernehmen=True)
    db = Datenbank(t / "b.db")
    erg = step.uebernehmen(mw, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 10, neue_profile=True,
                           zukauf_liste=[])
    db.profile_anlegen(erg["profile"])
    p = erg["positionen"][0]
    a = db.angebot_neu(dict(kunde="Test", maschine="T11"))
    db.position_neu(a, {n: v for n, v in p.items() if not n.startswith("_")})
    return db.angebot(a), db.positionen(a)[0], db.kontext(), db.tabellen()


def zeit(kopf, p, k, tab, mit=True):
    rechnen._LAUF_MERKER = None
    for name in dir(rechnen):
        o = getattr(rechnen, name)
        if hasattr(o, "cache_clear"):
            o.cache_clear()
    orig = rechnen.wanddicken
    if not mit:
        rechnen.wanddicken = lambda *a: None
    try:
        w = rechnen.position_werte(p, kopf, k, tab)
        return rechnen.schneidzeit(p, kopf, w["wand_schneiden"], tab, k)[2], w["wand_schneiden"]
    finally:
        rechnen.wanddicken = orig


# W1 IPE 200 mit Stegbohrungen
kopf, p, k, tab = einlesen(TRAEGER / "TR09_IPE200_Stegbohrungen_L1000.step")
t = json.loads(p["technik"])
pruefe(all(isinstance(t[s].get("dicken"), dict) for s in ("a", "b")), f"W1 Enden mit Dickenprofil: {t['a'].get('dicken')}")
dk = [e.get("dicke") for e in t["konturen"] if e.get("art") != "Gravur"]
pruefe(dk and all(abs((d or 0) - 5.6) < 0.2 for d in dk), f"W1 Stegbohrungen mit Dicke 5,6: {dk}")
neu, ws = zeit(kopf, p, k, tab)
alt, _ = zeit(kopf, p, k, tab, mit=False)
pruefe(ws == 8.5 and neu < alt - 3, f"W1 Schneidzeit mit Wanddicke je Schnitt {neu:.2f} s < alles mit 8,5 mm {alt:.2f} s")
sd = rechnen.schneiddaten("T11", p["werkstoff_id"], ws, tab, "Stahl")
wd = rechnen.wanddicken(p, kopf, sd, tab, k, (sd["vorschub_gross"],) * 3, k.profile[p["profil_id"]])
pruefe(wd and wd["zeit"] < 0 and wd["einstiche"] == sum(int(e.get("anzahl") or 1) for e in t["konturen"]
                                                                   if e.get("dicke")),
       f"W1 wanddicken: {wd and round(wd['zeit'], 2)} s, Einstiche {wd and wd['einstiche']}")

# W6 auf einem anderen Querschnitt gemessen (Profil von Hand geändert): Dicken gelten nicht
t6 = json.loads(p["technik"])
for z in [t6["a"], t6["b"]] + t6["konturen"]:
    z["messprofil"] = schneidweg.messprofil_text("IPE", 160, 82, 5.0)
z6, _ = zeit(kopf, dict(p, technik=json.dumps(t6)), k, tab)
pruefe(abs(z6 - alt) < 1e-9, f"W6 anderer Querschnitt gemessen: {z6:.4f} = ohne Dicken {alt:.4f}")
pruefe(rechnen._dicken_3d(dict(dicken={"5.6": 1.0}, messprofil=t6["a"]["messprofil"]), 8.5,
                          k.profile[p["profil_id"]]) == {8.5: 1.0}, "W6 3D: anderer Querschnitt zählt mit der Wand")

# W4 dieselbe Position ohne gemessene Dicken (altes Angebot)
for s in ("a", "b"):
    t[s].pop("dicken", None)
for e in t["konturen"]:
    e.pop("dicke", None)
p4 = dict(p, technik=json.dumps(t))
z4, _ = zeit(kopf, p4, k, tab)
pruefe(abs(z4 - alt) < 1e-9, f"W4 alte Position ohne Dicken unverändert: {z4:.4f} = {alt:.4f}")

# W2 UPN 100
kopf, p, k, tab = einlesen(TRAEGER / "TR08_UPN100_L900.step")
neu, ws = zeit(kopf, p, k, tab)
alt, _ = zeit(kopf, p, k, tab, mit=False)
pruefe(neu < alt - 0.5, f"W2 UPN 100: {neu:.2f} s < {alt:.2f} s (Wand Schneiddaten {ws})")

# W3 Rechteckrohr mit Schlitz: gleiche Wand überall
d = Path(tempfile.mkdtemp())
schreibe({"re": et.profil(RE_SCHLITZ, 200)}, d)
kopf, p, k, tab = einlesen(d / "re.step")
t = json.loads(p["technik"] or "{}")
pruefe(not any((t.get(s) or {}).get("dicken") for s in ("a", "b")) and
       not any(e.get("dicke") for e in t.get("konturen") or []), "W3 gleiche Wand: keine Dickenfelder")
neu, _ = zeit(kopf, p, k, tab)
alt, _ = zeit(kopf, p, k, tab, mit=False)
pruefe(neu == alt, f"W3 Schneidzeit bitgleich {neu} = {alt}")

# W5 Dicke je Abschnitt in 3D
pruefe(rechnen._dicken_3d({"dicken": {"5.6": 0.5, "8.5": 0.45}}, 8.5) == {5.6: 0.5, 8.5: 0.5},
       f"W5 Dickenprofil 3D: {rechnen._dicken_3d({'dicken': {'5.6': 0.5, '8.5': 0.45}}, 8.5)}")
pruefe(rechnen._dicken_3d({"dicke": 8.3}, 8.5) == {8.5: 1.0}, "W5 innerhalb 0,3 mm zählt die Wand")
pruefe(rechnen._dicken_3d({}, 3.0) == {3.0: 1.0}, "W5 ohne Messung: die Wand")

print("\n" + ("Alles in Ordnung." if not fehler else f"{len(fehler)} Fehler"))
sys.exit(1 if fehler else 0)
