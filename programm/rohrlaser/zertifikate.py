"""Zertifikate des zentralen Servers: Ordner, Prüfung, Erneuern, Adressen ergänzen, Firmen-PKI
(Auftrag „Automatische Zertifikatserstellung und sichere Zertifikatsverwaltung“, Patrick 01.12.2026, Empfehlung).

Architektur (docs/system-audit/ZERTIFIKATE_IST_UND_PLAN_0112.md):
- Eigene Zertifizierungsstelle (CA) je Server, erzeugt nur bei der Ersteinrichtung. Sie wird nie durch ein Update,
  eine Reparatur oder einen Neustart ersetzt. Alternativ eine Firmen-PKI (importieren), dann ohne CA-Schlüssel.
- Kein mTLS: Mitarbeiter melden sich mit Kürzel und Passwort (scram-sha-256) über TLS an.
- Arbeitsplätze prüfen Kette UND Rechnernamen (verify-full); fehlt ein Name, stellt „Adressen ergänzen“ ein neues
  Serverzertifikat mit demselben Schlüssel und derselben CA aus (Identität bleibt, Arbeitsplätze merken nichts).
- Alles liegt im Server-Ordner unter Zertifikate\\ (Rechte des Server-Ordners, Befund S-01), nie im Programmordner:

      Zertifikate\\ca\\ca.crt                   öffentlich (geht an die Arbeitsplätze)
      Zertifikate\\ca\\private\\ca.key          privat, nur bei eigener CA
      Zertifikate\\server\\server.crt           öffentlich (bei Firmen-PKI mit Zwischenzertifikaten)
      Zertifikate\\server\\private\\server.key  privat
      Zertifikate\\status\\zertifikate.json     Manifest ohne Geheimnisse (Fingerabdrücke, Gültigkeit, Namen)

  PostgreSQL liest eine Kopie von server.crt/server.key in seinem Datenordner (in_pg_kopieren).
- Bis 0.9.603 lagen die Dateien direkt im Server-Ordner: umziehen() übernimmt sie einmal (kopieren, prüfen, dann
  alte entfernen; idempotent, bricht nichts ab, wenn der Ordner nicht beschreibbar ist).

Schreiben immer atomar (Datei.neu + os.replace), private Schlüssel mit Rechten nur für den Besitzer (POSIX; unter
Windows setzt der Server-Assistent die Rechte, server_assistent.rechte_befehl). Nie Schlüssel in Logs oder Berichten.
Ohne Qt.
"""
import contextlib
import datetime
import hashlib
import ipaddress
import json
import os
import secrets
import socket
from pathlib import Path

ORDNER = "Zertifikate"
CA_JAHRE = 10                   # eigene CA (wie bisher)
SERVER_JAHRE = 5                # neues bzw. erneuertes Serverzertifikat
WARNEN_TAGE = 90                # Warnung vor Ablauf
ALT = ("ca.crt", "ca.key", "server.crt", "server.key")      # bis 0.9.603 direkt im Server-Ordner


class ZertifikatsFehler(RuntimeError):
    """Zertifikat oder Schlüssel fehlt, passt nicht oder ist ungültig (Text sagt den nächsten Schritt)."""


# ------------------------------------------------------------------------------------------------ Pfade
def pfade(daten):
    """Pfade aller Dateien unter <Server-Ordner>/Zertifikate."""
    z = Path(daten) / ORDNER
    return dict(ordner=z, ca=z / "ca" / "ca.crt", ca_key=z / "ca" / "private" / "ca.key",
                server=z / "server" / "server.crt", server_key=z / "server" / "private" / "server.key",
                manifest=z / "status" / "zertifikate.json")


def ca_pem(daten):
    """Öffentliches CA-Zertifikat (Text) für Zugangsdatei und Serversuche; nach umziehen() immer im neuen Ort."""
    p = pfade(daten)
    if not p["ca"].is_file() and (Path(daten) / "ca.crt").is_file():
        return (Path(daten) / "ca.crt").read_text(encoding="ascii")      # Ordner nicht beschreibbar: alter Ort
    return p["ca"].read_text(encoding="ascii")


def _schreiben(ziel, daten, geheim=False):
    ziel = Path(ziel)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if geheim:
        with contextlib.suppress(OSError):
            os.chmod(ziel.parent, 0o700)
    tmp = ziel.with_name(ziel.name + ".neu")
    if geheim:
        # gleich mit Rechten nur für den Besitzer anlegen: der Schlüssel liegt nie lesbar herum
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(daten)
    else:
        tmp.write_bytes(daten)
    os.replace(tmp, ziel)
    return ziel


# ------------------------------------------------------------------------------------------------ Laden
def _x509():
    from cryptography import x509
    return x509


def zertifikate_laden(pem):
    """Alle Zertifikate einer PEM-Datei (Serverzertifikat zuerst, danach Zwischenzertifikate)."""
    x509 = _x509()
    daten = pem.encode() if isinstance(pem, str) else pem
    try:
        return x509.load_pem_x509_certificates(daten)
    except ValueError as e:
        raise ZertifikatsFehler(f"Die Zertifikatsdatei ist beschädigt oder kein PEM-Zertifikat ({e}).") from e


