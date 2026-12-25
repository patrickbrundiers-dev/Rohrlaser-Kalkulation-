"""Programmstart: python -m rohrlaser (Entwicklung) bzw. Rohrlaser-Angebotskalkulation.exe.

Wo die Datendatei liegt, entscheidet orte.py: portabel (Portabel.ini im ZIP) im Ordner 'Daten' neben dem Programm,
installiert im Benutzerprofil (%LOCALAPPDATA%\\Rohrlaser Angebotskalkulation\\Daten).
--daten ORDNER     anderer Datenordner
--info             Datenort, Art (portabel/installiert) und Inhalt der Datendatei als JSON schreiben (--ergebnis DATEI)
                   und beenden; legt die Datendatei an, wenn es sie noch nicht gibt (Build-Test des Installers)
--selbsttest       Fenster aufbauen, alle Reiter einmal anzeigen, einen Beispielangebot anlegen, optimieren,
                   Staffelpreise, PDFs und CSV-Export erzeugen, beenden (Rückgabewert 0 = in Ordnung);
                   mit --step DATEI … zusätzlich STEP-Dateien messen und übernehmen, mit --ergebnis DATEI
                   das Protokoll in eine Textdatei schreiben (die .exe hat keine Konsole).
--step DATEI …     (ohne --selbsttest) nur STEP-Dateien ohne Fenster in einer temporären Datendatei messen und
                   übernehmen; Ergebnis als JSON in --ergebnis DATEI (Positionen, Protokoll, Fehler); 0 = in Ordnung.
--update-test QUELLE  Update aus QUELLE (Pfad einer Dateiliste Update.json; Adressen lehnt update ab) bei offenem
                   Hauptfenster einspielen und beenden; --alle tauscht jede Programmdatei aus (prüft im Build,
                   dass sich die laufende .exe und alle geladenen Bibliotheken austauschen lassen).
--nach-update ERGEBNIS  Start durch das Update (ok, abgebrochen, fehler): wartet, bis die alte Version
                   die Datensperre freigegeben hat, und meldet das Ergebnis in der Statuszeile.
Lizenz: nur der normale Start prüft sie (lizenz.py, Ordner Lizenz im Datenordner); --selbsttest und --update-test
arbeiten mit einer temporären Datendatei und brauchen keine. --info schreibt Zustand und Rechner-ID mit aus.
"""
import argparse
import contextlib
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

from . import NAME, VERSION
from .klartext import fehler_text


NACH_UPDATE_WARTEN_S = 30      # so lange wartet der Neustart nach dem Update auf die Datensperre der alten Version
NACH_UPDATE_TEXT = dict(ok="Update eingespielt: {stand}.",
                        abgebrochen="Update abgebrochen, das Programm ist unverändert ({stand}).",
                        fehler="Update nicht gelungen, das Programm ist unverändert ({stand}).")


def sperre_holen(orte_modul, ordner, warten_s=0, schlafen=None):
    """Datensperre holen; nach einem Update bis zu warten_s warten, bis die alte Version sie freigegeben hat."""
    import time
    ende = time.monotonic() + warten_s
    while True:
        try:
            return orte_modul.Sperre(ordner)
        except orte_modul.Gesperrt:
            if time.monotonic() >= ende:
                raise
            (schlafen or time.sleep)(0.5)


def programmordner():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


@contextlib.contextmanager
def probe_ordner():
    """Zeitordner für Selbsttest und Update-Test mit eigenem PostgreSQL. Neben dem Programm statt im Temp-Ordner:
    unter Windows legt initdb als Administrator mit eingeschränktem Konto an und kommt in einen Temp-Ordner (nur der
    eigene Benutzer) nicht hinein. Danach werden die Server gestoppt und der Ordner gelöscht."""
    import shutil
    from . import datenspeicher
    basis = programmordner() if getattr(sys, "frozen", False) else Path(tempfile.gettempdir())
    ordner = basis / f"_probe_{os.getpid()}_{time.time_ns() % 10**9}"    # kein mkdtemp (nur eigener Benutzer)
    ordner.mkdir(parents=True)
    try:
        yield str(ordner)
    finally:
        datenspeicher.alle_stoppen()
        try:                                    # Rechenmerker im Probeordner schließen (Windows: offene Datei)
            from . import dauermerker
            if dauermerker.ordner() is not None and ordner in Path(dauermerker.ordner()).parents:
                dauermerker.einrichten(None)
        except Exception:                       # noqa: BLE001 - Aufräumen darf den Test nicht abbrechen
            from . import protokoll
            protokoll.warnung("Rechenmerker im Probeordner nicht geschlossen")
        for _ in range(10):                     # Windows gibt Dateien gestoppter Prozesse etwas verzögert frei
            shutil.rmtree(ordner, ignore_errors=True)
            if not ordner.exists():
                break
            time.sleep(0.5)


