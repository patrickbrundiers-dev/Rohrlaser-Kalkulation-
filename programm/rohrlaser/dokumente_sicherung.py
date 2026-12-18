"""Angebotsdokumente mit der Datenbank sichern und zurückholen (Datenbank-Auftrag 19.11.2026, Schritt 4).

Die Datenbank-Sicherung (Datenbank.sicherung) enthält Angebote und Positionen, nicht aber die Dateien der Angebote
(PDFs, Angebotsakte, STEP-Kopien, Materialanfragen in der Ablage). Dieses Modul legt einen Spiegel der Ablage neben die
Sicherungen und merkt je Datenbank-Sicherung, welche Dateien zu diesem Stand gehörten:

    <Sicherung>/Dokumente/aktuell/<Pfad in der Ablage>     zuletzt gesehener Stand jeder Datei
    <Sicherung>/Dokumente/alt/<JJJJ-MM-TT>/<Pfad>          ältere Stände (geändert oder gelöscht), ALT_TAGE lang
    <Sicherung>/<Sicherung>.dokumente.json                 Liste {Pfad: [Größe, Zeit]} zu dieser Sicherung

Auch die Serversicherung (server_sicherung, 27.11.2026) spiegelt so die Ablage am Server.

Liegt der Spiegel auf derselben Platte wie die Ablage, ist jede Datei im Spiegel ein Verweis (Hardlink) auf die Datei
der Ablage statt einer zweiten Kopie (Patrick 15.12.2026: keine doppelten Datenspeicherungen; Entscheidung 17.12.):
er belegt keinen Platz doppelt, eine in der Ablage gelöschte Datei bleibt aber über den Verweis rettbar. Ersetzt das
Programm eine Datei (neue Datei unter altem Namen), hält der Spiegel den alten Stand weiter. Nur Überschreiben an Ort
und Stelle und ein Plattenausfall sind dann nicht abgedeckt; dafür gehört der Spiegel auf eine andere Platte.

Gespiegelt wird nur, was sich geändert hat (Größe oder Zeit), die erste Sicherung dauert also am längsten. Nichts wird
in der Ablage gelöscht oder überschrieben, was neuer ist: zurückholen() legt nur fehlende Dateien und Dateien mit
anderem Stand zurück und verschiebt den abweichenden Stand vorher nach <Ablage>/_vor_Wiederherstellung/<Zeit>/.
Ohne Qt.
"""
import datetime
import filecmp
import json
import os
import shutil
from pathlib import Path

ORDNER = "Dokumente"
AKTUELL, ALT = "aktuell", "alt"
ANFRAGEN = "Anfragen"           # Spiegel der Anfrage-Akten (Mails, Dokumente, Verlauf), Anfragen zusammenführen
LISTE = ".dokumente.json"
ALT_TAGE = 60                   # Stände gelöschter Dateien so lange aufheben (dann die einzige Kopie)
ERSETZT_TAGE = 30               # Patrick 15.12.2026: ersetzte Stände (Original noch in der Ablage) nach 30 Tagen weg
VOR_WIEDERHERSTELLUNG = "_vor_Wiederherstellung"
ZEIT_TOLERANZ_NS = 2_000_000_000     # Netzlaufwerke und FAT speichern Zeiten auf 2 s genau
_AUSLASSEN = (".tmp", ".part", ".lock", ".neu")


def lang(p):
    """Pfad, der unter Windows auch über 260 Zeichen geht (Präfix \\\\?\\): der Spiegel liegt eine Ebene tiefer als die
    Ablage, lange Mail-Namen in Anfrage-Ordnern scheiterten sonst mit „[WinError 3] Das System kann den angegebenen
    Pfad nicht finden“ (Supportpaket 23.11.2026). Andere Systeme: unverändert."""
    if os.name != "nt":
        return Path(p)
    t = os.path.abspath(str(p))
    if t.startswith("\\\\?\\"):
        return Path(t)
    if t.startswith("\\\\"):                       # Netzlaufwerk \\server\freigabe
        return Path("\\\\?\\UNC\\" + t[2:])
    return Path("\\\\?\\" + t)