def schluessel_laden(pem):
    from cryptography.hazmat.primitives import serialization
    try:
        return serialization.load_pem_private_key(pem, password=None)
    except (ValueError, TypeError) as e:
        raise ZertifikatsFehler("Der private Schlüssel ist beschädigt, verschlüsselt oder kein PEM-Schlüssel "
                                f"({type(e).__name__}).") from None


def fingerabdruck(cert_oder_pem):
    """SHA-256 des Zertifikats (DER) in Vierergruppen (gleich wie server_betrieb.fingerabdruck)."""
    from cryptography.hazmat.primitives import serialization
    c = cert_oder_pem if hasattr(cert_oder_pem, "public_bytes") else zertifikate_laden(cert_oder_pem)[0]
    h = hashlib.sha256(c.public_bytes(serialization.Encoding.DER)).hexdigest().upper()
    return " ".join(h[i:i + 4] for i in range(0, 32, 4))


def server_code(fingerabdruck_text):
    """Server-Code für den Vertrauensaufbau am Arbeitsplatz: die ersten 12 Zeichen des Fingerabdrucks
    (in Dreiergruppen, z. B. „A1B-2C3-D4E-5F6“). Steht am Server, im Einrichtungsprotokoll und in der Verwaltung."""
    h = "".join(c for c in str(fingerabdruck_text).upper() if c in "0123456789ABCDEF")[:12]
    return "-".join(h[i:i + 3] for i in range(0, 12, 3))


def code_passt(eingabe, fingerabdruck_text):
    """Stimmt der eingetippte Server-Code (Groß-/Kleinschreibung, Leerzeichen und Striche egal)?"""
    soll = "".join(c for c in server_code(fingerabdruck_text) if c != "-")
    ist = "".join(c for c in str(eingabe or "").upper() if c in "0123456789ABCDEF")
    return len(ist) == 12 and secrets.compare_digest(ist, soll)


def _jetzt():
    return datetime.datetime.now(datetime.timezone.utc)


def _gilt_von_bis(c):
    von = getattr(c, "not_valid_before_utc", None) or c.not_valid_before.replace(tzinfo=datetime.timezone.utc)
    bis = getattr(c, "not_valid_after_utc", None) or c.not_valid_after.replace(tzinfo=datetime.timezone.utc)
    return von, bis


def san_namen(c):
    """Namen und Adressen im Zertifikat (SAN), als Text."""
    x509 = _x509()
    try:
        ext = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return []
    return [str(n) for n in ext.get_values_for_type(x509.DNSName)] + \
           [str(n) for n in ext.get_values_for_type(x509.IPAddress)]


def name_passt(name, namen):
    """Steht name (Rechnername oder IP) in den SAN-Einträgen? Groß-/Kleinschreibung egal, *.domäne für DNS."""
    name = str(name or "").strip().rstrip(".").lower()
    if not name:
        return False
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        ip = None
    for n in namen:
        n = str(n).strip().rstrip(".").lower()
        if ip is not None:
            with contextlib.suppress(ValueError):
                if ipaddress.ip_address(n) == ip:
                    return True
            continue
        if n == name or (n.startswith("*.") and name.endswith(n[1:]) and name.count(".") == n.count(".")):
            return True
    return False


def _oeffentlich_gleich(a, b):
    from cryptography.hazmat.primitives import serialization
    f = serialization.PublicFormat.SubjectPublicKeyInfo
    return a.public_bytes(serialization.Encoding.DER, f) == b.public_bytes(serialization.Encoding.DER, f)


def ist_ausgestellt_von(cert, ca):
    """Hat ca das Zertifikat cert signiert (Signatur und Aussteller)?"""
    try:
        cert.verify_directly_issued_by(ca)
        return True
    except (ValueError, TypeError, Exception):     # noqa: BLE001 – jede Abweichung = nein (InvalidSignature u. a.)
        return False


def kette_pruefen(server_certs, ca):
    """Führt die Kette vom Serverzertifikat (mit Zwischenzertifikaten) zur CA? Ergebnis True/False."""
    kette = list(server_certs)
    aktuell = kette[0]
    for _ in range(len(kette) + 1):
        if ist_ausgestellt_von(aktuell, ca):
            return True
        naechstes = next((z for z in kette[1:] if ist_ausgestellt_von(aktuell, z)), None)
        if naechstes is None or naechstes is aktuell:
            return False
        aktuell = naechstes
    return False


# ------------------------------------------------------------------------------------------------ Erzeugen
def _ca_bauen(jahre=CA_JAHRE):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    jetzt = _jetzt() - datetime.timedelta(minutes=5)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "NexTube Server-CA"),
                      x509.NameAttribute(NameOID.SERIAL_NUMBER, secrets.token_hex(8))])
    ski = x509.SubjectKeyIdentifier.from_public_key(key.public_key())
    ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(jetzt)
          .not_valid_after(jetzt + datetime.timedelta(days=365 * jahre))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                       data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                       crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
          .add_extension(ski, critical=False)
          .sign(key, hashes.SHA256()))
    return ca, key