def deutsch(app):
    """Deutsche Texte für Qt-Standarddialoge (Ja/Nein, Abbrechen, Dateiauswahl), falls die Übersetzung dabei ist."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    uebersetzung = QTranslator(app)
    if uebersetzung.load(QLocale(QLocale.German, QLocale.Germany), "qtbase", "_",
                         QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(uebersetzung)


# Beispielangebot für den Selbsttest (Profile und Werkstoffe aus den Beispieldaten)
BEISPIEL = [dict(pos=10, artikel="BSP-001", bezeichnung="Holm", profil_id="RR 42,4x2,0", werkstoff_id="S235-10219",
                 laenge=1250, stueck=12, schneidweg=266.4, einstiche=2),
            dict(pos=20, artikel="BSP-002", bezeichnung="Strebe", profil_id="RR 42,4x2,0", werkstoff_id="S235-10219",
                 laenge=860, stueck=20, schneidweg=330, einstiche=4, gewinde="2xM6"),
            dict(pos=30, artikel="BSP-003", bezeichnung="Rahmen", profil_id="QR 40x40x3", werkstoff_id="S235-10219",
                 laenge=2150, stueck=6, schneidweg=345, einstiche=3)]


def hilfsprozesse_pruefen(db, aid):
    """Schnittpläne einmal auf 2 Hilfsprozessen (parallel.py, in der .exe: --optimierer) und einmal selbst rechnen;
    beide Ergebnisse müssen gleich sein. Ergebnis: Zeile für das Protokoll."""
    from . import parallel, rechnen
    kopf, pos, k, tab = db.angebot(aid), db.positionen(aid), db.kontext(), db.tabellen()
    einst = rechnen.einstellungen_angebot(kopf, db.einstellungen())
    allein = json.dumps(rechnen.optimieren(kopf, pos, k, tab, einst), sort_keys=True, default=repr)
    alt = parallel.anzahl_prozesse
    parallel.anzahl_prozesse = lambda auftraege: 2
    try:
        verteilt = json.dumps(rechnen.optimieren(kopf, pos, k, tab, einst), sort_keys=True, default=repr)
        n = len(parallel._helfer)
    finally:
        parallel.anzahl_prozesse = alt
        parallel.beenden()
    if n != 2:
        raise RuntimeError("Hilfsprozesse für Schnittpläne starten nicht")
    if verteilt != allein:
        raise RuntimeError("Schnittpläne auf Hilfsprozessen anders als selbst gerechnet")
    return "Schnittpläne auf 2 Hilfsprozessen: gleiches Ergebnis"


def selbsttest(app, ergebnis, step_dateien=()):
    from .datenbank import Datenbank
    from .fenster import Hauptfenster
    protokoll = []
    try:
        befund = echtheit_pruefen()
        if befund:
            raise RuntimeError(f"Programmdateien: {befund}")
        protokoll.append("Programmdateien: " + ("unverändert" if getattr(sys, "frozen", False) else "nicht geprüft"))
        with probe_ordner() as tmp:
            db = Datenbank(Path(tmp) / "rohrlaser.db")
            f = Hauptfenster(db, programmordner(), stumm=True)
            f.show()
            for i in range(f.reiter.count()):
                f.reiter.setCurrentIndex(i)
                app.processEvents()
                protokoll.append(f"Reiter {f.reiter.tabText(i)}: ok")
            protokoll.append("Stammdaten: " + ", ".join(f"{s.t.titel} {len(s.modell.daten)}" for s in f.seiten))
            aid = db.angebot_neu(dict(kunde="Selbsttest"))
            for p in BEISPIEL:
                db.position_neu(aid, p)
            seite = f.angebot_oeffnen(aid)
            if not seite.optimieren():
                raise RuntimeError("Optimierung fehlgeschlagen")
            protokoll.append(hilfsprozesse_pruefen(db, aid))
            for i in range(seite.reiter.count()):
                seite.reiter.setCurrentIndex(i)
                app.processEvents()
            e = seite.ergebnis
            db.einstellung_setzen("ablageordner", str(Path(tmp) / "Ablage"))
            if not seite.stufen:
                db.staffel_neu(aid, dict(schluessel=str(seite.positionen[0]["pos"]), menge=10))
                seite.neu_laden()
            sp = seite.staffelpreise_rechnen()
            if not sp or any(str(z.get("hinweis") or "").startswith("FEHLER") for z in sp):
                raise RuntimeError(f"Staffelpreise fehlerhaft: {sp}")
            protokoll.append(f"Staffelpreise: {len(sp)} Stufen, " + ", ".join(
                f"{z['menge']} {z['einheit']} {z['preis_einheit']:.2f} €" for z in sp))
            for art, aufruf in (("Angebot", seite.angebot_pdf), ("Werkstattpapiere", seite.werkstatt_pdf),
                                ("Kalkulation", seite.kalkulation_pdf), ("CSV-Export", seite.csv_export)):
                datei = aufruf()
                datei = datei[-1] if isinstance(datei, list) and datei else datei    # CSV: einzelne Dateien
                if not datei or Path(datei).stat().st_size < (300 if art == "CSV-Export" else 1000):    # CSV ist klein
                    raise RuntimeError(f"{art} nicht geschrieben")
                protokoll.append(f"{art}: {Path(datei).name} ({Path(datei).stat().st_size // 1024} KB)")
            # Etiketten mit QR-Code: reportlab lädt die Barcode-Module erst beim Import (0.9.231 fehlte code128)
            from . import etiketten
            datei = Path(tmp) / "Etiketten.pdf"
            n = etiketten.etiketten_pdf(datei, etiketten.etiketten(seite.kopf, seite.positionen))
            if not n or datei.stat().st_size < 1000:
                raise RuntimeError("Etiketten nicht geschrieben")
            protokoll.append(f"Etiketten: {n} ({datei.stat().st_size // 1024} KB)")
            protokoll.append(f"Angebot {seite.kopf['nummer']}: {len(seite.positionen)} Positionen, "
                             f"{len(e['stangen'])} Stangen, Stand {seite.stand_optimierung()}, "
                             f"Verkaufspreis {seite.kalk.zeilen and sum(z['preis_position'] or 0 for z in seite.kalk.zeilen):.2f}")
            if step_dateien:
                erg = seite.step_importieren(list(step_dateien), werkstoff=None, stueck=10)
                if not erg or len(erg["positionen"]) == 0:
                    raise RuntimeError("STEP-Import ohne Ergebnis")
                protokoll.append(f"STEP-Import: {len(erg['positionen'])} Positionen, "
                                 f"Protokoll {len(seite.prot.zeilen)} Zeilen")
                # Stutzen-Durchbruch (tests/step_selbsttest): rechnet in step.durchbruch_aus_messung (0.9.231 fehlte
                # numpy im Paket, der STEP-Import brach ab)
                stutzen = [p for p in seite.positionen if "Stutzen" in str(p.get("artikel") or "")]
                if any("Stutzen" in Path(d).name for d in step_dateien):
                    if not stutzen or not any('"Durchbruch"' in str(p.get("technik") or "") for p in stutzen):
                        raise RuntimeError("STEP-Import: Stutzen nicht als Durchbruch erkannt")
                    protokoll.append(f"STEP-Import: Durchbruch für Stutzen erkannt ({stutzen[0]['artikel']})")
                seite.optimieren()
                protokoll.append(f"Neu optimiert: {len(seite.ergebnis['stangen'])} Stangen")
            f.angebot_schliessen(aid)
            f.sicherung_erstellen()
            protokoll.append("Sicherung: ok")
            f.close()
            db.schliessen()
        protokoll.append("SELBSTTEST OK")
        code = 0
    except Exception:
        protokoll.append(traceback.format_exc())
        protokoll.append("SELBSTTEST FEHLER")
        code = 1
    text = "\n".join(protokoll)
    if ergebnis:
        Path(ergebnis).write_text(text, encoding="utf-8")
    else:
        print(text)
    return code


def step_test(app, ergebnis, step_dateien):
    """--step DATEI … ohne --selbsttest (Laptop-Test 29.11.2026): STEP-Dateien ohne Fenster in einer temporären
    Datendatei messen und übernehmen; Ergebnis als JSON (--ergebnis DATEI, sonst Konsole). Echte Daten, Lizenz und
    gemeinsamer Ordner bleiben unberührt. Rückgabewert 0 = jede Datei ergab mindestens eine Position."""
    from .datenbank import Datenbank
    from .fenster import Hauptfenster
    aus = dict(version=VERSION, dateien=[str(d) for d in step_dateien], positionen=[], protokoll=[], ok=False)
    code = 1
    try:
        fehlt = [d for d in step_dateien if not Path(d).is_file()]
        if fehlt:
            raise FileNotFoundError(f"Datei nicht gefunden: {', '.join(fehlt)}")
        with probe_ordner() as tmp:
            db = Datenbank(Path(tmp) / "rohrlaser.db")
            db.einstellung_setzen("ablageordner", str(Path(tmp) / "Ablage"))
            f = Hauptfenster(db, programmordner(), stumm=True)      # nie gezeigt: kein Fenster beim Benutzer
            try:
                aid = db.angebot_neu(dict(kunde="STEP-Test"))
                seite = f.angebot_oeffnen(aid)
                t0 = time.perf_counter()
                erg = seite.step_importieren(list(step_dateien), werkstoff=None, stueck=1)
                aus["sekunden"] = round(time.perf_counter() - t0, 2)
                app.processEvents()
                for p in seite.positionen:
                    aus["positionen"].append({k: p.get(k) for k in ("pos", "artikel", "bezeichnung", "profil_id",
                                                                    "werkstoff_id", "laenge", "stueck", "art")})
                aus["protokoll"] = [str(z) for z in getattr(getattr(seite, "prot", None), "zeilen", [])][:500]
                if not erg or not erg.get("positionen"):
                    raise RuntimeError("STEP-Import ohne Ergebnis")
                aus["ok"] = True
                code = 0
            finally:
                with contextlib.suppress(Exception):
                    f.close()
                with contextlib.suppress(Exception):
                    db.schliessen()
    except Exception as e:
        aus["fehler"] = fehler_text(e)
        aus["verlauf"] = traceback.format_exc()
    text = json.dumps(aus, ensure_ascii=False, indent=1, default=str)
    if ergebnis:
        Path(ergebnis).write_text(text, encoding="utf-8")
    else:
        print(text)
    return code


def update_test(app, quelle, ergebnis, alle):
    from .datenbank import Datenbank
    from .fenster import Hauptfenster
    from . import update
    protokoll = []
    try:
        if not getattr(sys, "frozen", False):
            raise RuntimeError("--update-test nur im fertigen Programm (sonst würde der Quellordner ausgetauscht)")
        with probe_ordner() as tmp:
            db = Datenbank(Path(tmp) / "rohrlaser.db")
            f = Hauptfenster(db, programmordner(), stumm=True)
            f.show()
            f.angebot_oeffnen(db.angebot_neu(dict(kunde="Update-Test")))
            app.processEvents()
            protokoll.append(f"Installiert: {update.stand_text(update.lokale_liste(programmordner()))}")
            f.close()
            db.schliessen()
            from . import datenspeicher
            datenspeicher.alle_stoppen()        # wie beim echten Update: PostgreSQL gibt pgsql/ frei
            online, plan = update.aktualisieren(programmordner(), quelle, alle=alle)
            protokoll.append(f"Online: {update.stand_text(online)}")
            if plan:
                protokoll.append(f"Ausgetauscht: {len(plan['neu'])} Dateien aus {len(plan['pakete'])} Paketen "
                                 f"({plan['groesse'] / 1e6:.1f} MB), entfernt: {len(plan['weg'])}")
            protokoll.append(f"Jetzt: {update.stand_text(update.lokale_liste(programmordner()))}")
        protokoll.append("UPDATE OK")
        code = 0
    except Exception:
        protokoll.append(traceback.format_exc())
        protokoll.append("UPDATE FEHLER")
        code = 1
    text = "\n".join(protokoll)
    if ergebnis:
        Path(ergebnis).write_text(text, encoding="utf-8")
    else:
        print(text)
    return code


def info(orte_, ergebnis):
    """--info: Orte und Inhalt der Datendatei (öffnet sie mit Sperre wie beim normalen Start)."""
    from . import orte
    from .datenbank import Datenbank, SCHEMA_VERSION, verbindung_info
    werte = dict(programm=str(orte_.programm), daten=str(orte_.daten), datei=str(orte_.datei),
                 ablage=str(orte_.ablage), portabel=orte_.portabel, grund=orte_.grund, schema_programm=SCHEMA_VERSION)
    try:
        sperre = orte.Sperre(orte_.daten)
        try:
            db = Datenbank(orte_.datei)
            try:
                from . import lizenz
                stelle = lizenz.LizenzStelle(lizenz.ordner(orte_.daten), db)
                z = stelle.pruefen()
                werte.update(lizenz=z.stufe, lizenz_text=stelle.text(), rechner_id=stelle.rechner,
                             lizenz_durchsetzung=z.durchsetzung)
                werte.update(verbindung_info(db.con))       # PostgreSQL: die Datendatei ist nur noch der Merker
            finally:
                db.schliessen()
        finally:
            sperre.freigeben()
        code = 0
    except Exception:
        werte["fehler"] = traceback.format_exc()
        code = 1
    text = json.dumps(werte, indent=1, ensure_ascii=False)
    if ergebnis:
        Path(ergebnis).write_text(text, encoding="utf-8")
    else:
        print(text)
    return code


def erster_start(orte_, frueher=None):
    """Noch keine Datendatei: vorhandene Daten übernehmen oder mit Beispieldaten beginnen. Hat eine andere Kopie des
    Programms schon Daten (zuletzt benutzter Datenordner, installierte Version; orte.fruehere_daten), wird die
    neueste mit einem Klick angeboten, samt Lizenz und Angebots-Ablage. Sonst Datendatei, Sicherung oder Export
    wählen. frueher: Kandidaten (Tests). Ergebnis: False, wenn das Programm beendet werden soll."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from . import orte
    from .datenbank import datei_uebernehmen
    frueher = orte.fruehere_daten(orte_) if frueher is None else frueher
    vorschlag = frueher[0] if frueher else None
    text = f"Hier gibt es noch keine Daten ({orte_.art}, Datenordner {orte_.daten}).\n\n"
    if vorschlag:
        text += (f"Gefunden: Daten der {'portablen' if vorschlag.get('art') == 'portabel' else 'installierten'} "
                 f"Version in\n{vorschlag['daten']}\n(zuletzt geändert {vorschlag['geaendert']:%d.%m.%Y %H:%M}).\n\n"
                 "Diese Daten übernehmen? Übernommen wird eine Kopie, die alte Version bleibt unverändert.")
    else:
        text += ("Vorhandene Daten aus einer anderen Programmversion übernehmen (Datendatei rohrlaser.db, eine "
                 "Sicherung oder eine Export-Datei)? Die Quelle bleibt dabei unverändert.")
    m = QMessageBox(QMessageBox.Question, NAME, text)
    gefunden = m.addButton("Diese Daten übernehmen", QMessageBox.AcceptRole) if vorschlag else None
    uebernehmen = m.addButton("Andere Daten wählen …" if vorschlag else "Daten übernehmen …",
                              QMessageBox.AcceptRole if not vorschlag else QMessageBox.ActionRole)
    m.addButton("Mit Beispieldaten beginnen", QMessageBox.RejectRole)
    if gefunden:
        m.setDefaultButton(gefunden)
    m.exec()
    if gefunden is not None and m.clickedButton() is gefunden:
        try:
            if (Path(vorschlag["daten"]) / orte.SPERRE).exists():
                try:        # läuft die alte Version noch, wäre die Kopie evtl. nicht auf dem letzten Stand
                    orte.Sperre(vorschlag["daten"]).freigeben()
                except orte.Gesperrt as e:
                    raise OSError(f"{e} Bitte die alte Version zuerst beenden.") from None
                except OSError:
                    pass        # Ordner nur lesbar: kopieren geht trotzdem
            i = datei_uebernehmen(vorschlag["datei"], orte_.datei)
            teile = orte.beiwerk_uebernehmen(vorschlag, orte_)
            QMessageBox.information(None, NAME, f"Daten übernommen: {i['anzahl'].get('angebote', 0)} Angebote aus "
                                    f"{vorschlag['daten']}" + (f", dazu {', '.join(teile)}" if teile else "") + ".")
            return True
        except OSError as e:
            QMessageBox.warning(None, NAME, f"Die Daten lassen sich nicht übernehmen:\n\n{fehler_text(e)}\n\n"
                                            "Bitte die Datei von Hand wählen.")
            uebernehmen = m.clickedButton()
    while m.clickedButton() is uebernehmen:
        datei, _ = QFileDialog.getOpenFileName(None, "Daten übernehmen", str(vorschlag["daten"] if vorschlag
                                                                                 else Path.home()),
                                               "Datendatei, Sicherung oder Export (*.db *.zip)")
        if not datei:
            return True
        try:
            i = datei_uebernehmen(datei, orte_.datei)
            QMessageBox.information(None, NAME, f"Daten übernommen: {i['anzahl'].get('angebote', 0)} Angebote "
                                                f"aus {datei}.")
            return True
        except OSError as e:
            QMessageBox.warning(None, NAME, f"Die Daten lassen sich nicht übernehmen:\n\n{fehler_text(e)}")
    return True


