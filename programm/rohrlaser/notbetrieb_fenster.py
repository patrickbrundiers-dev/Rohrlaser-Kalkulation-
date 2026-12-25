"""Oberfläche des Notbetriebs (Plan B bei Server- oder Netzausfall, Patrick 02.12.2026). Regeln in notbetrieb.py.

- Statusanzeige rechts in der Statusleiste (immer Klartext, Farbe nur zusätzlich): Server verbunden / Server nicht
  erreichbar / NOTBETRIEB / Übertragung ausstehend / Konflikt; Klick öffnet die Statusdetails.
- Serverbetrieb: Spiegel im Hintergrund (eine Minute nach dem Start, dann alle notbetrieb_spiegel_std Stunden), die
  Oberfläche wartet nie darauf. Liegt ein Notbetrieb mit nicht übertragenen Änderungen auf dem PC, fragt das
  Programm nach dem Start, ob jetzt übertragen werden soll.
- Notbetrieb: Hinweis beim Start, was lokal geht und was erst mit dem Server.
"""
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import design
from . import NAME, notbetrieb
from . import bausteine

GRUEN, GELB, ORANGE, ROT = design.GRUEN, design.ORANGE, design.ROT, design.ROT
STATUS_MS = 30_000
ERSTER_SPIEGEL_MS = 60_000


def daten_ordner(fenster):
    """Daten dieses Arbeitsplatzes (beim Notbetrieb liegt die Datenbank eine Ebene tiefer in Daten/Notbetrieb)."""
    p = Path(fenster.db.pfad).parent
    return p.parent if notbetrieb.aktiv(fenster.db) else p


def einrichten(fenster):
    """Beim Start des Hauptfensters (nicht im Selbsttest): Statusanzeige, Spiegel-Takt, Hinweise."""
    db = fenster.db
    if db.server is None and not notbetrieb.aktiv(db):
        return None             # Ordnerbetrieb: schon local first, keine eigene Anzeige
    knopf = QPushButton()
    knopf.setFlat(True)
    knopf.setToolTip("Server, Netz und Notbetrieb: Details anzeigen")
    knopf.clicked.connect(lambda: status_dialog(fenster))
    fenster.statusBar().addPermanentWidget(knopf)
    fenster.notbetrieb_knopf = knopf
    fenster.notbetrieb_spiegel = dict(laeuft=False, fehler="", zeit=None)
    uhr = QTimer(fenster)
    uhr.timeout.connect(lambda: status_zeigen(fenster))
    uhr.start(STATUS_MS)
    fenster.notbetrieb_uhr = uhr
    if db.server is not None:
        QTimer.singleShot(ERSTER_SPIEGEL_MS, lambda: spiegel_starten(fenster))
        takt = QTimer(fenster)
        takt.timeout.connect(lambda: spiegel_starten(fenster))
        takt.start(15 * 60_000)         # prüft alle 15 min, ob der eingestellte Abstand erreicht ist
        fenster.notbetrieb_takt = takt
        if notbetrieb.zustand(daten_ordner(fenster)) is not None and not db.server.nur_lesen:
            QTimer.singleShot(3000, lambda: uebertragen_fragen(fenster))
    else:
        QTimer.singleShot(1500, lambda: fenster.meldung(start_hinweis(db)))
    status_zeigen(fenster)
    return knopf


def start_hinweis(db):
    z = db.notbetrieb or {}
    return (f"NOTBETRIEB: der Server ist nicht erreichbar. Sie arbeiten mit dem Stand vom {_zeit(z.get('spiegel_zeit'))} "
            "auf diesem PC. Rechnen, STEP-Import, 3D, Nesting und Angebote speichern gehen wie gewohnt; neue Angebote "
            "bekommen eine vorläufige Nummer. Ihre Änderungen sind NUR auf diesem PC, bis sie nach der Rückkehr des "
            "Servers übertragen sind (Statusanzeige unten rechts).")


