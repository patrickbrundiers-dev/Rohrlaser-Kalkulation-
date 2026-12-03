"""Lasttest der Anfragenverwaltung (Auftrag C-2026-001, Paket 4, 03.12.2026). Nur Entwicklung, nur erfundene Mails.

Misst den echten Weg einer Outlook-Mail bis zur Akte: outlook_anfragen.abrufen mit dem nachgebauten Outlook
(tests/outlook_nachbau.py, liefert dieselben Daten wie das PowerShell-Skript), je Abruf höchstens
outlook_anfragen.HOECHSTENS Mails, Mail lesen (kopf_aus_mail), Doppel-/Antwortprüfung, Akte anlegen (Dateien kopieren,
Prüfsummen, Anhänge auspacken, Verlauf). Kein Netz, keine Rechnung, nichts außerhalb des Messordners.

Profile (--profile):
  standard   50 Mails, zusammen knapp 100 MB (je Mail eine STEP 0,4 MB und eine PDF 1,5 MB)
  a          viele kleine Anhänge: 50 Mails mit je 20 Anhängen à 30 KB
  b          wenige große Anhänge: 5 Mails mit je 2 Anhängen à 9,5 MB
  rueckstau  Rückstau: --rueckstau Mails (Vorgabe 10.000) mit je einer STEP 10 KB, auf einmal im Posteingang

Je Profil und Ablage (--ablagen ordner,datenbank; Datenbank = Serverbetrieb, braucht PostgreSQL über
werkzeuge/mit_pg.py) --laeufe Läufe (Vorgabe 3, mindestens 3): Lauf 1 „kalt“ (neuer Ordner, neue Ablage, leerer
Zwischenspeicher der Ablage), weitere „warm“ (dieselbe Ablage, schon angelegte Akten, neue Mails). Der Datei-Cache des
Betriebssystems wird nicht geleert (im Container nicht möglich); „kalt“ heißt also kalt für das Programm.

Gemessen: je Mail Lesen + Anlegen (p50/p95/p99), je Abruf (p50/p95/p99, erster und letzter Abruf), Durchsatz,
Gesamtzeit bis der Posteingang leer ist. Die Zeit im nachgebauten Outlook (Mails auflisten und als Datei sichern)
zählt nicht mit: im Büro ist das die Zeit von Outlook/PowerShell, die hier nicht messbar ist. Mit --oberflaeche zusätzlich die Anfragen-Seite (Qt offscreen) mit den Akten
des Rückstaus: Laden, Ordner wechseln, Suche, Schnellfilter, „Wichtig zuerst“, nächste Aktion für alle Akten.

Aufruf:
  python werkzeuge/mit_pg.py -- python werkzeuge/anfragen_last.py [--profile standard,a,b,rueckstau]
      [--ablagen ordner,datenbank] [--laeufe 3] [--rueckstau 10000] [--oberflaeche] [--json DATEI] [--bericht DATEI]
"""
import argparse
import datetime
import json
import os
import platform
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "tests"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import mail_testdateien  # noqa: E402
from outlook_nachbau import Outlook  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import outlook_anfragen as ol  # noqa: E402

MB = 1024 * 1024
PROFILE = {
    "standard": dict(text="50 Mails, je STEP 0,4 MB + PDF 1,5 MB (zusammen ~95 MB)", mails=50,
                     anhaenge=(("teil{i}.step", 400 * 1024), ("zeichnung{i}.pdf", 1536 * 1024))),
    "a": dict(text="50 Mails mit je 20 Anhängen à 30 KB", mails=50,
              anhaenge=tuple((f"teil{{i}}_{k}.step" if k % 2 else f"blatt{{i}}_{k}.pdf", 30 * 1024)
                             for k in range(20))),
    "b": dict(text="5 Mails mit je 2 Anhängen à 9,5 MB", mails=5,
              anhaenge=(("baugruppe{i}.step", int(9.5 * MB)), ("zeichnung{i}.pdf", int(9.5 * MB)))),
    "rueckstau": dict(text="Rückstau: {n} Mails mit je einer STEP 10 KB auf einmal", mails=None,
                      anhaenge=(("teil{i}.step", 10 * 1024),)),
}


