"""Bilder einer fertigen Anleitungs-PDF kleiner speichern (Update-Datei verkleinern, 29.11.2026).

reportlab bettet jedes Bildschirmfoto als unkomprimiertes RGB (Flate, dazu ASCII85) ein: die Bedienungsanleitung
wurde so 66 MB, die Kurzanleitung 50 MB groß, rund ein Fünftel der Update-Datei. Hier wird jedes RGB-Bild in eine
Farbtabelle (PDF „Indexed“, höchstens 256 Farben) umgewandelt und mit Flate neu gepackt:
- Bilder mit höchstens 256 Farben (die meisten Bildschirmfotos) bleiben Pixel für Pixel gleich.
- Bilder mit mehr Farben (3D-Ansichten mit Verläufen) bekommen eine Farbtabelle mit Fehlerstreuung; am Bildschirm
  und im Druck ist kein Unterschied zu sehen.
Text, Verweise, Lesezeichen und Seiten bleiben unverändert. Ergebnis im Bau 0.9.571: 66 → 22 MB und 50 → 16 MB.

Braucht pypdf (requirements-dev.txt, nur beim Bau der Anleitung). Fehlt es, bleibt die PDF wie sie ist.
"""
import os
import zlib
from pathlib import Path


def _rgb_bild(obj):
    """(Breite, Höhe, RGB-Bytes) eines reinen RGB-Bildes mit 8 Bit ohne Maske, sonst None."""
    if obj.get("/Subtype") != "/Image" or obj.get("/ColorSpace") != "/DeviceRGB":
        return None
    if obj.get("/BitsPerComponent") != 8 or "/SMask" in obj or "/Mask" in obj:
        return None
    if obj.get("/Filter") in ("/DCTDecode", ["/DCTDecode"]):
        return None
    breite, hoehe = int(obj["/Width"]), int(obj["/Height"])
    daten = obj.get_data()
    if len(daten) != breite * hoehe * 3:
        return None
    return breite, hoehe, daten


def farbtabelle(breite, hoehe, daten):
    """RGB-Bytes -> (Index-Bytes, Palette-Bytes). Höchstens 256 Farben: verlustfrei (geprüft, sonst None), mehr
    Farben: Median Cut mit Fehlerstreuung."""
    from PIL import Image
    bild = Image.frombytes("RGB", (breite, hoehe), daten)
    wenige = bild.getcolors(256) is not None
    idx = bild.quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    if wenige and idx.convert("RGB").tobytes() != daten:
        return None             # darf nicht vorkommen: dann bleibt das Bild, wie es ist
    n = max(idx.getdata()) + 1
    return idx.tobytes(), bytes(idx.getpalette()[:3 * n])


def verkleinern(pfad):
    """PDF pfad an Ort und Stelle verkleinern. Ergebnis: (Größe vorher, Größe nachher) in Byte oder None ohne pypdf."""
    try:
        import pypdf
        from pypdf.generic import ArrayObject, ByteStringObject, NameObject, NumberObject
    except ImportError:
        print("::warning::pypdf fehlt (requirements-dev.txt): Bilder der Anleitung bleiben unkomprimiert")
        return None
    import logging
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # „missing EOD in ASCIIHexDecode“ der reportlab-Bilder
    pfad = Path(pfad)
    vorher = pfad.stat().st_size
    schreiber = pypdf.PdfWriter(clone_from=str(pfad))
    erledigt = set()
    for seite in schreiber.pages:
        res = seite.get("/Resources")
        xo = res.get_object().get("/XObject") if res is not None else None
        if xo is None:
            continue
        for ref in xo.get_object().values():
            obj = ref.get_object()
            if id(obj) in erledigt:
                continue
            erledigt.add(id(obj))
            bild = _rgb_bild(obj)
            if bild is None:
                continue
            tabelle = farbtabelle(*bild)
            if tabelle is None:
                continue
            index, palette = tabelle
            obj._data = zlib.compress(index, 9)
            obj[NameObject("/Filter")] = NameObject("/FlateDecode")
            if "/DecodeParms" in obj:
                del obj["/DecodeParms"]
            obj[NameObject("/ColorSpace")] = ArrayObject([
                NameObject("/Indexed"), NameObject("/DeviceRGB"), NumberObject(len(palette) // 3 - 1),
                ByteStringObject(palette)])
            obj[NameObject("/Length")] = NumberObject(len(obj._data))
    schreiber.compress_identical_objects()
    tmp = pfad.with_name(pfad.name + ".klein")
    with open(tmp, "wb") as f:
        schreiber.write(f)
    os.replace(tmp, pfad)
    return vorher, pfad.stat().st_size
