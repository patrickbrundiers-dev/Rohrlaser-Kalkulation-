"""Dialog 'Schneidweg berechnen …' einer Position: Enden (gerade, Gehrung oder Ausklinkung), Innenkonturen (Bohrung,
Langloch, Rechteck, Schlitz, Polygon aus Koordinaten, sonstige Kontur), Gravur und Schweißnaht eingeben;
Skizze, Schnittlängen, Einstiche, Konturklassen, Gewinde-Vorschlag und die Schneidzeit mit den Schneiddaten der
Maschine stehen sofort daneben. Teile aus dem STEP-Import zeigen die gemessenen Werte (auch ältere Positionen aus
den gespeicherten Feldern, STEP neu einlesen holt Lage und Maße aus der Datei). Die Formeln stehen in schneidweg.py;
OK schreibt die Werte in die Position (Angebotsseite.schneidweg_berechnen), Zeichnung als PDF in zeichnung.py."""
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QCompleter, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from . import design
from . import einblendung, funktionen, stil, tempo
from . import (biegerohr, dfm, dreid, durchdringung as dd, hilfe, knickrahmen, naht, profil_neu, rechnen,
               schneidweg as sw, skizze as sk, tabellen_eingabe, virtuell)
from .muster_haken import MusterHaken
from .fenster import liste_fuellen
from .ansicht3d import Ansicht3DMitKnoepfen
from .leiste import UmbruchLeiste
from .skizze_widget import MODI, Skizze
from .teile_editor import EditorRahmen
from .stammdaten import zahl_aus_text
from .step import KERNLOCH
from .eingabe import RechenSpin, RechenSpinGanz
from . import bausteine

KONTUR_SPALTEN = ("Art", "Anzahl", "Maß 1 [mm]", "Maß 2 [mm]", "Maß 3 [mm]", "Lage ab Ende A [mm]",
                  "Abstand Muster [mm]", "Seite", "Versatz quer [mm]", "3D", "Neigung längs [°]", "Neigung quer [°]",
                  "Bemerkung", "Gewinde")
ENDE_3D_TIPP = ("Ende in 3D schneiden: der Kopf wird geschwenkt, die Schnittfläche wird wie konstruiert (Gehrung: "
                "eben durch die Wand; Ende mit Umriss aus der STEP, z. B. Schlitz in einer Rundung: mit dem gemessenen "
                "Schwenk; Fase durch die ganze Wand). Ohne Häkchen 2D: Strahl senkrecht zur Oberfläche. Nur mit "
                "„3D-Schnittbearbeitung aktivieren“.")
SPALTEN_HILFE = (
    "Art der Innenkontur (Bohrung, Senkung, Langloch …)",
    "Anzahl gleicher Konturen je Teil",
    "erstes Maß der Konturart (markierte Zeile: Name steht in der Überschrift)",
    "zweites Maß der Konturart (markierte Zeile: Name steht in der Überschrift)",
    "drittes Maß der Konturart (markierte Zeile: Name steht in der Überschrift)",
    "Mitte der (ersten) Kontur in mm ab Ende A; leer = gleichmäßig verteilt",
    "Muster längs: Abstand von Mitte zu Mitte; die Anzahl Konturen folgt im Abstand",
    "Fläche, auf der die Kontur sitzt, von Ende A gesehen (Rechteck-/Quadratrohr 0° oben, 90° vorne = rechts, 180° "
    "unten, 270° hinten = links; Rundrohr Winkel am Umfang)",
    "Versatz der Kontur quer zur Flächenmitte in mm (+ zur nächsten Fläche hin)",
    "Kontur in 3D: Schnitt nicht senkrecht zur Rohroberfläche (schräg, Kopf geschwenkt), für jede geschnittene "
    "Konturart (Bohrung, Langloch, Rechteck, Polygon, Sonderkontur …) mit der Neigung daneben; Sonderkontur aus der "
    "STEP mit schräger Schnittfläche: mit dem gemessenen Schwenk. Nur mit Häkchen „3D-Schnittbearbeitung aktivieren“",
    "Neigung der Schnittrichtung (Bohrungsachse) gegen die Wandnormale längs zum Rohr: + = Richtung Ende B, − = "
    "Richtung Ende A, 0° = senkrecht zur Wand (nicht der Umfangswinkel, der steht in Seite)",
    "Neigung der Schnittrichtung (Bohrungsachse) quer: + = im Uhrzeigersinn von Ende A gesehen (Richtung 90°), − = "
    "dagegen",
    "freier Text (erscheint in der Skizze und der Zeichnung)",
    "Gewinde der Bohrung oder des Flowdrill-Lochs: automatisch nach dem Kernloch-Ø, kein Gewinde oder ein Gewinde "
    "aus den Stammdaten; kommt beim Übernehmen bestätigt in die Position")
# Bedeutung der Maße je Konturart (Erklärung unter der Tabelle für die markierte Zeile)
ART_HILFE = {
    sw.BOHRUNG: "Maß 1 = Durchmesser Ø d. Schnittlänge π × d.",
    sw.SENKUNG: "Maß 1 = Bohrung Ø d (wird geschnitten), Maß 2 = Senk-Ø D außen (Senken kommt als Zusatzarbeit in "
                "die Position).",
    sw.FLOWDRILL: "Maß 1 = Kernloch Ø d des Flowdrill-Lochs (nicht geschnitten, nur markiert: Gravur oder Loch Ø 0,5 "
                  "wie in den Einstellungen); Flowdrill und Gewinde kommen als Zusatzarbeit in die Position.",
    sw.LANGLOCH: "Maß 1 = Gesamtlänge l außen (längs zum Teil), Maß 2 = Breite b (= Ø der Rundungen).",
    sw.RECHTECK: "Maß 1 = Breite b (längs zum Teil), Maß 2 = Höhe h (quer), Maß 3 = Eckradius r (0 = scharfkantig).",
    sw.SCHLITZ: "Schlitz offen vom Rand: Maß 1 = Tiefe l, Maß 2 = Breite b.",
    sw.AUSKLINKUNG: "Ausklinkung am Ende: Maß 1 = Länge l ab Ende, Maß 2 = Breite b, Maß 3 = Eckradius r innen; "
                    "ohne Lage an Ende A, für Ende B Lage = Teilelänge − l/2.",
    sw.AUSSCHNITT: "Ausklinkung mit einstellbarer Tiefe: Maß 1 = Länge b längs zum Teil (rund: Ø), Maß 2 = Breite h "
                   "quer, Maß 3 = Tiefe t senkrecht in das Profil. Reicht die Kontur über die Kante der Fläche, "
                   "werden die Seitenwände bis zur Tiefe t mitgeschnitten; erst ab der ganzen Profilhöhe entsteht ein "
                   "Durchbruch. Form (Rechteck, rund, Langloch, Polygon), Eckradius und „von der Gegenseite“ stehen "
                   "im Editor rechts bei den Eigenschaften.",
    sw.POLYGON: "Maß 1 = Eckpunkte x,y in mm, getrennt mit Semikolon, z. B. 0,0; 40,0; 40,20; 0,20.",
    sw.SONSTIGE: "Maß 1 = Schnittlänge in mm, Maß 2 = Hüllmaß (größte Ausdehnung, leer = groß) für die Konturklasse.",
    sw.SONDERKONTUR: "Freie Kontur, auch über mehrere Flächen (aus dem STEP-Import mit echtem Umriss): Maß 1 = "
                     "Schnittlänge, Maß 2 = Hüllmaß für die Konturklasse.",
    sw.GRAVUR: "Gravur (Markierung, Prägung) an dieser Stelle: Maß 1 = Gravurlänge; zählt zur Gravur, nie zum "
               "Schneidweg. In der Skizze grün.",
    sw.V_AUSSCHNITT: "V-Ausschnitt für einen Knick (Knickrahmen, nur Quadrat- und Rechteckrohr): Maß 1 = Knickwinkel β "
                     "(Rechteck-Rahmen 90°), Maß 2 = Freistich-Ø an den Spitzen (0 = ohne), Lage = Mitte des V, Seite "
                     "= Stegwand, die stehen bleibt. Schnittlänge 2 × b + 4 × (h − s) / cos(β/2), 1 Einstich. Den "
                     "ganzen Rahmen mit gestreckter Länge legt der Knopf „Knickrahmen …“ an."}
LAGE_HILFE = ("Lage ab Ende A = Mitte der Kontur, Abstand Muster = Mitte zu Mitte, Seite = Fläche von Ende A gesehen, "
              "Versatz quer = ab Flächenmitte. Lage, Seite und Versatz zählen nur für Skizze und Zeichnung.")
LAGE_SPALTE, ABSTAND_SPALTE, SEITE_SPALTE, QUER_SPALTE, D3_SPALTE, NL_SPALTE, NQ_SPALTE, TEXT_SPALTE, GEWINDE_SPALTE = range(5, 14)
GEWINDE_AUTO, GEWINDE_KEIN = "automatisch", "kein Gewinde"
# aus/groesse: Ausführung einer Bohrung und Gewindegröße (Patrick 03.11.2026, bohrbild.aus_rechner)
EIGENSCHAFTEN = ("drehung", "bezug", "schnitt", "wand", "umfang_n", "fase", "versetzt", "lang", "versatz", "r_gegen",
                 "aus", "groesse", "ausschneiden", "kontur_form", "eckradius", "eckpunkte", "umgekehrt",
                 # Plan Paket 7: Schließung/Verankerung am V, Lochkreis/Spirale im Lochfeld, Maßbezug/Genauigkeit
                 "schliessung", "grat", "radius", "korrektur", "anker_b", "anker_h", "muster", "lk_d", "lk_n",
                 "lk_start", "sp_steigung", "sp_winkel", "massbezug", "genauigkeit",
                 # Recherche 16.11.2026 V2: Platz in der Schneidfolge, Anschnitt, Mikrostege (schneidfolge.py)
                 "folge", "anschnitt", "mikrostege", "steg_breite", "abfall")
SCHNELLWAHL = tuple("0°" if not w else f"{w:+d}°".replace("-", "−") for w in dreid.SCHNELLWAHL)
ERGEBNIS_SPALTEN = ("Schnitt", "Anz.", "je Stück [mm]", "gesamt [mm]", "Einst.", "Hüllmaß [mm]", "Klasse")
VORLAGEN = "rechner_vorlagen"          # Einstellung: {Name: {a, b, gravur, konturen, profilform}}
MASS_HILFE = ("Maße: Bohrung Ø · Senkung Bohrung Ø, Senk-Ø · Langloch Länge, Breite · Rechteck Breite, Höhe, "
              "Eckradius · Schlitz (offen, vom Rand) Tiefe, Breite · Ausklinkung am Ende Länge, Breite, Eckradius · "
              "Polygon Eckpunkte in Maß 1, z. B. 0,0; 40,0; 40,20; 0,20 · sonstige Kontur "
              "Schnittlänge, Hüllmaß (leer = groß). Lage ab Anfang = Mitte der (ersten) Kontur, leer = verteilt; Abstand = "
              "Muster längs (Anzahl Konturen im Abstand); Seite und Versatz quer zur Flächenmitte bzw. beim Rundrohr der "
              "Winkel (0° oben, 90° vorne). Rechteck- und Quadratrohr: Seite nur 0°, 90°, 180° oder 270°. Lage, Seite "
              "und Versatz zählen nur für die Skizze, nicht für den Schneidweg.")
NAHT_WAHL = {"0° oben": 0.0, "90° vorne (rechts)": 90.0, "180° unten": 180.0, "270° hinten (links)": 270.0}


def _zahl(text):
    t = (text or "").strip()
    if not t:
        return None
    try:
        return zahl_aus_text(t)
    except ValueError:
        return None


# Werte eines Endes, die die Eingabefelder des Dialogs setzen (eingaben); alles andere am Ende kommt aus der Messung
ENDE_FELDER = ("winkel", "achse", "sattel", "richtung", "winkel_h", "winkel_b", "gegen", "d3", "nasen", "kontur")


