"""Fenster „Importanalyse“ und Schrittleiste des STEP-Prüfdialogs (Importengine, Laserhub-Vergleich, Patrick
20.11.2026, Abschnitt 8 „Benutzeroberfläche modernisieren“).

Schrittleiste: ① Import › ② Analyse › ③ Ergebnis › ④ Kontrolle › ⑤ Korrektur › ⑥ Kalkulation – oben im Prüfdialog,
mit den Zahlen dieses Imports (Dateien, Teile, sicher/prüfen, nicht lesbare Dateien). Kontrolle und Korrektur bleiben
im Prüfdialog (3D, Art, Profil, „Passt“), Kalkulation ist „Übernehmen“.

Importanalyse (Knopf im Prüfdialog), alles aus bauteil_analyse/baugruppe_analyse, nichts wird neu gemessen:
- Bauteile: je verschiedenes Teil Kategorie, Konfidenz, Stufe, Profil, Länge, Anzahl, Bearbeitungen, Komplexität
- Merkmale: alle erkannten Bearbeitungen des gewählten Teils mit Lage, Abmessung, Orientierung, Schnittlänge,
  Bearbeitung, Rolle der Kontur (Anfangsschnitt, Innenkontur, Durchbruch …), Schneidbarkeit 1 … 4 mit Grund
  (konturrolle.py, Tooltip) und Konfidenz
- Baugruppen: Struktur (Knoten), gleiche Teile mit Stückzahl, Varianten, Schweißverbindungen, Materialbedarf
- Dateien: Befunde des Imports (ZIP, Herstellerformate, leere/defekte/doppelte Dateien)
- Geometrieprüfung (Master-Auftrag CAD-Importkern 24.11.2026, step_qualitaet): je Körper Status in Farbe (grün korrekt,
  gelb unsicher, blau reparierbar, rot fehlerhaft, grau ausgeschlossenes Zukaufteil), Toleranzen, Fehlerarten,
  Reparatur-Protokoll und Abgleich mit den Prüfwerten des Original-CAD; je Datei Schema, CAD-System, Einheit,
  Genauigkeit. Ein Klick auf eine Zeile zeigt das ganze Prüfprotokoll des Körpers.
„Bauteilliste als CSV …“ speichert die Bauteilliste.
"""
import html

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (QDialog, QFileDialog, QHeaderView, QLabel, QPushButton, QSplitter,
                               QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import bauteil_analyse as ba
from . import baugruppe_analyse as bga
from . import konturrolle as kr
from . import design, stil

STUFE_FARBE = {"sicher": stil.GRUEN, "prüfen": design.ORANGE, "unsicher": stil.ROT}
# Schneidbarkeit je Kontur (konturrolle.STUFEN): 1 eindeutig … 4 nicht sicher
SCHNEIDBAR_FARBE = {1: stil.GRUEN, 2: design.FOKUS, 3: design.ORANGE, 4: stil.ROT}
SCHRITTE = ("Import", "Analyse", "Ergebnis", "Kontrolle", "Korrektur", "Kalkulation")
ZIFFERN = "①②③④⑤⑥"


def schritt_zahlen(messwerte):
    """Zahlen für die Schrittleiste: dict(dateien, teile, sicher, pruefen, unsicher, nicht_lesbar, hinweise)."""
    ba.analysieren(messwerte)
    befunde = next((m["_import_befunde"] for m in messwerte if m.get("_import_befunde")), [])
    stufen = [ba.von(m)["stufe"] for m in messwerte if not m.get("_import_befund")]
    return dict(dateien=len({m.get("datei") for m in messwerte if not m.get("_import_befund")}),
                teile=len(stufen), sicher=stufen.count("sicher"), pruefen=stufen.count("prüfen"),
                unsicher=stufen.count("unsicher"),
                nicht_lesbar=sum(1 for b in befunde if b.get("stufe") == "Fehler" and b.get("datei") != "andere Dateien"),
                hinweise=sum(1 for b in befunde if b.get("stufe") == "Hinweis"))


def schritt_html(z, aktiv=3, ampel=None):
    """HTML der Schrittleiste; aktiv = Index des aktuellen Schritts (0 … 5). ampel = (sicher, prüfen, nicht
    übernehmbar) aus dem Prüfdialog (Zeilen gleicher Teile, mit fehlenden Profilen): dann zählt die Leiste genau wie
    die Zeile „Erkennung“ unter der Liste."""
    if ampel is not None:
        z = dict(z, sicher=ampel[0], pruefen=ampel[1], unsicher=ampel[2])
    texte = [
        f"{z['dateien']} Datei{'en' if z['dateien'] != 1 else ''}"
        + (f", <span style='color:{stil.ROT}'>{z['nicht_lesbar']} nicht lesbar</span>" if z["nicht_lesbar"] else ""),
        f"{z['teile']} Teil{'e' if z['teile'] != 1 else ''}",
        f"<span style='color:{stil.GRUEN}'>{z['sicher']} sicher</span>"
        + (f" · <span style='color:{design.ORANGE}'>{z['pruefen']} prüfen</span>" if z["pruefen"] else "")
        + (f" · <span style='color:{stil.ROT}'>{z['unsicher']} "
           f"{'nicht übernehmbar' if ampel is not None else 'unsicher'}</span>" if z["unsicher"] else ""),
        "3D, Merkmale", "Art, Profil, Passt", "Übernehmen"]
    teile = []
    for i, (name, text) in enumerate(zip(SCHRITTE, texte)):
        fertig = i <= 2         # Import, Analyse und Ergebnis liegen vor, wenn der Prüfdialog offen ist
        stil_ = "font-weight:600;" if i == aktiv else ""
        zeichen = " ✓" if fertig else ""
        teile.append(f"<span style='{stil_}'>{ZIFFERN[i]} {name}{zeichen}</span> "
                     f"<span style='color:{stil.TEXT_GRAU}'>{text}</span>")
    return " &nbsp;›&nbsp; ".join(teile)


def schrittleiste(messwerte):
    """QLabel mit der Schrittleiste für den Prüfdialog (lab.zahlen merkt die Zahlen für auffrischen)."""
    zahlen = schritt_zahlen(messwerte)
    lab = QLabel(schritt_html(zahlen))
    lab.zahlen = zahlen
    lab.setObjectName("schrittleiste")
    lab.setTextFormat(Qt.RichText)
    lab.setWordWrap(True)
    lab.setToolTip("Ablauf des Imports: Import und Analyse sind erledigt; hier prüfen (3D, Merkmale), bei Bedarf "
                   "korrigieren (Art, Profil, „Passt“) und mit „Übernehmen“ in die Kalkulation geben. Unsichere "
                   "Erkennungen werden nie unbemerkt übernommen: sie bleiben gelb, bis sie bestätigt sind.")
    return lab


def auffrischen(lab, ampel):
    """Schrittleiste mit den Zahlen der Erkennungs-Ampel des Prüfdialogs; alles sicher: Schritt ⑥ Kalkulation."""
    aktiv = 3 if (ampel[1] or ampel[2]) else 5
    lab.setText(schritt_html(lab.zahlen, aktiv, ampel))


def _item(text, farbe=None, rechts=False, tipp=None):
    it = QTableWidgetItem("" if text is None else str(text))
    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if farbe:
        it.setForeground(QBrush(stil.farbe(farbe)))
    if rechts:
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if tipp:
        it.setToolTip(tipp)
    return it


def _zahl(x, st=1):
    try:
        return f"{round(float(x), st):g}".replace(".", ",")
    except (TypeError, ValueError):
        return ""


def zukauf_text(kategorien):
    """Hinweis auf die Zukaufteile des Imports (Blech-, Fräs-, Drehteile) und wie sie angefragt werden."""
    teile = [f"{kategorien[k]} {k}" for k in (ba.BLECH, ba.FRAES, ba.DREH) if kategorien.get(k)]
    if not teile:
        return ""
    return ("Zukaufteile: " + ", ".join(teile) + " – nach dem Übernehmen mit <b>Materialanfrage</b> gesammelt "
            "anfragen (Gruppen Blechteile bzw. Dreh-/Frästeile, mit Zeichnung, DXF und STEP; Rohrmaterial nie mit "
            "Dateien).")


def merkmal_bereich(x, rand=0.6):
    """(z0, z1) längs zum Markieren im 3D (Netz: z = Abstand von Ende A) oder None."""
    if x.get("x0") is not None and x.get("x1") is not None:
        return float(x["x0"]) - rand, float(x["x1"]) + rand
    if x.get("x") is not None:
        return float(x["x"]) - rand, float(x["x"]) + rand
    return None


DATEI_SPALTEN = ("Datei", "Körper", "Volumenkörper", "Einheit", "Geometrie", "Anforderungen")


def datei_anforderungen(messwerte):
    """Je gemessener Datei: Körper, Volumenkörper (oder aus Flächen genäht/offen), Einheit, Geometrieprüfung und eine
    Bewertung wie bei Laserhub „Volumenkörper in mm“ (nur Anzeige, die Messung hat genäht bzw. umgerechnet)."""
    je = {}
    for m in messwerte or ():
        if m.get("_import_befund"):
            continue
        je.setdefault(m.get("datei") or "", []).append(m)
    out = []
    for datei, liste in je.items():
        arten = {}
        for m in liste:
            a = m.get("koerperart") or ("" if m.get("fehler") else "Volumenkörper")
            if a:
                arten[a] = arten.get(a, 0) + 1
        einheiten = sorted({str(m.get("einheit")) for m in liste if m.get("einheit")})
        ungueltig = sum(1 for m in liste if m.get("gueltig") in ("0", "False", "nein", False))
        fehler = sum(1 for m in liste if m.get("fehler"))
        hinweise = []
        if any(a != "Volumenkörper" for a in arten):
            hinweise.append("Flächenmodell: genäht – Ergebnis prüfen" if "Flächenmodell offen" not in arten
                            else "offenes Flächenmodell: Volumen nicht messbar, bitte Volumenkörper anfordern")
        if einheiten and any(e.lower() not in ("mm", "millimeter", "millimetre") for e in einheiten):
            hinweise.append(f"Einheit {', '.join(einheiten)}: in mm umgerechnet")
        if ungueltig:
            hinweise.append(f"{ungueltig} Körper geometrisch ungültig")
        if fehler:
            hinweise.append(f"{fehler} Körper nicht messbar")
        out.append(dict(datei=datei, koerper=len(liste),
                        volumen=", ".join(f"{n}× {a}" if len(arten) > 1 else a for a, n in arten.items()),
                        einheit=", ".join(einheiten) or "mm", gueltig="geprüft, gültig" if not ungueltig
                        else f"{ungueltig} ungültig", ok=not hinweise,
                        bewertung="; ".join(hinweise) or "erfüllt: Volumenkörper in mm"))
    return out


class ImportanalyseDialog(QDialog):
    BAUTEIL_SPALTEN = ("Datei", "Pos.", "Bezeichnung", "Anzahl", "Kategorie", "Erkennung", "Profil", "Länge [mm]",
                       "Bearbeitungen", "Fertigbar", "Komplexität", "Unsicherheiten")
    MERKMAL_SPALTEN = ("Merkmal", "x [mm]", "Lage", "Abmessung", "Orientierung", "Schnittlänge [mm]", "Bearbeitung",
                       "Rolle", "Schneidbarkeit", "Erkennung", "Hinweis")
    SP_SCHNEIDBAR, SP_KONFIDENZ = 8, 9

    def __init__(self, parent, messwerte, ampel=None):
        """ampel = (sicher, prüfen, nicht übernehmbar) des Prüfdialogs für die Schrittleiste (mit fehlenden
        Stammdaten-Profilen); die Konfidenz in der Liste bewertet die Erkennung der Geometrie."""
        super().__init__(parent)
        self.setWindowTitle("Importanalyse")
        self.resize(1200, 680)
        self.messwerte = messwerte
        ba.analysieren(messwerte, neu=True)        # Stand nach den Korrekturen im Prüfdialog
        self.dateien = bga.alle(messwerte)
        self.summe = bga.zusammenfassung(self.dateien)
        lay = QVBoxLayout(self)
        from . import bausteine, step_neben
        kat = ", ".join(f"{n} {k}" for k, n in sorted(self.summe["kategorien"].items(), key=lambda x: -x[1]))
        self.kopf = step_neben.kopf("Importanalyse", f"{self.summe['koerper']} Körper in {self.summe['dateien']} "
                                    f"Datei(en), {self.summe['verschiedene']} verschiedene Teile, "
                                    f"{self.summe['baugruppen']} Rohrlaser-Baugruppe(n) · {kat}")
        lay.addWidget(self.kopf)
        z = schritt_zahlen(messwerte)
        kopf = QLabel(schritt_html(z, aktiv=3, ampel=ampel))
        kopf.setTextFormat(Qt.RichText)
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        zk = zukauf_text(self.summe["kategorien"])
        if zk:          # Laserhub-Vergleich L5: Zukaufteile gesammelt über die vorhandene Materialanfrage
            self.zukauf_hinweis = QLabel(zk)
            self.zukauf_hinweis.setWordWrap(True)
            self.zukauf_hinweis.setObjectName("nebentext")
            lay.addWidget(self.zukauf_hinweis)
        self.reiter = QTabWidget()
        lay.addWidget(self.reiter, 1)
        self._bauteile_reiter()
        self._baugruppen_reiter()
        self._dateien_reiter()
        self._pruefung_reiter()
        self.csv_knopf = bausteine.knopf("Bauteilliste als CSV …", klick=lambda: self.csv_speichern())
        self.csv_knopf.setEnabled(bool(self.zeilen))
        self.fuss = step_neben.fuss([self.csv_knopf], schliessen=self.reject)
        lay.addWidget(self.fuss)

    # ------------------------------------------------------------------ Bauteile + Merkmale
    def _bauteile_reiter(self):
        w = QSplitter(Qt.Vertical)
        self.bauteile = QTableWidget(0, len(self.BAUTEIL_SPALTEN))
        self.bauteile.setHorizontalHeaderLabels(self.BAUTEIL_SPALTEN)
        self.bauteile.horizontalHeaderItem(5).setToolTip(
            "Wie sicher die Geometrie erkannt ist (Ampel: grün ab 90 %, gelb 50–89 %, rot darunter). Ob das Profil "
            "in den Stammdaten fehlt, zeigt der Prüfdialog in der Spalte Hinweis.")
        self.bauteile.setSelectionBehavior(QTableWidget.SelectRows)
        self.bauteile.setSelectionMode(QTableWidget.SingleSelection)
        self.bauteile.verticalHeader().setVisible(False)
        self.zeilen = []
        for d in self.dateien:
            for p in d["positionen"]:
                self.zeilen.append((d, p))
        self.bauteile.setRowCount(len(self.zeilen))
        for r, (d, p) in enumerate(self.zeilen):
            a = ba.von(self.messwerte[p["indizes"][0]])
            bearb = ", ".join(f"{n}× {k}" for k, n in p["merkmale"].items() if k not in (ba.M_GERADE, ba.M_FERTIG))
            fb = self.messwerte[p["indizes"][0]].get("_fertigbarkeit")
            fertig = "nicht geprüft" if fb is None else "ja" if not fb else f"prüfen ({len(fb)})"
            kat = p["kategorie"] + (f" ({p['unterart']})" if p["unterart"] else "")
            werte = (d["datei"], p["nr"], p["bezeichnung"], p["anzahl"], kat, p["stufe"],
                     p["profil"], _zahl(p["laenge"]), bearb, fertig, p["komplexitaet"],
                     "; ".join(a.get("unsicherheiten") or ()) or p["fehler"])
            for c, v in enumerate(werte):
                farbe = STUFE_FARBE.get(p["stufe"]) if c == 5 else STUFE_FARBE.get("prüfen") if c == 9 and fb else None
                tipp = str(v) if c in (8, 11) else "\n".join(x.get("text", "") for x in fb) if c == 9 and fb else None
                it = _item(v, farbe, c in (1, 3, 7), tipp=tipp)
                self.bauteile.setItem(r, c, it)
        self.bauteile.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.bauteile.horizontalHeader().setStretchLastSection(True)
        self.bauteile.itemSelectionChanged.connect(self._merkmale_zeigen)
        w.addWidget(self.bauteile)
        unten = QWidget()
        ul = QVBoxLayout(unten)
        ul.setContentsMargins(0, 0, 0, 0)
        self.merkmal_titel = QLabel("Merkmale: Teil oben wählen")
        ul.addWidget(self.merkmal_titel)
        self.merkmale = QTableWidget(0, len(self.MERKMAL_SPALTEN))
        self.merkmale.setHorizontalHeaderLabels(self.MERKMAL_SPALTEN)
        self.merkmale.verticalHeader().setVisible(False)
        self.merkmale.setSelectionBehavior(QTableWidget.SelectRows)
        self.merkmale.setSelectionMode(QTableWidget.SingleSelection)
        self.merkmale.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.merkmale.horizontalHeader().setStretchLastSection(True)
        self.merkmale.itemSelectionChanged.connect(self._merkmal_markieren)
        # Merkmal im 3D (Laserhub-Vergleich L2, 20.11.2026): gewähltes Merkmal farbig, Bereich längs aus dem Umriss
        from .ansicht3d import Ansicht3D
        nebeneinander = QSplitter(Qt.Horizontal)
        nebeneinander.addWidget(self.merkmale)
        self.ansicht = Ansicht3D()
        self.ansicht.setMinimumWidth(320)
        nebeneinander.addWidget(self.ansicht)
        nebeneinander.setSizes([760, 420])
        ul.addWidget(nebeneinander, 1)
        self.naechstes_knopf = QPushButton("Nächstes zu prüfen ▸")
        self.naechstes_knopf.setToolTip("Springt zum nächsten Merkmal, das nicht sicher erkannt ist, als problematisch "
                                        "oder nicht sicher schneidbar gilt oder eine Konstruktionsregel verletzt, und "
                                        "zeigt es im 3D.")
        self.naechstes_knopf.clicked.connect(lambda: self.naechstes_pruefen())
        ul.addWidget(self.naechstes_knopf, 0, Qt.AlignLeft)
        w.addWidget(unten)
        w.setSizes([240, 420])
        self.reiter.addTab(w, f"Bauteile ({len(self.zeilen)})")
        if self.zeilen:
            self.bauteile.selectRow(0)

    def _merkmale_zeigen(self):
        r = self.bauteile.currentRow()
        if r < 0 or r >= len(self.zeilen):
            return
        d, p = self.zeilen[r]
        a = ba.von(self.messwerte[p["indizes"][0]])
        liste = sorted(a.get("merkmale") or [], key=lambda x: x.get("merkmal") != ba.M_FERTIG)    # Verstöße zuerst
        self.merkmal_liste = liste
        m = self.messwerte[p["indizes"][0]]
        try:
            from . import step
            self.ansicht.setzen(step.netz_der_art(m) if m.get("_netz") else None, p["bezeichnung"])
        except Exception:       # noqa: BLE001 – 3D ist Zusatz
            self.ansicht.setzen(None, p["bezeichnung"])
        k = a.get("kennzahlen") or {}
        self.merkmal_titel.setText(
            f"<b>Pos. {p['nr']} {p['bezeichnung']}</b>: {ba.kurztext(a)} · Wand {_zahl(k.get('wand'), 2)} mm, "
            f"Länge {_zahl(k.get('laenge'))} mm, Querschnitt {_zahl(k.get('querschnitt'))} mm², Volumen "
            f"{_zahl(k.get('volumen_cm3'), 2)} cm³, Gewicht (Stahl) {_zahl(k.get('gewicht_stahl_kg'), 3)} kg, "
            f"Schneidweg {_zahl(k.get('schneidweg'))} mm, {k.get('einstiche', 0)} Einstiche")
        self.merkmale.setRowCount(len(liste))
        for r_, x in enumerate(liste):
            lage = x.get("seite") or (f"{_zahl(x.get('winkel'))}°" if x.get("winkel") is not None else "") or \
                (f"Ende {x['ende']}" if x.get("ende") else "")
            anz = f"{x['anzahl']}× " if (x.get("anzahl") or 1) > 1 else ""
            stufe = "sicher" if x.get("konfidenz", 0) >= ba.GRUEN_AB else "prüfen" if x.get("konfidenz", 0) >= 70 \
                else "unsicher"
            sb = x.get("schneidbar")
            werte = (anz + x.get("merkmal", ""), _zahl(x.get("x")) if x.get("x") is not None else "", lage,
                     x.get("abmessung") or "", x.get("orientierung") or "", _zahl(x.get("schnittlaenge")),
                     x.get("bearbeitung") or "", x.get("rolle") or "",
                     f"{sb} {x.get('schneidbar_text') or ''}" if sb else "", stufe,
                     x.get("hinweis") or x.get("rolle_grund") or "")
            for c, v in enumerate(werte):
                farbe = STUFE_FARBE.get(stufe) if c == self.SP_KONFIDENZ else \
                    SCHNEIDBAR_FARBE.get(sb) if c == self.SP_SCHNEIDBAR else None
                it = _item(v, farbe, c in (1, 5, self.SP_KONFIDENZ))
                if c == self.SP_SCHNEIDBAR and x.get("rolle_grund"):
                    it.setToolTip(x["rolle_grund"])
                self.merkmale.setItem(r_, c, it)

    def _merkmal_markieren(self):
        r = self.merkmale.currentRow()
        liste = getattr(self, "merkmal_liste", [])
        if r < 0 or r >= len(liste):
            self.ansicht.markieren()
            return None
        bereich = merkmal_bereich(liste[r])
        self.ansicht.markieren(z_bereich=bereich)
        return bereich

    def naechstes_pruefen(self):
        """Nächstes Merkmal mit Konfidenz unter grün, Schneidbarkeit 3/4 (problematisch, nicht sicher) oder Fertigbarkeit
        nach der Auswahl, über alle Teile; True =
        gefunden (Teil und Merkmal gewählt, im 3D markiert)."""
        n = len(self.zeilen)
        if not n:
            return False
        start_t, start_m = max(self.bauteile.currentRow(), 0), self.merkmale.currentRow()
        for schritt in range(n + 1):
            t = (start_t + schritt) % n
            a = ba.von(self.messwerte[self.zeilen[t][1]["indizes"][0]])
            liste = sorted(a.get("merkmale") or [], key=lambda x: x.get("merkmal") != ba.M_FERTIG)
            ab = start_m + 1 if schritt == 0 else 0
            for i in range(ab, len(liste)):
                if liste[i].get("konfidenz", 100) < ba.GRUEN_AB or (liste[i].get("schneidbar") or 0) >= kr.PRUEFEN_AB:
                    if t != self.bauteile.currentRow():
                        self.bauteile.selectRow(t)
                    self.merkmale.selectRow(i)
                    return True
        return False

    # ------------------------------------------------------------------ Baugruppen
    def _baugruppen_reiter(self):
        baum = QTreeWidget()
        baum.setHeaderLabels(("Baugruppe / Teil", "Anzahl", "Kategorie", "Profil", "Länge [mm]", "Erkennung",
                              "Hinweis"))
        for d in self.dateien:
            if not d["baugruppe"]:
                continue
            art = "Rohrlaser-Baugruppe" if d["rohrlaser_baugruppe"] else "mehrteilige Datei"
            wurzel = QTreeWidgetItem([d["datei"], str(d["koerper"]), art, "", "", "",
                                      f"{d['verschiedene']} verschiedene Teile"
                                      + (f", {len(d['verbindungen'])} Verbindungen ({_zahl(d['naht_laenge'])} mm)"
                                         if d["verbindungen"] else "")])
            baum.addTopLevelItem(wurzel)
            knoten_items = {}
            for p in d["positionen"]:
                for pfad, n in (p["knoten"] or {"": p["anzahl"]}).items():
                    eltern = wurzel
                    if pfad and pfad != d["datei"].rsplit(".", 1)[0]:
                        if pfad not in knoten_items:
                            knoten_items[pfad] = QTreeWidgetItem(wurzel, [pfad, "", "Unterbaugruppe"])
                        eltern = knoten_items[pfad]
                    var = next((v for v in d["varianten"] if v["nr"] == p["nr"]), None)
                    it = QTreeWidgetItem(eltern, [f"Pos. {p['nr']} {p['bezeichnung']}", str(n), p["kategorie"],
                                                  p["profil"], _zahl(p["laenge"]), p["stufe"],
                                                  f"Variante von Pos. {var['von']}: {var['text']}" if var else ""])
                    it.setForeground(5, QBrush(stil.farbe(STUFE_FARBE.get(p["stufe"], stil.TEXT))))
            if d["verbindungen"]:
                vb = QTreeWidgetItem(wurzel, ["Verbindungen (Schweißnähte, Überschneidungen)",
                                              str(len(d["verbindungen"]))])
                for v in d["verbindungen"][:200]:
                    QTreeWidgetItem(vb, [" ↔ ".join(f"Pos. {n}" for n in v["positionen"]), "", v["stossart"], "",
                                         _zahl(v["laenge"]), v["status"], v["aufteilung"]])
            if d["materialbedarf_mm"]:
                mb = QTreeWidgetItem(wurzel, ["Materialbedarf je Profil (ohne Verschnitt)"])
                for prof, mm in d["materialbedarf_mm"].items():
                    QTreeWidgetItem(mb, [prof, "", "", "", _zahl(mm, 0), "", f"{_zahl(mm / 1000, 2)} m"])
            wurzel.setExpanded(True)
        baum.header().setSectionResizeMode(QHeaderView.ResizeToContents)
        if baum.topLevelItemCount() == 0:
            QTreeWidgetItem(baum, ["Keine Datei mit mehreren Teilen"])
        self.baugruppen = baum
        self.reiter.addTab(baum, "Baugruppen")

    # ------------------------------------------------------------------ Dateien
    def _dateien_reiter(self):
        """Anforderungen je Datei (Laserhub L6: Volumenkörper, Einheit mm, Anzahl Körper; aus der vorhandenen
        Messung) und darunter die Befunde des Imports (ZIP, Herstellerformate, Dubletten, defekte Dateien)."""
        w = QSplitter(Qt.Vertical)
        zeilen = datei_anforderungen(self.messwerte)
        t1 = QTableWidget(len(zeilen), len(DATEI_SPALTEN))
        t1.setHorizontalHeaderLabels(DATEI_SPALTEN)
        t1.verticalHeader().setVisible(False)
        for r, z in enumerate(zeilen):
            werte = (z["datei"], z["koerper"], z["volumen"], z["einheit"], z["gueltig"], z["bewertung"])
            for c, v in enumerate(werte):
                farbe = (stil.GRUEN if z["ok"] else STUFE_FARBE["prüfen"]) if c == 5 else None
                t1.setItem(r, c, _item(v, farbe, c == 1, tipp=str(v) if c == 5 else None))
        t1.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t1.horizontalHeader().setStretchLastSection(True)
        self.datei_tabelle = t1
        w.addWidget(t1)
        befunde = next((m["_import_befunde"] for m in self.messwerte if m.get("_import_befunde")), [])
        t = QTableWidget(len(befunde), 3)
        t.setHorizontalHeaderLabels(("Datei", "Stufe", "Befund"))
        t.verticalHeader().setVisible(False)
        for r, b in enumerate(befunde):
            for c, v in enumerate((b.get("datei"), b.get("stufe"), b.get("text"))):
                t.setItem(r, c, _item(v, stil.ROT if c == 1 and b.get("stufe") == "Fehler" else None))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setStretchLastSection(True)
        self.befunde = t
        w.addWidget(t)
        w.setSizes([300, 200])
        self.reiter.addTab(w, f"Dateien ({len(zeilen)}, {len(befunde)} Befund{'e' if len(befunde) != 1 else ''})")

    # ------------------------------------------------------------------ Geometrieprüfung
    def _pruefung_reiter(self):
        w = QSplitter(Qt.Vertical)
        oben = QWidget()
        lo = QVBoxLayout(oben)
        lo.setContentsMargins(0, 0, 0, 0)
        self.pruefung_dateien = geometrie_dateien(self.messwerte)
        kopf = QLabel(pruefung_kopf_html(self.pruefung_dateien))
        kopf.setTextFormat(Qt.RichText)
        kopf.setWordWrap(True)
        lo.addWidget(kopf)
        self.pruefung_zeilen = geometrie_zeilen(self.messwerte)
        t = QTableWidget(len(self.pruefung_zeilen), len(PRUEF_SPALTEN))
        t.setHorizontalHeaderLabels(PRUEF_SPALTEN)
        t.verticalHeader().setVisible(False)
        t.setSelectionBehavior(QTableWidget.SelectRows)
        t.setSelectionMode(QTableWidget.SingleSelection)
        for r, z in enumerate(self.pruefung_zeilen):
            for c, v in enumerate(z["werte"]):
                t.setItem(r, c, _item(v, STATUS_FARBE.get(z["status"]) if c == 3 else None, c == 1,
                                      tipp=str(v) if c >= 4 else None))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setStretchLastSection(True)
        self.pruefung_tabelle = t
        lo.addWidget(t)
        w.addWidget(oben)
        self.pruefung_text = QTextBrowser()
        self.pruefung_text.setOpenLinks(False)
        self.pruefung_text.setHtml("Körper wählen: hier steht dann das ganze Prüfprotokoll.")
        w.addWidget(self.pruefung_text)
        w.setSizes([380, 200])
        t.itemSelectionChanged.connect(self._pruefung_zeigen)
        n = sum(1 for z in self.pruefung_zeilen if z["status"] in ("fehlerhaft", "reparierbar", "unsicher"))
        self.reiter.addTab(w, f"Geometrieprüfung ({n} prüfen)" if n else "Geometrieprüfung")

    def _pruefung_zeigen(self):
        r = self.pruefung_tabelle.currentRow()
        if 0 <= r < len(self.pruefung_zeilen):
            self.pruefung_text.setHtml(protokoll_html(self.pruefung_zeilen[r]))

    def csv_speichern(self, pfad=None):
        if pfad is None:
            pfad, _ = QFileDialog.getSaveFileName(self, "Bauteilliste speichern", "Bauteilliste.csv",
                                                  "CSV (*.csv)")
            if not pfad:
                return None
        return bga.csv_schreiben(self.dateien, pfad)


# ---------------------------------------------------------------------------------------------- Geometrieprüfung
PRUEF_SPALTEN = ("Datei", "Körper", "Bauteil", "Status", "Toleranz [mm]", "Fehler", "Reparatur", "CAD-Prüfwerte",
                 "Hinweise")
STATUS_FARBE = {"korrekt": stil.GRUEN, "unsicher": design.ORANGE, "reparierbar": design.FOKUS, "fehlerhaft": stil.ROT,
                "Zukauf": stil.TEXT_GRAU, "nicht geprüft": stil.TEXT_GRAU}
EINGESCHRAENKT_ZUSATZ = " · eingeschränkt geprüft"
STATUS_TEXT = {"korrekt": "korrekt erkannt", "unsicher": "unsicher", "reparierbar": "reparierbar",
               "fehlerhaft": "fehlerhaft", "Zukauf": "ausgeschlossen (Zukauf)", "nicht geprüft": "nicht geprüft"}
FEHLER_TEXT = {
    "ungueltige_flaechen": "ungültige Flächen", "nicht_pruefbar": "Kontur nicht prüfbar",
    "selbstueberschneidung": "Selbstüberschneidung",
    "luecken": "Lücken zwischen Kanten", "kleine_kanten": "sehr kleine Kanten", "entartete_kanten": "entartete Kanten",
    "offene_kanten": "offene Kanten", "falsch_orientiert": "falsch orientierte Kanten", "kein_volumen": "kein Volumen",
    "nicht_geschlossen": "nicht geschlossen",
}


def _json(x):
    import json
    if isinstance(x, dict) or x is None:
        return x
    try:
        return json.loads(x) if x else None
    except (TypeError, ValueError):
        return None


def _mm(x):
    try:
        return f"{float(x):.2g}".replace(".", ",")
    except (TypeError, ValueError):
        return ""


def _tol(x):
    """Toleranz lesbar: sehr kleine Werte (Genauigkeit der CAD-Systeme, 1e-7 mm) als „< 0,0001“."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return ""
    return "< 0,0001" if x < 1e-4 else f"{x:.4f}".rstrip("0").replace(".", ",")


def _tol_html(x):
    """_tol für HTML-Text: „< 0,0001“ maskiert, sonst liest Qt das „<“ als Tag und verschluckt den Rest der Zeile
    (Prüfprotokoll zeigte z. B. nur „größte“ ohne Wert)."""
    return html.escape(_tol(x), quote=False)


def _prozent(x):
    return "" if x is None else f"{float(x) * 100:.3f} %".replace(".", ",")


def geometrie_zeilen(messwerte):
    """Je Körper eine Zeile der Geometrieprüfung: dict(werte (wie PRUEF_SPALTEN), status, pruefung, m)."""
    out = []
    for m in messwerte or ():
        if m.get("_import_befund"):
            continue
        q = _json(m.get("pruefung"))
        status = "Zukauf" if m.get("_normteil") else (q or {}).get("status") or "nicht geprüft"
        tol = (q or {}).get("toleranz") or {}
        fehler = ", ".join(f"{n}× {FEHLER_TEXT.get(c, c)}" for c, n in ((q or {}).get("fehler") or {}).items())
        rep = (q or {}).get("reparatur")
        rep_text = f"Klasse {rep['klasse']}" + (" (gemessen mit Reparatur)" if q.get("gemessen_mit_reparatur") else
                                                "") if rep else ""
        cad = (q or {}).get("cad_referenz")
        cad_text = (f"{cad['status']} (Volumen {_prozent(cad.get('volumen_rel'))})" if cad else "")
        hinweise = list((q or {}).get("hinweise") or [])
        if m.get("fehler"):
            hinweise.insert(0, str(m["fehler"]))
        st_text = STATUS_TEXT.get(status, status)
        if (q or {}).get("pruefumfang") == "eingeschränkt" and status != "Zukauf":
            st_text += EINGESCHRAENKT_ZUSATZ    # C-2026-002 Paket 1: Status bleibt, Prüfumfang daneben
        werte = (m.get("datei") or "", m.get("koerper") or "", m.get("bauteil") or m.get("artikel") or "",
                 st_text,
                 f"{_tol(tol.get('max'))} ({tol.get('stufe')})" if tol.get("max") is not None else "", fehler,
                 rep_text, cad_text, "; ".join(hinweise))
        out.append(dict(werte=werte, status=status, pruefung=q, m=m))
    return out


def geometrie_dateien(messwerte):
    """{Datei: Kennzahlen der Datei (pruefung_datei)} in der Reihenfolge der Messwerte."""
    out = {}
    for m in messwerte or ():
        d = _json(m.get("pruefung_datei"))
        if d and (m.get("datei") or "") not in out:
            out[m.get("datei") or ""] = d
    return out


def pruefung_kopf_html(dateien):
    """Je Datei eine Zeile: Schema, CAD-System, Einheit, Genauigkeit, Körper je Status, Reparaturen, CAD-Prüfwerte."""
    if not dateien:
        return "Keine Geometrieprüfung vorhanden (Messung vor Version 1.31 der STEP-Messung)."
    zeilen = []
    for name, d in dateien.items():
        st = d.get("status") or {}
        ampel = " · ".join(f"<span style='color:{STATUS_FARBE[k]}'>{st.get(k, 0)} {STATUS_TEXT[k]}</span>"
                           for k in ("korrekt", "unsicher", "reparierbar", "fehlerhaft") if st.get(k))
        teile = [x for x in (d.get("schema"), d.get("system"), f"Einheit {d.get('einheit')}" if d.get("einheit")
                             else "", f"Genauigkeit der Datei {_tol_html(d.get('unsicherheit_mm'))} mm"
                             if d.get("unsicherheit_mm") else "",
                             f"größte Toleranz {_tol_html(d.get('toleranz_max'))} mm ({d.get('toleranz_stufe')})"
                             if d.get("toleranz_max") is not None else "") if x]
        cad = d.get("cad_abgleich") or {}
        if d.get("cad_pruefwerte"):
            teile.append("CAD-Prüfwerte: " + (", ".join(f"{n} {k}" for k, n in cad.items()) or "keinem Körper "
                                                                                                "zuzuordnen"))
        else:
            teile.append("keine CAD-Prüfwerte in der Datei")
        if d.get("reparaturen"):
            teile.append("Reparatur-Proben: " + ", ".join(f"{n}× Klasse {k}" for k, n in sorted(d["reparaturen"].items())))
        if d.get("doppelte_koerper"):
            teile.append(f"<span style='color:{stil.ROT}'>{d['doppelte_koerper']} doppelte Körper</span>")
        geo = d.get("geometrie") or {}
        if geo.get("art"):      # Geometrieart der Datei (K3): reine Netze/Facetten orange mit Hinweis
            text = f"Geometrie {geo['art']}" + (f", {geo['verweise']} externe Verweise" if geo.get("verweise") else "")
            teile.append(f"<span style='color:{stil.ORANGE}'>{text} ({html.escape(geo.get('hinweis') or '')})"
                         "</span>" if geo.get("netzbegrenzt") or geo["art"] == "gemischt" else text)
        teile += leseprofil_teile(d)
        kz = d.get("kantenzahl") or {}
        if kz.get("datei") is not None:
            gleich = kz["datei"] == kz.get("gelesen")
            teile.append(f"Kanten: Datei {kz['datei']}, gelesen {kz.get('gelesen')}" if gleich else
                         f"<span style='color:{stil.ORANGE}'>Kanten: Datei {kz['datei']}, gelesen "
                         f"{kz.get('gelesen')}</span> ({kz.get('hinweis')})")
        zeilen.append(f"<b>{name}</b>: {ampel}<br>" + " · ".join(teile))
    legende = " ".join(f"<span style='color:{STATUS_FARBE[k]}'>■</span> {STATUS_TEXT[k]}"
                       for k in ("korrekt", "unsicher", "reparierbar", "fehlerhaft", "Zukauf"))
    return "<br>".join(zeilen) + f"<br><small>{legende}. Die Messung rechnet immer mit dem Körper wie in der " \
        "STEP-Datei; eine Reparatur wird nur bei Klasse 1 und gescheiterter Messung verwendet.</small>"


def leseprofil_teile(d):
    """Einlesen und Prüfumfang einer Datei (pruefprofil, C-2026-002 Paket 1) als Textteile der Kopfzeile."""
    out = []
    pp = d.get("pruefprofil") or {}
    if pp:
        leser = pp.get("leser") or "?"
        if pp.get("shapefix") == "beschleunigt":
            aus = ", ".join(n.split(".")[-1] for n in pp.get("ausgelassen") or ())
            out.append(f"<span style='color:{stil.ORANGE}'>Einlesen beschleunigt ({leser}): {html.escape(aus)} "
                       "aus</span>")
        elif pp.get("shapefix") == "vollständig":
            out.append(f"Einlesen mit vollständiger Heilung ({leser})" + (
                ", schnelles Einlesen war ungültig und wurde verworfen" if pp.get("nachgelesen") else ""))
        else:
            out.append(f"Einlesen: Heilung nicht feststellbar ({leser})")
        if pp.get("rueckfall"):
            out.append(f"<span style='color:{stil.ORANGE}'>ohne Baugruppenstruktur gelesen (Rückfall)</span>")
    u = d.get("pruefumfang") or {}
    if u.get("eingeschränkt"):
        out.append(f"<span style='color:{stil.ORANGE}'>{u['eingeschränkt']} Körper eingeschränkt geprüft</span>")
    return out


def protokoll_html(z):
    """Ganzes Prüfprotokoll eines Körpers."""
    q, m = z.get("pruefung") or {}, z.get("m") or {}
    if not q:
        return "Für diesen Körper liegt keine Geometrieprüfung vor."
    farbe = STATUS_FARBE.get(z["status"], stil.TEXT)
    out = [f"<b>Körper {m.get('koerper')}</b> {m.get('bauteil') or ''} – "
           f"<b style='color:{farbe}'>{STATUS_TEXT.get(z['status'], z['status'])}</b>",
           f"Eingelesen als: {q.get('eingelesen') or ''}, {q.get('flaechen', 0)} Flächen, "
           f"{q.get('freiform_flaechen', 0)} Freiformflächen"]
    tol = q.get("toleranz") or {}
    if tol:
        out.append("Toleranzen nach dem Einlesen [mm]: " + ", ".join(
            f"{n} {_tol_html(tol.get(k))}" for n, k in (("größte", "max"), ("Mittel", "mittel"), ("Punkte", "punkte"),
                                                   ("Kanten", "kanten"), ("Flächen", "flaechen"))) +
            f" – Stufe {tol.get('stufe')}")
    out.append(f"Offene Kanten: {q.get('offene_kanten', 0)}, falsch orientierte Kanten: {q.get('falsch_orientiert', 0)}")
    if q.get("fehler"):
        out.append("Fehler: " + ", ".join(f"{n}× {FEHLER_TEXT.get(c, c)}" for c, n in q["fehler"].items()))
    r = q.get("reparatur")
    if r:
        ab = r.get("abweichung") or {}
        out.append(f"Reparatur-Probe (Kopie, Genauigkeit {_mm(r.get('genauigkeit_mm'))} mm, höchstens "
                   f"{_mm(r.get('max_toleranz_mm'))} mm): <b>Klasse {r['klasse']}</b> – {r.get('text')}")
        v, n = r.get("vorher") or {}, r.get("nachher") or {}
        out.append(f"vorher gültig {'ja' if v.get('gueltig') else 'nein'}, Toleranz {_mm(v.get('toleranz_max'))} mm, "
                   f"{v.get('offene_kanten', 0)} offene Kanten · nachher gültig "
                   f"{'ja' if n.get('gueltig') else 'nein'}, Toleranz {_mm(n.get('toleranz_max'))} mm, "
                   f"{n.get('offene_kanten', 0)} offene Kanten")
        if ab:
            out.append(f"Abweichung: Volumen {_prozent(ab.get('volumen_rel'))}, Oberfläche "
                       f"{_prozent(ab.get('flaeche_rel'))}, Hülle {_mm(ab.get('huelle_mm'))} mm, Schwerpunkt "
                       f"{_mm(ab.get('schwerpunkt_mm'))} mm")
        if q.get("gemessen_mit_reparatur"):
            out.append("<b>Gemessen mit der reparierten Kopie</b> (die Messung des Originals war gescheitert).")
    c = q.get("cad_referenz")
    if c:
        out.append(f"Prüfwerte des Original-CAD: <b>{c['status']}</b> – Volumen {_prozent(c.get('volumen_rel'))}, "
                   f"Oberfläche {_prozent(c.get('flaeche_rel'))}"
                   + (f", Schwerpunkt {_mm(c.get('schwerpunkt_mm'))} mm" if c.get("schwerpunkt_mm") is not None
                      else ""))
    if q.get("doppelt_zu"):
        out.append(f"Liegt deckungsgleich auf Körper {q['doppelt_zu']}.")
    out += kanten_zeilen(q.get("kantenkatalog"))
    out += genauigkeit_zeilen(m)
    out += umfang_zeilen(q)
    out += herkunft_zeilen(q)
    for h in q.get("hinweise") or ():
        out.append("• " + h)
    return "<br>".join(out)


def genauigkeit_zeilen(m):
    """Algorithmus 3.0 Q0: Genauigkeitsklasse je Rechengröße (genauigkeit.py) als eine Zeile des Prüfprotokolls."""
    from . import genauigkeit
    try:
        liste = genauigkeit.klassen(m)
    except Exception:       # noqa: BLE001 – Zusatzzeile
        return []
    return [genauigkeit.text(liste, html_=True)] if liste else []


def umfang_zeilen(q):
    """Prüfumfang des Körpers (C-2026-002 Paket 1): vollständig oder eingeschränkt mit Grund je Einschränkung."""
    if not q.get("pruefumfang"):
        return []
    liste = q.get("einschraenkungen") or []
    if q["pruefumfang"] == "eingeschränkt":
        out = [f"Prüfumfang: <b style='color:{stil.ORANGE}'>eingeschränkt</b> – nicht alle Prüfungen liefen (Grund "
               "darunter); an den Messwerten ändert der Prüfumfang nichts"]
    else:
        out = [f"Prüfumfang: <b style='color:{stil.GRUEN}'>vollständig</b>"]
    for e in liste:
        out.append(f"{'⚠' if e.get('ebene') == 'Einschränkung' else 'ℹ'} {html.escape(e.get('text') or '')}")
    return out


def herkunft_zeilen(q):
    """Herkunft der gemessenen Geometrie (C-2026-002 Paket 2) als Zeilen des Prüfprotokolls."""
    z = herkunft_texte(q.get("herkunft"))
    return ["Herkunft:"] + [f"· {html.escape(x)}" for x in z] if z else []


def _komma(x):
    """Zahl mit Komma, ohne Exponent (1e-07 → 0,0000001)."""
    if not isinstance(x, (int, float)):
        return "?"
    t = f"{x:.10f}".rstrip("0").rstrip(".") if abs(x) < 1e-3 and x else f"{x:g}"
    return t.replace(".", ",")


HEILTEXT = {        # häufige Meldungen der OpenCascade-Heilung auf Deutsch (Anzeige; das Protokoll speichert das Original)
    "Faces were incorrectly oriented in the shell, corrected": "Flächen in der Schale falsch orientiert, korrigiert",
    "Wire was split on several wires": "Kantenzug in mehrere Kantenzüge geteilt",
    "Shell was split on several shells": "Schale in mehrere Schalen geteilt",
    "Face was split on several faces": "Fläche in mehrere Flächen geteilt",
    "Edges were merged": "Kanten zusammengelegt",
    "Wire was reordered": "Kanten im Kantenzug neu geordnet",
}


def herkunft_texte(h):
    """Herkunft (step_qualitaet.herkunft, C-2026-002 Paket 2) als Textzeilen: Einlesen, Vorgaben, Heilung, Nähen,
    Reparatur, gemessen mit."""
    if not h:
        return []
    z = []
    g = h.get("datei_genauigkeit_mm")
    lesen = f"Eingelesen mit {h.get('leser') or '?'}, Heilung {h.get('shapefix') or 'unbekannt'}"
    if h.get("nachgelesen"):
        lesen += " (schnelles Einlesen verworfen)"
    if g:
        lesen += f", Genauigkeit laut Datei {_komma(g)} mm"
    if h.get("toleranz_gelesen_mm") is not None:
        lesen += f", Toleranz danach bis {_komma(h['toleranz_gelesen_mm'])} mm"
    z.append(lesen)
    v = h.get("vorgaben") or {}
    if v:
        modus = "laut Datei" if v.get("read.precision.mode") == "File" else \
            f"{v.get('read.precision.mode', '?')} {_komma(v.get('read.precision.val'))} mm"
        z.append(f"Lesegenauigkeit {modus}, Höchstwert {_komma(v.get('read.maxprecision.val'))} mm "
                 f"({v.get('read.maxprecision.mode', '?')}"
                 + (": darf zur Gültigkeit überschritten werden)" if v.get("read.maxprecision.mode") == "Preferred"
                    else ")"))
    hl = h.get("heilung_lesen")
    if hl and (hl.get("warnungen") or hl.get("fehler")):
        texte = "; ".join(f"{n}× {HEILTEXT.get(t, t)}" for t, n in list((hl.get("texte") or {}).items())[:3])
        z.append(f"Heilung beim Einlesen ({'dieser Körper' if hl.get('bezug') == 'Körper' else 'ganze Datei'}): "
                 f"{hl.get('warnungen', 0)} Warnung(en), {hl.get('fehler', 0)} Fehler" + (f" – {texte}" if texte else ""))
    n = h.get("naehen")
    if n:
        z.append(f"Aus {n.get('flaechen')} Flächen genäht (Toleranz {_komma(n.get('toleranz'))} mm): {n.get('schalen')} "
                 f"Schale(n), {n.get('koerper')} Volumenkörper, {n.get('offen')} offen"
                 + (", natürliche Flächengrenze wieder entfernt" if n.get("natuerliche_grenze_entfernt") else ""))
    r = h.get("reparatur")
    if r:
        teile = [f"Reparatur-Probe Klasse {r.get('klasse')}"]
        if r.get("schritte"):
            teile.append(", ".join(r["schritte"]))
        e = {k: v for k, v in (r.get("ersetzt") or {}).items() if isinstance(v, int) and v}
        if e:
            teile.append("ersetzt: " + ", ".join(f"{v} {k}" for k, v in e.items()))
        lok = r.get("lokal") or {}
        if lok:
            teile.append(f"größte Kantenverschiebung {lok['max_mm']:.4f} mm" if lok.get("bestimmt")
                         else "Kantenverschiebung nicht bestimmt")
            if lok.get("entfernt_lang"):
                teile.append(f"{lok['entfernt_lang']} Kante(n) ohne Nachfolger entfernt")
        z.append(": ".join(teile[:2]) + ("; " + "; ".join(teile[2:]) if len(teile) > 2 else ""))
    z.append(f"Gemessen mit: {h.get('gemessen_mit')}")
    return z


def kanten_zeilen(k):
    """Kantenkatalog des Rohrs (step_kantenkatalog, NexTube-Recherche 30.11.2026) als Zeilen des Prüfprotokolls."""
    if not k:
        return []
    ok = k.get("abdeckung") == 1.0 and not k.get("ausnahmen") and not k.get("schnitt_ohne_kontur") and \
        k.get("pruefung_2d3d") is not False
    farbe = stil.GRUEN if ok else stil.ORANGE
    out = [f"Kanten: <b style='color:{farbe}'>{k.get('mit_datensatz', 0)} von {k.get('kanten', 0)} mit Datensatz</b>"
           + (f", {k['schnitt_ohne_kontur']} Schnittkante(n) ohne Kontur" if k.get("schnitt_ohne_kontur") else "")
           + (f", {len(k['ausnahmen'])} ohne Datensatz ({'; '.join(k['ausnahmen'][:3])})" if k.get("ausnahmen")
              else "")]
    if k.get("kurven"):
        out.append("Kurvenarten: " + ", ".join(f"{n}× {a}" for a, n in k["kurven"].items()))
    if k.get("rollen"):
        out.append("Rollen: " + ", ".join(f"{n}× {r}" for r, n in k["rollen"].items()))
    teile = [f"größte Kantentoleranz {_tol_html(k.get('max_tol_mm'))} mm"]
    if k.get("max_abw_2d3d_mm") is not None:
        n = k.get("nachweis_2d3d") or {}
        art = (f" ({n.get('exakt', 0)} exakt" + (f", {n['stichprobe'] + n.get('fehlgeschlagen', 0)} Stichprobe"
               if n.get("stichprobe") or n.get("fehlgeschlagen") else "") + ")") if n else ""
        teile.append(f"3D-Kurve zu Flächenkurve höchstens {_tol_html(k['max_abw_2d3d_mm'])} mm{art}")
        if k.get("pruefung_2d3d") is False:
            teile.append(f"<span style='color:{stil.ORANGE}'>{k.get('ungeprueft_2d3d')} Modellkante(n) nicht "
                         f"geprüft ({k.get('kanten')} Kanten)</span>")
    elif k.get("pruefung_2d3d") is False:
        teile.append(f"<span style='color:{stil.ORANGE}'>3D-Kurve zu Flächenkurve nicht geprüft "
                     f"({k.get('kanten')} Kanten)</span>")
    if k.get("ohne_flaechenkurve"):
        teile.append(f"{k['ohne_flaechenkurve']} Kante(n) ohne Flächenkurve")
    if k.get("max_abw_linie_genau_mm") is not None:     # G1: angezeigt wird die genaue Linie (netz 'lg')
        teile.append(f"3D-Linie höchstens {_mm(k['max_abw_linie_genau_mm'])} mm neben der Kontur")
    elif k.get("max_abw_linie_mm") is not None:
        teile.append(f"3D-Linie höchstens {_mm(k['max_abw_linie_mm'])} mm neben der Kontur "
                     f"({k.get('max_abw_linie_kurve')})")
    out.append(", ".join(teile))
    return out
