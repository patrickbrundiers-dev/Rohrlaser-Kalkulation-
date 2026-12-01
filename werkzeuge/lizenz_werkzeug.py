"""Lizenz-Werkzeug (nur bei Patrick): Schlüssel erzeugen, Lizenzen ausstellen und prüfen, Sperrliste, Register.

Enthält keine Geheimnisse und gehört nicht ins Programm (nicht in rohrlaser.spec, nicht in die Update-Pakete).
Der private Schlüssel liegt mit Passwort geschützt im Lizenzordner (Vorgabe %USERPROFILE%\\Rohrlaser-Lizenz, anders
mit --ordner oder der Umgebungsvariable ROHRLASER_LIZENZ_ORDNER), nie im Repository. Zwei Kopien sichern
(USB-Stick im Tresor, Passwortmanager)!

Aufrufe (python werkzeuge/lizenz_werkzeug.py …):
  schluessel-erzeugen [--id K1]          Schlüsselpaar erzeugen, öffentlichen Schlüssel für lizenz_schluessel.py ausgeben
  erstellen --art auslastung --inhaber … [--bis JJJJ-MM-TT] [--rechner RL-…]… [--beliebig]
                                         Lizenz „Nur Auslastung“ (Vorgabe 3 Monate). Benutzer- und Testlizenzen für die
                                         Kalkulation gibt es seit 0.9.563 nur noch als Lizenz 2.0 (zertifikat, mit
                                         --test für eine Testlizenz); vorhandene Lizenzdateien gelten weiter und lassen
                                         sich mit verlaengern verlängern
  admin --rechner RL-… [--rechner RL-…]  unbefristete Admin-Lizenz (bis 3 Rechner) mit Admin-Passwort (wird abgefragt,
                                         mindestens 10 Zeichen; in der Lizenz steht nur der Hash)
  hauptadmin [--inhaber Patrick] [--ersetzt HA-…]
                                         Hauptadmin-Lizenz OHNE Rechner-ID (alle eigenen Rechner) mit Passwort beim
                                         Start (wird abgefragt, mindestens 10 Zeichen; in der Datei steht weder das
                                         Passwort noch ein Hash, nur ein damit verschlüsselter Admin-Schlüssel).
                                         --ersetzt: neue Datei für eine vergessene/bekannt gewordene (danach die alte
                                         sperren)
  entwickler-ausweis [--fuer-programm] [--name Patrick] [--monate 24] [--umgebung produktiv|test|entwicklung]… [--installation ID]…
                     [--ersetzt EW-…] [--ziel PFAD]
                                         Entwickler-Ausweis (Datei entwickler.ausweis, z. B. auf den USB-Stick) ohne
                                         Rechner-ID für alle (oder die genannten) Installationen. Das Passwort wird
                                         abgefragt (mindestens 12 Zeichen) und steht nirgends, nur ein damit
                                         verschlüsselter Anmeldeschlüssel. Verloren: sperren EW-… und neu ausstellen.
  notfallcode --rechner RL-…             Admin-Passwort vergessen: Code für heute und morgen, schaltet am Rechner einmal
                                         die Admin-Rechte frei (danach neue Admin-Lizenz mit neuem Passwort ausstellen)
  pruefen DATEI [--rechner RL-…]         Inhalt und Prüfergebnis einer Lizenzdatei
  sperren L-JJJJ-NNNN …                  neue Sperrliste Sperrliste.json (Stand + 1) für den Release update-dateien
  liste                                  alle ausgestellten Lizenzen nach Ablaufdatum, mit Status
  faellig [--tage 30]                    Erinnerung: Lizenzen, die bald ablaufen oder abgelaufen sind (ohne Nachfolger)
  kunden                                 Übersicht je Firma: aktive Lizenzen, Rechner, nächster Ablauf, gesperrte
  verlaengern L-JJJJ-NNNN [--bis …]      neue Lizenz mit denselben Angaben im Anschluss (Vorgabe 3 Monate bzw. 30 Tage);
                                         bei einer Admin-Lizenz: neu ausstellen mit neuem Admin-Passwort
  sperrliste-hochladen                   Sperrliste.json in den Release update-dateien von Rohrlaser-Updates hochladen
                                         und anonym nachprüfen (GitHub-Token: ROHRLASER_GITHUB_TOKEN oder Abfrage;
                                         Fine-grained, nur Rohrlaser-Updates, Contents: Read and write)
  update-schluessel-erzeugen [--id U1]   Schlüsselpaar für die Signatur der Update-Dateiliste (eigener Schlüssel,
                                         nicht der Lizenzschlüssel): öffentlich für update_schluessel.py, privat als
                                         Wert für das GitHub-Secret UPDATE_SIGNATUR
  update-secret [--id U1]                Wert für UPDATE_SIGNATUR noch einmal ausgeben (aus privat_U1.pem)
  Lizenz 2.0 (lizenz2_werkzeug.py, Register lizenzen2.json):
  zertifikat --lizenznehmer … --typ einzelplatz|mehrplatz|server [--plaetze N] [--benutzer N] [--reserve 1]
             [--firma …] [--kundennr …] [--bis JJJJ-MM-TT | --unbefristet] [--module a,b] [--admin Name]…
             [--test] [--kulanz-tage N] [--umgebung produktiv|test]
                                         Lizenzzertifikat + Lizenzschlüssel LZ-… für den Kunden (Vorgabe 12 Monate).
                                         --benutzer: gleichzeitig angemeldete Benutzer (0 = ohne Grenze); --test:
                                         Testlizenz (Aufdruck TESTVERSION); --kulanz-tage: Kulanz nach Ablauf (Vorgabe
                                         14, höchstens 90); --umgebung: gilt nur an produktiven bzw. Testinstallationen
  aktivieren DATEI|CODE                  Aktivierungsanfrage eines Rechners beantworten (Antwortdatei + Code)
  freigeben DATEI|CODE                   Freigabebeleg eines Rechners verbuchen (Platz wieder frei)
  deaktivieren AK-JJJJ-NNNNN             Platz ohne Beleg deaktivieren (Register + Sperrliste)
  lizenz-sperren LN-JJJJ-NNNN            ganze Lizenz sperren (Register + Sperrliste)
  liste2                                 alle Zertifikate mit belegten Plätzen
  (ohne Befehl)                          Fenster mit allem oben (lizenz_werkzeug_fenster.py, Lizenz-Werkzeug.exe)
Passwort: wird abgefragt (oder Umgebungsvariable ROHRLASER_LIZENZ_PASSWORT, z. B. für Tests). Admin-Passwort für das
Programm: Abfrage oder ROHRLASER_ADMIN_PASSWORT.
"""
import argparse
import csv
import datetime
import getpass
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import hauptadmin, lizenz  # noqa: E402
from rohrlaser import zugang_ausweis as entwickler_ausweis  # noqa: E402
from rohrlaser.passwort import hash_bilden  # noqa: E402
from rl_auslastung import lizenzen  # noqa: E402  Art „auslastung“ (Plan 2.4)

