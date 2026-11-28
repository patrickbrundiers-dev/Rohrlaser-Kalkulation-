"""Zugangssystem Paket E Teil 2: Anmeldedienst für den Entwickler am zentralen Server. Ohne Qt.

Am Server liegt kein Entwicklerpasswort. Meldet sich der Entwickler mit seinem Ausweis an einem Arbeitsplatz an,
der mit einem Server arbeitet, läuft es so:

1. Der Arbeitsplatz prüft den Ausweis (Signatur, Laufzeit, Installation), öffnet mit dem Passwort den Tresor und
   signiert eine Anmeldeanfrage mit dem Anmeldeschlüssel des Ausweises. Darin steht auch ein frischer, nur für diese
   Anfrage erzeugter öffentlicher Antwortschlüssel (X25519). Die Anfrage kommt als Datei in den Ordner _Zugang der
   Ablage am Server (dieselbe Freigabe wie die gemeinsamen Dateien; vor der Anmeldung gibt es noch keine
   Datenbankverbindung).
2. Der Server-Dienst (Befehl „--server rechnen“ auf dem Server-Rechner, prüft alle paar Sekunden) prüft Ausweis und
   Anfrage mit dem öffentlichen Lizenzschlüssel im Programm, vergibt dem Login rl_entwickler ein zufälliges
   Einmal-Passwort, das nach GUELTIG_H Stunden abläuft (VALID UNTIL), und alle Rechte. Das Passwort schreibt er
   verschlüsselt für den Antwortschlüssel zurück (X25519 + HKDF-SHA256 + AES-GCM).
3. Nur der Arbeitsplatz mit dem privaten Antwortschlüssel kann es lesen und meldet sich damit ganz normal am Server
   an (SCRAM über TLS). Danach löscht er Anfrage und Antwort.

Eine kopierte Anfrage nützt niemandem: Die Antwort ist nur mit dem Schlüssel des anfragenden Platzes lesbar, und die
Anfrage gilt nur 2 Minuten und nur für diesen Server (Kennung „installation“ in der Serverinfo).
"""
import base64
import datetime
import json
import secrets
import time
from pathlib import Path

from . import zugang_ausweis as aw

ORDNER = "_Zugang"
GUELTIG_H = 12
KUERZEL = "ENTWICKLER"                  # Login rl_entwickler (server_betrieb.login_name)
WARTEN_S = 30
_INFO = b"rohrlaser-entwickler-login-1"


class DienstFehler(Exception):
    pass


def _b64(b):
    return base64.b64encode(b).decode("ascii")


def _schluessel(geteilt, salz):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(hashes.SHA256(), 32, salz, _INFO).derive(geteilt)


def _ordner(ablage):
    o = Path(ablage) / ORDNER
    o.mkdir(parents=True, exist_ok=True)
    return o


# ------------------------------------------------------------------ Arbeitsplatz
def anfrage_ablegen(ablage, daten, seed, inhalt, kennung, jetzt=None):
    """Signierte Anfrage in <Ablage>/_Zugang schreiben. Ergebnis: (Nonce, privater Antwortschlüssel)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    x = X25519PrivateKey.generate()
    pub = x.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    a = aw.anfrage_signieren(seed, inhalt, kennung, jetzt, zusatz=dict(antwort_schluessel=_b64(pub)))
    p = _ordner(ablage) / f"anfrage_{a['nonce']}.json"
    tmp = p.with_suffix(".neu")
    tmp.write_text(json.dumps(dict(ausweis=daten, anmeldung=a), ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
    return a["nonce"], x


def antwort_lesen(ablage, nonce, privat):
    """Passwort aus der Antwort oder None (noch keine). DienstFehler, wenn der Server abgelehnt hat."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    p = Path(ablage) / ORDNER / f"antwort_{nonce}.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not d.get("ok"):
        raise DienstFehler(str(d.get("grund") or "Der Server hat die Anmeldung abgelehnt."))
    try:
        server = X25519PublicKey.from_public_bytes(base64.b64decode(d["schluessel"]))
        k = _schluessel(privat.exchange(server), base64.b64decode(d["salz"]))
        pw = AESGCM(k).decrypt(base64.b64decode(d["iv"]), base64.b64decode(d["daten"]), nonce.encode("ascii"))
    except (KeyError, ValueError, TypeError) as e:
        raise DienstFehler(f"Antwort des Servers nicht lesbar ({type(e).__name__}).") from None
    except Exception:       # noqa: BLE001 – InvalidTag: verändert oder für einen anderen Platz
        raise DienstFehler("Antwort des Servers ist nicht für diesen Arbeitsplatz.") from None
    return pw.decode("utf-8")


def aufraeumen(ablage, nonce):
    for n in (f"anfrage_{nonce}.json", f"antwort_{nonce}.json"):
        try:
            (Path(ablage) / ORDNER / n).unlink(missing_ok=True)
        except OSError:
            continue