class SchneidwegDialog(QDialog):
    """p: Position, profil: Stammdaten-Zeile des Profils, kopf/k/tabellen: Angebot und Stammdaten (Maschine,
    Konturgrenzen, Schneiddaten), db: Datenbank für Vorlagen, positionen: Positionen des Angebots zum Kopieren von
    Konturen. Nach OK: self.eingaben (dict) und self.ergebnis (schneidweg.rechnen)."""

    @tempo.gemessen("Schneidweg: Fenster aufbauen")
    def __init__(self, parent, p, profil, kopf, k, tabellen, db=None, positionen=None, step_lesen=None, neu=False):
        super().__init__(parent)
        self.neu = neu                  # neue Position: Kopfzeile mit Artikel, Profil, Werkstoff, Länge, Stückzahl
        profil = rechnen.profil_im_angebot(profil, kopf, p.get("profil_id"), p.get("werkstoff_id"), k)
        self.p, self.profil, self.kopf, self.k, self.tabellen = p, profil, kopf, k, tabellen
        self.r_aussen = self.radius_angebot()       # Außenradius des Angebots für Profil + Werkstoff (oder None)
        self.r_step = None                          # gemessener Eckradius der STEP-Datei (geht vor)
        self.db, self.positionen = db, [x for x in (positionen or ()) if x.get("id") != p.get("id")]
        self.step_lesen = step_lesen    # Funktion: STEP-Datei wählen und messen -> [Messwerte] oder None
        m = rechnen.maschine(kopf, k)
        self.grenzen = rechnen.kontur_regel(m, rechnen.wand_schneiden(profil))
        self.gewinde = gewinde_liste(tabellen)
        self.ergebnis = None
        e, self.aus_position = sw.aus_position(sw.lesen(p.get("technik")), p, profil)
        # Profil der Position anders als gemessen (von Hand geändert): Konturen umrechnen bzw. Umriss übertragen
        e, self._umstell_hinweise, _, _ = sw.konturen_umstellen(e, dict(profil, profil_id=p.get("profil_id")))
        e = dreid.vorschlag(e, rechnen.maschine(kopf or {}, k)) or e     # Maschine mit 3D: Vorgabe 3D an
        # Eckradius der STEP-Datei schon beim Öffnen (sonst lagen Konturen auf Kastenrohren in Skizze und 3D um den
        # Radiusunterschied neben der STEP, Patrick 26.10.2026)
        r = e.get("r_step")
        if isinstance(r, (int, float)) and not isinstance(r, bool) and r >= 0:
            self.r_step, self.r_step_profil = float(r), e.get("r_step_profil")
        # Messwerte des STEP-Imports ohne eigenes Eingabefeld (Winkel aus größerem Profil, virtuelles Bauteil):
        # bleiben beim Speichern erhalten
        self._mess_extra = {k_: e[k_] for k_ in sw.DURCHREICHEN if k_ in e}
        self.biegerohr = biegerohr.lesen(e)        # Biegerohr aus dem STEP-Import: bleibt in den Eingaben
        self.knick = knickrahmen.lesen(e)          # Knickrahmen: Schenkel, daraus die gestreckte Länge
        self._ende_step = {}            # je Ende: Eingaben wie gemessen und gemessene Werte (STEP-Import)
        self.setWindowTitle(f"Neue Position {p.get('pos') or ''} – Rohr / Profil".strip() if neu else
                            f"Schneidweg berechnen – Pos. {p.get('pos') or ''} {p.get('artikel') or ''}".strip())
        self._groesse_setzen()
        self.qs = sk.Querschnitt(profil)
        self.kasten = profil.get("form") in ("Quadratrohr", "Rechteckrohr")
        haupt = QVBoxLayout(self)
        teiler = QSplitter(Qt.Vertical)
        haupt.addWidget(teiler, 1)
        oben = QWidget()
        self.eingabe_bereich = oben     # Teile-Editor: Eingaben unter den Ansichten (aufklappbar)
        lay = QVBoxLayout(oben)
        lay.setContentsMargins(0, 0, 0, 0)
        teiler.addWidget(oben)
        form = profil.get("form")
        self.vorgabe_grenzen = rechnen.kontur_grenzen(m)[1]
        if neu:
            lay.addLayout(self._kopfzeile_bauen())
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        self._info_zeigen()
        self.step_info = QLabel()
        self.step_info.setWordWrap(True)
        stil.textrolle(self.step_info, "ok")
        lay.addWidget(self.step_info)
        # 3D-Schnittbearbeitung (dreid): Häkchen am Bauteil, dann je Gehrung und Bohrung „3D“
        self.maschine = m
        zeile_3d = QHBoxLayout()
        self.d3 = QCheckBox("3D-Schnittbearbeitung aktivieren")
        self.d3.setChecked(e.get("d3") is True)
        self.d3.setToolTip("3D = die Schnittfläche steht nicht senkrecht (90°) zur Rohroberfläche, der Laserkopf wird "
                           "geschwenkt: Gehrungen in 3D und schräge Bohrungen. Bleibt der Strahl senkrecht zur "
                           "Oberfläche, ist es 2D, auch bei einer Gehrung. Aus = 2D, keine 3D-Zeiten, kein 3D-Greifmaß")
        self.d3.toggled.connect(self.rechnen)
        self.d3_info = QLabel()
        self.d3_info.setWordWrap(True)
        zeile_3d.addWidget(self.d3)
        zeile_3d.addWidget(self.d3_info, 1)
        # virtuelles Bauteil (Winkel aus größerem Profil, offenes Rohr): Stege dranlassen oder abtrennen (virtuell.py)
        self.stege_ab = QCheckBox("Stege abtrennen (Nacharbeit)")
        self.stege_ab.setChecked(bool(e.get("stege_abtrennen")))
        self.stege_ab.setToolTip("Je ein Steg bzw. Ring 2 mm an Ende A und B hält das Teil beim Lasern (virtuelles "
                                 "Bauteil). Aus = die Stege bleiben am Teil. An = danach abtrennen und entgraten: "
                                 f"Zusatzarbeit „{virtuell.ZUSATZ_STEGE}“ (€/Stück), Gewicht wie gezeichnet.")
        if not virtuell.ist_virtuell(self._mess_extra):  # nur ausblenden (geister.py)
            self.stege_ab.hide()
        zeile_3d.addWidget(self.stege_ab)
        lay.addLayout(zeile_3d)

        enden = QGridLayout()
        self.winkel, self.achse, self.sattel, self.richtung, self.gemessen_text = {}, {}, {}, {}, {}
        self.winkel_b = {}          # zweiachsiger Schrägschnitt: Winkel über Breite (Gehrungswinkel = über Höhe)
        self.ende_3d = {}
        self.gegen, self.gegen_knopf = {}, {}      # Gegenrohr je Ende (durchdringung, Plan 3D-Editor G2)
        self.kontur, self.kontur_knopf = {}, {}    # Endkontur je Ende (endkontur.py: V, U, S, Bogen, Stufen …)
        rund = form == "Rundrohr"
        for c, (titel, tipp) in enumerate((
                ("Gehrungswinkel", "Abweichung vom rechtwinkligen Schnitt in Grad (gerade = 0°)"),
                ("gekippt über", "Richtung, über die die Gehrung kippt: Höhe = Maß a, Breite = Maß b des Profils; "
                 "„über Höhe und Breite“ = Schrägschnitt zweiachsig"),
                ("Winkel über Breite", "nur Schrägschnitt zweiachsig: Neigung über Breite (der Gehrungswinkel ist "
                 "dann die Neigung über Höhe)"),
                ("längste Seite (Gehrungsrichtung)", "Seite, an der das Teil an diesem Ende am längsten ist, von "
                 "Ende A gesehen; „automatisch“ nimmt sie aus „gekippt über“ an, die Optimierung dreht das Teil passend"),
                ("Ausklinkung auf Rundrohr Ø", "nur Rundrohr: Ende rechtwinklig auf ein Rundrohr mit diesem Ø "
                 "(Sattelschnitt)"),
                ("aus dem STEP-Import", "gemessene Schnittlänge des Endes; gilt, solange das Ende unverändert bleibt"),
                ("3D", "Ende in 3D: Schnittfläche nicht senkrecht zur Rohroberfläche, der Kopf wird geschwenkt "
                       "(Gehrung: auf den Gehrungswinkel, ebene Schnittfläche durch die Wand; Ende mit Umriss aus der "
                       "STEP: auf den gemessenen Schwenk; Fase durch die ganze Wand). Ohne Häkchen 2D (Strahl "
                       "senkrecht zur Oberfläche). Nur mit „3D-Schnittbearbeitung aktivieren“"),
                ("Gegenrohr", "Ende auf ein Gegenrohr setzen: rund oder rechteckig, schräg, mit Versatz (Rund-, "
                              "Quadrat- und Rechteckrohr); das Programm rechnet die Schnittkurve"),
                ("Endkontur", "Freie Anfangs-/Endkontur: schräg, V, U, S, Bogen, Stufen, Freiform oder mehrere "
                              "überlagert; die Optimierung legt passende Konturen ineinander")),
                start=1):
            kopf_ = QLabel(f"<span style='color:#595959'>{titel}</span>")
            kopf_.setToolTip(tipp)
            enden.addWidget(kopf_, 0, c)
        for r, (seite, titel) in enumerate((("a", "Anfangsschnitt (Ende A)"), ("b", "Endschnitt (Ende B)")), start=1):
            w = RechenSpin()
            w.setRange(0, 79.9)
            w.setDecimals(1)
            w.setSuffix(" °")
            w.setSpecialValueText("gerade")
            zwei = e[seite].get("achse") == sw.ACHSE_ZWEI
            w.setValue(sw._z(e[seite].get("winkel_h" if zwei else "winkel")))
            w.setToolTip("Gehrung: Abweichung vom rechtwinkligen Schnitt (0° = gerader Schnitt); beim Schrägschnitt "
                         "zweiachsig die Neigung über Höhe")
            w.valueChanged.connect(self.rechnen)
            wb = RechenSpin()
            wb.setRange(0, 79.9)
            wb.setDecimals(1)
            wb.setSuffix(" °")
            wb.setSpecialValueText("–")
            wb.setValue(sw._z(e[seite].get("winkel_b")) if zwei else 0)
            wb.setEnabled(zwei)
            wb.setToolTip("Schrägschnitt zweiachsig: Neigung über Breite (Maß b)")
            wb.valueChanged.connect(self.rechnen)
            a = QComboBox()
            a.addItems(sw.ACHSEN_WAHL)
            a.setCurrentText(e[seite].get("achse") or sw.ACHSEN[0])
            a.setEnabled(not rund)
            a.setToolTip("Richtung, in die die Gehrung kippt (Höhe = Maß a, Breite = Maß b des Profils); „über Höhe "
                         "und Breite“ = Schrägschnitt zweiachsig mit zwei Winkeln")
            a.currentTextChanged.connect(lambda t, wb=wb: wb.setEnabled(t == sw.ACHSE_ZWEI))
            a.currentTextChanged.connect(self.rechnen)
            sa = RechenSpin()
            sa.setRange(0, 2000)
            sa.setDecimals(1)
            sa.setSuffix(" mm")
            sa.setSpecialValueText("keine")
            sa.setValue(sw._z(e[seite].get("sattel")))
            sa.setEnabled(rund)
            sa.setToolTip("Ausklinkung (Sattelschnitt): Ø des Rundrohrs, auf das dieses Ende rechtwinklig gesetzt wird"
                          + ("" if rund else " – nur beim Rundrohr"))
            sa.valueChanged.connect(self.rechnen)
            ri = QComboBox()
            ri.addItems(list(sw.RICHTUNGEN))
            ri.setEnabled(form in sw.MIT_RICHTUNG)
            ri.setToolTip("Gehrung: Seite, an der das Teil an diesem Ende am längsten ist (Blick von Ende A, "
                          "Rechteckrohr mit der Breitseite oben). „automatisch“: aus „gekippt über“ angenommen, die "
                          "Skizze zeigt sie; die Optimierung dreht das Teil frei und legt Gehrungen ineinander.")
            ri.currentTextChanged.connect(lambda _t, s_=seite: self._achse_zur_richtung(s_))
            ri.currentTextChanged.connect(self.rechnen)
            gm = QLabel()
            self.winkel[seite], self.achse[seite], self.sattel[seite], self.richtung[seite] = w, a, sa, ri
            self._richtung_setzen(seite, e[seite].get("richtung"))
            self.winkel_b[seite] = wb
            self.gemessen_text[seite] = gm
            enden.addWidget(QLabel(titel), r, 0)
            enden.addWidget(w, r, 1)
            enden.addWidget(a, r, 2)
            enden.addWidget(wb, r, 3)
            enden.addWidget(ri, r, 4)
            enden.addWidget(sa, r, 5)
            enden.addWidget(gm, r, 6)
            d3 = QCheckBox("Ende in 3D")
            d3.setChecked(bool(e[seite].get("d3")))
            d3.toggled.connect(self.rechnen)
            self.ende_3d[seite] = d3
            enden.addWidget(d3, r, 7)
            self.gegen[seite] = e[seite].get("gegen") if isinstance(e[seite].get("gegen"), dict) else None
            gk = QPushButton()
            gk.setEnabled(form in dd.ENDE_FORMEN)
            gk.clicked.connect(lambda _=False, s_=seite: self.gegenrohr(s_))
            for f_ in (w, sa):          # Gehrung bzw. Ausklinkung von Hand: Gegenrohr dieses Endes fällt weg
                f_.valueChanged.connect(lambda v, s_=seite: v and self.gegen.get(s_) and self.gegenrohr(s_, None))
            self.gegen_knopf[seite] = gk
            knoepfe = QVBoxLayout()         # Gegenrohr und Endkontur übereinander (Breite des Dialogs bleibt)
            knoepfe.setContentsMargins(0, 0, 0, 0)
            knoepfe.setSpacing(2)
            knoepfe.addWidget(gk)
            enden.addLayout(knoepfe, r, 8)
            self._gegen_text(seite)
            self.kontur[seite] = e[seite].get("kontur") if isinstance(e[seite].get("kontur"), dict) else None
            kk = QPushButton()
            kk.setEnabled(not sk._offen(sk.Querschnitt(profil)))
            kk.clicked.connect(lambda _=False, s_=seite: self.endkontur(s_))
            for f_ in (w, sa):          # Gehrung bzw. Ausklinkung von Hand: Endkontur dieses Endes fällt weg
                f_.valueChanged.connect(lambda v, s_=seite: v and self.kontur.get(s_) and self.endkontur(s_, None))
            self.kontur_knopf[seite] = kk
            knoepfe.addWidget(kk)
            self._kontur_text(seite)
        self._step_enden(e)
        self.gravur = RechenSpin()
        self.gravur.setRange(0, 100000)
        self.gravur.setDecimals(1)
        self.gravur.setSuffix(" mm")
        self.gravur.setValue(sw._z(e.get("gravur")))
        self.gravur.setToolTip("Länge weiterer Gravurlinien je Teil (Beschriftung, Markierung), zusätzlich zu den "
                               "Zeilen der Art Gravur in der Tabelle; Vorschub Gravur, nicht im Schneidweg")
        self.gravur.valueChanged.connect(self.rechnen)
        enden.addWidget(QLabel("Gravur (Länge je Teil)"), 3, 0)
        enden.addWidget(self.gravur, 3, 1)
        from . import anbau
        anbauteile = anbau.lesen(p.get("anbauteile"))
        if anbauteile:      # Gravur der Anbauteile (STEP-Import) steckt in der Gravur; ändern mit 'Anbauteile prüfen'
            ga = QLabel(f"davon Anbauteile {anbau.dez(anbau.gravur(anbauteile))} mm ({anbau.kurz(anbauteile)})")
            ga.setToolTip("Gravur der aufgeschweißten Teile (Umriss bzw. Marke); ändern in der Angebotsposition mit "
                          "Doppelklick auf die Spalte Anbauteile")
            enden.addWidget(ga, 3, 2, 1, 4)
        # Schweißnaht (SN): wie im Dialog Schweißnaht, Winkel im Bezug Breitseite oben
        self.naht_form = naht.form_von(profil)
        self.naht_vorgabe = QComboBox()
        self.naht_vorgabe.addItems(naht.VORGABEN)
        self.naht_vorgabe.setCurrentText(naht.vorgabe(p))
        self.naht_vorgabe.setToolTip("feste Position = Naht muss an dieser Stelle liegen (Drehen gesperrt); keine "
                                     "Vorgabe = die Optimierung darf das Teil um die eigene Achse drehen")
        self.naht_winkel = self._naht_winkel_bauen(p.get("naht_winkel"))
        self.naht_quelle = QComboBox()
        self.naht_quelle.addItems(naht.QUELLEN)
        self.naht_quelle.setCurrentText(p.get("naht_quelle") or "Kunde")
        self.naht_quelle.setToolTip("Woher die Vorgabe der Naht kommt")
        self.naht_vorgabe.currentTextChanged.connect(self.rechnen)
        self.naht_info = QLabel()
        for w_ in (self.naht_vorgabe, self.naht_winkel, self.naht_quelle):
            w_.setEnabled(self.naht_form is not None)
        enden.addWidget(QLabel("Schweißnaht (SN)"), 4, 0)
        enden.addWidget(self.naht_vorgabe, 4, 1)
        enden.addWidget(self.naht_winkel, 4, 2)
        self.enden_raster = enden
        enden.addWidget(self.naht_quelle, 4, 3)
        enden.addWidget(self.naht_info, 4, 4, 1, 2)
        self._naht_start = self.naht_werte()
        # Musterteil (Patrick 28.10.2026): in allen Editoren gleich (muster_haken.py)
        self.muster_haken = MusterHaken(p)
        enden.addWidget(self.muster_haken, 5, 0, 1, 2)
        enden.setColumnStretch(5, 1)
        lay.addLayout(enden)

        lay.addWidget(QLabel("<b>Innenkonturen</b>"))
        self.tabelle = QTableWidget(0, len(KONTUR_SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(KONTUR_SPALTEN)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabelle.verticalHeader().setDefaultSectionSize(26)
        for i, b in enumerate((130, 60, 150, 80, 80, 140, 140, 120, 120, 40, 110, 110, 160, 110)):
            self.tabelle.setColumnWidth(i, b)
        self.tabelle.horizontalHeader().setSectionResizeMode(TEXT_SPALTE, QHeaderView.Stretch)
        for c, t in enumerate(SPALTEN_HILFE):
            self.tabelle.horizontalHeaderItem(c).setToolTip(t)
        self.tabelle.itemChanged.connect(self.rechnen)
        self.tabelle.itemSelectionChanged.connect(self._auswahl_tabelle)
        self.tabelle.setMinimumHeight(self.tabelle.horizontalHeader().sizeHint().height() + 5 * 26 + 6)
        lay.addWidget(self.tabelle, 1)
        self.erklaerung = QLabel()
        self.erklaerung.setWordWrap(True)
        self.erklaerung.setTextFormat(Qt.RichText)
        lay.addWidget(self.erklaerung)
        lay.addWidget(hilfe.Hinweis(MASS_HILFE, schluessel="schneidweg"))
        # Knopfleiste: Konturarten links, Kopieren/Vorlagen/Entfernen rechts (bei schmalem Fenster zweite Zeile)
        umbruch = UmbruchLeiste()
        leiste = umbruch.links_layout
        for art in sw.ARTEN:
            b = QPushButton(f"+ {art}")
            b.clicked.connect(lambda _=False, art=art: self.zeile_neu(dict(art=art, anzahl=1)))
            leiste.addWidget(b)
        leiste = umbruch.rechts_layout
        self.knick_knopf = QPushButton("Knickrahmen …")
        self.knick_knopf.setToolTip("Rahmen aus einem Rohr: Schenkel eingeben, das Programm setzt die V-Ausschnitte, "
                                    "die Enden und die gestreckte Länge (nur Quadrat- und Rechteckrohr)")
        self.knick_knopf.clicked.connect(lambda: self.knickrahmen())
        self.knick_knopf.setEnabled(self.kasten)
        leiste.addWidget(self.knick_knopf)
        if not funktionen.an("funktion_knick_steck"):        # Funktion ausgeschaltet (funktionen.py)
            self.knick_knopf.hide()
        weg = QPushButton("Markierte entfernen")
        weg.clicked.connect(self._entfernen)
        kopieren = QPushButton("Aus Position kopieren …")
        kopieren.setToolTip("Konturen einer anderen Position dieses Angebots anhängen")
        kopieren.clicked.connect(self._kopieren_waehlen)
        kopieren.setEnabled(bool(self.positionen))
        leiste.addWidget(kopieren)
        self.vorlagen_knopf = QPushButton("Vorlagen")
        self.vorlagen_knopf.setToolTip("Enden, Konturen und Gravur als Vorlage speichern oder laden (für alle Angebote)")
        self.vorlagen_knopf.setMenu(QMenu(self.vorlagen_knopf))
        self.vorlagen_knopf.menu().aboutToShow.connect(self._vorlagen_menue)
        self.vorlagen_knopf.setEnabled(self.db is not None)
        leiste.addWidget(self.vorlagen_knopf)
        leiste.addWidget(weg)
        lay.addWidget(umbruch)
        self.kontur_leiste = umbruch    # Teile-Editor: die Befehle stehen im Menüband

        mitte = QWidget()
        ml = QVBoxLayout(mitte)
        ml.setContentsMargins(0, 0, 0, 0)
        self.skizze_kopf = QWidget()    # Teile-Editor: die Befehle stehen im Menüband
        kopfzeile = QHBoxLayout(self.skizze_kopf)
        kopfzeile.setContentsMargins(0, 0, 0, 0)
        kopfzeile.addWidget(QLabel("<b>Skizze</b> (maßstäblich)"))
        self.ansicht_wahl = QComboBox()
        self.ansicht_wahl.addItems(MODI)
        self.ansicht_wahl.currentTextChanged.connect(lambda m: self.skizze.modus_setzen(m))
        kopfzeile.addWidget(self.ansicht_wahl)
        einpassen = QPushButton("Einpassen")
        einpassen.clicked.connect(lambda: self.skizze.einpassen())
        kopfzeile.addWidget(einpassen)
        self.einpassen_knopf = einpassen
        kopfzeile.addStretch(1)
        self.step_knopf = QPushButton("STEP neu einlesen …")
        self.step_knopf.setToolTip("STEP-Datei dieses Teils messen und Konturen, Bohrungen, Enden und Gravur mit Lage "
                                   "und Maßen in den Rechner holen (ersetzt die Eingaben)")
        self.step_knopf.clicked.connect(lambda: self.step_einlesen())
        self.step_knopf.setEnabled(self.step_lesen is not None)
        self.setAcceptDrops(self.step_lesen is not None)        # STEP-Datei ins Fenster ziehen = neu einlesen
        kopfzeile.addWidget(self.step_knopf)
        # Ende A/B dieses Teils (Auftrag 7.4/8.3, Patrick 29.11.2026): automatisch, getauscht oder wie in der Datei;
        # Wechsel misst die STEP neu (Vorschau zum Vergleichen, Übernehmen oder Ablehnen), gilt bei jedem Neu-Einlesen
        from .step_einstellungen import ENDE_A_WAHL
        self.ende_a_wahl = QComboBox()
        for wert, text in ENDE_A_WAHL:
            self.ende_a_wahl.addItem(text, wert)
        self.ende_a_wahl.setToolTip("Welches Ende Ende A ist (Anschnitt) und welches Ende B (Abschnittsschnitt von der "
                                    "Stange): automatisch = das aufwändigere Ende ist Ende A, Enden getauscht, oder wie "
                                    "in der STEP-Datei (Lage der Konstruktion). "
                                    "Wechsel misst die STEP-Datei neu; die Vorschau zeigt vorher, was sich "
                                    "ändert. Konturen und Lage bleiben wie in der STEP, nur die Zählung ab Ende A "
                                    "dreht sich. Die Wahl bleibt bei jedem „STEP neu einlesen“ erhalten.")
        self._ende_a_anzeigen()
        self.ende_a_wahl.activated.connect(lambda _i: self._ende_a_gewaehlt())
        self.ende_a_wahl.setEnabled(self.step_lesen is not None)
        self.ende_a_wahl.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        kopfzeile.addWidget(QLabel("Ende A:"))
        kopfzeile.addWidget(self.ende_a_wahl)
        zeichnung = QPushButton("Zeichnung als PDF …")
        zeichnung.setToolTip("Maßstäbliche Zeichnung des Teils mit Ansichten, Abwicklung, Bemaßung, Konturliste und "
                             "Schweißnaht als PDF in der Ablage des Angebots")
        zeichnung.clicked.connect(lambda: self.zeichnung_pdf())
        kopfzeile.addWidget(zeichnung)
        self.zeichnung_knopf = zeichnung
        ml.addWidget(self.skizze_kopf)
        self.skizze = Skizze(profil, p.get("laenge"))
        self.skizze.grenze = self.schwenk_grenze()
        self.skizze.gewaehlt.connect(self._auswahl_skizze)
        self.skizze.verschoben.connect(self._verschoben)
        self.skizze.ende_geaendert.connect(self._ende_geaendert)
        # Skizze und 3D-Ansicht des STEP-Imports (Teile-Editor: Auswahl und Messen) als Reiter
        self.bilder = QTabWidget()
        self.bilder.addTab(self.skizze, "Skizze")
        self.ansicht3d = Ansicht3DMitKnoepfen()
        netz = db.netz(p["id"]) if db is not None and p.get("id") and hasattr(db, "netz") else None
        self.ansicht3d.setzen(netz, "3D-Ansicht (STEP-Import)")
        self.bilder.addTab(self.ansicht3d, "3D")
        ml.addWidget(self.bilder, 1)
        # unten nebeneinander: Skizze (breit, das Rohr ist lang) und Ergebnis je Teil; die Eingaben oben behalten
        # die Höhe für die Konturtabelle (Patrick 22.10.2026: ab der 2. Bohrung musste gescrollt werden)
        self.teiler_unten = QSplitter(Qt.Horizontal)
        self.teiler_unten.addWidget(mitte)
        teiler.addWidget(self.teiler_unten)
        unten = QWidget()
        self.ergebnis_bereich = unten   # Teile-Editor: rechts neben den Ansichten
        lay = QVBoxLayout(unten)
        lay.setContentsMargins(0, 0, 0, 0)
        self.teiler_unten.addWidget(unten)
        lay.addWidget(QLabel("<b>Ergebnis je Teil</b>"))
        self.ergebnis_tabelle = QTableWidget(0, len(ERGEBNIS_SPALTEN))
        self.ergebnis_tabelle.setHorizontalHeaderLabels(ERGEBNIS_SPALTEN)
        self.ergebnis_tabelle.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.ergebnis_tabelle.verticalHeader().setVisible(False)
        self.ergebnis_tabelle.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.ergebnis_tabelle.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.ergebnis_tabelle.verticalHeader().setDefaultSectionSize(22)
        lay.addWidget(self.ergebnis_tabelle, 1)
        self.summe = QLabel()
        self.summe.setWordWrap(True)
        self.summe.setTextFormat(Qt.RichText)
        lay.addWidget(self.summe)
        teiler.setStretchFactor(0, 5)
        teiler.setStretchFactor(1, 4)
        teiler.setChildrenCollapsible(False)
        self.teiler = teiler
        hoehe = self.height() - 60
        teiler.setSizes([int(hoehe * 0.56), hoehe - int(hoehe * 0.56)])
        self.teiler_unten.setStretchFactor(0, 1)
        self.teiler_unten.setStretchFactor(1, 1)
        breite = self.width() - 30
        self.teiler_unten.setSizes([int(breite * 0.57), breite - int(breite * 0.57)])
        lay = haupt
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Position anlegen" if neu else "In Position übernehmen")
        knoepfe.accepted.connect(self._ok)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.ok_knopf = knoepfe.button(QDialogButtonBox.Ok)
        for z in e["konturen"]:
            self.zeile_neu(z, rechnen_=False)
        self._step_hinweis()
        self.editor = None
        self.rechnen()
        EditorRahmen(self, "rohr")

    # ------------------------------------------------------------------ Kopf (neue Position) und Profil
    def _info_zeigen(self):
        p, form = self.p, self.profil.get("form")
        self.info.setText(
            f"Profil {p.get('profil_id')} ({form}), Werkstoff {p.get('werkstoff_id') or '–'}, Teilelänge "
            f"{rechnen.zahl(p['laenge'], 1) + ' mm' if isinstance(p.get('laenge'), (int, float)) else '–'}, "
            f"Maschine {self.kopf.get('maschine') or '–'}, Konturgrenzen klein bis {rechnen.zahl(self.grenzen[0])} mm, "
            f"mittel bis {rechnen.zahl(self.grenzen[1])} mm" + (" (Vorgabe)" if self.vorgabe_grenzen else "")
            + (f", zusätzlich klein bis {rechnen.zahl(self.grenzen[2], 1)} × und mittel bis "
               f"{rechnen.zahl(self.grenzen[3], 1)} × Wandstärke {rechnen.zahl(self.grenzen[4])} mm"
               if len(self.grenzen) >= 5 else ""))

    def _kopfzeile_bauen(self):
        """Neue Position: Artikel, Bezeichnung, Profil, Werkstoff, Teilelänge und Stückzahl."""
        raster = QGridLayout()
        self.k_artikel = QLineEdit(self.p.get("artikel") or "")
        self.k_bezeichnung = QLineEdit(self.p.get("bezeichnung") or "")
        self.k_artikel.setPlaceholderText("Artikelnummer")
        self.k_bezeichnung.setPlaceholderText("Bezeichnung (optional)")
        # Profil: erst die Form wählen (Vorauswahl), dann die Abmessung; fehlt es, „Neu …“ legt es an
        self.k_form = QComboBox()
        self.k_form.addItems([profil_neu.ALLE] + [f for f in self.k.profilformen
                                                   if any(p.get("form") == f for p in self.k.profile.values())])
        self.k_form.setCurrentText((self.k.profile.get(self.p.get("profil_id")) or {}).get("form") or profil_neu.ALLE)
        self.k_form.setToolTip("Profilform: die Liste daneben zeigt nur Profile dieser Form")
        self.k_form.currentTextChanged.connect(self._form_gewaehlt)
        self.k_profil = QComboBox()
        self.k_profil.setEditable(True)
        self.k_profil.setInsertPolicy(QComboBox.NoInsert)
        self._profile_fuellen()
        self.k_profil.setCurrentText(self.p.get("profil_id") or "")
        self.k_profil.completer().setFilterMode(Qt.MatchContains)
        self.k_profil.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.k_profil.setToolTip("Profil aus den Stammdaten (Eintippen sucht, z. B. 40x40)")
        self.k_profil.currentTextChanged.connect(self._profil_gewaehlt)
        # getippte Abmessung fehlt in den Stammdaten: Menü „neu anlegen …“ unter dem Feld (Patrick 28.10.2026)
        self.k_profil.lineEdit().editingFinished.connect(self._profil_fehlt)
        self.k_profil_neu = QPushButton("Neu …")
        self.k_profil_neu.setToolTip("Profil fehlt in den Stammdaten: hier mit Form und Maßen anlegen (eine "
                                     "eingetippte Abmessung wie RE 70x30x3 füllt das Fenster vor)")
        self.k_profil_neu.clicked.connect(lambda: self.profil_neu(eingabe=self._profil_getippt()))
        profil_feld = QWidget()
        pl = QHBoxLayout(profil_feld)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(self.k_profil, 1)
        pl.addWidget(self.k_profil_neu)
        self.k_werkstoff = QComboBox()
        liste_fuellen(self.k_werkstoff, self.k, "werkstoff")     # zuletzt benutzte oben, Kategorien (B7)
        tabellen_eingabe.teilwort(self.k_werkstoff)
        self.k_werkstoff.setCurrentText(self.p.get("werkstoff_id") or "")
        self.k_werkstoff.currentTextChanged.connect(self._kopf_geaendert)
        self.k_laenge = RechenSpin()
        self.k_laenge.setRange(0, 100000)
        self.k_laenge.setDecimals(1)
        self.k_laenge.setSuffix(" mm")
        self.k_laenge.setSpecialValueText("fehlt")
        self.k_laenge.setValue(sw._z(self.p.get("laenge")))
        self.k_laenge.setToolTip("Teilelänge in mm (Spitze zu Spitze)")
        self.k_laenge.valueChanged.connect(self._kopf_geaendert)
        self.k_stueck = RechenSpinGanz()
        self.k_stueck.setRange(0, 10 ** 7)
        self.k_stueck.setSpecialValueText("fehlt")
        self.k_stueck.setValue(int(sw._z(self.p.get("stueck"))))
        self.k_stueck.valueChanged.connect(self._kopf_geaendert)
        for c, (titel, w) in enumerate((("Artikel", self.k_artikel), ("Bezeichnung", self.k_bezeichnung),
                                         ("Profilform", self.k_form), ("Profil", profil_feld),
                                         ("Werkstoff", self.k_werkstoff),
                                         ("Teilelänge", self.k_laenge), ("Stückzahl", self.k_stueck))):
            raster.addWidget(QLabel(f"<span style='color:#595959'>{titel}</span>"), 0, c)
            raster.addWidget(w, 1, c)
        raster.setColumnStretch(1, 1)
        raster.setColumnStretch(3, 1)
        return raster

    def _form_gewaehlt(self, form):
        """Profilliste auf die Form beschränken; das gewählte Profil bleibt, wenn es passt, sonst das erste."""
        alt = self.k_profil.currentText()
        self.k_profil.blockSignals(True)
        liste = self._profile_fuellen(form)
        self.k_profil.setCurrentText(alt if alt in liste else (liste[0] if liste else ""))
        self.k_profil.blockSignals(False)
        self._profil_gewaehlt(self.k_profil.currentText())

    def _profile_fuellen(self, form=None):
        """Profilliste der Form; oben die zuletzt benutzten Profile dieser Form (Plan Bedienung B7). Ergebnis: Profile
        der Form (ohne Überschriften)."""
        from . import fenster
        liste = profil_neu.profile_der_form(self.k.profile, form or self.k_form.currentText())
        self.k_profil.clear()
        if fenster.zuletzt_einfuegen(self.k_profil, "profil", set(liste)):
            fenster.ueberschrift(self.k_profil, "— Alle —")
        self.k_profil.addItems(liste)
        return liste

    def _profil_getippt(self):
        """Eingetippter Text im Profilfeld, wenn er kein Profil der Stammdaten ist (sonst None)."""
        t = self.k_profil.currentText().strip()
        return t if t and t not in self.k.profile and profil_neu.vorschlag(t) else None

    def _profil_fehlt(self):
        """Eingabe im Profilfeld bestätigt, Abmessung fehlt in den Stammdaten: Menü „Abmessung … neu anlegen …“."""
        t = self._profil_getippt()
        if t and self.neu and getattr(self, "_fehlt_gezeigt", None) != t:
            self._fehlt_gezeigt = t
            self.abm_menue = profil_neu.anbieten(self, t, lambda x: self.profil_neu(eingabe=x),
                                                 self.k_profil.mapToGlobal(self.k_profil.rect().bottomLeft()))

    def profil_neu(self, werte=None, dialog=None, eingabe=None):
        """Fehlendes Profil anlegen (ProfilNeuDialog; werte = fertige Zeile ohne Dialog, dialog(d) bedient ihn in
        Tests, eingabe = getippte Abmessung füllt ihn vor): in die Stammdaten schreiben und hier wählen. Ergebnis:
        Profil-ID oder None."""
        interaktiv = werte is None and dialog is None
        if werte is None:
            form = self.k_form.currentText()
            d = profil_neu.ProfilNeuDialog(self, self.k.profile, form if form != profil_neu.ALLE else None,
                                           self.k.profilformen, eingabe=eingabe)
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or d.fehler():
                return None
            werte = d.werte()
        if not werte.get("profil_id") or werte["profil_id"] in self.k.profile:
            return None
        if self.db is not None:
            self.db.profile_anlegen([werte])
            zeile = next((z for z in self.db.zeilen("profile") if z.get("profil_id") == werte["profil_id"]), werte)
        else:
            zeile = werte
        self.k.profile[werte["profil_id"]] = zeile
        if self.k_form.findText(zeile["form"]) < 0:
            self.k_form.addItem(zeile["form"])
        self.k_form.blockSignals(True)
        self.k_form.setCurrentText(zeile["form"])
        self.k_form.blockSignals(False)
        self._form_gewaehlt(zeile["form"])
        self.k_profil.setCurrentText(werte["profil_id"])
        self._profil_gewaehlt(werte["profil_id"])
        if interaktiv:
            einblendung.melden(self, f"Profil {werte['profil_id']} angelegt. Den Materialpreis "
                                    "bitte unter Einstellungen eintragen oder im Angebot als Meterpreis.")
        return werte["profil_id"]

    def _groesse_setzen(self):
        """Fenster so groß, wie der Bildschirm erlaubt (höchstens 1600 × 1000), damit Konturtabelle, Skizze und
        Ergebnis ohne Scrollen Platz haben."""
        frei = self.screen().availableGeometry() if self.screen() else None
        breite, hoehe = (frei.width() - 40, frei.height() - 70) if frei else (1400, 900)
        self.resize(min(1600, breite), min(1000, hoehe))

    def kopf_werte(self):
        """Felder der neuen Position aus der Kopfzeile (leer ohne Kopfzeile)."""
        if not self.neu:
            return {}
        return dict(artikel=self.k_artikel.text().strip() or None, bezeichnung=self.k_bezeichnung.text().strip() or None,
                    profil_id=self.p.get("profil_id"), werkstoff_id=self.k_werkstoff.currentText() or None,
                    laenge=self.k_laenge.value() or None, stueck=self.k_stueck.value() or None)

    def kopf_fehler(self):
        if not self.neu:
            return []
        f = []
        if self.k_profil.currentText() not in self.k.profile:
            f.append("Profil aus den Stammdaten wählen.")
        if not self.k_laenge.value():
            f.append("Teilelänge eingeben.")
        return f

    def bezug_b_nachfuehren(self, alt, neu):
        """Teilelänge geändert: Konturen mit Lage ab Ende B (Bezug im Eigenschaften-Feld) behalten ihren Abstand zu
        Ende B, die Mitte ab Ende A wandert mit."""
        if not alt or not neu or abs(neu - alt) < 1e-9 or not hasattr(self, "tabelle"):
            return
        self.tabelle.blockSignals(True)
        for r in range(self.tabelle.rowCount()):
            eig = getattr(self.tabelle.cellWidget(r, 0), "eig", None) or {}
            x = _zahl(self.tabelle.item(r, LAGE_SPALTE).text())
            if str(eig.get("bezug", "")).endswith("_b") and x is not None:
                self.tabelle.item(r, LAGE_SPALTE).setText(rechnen.zahl(round(x + neu - alt, 3), 3))
        self.tabelle.blockSignals(False)

    def _kopf_geaendert(self, *_):
        self.bezug_b_nachfuehren(sw._z(self.p.get("laenge")), self.k_laenge.value())
        self.p = dict(self.p, werkstoff_id=self.k_werkstoff.currentText() or None, laenge=self.k_laenge.value() or None,
                      stueck=self.k_stueck.value() or None)
        pid = self.p.get("profil_id")
        if pid in self.k.profile:       # Außenradius hängt am Werkstoff (Aluminium: scharfkantig)
            self.profil = rechnen.profil_im_angebot(self.k.profile[pid], self.kopf, pid, self.p.get("werkstoff_id"),
                                                    self.k)
            self.r_aussen = self.radius_angebot()
        if hasattr(self, "skizze"):
            self.skizze.laenge = self.p["laenge"]
            self._info_zeigen()
            self.rechnen()

    def _profil_gewaehlt(self, pid):
        if pid in self.k.profile and pid != self.p.get("profil_id"):
            form = self.k.profile[pid].get("form")
            if self.neu and self.k_form.currentText() not in (profil_neu.ALLE, form):     # eingetippt: Form folgt
                self.k_form.blockSignals(True)
                self.k_form.setCurrentText(form)
                self.k_form.blockSignals(False)
                self._form_gewaehlt(form)
            self.profil_setzen(pid)

    def profil_setzen(self, pid):
        """Anderes Profil: Querschnitt, Konturgrenzen, Enden, Naht, Seiten und Skizze passend neu aufbauen; die
        Eingaben bleiben (Seiten, die das Profil nicht hat, fallen auf die erste Fläche)."""
        e = self.eingaben()
        self.p = dict(self.p, profil_id=pid)
        self.profil = rechnen.profil_im_angebot(self.k.profile[pid], self.kopf, pid, self.p.get("werkstoff_id"), self.k)
        e.pop("r_aussen", None)                     # Radius gehört zu Profil + Werkstoff: der des neuen Profils
        self.r_aussen = self.radius_angebot()
        self.r_step = None
        self.grenzen = rechnen.kontur_regel(rechnen.maschine(self.kopf, self.k), rechnen.wand_schneiden(self.profil))
        self.qs = sk.Querschnitt(self.profil)
        form = self.profil.get("form")
        self.kasten = form in ("Quadratrohr", "Rechteckrohr")
        for s_ in ("a", "b"):
            self.achse[s_].setEnabled(form != "Rundrohr")
            self.sattel[s_].setEnabled(form == "Rundrohr")
            if form != "Rundrohr":
                self.sattel[s_].setValue(0)
            self.richtung[s_].setEnabled(form in sw.MIT_RICHTUNG)
            self.gegen_knopf[s_].setEnabled(form in dd.ENDE_FORMEN)
            if form not in dd.ENDE_FORMEN and self.gegen.get(s_):
                self.gegen[s_] = None
                self._gegen_text(s_)
            self.kontur_knopf[s_].setEnabled(not sk._offen(self.qs))
            if sk._offen(self.qs) and self.kontur.get(s_):
                self.kontur[s_] = None
                self._kontur_text(s_)
        self.naht_form = naht.form_von(self.profil)
        alt = self.naht_winkel
        neu_ = self._naht_winkel_bauen(self.naht_werte_roh())
        self.enden_raster.replaceWidget(alt, neu_)
        alt.deleteLater()
        self.naht_winkel = neu_
        for w_ in (self.naht_vorgabe, self.naht_quelle):
            w_.setEnabled(self.naht_form is not None)
        self.skizze.profil, self.skizze.qs = self.profil, self.qs
        # Konturen aus dem STEP-Import: für den neuen Querschnitt neu rechnen bzw. Umriss übertragen (3b)
        e, self._umstell_hinweise, _, _ = sw.konturen_umstellen(e, dict(self.profil, profil_id=pid))
        self.tabelle.setRowCount(0)
        for z in e["konturen"]:
            self.zeile_neu(z, rechnen_=False)
        if hasattr(self, "step_info") and hasattr(self, "_ende_step"):
            self._step_hinweis()
        self._info_zeigen()
        self.rechnen()

    def naht_werte_roh(self):
        """Gewählter Nahtwinkel (Bezug Breitseite oben) oder None."""
        w = getattr(self, "naht_winkel", None)
        if w is None:
            return None
        return NAHT_WAHL.get(w.currentText()) if isinstance(w, QComboBox) else w.value()

    def _naht_winkel_bauen(self, w0):
        if self.naht_form in ("Quadratrohr", "Rechteckrohr"):
            w = QComboBox()        # nur 0°/90°/180°/270° (Patrick 22.10.2026)
            w.addItems(list(NAHT_WAHL))
            if isinstance(w0, (int, float)):
                n90 = round(float(w0) / 90) % 4 * 90.0
                w.setCurrentText(next(t for t, v in NAHT_WAHL.items() if v == n90))
            w.currentTextChanged.connect(self.rechnen)
        else:
            w = RechenSpin()
            w.setRange(0, 359.9)
            w.setDecimals(1)
            w.setSuffix(" °")
            w.setWrapping(True)
            w.setValue(float(w0) if isinstance(w0, (int, float)) else 0.0)
            w.valueChanged.connect(self.rechnen)
        w.setToolTip("Lage der Naht von Ende A gesehen: 0° oben, 90° vorne (rechts), 180° unten, 270° hinten (links); "
                     "Rechteckrohr mit der Breitseite oben")
        w.setEnabled(self.naht_form is not None)
        return w

    # ------------------------------------------------------------------ STEP und Schweißnaht
    def _step_enden(self, e):
        """Gemessene Enden merken (gelten, solange Winkel, Achse, Sattel und Richtung bleiben) und anzeigen."""
        self._ende_step = {}
        # Nasen einer Steckverbindung (Editor der Schweißbaugruppe): gehören zum Teil, bleiben auch beim Laden einer
        # Vorlage oder eines anderen Teils am Ende, solange es die Verbindung gibt
        if not hasattr(self, "_nasen"):
            self._nasen = {s: (e.get(s) or {})["nasen"] for s in ("a", "b") if (e.get(s) or {}).get("nasen")}
        for s in ("a", "b"):
            x = e.get(s) or {}
            gm = self.gemessen_text[s]
            if sw._z(x.get("gemessen")):
                # alles Gemessene (auch Umriss und Schwenk eines komplexen Endes, sonst ist eine Ausklinkung im Editor
                # gerade, Patrick 26.10.2026), nur nicht, was die Eingabefelder des Endes selbst setzen
                # eine in 3D übernommene (ebene) STEP-Gehrung braucht 'aussen_mass' nicht (3D = wie gezeichnet); so
                # wird sie beim Umstellen auf 2D an der langen Seite kürzer wie jede 2D-Gehrung (Patrick 28.10.2026)
                eben_3d = x.get("d3") is True and e.get("d3") is True
                self._ende_step[s] = (self._ende_werte(s), {k_: v for k_, v in x.items() if v is not None
                                                            and k_ not in ENDE_FELDER
                                                            and not (eben_3d and k_ == "aussen_mass")})
                stil.flaeche(self.winkel[s], "ok")
                er = self._erkannt(s)
                gm.setText(f"<span style='color:{design.GRUEN}'>gemessen {rechnen.zahl(x['gemessen'], 1)} mm"
                           + (f", {x['form']}" if x.get("form") else "")
                           + (f", erkannt: {er[0]} (± {rechnen.zahl(er[1], 2)} mm)" if er else "")
                           + (" (3D-Ende, für andere Profile gerechnet)" if x.get("flaechen") else "") + "</span>")
            else:
                stil.flaeche(self.winkel[s], None)
                gm.setText("<span style='color:#595959'>–</span>")
            if s in getattr(self, "kontur_knopf", {}):
                self._kontur_text(s)            # Hinweis „aus der STEP erkannt“ am Knopf Endkontur
            if s in self._nasen:
                n = self._nasen[s]
                gm.setText(gm.text() + f" <span style='color:{design.AKZENT}'>· Steckverbindung {n.get('id', '')}: "
                           f"{n.get('anzahl', '')} Nasen (in der Schweißbaugruppe ändern)</span>")

    def _step_hinweis(self):
        konturen = [self.tabelle.cellWidget(r, 0) for r in range(self.tabelle.rowCount())]
        step = self._ende_step or any(getattr(c, "step", None) for c in konturen) or \
            getattr(self, "_umstell_hinweise", None)
        dxf = getattr(self, "_dxf_bericht", None)       # Import aus einer DXF-Zeichnung (dxf_uebernehmen)
        if not step and not dxf:
            self.step_info.setVisible(False)
            return
        if not step:
            self.step_info.setText(dxf)
            self.step_info.setVisible(True)
            return
        text = ("Werte aus dem <b>STEP-Import</b> (grün): Es gelten die gemessenen Schnittlängen, solange Art und Maße "
                "einer Zeile bzw. eines Endes unverändert bleiben.")
        if getattr(self, "_umstell_hinweise", None):
            text += f" <span style='color:{design.GELB_TEXT}'>Profil geändert: " + "; ".join(self._umstell_hinweise) + ".</span>"
        if self.aus_position:
            text += (f" <span style='color:{design.GELB_TEXT}'>Diese Position wurde ohne Konturliste importiert (vor Version "
                     "0.6.29): Bohrungen und Konturen stehen mit Größe und Länge da, ihre Lage ist unbekannt (in der "
                     "Skizze verteilt). <b>STEP neu einlesen …</b> holt Lage, Seite und Maße aus der Datei.</span>")
        self.step_info.setText(text)
        self.step_info.setVisible(True)

    def naht_werte(self):
        """Nahtfelder der Position wie im Dialog Schweißnaht (Winkel im Bezug Breitseite oben)."""
        if self.naht_form is None:
            return {}
        v = self.naht_vorgabe.currentText()
        if v == naht.KEINE:
            return dict(naht_vorgabe=None, naht_winkel=None, naht_quelle=None)
        if v == naht.UNBEKANNT:
            return dict(naht_vorgabe=v, naht_winkel=None, naht_quelle=None)
        w = NAHT_WAHL[self.naht_winkel.currentText()] if isinstance(self.naht_winkel, QComboBox) else \
            naht.normieren(self.naht_winkel.value())
        return dict(naht_vorgabe=v, naht_winkel=w, naht_quelle=self.naht_quelle.currentText())

    def muster_geaendert(self):
        """{'muster': …}, wenn das Häkchen Muster umgeschaltet wurde, sonst leer."""
        return self.muster_haken.geaendert() if hasattr(self, "muster_haken") else {}

    def naht_geaendert(self):
        """Nahtfelder, wenn sie im Dialog geändert wurden (sonst leer: bestehende Werte bleiben unangetastet)."""
        neu = self.naht_werte()
        if neu == self._naht_start:
            return {}
        if not neu.get("naht_vorgabe"):
            neu["querschnitt_lage"] = None
        return neu

    def _naht_anzeigen(self):
        if not hasattr(self, "naht_info"):
            return None
        fest = self.naht_vorgabe.currentText() == naht.FEST and self.naht_form is not None
        self.naht_winkel.setEnabled(fest)
        self.naht_quelle.setEnabled(fest)
        if self.naht_form is None:
            self.naht_info.setText("<span style='color:#595959'>nur Rund-, Quadrat- und Rechteckrohr</span>")
            return None
        w = self.naht_werte()
        if fest:
            s = naht.seite(self.profil, w["naht_winkel"])
            self.naht_info.setText(f"<span style='color:{design.ROT}'>SN: {s['text']}</span> – Drehen gesperrt")
            return w["naht_winkel"]
        self.naht_info.setText("<span style='color:#595959'>" + (
            "unbekannt: wird nicht gedreht" if self.naht_vorgabe.currentText() == naht.UNBEKANNT else
            "frei: Optimierung darf um die eigene Achse drehen") + "</span>")
        return None

    def _ursprung_neu(self):
        """Nach einem Import (STEP neu einlesen, DXF): dieser Stand ist der neue Ursprung zum Zurücksetzen."""
        self._mess_extra.pop(sw.URSPRUNG, None)
        self._mess_extra[sw.URSPRUNG] = sw.ursprung_merken(self.eingaben(), neu=True)[sw.URSPRUNG]

    def ende_a(self):
        """Ende A/B dieses Teils ('' automatisch, 'umgekehrt', 'datei') oder None (nie gewählt: wie eingestellt)."""
        return self._mess_extra.get("ende_a")

    def _ende_a_anzeigen(self):
        i = self.ende_a_wahl.findData(self.ende_a() or "")
        self.ende_a_wahl.setCurrentIndex(max(i, 0))

    def _ende_a_gewaehlt(self, vorschau=None):
        wert = self.ende_a_wahl.currentData() or ""
        if wert == (self.ende_a() or ""):
            return False
        ok = self.step_einlesen(vorschau=vorschau, enden=wert)
        self._ende_a_anzeigen()             # abgebrochen: alte Wahl zurück
        return ok

    def _step_lesen(self, enden):
        import inspect
        try:
            mit = "enden" in inspect.signature(self.step_lesen).parameters
        except (TypeError, ValueError):
            mit = False
        return self.step_lesen(enden=enden) if mit and enden is not None else self.step_lesen()

    def step_einlesen(self, messwerte=None, vorschau=None, teilwahl=None, enden=None):
        """STEP-Datei messen (oder fertige Messwerte) und die Eingaben daraus setzen. Mehrere Rohrteile: Auswahl,
        das Teil mit der Artikelnummer der Position zuerst. Hat der Editor schon Konturen oder Gehrungen, zeigt eine
        Vorschau vor dem Überschreiben, was sich ändert (neu_einlesen.vergleich, Plan Teil C); von Hand gesetzte Werte
        (Gewinde, Senkung, Flowdrill, Gravurtext) bleiben an gleichen Konturen erhalten. vorschau(zeilen, behalten)
        ersetzt den Dialog: None = abbrechen, True = mit Handwerten, False = ohne. Ergebnis: True = übernommen."""
        from . import neu_einlesen
        modus = enden if enden is not None else self.ende_a()
        if messwerte is None:
            if self.step_lesen is None:
                return False
            messwerte = self._step_lesen(modus)
        teile = [m for m in messwerte or () if m.get("profilform") and float(m.get("laenge") or 0) > 0
                 and m.get("konturen_liste")]
        formen = set(getattr(self.k, "profilformen", None) or ())
        if formen and any(m.get("profilform") in formen for m in teile):
            teile = [m for m in teile if m.get("profilform") in formen]       # Bleche und Kantteile nicht (A7)
        if not teile:
            einblendung.melden(self, "In der Datei wurde kein Rohrteil mit Konturliste "
                                    "gemessen.")
            return False
        teile.sort(key=lambda m: str(m.get("artikel")) != str(self.p.get("artikel")))
        m = teile[0]
        if len(teile) > 1 and str(m.get("artikel")) != str(self.p.get("artikel")):
            # Teilwahl mit 3D-Bild (Plan Teil C, A7); teilwahl(alle, wählbare) ersetzt den Dialog (Tests)
            if teilwahl is not None:
                m = teilwahl(list(messwerte), teile)
            elif getattr(getattr(self.parent(), "f", None), "stumm", False):
                m = teile[0]
            else:
                m = TeilWahlDialog(self, list(messwerte), teile, self.p.get("artikel")).wahl()
            if m is None:
                return False
        e = step_eingaben(m, self.profil)
        if not e:
            einblendung.melden(self, "Die Messung enthält keine Konturen und Enden.")
            return False
        alt = self.eingaben()
        laenge = float(m.get("laenge") or 0)
        hat_inhalt = bool(alt.get("konturen")) or any(
            abs(sw._z((alt.get(s_) or {}).get("winkel"))) > 0.05 for s_ in ("a", "b"))
        behalten = []
        if hat_inhalt:
            neu_u = sw.konturen_umstellen(sw.lesen(json.dumps(e)), dict(self.profil,
                                                                        profil_id=self.p.get("profil_id")))[0]
            pid_datei = self._mess_profil_text(m)
            zeilen = neu_einlesen.vergleich(alt, neu_u, self.p.get("laenge"), laenge, self.p.get("profil_id"),
                                            pid_datei)
            mit_hand, behalten = neu_einlesen.handwerte(alt, neu_u, laenge)
            # „Profil aus Datei übernehmen“ (A6) nur, wenn das gemessene Profil in den Stammdaten steht
            wechsel = pid_datei if pid_datei in self.k.profile and pid_datei != self.p.get("profil_id") and \
                not self.neu else None
            if vorschau is not None:
                antwort = vorschau(zeilen, behalten)
            elif getattr(getattr(self.parent(), "f", None), "stumm", False) or (
                    neu_einlesen.unveraendert(zeilen) and not behalten):
                antwort = True
            else:
                antwort = NeuEinlesenVorschau(self, zeilen, behalten, m, wechsel).antwort()
            if antwort is None:
                return False
            if antwort == PROFIL_UEBERNEHMEN and wechsel:
                # Position auf das gemessene Profil umstellen (gespeichert beim Übernehmen in die Position), dann
                # Messung und Handwerte für das neue Profil neu aufbauen
                self.profil_setzen(wechsel)
                self.profil_aus_datei = wechsel
                e = step_eingaben(m, self.profil)
                neu_u = sw.konturen_umstellen(sw.lesen(json.dumps(e)), dict(self.profil, profil_id=wechsel))[0]
                mit_hand, behalten = neu_einlesen.handwerte(alt, neu_u, laenge)
            if antwort and behalten and len(mit_hand["konturen"]) == len(e.get("konturen") or ()):
                for z_e, z_u, z_h in zip(e["konturen"], neu_u["konturen"], mit_hand["konturen"]):
                    z_e.update({k_: z_h[k_] for k_ in ("art", "D", "gewinde", "text") if z_h.get(k_) != z_u.get(k_)})
                if mit_hand.get("gravur") and not e.get("gravur"):
                    e["gravur"] = mit_hand["gravur"]
            else:
                behalten = []
        self.aus_position = False
        self.eingaben_setzen(e, mit_messung=True)
        if enden is not None:           # Ende A/B dieses Teils gewählt: gespeichert mit der Technik der Position
            self._mess_extra["ende_a"] = enden
        self._ursprung_neu()
        if behalten:
            einblendung.melden(self, "STEP neu eingelesen, von Hand gesetzte Werte behalten: " + ", ".join(behalten))
        elif getattr(self, "profil_aus_datei", None):
            einblendung.melden(self, f"STEP neu eingelesen, Profil aus der Datei übernommen: {self.profil_aus_datei}.")
        elif isinstance(self.p.get("laenge"), (int, float)) and abs(laenge - self.p["laenge"]) > 0.5:
            einblendung.melden(self, f"Hinweis: Die Datei misst {rechnen.zahl(laenge, 1)} mm, "
                                    f"die Position hat {rechnen.zahl(self.p['laenge'], 1)} mm Teilelänge.")
        return True

    # ------------------------------------------------ STEP-Datei ins Editor-Fenster ziehen (Plan Teil C, A5)
    def _gezogene_step(self, ereignis):
        """Erste gezogene CAD-Datei (STEP/IGES) oder None; nur, wenn der Editor neu einlesen kann."""
        from pathlib import Path
        from .step import CAD_ENDUNGEN
        if self.step_lesen is None or not ereignis.mimeData().hasUrls():
            return None
        return next((Path(u.toLocalFile()) for u in ereignis.mimeData().urls() if u.isLocalFile()
                     and Path(u.toLocalFile()).suffix.lower() in CAD_ENDUNGEN), None)

    def dragEnterEvent(self, ereignis):
        if self._gezogene_step(ereignis) is not None:
            ereignis.acceptProposedAction()
        else:
            super().dragEnterEvent(ereignis)

    def dropEvent(self, ereignis):
        pfad = self._gezogene_step(ereignis)
        if pfad is None:
            return super().dropEvent(ereignis)
        ereignis.acceptProposedAction()
        self.step_datei_einlesen(pfad)

    def step_datei_einlesen(self, pfad, vorschau=None):
        """Eine STEP-Datei (ins Fenster gezogen) messen und wie „STEP neu einlesen“ mit Vorschau übernehmen."""
        seite = self.parent()
        if not hasattr(seite, "step_messen"):
            return False
        messwerte = seite.step_messen(dateien=[str(pfad)])
        return bool(messwerte) and self.step_einlesen(messwerte, vorschau=vorschau)

    def _mess_profil_text(self, m):
        """Profil der Messung als Profil-ID der Stammdaten, wenn es eines mit gleicher Form und gleichen Maßen gibt
        (dann vergleichbar mit dem Profil der Position), sonst None (kein Hinweis)."""
        try:
            form, a, b, t = m.get("profilform"), float(m.get("abm_a") or 0), float(m.get("abm_b") or 0), \
                float(m.get("wandstaerke") or 0)
        except (TypeError, ValueError):
            return None
        eigen = self.profil
        if not form or not a:
            return None

        def passt(pr):
            pa, pb = float(pr.get("a") or 0), float(pr.get("b") or pr.get("a") or 0)
            return pr.get("form") == form and {round(pa, 1), round(pb, 1)} == {round(a, 1), round(b or a, 1)} and (
                not t or abs(float(pr.get("wand") or 0) - t) <= 0.11)
        if passt(eigen):
            return self.p.get("profil_id")
        k = getattr(self, "k", None)
        for pid, pr in (getattr(k, "profile", None) or {}).items():
            if passt(pr):
                return pid
        return f"{form} {rechnen.zahl(a, 1)}x{rechnen.zahl(b or a, 1)}" + (f"x{rechnen.zahl(t, 1)}" if t else "")

    def zeichnung_pdf(self, pfad=None):
        """Zeichnung als PDF (zeichnung.py). Ohne pfad: in die Ablage des Angebots schreiben und öffnen."""
        from . import zeichnung
        self.rechnen()
        einst = getattr(self.parent(), "einst", None) or {}
        eingaben = self.eingaben()
        erg = sw.rechnen(eingaben, self.profil, self.grenzen, self.gewinde, self.maschine, laenge=self._teil_laenge())

        def schreiben(ziel):
            netz = None
            if virtuell.ist_virtuell(eingaben) and self.db is not None and self.p.get("id"):
                from .ansicht3d import entpacken
                netz = entpacken(self.db.netz(self.p["id"]))
            zeichnung.zeichnung_pdf(ziel, self.kopf, self.p, self.profil,
                                    sw.mit_angenommener_richtung(ohne_3d(eingaben), self.profil), erg, self.naht_werte(), einst,
                                    self.schneidzeit(), netz=netz)
        if pfad is not None:
            schreiben(pfad)
            return pfad
        seite = self.parent()
        if not hasattr(seite, "_ziel"):
            return None
        ziel = seite._ziel(f"Zeichnung Pos {self.p.get('pos') or ''} {self.p.get('artikel') or ''}".strip(), ".pdf")
        return seite._schreiben("Zeichnung", ziel, schreiben)

    def step_speichern(self, pfad=None):
        """Teil als STEP mit echtem Volumenkörper (step_export, Plan 3D-Editor 3E-8): Gehrungen, Ausklinkungen,
        Konturen, Nasen und Gravuren wie im 3D-Modell. Ohne pfad: Dateidialog im Ordner des Angebots."""
        from . import step_export
        seite = self.parent()
        if virtuell.ist_virtuell(self._mess_extra) and hasattr(seite, "virtuell_step_speichern"):
            # virtuelles Bauteil: der gemessene Körper mit Stegen (genau wie die STEP), nicht aus den Eingaben gebaut
            zeile = next((i for i, q in enumerate(seite.positionen) if q.get("id") == self.p.get("id")), None)
            if zeile is not None:
                return seite.virtuell_step_speichern(zeile, pfad)
        if getattr(self, "biegerohr", None):
            einblendung.melden(self, "Ein Biegerohr kommt aus der STEP-Datei des Kunden: "
                                    "bitte diese weitergeben, der STEP-Export baut nur gerade Rohre.")
            return None
        self.rechnen()
        laenge = self.k_laenge.value() if getattr(self, "neu", False) and hasattr(self, "k_laenge") \
            else self.p.get("laenge")
        try:
            from . import gravur_platzhalter
            from .anbau import eingaben_mit_gravur
            g_text, g_h = gravur_platzhalter.step_gravur(self.p, getattr(self, "kopf", None))
            plan = step_export.rohr_teil(eingaben_mit_gravur(self.eingaben(), self.p), self.profil, laenge,
                                         step_export.teilname(self.p),
                                         grenze=self.schwenk_grenze(), artikel=g_text, gravur_h=g_h)
        except (ValueError, TypeError, ZeroDivisionError) as x:
            bausteine.warnen(self, "STEP speichern", f"Kein 3D-Modell aus den Eingaben: {x}")
            return None
        if self.knick:
            plan["meldungen"].append("Knickrahmen: als gestrecktes Rohr mit V-Ausschnitten (vor dem Knicken)")
        name = f"Pos {self.p.get('pos') or ''} {self.p.get('artikel') or ''}".strip()
        netz, versatz = self._mutter_netz(), None
        if netz:                # Prüfung gegen die Mutter-STEP: Ende A wie in der Datei (Nasen ragen davor hinaus)
            from . import steckverbindung as stv
            plan["erwartet"] = step_export.erwartet_rohr(self.eingaben())
            nb = stv.nasen((self.eingaben() or {}).get("a"))
            versatz = -float(nb.get("laenge_plus") or 0) if nb else 0.0
        return step_export.speichern_dialog(self, plan, name, pfad, netz=netz, rohr_versatz=versatz)

    def _mutter_netz(self):
        """Netz der Position aus dem STEP-Import (mit der Mutter-STEP), sonst None."""
        if getattr(self, "knick", None) or self.db is None or not self.p.get("id") or not hasattr(self.db, "netz"):
            return None
        from .ansicht3d import entpacken
        netz = entpacken(self.db.netz(self.p["id"])) or {}
        return netz if netz.get("mutter") else None

    def dxf_importieren(self, pfad=None, zuordnung=None):
        """Rohrteil aus einer DXF-Zeichnung mit Ansichten übernehmen (Plan 3E-12, dxf_rohr): Enden, Konturen und
        Teilelänge; bei einer neuen Position auch Profil (wenn in den Stammdaten), Werkstoff, Artikel und Bezeichnung.
        Unsichere Zeichnung (3E-15): erst das Zuordnungsfenster; zuordnung(d) bedient es statt exec (Tests).
        Ohne pfad: Dateidialog. Ergebnis: True = übernommen."""
        from pathlib import Path

        from PySide6.QtWidgets import QFileDialog

        from . import dxf_rohr_dialog
        if pfad is None:
            ordner = (self.db.einstellung("dxf_ordner") if self.db else None) or ""
            pfad, _ = QFileDialog.getOpenFileName(self, "DXF importieren", str(ordner), "DXF-Dateien (*.dxf *.DXF)")
            if not pfad:
                return False
            if self.db and not self.db.nur_lesen:
                self.db.einstellung_setzen("dxf_ordner", str(Path(pfad).parent))
        try:
            erg = dxf_rohr_dialog.rohr_erkennen(self, self.db, pfad, dialog=zuordnung, auch_fehler=True)
        except (OSError, ValueError) as x:
            bausteine.warnen(self, "DXF importieren", str(x))
            return False
        if erg.get("abgebrochen"):
            return False
        if not erg["ok"]:
            einblendung.melden(self, "Keine Rohrzeichnung erkannt. " +
                                    " ".join(erg["warnungen"]))
            return False
        self.dxf_uebernehmen(erg, Path(pfad).name)
        return True

    def dxf_uebernehmen(self, erg, dateiname=""):
        """Ergebnis von dxf_rohr.erkennen in den Editor; Bericht in der Hinweiszeile."""
        from . import dxf_rohr
        pid = dxf_rohr.profil_id(erg["profil"], self.k.profile)
        zeilen = dxf_rohr.bericht(erg, pid)
        if pid and pid != self.p.get("profil_id"):
            if self.neu:
                self.k_profil.setCurrentText(pid)           # baut Querschnitt und Seiten neu (profil_setzen)
            else:
                zeilen.append(f"Die Zeichnung zeigt {pid}, die Position hat {self.p.get('profil_id')}: das Profil "
                              "der Position ändern, wenn die Zeichnung gilt.")
        if self.neu:
            wst = dxf_rohr.werkstoff_id(erg, self.k.werkstoffe, dateiname)
            if wst:
                self.k_werkstoff.setCurrentText(wst)
            if erg.get("artikel") and not self.k_artikel.text().strip():
                self.k_artikel.setText(erg["artikel"])
            if erg.get("name") and not self.k_bezeichnung.text().strip():
                self.k_bezeichnung.setText(erg["name"])
        self.aus_position = False
        self._dxf_bericht = "<br>".join(zeilen)
        self.eingaben_setzen(erg["eingaben"])
        self._ursprung_neu()
        if erg.get("laenge"):           # PDF-Zeichnung (W7) ohne Längenangabe: von Hand eintragen
            self.laenge_setzen(erg["laenge"])

    # ------------------------------------------------------------------ Eingaben
    def zeile_neu(self, z, rechnen_=True):
        self.tabelle.blockSignals(True)
        r = self.tabelle.rowCount()
        self.tabelle.insertRow(r)
        art = QComboBox()
        art.addItems(sw.ARTEN)
        art.setCurrentText(z.get("art") or sw.BOHRUNG)
        art.currentTextChanged.connect(lambda _=None, art=art: self._art_geaendert(art))
        self.tabelle.setCellWidget(r, 0, art)
        werte = [z.get("anzahl")] + [z.get(k_) for k_, _ in sw.MASSE.get(art.currentText(), ())]
        werte += [None] * (4 - len(werte)) + [z.get("x"), z.get("abstand")]
        for c, v in enumerate(werte, start=1):
            self.tabelle.setItem(r, c, QTableWidgetItem(rechnen.zahl(v, 3) if isinstance(v, (int, float)) else
                                                        v if isinstance(v, str) else ""))
        seite = QComboBox()
        seite.addItems(sk.seiten_anzeige(self.qs))
        if self.qs.r:
            seite.setEditable(True)         # Rundrohr: auch freier Winkel, z. B. 45°
            seite.setToolTip("Winkel am Umfang, Blick von Ende A: 0° oben, 90° vorne, 180° unten, 270° hinten")
            w = sk.winkel_aus_text(z.get("seite"))
            seite.setCurrentText(sk.winkel_text(w) if w is not None else self.qs.seiten()[0])
        else:
            seite.setToolTip("Fläche, auf der die Kontur liegt, von Ende A gesehen (siehe Ansicht von A in der Skizze)"
                             + ("; Rechteck- und Quadratrohr nur 0°, 90°, 180°, 270°" if self.kasten else ""))
            seite.setCurrentText(sk.seite_anzeige(self.qs, z.get("seite") if z.get("seite") in self.qs.seiten()
                                                  else self.qs.seiten()[0]))
        seite.currentTextChanged.connect(self.rechnen)
        self.tabelle.setCellWidget(r, SEITE_SPALTE, seite)
        quer = QTableWidgetItem(rechnen.zahl(z["q"], 3) if isinstance(z.get("q"), (int, float)) else "")
        if self.qs.r:
            quer.setFlags(quer.flags() & ~Qt.ItemIsEditable)
            quer.setToolTip("Rundrohr: Lage am Umfang über den Winkel in der Spalte Seite")
        else:
            quer.setToolTip("Versatz quer zur Mitte der Fläche [mm] (+ in Richtung der nächsten Fläche)")
        self.tabelle.setItem(r, QUER_SPALTE, quer)
        d3 = QTableWidgetItem("")
        d3.setFlags((d3.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsEditable)
        d3.setCheckState(Qt.Checked if z.get("d3") else Qt.Unchecked)
        d3.setToolTip(SPALTEN_HILFE[D3_SPALTE])
        self.tabelle.setItem(r, D3_SPALTE, d3)
        for spalte, schl in ((NL_SPALTE, "neigung_l"), (NQ_SPALTE, "neigung_q")):
            cb = QComboBox()
            cb.setEditable(True)
            cb.addItems(SCHNELLWAHL)
            v = z.get(schl)
            cb.setCurrentText(winkel_anzeige(v) if isinstance(v, (int, float)) else str(v) if v else "0°")
            cb.setToolTip(SPALTEN_HILFE[spalte] + ". Schnellauswahl oder Zahl eingeben; über der Grenze der Maschine "
                                                  "wird begrenzt")
            cb.currentTextChanged.connect(self.rechnen)
            self.tabelle.setCellWidget(r, spalte, cb)
        self.tabelle.setItem(r, TEXT_SPALTE, QTableWidgetItem(z.get("text") or ""))
        g = QComboBox()
        g.addItems([GEWINDE_AUTO, GEWINDE_KEIN] + [n for n, _ in self.gewinde or KERNLOCH])
        g.setToolTip(SPALTEN_HILFE[GEWINDE_SPALTE])
        if "gewinde" in z:
            g.setCurrentText(z["gewinde"] or GEWINDE_KEIN)
        g.currentTextChanged.connect(self.rechnen)
        self.tabelle.setCellWidget(r, GEWINDE_SPALTE, g)
        self._kopf_hinweise(r)
        art.quer = bool(z.get("quer"))
        # Eigenschaften je Kontur (3E-4, nur im Eigenschaften-Feld): Drehwinkel, Bezug der Lage, Schnittrichtung, Wände
        art.eig = {k_: z[k_] for k_ in EIGENSCHAFTEN if z.get(k_) not in (None, "", 0)}
        # echter Umriss (Sonderkontur, Gravur aus dem STEP-Import): bleibt, solange die Art bleibt
        extra = {k_: z[k_] for k_ in ("umriss", "umriss_innen", "umriss_step", "schwenk", "gemessen_step", "waende", "tiefe", "messprofil", "quelle", "ende_teil", "muendung",
                                          "artikel") if z.get(k_) is not None}
        if z.get("art") == sw.AUSSCHNITT:   # Ausschnitt mit Tiefe: Tiefe ist Maß 3, der Umriss folgt aus dem Profil
            extra = {}
        art.extra = (art.currentText(), extra) if extra else None
        art.umriss_bezug = self._umriss_bezug(r)
        if sw._z(z.get("gemessen")):        # aus dem STEP-Import: gemessene Länge, solange die Maße bleiben
            art.step = (art.currentText(), self._mass_texte(r), {k_: z[k_] for k_ in ("gemessen", "huelle_gemessen")
                                                                 if z.get(k_) is not None})
            if sw.anderer_querschnitt(z, self.profil):      # nicht umrechenbar: gelb zum Prüfen
                art.setToolTip(f"gemessen an einem anderen Querschnitt ({str(z['messprofil']).split('|')[0]}), nicht "
                               f"umrechenbar: gemessene Schnittlänge {rechnen.zahl(z['gemessen'], 1)} mm gilt, bitte "
                               "prüfen")
                self.tabelle.item(r, 1).setBackground(stil.farbe(design.GELB_FLAECHE))
            else:
                art.setToolTip(f"aus dem STEP-Import: gemessene Schnittlänge {rechnen.zahl(z['gemessen'], 1)} mm "
                               "(gilt, solange Art und Maße unverändert bleiben)")
                self.tabelle.item(r, 1).setBackground(stil.farbe(design.GRUEN_FLAECHE))
        self.tabelle.blockSignals(False)
        if rechnen_:
            self.rechnen()

    def _umriss_bezug(self, r):
        """Maße und Neigung einer Zeile, für die ein gemessener Umriss gilt."""
        nw = [self.tabelle.cellWidget(r, sp) for sp in (NL_SPALTE, NQ_SPALTE)]
        return self._mass_texte(r) + tuple(w.currentText() if w is not None else "" for w in nw)

    def _mass_texte(self, r):
        return tuple(self.tabelle.item(r, 2 + i).text() for i in range(3))

    def _gegen_text(self, s):
        g = self.gegen.get(s)
        k = self.gegen_knopf[s]
        k.setText(f"auf {sw.gegen_text(g)} …" if g else "Gegenrohr …")
        k.setToolTip("Gegenrohr ändern oder entfernen" if g else
                     "Ende auf ein Gegenrohr setzen (rund oder rechteckig, schräg, mit Versatz)")

    def _erkannt(self, s):
        """(Text, Abweichung, Kontur) der aus der STEP erkannten Konturart des Endes s (gemessener Umriss, solange das
        Ende wie gemessen ist) oder None."""
        from . import endkontur
        x = (getattr(self, "_ende_step", {}).get(s) or (None, {}))[1]
        er = x.get("kontur_erkannt") if isinstance(x, dict) else None
        k = endkontur.lesen(er.get("kontur")) if isinstance(er, dict) else None
        if not (endkontur.erkannt_text(er) and x.get("umriss")):
            return None
        # mit Freimachung nicht vorbelegen: die Endkontur kennt keine Freimachung und ersetzte sonst den Umriss
        return endkontur.erkannt_text(er), sw._z(er.get("abweichung")), (None if er.get("freimachung") else k)

    def _kontur_text(self, s):
        from . import endkontur
        k = self.kontur.get(s)
        b = self.kontur_knopf[s]
        b.setText(f"{endkontur.text(k)} …" if k else "Endkontur …")
        er = None if k else self._erkannt(s)
        b.setToolTip("Endkontur ändern oder entfernen" if k else
                     f"Aus der STEP erkannt: {er[0]} (± {rechnen.zahl(er[1], 2)} mm). "
                     + ("Klick öffnet sie zum Bearbeiten; übernommen ersetzt sie den gemessenen Umriss" if er[2] else
                        "Der gemessene Umriss mit Freimachung bleibt maßgebend") if er else
                     "Freie Endkontur: schräg, V, U, S, Bogen, Stufen, Freiform oder mehrere überlagert")

    def endkontur(self, s, k=False):
        """Endkontur an Ende s setzen: k = dict bzw. None (entfernen); ohne k fragt der Dialog. Eine Endkontur ersetzt
        Gehrung, Ausklinkung und Gegenrohr dieses Endes (und umgekehrt)."""
        if k is False:
            from .endkontur_dialog import fragen
            m = rechnen.maschine(self.kopf, self.k) or {}
            alt = {kk: v for kk, v in self.eingaben_enden().get(s, {}).items()}
            er = None if self.kontur.get(s) else self._erkannt(s)      # aus der STEP erkannt: vorbelegt
            geaendert, k = fragen(self.profil, self.kontur.get(s) or (er[2] if er else None),
                                  "Ende A" if s == "a" else "Ende B", self, alt=alt,
                                  kerf=sw._z(m.get("schnittverlust")) or 0.2, laenge=sw._z(self.p.get("laenge")) or None)
            if not geaendert:
                return
        self.kontur[s] = k or None
        if k:
            for f in (self.winkel[s], self.winkel_b[s], self.sattel[s]):
                f.blockSignals(True)
                f.setValue(0)
                f.blockSignals(False)
            if self.gegen.get(s):
                self.gegen[s] = None
                self._gegen_text(s)
        self._kontur_text(s)
        self.rechnen()

    def eingaben_enden(self):
        """Enden, wie sie gerade eingegeben sind (für den Vergleich bisher/neu im Dialog Endkontur)."""
        try:
            e = self.eingaben()
        except (ValueError, TypeError, KeyError, AttributeError):
            e = {}
        return {s: e.get(s) or {} for s in ("a", "b")}

    def gegenrohr(self, s, g=False):
        """Gegenrohr an Ende s setzen: g = dict bzw. None (entfernen); ohne g fragt der Dialog. Ein Gegenrohr ersetzt
        Gehrung und Ausklinkung dieses Endes."""
        if g is False:
            from .gegenrohr_dialog import fragen
            geaendert, g = fragen(self.profil, self.gegen.get(s), "Ende A" if s == "a" else "Ende B", self)
            if not geaendert:
                return
        self.gegen[s] = g or None
        if g:
            for f in (self.winkel[s], self.winkel_b[s], self.sattel[s]):
                f.blockSignals(True)
                f.setValue(0)
                f.blockSignals(False)
            if self.kontur.get(s):          # Gegenrohr ersetzt die Endkontur
                self.kontur[s] = None
                self._kontur_text(s)
        self._gegen_text(s)
        self.rechnen()

    def _richtung_setzen(self, s, wert):
        """Längste Seite eines Endes anzeigen: 0/90/180/270° bzw. automatisch aus der Liste; eine gemessene Richtung
        dazwischen (Schrägschnitt zweiachsig aus der STEP, z. B. 323,9°) als eigener Eintrag „gemessen“, sonst ging
        sie im Editor verloren und der Schnitt lag gedreht (Patrick 27.10.2026)."""
        ri = self.richtung[s]
        ri.blockSignals(True)
        while ri.count() > len(sw.RICHTUNGEN):
            ri.removeItem(ri.count() - 1)
        if isinstance(wert, (int, float)) and not isinstance(wert, bool) and \
                all(v is None or abs(float(wert) % 360 - v) > 1e-6 for v in sw.RICHTUNGEN.values()):
            ri.addItem(f"gemessen ({rechnen.zahl(float(wert) % 360, 1)}°)", float(wert) % 360)
            ri.setCurrentIndex(ri.count() - 1)
        else:
            ri.setCurrentText(next((t for t, v in sw.RICHTUNGEN.items() if v is not None and isinstance(
                wert, (int, float)) and abs(float(wert) % 360 - v) < 1e-6), sw.AUTOMATISCH))
        ri.blockSignals(False)

    def _achse_zur_richtung(self, s):
        """Längste Seite von Hand gewählt (0/90/180/270°): „gekippt über“ passend stellen. Sonst rechnete die
        Schnittlänge über die andere Seite als 3D-Modell, Skizze und Export (Prüfreihe 16.11.2026: Rechteckrohr
        60×40, 45° bis 15 % daneben, nur als Fehler gemeldet)."""
        r = self._richtung_wert(s)
        a = self.achse[s]
        if r is None or float(r) % 90 or not a.isEnabled() or a.currentText() == sw.ACHSE_ZWEI:
            return
        soll = sw.achse_zu_richtung(self.profil, r)
        if a.currentText() != soll:
            a.blockSignals(True)
            a.setCurrentText(soll)
            a.blockSignals(False)

    def _richtung_wert(self, s):
        ri = self.richtung[s]
        if ri.currentIndex() >= len(sw.RICHTUNGEN):
            return ri.currentData()
        return sw.RICHTUNGEN.get(ri.currentText())

    def _ende_werte(self, s):
        return (self.winkel[s].value(), self.achse[s].currentText(), self.sattel[s].value(),
                self.richtung[s].currentText(), self.winkel_b[s].value(),
                json.dumps(self.gegen.get(s), sort_keys=True), json.dumps(self.kontur.get(s), sort_keys=True))

    def _art_geaendert(self, combo):
        for r in range(self.tabelle.rowCount()):
            if self.tabelle.cellWidget(r, 0) is combo:
                self._kopf_hinweise(r)
        self.rechnen()

    def _kopf_hinweise(self, r):
        """Tooltip je Maßzelle: welches Maß die Art an dieser Stelle braucht."""
        art = self.tabelle.cellWidget(r, 0).currentText()
        masse = sw.MASSE.get(art, ())
        g = self.tabelle.cellWidget(r, GEWINDE_SPALTE)
        if g is not None:
            g.setEnabled(art in sw.MIT_GEWINDE)
        for i in range(3):
            it = self.tabelle.item(r, 2 + i)
            if it is not None:
                it.setToolTip(masse[i][1] if i < len(masse) else "nicht benötigt")
                it.setFlags(it.flags() | Qt.ItemIsEditable if i < len(masse) else it.flags() & ~Qt.ItemIsEditable)
                if i >= len(masse):
                    it.setText("")

    def _entfernen(self):
        for r in sorted({i.row() for i in self.tabelle.selectedIndexes()}, reverse=True):
            self.tabelle.removeRow(r)
        self.rechnen()

    def _teil_laenge(self):
        """Teilelänge für den Rechner (Feld der neuen Position, sonst die Position)."""
        return self.k_laenge.value() if hasattr(self, "k_laenge") else self.p.get("laenge")

    def pruefung(self, eingaben=None):
        """Befunde der Fertigungsprüfung (dfm.rohr) für die aktuellen Eingaben und Teilelänge."""
        p = dict(self.p, technik=sw.speichern(eingaben or self.eingaben()),
                 laenge=self.k_laenge.value() if hasattr(self, "k_laenge") else self.p.get("laenge"))
        return dfm.rohr(p, self.profil, self.maschine, (self.tabellen or {}).get("pruefregeln"))

    def _pruefung_zeigen(self, eingaben):
        farbe = {dfm.FEHLER: design.ROT, dfm.WARNUNG: design.ORANGE, dfm.HINWEIS: design.GELB_TEXT}
        return [f"<span style='color:{farbe[b.stufe]}'>Prüfung {b.stufe}: {b.zeile()}</span>"
                for b in self.pruefung(eingaben)]

    def eingaben(self):
        konturen = []
        for r in range(self.tabelle.rowCount()):
            art = self.tabelle.cellWidget(r, 0).currentText()
            z = dict(art=art, anzahl=_zahl(self.tabelle.item(r, 1).text()))
            for i, (k_, _) in enumerate(sw.MASSE.get(art, ())):
                text = self.tabelle.item(r, 2 + i).text()
                z[k_] = text.strip() if k_ == "punkte" else _zahl(text)
            x = _zahl(self.tabelle.item(r, LAGE_SPALTE).text())
            if x is not None:
                z["x"] = x
            ab = _zahl(self.tabelle.item(r, ABSTAND_SPALTE).text())
            if ab:
                z["abstand"] = ab
            seite = sk.seite_name(self.qs, self.tabelle.cellWidget(r, SEITE_SPALTE).currentText())
            if self.qs.r:
                w = sk.winkel_aus_text(seite)
                if w:
                    z["seite"] = w
            elif seite != self.qs.seiten()[0]:
                z["seite"] = seite
            q = _zahl(self.tabelle.item(r, QUER_SPALTE).text())
            if q and not self.qs.r:
                z["q"] = q
            t = self.tabelle.item(r, TEXT_SPALTE).text().strip()
            if t:
                z["text"] = t
            if self.tabelle.item(r, D3_SPALTE).checkState() == Qt.Checked:
                z["d3"] = True
            g = self.tabelle.cellWidget(r, GEWINDE_SPALTE).currentText()
            if art in sw.MIT_GEWINDE and g != GEWINDE_AUTO:
                z["gewinde"] = "" if g == GEWINDE_KEIN else g
            for spalte, schl in ((NL_SPALTE, "neigung_l"), (NQ_SPALTE, "neigung_q")):
                text = self.tabelle.cellWidget(r, spalte).currentText()
                try:
                    v = dreid.winkel_zahl(text)
                except ValueError:
                    v = text                    # ungültig: schneidweg.rechnen meldet den Fehler
                if v:
                    z[schl] = v
            combo = self.tabelle.cellWidget(r, 0)
            if getattr(combo, "quer", False):
                z["quer"] = True
            z.update(getattr(combo, "eig", None) or {})
            kopien = sk.umlauf(self.qs, z)
            if kopien:
                z["kopien"] = kopien
            else:
                z.pop("wand", None)
                z.pop("umfang_n", None)
            step = getattr(combo, "step", None)
            if step and step[0] == art and step[1] == self._mass_texte(r):
                z.update(step[2])
            extra = getattr(combo, "extra", None)
            if extra and extra[0] == art:
                z.update(extra[1])
                if art not in (sw.SONDERKONTUR,) + sw.GRAVUREN and "umriss" in z and \
                        getattr(combo, "umriss_bezug", None) != self._umriss_bezug(r):
                    # gemessener Umriss einer Bohrung (schräg in 3D, Patrick 31.10.2026): gilt nur, solange Maße und
                    # Neigung wie gemessen bleiben, sonst zeichnet die Skizze wieder die Grundform
                    z.pop("umriss")
            # Sonderkontur mit schräger Schnittfläche: Häkchen 3D stellt zwischen Rand außen (3D) und innen (2D) um
            z = sw.sonder_3d(z, self.d3.isChecked())
            konturen.append(z)
        enden = {s: dict(winkel=self.winkel[s].value(), achse=self.achse[s].currentText(),
                         sattel=self.sattel[s].value() or None,
                         richtung=self._richtung_wert(s)) for s in ("a", "b")}
        for s in ("a", "b"):            # zweiachsig: Winkel über Höhe und Breite, winkel = Gesamtneigung der Ebene
            if enden[s]["achse"] == sw.ACHSE_ZWEI:
                w_h, w_b = self.winkel[s].value(), self.winkel_b[s].value()
                enden[s].update(winkel=round(sw.gesamtwinkel(w_h, w_b), 2), winkel_h=w_h, winkel_b=w_b)
        for s, (werte, gemessen) in self._ende_step.items():
            if self._ende_werte(s) == werte:
                enden[s].update(gemessen)
        for s in ("a", "b"):
            if self.gegen.get(s):
                enden[s]["gegen"] = dict(self.gegen[s])
            if self.kontur.get(s):
                enden[s]["kontur"] = json.loads(json.dumps(self.kontur[s]))
            if self.ende_3d[s].isChecked() and self.d3.isChecked():    # Gehrung in 3D nur mit 3D am Bauteil
                enden[s]["d3"] = True
            if s in getattr(self, "_nasen", {}):
                enden[s]["nasen"] = self._nasen[s]
        out = dict(enden, gravur=self.gravur.value() or None, konturen=konturen)
        out.update(self._mess_extra)
        if virtuell.ist_virtuell(self._mess_extra) and self.stege_ab.isChecked():
            out["stege_abtrennen"] = True
        if isinstance(getattr(self, "r_aussen", None), (int, float)):      # Außenradius je Teil (sonst Stammdaten/Norm)
            out["r_aussen"] = self.r_aussen
        if isinstance(getattr(self, "r_step", None), (int, float)):        # Eckradius der STEP-Datei
            out["r_step"] = self.r_step
            if getattr(self, "r_step_profil", None):
                out["r_step_profil"] = self.r_step_profil
        if self.d3.isChecked():
            out["d3"] = True
        elif dreid.kann_3d(rechnen.maschine(self.kopf or {}, self.k)):
            out["d3"] = False           # bewusst abgewählt: keine 3D-Vorgabe beim nächsten Öffnen
        if self.biegerohr:
            out["biegerohr"] = self.biegerohr
        if self.knick:
            out["knickrahmen"] = self.knick
        out = sw.v_ergaenzen(out, self.profil)
        neu = knickrahmen.nachfuehren(out, self.profil) if self.knick else None
        if neu:                 # Knick verschoben oder geändert: Schenkel folgen, gestreckte Länge bleibt
            self.knick = out["knickrahmen"] = neu
        return out

    # ------------------------------------------------------------------ Ergebnis
    def rechnen(self, *_):
        self._rechnen()
        if getattr(self, "editor", None) is not None:
            self.editor.geaendert()

    def verschneidungen(self):
        """P3.2 (Update-Plan 24.12.2026 Paket 5): Linien, an denen die anderen Rohre des Satzes dieses Rohr schneiden,
        für die Abwicklung (verschneidung.kurven); [] ohne Satz oder ohne Einbaulagen aus dem STEP-Import. Nur Anzeige;
        gemerkt je Länge und Querschnitt."""
        from . import protokoll, verschneidung
        laenge = getattr(getattr(self, "skizze", None), "laenge", None) or sw._z(self.p.get("laenge"))
        schl = (id(self.qs), laenge)
        if getattr(self, "_verschneidung", (None,))[0] == schl:
            return self._verschneidung[1]
        liste = []
        seite = self.parent()
        if self.p.get("satz") and self.db is not None and getattr(seite, "id", None) is not None:
            try:
                lage, nachbarn = verschneidung.nachbarn_im_satz(self.p, self.positionen, self.k.profile,
                                                                self.db.netze(seite.id))
                liste = verschneidung.kurven(self.qs, laenge, lage, nachbarn) if nachbarn else []
            except Exception as fehler:     # noqa: BLE001 – nur Anzeige, nie ein Fehler im Editor
                protokoll.warnung(f"Abwicklung: Verschneidungen nicht bestimmt ({type(fehler).__name__}: {fehler})")
                liste = []
        self._verschneidung = (schl, liste)
        return liste

    def radius_angebot(self):
        """Außenradius, den das Angebot für Profil + Werkstoff dieser Position festlegt, oder None."""
        return rechnen.radius_angebot(self.kopf, self.p.get("profil_id"), self.p.get("werkstoff_id"))

    def radius_setzen(self, r):
        """Außenradius (Quadrat-/Rechteckrohr) setzen; gilt beim Übernehmen für alle Positionen des Angebots mit
        gleichem Profil und Werkstoff. None = Stammdaten bzw. Norm."""
        self.r_aussen = float(r) if isinstance(r, (int, float)) and r >= 0 else None
        self.r_step = None              # eigener Radius statt des gemessenen der STEP-Datei
        self.rechnen()

    @staticmethod
    def _ergebnis_fuellen(t, erg):
        t.setRowCount(len(erg["schritte"]))
        for r, s in enumerate(erg["schritte"]):
            werte = (s["text"] + (" (Schätzung)" if s["schaetzung"] else ""), str(s["anzahl"]),
                     rechnen.zahl(s["laenge_stueck"], 1), rechnen.zahl(s["laenge"], 1), str(s["einstiche"]),
                     "–" if s["huelle"] is None else rechnen.zahl(s["huelle"], 1), s["klasse"])
            for c, v in enumerate(werte):
                it = QTableWidgetItem(v)
                if c:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                else:
                    it.setToolTip(v)        # schmale Spalte: ganzer Text beim Zeigen
                t.setItem(r, c, it)

    @tempo.gemessen("Schneidweg: rechnen")
    def _rechnen(self):
        eingaben = self.eingaben()
        erg = sw.rechnen(eingaben, self.profil, self.grenzen, self.gewinde, self.maschine, laenge=self._teil_laenge())
        self.ergebnis = erg
        t = self.ergebnis_tabelle
        kopf = t.horizontalHeader()
        # ResizeToContents misst sonst bei jedem setItem alle Zeilen neu (viele Konturen: Sekunden)
        kopf.setSectionResizeMode(QHeaderView.Fixed)
        t.setUpdatesEnabled(False)
        try:
            self._ergebnis_fuellen(t, erg)
        finally:
            kopf.setSectionResizeMode(QHeaderView.ResizeToContents)
            kopf.setSectionResizeMode(0, QHeaderView.Stretch)
            t.setUpdatesEnabled(True)
        f = erg["felder"]
        zeit = self.schneidzeit()
        n_ein, ein_dazu = self.einstiche_text(f["einstiche"])
        teile = [f"<b>Schneidweg {rechnen.zahl(f['schneidweg'], 1)} mm</b>, {n_ein} Einstiche "
                 f"({ein_dazu + '; ' if ein_dazu else ''}Enden {rechnen.zahl(f['a_schnitt'], 1)} + {rechnen.zahl(f['b_schnitt'], 1)} mm, Innenkonturen "
                 f"{rechnen.zahl(f['innen'], 1)} mm; Klassen mit Enden: klein {f['klein_n']}, mittel {f['mittel_n']}, "
                 f"groß {f['gross_n']})",
                 f"Schneidzeit je Teil {rechnen.zahl(zeit, 1)} s (Schneiddaten der Maschine)" if zeit is not None
                 else f"<span style='color:{design.GELB_TEXT}'>Keine Schneiddaten für Maschine, Werkstoff und Wandstärke: "
                      "Schneidzeit von Hand eintragen.</span>"]
        if f.get("gewinde_vorschlag"):
            teile.append(f"<span style='color:{design.GELB_TEXT}'>Vorschlag: Bohrungen {f['bohrungen']} passen zu Kernlöchern "
                         f"für <b>{f['gewinde_vorschlag']}</b>. Mit OK kommt das Gewinde bestätigt in die Position "
                         "(Spalte Gewinde: anderes oder kein Gewinde wählen; später änderbar in <i>Bohrungen "
                         "prüfen</i>).</span>")
        for h in erg.get("hinweise") or ():
            teile.append(f"<span style='color:{design.GELB_TEXT}'>{h}</span>")
        if erg["schaetzung"]:
            teile.append(f"<span style='color:{design.GELB_TEXT}'>Gehrung an diesem Profil: Schnittlänge geschätzt (gerade "
                         "Schnittlänge / cos Winkel).</span>")
        if not sw._z(self.p.get("zeit_manuell")) == 0:
            teile.append(f"<span style='color:{design.GELB_TEXT}'>Die Position hat eine Schneidzeit von Hand; sie gilt weiter, "
                         "bis sie in der Positionsliste gelöscht wird.</span>")
        teile += self._d3_zeigen(eingaben)
        teile += self._pruefung_zeigen(eingaben)
        fehler = erg["fehler"] + self.kopf_fehler()
        if fehler:
            teile.append(f"<span style='color:{design.ROT}'>" + "<br>".join(fehler) + "</span>")
        self.summe.setText("<br>".join(teile))
        if hasattr(self, "skizze"):
            self.skizze.naht = self._naht_anzeigen()
            self.skizze.zeigen(sw.mit_angenommener_richtung(ohne_3d(eingaben), self.profil), erg)
            self.qs = self.skizze.qs        # Querschnitt wie im 3D (Eckradius der STEP), auch für Griffe und Lage
            self._auswahl_tabelle()
        if hasattr(self, "ok_knopf"):
            self.ok_knopf.setEnabled(not fehler)

    # ------------------------------------------------------------------ Vorlagen und Kopieren
    def eingaben_setzen(self, e, anhaengen=False, mit_messung=False):
        """Enden, Gravur und Konturen setzen (anhaengen: nur Konturen dazu; mit_messung: gemessene Werte des
        STEP-Imports behalten)."""
        e = sw.lesen(json.dumps(e if mit_messung else ohne_messung(e))) if isinstance(e, dict) else sw.lesen(e)
        if mit_messung:
            e, self._umstell_hinweise, _, _ = sw.konturen_umstellen(e, dict(self.profil,
                                                                             profil_id=self.p.get("profil_id")))
        if not anhaengen:
            for s in ("a", "b"):
                x = e.get(s) or {}
                zwei = x.get("achse") == sw.ACHSE_ZWEI
                self.winkel[s].setValue(sw._z(x.get("winkel_h" if zwei else "winkel")))
                self.winkel_b[s].setValue(sw._z(x.get("winkel_b")) if zwei else 0)
                if x.get("achse") in sw.ACHSEN_WAHL:
                    self.achse[s].setCurrentText(x["achse"])
                self.sattel[s].setValue(sw._z(x.get("sattel")) if self.sattel[s].isEnabled() else 0)
                self._richtung_setzen(s, x.get("richtung"))
                self.gegen[s] = x.get("gegen") if isinstance(x.get("gegen"), dict) and \
                    self.gegen_knopf[s].isEnabled() else None
                self._gegen_text(s)
                self.kontur[s] = x.get("kontur") if isinstance(x.get("kontur"), dict) and \
                    self.kontur_knopf[s].isEnabled() else None
                self._kontur_text(s)
            self.gravur.setValue(sw._z(e.get("gravur")))
            r = e.get("r_aussen")       # Rückgängig: Wert des Rechners, sonst der Radius des Angebots
            self.r_aussen = float(r) if isinstance(r, (int, float)) and not isinstance(r, bool) and r >= 0 else \
                self.radius_angebot()
            r = e.get("r_step")
            self.r_step = float(r) if isinstance(r, (int, float)) and not isinstance(r, bool) and r >= 0 else None
            self.r_step_profil = e.get("r_step_profil")
            self._step_enden(e)
            self.tabelle.setRowCount(0)
        for z in e.get("konturen") or ():
            self.zeile_neu(z, rechnen_=False)
        self._step_hinweis()
        self.rechnen()

    def vorlagen(self):
        v = self.db.einstellung(VORLAGEN) if self.db is not None else None
        return v if isinstance(v, dict) else {}

    def vorlage_speichern(self, name):
        name = (name or "").strip()
        if not name or self.db is None:
            return False
        v = self.vorlagen()
        v[name] = dict(ohne_messung(self.eingaben()), profilform=self.profil.get("form"))
        self.db.einstellung_setzen(VORLAGEN, v)
        return True

    def vorlage_laden(self, name):
        e = self.vorlagen().get(name)
        if not e:
            return False
        self.eingaben_setzen(e)
        return True

    def vorlage_loeschen(self, name):
        v = self.vorlagen()
        if v.pop(name, None) is None:
            return False
        self.db.einstellung_setzen(VORLAGEN, v)
        return True

    def _vorlagen_menue(self):
        m = self.vorlagen_knopf.menu()
        m.clear()
        m.addAction("Als Vorlage speichern …", self._vorlage_speichern_fragen)
        namen = sorted(self.vorlagen(), key=str.lower)
        laden, loeschen = m.addMenu("Vorlage laden"), m.addMenu("Vorlage löschen")
        for n in namen:
            form = self.vorlagen()[n].get("profilform")
            laden.addAction(n + (f"  ({form})" if form and form != self.profil.get("form") else ""),
                            lambda n=n: self.vorlage_laden(n))
            loeschen.addAction(n, lambda n=n: self._vorlage_loeschen_fragen(n))
        laden.setEnabled(bool(namen))
        loeschen.setEnabled(bool(namen))

    def _vorlage_speichern_fragen(self):
        name, ok = QInputDialog.getText(self, "Vorlage speichern", "Name der Vorlage (gleicher Name ersetzt sie):")
        if ok and name.strip():
            self.vorlage_speichern(name)

    def _vorlage_loeschen_fragen(self, name):
        """Vorlage löschen, „Rückgängig“ holt sie zurück (R7, Patrick 07.11.2026: statt Rückfrage)."""
        alt = self.vorlagen().get(name)
        if not self.vorlage_loeschen(name):
            return

        def zurueck():
            v = self.vorlagen()
            v[name] = alt
            self.db.einstellung_setzen(VORLAGEN, v)
            einblendung.melden(self, f"Vorlage „{name}“ wiederhergestellt.")
        einblendung.melden(self, f"Vorlage „{name}“ gelöscht.", aktion=("Rückgängig", zurueck))

    def kopierbare(self):
        """[(Text, Position)] der anderen Positionen mit Konturen im Rechner."""
        out = []
        for x in self.positionen:
            k_ = sw.lesen(x.get("technik")).get("konturen")
            if k_:
                out.append((f"Pos. {x.get('pos') or ''} {x.get('artikel') or ''} – {x.get('profil_id') or ''}, "
                            f"{len(k_)} Zeile(n)".replace("  ", " "), x))
        return out

    def konturen_kopieren(self, position):
        """Konturen einer anderen Position anhängen (Seiten, die das Profil nicht hat, fallen auf die erste)."""
        k_ = sw.lesen(position.get("technik")).get("konturen")
        if not k_:
            return 0
        self.eingaben_setzen(dict(konturen=k_), anhaengen=True)
        return len(k_)

    def _kopieren_waehlen(self):
        liste = self.kopierbare()
        if not liste:
            einblendung.melden(self, "Keine andere Position dieses Angebots hat Konturen im "
                                    "Schneidweg-Rechner.")
            return
        from . import konturvorlagen, vorschau
        eintraege = [(text, vorschau.bild(x, self.k.profile.get(x.get("profil_id")), 220, 56), i)
                     for i, (text, x) in enumerate(liste)]
        d = konturvorlagen.AuswahlMitBild(self, "Konturen kopieren", "Konturen anhängen von (Doppelklick übernimmt):",
                                          eintraege)
        if getattr(self, "stumm", False):
            return d
        if d.exec() == QDialog.Accepted and d.wert is not None:
            self.konturen_kopieren(liste[d.wert][1])
        return d

    # ------------------------------------------------------------------ Skizze <-> Tabelle
    def _auswahl_tabelle(self):
        zeilen = sorted({i.row() for i in self.tabelle.selectedIndexes()})
        self.skizze.markieren(zeilen[0] if zeilen else None)
        self._spalten_erklaeren(zeilen[0] if zeilen else None)

    def _spalten_erklaeren(self, zeile):
        """Überschriften Maß 1–3 und Erklärung unter der Tabelle für die Art der markierten Zeile."""
        art = self.tabelle.cellWidget(zeile, 0).currentText() if zeile is not None and \
            0 <= zeile < self.tabelle.rowCount() else None
        masse = sw.MASSE.get(art, ())
        for i in range(3):
            titel = (f"{masse[i][1]} [mm]" if masse[i][0] != "punkte" else masse[i][1]) if i < len(masse) else \
                ("–" if art else KONTUR_SPALTEN[2 + i])
            self.tabelle.horizontalHeaderItem(2 + i).setText(titel)
        # eine Zeile unter der Tabelle (Platz für die Konturen); Lage, Seite und Versatz im Tooltip
        self.erklaerung.setToolTip(LAGE_HILFE)
        if art:
            self.erklaerung.setText(f"<b>Zeile {zeile + 1}, {art}</b>: {ART_HILFE.get(art, '')}")
        else:
            self.erklaerung.setText("<span style='color:#595959'>Zeile markieren: die Überschriften Maß 1–3 zeigen dann, "
                                    "welches Maß die Konturart braucht (z. B. Bohrung Maß 1 = Ø d, Langloch Maß 1 = "
                                    "Länge l, Maß 2 = Breite b).</span>")

    def _auswahl_skizze(self, zeile):
        if 0 <= zeile < self.tabelle.rowCount():
            self.tabelle.selectRow(zeile)

    def _ende_geaendert(self, s, neu):
        """P3 (Plan „Jede Kontur bearbeitbar“): Ende s in Abwicklung bzw. 3D gezogen. {"winkel": w} stellt die Gehrung
        (w < 0: auf die Gegenseite gekippt, wie die Schnittebene im 3D; r_wert/r_start = längste Seite beim Druck),
        {"kontur": k} setzt die Endkontur (auch „In Freiform-Ende umwandeln“). Stufe 2 S2: {"winkel_h", "winkel_b"}
        Schrägschnitt zweiachsig, {"gegen": g} Gegenrohr, {"sattel": Ø} Ausklinkung auf Rundrohr."""
        if s not in ("a", "b"):
            return
        if "winkel_h" in neu:
            for f, w in ((self.winkel[s], neu["winkel_h"]), (self.winkel_b[s], neu["winkel_b"])):
                f.blockSignals(True)
                f.setValue(sw._z(w))
                f.blockSignals(False)
            self.rechnen()
        elif neu.get("gegen"):
            self.gegenrohr(s, neu["gegen"])
        elif "sattel" in neu:
            self.sattel[s].setValue(sw._z(neu["sattel"]))
        elif "kontur" in neu:
            self.endkontur(s, neu["kontur"])
        elif "winkel" in neu:
            from .editor_griffe import gehrung_setzen, richtung_jetzt
            gehrung_setzen(self, s, neu["winkel"], neu.get("r_wert", self._richtung_wert(s)),
                           neu.get("r_start", richtung_jetzt(self, s)))

    def _verschoben(self, zeile, neu):
        """Kontur in der Skizze gezogen: Lage, Abstand, Seite und Versatz in die Tabelle schreiben. Seit P1 (Plan
        „Jede Kontur bearbeitbar“, 15.12.2026) auch Maße (Felder aus schneidweg.MASSE der Art, Spalten Maß 1–3) und
        der Drehwinkel (Eigenschaft der Zeile) aus den Griffen in Abwicklung und 3D (griff_kern)."""
        if not 0 <= zeile < self.tabelle.rowCount():
            return
        self.tabelle.blockSignals(True)
        combo = self.tabelle.cellWidget(zeile, 0)
        if neu.get("art") and neu["art"] != combo.currentText():
            # P2 „In freie Kontur umwandeln“: neue Art, Maße der neuen Art folgen (Maß 1 = Eckpunkte)
            combo.blockSignals(True)
            combo.setCurrentText(neu["art"])
            combo.blockSignals(False)
            for i in range(3):
                self.tabelle.item(zeile, 2 + i).setText("")
            self._kopf_hinweise(zeile)
            gw = self.tabelle.cellWidget(zeile, GEWINDE_SPALTE)
            if gw is not None and not gw.isEnabled():
                gw.setCurrentText(GEWINDE_AUTO)
        for i, (k_, _) in enumerate(sw.MASSE.get(combo.currentText(), ())):
            if k_ == "punkte" and isinstance(neu.get(k_), str):        # P2: Eckpunkte im Bild gezogen
                self.tabelle.item(zeile, 2 + i).setText(neu[k_])
            elif k_ in neu and k_ != "punkte" and neu[k_] is not None:
                self.tabelle.item(zeile, 2 + i).setText(rechnen.zahl(neu[k_], 3))
        if "umriss" in neu:             # P2: Umriss einer Sonderkontur im Bild geändert (Ränder der Messung entfallen)
            extra = dict((getattr(combo, "extra", None) or (None, {}))[1])
            for k_ in ("umriss", "umriss_innen", "umriss_step", "gemessen_step"):
                if k_ in neu:
                    if neu[k_] is None:
                        extra.pop(k_, None)
                    else:
                        extra[k_] = neu[k_]
            combo.extra = (combo.currentText(), extra)
        if "drehung" in neu:
            eig = dict(getattr(combo, "eig", None) or {})
            if neu["drehung"]:
                eig["drehung"] = neu["drehung"]
            else:
                eig.pop("drehung", None)
            combo.eig = eig
        for name, spalte in (("x", LAGE_SPALTE), ("abstand", ABSTAND_SPALTE), ("q", QUER_SPALTE)):
            if name in neu and not (name == "q" and self.qs.r):
                v = neu[name]
                self.tabelle.item(zeile, spalte).setText(rechnen.zahl(v, 3) if v is not None else "")
        if "seite" in neu:
            cb = self.tabelle.cellWidget(zeile, SEITE_SPALTE)
            cb.blockSignals(True)
            if self.qs.r:
                cb.setCurrentText(sk.winkel_text(neu["seite"] or 0.0))
            else:
                cb.setCurrentText(sk.seite_anzeige(self.qs, neu["seite"] or self.qs.seiten()[0]))
            cb.blockSignals(False)
        self.tabelle.blockSignals(False)
        self.tabelle.selectRow(zeile)
        self.rechnen()

    def _d3_zeigen(self, eingaben):
        """3D: Häkchen je Gehrung nur mit Gehrung und 3D am Bauteil, Zeile über den Enden (Maschine, Grenzen),
        Status der Position (dreid.pruefen). Ergebnis: Texte für die Zusammenfassung."""
        an = self.d3.isChecked()
        for s in ("a", "b"):
            # Gehrung oder (Patrick 30.11.2026) Ende mit schräger Schnittfläche aus der STEP (gemessener Schwenk)
            schwenk = dreid.ende_schwenk((eingaben or {}).get(s))
            fase = ((eingaben or {}).get(s) or {}).get("fase")
            fase = isinstance(fase, dict) and bool(fase.get("ganze_wand")) and bool(sw._z(fase.get("winkel")))
            self.ende_3d[s].setEnabled(an and not self.sattel[s].value() and bool(
                self.winkel[s].value() > 0 or self.winkel_b[s].value() > 0 or schwenk or fase))
            self.ende_3d[s].setToolTip(
                ENDE_3D_TIPP + (f" Dieses Ende: Schnittfläche in der STEP bis {rechnen.zahl(schwenk, 1)}° schräg."
                                if schwenk else ""))
        m = self.maschine or {}
        lo, hi = dreid.grenzen(m)
        if not dreid.kann_3d(m):
            self.d3_info.setText(f"<span style='color:{design.ROT if an else design.Z_GRAU_DUNKEL}'>Maschine "
                                 f"{m.get('maschinen_id') or '–'} kann keine 3D-Bearbeitung (Einstellungen › Stammdaten › "
                                 "Maschinen: 3D: Bearbeitung verfügbar)</span>")
        else:
            self.d3_info.setText(f"<span style='color:#595959'>Maschine {m.get('maschinen_id')}: Schwenkwinkel "
                                 f"{dreid._zahl(lo, 0)}° bis +{dreid._zahl(hi, 0)}°, Greifmaß "
                                 f"{rechnen.zahl(dreid.greifmass(m), 0)} mm am letzten Teil der Stange</span>")
        if not an:
            return []
        p = dict(self.p, **(self.ergebnis or {}).get("felder", {}), technik=sw.speichern(eingaben))
        st = dreid.pruefen(p, m, profil=self.profil)
        return [f"<span style='color:{design.ROT if st.startswith('FEHLER') else design.GELB_TEXT}'>3D: {st}</span>"] \
            if st else []

    def schwenk_grenze(self):
        """Kopfschwenk der Maschine für Enden in 3D [°] (kleinere der beiden Grenzen, dreid.gehrung_begrenzen)."""
        return dreid.schwenk_grenze(rechnen.maschine(self.kopf or {}, self.k))

    def knickrahmen(self, werte=None, dialog=None):
        """Knickrahmen eingeben (KnickrahmenDialog): V-Ausschnitte, Enden und gestreckte Länge setzen. werte = Block
        ohne Dialog ({} = entfernen), dialog(d) bedient den Dialog statt exec (Tests, Bildschirmfotos)."""
        from .knickrahmen_dialog import KnickrahmenDialog
        if werte is None:
            vorgaben = {n: (self.db.einstellung(f"knick_{n}") if self.db is not None else None)
                        for n in ("z", "freistich", "k")}
            d = KnickrahmenDialog(self, self.profil, self.knick, vorgaben)
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return False
            werte = {} if d.entfernen else d.block()
        eing = self.eingaben()
        if not werte:
            self.knick = None
            eing = knickrahmen.anwenden(eing, None, self.profil)[0]
            self.d3.setChecked(eing.get("d3") is True)
            self.eingaben_setzen(eing, mit_messung=True)
            return True
        eing, r = knickrahmen.anwenden(eing, werte, self.profil)
        self.knick = eing["knickrahmen"]
        self.d3.setChecked(eing.get("d3") is True)       # schräge Innenwand = 3D
        self.laenge_setzen(round(r["laenge"], 1))
        self.eingaben_setzen(eing, mit_messung=True)
        return True

    def laenge_setzen(self, laenge):
        """Teilelänge im Dialog (neue Position: Kopfzeile; sonst gilt sie beim Übernehmen über das Ergebnis)."""
        self.bezug_b_nachfuehren(sw._z(self.p.get("laenge")), laenge)
        self.p = dict(self.p, laenge=laenge)
        if self.neu:
            self.k_laenge.setValue(laenge)
        self.skizze.laenge = laenge
        self._info_zeigen()

    def schneidzeit(self):
        """Schneidzeit je Teil [s] mit den neuen Werten oder None ohne Schneiddaten (mit 3D-Mehrzeit)."""
        p = dict(self.p, **self.ergebnis["felder"], technik=sw.speichern(self.eingaben()))
        t = rechnen._schneidzeit_teile(p, self.kopf, rechnen.wand_schneiden(self.profil), self.tabellen, self.k)
        self.einstiche_abfall = (t.get("einstiche_abfall") or 0.0) if t["anteile"] else 0.0
        return sum(t["anteile"].values()) if t["anteile"] else None

    def einstiche_text(self, n):
        """Einstiche für die Anzeige: Konturen und Enden plus die eigenen Einstiche der Abfallschnitte und
        Mikrostege (Patrick 30.11.2026), z. B. '9 Einstiche (7 Konturen und Enden + 2 Abfallschnitte/Mikrostege)'.
        Gilt nach schneidzeit()."""
        ab = getattr(self, "einstiche_abfall", 0.0) or 0.0
        if not ab:
            return str(n or 0), ""
        z = rechnen.zahl(ab, 0 if abs(ab - round(ab)) < 1e-9 else 1)
        return (rechnen.zahl((n or 0) + ab, 0 if abs(ab - round(ab)) < 1e-9 else 1),
                f"{n or 0} Konturen und Enden + {z} Abfallschnitte/Mikrostege")

    def live_preis(self):
        """CAD-004 (Roadmap Kalkulation Phase 1): Stückpreis der Position mit den Eingaben im Editor und der Preis
        beim Öffnen: (jetzt, beim Öffnen) oder None (neue Position, ohne Angebot bzw. Schnittplan). Gerechnet mit dem
        Schnittplan des Angebots (Material wie geplant, Laser und Zusatzarbeiten neu); ändert nichts."""
        from . import live_preis
        if self.neu or not self.p.get("id") or not (self.ergebnis or {}).get("felder"):
            return None
        p = dict(self.p, **self.ergebnis["felder"], technik=sw.speichern(self.eingaben()))
        jetzt = live_preis.stueckpreis(self.parent(), p)
        if jetzt is None:
            return None
        if getattr(self, "_preis_start", None) is None:      # erste Rechnung im Editor = Stand beim Öffnen
            self._preis_start = jetzt
        return jetzt, self._preis_start

    def _ok(self):
        self.rechnen()
        if not self.ergebnis["fehler"] and not self.kopf_fehler():
            self.accept()


def ohne_3d(e):
    """Eingaben für Skizze und Zeichnung: ohne Häkchen am Bauteil zählt „3D“ an Konturen und Enden nicht (2D wie
    gerechnet)."""
    if e.get("d3") is True:
        return e
    return dict(sw.enden_2d(dict(e)), konturen=[{k: v for k, v in z.items() if k != "d3"} for z in e.get("konturen") or ()])


def winkel_anzeige(w):
    """Neigung für die Eingabe: +30°, −45°, 0°."""
    return "0°" if not w else (f"+{dreid._zahl(w)}°" if w > 0 else f"{dreid._zahl(w)}°")


PROFIL_UEBERNEHMEN = "profil"       # Antwort der Vorschau: übernehmen und die Position auf das Profil der Datei umstellen


class TeilWahlDialog(QDialog):
    """Teilwahl beim Neu-Einlesen mit 3D-Bild (Plan Teil C, A7): alle Teile der Datei als Bild mit Artikelnummer,
    Profil, Länge und Konturen; wählbar sind die Rohrteile mit Konturliste, Bleche und andere Teile stehen grau
    dabei. wahl(): Messwerte des gewählten Teils oder None."""
    BILD = (200, 110)

    def __init__(self, parent, alle, waehlbar, artikel=None):
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QListView, QListWidget, QListWidgetItem
        from .ansicht3d import entpacken, vorschaubild
        super().__init__(parent)
        self.setWindowTitle("STEP neu einlesen: Welches Teil?")
        self.teile = list(alle)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>Die Datei enthält {len(self.teile)} Teile.</b> In den Rohr-Editor passen die "
                             "Rohre und Profile; Bleche und andere Teile stehen grau dabei."))
        self.liste = QListWidget()
        self.liste.setViewMode(QListView.IconMode)
        self.liste.setIconSize(QSize(*self.BILD))
        self.liste.setGridSize(QSize(self.BILD[0] + 30, self.BILD[1] + 70))
        self.liste.setResizeMode(QListView.Adjust)
        self.liste.setMovement(QListView.Static)
        self.liste.setWordWrap(True)
        self.liste.setMinimumSize(4 * (self.BILD[0] + 30) + 40, min(2, (len(self.teile) + 3) // 4) * (self.BILD[1] + 70)
                                  + 20)
        ids = {id(t) for t in waehlbar}
        for t in self.teile:
            it = QListWidgetItem(self.text(t))
            try:
                bild = vorschaubild(entpacken(t["_netz"]), *self.BILD) if t.get("_netz") else None
            except Exception:           # Bild ist nur Beigabe
                bild = None
            if bild is not None:
                it.setIcon(QIcon(bild))
            if id(t) not in ids:
                it.setFlags(it.flags() & ~(Qt.ItemIsEnabled | Qt.ItemIsSelectable))
            self.liste.addItem(it)
        start = next((i for i, t in enumerate(self.teile) if id(t) in ids and str(t.get("artikel")) == str(artikel)),
                     next((i for i, t in enumerate(self.teile) if id(t) in ids), 0))
        self.liste.setCurrentRow(start)
        self.liste.itemDoubleClicked.connect(lambda it: self.accept() if it.flags() & Qt.ItemIsEnabled else None)
        lay.addWidget(self.liste)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Dieses Teil einlesen")
        knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)

    @staticmethod
    def text(t):
        """Zwei Zeilen unter dem Bild: Artikelnummer, dann Profil · Länge · Konturen."""
        def z(w, stellen=1):
            try:
                return rechnen.zahl(float(w), stellen)
            except (TypeError, ValueError):
                return ""
        masse = " × ".join(x for x in (z(t.get("abm_a")), z(t.get("abm_b")), z(t.get("wandstaerke"))) if x and x not in ("0", "0,0"))
        try:
            n = len(json.loads(t.get("konturen_liste") or "[]")) if isinstance(t.get("konturen_liste"), str) \
                else len(t.get("konturen_liste") or ())
        except ValueError:
            n = 0
        teile = [f"{t.get('profilform') or 'Teil'} {masse}".strip()]
        if z(t.get("laenge")) and float(t.get("laenge") or 0) > 0:
            teile.append(f"{z(t.get('laenge'))} mm")
        if n:
            teile.append(f"{n} Kontur{'en' if n > 1 else ''}")
        return f"{t.get('artikel') or t.get('datei') or ''}\n" + " · ".join(teile)

    def wahl(self):
        if self.exec() != QDialog.Accepted:
            return None
        i = self.liste.currentRow()
        it = self.liste.item(i)
        return self.teile[i] if it is not None and it.flags() & Qt.ItemIsEnabled else None


class NeuEinlesenVorschau(QDialog):
    """Vorschau „STEP neu einlesen“ (Plan Teil C): was sich gegenüber dem Stand im Editor ändert, vor dem
    Überschreiben. antwort(): None = abbrechen, True = übernehmen und Handwerte behalten, False = ohne Handwerte."""
    FARBE = {"neu": design.GRUEN, "weg": design.ROT, "geaendert": design.ORANGE, "hinweis": design.ORANGE, "gleich": design.TEXT_GRAU}
    ZEICHEN = {"neu": "＋", "weg": "－", "geaendert": "≠", "hinweis": "⚠", "gleich": "＝"}

    def __init__(self, parent, zeilen, behalten, m=None, profil_datei=None):
        from html import escape
        super().__init__(parent)
        self.profil_gewaehlt = False
        self.setWindowTitle("STEP neu einlesen: Vorschau")
        lay = QVBoxLayout(self)
        name = (m or {}).get("datei") or ""
        kopf = QLabel(f"<b>Das ändert sich im Editor</b>{' (' + escape(str(name)) + ')' if name else ''}:")
        lay.addWidget(kopf)
        text = "<br>".join(f"<span style='color:{self.FARBE.get(a, design.TEXT_GRAU)}'>{self.ZEICHEN.get(a, '')} "
                           f"{escape(t)}</span>" for a, t in zeilen) or "Keine Änderung gegenüber dem Stand im Editor."
        self.liste = QLabel(text)
        self.liste.setWordWrap(True)
        self.liste.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.liste.setMinimumWidth(520)
        lay.addWidget(self.liste)
        zeile = QHBoxLayout()
        self.profil_text = QLabel(f"Die Position auf {profil_datei} umstellen (Material, Gewicht und Preis rechnen "
                                  "neu, die Konturen werden für das neue Profil umgestellt):")
        self.profil_text.setWordWrap(True)
        self.profil_knopf = QPushButton("Profil aus Datei übernehmen")
        self.profil_knopf.setCheckable(True)
        self.profil_knopf.setAutoDefault(False)
        self.profil_knopf.toggled.connect(lambda an: self.profil_knopf.setText(
            "✓ Profil wird übernommen" if an else "Profil aus Datei übernehmen"))
        zeile.addWidget(self.profil_text, 1)
        zeile.addWidget(self.profil_knopf)
        lay.addLayout(zeile)
        for w_ in (self.profil_text, self.profil_knopf):
            w_.setVisible(bool(profil_datei))
        self.hand = QCheckBox("Von Hand gesetzte Werte behalten: " + ", ".join(behalten))
        self.hand.setChecked(True)
        if not behalten:  # nur ausblenden (geister.py)
            self.hand.hide()
        lay.addWidget(self.hand)
        hinweis = QLabel("Naht, Zusatzarbeiten, Stückzahl und Preise der Position bleiben unverändert. "
                         "Gespeichert wird erst mit „In Position übernehmen“.")
        hinweis.setWordWrap(True)
        stil.textrolle(hinweis, "neben")
        lay.addWidget(hinweis)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Übernehmen")
        knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)

    def antwort(self):
        if self.exec() != QDialog.Accepted:
            return None
        if self.profil_knopf.isChecked() and not self.profil_knopf.isHidden():
            return PROFIL_UEBERNEHMEN       # Handwerte bleiben dabei, soweit sie zum neuen Profil passen
        return self.hand.isChecked() or self.hand.isHidden()