REGISTER = "lizenzen.csv"
SPALTEN = ("lizenz_id", "art", "inhaber", "firma", "rechner", "ausgestellt", "gueltig_bis", "gesperrt", "datei")
SPERRLISTE = "Sperrliste.json"
ERINNERUNG_TAGE = 30        # so viele Tage vor Ablauf erinnert das Werkzeug
NACHLAUF_TAGE = 60          # abgelaufene Lizenzen ohne Nachfolger so lange in der Erinnerung
UPDATE_REPO = "patrickbrundiers-dev/Rohrlaser-Updates"     # Build-/Werkzeug-Adresse (das Programm selbst verbindet sich nicht)
SPERR_RELEASE = "update-dateien"
ADMIN_PASSWORT_MIN = 10     # Mindestlänge des Admin-Passworts (der Hash steht lesbar in der Lizenzdatei)


def lizenzordner(wert=None):
    return Path(wert or os.environ.get("ROHRLASER_LIZENZ_ORDNER") or Path.home() / "Rohrlaser-Lizenz")


def passwort(neu=False):
    pw = os.environ.get("ROHRLASER_LIZENZ_PASSWORT")
    if pw:
        return pw.encode("utf-8")
    pw = getpass.getpass("Passwort für den privaten Schlüssel: ")
    if neu and getpass.getpass("Passwort wiederholen: ") != pw:
        raise SystemExit("Die Passwörter stimmen nicht überein.")
    if neu and len(pw) < 8:
        raise SystemExit("Bitte ein Passwort mit mindestens 8 Zeichen.")
    return pw.encode("utf-8")


def admin_passwort_pruefen(text):
    """Admin-Passwort für eine Admin-Lizenz: Fehlertext oder '' (in Ordnung)."""
    if len(text or "") < ADMIN_PASSWORT_MIN:
        return f"Das Admin-Passwort braucht mindestens {ADMIN_PASSWORT_MIN} Zeichen."
    return ""


def admin_passwort_abfragen():
    pw = os.environ.get("ROHRLASER_ADMIN_PASSWORT")
    if not pw:
        pw = getpass.getpass("Admin-Passwort für das Programm: ")
        if getpass.getpass("Admin-Passwort wiederholen: ") != pw:
            raise SystemExit("Die Admin-Passwörter stimmen nicht überein.")
    fehler = admin_passwort_pruefen(pw)
    if fehler:
        raise SystemExit(fehler)
    return pw


def schluessel_pfad(ordner, sid):
    return Path(ordner) / f"privat_{sid}.pem"


def aktueller_schluessel(ordner):
    """Neueste Schlüssel-ID im Lizenzordner (privat_K2.pem vor privat_K1.pem)."""
    ids = sorted((int(m.group(1)), m.group(0)[7:-4]) for p in Path(ordner).glob("privat_K*.pem")
                 if (m := re.fullmatch(r"privat_K(\d+)\.pem", p.name)))
    if not ids:
        raise SystemExit(f"Kein privater Schlüssel in {ordner}. Zuerst: schluessel-erzeugen")
    return ids[-1][1]


def privat_laden(ordner, sid, pw=None):
    from cryptography.hazmat.primitives import serialization
    try:
        return serialization.load_pem_private_key(schluessel_pfad(ordner, sid).read_bytes(),
                                                  pw or passwort())
    except (ValueError, TypeError):
        raise SystemExit("Passwort falsch oder Schlüsseldatei beschädigt.") from None


def schluessel_erzeugen(ordner, sid, pw=None, ausgabe=True):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    ordner = Path(ordner)
    pfad = schluessel_pfad(ordner, sid)
    if pfad.exists():
        raise SystemExit(f"{pfad} gibt es schon – ein vorhandener Schlüssel wird nie überschrieben.")
    ordner.mkdir(parents=True, exist_ok=True)
    privat = Ed25519PrivateKey.generate()
    pfad.write_bytes(privat.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.BestAvailableEncryption(pw or passwort(neu=True))))
    text = lizenz.oeffentlich_text(privat)
    (ordner / f"oeffentlich_{sid}.txt").write_text(text + "\n", encoding="ascii")
    if not ausgabe:
        return text
    print(f"Privater Schlüssel: {pfad}\n  -> jetzt zwei Kopien sichern (USB-Stick im Tresor, Passwortmanager).\n")
    print("Öffentlicher Schlüssel für programm/rohrlaser/lizenz_schluessel.py:\n")
    print(f'    "{sid}": "{text}",')
    return text


def update_schluessel_erzeugen(ordner, sid="U1", pw=None):
    """Schlüsselpaar für die Signatur von Update.json (Audit H3). Der private Schlüssel kommt passwortgeschützt nach
    privat_<sid>.pem (sichern wie den Lizenzschlüssel!). Ergebnis: (öffentlicher Schlüssel für update_schluessel.py,
    Wert für das GitHub-Secret UPDATE_SIGNATUR). Der Secret-Wert wird nirgends gespeichert."""
    if not re.fullmatch(r"U\d+", sid):
        raise SystemExit("Update-Schlüssel heißen U1, U2 …")
    schluessel_erzeugen(ordner, sid, pw, ausgabe=False)
    return update_secret(ordner, sid, pw)


def update_secret(ordner, sid="U1", pw=None):
    """(öffentlicher Schlüssel, Base64 der 32 Byte des privaten Schlüssels für das Secret UPDATE_SIGNATUR)."""
    import base64
    from cryptography.hazmat.primitives import serialization
    privat = privat_laden(ordner, sid, pw)
    roh = privat.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                               serialization.NoEncryption())
    return lizenz.oeffentlich_text(privat), base64.b64encode(roh).decode("ascii")


def register_lesen(ordner):
    p = Path(ordner) / REGISTER
    if not p.exists():
        return []
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def register_schreiben(ordner, zeilen):
    p = Path(ordner) / REGISTER
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, SPALTEN, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(zeilen)


def naechste_id(zeilen, heute):
    praefix = f"L-{heute.year}-"
    n = max([int(z["lizenz_id"][len(praefix):]) for z in zeilen if z["lizenz_id"].startswith(praefix)] or [0])
    return f"{praefix}{n + 1:04d}"


