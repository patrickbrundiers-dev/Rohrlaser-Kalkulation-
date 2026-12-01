"""Keine Verbindung nach außen, Updates nur aus .rlupdate (Patrick 01.12.2026).

Laufzeittest unter Netzwerküberwachung (DNS und TCP/UDP mitgezählt, Netzschutz aktiv wie im Programm):
- Netzschutz: öffentliche Ziele (IP, Name, UDP, urllib) abgewiesen und protokolliert; Loopback, private Netze,
  Broadcast und von der IT eingetragene Netze (Netz-intern.txt, RL_NETZ_INTERN) erlaubt; Start setzt ihn zuerst;
- Manifest: Produkt, Komponente, Update-ID, Herausgeber, Paketformat; falsche Komponente/Produkt/Mindestversion
  abgelehnt; fremde Signatur abgelehnt (keine Ausnahme, auch nicht im Entwicklermodus);
- Update-Datei: ZIP-Bombe, Symlink-Eintrag, Pfad außerhalb, doppelter Name abgelehnt; Symlink im Programmordner;
- Desktop von Anfang bis Ende: Programmstart, Update aus .rlupdate (Prüfdialog mit Signatur, Herausgeber,
  Update-ID), Austausch, Verlauf – ohne eine einzige DNS-Abfrage oder Verbindung zu einem öffentlichen Ziel;
- Verbindungen nach außen im Programm abgeschaltet: Fracht-Live-Tarife, OCI/Shop, Browser-Links, Kundenseite.

Aufruf: python tests/test_rlupdate_offline.py
"""
import json
import os
import shutil
import socket
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.pop("RL_UPDATE_QUELLE", None)
os.environ.pop("RL_NETZ_INTERN", None)

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from rohrlaser import lizenz, netzschutz, update, update_quellen, update_verteilen  # noqa: E402


def ok(text):
    print("OK    ", text)


def fehler(f, *a, art=Exception, **k):
    try:
        f(*a, **k)
    except art as e:
        return str(e)
    raise AssertionError(f"Fehler erwartet: {f.__name__}")


# ------------------------------------------------------------------ Netzwerküberwachung (vor dem Netzschutz)
DNS, VERBINDUNG = [], []
_gai, _connect, _sendto = socket.getaddrinfo, socket.socket.connect, socket.socket.sendto


def _gai_zaehlen(host, *a, **k):
    DNS.append(str(host))
    return _gai(host, *a, **k)


def _connect_zaehlen(self, adresse):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        VERBINDUNG.append(adresse)
    return _connect(self, adresse)


def _sendto_zaehlen(self, daten, *rest):
    if self.family in (socket.AF_INET, socket.AF_INET6) and rest:
        VERBINDUNG.append(rest[-1])
    return _sendto(self, daten, *rest)


socket.getaddrinfo = _gai_zaehlen
socket.socket.connect = _connect_zaehlen
socket.socket.sendto = _sendto_zaehlen


def oeffentlich():
    """Alle mitgezählten Zugriffe auf Ziele außerhalb von Loopback/privatem Netz (nach dem Netzschutz)."""
    return ([h for h in DNS if h not in ("localhost", "127.0.0.1", "::1", "", "None") and not netzschutz.intern(h)],
            [a for a in VERBINDUNG if not netzschutz.intern(a[0])])