def ablage(db, vorgabe):
    """Ablage der Angebotsdokumente wie im Hauptfenster (Hauptfenster.ablage): mit gemeinsamem Ordner dessen
    Unterordner „Angebote“, sonst die eigene Ablage. Für die Sicherung beim Start, bevor das Fenster steht."""
    from . import ausgabe, teilen
    gemeinsam = teilen.unterordner(db, teilen.ANGEBOTE, "teilen_ablage", anlegen=True)
    return gemeinsam if gemeinsam is not None else ausgabe.ablageordner(db.einstellung("ablageordner"), vorgabe)


def _auslassen(rel):
    teile = Path(rel).parts
    name = teile[-1]
    return (name.startswith("~$") or name.startswith(".") or name.lower().endswith(_AUSLASSEN)
            or teile[0] == VOR_WIEDERHERSTELLUNG)


def bestand(ablage, auslassen=()):
    """{relativer Pfad (mit /): [Größe, mtime_ns]} aller Dateien der Ablage (ohne Office-Sperrdateien und Reste).
    auslassen: Ordnernamen direkt in der Ablage, die nicht dazugehören (z. B. Zwischenspeicher am Server)."""
    ablage = Path(ablage)
    ergebnis = {}
    for wurzel, ordner, dateien in os.walk(ablage):
        oben = Path(wurzel) == ablage
        ordner[:] = [o for o in ordner if not o.startswith(".") and o != VOR_WIEDERHERSTELLUNG
                     and not (oben and o in auslassen)]
        for d in dateien:
            p = Path(wurzel) / d
            rel = p.relative_to(ablage).as_posix()
            if _auslassen(rel):
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            ergebnis[rel] = [st.st_size, st.st_mtime_ns]
    return ergebnis


def _gleich(p, merkmal):
    try:
        st = p.stat()
    except OSError:
        return False
    return st.st_size == merkmal[0] and abs(st.st_mtime_ns - merkmal[1]) <= ZEIT_TOLERANZ_NS


