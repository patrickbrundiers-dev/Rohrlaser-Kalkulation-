"""UI 3.0, Paket U0 Messbasis (16.12.2026): Foto- und Vergleichswerkzeug.

M1 Bildvergleich: gleiche Bilder 0 %, ein geändertes Feld genau sein Anteil, andere Größe 100 %, neu/entfallen erkannt,
   Übersicht vergleich.html und vergleich.json geschrieben
M2 Seitenfotos: werkzeuge/ui_fotos.py fotografiert die Hauptbereiche (Schnelllauf, 6 Fotos) mit stabilen Namen und
   fotos.json; ein zweiter Lauf ergibt dieselben Namen und Größen

Aufruf (nicht als root, braucht PostgreSQL): python werkzeuge/mit_pg.py -- python tests/test_ui_messbasis.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "werkzeuge"))

from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402

import ui_bildvergleich  # noqa: E402
import ui_fotos  # noqa: E402

app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
tmp = Path(tempfile.mkdtemp(prefix="ui_messbasis_"))


def bild(pfad, breite=100, hoehe=50, feld=None):
    b = QImage(breite, hoehe, QImage.Format_RGB32)
    b.fill(QColor(245, 247, 250))
    if feld:
        x, y, w, h = feld
        for i in range(x, x + w):
            for j in range(y, y + h):
                b.setPixel(i, j, QColor(31, 78, 120).rgb())
    b.save(str(pfad))


# M1
v, n = tmp / "v", tmp / "n"
v.mkdir()
n.mkdir()
bild(v / "gleich.png")
bild(n / "gleich.png")
bild(v / "feld.png")
bild(n / "feld.png", feld=(10, 10, 10, 5))          # 50 von 5000 Pixeln = 1 %
bild(v / "groesse.png")
bild(n / "groesse.png", breite=120)
bild(v / "weg.png")
bild(n / "neu.png")
erg = ui_bildvergleich.main([str(v), str(n), str(tmp / "vgl")])
assert erg["gleich.png"]["prozent"] == 0, erg["gleich.png"]
assert erg["feld.png"]["prozent"] == 1.0, erg["feld.png"]
assert erg["groesse.png"]["prozent"] == 100.0, erg["groesse.png"]
assert erg["weg.png"].get("entfallen") and erg["neu.png"].get("neu"), erg
assert (tmp / "vgl" / "vergleich.html").exists() and (tmp / "vgl" / "bilder" / "d_feld.png").exists()
assert ui_fotos.dateiname("Angebot > Kalkulation & Preis") == "Angebot_Kalkulation_Preis"
print("OK     M1 Bildvergleich: 0 % / 1 % / Größe 100 % / neu / entfallen, Übersicht geschrieben")

# M2
laeufe = []
for i in (1, 2):
    ziel = tmp / f"fotos{i}"
    r = subprocess.run([sys.executable, str(WURZEL / "werkzeuge" / "ui_fotos.py"), str(ziel), "--nur", "haupt",
                        "--max", "6"], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    daten = json.loads((ziel / "fotos.json").read_text(encoding="utf-8"))["fotos"]
    assert len(daten) == 6 and all((ziel / f"{k}.png").exists() for k in daten), daten
    laeufe.append({k: (e["breite"], e["hoehe"]) for k, e in daten.items()})
assert laeufe[0] == laeufe[1], laeufe
assert all(k.startswith(("haupt_", "sub_")) for k in laeufe[0]), laeufe[0]
print(f"OK     M2 Seitenfotos: 6 Fotos mit stabilen Namen in zwei Läufen gleich ({', '.join(sorted(laeufe[0])[:3])} …)")
# M3 Regression (Codex-Befund #936): eine Einstellungsseite, die nicht gezeigt werden kann, wird gemeldet
import ui_fotos  # noqa: E402


class _Bereich:
    def zeigen(self, s):
        if s.schluessel == "kaputt":
            raise RuntimeError("Testfehler")


class _Seite:
    def __init__(self, schluessel):
        self.schluessel = schluessel


gemeldet = []
assert ui_fotos.seite_zeigen(_Bereich(), _Seite("gut"), gemeldet) and not gemeldet
assert not ui_fotos.seite_zeigen(_Bereich(), _Seite("kaputt"), gemeldet)
assert gemeldet == ["Einstellungen kaputt: RuntimeError: Testfehler"], gemeldet
print("OK     M3 nicht zeigbare Einstellungsseite wird gemeldet (fotos.json „fehler“), nicht still übersprungen")
print("Alle Messbasis-Prüfungen bestanden.")