def perzentile(werte):
    if not werte:
        return {}
    from rohrlaser.leistung import perzentil     # dasselbe Verfahren wie die übrigen Leistungsberichte
    s = sorted(werte)

    def p(q):
        return round(perzentil(s, q) * 1000, 1)
    return dict(anzahl=len(s), p50_ms=p(50), p95_ms=p(95), p99_ms=p(99), max_ms=round(s[-1] * 1000, 1),
                mittel_ms=round(statistics.fmean(s) * 1000, 1))


def _inhalt(name, groesse, nr):
    """Nicht komprimierbarer Inhalt mit passendem Kopf (STEP/PDF), je Mail verschieden (sonst wären es Dubletten)."""
    kopf = (b"ISO-10303-21;\nHEADER;\n" if name.endswith(".step") else b"%PDF-1.7\n") + f"{nr}\n".encode()
    return kopf + os.urandom(max(0, groesse - len(kopf)))


def outlook_fuellen(ou, profil, n, start, lauf):
    """n Mails in den Posteingang des Nachbaus (fertig erzeugt, die Erzeugung zählt nicht zur Messung)."""
    p = PROFILE[profil]
    eingang = datetime.datetime(2026, 12, 3, 7, 0)
    groesse = 0
    for i in range(start, start + n):
        anh = [(name.format(i=i), _inhalt(name, g, f"{lauf}-{i}")) for name, g in p["anhaenge"]]
        groesse += sum(len(b) for _, b in anh)
        absender = f"einkauf{i % 400}@kunde{i % 97}.example"
        daten = mail_testdateien.msg(f"Anfrage {lauf}-{i} Halter {i % 13}", f"Bitte {i % 9 + 1} Stück anbieten.\n"
                                     f"Anfrage Nr. {lauf}-{i}", f"Einkauf {i % 400}", absender,
                                     eingang + datetime.timedelta(seconds=i), anh,
                                     ids={0x1035: f"<last-{lauf}-{i}@kunde.example>"})
        ou.mail(f"<last-{lauf}-{i}@kunde.example>", "", "", absender, roh=daten,
                eingang=eingang + datetime.timedelta(seconds=i))
    return groesse


class Messung:
    """Zeiten je Mail (Lesen, Anlegen) über die echten Funktionen, ohne sie zu ändern."""

    def __init__(self, abl):
        self.lesen, self.anlegen = [], []
        self._kopf = ol.kopf_aus_mail
        self._abl, self._anl = abl, abl.anlegen

        def kopf(*a, **k):
            t = time.perf_counter()
            try:
                return self._kopf(*a, **k)
            finally:
                self.lesen.append(time.perf_counter() - t)

        def anlegen(*a, **k):
            t = time.perf_counter()
            try:
                return self._anl(*a, **k)
            finally:
                if not k.get("_wieder"):
                    self.anlegen.append(time.perf_counter() - t)
        ol.kopf_aus_mail = kopf
        abl.anlegen = anlegen

    def ende(self):
        ol.kopf_aus_mail = self._kopf
        self._abl.anlegen = self._anl


def leeren(abl, ou, jetzt, outlook=None):
    """Abrufe bis der Posteingang leer ist. outlook: Liste für die Zeit im nachgebauten Outlook je Abruf (gehört nicht
    zum Programm; im Büro ist es die Zeit des PowerShell-Skripts). Ergebnis: (Abrufzeiten [s] ohne Outlook-Zeit, neue
    Akten, Fehler)."""
    zeiten, neu, fehler = [], 0, []
    outlook = [] if outlook is None else outlook

    def nachbau(befehl):
        t0 = time.perf_counter()
        try:
            return ou(befehl)
        finally:
            outlook.append(time.perf_counter() - t0)
    while True:
        t = time.perf_counter()
        vorher = sum(outlook)
        erg = ol.abrufen(abl, "Anfragen", ausfuehren=nachbau, jetzt=jetzt)
        zeiten.append(time.perf_counter() - t - (sum(outlook) - vorher))
        neu += len(erg["neu"])
        fehler += erg["fehler"]
        if erg.get("anderer"):
            fehler.append(f"Marke belegt: {erg['anderer']}")
            break
        if not erg["neu"] and not erg.get("doppelt") and not erg.get("antworten"):
            break
        if len(zeiten) > 100000:
            fehler.append("abgebrochen: zu viele Abrufe")
            break
    return zeiten[:-1] or zeiten, neu, fehler


