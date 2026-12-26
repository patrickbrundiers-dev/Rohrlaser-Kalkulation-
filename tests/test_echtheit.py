"""Prüfung der eigenen Programmdateien beim Start (echtheit.py, Patrick 30.10.2026 „c“) und die Ablage der exakten
Dateiliste samt Signatur beim Online-Update (update.Dateiliste, einspielen). Jeder Lauf erzeugt eigene Testschlüssel.

Aufruf: python tests/test_echtheit.py
"""
import base64
import json
import shutil
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from rohrlaser import echtheit, update  # noqa: E402

PRIVAT = Ed25519PrivateKey.generate()
SCHL = {"T1": base64.b64encode(PRIVAT.public_key().public_bytes(serialization.Encoding.Raw,
                                                                serialization.PublicFormat.Raw)).decode("ascii")}
FREMD = Ed25519PrivateKey.generate()


def ok(text):
    print("OK    ", text)


def programm(ordner, version=b"1"):
    """Kleiner Programmordner wie im Paket: eigene .pyd, Programm, Fremdbibliothek, STEP-Import."""
    ordner = Path(ordner)
    dateien = {"Rohrlaser-Angebotskalkulation.exe": b"exe" + version,
               "_internal/rohrlaser/lizenz.cp312-win_amd64.pyd": b"lizenz" + version,
               "_internal/rohrlaser/datenbank.cp312-win_amd64.pyd": b"datenbank" + version,
               "_internal/nextube/gemeinsam/zahlen.cp312-win_amd64.pyd": b"zahlen" + version,
               "_internal/PySide6/Qt6Core.dll": b"qt" + version,
               "STEP-Import/STEP-Import.exe": b"step" + version,
               "STEP-Import/_internal/step_geometrie.cp312-win_amd64.pyd": b"geo" + version,
               "Bedienungsanleitung.pdf": b"pdf" + version}
    for rel, inhalt in dateien.items():
        (ordner / rel).parent.mkdir(parents=True, exist_ok=True)
        (ordner / rel).write_bytes(inhalt)
    return ordner


def release(prog, ziel, stand, privat=PRIVAT):
    update.erstellen(prog, ziel, stand, adresse="")
    daten = (Path(ziel) / update.DATEILISTE).read_bytes()
    (Path(ziel) / update.SIGNATUR).write_text(json.dumps(update.signatur_erstellen(daten, privat, "T1")),
                                              encoding="ascii")


