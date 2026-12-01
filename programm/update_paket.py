"""Dateiliste (Update.json) und Update-Pakete für das Online-Update erzeugen (Build, GitHub Actions).

Aufruf:
  python programm/update_paket.py --programm dist/Rohrlaser-Angebotskalkulation --ziel update_dateien
         --stand 57 [--commit SHA] [--adresse URL] [--in-programm]
--adresse      Adresse der Pakete (Release update-dateien im Repository Rohrlaser-Updates), steht in der Dateiliste
--in-programm  Dateiliste und Signatur zusätzlich in den Programmordner legen (kommt so ins ZIP: installierter Stand)
--offline DATEI  zusätzlich die Update-Datei (.rlupdate) für Offline-Updates und Update-Ordner schreiben
               (Dateiliste, Signatur, alle Pakete; Release „download“, Update-Center → Update-Datei einspielen)
--aenderung    Text "Was ist neu"; ohne Angabe die Kurzfassung der aktuellen Version aus neuerungen.py (öffentlich:
               keine PR-Titel, kein Commit, Audit H4)

Zweiter Kanal mit denselben Paketen (Staging, Entscheidung E-04):
  python programm/update_paket.py kanal --quelle update_dateien --ziel update_test --adresse URL
kopiert die Pakete unverändert und schreibt eine Dateiliste, die sich nur in "adresse" unterscheidet, neu signiert.
So prüft der Staging-PC über update-test genau die Pakete, die nach der Freigabe in update-dateien gehen.

Signatur (Audit H3): Mit dem privaten Update-Schlüssel aus der Umgebungsvariable UPDATE_SIGNATUR (Base64 der 32 Byte,
GitHub-Secret; Schlüssel-ID aus UPDATE_SIGNATUR_ID, Vorgabe U1) entsteht Update.json.sig neben Update.json.
Steht in rohrlaser/update_schluessel.py ein öffentlicher Schlüssel, verlangt das Programm die Signatur: dann bricht
der Build ohne Secret oder mit einem nicht passenden Secret ab, statt eine unsignierte Liste zu veröffentlichen.
"""
import argparse
import base64
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rohrlaser import VERSION, update  # noqa: E402
from rohrlaser.neuerungen import NEUERUNGEN  # noqa: E402


def schema_version():
    """Datenbank-Schema dieses Programms (steht in der Dateiliste: Prüfung der Verträglichkeit vor dem Update)."""
    text = (Path(__file__).resolve().parent / "rohrlaser" / "datenbank.py").read_text(encoding="utf-8")
    return int(re.search(r"^SCHEMA_VERSION = (\d+)", text, re.M).group(1))


def letzte_aenderung(version=VERSION, neuerungen=None):
    """Kurzfassung der Neuerungen dieser Version (ohne Verweise und Auszeichnung), sonst leer."""
    for eintrag in neuerungen or NEUERUNGEN:
        if eintrag[0] == version:
            text = re.sub(r"\s*\([^()]*\[\[[a-z0-9_]+\]\][^()]*\)", "", eintrag[2] if len(eintrag) > 2 else eintrag[1])
            text = re.sub(r"\s*\[\[[a-z0-9_]+\]\]", "", text)
            return re.sub(r"<[^>]+>", "", text).replace(" ,", ",").strip()
    return ""