def _zeit(t):
    t = str(t or "")
    return f"{t[8:10]}.{t[5:7]}. {t[11:16]}" if len(t) >= 16 else (t or "–")


def zustand(fenster):
    """(Kurztext, Farbe, Zeilen der Details). Ohne Qt-Aufrufe, schnell (keine Netzzugriffe)."""
    db = fenster.db
    daten = daten_ordner(fenster)
    zeilen = []
    if notbetrieb.aktiv(db):
        try:
            n = notbetrieb.offen(db)
        except Exception:       # noqa: BLE001 - Anzeige darf nie stören
            n = None
        z = db.notbetrieb
        zeilen += [f"NOTBETRIEB seit {_zeit(z.get('angelegt'))} als {z.get('kuerzel')}",
                   f"Stand der Daten: Spiegel des Servers {z.get('server') or ''} vom {_zeit(z.get('spiegel_zeit'))}",
                   f"Nur auf diesem PC geändert, Übertragung ausstehend: {n if n is not None else '?'} Angebot(e)",
                   "Nicht möglich bis zur Rückkehr des Servers: Angebote der Kollegen live, endgültige Nummern, "
                   "Benutzer und Rechte ändern, Übergaben und Notizen."]
        kurz = f"● NOTBETRIEB (offline) · Stand {_zeit(z.get('spiegel_zeit'))}" + (f" · {n} nicht übertragen" if n else "")
        farbe = GELB
    else:
        verbunden = bool(getattr(getattr(db.con, "v", None), "zustand", {}).get("verbunden", True))
        s = db.server
        zeilen.append(f"Server {s.name or s.host} ({s.host}:{s.port}): " + ("verbunden" if verbunden else
                                                                             "NICHT erreichbar"))
        if verbunden:
            kurz, farbe = f"● Server verbunden ({s.name or s.host})", GRUEN
        else:
            kurz, farbe = "● Server nicht erreichbar – Eingaben werden nachgetragen", ROT
            zeilen.append("Gespeichertes liegt sicher am Server; Eingaben seit dem Abbruch sind auf diesem PC gemerkt "
                          "(auch als Datei) und werden nachgetragen. Bleibt der Server weg: „Im Notbetrieb "
                          "weiterarbeiten …“ (hier oder nach 2 Minuten in der Meldung), ohne Neustart.")
        z = notbetrieb.zustand(daten)
        if z is not None:
            kurz, farbe = "● Notbetrieb: Übertragung ausstehend", ORANGE
            zeilen.append(f"Notbetrieb von {z.get('kuerzel')} seit {_zeit(z.get('angelegt'))} liegt noch auf diesem "
                          "PC: Änderungen übertragen …")
    p, meta = notbetrieb.spiegel_neuester(daten)
    sp = getattr(fenster, "notbetrieb_spiegel", {}) or {}
    zeilen.append("Letzter Spiegel für den Notbetrieb: " + (_zeit(meta["zeit"]) + f" ({meta['bytes'] / 1e6:.1f} MB)"
                                                            if p is not None else "noch keiner")
                  + (" – wird gerade erstellt" if sp.get("laeuft") else "")
                  + (f" – letzter Versuch fehlgeschlagen: {sp['fehler']}" if sp.get("fehler") else ""))
    if p is not None:               # S4: dazwischen nur die Änderungen
        teile = notbetrieb.teile_liste(daten, p)
        zeilen.append(f"Teilspiegel seither: {len(teile)}" + (f", zuletzt {_zeit(teile[-1][1]['zeit'])} "
                      f"({sum(m['bytes'] for _t, m in teile) / 1e6:.1f} MB zusammen)" if teile else "")
                      + "; Vollspiegel einmal am Tag")
    konflikte = list((notbetrieb.ordner(daten) / notbetrieb.KONFLIKTE).glob("*.json"))
    if konflikte:
        zeilen.append(f"Abgelegte Fassungen aus Konflikten: {len(konflikte)} Datei(en) in "
                      f"{notbetrieb.ordner(daten) / notbetrieb.KONFLIKTE}")
    bekannt = notbetrieb.offline_bekannt(daten)
    if bekannt:
        zeilen.append("Offline-Anmeldung möglich für: " + ", ".join(
            f"{k} (bis {w['gueltig_bis']:%d.%m.%Y})" for k, w in sorted(bekannt.items())))
    stufe, frei = notbetrieb.speicher_pruefen(daten)
    if frei is not None:
        zeilen.append(f"Speicherplatz im Datenordner: {frei:.1f} GB frei" + (" – KNAPP" if stufe != notbetrieb.OK
                                                                              else ""))
        if stufe == notbetrieb.KRITISCH:
            farbe = ROT
    return kurz, farbe, zeilen


