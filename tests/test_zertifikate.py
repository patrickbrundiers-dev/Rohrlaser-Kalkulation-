"""Zertifikatsverwaltung des Servers (Auftrag „Automatische Zertifikatserstellung“, Patrick 01.12.2026).

Nur eigens erzeugte Testzertifikate, nie echte Schlüssel. Ohne Datenbank:
- Erzeugen: Ordner Zertifikate\\ (ca, server, private), Schlüssel nur für den Besitzer, Manifest ohne Geheimnisse,
  kein zweites Erzeugen über vorhandene Zertifikate (keine stille neue Serveridentität);
- Prüfen: gültig, bald ablaufend (Warnung), abgelaufen, noch nicht gültig, Schlüssel passt nicht, fremde CA (Kette),
  beschädigte Datei, fehlende CA, fehlender Schlüssel, zu offene Rechte, fehlender Name;
- Umzug von 0.9.603 (Dateien direkt im Server-Ordner): kopiert, geprüft, alte entfernt, idempotent; ein unstimmiger
  alter Stand bleibt unverändert;
- Adressen ergänzen (gleicher Schlüssel, gleiche CA), Erneuern (neuer Schlüssel, gleiche CA), Firmen-PKI einspielen
  (mit Zwischenzertifikat; falscher Schlüssel, falsche Kette, andere CA ohne --ersetzen abgelehnt);
- Server-Code und Vergleich; Sicherung der Schlüssel nur verschlüsselt (falsches/zu kurzes Kennwort);
- Fehlertexte je Ursache (abgelaufen, Name, Kette, Datei).
Mit echtem zentralem Server (als root oder ohne PostgreSQL übersprungen):
- verify-full: Adresse nicht im Zertifikat → klare Meldung, nach „zertifikate --adresse“ verbunden (gleiche CA);
- abgelaufenes Serverzertifikat → Meldung „abgelaufen“, „zertifikate --erneuern“ behebt es ohne neue Zugangsdatei;
- fremde CA am Arbeitsplatz → abgewiesen; kein Rückfall auf unverschlüsselt (sslmode bleibt verify-full);
- Umzug alter Dateien beim Start, Identität (Fingerabdruck) bleibt über Neustart, Erneuern und Umzug gleich;
- Lebenszeichen/Verwaltung zeigt Ablauf und Server-Code, Befehl „zertifikate“ zeigt nie einen Schlüssel.

Aufruf: python tests/test_zertifikate.py
"""
import datetime
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID  # noqa: E402

from rohrlaser import zertifikate as Z  # noqa: E402


def ok(text):
    print("OK     " + text)


def fehler_von(f, *a, **k):
    try:
        f(*a, **k)
    except Z.ZertifikatsFehler as e:
        return str(e)
    raise AssertionError(f"kein Fehler: {f.__name__}")


tmp = Path(tempfile.mkdtemp(prefix="zert_"))
JETZT = datetime.datetime.now(datetime.timezone.utc)


def zert(betreff, aussteller_name, aussteller_key, key=None, von=None, bis=None, ca=False, namen=(), pfad_laenge=0):
    """Testzertifikat beliebiger Gültigkeit (für abgelaufen/noch nicht gültig/Firmen-PKI)."""
    key = key or ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, betreff)])
    b = (x509.CertificateBuilder().subject_name(name).issuer_name(aussteller_name or name)
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(von or JETZT - datetime.timedelta(days=1))
         .not_valid_after(bis or JETZT + datetime.timedelta(days=700))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=pfad_laenge if ca else None), critical=True))
    if namen:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in namen]), critical=False)
    if not ca:
        b = b.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
    return b.sign(aussteller_key or key, hashes.SHA256()), key


def pem(c):
    return Z._pem_cert(c)


