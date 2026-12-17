"""Ausgabe-Bereich des Angebots (UI 3.0, Paket U4, Plan „Oberfläche weiter modernisieren“, Freigabe Patrick
16.12.2026): alle Einträge unter „Ausgaben“ in einem Fenster statt in langen Menüs.

Links die fünf Gruppen des Ausgaben-Menüs (AngebotSeite.AUSGABEN_GRUPPEN) mit ihren Einträgen, rechts die Vorschau
des gewählten Eintrags: was entsteht (Dokument, Mail, Fenster), wofür, und Hinweise; „Ausführen“ (oder Doppelklick,
Eingabe) startet genau dieselbe Aktion wie der Menüeintrag (dasselbe QAction-Objekt, also gleiche Sperren, Kürzel
und Befehlssuche). Ausgeblendete Einträge (Funktion abgeschaltet) fehlen auch hier. Das Menü „Ausgaben“ bleibt.

Das Fenster rechnet nichts und schreibt nichts: es löst nur die vorhandene Aktion aus.
"""
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import design, stil

TITEL = "Ausgaben"

# Vorschau je Eintrag (Menütext ohne „…“): (was entsteht, Hinweis). Fehlt ein Eintrag, steht nur der Name da.
VORSCHAU = {
    "Angebots-Check": ("Prüfliste des Angebots: offene Punkte, Warnungen und fehlende Angaben vor dem Versand.",
                       "Ändert nichts; jeder Punkt führt zur passenden Stelle."),
    "Angebot per E-Mail": ("Angebots-PDF und eine vorbereitete Mail in Outlook, als Antwort auf die Anfrage-Mail, "
                           "wenn das Angebot aus einer Anfrage kommt.", "Gesendet wird erst in Outlook."),
    "Fertigstellen (PDF, E-Mail, Verschickt)": ("In einem Zug: Angebots-PDF, Mail in Outlook, Vorgang „Verschickt“ "
                                                "und Wiedervorlage.", "Fragt vor jedem Schritt nach."),
    "Angebotsdokument erstellen": ("Angebotsakte als PDF: Kundenteil und interner Teil, abgelegt im Angebotsordner.",
                                   ""),
    "Auftragsbestätigung (PDF)": ("Auftragsbestätigung im Layout des Angebots mit Bestellnummer und Liefertermin.", ""),
    "Freigeben (Admin)": ("Vier-Augen-Freigabe des Angebots durch einen Admin.", "Nur nötig, wenn die Regel greift."),
    "Rückfrage an Kunden": ("Mail mit offenen Fragen zur Anfrage an den Kunden (in Outlook).", ""),
    "Nachfassen vermerken": ("Vermerk, dass beim Kunden nachgefasst wurde, mit Datum im Verlauf.", ""),
    "Wiedervorlage": ("Termin, an dem das Angebot wieder auf der Startseite erscheint.", ""),
    "Dokumentenablage / ERP-Verknüpfung": ("Angebot mit der ERP-Angebotsnummer verknüpfen und Dokumente dort "
                                           "ablegen.", ""),
    "Kalkulation (PDF)": ("Interne Kalkulation als PDF: Kosten je Position, Zeiten, Zuschläge.", "Nur intern."),
    "Werkstattpapiere (PDF)": ("Fertigungsunterlagen: Schnittplan, Stangen, Teile je Position.", ""),
    "Prüfplan / Messprotokoll (PDF)": ("Prüfplan mit Maßen je Teil zum Ausfüllen in der Fertigung.", ""),
    "Lieferschein": ("Lieferschein zu den Positionen des Angebots.", ""),
    "Etiketten mit QR-Code (PDF)": ("Etiketten je Position mit Artikel, Menge und QR-Code.", ""),
    "Palettenbegleitschein": ("Begleitschein je Palette aus dem Packplan der Fracht.", ""),
    "Teilebilder je Position (PNG)": ("Ein Bild je Position als PNG-Datei in einem Ordner.", ""),
    "Übergabe an CAM (Ordner)": ("Ordner mit den Dateien der Positionen für die CAM-Programmierung.", ""),
    "Kopf + Positionen": ("CSV-Export: Angebotskopf und Positionen als zwei CSV-Dateien (z. B. für Excel).", ""),
    "Nur Angebotskopf": ("CSV-Export: nur der Angebotskopf als CSV-Datei.", ""),
    "Nur Angebotspositionen": ("CSV-Export: nur die Positionen als CSV-Datei.", ""),
    "Stückliste je Satz/Baugruppe": ("CSV-Export: Stückliste je Satz bzw. Baugruppe.", ""),
    "Materialanfrage (E-Mail)": ("Materialanfrage an die Lieferanten in Outlook: Stangen je Staffel, ohne "
                                 "Dateien.", ""),
    "Lieferantenangebote": ("Preise aus Lieferantenangeboten übernehmen und vergleichen.", ""),
    "Verlauf der Lieferanten-Anfragen": ("Welche Materialanfragen wann an wen gingen.", ""),
    "Material aus Lager": ("Stangen aus dem Lager für dieses Angebot vormerken.", ""),
    "Mit voriger Fassung vergleichen": ("Unterschiede zur vorigen Fassung des Angebots je Position.", ""),
    "Warum teurer? Positionen vergleichen": ("Zwei Positionen nebeneinander: welcher Baustein den Preisunterschied "
                                             "macht.", ""),
    "Angebotsvarianten A–E": ("Bis zu fünf Varianten des Angebots zum Vergleich anlegen.", ""),
    "Preisleiter": ("Marge, Mindest- und Zielmarge; Gewinn auf Wunsch anpassen.", "Ändert den Gewinn nur auf Klick."),
    "Varianten vergleichen": ("Varianten A–E nebeneinander mit Preisen.", ""),
    "Als Referenzangebot festhalten": ("Heutigen Verkaufspreis als Referenz merken bzw. wieder entfernen.", ""),
    "Position als Vorlage speichern": ("Gewählte Position als Vorlage für spätere Angebote ablegen.", ""),
    "Bauteilbibliothek": ("Gespeicherte Bauteile suchen und als Position übernehmen.", ""),
    "Teilefamilie aus Position": ("Ähnliche Teile als Familie aus der gewählten Position anlegen.", ""),
    "Füllteile vorschlagen": ("Kleine Teile, die in die Reste der Stangen passen.", "Nur Vorschlag."),
    "Arbeitsgänge vorschlagen": ("Arbeitsgänge je Position aus den Merkmalen vorschlagen.", "Nur Vorschlag."),
    "Schneidweg berechnen": ("Schneidweg und Einstiche der gewählten Positionen aus der Geometrie neu bestimmen.", ""),
    "Schweißnaht": ("Schweißnähte der Baugruppe erfassen und rechnen.", ""),
    "Fertigungsstatus": ("Stand der Fertigung je Position.", ""),
    "Reklamation erfassen": ("Reklamation zu diesem Angebot bzw. Auftrag erfassen.", ""),
    "Ordner öffnen": ("Angebotsordner im Explorer öffnen.", ""),
    "Dateien im Austausch": ("Dateien dieses Angebots im gemeinsamen Austauschordner.", ""),
}


