"""Austauschweg: wie die Arbeitsplätze ihre Daten tauschen (Plan Server-Synchronisation, Patrick 30.10.2026, Schritt 1).

teilen.py, nummern.py, Anfragen, Angebotsordner und Sicherung greifen nicht mehr selbst auf den gemeinsamen Ordner zu,
sondern nur über diese Schnittstelle. Heute gibt es genau einen Weg, den gemeinsamen Ordner (OrdnerWeg); Aufbau der
Dateien und Verhalten sind dieselben wie vorher. Später kommt ein Server als zweiter Weg mit denselben Aufgaben dazu:

- Daten der Mitarbeiter: eigene Hauptdatei finden, die der Kollegen auflisten und lokal holen, eigene Daten ablegen
- Nummern: höchsten belegten Zählerstand eines Bereichs (Nummern, AB-Nummern) lesen und einen Zählerstand exklusiv belegen
- Dateien: Unterordner für Anfragen, Angebotsordner und Sicherungen; einzelne Dateien lesen und atomar schreiben
  (Admin-Vorgaben, admin_schutz.py)

Gemeinsamen Ordner ausbauen (Patrick 31.10.2026, Paket A): Uhr des Ordners messen (Prüfdatei), Konfliktkopien von
OneDrive/SharePoint, Dropbox oder Nextcloud finden, Geschwindigkeit und Reste abgebrochener Schreibvorgänge prüfen.
"""
import datetime
import json
import os
import shutil
import time
from pathlib import Path

PRAEFIX = "Rohrlaser_"
ENDUNG = ".sqlite"
HAUPT = "haupt.sqlite"
MONAT_PRAEFIX = "Angebote_"
NUMMER_ENDUNG = ".nummer"
ARCHIV = "Archiv"               # Ordner ausgeschiedener Mitarbeiter (Paket C), werden nicht mehr gelesen
UHR_DATEI = "uhr.pruef"         # Prüfdatei je Mitarbeiter: ihren Zeitstempel setzt das Netzlaufwerk (Ordner-Uhr)
TEST_DATEI = "ordner_test.tmp"  # Geschwindigkeitsprüfung (Ordner prüfen), wird gleich wieder gelöscht
NEU = ".neu"                    # Zwischendateien beim Austauschen; bleiben nur nach einem Abbruch liegen
UMZUG_DATEI = "UMGEZOGEN.json"  # im alten gemeinsamen Ordner nach dem Umzug (Paket F2): wohin, wer, wann, fertig
GEPRUEFTE_BEREICHE = ("Nummern", "AB-Nummern", "Admin")    # Unterordner, in denen Konfliktkopien gesucht werden
KOPIE_TRENNER = (" ", "-", "(", "_")    # OneDrive „name-PC.ext“, „name (1).ext“, Dropbox/Nextcloud „name (… Kopie …).ext“


def datei_name(k):
    return f"{PRAEFIX}{k}{ENDUNG}"


def ordner_name(k):
    return f"{PRAEFIX}{k}"


def lokal_kopieren(quelle, ziel):
    """Datei in den Zwischenspeicher kopieren (nur wenn neu oder geändert): so liest das Programm nie eine Datei, die
    gerade ausgetauscht oder synchronisiert wird."""
    st = quelle.stat()
    merk = ziel.with_suffix(".stand")
    stand = f"{st.st_size}|{st.st_mtime_ns}"
    if ziel.exists() and merk.exists() and merk.read_text() == stand:
        return ziel
    tmp = ziel.with_name(ziel.name + ".neu")
    shutil.copyfile(quelle, tmp)
    os.replace(tmp, ziel)
    merk.write_text(stand)
    return ziel


def hinlegen_text(ziel, text):
    """Kleine Textdatei atomar ersetzen."""
    tmp = ziel.with_name(ziel.name + NEU)
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, ziel)


def hinlegen(quelle, ziel):
    """Datei in einem Schritt austauschen: erst daneben kopieren, dann umbenennen."""
    tmp = ziel.with_name(ziel.name + ".neu")
    try:
        shutil.copy2(quelle, tmp)
        os.replace(tmp, ziel)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


