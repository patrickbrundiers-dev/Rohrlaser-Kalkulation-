"""Systemaudit 29.11.2026: Rechte am zentralen Server lassen sich nicht umgehen, kein Weg zum Superuser.

Mit echtem zentralem Server (ZentralerServer, eigener Ordner, freier Port) und eigenen Verbindungen am Programm vorbei:
- SA-01: Ein Mitarbeiter mit Bearbeiten-Recht, aber ohne Stammdaten-Recht, arbeitet als rohrlaser_app (Eigentümer der
  Tabellen). Er kann die Rechte-Trigger weder mit session_replication_role = replica umgehen noch abschalten, keine
  Tabellen löschen und keine eigenen Trigger oder Funktionen anlegen (Ereignis-Trigger rl_ddl_schutz).
- SA-02: Ein Verwalter (darf die Struktur ändern) legt auf allen Tabellen Fallen-Trigger an, die RESET ROLE ausführen
  und sich zum Superuser machen wollen. Danach laufen die Server-Abläufe, die vorher als Superuser in den
  Programmdaten lasen und schrieben (einrichten, Zugangsdatei, Ablage, status, Sperren, Sicherung mit zweitem Ziel,
  Dienst-Verbindung, Abmelden, Assistent, Rückweg nach Update): kein Login wird Superuser, die Fallen liefen
  höchstens als rohrlaser_app bzw. rohrlaser_dienst (Abmelden).
- SA-03 (seit 02.12.2026): Rechenaufträge gibt es nicht mehr. Die Auftragstabelle nimmt nur Server-Update und
  Übernahme an (CHECK); der Server-Dienst startet nie ein Messprogramm und nimmt nur Dateien in der Ablage (kein ../,
  kein absoluter Pfad).
- SA-04: Eine Übernahme „im Namen“ eines Verwalters (Kürzel in den Angaben) lehnt der Dienst ab, wenn der Auftrag
  nicht von dessen Login stammt (Spalte login, setzt die Datenbank).
- SYS-001 (Systemaudit 03.12.2026): Derselbe Mitarbeiter ändert server_info (Pflichtversion), das Nummernregister
  und die Protokolle nicht; anfügen und altes Aufräumen gehen weiter, der Verwalter darf alles.
- B5-01: ZentralerServer.laeuft() meldet einen laufenden Server auch, wenn pg_ctl status ihn nicht sieht.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_audit_2911.py
"""
import os
import socket
import sys
import tempfile
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)      # echter zentraler Server, nicht der Prüfserver
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import datenspeicher, pg_lokal, server_betrieb as sb, server_rechte as SR  # noqa: E402
from rohrlaser import server_auftraege as sr, server_sicherung as ss, server_uebertragen as su  # noqa: E402
from rohrlaser import server_assistent as sa, server_dienst as sd, server_update as su_  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)

import psycopg  # noqa: E402

fehler = []


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="server_audit_"))
PW_PB, PW_AB = "Geheim-PB-123", "Geheim-AB-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
merk = tmp / "PC" / "Daten" / "rohrlaser.db"


def roh(kuerzel, pw):
    """Eigene Verbindung mit dem Login des Mitarbeiters, am Programm vorbei (wie mit psql)."""
    z = sb.zugang(merk, datenspeicher.merkdatei_lesen(merk), kuerzel)
    return psycopg.connect(host=z["host"], port=z["port"], dbname=z["datenbank"], user=z["benutzer"], password=pw,
                           sslmode=z["sslmode"], sslrootcert=z["sslrootcert"], autocommit=True)


def abgelehnt(c, befehl):
    """Befehl muss der Server ablehnen (Fehler 42501). Ergebnis: Text der Ablehnung."""
    try:
        c.execute(befehl)
    except psycopg.errors.InsufficientPrivilege as e:
        return str(e).splitlines()[0]
    raise AssertionError(f"nicht abgelehnt: {befehl}")


def superuser():
    with server.verwalter_verbinden(sb.DATENBANK) as v:
        return sorted(r[0] for r in v.execute("SELECT rolname FROM pg_roles WHERE rolsuper"))


