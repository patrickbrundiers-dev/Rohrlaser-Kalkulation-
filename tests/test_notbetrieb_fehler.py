"""Notbetrieb-Rückübertragung mit Fehlern an jedem Schritt (A-2026-010, Befund A9-14, Plan Paket 3).

Ergänzt tests/test_notbetrieb.py (dort: Konflikte, SYS-013 Abbruch nach neuem Angebot, SYS-014 Kollege dazwischen).
Hier bricht notbetrieb.uebertragen an je einer Stelle ab; danach läuft dieselbe Übertragung ohne Fehler erneut.
Geprüft wird nach jeder Wiederholung:
- jede Notbetriebs-Fassung steht genau einmal am Server (nichts doppelt, nichts verloren),
- keine vorläufige Nummer am Server, Fassungsfamilie bleibt zusammen,
- die Wiederholung meldet keinen Konflikt und keine Abweichung, nichts bleibt offen.

Abbruchstellen: endgültige Nummer vom Server, Ablage der Server-Fassung (Platte voll), Schreiben in die
Serverdatenbank, Merken des Zustands nach dem Schreiben, Meldung an die Kollegen am Ende, Server fällt mitten im
Schreiben aus.

Nur Tests, keine Programmänderung. Als root oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_notbetrieb_fehler.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)      # echter zentraler Server, nicht der Prüfserver
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import notbetrieb as nb  # noqa: E402


def ok(text):
    print("OK     " + text)


if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
from rohrlaser import datenspeicher, nummern, pg_lokal, server_betrieb as sb, server_uebernahme, teilen  # noqa: E402

try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)
from rohrlaser.datenbank import Datenbank  # noqa: E402


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Abbruch(Exception):
    pass


def einmal(modul, name, vorher=None, bedingung=None):
    """modul.name bricht beim ersten passenden Aufruf ab (vorher(*a) läuft davor, z. B. Server stoppen)."""
    echt = getattr(modul, name)
    stand = dict(ausgeloest=False)

    def ersatz(*a, **k):
        if not stand["ausgeloest"] and (bedingung is None or bedingung(*a, **k)):
            stand["ausgeloest"] = True
            if vorher is not None:
                return vorher(echt, *a, **k)
            raise Abbruch(f"{name}: Abbruch simuliert")
        return echt(*a, **k)
    setattr(modul, name, ersatz)
    return echt, stand


SCHRITTE = ["nummer", "ablage", "einsetzen", "zustand", "melden", "server_weg"]

tmp = Path(tempfile.mkdtemp())
PW_AB = "Geheim-AB-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []
try:
    zdatei = server.einrichten("Testfirma", "PB", "Geheim-PB-123")
    z = sb.zugangsdatei_lesen(zdatei)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"          # Verwalter richtet die Daten am Server ein
    merk1 = tmp / "Platz1" / "Daten" / "rohrlaser.db"
    merk1.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk1, z, adresse="127.0.0.1")
    sb.anmelden("PB", "Geheim-PB-123")
    Datenbank(merk1).schliessen()
    sb.abmelden()
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ZWEI"
    daten = tmp / "Platz2" / "Daten"
    merk = daten / "rohrlaser.db"
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, z, adresse="127.0.0.1")
    sb.anmelden("AB", PW_AB)
    db = Datenbank(merk)
    offen.append(db)
    nr = {}
    for s in SCHRITTE:              # je Abbruchstelle ein eigenes Angebot, das offline geändert wird
        i = db.angebot_neu(dict(kunde=f"Kunde {s}", nummer=nummern.neue_nummer(db), bearbeiter="AB"))
        nr[s] = db.angebot(i)["nummer"]
    vorb = nb.spiegel_vorbereiten(db)
    nb.spiegel_schreiben(daten, vorb)
    db.schliessen()
    offen.remove(db)
    sb.abmelden()

    server.stoppen()
    nb.anlegen(daten, "AB", "PC-ZWEI")
    nbdb = nb.oeffnen(daten)
    offen.append(nbdb)
    server.starten()
    sb.anmelden("AB", PW_AB)
    db = Datenbank(merk)
    offen.append(db)
    anzahl_vorher = len(db.angebote())

    def offline_aendern(schritt):
        """Bestehendes Angebot ändern und ein neues mit vorläufiger Nummer samt Fassung anlegen."""
        with nbdb.con:
            nbdb.con.execute("UPDATE angebote SET kunde=? WHERE nummer=?", (f"Kunde {schritt} offline", nr[schritt]))
        vorl = nummern.neue_nummer(nbdb)
        assert nummern.vorlaeufig(vorl), vorl
        n = nbdb.angebot_neu(dict(kunde=f"Neu {schritt}", nummer=vorl, bearbeiter="AB"))
        f = nbdb.angebot_fassung(n)
        with nbdb.con:
            nbdb.con.execute("UPDATE angebote SET kunde=? WHERE id=?", (f"Neu {schritt} Fassung 2", f))
        return 3                    # geändert + neu + Fassung

    def pruefen(schritt, b):
        assert b["fertig"] and not b["konflikt"] and not b["fehler"], (schritt, b)
        assert nb.offen(nbdb) == 0, (schritt, nb.aenderungen(nbdb))
        db.con.execute("SELECT 1").fetchone()
        am_server = db.angebote()
        kunden = [a["kunde"] for a in am_server]
        for a in nbdb.angebote():   # jede Notbetriebs-Fassung genau einmal am Server
            assert kunden.count(a["kunde"]) == 1, (schritt, a["kunde"], kunden.count(a["kunde"]))
        assert not any(nummern.vorlaeufig(a["nummer"]) for a in am_server), (schritt, [a["nummer"] for a in am_server])
        assert not any(nummern.vorlaeufig(a["nummer"]) for a in nbdb.angebote()), schritt
        grund = db.con.execute("SELECT nummer FROM angebote WHERE kunde=?", (f"Neu {schritt}",)).fetchone()[0]
        fam = db.con.execute("SELECT nummer, fassung_basis FROM angebote WHERE kunde=?",
                             (f"Neu {schritt} Fassung 2",)).fetchone()
        assert fam == (grund + "-2", grund), (schritt, grund, fam)
        a = {x["nummer"]: x for x in am_server}[nr[schritt]]
        assert a["kunde"] == f"Kunde {schritt} offline", (schritt, a["kunde"])

    def server_weg(echt, *a, **k):
        server.stoppen("immediate")
        return echt(*a, **k)

    erwartet = anzahl_vorher
    ergebnisse = []
    for schritt in SCHRITTE:
        erwartet += offline_aendern(schritt) - 1          # die Änderung ersetzt, neu + Fassung kommen dazu
        if schritt == "nummer":
            echt, stand = einmal(nummern, "endgueltig", bedingung=lambda d, **k: k.get("quelle") is not None)
            ziel = (nummern, "endgueltig")
        elif schritt == "ablage":
            echt, stand = einmal(nb, "_ablegen", vorher=lambda e, *a, **k: (_ for _ in ()).throw(
                OSError(28, "Kein Platz auf dem Gerät")))
            ziel = (nb, "_ablegen")
        elif schritt == "einsetzen":
            echt, stand = einmal(teilen, "angebot_einsetzen")
            ziel = (teilen, "angebot_einsetzen")
        elif schritt == "zustand":
            echt, stand = einmal(nb, "_zustand_schreiben", bedingung=lambda d, zz: any(
                v for u, v in zz.get("uebertragen", {}).items() if u not in gemerkt))
            ziel = (nb, "_zustand_schreiben")
        elif schritt == "melden":
            echt, stand = einmal(server_uebernahme, "_neu_laden_melden")
            ziel = (server_uebernahme, "_neu_laden_melden")
        else:
            echt, stand = einmal(teilen, "angebot_einsetzen", vorher=server_weg)
            ziel = (teilen, "angebot_einsetzen")
        gemerkt = set((nb.zustand(daten) or {}).get("uebertragen", {}))
        try:
            nb.uebertragen(daten, nbdb, db)
            raise AssertionError(f"{schritt}: kein Abbruch")
        except AssertionError:
            raise
        except Exception as e:  # noqa: BLE001 - jede Art Abbruch zählt
            fehler = type(e).__name__
        finally:
            setattr(*ziel, echt)
        assert stand["ausgeloest"], schritt
        if schritt == "server_weg":
            server.starten()
        db.con.execute("SELECT 1").fetchone()             # Lesen baut eine abgebrochene Verbindung neu auf
        b = nb.uebertragen(daten, nbdb, db)
        pruefen(schritt, b)
        assert len(db.angebote()) == erwartet, (schritt, len(db.angebote()), erwartet)
        b2 = nb.uebertragen(daten, nbdb, db)              # noch einmal: nichts mehr zu tun
        assert not b2["neu"] and not b2["ersetzt"] and b2["fertig"], (schritt, b2)
        assert len(db.angebote()) == erwartet, schritt
        ergebnisse.append(f"{schritt} ({fehler})")
    ok("Abbruch an jeder Stelle der Rückübertragung, danach Wiederholung: jede Notbetriebs-Fassung genau einmal am "
       "Server, keine vorläufige Nummer, Fassungsfamilie zusammen, kein Konflikt, nichts offen – "
       + ", ".join(ergebnisse))
finally:
    for d in offen:
        try:
            d.schliessen()
        except Exception:       # noqa: BLE001
            pass
    sb.abmelden()
    datenspeicher.alle_stoppen()
    try:
        server.stoppen()
    except Exception:       # noqa: BLE001
        pass
print("Notbetrieb mit Fehlern: alle Prüfungen bestanden")
