"""Dialoge mit 3D-Ansicht: Prüfen der STEP-Messung vor dem Übernehmen und Ansehen der Positionen eines Angebots."""
import html
from pathlib import Path

from PySide6.QtCore import QEvent, QItemSelectionModel, QObject, QTimer, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QSizePolicy,
                               QMenu, QPushButton, QSplitter, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import design
from . import einblendung, funktionen, step_pruefung, stil
from . import hilfe
from .ansicht3d import ARTEN, TEILFARBEN, Ansicht3DMitKnoepfen
from .fenster import liste_fuellen
from .stammdaten import zahl_als_text
from .eingabe import RechenSpinGanz
from .step_pruef_zellen import ROLLE_KOPF, ZellAuswahl, ZellBaum, ZellZahl
from . import step_pruef_modell as _modell
from .step_pruef_modell import (WEG_HILFE, WEG_TEXT, ZK_FILTER, SATZ_WOERTER, SCHWEISS_WOERTER,  # noqa: F401
                                grund, hat_huelle, satz_aus_namen, stichwort, zk_sichtbar)
from .step_pruef_modell import bearbeitung_text as _bearbeitung_text  # noqa: F401
from .step_pruef_modell import zahl as _f  # noqa: F401

FARBE_FEHLT = next(f for a, _, f, _ in ARTEN if a == "N")     # nicht übernehmbare Teile in der 3D-Ansicht


AMPEL_FARBE = {"gruen": stil.GRUEN, "gelb": "#EDC948", "rot": stil.ROT}


def ampel_punkt(stufe):
    """Runder Farbpunkt der Erkennungs-Ampel (Optimierungsplan C1) im aktuellen Theme."""
    from PySide6.QtGui import QPainter
    pm = QPixmap(12, 12)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(stil.farbe(stil.TEXT_GRAU))
    p.setBrush(stil.farbe(AMPEL_FARBE[stufe]))
    p.drawEllipse(1, 1, 10, 10)
    p.end()
    return QIcon(pm)


def _messinfo(m):
    from . import step
    if m.get("fehler"):
        return f"<b style='color:{design.ROT}'>FEHLER: {m['fehler']}</b>"
    z = lambda name, st=1: zahl_als_text(_f(m, name), st)
    status = m.get("pruefstatus") or ""
    farbe = {"plausibel": design.GRUEN, "prüfen": design.GELB_TEXT, "nicht messbar": design.ROT}.get(status, design.TEXT)
    unsicher = step.unsicher(m)
    b = step.blech(m)
    if b is not None:
        bo = ", ".join(f"{n}× Ø{zahl_als_text(float(d), 1)}" for d, n in (b.get("bohrungen") or {}).items())
        return (f"<b>{m.get('artikel')}</b>: {step.blech_text(m)}, Kontur {b.get('kontur') or ''}, "
                f"{b.get('innen') or 0} Innenkonturen" + (f" (Bohrungen {bo})" if bo else "")
                + (f" · {m['hinweise']}" if m.get("hinweise") else "")
                + (f"<br><b style='color:{farbe}'>Prüfstatus: {status}</b>" if status else ""))
    traeger = (f"Steg {z('stegdicke')} mm, Flansch {z('flanschdicke')} mm"
               + ("" if m.get("symmetrisch") != "0" else ", unsymmetrisch") + ", "
               if _f(m, "stegdicke") > 0 else "")
    norm = f"Normprofil {m['normprofil']}, " if m.get("normprofil") else ""
    anbau = step.anbau_text(m)
    return (f"<b>{m.get('artikel')}</b>: {m.get('profilform')} {m.get('profil_id_vorschlag') or ''}, {norm}{traeger}"
            f"Länge {z('laenge')} mm, "
            f"Schneidweg {z('schneidweg')} mm (Anfangsschnitt {z('ende_a')}, Endschnitt {z('ende_b')}, Innenkonturen "
            f"{z('innen')} mm in {m.get('innen_konturen') or 0} Konturen), Gravur {z('gravur')} mm, Einstiche "
            f"{m.get('konturen') or 0}" + (f"<br>{anbau}" if anbau else "")
            + (f" · {m['hinweise']}" if m.get("hinweise") else "")
            + (f"<br><b style='color:{farbe}'>Prüfstatus: {status}</b>" if status else "")
            + (f" · unsicher: {', '.join(unsicher)} (erst nach Anhaken übernommen)" if unsicher else "")
            + "<br>" + step_pruefung.html(step_pruefung.merkmale(m, step.gewinde_vorschlag(m.get("bohrungen"),
                                                                                           step.KERNLOCH)))
            + _genauigkeit_zeile(m) + _analyse_zeile(m))


def _genauigkeit_zeile(m):
    """Algorithmus 3.0 Q0: Genauigkeitsklasse je Rechengröße (A exakt … E unsicher) in einer Zeile."""
    from . import genauigkeit
    try:
        liste = genauigkeit.klassen(m)
    except Exception:       # noqa: BLE001 – Zusatzzeile
        return ""
    if not liste:
        return ""
    farbe = design.GELB_TEXT if genauigkeit.gesamt(liste) == genauigkeit.E else design.TEXT_GRAU
    return f"<br><span style='color:{farbe}'>{genauigkeit.text(liste, html_=True)}</span>"


def _analyse_zeile(m):
    """Importengine (20.11.2026): Kategorie, Konfidenz und erkannte Bearbeitungen in einer Zeile."""
    from . import bauteil_analyse
    try:
        a = bauteil_analyse.analyse(m)     # frisch: Art/Profil können im Prüfdialog geändert worden sein
    except Exception:       # noqa: BLE001 – Zusatzzeile
        return ""
    farbe = {"sicher": design.GRUEN, "prüfen": design.GELB_TEXT}.get(a.get("stufe"), design.ROT)
    zeile = f"<br><span style='color:{farbe}'>Erkennung: {html.escape(bauteil_analyse.kurztext(a))}</span>"
    fb = [x.get("text") for x in (m.get("_fertigbarkeit") or ()) if x.get("text")]
    if fb:      # Konstruktionsregeln der Maschine (fertigbarkeit.py): jeder Befund eine Zeile
        zeile += f"<br><span style='color:{design.GELB_TEXT}'><b>Fertigbarkeit prüfen:</b> " + \
            "; ".join(html.escape(t) for t in fb[:8]) + (f" … ({len(fb)})" if len(fb) > 8 else "") + "</span>"
    pl = [x.get("text") for x in (m.get("_plausibel") or ()) if x.get("text")]
    if pl:      # Plausibilität der Messwerte (step_plausibel.py): Hinweise, die Messung bleibt gültig
        zeile += f"<br><span style='color:{design.GELB_TEXT}'><b>Plausibilität:</b> " + \
            "; ".join(html.escape(t) for t in pl[:6]) + (f" … ({len(pl)})" if len(pl) > 6 else "") + "</span>"
    return zeile


class _HinweisDelegat(QStyledItemDelegate):
    """Zeigt in der Hinweis-Spalte nur das Stichwort; der Text der Zelle (für Tooltip, Infofeld, Programm) bleibt."""

    def displayText(self, wert, locale):
        return stichwort(wert)


class _Einpassen(QObject):
    """Ruft beim Größenwechsel der Teileliste f() auf (Spalten an die Fensterbreite anpassen, M1)."""

    def __init__(self, ziel, f):
        super().__init__(ziel)
        self.f = f
        ziel.installEventFilter(self)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Resize:
            QTimer.singleShot(0, self.f)
        return False


WAND_TIPP = ("Im 3D (Auswahl: Fläche) die Außenwände des Rohrs anklicken (Strg für mehrere, z. B. alle vier Seiten "
             "eines Vierkantrohrs oder den Mantel eines Rundrohrs): Rohr = alles innerhalb dieser Wände, der Rest "
             "(angeschweißtes Rohr, Lasche, Blech) wird ein eigenes Teil. Beide werden neu gemessen, Lage und Form "
             "bleiben wie in der STEP.")
KOERPER_3D = "mw:"           # Kennung der Dreiecke in der 3D-Ansicht einer Baugruppe: mw:<Nummer des Messwerts>


class _Mit3D(QDialog):
    """Nebenfenster mit Liste links und 3D rechts (S8: Seitenkopf, Leerzustand statt leerer Tabelle, Aktionsleiste
    unten über step_neben)."""

    def __init__(self, parent, titel, spalten, untertitel=""):
        super().__init__(parent)
        from . import step_neben
        self.setWindowTitle(titel)
        self.resize(1250, 680)
        self.liste = QTableWidget(0, len(spalten))
        self.liste.setHorizontalHeaderLabels(spalten)
        self.liste.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.liste.setSelectionMode(QAbstractItemView.SingleSelection)
        self.liste.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.liste.verticalHeader().setDefaultSectionSize(22)
        self.liste.currentCellChanged.connect(lambda r, *_: self._zeigen(r))
        self.ansicht = Ansicht3DMitKnoepfen()
        self.stapel = step_neben.ListeOderLeer(self.liste)
        teil = self.teiler = QSplitter(Qt.Horizontal)
        teil.addWidget(self.stapel)
        teil.addWidget(self.ansicht)
        teil.setSizes([520, 730])
        self.lay = QVBoxLayout(self)
        self.kopf = step_neben.kopf(titel, untertitel)
        self.lay.addWidget(self.kopf)
        self.lay.addWidget(teil, 1)

    def _fuellen(self, zeilen):
        self.liste.setRowCount(len(zeilen))
        for r, werte in enumerate(zeilen):
            for c, w in enumerate(werte):
                it = QTableWidgetItem("" if w is None else str(w))
                if isinstance(w, (int, float)):
                    it.setText(zahl_als_text(w, 1 if isinstance(w, float) else 0))
                    it.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
                self.liste.setItem(r, c, it)
        self.liste.resizeColumnsToContents()


class _Zeile:
    """Eine Zeile der Rohrliste: gleiche Teile einer Datei. werte = Stückzahl je Modus ('einzeln' bzw. 'satz' =
    Stück je Satz); der Spin zeigt den Wert des Modus der Datei."""

    def __init__(self, it, liste, pr, ws, sp, vorschlag, datei, stueck, je_satz, blech=False):
        self.it, self.liste, self.pr, self.ws, self.sp, self.vorschlag, self.datei = it, liste, pr, ws, sp, vorschlag, datei
        self.werte = {"einzeln": stueck or 0, "satz": je_satz}
        self.blech = blech      # Blech, Vollmaterial: pr = Wahl des Zukaufartikels (Artikel-ID, None = automatisch)
        self.haken_hand = False     # Häkchen von Hand gesetzt (folgt dann nicht mehr „als Schweißbaugruppe“)