def monate_spaeter(d, monate):
    """Gleicher Tag n Monate später, minus 1 Tag (1.11. + 6 Monate = 30.4.)."""
    j, m = divmod(d.month - 1 + monate, 12)
    ziel = datetime.date(d.year + j, m + 1, 1)
    tag = min(d.day, (datetime.date(ziel.year + (ziel.month == 12), ziel.month % 12 + 1, 1)
                      - datetime.timedelta(days=1)).day)
    return ziel.replace(day=tag) - datetime.timedelta(days=1)


def dateiname(inhalt):
    teile = [inhalt.get("firma") or "", inhalt.get("inhaber") or "", inhalt.get("gueltig_bis") or "unbefristet"]
    name = "_".join(re.sub(r"[^\w.-]+", "-", t).strip("-") for t in teile if t)
    return f"{inhalt['lizenz_id']}_{name}.lizenz"


def ausstellen(ordner, art, inhaber, firma, bis, rechner, hinweis="", heute=None, ziel=None, pw=None,
               admin_passwort="", ersetzt=""):
    """Lizenz signieren und speichern. admin_passwort (nur Admin, Pflicht): kommt als Hash in die Lizenz. ersetzt:
    Lizenz-ID, die das Programm nach dem Laden dieser Lizenz nicht mehr annimmt (Admin-Passwort geändert)."""
    ordner = Path(ordner)
    if art == "admin":
        fehler = admin_passwort_pruefen(admin_passwort)
        if fehler:
            raise SystemExit(fehler)
    elif admin_passwort:
        raise SystemExit("Nur eine Admin-Lizenz enthält ein Admin-Passwort.")
    heute = heute or datetime.date.today()
    sid = aktueller_schluessel(ordner)
    privat = privat_laden(ordner, sid, pw)
    zeilen = register_lesen(ordner)
    inhalt = dict(lizenz_id=naechste_id(zeilen, heute), art=art, inhaber=inhaber or "", firma=firma or "",
                  ausgestellt=heute.isoformat(), gueltig_ab=heute.isoformat(),
                  gueltig_bis=bis.isoformat() if bis else None, rechner=[lizenz.id_normal(r) for r in rechner],
                  funktionen=[lizenzen.ART] if art == lizenzen.ART else ["alle"], test=art == "test", schluessel_id=sid, hinweis=hinweis or "")
    if art == "admin":
        inhalt["admin_passwort"] = hash_bilden(admin_passwort)
    if ersetzt:
        inhalt["ersetzt"] = ersetzt
    daten = dict(format=lizenz.FORMAT, inhalt=inhalt, signatur=lizenz.signieren(inhalt, privat))
    lizenzen.pruefen(daten, {sid: lizenz.oeffentlich_text(privat)})    # nur gültige Lizenzen verlassen das Werkzeug
    ziel = Path(ziel) if ziel else ordner / "Lizenzen"
    ziel.mkdir(parents=True, exist_ok=True)
    datei = ziel / dateiname(inhalt)
    datei.write_text(json.dumps(daten, indent=1, ensure_ascii=False), encoding="utf-8")
    zeilen.append(dict(lizenz_id=inhalt["lizenz_id"], art=art, inhaber=inhalt["inhaber"], firma=inhalt["firma"],
                       rechner=" ".join(inhalt["rechner"]) or "beliebig", ausgestellt=inhalt["ausgestellt"],
                       gueltig_bis=inhalt["gueltig_bis"] or "unbefristet", gesperrt="", datei=datei.name))
    register_schreiben(ordner, zeilen)
    print(f"Lizenz {inhalt['lizenz_id']} ({art}) für {inhalt['inhaber'] or inhalt['firma']}, gültig bis "
          f"{inhalt['gueltig_bis'] or 'unbefristet'}, Rechner {' '.join(inhalt['rechner']) or 'beliebig'}:\n  {datei}")
    return datei


def hauptadmin_ausstellen(ordner, inhaber, admin_passwort, heute=None, ziel=None, pw=None, ersetzt="", kdf=None):
    """Hauptadmin-Lizenz (ohne Rechner-ID) signieren und speichern; im Register mit eigener Nummer HA-JJJJ-NNNN.
    ersetzt: Lizenz-ID einer früheren Hauptadmin-Lizenz, die Rechner nach dem Laden der neuen nicht mehr annehmen."""
    fehler = hauptadmin.passwort_regeln(admin_passwort)
    if fehler:
        raise SystemExit(fehler)
    ordner = Path(ordner)
    heute = heute or datetime.date.today()
    sid = aktueller_schluessel(ordner)
    privat = privat_laden(ordner, sid, pw)
    zeilen = register_lesen(ordner)
    praefix = f"{hauptadmin.PRAEFIX}-{heute.year}-"
    n = max([int(z["lizenz_id"][len(praefix):]) for z in zeilen if z["lizenz_id"].startswith(praefix)] or [0])
    lid = f"{praefix}{n + 1:04d}"
    daten = hauptadmin.erstellen(inhaber or "Patrick", admin_passwort, privat, sid, lid, heute,
                                 f"Ersatz für {ersetzt}" if ersetzt else "", ersetzt, kdf)
    hauptadmin.pruefen(daten, {sid: lizenz.oeffentlich_text(privat)})   # nur gültige Dateien verlassen das Werkzeug
    if hauptadmin.tresor_oeffnen(daten, admin_passwort) is None:
        raise SystemExit("Interner Fehler: Passwort-Tresor lässt sich nicht öffnen.")
    ziel = Path(ziel) if ziel else ordner / "Lizenzen"
    ziel.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w.-]+", "-", daten["inhalt"]["inhaber"]).strip("-")
    datei = ziel / f"{lid}_Hauptadmin_{name}.lizenz"
    datei.write_text(json.dumps(daten, indent=1, ensure_ascii=False), encoding="utf-8")
    zeilen.append(dict(lizenz_id=lid, art=hauptadmin.ART, inhaber=daten["inhalt"]["inhaber"], firma="",
                       rechner="alle eigenen", ausgestellt=heute.isoformat(), gueltig_bis="unbefristet", gesperrt="",
                       datei=datei.name))
    register_schreiben(ordner, zeilen)
    print(f"Hauptadmin-Lizenz {lid} für {daten['inhalt']['inhaber']}, unbefristet, ohne Rechner-ID:\n  {datei}\n"
          "Am Rechner: Hilfe → Lizenz … → Lizenzdatei laden (fragt das Passwort).")
    return datei