def name(aktion):
    """Menütext ohne Kürzel-& und ohne „ …“."""
    return aktion.text().replace("&", "").removesuffix("…").strip()


def gruppen(seite):
    """[(Gruppentitel, [QAction])] wie im Menü „Ausgaben“: Angebots-Check, die Gruppen, dann der Rest; nur sichtbare
    Einträge (abgeschaltete Funktionen fehlen)."""
    menue = seite.weitere.menu()
    menue.aboutToShow.emit()            # Sichtbarkeit wie beim Aufklappen des Menüs (Check, leere Gruppen)
    out, rest = [], []
    for a in menue.actions():
        if a.isSeparator() or not a.isVisible():
            continue
        sub = a.menu()
        if sub is not None and sub in seite.ausgaben_gruppen.values():
            titel = next(t for t, m in seite.ausgaben_gruppen.items() if m is sub)
            eintraege = []
            for x in sub.actions():
                if x.isSeparator() or not x.isVisible() or not x.text():
                    continue
                if x.menu() is not None:        # Untermenü (CSV-Export): seine Einträge einzeln
                    eintraege += [y for y in x.menu().actions() if not y.isSeparator() and y.isVisible() and y.text()]
                else:
                    eintraege.append(x)
            if eintraege:
                out.append((titel, eintraege))
        elif a.text():
            rest.append(a)
    rest = [a for a in rest if a is not getattr(seite, "ausgabe_bereich_aktion", None)]
    check = [a for a in rest if a is getattr(seite, "check_aktion", None)]
    rest = [a for a in rest if a not in check]
    return ([("Prüfen vor dem Versand", check)] if check else []) + out + ([("Ordner", rest)] if rest else [])


def anzeige(seite, aktion):
    """Text im Baum: Einträge eines Untermenüs (CSV-Export) mit dessen Titel davor."""
    from PySide6.QtWidgets import QMenu
    text = aktion.text().replace("&", "")
    eltern = aktion.parent()
    if isinstance(eltern, QMenu) and eltern is not seite.weitere.menu() \
            and eltern not in seite.ausgaben_gruppen.values() and eltern.title():
        return f"{eltern.title()}: {text}"
    return text