class OrdnerWeg:
    """Gemeinsamer Ordner (Netzlaufwerk, NAS, OneDrive/SharePoint): je Mitarbeiter ein Ordner Rohrlaser_<Kürzel> mit
    haupt.sqlite und Monatsdateien (Format 2), alte Einzeldateien Rohrlaser_<Kürzel>.sqlite (Format 1) werden gelesen."""
    art = "ordner"

    def __init__(self, pfad):
        self.pfad = Path(pfad)

    def __str__(self):
        return str(self.pfad)

    def erreichbar(self):
        """Ordner da und nicht umgezogen (nach dem Umzug gilt der alte Ordner als nicht erreichbar: nichts wird mehr
        hineingeschrieben, neue Angebote bekommen vorläufige Nummern, bis der Arbeitsplatz umgestellt ist).
        Netzlaufwerk nach einem Windows-Neustart noch getrennt (Z: fehlt, \\\\server\\freigabe ist da): derselbe
        Ordner über den UNC-Pfad (netzpfad, 26.11.2026). Antwortet die Freigabe nicht binnen netzpfad.ZEITLIMIT_S,
        gilt sie als nicht erreichbar (Plan B Server-/Netzausfall 02.12.2026)."""
        from . import netzpfad
        if netzpfad.ist_ordner(self.pfad):          # mit Zeitlimit: Netz weg hält die Oberfläche nicht fest (Plan B)
            netzpfad.merken(self.pfad)
        else:
            unc = netzpfad.ersatz(self.pfad)
            if unc is None:
                return False
            self.pfad = unc
        return not (self.pfad / UMZUG_DATEI).is_file()

    def umgezogen(self):
        """Hinweis des Admins nach dem Umzug (dict: neu, von, zeit, fertig) oder None."""
        try:
            d = json.loads((self.pfad / UMZUG_DATEI).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return d if isinstance(d, dict) and d.get("neu") else None

    def umziehen(self, ziel, von="", fortschritt=None):
        """Ganzen gemeinsamen Ordner nach ziel kopieren (Paket F2). Zuerst kommt der Hinweis UMGEZOGEN.json in den
        alten Ordner (ab da schreibt niemand mehr hinein), dann wird kopiert und geprüft (Anzahl und Größe der Dateien),
        zuletzt der Hinweis auf „fertig“ gesetzt. Geht etwas schief, verschwindet der Hinweis wieder (der alte Ordner
        gilt weiter). ziel muss leer sein oder fehlen. fortschritt(n, gesamt). Ergebnis: dict(dateien, bytes)."""
        ziel = Path(ziel)
        quelle = self.pfad.resolve()
        z = ziel.resolve() if ziel.exists() else ziel.absolute()
        if z == quelle or quelle in z.parents or z in quelle.parents:
            raise OSError("Der neue Ordner darf nicht im alten liegen (und umgekehrt).")
        if ziel.exists() and any(ziel.iterdir()):
            raise OSError(f"Der neue Ordner ist nicht leer: {ziel}")
        if self.umgezogen():
            raise OSError(f"Der Ordner ist schon umgezogen nach {self.umgezogen()['neu']}.")
        merk = self.pfad / UMZUG_DATEI
        hinweis = dict(neu=str(ziel), von=von, zeit=datetime.datetime.now().isoformat(timespec="seconds"), fertig=False)
        hinlegen_text(merk, json.dumps(hinweis, ensure_ascii=False))
        try:
            dateien = [p for p in self.pfad.rglob("*") if p.is_file() and p.name != UMZUG_DATEI
                       and not p.name.endswith(NEU)]
            ziel.mkdir(parents=True, exist_ok=True)
            summe = 0
            for i, p in enumerate(dateien, 1):
                d = ziel / p.relative_to(self.pfad)
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, d)
                summe += p.stat().st_size
                if fortschritt:
                    fortschritt(i, len(dateien))
            for p in dateien:                   # prüfen: alles da, gleich groß
                d = ziel / p.relative_to(self.pfad)
                if not d.is_file() or d.stat().st_size != p.stat().st_size:
                    raise OSError(f"Nach dem Kopieren fehlt oder unterscheidet sich: {d}")
        except BaseException:
            merk.unlink(missing_ok=True)
            raise
        hinweis["fertig"] = True
        hinlegen_text(merk, json.dumps(hinweis, ensure_ascii=False))
        return dict(dateien=len(dateien), bytes=summe)

    # -------------------------------------------------------------- Daten der Mitarbeiter
    def haupt(self, k):
        """Hauptdatei des Kürzels k (Format 2), sonst die alte Einzeldatei (Format 1), sonst None."""
        neu = self.pfad / ordner_name(k) / HAUPT
        if neu.is_file():
            return neu
        alt = self.pfad / datei_name(k)
        return alt if alt.is_file() else None

    def mitarbeiter(self, ich, sauber):
        """{Kürzel: Hauptdatei} der anderen Mitarbeiter (Format 2 vor der alten Einzeldatei). sauber: Kürzel prüfen."""
        out = {}
        for p in sorted(self.pfad.glob(f"{PRAEFIX}*")):
            name = p.name[len(PRAEFIX):]
            if name.endswith(ENDUNG):
                name = name[:-len(ENDUNG)]
            k = sauber(name)
            if not k or k == ich or k in out or p.name not in (datei_name(k), ordner_name(k)):
                continue
            h = self.haupt(k)
            if h is not None:
                out[k] = h
        return out

    def stand(self, haupt_dateien):
        """Größe und Zeit der Hauptdateien: unverändert = nichts Neues zu lesen."""
        out = []
        for k, p in haupt_dateien.items():
            st = p.stat()
            out.append((k, st.st_size, st.st_mtime_ns))
        return tuple(out)

    def teil(self, haupt, name):
        """Verweis auf eine Monatsdatei neben der Hauptdatei."""
        return haupt.parent / name

    def holen(self, quelle, ziel):
        """Datei eines Kollegen lokal holen (nur wenn geändert). Ergebnis: lokaler Pfad."""
        return lokal_kopieren(quelle, ziel)

    def ablegen(self, k, spiegel, teile, merk_name="hingelegt.json"):
        """Eigene Daten aus dem lokalen Spiegel ablegen: Monatsdateien zuerst (nur geänderte oder dort fehlende), die
        Hauptdatei zuletzt (sie verweist auf die Monate), entfallene Monate und die alte Einzeldatei weg.
        teile: {Monatsdatei: Prüfsumme}. OSError, wenn der Ordner nicht beschreibbar ist."""
        ziel_ordner = self.pfad / ordner_name(k)
        merk = spiegel / merk_name                  # {Monatsdatei: Prüfsumme} im gemeinsamen Ordner
        try:
            hingelegt = json.loads(merk.read_text()) if merk.exists() else {}
        except ValueError:
            hingelegt = {}
        if str(hingelegt.pop("_ordner", "")) != str(ziel_ordner):
            hingelegt = {}
        ziel_ordner.mkdir(exist_ok=True)
        for name, stand in teile.items():
            if hingelegt.get(name) != stand or not (ziel_ordner / name).is_file():
                hingelegt.pop(name, None)
                hinlegen(spiegel / name, ziel_ordner / name)
                hingelegt[name] = stand
                merk.write_text(json.dumps(dict(hingelegt, _ordner=str(ziel_ordner))))
        hinlegen(spiegel / HAUPT, ziel_ordner / HAUPT)
        for p in ziel_ordner.glob(f"{MONAT_PRAEFIX}*.sqlite"):
            if p.name not in teile:
                p.unlink(missing_ok=True)
        (self.pfad / datei_name(k)).unlink(missing_ok=True)      # alte Einzeldatei (Format 1) ist abgelöst

    # -------------------------------------------------------------- Nummern
    def _bereich(self, bereich, anlegen=False):
        o = self.pfad / bereich
        if anlegen:
            o.mkdir(exist_ok=True)
        return o

    def nummer_hoechste(self, bereich):
        """Höchster belegter Zählerstand im Bereich (Unterordner Nummern bzw. AB-Nummern)."""
        o = self._bereich(bereich, anlegen=True)
        return max((int(p.stem) for p in o.iterdir() if p.suffix == NUMMER_ENDUNG and p.stem.isdigit()), default=0)

    def nummer_belegen(self, bereich, n, text):
        """Zählerstand n exklusiv belegen: True, wenn er frei war (zwei Arbeitsplätze können dieselbe Datei nicht
        beide anlegen). text: Inhalt der Reservierung (Nummer, Kürzel, Rechner, Zeit)."""
        try:
            fd = os.open(self._bereich(bereich, anlegen=True) / f"{n:05d}{NUMMER_ENDUNG}",
                         os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        return True

    # -------------------------------------------------------------- Dateien
    def datei_lesen(self, *teile):
        """Inhalt (bytes) einer Datei im gemeinsamen Ordner, z. B. ("Admin", "admin_vorgaben.json"); None = fehlt."""
        try:
            return self.pfad.joinpath(*teile).read_bytes()
        except FileNotFoundError:
            return None

    def datei_schreiben(self, daten, *teile):
        """Datei atomar ersetzen (erst daneben schreiben, dann umbenennen); fehlende Unterordner werden angelegt."""
        ziel = self.pfad.joinpath(*teile)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_name(f"{ziel.name}.{os.getpid()}.neu")
        tmp.write_bytes(daten)
        os.replace(tmp, ziel)

    # -------------------------------------------------------------- Prüfungen (Ordner prüfen, Uhr)
    def uhr_messen(self, k):
        """Abweichung der Ordner-Uhr von der PC-Uhr in Sekunden (positiv: die PC-Uhr geht nach) oder None, wenn nicht
        messbar (zu langsam, Fehler). Eine kleine Datei wird ersetzt; ihren Zeitstempel setzt der Datei-Server (NAS,
        Windows-Server). Bei einem lokal synchronisierten Ordner (OneDrive) ist es die PC-Uhr selbst: Abweichung 0."""
        try:
            t0 = time.time()
            self.datei_schreiben(json.dumps({"kuerzel": k, "pc": t0}).encode(), ordner_name(k), UHR_DATEI)
            st = (self.pfad / ordner_name(k) / UHR_DATEI).stat()
            t1 = time.time()
        except OSError:
            return None
        if t1 - t0 > 3:
            return None         # zu langsam: die Messung wäre ungenau
        return st.st_mtime - (t0 + t1) / 2

    def geschwindigkeit(self, k, groesse=1 << 20):
        """Schreiben, Lesen und Löschen einer Testdatei im eigenen Ordner: {schreiben_s, lesen_s, mb_s}. OSError."""
        ordner = self.pfad / ordner_name(k)
        ordner.mkdir(exist_ok=True)
        p = ordner / TEST_DATEI
        daten = os.urandom(groesse)
        try:
            t0 = time.perf_counter()
            with open(p, "wb") as f:
                f.write(daten)
                f.flush()
                os.fsync(f.fileno())
            t1 = time.perf_counter()
            gelesen = p.read_bytes()
            t2 = time.perf_counter()
        finally:
            p.unlink(missing_ok=True)
        if gelesen != daten:
            raise OSError("Die Testdatei kam verändert zurück.")
        s = max(t1 - t0, 1e-6)
        return dict(schreiben_s=t1 - t0, lesen_s=t2 - t1, mb_s=groesse / (1 << 20) / s)

    def konfliktkopien(self, sauber):
        """Konfliktkopien im gemeinsamen Ordner: [{pfad, original, bereich, kuerzel}]. Gesucht wird in der obersten
        Ebene (Ordner/Dateien der Mitarbeiter), in jedem Mitarbeiter-Ordner und in Nummern, AB-Nummern, Admin.
        kuerzel: wem die Kopie gehört (Mitarbeiter-Ordner, Kürzel im Namen bzw. in der Nummern-Datei), sonst ""."""
        out = []
        if not self.erreichbar():
            return out
        oben = [p for p in self.pfad.iterdir()]
        namen = [p.name for p in oben]
        index = kopien_index(namen)
        for p in oben:
            if not p.name.startswith(PRAEFIX):
                continue
            o = kopie_von(p, namen, index)
            if o is not None:
                k = sauber(o[len(PRAEFIX):].removesuffix(ENDUNG))
                out.append(dict(pfad=p, original=o, bereich="", kuerzel=k))
            elif p.is_dir():
                k = sauber(p.name[len(PRAEFIX):])
                inhalt = list(p.iterdir())
                drin = [q.name for q in inhalt]
                index_drin = kopien_index(drin)
                for q in inhalt:
                    o = kopie_von(q, drin, index_drin)
                    if o is not None:
                        out.append(dict(pfad=q, original=o, bereich=p.name, kuerzel=k))
        for b in GEPRUEFTE_BEREICHE:
            o_ = self.pfad / b
            if not o_.is_dir():
                continue
            inhalt = list(o_.iterdir())
            drin = [q.name for q in inhalt]
            index_drin = kopien_index(drin)
            for q in inhalt:
                o = kopie_von(q, drin, index_drin)
                if o is None:
                    continue
                k = ""
                if q.suffix == NUMMER_ENDUNG:
                    try:
                        zeilen = q.read_text(encoding="utf-8", errors="replace").splitlines()
                        k = sauber(zeilen[1]) if len(zeilen) > 1 else ""
                    except OSError:
                        pass
                out.append(dict(pfad=q, original=o, bereich=b, kuerzel=k))
        return out

    def reste(self, k=None, alter_s=3600):
        """Zwischendateien (*.neu) älter als alter_s in den Mitarbeiter-Ordnern (k: nur dessen) und in Admin."""
        out = []
        if not self.erreichbar():
            return out
        jetzt = time.time()
        ordner = [self.pfad / ordner_name(k)] if k else [p for p in self.pfad.glob(f"{PRAEFIX}*") if p.is_dir()]
        for o in ordner + [self.pfad / "Admin"]:
            if not o.is_dir():
                continue
            for q in o.glob(f"*{NEU}"):
                try:
                    if jetzt - q.stat().st_mtime > alter_s:
                        out.append(q)
                except OSError:
                    pass
        return out

    # -------------------------------------------------------------- Ausgeschiedene Mitarbeiter (Paket C)
    def archivieren(self, k, stempel):
        """Ordner (und alte Einzeldatei) des Kürzels k nach Archiv/Rohrlaser_<K>_<stempel> verschieben: er wird
        nicht mehr gelesen, bleibt aber erhalten. Ergebnis: Zielordner. OSError."""
        ziel = self.pfad / ARCHIV / f"{ordner_name(k)}_{stempel}"
        ziel.mkdir(parents=True, exist_ok=False)
        for q in (self.pfad / ordner_name(k), self.pfad / datei_name(k)):
            if q.exists():
                shutil.move(str(q), str(ziel / q.name))
        return ziel

    def archiviert(self, k):
        """Wurde das Kürzel k als ausgeschieden archiviert (Archiv/Rohrlaser_<K>_…)?"""
        a = self.pfad / ARCHIV
        return a.is_dir() and any(a.glob(f"{ordner_name(k)}_*"))

    def unterordner(self, name, anlegen=False):
        """Unterordner (Anfragen, Angebote, Sicherungen) oder None, wenn der Ordner nicht erreichbar ist."""
        if not self.erreichbar():
            return None
        u = self.pfad / name
        if anlegen:
            try:
                u.mkdir(exist_ok=True)
            except OSError:
                return None
        return u


def _stamm_endung(n):
    e = Path(n).suffix
    return (n[:-len(e)], e) if e else (n, "")


def kopien_index(namen):
    """Namen eines Ordners nach Stamm (ohne Endung): {Stamm: [(Stelle in namen, Name, Endung)]} für kopie_von. Einmal
    je Ordner gebaut, damit die Suche nicht jede Datei mit jeder vergleicht (Prüfung „Programm langsam“ 04.11.2026:
    bei vielen Nummern-Dateien dauerte jedes Schreiben in den gemeinsamen Ordner sonst Sekunden)."""
    index = {}
    for i, n in enumerate(namen):
        stamm, endung = _stamm_endung(n)
        index.setdefault(stamm, []).append((i, n, endung))
    return index


def kopie_von(p, namen, index=None):
    """Name der Originaldatei, von der p eine Konfliktkopie ist (OneDrive „haupt-PC01.sqlite“, „00042 (1).nummer“,
    Dropbox „haupt (Konflikt-Kopie …).sqlite“), oder None. namen: Namen im selben Ordner; das Original muss dabei sein
    (eine Kopie entsteht nur neben dem Original), die Endung gleich und der Zusatz durch Leerzeichen, - , ( oder _
    abgetrennt. index: kopien_index(namen), wenn schon gebaut (gleiches Ergebnis, schneller)."""
    name = p.name
    if index is None:
        index = kopien_index(namen)
    # Der Zusatz beginnt mit einem Trenner, also ist der Stamm des Originals der Name bis zu einem Trenner
    kandidaten = []
    for j, c in enumerate(name):
        if c in KOPIE_TRENNER:
            kandidaten += index.get(name[:j], ())
    for _, n, endung in sorted(kandidaten):         # wie früher: der erste passende Name in namen
        if n == name:
            continue
        stamm = n[:len(n) - len(endung)] if endung else n
        if endung != (p.suffix if endung else ""):
            continue
        rest = name[len(stamm):len(name) - len(endung)] if endung else name[len(stamm):]
        if rest and rest[0] in KOPIE_TRENNER and not rest.endswith(NEU):
            return n
    return None


def weg(ordner):
    """Austauschweg zum eingetragenen gemeinsamen Ordner (Path oder None)."""
    return OrdnerWeg(ordner) if ordner is not None else None