def entwickler_passwort_abfragen():
    pw = os.environ.get("ROHRLASER_ENTWICKLER_PASSWORT")
    if not pw:
        pw = getpass.getpass("Entwickler-Passwort: ")
        if getpass.getpass("Entwickler-Passwort wiederholen: ") != pw:
            raise SystemExit("Die Entwickler-Passwörter stimmen nicht überein.")
    fehler = entwickler_ausweis.passwort_regeln(pw)
    if fehler:
        raise SystemExit(fehler)
    return pw


def ausweis_ausstellen(ordner, name, passwort, monate=24, umgebungen=None, installationen=None, ersetzt="",
                       heute=None, ziel=None, pw=None, kdf=None, fuer_programm=False):
    """Entwickler-Ausweis signieren und speichern; Register-Nummer EW-JJJJ-NNNN. fuer_programm: zum Einbauen ins
    Programm (entwickler_eingebaut.py, Anmeldung ohne Stick): Passwort ab 16 Zeichen, langsamer Tresor."""
    fehler = entwickler_ausweis.passwort_regeln(passwort, eingebaut=fuer_programm)
    if fehler:
        raise SystemExit(fehler)
    ordner = Path(ordner)
    heute = heute or datetime.date.today()
    sid = aktueller_schluessel(ordner)
    privat = privat_laden(ordner, sid, pw)
    zeilen = register_lesen(ordner)
    praefix = f"{entwickler_ausweis.PRAEFIX}-{heute.year}-"
    n = max([int(z["lizenz_id"][len(praefix):]) for z in zeilen if z["lizenz_id"].startswith(praefix)] or [0])
    aid = f"{praefix}{n + 1:04d}"
    bis = monate_spaeter(heute, int(monate))
    if fuer_programm:
        kdf = dict(kdf or {}, n=max(int((kdf or {}).get("n") or 0), entwickler_ausweis.EINGEBAUT_KDF_N))
    try:
        daten = entwickler_ausweis.erstellen(name or "Patrick", passwort, privat, sid, aid, bis,
                                             umgebungen or entwickler_ausweis.UMGEBUNGEN,
                                             installationen or (entwickler_ausweis.ALLE,), heute, ersetzt, kdf)
        entwickler_ausweis.pruefen(daten, {sid: lizenz.oeffentlich_text(privat)}, heute)
    except lizenz.LizenzFehler as e:
        raise SystemExit(str(e)) from None
    if entwickler_ausweis.tresor_oeffnen(daten, passwort) is None:
        raise SystemExit("Interner Fehler: Passwort-Tresor lässt sich nicht öffnen.")
    ziel = Path(ziel) if ziel else ordner / "Entwickler"
    ziel.mkdir(parents=True, exist_ok=True)
    datei = ziel / entwickler_ausweis.DATEI
    if datei.exists():
        datei.replace(ziel / f"{datei.stem}_vor_{aid}{datei.suffix}")
    datei.write_text(json.dumps(daten, indent=1, ensure_ascii=False), encoding="utf-8")
    zeilen.append(dict(lizenz_id=aid, art=entwickler_ausweis.ART, inhaber=daten["inhalt"]["name"], firma="",
                       rechner="keine Bindung", ausgestellt=heute.isoformat(), gueltig_bis=bis.isoformat(),
                       gesperrt="", datei=datei.name))
    register_schreiben(ordner, zeilen)
    print(f"Entwickler-Ausweis {aid} für {daten['inhalt']['name']}, gültig bis {bis:%d.%m.%Y}, Umgebungen "
          f"{', '.join(daten['inhalt']['umgebungen'])}, Installationen {', '.join(daten['inhalt']['installationen'])}:"
          f"\n  {datei}\n" + ("Für das Programm: die Datei an den Entwickler geben, sie kommt ins nächste Update "
                               "(entwickler_eingebaut.py). " if fuer_programm else "") + "Die Datei auf den USB-Stick kopieren (Wurzel oder Ordner NexTube). Ersatz-Ausweis "
          "danach mit „sperren <alte EW-Nummer>“ die alte sperren.")
    return datei


def schluessel_bekannt(ordner):
    """Öffentliche Schlüssel des Programms und die im Lizenzordner (solange lizenz_schluessel.py noch leer ist)."""
    s = dict(lizenz.standard_schluessel())
    for p in Path(ordner).glob("oeffentlich_K*.txt"):
        s.setdefault(p.stem[len("oeffentlich_"):], p.read_text(encoding="ascii").strip())
    return s


def pruefen(datei, rechner=None, ordner=None):
    schluessel = schluessel_bekannt(ordner) if ordner else None
    if entwickler_ausweis.ist_ausweis(Path(datei)):
        try:
            daten, inhalt = entwickler_ausweis.pruefen(Path(datei), schluessel)
        except lizenz.LizenzFehler as e:
            print(f"UNGÜLTIG: {e}")
            return 1
        print(json.dumps(inhalt, indent=1, ensure_ascii=False))
        print(f"Signatur gültig. Entwickler-Ausweis ohne Rechner-ID, Passwort-Stand "
              f"{entwickler_ausweis.stand(daten)}.")
        return 0
    if hauptadmin.ist_datei(Path(datei)):
        try:
            daten, inhalt = hauptadmin.pruefen(Path(datei), schluessel)
        except lizenz.LizenzFehler as e:
            print(f"UNGÜLTIG: {e}")
            return 1
        print(json.dumps(inhalt, indent=1, ensure_ascii=False))
        print(f"Signatur gültig. Hauptadmin-Lizenz ohne Rechner-ID, Passwort-Stand {hauptadmin.stand(daten)} "
              f"(geändert {daten['tresor'].get('geaendert')}).")
        return 0
    try:
        daten = lizenz.lesen(Path(datei))
        print(json.dumps(daten.get("inhalt"), indent=1, ensure_ascii=False))
        lizenzen.pruefen(daten, schluessel)
    except lizenz.LizenzFehler as e:
        print(f"UNGÜLTIG: {e}")
        return 1
    z = lizenzen.ermitteln(daten, rechner=rechner or (daten["inhalt"]["rechner"] or [""])[0],
                         schluessel=schluessel, durchsetzung=True)
    print(f"Signatur gültig. Zustand heute: {z.stufe}" + (f" – {z.grund or z.hinweis}" if (z.grund or z.hinweis)
                                                          else ""))
    return 0