def _kopieren(quelle, ziel, verweis=False):
    """Datei in den Spiegel legen: als Verweis (Hardlink, verweis=True) oder als Kopie. Ein Verweis, den das Laufwerk
    nicht kann, wird zur Kopie. Ergebnis: 'verweis' oder 'kopie'."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    neu = ziel.with_name(ziel.name + ".neu")
    try:
        neu.unlink()
    except FileNotFoundError:
        pass
    art = "kopie"
    if verweis:
        try:
            os.link(quelle, neu)
            art = "verweis"
        except OSError:
            pass
    if art == "kopie":
        shutil.copy2(quelle, neu)
    os.replace(neu, ziel)
    return art


def _dieselbe(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def verweis_moeglich(ablage, sicherungsordner):
    """True, wenn Ablage und Spiegel auf derselben Platte liegen (dann Verweise statt Kopien)."""
    from . import speicheranalyse
    return speicheranalyse.gleiches_laufwerk(ablage, sicherungsordner)


def spiegeln(ablage, sicherungsordner, liste_fuer=None, heute=None, ordner=ORDNER, auslassen=(), verweis=None):
    """Ablage in <sicherungsordner>/Dokumente spiegeln. liste_fuer: Pfad der Datenbank-Sicherung, neben die die Liste
    <name>.dokumente.json kommt. ordner: anderer Spiegel-Ordner (ANFRAGEN: die Anfrage-Akten, 20.11.2026).
    verweis: Verweise statt Kopien (None = selbst entscheiden: ja auf derselben Platte). Vorhandene volle Kopien
    gleichen Inhalts werden dabei zu Verweisen (nach Inhaltsvergleich).
    Ergebnis: dict(neu=…, geaendert=…, weg=…, dateien=…, bytes=…, verweise=…, frei=…, fehler=[…])."""
    anzeige = Path(ablage)
    if verweis is None:
        verweis = verweis_moeglich(ablage, sicherungsordner)
    ablage, basis = lang(ablage), lang(Path(sicherungsordner) / ordner)
    aktuell = basis / AKTUELL
    heute = heute or datetime.date.today()
    alt = basis / ALT / heute.isoformat()
    jetzt = bestand(ablage, auslassen) if ablage.is_dir() else {}
    gespiegelt = bestand(aktuell) if aktuell.is_dir() else {}
    z = dict(neu=0, geaendert=0, weg=0, dateien=len(jetzt), bytes=sum(m[0] for m in jetzt.values()), verweise=0,
             frei=0, fehler=[])
    for rel, merkmal in jetzt.items():
        ziel = aktuell / rel
        if rel in gespiegelt and _gleich(ziel, merkmal):
            if verweis and not _dieselbe(ablage / rel, ziel):
                try:                                # alte volle Kopie gleichen Inhalts -> Verweis
                    if filecmp.cmp(ablage / rel, ziel, shallow=False) and \
                            _kopieren(ablage / rel, ziel, verweis=True) == "verweis":
                        z["verweise"] += 1
                        z["frei"] += merkmal[0]
                except OSError as e:
                    z["fehler"].append(f"{rel}: {e}")
            continue
        try:
            if ziel.exists():                       # alter Stand wandert nach alt/<heute>
                (alt / rel).parent.mkdir(parents=True, exist_ok=True)
                os.replace(ziel, alt / rel)
                z["geaendert"] += 1
            else:
                z["neu"] += 1
            _kopieren(ablage / rel, ziel, verweis=verweis)
        except OSError as e:
            z["fehler"].append(f"{rel}: {e}")
    for rel in set(gespiegelt) - set(jetzt):       # in der Ablage gelöscht: Stand nach alt/<heute>
        try:
            (alt / rel).parent.mkdir(parents=True, exist_ok=True)
            os.replace(aktuell / rel, alt / rel)
            z["weg"] += 1
        except OSError as e:
            z["fehler"].append(f"{rel}: {e}")
    if liste_fuer is not None:
        ziel = listenpfad(liste_fuer)
        ziel.write_text(json.dumps(dict(ablage=str(anzeige), erstellt=datetime.datetime.now().isoformat(
            timespec="seconds"), dateien=jetzt), ensure_ascii=False), encoding="utf-8")
    aufraeumen(sicherungsordner, heute, ordner, ablage=ablage)
    if verweis:
        z["frei"] += _gleiche_alt_weg(basis / ALT, ablage)
    return z


def _gleiche_alt_weg(alt, ablage):
    """Ältere Stände, die genau der jetzigen Datei der Ablage gleichen (Kopie ohne eigenen Inhalt, z. B. nur mit neuer
    Zeit erneut gespiegelt), sofort entfernen; das Original ist da. Ergebnis: frei gewordene Bytes."""
    from . import protokoll
    frei = 0
    if not Path(alt).is_dir():
        return 0
    for tag in Path(alt).iterdir():
        if not tag.is_dir():
            continue
        for p in sorted(tag.rglob("*"), key=lambda p: -len(p.parts)):
            try:
                if p.is_file():
                    orig = Path(ablage) / p.relative_to(tag)
                    if orig.is_file() and not _dieselbe(orig, p) and p.stat().st_size == orig.stat().st_size \
                            and filecmp.cmp(orig, p, shallow=False):
                        g = p.stat().st_size
                        p.unlink()
                        frei += g
                elif p.is_dir() and not any(p.iterdir()):
                    p.rmdir()
            except OSError as e:
                protokoll.warnung(f"Dokumentenspiegel: {p.name} nicht geprüft ({e})")
        try:
            if not any(tag.iterdir()):
                tag.rmdir()
        except OSError:
            pass
    return frei


def listenpfad(sicherung):
    p = Path(sicherung)
    return p.with_name(p.stem + LISTE)


def aufraeumen(sicherungsordner, heute=None, ordner=ORDNER, ablage=None):
    """Ältere Stände aufräumen. Nach ERSETZT_TAGE Tagen fällt ein alter Stand weg, wenn die Datei in der Ablage
    (ablage) noch da ist (er ist dann nur ein ersetzter Zwischenstand, Patrick 15.12.2026: „Nur Kopien und
    Zwischenstände“); ein Stand einer gelöschten Datei ist deren letzte Kopie und bleibt ALT_TAGE Tage.
    Ergebnis: Anzahl entfernter Dateien bzw. Tagesordner."""
    heute = heute or datetime.date.today()
    alt = lang(Path(sicherungsordner) / ordner / ALT)
    if not alt.is_dir():
        return 0
    n = 0
    for o in alt.iterdir():
        try:
            tag = datetime.date.fromisoformat(o.name)
        except ValueError:
            continue
        tage = (heute - tag).days
        if tage > ALT_TAGE:
            shutil.rmtree(o, ignore_errors=True)
            n += 1
        elif tage > ERSETZT_TAGE and ablage is not None and Path(ablage).is_dir():
            n += _ersetzte_weg(o, Path(ablage))
    return n


def _ersetzte_weg(tag_ordner, ablage):
    """Alte Stände im Tagesordner entfernen, deren Datei in der Ablage noch existiert; leere Ordner danach weg."""
    n = 0
    for p in sorted(Path(tag_ordner).rglob("*"), key=lambda p: -len(p.parts)):
        try:
            if p.is_file():
                if (ablage / p.relative_to(tag_ordner)).is_file():
                    p.unlink()
                    n += 1
            elif p.is_dir() and not any(p.iterdir()):
                p.rmdir()
        except OSError:
            continue
    try:
        if not any(Path(tag_ordner).iterdir()):
            Path(tag_ordner).rmdir()
    except OSError:
        pass
    return n


def liste(sicherung):
    """Dokumentenliste einer Datenbank-Sicherung oder None (ältere Sicherung, Ablage nicht gesichert)."""
    p = listenpfad(sicherung)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _finden(basis, rel, merkmal):
    """Gespiegelte Datei mit genau diesem Stand: aktuell, sonst die älteren Stände (neueste zuerst)."""
    kandidaten = [basis / AKTUELL / rel]
    alt = basis / ALT
    if alt.is_dir():
        kandidaten += [o / rel for o in sorted(alt.iterdir(), reverse=True)]
    for k in kandidaten:
        if _gleich(k, merkmal):
            return k
    return None


def zurueckholen(sicherung, ablage, jetzt=None):
    """Dateien der Ablage auf den Stand der Datenbank-Sicherung bringen: fehlende zurücklegen, abweichende ersetzen
    (der abweichende Stand wird vorher nach <Ablage>/_vor_Wiederherstellung/<Zeit>/ verschoben). Dateien, die erst
    später entstanden sind, bleiben unberührt. Ergebnis: dict(zurueck=…, ersetzt=…, unveraendert=…, fehlt=[…])."""
    daten = liste(sicherung)
    if daten is None:
        return None
    ablage, basis = lang(ablage), lang(Path(sicherung).parent / ORDNER)
    jetzt = jetzt or datetime.datetime.now()
    beiseite = ablage / VOR_WIEDERHERSTELLUNG / f"{jetzt:%Y-%m-%d_%H%M%S}"
    z = dict(zurueck=0, ersetzt=0, unveraendert=0, fehlt=[])
    for rel, merkmal in daten["dateien"].items():
        ziel = ablage / rel
        if _gleich(ziel, merkmal):
            z["unveraendert"] += 1
            continue
        quelle = _finden(basis, rel, merkmal)
        if quelle is None:
            z["fehlt"].append(rel)
            continue
        if ziel.exists():
            (beiseite / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ziel, beiseite / rel)
            z["ersetzt"] += 1
        else:
            z["zurueck"] += 1
        _kopieren(quelle, ziel)
    return z


def text(z):
    """Kurzer Text für Meldung und Protokoll."""
    if z is None:
        return "Zu dieser Sicherung gibt es keine gesicherten Angebotsdokumente."
    if "zurueck" in z:
        t = (f"Angebotsdokumente: {z['zurueck']} zurückgelegt, {z['ersetzt']} ersetzt (vorheriger Stand in "
             f"{VOR_WIEDERHERSTELLUNG}), {z['unveraendert']} unverändert")
        return t + (f", {len(z['fehlt'])} nicht mehr in der Sicherung" if z["fehlt"] else "") + "."
    t = f"Angebotsdokumente gesichert: {z['dateien']} Dateien ({z['neu']} neu, {z['geaendert']} geändert)"
    return t + (f", {len(z['fehler'])} nicht lesbar" if z["fehler"] else "") + "."
