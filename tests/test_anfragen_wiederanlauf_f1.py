"""C-2026-003 F-1 (03.12.2026): Wiederanlauf beim Anlegen einer Anfrage-Akte, jeder Zwischenzustand.
Vorher: _fertigstellen benannte erst kopf.json, dann Dateien um. Ein Absturz dazwischen hinterließ einen
Vorbereitungsordner ohne Kopf, den eingang_aufraeumen nach ALT_STD samt Originaldateien löschte.

Jeder Absturz wird echt nachgestellt: ein Kindprozess legt die Akte an und endet an der Absturzstelle mit os._exit
(kein except, kein finally, die Datenbank rollt eine offene Transaktion selbst zurück). Danach räumt der Test auf
und legt dieselbe Mail erneut an (wie der nächste Outlook-Abruf). Jeder Fall prüft für die Ordnerablage und die
Datenbankablage (PostgreSQL): genau eine Akte je Mail, alle Dateien vollständig mit richtiger Prüfsumme, genau ein
Ereignis „eingegangen“, keine verwaisten Doppel-Schlüssel, kein Vorbereitungsordner und keine Sperre übrig, nichts
gelöscht, was nicht geprüft in der Akte liegt.

- F1 Absturz vor dem Kopf: nicht zugeordnet, nach ALT_STD nach _eingang_rest (nicht gelöscht), Mail neu angelegt.
- F2 Absturz direkt nach dem Kopf (vor jedem Umbenennen), dazu der Zustand der alten Version (Kopf schon in der
  Akte, Dateien noch im Vorbereitungsordner, ohne ziel.json): Zuordnung über die Kennung, Dateien nachgebracht.
- F3 Absturz während bzw. nach den Dateien (ganzer Ordner umbenannt; Datei für Datei halb verschoben; in der
  Datenbank zusätzlich ein Nachtrag mit gleichem Dateinamen dazwischen: freier Name, Kopf nachgetragen).
- F4 Absturz vor dem Entfernen des Vorbereitungsordners.
- F5 eingang_aufraeumen mehrfach hintereinander (auch nach ALT_STD): ein Ergebnis, danach nichts mehr.
- F6 zwei Arbeitsplätze räumen gleichzeitig auf (mehrere abgebrochene Anlagen): jede Akte genau einmal fertig.
- F7 beschädigte bzw. widersprüchliche Angaben: Befund (diagnose.txt, Protokoll), nichts gelöscht, auch nicht nach
  ALT_STD; die Akten bleiben unverändert.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_wiederanlauf_f1.py
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_db as adb  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

JETZT = datetime.datetime(2026, 12, 3, 8, 0)
KOPF = dict(quelle="outlook", betreff="Anfrage Halter", absender="einkauf@kunde.example", eingang=JETZT, kurz="x")
INHALT = {"teil.step": "ISO-10303-21; A " * 50, "zeichnung.pdf": "%PDF-1.4 x" * 30, "liste.csv": "Pos;Menge\n1;5\n"}


def ok(t):
    print("OK    ", t)


def quellen(tmp):
    q = tmp / "quelle"
    q.mkdir(exist_ok=True)
    for n, t in INHALT.items():
        (q / n).write_text(t, encoding="utf-8")
    return [q / n for n in INHALT]


def ablage(art, wurzel, db, kuerzel="PB", platz="P1"):
    if art == "ordner":
        return ak.OrdnerAblage(wurzel, kuerzel, platz=platz)
    con = db.con.zweite()
    adb.einrichten(con)
    return adb.DbAblage(wurzel, kuerzel, platz=platz, con=con)


# ------------------------------------------------------------------ Kindprozess: anlegen und an der Stelle abstürzen
def kind(art, punkt, wurzel, dbpfad, schluessel, quelle):
    db = Datenbank(Path(dbpfad)) if art == "datenbank" else None
    abl = ablage(art, Path(wurzel), db, "KI", "PK")
    klasse = type(abl)
    weg = lambda *a, **k: os._exit(9)       # noqa: E731
    if punkt == "vor_kopf":
        echt = ak._json_schreiben

        def schreiben(pfad, daten):
            if pfad.name == ak.KOPF and pfad.parent.parent.name == ak.EINGANG:
                os._exit(9)
            echt(pfad, daten)
        ak._json_schreiben = schreiben
    elif punkt == "nach_kopf":
        klasse._fertigstellen = weg
    elif punkt == "nach_dateien":
        klasse._dateien_pruefen = staticmethod(weg)
    elif punkt == "vor_leeren":
        klasse._eingang_leeren = staticmethod(weg)
    elif punkt == "mitten_dateien":
        echt_rename, echt_replace, n = Path.rename, os.replace, [0]

        def rename(selbst, ziel):
            if selbst.name == ak.DATEIEN and selbst.parent.parent.name == ak.EINGANG:
                raise PermissionError("Virenscanner hält den Ordner")       # zwingt Datei-für-Datei
            return echt_rename(selbst, ziel)

        def replace(a, b):
            if ak.EINGANG in str(a) and ak.DATEIEN in Path(a).parts:
                n[0] += 1
                if n[0] == 2:
                    os._exit(9)
            return echt_replace(a, b)
        Path.rename = rename
        ak.os.replace = replace
    abl.anlegen(KOPF, [Path(quelle) / n for n in INHALT], schluessel, jetzt=JETZT)
    os._exit(0)


def absturz(art, punkt, wurzel, db, tmp, schluessel):
    r = subprocess.run([sys.executable, __file__, "kind", art, punkt, str(wurzel), str(db.pfad), schluessel,
                        str(tmp / "quelle")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 9, (punkt, r.returncode, r.stdout, r.stderr)


# ------------------------------------------------------------------ Prüfen
def altern(abl, minuten):
    """Alles im Vorbereitungsbereich und die Reservierungen um minuten älter machen (statt zu warten)."""
    t = time.time() - minuten * 60
    for d in (abl.wurzel / ak.EINGANG, abl.wurzel / ak.SCHLUESSEL):
        if d.exists():
            for p in d.iterdir():
                os.utime(p, (t, t))


def eingang(abl):
    e = abl.wurzel / ak.EINGANG
    return sorted(p.name for p in e.iterdir()) if e.exists() else []


def pruefen(abl, schluessel, sha, akten=None):
    """genau eine Akte je Schlüssel, Dateien vollständig mit Prüfsumme, ein Eingangsereignis, keine verwaisten
    Schlüssel, kein Vorbereitungsordner/keine Sperre übrig."""
    alle = abl.alle()
    assert len(alle) == (akten or len(schluessel)), [a.nr for a in alle]
    for s in schluessel:
        nr = abl.schluessel_akte(s)
        a = abl.lesen(nr) if nr else None
        assert a is not None and a.kopf["schluessel"] == s, (s, nr)
        assert [e["aktion"] for e in a.verlauf].count(ak.EINGEGANGEN) == 1, a.verlauf
        da = {}
        for d in a.dateien():
            assert d["pfad"].is_file() and ak.pruefsumme(d["pfad"]) == d["sha256"], d
            da[d["sha256"]] = d["name"]
        assert set(sha) <= set(da), (sha, da)
    if isinstance(abl, adb.DbAblage):
        zeilen = abl.con().execute(f"SELECT schluessel, nr FROM {adb.SCHLUESSEL}").fetchall()
        assert all(nr and abl.lesen(nr) is not None for _s, nr in zeilen), zeilen
    else:
        for f in (abl.wurzel / ak.SCHLUESSEL).glob("*.akte"):
            nr = f.read_text(encoding="utf-8").strip()
            assert ak.NUMMER.match(nr) and abl.lesen(nr) is not None, (f.name, nr)
    assert eingang(abl) == [], eingang(abl)


def neu(abl, quelle, schluessel):
    return abl.anlegen(KOPF, quelle, schluessel, jetzt=JETZT)


def leeren(db):
    con = db.con.zweite()
    adb.einrichten(con)
    for t in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN):
        with con:
            con.execute(f"DELETE FROM {t}")


def main():
    tmp = Path(tempfile.mkdtemp())
    db = Datenbank(tmp / "rohrlaser.db")
    if db.con.art != "postgres":
        print("Übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
        return
    q = quellen(tmp)
    sha = [ak.pruefsumme(p) for p in q]
    befunde = []
    from rohrlaser import protokoll
    protokoll.warnung = lambda text: befunde.append(text)
    arten = ("ordner", "datenbank")

    def frisch(art, name):
        if art == "datenbank":
            leeren(db)
        return ablage(art, tmp / f"{art}_{name}", db)

    # -------------------------------------------------------------- F1 Absturz vor dem Kopf
    for art in arten:
        abl = frisch(art, "f1")
        absturz(art, "vor_kopf", abl.wurzel, db, tmp, "mid-1")
        assert abl.alle() == [] and len(eingang(abl)) == 2            # Ordner + Sperre des toten Prozesses
        st = abl.wurzel / ak.EINGANG / [n for n in eingang(abl) if not n.endswith(".sperre")][0]
        assert (st / ak.ZIEL).is_file() and not (st / ak.KOPF).exists()
        altern(abl, ak.AUFRAEUMEN_MIN + 1)
        assert abl.eingang_aufraeumen() == 0 and st.is_dir()          # jünger als ALT_STD: bleibt stehen
        altern(abl, ak.ALT_STD * 60 + 1)
        assert abl.eingang_aufraeumen() == 0 and not st.exists()
        rest = abl.wurzel / ak.EINGANG_REST / st.name
        assert (rest / "grund.txt").is_file()                          # nicht gelöscht, beiseitegelegt
        assert sorted(ak.pruefsumme(p) for p in (rest / ak.DATEIEN).iterdir() if p.is_file()) == sorted(sha)
        a, n = neu(abl, q, "mid-1")                                    # nächster Abruf: sofort neu angelegt
        assert n
        pruefen(abl, ["mid-1"], sha)
    ok("F1 Absturz vor dem Kopf: keiner Akte zugeordnet, nach ALT_STD nach _eingang_rest (nichts gelöscht), "
       "Reservierung frei, nächster Abruf legt genau eine Akte an (Ordner + Datenbank)")

    # -------------------------------------------------------------- F2 Absturz direkt nach dem Kopf
    for art in arten:
        abl = frisch(art, "f2")
        absturz(art, "nach_kopf", abl.wurzel, db, tmp, "mid-2")
        altern(abl, ak.AUFRAEUMEN_MIN + 1)
        assert abl.eingang_aufraeumen() == 1
        a, n = neu(abl, q, "mid-2")
        assert not n
        pruefen(abl, ["mid-2"], sha)
        # Zustand der alten Version: Kopf schon in der Akte, Dateien noch im Vorbereitungsordner, kein ziel.json,
        # kein Kopf im Vorbereitungsordner (das hat eingang_aufraeumen bisher nach ALT_STD gelöscht)
        abl = frisch(art, "f2alt")
        a, _ = neu(abl, q, "mid-2b")
        st = abl.wurzel / ak.EINGANG / a.kopf["eingang_id"]
        st.mkdir(parents=True)
        shutil.move(str(a.pfad / ak.DATEIEN), str(st / ak.DATEIEN))
        altern(abl, ak.ALT_STD * 60 + 1)
        assert abl.eingang_aufraeumen() == 1
        pruefen(abl, ["mid-2b"], sha)
    ok("F2 Absturz direkt nach dem Kopf, dazu der Abbruchzustand der alten Version (Kopf in der Akte, Dateien im "
       "Vorbereitungsordner ohne Angaben): Zuordnung über die Kennung, Dateien nachgebracht, nichts gelöscht")

    # -------------------------------------------------------------- F3 Absturz während bzw. nach den Dateien
    for art in arten:
        for punkt in ("nach_dateien", "mitten_dateien"):
            abl = frisch(art, f"f3{punkt}")
            absturz(art, punkt, abl.wurzel, db, tmp, "mid-3")
            altern(abl, ak.AUFRAEUMEN_MIN + 1)
            assert abl.eingang_aufraeumen() == 1, punkt
            pruefen(abl, ["mid-3"], sha)
            assert not neu(abl, q, "mid-3")[1]
    # Datenbank: Akte ist sichtbar, bevor die Dateien da sind; ein Nachtrag mit gleichem Dateinamen kommt dazwischen
    abl = frisch("datenbank", "f3nachtrag")
    absturz("datenbank", "mitten_dateien", abl.wurzel, db, tmp, "mid-3n")
    a = abl.lesen(abl.schluessel_akte("mid-3n"))
    anders = tmp / "nachtrag" / "zeichnung.pdf"
    anders.parent.mkdir(exist_ok=True)
    anders.write_text("%PDF-1.4 Revision B", encoding="utf-8")
    abl.dateien_dazu(a, [anders], jetzt=JETZT)          # Sperre des toten Prozesses ist jung: kommt zuerst an
    altern(abl, ak.AUFRAEUMEN_MIN + 1)
    # Codex #786: zweiter Abbruch nach dem Verschieben unter freiem Namen, bevor der Kopf umgestellt ist
    echt_umbenennen = abl._kopf_umbenennen

    def weg(*a, **k):
        raise OSError("Netz weg vor dem Kopf")
    abl._kopf_umbenennen = weg
    try:
        abl.eingang_aufraeumen()
    except OSError:
        pass
    abl._kopf_umbenennen = echt_umbenennen
    assert eingang(abl), "Vorbereitung muss nach dem Abbruch stehen bleiben"
    altern(abl, ak.AUFRAEUMEN_MIN + 1)
    assert abl.eingang_aufraeumen() == 1
    pruefen(abl, ["mid-3n"], sha + [ak.pruefsumme(anders)])
    a = abl.lesen(a.nr)
    namen = sorted(d["name"] for d in a.dateien())
    assert namen == ["liste.csv", "teil.step", "zeichnung (2).pdf", "zeichnung.pdf"], namen
    ok("F3 Absturz nach dem Umbenennen der Dateien bzw. mitten im Datei-für-Datei-Verschieben: fertiggestellt mit "
       "Prüfsumme; Datenbank: Nachtrag mit gleichem Namen dazwischen bekommt keinen Konflikt (freier Name im Kopf, auch nach "
       "erneutem Abbruch vor dem Umstellen des Kopfs)")

    # -------------------------------------------------------------- F4 Absturz vor dem Entfernen des Vorbereitungsordners
    for art in arten:
        abl = frisch(art, "f4")
        absturz(art, "vor_leeren", abl.wurzel, db, tmp, "mid-4")
        assert len(abl.alle()) == 1                                    # Akte steht schon vollständig
        altern(abl, ak.AUFRAEUMEN_MIN + 1)
        assert abl.eingang_aufraeumen() == 1
        pruefen(abl, ["mid-4"], sha)
    ok("F4 Absturz vor dem Entfernen des Vorbereitungsordners: Akte vollständig, Rest geprüft entfernt")

    # -------------------------------------------------------------- F5 mehrfach aufräumen
    for art in arten:
        abl = frisch(art, "f5")
        absturz(art, "nach_dateien", abl.wurzel, db, tmp, "mid-5")
        altern(abl, ak.AUFRAEUMEN_MIN + 1)
        assert [abl.eingang_aufraeumen() for _ in range(3)] == [1, 0, 0]
        altern(abl, ak.ALT_STD * 60 + 1)
        assert abl.eingang_aufraeumen() == 0
        pruefen(abl, ["mid-5"], sha)
        assert not (abl.wurzel / ak.EINGANG_REST).exists()
    ok("F5 eingang_aufraeumen mehrfach (auch nach ALT_STD): einmal fertiggestellt, danach keine Wirkung")

    # -------------------------------------------------------------- F6 zwei Plätze räumen gleichzeitig auf
    for art in arten:
        abl = frisch(art, "f6")
        punkte = ["nach_kopf", "nach_dateien", "mitten_dateien", "vor_leeren", "nach_kopf", "mitten_dateien"]
        schl = [f"mid-6-{i}" for i in range(len(punkte))]
        for p, s in zip(punkte, schl):
            absturz(art, p, abl.wurzel, db, tmp, s)
        altern(abl, ak.AUFRAEUMEN_MIN + 1)
        plaetze = [ablage(art, abl.wurzel, db, k, p) for k, p in (("AA", "PA"), ("BB", "PB"))]
        for runde in range(3):
            start, erg, fehl = threading.Barrier(2), [], []

            def los(pl):
                try:
                    start.wait()
                    erg.append(pl.eingang_aufraeumen())
                except Exception as e:      # noqa: BLE001
                    fehl.append(e)
            faeden = [threading.Thread(target=los, args=(pl,)) for pl in plaetze]
            for f in faeden:
                f.start()
            for f in faeden:
                f.join()
            assert not fehl, fehl
            if runde == 0:
                assert sum(erg) == len(punkte), erg
            altern(abl, ak.AUFRAEUMEN_MIN + 1)          # Sperren eines unterbrochenen Laufs übernehmen
        pruefen(abl, schl, sha)
    ok("F6 zwei Arbeitsplätze räumen gleichzeitig auf (6 Abbrüche an verschiedenen Stellen): jede Akte genau einmal "
       "fertiggestellt, ein Eingangsereignis je Akte")

    # -------------------------------------------------------------- F7 beschädigte Angaben
    for art in arten:
        abl = frisch(art, "f7")
        absturz(art, "nach_kopf", abl.wurzel, db, tmp, "mid-7a")       # ziel.json zerstört
        absturz(art, "nach_kopf", abl.wurzel, db, tmp, "mid-7b")       # ziel.json nennt eine andere Akte
        vorher = {a.nr: (a.kopf, len(a.verlauf)) for a in abl.alle()}
        sts = sorted((p for p in (abl.wurzel / ak.EINGANG).iterdir() if p.is_dir()), key=lambda p: json.loads((p / ak.ZIEL).read_text())["nr"])
        (sts[0] / ak.ZIEL).write_text('{"nr": "A-2026-000', encoding="utf-8")
        z = json.loads((sts[1] / ak.ZIEL).read_text(encoding="utf-8"))
        andere = next(nr for nr in vorher if nr != z["nr"]) if len(vorher) > 1 else "A-2026-09999"
        z["nr"] = andere
        (sts[1] / ak.ZIEL).write_text(json.dumps(z), encoding="utf-8")
        inhalt = {p: sorted(x.name for x in p.rglob("*")) for p in sts}
        befunde.clear()
        altern(abl, ak.ALT_STD * 60 + 1)
        assert abl.eingang_aufraeumen() == 0
        for p in sts:
            assert (p / ak.DIAGNOSE).is_file(), p
            assert sorted(x.name for x in p.rglob("*")) == sorted(inhalt[p] + [ak.DIAGNOSE])
        assert len(befunde) == 2 and all("Anfragen-Eingang" in b for b in befunde), befunde
        altern(abl, ak.ALT_STD * 60 + 1)
        assert abl.eingang_aufraeumen() == 0 and all(p.is_dir() for p in sts)      # bleibt, kein zweiter Befund
        assert len(befunde) == 2 and not (abl.wurzel / ak.EINGANG_REST).exists()
        assert {a.nr: (a.kopf, len(a.verlauf)) for a in abl.alle()} == vorher
    ok("F7 beschädigte bzw. widersprüchliche Angaben: Befund in diagnose.txt und im Protokoll, nichts gelöscht oder "
       "verschoben (auch nach ALT_STD), Akten unverändert")
    print("Alle Prüfungen bestanden.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "kind":
        kind(*sys.argv[2:])
    main()
    sys.stdout.flush()
    os._exit(0)