class StepPruefDialog(QDialog):
    """Gemessene Rohre je STEP-Datei und Profil mit 3D-Ansicht. Oben Pfeile zum Wechseln der Datei und bei Dateien
    mit mehreren Teilen (Baugruppe) das Feld 'Anzahl' und den Knopf 'Als Satz' (Vorgabe Einzelpositionen; Anzahl
    erhöht nur die Stückzahl, ein Satz entsteht nur mit dem Knopf); ihre Teile stehen
    unter einem Knoten 'Baugruppe'. Je Teil übernehmen ja/nein, Profil, Werkstoff
    und Stückzahl (bei einem Satz: Stück je Satz); gleiche Teile einer Datei stehen in einer Zeile (Spalte
    'In Datei'). OK schreibt die Werte als _uebernehmen, _profil, _werkstoff, _stueck, _saetze, _je_satz in die
    Messwerte (step.uebernehmen liest sie).
    Mit zukauf_liste stehen Bleche je Datei in der Gruppe 'Bleche (Zukaufteile)': statt des Profils wird der
    Zukaufartikel gewählt (automatisch = vorhandene Dublette oder neu anlegen; _blech_artikel), der Werkstoff ist
    leer (offen), bis er gewählt wird, und Bleche mit Prüfstatus 'prüfen' sind erst nach Anhaken gewählt."""
    BLECHGRUPPE = "Bleche (Zukaufteile, nicht lasern)"
    VOLLGRUPPE = "Vollmaterial (Zukaufteile, gesägt)"
    DREHGRUPPE = "Dreh- und Frästeile (Zukaufteile, nicht lasern)"
    AUTOMATISCH = "automatisch (vorhanden oder neu)"     # kurz für die Spalte (11.11.2026); Erklärung im Tooltip
    # Hinweis gleich hinter dem Teil (Plan Angebotsablauf V2: bei 1366 px sichtbar, ganzer Text im Tooltip)
    SPALTEN = ("Artikelnummer ✎", "In Datei", "Hinweis", "Art", "Profil-ID bzw. Zukaufartikel", "Werkstoff-ID", "Stückzahl",
               "Zusatzarbeiten", "Länge [mm]", "Schneidweg [mm]", "Konturen", "Anbauteile", "Revision",
               "Erkennung Stückzahl")
    (SP_HINWEIS, SP_ART, SP_PROFIL, SP_WERKSTOFF, SP_STUECK, SP_ZUSATZ, SP_LAENGE, SP_SCHNEIDWEG, SP_KONTUREN,
     SP_ANBAU, SP_REVISION, SP_ERKENNUNG) = range(2, 14)
    # 25.11.2026 (Master-Auftrag Outlook-Import): Revision aus dem Dateinamen und Status der Stückzahl aus Mail/PDF
    # (sicher, unsicher, Widerspruch, Revision prüfen, nicht erkannt) mit Quelle; nur sichtbar, wenn es etwas zeigt

    def __init__(self, parent, messwerte, k, werkstoff=None, stueck=None, zukauf_liste=None, blech_werkstoffe=None,
                 knick_vorgaben=None, step_kopieren=None, maschine_3d=False, kunden=None, kundennr=None,
                 kunde_gewechselt=None, vorpruefung=None, lernen=False, maschine=None, zusatzarbeiten=None,
                 zusatz_vorgabe=None, referenz=None, hinweis=None, pdf_formulare=None, pdf_neu=None,
                 vorhandene_artikel=None, flach_grenzen=None, blech_daten=None, aufteilen=None, nachmessung=None,
                 profil_anlegen=None, mail_werte=None, nachmessen=None):
        """Plan Bedienung B1 (alles in diesem Fenster): kunden = Kundenzeilen für die Auswahl oben (neues Angebot aus
        STEP; None = ohne Auswahl), kundennr = Vorschlag; kunde_gewechselt(kundennr) wendet das Importprofil des
        neuen Kunden auf die Messwerte an und liefert dessen Werkstoff-Vorgabe; vorpruefung() = (fehlende Profile,
        Anzahl schon vorhandener Artikel) wie step.vorpruefung – statt zweier Rückfragen nach dem Übernehmen stehen
        sie als Häkchen unter der Liste. lernen (B8): Korrekturen (Werkstoff aller Rohre, abgewählte Teile,
        Anbauteile) per Häkchen als Importprofil des Kunden merken; Ergebnis nach OK in self.lernen_werte.
        Plan Angebotsablauf: alle Dateien stehen in einer Liste (◀ ▶ springen zur nächsten Datei, V1), das Fenster passt
        in 1366 px (V2); zusatzarbeiten = Namen der Zusatzarbeiten für „Werte setzen“ (V4, zusatz_vorgabe = aus dem
        Importprofil für alle Teile vorbelegt); referenz = Vorschlag der Anfrage-Nr. des Kunden (V5, None = kein Feld),
        Ergebnis in self.referenz_text(). hinweis = Zeilen, die aus der E-Mail der Anfrage übernommen wurden (Kunde,
        Lieferzeit, Werkstoff), stehen unter dem Kunden zum Prüfen. pdf_formulare = gelesene PDFs der Anfrage mit ihren
        Seiten (pdf_art): je Datei eine Zeile „Formular (S. 1), Zeichnung (S. 2–3)“ mit Auswahl; pdf_neu(Datei, Wahl)
        ordnet Stückzahlen und Werkstoffe danach neu zu (die Zeilen werden aufgefrischt). vorhandene_artikel =
        Artikelnummern, die schon im Angebot stehen (Spalte Artikelnummer gelb mit Hinweis). flach_grenzen =
        (Flachstahl bis Breite, Länge ab × Breite) aus den Einstellungen: nur Bleche in dieser Größe bieten
        „Flachstahl“ als andere Art an (Patrick 03.11.2026; None = Vorgabe 150 mm, 3 × Breite). blech_daten
        (werkstoffe, laserdaten, einst wie im Blech-Editor): Bleche zeigen Gewicht und Richtpreis aus den STEP-Daten.
        aufteilen(m) = Messwerte der getrennten Teile eines Körpers aus mehreren Teilen oder None (Vorschlag N3, Knopf
        „Aufteilen“; None = ohne Knopf). nachmessung (N4, nachmessung.Nachmessung): langsame Teile werden noch
        gemessen; sie stehen als „Messung läuft noch“ und rücken nach, OK wartet nötigenfalls auf sie.
        mail_werte (KI-001, Patrick 13.11.2026 „Übernahme nur mit Häkchen“): aus der Mail vorbelegte Werte
        [dict(feld, titel, wert, fundstelle, sicherheit, an, vorgabe)] je mit Häkchen; „sicher“ ist angehakt, „prüfen“
        nicht. Ohne Häkchen gilt der Wert ohne Mail (Anfrage-Nr. leer, Werkstoff = Vorgabe, Lieferzeit = Einstellung);
        nach OK in self.mail_abgewaehlt(). nachmessen(m) (A-2026-007 P1c): den Körper m aus seiner STEP-Datei neu
        messen (STEP-Import.exe --koerper, voll, auch ein Normteil laut Name) und seine Messwerte liefern oder None;
        None = ohne Nachmessung (dann bleibt ein nur als Zukaufteil gemessenes Normteil Zukaufteil)."""
        from . import step
        super().__init__(parent)
        self.nachmessen = nachmessen
        self.aufteilen_messen = aufteilen
        self.profil_anlegen_fn = profil_anlegen    # M2: Text -> neue Profil-ID oder None (Fenster „Neue Abmessung“)
        self.nachmessung = nachmessung
        self.vorhandene_artikel = {str(a) for a in vorhandene_artikel or () if a not in (None, "")}
        self.flach_grenzen = tuple(flach_grenzen or (None, None))
        self.kundennr, self.kunde_gewechselt, self.vorpruefung = kundennr, kunde_gewechselt, vorpruefung
        self.pdf_danach = False         # Knopf „Übernehmen und Angebot (PDF)“
        self.fertig_danach = False      # Knopf „Übernehmen und fertigstellen“ (Paket D, E1)
        self.lernen, self.lernen_werte = lernen, None
        self.messwerte, self.k = messwerte, k
        self.knick_vorgaben = knick_vorgaben or {}      # Einstellungen knick_z, knick_freistich, knick_k
        step.fasen_vorbelegen(messwerte, k.profile)     # Flachstahl mit Längsfasen aus den Stammdaten: sicher
        step.offene_rohre_vorbelegen(messwerte, k.profile, maschine)    # offenes Rohr: immer Rohr, außer zu groß
        from . import knickverbindung
        for m in messwerte:     # Knickrahmen aus einem Körper (K1-3), geknickt oder gestreckt gezeichnet
            if m.get("profilform") in ("Quadratrohr", "Rechteckrohr") and m.get("_knick_von") is None:
                knickverbindung.koerper_vorbereiten(m, self.knick_vorgaben)
        from . import tempo     # Supportpaket 02.12.2026: „Prüfdialog aufbauen“ 43,9 s ohne Abschnitte
        if zukauf_liste is not None:        # mit Blechen: Profil/Kantteil nach den Stammdaten vorbelegen
            step.kantteile_vorbelegen(messwerte, k.profile)
            with tempo.abschnitt("STEP: Gegenprobe Kantteile (Prüfdialog)"):
                step.kantteile_gegenprobe(messwerte)    # passt die gefaltete Abwicklung zur STEP: nicht gelb
        with tempo.abschnitt("STEP: Gegenprobe Rohr (Prüfdialog)"):
            step.rohre_gegenprobe(messwerte, k.profile, maschine_3d)    # Rohr liegt im Editor wie in der STEP
        from . import art_korrekturen       # N5: Art vor dem Prüfen, von Hand geänderte kommen in die Prüfsammlung
        self._art_start = art_korrekturen.start_merken([m for m in messwerte if not step.noch_in_messung(m)])
        self.art_korrekturen = []
        self.blech_werkstoffe = blech_werkstoffe or {}      # {ID: Zeile blech_werkstoffe} für die Blechzeilen
        self.blech_daten = blech_daten
        self.werkstoff, self.stueck, self.zukauf_liste = werkstoff, stueck, zukauf_liste
        mit_blechen = zukauf_liste is not None
        self.setWindowTitle(f"STEP-Import prüfen ({len(messwerte)} Teil{'e' if len(messwerte) != 1 else ''})")
        self.resize(1350, 720)
        bild = self.screen().availableGeometry() if self.screen() else None
        if bild is not None and bild.height() >= 600:      # Laptop 1366×768: Fenster nie höher als der Bildschirm
            self.resize(min(1350, bild.width() - 16), min(720, bild.height() - 40))
        self.dateien = list(dict.fromkeys(m.get("datei") for m in messwerte))
        # S1: Anzahl/Sätze/Schweißbaugruppe je Datei im Modell ohne Qt (saetze, anzahl, baugruppe, bg_ziel,
        # mehrteilig sind Eigenschaften, die auf dieselben Wörterbücher zeigen)
        self.modell = _modell.SatzModell(messwerte, self.dateien, step.mehrteilig(messwerte, mit_blechen))
        # eigene Körper, die an ein Rohr geschweißt sind: standardmäßig nicht übernehmen (nur Gravur auf dem Rohr)
        self.anbau_von = step.anbau_von(messwerte)
        self.anbau_weglassen = all(m.get("_anbau_weglassen", True) for m in messwerte)
        self.datei_nr = 0
        self.zusatz_vorgabe = list(zusatz_vorgabe or ())     # aus dem Importprofil (step_importieren belegt vor)

        # Kopf (V2: untereinander, damit das Fenster in 1366 px passt): Kunde und Anfrage-Nr., Datei wechseln, Sätze
        self.kopf = QWidget()
        kopf_lay = QVBoxLayout(self.kopf)
        kopf_lay.setContentsMargins(0, 0, 0, 0)
        kopf_lay.setSpacing(4)
        kunde_zeile, datei_zeile = QHBoxLayout(), QHBoxLayout()
        # Importengine (20.11.2026): Schrittleiste Import › Analyse › Ergebnis › Kontrolle › Korrektur › Kalkulation
        from . import importanalyse_dialog
        self.schrittleiste = importanalyse_dialog.schrittleiste(messwerte)
        kopf_lay.addWidget(self.schrittleiste)
        # S2: Statuschips der Erkennung, Anfragefilter, „Nächstes prüfen“/„Passt“ (weiter unten gefüllt)
        self._status_zeile = QHBoxLayout()
        kopf_lay.addLayout(self._status_zeile)
        self.ampel_zusatz = QLabel()        # Kalkulationsbereiche, Anfragewerte, offener Widerspruch
        self.ampel_zusatz.setWordWrap(True)
        self.ampel_zusatz.hide()
        kopf_lay.addWidget(self.ampel_zusatz)
        kopf_lay.addLayout(kunde_zeile)
        kopf_lay.addLayout(datei_zeile)
        kl = datei_zeile
        self.zurueck, self.vor = QPushButton("◀"), QPushButton("▶")
        for b, schritt, tipp in ((self.zurueck, -1, "Vorige STEP-Datei"), (self.vor, 1, "Nächste STEP-Datei")):
            b.setFixedWidth(36)
            b.setToolTip(tipp)
            b.clicked.connect(lambda _=False, s=schritt: self.datei_waehlen(self.datei_nr + s))
        self.datei_text = QLabel()
        f = self.datei_text.font()
        f.setBold(True)
        self.datei_text.setFont(f)
        self.datei_text.setMinimumWidth(80)         # lange Dateinamen machen das Fenster nicht breiter (V2)
        self.datei_text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.satz_feld = QWidget()
        sl = QHBoxLayout(self.satz_feld)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.addWidget(QLabel("Anzahl:"))
        self.satz_spin = RechenSpinGanz()
        self.satz_spin.setRange(1, 100000)
        self.satz_spin.setToolTip("Anzahl dieser Baugruppe. Ohne Satz: Stückzahl jedes Teils (Einzelpositionen). "
                                  "Mit „Als Satz“: Anzahl Sätze.")
        self.satz_spin.valueChanged.connect(lambda n: self.anzahl_setzen(n))
        sl.addWidget(self.satz_spin)
        self.satz_knopf = QPushButton("Als Satz")
        self.satz_knopf.setCheckable(True)
        self.satz_knopf.setToolTip("Die Teile dieser Datei als Satz anlegen (Satzname = Dateiname, gleiche Teile eine "
                                   "Position mit Stück je Satz). Nicht gedrückt = jedes Teil eine Einzelposition.")
        self.satz_knopf.toggled.connect(lambda an: self.als_satz_setzen(an))
        sl.addWidget(self.satz_knopf)
        # Schweißbaugruppe: Satz als Position der Art Schweißbaugruppe mit den Unterbaugruppen der STEP-Struktur
        self.bg_haken = QCheckBox("als Schweißbaugruppe")
        self.bg_haken.setToolTip("Den Satz als Schweißbaugruppe anlegen: Unterbaugruppen mit Menge aus der STEP-Datei, "
                                 "Einzelteile zugeordnet. Nahtgruppen und Arbeitsgänge danach im Editor ergänzen.")
        self.bg_haken.toggled.connect(lambda an: self.baugruppe.__setitem__(self.datei, bool(an)) or
                                      self.ziel_wahl.setEnabled(bool(an)) or self._zukauf_haken(self.datei, an) or
                                      self._satz_anzeigen())
        sl.addSpacing(12)
        sl.addWidget(self.bg_haken)
        # P8: Datei als Unterbaugruppe in die Schweißbaugruppe einer anderen Datei dieses Imports einhängen
        self.ziel_wahl = QComboBox()
        self.ziel_wahl.setToolTip("Mehrere STEP-Dateien als eine Baugruppe: diese Datei als Unterbaugruppe in die "
                                  "Schweißbaugruppe einer anderen Datei einhängen. 'Anzahl' gilt dann als Stück je "
                                  "übergeordneter Baugruppe.")
        self.ziel_wahl.currentIndexChanged.connect(lambda i: self._ziel_setzen(self.ziel_wahl.itemData(i)))
        sl.addWidget(self.ziel_wahl)
        self.satz_info = QLabel()
        self.kunde_wahl = None
        if kunden is not None:          # B1: Kunde direkt hier wählen (Vorschlag aus Ordnername/letztem Angebot)
            from .step_neu import OHNE_KUNDE
            self.kunde_wahl = QComboBox()
            self.kunde_wahl.setEditable(True)           # Tippen sucht (Nummer oder Name)
            self.kunde_wahl.setInsertPolicy(QComboBox.NoInsert)
            self.kunde_wahl.completer().setFilterMode(Qt.MatchContains)
            self.kunde_wahl.completer().setCompletionMode(self.kunde_wahl.completer().CompletionMode.PopupCompletion)
            self.kunde_wahl.setMinimumWidth(260)
            self.kunde_wahl.setToolTip("Kunde des neuen Angebots. Vorschlag aus dem Ordnernamen der STEP-Dateien bzw. "
                                       "dem letzten Angebot mit Importprofil; ein Wechsel wendet das Importprofil des "
                                       "Kunden an.")
            self.kunde_wahl.addItem(OHNE_KUNDE, "")
            for kd in sorted(kunden, key=lambda z: str(z.get("name") or "").lower()):
                self.kunde_wahl.addItem(f"{kd['kundennr']} – {kd.get('name') or ''}", str(kd["kundennr"]))
            i = self.kunde_wahl.findData(str(kundennr or ""))
            self.kunde_wahl.setCurrentIndex(max(i, 0))
            self.kunde_wahl.currentIndexChanged.connect(lambda _i: self._kunde_setzen())
            kunde_zeile.addWidget(QLabel("Kunde:"))
            kunde_zeile.addWidget(self.kunde_wahl)
            kunde_zeile.addSpacing(18)
        self.referenz = None
        if referenz is not None:        # V5: Anfrage-Nr. des Kunden gleich hier (Vorschlag aus Ordnername/Formular)
            self.referenz = QLineEdit(str(referenz or ""))
            self.referenz.setPlaceholderText("z. B. Anfrage-Nr. des Kunden")
            self.referenz.setToolTip("Kundenreferenz des Angebots (Anfrage-Nr. des Kunden), steht im Angebots-PDF. "
                                     "Vorschlag aus dem Ordnernamen der STEP-Dateien (z. B. „Anfrage 4711“) bzw. dem "
                                     "Anfrageformular.")
            self.referenz.setMaximumWidth(220)
            kunde_zeile.addWidget(QLabel("Anfrage-Nr.:"))
            kunde_zeile.addWidget(self.referenz)
        kunde_zeile.addStretch(1)
        self.mail_hinweis = None
        if hinweis:                     # E-Mail der Anfrage (28.10.2026): was vorbelegt wurde
            text = "✉ Aus E-Mail/Formular: " + " · ".join(hinweis)
            self.mail_hinweis = QLabel(text)
            self.mail_hinweis.setWordWrap(True)
            self.mail_hinweis.setObjectName("nebentext")
            # höchstens zwei Zeilen hoch (MSG mit vielen Teilen 03.11.2026), ganzer Text im Tooltip
            self.mail_hinweis.setMaximumHeight(2 * self.mail_hinweis.fontMetrics().lineSpacing() + 4)
            self.mail_hinweis.setToolTip("Vorschläge aus der E-Mail im Anfrage-Ordner. Kunde, Werkstoff und Stückzahlen "
                                         "hier prüfen; Lieferzeit und Bemerkung stehen danach im Angebotskopf.\n\n"
                                         + "\n".join(hinweis))
            kopf_lay.insertWidget(1, self.mail_hinweis)
        self.mail_haken = {}            # KI-001: Feld -> QCheckBox (Übernahme nur mit Häkchen)
        self._mail_werte = {w["feld"]: w for w in mail_werte or ()}
        if self._mail_werte:
            kasten = QWidget()
            ml = QHBoxLayout(kasten)
            ml.setContentsMargins(0, 0, 0, 0)
            ml.addWidget(QLabel("Aus der Mail übernehmen:"))
            for feld, w in self._mail_werte.items():
                cb = QCheckBox(f"{w['titel']} {w['wert']} ({w['sicherheit']})")
                cb.setChecked(bool(w.get("an")))
                cb.setToolTip(f"Fundstelle in der Mail: „{w['fundstelle']}“\nSicherheit: {w['sicherheit']}. "
                              "Ohne Häkchen gilt der Wert ohne Mail.")
                cb.toggled.connect(lambda an, f=feld: self._mail_haken_gesetzt(f, an))
                self.mail_haken[feld] = cb
                ml.addWidget(cb)
            ml.addStretch(1)
            kopf_lay.insertWidget(1 + (self.mail_hinweis is not None), kasten)
            self.mail_kasten = kasten
        self.pdf_wahl = {}              # Datei -> QComboBox (Zeichnung oder Formular, 28.10.2026)
        self.pdf_block = self._pdf_block(list(pdf_formulare or ()), pdf_neu)
        if self.pdf_block is not None:
            kopf_lay.insertWidget(1 + (self.mail_hinweis is not None), self.pdf_block)
        self.dateien_info = QLabel()
        self.dateien_info.setObjectName("nebentext")
        kl.addWidget(self.zurueck)
        kl.addWidget(self.vor)
        kl.addSpacing(6)
        # S3: Datei-Sprung „▾“ (alle Dateien mit Status) direkt neben dem Dateinamen
        from PySide6.QtWidgets import QToolButton
        self.datei_sprung = QToolButton()
        self.datei_sprung.setText("▾")
        self.datei_sprung.setToolTip("Zu einer anderen STEP-Datei springen (mit Status je Datei)")
        self.datei_sprung.setPopupMode(QToolButton.InstantPopup)
        self.datei_sprung.setAutoRaise(True)
        self.datei_sprung.setMenu(QMenu(self.datei_sprung))
        self.datei_sprung.menu().aboutToShow.connect(self._datei_menue_fuellen)
        kl.addWidget(self.datei_text, 1)
        kl.addWidget(self.datei_sprung)
        kl.addWidget(self.dateien_info)
        # S3: weitere Spalten über „Spalten ▾“ (wie Rechtsklick auf die Kopfzeile), Wahl je Arbeitsplatz gemerkt
        self.spalten_knopf = QToolButton()
        self.spalten_knopf.setText("Spalten ▾")
        self.spalten_knopf.setToolTip("Weitere Spalten der Teileliste ein- oder ausblenden (gilt für diesen "
                                      "Arbeitsplatz)")
        self.spalten_knopf.setPopupMode(QToolButton.InstantPopup)
        self.spalten_knopf.setAutoRaise(True)
        self.spalten_knopf.setMenu(QMenu(self.spalten_knopf))
        self.spalten_knopf.menu().aboutToShow.connect(lambda: self._spalten_menue_fuellen(self.spalten_knopf.menu()))
        kl.addWidget(self.spalten_knopf)
        satz_zeile = QHBoxLayout()      # Baugruppe: Anzahl, Als Satz, Schweißbaugruppe in eigener Zeile
        satz_zeile.addWidget(self.satz_feld)
        self.satz_info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)    # macht das Fenster nicht breiter
        satz_zeile.addWidget(self.satz_info, 1)
        satz_zeile.addStretch(1)
        kopf_lay.addLayout(satz_zeile)

        self.baum = ZellBaum()        # S3: Zellen ohne eingebettete Auswahlfelder
        self.baum.setColumnCount(len(self.SPALTEN))
        self.baum.setHeaderLabels(self.SPALTEN)
        self.baum.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.baum.setUniformRowHeights(True)
        self.baum.setStyleSheet("QTreeView::item { min-height: 26px; }")     # Platz für Auswahlfelder
        # Teileliste schrumpft nie unter TEILE_MIN Zeilen (MSG mit vielen Teilen, 03.11.2026): Kopf und PDF-Liste geben nach
        self.baum.setMinimumHeight(self.TEILE_MIN * 26 + 44)
        self.baum.currentItemChanged.connect(lambda it, *_: self._zeigen(it))
        self.baum.currentItemChanged.connect(lambda it, *_: self._markiert_datei(it))
        self.baum.currentItemChanged.connect(lambda *_: self._ampel_zeigen())      # M3: „Passt“ nur bei gelb
        self.baum.itemDoubleClicked.connect(self._doppelklick)
        self.baum.itemClicked.connect(self._kopf_geklickt)       # S3: Gruppenkopf Baugruppe wählt die Bauart
        self.baum.setContextMenuPolicy(Qt.CustomContextMenu)
        self.baum.customContextMenuRequested.connect(self._kontextmenue)
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("F2"), self.baum, activated=lambda: self.baum.zelle_bearbeiten()
                  or self.artikel_bearbeiten(self.baum.currentItem()),
                  context=Qt.WidgetShortcut)
        self._baum_fuellen()
        for c, b in enumerate((220, 50, 150, 175, 150, 110, 70, 120, 80, 95, 65, 130, 60, 100)):
            self.baum.setColumnWidth(c, b)
        self._spalten_an_auswahl()          # Art und Profil so breit wie die längste Auswahl (E1)
        # M1 (Patrick 07.11.2026): kein Querscrollen – Hinweis als Stichwort, Länge/Schneidweg/Konturen stehen im
        # Infofeld und sind ausgeblendet (Rechtsklick auf die Kopfzeile blendet sie ein), Anbauteile nur, wenn es welche
        # gibt; die übrigen Spalten passen sich der Breite an
        self.baum.setItemDelegateForColumn(self.SP_HINWEIS, _HinweisDelegat(self.baum))
        self.baum.setColumnWidth(self.SP_HINWEIS, 130)
        self.spalten_gezeigt = self._spalten_gemerkt()      # S3: je Arbeitsplatz gemerkt
        self._spalten_sichtbar()
        kopf = self.baum.header()
        kopf.setContextMenuPolicy(Qt.CustomContextMenu)
        kopf.customContextMenuRequested.connect(self._spalten_menue)
        self._einpassen = _Einpassen(self.baum, self.spalten_einpassen)

        # Werte für mehrere Teile auf einmal (zwei Zeilen, V2): Werkstoff, Stückzahl, Zusatzarbeit (V4)
        self.leiste = QWidget()
        leiste_lay = QVBoxLayout(self.leiste)
        leiste_lay.setContentsMargins(0, 0, 0, 0)
        leiste_lay.setSpacing(4)
        # S5: Werte für mehrere Teile in einer Auswahlleiste: erscheint ab zwei markierten Zeilen oder über den
        # Knopf „Werte setzen …“; darin Werkstoff, Stückzahl, Zusatzarbeit, Art, Profil und Für markierte/Für alle
        from . import bausteine
        self.auswahl = bausteine.auswahlleiste(einzahl="Teil", mehrzahl="Teile", aufheben=self._auswahl_aufheben)
        self.auswahl.setToolTip("Mehrere Zeilen markieren (Strg/Umschalt), Werte wählen und „Für markierte“; „Für "
                                "alle“ gilt für alle Teile aller STEP-Dateien. Leere Auswahl = bleibt wie es ist.")
        leiste_lay.addWidget(self.auswahl)
        alle = QHBoxLayout()
        self.auswahl.layout().insertLayout(1, alle)
        self.alle_ws = QComboBox()
        liste_fuellen(self.alle_ws, k, "werkstoff", "(Werkstoff)")
        self.alle_stk = RechenSpinGanz()
        self.alle_stk.setRange(0, 100000)
        self.alle_stk.setSpecialValueText("(Stückzahl)")
        alle.addWidget(self.alle_ws)
        alle.addWidget(self.alle_stk)
        self.alle_zusatz = QComboBox()
        self.alle_zusatz.addItem("(Zusatzarbeit)", None)
        for n in zusatzarbeiten or ():
            self.alle_zusatz.addItem(f"+ {n}", n)
        self.alle_zusatz.setToolTip("Zusatzarbeit (z. B. Feuerverzinken) mit „Für markierte“ bzw. „Für alle“ an die "
                                    "Teile hängen; sie kommt beim Übernehmen in jede Position (Preis aus den "
                                    "Stammdaten). Die Spalte Zusatzarbeiten zeigt die Wahl, Rechtsklick entfernt sie.")
        if not zusatzarbeiten:  # nur ausblenden (geister.py)
            self.alle_zusatz.hide()
        alle.addWidget(self.alle_zusatz)
        # L6: Art und Profil für mehrere Teile auf einmal
        self.alle_art = QComboBox()
        self.alle_art.addItem("(Art)", None)
        for gr in step.ART_GRUPPEN:
            self.alle_art.addItem(gr, gr)
        self.alle_art.setToolTip("Art (Blech, Rohr/Profil, Dreh-/Frästeil) mit „Für markierte“ bzw. „Für alle“ "
                                 "setzen; Teile, die so nicht messbar sind, bleiben wie sie sind. Die Wahl wird für "
                                 "den nächsten Import gemerkt.")
        alle.addWidget(self.alle_art)
        self.alle_profil = QComboBox()
        self.alle_profil.addItem("(Profil)", None)
        for pid in sorted(getattr(k, "profile", {}) or {}):
            self.alle_profil.addItem(pid, pid)
        self.alle_profil.setToolTip("Profil-ID für die markierten bzw. alle Rohre und Profile setzen (Bleche und "
                                    "Dreh-/Frästeile bleiben)")
        alle.addWidget(self.alle_profil)
        for text, nur, tipp in (("Für markierte", True, "Markierte Zeilen dieser Datei"),
                                ("Für alle", False, "Alle Teile aller STEP-Dateien")):
            b = QPushButton(text)
            b.setToolTip(tipp)
            b.clicked.connect(lambda _=False, nur=nur: self.alle_setzen(nur_markierte=nur))
            alle.addWidget(b)
        grund_setzen = self.auswahl.setzen

        def auswahl_setzen(n):
            grund_setzen(n)
            if n < 2:
                self.auswahl.text.setText("Werte setzen:")
            self.auswahl.setVisible(n >= 2 or self.werte_knopf.isChecked())
        self.auswahl.setzen = auswahl_setzen
        alle = QHBoxLayout()
        leiste_lay.addLayout(alle)
        self.werte_knopf = QPushButton("Werte setzen …")
        self.werte_knopf.setCheckable(True)
        self.werte_knopf.setToolTip("Leiste zum Setzen von Werkstoff, Stückzahl, Zusatzarbeit, Art und Profil für "
                                    "markierte oder alle Teile ein- und ausblenden (kommt auch von selbst, sobald "
                                    "zwei Zeilen markiert sind)")
        self.werte_knopf.toggled.connect(lambda *_: self._auswahl_zaehlen())
        alle.addWidget(self.werte_knopf)
        for text, an in (("Alle wählen", True), ("Keine wählen", False)):
            b = QPushButton(text)
            b.setToolTip("Alle Teile aller STEP-Dateien")
            b.clicked.connect(lambda _=False, an=an: self.alle_waehlen(an))
            alle.addWidget(b)
        alle.addStretch(1)
        self.baum.itemSelectionChanged.connect(self._auswahl_zaehlen)
        self._auswahl_zaehlen()
        # Erkennungs-Ampel (Optimierungsplan C1, S2: als Statuschips oben): nur die gelben und roten Teile ansehen.
        # ampel_info behält die ganze Zusammenfassung als Text (Tooltip der Chips), sichtbar ist ampel_zusatz.
        from . import step_pruef_kopf
        self.ampel_filter = "alle"
        self.ampel_info = QLabel()
        self.status_chips = step_pruef_kopf.statuschips(self.ampel_filter_setzen)
        st = self._status_zeile
        st.addWidget(self.status_chips, 1)
        self.nur_pruefen = QCheckBox("Nur zu prüfende")    # bleibt als Schalter (wie Chip „Zu prüfen“), ohne Anzeige
        self.nur_pruefen.setToolTip("Sicher erkannte (grüne) Teile ausblenden")
        self.nur_pruefen.toggled.connect(self.nur_pruefen_setzen)
        # A-2026-006 P5: Anfrageprüfer – Teile nach dem Stand der Anfragewerte filtern
        from . import anfrage_befund
        self.befund_filter = QComboBox()
        self.befund_filter.addItems(anfrage_befund.FILTER)
        self.befund_filter.setToolTip("Teile nach den Werten aus der Anfrage (Stückzahl, Werkstoff, Revision) "
                                      "filtern: Prüfen = gelb oder mehrdeutig, Widerspruch = Quellen nennen "
                                      "Verschiedenes, Fehlt = keine Menge gefunden, Bestätigt = von Hand bzw. mit "
                                      "„Passt“ bestätigt")
        self.befund_filter.currentIndexChanged.connect(lambda *_: self.filter_anwenden())
        st.addWidget(self.befund_filter)
        self.widerspruch_bestaetigt = False     # F5: offene Widersprüche einmal bestätigen (zweites Übernehmen)
        # Vorschlag M3: gelbe Teile der Reihe nach durchgehen (F8), „Passt“ (Leertaste) bestätigt das gezeigte Teil
        self.naechst_knopf = QPushButton("Nächstes prüfen")
        self.naechst_knopf.setToolTip("Zum nächsten gelben Teil springen, die 3D-Ansicht zeigt es (F8)")
        self.naechst_knopf.clicked.connect(lambda: self.naechstes_pruefen())
        st.addWidget(self.naechst_knopf)
        self.passt_knopf = QPushButton("Passt")
        self.passt_knopf.setToolTip("Gezeigtes gelbes Teil ist richtig: anhaken, grün, weiter zum nächsten (Leertaste)")
        self.passt_knopf.clicked.connect(lambda: self.passt())
        st.addWidget(self.passt_knopf)
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("F8"), self, activated=lambda: self.naechstes_pruefen())
        QShortcut(QKeySequence(Qt.Key_Space), self.baum, activated=self._leertaste, context=Qt.WidgetShortcut)
        self._ampel_zeigen()
        # 3D-Schnittbearbeitung (nur wenn ausgewählt): Gehrungen und schräge Bohrungen aller Teile in 3D
        zeile_3d = QHBoxLayout()
        self.d3 = QCheckBox("3D-Schnittbearbeitung aktivieren")
        gehr = bohr = sonder = 0
        for m in messwerte:
            g_, b_ = step.kandidaten_3d(m)
            gehr, bohr, sonder = gehr + g_, bohr + b_, sonder + step.sonder_3d(m)
        # Vorgabe an, wenn die Maschine des Angebots 3D kann und Schnitte nicht senkrecht stehen (Patrick 24.10.2026)
        self.d3.setChecked(any(m.get("_d3") for m in messwerte) if any("_d3" in m for m in messwerte)
                           else bool(maschine_3d and (gehr or bohr or sonder)))
        self.d3.setToolTip("3D = Schnittfläche nicht senkrecht (90°) zur Rohroberfläche (gemessen, ab 0,5°). "
                           "Gehrungen an den Enden und schräge Bohrungen aller Teile, die das sind, mit geschwenktem "
                           "Laserkopf (3D) rechnen; Gehrungen, die überall senkrecht zur Wand stehen, bleiben 2D. Aus = 2D wie bisher; Teile mit schrägen Bohrungen bekommen dann den "
                           "Hinweis „3D prüfen“. Teile ohne solche Schnitte bleiben 2D. Vorgabe: an, wenn die "
                           "Maschine des Angebots 3D kann. Korrektur je Teil im Rohr-Editor (Schneidweg berechnen …).")
        self.d3_info = QLabel(f"nicht senkrecht zur Oberfläche: {gehr} Gehrung{'en' if gehr != 1 else ''} an "
                              f"Enden, {bohr} schräge Bohrung{'en' if bohr != 1 else ''}" +
                              (f", {sonder} schräge Kontur{'en' if sonder != 1 else ''}" if sonder else "") +
                              (" – 3D prüfen" if bohr else ""))
        self.d3_info.setStyleSheet(f"color: {design.GELB_TEXT};" if bohr else f"color: {stil.farbe(design.TEXT_GRAU).name()};")
        zeile_3d.addWidget(self.d3)
        zeile_3d.addWidget(self.d3_info, 1)
        self.anbau_weg = QCheckBox("Anbauteile nicht ins Angebot übernehmen")
        self.anbau_weg.setChecked(self.anbau_weglassen)
        self.anbau_weg.setToolTip("Eigene Körper (Bleche, Bolzen …), die an ein Rohr geschweißt sind, werden nicht "
                                  "als Positionen übernommen; das Rohr bekommt nur ihre Gravur. Aus = sie werden wie "
                                  "andere Teile übernommen.")
        if not self.anbau_von:  # nur ausblenden (geister.py)
            self.anbau_weg.hide()
        self.anbau_weg.toggled.connect(self.anbau_weglassen_setzen)
        zeile_3d.addWidget(self.anbau_weg)
        # Paket 1 (Patrick 12.11.2026): Zukaufteile als Liste, per Klick ins Angebot; in der Baugruppe ausblenden
        self.zk_knopf = QPushButton("Zukaufteile …")
        self.zk_knopf.setToolTip("Liste der erkannten Zukaufteile (Schrauben, Muttern, Scheiben, Niete, Stifte …) mit "
                                 "Kategorie, Norm, Größe und Grund: per Klick als Position ins Angebot übernehmen, "
                                 "Vorschläge annehmen oder ablehnen.")
        self.zk_knopf.clicked.connect(lambda: self.zukaufteile_zeigen())
        zeile_3d.addWidget(self.zk_knopf)
        self.analyse_knopf = QPushButton("Importanalyse …")
        self.analyse_knopf.setToolTip("Alle erkannten Teile mit Kategorie und Konfidenz, die Merkmale je Teil (Lage, "
                                      "Abmessung, Bearbeitung), Baugruppen mit gleichen Teilen, Varianten und "
                                      "Verbindungen sowie die Befunde der Dateien (ZIP, nicht lesbare Formate); "
                                      "Bauteilliste als CSV.")
        self.analyse_knopf.clicked.connect(lambda: self.importanalyse_zeigen())
        zeile_3d.addWidget(self.analyse_knopf)
        # Filter der Baugruppen-Ansicht (Normteil-Erkennung, Patrick 21.11.2026): Zukaufteile haben eine eigene Farbe
        self.zk_filter = QComboBox()
        self.zk_filter.addItems(ZK_FILTER)
        self.zk_filter.setToolTip("Welche Teile die 3D-Ansicht der Baugruppe zeigt (nur Anzeige): alle, ohne die "
                                  "Zukaufteile (Normteile), nur die Zukaufteile oder nur die unsicheren Vorschläge. "
                                  "Zukaufteile sind dunkelgrau (Stahl).")
        self.zk_filter.currentIndexChanged.connect(lambda *_: self._zeigen(self.baum.currentItem()))
        zeile_3d.addWidget(self.zk_filter)
        self._zukauf_knopf_zeigen()

        # Knickrahmen aus Einzelrohren (K1-2): Vorschlag, wenn Rohre mit passenden Gehrungen aneinanderstoßen
        self.knick_zeile = QWidget()
        kz = QHBoxLayout(self.knick_zeile)
        kz.setContentsMargins(0, 0, 0, 0)
        self.knick_info = QLabel()
        self.knick_info.setObjectName("warntext")
        self.knick_info.setWordWrap(True)
        self.knick_knopf = QPushButton("Knickverbindung erstellen …")
        self.knick_knopf.setToolTip("Die vorgeschlagenen Rohre zu einem Knickrahmen verbinden (ein gestrecktes Rohr "
                                    "mit V-Ausschnitten). Eigene Auswahl: Rohre markieren, Rechtsklick.")
        self.knick_knopf.clicked.connect(lambda: self.knick_erstellen())
        kz.addWidget(self.knick_info, 1)
        kz.addWidget(self.knick_knopf)
        if not funktionen.an("funktion_knick_steck"):        # Funktion ausgeschaltet (funktionen.py)
            self.knick_knopf.hide()
        # Vorschlag N3: Körper aus mehreren verschmolzenen Teilen (gelb) an Muttern/Kugeln trennen
        self.aufteil_zeile = QWidget()
        az = QHBoxLayout(self.aufteil_zeile)
        az.setContentsMargins(0, 0, 0, 0)
        self.aufteil_info = QLabel()
        self.aufteil_info.setObjectName("warntext")
        self.aufteil_info.setWordWrap(True)
        self.aufteil_knopf = QPushButton("Aufteilen")
        self.aufteil_knopf.setToolTip("Körper aus mehreren Teilen an erkennbaren Anbauten trennen (Mutter/Sechskant, "
                                      "Schraube, Bolzen/Gewindestange, Kugel): jedes Teil wird einzeln gemessen, die Mutter wird Normteil. Lage und "
                                      "Form bleiben wie in der STEP.")
        self.aufteil_knopf.clicked.connect(lambda: self.aufteilen())
        # Paket 5 (CAD-Plan, ArTube 2.4.2): Außenwände des Rohrs im 3D von Hand wählen, Rest wird Anbauteil
        self.wand_knopf = QPushButton("An Außenwänden trennen")
        self.wand_knopf.setToolTip(WAND_TIPP)
        self.wand_knopf.clicked.connect(lambda: self.an_waenden_trennen())
        self.wand_knopf.hide()
        az.addWidget(self.aufteil_info, 1)
        az.addWidget(self.wand_knopf)
        az.addWidget(self.aufteil_knopf)
        self.aufteil_zeile.hide()
        # Vorschlag M2: Profil fehlt in den Stammdaten -> gleich hier anlegen (Fenster „Neue Abmessung“, Maße vorbelegt)
        self.profil_zeile = QWidget()
        pz = QHBoxLayout(self.profil_zeile)
        pz.setContentsMargins(0, 0, 0, 0)
        self.profil_info = QLabel()
        self.profil_info.setObjectName("warntext")
        self.profil_info.setWordWrap(True)
        self.profil_knopf = QPushButton("Profil anlegen")
        self.profil_knopf.setToolTip("Fehlendes Profil in den Stammdaten anlegen: Form und Maße aus der Messung "
                                     "vorbelegt, Querschnitt und Gewicht rechnet das Programm. Danach gilt es für alle "
                                     "Teile mit diesem Profil.")
        self.profil_knopf.clicked.connect(lambda: self.profil_anlegen())
        pz.addWidget(self.profil_info, 1)
        pz.addWidget(self.profil_knopf)
        self.profil_zeile.hide()
        self.nachmess_info = QLabel()       # N4: langsame Teile werden noch gemessen
        self.nachmess_info.setObjectName("warntext")
        self.nachmess_info.setWordWrap(True)
        self.nachmess_info.hide()
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.kopf)
        # S2: Hinweiszeilen in EINEM Band „Offene Punkte“ (doppelte Artikelnummern kommen unten dazu)
        self.doppelt_info = QLabel()        # gleiche Artikelnummer an verschiedenen Teilen (artikel_pruefen)
        stil.textrolle(self.doppelt_info, "fehler")
        self.doppelt_info.setWordWrap(True)
        self.doppelt_info.hide()
        self.aufgaben = step_pruef_kopf.Aufgabenband([self.knick_zeile, self.aufteil_zeile, self.profil_zeile,
                                                      self.nachmess_info, self.doppelt_info])
        ll.addWidget(self.aufgaben)
        ll.addWidget(self.baum, 1)
        ll.addWidget(self.leiste)
        ll.addLayout(zeile_3d)
        # B1: fehlende Profile und doppelte Artikel als Häkchen statt Rückfragen nach dem Übernehmen
        self.vor_zeile = QWidget()
        vz = QVBoxLayout(self.vor_zeile)
        vz.setContentsMargins(0, 0, 0, 0)
        self.profile_haken = QCheckBox()
        self.profile_haken.setChecked(True)
        self.profile_haken.setToolTip("Profile, die in den Stammdaten fehlen, beim Übernehmen aus den Messwerten "
                                      "anlegen (danach unter Einstellungen → Profile prüfen). Aus = die Teile kommen "
                                      "ohne Profil ins Angebot.")
        self.doppelt_haken = QCheckBox()
        self.doppelt_haken.setToolTip("Artikelnummern, die schon im Angebot stehen, trotzdem noch einmal eintragen. "
                                      "Aus = diese Teile werden übersprungen.")
        self.lernen_haken = QCheckBox()     # B8: Korrekturen fürs nächste Mal merken
        self.lernen_haken.setToolTip("Was hier korrigiert wurde, beim nächsten STEP-Import dieses Kunden gleich so "
                                     "vorbelegen (Einstellungen → Importprofile). Abgewählte Teile kommen als "
                                     "Normteil-Begriffe dazu.")
        for w in (self.profile_haken, self.doppelt_haken, self.lernen_haken):
            stil.textrolle(w, "warn")
            vz.addWidget(w)
        ll.addWidget(self.vor_zeile)
        self.artikel_pruefen()
        self.ansicht = Ansicht3DMitKnoepfen()
        wahl = self.ansicht.ansicht.wahl                # Auswahl im 3D: Körper der Baugruppe = Zeilen der Liste
        wahl.koerper_name, wahl.koerper_info = self.koerper_name, self.koerper_info
        wahl.geaendert.connect(self._wahl_aus_3d)
        teil = QSplitter(Qt.Horizontal)
        teil.addWidget(links)
        # S4: rechts Reiter 3D · Details · Merkmale · Herkunft (step_pruef_detail), 3D bleibt die Ansicht von bisher
        from .step_pruef_detail import DetailBereich
        self.detail = DetailBereich(self.ansicht)
        teil.addWidget(self.detail)
        teil.setSizes([880, 470])           # M1: etwas mehr Platz für die Liste
        lay = QVBoxLayout(self)
        lay.addWidget(teil, 1)
        hinweis = hilfe.Hinweis("Häkchen = Teil übernehmen, Artikelnummer ändern: Doppelklick oder F2 auf die erste "
                         "Spalte. Profil, Werkstoff und Stückzahl je Teil wählen; leer = später "
                         "eintragen. Art: eine andere wählen, wenn das Teil falsch erkannt wurde. Nicht übernehmbare "
                         "Teile (in 3D magenta): darunter Profilform und Profil-ID wählen und „Nachtragen“. Anbauteile (aufgeschweißte Bolzen, Laschen …): Doppelklick auf "
                         "die Spalte Anbauteile = prüfen. Mit ◀ ▶ zwischen den STEP-Dateien wechseln; Übernehmen übernimmt alle Dateien. "
                         "Enthält eine Datei mehrere Teile, steht sie als Baugruppe da; die Teile werden Einzelpositionen, "
                         "„Anzahl“ oben setzt die Stückzahl aller Teile. Knopf „Als Satz“: die Datei wird ein Satz, "
                         "Anzahl = Sätze, die Spalte zeigt Stück je Satz, "
                         "Stückzahl = Sätze × Stück je Satz. Mehrere Zeilen "
                         "markieren (Strg/Umschalt) und unten Werte setzen; „Für alle“ gilt für alle Dateien. In der "
                         "3D-Ansicht: Anfangsschnitt orange, Endschnitt violett, Innenkonturen rot, Gravur grün, "
                         "Anbauteile sandfarben.", schluessel="step_pruefen")    # erster Satz, Rest hinter „mehr“ (L7)
        lay.addWidget(hinweis)
        # S6: eine Hauptaktion „Übernehmen“ mit Pfeil ▾ (mit Angebots-PDF bzw. fertigstellen) und Abbrechen;
        # Übernehmen bleibt Standardknopf (Eingabetaste)
        from PySide6.QtGui import QKeySequence, QShortcut
        from PySide6.QtWidgets import QToolButton
        self.uebernehmen_knopf = QPushButton("Übernehmen")
        self.uebernehmen_knopf.setObjectName("primaer")
        self.uebernehmen_knopf.setDefault(True)
        self.uebernehmen_knopf.setToolTip("Gewählte Teile als Positionen ins Angebot übernehmen (Pfeil daneben: mit "
                                          "Angebots-PDF oder fertigstellen)")
        self.uebernehmen_knopf.clicked.connect(self.accept)
        self.mehr_knopf = QToolButton()
        self.mehr_knopf.setText("▾")
        self.mehr_knopf.setToolTip("Übernehmen und Angebot (PDF) bzw. Übernehmen und fertigstellen")
        self.mehr_knopf.setPopupMode(QToolButton.InstantPopup)
        menue = QMenu(self.mehr_knopf)
        self.pdf_knopf = menue.addAction("Übernehmen und Angebot (PDF)")
        self.pdf_knopf.setToolTip("Übernehmen, optimieren, prüfen und gleich das Angebots-PDF schreiben (Strg+Eingabe)")
        self.pdf_knopf.triggered.connect(self.mit_pdf)
        # Paket D (E1): Übernehmen und das Angebot in einem Zug fertigstellen (PDF, Outlook-Antwort, Verschickt)
        self.fertig_knopf = menue.addAction("Übernehmen und fertigstellen")
        self.fertig_knopf.setToolTip("Übernehmen, optimieren, prüfen, Angebots-PDF, Antwort auf die Anfrage-Mail in "
                                     "Outlook, Vorgang Verschickt und Wiedervorlage. Gesendet wird nur in Outlook.")
        self.fertig_knopf.triggered.connect(self.mit_fertigstellen)
        menue.setToolTipsVisible(True)
        self.mehr_knopf.setMenu(menue)
        abbrechen = QPushButton("Abbrechen")
        abbrechen.setAutoDefault(False)
        abbrechen.clicked.connect(self.reject)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.mit_pdf)
        # S6: Zusammenfassung links im Fuß („8 von 11 Teilen werden übernommen · 2 Sätze“)
        self.fuss_text = QLabel()
        stil.textrolle(self.fuss_text, "neben")
        # Ordner je Angebot (B3): STEP-Dateien in den Unterordner STEP kopieren, Vorgabe aus den Einstellungen
        self.kopieren_haken = QCheckBox("STEP-Dateien in den Ordner des Angebots kopieren")
        self.kopieren_haken.setToolTip("Beim Übernehmen werden die gewählten STEP-Dateien in den Unterordner „STEP“ "
                                       "im Ordner des Angebots kopiert. Vorgabe: Einstellungen → STEP-Import.")
        self.kopieren_haken.setChecked(bool(step_kopieren))
        if step_kopieren is None:  # nur ausblenden (geister.py)
            self.kopieren_haken.hide()
        unten = QHBoxLayout()
        unten.addWidget(self.fuss_text)
        unten.addSpacing(12)
        unten.addWidget(self.kopieren_haken)
        unten.addStretch(1)
        haupt = QHBoxLayout()           # Übernehmen und ▾ als eine Einheit
        haupt.setSpacing(1)
        haupt.addWidget(self.uebernehmen_knopf)
        haupt.addWidget(self.mehr_knopf)
        unten.addLayout(haupt)
        unten.addWidget(abbrechen)
        lay.addLayout(unten)
        for d in self.mehrteilig:       # ohne Satz: Anzahl = gemeinsame Stückzahl der Teile (z. B. aus dem Formular)
            stk = {z.werte["einzeln"] for z in self.zeilen if z.datei == d}
            if not self.saetze.get(d) and len(stk) == 1 and stk != {0}:
                self.anzahl[d] = int(stk.pop())
        # Satz/Schweißbaugruppe aus dem Namen vorwählen (Patrick 03.11.2026): „Satz“ bzw. „schweiß…“ im Dateinamen
        # oder Baugruppennamen der STEP; nur beim ersten Öffnen (gespeicherte Wahl _saetze geht vor)
        self.satz_grund = {}
        for d in self.mehrteilig:
            if any("_saetze" in m for m in messwerte if m.get("datei") == d):
                continue
            art, wort = satz_aus_namen(d, [m.get("pfad") for m in messwerte if m.get("datei") == d])
            if art:
                self.saetze_setzen(self.anzahl.get(d, 1), d)
                self.baugruppe[d] = self.baugruppe.get(d) or art == "schweiss"
                self.satz_grund[d] = (art, wort)
        self.datei_waehlen(0)
        # Häkchen der Vorprüfung nach Änderungen auffrischen, gesammelt (nicht während die Liste aufgebaut wird)
        self._vor_uhr = QTimer(self)
        self._vor_uhr.setSingleShot(True)
        self._vor_uhr.setInterval(150)
        self._vor_uhr.timeout.connect(self.vorpruefung_zeigen)
        self.baum.itemChanged.connect(lambda *_: self._vor_uhr.start())
        self.baum.itemChanged.connect(self._artikel_geaendert)
        self.baum.currentItemChanged.connect(lambda *_: self._vor_uhr.start())
        self.anbau_weg.toggled.connect(lambda *_: self._vor_uhr.start())
        self.alle_ws.currentIndexChanged.connect(lambda *_: self._vor_uhr.start())
        self.werte_schreiben()
        self.fuss_zeigen()
        self._start = [m.get("_uebernehmen") for m in self.messwerte]       # Stand beim Öffnen (B8)
        self._ws_start, self._anbau_start = self.werkstoff, self.anbau_weg.isChecked()
        for feld, cb in self.mail_haken.items():       # KI-001: ohne Häkchen gleich den Wert ohne Mail zeigen
            if not cb.isChecked():
                self._mail_haken_gesetzt(feld, False)
        self.vorpruefung_zeigen()

    def _baum_fuellen(self):
        from . import tempo
        with tempo.abschnitt("STEP: Prüfdialog Liste füllen"):
            return self._baum_fuellen_roh()

    def _baum_fuellen_roh(self):
        """Rohrliste aufbauen (auch nach einem Wechsel der Art): je Datei und Profil eine Gruppe, je Gruppe gleicher
        Teile eine Zeile; Eingaben stehen in den Messwerten (_uebernehmen, _werkstoff, _stueck …)."""
        from . import anbau, drehfraes, step, zukauf, zukaufteile
        messwerte, k, werkstoff, stueck, zukauf_liste = (self.messwerte, self.k, self.werkstoff, self.stueck,
                                                         self.zukauf_liste)
        mit_blechen = zukauf_liste is not None
        if mit_blechen:     # Werkstoff der Bleche wie die Rohre der Datei, sonst S235 (Patrick 03.11.2026)
            step.drehfraes_vorbelegen(messwerte, k.profile)    # Buchse u. ä. mit Profil in den Stammdaten: Rohr
            step.kantprofil_vorbelegen(messwerte, k.profile)   # Kantteil mit Profil in den Stammdaten: Profil
            step.bleche_werkstoff_vorbelegen(messwerte, werkstoff, k.werkstoffe, self.blech_werkstoffe)
        self.baum.clear()
        self.zeilen = []        # _Zeile je Gruppe gleicher Teile einer Datei
        self.gruppen = {}       # (Datei, gemessenes Profil) -> Gruppen-Item
        self.baugruppen = {}    # Datei mit mehreren Teilen -> Knoten 'Baugruppe' über ihren Gruppen
        for d in self.dateien:
            if d in self.mehrteilig:
                b = self.baugruppen[d] = QTreeWidgetItem(self.baum)
                b.setFirstColumnSpanned(True)
                f = b.font(0)
                f.setBold(True)
                b.setFont(0, f)
                b.setBackground(0, QBrush(stil.farbe(design.GELB_FLAECHE)))
                b.setExpanded(True)
        teile = step.teile_gruppen(messwerte, mit_blechen)
        fehler = [i for i, m in enumerate(messwerte) if not any(i in l for l in teile.values())
                  and m.get("_knick_von") is None]
        profile = k.auswahl("profil")
        reihe = sorted(teile.items(), key=lambda e: (self.dateien.index(messwerte[e[0]].get("datei")),
                                                     step.profil_vorschlag(messwerte[e[0]], k.profile) or ""))
        for erster, liste in reihe:
            m = messwerte[erster]
            datei = m.get("datei")
            ist_blech = step.blech(m) is not None
            ist_voll = mit_blechen and not ist_blech and step.ist_voll(m)     # Rund-/Vierkantstahl: Zukaufteil
            ist_df = mit_blechen and not ist_blech and drehfraes.ist(m)      # Dreh-/Frästeil: Zukaufteil
            ist_zk = ist_blech or ist_voll or ist_df
            vorschlag = self.BLECHGRUPPE if ist_blech else self.VOLLGRUPPE if ist_voll else \
                self.DREHGRUPPE if ist_df else \
                step.profil_vorschlag(m, k.profile)
            fehlt = not ist_zk and vorschlag not in k.profile
            g = self.gruppen.get((datei, vorschlag))
            if g is None:
                g = self.gruppen[(datei, vorschlag)] = QTreeWidgetItem(self.baugruppen.get(datei) or self.baum)
                g.setFirstColumnSpanned(True)
                g.setData(0, Qt.UserRole, vorschlag)
                f = g.font(0)
                f.setBold(True)
                g.setFont(0, f)
                g.setBackground(0, QBrush(stil.farbe(design.ROT_FLAECHE if fehlt else design.GRUEN_FLAECHE if ist_zk else design.BLAU_FLAECHE)))
                g.setExpanded(True)
            it = QTreeWidgetItem(g)
            it.setText(0, m.get("artikel") or m.get("datei") or "")
            it.setData(0, Qt.UserRole + 1, it.text(0))       # Artikelnummer beim Aufbau (Doppelklick ändert sie)
            # Zukaufteile (Bleche, Vollmaterial, Dreh-/Frästeile; Patrick 03.11.2026): nur mit „als Schweißbaugruppe“
            # automatisch angehakt, sonst entscheidest du selbst (nicht angehakt)
            gewaehlt = m.get("_uebernehmen", bool(self.baugruppe.get(datei)) and not m.get("_normteil")) \
                is not False if ist_zk else step.gewaehlt(m)
            if m.get("_normteil") and "_uebernehmen" not in m:
                # Normteil in Schweißbaugruppe oder Satz: als Zukaufteil zum Preis der Normteil-Liste (N6)
                gewaehlt = bool(self.baugruppe.get(datei) or self.saetze.get(datei))
            anbauteil = self.anbau_von.get(erster) if self.anbau_weglassen else None
            if anbauteil is not None and "_uebernehmen" not in m:
                gewaehlt = False
            it.setCheckState(0, Qt.Checked if gewaehlt else Qt.Unchecked)
            it.setText(1, str(len(liste)))
            for c, w in ((self.SP_LAENGE, m.get("_knick_laenge") or _f(m, "laenge")),
                         (self.SP_SCHNEIDWEG, _f(m, "schneidweg"))):
                it.setText(c, zahl_als_text(w, 1))
            if m.get("_knickrahmen"):
                it.setToolTip(self.SP_LAENGE, "Gestreckte Länge des Knickrahmens; Schneidweg wird beim Übernehmen "
                                              "für das ganze Rohr gerechnet")
            it.setText(self.SP_KONTUREN, str(int(_f(m, "konturen"))))
            anbauteile = anbau.lesen(m.get("anbauteile"))
            if anbauteile:
                it.setText(self.SP_ANBAU, anbau.kurz(anbauteile))
                it.setToolTip(self.SP_ANBAU, "Doppelklick: Anbauteile prüfen (nicht gelasert, nur Gravur)")
                if anbau.offen(anbauteile):
                    it.setBackground(self.SP_ANBAU, QBrush(stil.farbe(design.GELB_FLAECHE)))
            hinweis = ["Profil fehlt in den Stammdaten"] if fehlt else []
            if step.kant_grund(m):
                hinweis.append(step.kant_grund(m))
            if m.get("_knickrahmen"):
                from . import knickverbindung
                hinweis.append(knickverbindung.text(m) + (
                    "" if m.get("_knick_v") is not None else " (Rechtsklick: bearbeiten)"
                    if knickverbindung.ist_koerper(m) else " (Rechtsklick: lösen)"))
            elif m.get("_knick_fehler"):
                hinweis.append(f"Knickrahmen aus einem Körper nicht verbindbar: {m['_knick_fehler']}")
            if anbauteil is not None:
                hinweis.append(f"Anbauteil von {anbauteil}: nicht übernehmen (nur Gravur auf dem Rohr)")
            if ist_voll:
                hinweis.append(f"{step.voll_text(m)}: wird Zukaufteil (EK aus Gewicht × €/kg, Sägen als Zusatzarbeit)")
            if ist_df:
                hinweis.append(f"{drehfraes.text(m)}: wird Zukaufteil, nicht gelasert (EK beim Lieferanten anfragen)")
                if m.get("pruefstatus") == "prüfen":
                    hinweis.append("PRÜFEN – nur nach den Maßen erkannt, zum Übernehmen anhaken (sonst Art: Rohr/Profil)")
            if m.get("_df_zurueck"):
                hinweis.append("Profil steht in den Stammdaten: als Rohr/Profil statt Dreh-/Frästeil (Art umstellbar)")
            if m.get("_kp_zurueck"):
                hinweis.append("Kantprofil steht in den Stammdaten: als Profil statt Blech gekantet (Art umstellbar)")
            if ist_blech:
                hinweis.append(f"{step.blech_text(m)}: wird Zukaufteil" + self._blech_richtwerte(m))
                if m.get("pruefstatus") == "prüfen":
                    hinweis.append("PRÜFEN – zum Übernehmen anhaken")
            if step.sperrt(m):
                hinweis.append("UNSICHER: " + ", ".join(step.sperrt(m)) + " – zum Übernehmen anhaken"
                               + (f" ({step.dickwandig(m)})" if step.dickwandig(m) else ""))
            elif step.unsicher(m):      # nur berührende Körper unsicher: das Rohr selbst ist sicher gemessen
                hinweis.append("Anbauteile nicht sicher erkannt: das Rohr wird übernommen, die Anbauteile im Angebot "
                               "mit „Anbauteile prüfen“ bestätigen")
            if m.get("_normteil"):
                hinweis.append(f"Normteil ({m['_normteil']}): angehakt Zukaufteil „{step.normteil_name(m)}“ zum Preis "
                               "der Normteil-Liste (Zukaufartikel, Kategorie Normteile)"
                               if self.baugruppe.get(datei) or self.saetze.get(datei) else
                               f"Normteil ({m['_normteil']}) – zum Übernehmen anhaken (Zukaufteil zum Preis der "
                               "Normteil-Liste)")
            if m.get("_zukaufteil"):         # Kategorie, Norm, Größe, Grund (Paket 1, zukaufteile.py)
                hinweis.append(zukaufteile.hinweis(m))
            if m.get("_werkstoff_text"):     # Werkstoff aus den Material-Einträgen der STEP (Paket 2)
                hinweis.append(m["_werkstoff_text"])
            if m.get("_wie_step") and step.wie_step_moeglich(m):
                hinweis.append(step.WIE_STEP_HINWEIS)
            ag = step.art_grund(m)      # Grund der Art (Regelliste bzw. von Hand); beim Dreh-/Frästeil steht er oben
            if ag and not any(ag in h for h in hinweis) and not (ist_df and ag == m.get("art_grund")):
                hinweis.append(ag)
            if m.get("_profil_regel") and m.get("_profil") and m["_profil"] != m["_profil_regel"]:
                hinweis.append(f"Regel des Kunden: {m['_profil']} statt gemessen {m['_profil_regel']} (zurück: "
                               f"Profil {m['_profil_regel']} wählen)")
            elif m.get("_form_gemessen") and m["_form_gemessen"] != m.get("profilform"):
                hinweis.append(f"Art von Hand geändert (gemessen {m['_form_gemessen']})")
            hinweis += [h for h in [m.get("hinweise")] if h]
            it.setText(self.SP_HINWEIS, "; ".join(hinweis))
            if m.get("pruefstatus") == "prüfen":
                it.setBackground(self.SP_HINWEIS, QBrush(stil.farbe(design.GELB_FLAECHE)))
            for c in (1, self.SP_STUECK, self.SP_LAENGE, self.SP_SCHNEIDWEG, self.SP_KONTUREN):
                it.setTextAlignment(c, int(Qt.AlignRight | Qt.AlignVCenter))
            pr = ZellAuswahl()       # S3: Wert als Text, Auswahlfeld erst beim Klick (step_pruef_zellen)
            ws = ZellAuswahl()
            if ist_blech and self.blech_werkstoffe:
                self._blech_werkstoffe_fuellen(ws)
            else:
                oben = [] if (ist_blech or ist_df or ist_voll) else self._stamm_werkstoffe(m.get("_profil") or vorschlag)
                if oben:        # Ausbau 4.1: Werkstoffe, die es für die Abmessung laut Materialstamm gibt, zuerst
                    from .fenster import ueberschrift
                    ws.addItem("")
                    ueberschrift(ws, self.STAMM_TITEL)
                    ws.addItems(oben)
                    ws.setToolTip(f"Laut Materialstamm gibt es {m.get('_profil') or vorschlag} in: {', '.join(oben)} "
                                  "(oben in der Liste). Der Werkstoff wird nie geraten; andere bleiben wählbar.")
                liste_fuellen(ws, k, "werkstoff", None if oben else "")
            if ist_blech:                   # Zukaufartikel: automatisch oder ein vorhandener Blechartikel
                pr.addItem(self.AUTOMATISCH, None)
                gleich, aehnlich = zukauf.blech_dubletten(step.blech(m), m.get("_werkstoff"), zukauf_liste)
                for a, art in [(a, "gleich") for a in gleich] + [(a, "ähnlich") for a in aehnlich]:
                    pr.addItem(f"{a.get('bezeichnung')} ({art}" + (", EK fehlt)" if zukauf.ek_fehlt(a) else ")"),
                               a["id"])
                if gleich:
                    hinweis.append(f"vorhanden: {gleich[0].get('bezeichnung')}")
                elif aehnlich:
                    hinweis.append(f"ähnlich: {aehnlich[0].get('bezeichnung')} (Werkstoff/Kontur prüfen)")
                else:
                    hinweis.append("neuer Zukaufartikel, EK fehlt")
                pr.setCurrentIndex(max(pr.findData(m.get("_blech_artikel")), 0) if m.get("_blech_artikel") else 0)
                pr.setToolTip("Zukaufartikel des Blechs: automatisch = gleicher vorhandener Artikel, sonst neu anlegen "
                              "(ohne Einkaufspreis)")
                ws.setCurrentText(m.get("_werkstoff") or "")     # wie die Rohre der Datei, sonst S235
                ws.setToolTip("Blech-Werkstoff (wie im Blech-Editor): ohne eigene Wahl wie die Rohre der Datei, "
                              "sonst S235 (gelb = automatisch); leer = offen. Mit Werkstoff bekommt ein neuer "
                              "Zukaufartikel den Blech-Richtpreis als EK.")
                if m.get("_ws_grund") and m.get("_werkstoff") == m.get("_ws_auto"):
                    hinweis.append(f"{m['_ws_grund']}: {m['_werkstoff']}")
            elif ist_df:                    # Zukaufartikel: automatisch oder ein gleicher vorhandener Artikel
                pr.addItem(self.AUTOMATISCH, None)
                ws_m = m.get("_werkstoff", werkstoff) or None
                gleich, aehnlich = drehfraes.dubletten(drehfraes.daten(m), ws_m, zukauf_liste)
                for a, art_ in [(a, "gleich") for a in gleich] + [(a, "ähnlich") for a in aehnlich]:
                    pr.addItem(f"{a.get('bezeichnung')} ({art_}" + (", EK fehlt)" if zukauf.ek_fehlt(a) else ")"),
                               a["id"])
                hinweis.append(f"vorhanden: {gleich[0].get('bezeichnung')}" if gleich else
                               f"neuer Zukaufartikel (Kategorie {drehfraes.KATEGORIE[m['profilform']]}), EK fehlt")
                pr.setCurrentIndex(max(pr.findData(m.get("_blech_artikel")), 0) if m.get("_blech_artikel") else 0)
                pr.setToolTip("Zukaufartikel des Dreh-/Frästeils: automatisch = gleiches Teil aus einer früheren Anfrage "
                              "(Geometrie und Werkstoff gleich, mit seinem EK), sonst neu anlegen (EK fehlt)")
                ws.setCurrentText(ws_m or "")
            elif ist_voll:                  # Zukaufartikel: automatisch oder ein vorhandener Vollmaterial-Artikel
                from . import vollmaterial
                pr.addItem(self.AUTOMATISCH, None)
                ws_m = m.get("_werkstoff", werkstoff) or None
                gleich, aehnlich = vollmaterial.dubletten(m["profilform"], _f(m, "abm_a"), _f(m, "laenge"), ws_m,
                                                          zukauf_liste)
                for a, art_ in [(a, "gleich") for a in gleich] + [(a, "ähnlich") for a in aehnlich]:
                    pr.addItem(f"{a.get('bezeichnung')} ({art_}" + (", EK fehlt)" if zukauf.ek_fehlt(a) else ")"),
                               a["id"])
                hinweis.append(f"vorhanden: {gleich[0].get('bezeichnung')}" if gleich else
                               "neuer Zukaufartikel (Kategorie Vollmaterial)")
                pr.setCurrentIndex(max(pr.findData(m.get("_blech_artikel")), 0) if m.get("_blech_artikel") else 0)
                pr.setToolTip("Zukaufartikel des Vollmaterials: automatisch = gleicher vorhandener Artikel (Form, "
                              "Abmessung, Länge, Werkstoff), sonst neu anlegen (EK = Gewicht × €/kg)")
                ws.setCurrentText(ws_m or "")
            else:
                pr.setEditable(True)        # neue Profil-ID eintippen: wird beim Übernehmen angelegt (Rückfrage)
                pr.addItems(sorted(set(profile) | ({vorschlag} if vorschlag else set())))
                pr.setCurrentText(m.get("_profil") or vorschlag or "")
                ws.setCurrentText(m.get("_werkstoff", werkstoff) or "")
            it.setText(self.SP_HINWEIS, "; ".join(hinweis))
            if ist_blech and self.blech_daten:      # anderer Werkstoff: Gewicht und Richtpreis neu
                i_bl = next(i for i, h in enumerate(hinweis) if h.startswith(f"{step.blech_text(m)}: wird Zukaufteil"))
                ws.currentTextChanged.connect(
                    lambda t, it=it, m=m, h=list(hinweis), i=i_bl: it.setText(self.SP_HINWEIS, "; ".join(
                        h[:i] + [f"{step.blech_text(m)}: wird Zukaufteil"
                                 + self._blech_richtwerte(dict(m, _werkstoff=t or None))] + h[i + 1:])))
            if not ist_zk:          # anderes Profil gewählt: WARNUNG, wenn der STEP-Querschnitt davon abweicht
                pr.currentTextChanged.connect(lambda t, it=it, m=m, h="; ".join(hinweis), v=vorschlag:
                                              self._profil_warnung(it, m, t, h, v))
                self._profil_warnung(it, m, pr.currentText(), "; ".join(hinweis), vorschlag)
            sp = ZellZahl()
            sp.setRange(0, 100000)
            sp.setSpecialValueText("leer")
            for c, w in ((self.SP_PROFIL, pr), (self.SP_WERKSTOFF, ws), (self.SP_STUECK, sp)):
                self.baum.setItemWidget(it, c, w)
            alt = step.alternative(m)
            # Art bei jeder Zeile wählbar (Patrick 22.10.2026): die andere Messung (Flachstahl/Blech, Profil/
            # Kantteil, ohne Trennung), bei Rohren und Profilen jede andere Profilform, bei Nachträgen zurücknehmen
            art = ZellAuswahl()
            art.addItem(step.art_text(m, alt) + (f" – {step.VON_HAND}" if m.get("_original") else ""), None)
            zu = step.geschlossen(m)
            # Flachstahl bei Blechen nur, wenn die Größe passt (Patrick 03.11.2026: Bleche immer als Blech)
            flach_nein = ist_blech and (alt or {}).get("profilform") == "Flachstahl" and \
                not step.flachstahl_passt(m, *self.flach_grenzen)
            if alt and not step.rohr_geschlossen(m) and not flach_nein:     # die andere Messung gehört zum offenen Teil
                art.addItem(step.art_text(alt, m), "alt")
            if step.schalen(m):     # Halbschalen: mehrere je Rohrumfang ↔ eine je Rohr mit Ringen
                art.addItem(step.art_text(dict(m, _schalen=not step.schalen_gewaehlt(m))), "schalen")
            if zu:              # offen gezeichnetes Rohr: mit ergänzter Wand bzw. wieder offen (Patrick 25.10.2026)
                stamm = step.rohr_geschlossen(m) and zu.get("profilform") in ("U-Profil", "C-Profil") and \
                    step.finde_profil(zu, k.profile)
                art.addItem(step.art_text(zu, m) + (f" – Stammdaten {stamm}" if stamm else ""), "zu")
            if zu and step.rohr_geschlossen(m) and alt:     # Kantteil bzw. Profil immer als Auswahl (Patrick)
                art.addItem(step.art_text(alt), "offen_alt")
            if m.get("_original"):
                art.addItem("Nachtrag zurücknehmen (nicht übernehmbar)", "zurueck")
            # immer alle drei Arten (Patrick 04.11.2026): Blech, Rohr/Profil, Dreh-/Frästeil – nicht messbare
            # ausgegraut mit Grund
            for gr, a in step.arten(m).items():
                if a["quelle"] == "aktuell" or (a["quelle"] == "alt" and not flach_nein):
                    continue        # die andere Messung steht schon oben (auch beim offen gezeichneten Rohr)
                if a["quelle"] == "alt":
                    a = dict(a, messung=None, grund="Flachstahl nur, wenn die Größe passt (Bleche immer als Blech)")
                if a["messung"] is not None:
                    art.addItem(f"{gr}: {step.art_text(a['messung'])}", "gruppe:" + gr)
                elif self._art_weg(m, gr):        # A-2026-007 P1c: nachmessen bzw. Näherung
                    weg = self._art_weg(m, gr)
                    art.addItem(f"{gr} – {WEG_TEXT[weg]}", "gruppe:" + gr)
                    art.setItemData(art.count() - 1, WEG_HILFE[weg], Qt.ToolTipRole)
                else:
                    art.addItem(f"{gr} – {a['grund']}", None)
                    art.model().item(art.count() - 1).setEnabled(False)
            if not ist_blech and step.art_gruppe(m) == step.ART_PROFIL:    # andere Profilform nur bei Rohr/Profil
                for form in k.profilformen:
                    if form != m.get("profilform"):
                        art.addItem(form, "form:" + form)
            art.setToolTip(f"Jetzt: {step.klasse_text(m)} (Rechtsklick → Art → Klassifizierung …)\n"
                           "Erkannte Art; eine andere wählen, wenn das Teil falsch erkannt wurde. Grenzfälle "
                           "(Flachstahl/Blech, Profil/Kantteil) werden in der anderen Art neu gemessen (Ersatzwerte = "
                           "nicht so messbar: bitte prüfen); eine andere Profilform zeigt bei Profil-ID die Profile "
                           "dieser Form.")
            art.currentIndexChanged.connect(lambda n, i=erster, cb=art: n > 0 and self.art_gewaehlt(i, cb.itemData(n)))
            self.baum.setItemWidget(it, self.SP_ART, art)
            it.setData(0, Qt.UserRole, len(self.zeilen))
            z = _Zeile(it, liste, pr, ws, sp, vorschlag, datei,
                       m["_stueck"] if "_stueck" in m and not m.get("_saetze") else stueck,
                       m.get("_je_satz") or len(liste), ist_zk)
            z.haken_letzt = it.checkState(0)
            sp.setValue(z.werte[self._modus(datei)])
            self._vorschlag_faerben(z, m)
            if ist_blech:       # gelb nur, solange der automatische Werkstoff gilt
                ws.currentTextChanged.connect(lambda t, z=z, m=m: self._blech_ws_faerben(z, m))
            elif not ist_zk:    # Werkstoff eines Rohrs geändert: automatische Blech-Werkstoffe der Datei nachziehen
                ws.currentTextChanged.connect(lambda t, d=datei: self._bleche_nachziehen(d))
            sp.valueChanged.connect(lambda v, z=z: z.werte.__setitem__(self._modus(z.datei), v))
            sp.valueChanged.connect(lambda v, z=z, m=m: self._stueck_eingetragen(z, m))
            if datei in self.baugruppen:       # Farbe des Teils in der Baugruppen-Ansicht
                punkt = QPixmap(12, 12)
                punkt.fill(QColor(TEILFARBEN[len(self.zeilen) % len(TEILFARBEN)]))
                it.setIcon(0, QIcon(punkt))
            # Erkennungs-Ampel (C1): Punkt vor dem Hinweis, Gründe im Tooltip
            z.ampel, z.ampel_gruende = step.ampel(m, profil_fehlt=fehlt)
            it.setIcon(self.SP_HINWEIS, ampel_punkt(z.ampel))
            self.zeilen.append(z)
            self._zusatz_text(z)
            if it.text(self.SP_HINWEIS) and not it.toolTip(self.SP_HINWEIS):
                it.setToolTip(self.SP_HINWEIS, it.text(self.SP_HINWEIS))
            it.setToolTip(self.SP_HINWEIS, f"Erkennung: {step.AMPEL_TEXT[z.ampel]} – " + "; ".join(z.ampel_gruende)
                          + ("\n\n" + it.toolTip(self.SP_HINWEIS) if it.toolTip(self.SP_HINWEIS) else ""))
        self.fehler_gruppen = {}
        magenta = QPixmap(12, 12)
        magenta.fill(QColor(FARBE_FEHLT))
        for i in fehler:
            m = messwerte[i]
            g = self.fehler_gruppen.get(m.get("datei"))
            if g is None:
                g = self.fehler_gruppen[m.get("datei")] = QTreeWidgetItem(self.baugruppen.get(m.get("datei"))
                                                                          or self.baum, ["Nicht übernehmbar"])
                g.setFirstColumnSpanned(True)
                g.setBackground(0, QBrush(stil.farbe("#F8CBAD")))
                g.setExpanded(True)
            # Grund über die ganze Zeile (in der Spalte Hinweis stand er rechts außerhalb des sichtbaren Bereichs)
            it = QTreeWidgetItem(g, [f"{m.get('artikel') or m.get('datei')}: {grund(m)}"])
            it.setFirstColumnSpanned(True)
            it.setToolTip(0, "Nicht übernehmbar: " + grund(m) + ". Anklicken = Teil in der 3D-Ansicht zeigen "
                          "(magenta). Darunter Profilform und Profil-ID wählen und „Nachtragen“: das Teil wird mit "
                          "Länge aus dem Hüllmaß übernommen.")
            it.setData(1, Qt.UserRole, i)
            if m.get("_netz"):
                it.setIcon(0, QIcon(magenta))
            else:
                it.setIcon(0, ampel_punkt("rot"))
            if step.noch_in_messung(m):     # 24.11.2026: nie raten, solange die Messung noch läuft
                it.setToolTip(0, "Das Teil wird noch gemessen (langsames Teil) und rückt von selbst in die Liste. "
                              "Nachtragen von Hand geht erst, wenn die Messung es nicht messen konnte.")
            elif hat_huelle(m):             # von Hand nachtragen: Profilform, Profil-ID, Knopf
                n = QTreeWidgetItem(it, ["Von Hand nachtragen:"])
                n.setData(1, Qt.UserRole, i)
                form = QComboBox()
                form.addItem("(Profilform)", None)
                for f_ in k.profilformen:
                    form.addItem(f_, f_)
                pid = QComboBox()
                pid.setEditable(True)
                pid.setToolTip("Profil der Stammdaten wählen oder neue Profil-ID eintippen (z. B. QR 40x40x3)")
                form.currentIndexChanged.connect(lambda _n, f=form, p=pid: self._profile_der_form(p, f.currentData()))
                knopf = QPushButton("Nachtragen")
                knopf.setToolTip("Teil als Rohr/Profil übernehmen: Länge = größtes Hüllmaß, gerade Enden, Prüfstatus "
                                 "prüfen; Konturen danach im Schneidweg-Rechner ergänzen")
                knopf.clicked.connect(lambda _=False, i=i, f=form, p=pid: self.von_hand(i, f.currentData(),
                                                                                      p.currentText().strip()))
                for c, w in ((self.SP_ART, form), (self.SP_PROFIL, pid), (self.SP_WERKSTOFF, knopf)):
                    self.baum.setItemWidget(n, c, w)
                it.setExpanded(True)
        for g in self.fehler_gruppen.values():
            n = g.childCount()
            g.setText(0, f"Nicht übernehmbar – {n} Teil{'e' if n != 1 else ''} (in der 3D-Ansicht magenta)")
        self.ampel_fehler = len(fehler)
        self.artikel_pruefen()
        self._ampel_zeigen()
        self._zukauf_knopf_zeigen()
        self._spalten_an_auswahl()
        if hasattr(self, "spalten_gezeigt"):
            self._spalten_sichtbar()
            self.spalten_einpassen()

    SPALTE_MAX = 340            # px: breiter wird eine Auswahlspalte nicht (300 -> 340 am 11.11.2026)
    NEBENSPALTEN = ("SP_LAENGE", "SP_SCHNEIDWEG", "SP_KONTUREN")     # M1: stehen im Infofeld, ausgeblendet
    # M1: so schmal darf eine Spalte beim Einpassen werden (Artikelnummer zuletzt: Einrückung, Haken und Farbe brauchen
    # schon 80 px; Hinweis, Art, Profil, Werkstoff, Zusatzarbeiten, Anbauteile)
    SPALTE_MIN = {0: 200, 2: 110, 3: 140, 4: 120, 5: 100, 7: 70, 11: 70, 12: 55, 13: 90}

    def _spalten_sichtbar(self):
        """Nebenspalten aus (außer von Hand eingeblendet), Anbauteile nur mit Anbauteilen in der Liste."""
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        anbau = False
        it = QTreeWidgetItemIterator(self.baum)
        while it.value() is not None and not anbau:
            anbau = bool(it.value().text(self.SP_ANBAU))
            it += 1
        for name in self.NEBENSPALTEN:
            c = getattr(self, name)
            self.baum.setColumnHidden(c, c not in self.spalten_gezeigt)
        self.baum.setColumnHidden(self.SP_ANBAU, not anbau and self.SP_ANBAU not in self.spalten_gezeigt)
        for c in (self.SP_REVISION, self.SP_ERKENNUNG):     # Anfrage-Erkennung: nur mit Inhalt (oder von Hand an)
            self.baum.setColumnHidden(c, not self._spalte_hat_text(c) and c not in self.spalten_gezeigt)

    def _spalte_hat_text(self, c):
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        it = QTreeWidgetItemIterator(self.baum)
        while it.value() is not None:
            if it.value().text(c):
                return True
            it += 1
        return False

    def _erkennung_zeigen(self, z, m):
        """Spalten Revision und Erkennung Stückzahl einer Zeile (aus den Messwerten, pdf_art/formular)."""
        from . import artikelnr
        rev = m.get("_revision") or artikelnr.zerlegen(m.get("datei") or "").revision
        z.it.setText(self.SP_REVISION, rev or "")
        z.it.setToolTip(self.SP_REVISION, f"Revision aus „{m.get('datei')}“, getrennt von der Artikelnummer "
                                          "gespeichert" if rev else "")
        text, farbe, tipp = "", None, []
        if "_stueck_formular" in m and not m.get("_saetze"):
            if m.get("_stueck_widerspruch"):
                text, farbe = "Widerspruch", stil.GELB_FLAECHE
                tipp.append(f"Andere Angabe: {m['_stueck_widerspruch']}")
            elif m.get("_stueck_hinweis") and "Revision" in m["_stueck_hinweis"]:
                text, farbe = "Rev. prüfen", stil.GELB_FLAECHE
            elif m["_stueck_formular"]:
                text, farbe = "sicher", stil.GRUEN_FLAECHE
            else:
                text, farbe = "unsicher", stil.GELB_FLAECHE
            quelle = m.get("_stueck_fundstelle") or m.get("_stueck_quelle") or ""
            if quelle:          # Quelle im Tooltip: die Spalte bleibt schmal (kein Querscrollen, M1)
                tipp.insert(0, f"Fundstelle: {quelle}")
        elif m.get("_stueck_fehlt") and not m.get("_saetze"):
            text, farbe = "nicht erkannt", stil.ROT_FLAECHE
            tipp.append("In Mail/PDF keine Menge zu diesem Teil – bitte eintragen")
        if m.get("_stueck_hinweis"):
            tipp.append(m["_stueck_hinweis"])
        from . import anfrage_befund        # A-2026-006 P1: Herkunft aller Werte (Rechtsklick: Einzelheiten)
        befund = anfrage_befund.aus_messwerte(m)
        if (herkunft := anfrage_befund.zeilen(befund)):
            tipp += ["", "Herkunft der Werte (Rechtsklick: Einzelheiten):"] + herkunft
            if text == "sicher" and befund.stufe("menge") == anfrage_befund.WIDERSPRUCH:
                text, farbe = "Widerspruch", stil.GELB_FLAECHE      # z. B. Zeichnung nennt eine andere Zahl
        z.it.setText(self.SP_ERKENNUNG, text)
        z.it.setToolTip(self.SP_ERKENNUNG, "\n".join(tipp))
        z.it.setBackground(self.SP_ERKENNUNG, QBrush(stil.farbe(farbe)) if farbe else QBrush())

    WAHL_SPALTEN = ("SP_LAENGE", "SP_SCHNEIDWEG", "SP_KONTUREN", "SP_ANBAU", "SP_REVISION", "SP_ERKENNUNG")
    SPALTEN_MERKEN = "step_pruefdialog"     # Schlüssel der gemerkten Spaltenwahl (spaltenbreite, je Arbeitsplatz)

    def _spalten_menue_fuellen(self, menue):
        menue.clear()
        for c in [getattr(self, n) for n in self.WAHL_SPALTEN]:
            a = menue.addAction(self.SPALTEN[c])
            a.setCheckable(True)
            a.setChecked(not self.baum.isColumnHidden(c))
            a.toggled.connect(lambda an, c=c: self.spalte_zeigen(c, an))
        return menue

    def _spalten_menue(self, pos):
        self._spalten_menue_fuellen(QMenu(self)).exec(self.baum.header().mapToGlobal(pos))

    def spalte_zeigen(self, c, an=True):
        (self.spalten_gezeigt.add if an else self.spalten_gezeigt.discard)(c)
        self.baum.setColumnHidden(c, not an)
        self.spalten_einpassen()
        from . import spaltenbreite         # S3: Wahl je Arbeitsplatz merken (Spaltentitel)
        spaltenbreite.wahl_merken(self.SPALTEN_MERKEN, {"an": sorted(self.SPALTEN[c] for c in self.spalten_gezeigt)})

    def _spalten_gemerkt(self):
        from . import spaltenbreite
        an = set(spaltenbreite.gemerkte_wahl(self.SPALTEN_MERKEN).get("an") or ())
        return {c for c in (getattr(self, n) for n in self.WAHL_SPALTEN) if self.SPALTEN[c] in an}

    def spalten_einpassen(self):
        """Sichtbare Spalten in die Breite der Liste bringen (M1): zu breit = die schmälerbaren Spalten anteilig bis
        SPALTE_MIN kürzen; ist Platz frei, bekommt die Artikelnummer ihn (bis 260 px)."""
        if not hasattr(self, "_breit_wunsch"):
            self._breit_wunsch = {c: self.baum.columnWidth(c) for c in self.SPALTE_MIN}
        platz = self.baum.viewport().width() - 2
        if platz < 200:
            return
        sicht = [c for c in range(len(self.SPALTEN)) if not self.baum.isColumnHidden(c)]
        fest = sum(self.baum.columnWidth(c) for c in sicht if c not in self.SPALTE_MIN)
        schmal = [c for c in sicht if c in self.SPALTE_MIN]
        wunsch = {c: max(self._breit_wunsch.get(c, 0), self.SPALTE_MIN[c]) for c in schmal}
        ueber = fest + sum(wunsch.values()) - platz
        if ueber > 0:
            spiel = {c: wunsch[c] - self.SPALTE_MIN[c] for c in schmal}
            summe = sum(spiel.values()) or 1
            for c in schmal:
                wunsch[c] -= min(spiel[c], round(ueber * spiel[c] / summe + 0.5))
        elif 0 in wunsch:
            wunsch[0] = min(260, wunsch[0] - ueber)
        for c, b in wunsch.items():
            self.baum.setColumnWidth(c, int(b))

    def _spalten_an_auswahl(self):
        """Spalten Art und Profil so breit wie die längste Auswahl (Verbesserungsplan 06.11.2026, E1: „Kantteil (Blech
        geka“, „Rechteckrohr – Ringe an d“), höchstens SPALTE_MAX."""
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        breit = {}
        it = QTreeWidgetItemIterator(self.baum)
        while it.value() is not None:
            for c in (self.SP_ART, self.SP_PROFIL):
                w = self.baum.itemWidget(it.value(), c)
                if isinstance(w, (QComboBox, ZellAuswahl)):
                    breit[c] = max(breit.get(c, 0), self.baum.fontMetrics().horizontalAdvance(w.currentText()) + 34)
            it += 1
        it = QTreeWidgetItemIterator(self.baum)
        while it.value() is not None:      # Spalte zu schmal (kein Querscrollen, M1): ganzer Text im Tooltip
            for c in (self.SP_ART, self.SP_PROFIL):
                w = self.baum.itemWidget(it.value(), c)
                if isinstance(w, (QComboBox, ZellAuswahl)) and not getattr(w, "gekuerzt_mit_tooltip", False):
                    self._tipp_mit_text(w)
                    w.currentTextChanged.connect(lambda _t, w=w: self._tipp_mit_text(w))
            it += 1
        for c, b in breit.items():
            if b > self.baum.columnWidth(c):
                self.baum.setColumnWidth(c, min(b, self.SPALTE_MAX))
            if c in getattr(self, "_breit_wunsch", {}):
                self._breit_wunsch[c] = max(self._breit_wunsch[c], min(b, self.SPALTE_MAX))

    @staticmethod
    def _tipp_mit_text(w):
        """Tooltip einer Auswahl mit ihrem ganzen Text (falls die Spalte ihn abschneidet)."""
        alt = getattr(w, "_tipp_grund", None)
        if alt is None:
            alt = w._tipp_grund = w.toolTip()
        w.setToolTip(w.currentText() + (f"\n{alt}" if alt else ""))
        w.gekuerzt_mit_tooltip = True

    def ampel_zahlen(self):
        """(sicher, prüfen, nicht übernehmbar) über alle Dateien: Zeilen gleicher Teile bzw. Teile ohne Übernahme."""
        st = [getattr(z, "ampel", "gruen") for z in self.zeilen]
        return st.count("gruen"), st.count("gelb"), getattr(self, "ampel_fehler", 0)

    def _ampel_zeigen(self):
        """Zusammenfassung „N sicher · M prüfen · K nicht übernehmbar“ und Filter „Nur zu prüfende“ (C1)."""
        if not hasattr(self, "ampel_info"):
            return
        gruen, gelb, rot = self.ampel_zahlen()
        teile = [f"<span style='color:{design.GRUEN}'>● {gruen} sicher erkannt</span>"]
        if gelb:
            teile.append(f"<b style='color:{design.GELB_TEXT}'>● {gelb} prüfen</b>")
        if rot:
            teile.append(f"<b style='color:{design.ROT}'>● {rot} nicht übernehmbar</b>")
        text = "Erkennung: " + " · ".join(teile)
        from . import zukaufteile
        auf = zukaufteile.aufteilung(self.messwerte)    # N7: Bereiche der Kalkulation (Stück)
        if len(auf) > 1:
            text += "<br>Kalkulation: " + " · ".join(
                (f"<span style='color:{design.GELB_TEXT}'>{n} {k}</span>" if k == zukaufteile.AUFTEILUNG[4] else f"{n} {k}")
                for k, n in auf.items())
        from . import anfrage_befund        # A-2026-006 P5: Zusammenfassung der Anfragewerte
        zf = anfrage_befund.zusammenfassung_text(anfrage_befund.zusammenfassung(self.messwerte))
        if zf:
            text += "<br>" + zf
        if getattr(self, "_widerspruch_hinweis", ""):
            text += f"<br><b style='color:{design.ROT}'>{self._widerspruch_hinweis}</b>"
        self.ampel_info.setText(text)
        zusatz = text.split("<br>", 1)[1] if "<br>" in text else ""     # S2: Erkennung steht in den Statuschips
        self.ampel_zusatz.setText(zusatz)
        self.ampel_zusatz.setVisible(bool(zusatz))
        from . import step_pruef_kopf
        step_pruef_kopf.chips_setzen(self.status_chips, gruen, gelb, rot)
        self.status_chips.setToolTip(self.ampel_info.text())
        if hasattr(self, "befund_filter"):
            self.befund_filter.setVisible(bool(zf))
        if hasattr(self, "schrittleiste"):      # Importengine: gleiche Zahlen oben in der Schrittleiste
            from . import importanalyse_dialog
            importanalyse_dialog.auffrischen(self.schrittleiste, (gruen, gelb, rot))
        if hasattr(self, "naechst_knopf"):
            self.naechst_knopf.setVisible(bool(gelb))
            z = self._zeile(self.baum.currentItem())
            self.passt_knopf.setVisible(bool(gelb))
            self.passt_knopf.setEnabled(bool(z and getattr(z, "ampel", "") == "gelb"))
            n = len(self.gleiche_gelbe(z)) if z is not None and getattr(z, "ampel", "") == "gelb" else 0
            self.passt_knopf.setText(f"Passt ({n} gleiche)" if n else "Passt")     # L2
        zahl = {"alle": 1, "pruefen": gelb + rot, "rot": rot, "gruen": gruen}
        if not zahl.get(self.ampel_filter):      # nichts mehr zu prüfen: Filter aus, alle zeigen
            self.ampel_filter_setzen("alle")
        else:
            self.filter_anwenden()

    def _zeilen_der_reihe(self):
        """Zeilen in der Reihenfolge der Liste (über alle Dateien)."""
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        out, it = [], QTreeWidgetItemIterator(self.baum)
        while it.value() is not None:
            z = self._zeile(it.value())
            if z is not None:
                out.append(z)
            it += 1
        return out

    def naechstes_pruefen(self):
        """Zum nächsten gelben Teil nach dem gezeigten springen (am Ende wieder von vorn, auch in andere Dateien); die
        3D-Ansicht zeigt es. Ergebnis: die Zeile oder None (nichts mehr zu prüfen)."""
        reihe = self._zeilen_der_reihe()
        jetzt = self._zeile(self.baum.currentItem())
        start = next((n + 1 for n, z in enumerate(reihe) if z is jetzt), 0)
        for z in reihe[start:] + reihe[:start]:
            if getattr(z, "ampel", "") == "gelb" and z is not jetzt:
                break
        else:
            z = jetzt if jetzt is not None and getattr(jetzt, "ampel", "") == "gelb" else None
        if z is None:
            self._ampel_zeigen()
            return None
        if z.datei != self.datei and z.datei in self.dateien:
            self.datei_waehlen(self.dateien.index(z.datei), springen=False)
        p = z.it.parent()
        while p is not None:
            p.setExpanded(True)
            p = p.parent()
        z.it.setHidden(False)
        self.baum.setCurrentItem(z.it)
        self.baum.scrollToItem(z.it)
        self.baum.setFocus()
        self._ampel_zeigen()
        return z

    def gleiche_gelbe(self, z):
        """Andere gelbe Zeilen mit Teilen gleicher Form wie z (gleiche Art und step.art_schluessel: Hüllmaße, Volumen,
        Flächen und Kanten), in allen Dateien (L2)."""
        from . import step
        m = self.messwerte[z.liste[0]]
        schl = step.lern_kennung(m)
        if not schl:
            return []
        return [x for x in self.zeilen if x is not z and getattr(x, "ampel", "") == "gelb"
                and step.lern_kennung(self.messwerte[x.liste[0]]) == schl
                and step.art_gruppe(self.messwerte[x.liste[0]]) == step.art_gruppe(m)
                and self.messwerte[x.liste[0]].get("profilform") == m.get("profilform")]

    def passt(self, z=None):
        """Gezeigtes gelbes Teil bestätigen (M3): anhaken, grün („von Hand geprüft“), weiter zum nächsten gelben. Teile
        gleicher Form in anderen Zeilen und Dateien werden mit bestätigt (L2)."""
        z = z or self._zeile(self.baum.currentItem())
        if z is None or getattr(z, "ampel", "") != "gelb":
            return None
        for x in self.gleiche_gelbe(z):
            self._passt_zeile(x)
        if self._passt_zeile(z):
            self._ampel_zeigen()
            return z
        self._ampel_zeigen()
        return self.naechstes_pruefen() or z

    def _passt_zeile(self, z):
        """Eine Zeile als geprüft markieren; True, wenn sie gelb bleibt (Profil fehlt, Knickrahmen)."""
        from . import step
        for i in z.liste:
            self.messwerte[i]["_geprueft"] = True
        fehlt = "Profil fehlt in den Stammdaten" in getattr(z, "ampel_gruende", [])
        z.ampel, z.ampel_gruende = step.ampel(self.messwerte[z.liste[0]], profil_fehlt=fehlt)
        if z.ampel == "gelb":           # Profil fehlt / Knickrahmen: „Passt“ reicht nicht, erst anlegen bzw. verbinden
            return True
        z.it.setIcon(self.SP_HINWEIS, ampel_punkt(z.ampel))
        z.it.setToolTip(self.SP_HINWEIS, f"Erkennung: {step.AMPEL_TEXT[z.ampel]} – " + "; ".join(z.ampel_gruende))
        z.haken_hand = True
        z.it.setCheckState(0, Qt.Checked)
        return False

    def _leertaste(self):
        """Leertaste in der Liste: gelbes Teil = „Passt“, sonst Häkchen umschalten wie gewohnt."""
        it = self.baum.currentItem()
        z = self._zeile(it)
        if z is not None and getattr(z, "ampel", "") == "gelb":
            self.passt(z)
        elif it is not None and it.flags() & Qt.ItemIsUserCheckable:
            it.setCheckState(0, Qt.Unchecked if it.checkState(0) == Qt.Checked else Qt.Checked)

    def befund_klassen(self, z):
        """Filterklassen der Zeile aus den Anfragewerten (A-2026-006 P5)."""
        from . import anfrage_befund
        m = self.messwerte[z.liste[0]]
        return anfrage_befund.klassen(anfrage_befund.aus_messwerte(m), m.get("_geprueft"))

    def nur_pruefen_setzen(self, an):
        """Nur gelbe und rote Teile zeigen (= Statuschip „Zu prüfen“), aus = alle."""
        self.ampel_filter_setzen("pruefen" if an else "alle")

    def ampel_filter_setzen(self, key):
        """Statuschip gewählt (S2): alle, pruefen (gelb+rot), rot oder gruen; Häkchen nur_pruefen zieht mit."""
        self.ampel_filter = key if key in ("alle", "pruefen", "rot", "gruen") else "alle"
        self.status_chips.waehlen(self.ampel_filter)
        self.nur_pruefen.blockSignals(True)
        self.nur_pruefen.setChecked(self.ampel_filter == "pruefen")
        self.nur_pruefen.blockSignals(False)
        self.filter_anwenden()

    def filter_anwenden(self):
        """Zeilen nach Statuschip und Filter der Anfragewerte (Alle/Prüfen/Widerspruch/Fehlt/Bestätigt, A-2026-006
        P5) ein- und ausblenden; leere Gruppen ebenfalls."""
        from . import anfrage_befund, step_pruef_kopf
        filt = self.befund_filter.currentText() if hasattr(self, "befund_filter") else "Alle"
        an = self.ampel_filter != "alle"
        for z in self.zeilen:
            z.it.setHidden(not step_pruef_kopf.sichtbar(getattr(z, "ampel", "gruen"), self.ampel_filter)
                           or not anfrage_befund.passt_filter(filt, self.befund_klassen(z)))
        for g in getattr(self, "fehler_gruppen", {}).values():    # nicht übernehmbare Teile (rot) stehen extra
            g.setHidden(self.ampel_filter == "gruen")

        def leer(it):
            return it.childCount() > 0 and all(it.child(i).isHidden() for i in range(it.childCount()))
        for g in list(self.gruppen.values()) + list(self.baugruppen.values()):
            g.setHidden(False)
        for g in self.gruppen.values():
            g.setHidden(bool(an) and leer(g))
        for b in self.baugruppen.values():
            b.setHidden(bool(an) and leer(b))


    def _knick_anzeigen(self):
        """Vorschlag für Knickrahmen aus Einzelrohren in der gezeigten Datei."""
        from . import knickverbindung
        v = [g for g in knickverbindung.vorschlaege(self.messwerte) if self.messwerte[g[0]].get("datei") == self.datei]
        self.knick_vorschlag = v[0] if v else None
        if v:
            namen = ", ".join(str(self.messwerte[i].get("artikel")) for i in v[0])
            self.knick_info.setText(f"Knickrahmen möglich: {len(v[0])} Rohre stoßen mit passenden Gehrungen aneinander "
                                    f"({namen})" + (f", {len(v) - 1} weitere" if len(v) > 1 else ""))
        self.knick_zeile.setVisible(bool(v))

    def _aufteilen_offen(self):
        from . import step
        return [i for i, m in enumerate(self.messwerte) if m.get("datei") == self.datei and step.mehrteilig_koerper(m)]

    def _aufteilen_anzeigen(self, text=None):
        """Zeile „Aufteilen“ über der Liste: Körper der gezeigten Datei, die aus mehreren Teilen bestehen (N3)."""
        offen = self._aufteilen_offen() if self.aufteilen_messen else []
        if text is None and offen:
            namen = ", ".join(str(self.messwerte[i].get("artikel")) for i in offen[:3])
            text = (f"{len(offen)} Körper aus mehreren verschmolzenen Teilen ({namen}{' …' if len(offen) > 3 else ''}): "
                    "„Aufteilen“ trennt Muttern, Schrauben, Bolzen, Kugeln und Bleche an Rohren ab und misst die Teile "
                    "einzeln")
        self.aufteil_info.setText(text or "")
        self.aufteil_knopf.setVisible(bool(offen))
        self.aufteil_zeile.setVisible(bool(text))

    def aufteilen(self, indizes=None):
        """Körper (Indizes in messwerte; None = alle der gezeigten Datei) trennen und durch ihre Teile ersetzen: das
        erste Teil an die Stelle des Körpers, die übrigen ans Ende. Ergebnis: Anzahl getrennter Körper."""
        from . import step
        if not self.aufteilen_messen:
            return 0
        indizes = self._aufteilen_offen() if indizes is None else list(indizes)
        self.werte_schreiben()
        n, nicht, namen = 0, [], []
        for i in indizes:
            m = self.messwerte[i]
            teile = self.aufteilen_messen(m)
            if not teile:
                nicht.append(str(m.get("artikel")))
                continue
            self.messwerte[i] = teile[0]
            self.messwerte.extend(teile[1:])
            self._art_start_ergaenzen()
            namen.append(" + ".join(str(t.get("bauteil", "")).rsplit(" – ", 1)[-1] for t in teile))
            n += 1
        self.mehrteilig = step.mehrteilig(self.messwerte, self.zukauf_liste is not None)
        for d in self.mehrteilig:
            self.saetze.setdefault(d, 0)
            self.anzahl.setdefault(d, 1)
        self.setWindowTitle(f"STEP-Import prüfen ({len(self.messwerte)} Teile)")
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        text = (f"{n} Körper aufgeteilt ({'; '.join(namen)})" if n else "") + \
            (("; " if n else "") + "nicht aufteilbar (kein Sechskant, Bolzen oder Kugel erkannt): " + ", ".join(nicht)
             if nicht else "")
        self._aufteilen_anzeigen(text)
        return n

    def profile_fehlend(self):
        """Profil-IDs der gezeigten Datei, die in den Stammdaten fehlen (Gruppen „Profil fehlt“), sortiert."""
        sonder = (self.BLECHGRUPPE, self.VOLLGRUPPE, self.DREHGRUPPE)
        return sorted({v for (d, v) in self.gruppen if d == self.datei and v and v not in sonder
                       and v not in self.k.profile})

    def _profile_anzeigen(self, text=None):
        """Zeile „Profil anlegen“ über der Liste (M2)."""
        offen = self.profile_fehlend() if self.profil_anlegen_fn else []
        if text is None and offen:
            text = (f"Profil{'e' if len(offen) > 1 else ''} fehlt in den Stammdaten: {', '.join(offen[:4])}"
                    f"{' …' if len(offen) > 4 else ''} – hier gleich anlegen")
        self.profil_info.setText(text or "")
        self.profil_knopf.setVisible(bool(offen))
        self.profil_knopf.setText("Profil anlegen" if len(offen) <= 1 else f"{len(offen)} Profile anlegen")
        self.profil_zeile.setVisible(bool(text))

    def profil_anlegen(self, pids=None):
        """Fehlende Profile (Vorgabe: alle der gezeigten Datei) nacheinander anlegen; die Teile werden danach mit dem
        neuen Profil gezeigt. Ergebnis: Liste der angelegten Profil-IDs."""
        if not self.profil_anlegen_fn:
            return []
        self.werte_schreiben()
        neu = []
        for pid in (self.profile_fehlend() if pids is None else list(pids)):
            ergebnis = self.profil_anlegen_fn(pid)
            if ergebnis:
                neu.append(ergebnis)
                if ergebnis != pid:         # andere ID gewählt: Teile mit dem Vorschlag pid auf die neue umstellen
                    for m in self.messwerte:
                        if m.get("profil_id_vorschlag") == pid:
                            m["profil_id_vorschlag"] = ergebnis
        if neu:
            self._baum_fuellen()
            self.datei_waehlen(self.datei_nr)
            self._profile_anzeigen(f"Angelegt: {', '.join(neu)} (Materialpreis unter Einstellungen → Werkstoffe/"
                                   "Materialpreise nachtragen)" + ("; " + self.profil_info.text()
                                                                   if self.profile_fehlend() else ""))
            if self.profile_fehlend():
                self.profil_knopf.show()
        return neu

    def _kontext_teil(self, menue, z):
        """K2 (Patrick 08.11.2026): Aktionen zum Teil im Rechtsklick – „Passt“ (gelb), „Nur dieses Teil aufteilen“
        (mehrere Teile in einem Körper) und Art (Blech / Rohr/Profil / Dreh-/Frästeil; gilt für die markierten
        Zeilen, wenn das Teil markiert ist)."""
        from . import step
        if getattr(z, "ampel", "") == "gelb":
            n = len(self.gleiche_gelbe(z))
            menue.addAction("Passt" + (f" ({n} gleiche)" if n else "") + "\tLeertaste", lambda: self.passt(z))
        m = self.messwerte[z.liste[0]]
        if self.aufteilen_messen and step.mehrteilig_koerper(m):
            menue.addAction("Nur dieses Teil aufteilen", lambda: self.aufteilen([z.liste[0]]))
        if step.wie_step_moeglich(m):      # Paket 2 (12.11.2026): Rohr neu aufbauen oder wie in der STEP
            a = menue.addAction("Wie in der STEP übernehmen (ohne Editor-Modell)")
            a.setCheckable(True)
            a.setChecked(bool(m.get("_wie_step")))
            a.setToolTip("Aus = das Programm baut das Rohr aus Profil, Enden und Konturen neu auf (Editor und "
                         "Skizze). An = Länge, Schneidweg und Konturen kommen wie gemessen aus der STEP, die "
                         "3D-Ansicht zeigt den Körper der STEP; im Editor stehen dann keine Konturen.")
            a.triggered.connect(lambda an=False: self.wie_step_setzen(z, an))
            menue.setToolTipsVisible(True)
        arten = step.arten(m)
        if not m.get("fehler") and arten:
            um = menue.addMenu("Art")
            um.setToolTipsVisible(True)
            for gr in step.ART_GRUPPEN:
                a = um.addAction(gr)
                a.setCheckable(True)
                a.setChecked(step.art_gruppe(m) == gr)
                messbar = (arten.get(gr) or {}).get("messung") is not None
                weg = self._art_weg(m, gr)
                a.setEnabled((messbar or bool(weg)) and step.art_gruppe(m) != gr)
                if weg:
                    a.setText(f"{gr} ({WEG_TEXT[weg]})")
                    a.setToolTip(WEG_HILFE[weg])
                elif not messbar:
                    a.setToolTip((arten.get(gr) or {}).get("grund") or "so nicht messbar")
                else:       # A-2026-007 P1d: Klasse – Unterart
                    a.setToolTip(f"{gr} – {step.unterart(arten[gr]['messung'])}")
                a.triggered.connect(lambda _=False, g=gr: self.art_kontext(z, g))
            um.addSeparator()       # A-2026-007 P1b: Rücknahme (Eingaben je Art bleiben erhalten)
            a = um.addAction("Letzte Änderung zurücknehmen")
            a.setEnabled(bool(m.get("_art_verlauf")))
            a.triggered.connect(lambda _=False: self.art_rueckgaengig(z, step.art_zuruecknehmen))
            a = um.addAction("Automatische Erkennung wiederherstellen")
            a.setEnabled(bool(m.get("_art_gemessen")) and m.get("_art_gemessen") != step.art_gruppe(m))
            a.setToolTip(f"wieder {m.get('_art_gemessen')} wie gemessen" if m.get("_art_gemessen") else "")
            a.triggered.connect(lambda _=False: self.art_rueckgaengig(z, step.art_automatisch))
            um.addSeparator()
            um.addAction("Klassifizierung …", lambda: self.klassifizierung_oeffnen(z))

    def wie_step_setzen(self, z, an):
        """Zeile z (bzw. alle markierten, wenn z dazugehört) wie in der STEP übernehmen (an) oder neu aufbauen."""
        from . import step
        markiert = self._markiert()
        n = 0
        for x in (markiert if z in markiert else [z]):
            for i in x.liste:
                if step.wie_step_moeglich(self.messwerte[i]):
                    self.messwerte[i]["_wie_step"] = bool(an)
                    n += 1
            alt = [t for t in x.it.text(self.SP_HINWEIS).split("; ") if t and t != step.WIE_STEP_HINWEIS]
            x.it.setText(self.SP_HINWEIS, "; ".join(alt + ([step.WIE_STEP_HINWEIS] if an else [])))
        return n

    def art_rueckgaengig(self, z, wie, nur_zeile=False):
        """Artwechsel der Zeile z (bzw. aller markierten, wenn z dazugehört und nicht nur_zeile) zurücknehmen: wie =
        step.art_zuruecknehmen (letzte Änderung) oder step.art_automatisch (wie gemessen). Ergebnis: Zahl der Zeilen."""
        markiert = [] if nur_zeile else self._markiert()
        ziel = markiert if z in markiert else [z]
        indizes = {i for x in ziel for i in x.liste}
        self.werte_schreiben()
        n = sum(1 for x in ziel if [wie(self.messwerte[i]) for i in x.liste][0])
        if n:
            self.art_merken = getattr(self, "art_merken", {})
            from . import step
            for i in indizes:       # zurück zur gemessenen Art: nichts mehr zu merken
                schl = step.lern_kennung(self.messwerte[i])       # Fingerabdruck v2 (A-2026-007 P4)
                if schl and not self.messwerte[i].get("_art_gemessen"):
                    self.art_merken.pop(schl, None)
                elif schl:
                    self.art_merken[schl] = step.art_gruppe(self.messwerte[i])
            self._baum_fuellen()
            self.datei_waehlen(self.datei_nr)
        return n

    def zeile_mit(self, i):
        """Zeile der Liste, zu der Körper i gehört (nach einem Neuaufbau), oder None."""
        return next((x for x in self.zeilen if i in x.liste), None)

    def klassifizierung_oeffnen(self, z, dialog=None):
        """Fenster „Klassifizierung …“ zur Zeile z (A-2026-007 P1d); dialog(d) bedient es statt exec (Tests,
        Bildschirmfotos). Änderungen gelten für diese Zeile (alle gleichen Körper) über dieselben Wege wie Spalte Art
        und Rechtsklick. Ergebnis: der Dialog."""
        from . import step
        from .klassifizierung_dialog import KlassifizierungDialog
        i = z.liste[0]

        def setzen(gr):
            x = self.zeile_mit(i)
            return bool(x and self._art_umstellen([x], gr)[0])

        def rueck(wie):
            x = self.zeile_mit(i)
            return bool(x and self.art_rueckgaengig(x, wie, nur_zeile=True))

        m = self.messwerte[i]
        d = KlassifizierungDialog(self, m, str(m.get("artikel") or m.get("bauteil") or ""), setzen=setzen,
                                  zuruecknehmen=lambda: rueck(step.art_zuruecknehmen),
                                  automatisch=lambda: rueck(step.art_automatisch))
        if dialog:
            dialog(d)
        else:
            d.exec()
        return d

    def _art_weg(self, m, gruppe):
        """step.art_weg, nachmessen nur mit self.nachmessen."""
        from . import step
        weg = step.art_weg(m, gruppe)
        return None if weg == step.WEG_NACHMESSEN and self.nachmessen is None else weg

    def art_kontext(self, z, art):
        """K2: Art der Zeile z (bzw. aller markierten, wenn z dazugehört) umstellen. Ergebnis: Zahl der Zeilen."""
        markiert = self._markiert()
        return self._art_umstellen(markiert if z in markiert else [z], art)[0]

    def _markierte_koerper(self):
        return [i for z in self._markiert() for i in z.liste]

    def herkunft_zeigen(self, z, zeigen=None):
        """A-2026-006 P1: woher Stückzahl, Werkstoff und Revision einer Zeile kommen – geltender Wert je Feld, darunter
        aufklappbar alle Funde mit Quelle, Fundstelle und Stufe. zeigen: Ersatz für das Fenster (Tests)."""
        from . import anfrage_befund
        self.werte_schreiben()
        b = anfrage_befund.aus_messwerte(self.messwerte[z.liste[0]])
        args = (self, "Herkunft der Werte", "\n".join(anfrage_befund.zeilen(b)), anfrage_befund.details(b))
        if zeigen:
            return zeigen(*args)
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox(QMessageBox.Information, *args[1:3], parent=self)
        box.setDetailedText(args[3])
        box.setStyleSheet("QLabel#qt_msgbox_label { min-width: 560px; } QTextEdit { min-width: 640px; min-height: 220px; }")
        box.exec()

    def _kontextmenue(self, pos):
        from PySide6.QtWidgets import QMenu
        it = self.baum.itemAt(pos)
        z = self._zeile(it)
        menue = QMenu(self)
        if z:
            menue.addAction("Artikelnummer ändern …" + "\tF2", lambda: self.artikel_bearbeiten(it))
            from . import anfrage_befund
            if anfrage_befund.aus_messwerte(self.messwerte[z.liste[0]]).werte:
                menue.addAction("Herkunft der Werte …", lambda: self.herkunft_zeigen(z))
            self._kontext_teil(menue, z)
            menue.addSeparator()
        if any(self.messwerte[i].get("_zusatz") for x in self._markiert() or ([z] if z else []) for i in x.liste):
            menue.addAction("Zusatzarbeiten entfernen", lambda: self.zusatz_setzen(
                None, self._markiert() or [z]))
            menue.addSeparator()
        gruppe = it.parent().data(0, Qt.UserRole) if z and it.parent() is not None else None
        if self.profil_anlegen_fn and gruppe in self.profile_fehlend():      # M2
            menue.addAction(f"Profil „{gruppe}“ anlegen …", lambda: self.profil_anlegen([gruppe]))
            menue.addSeparator()
        koerper = self._markierte_koerper()
        a = menue.addAction("Knickverbindung erstellen …")
        a.setEnabled(len(koerper) >= 2)
        a.triggered.connect(lambda: self.knick_erstellen(koerper))
        from . import knickverbindung
        if z and self.messwerte[z.liste[0]].get("_knick_schenkel") is not None:
            b = menue.addAction("Knickrahmen bearbeiten …")
            b.triggered.connect(lambda: self.knick_bearbeiten(z.liste[0]))
        elif z and self.messwerte[z.liste[0]].get("_knickrahmen") and not knickverbindung.ist_koerper(
                self.messwerte[z.liste[0]]):
            b = menue.addAction("Knickverbindung lösen")
            b.triggered.connect(lambda: self.knick_loesen(z.liste[0]))
        menue.exec(self.baum.viewport().mapToGlobal(pos))

    def knick_erstellen(self, indizes=None, dialog=None):
        """Knickverbindung aus den Rohren indizes (Vorgabe: der Vorschlag der Datei) im Dialog erstellen; dialog(d)
        bedient ihn statt exec (Tests, Bildschirmfotos). Ergebnis: Index des Leitteils oder None."""
        from . import knickverbindung
        from .knickrahmen_dialog import KnickverbindungDialog
        indizes = indizes or getattr(self, "knick_vorschlag", None)
        if not indizes:
            return None
        self.werte_schreiben()
        try:
            d = KnickverbindungDialog(self, self.messwerte, indizes, self.knick_vorgaben)
        except ValueError as f:
            einblendung.melden(self, str(f))
            return None
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
            return None
        try:
            leit = knickverbindung.erstellen(self.messwerte, d.kette, **d.werte())
        except ValueError as f:
            einblendung.melden(self, str(f))
            return None
        self._neu_aufbauen(leit)
        return leit

    def knick_bearbeiten(self, i, dialog=None):
        """Knickrahmen aus einem Körper (Teil i): Anfang, Laufrichtung, Freistich, Zugabe, K-Faktor und Innenwand im
        Dialog ändern; dialog(d) wie bei knick_erstellen. Ergebnis: True, wenn geändert."""
        from . import knickverbindung
        from .knickrahmen_dialog import KnickverbindungDialog
        m = self.messwerte[i]
        teile = knickverbindung.stuecke(m)
        self.werte_schreiben()
        block = m.get("_knickrahmen") or {}
        vorgaben = dict(self.knick_vorgaben, z=block.get("z"), freistich=block.get("freistich"), k=block.get("k"),
                        schraeg=block.get("schraeg"), start=(m.get("_knick_teile") or [{}])[0].get("i"))
        try:
            d = KnickverbindungDialog(self, teile, list(range(len(teile))), vorgaben, koerper=True)
        except ValueError as f:
            einblendung.melden(self, str(f))
            return False
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
            return False
        try:
            knickverbindung.erstellen(teile, d.kette, **d.werte(), ziel=m)
        except ValueError as f:
            einblendung.melden(self, str(f))
            return False
        self._neu_aufbauen(i)
        return True

    def knick_loesen(self, i):
        from . import knickverbindung
        self.werte_schreiben()
        knickverbindung.loesen(self.messwerte, i)
        self._neu_aufbauen(i)

    def _stueck_eingetragen(self, z, m):
        """Stückzahl von Hand eingetragen: „nicht erkannt“ (rot) ist erledigt."""
        if m.pop("_stueck_fehlt", None):
            m["_stueck_hand"] = True
            self._vorschlag_faerben(z, m)

    def _vorschlag_faerben(self, z, m):
        """Stückzahl aus Formular/Mail bzw. Zeichnung (W6b, 28.10.2026): Tooltip, unsicher gelb; Werkstoff aus dem
        Schriftfeld einer Zeichnung gelb."""
        if getattr(z, "it", None) is not None:
            self._erkennung_zeigen(z, m)
        gelb = f"background: {stil.farbe(stil.GELB_FLAECHE).name()};"
        if "_stueck_formular" in m and not m.get("_saetze"):
            sicher = m["_stueck_formular"]
            anders = m.get("_stueck_anders")        # mehrere Mails: ältere nennt eine andere Zahl
            staffel = m.get("_stueck_staffel")      # 17.11.2026 F3 a: Staffel angefragt, erste Menge
            zeichnung = m.get("_stueck_zeichnung")  # F4 a: Zeichnung nennt eine andere Stückzahl
            z.sp.setToolTip(f"Stückzahl aus {m.get('_stueck_quelle') or 'dem Anfrageformular'}"
                            + ("" if sicher else " – unsicher erkannt, bitte prüfen")
                            + (f"\nAndere Angabe: {anders} – es gilt die neueste" if anders else "")
                            + (f"\nStaffel angefragt: {' / '.join(map(str, staffel))} Stück – erste Menge "
                               "eingesetzt, " + ("die Stufen werden beim Übernehmen angelegt"
                                                 if m.get("_stueck_staffel_sicher") else "Staffel bitte selbst anlegen")
                               if staffel else "")
                            + (f"\nAbweichend: {zeichnung} – es gilt das Anfrageformular" if zeichnung else "")
                            + (f"\nStückliste: {m['_stueck_je_bg']}" if m.get("_stueck_je_bg") else "")
                            # 25.11.2026: Fundstelle, Widerspruch zwischen Mail/PDF, Revision/Grundnummer
                            + (f"\nFundstelle: {m['_stueck_fundstelle']}" if m.get("_stueck_fundstelle") else "")
                            + (f"\nWiderspruch: {m['_stueck_widerspruch']} – bitte prüfen"
                               if m.get("_stueck_widerspruch") else "")
                            + (f"\n{m['_stueck_hinweis']}" if m.get("_stueck_hinweis") else "")
                            + _bearbeitung_text(m))
            z.sp.setStyleSheet("" if sicher and not anders and not zeichnung else gelb)
        elif m.get("_stueck_fehlt"):        # Mail/PDF da, Menge zum Teil nicht gefunden: nie erfinden
            z.sp.setToolTip("Stückzahl nicht erkannt (in Mail/PDF keine Menge zu diesem Teil) – bitte eintragen"
                            + (f"\n{m['_stueck_hinweis']}" if m.get("_stueck_hinweis") else "")
                            + _bearbeitung_text(m))
            z.sp.setStyleSheet(f"background: {stil.farbe(stil.ROT_FLAECHE).name()};")
        else:
            z.sp.setToolTip(_bearbeitung_text(m).strip())
            z.sp.setStyleSheet("")
        from . import step
        if z.ws is not None and step.blech(m) is not None:
            self._blech_ws_faerben(z, m)
        if z.ws is not None and not z.blech:
            widerspruch = m.get("_werkstoff_widerspruch")      # A-2026-006 P0-3: STEP/EK/Mail weicht ab
            z.ws.setStyleSheet(gelb if m.get("_werkstoff_quelle") or widerspruch else "")
            if m.get("_werkstoff_quelle"):
                z.ws.setToolTip(f"Werkstoff aus {m['_werkstoff_quelle']} – bitte prüfen" + (
                    f"\nAbweichend: {m['_werkstoff_zeichnung']} – es gilt das Anfrageformular"
                    if m.get("_werkstoff_zeichnung") else "") + (
                    f"\nAbweichend: {widerspruch} – es gilt die Angabe des Kunden" if widerspruch else ""))
            elif widerspruch:
                z.ws.setToolTip(f"Werkstoff aus der E-Mail – bitte prüfen\nAbweichend: {widerspruch}")

    def _blech_ws_faerben(self, z, m):
        """Werkstoff eines Blechs gelb, solange er automatisch gesetzt ist (wie die Rohre bzw. Vorgabe S235)."""
        auto = bool(m.get("_ws_auto")) and z.ws.currentText() == m.get("_ws_auto")
        z.ws.setStyleSheet(f"background: {stil.farbe(stil.GELB_FLAECHE).name()};" if auto else "")

    def _bleche_nachziehen(self, datei):
        """Werkstoff eines Rohrs der Datei geändert: Bleche mit automatischem Werkstoff neu anpassen (selbst gewählte
        bleiben)."""
        from . import step
        if self.zukauf_liste is None or getattr(self, "_ziehe_nach", False):
            return
        bleche = [z for z in self.zeilen if z.datei == datei and step.blech(self.messwerte[z.liste[0]]) is not None]
        if not bleche:
            return
        for z in self.zeilen:
            if z.datei != datei or z.blech:
                continue
            for i in z.liste:
                self.messwerte[i]["_werkstoff"] = z.ws.currentText() or None
        for z in bleche:            # eigene Wahl im Feld übernehmen, damit sie bleibt
            for i in z.liste:
                m = self.messwerte[i]
                if (z.ws.currentText() or None) != m.get("_ws_auto"):
                    m["_werkstoff"] = z.ws.currentText() or None
        step.bleche_werkstoff_vorbelegen(self.messwerte, self.werkstoff, self.k.werkstoffe, self.blech_werkstoffe)
        self._ziehe_nach = True
        try:
            for z in bleche:
                m = self.messwerte[z.liste[0]]
                if m.get("_werkstoff") == m.get("_ws_auto") and z.ws.currentText() != m["_werkstoff"]:
                    z.ws.setCurrentText(m["_werkstoff"] or "")
                    alt = [h for h in z.it.text(self.SP_HINWEIS).split("; ") if not h.startswith("Werkstoff ")]
                    z.it.setText(self.SP_HINWEIS, "; ".join(alt + [f"{m['_ws_grund']}: {m['_werkstoff']}"]))
                self._blech_ws_faerben(z, m)
        finally:
            self._ziehe_nach = False

    TEILE_MIN = 8       # Teileliste mindestens so viele Zeilen hoch
    PDF_EINZELN = 3     # bis zu so vielen PDFs stehen sie einzeln im Kopf, darüber zusammengefasst
    PDF_ZEILEN = 4      # aufgeklappt: so viele PDF-Zeilen sichtbar, der Rest per Bildlauf

    def _pdf_block(self, formulare, pdf_neu):
        """PDFs der Anfrage im Kopf (MSG mit vielen Teilen, 03.11.2026): bis PDF_EINZELN je PDF eine Zeile; bei mehr
        eine Zusammenfassung „📄 26 PDF-Dateien: …“ mit Knopf „Einzeln anzeigen“, die Zeilen stehen dann in einem
        Bereich mit Bildlauf (höchstens PDF_ZEILEN hoch), damit die Teileliste lesbar bleibt. Unklare PDFs klappen
        die Liste auf. None ohne PDFs."""
        from PySide6.QtWidgets import QFrame, QScrollArea, QToolButton
        if not formulare:
            return None
        zeilen = QWidget()
        zl = QVBoxLayout(zeilen)
        zl.setContentsMargins(0, 0, 0, 0)
        zl.setSpacing(4)
        for g in formulare:
            zl.addLayout(self._pdf_zeile(g, pdf_neu))
        if len(formulare) <= self.PDF_EINZELN:
            self.pdf_info = self.pdf_knopf_einzeln = None
            return zeilen
        block = QWidget()
        bl = QVBoxLayout(block)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(2)
        kopf = QHBoxLayout()
        self.pdf_info = QLabel()
        self.pdf_info.setWordWrap(True)
        self.pdf_knopf_einzeln = QToolButton()
        self.pdf_knopf_einzeln.setCheckable(True)
        self.pdf_knopf_einzeln.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.pdf_knopf_einzeln.setToolTip("Jede PDF mit ihrer Einordnung zeigen und einzeln umschalten "
                                          "(automatisch / alles Formular / alles Zeichnung / nicht verwenden).")
        kopf.addWidget(self.pdf_info, 1)
        kopf.addWidget(self.pdf_knopf_einzeln)
        bl.addLayout(kopf)
        self.pdf_bereich = QScrollArea()
        self.pdf_bereich.setWidget(zeilen)
        self.pdf_bereich.setWidgetResizable(True)
        self.pdf_bereich.setFrameShape(QFrame.StyledPanel)
        self.pdf_bereich.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        zeile_h = max(zeilen.layout().itemAt(0).sizeHint().height(), 22) + zl.spacing()
        self.pdf_bereich.setMaximumHeight(self.PDF_ZEILEN * zeile_h + 6)
        self.pdf_bereich.setMinimumHeight(2 * zeile_h + 6)      # bei wenig Platz schrumpft dieser Bereich, nicht die Teile
        bl.addWidget(self.pdf_bereich)
        self._pdf_formulare = formulare

        def auf(an):
            self.pdf_bereich.setVisible(an)
            self.pdf_knopf_einzeln.setText("Einzeln ausblenden ▴" if an else "Einzeln anzeigen ▾")

        self.pdf_knopf_einzeln.toggled.connect(auf)
        for w in self.pdf_wahl.values():
            w.currentIndexChanged.connect(lambda *_: self._pdf_info_zeigen())
        unklar = self._pdf_info_zeigen()
        self.pdf_knopf_einzeln.setChecked(unklar)
        auf(unklar)
        return block

    def _pdf_info_zeigen(self):
        """Zusammenfassung der PDFs (Anzahl Formular / nur Zeichnung / unklar / von Hand / nicht verwendet).
        Ergebnis: True, wenn eine PDF automatisch eingeordnet und unklar ist (dann gelb)."""
        from . import pdf_art
        n = dict(form=0, zeich=0, unklar=0, hand=0, nicht=0)
        for g in self._pdf_formulare:
            w = self.pdf_wahl[g.get("datei")].currentData()
            arten = {s["art"] for s in g.get("seiten") or ()}
            if w == pdf_art.NICHT:
                n["nicht"] += 1
            elif w != pdf_art.AUTO:
                n["hand"] += 1
            elif pdf_art.UNKLAR in arten:
                n["unklar"] += 1
            elif pdf_art.FORMULAR in arten:
                n["form"] += 1
            else:
                n["zeich"] += 1
        teile = [t for t in (f"{n['form']} mit Formular" if n["form"] else "",
                             f"{n['zeich']} Zeichnung{'en' if n['zeich'] != 1 else ''}" if n["zeich"] else "",
                             f"{n['unklar']} unklar – bitte prüfen" if n["unklar"] else "",
                             f"{n['hand']} von Hand eingeordnet" if n["hand"] else "",
                             f"{n['nicht']} nicht verwendet" if n["nicht"] else "") if t]
        self.pdf_info.setText(f"📄 {len(self._pdf_formulare)} PDF-Dateien: " + ", ".join(teile))
        self.pdf_info.setStyleSheet(f"color: {stil.farbe(stil.GELB_TEXT).name()};" if n["unklar"]
                                    else f"color: {stil.farbe(design.TEXT_GRAU).name()};")
        self.pdf_info.setToolTip("Formular: Stückzahlen, Anfrage-Nr. und Termin daraus lesen. Zeichnung: nur das "
                                 "Schriftfeld für das passende Teil. „Einzeln anzeigen“ zeigt jede PDF.")
        return bool(n["unklar"])

    def _pdf_zeile(self, g, pdf_neu):
        """Zeile „📄 Datei: Formular (S. 1), Zeichnung (S. 2–3)“ mit Auswahl automatisch / alles Formular / alles
        Zeichnung / nicht verwenden."""
        from . import pdf_art
        zeile = QHBoxLayout()
        text = QLabel()
        text.setWordWrap(True)
        text.setToolTip("Seiten eingeordnet nach ihren Merkmalen:\n" + pdf_art.gruende(g))
        wahl = QComboBox()
        for t, w in (("automatisch", pdf_art.AUTO), ("alles Formular", pdf_art.FORMULAR),
                     ("alles Zeichnung", pdf_art.ZEICHNUNG), ("nicht verwenden", pdf_art.NICHT)):
            wahl.addItem(t, w)
        wahl.setToolTip("Formular: Stückzahlen, Anfrage-Nr. und Termin daraus lesen. Zeichnung: nur das Schriftfeld "
                        "(Zeichnungs-Nr., Werkstoff, Stückzahl) für das passende Teil, gelb. Aus Zeichnungen entstehen "
                        "nie Positionen.")
        unklar = any(s["art"] == pdf_art.UNKLAR for s in g["seiten"])

        def zeigen():
            w = wahl.currentData()
            text.setText("📄 " + (f"{g.get('datei')}: nicht verwendet" if w == pdf_art.NICHT
                                 else pdf_art.beschreibung(dict(g, wahl=w))))
            text.setStyleSheet(f"color: {stil.farbe(stil.GELB_TEXT).name()};" if unklar and w == pdf_art.AUTO
                               else f"color: {stil.farbe(design.TEXT_GRAU).name()};")

        def geaendert():
            zeigen()
            if pdf_neu:
                pdf_neu(g.get("datei"), wahl.currentData())
                self._vorschlaege_auffrischen()

        zeigen()
        wahl.currentIndexChanged.connect(geaendert)
        self.pdf_wahl[g.get("datei")] = wahl
        zeile.addWidget(text, 1)
        zeile.addWidget(wahl)
        return zeile

    STAMM_TITEL = "— im Materialstamm —"

    def _stamm_werkstoffe(self, profil_id):
        """Aktive Werkstoffe, die der Materialstamm für diese Abmessung kennt (Materialdatenbank), sonst []."""
        if not profil_id or profil_id not in self.k.profile:
            return []
        if not hasattr(self, "_stamm_zeilen"):
            db = getattr(self.parent(), "db", None)
            try:
                self._stamm_zeilen = db.zeilen("materialstamm") if db is not None else []
            except Exception:       # noqa: BLE001  (nur Reihenfolge der Auswahl: nie den Prüfdialog verhindern)
                self._stamm_zeilen = []
        if not self._stamm_zeilen:
            return []
        from . import material_stamm
        return [w["werkstoff_id"] for w in material_stamm.werkstoffe_fuer(profil_id, self._stamm_zeilen, self.k)]

    def _vorschlaege_auffrischen(self):
        """Nach dem Umschalten einer PDF: Stückzahlen und Werkstoffe aus den Messwerten in die Zeilen."""
        for z in self.zeilen:
            m = self.messwerte[z.liste[0]]
            if m.get("_saetze"):
                continue
            z.werte["einzeln"] = (m.get("_stueck") if "_stueck" in m else self.stueck) or 0
            if self._modus(z.datei) == "einzeln":
                fehlt = m.get("_stueck_fehlt")
                z.sp.setValue(z.werte["einzeln"])
                if fehlt:               # Vorschlag gesetzt, nicht von Hand: „nicht erkannt“ bleibt
                    m["_stueck_fehlt"] = True
            if z.ws is not None and not z.blech:
                z.ws.setCurrentText(m.get("_werkstoff", self.werkstoff) or "")
            self._vorschlag_faerben(z, m)
        self._spalten_sichtbar()

    def _modus(self, datei):
        return self.modell.modus(datei)

    # S1: Zustand je Datei liegt in self.modell (step_pruef_modell.SatzModell); gleiche Namen wie bisher
    saetze = property(lambda self: self.modell.saetze)
    anzahl = property(lambda self: self.modell.anzahl)
    baugruppe = property(lambda self: self.modell.baugruppe)
    bg_ziel = property(lambda self: self.modell.bg_ziel)

    @property
    def mehrteilig(self):
        return self.modell.mehrteilig

    @mehrteilig.setter
    def mehrteilig(self, wert):
        self.modell.mehrteilig = wert

    @property
    def datei(self):
        return self.dateien[self.datei_nr] if self.dateien else None

    def _datei_von(self, it):
        """STEP-Datei eines Eintrags der Liste (Teil, Profilgruppe, Baugruppe, nicht übernehmbar) oder None."""
        while it is not None:
            z = self._zeile(it)
            if z:
                return z.datei
            for d, b in list(self.baugruppen.items()) + list(self.fehler_gruppen.items()):
                if b is it:
                    return d
            g = next((k for k, g in self.gruppen.items() if g is it), None)
            if g:
                return g[0]
            it = it.parent()
        return None

    def _markiert_datei(self, it):
        """Anderer Eintrag markiert (alle Dateien in einer Liste, V1): Kopf (Anzahl, Als Satz) folgt seiner Datei."""
        d = self._datei_von(it)
        if d is not None and d != self.datei and d in self.dateien:
            self.datei_waehlen(self.dateien.index(d), springen=False)

    def datei_waehlen(self, nr, springen=True):
        """Datei Nr. nr (ab 0) wählen: Kopf (Feld Anzahl, Als Satz) für diese Datei, 3D des ersten Teils. Alle Dateien
        stehen in einer Liste (Plan Angebotsablauf V1); springen = zur Datei blättern."""
        if not self.dateien:
            return
        self.datei_nr = max(0, min(nr, len(self.dateien) - 1))
        d = self.datei
        n = len(self.dateien)
        self.datei_text.setText(f"Datei {self.datei_nr + 1} von {n}: {Path(str(d)).name}" if n > 1
                                else Path(str(d)).name)
        self.datei_text.setToolTip(str(d))
        self.dateien_info.setText("alle Dateien in der Liste, ◀ ▶ springen" if n > 1 else "")
        self.zurueck.setEnabled(self.datei_nr > 0)
        self.vor.setEnabled(self.datei_nr < n - 1)
        self.zurueck.setVisible(n > 1)
        self.vor.setVisible(n > 1)
        self.datei_sprung.setVisible(n > 1)
        for (datei, vorschlag), g in self.gruppen.items():
            anz = g.childCount()
            vorn = "" if datei in self.baugruppen or n == 1 else f"{Path(str(datei)).stem} · "
            g.setText(0, f"{vorn}{vorschlag or 'ohne Profil'} – {anz} Teil{'e' if anz != 1 else ''}"
                      + ("  (Profil fehlt in den Stammdaten)" if vorschlag not in self.k.profile
                         and vorschlag not in (self.BLECHGRUPPE, self.VOLLGRUPPE, self.DREHGRUPPE) else ""))
        if springen:
            ziel = self.baugruppen.get(d) or next((g for (datei, _), g in self.gruppen.items() if datei == d),
                                                  None) or self.fehler_gruppen.get(d)
            if ziel is not None:
                self.baum.scrollToItem(ziel, QAbstractItemView.PositionAtTop)
        self.satz_feld.setVisible(d in self.mehrteilig)
        self.satz_info.setVisible(d in self.mehrteilig)
        self._kopf_werte(d)
        self._satz_anzeigen()
        self._knick_anzeigen()
        self._aufteilen_anzeigen()
        self._profile_anzeigen()
        if not springen:
            return
        self.baum.clearSelection()
        erste = [z for z in self.zeilen if z.datei == d]
        if d in self.baugruppen:
            self._zeigen(self.baugruppen[d])     # Baugruppe zusammengebaut, ohne sie zu markieren
        elif erste:
            self._zeigen(erste[0].it)      # 3D des ersten Teils, ohne es zu markieren
        else:
            fg = self.fehler_gruppen.get(d)
            if fg and fg.childCount():
                self._zeigen(fg.child(0))

    def _satz_anzeigen(self):
        d = self.datei
        satz = bool(self.saetze.get(d))
        self.bg_haken.blockSignals(True)
        self.bg_haken.setChecked(bool(self.baugruppe.get(d)))
        self.bg_haken.blockSignals(False)
        self.bg_haken.setEnabled(satz)
        from .step import satzname
        _sn = satzname
        self.ziel_wahl.blockSignals(True)
        self.ziel_wahl.clear()
        self.ziel_wahl.addItem("eigene Baugruppe", None)
        hat_unter = d in self.bg_ziel.values()           # nur eine Ebene: Datei mit Unterbaugruppen bleibt oben
        for andere in self.modell.ziele(d, self.dateien):
            self.ziel_wahl.addItem(f"in Baugruppe „{_sn(andere)}“", andere)
        self.ziel_wahl.setCurrentIndex(max(0, self.ziel_wahl.findData(self.bg_ziel.get(d))))
        self.ziel_wahl.blockSignals(False)
        self.ziel_wahl.setVisible(self.ziel_wahl.count() > 1 or hat_unter)
        self.ziel_wahl.setEnabled(satz and bool(self.baugruppe.get(d)))
        self.baum.headerItem().setText(self.SP_STUECK, "Stück je Satz" if satz else "Stückzahl")
        if d in self.mehrteilig:
            koerper, _ = self.mehrteilig[d]
            grund = self.satz_grund.get(d)
            self.satz_info.setText((f"Satz „{satzname(d)}“" if satz else f"{koerper} Einzelteile")
                                   + (f" – vorgewählt: „{grund[1]}“" if grund and satz else ""))
            self.satz_info.setStyleSheet(f"color: {stil.farbe(stil.GELB_TEXT).name()};" if grund and satz else "")
            self.satz_info.setToolTip("Im Datei- bzw. Baugruppennamen steht „Satz“ (→ Als Satz) oder „schweiß…“ "
                                      "(→ Als Satz und als Schweißbaugruppe). Mit dem Knopf „Als Satz“ abwählbar."
                                      if grund else "")
        for datei in self.mehrteilig:       # Kopfzeile jeder Baugruppe, auch der nicht gezeigten Dateien
            self.baugruppen[datei].setText(0, self.modell.kopfzeile(datei, satzname(datei),
                                                                    self.satz_grund.get(datei)))
            self.baugruppen[datei].setData(0, ROLLE_KOPF, True)      # Delegat zeichnet ▾ hinter den Text
            self.baugruppen[datei].setToolTip(0, "Klick: als Einzelteile, als Satz oder als Schweißbaugruppe "
                                                 "anlegen (Vorgabe Einzelteile; ein Satz entsteht nur auf Wunsch)")

    BAUARTEN = (("einzeln", "Einzelteile (je Teil eine Position)"), ("satz", "Als Satz"),
                ("schweiss", "Als Satz und Schweißbaugruppe"))

    def bauart(self, datei):
        """„einzeln“, „satz“ oder „schweiss“ einer Datei mit mehreren Teilen."""
        return "schweiss" if self.saetze.get(datei) and self.baugruppe.get(datei) else \
            "satz" if self.saetze.get(datei) else "einzeln"

    def bauart_setzen(self, datei, art):
        """Gruppenkopf (S3): Datei als Einzelteile, Satz oder Schweißbaugruppe; wie Als Satz und „als
        Schweißbaugruppe“ im Kopf (die Datei wird dafür die gezeigte)."""
        if datei not in self.mehrteilig:
            return False
        if datei != self.datei:
            self.datei_waehlen(self.dateien.index(datei), springen=False)
        if art != "schweiss":
            self.bg_haken.setChecked(False)
        self.satz_knopf.setChecked(art != "einzeln")
        if art == "schweiss":
            self.bg_haken.setChecked(True)
        return True

    def bauart_menue(self, datei):
        """Auswahl der Bauart einer Baugruppe (Klick auf ihren Gruppenkopf)."""
        menue = QMenu(self)
        jetzt = self.bauart(datei)
        for art, text in self.BAUARTEN:
            a = menue.addAction(text)
            a.setCheckable(True)
            a.setChecked(art == jetzt)
            a.triggered.connect(lambda _=False, art=art: self.bauart_setzen(datei, art))
        return menue

    def _kopf_geklickt(self, it, _spalte=0):
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QApplication
        datei = next((d for d, b in self.baugruppen.items() if b is it), None)
        if datei is None or QApplication.keyboardModifiers() & (Qt.ShiftModifier | Qt.ControlModifier):
            return
        self.bauart_menue(datei).exec(QCursor.pos())

    def _datei_menue_fuellen(self):
        """Menü des Datei-Sprungs: jede Datei mit Teilen und offenen Punkten (S3)."""
        menue = self.datei_sprung.menu()
        menue.clear()
        for nr, d in enumerate(self.dateien):
            a = menue.addAction(self.datei_status(d))
            a.setCheckable(True)
            a.setChecked(nr == self.datei_nr)
            a.triggered.connect(lambda _=False, nr=nr: self.datei_waehlen(nr))

    def datei_status(self, d):
        """Zeile einer Datei im Datei-Sprung: „3 · Name – 5 Teile · 2 prüfen · 1 nicht übernehmbar“."""
        zeilen = [z for z in self.zeilen if z.datei == d]
        teile = sum(len(z.liste) for z in zeilen)
        pruefen = sum(1 for z in zeilen if getattr(z, "ampel", "gruen") == "gelb")
        fg = self.fehler_gruppen.get(d)
        fehlt = fg.childCount() if fg is not None else 0
        return (f"{self.dateien.index(d) + 1} · {Path(str(d)).name} – {teile} Teil{'e' if teile != 1 else ''}"
                + (f" · {pruefen} prüfen" if pruefen else "") + (f" · {fehlt} nicht übernehmbar" if fehlt else "")
                + ("" if pruefen or fehlt else " · ✓"))

    def _ziel_setzen(self, ziel, datei=None):
        """Datei als Unterbaugruppe in die Schweißbaugruppe der Datei ziel einhängen (None = eigene Baugruppe, P8).
        Die Zieldatei wird dabei selbst Schweißbaugruppe. Nur eine Ebene: Hat die Datei selbst Unterbaugruppen oder
        hängt das Ziel schon in einer anderen Baugruppe, bleibt alles, wie es ist (Ergebnis False)."""
        return self.modell.ziel_setzen(self.datei if datei is None else datei, ziel)

    def _kopf_werte(self, datei):
        """Feld Anzahl und Knopf Als Satz der gezeigten Datei ohne Signale setzen."""
        for w in (self.satz_spin, self.satz_knopf):
            w.blockSignals(True)
        self.satz_spin.setValue(self.anzahl.get(datei, 1))
        self.satz_knopf.setChecked(bool(self.saetze.get(datei)))
        for w in (self.satz_spin, self.satz_knopf):
            w.blockSignals(False)

    def anzahl_setzen(self, n, datei=None):
        """Feld Anzahl einer Datei (Vorgabe: die gezeigte). Ohne Satz bekommt jedes Teil diese Stückzahl (bleibt
        Einzelposition, wird nie von selbst ein Satz); mit Satz ist es die Anzahl Sätze."""
        datei = self.datei if datei is None else datei
        n = self.modell.anzahl_setzen(datei, n)
        if self.saetze.get(datei):
            return self.saetze_setzen(n, datei)
        for z in self.zeilen:
            if z.datei == datei:
                z.werte["einzeln"] = n
                z.sp.blockSignals(True)
                z.sp.setValue(n)
                z.sp.blockSignals(False)
        if datei == self.datei:
            self._kopf_werte(datei)

    def als_satz_setzen(self, an, datei=None):
        """Knopf Als Satz: an = die Datei wird ein Satz mit Anzahl Sätze aus dem Feld Anzahl; aus = Einzelpositionen."""
        datei = self.datei if datei is None else datei
        if datei not in self.mehrteilig:        # Datei mit einem Teil: kein Satz (Knopf ist dann ausgeblendet)
            return
        self.saetze_setzen(self.anzahl.get(datei, 1) if an else 0, datei)

    def saetze_setzen(self, n, datei=None):
        """Anzahl Sätze einer Datei (Vorgabe: die gezeigte); 0 = Einzelpositionen. Wechselt die Spalte Stückzahl
        zwischen Stückzahl und Stück je Satz."""
        datei = self.datei if datei is None else datei
        self.modell.saetze_setzen(datei, n)
        for z in self.zeilen:
            if z.datei == datei:
                z.sp.blockSignals(True)
                z.sp.setValue(z.werte[self._modus(datei)])
                z.sp.blockSignals(False)
        if datei == self.datei:
            self._kopf_werte(datei)
            self._satz_anzeigen()

    def _zeile(self, it):
        if it is None or it.parent() is None:
            return None
        n = it.data(0, Qt.UserRole)
        return self.zeilen[n] if isinstance(n, int) and 0 <= n < len(self.zeilen) and self.zeilen[n].it is it else None

    def baugruppe_zeigen(self, datei, hervor=(), vorn=""):
        """Alle Teile der Datei in Einbaulage in der 3D-Ansicht; hervor = Indizes der Messwerte, die farbig
        hervorgehoben werden; nicht übernehmbare Teile magenta. vorn: Text vor der Erklärung (z. B. der Grund)."""
        from .ansicht3d import baugruppe
        from .step import satzname
        teile = [i for i, m in enumerate(self.messwerte) if m.get("datei") == datei and m.get("_netz")]
        filt = self.zk_filter.currentIndex() if hasattr(self, "zk_filter") else 0    # hervorgehobene bleiben immer
        if filt:
            teile = [i for i in teile if i in set(hervor) or zk_sichtbar(self.messwerte[i], filt)]
        normteile = {n for n, i in enumerate(teile) if self.messwerte[i].get("_normteil")}
        zeile = {i: n for n, z in enumerate(self.zeilen) for i in z.liste}      # gleiche Teile = gleiche Farbe
        fehlt = {it.data(1, Qt.UserRole) for g in self.fehler_gruppen.values() for it in
                 (g.child(n) for n in range(g.childCount()))}
        bereiche = []
        netz, ohne = baugruppe([self.messwerte[i]["_netz"] for i in teile],
                               {n for n, i in enumerate(teile) if i in set(hervor)},
                               [zeile.get(i, len(self.zeilen) + n) for n, i in enumerate(teile)],
                               {n for n, i in enumerate(teile) if i in fehlt}, bereiche=bereiche,
                               normteile=normteile)
        if netz:        # jedes Teil als Körper für die Auswahl im 3D (Paket 3): Kennung = Nummer des Messwerts
            from .baugruppe_ansicht import teil_kennung
            teil_kennung(netz, bereiche, [f"{KOERPER_3D}{i}" for i in teile])
            netz["teile"] = True
        n_fehlt = sum(1 for i in teile if i in fehlt)
        info = (f"Baugruppe „{satzname(datei)}“ mit {len(teile) - ohne} Teilen in Einbaulage"
                + (", blau: die gewählten Teile" if hervor else ", gleiche Teile in gleicher Farbe")
                + (f", magenta: {n_fehlt} nicht übernehmbare{'s' if n_fehlt == 1 else ''} Teil{'e' if n_fehlt != 1 else ''}"
                   if n_fehlt and not set(hervor) >= {i for i in teile if i in fehlt} else "")
                + (f", dunkelgrau: {len(normteile)} Zukaufteil{'e' if len(normteile) != 1 else ''} (Normteile)"
                   if normteile and not hervor else "")
                + (f" – Filter: {ZK_FILTER[filt]}" if filt else "")
                + ". Teil in der Liste anklicken = Einzelteil "
                "mit Schnitten und Konturen.")
        if ohne:
            info += f" {ohne} Teil{'e' if ohne != 1 else ''} ohne Einbaulage (ältere Messung) fehlen."
        self.ansicht.setzen(netz, f"Baugruppe {satzname(datei)}", (vorn + "<br>" if vorn else "") + info)

    # -------------------------------------------------------------- Auswahl im 3D (Paket 3)
    def _koerper_nr(self, kennung):
        k = str(kennung or "")
        nr = k[len(KOERPER_3D):]
        return int(nr) if k.startswith(KOERPER_3D) and nr.isdigit() and int(nr) < len(self.messwerte) else None

    def koerper_name(self, kennung):
        i = self._koerper_nr(kennung)
        return None if i is None else (self.messwerte[i].get("artikel") or self.messwerte[i].get("bauteil") or None)

    def koerper_info(self, kennung):
        """Eigenschaften eines Körpers der Baugruppe: Art, Abmessungen, Werkstoff laut STEP, Norm, Importquelle."""
        from . import step, zukaufteile
        i = self._koerper_nr(kennung)
        if i is None:
            return []
        m = self.messwerte[i]
        zeilen = []
        if m.get("bauteil") and m.get("bauteil") != m.get("artikel"):
            zeilen.append(f"Name in der STEP: {m['bauteil']}")
        if m.get("_normteil"):
            zeilen.append("Zukaufteil: " + zukaufteile.bezeichnung(m))
        elif step.blech(m) is not None:
            zeilen.append(step.blech_text(m))
        elif m.get("profilform"):
            zeilen.append(f"{m.get('profilform')} {m.get('profil_id_vorschlag') or ''}, Länge "
                          f"{zahl_als_text(_f(m, 'laenge'), 1)} mm")
        if m.get("_werkstoff_text"):
            zeilen.append(str(m["_werkstoff_text"]))
        if m.get("pruefstatus"):
            zeilen.append(f"Prüfstatus: {m['pruefstatus']}")
        if m.get("datei"):
            zeilen.append(f"Importquelle: {m['datei']}")
        return zeilen

    def gewaehlte_waende(self):
        """Im 3D gewählte Flächen eines einzigen Teils: (Index des Messwerts, [Mittelpunkte]) oder (None, [])."""
        from .auswahl3d import FLAECHE
        w = self.ansicht.ansicht.wahl
        fl = [g for g in (w.gewaehlt if w.an else ()) if g["art"] == FLAECHE]
        if not fl:
            return None, []
        nummern = {self._koerper_nr(g.get("koerper")) for g in fl}
        if nummern == {None}:               # Einzelteil-Ansicht: Netz ohne Einbaulage -> Punkte in die Lage der STEP
            z = self._zeile(self.baum.currentItem())
            if z is None or not z.liste or z.liste[0] >= len(self.messwerte):
                return None, []
            i = z.liste[0]
            lage = self._netz_lage(self.messwerte[i])
            if lage is None:
                return None, []
            from .ansicht3d import _in_lage
            return i, [tuple(_in_lage(list(g["mitte"]), lage)) for g in fl]
        if len(nummern) != 1 or None in nummern:
            return None, []
        return nummern.pop(), [tuple(g["mitte"]) for g in fl]

    @staticmethod
    def _netz_lage(m):
        """Einbaulage (Ursprung, z-, x-Achse) des 3D-Netzes eines Teils oder None."""
        netz = m.get("_netz")
        if isinstance(netz, (bytes, bytearray, memoryview)):
            from .ansicht3d import entpacken
            netz = entpacken(bytes(netz))
        lage = (netz or {}).get("lage") if isinstance(netz, dict) else None
        return list(lage) if lage and len(lage) >= 9 else None

    def _waende_anzeigen(self):
        i, punkte = self.gewaehlte_waende()
        an = bool(punkte) and self.aufteilen_messen is not None
        self.wand_knopf.setVisible(an)
        if an:
            self.aufteil_info.setText(f"{len(punkte)} Fläche{'n' if len(punkte) > 1 else ''} von "
                                      f"{self.messwerte[i].get('artikel') or ''} gewählt: als Außenwand des Rohrs "
                                      "festlegen und Anbauteile abtrennen")
            self.aufteil_knopf.setVisible(False)
            self.aufteil_zeile.show()
        else:
            self._aufteilen_anzeigen()

    def an_waenden_trennen(self, i=None, punkte=None):
        """Teil i an den Außenwänden (Punkte auf den Flächen, Koordinaten der Baugruppe) trennen und durch Rohr und
        Anbauteile ersetzen (wie Aufteilen). Ergebnis: Anzahl der Teile oder 0 (Grund in der Zeile)."""
        if i is None:
            i, punkte = self.gewaehlte_waende()
        if i is None or not punkte or not self.aufteilen_messen:
            return 0
        self.werte_schreiben()
        m = self.messwerte[i]
        m.pop("_aufteilen_fehler", None)
        teile = self.aufteilen_messen(m, punkte)
        if not teile:
            grund = m.pop("_aufteilen_fehler", "") or "keine Trennung möglich"
            self._aufteilen_anzeigen(f"{m.get('artikel') or ''} nicht getrennt: {grund}")
            return 0
        w = self.ansicht.ansicht.wahl           # die gewählten Wände gehörten zum alten Körper
        w.gewaehlt = []
        w.setzen()
        self.messwerte[i] = teile[-1]           # das Rohr an die Stelle des Körpers, Anbauteile ans Ende
        self.messwerte.extend(teile[:-1])
        self._art_start_ergaenzen()
        from . import step
        self.mehrteilig = step.mehrteilig(self.messwerte, self.zukauf_liste is not None)
        for d in self.mehrteilig:
            self.saetze.setdefault(d, 0)
            self.anzahl.setdefault(d, 1)
        self.setWindowTitle(f"STEP-Import prüfen ({len(self.messwerte)} Teile)")
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        self.wand_knopf.hide()
        self._aufteilen_anzeigen(f"{m.get('artikel') or ''} an den Außenwänden getrennt: "
                                 + " + ".join(str(t.get("bauteil", "")).rsplit(" – ", 1)[-1] for t in teile))
        return len(teile)

    def _wahl_aus_3d(self):
        """Im 3D gewählte Körper: ihre Zeilen in der Liste markieren (die Baugruppe bleibt im Bild)."""
        w = self.ansicht.ansicht.wahl
        if not w.an:
            return
        self._waende_anzeigen()
        nummern = [i for i in map(self._koerper_nr, w.koerper_ids()) if i is not None]
        zeilen = [z for z in self.zeilen if any(i in z.liste for i in nummern)]
        if not zeilen:
            return
        self.baum.blockSignals(True)
        self.baum.clearSelection()
        for z in zeilen:
            z.it.setSelected(True)
        self.baum.setCurrentItem(zeilen[-1].it, 0, QItemSelectionModel.NoUpdate)
        self.baum.scrollToItem(zeilen[-1].it)
        self.baum.blockSignals(False)

    def _zeigen(self, it):
        z = self._zeile(it)
        if hasattr(self, "detail"):         # S4: Details, Merkmale, Herkunft des Teils (sonst leer)
            if z:
                self._detail_zeigen(z)
            else:
                self.detail.leeren()
        if it is not None and it in self.baugruppen.values():
            self.baugruppe_zeigen(next(d for d, b in self.baugruppen.items() if b is it))
            return
        fg = next((d for d, g in self.fehler_gruppen.items() if g is it), None)
        if fg is not None and fg in self.baugruppen:     # Gruppe 'Nicht übernehmbar': alle diese Teile zeigen
            self.baugruppe_zeigen(fg, [it.child(n).data(1, Qt.UserRole) for n in range(it.childCount())])
            return
        gruppe = next((k for k, g in self.gruppen.items() if g is it), None)
        if gruppe and gruppe[0] in self.baugruppen:      # Profilgruppe einer Baugruppe: ihre Teile hervorheben
            self.baugruppe_zeigen(gruppe[0], [i for z in self.zeilen if z.it.parent() is it for i in z.liste])
            return
        z = self._zeile(it)
        if z:
            m = self.messwerte[z.liste[0]]
            if m.get("_knickrahmen"):           # Knickrahmen: alle Schenkel gefaltet
                from . import knickverbindung
                self.ansicht.setzen(knickverbindung.netz_gefaltet(self.messwerte, m) or m.get("_netz"),
                                    m.get("artikel") or "", knickverbindung.text(m))
                return
            from . import step
            hinweis = z.it.text(self.SP_HINWEIS)        # M1: ganzer Hinweis hier, die Spalte zeigt nur das Stichwort
            self.ansicht.setzen(step.netz_der_art(m), m.get("artikel") or "",
                                (f"<b>Hinweis:</b> {html.escape(hinweis)}<br>" if hinweis else "") + _messinfo(m))
        elif it is not None and it.data(1, Qt.UserRole) is not None:   # nicht übernehmbar: Grund und wo es sitzt
            i = it.data(1, Qt.UserRole)
            m = self.messwerte[i]
            vorn = f"<b style='color:{design.ROT}'>Nicht übernehmbar: {grund(m)}</b>"
            if m.get("datei") in self.baugruppen and m.get("_netz"):
                self.baugruppe_zeigen(m["datei"], [i], vorn)
            else:
                self.ansicht.setzen(m.get("_netz"), m.get("artikel") or m.get("datei") or "",
                                    vorn + ("" if m.get("_netz") else "<br>Für dieses Teil gibt es keine 3D-Daten."))

    def _detail_zeigen(self, z):
        """Detailbereich (S4) für die Zeile z: Kopf mit Erkennung/Art und Aktionen (Passt, Teil ▾ wie Rechtsklick),
        Maße, ganze Hinweise, Merkmale und Herkunft der Werte."""
        from PySide6.QtWidgets import QToolButton
        from . import anfrage_befund, step
        m = self.messwerte[z.liste[0]]
        aktionen = []
        if getattr(z, "ampel", "") == "gelb":
            passt = QPushButton("Passt")
            passt.setToolTip("Erkennung bestätigen (Leertaste)")
            passt.clicked.connect(lambda _=False, z=z: self.passt(z))
            aktionen.append(passt)
        mehr = QToolButton()
        mehr.setText("Teil ▾")
        mehr.setToolTip("Aktionen zum Teil: Art ändern, Klassifizierung, Aufteilen, wie in der STEP übernehmen")
        mehr.setPopupMode(QToolButton.InstantPopup)
        menue = QMenu(mehr)
        menue.aboutToShow.connect(lambda z=z, menue=menue: (menue.clear(), self._kontext_teil(menue, z)))
        mehr.setMenu(menue)
        aktionen.append(mehr)
        z_ = lambda name, st=1: zahl_als_text(_f(m, name), st)     # noqa: E731
        masse = []
        if step.blech(m) is not None:
            masse.append(step.blech_text(m))
        else:
            masse.append(f"{m.get('profilform') or ''} {m.get('_profil') or m.get('profil_id_vorschlag') or ''}".strip())
            masse.append(f"Länge {zahl_als_text(m.get('_knick_laenge') or _f(m, 'laenge'), 1)} mm")
            masse.append(f"Schneidweg {z_('schneidweg')} mm (Anfang {z_('ende_a')}, Ende {z_('ende_b')}, innen "
                         f"{z_('innen')} mm in {m.get('innen_konturen') or 0} Konturen)")
            masse.append(f"Gravur {z_('gravur')} mm · Einstiche {m.get('konturen') or 0}")
        masse.append(f"{len(z.liste)} gleiche Teile in der Datei")
        hinweise = [html.escape(h) for h in z.it.text(self.SP_HINWEIS).split("; ") if h]
        hinweise.append(f"Erkennung: {step.AMPEL_TEXT.get(getattr(z, 'ampel', 'gruen'), '')} – "
                        + html.escape("; ".join(getattr(z, "ampel_gruende", ()) or ())))
        try:
            merkmale = step_pruefung.html(step_pruefung.merkmale(m, step.gewinde_vorschlag(m.get("bohrungen"),
                                                                                         step.KERNLOCH)))
        except Exception:       # noqa: BLE001 – Blech o. Ä. ohne Rohrmerkmale
            merkmale = ""
        merkmale += _genauigkeit_zeile(m) + _analyse_zeile(m)
        herkunft = [f"<b>Datei:</b> {html.escape(str(m.get('datei') or ''))}",
                    f"<b>Bauteil in der STEP:</b> {html.escape(str(m.get('bauteil') or '–'))}",
                    f"<b>Artikelnummer:</b> {html.escape(str(m.get('artikel') or ''))}"
                    + (" (von Hand)" if m.get("_artikel_hand") else "")]
        if z.it.text(self.SP_REVISION):
            herkunft.append(f"<b>Revision:</b> {html.escape(z.it.text(self.SP_REVISION))}")
        if z.it.text(self.SP_ERKENNUNG):
            herkunft.append(f"<b>Stückzahl:</b> {html.escape(z.it.text(self.SP_ERKENNUNG))}")
            herkunft += [html.escape(t) for t in z.it.toolTip(self.SP_ERKENNUNG).split("\n") if t]
        else:
            herkunft += [html.escape(t) for t in anfrage_befund.zeilen(anfrage_befund.aus_messwerte(m)) if t]
        self.detail.teil_zeigen(m.get("artikel") or m.get("datei") or "", getattr(z, "ampel", None),
                                step.klasse_text(m), masse, hinweise, merkmale, herkunft, aktionen)

    def _markiert(self):
        z = [self._zeile(it) for it in self.baum.selectedItems()
             if not it.isHidden() and it.parent() is not None and not it.parent().isHidden()]
        return [x for x in z if x]

    def alle_setzen(self, werkstoff=None, stueck=None, nur_markierte=False, zusatz=None, art=None, profil=None):
        """Werkstoff, Stückzahl, Zusatzarbeit, Art und/oder Profil (None = Auswahl unten) in alle Teile aller Dateien
        bzw. die markierten Zeilen schreiben. Die Stückzahl gilt nur für Teile ohne Satz (bei einem Satz zählt das Feld
        Anzahl als Sätze); die Zusatzarbeit kommt zu den schon gewählten dazu (V4). Art (L6): jede Zeile, deren Teil in
        dieser Art messbar ist, wird umgestellt (wie die Spalte Art, gemerkt fürs nächste Mal); Profil (L6): nur Zeilen
        der Art Rohr/Profil. Ergebnis: Zahl der umgestellten Zeilen (Art)."""
        from . import step
        werkstoff = werkstoff if werkstoff is not None else (
            self.alle_ws.currentText() if self.alle_ws.currentIndex() > 0 else None)
        stueck = stueck if stueck is not None else (self.alle_stk.value() or None)
        zusatz = zusatz if zusatz is not None else self.alle_zusatz.currentData()
        art = art if art is not None else self.alle_art.currentData()
        profil = profil if profil is not None else self.alle_profil.currentData()
        ziel = self._markiert() if nur_markierte else self.zeilen
        if zusatz:
            self.zusatz_setzen(zusatz, ziel)
        for z in ziel:
            if werkstoff is not None:
                z.ws.setCurrentText(werkstoff)
            if stueck is not None:
                z.werte["einzeln"] = stueck
                if not self.saetze.get(z.datei):
                    z.sp.setValue(stueck)
        umgestellt = 0
        if art:
            umgestellt, ziel = self._art_umstellen(ziel, art)
        if profil:
            for z in ziel:
                m = self.messwerte[z.liste[0]]
                if step.art_gruppe(m) == step.ART_PROFIL and not getattr(z, "blech", False):
                    z.pr.setCurrentText(profil)
        return umgestellt

    def _art_umstellen(self, ziel, art):
        """Zeilen ziel auf die Art art umstellen, soweit ihr Teil so messbar ist (gemerkt wie die Spalte Art). Ergebnis:
        (Zahl der umgestellten Zeilen, die Zeilen ziel nach dem Neuaufbau der Liste)."""
        from . import step
        indizes = {i for z in ziel for i in z.liste}
        umgestellt = 0
        if self._art_bereitstellen(ziel, art):
            self.werte_schreiben()
        wechsel = [z for z in ziel if step.art_gruppe(self.messwerte[z.liste[0]]) != art
                   and (step.arten(self.messwerte[z.liste[0]]).get(art) or {}).get("messung") is not None]
        if wechsel:
            self.werte_schreiben()
            self.art_merken = getattr(self, "art_merken", {})
            for z in wechsel:
                for i in z.liste:
                    if step.art_setzen(self.messwerte[i], art):
                        schl = step.lern_kennung(self.messwerte[i])
                        if schl:
                            self.art_merken[schl] = art
                umgestellt += 1
            aktuell = self._zeile(self.baum.currentItem())
            erster = aktuell.liste[0] if aktuell is not None else None
            self._baum_fuellen()
            self.datei_waehlen(self.datei_nr)
            neu = next((x for x in self.zeilen if erster in x.liste), None) if erster is not None else None
            if neu is not None:
                self.baum.setCurrentItem(neu.it)
            ziel = [z for z in self.zeilen if indizes & set(z.liste)]
        return umgestellt, ziel

    def _art_bereitstellen(self, ziel, art):
        """A-2026-007 P1c (Konzept 3.2, B04/B10): für Teile der Zeilen ziel ohne Messung in der Art art die Messung
        besorgen – nachmessen (step.art_weg: Normteil laut Name, alte Messung; nur mit self.nachmessen) bzw. Näherung
        aus dem Hüllquader (Dreh-/Frästeil). Ergebnis: Zahl der Teile, die jetzt eine Messung dieser Art haben."""
        from . import step
        n, gemessen = 0, {}
        for z in ziel:
            for i in z.liste:
                weg = step.art_weg(self.messwerte[i], art)
                if weg == step.WEG_NACHMESSEN and self._nachmessen_teil(i, gemessen):
                    weg = step.art_weg(self.messwerte[i], art)
                    n += weg is None
                if weg == step.WEG_NAEHERUNG and step.art_naeherung(self.messwerte[i]):
                    n += 1
        return n

    def _nachmessen_teil(self, i, gemessen=None):
        """Teil Nr. i aus der STEP-Datei neu messen (self.nachmessen) und einsetzen; gleiche Datei und gleicher Körper
        nur einmal (gemessen = Merker). True, wenn eingesetzt; sonst bleibt das Teil, wie es war (Meldung)."""
        from . import step
        m = self.messwerte[i]
        if self.nachmessen is None or not m.get("_pfad"):
            return False
        schl = (m.get("_pfad"), str(m.get("koerper")))
        if gemessen is not None and schl in gemessen:
            neu = gemessen[schl]
        else:
            try:
                neu = self.nachmessen(m)
            except Exception as e:      # noqa: BLE001 – Nachmessung ist ein Angebot, nie den Prüfdialog stören
                __import__("logging").getLogger(__name__).warning("Nachmessung fehlgeschlagen: %s", e)
                neu = None
            if gemessen is not None:
                gemessen[schl] = neu
        if not neu or neu.get("fehler"):
            m["_nachgemessen"] = "fehlgeschlagen"     # nicht immer wieder versuchen
            text = (f"{m.get('artikel') or m.get('bauteil')}: Nachmessung aus der STEP-Datei nicht möglich"
                    + (f" ({neu.get('fehler')})" if neu else "") + ". Das Teil bleibt, wie es war.")
            self.nachmess_meldungen = getattr(self, "nachmess_meldungen", []) + [text]
            if self.isVisible():
                QMessageBox.information(self, "Nachmessung", text)
            return False
        self.messwerte[i] = step.nachgemessen_einsetzen(m, neu)
        return True

    def zusatz_setzen(self, name, zeilen=None):
        """Zusatzarbeit name an die Teile der Zeilen (Vorgabe: alle) hängen; None = ihre Zusatzarbeiten entfernen."""
        for z in self.zeilen if zeilen is None else zeilen:
            for i in z.liste:
                m = self.messwerte[i]
                m["_zusatz"] = [n for n in m.get("_zusatz") or () if n != name] + [name] if name else []
            self._zusatz_text(z)

    def _zusatz_text(self, z):
        namen = self.messwerte[z.liste[0]].get("_zusatz") or []
        z.it.setText(self.SP_ZUSATZ, ", ".join(namen))
        z.it.setToolTip(self.SP_ZUSATZ, "Zusatzarbeiten für dieses Teil (Rechtsklick: entfernen)" if namen else "")

    def _mail_haken_gesetzt(self, feld, an):
        """KI-001: Häkchen eines Mail-Werts gesetzt/entfernt: Anfrage-Nr. ins Feld bzw. leer, Werkstoff aus der Mail
        bzw. die Vorgabe in alle Teile, die noch den bisherigen Werkstoff haben; die Lieferzeit gilt nach OK."""
        w = self._mail_werte.get(feld) or {}
        if feld == "anfrage_nr" and self.referenz is not None:
            if an:
                self.referenz.setText(str(w.get("wert") or ""))
            elif self.referenz.text().strip() == str(w.get("wert") or ""):
                self.referenz.setText("")
        elif feld == "werkstoff":
            alt, neu = self.werkstoff, (w.get("wert") if an else w.get("vorgabe"))
            if neu == alt:
                return
            self.werte_schreiben()
            for m in self.messwerte:
                if m.get("_werkstoff", alt) == alt and not m.get("_blech_artikel"):
                    m["_werkstoff"] = neu
            self.werkstoff = self._ws_start = neu
            self._baum_fuellen()
            self.datei_waehlen(self.datei_nr)
            self.werte_schreiben()

    def mail_abgewaehlt(self):
        """Felder der Mail-Werte ohne Häkchen (KI-001)."""
        return {f for f, cb in self.mail_haken.items() if not cb.isChecked()}

    def referenz_text(self):
        """Anfrage-Nr. des Kunden aus dem Feld oben (V5), None = kein Feld bzw. leer."""
        return (self.referenz.text().strip() or None) if self.referenz is not None else None

    def _blech_richtwerte(self, m):
        """Gewicht und Richtpreis eines Blechs aus den STEP-Daten (Patrick 03.11.2026), z. B. ', 2,81 kg, Richtpreis
        5,70 €/St'; '' ohne Werkstoff oder Daten."""
        from . import rechnen, step
        b, wst = step.blech(m), m.get("_werkstoff")
        if not b or not wst or not self.blech_daten:
            return ""
        g = step.blech_gewicht(b, wst, self.k, self.blech_werkstoffe)
        try:
            rp = step.blech_richtpreis(b, wst, self.blech_daten, m.get("_stueck") or self.stueck)
        except (ValueError, TypeError, ZeroDivisionError):
            rp = None
        return "".join(t for t in ((f", {rechnen.zahl(g, 2)} kg" if g else ""),
                                   (f", Richtpreis {rechnen.zahl(rp, 2)} €/St" if rp else "")))

    def _blech_werkstoffe_fuellen(self, cb):
        """Blech-Werkstoffe (Einstellungen → Blech-Werkstoffe) nach Kategorie, davor leer = offen."""
        cb.addItem("")
        gruppen = {}
        for wid, z in sorted(self.blech_werkstoffe.items()):
            gruppen.setdefault(z.get("kategorie") or "", []).append(wid)
        for titel, ids in sorted(gruppen.items()):
            if titel:
                cb.addItem(f"— {titel} —")
                it = cb.model().item(cb.count() - 1)
                it.setEnabled(False)
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            cb.addItems(ids)

    def art_wechseln(self, index, rohr=False):
        """Art der Zeile mit dem Teil Nr. index umstellen (Flachstahl ↔ Blech, Profil ↔ Kantteil; rohr: offenes
        Rohr ↔ geschlossenes Rohr mit ergänzter Wand): alle gleichen Teile der Zeile bekommen die Messwerte der
        anderen Art; die Liste wird neu aufgebaut, die Eingaben der anderen Zeilen bleiben. Profil bzw. Zukaufartikel
        und Werkstoff werden für die neue Art neu vorbelegt (Blech: Werkstoff leer), die Stückzahl bleibt."""
        from . import step
        z = next(z for z in self.zeilen if index in z.liste)
        self.werte_schreiben()
        for i in z.liste:
            (step.rohr_wechseln if rohr else step.art_wechseln)(self.messwerte[i])
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        neu = next((x for x in self.zeilen if index in x.liste), None)
        if neu:
            self.baum.setCurrentItem(neu.it)
        return neu

    def art_gruppe_setzen(self, index, gruppe):
        """Zeile mit dem Teil Nr. index auf eine der drei Arten umstellen (Blech, Rohr/Profil, Dreh-/Frästeil,
        step.art_setzen): alle gleichen Teile der Zeile, Liste und 3D neu, Preis wird neu gerechnet; die Wahl wird
        gemerkt (beim nächsten Import gleiches Teil gleiche Art)."""
        from . import step
        z = next(z for z in self.zeilen if index in z.liste)
        self.werte_schreiben()
        self._art_bereitstellen([z], gruppe)
        for i in z.liste:
            step.art_setzen(self.messwerte[i], gruppe)
        self.art_merken = getattr(self, "art_merken", {})
        m = self.messwerte[index]
        if step.lern_kennung(m):
            self.art_merken[step.lern_kennung(m)] = gruppe
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        neu = next((x for x in self.zeilen if index in x.liste), None)
        if neu:
            self.baum.setCurrentItem(neu.it)
        return neu

    def art_gewaehlt(self, index, wahl):
        """Auswahl in der Spalte Art: 'alt' = andere Messung, 'zu' = offenes Rohr schließen bzw. wieder offen,
        'schalen' = Halbschalen mehrere je Rohrumfang bzw. eine je Rohr, 'offen_alt' = offenes Rohr als Kantteil bzw.
        die andere Art des offenen Teils, 'zurueck' = Nachtrag zurücknehmen, andere
        Profilform 'form:F' (Profil-ID zeigt die Profile dieser Form)."""
        if wahl == "alt":
            return self.art_wechseln(index)
        if wahl == "zu":
            return self.art_wechseln(index, rohr=True)
        if wahl == "schalen":
            return self.schalen_wechseln(index)
        if wahl == "offen_alt":     # offenes Rohr als Kantteil (bzw. die andere Art des offenen Teils)
            self.art_wechseln(index, rohr=True)
            return self.art_wechseln(index)
        if wahl == "zurueck":
            return self.von_hand_zuruecknehmen(index)
        if isinstance(wahl, str) and wahl.startswith("gruppe:"):
            return self.art_gruppe_setzen(index, wahl[7:])
        if isinstance(wahl, str) and wahl.startswith("form:"):
            return self.form_setzen(index, wahl[5:])
        return None

    def schalen_wechseln(self, index):
        """Halbschalen der Zeile mit dem Teil Nr. index: mehrere je Rohrumfang (ganz freigeschnitten) ↔ eine je Rohr mit
        Ringen an den Enden (Patrick 25.10.2026, „Rundrohr alle a“). Die Eingaben der Zeile bleiben."""
        from . import step
        z = next(z for z in self.zeilen if index in z.liste)
        self.werte_schreiben()
        for i in z.liste:
            self.messwerte[i]["_schalen"] = not step.schalen_gewaehlt(self.messwerte[i])
        return self._neu_aufbauen(index)

    def _profile_der_form(self, cb, form):
        """Profil-ID-Auswahl auf die Profile einer Form beschränken (leer = alle)."""
        text = cb.currentText()
        cb.blockSignals(True)
        cb.clear()
        cb.addItems(sorted(pid for pid, p in self.k.profile.items() if not form or p.get("form") == form))
        cb.setCurrentText(text if text in self.k.profile and (not form or self.k.profile[text].get("form") == form)
                          else "")
        cb.blockSignals(False)

    def _profil_warnung(self, it, m, profil, hinweis, vorschlag):
        """Hinweis der Zeile mit der WARNUNG step.profil_abweichung, wenn ein anderes Profil als das gemessene gewählt
        ist und der Querschnitt davon abweicht; die Enden werden beim Übernehmen für das Profil neu gerechnet."""
        from . import step
        profil = (profil or "").strip()
        warnung = step.profil_abweichung(m, self.k.profile.get(profil)) if profil and profil != vorschlag else None
        regel = m.get("_profil_regel") and profil == m.get("_profil")      # C3: Regel des Kunden zuerst nennen
        it.setText(self.SP_HINWEIS, "; ".join(filter(None, [hinweis, warnung] if regel else [warnung, hinweis])))
        it.setToolTip(self.SP_HINWEIS, (warnung + ". Beim Übernehmen werden Anfangs- und Endschnitt mit der gemessenen "
                                        "Form für das gewählte Profil neu gerechnet, Innenkonturen bleiben gemessen.")
                      if warnung else "")
        if warnung:
            it.setBackground(self.SP_HINWEIS, QBrush(stil.farbe("#FFD966")))
        elif m.get("pruefstatus") != "prüfen":
            it.setBackground(self.SP_HINWEIS, QBrush())

    def form_setzen(self, index, form):
        """Andere Profilform für die Zeile mit dem Teil Nr. index (Messwerte bleiben, nur die Form): die Liste wird
        neu aufgebaut, Profil-ID = passendes Profil der Stammdaten in der neuen Form, sonst leer."""
        from . import step
        z = next(z for z in self.zeilen if index in z.liste)
        self.werte_schreiben()
        for i in z.liste:
            m = self.messwerte[i]
            m.setdefault("_form_gemessen", m.get("profilform"))
            m["profilform"] = form
            m["_profil"] = step.finde_profil(m, self.k.profile)
            m["_uebernehmen"] = True
        return self._neu_aufbauen(index)

    def von_hand(self, index, form, profil_id):
        """Nicht übernehmbares Teil Nr. index (und alle gleichen der Datei, siehe Hüllmaß) von Hand als Rohr/Profil
        nachtragen; gibt die neue Zeile zurück oder None (keine Profilform gewählt)."""
        from . import step
        if not form or step.noch_in_messung(self.messwerte[index]):
            return None
        self.werte_schreiben()
        m = self.messwerte[index]
        masse = lambda x: sorted(float(v) for v in x.get("huelle", "").split("|") if v)
        gleiche = [i for g in self.fehler_gruppen.values() for i in (g.child(n).data(1, Qt.UserRole)
                                                                     for n in range(g.childCount()))
                   if self.messwerte[i].get("datei") == m.get("datei") and hat_huelle(self.messwerte[i])
                   and all(abs(a - b) <= 0.2 for a, b in zip(masse(self.messwerte[i]), masse(m)))
                   and not step.noch_in_messung(self.messwerte[i])]
        if not step.von_hand(m, form, profil_id, self.k.profile):
            return None
        for i in gleiche:           # gleiche nicht übernehmbare Körper der Datei (gleiches Hüllmaß) ebenso
            if i != index:
                step.von_hand(self.messwerte[i], form, profil_id, self.k.profile)
        return self._neu_aufbauen(index)

    def von_hand_zuruecknehmen(self, index):
        from . import step
        z = next(z for z in self.zeilen if index in z.liste)
        self.werte_schreiben()
        for i in z.liste:
            step.von_hand_zuruecknehmen(self.messwerte[i])
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        return None

    def _neu_aufbauen(self, index):
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        neu = next((x for x in self.zeilen if index in x.liste), None)
        if neu:
            self.baum.setCurrentItem(neu.it)
        return neu

    def anbau_weglassen_setzen(self, an):
        """Option 'Anbauteile nicht ins Angebot übernehmen': Häkchen der angeschweißten Körper ab- bzw. wieder
        anwählen (wie ohne Option vorbelegt); die Eingaben der anderen Zeilen bleiben."""
        from . import step
        self.werte_schreiben()
        self.anbau_weglassen = bool(an)
        for i in self.anbau_von:
            m = self.messwerte[i]
            m["_anbau_weglassen"] = self.anbau_weglassen
            m.pop("_uebernehmen", None)
            if not self.anbau_weglassen and step.blech(m) is None:
                m["_uebernehmen"] = step.gewaehlt(m)
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)

    def _doppelklick(self, it, spalte):
        z = self._zeile(it)
        if z and spalte == 0:           # Artikelnummer ändern (gilt für alle gleichen Teile der Zeile)
            self.artikel_bearbeiten(it)
        elif z and spalte == self.SP_ANBAU and it.text(self.SP_ANBAU):
            self.anbau_pruefen(z.liste[0])

    def artikel_bearbeiten(self, it):
        """Artikelnummer der Zeile it in der Liste bearbeiten (Doppelklick, F2, Rechtsklick)."""
        if self._zeile(it) is None:
            return False
        alt = it.flags()        # S3: Zeilen mit Auswahlzellen sind schon bearbeitbar (nur über ZellDelegat)
        it.setFlags(alt | Qt.ItemIsEditable)
        self.baum.editItem(it, 0)
        it.setFlags(alt)
        return True

    def _zukauf_haken(self, datei, an):
        """„als Schweißbaugruppe“ umgeschaltet: die Zukaufteile der Datei (Bleche, Vollmaterial, Dreh-/Frästeile)
        folgen (an = angehakt), außer ihr Häkchen wurde von Hand gesetzt oder es ist ein Normteil."""
        if not hasattr(self, "zeilen"):
            return
        alt = self.baum.blockSignals(True)
        try:
            for z in self.zeilen:
                if z.datei != datei or not z.blech or z.haken_hand:
                    continue
                if any(self.messwerte[i].get("_normteil") for i in z.liste):
                    continue
                z.it.setCheckState(0, Qt.Checked if an else Qt.Unchecked)
                z.haken_letzt = z.it.checkState(0)
        finally:
            self.baum.blockSignals(alt)
        self._vor_uhr.start()

    # ---- Zukaufteile (Paket 1, Patrick 12.11.2026): Liste, per Klick ins Angebot, Vorschläge annehmen ----
    def zukaufteil_zeilen(self):
        """Zeilen der Zukaufteil-Liste (zukaufteile.liste) je Zeile gleicher Teile dieses Dialogs."""
        from . import zukaufteile
        an = {i: z.it.checkState(0) == Qt.Checked for z in self.zeilen for i in z.liste}
        return zukaufteile.liste(self.messwerte, [z.liste for z in self.zeilen], lambda i: an.get(i, False))

    def _zukauf_knopf_zeigen(self):
        if not hasattr(self, "zk_knopf"):
            return
        zeilen = self.zukaufteil_zeilen() if hasattr(self, "zeilen") else []
        n = sum(z["anzahl"] for z in zeilen if z["status"] != "Vorschlag")
        v = sum(z["anzahl"] for z in zeilen if z["status"] == "Vorschlag")
        self.zk_knopf.setText("Zukaufteile …" if not zeilen else
                              f"Zukaufteile ({n}" + (f" + {v} " + ("Vorschlag" if v == 1 else "Vorschläge") if v else "") + ") …")
        # Supportpaket 04.12.2026: beim Aufbau steckt die Zeile noch in keinem Fenster – setVisible(True) zeigte Knopf
        # und Filter kurz als eigene Fenster (geister.py); sichtbar() blendet sie erst im Fenster ein
        from . import geister
        geister.sichtbar(self.zk_knopf, bool(zeilen))
        geister.sichtbar(self.zk_filter, bool(zeilen) and bool(self.baugruppen))

    def zukauf_setzen(self, indizes, an):
        """Zukaufteile (Zeilen mit diesen Messwert-Indizes) per Klick ins Angebot (an) bzw. wieder heraus. Ein
        Vorschlag wird dabei angenommen (das Teil wird Zukaufteil). Ergebnis: Anzahl geänderter Zeilen."""
        from . import zukaufteile
        indizes, n, neu = set(indizes), 0, False
        for z in self.zeilen:
            if not indizes & set(z.liste):
                continue
            if an and not self.messwerte[z.liste[0]].get("_normteil"):
                for i in z.liste:
                    zukaufteile.annehmen(self.messwerte[i])
                neu = True
            z.it.setCheckState(0, Qt.Checked if an else Qt.Unchecked)
            z.haken_hand = True
            n += 1
        if neu:     # Hinweise und Gruppen neu aufbauen; die Eingaben stehen in den Messwerten
            self.werte_schreiben()
            self._baum_fuellen()
            self.datei_waehlen(self.datei_nr)
            for z in self.zeilen:
                if indizes & set(z.liste):
                    z.haken_hand = True
        self._zukauf_knopf_zeigen()
        return n

    def zukauf_ablehnen(self, indizes):
        """Zukaufteile wieder Fertigungsteil (zukaufteile.ablehnen: von Hand angenommene und voll gemessene
        Normteile)."""
        from . import zukaufteile
        indizes = set(indizes)
        nach = self.nachmessen is not None
        treffer = [i for z in self.zeilen if indizes & set(z.liste) for i in z.liste
                   if zukaufteile.kann_fertigung(self.messwerte[i], nachmessen=nach)]
        if not treffer:
            return 0
        self.werte_schreiben()
        gemessen = {}
        for i in list(treffer):
            # A-2026-007 P1c (B04): Normteil laut Name, nur als Zukaufteil gemessen: erst nachmessen
            if zukaufteile.nur_als_zukauf_gemessen(self.messwerte[i]) and not self._nachmessen_teil(i, gemessen):
                treffer.remove(i)
                continue
            zukaufteile.ablehnen(self.messwerte[i])
            self.messwerte[i].pop("_uebernehmen", None)
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        self._zukauf_knopf_zeigen()
        return len(treffer)

    def importanalyse_zeigen(self, dialog=True):
        """Fenster Importanalyse (importanalyse_dialog); dialog=False: nur anlegen (Tests)."""
        from .importanalyse_dialog import ImportanalyseDialog
        d = ImportanalyseDialog(self, [m for m in self.messwerte if not m.get("_knick_von")], self.ampel_zahlen())
        if dialog:
            d.exec()
        return d

    def zukaufteile_zeigen(self, dialog=True):
        d = ZukaufteileDialog(self)
        if dialog:
            d.exec()
        return d

    def _artikel_geaendert(self, it, spalte):
        z = self._zeile(it)
        if z and spalte == 0 and z.blech and it.checkState(0) != getattr(z, "haken_letzt", it.checkState(0)):
            z.haken_hand = True         # nur ein geändertes Häkchen zählt als von Hand
        if z:
            z.haken_letzt = it.checkState(0)
        if z and spalte == 0 and it.text(0) != it.data(0, Qt.UserRole + 1):
            alt = self.baum.blockSignals(True)
            try:
                self.artikel_setzen(z, it.text(0))
            finally:
                self.baum.blockSignals(alt)
            self._vor_uhr.start()

    def artikel_setzen(self, z, text):
        """Artikelnummer der Zeile z von Hand (Prüfdialog: Doppelklick, F2 oder Rechtsklick): für alle gleichen
        Teile, bleibt beim Kundenwechsel (importprofil.anwenden) erhalten; leer = wieder die aus der STEP bestimmte
        Nummer. Danach werden doppelte Nummern neu markiert (artikel_pruefen)."""
        text = (text or "").strip()
        for i in z.liste:
            m = self.messwerte[i]
            if not text:
                if m.get("_artikel_hand"):
                    m["artikel"] = m.pop("_artikel_auto", m.get("artikel"))
                    m.pop("_artikel_hand", None)
            elif text != (m.get("artikel") or ""):
                if not m.get("_artikel_hand"):
                    m["_artikel_auto"] = m.get("artikel")
                m["artikel"], m["_artikel_hand"] = text, True
        m = self.messwerte[z.liste[0]]
        z.it.setText(0, m.get("artikel") or m.get("datei") or "")
        z.it.setData(0, Qt.UserRole + 1, z.it.text(0))
        self.artikel_pruefen()

    def artikel_doppelt(self):
        """{Zeile: Text} der Zeilen, deren Artikelnummer ein anderes Teil dieses Imports trägt (beim Übernehmen
        bekäme das zweite den Zusatz -2, step.eindeutige_artikel) bzw. die schon im Angebot steht."""
        je_nr = {}
        for z in self.zeilen:
            nr = str(self.messwerte[z.liste[0]].get("artikel") or "")
            if nr:
                je_nr.setdefault(nr, []).append(z)
        out = {}
        for nr, zs in je_nr.items():
            if len(zs) > 1:
                for z in zs:
                    dateien = sorted({str(x.datei) for x in zs if x is not z and x.datei})
                    out[id(z)] = (f"Artikelnummer „{nr}“ hat auch ein anderes Teil"
                                  + (f" ({', '.join(dateien)})" if dateien else "") + ": beim Übernehmen bekommen "
                                  "die weiteren Teile den Zusatz -2, -3 … Bitte eine eigene Nummer eintragen.", True)
            if nr in self.vorhandene_artikel:
                for z in zs:
                    out.setdefault(id(z), ("Artikelnummer steht schon im Angebot (Häkchen unten: trotzdem "
                                           "noch einmal eintragen, sonst übersprungen).", False))
        return out

    def artikel_pruefen(self):
        """Spalte Artikelnummer jeder Zeile nach dem Stand färben: rot = doppelt in diesem Import, gelb = unsicher
        bestimmt oder schon im Angebot; Tooltip mit Herkunft. Ergebnis: Anzahl doppelt vergebener Zeilen."""
        doppelt = self.artikel_doppelt()
        n = 0
        for z in self.zeilen:
            m = self.messwerte[z.liste[0]]
            herkunft = "von Hand geändert" if m.get("_artikel_hand") else m.get("_artikel_herkunft")
            tipp = [f"Artikelnummer aus: {herkunft}"] if herkunft else []
            if m.get("_revision"):      # 25.11.2026: Revision getrennt von der Artikelnummer (artikelnr)
                tipp.append(f"Revision: {m['_revision']} (wird an der Position gespeichert)")
            if m.get("_artikel_hand") and m.get("_artikel_auto"):
                tipp.append(f"Aus der STEP bestimmt: {m['_artikel_auto']} (Feld leeren = wieder diese)")
            farbe = None
            if m.get("_artikel_unsicher") and not m.get("_artikel_hand"):
                tipp.append("Unsicher – bitte prüfen.")
                farbe = stil.GELB_FLAECHE
            text, rot = doppelt.get(id(z), (None, False))
            if text:
                tipp.append(text)
                farbe = stil.ROT_FLAECHE if rot else farbe or stil.GELB_FLAECHE
                n += rot
            if m.get("pfad") and "/" in str(m["pfad"]) and m.get("pfad") != m.get("artikel"):
                tipp.append(f"In der Baugruppe: {m['pfad']}")
            tipp.append("Ändern: Doppelklick, F2 oder Rechtsklick → Artikelnummer ändern")
            alt = self.baum.blockSignals(True)
            try:
                z.it.setBackground(0, QBrush(stil.farbe(farbe)) if farbe else QBrush())
                z.it.setToolTip(0, "\n".join(tipp))
            finally:
                self.baum.blockSignals(alt)
        if hasattr(self, "doppelt_info"):
            self.doppelt_info.setText(f"{n} Teile haben dieselbe Artikelnummer wie ein anderes Teil (rot): beim "
                                      "Übernehmen bekommt das zweite den Zusatz -2 – bitte prüfen."
                                      if n else "")
            self.doppelt_info.setVisible(bool(n))
        return n

    def anbau_pruefen(self, index, dialog=False):
        """Dialog 'Anbauteile prüfen' für die Zeile mit dem Teil Nr. index; dialog=True: nur den Dialog zurückgeben
        (Tests, Bildschirmfotos), anbau_uebernehmen setzt dann sein Ergebnis."""
        from . import step
        from .anbau_dialog import AnbauDialog
        m = self.messwerte[index]
        d = AnbauDialog(self, m.get("anbauteile"), m.get("artikel") or m.get("datei") or "", _f(m, "gravur"),
                        step.ohne_trennung_text(m))
        if dialog:
            return d
        if d.exec() == QDialog.Accepted:
            return self.anbau_uebernehmen(index, d.ergebnis)
        return None

    def anbau_uebernehmen(self, index, ergebnis):
        """Ergebnis des Dialogs für alle gleichen Teile der Zeile übernehmen: neue Liste der Anbauteile (Gravur um
        den Unterschied; sind alle unsicheren entschieden, wird das Teil angehakt) oder 'ohne Trennung' (die Messung
        ohne Abtrennen gilt, wie ein Wechsel der Art). Gibt die neue Zeile zurück."""
        from . import anbau, step
        from .anbau_dialog import OHNE_TRENNUNG
        if ergebnis == OHNE_TRENNUNG:
            return self.art_wechseln(index)
        z = next(z for z in self.zeilen if index in z.liste)
        self.werte_schreiben()
        for i in z.liste:
            step.anbau_setzen(self.messwerte[i], ergebnis)
            if not anbau.offen(ergebnis) and not step.unsicher(self.messwerte[i]):
                self.messwerte[i]["_uebernehmen"] = True
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        neu = next((x for x in self.zeilen if index in x.liste), None)
        if neu:
            self.baum.setCurrentItem(neu.it)
        return neu

    def markierte_zeilen(self):
        """Markierte Zeilen der Liste, die Teile sind (keine Gruppen- oder Baugruppenköpfe)."""
        return [z for z in (self._zeile(it) for it in self.baum.selectedItems()) if z is not None]

    def _auswahl_zaehlen(self):
        """Auswahlleiste (S5): ab zwei markierten Teilen oder mit „Werte setzen …“ sichtbar, mit Zahl."""
        if hasattr(self, "auswahl"):
            self.auswahl.setzen(len(self.markierte_zeilen()))

    def _auswahl_aufheben(self):
        self.werte_knopf.setChecked(False)
        self.baum.clearSelection()
        self._auswahl_zaehlen()

    def alle_waehlen(self, an):
        for z in self.zeilen:
            z.it.setCheckState(0, Qt.Checked if an else Qt.Unchecked)

    def zeile_setzen(self, artikel, uebernehmen=None, profil=None, werkstoff=None, stueck=None):
        """Werte einer Zeile ohne Maus setzen (Tests, Bildschirmfotos). stueck = Wert der Spalte (bei einem Satz
        Stück je Satz)."""
        for z in self.zeilen:
            if z.it.text(0) == artikel:
                if uebernehmen is not None:
                    z.it.setCheckState(0, Qt.Checked if uebernehmen else Qt.Unchecked)
                if profil is not None:
                    z.pr.setCurrentText(profil)
                if werkstoff is not None:
                    z.ws.setCurrentText(werkstoff)
                if stueck is not None:
                    z.sp.setValue(stueck)
                return z
        raise KeyError(artikel)

    def werte_schreiben(self):
        """Gewählte Werte in die Messwerte schreiben (_uebernehmen, _profil, _werkstoff, _stueck; bei einem Satz
        _saetze = Sätze, _stueck = Sätze, _je_satz = Stück je Satz)."""
        from . import step
        for z in self.zeilen:
            if z.it.text(0).strip() and z.it.text(0) != z.it.data(0, Qt.UserRole + 1):
                self.artikel_setzen(z, z.it.text(0))
            profil = z.pr.currentText().strip()
            saetze = self.saetze.get(z.datei) if z.datei in self.mehrteilig else 0
            for i in z.liste:
                m = self.messwerte[i]
                if not _modell.werte_eintragen(          # S1: Regeln in step_pruef_modell (ohne Qt)
                        m, uebernehmen=z.it.checkState(0) == Qt.Checked, d3=self.d3.isChecked(),
                        anbau_weglassen=self.anbau_weglassen, werkstoff=z.ws.currentText(), saetze=saetze,
                        baugruppe=self.baugruppe.get(z.datei), ziel=self.bg_ziel.get(z.datei),
                        je_satz=z.werte["satz"] or len(z.liste), einzeln=z.werte["einzeln"], blech=z.blech,
                        blech_artikel=z.pr.currentData() if z.blech else None):
                    continue
                step.profil_regel_verlassen(m, profil or z.vorschlag, self.k.profile)    # Regel zurückgestellt
                if profil and profil != z.vorschlag:
                    m["_profil"] = profil
                else:
                    m.pop("_profil", None)
        return self.messwerte

    def _art_start_ergaenzen(self):
        """Neu hinzugekommene Teile (aufgeteilt, nachgemessen): ihre gemessene Art gilt als Ausgang (N5)."""
        from . import art_korrekturen, step
        for schl, v in art_korrekturen.start_merken([m for m in self.messwerte
                                                     if not step.noch_in_messung(m)]).items():
            self._art_start.setdefault(schl, v)

    def _nachmessung_offen(self):
        from . import step
        return [i for i, m in enumerate(self.messwerte) if step.noch_in_messung(m)]

    def nachmessung_pruefen(self):
        """Uhr (N4): ist die Messung der langsamen Teile fertig, ihre Messwerte einsetzen. Ergebnis: Anzahl."""
        offen = self._nachmessung_offen() if self.nachmessung is not None else []
        if not offen:
            self.nachmess_info.setVisible(False)
            if hasattr(self, "_nach_uhr"):
                self._nach_uhr.stop()
            return 0
        if self.nachmessung.laeuft():
            namen = ", ".join(str(self.messwerte[i].get("artikel")) for i in offen[:3])
            self.nachmess_info.setText(f"{len(offen)} langsame(s) Teil(e) werden noch gemessen ({namen}"
                                       f"{' …' if len(offen) > 3 else ''}) – sie erscheinen von selbst in der Liste")
            self.nachmess_info.setVisible(True)
            return 0
        from . import nachmessung
        self.werte_schreiben()
        n = nachmessung.einsetzen(self.messwerte, self.nachmessung.messwerte())
        self._art_start_ergaenzen()
        if hasattr(self, "_nach_uhr"):
            self._nach_uhr.stop()
        if n:
            self._baum_fuellen()
            self.datei_waehlen(self.datei_nr)
        rest = len(self._nachmessung_offen())
        self.nachmess_info.setText(f"{n} langsame(s) Teil(e) nachgemessen und eingesetzt"
                                   + (f"; {rest} nicht messbar (Messung abgebrochen)" if rest else ""))
        self.nachmess_info.setVisible(True)
        return n

    def showEvent(self, e):
        super().showEvent(e)
        if self.nachmessung is not None and not hasattr(self, "_nach_uhr"):
            self._nach_uhr = QTimer(self)
            self._nach_uhr.timeout.connect(self.nachmessung_pruefen)
            self._nach_uhr.start(1000)
            self.nachmessung_pruefen()

    def _ohne_langsame_fragen(self, namen):
        """Warten abgebrochen: True = ohne die langsamen Teile übernehmen (sie fehlen im Angebot), False = zurück
        zur Liste, die Messung läuft weiter. Tests setzen self.ohne_langsame (True/False) statt der Frage."""
        if getattr(self, "ohne_langsame", None) is not None:
            return bool(self.ohne_langsame)
        liste = "\n".join(f"• {n}" for n in namen[:8]) + ("\n• …" if len(namen) > 8 else "")
        box = QMessageBox(QMessageBox.Question, "STEP-Import",
                          f"{len(namen)} Teil(e) sind noch nicht fertig gemessen:\n{liste}\n\nIhre Bohrungen und "
                          "Konturen fehlen noch. Halbfertig übernimmt das Programm sie nicht.", parent=self)
        ohne = box.addButton("Ohne diese Teile übernehmen", QMessageBox.DestructiveRole)
        zurueck = box.addButton("Zurück zur Liste (weiter messen)", QMessageBox.RejectRole)
        box.setDefaultButton(zurueck)
        box.setEscapeButton(zurueck)
        box.exec()
        return box.clickedButton() is ohne

    def accept(self):
        from . import step
        offen = self._nachmessung_offen() if self.nachmessung is not None else []
        if offen and self.nachmessung.laeuft():          # N4: auf die langsamen Teile warten
            namen = [str(self.messwerte[i].get("artikel") or "") for i in offen]
            if not self.nachmessung.warten(self, len(offen), namen) and not self._ohne_langsame_fragen(namen):
                return          # zurück zur Liste: nichts übernommen, die Messung läuft weiter
        if offen:
            self.nachmessung_pruefen()
        # Fehler 24.11.2026: nie halbfertige Teile (Platzhalter, auch von Hand nachgetragene) übernehmen
        self.werte_schreiben()
        self.nicht_gemessen = step.ohne_nachmessung(self.messwerte) if self.nachmessung is not None else []
        if self.nicht_gemessen:         # Liste neu, sonst setzte die alte Zeile das Häkchen wieder
            self._baum_fuellen()
            self.werte_schreiben()
        if not self._widersprueche_gesehen():
            return
        k = self.korrekturen()
        self.lernen_werte = k if k and self.lernen_haken.isChecked() else None
        from . import art_korrekturen
        self.art_korrekturen = art_korrekturen.korrekturen(self._art_start, self.messwerte)
        super().accept()

    def _widersprueche_gesehen(self):
        """A-2026-006 P5 (F5: einmal bestätigen, nicht blockieren): Stehen bei angehakten Teilen noch Widersprüche
        (Stückzahl, Werkstoff, Revision), übernimmt das erste „Übernehmen“ nicht, sondern nennt sie oben rot und
        filtert die Liste darauf; das zweite „Übernehmen“ (oder „Passt“ je Teil) bestätigt sie. True = übernehmen."""
        from . import anfrage_befund
        offen = anfrage_befund.offene_widersprueche(self.messwerte)
        if not offen or self.widerspruch_bestaetigt:
            self._widerspruch_hinweis = ""
            return True
        self.widerspruch_bestaetigt = True
        self.pdf_danach = self.fertig_danach = False        # erst nach dem Bestätigen wieder wählen
        liste = "; ".join(f"{t} {f}: {x}" for t, f, x in offen[:3]) + (f"; +{len(offen) - 3} weitere"
                                                                       if len(offen) > 3 else "")
        self._widerspruch_hinweis = (f"{len(offen)} Widerspruch offen" if len(offen) == 1 else
                                     f"{len(offen)} Widersprüche offen") + \
            f" ({liste}) – bitte prüfen; erneut „Übernehmen“ übernimmt sie so."
        self.befund_filter.setCurrentText("Widerspruch")
        self._ampel_zeigen()
        return False

    def korrekturen(self):
        """Korrekturen, die sich als Importprofil des Kunden merken lassen (B8), oder {}."""
        if not self.lernen or not self.kundennr or not hasattr(self, "_start"):
            return {}
        from . import importprofil
        return importprofil.korrekturen(self.messwerte, self._start, self.werkstoff, self._anbau_start
                                        if self.anbau_von else None, self.anbau_weg.isChecked(),
                                        zusatz_vorgabe=self.zusatz_vorgabe)

    def mit_pdf(self):
        """Übernehmen und danach gleich das Angebots-PDF (B1)."""
        self.pdf_danach = True
        self.accept()

    def mit_fertigstellen(self):
        """Übernehmen und das Angebot fertigstellen (Paket D, E1)."""
        self.fertig_danach = True
        self.accept()

    def neue_profile_anlegen(self):
        return self.profile_haken.isChecked()

    def doppelte_eintragen(self):
        return self.doppelt_haken.isChecked()

    def vorpruefung_zeigen(self):
        """Häkchen für fehlende Profile und schon vorhandene Artikel nach dem aktuellen Stand der Auswahl."""
        if getattr(self, "_vor_laeuft", False):
            return
        self._vor_laeuft = True
        try:
            self.werte_schreiben()
            fehlend, doppelt = self.vorpruefung() if self.vorpruefung is not None else ([], 0)
            korr = self.korrekturen()
        finally:
            self._vor_laeuft = False
        from . import importprofil
        self.lernen_haken.setText(f"Für Kunde {self.kundennr} merken (Importprofil): "
                                  + importprofil.korrekturen_text(korr))
        self.lernen_haken.setVisible(bool(korr))
        self.profile_haken.setText("Fehlende Profile aus den Messwerten anlegen (bitte danach prüfen): "
                                   + ", ".join(fehlend[:8]) + (" …" if len(fehlend) > 8 else ""))
        self.profile_haken.setVisible(bool(fehlend))
        self.doppelt_haken.setText(f"{doppelt} Artikel stehen schon im Angebot – trotzdem noch einmal eintragen")
        self.doppelt_haken.setVisible(bool(doppelt))
        self.vor_zeile.setVisible(bool(fehlend or doppelt or korr))
        self.fuss_zeigen()
        return fehlend, doppelt

    def fuss_zeigen(self):
        """Zusammenfassung im Fuß nach den eingetragenen Werten (S6)."""
        self.fuss_text.setText(_modell.fuss_text(_modell.fuss_zahlen(self.messwerte)))

    def _kunde_setzen(self):
        """Kunde gewechselt: Importprofil des Kunden anwenden (Benennung, Normteile, Werkstoff-Vorgabe) und die Liste
        neu aufbauen; eigene Eingaben bleiben, nur der Werkstoff der alten Vorgabe wird ersetzt."""
        neu = self.kunde_wahl.currentData()
        if neu is None or str(neu) == str(self.kundennr or ""):
            return
        self.kundennr = neu
        if self.kunde_gewechselt is None:
            return
        # Häkchen wie beim Öffnen (Vorgabe: Normteile, unsichere Teile) folgen dem neuen Importprofil; nur selbst
        # geänderte bleiben
        self.werte_schreiben()
        for m, v in zip(self.messwerte, self._start):
            if m.get("_uebernehmen") == v:
                m.pop("_uebernehmen", None)
        alt_ws = self.werkstoff
        ws = self.kunde_gewechselt(neu)
        if isinstance(ws, tuple):       # (Werkstoff, Zusatzarbeiten des neuen Importprofils)
            ws, self.zusatz_vorgabe = ws[0], list(ws[1] or ())
        if ws != alt_ws:
            for m in self.messwerte:
                if m.get("_werkstoff", alt_ws) == alt_ws and not m.get("_blech_artikel"):
                    m["_werkstoff"] = ws
            self.werkstoff = ws
        self._baum_fuellen()
        self.datei_waehlen(self.datei_nr)
        self.werte_schreiben()
        self._start = [m.get("_uebernehmen") for m in self.messwerte]   # Vorgabe des neuen Kunden (B8 lernt dazu)
        self._ws_start = self.werkstoff
        self.vorpruefung_zeigen()


