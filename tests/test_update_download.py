"""Update-Datei lesen statt Download (Patrick 01.12.2026: „Programm darf nicht mit dem Internet kommunizieren“).

Früher prüfte dieser Test den Online-Download im Firmennetz (Wiederholen, HTTP Range, Sperrseite, 403). Den Download
gibt es nicht mehr; geprüft wird jetzt, dass derselbe Ladeweg nur noch Dateien liest und dabei genauso robust ist:
- jede Internetadresse (https, http, ftp, file) wird abgelehnt, ohne dass eine Verbindung oder DNS-Abfrage entsteht;
- Größengrenzen, abgebrochenes Kopieren (keine halbe Datei bleibt liegen), fehlendes Paket klar gemeldet;
- laden(): Geladenes bleibt für den nächsten Versuch, Entpacktes wird weiterverwendet, verändertes Paket erkannt;
- fehlende Schreibrechte im Programmordner verständlich gemeldet.

Aufruf: python tests/test_update_download.py
"""
import hashlib
import io
import shutil
import socket
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import update  # noqa: E402


def ok(text):
    print("OK    ", text)


NETZ = []


def _kein_netz(*a, **k):
    NETZ.append(a)
    raise AssertionError(f"Netzaufruf im Updatepfad: {a!r}")


_orig = dict(gai=socket.getaddrinfo, cc=socket.create_connection, connect=socket.socket.connect)
socket.getaddrinfo = _kein_netz
socket.create_connection = _kein_netz
socket.socket.connect = lambda self, *a: _kein_netz(*a)