def namen_liste(namen=()):
    """Rechnername, localhost, 127.0.0.1 und die angegebenen Namen/Adressen, ohne Doppelte (Reihenfolge bleibt)."""
    alle = []
    for n in [socket.gethostname(), "localhost", "127.0.0.1", *namen]:
        n = str(n or "").strip().rstrip(".")
        if n and n.lower() not in {a.lower() for a in alle}:
            alle.append(n)
    return alle


def eigene_namen():
    """Namen und IPv4-Adressen dieses Rechners (für das automatische Ergänzen beim Start). Nur lokale Auflösung."""
    namen = [socket.gethostname()]
    with contextlib.suppress(OSError):
        fqdn = socket.getfqdn()
        if fqdn and "." in fqdn and not fqdn.lower().startswith("localhost"):
            namen.append(fqdn)
    with contextlib.suppress(OSError):
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                namen.append(ip)
    return namen_liste(namen)


def _server_bauen(ca, ca_key, namen, key=None, jahre=SERVER_JAHRE):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    jetzt = _jetzt() - datetime.timedelta(minutes=5)
    _, ca_bis = _gilt_von_bis(ca)
    bis = min(jetzt + datetime.timedelta(days=365 * jahre), ca_bis)     # nie länger als die CA
    key = key or ec.generate_private_key(ec.SECP256R1())
    san = []
    for n in namen:
        try:
            san.append(x509.IPAddress(ipaddress.ip_address(n)))
        except ValueError:
            san.append(x509.DNSName(n))
    b = (x509.CertificateBuilder()
         .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, namen[0])]))
         .issuer_name(ca.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(jetzt).not_valid_after(bis)
         .add_extension(x509.SubjectAlternativeName(san), critical=False)
         .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
         .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=True,
                                      data_encipherment=False, key_agreement=True, key_cert_sign=False,
                                      crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False))
    with contextlib.suppress(x509.ExtensionNotFound):
        ski = ca.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
        b = b.add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ski), critical=False)
    return b.sign(ca_key, hashes.SHA256()), key


def _pem_cert(c):
    from cryptography.hazmat.primitives import serialization
    return c.public_bytes(serialization.Encoding.PEM)


def _pem_key(k):
    from cryptography.hazmat.primitives import serialization
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                           serialization.NoEncryption())


def erzeugen(daten, namen=()):
    """Ersteinrichtung: neue CA und neues Serverzertifikat. Lehnt ab, wenn schon eine CA da ist (nie stilles
    Ersetzen der Serveridentität). Ergebnis: dict(ca=Pfad, namen, fingerabdruck)."""
    p = pfade(daten)
    if p["ca"].exists() or any((Path(daten) / n).exists() for n in ("ca.crt", "server.crt")):
        raise ZertifikatsFehler(f"Im Server-Ordner {daten} gibt es schon Zertifikate; sie werden nicht ersetzt. "
                                "Erneuern: Server-Befehl „zertifikate --erneuern“.")
    alle = namen_liste(namen)
    ca, ca_key = _ca_bauen()
    cert, key = _server_bauen(ca, ca_key, alle)
    # Reihenfolge: erst die privaten Schlüssel, zuletzt ca.crt (erst dann „ist eingerichtet“)
    _schreiben(p["ca_key"], _pem_key(ca_key), geheim=True)
    _schreiben(p["server_key"], _pem_key(key), geheim=True)
    _schreiben(p["server"], _pem_cert(cert))
    _schreiben(p["ca"], _pem_cert(ca))
    manifest_schreiben(daten)
    return dict(ca=p["ca"], namen=alle, fingerabdruck=fingerabdruck(ca))


def umziehen(daten):
    """Dateien von 0.9.603 und älter (direkt im Server-Ordner) einmal nach Zertifikate\\ übernehmen: kopieren,
    prüfen (Schlüssel passt, Kette stimmt), erst dann die alten entfernen. Ergebnis: Liste der übernommenen Namen
    (leer, wenn nichts zu tun war). Nicht beschreibbarer Ordner: OSError (Aufrufer entscheidet)."""
    daten = Path(daten)
    p = pfade(daten)
    alt = {n: daten / n for n in ALT}
    if not alt["ca.crt"].is_file() or p["ca"].is_file():
        return []
    ziele = {"ca.crt": p["ca"], "ca.key": p["ca_key"], "server.crt": p["server"], "server.key": p["server_key"]}
    uebernommen = []
    for n, quelle in alt.items():
        if quelle.is_file():
            _schreiben(ziele[n], quelle.read_bytes(), geheim=n.endswith(".key"))
            uebernommen.append(n)
    b = pruefen(daten)
    if b["fehler"]:
        for n in uebernommen:                       # Neuer Ort ungültig: alter bleibt maßgeblich
            with contextlib.suppress(OSError):
                ziele[n].unlink()
        raise ZertifikatsFehler("Umzug der Zertifikate nach Zertifikate\\ abgebrochen: " + "; ".join(b["fehler"]))
    for n in uebernommen:
        with contextlib.suppress(OSError):
            alt[n].unlink()
    manifest_schreiben(daten, b)
    return uebernommen