def status_zeigen(fenster):
    knopf = getattr(fenster, "notbetrieb_knopf", None)
    if knopf is None:
        return None
    try:
        kurz, farbe, zeilen = zustand(fenster)
    except Exception:       # noqa: BLE001 - Fenster schon geschlossen (Tests)
        return None
    knopf.setText(kurz)
    knopf.setStyleSheet(f"color: {farbe}; font-weight: 600;")
    knopf.setToolTip("\n".join(zeilen))
    return kurz


# ------------------------------------------------------------------------------------------------ Spiegel
def spiegel_faellig(fenster, jetzt=None):
    db = fenster.db
    if db.server is None:
        return False
    try:
        std = float(db.einstellung("notbetrieb_spiegel_std") if db.einstellung("notbetrieb_spiegel_std") is not None
                    else notbetrieb.SPIEGEL_STD_VORGABE)
    except (TypeError, ValueError):
        std = notbetrieb.SPIEGEL_STD_VORGABE
    if std <= 0:
        return False
    sp = fenster.notbetrieb_spiegel
    if sp.get("laeuft"):
        return False
    letzte = sp.get("zeit")
    return letzte is None or (jetzt or time.monotonic()) - letzte >= std * 3600 - 60


def spiegel_starten(fenster, erzwingen=False):
    """Spiegel im Hintergrund (Oberfläche wartet nicht). Ergebnis: Faden oder None."""
    if not erzwingen and not spiegel_faellig(fenster):
        return None
    sp = fenster.notbetrieb_spiegel
    try:
        vorb = notbetrieb.spiegel_vorbereiten(fenster.db)
    except Exception as e:      # noqa: BLE001 - Server gerade weg: später wieder
        sp["fehler"] = str(e)[:200]
        return None
    daten = daten_ordner(fenster)
    sp.update(laeuft=True, zeit=time.monotonic())

    def lauf():
        try:
            e = notbetrieb.spiegel_auffrischen(daten, vorb)    # S4: voll einmal am Tag, sonst nur Änderungen
            sp.update(fehler="", art=e["art"], grund=e["grund"])
        except Exception as e:      # noqa: BLE001 - alter Spiegel bleibt gültig
            sp["fehler"] = str(e)[:200]
            from . import protokoll
            protokoll.warnung(f"Spiegel für den Notbetrieb misslungen: {e}")
        finally:
            sp["laeuft"] = False

    t = threading.Thread(target=lauf, name="Notbetrieb-Spiegel", daemon=True)
    t.start()
    return t