def vorschau_html(aktion):
    """Text der Vorschau rechts (Rich Text)."""
    was, hinweis = VORSCHAU.get(name(aktion), ("", ""))
    teile = [f"<p style='font-size:13pt'><b>{escape(name(aktion))}</b></p>"]
    teile.append(f"<p>{escape(was or aktion.toolTip() or name(aktion))}</p>")
    if hinweis:
        teile.append(f"<p style='color:{stil.umsetzen(design.TEXT_GRAU)}'>{escape(hinweis)}</p>")
    kuerzel = aktion.shortcut().toString()
    if kuerzel:
        teile.append(f"<p style='color:{stil.umsetzen(design.TEXT_GRAU)}'>Tastenkürzel: {escape(kuerzel)}</p>")
    if not aktion.isEnabled():
        teile.append("<p><b>Gerade nicht möglich</b> (z. B. ohne Positionen oder nur Lesen).</p>")
    return "".join(teile)


class AusgabeBereich(QDialog):
    """Fenster „Ausgaben“: Gruppen links, Vorschau und „Ausführen“ rechts."""

    def __init__(self, seite, parent=None):
        super().__init__(parent if parent is not None else seite)
        self.s = seite
        self.setWindowTitle(f"{TITEL} – Angebot {seite.kopf.get('nummer') or ''}")
        self.setProperty("dialog_rahmen", False)        # eigener Kopf und Fußleiste
        self.resize(900, 560)
        lay = QVBoxLayout(self)
        kopf = QLabel(TITEL)
        kopf.setObjectName("seitentitel")
        lay.addWidget(kopf)
        unter = QLabel("Dokumente, Mails und Auswertungen dieses Angebots. Eintrag wählen, rechts steht, was "
                       "entsteht; Ausführen oder Doppelklick startet ihn.")
        unter.setWordWrap(True)
        unter.setObjectName("nebentext")
        lay.addWidget(unter)
        teiler = QSplitter(Qt.Horizontal)
        self.baum = QTreeWidget()
        self.baum.setHeaderHidden(True)
        self.baum.setUniformRowHeights(True)
        self.baum.setObjectName("ausgaben_baum")
        self.aktionen = []
        for titel, eintraege in gruppen(seite):
            g = QTreeWidgetItem([titel])
            g.setFlags(Qt.ItemIsEnabled)
            schrift = g.font(0)
            schrift.setBold(True)
            g.setFont(0, schrift)
            self.baum.addTopLevelItem(g)
            for a in eintraege:
                e = QTreeWidgetItem([anzeige(seite, a)])
                e.setData(0, Qt.UserRole, len(self.aktionen))
                if not a.isEnabled():
                    e.setFlags(e.flags() & ~Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                g.addChild(e)
                self.aktionen.append(a)
            g.setExpanded(True)
        self.baum.currentItemChanged.connect(lambda *_: self._zeigen())
        self.baum.itemDoubleClicked.connect(lambda item, _s: self.ausfuehren() if item.childCount() == 0 else None)
        teiler.addWidget(self.baum)
        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        self.vorschau = QLabel()
        self.vorschau.setObjectName("ausgabe_vorschau")
        self.vorschau.setWordWrap(True)
        self.vorschau.setTextFormat(Qt.RichText)
        self.vorschau.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        rl.addWidget(self.vorschau, 1)
        teiler.addWidget(rechts)
        teiler.setSizes([380, 520])
        lay.addWidget(teiler, 1)
        self.ausfuehren_knopf = QPushButton("Ausführen")
        self.ausfuehren_knopf.setObjectName("primaer")
        self.ausfuehren_knopf.setDefault(True)
        self.ausfuehren_knopf.clicked.connect(self.ausfuehren)
        zu = QPushButton("Schließen")
        zu.clicked.connect(self.reject)
        fuss = QHBoxLayout()
        fuss.addStretch(1)
        fuss.addWidget(zu)
        fuss.addWidget(self.ausfuehren_knopf)
        lay.addLayout(fuss)
        erste = next((self.baum.topLevelItem(i).child(0) for i in range(self.baum.topLevelItemCount())
                      if self.baum.topLevelItem(i).childCount()), None)
        if erste is not None:
            self.baum.setCurrentItem(erste)
        self._zeigen()
        self.baum.setFocus()

    def gewaehlt(self):
        """Gewählte QAction oder None (Gruppenzeile)."""
        item = self.baum.currentItem()
        i = item.data(0, Qt.UserRole) if item is not None else None
        return self.aktionen[i] if isinstance(i, int) else None

    def _zeigen(self):
        a = self.gewaehlt()
        self.vorschau.setText(vorschau_html(a) if a is not None else "Eintrag links wählen.")
        self.ausfuehren_knopf.setEnabled(a is not None and a.isEnabled())

    def keyPressEvent(self, ereignis):
        if ereignis.key() in (Qt.Key_Return, Qt.Key_Enter) and self.gewaehlt() is not None:
            self.ausfuehren()
            return
        super().keyPressEvent(ereignis)

    def ausfuehren(self):
        """Gewählte Aktion auslösen; das Fenster schließt vorher, damit der Dialog der Aktion vorn steht."""
        a = self.gewaehlt()
        if a is None or not a.isEnabled():
            return None
        self.accept()
        a.trigger()
        return a