class ZukaufteileDialog(_Mit3D):
    """Liste der Zukaufteile eines STEP-Imports (Paket 1, Patrick 12.11.2026): gleiche Teile zusammengefasst, mit
    Kategorie, Norm, Größe, Grund der Erkennung und Status. Häkchen = per Klick als Position ins Angebot; ein
    Vorschlag (nur nach der Form) wird mit dem Häkchen angenommen. Filter nach Kategorie und Status."""
    SPALTEN = ("Ins Angebot", "Anzahl", "Bezeichnung", "Kategorie", "Norm", "Größe", "Erkennung", "Grund", "Datei")

    STATUS = (("Alle", "Alle"), ("ins Angebot", "✓ Ins Angebot"), ("nicht übernommen", "Nicht übernommen"),
              ("Vorschlag", "! Vorschlag"))

    def __init__(self, parent):
        from . import bausteine, step_neben
        super().__init__(parent, "Zukaufteile aus der STEP-Datei", self.SPALTEN,
                         "Häkchen = als Zukaufteil-Position ins Angebot. Ein Vorschlag stammt nur aus der Form und "
                         "bleibt Fertigungsteil, bis du ihn anhakst.")
        self.kopf.untertitel.setToolTip(
            "Häkchen = als Zukaufteil-Position ins Angebot (Preis aus der Normteil-Liste, Zukaufartikel der Kategorie "
            "Normteile; ohne Preis gelb „EK fehlt“). Ein Vorschlag stammt nur aus der Form und bleibt Fertigungsteil, "
            "bis du ihn anhakst. Eine Norm steht nur da, wenn sie im Bauteilnamen steht. Was du annimmst oder mit "
            "„Doch Fertigungsteil“ zurücknimmst, gilt beim nächsten Import für Teile mit gleichem Namen und gleicher "
            "Geometrie (Lernzentrale).")
        self.pd = parent
        self.zeilen, self._fuellt = [], False
        kopf = QHBoxLayout()
        self.status = bausteine.statusfilter(self.STATUS, lambda _k: self._filtern())
        self.status.setToolTip("Klick zeigt nur Zukaufteile mit diesem Status")
        kopf.addWidget(self.status, 1)
        self.kategorie = QComboBox()
        self.kategorie.setToolTip("Nur Zukaufteile dieser Kategorie zeigen")
        self.kategorie.currentIndexChanged.connect(lambda *_: self._filtern())
        kopf.addWidget(QLabel("Kategorie:"))
        kopf.addWidget(self.kategorie)
        self.info = QLabel()
        self.info.setObjectName("nebentext")
        kopf.addWidget(self.info)
        self.lay.insertLayout(1, kopf)
        knoepfe = []
        for text, an, tipp in (("Alle ins Angebot", True, "Alle gezeigten Zukaufteile als Positionen übernehmen "
                                                         "(Vorschläge werden nicht angenommen)"),
                               ("Keine", False, "Alle gezeigten Zukaufteile nicht übernehmen")):
            b = bausteine.knopf(text, klick=lambda _=False, an=an: self.alle_setzen(an))
            b.setToolTip(tipp)
            knoepfe.append(b)
        self.zurueck_knopf = bausteine.knopf("Doch Fertigungsteil", klick=lambda: self.ablehnen())
        self.zurueck_knopf.setToolTip("Die Teile der gewählten Zeile werden Fertigungsteile (wie gemessen); beim "
                                      "nächsten Import gilt das für Teile mit gleichem Namen und gleicher Geometrie.")
        self.sammel_knoepfe = list(knoepfe)
        knoepfe.append(self.zurueck_knopf)
        self.fuss = step_neben.fuss(knoepfe, schliessen=self.accept)
        self.lay.addWidget(self.fuss)
        self.resize(1500, 760)
        self.teiler.setSizes([900, 600])
        self.liste.setTextElideMode(Qt.ElideMiddle)
        self.liste.itemChanged.connect(self._geaendert)
        self.laden()

    def status_setzen(self, status):
        """Statusfilter wählen ("Alle", "ins Angebot", "nicht übernommen", "Vorschlag") und Liste filtern."""
        self.status.waehlen(status)
        self._filtern()

    def laden(self, behalten=None):
        """Liste aus dem Prüfdialog neu lesen; behalten = Indizes der Zeile, die gewählt bleibt."""
        self._fuellt = True
        try:
            self.zeilen = self.pd.zukaufteil_zeilen()
            kat = self.kategorie.currentText()
            self.kategorie.blockSignals(True)
            self.kategorie.clear()
            self.kategorie.addItems(["Alle"] + sorted({z["kategorie"] for z in self.zeilen}))
            self.kategorie.setCurrentIndex(max(0, self.kategorie.findText(kat)))
            self.kategorie.blockSignals(False)
            self.liste.setRowCount(len(self.zeilen))
            for r, z in enumerate(self.zeilen):
                haken = QTableWidgetItem()
                haken.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                haken.setCheckState(Qt.Checked if z["status"] == "ins Angebot" else Qt.Unchecked)
                haken.setText(z["status"])
                self.liste.setItem(r, 0, haken)
                groesse = z["groesse"] + (" (gemessen)" if z["groesse"] and z["groesse_quelle"] == "gemessen" else "")
                for c, w in enumerate((z["anzahl"], z["bezeichnung"], z["kategorie"], z["norm"], groesse,
                                       z["vertrauen"], z["grund"], Path(z["datei"] or "").name), 1):
                    it = QTableWidgetItem(str(w))
                    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    if c == 1:
                        it.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
                    if z["status"] == "Vorschlag":
                        it.setForeground(QBrush(stil.farbe(design.GELB_TEXT)))
                    self.liste.setItem(r, c, it)
            self.liste.resizeColumnsToContents()
            for c, breit in ((2, 280), (7, 330)):       # lange Namen und Gründe: ganz im Tooltip
                self.liste.setColumnWidth(c, min(self.liste.columnWidth(c), breit))
                for r in range(self.liste.rowCount()):
                    self.liste.item(r, c).setToolTip(self.liste.item(r, c).text())
        finally:
            self._fuellt = False
        self._filtern()
        if behalten:
            r = next((r for r, z in enumerate(self.zeilen) if set(behalten) & set(z["indizes"])), -1)
            if r >= 0:
                self.liste.selectRow(r)
        elif self.zeilen and self.liste.currentRow() < 0:
            self.liste.selectRow(next((r for r in range(len(self.zeilen)) if not self.liste.isRowHidden(r)), 0))

    def _filtern(self):
        kat, st = self.kategorie.currentText(), self.status.gewaehlt() or "Alle"
        n = teile = 0
        for r, z in enumerate(self.zeilen):
            weg = (kat not in ("", "Alle") and z["kategorie"] != kat) or (st != "Alle" and z["status"] != st)
            self.liste.setRowHidden(r, weg)
            if not weg:
                n, teile = n + 1, teile + z["anzahl"]
        self.info.setText(f"{n} Zeile{'n' if n != 1 else ''}, {teile} Teil{'e' if teile != 1 else ''}")
        je = {}
        for z in self.zeilen:
            je[z["status"]] = je.get(z["status"], 0) + 1
        self.status.zahl("Alle", len(self.zeilen))
        for key, _text in self.STATUS[1:]:
            self.status.zahl(key, je.get(key, 0))
            self.status.zeigen(key, je.get(key, 0) or key == st)
        self.status.setVisible(bool(self.zeilen))
        self.kategorie.setEnabled(bool(self.zeilen))
        for b in self.sammel_knoepfe:
            b.setEnabled(bool(n))
        if not self.zeilen:
            self.zurueck_knopf.setEnabled(False)
            self.stapel.leer("In diesem Import gibt es keine Zukaufteile.\nNormteile wie Schrauben, Muttern, Scheiben "
                             "oder Stifte erkennt das Programm am Bauteilnamen und an der Form.")
        elif not n:
            self.stapel.leer("Keine Zukaufteile für diesen Filter.", "Filter zurücksetzen", self.filter_zuruecksetzen)
        else:
            self.stapel.liste()

    def filter_zuruecksetzen(self):
        self.kategorie.blockSignals(True)
        self.kategorie.setCurrentIndex(0)
        self.kategorie.blockSignals(False)
        self.status_setzen("Alle")

    def sichtbare(self):
        return [z for r, z in enumerate(self.zeilen) if not self.liste.isRowHidden(r)]

    def _geaendert(self, it):
        if self._fuellt or it.column() != 0 or not 0 <= it.row() < len(self.zeilen):
            return
        self.setzen(it.row(), it.checkState() == Qt.Checked)

    def setzen(self, r, an):
        """Zeile r ins Angebot (an) bzw. heraus; ein Vorschlag wird mit an angenommen."""
        z = self.zeilen[r]
        self.pd.zukauf_setzen(z["indizes"], an)
        self.laden(z["indizes"])

    def alle_setzen(self, an):
        ind = [i for z in self.sichtbare() if z["status"] != "Vorschlag" for i in z["indizes"]]
        self.pd.zukauf_setzen(ind, an)
        self.laden()

    def ablehnen(self, r=None):
        r = self.liste.currentRow() if r is None else r
        if 0 <= r < len(self.zeilen):
            ind = self.zeilen[r]["indizes"]
            if self.pd.zukauf_ablehnen(ind):
                self.laden(ind)

    def _zeigen(self, r):
        if not 0 <= r < len(self.zeilen):
            return
        z = self.zeilen[r]
        from . import zukaufteile
        kann = any(zukaufteile.kann_fertigung(self.pd.messwerte[i], nachmessen=self.pd.nachmessen is not None)
                   for i in z["indizes"])
        self.zurueck_knopf.setEnabled(kann)
        self.zurueck_knopf.setToolTip(self.zurueck_knopf.toolTip().split("\n")[0] + (
            "" if kann or not any(zukaufteile.nur_als_zukauf_gemessen(self.pd.messwerte[i]) for i in z["indizes"])
            else "\nNur als Zukaufteil gemessen (Norm oder Lagerbezeichnung im Bauteilnamen): als Fertigungsteil erst, "
                 "wenn unter "
                 "Einstellungen › STEP-Import „Zukaufteile auch an eingebauten Begriffen und Normen erkennen“ auf "
                 "nein steht und die Datei neu eingelesen wird."))
        m = self.pd.messwerte[z["indizes"][0]]
        text = (f"<b>{html.escape(z['bezeichnung'])}</b>: {z['anzahl']} Stück, {html.escape(z['kategorie'])}"
                + (f", {html.escape(z['norm'])}" if z["norm"] else "") + f"<br>{html.escape(z['grund'])}")
        if z["datei"] in self.pd.baugruppen and m.get("_netz"):       # wo die Teile in der Baugruppe sitzen
            from .ansicht3d import baugruppe
            teile = [i for i, x in enumerate(self.pd.messwerte) if x.get("datei") == z["datei"] and x.get("_netz")]
            netz, _ = baugruppe([self.pd.messwerte[i]["_netz"] for i in teile],
                                {n for n, i in enumerate(teile) if i in set(z["indizes"])},
                                list(range(len(teile))), set())
            self.ansicht.setzen(netz, z["bezeichnung"], text + "<br>Blau: diese Teile in der Baugruppe.")
        else:
            self.ansicht.setzen(m.get("_netz"), z["bezeichnung"], text)