@contextlib.contextmanager
def umstellung_anzeigen(datei):
    """Liegt noch eine SQLite-Datendatei vor (erster Start nach dem Update auf PostgreSQL), öffnet Datenbank() sie
    und stellt einmalig um (datenspeicher.bereitstellen). Solange zeigt ein kleines Fenster, was passiert."""
    from . import datenspeicher
    fenster = None
    if Path(datei).is_file() and Path(datei).stat().st_size > 0 and datenspeicher.art(datei) == datenspeicher.SQLITE:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QLabel
        fenster = QLabel("Die Daten werden einmalig in die neue Datenbank (PostgreSQL) übernommen.\n\n"
                         "Vorher wird gesichert, danach wird jede Tabelle verglichen. Das dauert je nach Datenmenge "
                         "bis zu einigen Minuten. Bitte das Programm nicht schließen.")
        fenster.setWindowTitle(NAME)
        fenster.setWindowFlag(Qt.WindowStaysOnTopHint)
        fenster.setMargin(24)
        fenster.setWordWrap(True)
        fenster.setMinimumWidth(460)
        fenster.show()
        QApplication.processEvents()
        from . import protokoll
        protokoll.info(f"Umstellung der SQLite-Datendatei {datei} auf PostgreSQL beginnt")
    try:
        yield
    finally:
        if fenster is not None:
            fenster.close()
            fenster.deleteLater()