# ------------------------------------------------------------------------------------------------ Dialoge
def status_dialog(fenster):
    kurz, _farbe, zeilen = zustand(fenster)
    m = QMessageBox(QMessageBox.Information, "Server, Netz und Notbetrieb", kurz, parent=fenster)
    m.setInformativeText("\n".join(zeilen))
    spiegel = uebertragen = wechseln = None
    if fenster.db.server is not None:
        spiegel = m.addButton("Spiegel jetzt erstellen", QMessageBox.ActionRole)
        if notbetrieb.zustand(daten_ordner(fenster)) is not None:
            uebertragen = m.addButton("Änderungen übertragen …", QMessageBox.ActionRole)
        verbunden = bool(getattr(getattr(fenster.db.con, "v", None), "zustand", {}).get("verbunden", True))
        if not verbunden and notbetrieb.moeglich(daten_ordner(fenster)):     # S2: ohne Neustart
            wechseln = m.addButton("Im Notbetrieb weiterarbeiten …", QMessageBox.ActionRole)
    m.addButton(QMessageBox.Close)
    if getattr(fenster, "stumm", False):
        return m
    m.exec()
    if spiegel is not None and m.clickedButton() is spiegel:
        if spiegel_starten(fenster, erzwingen=True) is not None:
            fenster.meldung("Spiegel für den Notbetrieb wird im Hintergrund erstellt.")
    elif uebertragen is not None and m.clickedButton() is uebertragen:
        uebertragen_dialog(fenster)
    elif wechseln is not None and m.clickedButton() is wechseln:
        from . import server_dialog
        if server_dialog.notbetrieb_wechseln(fenster):
            return m
    status_zeigen(fenster)
    return m


def uebertragen_fragen(fenster):
    z = notbetrieb.zustand(daten_ordner(fenster))
    if z is None:
        return None
    if not bausteine.entscheiden(fenster, NAME, f"Auf diesem PC liegt ein Notbetrieb von {z.get('kuerzel')} (seit "
                                 f"{_zeit(z.get('angelegt'))}). Die Änderungen jetzt zum Server übertragen? "
                                 "Am Server inzwischen geänderte Angebote werden nicht überschrieben, sondern "
                                 "als Konflikt angezeigt.", ja="Übertragen", nein="Abbrechen"):
        fenster.meldung("Notbetrieb noch nicht übertragen: Statusanzeige unten rechts → Änderungen übertragen …")
        return None
    return uebertragen_dialog(fenster)


def uebertragen_dialog(fenster, entscheidungen=None):
    """Notbetrieb zum Server übertragen; bei Konflikten entscheiden lassen; am Ende abschließen. Ergebnis: Bericht."""
    from .klartext import fehler_text
    daten = daten_ordner(fenster)
    z = notbetrieb.zustand(daten)
    if z is None:
        return None
    if fenster.db.server is None or fenster.db.server.nur_lesen:
        bausteine.warnen(fenster, NAME, "Übertragen geht nur angemeldet am Server mit Schreibrecht.")
        return None
    if str(z.get("kuerzel", "")).upper() != fenster.db.server.kuerzel.upper():
        bausteine.warnen(fenster, NAME, f"Der Notbetrieb gehört {z.get('kuerzel')}: bitte als {z.get('kuerzel')} "
                         "am Server anmelden und dann übertragen.")
        return None
    QApplication.setOverrideCursor(Qt.WaitCursor)
    nb_db = None
    try:
        nb_db = notbetrieb.oeffnen(daten)
        b = notbetrieb.uebertragen(daten, nb_db, fenster.db, entscheidungen=entscheidungen)
        rueckkehr_nachziehen(fenster, daten, nb_db, b)
    except Exception as e:      # noqa: BLE001 - nichts ist verloren, der Notbetrieb bleibt
        QApplication.restoreOverrideCursor()
        bausteine.warnen(fenster, NAME, f"Übertragen nicht möglich: {fehler_text(e)}\n\nDer Notbetrieb bleibt "
                         "unverändert auf diesem PC, später erneut versuchen.")
        return None
    finally:
        if nb_db is not None:
            nb_db.schliessen()
    QApplication.restoreOverrideCursor()
    liste = getattr(fenster, "angebote", None)
    if liste is not None and hasattr(liste, "neu_laden"):
        liste.neu_laden()
    if b["konflikt"] and entscheidungen is None:
        wahl = KonfliktDialog(fenster, b["konflikt"]).entscheiden()
        if wahl:
            return uebertragen_dialog(fenster, wahl)
    text = notbetrieb.bericht_text(b)
    if b["fertig"]:
        ziel = notbetrieb.abschliessen(daten)
        rest = (f"\n\n{b['rueckkehr_n']} offline geänderte Stammdaten, Einstellungen oder gelöschte Angebote warten "
                "auf den Verwalter (Serververwaltung → Status → „Notbetrieb-Listen …“)." if b.get("rueckkehr") else "")
        bausteine.mitteilen(fenster, NAME, f"Notbetrieb übertragen: {text}.\n\nDie Notbetriebs-Daten liegen zum "
                            f"Nachsehen unter {ziel} (nichts gelöscht).{rest}")
    else:
        bausteine.warnen(fenster, NAME, f"Noch nicht alles übertragen: {text}.\n\nDer Notbetrieb bleibt auf diesem "
                         "PC, bis alles entschieden ist.")
    status_zeigen(fenster)
    return b