def ablage_bauen(art, ordner, platz="LAST"):
    if art == "ordner":
        return ak.OrdnerAblage(ordner, "PB", platz=platz)
    from rohrlaser import anfragen_db as adb
    from rohrlaser.datenbank import Datenbank
    db = Datenbank(ordner.parent / f"{ordner.name}_db" / "rohrlaser.db")
    with db.con.zweite() as con:
        adb.einrichten(con)
        for t in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN):
            con.execute(f"DELETE FROM {t}")
    return adb.DbAblage(ordner, "PB", platz=platz, con=db.con.zweite())


def lauf_profil(profil, art, laeufe, n_rueckstau, tmp):
    p = PROFILE[profil]
    n = p["mails"] or n_rueckstau
    ordner = tmp / f"{art}_{profil}" / ak.ORDNER
    abl = ablage_bauen(art, ordner)
    ou = Outlook()
    out = []
    for lauf in range(1, (1 if profil == "rueckstau" else laeufe) + 1):  # ab Lauf 2 warm: Akten liegen schon da
        groesse = outlook_fuellen(ou, profil, n, (lauf - 1) * n, lauf)
        m = Messung(abl)
        t = time.perf_counter()
        try:
            nachbau = []
            abrufe, neu, fehler = leeren(abl, ou, datetime.datetime(2026, 12, 3, 8, 0), nachbau)
        finally:
            m.ende()
        gesamt = time.perf_counter() - t - sum(nachbau)       # ohne die Zeit des nachgebauten Outlook
        je_mail = [a + b for a, b in zip(m.lesen, m.anlegen)]
        e = dict(profil=profil, ablage=art, lauf=lauf, zustand="kalt" if lauf == 1 else "warm", mails=n, neu=neu,
                 mb=round(groesse / MB, 1), gesamt_s=round(gesamt, 2),
                 mails_je_min=round(neu / gesamt * 60, 1) if gesamt else None,
                 je_mail=perzentile(je_mail), lesen=perzentile(m.lesen), anlegen=perzentile(m.anlegen),
                 abruf=perzentile(abrufe), abrufe=len(abrufe),
                 erster_abruf_ms=round(abrufe[0] * 1000, 1) if abrufe else None,
                 letzter_abruf_ms=round(abrufe[-1] * 1000, 1) if abrufe else None, fehler=fehler[:5],
                 fehler_anzahl=len(fehler))
        out.append(e)
        print(f"  {art:9s} {profil:9s} Lauf {lauf} ({e['zustand']}): {neu}/{n} Akten, {e['mb']} MB, "
              f"{e['gesamt_s']} s, je Mail p50 {e['je_mail'].get('p50_ms')} / p95 {e['je_mail'].get('p95_ms')} / "
              f"p99 {e['je_mail'].get('p99_ms')} ms, Abruf p95 {e['abruf'].get('p95_ms')} ms, "
              f"{len(fehler)} Fehler", flush=True)
    return out, ordner


