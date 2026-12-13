"""Fenster 'Neue Position': zuerst der Typ (Patrick 22.10.2026), danach öffnet das Angebot das passende Fenster:
Rohr / Profil = Schneidweg-Rechner mit Kopfzeile (Artikel, Profil, Werkstoff, Länge, Stückzahl), Blech / Kantteil =
Schnellanlage eines Zukaufartikels (Kategorie Blechteile), Aus DXF = DXF-Import (Bleche: dxf_import_dialog, Rohrzeichnung: Rohr-Editor), Zukaufteil = dieselbe Schnellanlage ohne Kategorie,
Schweißbaugruppe = Editor der Baugruppe (baugruppe_dialog), Rahmen-Assistent = rahmen_dialog, Bauteil aus Text =
bauteil_generator_dialog, Aus anderem
Angebot = Positionen übernehmen (position_kopie_dialog), leere
Zeile = wie bisher alles in der Positionsliste eintragen."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFrame, QLabel, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

ROHR, BLECH, ZUKAUF, LEER = "Rohr / Profil", "Blech / Kantteil", "Zukaufteil", "Leere Zeile"
DXF = "Aus DXF (Blech oder Rohr)"
TRUMPF = "Aus TRUMPF-Programm (LST/TUBX)"     # trumpf_programm.py, Patrick 20.11.2026
BLM = "Aus BLM-Programm (ARTUBE/BPF)"       # step_messung/step_blm.py, Patrick 24.11.2026
SCHWEISS = "Schweißbaugruppe"
RAHMEN = "Rahmen-Assistent"
RAHMEN3D = "Rahmen- und Gestellgenerator (3D)"   # Rahmengenerator 2.0 (konstruktion*.py, 11.12.2026)
ROHRZUG = "Rohrzug aus Punkten"         # Plan Paket K4 (rohrzug.py)
TEXT_BAUTEIL = "Bauteil aus Text"       # Bauteil-Generator (bauteil_generator.py, 20.11.2026)
UEBERNEHMEN = "Aus anderem Angebot"
VORLAGE = "Aus Vorlage"                # Positionsvorlagen (Vorschlag H6a, positionsvorlagen.py)
PDF = "Aus PDF-Zeichnung (Test)"       # nur mit Einstellung pdf_zeichnung = ja (Plan W7 Stufe 1)
# Patrick 11.12.2026 „Erst übernehmen, dann ausblenden“: Rahmen-Assistent und Rohrzug kann der Rahmen- und
# Gestellgenerator (3D) jetzt auch (Quader, Hochkant, Knickrahmen, Stöße stecken, Rohr anhängen); sie stehen nicht mehr
# in der Auswahl, ihre Sätze bleiben über „Konstruktion bearbeiten …“ änderbar.
AUSGEBLENDET = (RAHMEN, ROHRZUG)
TYPEN = {ROHR: "Laserteil aus Rohr oder Profil: Profil, Werkstoff, Länge und Stückzahl, dazu Enden, Bohrungen und "
               "Konturen im Schneidweg-Rechner mit Skizze.",
         BLECH: "Blech- oder Kantteil (vom Blechlaser, als Zukaufteil): Bezeichnung, Lieferant (Technik "
                "vorbelegt), Einkaufspreis und Menge.",
         DXF: "Eine oder mehrere DXF-Dateien einlesen: jedes Blech der Zeichnung wird eine Position wie aus dem "
              "Blech-Editor (Werkstoff und Dicke vorgeschlagen, Rahmen und Schriftfeld fallen weg). Zeigt die Datei "
              "ein Rohrteil in Ansichten mit Schnitt, öffnet der Rohr-Editor mit Profil, Länge, Enden und Konturen.",
         TRUMPF: "TRUMPF-Rohrprogramme einlesen: LST aus TruTops/Programming Tube (auch Job-Listen) wird je Teil "
                 "eine Position mit Profil, Länge, Stückzahl, Schneidweg, Einstichen und TRUMPF-Zeit; TUBX aus "
                 "TubeCAM wird wie eine STEP-Datei gemessen (3D, Bohrungen, Konturen).",
         BLM: "BLM/Adige-Rohrprogramme einlesen: ArTube-Projekte (ARTUBE) und Teileprogramme (BPF, z. B. LT7/LT8) "
              "werden wie eine STEP-Datei gemessen: Profil exakt, Länge, Konturen, Bohrungen, 3D und Prüfdialog.",
         PDF: "Rohrteil aus einer PDF-Zeichnung (auch Scan oder Foto): Profil, Länge, Werkstoff, Artikel und "
              "Stückzahl aus dem Schriftfeld, der Rohr-Editor öffnet damit. Enden und Konturen von Hand ergänzen.",
         ZUKAUF: "Anderes Zukaufteil (Normteil, Schrauben, Handelsware …): Bezeichnung, Kategorie, Lieferant, "
                 "Einkaufspreis und Menge.",
         SCHWEISS: "Baugruppe aus Einzelteilen dieses Angebots: Unterbaugruppen, Nahtgruppen, Arbeitsgänge und "
                   "Vorrichtungen. Markierte Positionen sind als Einzelteile vorgewählt.",
         RAHMEN: "Rechteckrahmen oder Quader aus Quadrat-, Rechteck- oder Rundrohr ohne STEP-Datei: Maße, Profil "
                 "und Ecken (Gehrung, stumpf, gesteckt) eingeben, die Rohre werden ein Satz mit 3D.",
         RAHMEN3D: "Rahmen, Quader und Gestelle in beliebigen Ebenen und Winkeln: Vorlage als Bild wählen oder Rohr "
                   "für Rohr anhängen (Richtung und Länge), auch hochkant, als Knickrahmen oder gesteckt. Gehrung, T-, "
                   "Kreuz- und Sattelstoß werden gerechnet und geprüft (Ampel), die Rohre werden ein Satz mit 3D; "
                   "später per Rechtsklick „Konstruktion bearbeiten …“.",
         ROHRZUG: "Rohrzug aus XYZ-Punkten der Mittellinie (Geländer, Gestell): gerade Rohre mit Gehrungen an den "
                  "Knicken, als Schweißbaugruppe mit 3D.",
         TEXT_BAUTEIL: "Bauteil in eigenen Worten beschreiben (Rohrrahmen, Gestell, Querstreben, Befestigungsplatten, "
                       "Lasche, L-Winkel, Flanschring): das Programm erstellt Teile mit 3D, zeigt Annahmen und Prüfung; "
                       "Änderungen per Satz („Breite 1200“). Ohne Internet.",
         UEBERNEHMEN: "Positionen aus einem anderen Angebot (auch eines Kollegen) als neue Positionen kopieren: mit "
                      "allen Eingaben, Technik, Zusatzarbeiten, Baugruppe bzw. Satz und 3D; der Preis wird neu "
                      "kalkuliert.",
         VORLAGE: "Position aus einer gespeicherten Positionsvorlage (für alle Arbeitsplätze): Profil, Werkstoff, Länge, "
                  "Eingaben, Zusatzarbeiten, Gewinde und Naht; Stückzahl und Preis kommen neu.",
         LEER: "Leere Zeile in der Positionsliste, alle Werte von Hand eintragen."}


class TypDialog(QDialog):
    """Auswahl des Typs; nach OK steht er in self.typ (ROHR, BLECH, DXF, PDF, ZUKAUF, SCHWEISS, RAHMEN3D,
    UEBERNEHMEN oder LEER; AUSGEBLENDET nicht mehr angeboten);
    pdf: Typ PDF anbieten (Einstellung pdf_zeichnung); ohne: diese Typen nicht anbieten (Funktion ausgeschaltet)."""

    def __init__(self, parent=None, pdf=False, ohne=()):
        super().__init__(parent)
        self.setWindowTitle("Neue Position")
        self.typ = None
        aussen = QVBoxLayout(self)
        aussen.addWidget(QLabel("<b>Welche Art von Position?</b>"))
        # Auswahl in einem Rollbereich: auf Laptops (728 px Höhe) passt die Liste nicht ganz, ohne ihn wurden die
        # Erklärungen gekürzt und überdeckt (Dialog-Rundgang P8)
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setFrameShape(QFrame.NoFrame)
        inhalt = QWidget()
        lay = QVBoxLayout(inhalt)
        lay.setContentsMargins(0, 0, 6, 0)
        rolle.setWidget(inhalt)
        aussen.addWidget(rolle, 1)
        for typ, text in TYPEN.items():
            if typ == PDF and not pdf or typ in ohne or typ in AUSGEBLENDET:
                continue
            b = QPushButton(typ)
            b.setMinimumHeight(40)
            b.setDefault(typ == ROHR)
            b.clicked.connect(lambda _=False, typ=typ: self.waehlen(typ))
            lay.addWidget(b)
            hinweis = QLabel(text)
            hinweis.setWordWrap(True)
            hinweis.setObjectName("nebentext")     # Abstand im Layout statt CSS-Rand (Rand kürzte den Text, P8)
            lay.addWidget(hinweis)
            lay.addSpacing(6)
        lay.addStretch(1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Cancel)
        knoepfe.rejected.connect(self.reject)
        aussen.addWidget(knoepfe, 0, Qt.AlignRight)
        self.setMinimumWidth(520)
        self.resize(560, min(inhalt.sizeHint().height() + 110, 900))

    def waehlen(self, typ):
        self.typ = typ
        self.accept()