def rueckkehr_nachziehen(fenster, daten, nb_db, b):
    """S7: offline erzeugte Dateien der übertragenen Angebote in die Ablage am Server; ist alles übertragen, die Liste
    der offline geänderten Stammdaten/Einstellungen und gelöschten Angebote für den Verwalter ablegen."""
    from . import protokoll, teilen
    ablage = teilen.server_ablage(fenster.db)
    try:        # Angebotsordner: lokal (Notbetrieb) -> Ablage am Server/Angebote (fenster.ablage im Serverbetrieb)
        b["dateien"] = notbetrieb.dateien_mitnehmen(nb_db, b, fenster.ablage_lokal(), fenster.ablage())
    except OSError as e:
        protokoll.warnung(f"Notbetrieb: Dateien nicht in die Ablage am Server kopiert: {e}")
        b["dateien_fehler"] = str(e)
    if b.get("fertig"):
        liste = notbetrieb.rueckkehr_liste(daten, nb_db, fenster.db)
        if liste["zeilen"] or liste["angebote"]:
            b["rueckkehr"] = str(notbetrieb.rueckkehr_schreiben(liste, daten, ablage))
            b["rueckkehr_n"] = len(liste["zeilen"]) + len(liste["angebote"])


class RueckkehrDialog(QDialog):
    """Serververwaltung → „Notbetrieb-Listen …“: offline geänderte Stammdaten/Einstellungen und offline gelöschte
    Angebote Zeile für Zeile übernehmen oder verwerfen (nie automatisch)."""

    def __init__(self, eltern, db, ablage):
        super().__init__(eltern)
        self.setWindowTitle("Notbetrieb: Änderungen übernehmen")
        self.setMinimumSize(820, 460)
        self.db, self.ablage = db, ablage
        lay = QVBoxLayout(self)
        self.kopf = QLabel()
        self.kopf.setWordWrap(True)
        lay.addWidget(self.kopf)
        self.liste = QListWidget()
        lay.addWidget(self.liste, 1)
        knoepfe = QHBoxLayout()
        self.k_ueber = QPushButton("Gewählte übernehmen")
        self.k_verw = QPushButton("Gewählte verwerfen")
        self.k_ueber.clicked.connect(lambda: self.entscheiden(True))
        self.k_verw.clicked.connect(lambda: self.entscheiden(False))
        zu = QPushButton("Schließen")
        zu.clicked.connect(self.accept)
        for k in (self.k_ueber, self.k_verw):
            knoepfe.addWidget(k)
        knoepfe.addStretch(1)
        knoepfe.addWidget(zu)
        lay.addLayout(knoepfe)
        self.laden()

    def laden(self):
        self.liste.clear()
        listen = notbetrieb.rueckkehr_listen(self.ablage)
        n = 0
        for pfad, liste in listen:
            for k, text in notbetrieb.eintraege(liste):
                it = QListWidgetItem(f"{liste['kuerzel']} ({liste['platz']}, {liste['zeit']}): {text}")
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Unchecked)
                it.setData(Qt.UserRole, (str(pfad), k))
                self.liste.addItem(it)
                n += 1
        self.kopf.setText(f"{n} offene Änderungen aus dem Notbetrieb. Haken setzen und übernehmen (wird an den Server "
                          "geschrieben, gelöschte Angebote gehen in den Papierkorb) oder verwerfen (Server bleibt, "
                          "wie er ist)." if n else "Keine offenen Änderungen aus dem Notbetrieb.")
        for k in (self.k_ueber, self.k_verw):
            k.setEnabled(bool(n))
        return n

    def gewaehlt(self):
        out = {}
        for i in range(self.liste.count()):
            it = self.liste.item(i)
            if it.checkState() == Qt.Checked:
                pfad, k = it.data(Qt.UserRole)
                out.setdefault(pfad, []).append(k)
        return out

    def entscheiden(self, uebernehmen, auswahl=None):
        auswahl = auswahl if auswahl is not None else self.gewaehlt()
        wer = getattr(getattr(self.db, "server", None), "kuerzel", "")
        fehler = []
        for pfad, schl in auswahl.items():
            fehler += notbetrieb.rueckkehr_entscheiden(self.db, pfad, schl, uebernehmen, wer=wer)["fehler"]
        self.laden()
        if fehler:
            bausteine.warnen(self, NAME, "Nicht übernommen (bleibt in der Liste):\n" +
                             "\n".join(f"{k}: {t}" for k, t in fehler[:10]))
        return fehler