class Positionen3DDialog(_Mit3D):
    """3D-Ansicht der Positionen eines Angebots: Teile aus dem STEP-Import und selbst angelegte Teile mit dem Modell
    aus den Eingaben ihres Editors (erzeugen, Patrick 12.11.2026)."""

    def __init__(self, parent, positionen, netze, gewaehlt=0, bearbeiten=None, erzeugen=None):
        """bearbeiten(zeile): Editor der Position öffnen (Plan 3D-Editor F1: Doppelklick auf das Teil im 3D oder in
        der Liste, Knopf „Im Editor öffnen“); None = nur ansehen. erzeugen(p): Netz aus den Eingaben der Position
        oder None (nur angezeigt, nicht gespeichert); die STEP-Daten haben Vorrang."""
        from . import bausteine, step_neben
        super().__init__(parent, "3D-Ansicht der Positionen", ("Pos.", "Artikelnummer", "Bezeichnung", "Profil-ID",
                                                              "Teilelänge [mm]", "3D"))
        self.positionen, self.netze, self.bearbeiten, self.erzeugen = positionen, netze, bearbeiten, erzeugen
        self.geoeffnet = None
        self._erzeugt = {}
        quellen = [self.netz_von(r)[1] for r in range(len(positionen))]
        self._fuellen([(p.get("pos"), p.get("artikel"), p.get("bezeichnung"), p.get("profil_id"), p.get("laenge"),
                        quellen[r] or "–") for r, p in enumerate(positionen)])
        n, step_n, eing = len(positionen), quellen.count("STEP"), quellen.count("Eingaben")
        step_neben.untertitel_setzen(self.kopf, (
            f"{n} Position{'en' if n != 1 else ''} · {step_n} mit 3D aus der STEP"
            + (f" · {eing} aus den Eingaben" if eing else "") + (f" · {n - step_n - eing} ohne 3D" if n - step_n - eing
                                                                   else "")
            + (" · Doppelklick öffnet den Editor" if bearbeiten is not None else "")) if n else "")
        links = []
        if bearbeiten is not None:
            b = bausteine.knopf("Im Editor öffnen", klick=self.editor_oeffnen)
            b.setToolTip("Die gewählte Position im Teile-Editor öffnen (auch Doppelklick auf das Teil oder die Zeile)")
            b.setEnabled(bool(positionen))
            links.append(b)
            self.liste.cellDoubleClicked.connect(lambda *_: self.editor_oeffnen())
            self.ansicht.ansicht.doppelklick_ziel = self.editor_oeffnen
        self.fuss = step_neben.fuss(links, schliessen=self.reject)
        self.lay.addWidget(self.fuss)
        if not positionen:
            self.stapel.leer("Das Angebot hat noch keine Positionen.\nTeile kommen per STEP-Import oder über "
                             "„Neue Position“ ins Angebot.")
        if positionen:
            gewaehlt = min(max(gewaehlt or 0, 0), len(positionen) - 1)
            self.liste.selectRow(gewaehlt)
            self._zeigen(gewaehlt)

    def netz_von(self, r):
        """(Netz, Quelle) der Position: 'STEP', 'Eingaben' oder '' ohne 3D."""
        p = self.positionen[r]
        if p.get("id") in self.netze:
            return self.netze[p["id"]], "STEP"
        if self.erzeugen is None:
            return None, ""
        if r not in self._erzeugt:
            self._erzeugt[r] = self.erzeugen(p)
        return self._erzeugt[r], "Eingaben" if self._erzeugt[r] else ""

    def editor_oeffnen(self):
        """Fenster schließen und den Editor der gewählten Position öffnen (bearbeiten)."""
        r = self.liste.currentRow()
        if self.bearbeiten is None or not 0 <= r < len(self.positionen):
            return
        self.geoeffnet = r
        self.accept()
        self.bearbeiten(r)

    def _zeigen(self, r):
        if 0 <= r < len(self.positionen):
            p = self.positionen[r]
            titel = f"Pos. {p.get('pos') or ''} {p.get('artikel') or ''}"
            netz, quelle = self.netz_von(r)
            if quelle == "Eingaben":
                from . import geometrie
                titel += " · 3D aus den Eingaben"
                info = ("3D aus den Eingaben des Editors (keine STEP-Datei). Gezeigt wird, was eingegeben ist."
                        + (" HINWEIS: nur kalkuliert – die Form ist noch nicht gesichert (STEP/DXF einlesen oder als "
                           "geprüft markieren)." if geometrie.nur_kalkuliert(p) else ""))
            elif quelle == "STEP":
                info = ""
            else:
                info = "Für diese Position gibt es keine 3D-Daten (kein STEP-Import und keine Eingaben im Editor)."
            self.ansicht.setzen(netz, titel, info)