def signieren(ziel, umgebung=None):
    """Update.json.sig zu ziel/Update.json schreiben (Schlüssel aus UPDATE_SIGNATUR). Ergebnis: Schlüssel-ID oder None
    (ohne Secret, nur erlaubt, solange das Programm keine Signatur verlangt). Prüft die Signatur gleich mit den
    eingebauten öffentlichen Schlüsseln."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    umgebung = os.environ if umgebung is None else umgebung
    pflicht = bool(update.update_schluessel())
    geheim = (umgebung.get("UPDATE_SIGNATUR") or "").strip()
    if not geheim:
        if pflicht:
            raise SystemExit("Secret UPDATE_SIGNATUR fehlt, das Programm verlangt signierte Dateilisten: "
                             "Build abgebrochen, nichts veröffentlicht.")
        print("::warning::Secret UPDATE_SIGNATUR fehlt: Dateiliste bleibt unsigniert (noch erlaubt)")
        return None
    sid = (umgebung.get("UPDATE_SIGNATUR_ID") or "U1").strip()
    try:
        privat = Ed25519PrivateKey.from_private_bytes(base64.b64decode(geheim, validate=True))
    except ValueError as e:
        raise SystemExit(f"UPDATE_SIGNATUR ist kein gültiger Ed25519-Schlüssel: {e}") from None
    daten = (Path(ziel) / update.DATEILISTE).read_bytes()
    sig = update.signatur_erstellen(daten, privat, sid)
    (Path(ziel) / update.SIGNATUR).write_text(json.dumps(sig), encoding="ascii")
    if pflicht:
        try:
            update.signatur_pruefen(daten, sig, update.update_schluessel())
        except update.UpdateFehler as e:
            raise SystemExit(f"UPDATE_SIGNATUR passt nicht zu update_schluessel.py: {e}") from None
    return sid


def kanal_kopie(quelle, ziel, adresse, umgebung=None):
    """Pakete aus quelle bytegleich nach ziel kopieren, Dateiliste mit anderer Adresse schreiben und signieren
    (Testkanal update-test vor der Freigabe, E-04). Ergebnis: (Dateiliste, Schlüssel-ID oder None)."""
    quelle, ziel = Path(quelle), Path(ziel)
    if quelle.resolve() == ziel.resolve():
        raise SystemExit("kanal: Quelle und Ziel sind derselbe Ordner")
    ziel.mkdir(parents=True, exist_ok=True)
    liste = json.loads((quelle / update.DATEILISTE).read_text(encoding="utf-8"))
    for paket in liste["pakete"]:
        shutil.copyfile(quelle / paket, ziel / paket)
    liste["adresse"] = adresse
    (ziel / update.DATEILISTE).write_text(json.dumps(liste, indent=1, ensure_ascii=False), encoding="utf-8")
    return liste, signieren(ziel, umgebung)


def konsole_sicher():
    """Ausgaben nie am Zeichensatz der Konsole scheitern lassen (Sammel-Update 0.9.465, Lauf 2397: Windows-Konsole
    cp1252, „→“ im Änderungstext brach update_paket.py nach dem fertigen Paket ab). Nicht darstellbare Zeichen
    erscheinen als \\u2192 statt eines Abbruchs."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass


UPDATE_REPO = "patrickbrundiers-dev/Rohrlaser-Updates"    # nur Build (Release-Werkzeug), nie im Programm


def main(argv=None):
    konsole_sicher()
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["kanal"]:
        ak = argparse.ArgumentParser(prog="update_paket.py kanal")
        ak.add_argument("--quelle", required=True)
        ak.add_argument("--ziel", required=True)
        ak.add_argument("--adresse", required=True)
        k = ak.parse_args(argv[1:])
        liste, sid = kanal_kopie(k.quelle, k.ziel, k.adresse)
        print(f"Kanal {k.adresse}: Stand {liste['stand']}, {len(liste['pakete'])} Pakete kopiert, "
              + (f"signiert mit {sid}" if sid else "unsigniert"))
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--programm", required=True)
    ap.add_argument("--ziel", required=True)
    ap.add_argument("--stand", required=True, type=int)
    ap.add_argument("--commit", default="")       # nicht mehr öffentlich (Audit H4); nur noch angenommen
    # Ordner der Dateiliste im Release (nur zur Information in der Dateiliste; das Programm lädt nichts aus dem Internet)
    ap.add_argument("--adresse", default=f"https://github.com/{UPDATE_REPO}/releases/download/update-dateien/")
    ap.add_argument("--aenderung")
    ap.add_argument("--in-programm", action="store_true")
    ap.add_argument("--offline")
    a = ap.parse_args(argv)
    aenderung = letzte_aenderung() if a.aenderung is None else a.aenderung
    liste = update.erstellen(a.programm, a.ziel, a.stand, "", aenderung, a.adresse, schema=schema_version())
    sid = signieren(a.ziel)
    if a.offline:
        from rohrlaser import update_verteilen
        datei = update_verteilen.datei_erstellen(a.ziel, a.offline)
        print(f"Update-Datei {datei}: {datei.stat().st_size / 1e6:.1f} MB")
    if a.in_programm:           # mit Signatur: echtheit.py prüft beim Start die eigenen Dateien gegen diese Liste
        shutil.copyfile(Path(a.ziel) / update.DATEILISTE, Path(a.programm) / update.DATEILISTE)
        if (Path(a.ziel) / update.SIGNATUR).is_file():
            shutil.copyfile(Path(a.ziel) / update.SIGNATUR, Path(a.programm) / update.SIGNATUR)
    groesse = sum(p["groesse"] for p in liste["pakete"].values())
    print(f"Stand {liste['stand']}: {len(liste['dateien'])} Dateien in {len(liste['pakete'])} Paketen, "
          f"{groesse / 1e6:.1f} MB; Änderung: {aenderung}; "
          + (f"signiert mit {sid}" if sid else "unsigniert"))
    print(json.dumps({p: d["groesse"] for p, d in sorted(liste["pakete"].items(), key=lambda x: -x[1]["groesse"])[:5]}))


if __name__ == "__main__":
    main()
