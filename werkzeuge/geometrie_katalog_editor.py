"""Geometrie-Katalog, Paket G1b: liegt der Rohr-Editor wie die STEP? (Plan „Jede Rohrgeometrie korrekt erkennen und
darstellen“, Patrick 15.12.2026).

Je Prüfteil wird die STEP wie im Programm gemessen (step_messen) und übernommen (step.uebernehmen). Dabei rechnet das
Programm für jedes Rohr schon die 3D-Gegenprobe Editor gegen STEP (step_gegenprobe: Linien der Konturen und Enden in
beide Richtungen, ebene Gehrungen wie konstruiert, offene Profile ausgerichtet, Senkung und Fase am Ende wie dort
beschrieben) und schreibt das Ergebnis an die Position ('_step_abweichung', Hinweis ab step_gegenprobe.GRENZE). Die
Spalte Ed übernimmt genau diesen Wert, es gibt keine zweite Rechnung.

Die 2D-Abwicklung wird hier bewusst nicht gegen die STEP verglichen: sie zeigt den 2D-Schnitt (radial gelasert, bei
Bohrungen im Rundrohr innen maßhaltig, ebene Gehrungen an der langen Seite um Wand · tan(Winkel) kürzer, Patrick
28.10.2026) und weicht deshalb gewollt vom Modell ab. Ein 2D-Vergleich braucht die STEP-Kanten auf dieselbe Weise
abgebildet (eigenes Paket, mit dem Editor-Thread abgestimmt).

Braucht PostgreSQL (Datenbank des Programms):
  python werkzeuge/mit_pg.py -- python werkzeuge/geometrie_katalog.py --editor [--nur B07,C08]
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
TESTS = WURZEL / "tests"


def _pfade():
    for p in (HIER, WURZEL / "programm", WURZEL / "programm" / "step_messung"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def pruefen(namen, melden=print):
    """{Prüfteil: [dict(artikel, profil, ed)]} für die Prüfteile namen (relativ zu tests/, ohne .step); ed in mm
    oder None (nicht vergleichbar, z. B. Biegerohr, Knickrahmen, Blech)."""
    _pfade()
    import geometrie_katalog as gk
    out = {n: [] for n in namen}
    # Runden mit eindeutigen Dateinamen: Ergebnisse werden über Dateiname + Artikel zugeordnet (Codex-Befund: gleich
    # benannte Dateien in Unterordnern)
    runden = []
    for n in namen:
        r = next((r for r in runden if Path(str(gk.datei(n))).name not in r), None)
        if r is None:
            runden.append(r := {})
        r[Path(str(gk.datei(n))).name] = n
    for r in runden:
        _runde(list(r.values()), out, gk, melden)
    return out


def _runde(namen, out, gk, melden):
    import step_messen
    from rohrlaser import step
    from rohrlaser.datenbank import Datenbank
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        db = Datenbank(tmp / "rohrlaser.db")
        dateien = [str(gk.datei(n)) for n in namen]
        step_messen.main(["--ausgabe", str(tmp / "r.csv"), "--netze", str(tmp)] + dateien)
        ms = step.lade_netze(step.lies_messwerte(tmp / "r.csv"), tmp)
        datei_zu_name = {Path(d).name: n for d, n in zip(dateien, namen)}
        nach_artikel = {}
        for m in ms:
            nach_artikel.setdefault(m.get("artikel"), []).append(m)
        erg = step.uebernehmen(list(ms), [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 1,
                               neue_profile=True)
        for p in erg["positionen"]:
            kand = nach_artikel.get(p.get("artikel")) or []
            if len({str(m.get("datei")) for m in kand}) != 1:
                if kand:    # gleicher Artikel in zwei Dateien: nicht sicher zuzuordnen, lieber kein Wert
                    melden(f"  {p.get('artikel')}: in mehreren Dateien, Ed nicht zugeordnet")
                continue
            m = kand[0]
            name = datei_zu_name.get(Path(str(m.get("datei") or "")).name)
            if name is None:
                continue
            z = dict(artikel=p.get("artikel"), profil=m.get("profilform"), koerper=m.get("koerper"),
                     ed=p.get("_step_abweichung"))
            out[name].append(z)
            melden(f"  {name} {z['artikel']}: Ed {z['ed']}")
    return out


def bewerten(teile):
    """Spalte Ed eines Katalogeintrags aus den Ergebnissen seiner Prüfteile: 'ok (x mm)', 'nein x mm' (über
    step_gegenprobe.GRENZE: das Programm gibt dann beim Übernehmen einen Hinweis) oder '–' (kein vergleichbares
    Rohr)."""
    _pfade()
    from rohrlaser.step_gegenprobe import GRENZE
    werte = [t["ed"] for t in teile if isinstance(t.get("ed"), (int, float))]
    if not werte:
        return {"Ed": "–"}
    m = max(werte)
    return {"Ed": f"ok ({m:.2f} mm)" if m <= GRENZE else f"nein {m:.2f} mm"}