# ------------------------------------------------------------------------------------------------ Prüfen
def _rechte_ok(pfad):
    """Privater Schlüssel nur für den Besitzer lesbar? POSIX: keine Rechte für Gruppe/Andere. Windows: die Rechte
    setzt und prüft der Server-Assistent (Befund S-01); hier None = nicht prüfbar."""
    if os.name == "nt":
        return None
    try:
        return (os.stat(pfad).st_mode & 0o077) == 0
    except OSError:
        return False


def pruefen(daten, namen=(), jetzt=None):
    """Zustand aller Zertifikate im Server-Ordner, ohne Geheimnisse. Ergebnis dict:
    ca / server: dict(vorhanden, aussteller, betreff, von, bis, tage, fingerabdruck, namen) oder None,
    art: "eigene CA" | "Firmen-PKI", schluessel_passt, kette_ok, rechte_ok, fehler (Liste), warnungen (Liste),
    fehlende_namen (aus namen, nicht im Zertifikat)."""
    jetzt = jetzt or _jetzt()
    p = pfade(daten)
    alt = not p["ca"].is_file() and (Path(daten) / "ca.crt").is_file()
    if alt:     # noch nicht umgezogen (Ordner nicht beschreibbar): am alten Ort prüfen
        p = dict(p, ca=Path(daten) / "ca.crt", ca_key=Path(daten) / "ca.key", server=Path(daten) / "server.crt",
                 server_key=Path(daten) / "server.key")
    out = dict(ca=None, server=None, art="eigene CA", schluessel_passt=False, kette_ok=False, rechte_ok=None,
               fehler=[], warnungen=[], fehlende_namen=[], alter_ort=alt)

    def info(c):
        von, bis = _gilt_von_bis(c)
        return dict(vorhanden=True, betreff=c.subject.rfc4514_string(), aussteller=c.issuer.rfc4514_string(),
                    von=von.isoformat(timespec="seconds"), bis=bis.isoformat(timespec="seconds"),
                    tage=int((bis - jetzt).total_seconds() // 86400), fingerabdruck=fingerabdruck(c),
                    namen=san_namen(c))
    ca = server_certs = None
    if not p["ca"].is_file():
        out["fehler"].append("Zertifikat der Zertifizierungsstelle (ca.crt) fehlt.")
    else:
        try:
            ca = zertifikate_laden(p["ca"].read_bytes())[0]
            out["ca"] = info(ca)
        except (OSError, ZertifikatsFehler) as e:
            out["fehler"].append(f"ca.crt ist nicht lesbar: {e}")
    if not p["server"].is_file():
        out["fehler"].append("Serverzertifikat (server.crt) fehlt.")
    else:
        try:
            server_certs = zertifikate_laden(p["server"].read_bytes())
            out["server"] = info(server_certs[0])
        except (OSError, ZertifikatsFehler) as e:
            out["fehler"].append(f"server.crt ist nicht lesbar: {e}")
    if not p["ca_key"].is_file():
        out["art"] = "Firmen-PKI"
    key = None
    if not p["server_key"].is_file():
        out["fehler"].append("Privater Schlüssel des Servers (server.key) fehlt.")
    else:
        try:
            key = schluessel_laden(p["server_key"].read_bytes())
        except OSError as e:
            out["fehler"].append(f"server.key ist nicht lesbar ({type(e).__name__}): Rechte des Server-Ordners "
                                 "prüfen.")
        except ZertifikatsFehler as e:
            out["fehler"].append(str(e))
        out["rechte_ok"] = _rechte_ok(p["server_key"])
        if out["rechte_ok"] is False:
            out["fehler"].append("server.key ist für andere Benutzer lesbar: Rechte einschränken (Server-Assistent "
                                 "→ Rechte, bzw. chmod 600).")
    if key is not None and server_certs:
        out["schluessel_passt"] = _oeffentlich_gleich(key.public_key(), server_certs[0].public_key())
        if not out["schluessel_passt"]:
            out["fehler"].append("server.key passt nicht zu server.crt.")
    if ca is not None and server_certs:
        out["kette_ok"] = kette_pruefen(server_certs, ca)
        if not out["kette_ok"]:
            out["fehler"].append("server.crt ist nicht von dieser Zertifizierungsstelle ausgestellt (Kette ungültig).")
    for teil, name in (("ca", "Zertifizierungsstelle"), ("server", "Serverzertifikat")):
        i = out[teil]
        if not i:
            continue
        if i["tage"] < 0:
            out["fehler"].append(f"{name} ist abgelaufen (seit {i['bis'][:10]}).")
        elif i["tage"] <= WARNEN_TAGE:
            out["warnungen"].append(f"{name} läuft in {i['tage']} Tagen ab ({i['bis'][:10]}). Erneuern: "
                                    + ("Server-Befehl „zertifikate --erneuern“." if teil == "server" or
                                       out["art"] == "eigene CA" else "neues Zertifikat der Firmen-PKI einspielen."))
        if i["von"] > jetzt.isoformat(timespec="seconds"):
            out["fehler"].append(f"{name} gilt erst ab {i['von'][:10]} (Uhrzeit des Rechners prüfen).")
    if out["server"]:
        out["fehlende_namen"] = [n for n in namen if not name_passt(n, out["server"]["namen"])]
        if out["fehlende_namen"]:
            out["warnungen"].append("Nicht im Serverzertifikat: " + ", ".join(out["fehlende_namen"])
                                    + " (Server-Befehl „zertifikate --adressen …“).")
    if out["ca"] and out["art"] == "eigene CA" and p["ca_key"].is_file():
        with contextlib.suppress(OSError, ZertifikatsFehler):
            if not _oeffentlich_gleich(schluessel_laden(p["ca_key"].read_bytes()).public_key(), ca.public_key()):
                out["fehler"].append("ca.key passt nicht zu ca.crt.")
    return out


def kurz(daten):
    """Kurzer Zustand für das Lebenszeichen des Server-Dienstes (Verwaltung am Arbeitsplatz): ohne Geheimnisse."""
    try:
        b = pruefen(daten)
    except Exception as e:      # noqa: BLE001 – Lebenszeichen darf nie daran scheitern
        return dict(fehler=[f"Zertifikate nicht prüfbar: {type(e).__name__}"], warnungen=[])
    s = b.get("server") or {}
    c = b.get("ca") or {}
    return dict(art=b["art"], server_bis=s.get("bis"), server_tage=s.get("tage"), namen=s.get("namen") or [],
                ca_bis=c.get("bis"), ca_tage=c.get("tage"), fingerabdruck=c.get("fingerabdruck"),
                server_code=server_code(c.get("fingerabdruck") or ""), fehler=b["fehler"], warnungen=b["warnungen"])


def manifest_schreiben(daten, befund=None):
    """Status-Manifest ohne Geheimnisse (Zertifikate\\status\\zertifikate.json)."""
    b = befund or pruefen(daten)
    inhalt = dict(format=1, geprueft=_jetzt().isoformat(timespec="seconds"), art=b["art"],
                  ca={k: v for k, v in (b["ca"] or {}).items()}, server={k: v for k, v in (b["server"] or {}).items()},
                  schluessel_passt=b["schluessel_passt"], kette_ok=b["kette_ok"], rechte_ok=b["rechte_ok"],
                  fehler=b["fehler"], warnungen=b["warnungen"],
                  server_code=server_code((b["ca"] or {}).get("fingerabdruck") or ""))
    with contextlib.suppress(OSError):
        _schreiben(pfade(daten)["manifest"], json.dumps(inhalt, indent=1, ensure_ascii=False).encode("utf-8"))
    return inhalt


def bericht(befund):
    """Lesbarer Bericht (Befehl „zertifikate“, Diagnose): nie ein Schlüssel."""
    b = befund
    z = [f"Art: {b['art']}" + ("  (Dateien noch am alten Ort im Server-Ordner)" if b.get("alter_ort") else "")]
    for teil, name in (("ca", "Zertifizierungsstelle"), ("server", "Serverzertifikat")):
        i = b.get(teil)
        if not i:
            z.append(f"{name}: fehlt")
            continue
        z.append(f"{name}: {i['betreff']}")
        z.append(f"  ausgestellt von {i['aussteller']}")
        z.append(f"  gültig {i['von'][:10]} bis {i['bis'][:10]} (noch {i['tage']} Tage)")
        z.append(f"  Fingerabdruck {i['fingerabdruck']}")
        if teil == "server":
            z.append("  Namen/Adressen: " + (", ".join(i["namen"]) or "–"))
    if b.get("ca"):
        z.append(f"Server-Code für die Arbeitsplätze: {server_code(b['ca']['fingerabdruck'])}")
    z.append("Schlüssel passt zum Zertifikat: " + ("ja" if b["schluessel_passt"] else "nein"))
    z.append("Kette gültig: " + ("ja" if b["kette_ok"] else "nein"))
    z.append("Rechte des Schlüssels: " + {True: "nur Besitzer", False: "ZU OFFEN", None: "unter Windows: Server-"
                                          "Assistent prüft die Rechte des Server-Ordners"}[b["rechte_ok"]])
    z += [f"FEHLER: {t}" for t in b["fehler"]] + [f"Warnung: {t}" for t in b["warnungen"]]
    if not b["fehler"] and not b["warnungen"]:
        z.append("Alles in Ordnung.")
    return "\n".join(z)


# ------------------------------------------------------------------------------------------------ Ändern
def _laden_fuer_neu(daten):
    p = pfade(daten)
    if not p["ca_key"].is_file():
        raise ZertifikatsFehler("Dieser Server nutzt eine Firmen-PKI (kein CA-Schlüssel im Server-Ordner): ein neues "
                                "Serverzertifikat stellt die Firmen-PKI aus; einspielen mit „zertifikate --importieren“.")
    ca = zertifikate_laden(p["ca"].read_bytes())[0]
    ca_key = schluessel_laden(p["ca_key"].read_bytes())
    if not _oeffentlich_gleich(ca_key.public_key(), ca.public_key()):
        raise ZertifikatsFehler("ca.key passt nicht zu ca.crt: nichts geändert.")
    return p, ca, ca_key


def adressen_ergaenzen(daten, namen):
    """Fehlende Namen/Adressen ins Serverzertifikat: neues Zertifikat mit DEMSELBEN Schlüssel und derselben CA (die
    Identität bleibt; Arbeitsplätze brauchen nichts Neues). Ergebnis: Liste der ergänzten Namen (leer = nichts zu
    tun, dann wird nichts geschrieben)."""
    p = pfade(daten)
    alt = zertifikate_laden(p["server"].read_bytes())[0]
    vorhanden = san_namen(alt)
    neu = [n for n in namen_liste(namen) if not name_passt(n, vorhanden)]
    if not neu:
        return []
    p, ca, ca_key = _laden_fuer_neu(daten)
    key = schluessel_laden(p["server_key"].read_bytes())
    _, bis_alt = _gilt_von_bis(alt)
    rest_jahre = max(1, round((bis_alt - _jetzt()).days / 365)) if bis_alt > _jetzt() else SERVER_JAHRE
    cert, _ = _server_bauen(ca, ca_key, namen_liste([*vorhanden, *neu]), key=key, jahre=min(rest_jahre,
                                                                                           SERVER_JAHRE))
    _schreiben(p["server"], _pem_cert(cert))
    manifest_schreiben(daten)
    return neu


def erneuern(daten, namen=()):
    """Serverzertifikat erneuern (Admin-Aktion): neuer Schlüssel, gleiche CA, gleiche Namen (plus namen), 5 Jahre.
    Die CA bleibt; Arbeitsplätze brauchen nichts Neues. Ergebnis: Befund danach."""
    p, ca, ca_key = _laden_fuer_neu(daten)
    vorhanden = []
    with contextlib.suppress(OSError, ZertifikatsFehler):
        vorhanden = san_namen(zertifikate_laden(p["server"].read_bytes())[0])
    cert, key = _server_bauen(ca, ca_key, namen_liste([*vorhanden, *namen]))
    _schreiben(p["server_key"], _pem_key(key), geheim=True)
    _schreiben(p["server"], _pem_cert(cert))
    b = pruefen(daten)
    manifest_schreiben(daten, b)
    return b


def importieren(daten, ca_pem_text, cert_pem, key_pem, ersetzen=False):
    """Firmen-PKI einspielen: CA-Zertifikat (Wurzel der Firma), Serverzertifikat (ggf. mit Zwischenzertifikaten)
    und privater Schlüssel. Geprüft wird: Schlüssel passt, Kette führt zur CA, gültig, Verwendung Server. Erst dann
    wird geschrieben; eine eigene CA wird dabei entfernt (der Server hat danach keinen CA-Schlüssel mehr). Eine
    andere CA als bisher ändert die Serveridentität: nur mit ersetzen=True (dann neue Zugangsdatei an alle Plätze)."""
    from cryptography import x509
    from cryptography.x509.oid import ExtendedKeyUsageOID
    ca = zertifikate_laden(ca_pem_text)[0]
    kette = zertifikate_laden(cert_pem)
    key = schluessel_laden(key_pem if isinstance(key_pem, bytes) else key_pem.encode())
    if not _oeffentlich_gleich(key.public_key(), kette[0].public_key()):
        raise ZertifikatsFehler("Der private Schlüssel passt nicht zum Serverzertifikat.")
    if not kette_pruefen(kette, ca):
        raise ZertifikatsFehler("Das Serverzertifikat ist nicht von dieser Zertifizierungsstelle ausgestellt "
                                "(Zwischenzertifikate mit in die Zertifikatsdatei?).")
    von, bis = _gilt_von_bis(kette[0])
    if bis < _jetzt() or von > _jetzt():
        raise ZertifikatsFehler(f"Das Serverzertifikat gilt nicht jetzt ({von:%d.%m.%Y} bis {bis:%d.%m.%Y}).")
    with contextlib.suppress(x509.ExtensionNotFound):
        eku = kette[0].extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        if ExtendedKeyUsageOID.SERVER_AUTH not in eku:
            raise ZertifikatsFehler("Das Zertifikat ist nicht für Server (TLS Web Server Authentication) ausgestellt.")
    p = pfade(daten)
    if p["ca"].is_file() and not ersetzen:
        bisher = zertifikate_laden(p["ca"].read_bytes())[0]
        if fingerabdruck(bisher) != fingerabdruck(ca):
            raise ZertifikatsFehler("Die Zertifizierungsstelle ist eine andere als bisher: das ändert die "
                                    "Serveridentität. Nur mit --ersetzen; danach brauchen alle Arbeitsplätze die neue "
                                    "Zugangsdatei.")
    _schreiben(p["server_key"], _pem_key(key), geheim=True)
    _schreiben(p["server"], b"".join(_pem_cert(c) for c in kette))
    _schreiben(p["ca"], _pem_cert(ca))
    if p["ca_key"].is_file():
        p["ca_key"].unlink()
    b = pruefen(daten)
    manifest_schreiben(daten, b)
    return b


def in_pg_kopieren(daten, pg):
    """server.crt/server.key in den Datenordner von PostgreSQL (ssl_cert_file/ssl_key_file), nur wenn anders.
    Ergebnis: True, wenn etwas kopiert wurde (dann muss PostgreSQL die Konfiguration neu laden)."""
    p = pfade(daten)
    if not p["server"].is_file() and (Path(daten) / "server.crt").is_file():
        p = dict(p, server=Path(daten) / "server.crt", server_key=Path(daten) / "server.key")
    geaendert = False
    for quelle, name, geheim in ((p["server"], "server.crt", False), (p["server_key"], "server.key", True)):
        ziel = Path(pg) / name
        inhalt = quelle.read_bytes()
        if ziel.is_file() and ziel.read_bytes() == inhalt:
            continue
        _schreiben(ziel, inhalt, geheim=geheim)
        geaendert = True
    return geaendert


def vorbereiten(daten, pg=None, namen=(), ausgabe=None):
    """Bei jedem Serverstart: alte Dateien umziehen, eigene Namen/Adressen dieses Rechners und namen ergänzen
    (gleicher Schlüssel), Kopie für PostgreSQL aktualisieren, Manifest schreiben. Nie eine neue CA, nie ein neuer
    Schlüssel. Ein nicht beschreibbarer Server-Ordner (Dienstkonto ohne Schreibrecht) bricht nichts ab: dann wird
    nur geprüft. Ergebnis: Befund (pruefen)."""
    melden = ausgabe or (lambda _t: None)
    with contextlib.suppress(OSError):
        if umziehen(daten):
            melden("Zertifikate nach Zertifikate\\ im Server-Ordner übernommen.")
    p = pfade(daten)
    if p["ca_key"].is_file():
        try:
            neu = adressen_ergaenzen(daten, [*eigene_namen(), *namen])
            if neu:
                melden("Serverzertifikat um " + ", ".join(neu) + " ergänzt (gleicher Schlüssel, gleiche CA).")
        except (OSError, ZertifikatsFehler) as e:
            melden(f"Adressen im Serverzertifikat nicht ergänzt: {e}")
    if pg is not None and Path(pg).is_dir():
        with contextlib.suppress(OSError):
            in_pg_kopieren(daten, pg)
    b = pruefen(daten, namen)
    manifest_schreiben(daten, b)
    for t in b["fehler"]:
        melden("Zertifikat: FEHLER: " + t)
    for t in b["warnungen"]:
        melden("Zertifikat: " + t)
    return b


# ------------------------------------------------------------------------------------------------ Arbeitsplatz
def verbindungsfehler_text(text, host="", ursache=None):
    """Ursache eines TLS-Fehlers beim Verbinden (Meldung von libpq/OpenSSL, ggf. ursache aus ursache_ermitteln) in
    klare Worte mit nächstem Schritt. Ergebnis: (art, text); art in abgelaufen, name, kette, datei, sonst."""
    t = str(text or "")
    k = t.lower()
    if ursache == "noch_nicht":
        return "kette", ("Das Zertifikat des Servers gilt erst ab einem späteren Datum: Uhrzeit und Datum am Server "
                         "und an diesem Arbeitsplatz prüfen.")
    if ursache in ("abgelaufen", "name", "kette", "datei"):
        k = {"abgelaufen": "expired", "name": "does not match host name", "kette": "unknown ca",
             "datei": "root certificate file"}[ursache]
    if "expired" in k:
        return "abgelaufen", ("Das Zertifikat des Servers ist abgelaufen. Der Administrator erneuert es am Server "
                              "(„zertifikate --erneuern“); die Arbeitsplätze brauchen danach nichts Neues.")
    if "does not match host name" in k or "stimmt nicht mit dem host" in k or "hostname" in k and "match" in k:
        return "name", (f"Die Adresse {host or 'des Servers'} steht nicht im Zertifikat des Servers. Der "
                        f"Administrator ergänzt sie am Server („zertifikate --adressen {host or 'NAME'}“) oder "
                        "dieser Arbeitsplatz nutzt eine der Adressen aus der Zugangsdatei.")
    if "root certificate file" in k or "could not read root certificate" in k or "no such file" in k:
        return "datei", ("Das Zertifikat des Servers fehlt auf diesem Arbeitsplatz oder ist nicht lesbar. Bitte "
                         "die Zugangsdatei vom Administrator neu einlesen.")
    if "certificate verify failed" in k or "self signed" in k or "self-signed" in k or "unable to get" in k \
            or "unknown ca" in k or "issuer" in k:
        return "kette", ("Der Server weist sich mit einem Zertifikat aus, das nicht zu diesem Arbeitsplatz passt "
                         "(andere Zertifizierungsstelle). Nicht verbinden, wenn das unerwartet ist; sonst die neue "
                         "Zugangsdatei vom Administrator einlesen und den Server-Code vergleichen.")
    return "sonst", ("Der Server weist sich nicht mit dem erwarteten Zertifikat aus. Bitte die Zugangsdatei vom "
                     "Administrator neu einlesen.")


def server_zertifikat_holen(host, port, timeout=5.0):
    """Zertifikat, mit dem sich ein PostgreSQL-Server ausweist (nur zur Diagnose NACH einem gescheiterten
    Verbindungsaufbau, nie zum Verbinden): SSLRequest, TLS-Handschlag ohne Prüfung, Zertifikat lesen, trennen.
    Es werden keine Anmeldedaten gesendet. Ergebnis: x509-Zertifikat oder None."""
    import ssl
    import struct
    try:
        with socket.create_connection((host, int(port)), timeout=timeout) as s:
            s.sendall(struct.pack("!ii", 8, 80877103))
            if s.recv(1) != b"S":
                return None
            k = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            k.check_hostname = False
            k.verify_mode = ssl.CERT_NONE
            with k.wrap_socket(s, server_hostname=None) as t:
                der = t.getpeercert(binary_form=True)
    except (OSError, ValueError):
        return None
    return _x509().load_der_x509_certificate(der) if der else None


def ursache_ermitteln(host, port, ca_pfad, jetzt=None):
    """Warum ist die Zertifikatsprüfung gescheitert? (libpq meldet oft nur „certificate verify failed“.) Ergebnis:
    abgelaufen, noch_nicht, kette, name oder None (unbekannt)."""
    c = server_zertifikat_holen(host, port)
    if c is None:
        return None
    jetzt = jetzt or _jetzt()
    von, bis = _gilt_von_bis(c)
    if bis < jetzt:
        return "abgelaufen"
    if von > jetzt:
        return "noch_nicht"
    try:
        ca = zertifikate_laden(Path(ca_pfad).read_bytes())[0]
    except (OSError, ZertifikatsFehler):
        return "datei"
    if not ist_ausgestellt_von(c, ca) and c.issuer != ca.subject:
        return "kette"
    if not name_passt(host, san_namen(c)):
        return "name"
    return None


# ------------------------------------------------------------------------------------------------ Sicherung
GEHEIM_DATEI = "schluessel.rlgeheim"    # in ….konfiguration.zip: private Schlüssel, nur verschlüsselt
_SCRYPT = dict(n=2 ** 15, r=8, p=1)
KENNWORT_MIN = 10


def _kdf(kennwort, salz, n, r, p):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salz, length=32, n=n, r=r, p=p).derive(str(kennwort).encode("utf-8"))