tmp = Path(tempfile.mkdtemp(prefix="rlupdate_offline_"))
try:
    # ============================================================== 1. Netzschutz
    netzschutz.aktivieren(extra=[])
    assert netzschutz.aktiv()
    for ip in ("127.0.0.1", "::1", "10.1.2.3", "172.16.0.9", "192.168.178.20", "169.254.1.1", "fe80::1", "fd00::5",
               "100.64.0.7", "224.0.0.251", "255.255.255.255", "::ffff:192.168.1.2"):
        assert netzschutz.intern(ip), ip
    for ip in ("8.8.8.8", "140.82.121.4", "185.199.108.133", "2606:4700::1111", "::ffff:8.8.8.8", "kein-ip"):
        assert not netzschutz.intern(ip), ip
    # Verbindung zu öffentlicher IP: abgewiesen, bevor ein Paket rausgeht (connect wird gar nicht erst gerufen)
    vorher = len(VERBINDUNG)
    for ziel in (("8.8.8.8", 53), ("140.82.121.4", 443)):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            assert "gesperrt" in fehler(s.connect, ziel, art=netzschutz.NachAussenGesperrt)
            assert "gesperrt" in fehler(s.connect_ex, ziel, art=PermissionError)
        finally:
            s.close()
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        fehler(u.sendto, b"x", ("1.1.1.1", 53), art=netzschutz.NachAussenGesperrt)
    finally:
        u.close()
    assert len(VERBINDUNG) == vorher, "abgewiesene Verbindungen haben den echten connect nie erreicht"
    # Rechnername: aufgelöst, öffentliche Adresse abgewiesen, interne erlaubt (Auflösung hier nachgebildet)
    netzschutz._orig["getaddrinfo"] = lambda host, port=None, *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ({"updates.example": "93.184.216.34"}.get(host, "10.0.0.5"),
                                                     port or 0))]
    try:
        fehler(netzschutz.pruefen, ("updates.example", 443), art=netzschutz.NachAussenGesperrt)
        netzschutz.pruefen(("server.firma.local", 5432))
    finally:
        netzschutz._orig["getaddrinfo"] = _gai_zaehlen
    # urllib (wie eine Bibliothek, die doch ins Netz will): abgewiesen
    e = fehler(urllib.request.urlopen, "http://93.184.216.34/", art=urllib.error.URLError)
    assert "gesperrt" in e, e
    assert len(netzschutz.versuche()) >= 6 and netzschutz.versuche()[0]["ip"] == "93.184.216.34"
    # Loopback geht weiter (z. B. PostgreSQL, lokale KI)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    c = socket.create_connection(srv.getsockname(), timeout=5)
    c.close()
    srv.close()
    # zusätzliche interne Netze der IT (Firmennetz mit öffentlichen Adressen)
    assert [str(n) for n in netzschutz.netze_lesen("193.24.0.0/16, quatsch; 2a01:4f8::/32 # Kommentar")] == \
        ["193.24.0.0/16", "2a01:4f8::/32"]
    (tmp / "prog").mkdir()
    (tmp / "prog" / netzschutz.DATEI).write_text("# Firmennetz\n193.24.0.0/16\n", encoding="utf-8")
    os.environ[netzschutz.UMGEBUNG] = "81.10.0.0/24"
    assert [str(n) for n in netzschutz.extra_netze(tmp / "prog")] == ["81.10.0.0/24", "193.24.0.0/16"]
    del os.environ[netzschutz.UMGEBUNG]
    netzschutz.aktivieren(programmordner=tmp / "prog")
    assert netzschutz.intern("193.24.7.1") and not netzschutz.intern("193.25.0.1")
    netzschutz.aktivieren(extra=[])
    assert not netzschutz.intern("193.24.7.1")
    # Start: der Netzschutz kommt vor allem anderen (Kalkulation, Server, Rechner-Dienst) bzw. in main (Auslastung)
    start = (HIER.parent / "programm" / "start.py").read_text(encoding="utf-8")
    assert start.index("netzschutz.aktivieren()") < start.index("rohrlaser.parallel") < start.index("server_betrieb")
    ausl = (HIER.parent / "programm" / "rl_auslastung" / "__main__.py").read_text(encoding="utf-8")
    assert "netzschutz.aktivieren()" in ausl.split("def main(", 1)[1].split("\n\n\n", 1)[0]
    ok("Netzschutz: öffentliche Ziele (IP, Name, UDP, urllib) abgewiesen und protokolliert; Loopback, privat, "
       "Netz-intern.txt/RL_NETZ_INTERN erlaubt; Start setzt ihn zuerst")
    DNS.clear()
    VERBINDUNG.clear()

    # ============================================================== 2. Manifest und Signatur
    PRIVAT = Ed25519PrivateKey.generate()
    update.update_schluessel = lambda: {"U1": lizenz.oeffentlich_text(PRIVAT)}

    def programm(ordner, kennung):
        ordner = Path(ordner)
        for rel, inhalt in {"Rohrlaser-Angebotskalkulation.exe": b"MZ" + kennung + bytes(20_000),
                            "_internal/klein.pyd": b"pyd" + kennung}.items():
            (ordner / rel).parent.mkdir(parents=True, exist_ok=True)
            (ordner / rel).write_bytes(inhalt)
        return ordner

    def build(ordner, ziel, stand, schluessel=None, **k):
        liste = update.erstellen(ordner, ziel, stand, aenderung=f"Neu in {stand}", **k)
        sig = update.signatur_erstellen((Path(ziel) / update.DATEILISTE).read_bytes(), schluessel or PRIVAT, "U1")
        (Path(ziel) / update.SIGNATUR).write_text(json.dumps(sig), encoding="ascii")
        return liste

    l2 = build(programm(tmp / "q2", b"-2"), tmp / "b2", 2)
    assert l2["produkt"] == "rohrlaser" and l2["komponente"] == "kalkulation" and l2["paketformat"] == 2
    assert l2["herausgeber"] == update.HERAUSGEBER and len(l2["update_id"]) == 36 and l2["erstellt"]
    assert l2["format"] == 1, "alte Programme lesen die Datei weiter"
    m = update.manifest_text(update.online_liste(str(tmp / "b2" / update.DATEILISTE)))
    assert m["signatur"].startswith("gültig") and m["update_id"] == l2["update_id"] and m["komponente"] == "kalkulation"
    datei2 = update_verteilen.datei_erstellen(tmp / "b2", tmp / "Rohrlaser-Update.rlupdate")
    # falsche Komponente / anderes Produkt / Mindestversion: schon beim Lesen abgelehnt
    for ziel, k, text in (("b_ausl", dict(komponente="auslastung"), "nicht für"),
                          ("b_mind", dict(mindestversion="99.0.0"), "mindestens Version")):
        build(programm(tmp / ziel / "q", b"-x"), tmp / ziel, 3, **k)
        assert text in fehler(update.online_liste, str(tmp / ziel / update.DATEILISTE), art=update.UpdateFehler)
    assert "anderen Produkt" in fehler(update.ziel_pruefen, dict(l2, produkt="fremd"), art=update.UpdateFehler)
    update.ziel_pruefen(dict(l2, komponente="auslastung"), komponente="auslastung")
    alt = {k: v for k, v in l2.items() if k not in ("produkt", "komponente")}
    update.ziel_pruefen(alt)                    # alte Liste: gilt über den Signatur-Kontext
    # fremde Signatur und veränderte Liste: abgelehnt; Entwicklermodus ändert daran nichts
    build(programm(tmp / "fremd" / "q", b"-f"), tmp / "fremd", 4, schluessel=Ed25519PrivateKey.generate())
    os.environ["RL_ENTWICKLER"] = "1"
    try:
        assert "signiert" in fehler(update.online_liste, str(tmp / "fremd" / update.DATEILISTE), art=update.UpdateFehler)
    finally:
        del os.environ["RL_ENTWICKLER"]
    shutil.copytree(tmp / "b2", tmp / "b2x")
    liste_x = json.loads((tmp / "b2x" / update.DATEILISTE).read_text(encoding="utf-8"))
    liste_x["stand"] = 99
    (tmp / "b2x" / update.DATEILISTE).write_text(json.dumps(liste_x), encoding="utf-8")
    assert "signiert" in fehler(update.online_liste, str(tmp / "b2x" / update.DATEILISTE), art=update.UpdateFehler)
    for name in ("signatur_ignorieren", "ohne_signatur", "SIGNATUR_PFLICHT"):
        assert not hasattr(update, name), name
    ok("Manifest: Produkt, Komponente, Update-ID, Herausgeber, Paketformat; falsche Komponente, Produkt, "
       "Mindestversion, fremde/veränderte Signatur abgelehnt (auch im Entwicklermodus)")

    # ============================================================== 3. Update-Datei: Aufbau
    def zip_bauen(name, eintraege, link=None):
        p = tmp / name
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in eintraege:
                z.writestr(n, d)
            if link:
                zi = zipfile.ZipInfo(link)
                zi.external_attr = 0o120777 << 16
                z.writestr(zi, "/etc/passwd")
        return p
    paket = "p-" + "a" * 40 + ".zip"
    bombe = zip_bauen("bombe.rlupdate", [(update.DATEILISTE, b"{}"), (paket, bytes(5000))])
    alt_max = update_verteilen.DATEI_MAX
    update_verteilen.DATEI_MAX = 2000
    try:
        assert bombe.stat().st_size < 2000
        assert "ZIP-Bombe" in fehler(update_verteilen.datei_pruefen, bombe)
    finally:
        update_verteilen.DATEI_MAX = alt_max
    assert "unerwarteter Inhalt" in fehler(update_verteilen.datei_pruefen,
                                           zip_bauen("link.rlupdate", [(update.DATEILISTE, b"{}")], link=paket))
    for boese in ("../Update.json", "_internal/x.dll", "C:/x.zip", "p-" + "a" * 40 + ".exe"):
        assert "unerwarteter Inhalt" in fehler(update_verteilen.datei_pruefen,
                                               zip_bauen("pfad.rlupdate", [(update.DATEILISTE, b"{}"), (boese, b"x")]))
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        doppelt = zip_bauen("doppelt.rlupdate", [(update.DATEILISTE, b"{}"), (paket, b"1"), (paket, b"2")])
    assert "unerwarteter Inhalt" in fehler(update_verteilen.datei_pruefen, doppelt)
    assert "keine Dateiliste" in fehler(update_verteilen.datei_pruefen, zip_bauen("leer.rlupdate", [(paket, b"1")]))
    # Symlink im Programmordner: ein Update schreibt nie durch eine Verknüpfung
    inst = programm(tmp / "inst", b"-1")
    build(programm(tmp / "q1", b"-1"), tmp / "b1", 1)
    for n in (update.DATEILISTE, update.SIGNATUR):
        shutil.copyfile(tmp / "b1" / n, inst / n)
    draussen = tmp / "draussen"
    draussen.mkdir()
    shutil.move(str(inst / "_internal"), str(draussen / "_internal"))
    os.symlink(draussen / "_internal", inst / "_internal")
    online2 = update.online_liste(str(tmp / "b2" / update.DATEILISTE))
    assert "Verknüpfung" in fehler(update.planen, inst, online2, update.lokale_liste(inst), art=update.UpdateFehler)
    os.unlink(inst / "_internal")
    shutil.move(str(draussen / "_internal"), str(inst / "_internal"))
    ok("Update-Datei: ZIP-Bombe, Symlink-Eintrag, Pfade außerhalb, doppelte Namen abgelehnt; keine Schreibzugriffe "
       "durch Verknüpfungen im Programmordner")

    # ============================================================== 4. Desktop von Anfang bis Ende, unter Überwachung
    from PySide6.QtWidgets import QApplication, QMessageBox

    from rohrlaser import update_fenster
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.fenster import Hauptfenster

    app = QApplication.instance() or QApplication([])
    meldungen = []
    QMessageBox.information = staticmethod(lambda *a, **k: meldungen.append(a[2]))
    QMessageBox.warning = staticmethod(lambda *a, **k: meldungen.append("WARNUNG " + a[2]))
    db = Datenbank(tmp / "daten" / "rohrlaser.db")
    db.einstellung_setzen("update_beim_start", "ja")          # alte Einstellung: wird einmalig abgeschaltet
    db.einstellung_setzen("update_proxy", "proxy.firma:8080")
    (inst / update.ARBEITSORDNER / "pakete").mkdir(parents=True)
    (inst / update.ARBEITSORDNER / "pakete" / paket).write_bytes(b"halb geladen")   # alter Internet-Download
    f = Hauptfenster(db, inst, stumm=True)
    u = f.updater
    assert db.einstellung("update_beim_start") == "nein" and db.einstellung("update_proxy") == ""
    assert not (inst / update.ARBEITSORDNER / "pakete").exists(), "angefangener Download verworfen"
    assert u.quellen() == [] or [q.art for q in u.quellen()] == ["ordner"]
    u.beim_start()
    for _ in range(50):
        app.processEvents()
    gezeigt = []

    class FrageNachbau:
        def __init__(self, eltern, online, lokal, quelle_text="", freigabe=None):
            echt = update_fenster.Frage(eltern, online, lokal, quelle_text, freigabe)
            gezeigt.append(echt.text())
            self.jetzt = object()

        def exec(self):
            return 0

        def clickedButton(self):     # noqa: N802 – wie Qt
            return self.jetzt
    update_fenster.frage = FrageNachbau
    assert u.datei_einspielen(str(datei2)) and u.ausstehend
    text = gezeigt[-1]
    for teil in ("gültig", update.HERAUSGEBER, l2["update_id"], "Kalkulation", "Stand 2"):
        assert teil.lower() in text.lower(), (teil, text)
    assert update.lokale_liste(inst)["stand"] == 1, "erst nach dem Beenden ausgetauscht"
    assert update_fenster.nach_beenden(inst, u.ausstehend, starten=lambda *a: None) == "ok"
    assert update.lokale_liste(inst)["stand"] == 2
    v = update_quellen.verlauf_lesen(u.verlauf_pfad())
    assert v[0]["art"] == "eingespielt" and v[0]["update_id"] == l2["update_id"] and v[0]["signatur"], v[0]
    u.ausstehend = None
    # Diagnose: Netzschutz aktiv, keine Netzprüfung
    from rohrlaser import update_diagnose
    befunde = update_diagnose.pruefen(inst, db)
    ns = [b for b in befunde if b["name"] == "Netzschutz"]
    assert ns and "aktiv" in ns[0]["text"], befunde
    f.close()
    db.schliessen()
    dns, tcp = oeffentlich()
    assert dns == [] and tcp == [], (dns, tcp)
    ok(f"Desktop: Start, Migration, Update aus .rlupdate mit Prüfdialog (Signatur, Herausgeber, Update-ID), "
       f"Austausch, Verlauf; {len(VERBINDUNG)} Verbindungen, alle lokal, 0 DNS-Abfragen nach außen")

    # ============================================================== 5. weitere Wege nach außen abgeschaltet
    from rohrlaser import fracht_api, onlinepreise, onlinepreise_adapter
    einst = dict(fracht_api_aktiv="ja", fracht_api_anbieter="UPS")
    assert fracht_api.eingerichtet(einst) == [] and fracht_api.abfragen(einst, {})["fehler"] == [fracht_api.GESPERRT]
    assert "Internet" in fracht_api.GESPERRT
    fehler(onlinepreise_adapter.oci_hintergrund, "https://shop.example/oci", "u", "p", "Rohr", art=ValueError)
    assert onlinepreise_adapter.testen(dict(weg="OCI-Punchout", oci_adresse="https://shop.example"))[0] is False
    for weg in ("OCI-Punchout", "Shop-Suche"):
        assert not onlinepreise.faellig(None, dict(weg=weg, aktiv="ja", oci_hintergrund="ja", aktualisierung="täglich"),
                                        "start"), weg
    for datei_ in ("onlinepreise_dialog.py", "kunden_seite.py", "update_center.py", "server_dialog.py",
                   "fracht_api.py", "onlinepreise_adapter.py", "update.py", "update_quellen.py", "update_diagnose.py",
                   "server_fernupdate.py"):
        q = (HIER.parent / "programm" / "rohrlaser" / datei_).read_text(encoding="utf-8")
        assert "import webbrowser" not in q and "urlopen" not in q and "setOpenExternalLinks(True)" not in q, datei_
    dns, tcp = oeffentlich()
    assert dns == [] and tcp == [], (dns, tcp)
    ok("abgeschaltet: Fracht-Live-Tarife, OCI-Hintergrund und Shop-Abruf, Browser und externe Links")

    # Patrick 01.12.2026: nichts im ausgelieferten Programm (Quelltext, Texte, Anleitung, IT-Handbuch, Setup) lässt
    # auf die Ablage des Quellcodes schließen; der Build prüft dasselbe am fertigen Programmordner (release_pruefen)
    wurzel = Path(__file__).resolve().parent.parent
    verboten = ("github", "patrickbrundiers", "rohrlaser-updates", "rohrlaser-kalkulation-/")
    dateien = [p for ordner in ("programm/rohrlaser", "programm/rl_auslastung", "programm/step_messung",
                                "programm/installer") for p in (wurzel / ordner).rglob("*") if p.is_file()]
    dateien += [wurzel / "programm" / n for n in ("start.py", "start_auslastung.py", "rohrlaser.spec", "auslastung.spec")]
    dateien += [wurzel / "anleitung" / n for n in ("erzeuge_anleitung.py", "erzeuge_it_handbuch.py", "bilder.py")]
    funde = []
    for datei in dateien:
        if datei.suffix.lower() in (".png", ".ico", ".jpg", ".pyc"):
            continue
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            z = zeile.lower().replace('".github" / "workflows"', "")    # Build liest paket.yml (kein Text)
            if any(v in z for v in verboten):
                funde.append(f"{datei.relative_to(wurzel)}:{nr}: {zeile.strip()[:100]}")
    assert not funde, "Hinweis auf die Quellcode-Ablage:\n" + "\n".join(funde)
    ok(f"kein Hinweis auf GitHub/Quellcode-Ablage in {len(dateien)} ausgelieferten Quell- und Textdateien")
finally:
    netzschutz.deaktivieren()
    socket.getaddrinfo, socket.socket.connect, socket.socket.sendto = _gai, _connect, _sendto
    shutil.rmtree(tmp, ignore_errors=True)
print("OK: keine Verbindung nach außen, Updates nur aus .rlupdate (Netzschutz, Manifest, Datei, Desktop-Laufzeit)")