def am_server_anmelden(ablage, daten, seed, inhalt, kennung, warten_s=WARTEN_S, takt_s=0.5, jetzt=None):
    """Anfrage ablegen und auf die Antwort des Dienstes warten. Ergebnis: Einmal-Passwort für rl_entwickler.
    DienstFehler bei Ablehnung oder wenn der Dienst nicht antwortet."""
    if not ablage or not Path(ablage).is_dir():
        raise DienstFehler("Die Ablage des Servers ist von hier nicht erreichbar. Bitte die Zugangsdatei neu "
                           "einlesen oder die Freigabe prüfen.")
    nonce, privat = anfrage_ablegen(ablage, daten, seed, inhalt, kennung, jetzt)
    ende = time.monotonic() + warten_s
    try:
        while True:
            pw = antwort_lesen(ablage, nonce, privat)
            if pw is not None:
                return pw
            if time.monotonic() >= ende:
                raise DienstFehler("Der Server-Dienst hat nicht geantwortet. Läuft auf dem Server-Rechner "
                                   "„--server rechnen“?")
            time.sleep(takt_s)
    finally:
        aufraeumen(ablage, nonce)


# ------------------------------------------------------------------ Server-Dienst
def _antwort(o, nonce, werte):
    p = o / f"antwort_{nonce}.json"
    tmp = p.with_suffix(".neu")
    tmp.write_text(json.dumps(werte), encoding="utf-8")
    tmp.replace(p)


def _verschluesseln(pub_b64, pw, nonce):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    gegen = X25519PublicKey.from_public_bytes(base64.b64decode(pub_b64, validate=True))
    eigen = X25519PrivateKey.generate()
    salz, iv = secrets.token_bytes(16), secrets.token_bytes(12)
    k = _schluessel(eigen.exchange(gegen), salz)
    return dict(ok=True, schluessel=_b64(eigen.public_key().public_bytes(serialization.Encoding.Raw,
                                                                          serialization.PublicFormat.Raw)),
                salz=_b64(salz), iv=_b64(iv), daten=_b64(AESGCM(k).encrypt(iv, pw.encode("utf-8"),
                                                                            nonce.encode("ascii"))),
                gueltig_h=GUELTIG_H)


def login_freigeben(con, gueltig_bis):
    """Login rl_entwickler mit neuem Zufallspasswort und allen Rechten (als Verwalter). Ergebnis: Passwort."""
    from psycopg import sql

    from . import server_betrieb as sb
    from . import server_rechte
    pw = secrets.token_urlsafe(24)
    login = sb.benutzer_anlegen(con, KUERZEL, pw, sb.RECHT_VERWALTER, name="Entwickler (Ausweis)")
    server_rechte.alle_vergeben(con, login)
    con.execute(sql.SQL("ALTER ROLE {} VALID UNTIL {}").format(sql.Identifier(login),
                                                               sql.Literal(gueltig_bis.isoformat())))
    return pw


def bearbeiten(ablage, verbinden, kennung, umgebung="produktiv", schluessel=None, gesehen=None, jetzt=None,
               protokoll=None):
    """Offene Anfragen im Ordner _Zugang bearbeiten (Server-Dienst). verbinden() -> psycopg-Verbindung als
    Verwalter. gesehen: Menge benutzter Nonces (der Dienst behält sie). Ergebnis: Anzahl bearbeiteter Anfragen."""
    o = Path(ablage) / ORDNER
    if not o.is_dir():
        return 0
    n = 0
    jetzt = jetzt or datetime.datetime.now(datetime.timezone.utc)
    for p in sorted(o.glob("anfrage_*.json")):
        nonce = p.stem[len("anfrage_"):]
        if (o / f"antwort_{nonce}.json").exists():
            continue
        n += 1
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            a = d["anmeldung"]
            if str(a.get("nonce")) != nonce:
                raise aw.AusweisFehler("Anfrage passt nicht zu ihrem Dateinamen.")
            _, inhalt = aw.pruefen(d["ausweis"], schluessel, jetzt.date(), umgebung=umgebung, installation=kennung)
            aw.anfrage_pruefen(a, inhalt, kennung, jetzt, gesehen)
            with verbinden() as con:
                pw = login_freigeben(con, jetzt + datetime.timedelta(hours=GUELTIG_H))
            _antwort(o, nonce, _verschluesseln(a["antwort_schluessel"], pw, nonce))
            if protokoll:
                protokoll(f"Entwickler-Anmeldung {inhalt['ausweis_id']} freigegeben ({GUELTIG_H} h)")
        except (aw.AusweisFehler, KeyError, ValueError, TypeError) as e:
            _antwort(o, nonce, dict(ok=False, grund=str(e) or type(e).__name__))
            if protokoll:
                protokoll(f"Entwickler-Anmeldung abgelehnt: {e}")
        except OSError as e:
            if protokoll:
                protokoll(f"Entwickler-Anmeldung: Datei nicht lesbar ({e})")
    # Reste älter als 10 Minuten (Platz abgestürzt) wegräumen
    grenze = time.time() - 600
    for p in list(o.glob("anfrage_*.json")) + list(o.glob("antwort_*.json")):
        try:
            if p.stat().st_mtime < grenze:
                p.unlink()
        except OSError:
            continue
    return n


def server_kennung(con):
    """Kennung dieses Servers für Ausweis und Anfrage (Serverinfo „installation“, einmal zufällig vergeben)."""
    from . import server_betrieb as sb
    k = str(sb.info_lesen(con).get("installation") or "")
    if not k:
        k = secrets.token_hex(16)
        sb.info_setzen(con, installation=k)
    return k
