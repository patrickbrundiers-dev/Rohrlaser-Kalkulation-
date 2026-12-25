"""Versionsstempel der Referenzsätze (Desktop Next Generation M1.4, Patrick 25.12.2026, docs/calculation/REFERENCE_CASES.md).

Die Sollwerte der Referenzsätze (Golden Master) dürfen sich nur bewusst ändern. tests/daten/referenz_stempel.json hält
je Solldatei die SHA-256-Prüfsumme und einen Verlauf: wann, mit welcher Programm- und Schemaversion, welche Dateien und
mit welchem Grund ein Sollstand neu geschrieben wurde. Ändert sich eine Solldatei ohne neuen Stempel, wird der Lauf rot.

Nach einer fachlich begründeten Änderung (Vorher/Nachher im PR, bei Ergebnisänderung Patricks Freigabe):
  python tests/test_referenz_stempel.py --neu "Grund der Änderung"

Aufruf: python tests/test_referenz_stempel.py [--neu GRUND]
"""
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
STEMPEL = HIER / "daten" / "referenz_stempel.json"
# Solldateien der Referenzsätze R1–R8 (REFERENCE_CASES.md); R1 sind die von Hand gerechneten Werte im Testskript
SOLL = (
    "tests/test_referenz_kalkulation.py",
    "tests/daten/regression_ergebnisse.json",
    "tests/daten/referenz_konturen_soll.json",
    "tests/daten/step_import_fingerabdruck.json",
    "tests/daten/katalog_wache_basis.json",
    "tests/daten/abwicklungskern_soll.json",
    "tests/daten/kurven_pruefsatz_soll.json",
    "tests/daten/packkern_fingerabdruck.txt",
)


def pruefsumme(rel):
    return hashlib.sha256((WURZEL / rel).read_bytes()).hexdigest()


def stand():
    return {rel: pruefsumme(rel) for rel in SOLL}


def _version(datei, muster):
    m = re.search(muster, (WURZEL / datei).read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else "?"


def neu(grund, heute=None):
    alt = json.loads(STEMPEL.read_text(encoding="utf-8")) if STEMPEL.exists() else {"stand": {}, "verlauf": []}
    jetzt = stand()
    geaendert = sorted(rel for rel in SOLL if alt["stand"].get(rel) != jetzt[rel])
    if not geaendert:
        print("Stempel aktuell, nichts zu tun")
        return 0
    alt["verlauf"].append({
        "datum": str(heute or datetime.date.today()),
        "programm": _version("programm/rohrlaser/__init__.py", r'^VERSION = "([^"]+)"'),
        "schema": _version("programm/rohrlaser/datenbank.py", r"^SCHEMA_VERSION = (\d+)"),
        "dateien": geaendert,
        "grund": grund,
    })
    alt["stand"] = jetzt
    STEMPEL.write_text(json.dumps(alt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Stempel neu: {', '.join(geaendert)}")
    return 0


def main(argv):
    if argv[:1] == ["--neu"]:
        if len(argv) < 2 or not argv[1].strip():
            print("Grund fehlt: --neu \"Grund der Änderung\"")
            return 2
        return neu(argv[1].strip())
    daten = json.loads(STEMPEL.read_text(encoding="utf-8"))
    jetzt = stand()
    assert set(daten["stand"]) == set(SOLL), ("Liste der Solldateien geändert – --neu mit Grund", sorted(daten["stand"]))
    falsch = [rel for rel in SOLL if daten["stand"][rel] != jetzt[rel]]
    assert not falsch, (f"Solldateien ohne neuen Stempel geändert: {', '.join(falsch)} – Änderung begründen und "
                        f"python tests/test_referenz_stempel.py --neu \"Grund\"")
    print(f"OK    {len(SOLL)} Solldateien unverändert gegenüber dem Stempel")
    for e in daten["verlauf"]:
        assert e.get("grund") and e.get("dateien") and e.get("programm") and e.get("datum"), e
    print(f"OK    Verlauf mit {len(daten['verlauf'])} Einträgen, jeder mit Grund")
    print("Alles in Ordnung.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