def oberflaeche(ordner, laeufe):
    """Anfragen-Seite mit den Akten aus ordner (Ordnerbetrieb): Laden, Ordner, Suche, Filter, Sortierung."""
    from PySide6.QtWidgets import QApplication
    from rohrlaser import anfrage_aufgabe as aufg
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.fenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    basis = ordner.parent / "ui"
    if basis.exists():
        shutil.rmtree(basis)
    basis.mkdir()
    db = Datenbank(basis / "rohrlaser.db")
    db.einstellung_setzen("benutzer_kuerzel", "PB")
    (basis / ak.ORDNER).symlink_to(ordner, target_is_directory=True)
    f = Hauptfenster(db, basis, stumm=True)
    s = f.anfragen_seite
    zeiten = {k: [] for k in ("laden kalt", "laden warm", "ordner neu", "ordner alle", "ordner meine", "suche",
                              "schnellfilter dringend", "wichtig zuerst", "nächste aktion alle",
                              "detail zeigen")}
    akten = 0
    for i in range(laeufe):
        ak._ABLAGEN.clear()
        s._takt_stand = None
        t = time.perf_counter()
        s.neu_laden()
        zeiten["laden kalt"].append(time.perf_counter() - t)
        t = time.perf_counter()
        s.neu_laden()
        zeiten["laden warm"].append(time.perf_counter() - t)
        akten = len(s.akten)
        for k, key in (("ordner neu", "neu"), ("ordner alle", "in_bearbeitung"), ("ordner meine", "meine")):
            t = time.perf_counter()
            s.ordner_waehlen(key)
            zeiten[k].append(time.perf_counter() - t)
        s.ordner_waehlen("neu")
        t = time.perf_counter()
        s.suche.setText("Halter 7")
        s.liste_fuellen()
        zeiten["suche"].append(time.perf_counter() - t)
        s.suche.setText("")
        t = time.perf_counter()
        s.schnell["dringend"].setChecked(True)
        s.liste_fuellen()
        zeiten["schnellfilter dringend"].append(time.perf_counter() - t)
        s.schnell["dringend"].setChecked(False)
        t = time.perf_counter()
        s.wichtig_zuerst.setChecked(True)
        s.liste_fuellen()
        zeiten["wichtig zuerst"].append(time.perf_counter() - t)
        s.wichtig_zuerst.setChecked(False)
        t = time.perf_counter()
        n = sum(1 for a in s.akten if s.aufgabe(a))
        zeiten["nächste aktion alle"].append(time.perf_counter() - t)
        assert n == akten, (n, akten)
        s._erkannt.clear()              # A-2026-004 P7: Zeit bis Detail sichtbar (ohne Zwischenspeicher)
        s._mailtexte.clear()
        t = time.perf_counter()
        for nr_ in [a.nr for a in s.akten[:20]]:
            s._zeigen(s.akte(nr_))
        zeiten["detail zeigen"].append((time.perf_counter() - t) / 20)
    s.liste_fuellen()
    del aufg, app
    return dict(akten=akten, zeiten={k: perzentile(v) for k, v in zeiten.items()})


def hardware():
    cpu = ""
    try:
        cpu = next((z.split(":", 1)[1].strip() for z in Path("/proc/cpuinfo").read_text().splitlines()
                    if z.startswith("model name")), "")
    except OSError:
        pass
    ram = None
    try:
        ram = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3, 1)
    except (ValueError, OSError, AttributeError):
        pass
    pg = ""
    try:
        from rohrlaser.datenbank import Datenbank
        with tempfile.TemporaryDirectory() as t:
            d = Datenbank(Path(t) / "x.db")
            if d.con.art == "postgres":
                pg = d.con.execute("SHOW server_version").fetchone()[0]
    except Exception:                   # noqa: BLE001 – nur Angabe im Bericht
        pass
    return dict(system=f"{platform.system()} {platform.release()}", cpu=cpu or platform.processor(),
                kerne=os.cpu_count(), ram_gb=ram, python=platform.python_version(), postgresql=pg or "–",
                hinweis="Container in der Cloud (virtuelle CPU, Overlay-Dateisystem, Datei-Cache nicht leerbar); "
                        "kein Netzlaufwerk, kein Virenscanner, kein Outlook. Werte sind Funktions- und "
                        "Vergleichswerte, keine Zusage für die Firmenrechner.")