def sperren(ordner, ids, pw=None):
    ordner = Path(ordner)
    sid = aktueller_schluessel(ordner)
    privat = privat_laden(ordner, sid, pw)
    p = ordner / SPERRLISTE
    alt = json.loads(p.read_text(encoding="utf-8")) if p.exists() else dict(stand=0, gesperrt=[])
    daten = lizenz.sperrliste_signieren(alt["stand"] + 1, list(alt["gesperrt"]) + list(ids), privat, sid)
    p.write_text(json.dumps(daten, indent=1, ensure_ascii=False), encoding="utf-8")
    zeilen = register_lesen(ordner)
    for z in zeilen:
        if z["lizenz_id"] in daten["gesperrt"] and not z.get("gesperrt"):
            z["gesperrt"] = datetime.date.today().isoformat()
    register_schreiben(ordner, zeilen)
    print(f"Sperrliste Stand {daten['stand']}: {', '.join(daten['gesperrt'])}\n  {p}\n"
          "Jetzt als Sperrliste.json in den Release update-dateien von Rohrlaser-Updates hochladen.")
    return p


def _bis(z):
    try:
        return datetime.date.fromisoformat(z.get("gueltig_bis") or "")
    except ValueError:
        return None         # unbefristet (Admin)


def status(z, heute=None):
    """(Status, Tage bis Ablauf bzw. seit Ablauf) einer Registerzeile: gesperrt, unbefristet, abgelaufen,
    laeuft_ab (höchstens ERINNERUNG_TAGE), gueltig."""
    heute = heute or datetime.date.today()
    if z.get("gesperrt"):
        return "gesperrt", None
    bis = _bis(z)
    if bis is None:
        return "unbefristet", None
    tage = (bis - heute).days
    if tage < 0:
        return "abgelaufen", -tage
    return ("laeuft_ab" if tage <= ERINNERUNG_TAGE else "gueltig"), tage


STATUS_TEXT = dict(gesperrt="gesperrt", unbefristet="unbefristet", abgelaufen="abgelaufen", laeuft_ab="läuft ab",
                   gueltig="gültig")


def status_text(z, heute=None):
    st, tage = status(z, heute)
    if st == "abgelaufen":
        return f"abgelaufen seit {tage} Tag{'en' if tage != 1 else ''}"
    if st == "laeuft_ab":
        return "läuft heute ab" if tage == 0 else f"läuft in {tage} Tag{'en' if tage != 1 else ''} ab"
    return STATUS_TEXT[st]


def _kunde(z):
    return (z.get("firma") or "").strip() or (z.get("inhaber") or "").strip() or "(ohne Namen)"


def hat_nachfolger(z, zeilen):
    """Gibt es für denselben Inhaber und dieselbe Firma (gleiche Art) eine nicht gesperrte Lizenz, die länger gilt?"""
    bis = _bis(z)
    for andere in zeilen:
        if andere is z or andere.get("gesperrt") or andere.get("art") != z.get("art"):
            continue
        if (andere.get("inhaber"), andere.get("firma")) != (z.get("inhaber"), z.get("firma")):
            continue
        if bis is not None and (_bis(andere) is None or _bis(andere) > bis):
            return True
    return False


def faellig(zeilen, heute=None, tage=ERINNERUNG_TAGE):
    """Erinnerung: [(Zeile, Status, Tage)] für Lizenzen, die in höchstens `tage` Tagen ablaufen oder seit höchstens
    NACHLAUF_TAGE abgelaufen sind – ohne gesperrte, unbefristete und solche mit Nachfolger. Dringendste zuerst."""
    heute = heute or datetime.date.today()
    treffer = []
    for z in zeilen:
        bis = _bis(z)
        if z.get("gesperrt") or bis is None or hat_nachfolger(z, zeilen):
            continue
        rest = (bis - heute).days
        if -NACHLAUF_TAGE <= rest <= tage:
            treffer.append((z, "abgelaufen" if rest < 0 else "laeuft_ab", abs(rest)))
    return sorted(treffer, key=lambda t: t[0]["gueltig_bis"])


def kunden(zeilen, heute=None):
    """Übersicht je Kunde (Firma, sonst Inhaber): aktive Lizenzen, Rechner, nächster Ablauf, gesperrte, alle."""
    heute = heute or datetime.date.today()
    uebersicht = {}
    for z in zeilen:
        k = uebersicht.setdefault(_kunde(z), dict(kunde=_kunde(z), aktiv=0, rechner=set(), naechster_ablauf="",
                                                  gesperrt=0, gesamt=0))
        k["gesamt"] += 1
        st, _ = status(z, heute)
        if st == "gesperrt":
            k["gesperrt"] += 1
            continue
        if st in ("abgelaufen",):
            continue
        k["aktiv"] += 1
        k["rechner"].update(r for r in (z.get("rechner") or "").split() if r != "beliebig")
        bis = z.get("gueltig_bis") or ""
        if st != "unbefristet" and (not k["naechster_ablauf"] or bis < k["naechster_ablauf"]):
            k["naechster_ablauf"] = bis
    for k in uebersicht.values():
        k["rechner"] = len(k["rechner"])
    return sorted(uebersicht.values(), key=lambda k: k["kunde"].casefold())


def verlaengerung_bis(z, heute=None):
    """Vorgabe für die Verlängerung: im Anschluss an das alte Ablaufdatum (bzw. ab heute, wenn schon abgelaufen),
    Benutzer STANDARD_MONATE, Test TEST_TAGE."""
    heute = heute or datetime.date.today()
    start = max(heute, (_bis(z) or heute) + datetime.timedelta(days=1))
    if z.get("art") == "test":
        return start + datetime.timedelta(days=lizenz.TEST_TAGE - 1)
    return monate_spaeter(start, lizenz.STANDARD_MONATE)


def verlaengern(ordner, lizenz_id, bis=None, pw=None, heute=None, ziel=None, admin_passwort=""):
    """Neue Lizenz mit Art, Inhaber, Firma und Rechnern der Lizenz lizenz_id (Hinweis „Verlängerung von …“). Die alte
    bleibt bis zu ihrem Ablauf gültig. Admin-Lizenz: neu ausstellen mit neuem Admin-Passwort (Hinweis „Ersatz für …“).
    Ergebnis: Pfad der neuen Lizenzdatei."""
    zeilen = register_lesen(ordner)
    z = next((z for z in zeilen if z["lizenz_id"] == lizenz_id), None)
    if z is None:
        raise SystemExit(f"Lizenz {lizenz_id} steht nicht im Register.")
    if z.get("gesperrt"):
        raise SystemExit(f"Lizenz {lizenz_id} ist gesperrt und wird nicht verlängert.")
    if z["art"] == hauptadmin.ART:      # Ersatz mit neuem Passwort (danach die alte sperren)
        return hauptadmin_ausstellen(ordner, z["inhaber"], admin_passwort, heute=heute, ziel=ziel, pw=pw,
                                     ersetzt=lizenz_id)
    rechner = [r for r in (z.get("rechner") or "").split() if r != "beliebig"]
    if z["art"] == "admin":
        return ausstellen(ordner, "admin", z["inhaber"], z["firma"], None, rechner, f"Ersatz für {lizenz_id}",
                          heute=heute, ziel=ziel, pw=pw, admin_passwort=admin_passwort, ersetzt=lizenz_id)
    return ausstellen(ordner, z["art"], z["inhaber"], z["firma"], bis or verlaengerung_bis(z, heute), rechner,
                      f"Verlängerung von {lizenz_id}", heute=heute, ziel=ziel, pw=pw)