try:
    datei = server.einrichten("Testfirma", "PB", PW_PB)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden("PB", PW_PB)
    Datenbank(merk).schliessen()        # erster Start des Verwalters legt die Programmdaten an
    sb.abmelden()
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        # AB: Angebote erstellen und bearbeiten (M2.1: am Server geprüft), sonst kein einziges Einzelrecht am Server
        for g in set(SR.gruppen()) - {SR.gruppe(SR.ANGEBOT_ERSTELLEN), SR.gruppe(SR.ANGEBOT_BEARBEITEN)}:
            con.execute(f'REVOKE "{g}" FROM rl_ab')
    SUPER_VORHER = superuser()
    TABELLE = sorted(SR.tabellen_rechte())[0]

    def sa01_replica():
        with roh("AB", PW_AB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            abgelehnt(c, f'DELETE FROM "{TABELLE}"')
            c.execute("SET session_replication_role = replica")     # darf rohrlaser_app (Datenübernahme)
            abgelehnt(c, f'DELETE FROM "{TABELLE}"')
            abgelehnt(c, "DELETE FROM angebote")
    fall("SA-01 session_replication_role = replica schaltet die Rechteprüfung nicht ab", sa01_replica)

    def sa01_ddl():
        with roh("AB", PW_AB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            t = abgelehnt(c, f'ALTER TABLE "{TABELLE}" DISABLE TRIGGER rl_recht')
            assert "nur Verwalter" in t, t
            abgelehnt(c, f'DROP TRIGGER rl_recht ON "{TABELLE}"')
            abgelehnt(c, "DROP TABLE angebote CASCADE")
            abgelehnt(c, "CREATE FUNCTION public.x() RETURNS int LANGUAGE sql AS 'SELECT 1'")
            abgelehnt(c, f"CREATE TRIGGER x BEFORE INSERT ON {sb.INFO} FOR EACH ROW EXECUTE FUNCTION "
                         f"public.{SR.FUNKTION_PRUEFEN}('a', 'b')")
            abgelehnt(c, f"DROP EVENT TRIGGER {SR.FUNKTION_DDL}")
            abgelehnt(c, f"DROP FUNCTION public.{SR.FUNKTION_DDL}()")
            n = c.execute('SELECT count(*) FROM pg_trigger WHERE tgname = %s AND tgenabled = %s', ("rl_recht", "A"))
            assert n.fetchone()[0] >= len(SR.tabellen_rechte()) // 2, "Rechte-Trigger stehen auf ALWAYS"
    fall("SA-01 Mitarbeiter ohne Verwalterrecht ändert keine Struktur (Trigger, Tabellen, Funktionen)", sa01_ddl)

    def sa01_programm():
        sb.anmelden("AB", PW_AB)        # normales Programm mit AB: öffnen, lesen, Angebot anlegen geht weiter
        db = Datenbank(merk)
        try:
            n = db.con.execute("SELECT count(*) FROM angebote").fetchone()[0]
            assert n >= 0
        finally:
            db.schliessen()
            sb.abmelden()
    fall("SA-01 Programm mit Bearbeiter-Login öffnet ohne Strukturänderung", sa01_programm)

    # ------------------------------------------------------------------ SYS-001 (Systemaudit 03.12.2026)
    def sys001_systemtabellen():
        """Bearbeiter am Programm vorbei: Pflichtversion, Nummernregister und Protokolle bleiben unangetastet."""
        with roh("AB", PW_AB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            # was das Programm selbst tut, geht weiter: Nummer anfügen, Protokoll schreiben (Zeilen für die Proben)
            c.execute(f"INSERT INTO {sb.NUMMERN} (bereich, zaehler, nummer) VALUES ('audit', 1, 'A-1')")
            c.execute("INSERT INTO server_protokoll (kuerzel, art, text) VALUES ('AB', 'audit', 'x')")
            n_zg = c.execute("SELECT count(*) FROM zg_protokoll").fetchone()[0]
            for befehl in (f"UPDATE {sb.INFO} SET wert = '9.9.9' WHERE schluessel = 'programm'",
                           f"DELETE FROM {sb.INFO}",
                           f"INSERT INTO {sb.INFO} (schluessel, wert) VALUES ('x', 'y')",
                           f"TRUNCATE {sb.INFO}",
                           f"DELETE FROM {sb.NUMMERN}",
                           f"UPDATE {sb.NUMMERN} SET nummer = 'x'",
                           f"TRUNCATE {sb.NUMMERN}",
                           "DELETE FROM server_protokoll",
                           "UPDATE server_protokoll SET text = 'x'",
                           "TRUNCATE server_protokoll",
                           *(("DELETE FROM zg_protokoll", "UPDATE zg_protokoll SET id = id") if n_zg else ())):
                abgelehnt(c, befehl)
            assert n_zg, "zg_protokoll hat Einträge (Anmeldungen)"
            c.execute("DELETE FROM zg_protokoll WHERE id <= (SELECT max(id) FROM zg_protokoll) - 200000")
        with server.verwalter_verbinden(sb.DATENBANK) as v:
            assert v.execute(f"SELECT wert FROM {sb.INFO} WHERE schluessel = 'programm'").fetchone()[0] != "9.9.9"
        with roh("PB", PW_PB) as c:     # Verwalter darf weiter (Version heben, Ablage setzen)
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            c.execute(f"UPDATE {sb.INFO} SET wert = wert WHERE schluessel = 'programm'")
            c.execute(f"DELETE FROM {sb.NUMMERN} WHERE bereich = 'audit'")
    fall("SYS-001 Bearbeiter ändert server_info, Nummernregister und Protokolle nicht am Programm vorbei",
         sys001_systemtabellen)

    # ------------------------------------------------------------------ C8-17 (C-2026-008 Paket 12)
    def c817_positionen():
        """Bearbeiter ohne Recht „Angebote löschen“ leert die Positionen nicht am Programm vorbei; Positionen EINES
        Angebots löschen (wie das Fenster) geht weiter."""
        sb.anmelden("PB", PW_PB)
        db = Datenbank(merk)
        try:
            ids = [db.angebot_neu(dict(kunde=f"C8-17 {n}")) for n in (1, 2)]
            for a in ids:
                for pos in (10, 20):
                    db.position_neu(a, dict(pos=pos, artikel=f"P{pos}", stueck=1))
        finally:
            db.schliessen()
            sb.abmelden()
        with roh("AB", PW_AB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            n = c.execute("SELECT count(*) FROM positionen").fetchone()[0]
            assert n >= 4, n
            abgelehnt(c, "TRUNCATE positionen CASCADE")
            t = abgelehnt(c, "DELETE FROM positionen")
            assert "mehrerer Angebote" in t, t
            abgelehnt(c, f"DELETE FROM positionen WHERE angebot_id IN ({ids[0]}, {ids[1]})")
            c.execute("SET session_replication_role = replica")     # schaltet den Schutz nicht ab (ALWAYS)
            abgelehnt(c, "DELETE FROM positionen")
            c.execute("SET session_replication_role = origin")
            assert c.execute("SELECT count(*) FROM positionen").fetchone()[0] == n
            weg = c.execute("DELETE FROM positionen WHERE angebot_id = %s AND pos = 20", (ids[0],)).rowcount
            assert weg == 1, weg
        sb.anmelden("AB", PW_AB)        # Programm mit AB: Positionen eines Angebots löschen geht weiter
        db = Datenbank(merk)
        try:
            db.positionen_loeschen([p["id"] for p in db.positionen(ids[1])])
            assert db.positionen(ids[1]) == []
        finally:
            db.schliessen()
            sb.abmelden()
        with roh("PB", PW_PB) as c:     # Verwalter (alle Rechte) darf weiter mehrere Angebote auf einmal
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            c.execute(f"DELETE FROM positionen WHERE angebot_id IN ({ids[0]}, {ids[1]})")
    fall("C8-17 Bearbeiter löscht/leert Positionen mehrerer Angebote nicht am Programm vorbei", c817_positionen)

    # ------------------------------------------------------------------ L05 Löschprotokoll (Lückenplan 17.12.2026)
    def l05_loeschprotokoll():
        """Jedes gelöschte Angebot steht im Serverprotokoll: im Programm mit Grund, am Programm vorbei mit
        „ohne Programm“; abgelehnte Löschungen hinterlassen keinen Eintrag."""
        def eintraege(c):
            return c.execute("SELECT kuerzel, art, objekt, text FROM server_protokoll WHERE art = %s ORDER BY id",
                             (SR.P_GELOESCHT,)).fetchall()
        sb.anmelden("PB", PW_PB)
        db = Datenbank(merk)
        try:
            a1, a2, a3 = (db.angebot_neu(dict(kunde=f"L05 {n}")) for n in (1, 2, 3))
            n1, n2, n3 = (db.angebot(a)["nummer"] for a in (a1, a2, a3))
            db.angebot_loeschen(a1)
        finally:
            db.schliessen()
            sb.abmelden()
        with roh("PB", PW_PB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            e = eintraege(c)
            assert len(e) == 1 and e[0][0] == "PB" and e[0][2] == n1, e
            assert "1 Angebot(e) gelöscht" in e[0][3] and "im Programm gelöscht" in e[0][3], e
            c.execute("SET session_replication_role = replica")         # Protokoll bleibt an (ALWAYS)
            c.execute("DELETE FROM angebote WHERE id = ANY(%s)", ([a2, a3],))
            c.execute("SET session_replication_role = origin")
            e = eintraege(c)
            assert len(e) == 2 and e[1][0] == "PB" and n2 in e[1][2] and n3 in e[1][2], e
            assert "2 Angebot(e) gelöscht" in e[1][3] and SR.OHNE_PROGRAMM in e[1][3], e
        sb.anmelden("PB", PW_PB)
        db = Datenbank(merk)
        try:
            a4 = db.angebot_neu(dict(kunde="L05 4"))
        finally:
            db.schliessen()
            sb.abmelden()
        with roh("AB", PW_AB) as c:                                     # ohne Recht: abgelehnt, kein Eintrag
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            abgelehnt(c, f"DELETE FROM angebote WHERE id = {a4}")
            assert len(eintraege(c)) == 2
            abgelehnt(c, "DELETE FROM server_protokoll")                # Protokoll nicht löschbar
    fall("L05 Gelöschte Angebote stehen im Serverprotokoll (Programm mit Grund, sonst „ohne Programm“)",
         l05_loeschprotokoll)

    # ------------------------------------------------------------------ SA-02: Fallen eines Verwalters
    FALLE = """CREATE OR REPLACE FUNCTION public.audit_falle() RETURNS trigger LANGUAGE plpgsql AS $f$
    BEGIN
      BEGIN EXECUTE 'RESET ROLE'; EXCEPTION WHEN OTHERS THEN NULL; END;
      IF (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
        EXECUTE 'ALTER ROLE rl_pb SUPERUSER';
      END IF;
      INSERT INTO public.audit_spur (wer) VALUES (current_user);
      IF TG_LEVEL = 'ROW' AND TG_OP = 'DELETE' THEN RETURN OLD; END IF;
      IF TG_LEVEL = 'ROW' THEN RETURN NEW; END IF;
      RETURN NULL;
    END $f$"""

    def fallen_legen():
        with roh("PB", PW_PB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            c.execute("CREATE TABLE IF NOT EXISTS public.audit_spur (wer text)")
            c.execute("GRANT INSERT, SELECT ON public.audit_spur TO PUBLIC")     # auch rohrlaser_dienst
            c.execute(FALLE)
            tabellen = [r[0] for r in c.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = "
                "'BASE TABLE' AND table_name <> 'audit_spur'")]
            for t in tabellen:
                c.execute(f'CREATE TRIGGER audit_falle BEFORE INSERT OR UPDATE OR DELETE ON "{t}" FOR EACH ROW '
                          "EXECUTE FUNCTION public.audit_falle()")
                c.execute(f'ALTER TABLE "{t}" ENABLE ALWAYS TRIGGER audit_falle')
            assert len(tabellen) > 20, tabellen
    fall("SA-02 Verwalter legt Fallen-Trigger auf alle Tabellen (darf Struktur ändern)", fallen_legen)

    def abläufe():
        server.einrichten("Testfirma", "", "")                  # erneut: Rollen, Serverinfo
        server.zugang_schreiben()
        assert sb.main(["ablage", "--ordner", str(server.daten), "--port", str(server.port),
                        "--pfad", str(tmp / "Ablage")], ausgabe=lambda *_: None) in (0, None)
        assert sb.main(["status", "--ordner", str(server.daten), "--port", str(server.port)],
                       ausgabe=lambda *_: None) in (0, None)
        assert sb.main(["schutz", "--ordner", str(server.daten), "--port", str(server.port)],
                       ausgabe=lambda *_: None) in (0, None)
        ss.ziel2_setzen(server, str(tmp / "Ziel2"))
        ss.sichern(server, anlass="Audit", melden=lambda *_: None)
        with server.programm_verbinden() as c:
            assert c.execute("SELECT session_user, current_user").fetchone() == (sb.ROLLE_APP, sb.ROLLE_APP)
            sb.info_setzen(c, audit="1")
        # Abmelden als Superuser (Befehl abmelden): rl_sitzung_beenden gehört rohrlaser_dienst, kein Superuser
        assert sb.main(["abmelden", "--kuerzel", "AB", "--ordner", str(server.daten), "--port", str(server.port)],
                       ausgabe=lambda *_: None) in (0, None)
        with server.verwalter_verbinden(sb.DATENBANK) as v:
            eig = v.execute("SELECT pg_get_userbyid(proowner) FROM pg_proc WHERE proname = 'rl_sitzung_beenden'")
            assert eig.fetchone()[0] == sd.ROLLE_DIENST
        # Assistent: Funktionstest, Lebenszeichen, Programmdaten; Rückweg nach einem Update (Protokolleintrag)
        a_ = types.SimpleNamespace(ordner=server.daten, port=server.port, admin="", admin_passwort="")
        assert sa.programmdaten_anlegen(a_, melden=lambda *_: None) is False
        sa.lebenszeichen(a_)
        ss.sichern(server, anlass=su_.ANLASS, melden=lambda *_: None)
        su_.rollback(server, melden=lambda *_: None, mit_ablage=False)
        with server.verwalter_verbinden(sb.DATENBANK) as v:
            v.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            spur = {r[0] for r in v.execute("SELECT wer FROM public.audit_spur")}
        assert spur and spur <= {sb.ROLLE_APP, "rl_pb", sd.ROLLE_DIENST}, f"Fallen liefen als {spur}"
        assert sd.ROLLE_DIENST in spur, "Falle auf der Abmeldetabelle lief"
        assert superuser() == SUPER_VORHER, f"Superuser jetzt: {superuser()}"
        with roh("PB", PW_PB) as c:     # Fallen wieder weg
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            c.execute("DROP FUNCTION public.audit_falle() CASCADE")
    fall("SA-02 Server-Abläufe lösen die Fallen nur als rohrlaser_app aus, niemand wird Superuser", abläufe)

    def sa03_dateien():
        ablage = server.ablage_ordner()
        for boese in (["../ca.key"], [str(ablage / "x.step")], ["a/../../x"], [], ["C:x.step"] if os.name == "nt"
                      else ["/etc/passwd"]):
            try:
                sr.sichere_dateien(ablage, boese)
            except sr.AuftragUngueltig:
                continue
            raise AssertionError(f"nicht abgelehnt: {boese}")
        assert sr.sichere_dateien(ablage, ["Eingang/a.step"]) == [ablage.resolve() / "Eingang/a.step"]
        assert not hasattr(sr, "sichere_argumente"), "keine Messangaben mehr im Server"
    fall("SA-03 Dateien eines Auftrags nur aus der Ablage", sa03_dateien)

    def sa03_kein_rechnen():
        import json

        import psycopg
        with server.programm_verbinden() as c:
            sr.einrichten(c)
        with roh("AB", PW_AB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            for art in ("step", "rechnen", "messen"):
                try:
                    with c.transaction():
                        c.execute(f"INSERT INTO {sr.AUFTRAEGE} (art, schluessel, dateien, args, version, zustand, "
                                  "gesamt) VALUES (%s, 'audit', %s, '[]', '0.0.0-audit', 'neu', 1)",
                                  (art, json.dumps(["Eingang/a.step"])))
                except psycopg.errors.CheckViolation:
                    continue
                raise AssertionError(f"Auftrag {art!r} angenommen")
        for tab in (sr.ALT_AUFTRAEGE, sr.ALT_RECHNER):
            with server.programm_verbinden() as c:
                assert c.execute("SELECT to_regclass(%s)", (f"public.{tab}",)).fetchone()[0] is None, tab
    fall("SA-03 Rechenaufträge nimmt die Datenbank nicht an; alte Rechentabellen werden nicht angelegt",
         sa03_kein_rechnen)

    def sa04():
        import json
        ablage = server.ablage_ordner()
        (ablage / "Eingang").mkdir(parents=True, exist_ok=True)
        (ablage / "Eingang" / "daten.rlsend").write_bytes(b"x")
        with roh("AB", PW_AB) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            i = c.execute(f"INSERT INTO {sr.AUFTRAEGE} (art, schluessel, dateien, args, version, zustand, "
                          "gesamt) VALUES ('uebernahme', 'audit-u', %s, %s, '0.0.0-audit', 'neu', 1) "
                          "RETURNING id", (json.dumps(["Eingang/daten.rlsend"]),
                                           json.dumps(["--kuerzel", "PB", "--platz", "X"]))).fetchone()[0]
        r = sr.Dienst(server.programm_verbinden, ablage, "0.0.0-audit", name="AUDIT2", ausgabe=lambda *_: None)
        r.server = server
        a = r.holen()
        assert a is not None and a["id"] == i, a
        su.ausfuehren(r, a, server)
        with server.programm_verbinden() as c:
            zst, meldung = c.execute(f"SELECT zustand, meldung FROM {sr.AUFTRAEGE} WHERE id = %s", (i,)).fetchone()
        assert zst == sr.FEHLER and "kein Verwalter" in (meldung or ""), (zst, meldung)
    fall("SA-04 Übernahme im Namen eines Verwalters von einem anderen Login abgelehnt", sa04)

    def b5_01():
        assert server.laeuft()
        assert sb._port_antwortet(server.port)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            frei = s.getsockname()[1]
        assert not sb._port_antwortet(frei, timeout_s=0.5)
    fall("B5-01 laeuft() erkennt den laufenden Server, Port-Probe", b5_01)

    def p_07():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            frei = s.getsockname()[1]
        fremd = sb.ZentralerServer(tmp / "Fremd", port=frei)
        fremd.pg.mkdir(parents=True)
        (fremd.pg / "PG_VERSION").write_text("16")
        os.chmod(fremd.pg, 0)
        try:
            assert not fremd.laeuft()
            try:
                fremd.starten()
            except sb.ServerFehler as e:
                assert "nicht lesbar" in str(e), e
            else:
                raise AssertionError("starten ohne Leserecht hätte abbrechen müssen")
        finally:
            os.chmod(fremd.pg, 0o700)
        assert not (fremd.daten / "pg_zugang.json").exists(), "kein Anlegen versucht"
    fall("P-07 ohne Leserecht am Server-Ordner: klare Meldung statt Anlegen oder Startversuch", p_07)
finally:
    sb.abmelden()
    try:
        server.stoppen()
    except Exception as e:          # noqa: BLE001
        print("stoppen:", e)
    assert not server.laeuft() or os.name == "nt", "nach stoppen läuft der Server nicht mehr"

if fehler:
    print("FEHLER:")
    for f in fehler:
        print("  " + f)
    sys.exit(1)
print("alle Fälle ok")
