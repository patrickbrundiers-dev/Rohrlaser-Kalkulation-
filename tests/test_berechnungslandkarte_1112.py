"""C-2026-009 Phase 8 (Patrick 11.12.2026): Regressionstest der Berechnungslandkarte mit Zählgrenzen.

Lässt werkzeuge/berechnungs_landkarte.py mit Zählern auf dem Testangebot S laufen (Hauptfenster stumm, Angebotsseite,
Zeitgeber und Hintergrund wie im Programm) und prüft, dass die in Phase 1-5 entfernten Leerläufe nicht zurückkommen:
- Kalkulations-PDF rechnet keine Schnittzeit neu (Bearbeitungslisten über den Merker),
- zweites Angebots-PDF ohne Änderung: kein Maschinenvergleich, keine Kalkulation neu,
- unverändert neu laden (Ende): kein Maschinenvergleich, keine Kalkulation neu,
- Kopf-Angebotsaufschlag und Materialpreis ändern: keine Schnittzeit neu (Schlüssel ohne Preisfelder),
- eine Zelle ändern: nur die Schnittzeiten der geänderten Position, nicht alle,
- über den ganzen Lauf: keine Kalkulation, Schnittzeit oder Maschinenvergleich mit schon gerechneten Eingaben.
Die Grenzen sind Zähler, keine Zeiten (unabhängig vom Rechner). Aufruf: python tests/test_berechnungslandkarte_1112.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
WERKZEUG = HIER.parent / "werkzeuge" / "berechnungs_landkarte.py"


def ok(text):
    print(f"OK  {text}")


def anzahl(vorgang, stufe):
    return d["vorgaenge"].get(vorgang, {}).get(stufe, {}).get("anzahl", 0)


def kurz(vorgang):
    """Nur die Zähler der Rechenstufen eines Vorgangs (für die Fehlermeldung)."""
    return {s: e["anzahl"] for s, e in d["vorgaenge"].get(vorgang, {}).items() if s in (SZ, KALK, MV)}


aus = Path(tempfile.mkdtemp(prefix="lk_test_")) / "landkarte_S.json"
r = subprocess.run([sys.executable, str(WERKZEUG), str(aus), "--groesse", "S"], capture_output=True, text=True,
                   timeout=1800)
if r.returncode != 0 or not aus.exists():
    print(r.stdout[-4000:], r.stderr[-4000:])
    raise SystemExit("Berechnungslandkarte lief nicht durch")
d = json.loads(aus.read_text(encoding="utf-8"))
assert not d["info"].get("fehler"), d["info"].get("fehler")
ok(f"Landkarte S durchgelaufen ({d['info'].get('angebot')}, {d.get('roh')} Ereignisse)")

SZ, KALK, MV = "rechnen._schneidzeit_teile_rechnen", "rechnen._kalkulation", "maschinen_vergleich.rechnen_auf"
oeffnen = anzahl("Angebot öffnen", SZ)
assert oeffnen > 0, kurz("Angebot öffnen")

assert anzahl("Kalkulation-PDF", SZ) == 0, kurz("Kalkulation-PDF")
ok("Kalkulations-PDF: keine Schnittzeit neu gerechnet")
for v in ("Angebots-PDF zweimal", "Neu laden unverändert (Ende)"):
    assert anzahl(v, MV) == 0 and anzahl(v, KALK) == 0, (v, kurz(v))
ok("zweites Angebots-PDF und unverändert neu laden: kein Maschinenvergleich, keine Kalkulation")
for v in ("Kopf Angebotsaufschlag ändern", "Materialpreis (Stammdaten) ändern"):
    assert anzahl(v, SZ) == 0, (v, kurz(v))
ok("Aufschlag und Materialpreis ändern: keine Schnittzeit neu")
for v in ("Zelle Bezeichnung ändern", "Zelle Stückzahl ändern", "Zelle Länge ändern"):
    n = anzahl(v, SZ)
    assert n < oeffnen and n <= 10, (v, n, oeffnen)
ok(f"Zelle ändern: nur die Schnittzeiten der geänderten Position (höchstens 10 statt {oeffnen})")
w = d["wiederholt"]
for stufe in (KALK, SZ, MV):
    assert w.get(stufe, {}).get("schon_gerechnet", 0) == 0, (stufe, w.get(stufe))
ok("ganzer Lauf: keine Kalkulation, Schnittzeit oder Maschinenvergleich mit schon gerechneten Eingaben")
print("Alle Prüfungen bestanden.")