def _github(methode, url, token, daten=None, art="application/json", oeffnen=None):
    """Ein Aufruf der GitHub-API (nur https). Ergebnis: (Status, Bytes). oeffnen: Ersatz für urlopen (Tests)."""
    import urllib.error
    import urllib.request
    if not url.startswith("https://"):
        raise SystemExit("Nur https.")
    kopf = {"Accept": "application/vnd.github+json", "User-Agent": "Rohrlaser-Lizenz-Werkzeug",
            "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        kopf["Authorization"] = f"Bearer {token}"
    if daten is not None:
        kopf["Content-Type"] = art
    anfrage = urllib.request.Request(url, data=daten, headers=kopf, method=methode)
    try:
        with (oeffnen or urllib.request.urlopen)(anfrage, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read() if hasattr(e, "read") else b""
    except OSError as e:
        raise SystemExit(f"GitHub nicht erreichbar: {e}") from None


def sperrliste_hochladen(ordner, token, repo=UPDATE_REPO, tag=SPERR_RELEASE, oeffnen=None, schluessel=None):
    """Sperrliste.json des Lizenzordners in den Release `tag` von `repo` hochladen (vorhandene ersetzen) und danach
    ohne Anmeldung laden und prüfen, wie es die Programme tun. Ergebnis: Stand der veröffentlichten Liste. Der Token
    wird nirgends gespeichert und nie ausgegeben."""
    p = Path(ordner) / SPERRLISTE
    if not p.exists():
        raise SystemExit("Noch keine Sperrliste – zuerst Lizenzen sperren.")
    daten = p.read_bytes()
    schluessel = schluessel_bekannt(ordner) if schluessel is None else schluessel
    lokal = lizenz.sperrliste_pruefen(daten.decode("utf-8", "replace"), schluessel)
    if lokal is None:
        raise SystemExit("Die Sperrliste im Lizenzordner ist nicht gültig signiert – nichts hochgeladen.")
    if not token:
        raise SystemExit("Kein GitHub-Token angegeben.")
    api = f"https://api.github.com/repos/{repo}"
    st, antwort = _github("GET", f"{api}/releases/tags/{tag}", token, oeffnen=oeffnen)
    if st == 401:
        raise SystemExit("GitHub lehnt den Token ab (abgelaufen oder falsch).")
    if st != 200:
        raise SystemExit(f"Release {tag} in {repo} nicht gefunden (HTTP {st}).")
    release = json.loads(antwort)
    for asset in release.get("assets") or []:
        if asset.get("name") == SPERRLISTE:
            st, _ = _github("DELETE", f"{api}/releases/assets/{asset['id']}", token, oeffnen=oeffnen)
            if st not in (204, 404):
                raise SystemExit(f"Alte Sperrliste lässt sich nicht ersetzen (HTTP {st}). Token-Rechte prüfen "
                                 "(Contents: Read and write für Rohrlaser-Updates).")
    hoch = f"https://uploads.github.com/repos/{repo}/releases/{release['id']}/assets?name={SPERRLISTE}"
    st, _ = _github("POST", hoch, token, daten, art="application/json", oeffnen=oeffnen)
    if st not in (200, 201):
        raise SystemExit(f"Hochladen fehlgeschlagen (HTTP {st}). Token-Rechte prüfen.")
    # wie das Programm: ohne Anmeldung laden und prüfen
    st, online = _github("GET", f"https://github.com/{repo}/releases/download/{tag}/{SPERRLISTE}", None,
                         oeffnen=oeffnen)
    geprueft = lizenz.sperrliste_pruefen(online.decode("utf-8", "replace"), schluessel) if st == 200 else None
    if geprueft is None or geprueft["stand"] != lokal["stand"]:
        raise SystemExit(f"Hochgeladen, aber die Prüfung ohne Anmeldung passt nicht (HTTP {st}). In ein paar Minuten "
                         "noch einmal hochladen.")
    print(f"Sperrliste Stand {lokal['stand']} veröffentlicht ({', '.join(lokal['gesperrt']) or 'leer'}). "
          "Die Programme übernehmen sie beim nächsten Update-Check.")
    return lokal["stand"]


def notfallcode(ordner, rechner, pw=None, heute=None):
    """Notfallcode für einen Rechner (Admin-Passwort vergessen), gültig heute und morgen. Ergebnis: Code (Text)."""
    ordner = Path(ordner)
    rechner = lizenz.id_normal(rechner)
    if not rechner.startswith("RL-"):
        raise SystemExit("Bitte die Rechner-ID RL-… angeben (Hilfe → Lizenz … am Rechner).")
    sid = aktueller_schluessel(ordner)
    return lizenz.notfallcode(rechner, heute or datetime.date.today(), privat_laden(ordner, sid, pw), sid)


def liste(ordner, heute=None):
    zeilen = sorted(register_lesen(ordner), key=lambda z: z["gueltig_bis"])
    if not zeilen:
        print("Noch keine Lizenzen ausgestellt.")
    for z in zeilen:
        print(f"{z['lizenz_id']}  {z['art']:8}  bis {z['gueltig_bis']:11}  {z['inhaber']} / {z['firma']}  "
              f"Rechner {z['rechner']}  "
              + (f"GESPERRT {z['gesperrt']}" if z.get("gesperrt") else status_text(z, heute)))
    return zeilen


def lizenz2_befehl(ordner, a):
    """Befehle von Lizenz 2.0 (lizenz2_werkzeug.py)."""
    import lizenz2_werkzeug as L2
    from rohrlaser import aktivierung
    heute = datetime.date.today()

    def quelle(text):
        p = Path(text)
        return p if len(text) < 260 and p.is_file() else text

    if a.befehl == "zertifikat":
        bis = None if a.unbefristet else (datetime.date.fromisoformat(a.bis) if a.bis else monate_spaeter(heute, 12))
        schl, datei = L2.zertifikat_ausstellen(
            ordner, a.lizenznehmer, a.typ, a.plaetze, firma=a.firma, kundennr=a.kundennr, benutzer=a.benutzer,
            reserve=a.reserve, module=[m.strip() for m in a.module.split(",") if m.strip()], bis=bis,
            updates_bis=datetime.date.fromisoformat(a.updates_bis) if a.updates_bis else None, admins=a.admin,
            hinweis=a.hinweis, ziel=a.ziel, kulanz_tage=a.kulanz_tage, test=a.test, umgebung=a.umgebung)
        print(f"Zertifikat {datei.stem.split('_')[0]} für {a.lizenznehmer} ({a.typ}, gültig bis "
              f"{bis or 'unbefristet'}):\n  {datei}\n\nLizenzschlüssel für den Kunden:\n\n    {schl}\n")
    elif a.befehl == "aktivieren":
        antwort, datei, text = L2.aktivieren(ordner, quelle(a.quelle), ziel=a.ziel)
        print(f"{text}\n  {datei}\n\nOder diesen Code an den Kunden schicken (Hilfe → Lizenz … → Aktivierung "
              f"einfügen):\n\n{aktivierung.als_code(antwort)}\n")
    elif a.befehl == "freigeben":
        print(f"Platz {L2.freigeben(ordner, quelle(a.quelle))} ist wieder frei.")
    elif a.befehl == "deaktivieren":
        L2.deaktivieren(ordner, a.aktivierung_id)
    elif a.befehl == "lizenz-sperren":
        L2.lizenz_sperren(ordner, a.lizenz_nr)
    elif a.befehl == "liste2":
        zeilen = L2.uebersicht(ordner)
        if not zeilen:
            print("Noch keine Zertifikate ausgestellt.")
        for z in zeilen:
            print(f"{z['lizenz_nr']}  {z['typ']:11}  {z['belegt']}/{z['max']} belegt  bis {z['gueltig_bis']:11}  "
                  f"{z['lizenznehmer']} / {z['firma']}" + (f"  GESPERRT {z['gesperrt']}" if z['gesperrt'] else ""))
    return 0


# E6a (Zugangssystem Paket E): neue Benutzer- und Testlizenzen nur noch als Lizenz 2.0; vorhandene Lizenzdateien
# liest das Programm weiter, verlaengern bleibt für bestehende Kunden bis zur Umstellung
LIZENZ1_NUR_LESEN = ("benutzer", "test")
NUR_LIZENZ2 = ("Neue Benutzer- und Testlizenzen gibt es nur noch als Lizenz 2.0: Befehl zertifikat (Testlizenz mit "
               "--test). Vorhandene Lizenzdateien gelten weiter und lassen sich mit verlaengern verlängern.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lizenz_werkzeug", description=__doc__.split("\n")[0])
    ap.add_argument("--ordner", help="Lizenzordner mit privatem Schlüssel und Register")
    sub = ap.add_subparsers(dest="befehl")
    s = sub.add_parser("schluessel-erzeugen")
    s.add_argument("--id", default="K1")
    e = sub.add_parser("erstellen")
    e.add_argument("--art", choices=("benutzer", "test", lizenzen.ART), default="benutzer",
                   help=f"{lizenzen.ART} = nur für die Rohrlaser Auslastung (die Kalkulation nimmt sie nicht an)")
    e.add_argument("--inhaber", required=True)
    e.add_argument("--firma", default="")
    e.add_argument("--bis", help="gültig bis JJJJ-MM-TT (Vorgabe: Benutzer 3 Monate, Test 30 Tage)")
    e.add_argument("--rechner", action="append", default=[])
    e.add_argument("--beliebig", action="store_true", help="ohne Rechnerbindung (portabel an mehreren PCs)")
    e.add_argument("--hinweis", default="")
    e.add_argument("--ziel")
    a_ = sub.add_parser("admin")
    a_.add_argument("--rechner", action="append", required=True)
    a_.add_argument("--inhaber", default="Patrick")
    a_.add_argument("--ziel")
    h_ = sub.add_parser("hauptadmin")
    h_.add_argument("--inhaber", default="Patrick")
    h_.add_argument("--ersetzt", default="", help="Lizenz-ID der bisherigen Hauptadmin-Lizenz (danach sperren)")
    h_.add_argument("--ziel")
    ea = sub.add_parser("entwickler-ausweis")
    ea.add_argument("--name", default="Patrick")
    ea.add_argument("--monate", type=int, default=24)
    ea.add_argument("--umgebung", action="append", choices=entwickler_ausweis.UMGEBUNGEN)
    ea.add_argument("--installation", action="append", help="nur diese Installation(en); ohne = alle")
    ea.add_argument("--ersetzt", default="")
    ea.add_argument("--ziel")
    ea.add_argument("--fuer-programm", action="store_true",
                    help="zum Einbauen ins Programm (Anmeldung ohne Stick, Passwort ab 16 Zeichen)")
    n_ = sub.add_parser("notfallcode")
    n_.add_argument("--rechner", required=True)
    p = sub.add_parser("pruefen")
    p.add_argument("datei")
    p.add_argument("--rechner")
    sp = sub.add_parser("sperren")
    sp.add_argument("ids", nargs="+")
    sub.add_parser("liste")
    f_ = sub.add_parser("faellig")
    f_.add_argument("--tage", type=int, default=ERINNERUNG_TAGE)
    sub.add_parser("kunden")
    v = sub.add_parser("verlaengern")
    v.add_argument("lizenz_id")
    v.add_argument("--bis", help="gültig bis JJJJ-MM-TT (Vorgabe: im Anschluss 3 Monate bzw. 30 Tage)")
    v.add_argument("--ziel")
    sub.add_parser("sperrliste-hochladen")
    z2 = sub.add_parser("zertifikat")
    z2.add_argument("--lizenznehmer", required=True)
    z2.add_argument("--typ", choices=("einzelplatz", "mehrplatz", "server"), default="einzelplatz")
    z2.add_argument("--plaetze", type=int, default=1)
    z2.add_argument("--benutzer", type=int, default=0, help="gleichzeitig angemeldete Benutzer (0 = ohne Grenze)")
    z2.add_argument("--kulanz-tage", type=int, help="Kulanz nach Ablauf in Tagen (Vorgabe 14, höchstens 90)")
    z2.add_argument("--test", action="store_true", help="Testlizenz (Aufdruck TESTVERSION)")
    z2.add_argument("--umgebung", choices=("produktiv", "test"), default="",
                    help="nur an einer produktiven bzw. Testinstallation gültig (ohne: überall)")
    z2.add_argument("--reserve", type=int, default=1, help="zusätzliche Aktivierungen für Hardwaretausch")
    z2.add_argument("--firma", default="")
    z2.add_argument("--kundennr", default="")
    z2.add_argument("--bis", help="gültig bis JJJJ-MM-TT (Vorgabe: 12 Monate, Jahreslizenz)")
    z2.add_argument("--unbefristet", action="store_true", help="Kauflizenz ohne Ablauf")
    z2.add_argument("--updates-bis", help="Kauflizenz: Updates bis JJJJ-MM-TT (Wartung)")
    z2.add_argument("--module", default="alle")
    z2.add_argument("--admin", action="append", default=[])
    z2.add_argument("--hinweis", default="")
    z2.add_argument("--ziel")
    for name in ("aktivieren", "freigeben"):
        x = sub.add_parser(name)
        x.add_argument("quelle", help="Datei oder Code in Anführungszeichen")
        x.add_argument("--ziel")
    x = sub.add_parser("deaktivieren")
    x.add_argument("aktivierung_id")
    x = sub.add_parser("lizenz-sperren")
    x.add_argument("lizenz_nr")
    sub.add_parser("liste2")
    for name in ("update-schluessel-erzeugen", "update-secret"):
        u = sub.add_parser(name)
        u.add_argument("--id", default="U1")
    a = ap.parse_args(argv)
    ordner = lizenzordner(a.ordner)
    if a.befehl is None:            # ohne Befehl (Doppelklick auf Lizenz-Werkzeug.exe): Fenster
        from lizenz_werkzeug_fenster import starten
        return starten(ordner)
    if a.befehl == "schluessel-erzeugen":
        schluessel_erzeugen(ordner, a.id)
    elif a.befehl == "erstellen":
        if a.art in LIZENZ1_NUR_LESEN:
            raise SystemExit(NUR_LIZENZ2)
        if not a.rechner and not a.beliebig:
            raise SystemExit("Bitte --rechner RL-… angeben (oder --beliebig für portable Nutzung an mehreren PCs).")
        heute = datetime.date.today()
        bis = (datetime.date.fromisoformat(a.bis) if a.bis else
               monate_spaeter(heute, lizenz.STANDARD_MONATE) if a.art in ("benutzer", lizenzen.ART) else
               heute + datetime.timedelta(days=lizenz.TEST_TAGE - 1))
        ausstellen(ordner, a.art, a.inhaber, a.firma, bis, [] if a.beliebig else a.rechner, a.hinweis, ziel=a.ziel)
    elif a.befehl == "admin":
        if len(a.rechner) > lizenz.ADMIN_RECHNER_MAX:
            raise SystemExit(f"Höchstens {lizenz.ADMIN_RECHNER_MAX} Rechner.")
        ausstellen(ordner, "admin", a.inhaber, "", None, a.rechner, ziel=a.ziel, admin_passwort=admin_passwort_abfragen())
    elif a.befehl == "entwickler-ausweis":
        ausweis_ausstellen(ordner, a.name, entwickler_passwort_abfragen(), a.monate, a.umgebung, a.installation,
                           a.ersetzt, ziel=a.ziel, fuer_programm=a.fuer_programm)
    elif a.befehl == "hauptadmin":
        hauptadmin_ausstellen(ordner, a.inhaber, admin_passwort_abfragen(), ziel=a.ziel, ersetzt=a.ersetzt)
    elif a.befehl == "notfallcode":
        print(f"Notfallcode für {lizenz.id_normal(a.rechner)} (heute und morgen gültig, am Rechner statt des "
              f"Admin-Passworts eingeben):\n\n    {notfallcode(ordner, a.rechner)}\n\n"
              "Danach eine neue Admin-Lizenz mit neuem Passwort ausstellen (verlaengern L-…).")
    elif a.befehl == "pruefen":
        return pruefen(a.datei, a.rechner, ordner)
    elif a.befehl == "sperren":
        sperren(ordner, a.ids)
    elif a.befehl == "liste":
        liste(ordner)
    elif a.befehl == "faellig":
        treffer = faellig(register_lesen(ordner), tage=a.tage)
        if not treffer:
            print(f"Keine Lizenz läuft in den nächsten {a.tage} Tagen ab.")
        for z, _, _ in treffer:
            print(f"{z['lizenz_id']}  {_kunde(z)} ({z['inhaber']})  bis {z['gueltig_bis']}  {status_text(z)}")
    elif a.befehl == "kunden":
        for k in kunden(register_lesen(ordner)):
            print(f"{k['kunde']}: {k['aktiv']} aktiv, {k['rechner']} Rechner, nächster Ablauf "
                  f"{k['naechster_ablauf'] or '–'}, {k['gesperrt']} gesperrt, {k['gesamt']} insgesamt")
    elif a.befehl == "verlaengern":
        admin = any(z["lizenz_id"] == a.lizenz_id and z["art"] in ("admin", hauptadmin.ART)
                    for z in register_lesen(ordner))
        verlaengern(ordner, a.lizenz_id, datetime.date.fromisoformat(a.bis) if a.bis else None, ziel=a.ziel,
                    admin_passwort=admin_passwort_abfragen() if admin else "")
    elif a.befehl == "sperrliste-hochladen":
        token = os.environ.get("ROHRLASER_GITHUB_TOKEN") or getpass.getpass("GitHub-Token (Rohrlaser-Updates): ")
        sperrliste_hochladen(ordner, token.strip())
    elif a.befehl in ("zertifikat", "aktivieren", "freigeben", "deaktivieren", "lizenz-sperren", "liste2"):
        return lizenz2_befehl(ordner, a)
    elif a.befehl in ("update-schluessel-erzeugen", "update-secret"):
        if a.befehl == "update-schluessel-erzeugen":
            oeffentlich, geheim = update_schluessel_erzeugen(ordner, a.id, passwort(neu=True))
        else:
            oeffentlich, geheim = update_secret(ordner, a.id)
        print(f"Öffentlicher Schlüssel für programm/rohrlaser/update_schluessel.py:\n\n    \"{a.id}\": \"{oeffentlich}\",\n")
        print("Wert für das GitHub-Secret UPDATE_SIGNATUR (Settings → Secrets and variables → Actions), GEHEIM, nicht "
              f"in den Chat oder eine Datei:\n\n    {geheim}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
