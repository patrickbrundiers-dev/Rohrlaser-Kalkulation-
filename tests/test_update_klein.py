"""Update-Datei verkleinern (29.11.2026): LZMA-Pakete, gleiche Dateien nur einmal, Bilder der Anleitung mit Farbtabelle.

Prüft: Pakete sind LZMA und Byte für Byte reproduzierbar (auch parallel gepackt), gleiche kleine Dateien an zwei
Stellen liegen in genau einem Paket und kommen über laden() an beiden Stellen richtig an, die Update-Datei (.rlupdate)
lässt sich wie bisher auspacken, und die Farbtabelle der Anleitungsbilder ist bei bis zu 256 Farben verlustfrei.
Aufruf: python tests/test_update_klein.py
"""
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "anleitung"))
from rohrlaser import update, update_verteilen  # noqa: E402

update.update_schluessel = lambda: {}       # unsignierte Test-Dateilisten (Signatur: test_update_signatur.py)
tmp = Path(tempfile.mkdtemp(prefix="update_klein_"))


def programm(ordner, extra=b""):
    ordner = Path(ordner)
    dateien = {"Rohrlaser-Angebotskalkulation.exe": b"MZ" + extra + bytes(200_000),
               "_internal/gross.dll": bytes(range(256)) * 6000}
    for i in range(30):     # dieselben kleinen Dateien im Hauptprogramm und in STEP-Import (wie rohrlaser/*.pyd)
        inhalt = f"Modul {i} ".encode() * 400
        dateien[f"_internal/rohrlaser/m{i:02d}.pyd"] = inhalt
        dateien[f"STEP-Import/_internal/rohrlaser/m{i:02d}.pyd"] = inhalt
    dateien["STEP-Import/_internal/nur_step.pyd"] = b"nur STEP" * 100
    for rel, inhalt in dateien.items():
        p = ordner / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(inhalt)
    return ordner


# 1. Pakete: LZMA, jede Prüfsumme genau einmal über alle Pakete
v2 = programm(tmp / "v2", b"neu")
liste = update.erstellen(v2, tmp / "p2", 2, adresse="https://example.invalid/u/")
eintraege = {}
for paket in liste["pakete"]:
    with zipfile.ZipFile(tmp / "p2" / paket) as z:
        for e in z.infolist():
            assert e.compress_type == zipfile.ZIP_LZMA, (paket, e.compress_type)
            assert e.filename not in eintraege, f"{e.filename} doppelt ({eintraege.get(e.filename)}, {paket})"
            eintraege[e.filename] = paket
assert set(eintraege) == {d["sha256"] for d in liste["dateien"].values()}
for i in range(30):
    a, b = (liste["dateien"][f"{v}_internal/rohrlaser/m{i:02d}.pyd"]["paket"] for v in ("", "STEP-Import/"))
    assert a == b, "gleiche Datei: beide Pfade im selben Paket"

# 2. Reproduzierbar: zweiter Lauf ergibt dieselben Pakete Byte für Byte (parallel gepackt)
liste_b = update.erstellen(v2, tmp / "p2b", 2, adresse="https://example.invalid/u/")
assert liste_b["pakete"] == liste["pakete"] and liste_b["dateien"] == liste["dateien"]

# 3. Laden aus dem Ordner (wie Update-Ordner/Server): alle Dateien, auch die doppelten, kommen richtig an
alt = programm(tmp / "v1")
update.erstellen(alt, tmp / "p1", 1, adresse="https://example.invalid/u/")
shutil.copyfile(tmp / "p1" / update.DATEILISTE, alt / update.DATEILISTE)
online = json.loads((tmp / "p2" / update.DATEILISTE).read_text(encoding="utf-8"))
plan = update.planen(alt, online)
assert "Rohrlaser-Angebotskalkulation.exe" in plan["neu"]
plan_alle = update.planen(alt, online, alle=True)
assert set(plan_alle["neu"]) == set(online["dateien"])
neu = update.laden(alt, str(tmp / "p2" / update.DATEILISTE), online, plan_alle)
for rel, d in online["dateien"].items():
    assert update.pruefsumme(neu / d["sha256"]) == d["sha256"], rel

# 4. Update-Datei (.rlupdate): weiter ZIP ohne Kompression um die LZMA-Pakete, auspacken wie bisher
datei = update_verteilen.datei_erstellen(tmp / "p2", tmp / "Rohrlaser-Update.rlupdate")
update_verteilen.datei_auspacken(datei, tmp / "aus")
for paket, info in liste["pakete"].items():
    assert update.pruefsumme(tmp / "aus" / paket) == info["sha256"]

# 5. Anleitung: Farbtabelle verlustfrei bei bis zu 256 Farben, sonst höchstens 256 Farben
import pdf_klein  # noqa: E402
from PIL import Image  # noqa: E402

bild = Image.new("RGB", (64, 48), (255, 255, 255))
for x in range(64):
    bild.putpixel((x, x % 48), (x * 4, 0, 255 - x))
bild.putpixel((3, 3), (0, 0, 0))
index, palette = pdf_klein.farbtabelle(64, 48, bild.tobytes())
farben = [palette[k:k + 3] for k in range(0, len(palette), 3)]
assert len(farben) <= 256 and b"".join(farben[i] for i in index) == bild.tobytes(), "verlustfrei"
verlauf = Image.linear_gradient("L").resize((300, 200)).convert("RGB")
verlauf = Image.merge("RGB", (verlauf.split()[0], verlauf.split()[0].rotate(90), verlauf.split()[0].transpose(0)))
index, palette = pdf_klein.farbtabelle(*verlauf.size, verlauf.tobytes())
assert len(palette) // 3 <= 256 and len(index) == 300 * 200

# 6. Kleine PDF mit reportlab: wird kleiner, bleibt lesbar, Bilder als Indexed
try:
    import pypdf  # noqa: F401
except ImportError:
    print("pypdf fehlt: PDF-Probe übersprungen (requirements-dev.txt)")
else:
    from reportlab.pdfgen import canvas
    png = tmp / "foto.png"
    gross = Image.new("RGB", (800, 500), (240, 244, 248))
    for y in range(0, 500, 20):
        for x in range(800):
            gross.putpixel((x, y), (30, 90, 160))
    gross.save(png)
    pdf = tmp / "probe.pdf"
    c = canvas.Canvas(str(pdf))
    c.drawString(72, 800, "Probe")
    c.drawImage(str(png), 72, 300, 400, 250)
    c.save()
    vorher, nachher = pdf_klein.verkleinern(pdf)
    assert nachher < vorher, (vorher, nachher)
    leser = pypdf.PdfReader(str(pdf))
    assert "Probe" in leser.pages[0].extract_text()
    for b in leser.pages[0].images:
        assert b.image.convert("RGB").tobytes() == gross.tobytes(), "Bild Pixel für Pixel gleich"

shutil.rmtree(tmp, ignore_errors=True)
print("test_update_klein: alles in Ordnung")