tmp = Path(tempfile.mkdtemp(prefix="echtheit_"))
try:
    # ---------------------------------------------------------------- welche Dateien zählen
    for rel, soll in (("Rohrlaser-Angebotskalkulation.exe", True), ("STEP-Import/STEP-Import.exe", True),
                      ("_internal/rohrlaser/lizenz.cp312-win_amd64.pyd", True),
                      ("STEP-Import/_internal/rohrlaser/anbau.cp312-win_amd64.pyd", True),
                      ("STEP-Import/_internal/step_geometrie.cp312-win_amd64.pyd", True),
                      ("_internal/nextube/gemeinsam/zahlen.cp312-win_amd64.pyd", True),
                      ("_internal/nextubex/a.cp312-win_amd64.pyd", False),
                      ("_internal/PySide6/Qt6Core.dll", False), ("_internal/numpy/core/_multiarray.pyd", False),
                      ("Bedienungsanleitung.pdf", False), ("_internal/rohrlaser/Lizenzbedingungen.txt", False)):
        assert echtheit.eigen(rel) is soll, rel
    ok("eigene Dateien: übersetzte Module rohrlaser/nextube/step_* und die beiden Programme, sonst nichts")

    # ---------------------------------------------------------------- unverändert / verändert
    prog = programm(tmp / "prog")
    assert echtheit.pruefen(prog, SCHL) is None
    ok("ohne Dateiliste (Entwicklung): nicht prüfbar (None)")
    release(prog, tmp / "rel", 5)
    for name in (update.DATEILISTE, update.SIGNATUR):
        shutil.copyfile(tmp / "rel" / name, prog / name)
    assert echtheit.pruefen(prog, SCHL) == ""
    ok("frisch installiert mit signierter Dateiliste: unverändert")

    lz = prog / "_internal/rohrlaser/lizenz.cp312-win_amd64.pyd"
    lz.write_bytes(b"ausgetauscht")
    assert echtheit.pruefen(prog, SCHL) == "lizenz geändert"
    ok("ausgetauschte Lizenzprüfung erkannt")
    lz.unlink()
    assert echtheit.pruefen(prog, SCHL) == "lizenz fehlt"
    ok("fehlendes eigenes Modul erkannt")
    lz.write_bytes(b"lizenz1")
    (prog / "_internal/PySide6/Qt6Core.dll").write_bytes(b"andere Qt")
    (prog / "Bedienungsanleitung.pdf").write_bytes(b"andere Anleitung")
    assert echtheit.pruefen(prog, SCHL) == ""
    ok("Fremdbibliotheken und Anleitung zählen nicht (schneller Start)")
    (prog / "_internal/rohrlaser/lizenz.py").write_text("x = 1", encoding="utf-8")
    assert echtheit.pruefen(prog, SCHL) == "lizenz.py fremd"
    (prog / "_internal/rohrlaser/lizenz.py").unlink()
    ok("zusätzlicher Quelltext neben den übersetzten Modulen erkannt")
    # Paket nextube (Desktop Next Generation, E-15) wird genauso geprüft, auch in Unterpaketen
    zl = prog / "_internal/nextube/gemeinsam/zahlen.cp312-win_amd64.pyd"
    zl.write_bytes(b"ausgetauscht")
    assert echtheit.pruefen(prog, SCHL) == "zahlen geändert"
    zl.write_bytes(b"zahlen1")
    (prog / "_internal/nextube/gemeinsam/neu.py").write_text("x = 1", encoding="utf-8")
    assert echtheit.pruefen(prog, SCHL) == "neu.py fremd"
    (prog / "_internal/nextube/gemeinsam/neu.py").unlink()
    assert echtheit.pruefen(prog, SCHL) == ""
    ok("nextube: ausgetauschtes Modul und zusätzlicher Quelltext im Unterpaket erkannt")
    (prog / "STEP-Import/STEP-Import.exe").write_bytes(b"x")
    (prog / "Rohrlaser-Angebotskalkulation.exe").write_bytes(b"x")
    assert echtheit.pruefen(prog, SCHL) == "Rohrlaser-Angebotskalkulation geändert, STEP-Import geändert"
    (prog / "STEP-Import/STEP-Import.exe").write_bytes(b"step1")
    (prog / "Rohrlaser-Angebotskalkulation.exe").write_bytes(b"exe1")
    ok("geänderte Programme erkannt")

    # ---------------------------------------------------------------- Dateiliste selbst
    liste = json.loads((prog / update.DATEILISTE).read_text(encoding="utf-8"))
    lz.write_bytes(b"ausgetauscht")
    liste["dateien"]["_internal/rohrlaser/lizenz.cp312-win_amd64.pyd"]["sha256"] = update.pruefsumme(lz)
    (prog / update.DATEILISTE).write_text(json.dumps(liste, indent=1), encoding="utf-8")
    assert echtheit.pruefen(prog, SCHL) == "Dateiliste Update.json verändert"
    ok("Prüfsumme in der Dateiliste angepasst: Signatur passt nicht mehr")
    (prog / update.SIGNATUR).write_text(json.dumps(update.signatur_erstellen(
        (prog / update.DATEILISTE).read_bytes(), FREMD, "T1")), encoding="ascii")
    assert echtheit.pruefen(prog, SCHL) == "Dateiliste Update.json verändert"
    ok("mit fremdem Schlüssel neu signiert: abgelehnt")
    (prog / update.SIGNATUR).unlink()
    assert echtheit.pruefen(prog, SCHL) == ""
    ok("ältere Installation ohne Signatur: Prüfung gegen die unsignierte Liste (bekannte Grenze, Anleitung)")
    (prog / update.DATEILISTE).write_text("kaputt", encoding="utf-8")
    assert echtheit.pruefen(prog, SCHL) == "Dateiliste Update.json unlesbar"
    ok("unlesbare Dateiliste erkannt")

    # ---------------------------------------------------------------- Online-Update legt Liste + Signatur ab
    alt = programm(tmp / "alt", b"0")
    update.erstellen(alt, tmp / "rel_alt", 4, adresse="")
    shutil.copyfile(tmp / "rel_alt" / update.DATEILISTE, alt / update.DATEILISTE)     # alter Stand ohne Signatur
    neu = programm(tmp / "neu", b"2")
    release(neu, tmp / "rel2", 6)
    quelle = str(tmp / "rel2" / update.DATEILISTE)
    online = update.online_liste(quelle, schluessel=SCHL)
    assert isinstance(online, update.Dateiliste) and online.roh == (tmp / "rel2" / update.DATEILISTE).read_bytes() \
        and online.signatur == (tmp / "rel2" / update.SIGNATUR).read_bytes()
    ok("online_liste behält die exakten Bytes und die Signatur")
    update.aktualisieren(alt, quelle, alle=True, online=online)
    assert (alt / update.DATEILISTE).read_bytes() == online.roh
    assert (alt / update.SIGNATUR).read_bytes() == online.signatur
    assert echtheit.pruefen(alt, SCHL) == ""
    ok("nach dem Update: Dateiliste bytegleich, Signatur daneben, Prüfung ohne Befund")
    unsigniert = update.Dateiliste(online)          # z. B. Update ohne Schlüssel: alte Signatur muss weg
    (tmp / "leer").mkdir()
    update.einspielen(alt, unsigniert, dict(neu=[], weg=[]), tmp / "leer")
    assert not (alt / update.SIGNATUR).exists(), list(alt.iterdir())
    assert echtheit.pruefen(alt, SCHL) == "", echtheit.pruefen(alt, SCHL)
    ok("Update ohne Signatur: keine veraltete Update.json.sig bleibt liegen")

    # ---------------------------------------------------------------- Reste früherer Module (Supportpaket 02.12.2026)
    # 0.9.608 über den Ordner von 0.9.600 entpackt: update_netz.cp312-win_amd64.pyd (seit #752 gelöscht) blieb
    # liegen, die Prüfung meldete „update_netz… fremd“ und das Programm lief im Lesemodus.
    rest = alt / "_internal/rohrlaser/update_netz.cp312-win_amd64.pyd"
    rest.write_bytes(b"alter Stand")
    assert update.ist_rest("_internal/rohrlaser/update_netz.cp312-win_amd64.pyd")
    assert not update.ist_rest("_internal/rohrlaser/lizenz.cp312-win_amd64.pyd")
    assert not update.ist_rest("_internal/anderes/update_netz.cp312-win_amd64.pyd")
    assert echtheit.pruefen(alt, SCHL) == "", echtheit.pruefen(alt, SCHL)
    ok("Rest eines gelöschten Moduls (update_netz) ist kein Befund, also kein Lesemodus")
    (alt / "_internal/rohrlaser/neu_unbekannt.cp312-win_amd64.pyd").write_bytes(b"x")
    assert echtheit.pruefen(alt, SCHL) == "neu_unbekannt.cp312-win_amd64.pyd fremd"
    (alt / "_internal/rohrlaser/neu_unbekannt.cp312-win_amd64.pyd").unlink()
    ok("andere unbekannte Module bleiben ein Befund")
    plan = update.planen(alt, online, update.lokale_liste(alt))
    assert "_internal/rohrlaser/update_netz.cp312-win_amd64.pyd" in plan["weg"], plan
    ok("Update räumt den Rest mit weg, auch wenn die alte Dateiliste ihn nicht kennt")
    weg, bleibt = update.reste_wegraeumen(alt)
    assert weg == ["_internal/rohrlaser/update_netz.cp312-win_amd64.pyd"] and not bleibt and not rest.exists()
    assert update.reste(alt) == []
    update.aufraeumen(alt)
    assert not (alt / update.ARBEITSORDNER).exists()
    ok("beim Start weggeräumt (nach _update/reste-…, beim nächsten Start gelöscht)")

    # Früheres Paket zugang/ neben dem heutigen Modul zugang: überdeckt es beim Import, bleibt Befund, bis weggeräumt
    (alt / "_internal/rohrlaser/zugang.cp312-win_amd64.pyd").write_bytes(b"heute")
    liste = json.loads((alt / update.DATEILISTE).read_text(encoding="utf-8"))
    liste["dateien"]["_internal/rohrlaser/zugang.cp312-win_amd64.pyd"] = dict(sha256=update.pruefsumme(
        alt / "_internal/rohrlaser/zugang.cp312-win_amd64.pyd"), groesse=5, paket="p-" + "0" * 40 + ".zip")
    (alt / update.DATEILISTE).write_text(json.dumps(liste), encoding="utf-8")
    (alt / update.SIGNATUR).unlink(missing_ok=True)
    (alt / "_internal/rohrlaser/zugang").mkdir()
    (alt / "_internal/rohrlaser/zugang/__init__.cp312-win_amd64.pyd").write_bytes(b"alt")
    (alt / "_internal/rohrlaser/nesting_3d.cp312-win_amd64.pyd").write_bytes(b"alt")
    assert update.rest_name("_internal/rohrlaser/zugang/__init__.cp312-win_amd64.pyd") == "zugang/__init__"
    assert echtheit.pruefen(alt, SCHL) == "__init__.cp312-win_amd64.pyd fremd", echtheit.pruefen(alt, SCHL)
    weg, bleibt = update.reste_wegraeumen(alt)
    assert sorted(weg) == ["_internal/rohrlaser/nesting_3d.cp312-win_amd64.pyd",
                           "_internal/rohrlaser/zugang/__init__.cp312-win_amd64.pyd"], weg
    assert echtheit.pruefen(alt, SCHL) == ""
    ok("früheres Paket zugang/ (überdeckt das heutige Modul) bleibt Befund, bis es weggeräumt ist; nesting_3d harmlos")

    # Kein heutiges Modul darf als „früheres“ gelten (sonst wäre eine fremde Datei dieses Namens unbemerkt)
    heute = {p.relative_to(WURZEL / "programm/rohrlaser").with_suffix("").as_posix()
             for p in (WURZEL / "programm/rohrlaser").rglob("*.py")}
    quelle_namen = heute | {p.stem for p in (WURZEL / "programm/step_messung").glob("*.py")}
    quelle_namen |= {p.relative_to(WURZEL / "programm/nextube").with_suffix("").as_posix()
                     for p in (WURZEL / "programm/nextube").rglob("*.py")}
    assert not (update.FRUEHERE_MODULE & quelle_namen), update.FRUEHERE_MODULE & quelle_namen
    ok("FRUEHERE_MODULE enthält kein heutiges Modul")
    import subprocess
    try:
        r = subprocess.run(["git", "-C", str(WURZEL), "log", "--no-renames", "--diff-filter=D", "--name-only",
                            "--format=", "--", "programm/rohrlaser", "programm/step_messung"],
                           capture_output=True, text=True, timeout=60)
        flach = subprocess.run(["git", "-C", str(WURZEL), "rev-parse", "--is-shallow-repository"],
                               capture_output=True, text=True, timeout=30).stdout.strip() == "true"
    except (OSError, subprocess.SubprocessError):
        r, flach = None, True
    if r is not None and r.returncode == 0 and not flach:
        geloescht = set()
        for z in r.stdout.split():
            if z.endswith(".py"):
                for basis in ("programm/rohrlaser/", "programm/step_messung/"):
                    if z.startswith(basis):
                        geloescht.add(z[len(basis):-3])
        geloescht -= quelle_namen
        assert geloescht <= update.FRUEHERE_MODULE, f"gelöschte Module fehlen in FRUEHERE_MODULE: {geloescht}"
        ok(f"alle gelöschten Module aus der Git-Historie stehen in FRUEHERE_MODULE ({len(geloescht)})")
    else:
        print("SKIP   Git-Historie flach oder nicht da: Abgleich FRUEHERE_MODULE mit gelöschten Modulen übersprungen")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("Alle Prüfungen bestanden.")
