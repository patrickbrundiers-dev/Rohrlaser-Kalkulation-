"""Fingerabdruck des STEP-Imports über den Prüfdialog (Masterplan STEP-Import-Dialog, Paket S0, 16.12.2026).

Schutz für den Umbau des Prüfdialogs (S1-S9): Erkennung, Art, Profil, Werkstoff, Stückzahlen, Sätze und die daraus
übernommenen Positionen müssen bitgleich bleiben. Der Test misst feste Prüf-STEPs, baut den StepPruefDialog wie
angebot_fenster._step_importieren, schreibt die Werte (werte_schreiben) und übernimmt sie mit step.uebernehmen.
Aus den Werten, die der Dialog in die Messwerte schreibt (_uebernehmen, _profil, _werkstoff, _stueck, _saetze …),
und aus allen Feldern der neuen Positionen entsteht je Fall eine Prüfsumme. Sie steht in
tests/daten/step_import_fingerabdruck.json.

Plan 4.0 R7 (16.12.2026): Die Positions-Prüfsumme deckt nur Rechenwerte. Reine Informationsblöcke in
step_merkmale (INFO_BLOECKE, z. B. die Genauigkeitsklassen) stehen in einer eigenen Prüfsumme „info“: weicht nur sie
ab, meldet der Test einen HINWEIS statt eines Fehlers. So bricht ein neuer Hinweisblock den Schutz nicht mehr, eine
Änderung an Maßen, Längen, Konturen, Profil, Werkstoff, Stückzahlen oder Sätzen aber weiterhin.

Fälle: A = Vorgaben unverändert (Mehrteiler bleiben Einzelpositionen, Satz nur bei „Satz“/„schweiß…“ im Namen);
B = Bedienung wie ein Mensch: Werkstoff und Stückzahl für alle, Datei mit mehreren Teilen als Satz mit 2 Sätzen
und als Schweißbaugruppe, ein Teil abgewählt.

Aufruf: python tests/test_step_import_fingerabdruck.py            (prüfen)
        python tests/test_step_import_fingerabdruck.py --neu      (Sollwerte neu schreiben, nur nach Freigabe einer
                                                                   gewollten Rechenänderung, nie beim UI-Umbau)
"""
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import feste_zeiten  # noqa: E402
import step_messen  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import step  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.step_dialog import StepPruefDialog, satz_aus_namen  # noqa: E402

SOLL = HIER / "daten" / "step_import_fingerabdruck.json"
DATEIEN = ("step_rp/RP03_0142-34_Gehrung45_L600.step", "step_rp/RP04_0106-35_2xD8_L700.step",
           "step_anbau/A02_RE60x40x3_Bolzen.step", "step_regression/R08_Rahmen_4xRE80x40x3_Gehrung.step",
           "step_satz/T08_Gestell_Baugruppe.step", "step_struktur/S03_Rahmen_geschweisst.step",
           "step_bleche/B02_Blech_400x200x4_Bohrungen.step")
# Werte, die der Prüfdialog in die Messwerte schreibt (step.uebernehmen liest sie)
DIALOG_SCHLUESSEL = ("_uebernehmen", "_profil", "_werkstoff", "_stueck", "_saetze", "_je_satz", "_baugruppe",
                     "_blech_artikel", "_art", "_d3", "_anbau_weglassen", "_zusatz", "_artikel", "_bg_ziel")
# Nur Information, fließt in keinen Preis (Plan 4.0 R7): Genauigkeitsklassen (genauigkeit.py, Algorithmus 3.0 Q0),
# Plausibilitätshinweise (step_plausibel), Ampel-Begründungstexte, Anfrage-Funde (anfrage_befund)
INFO_BLOECKE = ("genauigkeit", "plausibel", "ampel_gruende", "anfrage_befund")
JETZT = "2026-12-16 12:00"      # feste Zeit für die Positionen (Protokoll)
TMP = Path(tempfile.mkdtemp())


def _rund(x):
    """Zahlen auf 6 Stellen, Container als Listen/Wörterbücher, Rest als Text (Netze bleiben draußen)."""
    if isinstance(x, bool) or x is None or isinstance(x, (int, str)):
        return x
    if isinstance(x, float):
        return round(x, 6)
    if isinstance(x, dict):
        return {str(k): _rund(v) for k, v in sorted(x.items(), key=lambda kv: str(kv[0])) if "netz" not in str(k)}
    if isinstance(x, (list, tuple)):
        return [_rund(v) for v in x]
    return str(x)


def _ids_festlegen(text):
    """Zufällige Kennungen der Schweißbaugruppen (baugruppe.id, bg_knoten) der Reihe nach durch ID1, ID2 … ersetzen."""
    ids = []
    for m in re.finditer(r'\\?"(?:id|bg_knoten)\\?": \\?"([0-9a-f]{10})\\?"', text):
        if m.group(1) not in ids:
            ids.append(m.group(1))
    for i, k in enumerate(ids, 1):
        text = text.replace(k, f"ID{i}")
    return text