tmp = Path(tempfile.mkdtemp(prefix="update_datei_"))
try:
    # 1) Adressen: abgelehnt, bevor irgendetwas geöffnet wird
    for url in ("https://github.com/patrickbrundiers-dev/Rohrlaser-Updates/releases/download/update-dateien/x.zip",
                "http://updates.example.invalid/Update.json", "ftp://h/x.zip", "file:///tmp/x.zip",
                "HTTPS://GITHUB.COM/x"):
        for aufruf in (lambda q: update.holen(q), lambda q: update.holen(q, tmp / "ziel.zip"),
                       lambda q: update.online_liste(q, schluessel={})):
            try:
                aufruf(url)
                raise AssertionError("UpdateFehler erwartet")
            except update.UpdateFehler as e:
                assert "Internetadressen werden nicht unterstützt" in str(e), e
    assert not (tmp / "ziel.zip").exists() and not (tmp / "ziel.zip.teil").exists() and NETZ == []
    ok("Internetadressen abgelehnt (https, http, ftp, file), keine Verbindung, keine DNS-Abfrage")

    # 2) Datei lesen: Grenze, Fortschritt, abgebrochenes Kopieren hinterlässt keine halbe Datei
    daten = bytes(range(256)) * 4000
    quelle = tmp / "quelle.zip"
    quelle.write_bytes(daten)
    ziel = tmp / "laden" / "x.zip"
    ziel.parent.mkdir()
    gemeldet = []
    assert update.holen(str(quelle), ziel, gemeldet.append, grenze=len(daten)) == ziel
    assert ziel.read_bytes() == daten and sum(gemeldet) == len(daten)
    assert not ziel.with_name(ziel.name + ".teil").exists()
    ziel.unlink()
    try:
        update.holen(str(quelle), ziel, grenze=len(daten) - 1)
        raise AssertionError("UpdateFehler erwartet")
    except update.UpdateFehler as e:
        assert "größer als erwartet" in str(e), e
    assert not ziel.exists() and not ziel.with_name(ziel.name + ".teil").exists()

    def abbruch(n, _zaehler=[0]):
        _zaehler[0] += n
        if _zaehler[0] > len(daten) // 3:
            raise update.Abbruch()
    try:
        update.holen(str(quelle), ziel, abbruch, grenze=len(daten))
        raise AssertionError("Abbruch erwartet")
    except update.Abbruch:
        pass
    assert not ziel.exists(), "abgebrochen: keine halbe Datei unter dem endgültigen Namen"
    try:
        update.holen(str(tmp / "fehlt.zip"))
        raise AssertionError("UpdateFehler erwartet")
    except update.UpdateFehler as e:
        assert "lässt sich nicht lesen" in str(e), e
    ok("Datei lesen: Grenze, Fortschritt, Abbruch ohne halbe Datei, fehlende Datei gemeldet")

    # 3) laden(): Pakete aus dem Ordner der Dateiliste; Geladenes bleibt, Entpacktes wird weiterverwendet
    inhalt = b"programmdatei" * 50000
    sha = hashlib.sha256(inhalt).hexdigest()
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_STORED) as z:
        z.writestr(sha, inhalt)
    paket_daten = puffer.getvalue()
    paket = "d-" + "a" * 40 + ".zip"
    online = dict(format=1, stand=5, dateien={"a.dll": dict(sha256=sha, groesse=len(inhalt), paket=paket)},
                  pakete={paket: dict(groesse=len(paket_daten), sha256=hashlib.sha256(paket_daten).hexdigest())})
    ort = tmp / "Update"
    ort.mkdir()
    liste = str(ort / update.DATEILISTE)
    prog = tmp / "prog"
    prog.mkdir()
    plan = update.planen(prog, online)
    try:
        update.laden(prog, liste, online, plan)
        raise AssertionError("UpdateFehler erwartet")
    except update.UpdateFehler as e:
        assert "fehlt in der Update-Datei" in str(e) and paket in str(e), e
    (ort / paket).write_bytes(paket_daten)
    gemeldet = []
    neu = update.laden(prog, liste, online, plan, gemeldet.append)
    assert (neu / sha).read_bytes() == inhalt and sum(gemeldet) == len(paket_daten)
    (ort / paket).unlink()                      # schon entpackt und geprüft: Paket wird nicht mehr gebraucht
    assert update.laden(prog, liste, online, plan) == neu
    update.verwerfen(prog)
    assert not (prog / update.ARBEITSORDNER / "neu").exists()
    # verändertes Paket (z. B. unvollständig kopiert): klare Meldung, nichts eingespielt
    (ort / paket).write_bytes(paket_daten[:-10] + b"x" * 10)
    try:
        update.laden(prog, liste, online, plan)
        raise AssertionError("UpdateFehler erwartet")
    except update.UpdateFehler as e:
        assert "Prüfsumme des Pakets" in str(e) and "beschädigt" in str(e), e
    assert not (prog / update.ARBEITSORDNER / "neu" / sha).exists()
    try:
        update.laden(prog, "https://example.invalid/Update.json", online, plan)
        raise AssertionError("UpdateFehler erwartet")
    except update.UpdateFehler as e:
        assert "Internetadressen" in str(e), e
    ok("laden(): Pakete nur neben der Dateiliste, fehlendes Paket gemeldet, Entpacktes weiterverwendet, "
       "verändertes Paket erkannt, Adresse abgelehnt")

    # 4) Kein Schreibrecht im Programmordner (z. B. portable Version in geschütztem Ordner)
    (ort / paket).write_bytes(paket_daten)
    gesperrt = tmp / "gesperrt"
    gesperrt.mkdir()
    (gesperrt / update.ARBEITSORDNER).write_text("kein Ordner")     # mkdir scheitert wie ohne Schreibrecht
    try:
        update.laden(gesperrt, liste, online, update.planen(gesperrt, online))
        raise AssertionError("UpdateFehler erwartet")
    except update.UpdateFehler as e:
        assert "Schreibrechte" in str(e) and "portable" in str(e), e
    ok("Fehlendes Schreibrecht im Programmordner verständlich gemeldet")

    for name in ("Netzfehler", "systemproxy", "ADRESSE", "ERLAUBTE_ADRESSEN", "WIEDERHOLEN_S"):
        assert not hasattr(update, name), name
    assert NETZ == [], NETZ
    ok("kein Netzwerkcode mehr im Updatepfad, kein einziger Netzaufruf in diesem Test")
finally:
    socket.getaddrinfo, socket.create_connection = _orig["gai"], _orig["cc"]
    socket.socket.connect = _orig["connect"]
    shutil.rmtree(tmp, ignore_errors=True)
print("OK: Update-Datei lesen statt Download (Adressen abgelehnt, Grenzen, Abbruch, Fortsetzen, Schreibrecht)")