def bericht(erg):
    h = erg["hardware"]
    z = ["# Lasttest Anfragenverwaltung (C-2026-001 Paket 4)", "",
         f"Gemessen {erg['zeit']} mit `werkzeuge/anfragen_last.py` (Version {erg['version']}).", "",
         "## Messumgebung", "",
         f"- System: {h['system']}, CPU: {h['cpu']} ({h['kerne']} Kerne), RAM: {h['ram_gb']} GB",
         f"- Python {h['python']}, PostgreSQL {h['postgresql']}",
         f"- **{h['hinweis']}**", "",
         "## Ergebnisse je Profil", "",
         "| Ablage | Profil | Lauf | Akten | MB | Gesamt s | Mails/min | je Mail p50 / p95 / p99 ms | "
         "Abruf p50 / p95 / p99 ms | erster / letzter Abruf ms | Fehler |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in erg["laeufe"]:
        j, a = e["je_mail"], e["abruf"]
        z.append(f"| {e['ablage']} | {e['profil']} | {e['lauf']} {e['zustand']} | {e['neu']}/{e['mails']} | "
                 f"{e['mb']} | {e['gesamt_s']} | {e['mails_je_min']} | {j.get('p50_ms')} / {j.get('p95_ms')} / "
                 f"{j.get('p99_ms')} | {a.get('p50_ms')} / {a.get('p95_ms')} / {a.get('p99_ms')} | "
                 f"{e['erster_abruf_ms']} / {e['letzter_abruf_ms']} | {e['fehler_anzahl']} |")
    if erg.get("oberflaeche"):
        o = erg["oberflaeche"]
        z += ["", f"## Anfragen-Seite mit {o['akten']} Akten (Qt offscreen, Ordnerbetrieb)", "",
              "| Vorgang | p50 ms | p95 ms | p99 ms | max ms |", "|---|---|---|---|---|"]
        for k, v in o["zeiten"].items():
            z.append(f"| {k} | {v.get('p50_ms')} | {v.get('p95_ms')} | {v.get('p99_ms')} | {v.get('max_ms')} |")
    return "\n".join(z) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--profile", default="standard,a,b,rueckstau")
    ap.add_argument("--ablagen", default="ordner,datenbank")
    ap.add_argument("--laeufe", type=int, default=3)
    ap.add_argument("--rueckstau", type=int, default=10000)
    ap.add_argument("--oberflaeche", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--bericht")
    ap.add_argument("--ordner", help="Messordner (Vorgabe: temporär, wird gelöscht)")
    a = ap.parse_args(argv)
    if a.laeufe < 3:
        ap.error("mindestens 3 Läufe (kalt + 2 warm)")
    from rohrlaser import VERSION
    tmp = Path(a.ordner) if a.ordner else Path(tempfile.mkdtemp(prefix="anfragen_last_"))
    tmp.mkdir(parents=True, exist_ok=True)
    erg = dict(zeit=datetime.datetime.now().strftime("%d.%m.%Y %H:%M"), version=VERSION, hardware=hardware(),
               laeufe=[], argumente=vars(a))
    ablagen = [x for x in a.ablagen.split(",") if x]
    if "datenbank" in ablagen and erg["hardware"]["postgresql"] == "–":
        print("Datenbank übersprungen: kein PostgreSQL (Aufruf über werkzeuge/mit_pg.py)")
        ablagen.remove("datenbank")
    stau_ordner = None
    try:
        for art in ablagen:
            for profil in [x for x in a.profile.split(",") if x]:
                e, o = lauf_profil(profil, art, a.laeufe, a.rueckstau, tmp)
                erg["laeufe"] += e
                if profil == "rueckstau" and art == "ordner":
                    stau_ordner = o
        if a.oberflaeche and stau_ordner is not None:
            erg["oberflaeche"] = oberflaeche(stau_ordner, a.laeufe)
            print("  Oberfläche:", json.dumps(erg["oberflaeche"], ensure_ascii=False), flush=True)
    finally:
        if not a.ordner:
            shutil.rmtree(tmp, ignore_errors=True)
    if a.json:
        Path(a.json).write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
    text = bericht(erg)
    if a.bericht:
        Path(a.bericht).write_text(text, encoding="utf-8")
    print(text)
    return 1 if any(e["neu"] != e["mails"] or e["fehler_anzahl"] for e in erg["laeufe"]) else 0


if __name__ == "__main__":
    sys.exit(main())