def oeffnen_fehlgeschlagen(orte_, fehler):
    """Datendatei lässt sich nicht öffnen: Sicherung wählen und an ihre Stelle legen (die defekte Datei wird
    verschoben, nicht gelöscht). Ergebnis: True, wenn es noch einmal versucht werden soll."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from . import datenspeicher
    from .datenbank import datei_uebernehmen
    if isinstance(fehler, datenspeicher.UmstellFehler):     # PostgreSQL: kein Weiterarbeiten auf SQLite
        from . import protokoll
        protokoll.info(f"Datenbank nicht bereit: {fehler}")
        text = (f"Die Datenbank (PostgreSQL) dieses PCs ist nicht bereit:\n\n{fehler}\n\nEs wurden keine Daten "
                "geändert. Bitte das Programm noch einmal starten; hilft das nicht, den Ordner Daten\\pg und den "
                "Programmordner beim Virenscanner als Ausnahme eintragen oder den Support-Bericht senden (Hilfe → "
                "Support). Oder eine Sicherung wiederherstellen:")
    else:
        text = (f"Die Datendatei in {orte_.daten} lässt sich nicht öffnen:\n\n{fehler}\n\nEine Sicherung "
                "wiederherstellen? Die jetzige Datei bleibt im Ordner Sicherung erhalten.")
    m = QMessageBox(QMessageBox.Critical, NAME, text)
    zurueck = m.addButton("Sicherung wiederherstellen …", QMessageBox.AcceptRole)
    m.addButton("Beenden", QMessageBox.RejectRole)
    m.exec()
    if m.clickedButton() is not zurueck:
        return False
    datei, _ = QFileDialog.getOpenFileName(None, "Sicherung wiederherstellen", str(orte_.daten / "Sicherung"),
                                           "Sicherung oder Export (*.db *.zip)")
    if not datei:
        return False
    try:
        datei_uebernehmen(datei, orte_.datei)
        return True
    except OSError as e:
        QMessageBox.critical(None, NAME, f"Die Sicherung lässt sich nicht wiederherstellen:\n\n{fehler_text(e)}")
        return False


def echtheit_pruefen():
    """Befund der Prüfung der eigenen Programmdateien (echtheit.py); nur im ausgelieferten Programm (.exe)."""
    from . import echtheit, protokoll
    if not getattr(sys, "frozen", False):
        return ""
    start = time.perf_counter()
    try:            # Reste früherer Module (Ordner von Hand überschrieben) wegräumen, sie zählen ohnehin nicht
        from . import update
        weg, bleibt = update.reste_wegraeumen(programmordner())
        if weg or bleibt:
            protokoll.info("Programmdateien: Reste früherer Versionen " + (f"weggeräumt: {', '.join(weg)}" if weg
                           else "") + (f"; nicht verschiebbar (ohne Bedeutung): {', '.join(bleibt)}" if bleibt
                                       else ""))
    except Exception as e:      # noqa: BLE001 – Aufräumen darf den Start nie stören
        protokoll.warnung(f"Reste früherer Versionen nicht weggeräumt ({e})")
    befund = echtheit.pruefen(programmordner())
    protokoll.info(f"Programmdateien: {'keine Dateiliste' if befund is None else befund or 'unverändert'} "
                   f"({time.perf_counter() - start:.2f} s)")
    return befund or ""


def lizenz_pruefen(orte_, db):
    """Lizenzzustand beim Start (schaltet die Datenbank ggf. in den Lesemodus). Ein unerwarteter Fehler der Prüfung
    wird protokolliert; vor Stufe 2 startet das Programm dann ohne Lizenzprüfung, ab Stufe 2 im Lesemodus (sonst
    ließe sich die Lizenz umgehen, indem man die Prüfung zum Absturz bringt). Daten bleiben immer lesbar."""
    from . import lizenz, protokoll
    try:
        stelle = lizenz.LizenzStelle(lizenz.ordner(orte_.daten), db, veraendert=echtheit_pruefen())
        z = stelle.pruefen()
        protokoll.info(f"Lizenz: {z.stufe} – {stelle.text()}")
        return stelle
    except Exception:       # noqa: BLE001
        protokoll.info("Lizenzprüfung fehlgeschlagen:\n" + traceback.format_exc())
        try:
            if lizenz.durchsetzung_aktiv():
                db.lesemodus("Lizenzprüfung fehlgeschlagen – bitte Patrick melden (Hilfe → Lizenz …)")
        except Exception:   # noqa: BLE001
            protokoll.info("Lesemodus nach fehlgeschlagener Lizenzprüfung nicht gesetzt:\n" + traceback.format_exc())
        return None


def _sitzung_schritte(db, sicherung, sperre, daten):
    """Schritte bei Windows-Abmeldung/Neustart (sitzungsende): wie das normale Ende von main(), mit Zeitgrenzen.
    db und sicherung sind Funktionen (beim Einrichten gibt es beides noch nicht)."""
    from . import datenspeicher, laufwaechter

    def sicherung_warten(rest):
        s = sicherung()
        if s is not None and not s.warten(min(rest, 10.0)):
            raise TimeoutError("Tagessicherung nicht fertig (wird beim nächsten Start als unvollständig erkannt)")

    def db_schliessen(_rest):
        d = db()
        if d is not None:
            d.schliessen()

    return [("Tagessicherung", sicherung_warten), ("Datenbank schließen", db_schliessen),
            ("PostgreSQL stoppen", lambda _r: datenspeicher.alle_stoppen()),
            ("Datensperre freigeben", lambda _r: sperre.freigeben()),
            ("Laufmarker", lambda _r: laufwaechter.beenden(daten))]


def main(argv=None):
    ap = argparse.ArgumentParser(prog=NAME)
    ap.add_argument("--daten", help="Datenordner (Vorgabe: siehe orte.py)")
    ap.add_argument("--selbsttest", action="store_true")
    ap.add_argument("--info", action="store_true")
    ap.add_argument("--ergebnis")
    ap.add_argument("--step", nargs="*", default=[])
    ap.add_argument("--update-test")
    ap.add_argument("--alle", action="store_true")
    ap.add_argument("--nach-update", choices=("ok", "abgebrochen", "fehler"))
    a = ap.parse_args(argv)

    from . import orte, tempo, update
    tempo.start_marke("Update-Reste prüfen", neu=True)     # Startschritte im tempo.log (Performance-Plan P0)
    absturz = update.nach_absturz(programmordner())   # unterbrochener Austausch: alte Dateien zurück
    update.nachholen(programmordner())         # beim Update gesperrte Anleitungen jetzt tauschen
    update.aufraeumen(programmordner())        # Reste eines Updates (alte Dateien sind jetzt frei)

    tempo.start_marke("Qt starten")
    from PySide6.QtCore import QLocale, QStandardPaths
    from PySide6.QtWidgets import QApplication, QMessageBox
    QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))   # Komma als Dezimalzeichen
    app = QApplication(sys.argv[:1])
    from . import tempo
    tempo.start_warten = tempo.Warten(app)     # P-05: Wartezeit auf Dialoge zählt nicht zum Programmstart
    app.setApplicationName(NAME)
    from . import marke
    app.setWindowIcon(marke.icon())     # Marke NexTube: Fenster und Taskleiste
    marke.symbol_auffrischen(version=VERSION)   # Windows: neues Symbol auch in Eigenschaften/Taskleiste (27.11.2026)
    app.setStyle("Fusion")
    from .stil import ziffern_tabellarisch
    ziffern_tabellarisch(app)
    from . import mausrad, tastatur
    mausrad.einrichten(app)
    tastatur.einrichten(app)            # Enter schließt in keinem Dialog das Fenster
    deutsch(app)
    if a.selbsttest:
        return selbsttest(app, a.ergebnis, a.step)
    if a.update_test:
        return update_test(app, a.update_test, a.ergebnis, a.alle)
    if a.step:              # ohne --selbsttest: nur STEP-Import prüfen, ohne Fenster (Laptop-Test 29.11.2026)
        return step_test(app, a.ergebnis, a.step)

    dokumente = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or None
    o = orte.ermitteln(programmordner(), a.daten, dokumente=dokumente)
    if a.info:
        return info(o, a.ergebnis)

    tempo.start_marke("Programmteile laden")
    from . import protokoll
    from .datenbank import Datenbank
    from .fenster import Hauptfenster
    tempo.start_marke("Datenordner sperren, Laufwächter")
    protokoll.einrichten(o.daten / "Protokoll")
    protokoll.info(f"Start {NAME} {VERSION} ({o.art}, Daten {o.daten})")
    try:
        sperre = sperre_holen(orte, o.daten, warten_s=NACH_UPDATE_WARTEN_S if a.nach_update else 0)
    except orte.Gesperrt as e:
        QMessageBox.warning(None, NAME, f"{fehler_text(e)}\n\nBitte dort zuerst beenden. Zwei Programme dürfen nicht "
                                        "gleichzeitig mit derselben Datendatei arbeiten.")
        return 1
    except OSError as e:
        QMessageBox.critical(None, NAME, f"Im Datenordner {o.daten} darf das Programm nicht schreiben:\n\n{fehler_text(e)}")
        return 1
    from . import laufwaechter, sitzungsende
    unterbrochen = laufwaechter.beginnen(o.daten)      # letzter Lauf unerwartet beendet (Windows-Neustart, Absturz)?
    reste = []
    if unterbrochen is not None:
        reste = laufwaechter.reste_aufraeumen(o.daten, unterbrochen.get("seit"))
        protokoll.info(f"Letzter Lauf endete unerwartet (seit {unterbrochen.get('seit')}, Version "
                       f"{unterbrochen.get('version')}); {len(reste)} unvollständige Datei(en) verschoben")
    db = sicherung = ausstehend = None
    sitzung = sitzungsende.einrichten(app, _sitzung_schritte(lambda: db, lambda: sicherung, sperre, o.daten),
                                      melden=protokoll.info)
    tempo.start_marke("Datenbank öffnen (mit Anmeldung am Server)")
    try:
        if not o.datei.exists():
            erster_start(o)
        from . import datenspeicher, server_betrieb
        notbetrieb_anmeldung = None         # Plan B (02.12.2026): Offline-Anmeldung -> Notbetrieb statt Server
        wechsel = None                      # S2: Wechsel in den Notbetrieb ohne Neustart (Hauptfenster neu)
        while True:
            while True:
                server = datenspeicher.art(o.datei) == datenspeicher.SERVER     # Serverversion: zentrale Datenbank
                try:
                    if server and notbetrieb_anmeldung is not None:
                        from . import server_dialog
                        db = server_dialog.notbetrieb_oeffnen(o.datei.parent, notbetrieb_anmeldung)
                        server = False          # ab hier lokale Datenbank (Notbetrieb), Fehler wie lokal behandeln
                    else:
                        if server and not server_betrieb.angemeldet():
                            from . import server_dialog
                            server_betrieb.heben_fragen = server_dialog.heben_fragen
                            erg = server_dialog.anmelden_beim_start(o.datei)
                            if not erg:
                                protokoll.info("Anmeldung am Server abgebrochen – Programm beendet")
                                return 0
                            if isinstance(erg, dict):           # Server/Netz weg: Notbetrieb gewählt
                                notbetrieb_anmeldung = erg
                                continue
                        with umstellung_anzeigen(o.datei):
                            db = Datenbank(o.datei)
                    from . import dokumente_sicherung     # Schritt 4: Angebotsdokumente mit der Sicherung
                    db.dokumente_ablage = lambda d=db, v=o.ablage: dokumente_sicherung.ablage(d, v)
                    sicherung = db.sicherung_heute(hintergrund=True)     # große Datei: Start wartet nicht darauf
                    protokoll.kopfzeile(VERSION, db.einstellung("benutzer_kuerzel"), getattr(db.con, "art", "sqlite"))
                    if getattr(sys, "frozen", False):
                        orte.merken(o)      # damit eine neue Kopie des Programms diese Daten findet
                    break
                except Exception as e:
                    if notbetrieb_anmeldung is not None:    # Notbetrieb ließ sich nicht öffnen: zurück zur Anmeldung
                        protokoll.info(f"Notbetrieb nicht möglich: {e}")
                        QMessageBox.warning(None, NAME, f"Der Notbetrieb ist nicht möglich:\n\n{fehler_text(e)}")
                        notbetrieb_anmeldung = None
                        server_betrieb.abmelden()
                        continue
                    if server:          # Server nicht erreichbar, Anmeldung abgelehnt, Version passt nicht
                        from . import server_dialog
                        protokoll.info(f"Server nicht bereit: {e}")
                        k_pw = (server_betrieb._anmeldung.get("kuerzel"), server_betrieb._anmeldung.get("passwort"))
                        server_betrieb.abmelden()
                        wahl = server_dialog.fehler_beim_start(o.datei, e)
                        if wahl == "notbetrieb":
                            from . import notbetrieb
                            try:
                                notbetrieb_anmeldung = server_dialog.notbetrieb_anmelden(o.datei.parent, *k_pw)
                            except notbetrieb.NotbetriebFehler as f:
                                QMessageBox.warning(None, NAME, fehler_text(f))
                        elif wahl != "nochmal":
                            return 1
                        continue
                    if not oeffnen_fehlgeschlagen(o, e):
                        return 1
            if db.server is not None:
                protokoll.info(db.server.text())
                if db.server.meldung:       # nur lesen (andere Programmversion, Leserecht) oder gerade umgestellt
                    QMessageBox.information(None, NAME, db.server.meldung)
            tempo.start_marke("Stil und Lizenz")
            from . import stil
            stil.anwenden(app, db.einstellung("ansicht_thema"), db.einstellung("ansicht_schrift"),
                          db.einstellung("ansicht_dichte"))
            if wechsel is None:     # beim Wechsel in den Notbetrieb gelten Lizenz und Admin-Anmeldung weiter
                stelle = lizenz_pruefen(o, db)
                tempo.start_marke("Anmeldung Hauptadmin/Admin")
                from .anmelde_fenster import hauptadmin_beim_start
                if not hauptadmin_beim_start(stelle, protokoll=protokoll.info):   # Hauptadmin-Lizenz: erst anmelden
                    protokoll.info("Hauptadmin-Anmeldung abgebrochen – Programm beendet")
                    if sicherung is not None:
                        sicherung.warten()
                    db.schliessen()
                    return 0
                try:
                    from .lizenz_dialog import admin_beim_start
                    admin_beim_start(stelle)                # Admin-Lizenz: Passwort, sonst ohne Admin-Rechte
                except Exception:       # noqa: BLE001
                    from . import protokoll
                    protokoll.info("Admin-Passwort-Abfrage fehlgeschlagen (ohne Admin-Rechte weiter):\n"
                                   + traceback.format_exc())
            tempo.start_marke("Hauptfenster: Grundaufbau")
            f = Hauptfenster(db, programmordner(), orte=o, lizenz=stelle)
            tempo.start_marke("Benutzer-Anmeldung")
            if not f.anmeldung_beim_start():         # Benutzer und Rollen (Paket 6): Anmeldung, wenn eingeschaltet
                protokoll.info("Benutzer-Anmeldung abgebrochen – Programm beendet")
                if sicherung is not None:
                    sicherung.warten()
                db.schliessen()
                return 0
            f.starten()
            if sicherung is not None:
                f.sicherung_beobachten(sicherung)
            if absturz is not None:
                protokoll.info("Unterbrochenes Update zurückgenommen" + (": " + "; ".join(absturz) if absturz else ""))
                f.meldung("Ein unterbrochenes Update wurde zurückgenommen, das Programm ist auf dem vorigen Stand."
                          if not absturz else "Ein unterbrochenes Update ließ sich nicht ganz zurücknehmen (Protokoll). "
                          "Bitte das Setup neu installieren; die Daten bleiben.", fehler=bool(absturz))
            if a.nach_update:
                f.meldung(NACH_UPDATE_TEXT[a.nach_update].format(stand=update.stand_text(f.updater.lokal)),
                          fehler=a.nach_update != "ok")
            if unterbrochen is not None:
                f.meldung(laufwaechter.text_unterbrochen(unterbrochen, reste))
            code = app.exec()
            ausstehend = f.updater.ausstehend
            if not sitzung.erledigt:
                if sicherung is not None:
                    sicherung.warten()          # tägliche Sicherung zu Ende schreiben, nie halb liegen lassen
                try:
                    db.schliessen()
                except Exception as e:          # noqa: BLE001 - beim Wechsel ist der Server weg: weiter in den Notbetrieb
                    if not f.__dict__.get("wechsel"):
                        raise
                    protokoll.warnung(f"Serverdatenbank beim Wechsel in den Notbetrieb nicht sauber geschlossen: {e}")
            wechsel = None if sitzung.erledigt or ausstehend else f.__dict__.get("wechsel")
            if not wechsel:
                break
            protokoll.info("Wechsel in den Notbetrieb ohne Neustart (Server nicht erreichbar)")
            notbetrieb_anmeldung, sicherung, db = wechsel["notbetrieb"], None, None
            server_betrieb.abmelden()
    finally:
        if not sitzung.erledigt:
            sperre.freigeben()
            laufwaechter.beenden(o.daten)
    if ausstehend:          # Update: erst jetzt (alles zu, Sperre frei) austauschen, dann neu starten
        from .update_fenster import nach_beenden
        nach_beenden(programmordner(), ausstehend)
    return code


if __name__ == "__main__":
    from . import netzschutz        # Entwicklerstart wie start.py: Netzschutz zuerst (Audit SYS-007)
    netzschutz.aktivieren()
    sys.exit(main())