def step_eingaben(m, profil):
    """Eingaben des Rechners aus einer STEP-Messung (Messwerte einer Datei) für dieses Profil."""
    from .step import rechner_eingaben
    return rechner_eingaben(m, profil.get("form") or m.get("profilform"), profil.get("a") or m.get("abm_a"),
                            profil.get("b") or m.get("abm_b"))


def ohne_messung(e):
    """Eingaben ohne gemessene Werte des STEP-Imports (Vorlagen und kopierte Konturen rechnen mit den Formeln)."""
    weg = ("gemessen", "huelle_gemessen", "form")
    out = {k_: v for k_, v in e.items() if k_ not in ("a", "b", "konturen", "quelle", sw.URSPRUNG)}
    for s in ("a", "b"):
        if isinstance(e.get(s), dict):
            out[s] = {k_: v for k_, v in e[s].items() if k_ not in weg}
    out["konturen"] = [{k_: v for k_, v in z.items() if k_ not in weg} for z in e.get("konturen") or ()]
    return out


def gewinde_liste(tabellen):
    """[(Gewinde, Kernloch-Ø)] aus den Stammdaten Gewinde (leer: übliche Kernlöcher, wie der STEP-Import)."""
    return [(g["gewinde"], g["kernloch"]) for g in (tabellen.get("gewinde") or ())
            if g.get("gewinde") and isinstance(g.get("kernloch"), (int, float))] or None