class KonfliktDialog(QDialog):
    """Je Konflikt: Server-Fassung behalten, Notbetriebs-Fassung übernehmen oder als neues Angebot anlegen."""
    WAHL = (("", "später entscheiden"), ("server", "Server-Fassung behalten"),
            ("neu", "Notbetriebs-Fassung als neues Angebot"), ("notbetrieb", "Notbetriebs-Fassung übernehmen"))

    def __init__(self, eltern, konflikte):
        super().__init__(eltern)
        self.setWindowTitle("Notbetrieb: Konflikte entscheiden")
        self.setMinimumWidth(760)
        self.konflikte = konflikte
        lay = QVBoxLayout(self)
        info = QLabel("Diese Angebote wurden im Notbetrieb UND inzwischen am Server geändert (oder sind dort gerade "
                      "in Bearbeitung). Nichts wurde überschrieben; beide Fassungen liegen als Datei im Ordner "
                      "Notbetrieb/Konflikte. Bitte je Angebot entscheiden.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.tabelle = QTableWidget(len(konflikte), 3)
        self.tabelle.setHorizontalHeaderLabels(["Angebot", "Am Server", "Entscheidung"])
        self.auswahl = []
        for i, k in enumerate(konflikte):
            self.tabelle.setItem(i, 0, QTableWidgetItem(str(k["nummer"])))
            am_server = ("am Server gelöscht" if k.get("am_server_geloescht") else
                         f"gerade in Bearbeitung von {k['bearbeiter']}" if k.get("reserviert") else
                         f"geändert (Bearbeiter {k.get('bearbeiter') or '–'})")
            self.tabelle.setItem(i, 1, QTableWidgetItem(am_server))
            c = QComboBox()
            for _w, t in self.WAHL:
                if _w == "notbetrieb" and k.get("am_server_geloescht"):
                    continue
                c.addItem(t, _w)
            self.tabelle.setCellWidget(i, 2, c)
            self.auswahl.append(c)
        self.tabelle.resizeColumnsToContents()
        lay.addWidget(self.tabelle)
        k = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        k.button(QDialogButtonBox.Ok).setText("Entscheidungen übertragen")
        k.accepted.connect(self.accept)
        k.rejected.connect(self.reject)
        lay.addWidget(k)

    def wahl(self):
        return {k["uid"]: c.currentData() for k, c in zip(self.konflikte, self.auswahl) if c.currentData()}

    def entscheiden(self):
        if getattr(self.parent(), "stumm", False):
            return {}
        return self.wahl() if self.exec() == QDialog.Accepted else {}