def verschluesseln(dateien, kennwort):
    """dict name -> bytes mit dem Sicherungskennwort verschlüsseln (scrypt + AES-256-GCM). Ergebnis: bytes (JSON)."""
    import base64

    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(str(kennwort or "")) < KENNWORT_MIN:
        raise ZertifikatsFehler(f"Das Sicherungskennwort braucht mindestens {KENNWORT_MIN} Zeichen.")
    salz, nonce = os.urandom(16), os.urandom(12)
    klar = json.dumps({n: base64.b64encode(d).decode("ascii") for n, d in dateien.items()}).encode("utf-8")
    geheim = AESGCM(_kdf(kennwort, salz, **_SCRYPT)).encrypt(nonce, klar, b"NexTube Serverschluessel 1")
    return json.dumps(dict(format=1, kdf="scrypt", **_SCRYPT, salz=salz.hex(), nonce=nonce.hex(),
                           daten=base64.b64encode(geheim).decode("ascii"))).encode("utf-8")


def entschluesseln(blob, kennwort):
    """Umkehrung von verschluesseln(); falsches Kennwort oder veränderte Datei: ZertifikatsFehler."""
    import base64

    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        d = json.loads(blob)
        schluessel = _kdf(kennwort, bytes.fromhex(d["salz"]), int(d["n"]), int(d["r"]), int(d["p"]))
        klar = AESGCM(schluessel).decrypt(bytes.fromhex(d["nonce"]), base64.b64decode(d["daten"]),
                                          b"NexTube Serverschluessel 1")
    except InvalidTag:
        raise ZertifikatsFehler("Das Sicherungskennwort stimmt nicht (oder die Sicherung ist verändert).") from None
    except (ValueError, KeyError, TypeError) as e:
        raise ZertifikatsFehler(f"Die verschlüsselten Schlüssel in der Sicherung sind beschädigt ({e}).") from None
    return {n: base64.b64decode(v) for n, v in json.loads(klar).items()}