def summe(daten):
    text = _ids_festlegen(json.dumps(_rund(daten), ensure_ascii=False, sort_keys=True))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def trennen(positionen):
    """Positionen in Rechenwerte und Informationsblöcke aus step_merkmale (INFO_BLOECKE) aufteilen."""
    rechnen, info = [], []
    for p in positionen:
        p = dict(p)
        sm = p.get("step_merkmale")
        d = json.loads(sm) if isinstance(sm, str) and sm.startswith("{") else None
        if isinstance(d, dict):
            info.append({b: d.pop(b) for b in INFO_BLOECKE if b in d})
            p["step_merkmale"] = d
        else:
            info.append({})
        rechnen.append(p)
    return rechnen, info


def messen():
    mw = []
    for f in DATEIEN:
        netze = Path(tempfile.mkdtemp(dir=TMP))
        zeilen = [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(HIER / f, netze)]
        mw += step.lade_netze(zeilen, netze)
    return mw


def fall(db, k, roh, bedienen):
    mw = [dict(m) for m in roh]
    d = StepPruefDialog(None, mw, k, "S235-10219", 1, db.zukauf_artikel_liste())
    bedienen(d)
    d.werte_schreiben()
    dialog = [{s: m[s] for s in DIALOG_SCHLUESSEL if s in m} | {"datei": m.get("datei"), "bauteil": m.get("bauteil")}
              for m in d.messwerte]
    werkstoff = d.werkstoff
    d.reject()
    erg = step.uebernehmen(mw, [], k, db.zeilen("gewinde"), None, werkstoff, None, neue_profile=True, jetzt=JETZT,
                           zukauf_liste=db.zukauf_artikel_liste())
    positionen = [{n: v for n, v in p.items() if not n.startswith("_netz")} for p in erg["positionen"]]
    rechnen, info = trennen(positionen)
    return dict(dialog=summe(dialog), positionen=summe(rechnen), info=summe(info), profile=summe(erg["profile"]),
                bericht=summe(erg["bericht"]), anzahl=len(positionen),
                saetze=sorted({str(p.get("satz")) for p in erg["positionen"] if p.get("satz")}))


def fall_a(d):
    """Vorgaben: nichts anfassen."""


def fall_b(d):
    """Wie ein Mensch: Werkstoff/Stück für alle, Mehrteiler als Satz (2) + Schweißbaugruppe, ein Teil abgewählt."""
    d.alle_setzen(werkstoff="S355-10219", stueck=3)
    mehr = sorted(x for x in d.mehrteilig if not satz_aus_namen(x)[0])
    assert mehr, "Prüf-STEPs ohne Mehrteiler"
    d.datei_waehlen(d.dateien.index(mehr[0]))
    d.satz_knopf.setChecked(True)
    d.satz_spin.setValue(2)
    if d.bg_haken.isEnabled():
        d.bg_haken.setChecked(True)
    z = next(z for z in d.zeilen if z.datei not in mehr)
    from PySide6.QtCore import Qt
    z.it.setCheckState(0, Qt.Unchecked)


def main():
    app = QApplication.instance() or QApplication([])      # noqa: F841 – Qt braucht die Anwendung
    db = Datenbank(TMP / "rohrlaser.db")
    feste_zeiten.setzen(db)
    k = db.kontext()
    roh = messen()
    assert len(roh) >= 10, len(roh)
    ist = {"A": fall(db, k, roh, fall_a), "B": fall(db, k, roh, fall_b)}
    # Grundregel: STEP mit mehreren Teilen nie automatisch Satz – außer „Satz“/„schweiß…“ im Namen (03.11.2026)
    am_namen = sorted({Path(str(m.get("datei"))).stem for m in roh if satz_aus_namen(m.get("datei"))[0]})
    assert ist["A"]["saetze"] == am_namen, (ist["A"]["saetze"], am_namen)
    assert ist["B"]["saetze"], "Fall B: Satz fehlt"
    if "--neu" in sys.argv:
        SOLL.write_text(json.dumps(ist, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("Sollwerte geschrieben:", SOLL)
        return
    soll = json.loads(SOLL.read_text(encoding="utf-8"))
    for name in ist:
        rechen_ist = {k: v for k, v in ist[name].items() if k != "info"}
        rechen_soll = {k: v for k, v in soll[name].items() if k != "info"}
        assert rechen_ist == rechen_soll, f"Fall {name} nicht bitgleich:\n ist  {rechen_ist}\n soll {rechen_soll}"
        print(f"OK     Fall {name}: {ist[name]['anzahl']} Positionen, Prüfsummen der Rechenwerte gleich")
        if ist[name]["info"] != soll[name].get("info"):
            print(f"HINWEIS Fall {name}: nur Informationsblöcke ({', '.join(INFO_BLOECKE)}) geändert "
                  f"(info {soll[name].get('info')} -> {ist[name]['info']}); Rechenwerte gleich. "
                  "Bei gewollter Änderung mit --neu nachziehen.")


if __name__ == "__main__":
    main()