try:
    # ------------------------------------------------------------------ Erzeugen
    a = tmp / "A"
    info = Z.erzeugen(a, ["rohrlaser-srv", "192.168.10.5"])
    p = Z.pfade(a)
    for k in ("ca", "ca_key", "server", "server_key", "manifest"):
        assert p[k].is_file(), k
    assert info["ca"] == p["ca"] and "rohrlaser-srv" in info["namen"] and "127.0.0.1" in info["namen"]
    if os.name != "nt":
        for k in ("ca_key", "server_key"):
            assert (p[k].stat().st_mode & 0o077) == 0, k
            assert (p[k].parent.stat().st_mode & 0o077) == 0, k + " Ordner"
    m = p["manifest"].read_text(encoding="utf-8")
    assert "PRIVATE" not in m and "BEGIN" not in m and info["fingerabdruck"] in m
    assert not list(a.rglob("*.neu")), "keine halbfertigen Dateien"
    b = Z.pruefen(a, ["rohrlaser-srv", "192.168.10.5", "localhost"])
    assert not b["fehler"] and not b["warnungen"] and b["schluessel_passt"] and b["kette_ok"], b
    assert b["art"] == "eigene CA" and b["server"]["tage"] > 4 * 365 and b["ca"]["tage"] > 9 * 365
    assert "Erneuern" in fehler_von(Z.erzeugen, a), "vorhandene CA wird nie ersetzt"
    fp_a = b["ca"]["fingerabdruck"]
    ok("Erzeugen: Ordner Zertifikate (ca/server/private), Schlüssel nur Besitzer, Manifest ohne Geheimnis, kein "
       "zweites Erzeugen")

    # ------------------------------------------------------------------ Server-Code
    code = Z.server_code(fp_a)
    assert len(code) == 15 and code.count("-") == 3 and code.replace("-", "") == fp_a.replace(" ", "")[:12]
    for e in (code, code.lower(), code.replace("-", " "), " " + code.replace("-", "") + " "):
        assert Z.code_passt(e, fp_a), e
    for e in ("", code[:-1], "000-000-000-000", fp_a):
        assert not Z.code_passt(e, fp_a), e
    ok("Server-Code: 12 Zeichen des Fingerabdrucks, Schreibweise egal, falsche/zu kurze Codes abgelehnt")

    # ------------------------------------------------------------------ Prüffälle
    ca = Z.zertifikate_laden(p["ca"].read_bytes())[0]
    ca_key = Z.schluessel_laden(p["ca_key"].read_bytes())
    server_pem = p["server"].read_bytes()

    def mit_server(c, name):
        p["server"].write_bytes(pem(c))
        try:
            return Z.pruefen(a)
        finally:
            p["server"].write_bytes(server_pem)

    srv_key = Z.schluessel_laden(p["server_key"].read_bytes())
    alt, _ = zert("srv", ca.subject, ca_key, key=srv_key, von=JETZT - datetime.timedelta(days=800),
                  bis=JETZT - datetime.timedelta(days=2))
    b = mit_server(alt, "abgelaufen")
    assert any("Serverzertifikat ist abgelaufen" in t for t in b["fehler"]), b
    bald, _ = zert("srv", ca.subject, ca_key, key=srv_key, bis=JETZT + datetime.timedelta(days=30))
    b = mit_server(bald, "bald")
    assert not b["fehler"] and any("läuft in" in t and "zertifikate --erneuern" in t for t in b["warnungen"]), b
    spaeter, _ = zert("srv", ca.subject, ca_key, key=srv_key, von=JETZT + datetime.timedelta(days=3))
    assert any("gilt erst ab" in t for t in mit_server(spaeter, "später")["fehler"])
    anderer, _ = zert("srv", ca.subject, ca_key)                    # anderer Schlüssel
    assert any("passt nicht zu server.crt" in t for t in mit_server(anderer, "schlüssel")["fehler"])
    fremd_ca, fremd_key = zert("Fremde CA", None, None, ca=True)
    fremd, _ = zert("srv", fremd_ca.subject, fremd_key, key=srv_key)
    assert any("Kette ungültig" in t for t in mit_server(fremd, "kette")["fehler"])
    p["server"].write_bytes(b"kaputt")
    assert any("server.crt ist nicht lesbar" in t for t in Z.pruefen(a)["fehler"])
    p["server"].write_bytes(server_pem)
    sicher = p["ca"].read_bytes()
    p["ca"].unlink()
    assert any("ca.crt) fehlt" in t for t in Z.pruefen(a)["fehler"])
    p["ca"].write_bytes(sicher)
    schl = p["server_key"].read_bytes()
    p["server_key"].unlink()
    assert any("server.key) fehlt" in t for t in Z.pruefen(a)["fehler"])
    Z._schreiben(p["server_key"], schl, geheim=True)
    if os.name != "nt":
        os.chmod(p["server_key"], 0o644)
        assert any("für andere Benutzer lesbar" in t for t in Z.pruefen(a)["fehler"])
        os.chmod(p["server_key"], 0o600)
    b = Z.pruefen(a, ["neu-srv"])
    assert b["fehlende_namen"] == ["neu-srv"] and any("neu-srv" in t for t in b["warnungen"])
    assert not Z.pruefen(a)["fehler"], "alles wieder heil"
    ok("Prüfen: abgelaufen, bald ablaufend (Warnung 90 Tage), noch nicht gültig, Schlüssel passt nicht, fremde CA, "
       "beschädigt, CA fehlt, Schlüssel fehlt, Rechte zu offen, Name fehlt")

    # ------------------------------------------------------------------ Adressen ergänzen, Erneuern
    vor_key = p["server_key"].read_bytes()
    neu = Z.adressen_ergaenzen(a, ["neu-srv", "10.0.0.7", "rohrlaser-srv"])
    assert neu == ["neu-srv", "10.0.0.7"], neu
    b = Z.pruefen(a, ["neu-srv", "10.0.0.7", "rohrlaser-srv", "192.168.10.5"])
    assert not b["fehler"] and not b["fehlende_namen"] and b["ca"]["fingerabdruck"] == fp_a, b
    assert p["server_key"].read_bytes() == vor_key, "gleicher Schlüssel"
    assert Z.adressen_ergaenzen(a, ["NEU-SRV", "10.0.0.7"]) == [], "schon da: nichts geschrieben"
    b = Z.erneuern(a)
    assert p["server_key"].read_bytes() != vor_key and not b["fehler"] and b["ca"]["fingerabdruck"] == fp_a
    assert Z.name_passt("neu-srv", b["server"]["namen"]), "Namen bleiben beim Erneuern"
    assert Z.name_passt("x.firma.local", ["*.firma.local"]) and not Z.name_passt("a.b.firma.local", ["*.firma.local"])
    ok("Adressen ergänzen mit gleichem Schlüssel und gleicher CA; Erneuern mit neuem Schlüssel, Namen bleiben")

    # ------------------------------------------------------------------ Umzug von 0.9.603
    u = tmp / "Alt"
    Z.erzeugen(tmp / "AltQuelle", ["alt-srv"])
    q = Z.pfade(tmp / "AltQuelle")
    u.mkdir()
    for n, k in (("ca.crt", "ca"), ("ca.key", "ca_key"), ("server.crt", "server"), ("server.key", "server_key")):
        shutil.copyfile(q[k], u / n)
        if n.endswith(".key"):
            os.chmod(u / n, 0o600)          # wie die alte Fassung sie anlegte
    assert Z.pruefen(u)["alter_ort"] and not Z.pruefen(u)["fehler"]
    assert Z.ca_pem(u) == q["ca"].read_text(encoding="ascii"), "alter Ort lesbar, solange nicht umgezogen"
    assert sorted(Z.umziehen(u)) == ["ca.crt", "ca.key", "server.crt", "server.key"]
    assert not any((u / n).exists() for n in Z.ALT) and Z.pfade(u)["ca"].is_file()
    assert Z.pruefen(u)["ca"]["fingerabdruck"] == Z.fingerabdruck(q["ca"].read_bytes()), "Identität bleibt"
    assert Z.umziehen(u) == [], "zweiter Lauf: nichts zu tun"
    kaputt = tmp / "AltKaputt"
    kaputt.mkdir()
    shutil.copyfile(q["ca"], kaputt / "ca.crt")
    shutil.copyfile(Z.pfade(a)["server"], kaputt / "server.crt")       # Zertifikat einer anderen CA
    shutil.copyfile(Z.pfade(a)["server_key"], kaputt / "server.key")
    assert "abgebrochen" in fehler_von(Z.umziehen, kaputt)
    assert (kaputt / "ca.crt").is_file() and not Z.pfade(kaputt)["ca"].exists(), "alter Stand bleibt maßgeblich"
    ok("Umzug aus dem Server-Ordner nach Zertifikate: geprüft, alte Dateien weg, idempotent; unstimmig = unverändert")

    # ------------------------------------------------------------------ Firmen-PKI
    f = tmp / "Firma"
    Z.erzeugen(f, ["srv.firma.local"])
    wurzel, wurzel_key = zert("Firma Root", None, None, ca=True, pfad_laenge=1)
    zwischen, zwischen_key = zert("Firma Intermediate", wurzel.subject, wurzel_key, ca=True)
    srv, srv_k = zert("srv.firma.local", zwischen.subject, zwischen_key, namen=["srv.firma.local"])
    kette = pem(srv) + pem(zwischen)
    assert "passt nicht" in fehler_von(Z.importieren, f, pem(wurzel), kette, Z._pem_key(wurzel_key))
    assert "nicht von dieser" in fehler_von(Z.importieren, f, pem(wurzel), pem(srv), Z._pem_key(srv_k))
    assert "andere als bisher" in fehler_von(Z.importieren, f, pem(wurzel), kette, Z._pem_key(srv_k))
    abgelaufen, abgelaufen_k = zert("srv.firma.local", zwischen.subject, zwischen_key,
                                    bis=JETZT - datetime.timedelta(days=1), von=JETZT - datetime.timedelta(days=9))
    assert "gilt nicht jetzt" in fehler_von(Z.importieren, f, pem(wurzel), pem(abgelaufen) + pem(zwischen),
                                            Z._pem_key(abgelaufen_k), ersetzen=True)
    b = Z.importieren(f, pem(wurzel), kette, Z._pem_key(srv_k), ersetzen=True)
    assert b["art"] == "Firmen-PKI" and not b["fehler"] and b["kette_ok"] and not Z.pfade(f)["ca_key"].exists(), b
    assert "Firmen-PKI" in fehler_von(Z.erneuern, f) and "Firmen-PKI" in fehler_von(Z.adressen_ergaenzen, f, ["x"])
    srv2, srv2_k = zert("srv.firma.local", zwischen.subject, zwischen_key, namen=["srv.firma.local", "srv2"])
    assert not Z.importieren(f, pem(wurzel), pem(srv2) + pem(zwischen), Z._pem_key(srv2_k))["fehler"], \
        "gleiche Firmen-CA: ohne --ersetzen"
    ok("Firmen-PKI: mit Zwischenzertifikat übernommen, kein CA-Schlüssel mehr; falscher Schlüssel, falsche Kette, "
       "abgelaufen, andere CA ohne --ersetzen abgelehnt")

    # ------------------------------------------------------------------ Sicherung der Schlüssel
    geheim = Z.verschluesseln({"server.key": b"-----SCHLUESSEL-----"}, "Kennwort-123456")
    assert b"SCHLUESSEL" not in geheim and b"Kennwort" not in geheim
    assert Z.entschluesseln(geheim, "Kennwort-123456") == {"server.key": b"-----SCHLUESSEL-----"}
    assert "stimmt nicht" in fehler_von(Z.entschluesseln, geheim, "Kennwort-654321")
    assert "mindestens" in fehler_von(Z.verschluesseln, {"x": b"1"}, "kurz")
    import zipfile

    from rohrlaser import server_betrieb as sb
    from rohrlaser import server_sicherung as ss

    class OhneKennwort:
        daten, pg = a, tmp / "kein-pg"

        def sicherungskennwort(self):
            return None
    meldung = []
    ziel = tmp / "x.konfiguration.zip"
    ss.konfiguration_sichern(OhneKennwort(), ziel, meldung.append)
    with zipfile.ZipFile(ziel) as z:
        assert set(z.namelist()) == {"ca.crt", "server.crt"}, z.namelist()
    assert meldung and "kein Sicherungskennwort" in meldung[0]
    try:
        ss.konfiguration_lesen(tmp / "x.pgdump")
        raise AssertionError("Sicherung ohne Schlüssel als Serveridentität angenommen")
    except ss.SicherungFehler as e:
        assert "privaten Serverschlüssel nicht" in str(e)
    ok("Sicherung: Schlüssel nur verschlüsselt (scrypt + AES-GCM); ohne Kennwort fehlen sie mit Hinweis, und "
       "Zurückholen der Identität wird abgelehnt")

    # ------------------------------------------------------------------ Fehlertexte
    for text, art in (("SSL error: certificate verify failed: certificate has expired", "abgelaufen"),
                      ('server certificate for "127.0.0.2" does not match host name "127.0.0.2"', "name"),
                      ('root certificate file "C:/x/server_ca.pem" does not exist', "datei"),
                      ("SSL error: certificate verify failed: self-signed certificate in certificate chain", "kette"),
                      ("SSL error: certificate verify failed: unable to get local issuer certificate", "kette"),
                      ("SSL SYSCALL error", "sonst")):
        assert Z.verbindungsfehler_text(text, "127.0.0.2")[0] == art, (text, art)
    assert "zertifikate --adressen 127.0.0.2" in Z.verbindungsfehler_text("does not match host name", "127.0.0.2")[1]
    b = Z.bericht(Z.pruefen(a))
    assert "Server-Code" in b and "PRIVATE" not in b and "BEGIN" not in b
    ok("Fehlertexte je Ursache (abgelaufen, Name, Kette, Datei) mit nächstem Schritt; Bericht ohne Schlüssel")

    # ------------------------------------------------------------------ Echter Server
    from rohrlaser import pg_lokal
    if hasattr(os, "getuid") and os.getuid() == 0:
        print("übersprungen (echter Server): initdb läuft nicht als root")
        raise SystemExit(0)
    try:
        pg_lokal.programme()
    except pg_lokal.PgFehlt:
        print("übersprungen (echter Server): keine PostgreSQL-Programme")
        raise SystemExit(0)

    def freier_port():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]
    server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
    PW = "Geheim-PB-123"
    try:
        datei = server.einrichten("Testfirma", "PB", PW)
        zp = Z.pfade(server.daten)
        assert zp["ca"].is_file() and (server.pg / "server.crt").read_bytes() == zp["server"].read_bytes()
        assert not (server.daten / "ca.crt").exists(), "neu eingerichtet: nur noch unter Zertifikate"
        fp = sb.fingerabdruck(server.ca_pem())
        assert sb.zugangsdatei_lesen(datei)["fingerabdruck"] == fp
        merk = tmp / "Platz" / "Daten" / "rohrlaser.db"
        merk.parent.mkdir(parents=True)
        z = sb.zugangsdatei_lesen(datei)

        def probe(host, ca_pem=None):
            sb.verbinden_einrichten(merk, z, adresse=host)
            if ca_pem:
                (merk.parent / sb.CA_DATEI).write_bytes(ca_pem)
            m = sb.merk_werte(z, host)
            zz = sb.zugang(merk, m, "PB")
            assert zz["sslmode"] == "verify-full"
            return sb._probe(zz, PW)

        assert probe("127.0.0.1")[2] and probe("localhost")[2], "Verwalter über verify-full"
        try:
            probe("127.0.0.2")
            raise AssertionError("Adresse außerhalb des Zertifikats angenommen")
        except sb.ZertifikatFehler as e:
            assert e.art == "name" and "zertifikate --adressen 127.0.0.2" in str(e), e
        aus = []
        assert sb.main(["zertifikate", "--ordner", str(server.daten), "--port", str(server.port), "--adresse",
                        "127.0.0.2"], ausgabe=aus.append) in (0, None)
        assert any("Ergänzt: 127.0.0.2" in t for t in aus) and "PRIVATE" not in "\n".join(aus), aus
        assert probe("127.0.0.2")[2], "nach dem Ergänzen verbunden (Konfiguration neu geladen)"
        assert sb.fingerabdruck(server.ca_pem()) == fp, "gleiche CA: Zugangsdatei gilt weiter"
        ok("verify-full: Adresse nicht im Zertifikat → klare Meldung; „zertifikate --adresse“ ergänzt sie im "
           "laufenden Server, gleiche CA")

        fremd = Z.erzeugen(tmp / "FremdServer")
        try:
            probe("127.0.0.1", fremd["ca"].read_bytes())
            raise AssertionError("fremde CA angenommen")
        except sb.ZertifikatFehler as e:
            assert e.art == "kette", e
        (merk.parent / sb.CA_DATEI).unlink()
        try:
            sb._probe(sb.zugang(merk, sb.merk_werte(z, "127.0.0.1"), "PB"), PW)
            raise AssertionError("ohne CA-Datei verbunden")
        except sb.ZertifikatFehler as e:
            assert e.art == "datei", e
        ok("fremde Zertifizierungsstelle und fehlende CA-Datei abgewiesen, kein Rückfall auf unverschlüsselt")

        ca_s = Z.zertifikate_laden(zp["ca"].read_bytes())[0]
        ca_k = Z.schluessel_laden(zp["ca_key"].read_bytes())
        s_k = Z.schluessel_laden(zp["server_key"].read_bytes())
        alt, _ = zert("127.0.0.1", ca_s.subject, ca_k, key=s_k, von=JETZT - datetime.timedelta(days=900),
                      bis=JETZT - datetime.timedelta(days=1), namen=["localhost"])
        zp["server"].write_bytes(pem(alt))
        server.zertifikate_neu_laden()
        try:
            probe("localhost")
            raise AssertionError("abgelaufenes Zertifikat angenommen")
        except sb.ZertifikatFehler as e:
            assert e.art == "abgelaufen" and "zertifikate --erneuern" in str(e), e
        aus = []
        sb.main(["zertifikate", "--ordner", str(server.daten), "--port", str(server.port)], ausgabe=aus.append)
        assert any("abgelaufen" in t for t in aus), aus
        aus = []
        sb.main(["zertifikate", "--ordner", str(server.daten), "--port", str(server.port), "--erneuern"],
                ausgabe=aus.append)
        assert any("erneuert" in t for t in aus) and any("Alles in Ordnung" in t for t in aus), aus
        assert probe("localhost")[2] and sb.fingerabdruck(server.ca_pem()) == fp, "erneuert, gleiche CA"
        ok("abgelaufenes Serverzertifikat: klare Meldung; „zertifikate --erneuern“ behebt es ohne neue Zugangsdatei")

        # Umzug beim Start: Server-Ordner wie von 0.9.603 (Dateien direkt im Ordner)
        server.stoppen()
        for n, k in (("ca.crt", "ca"), ("ca.key", "ca_key"), ("server.crt", "server"), ("server.key", "server_key")):
            shutil.move(str(zp[k]), str(server.daten / n))
        assert sb.fingerabdruck(server.ca_pem()) == fp, "alter Ort lesbar"
        server.starten()
        assert zp["ca"].is_file() and not (server.daten / "ca.crt").exists(), "beim Start umgezogen"
        assert sb.fingerabdruck(server.ca_pem()) == fp and probe("127.0.0.1")[2]
        server.stoppen()
        server.starten()
        assert sb.fingerabdruck(server.ca_pem()) == fp, "Neustart ändert die Identität nie"
        ok("Start: alte Zertifikate nach Zertifikate umgezogen; Identität über Umzug, Erneuern und Neustart gleich")

        # Lebenszeichen und Verwaltung
        from rohrlaser import server_verwaltung as V
        kurz = Z.kurz(server.daten)
        assert kurz["server_code"] == Z.server_code(fp) and kurz["server_tage"] > 4 * 365 and not kurz["fehler"]
        text = V.zertifikate_text(dict(zertifikate=kurz))
        assert "gültig bis" in text and Z.server_code(fp) in text and "localhost" in text, text
        assert any("Zertifikat:" in w for w in V.warnungen(dict(zustand=dict(dienst=dict(
            alter_s=1, zertifikate=dict(kurz, warnungen=["Serverzertifikat läuft in 20 Tagen ab"])))))), "Warnung oben"
        ok("Verwaltung: Ablauf, Namen und Server-Code im Status, Warnung 90 Tage vor Ablauf")
    finally:
        sb.abmelden()
        try:
            server.stoppen()
        except Exception:       # noqa: BLE001
            pass
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("OK: Zertifikatsverwaltung (Erzeugen, Prüfen, Umzug, Ergänzen, Erneuern, Firmen-PKI, Sicherung, verify-full)")
