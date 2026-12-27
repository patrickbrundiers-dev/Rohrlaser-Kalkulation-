"""Erzeugt IT-Handbuch_Server.pdf: Voraussetzungen, Einrichtung und Betrieb des zentralen Servers (Serverversion)
für die IT im Unternehmen (Patrick 27.11.2026: „ausführlich und detailliert, ab jetzt bei jeder Änderung mit
aktualisieren“).

Alle technischen Werte (Ports, Verbindungen, Speicher, Zeiten, Befehle, Zertifikat, Sicherung) liest das Skript
direkt aus dem Programm (server_betrieb, server_sicherung, server_auftraege, server_mehrplatz, pg_lokal). Ändert sich
dort etwas, steht es beim nächsten Erzeugen automatisch im Handbuch. Neue Funktionen oder geänderte Abläufe am
Server trägt man unten in den Kapiteln ein; tests/pruefe_anleitung_geaendert.py verlangt das bei jeder Änderung an
den Server-Dateien (oder eine Zeile „IT-Handbuch: unverändert, weil …“ in einer Commit-Nachricht).

    python anleitung/erzeuge_it_handbuch.py [--ziel IT-Handbuch_Server.pdf]
    python anleitung/erzeuge_it_handbuch.py --alle ORDNER     (dazu Handbücher A–E: Server-Installation,
                                                               Arbeitsplatz, Administration, Fehlersuche, Notfall)

Braucht nur reportlab (keine Qt, keine Datenbank). DejaVu Sans wird genutzt, wenn vorhanden (Pfeile, Sonderzeichen).
"""
import argparse
import datetime
import os
import re
import sys
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Preformatted, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
sys.path.insert(0, str(WURZEL / "programm"))
from rohrlaser import NAME, VERSION  # noqa: E402
from rohrlaser import server_betrieb as sb  # noqa: E402
from rohrlaser import zertifikate as Z  # noqa: E402
from rohrlaser import server_mehrplatz as sm  # noqa: E402
from rohrlaser import server_auftraege as sr  # noqa: E402
from rohrlaser import server_ampel as samp  # noqa: E402
from rohrlaser import ablage_pruefung as AP  # noqa: E402
from rohrlaser import notbetrieb as nb  # noqa: E402
from rohrlaser import server_pg_version as spv  # noqa: E402
from rohrlaser import server_leistung as slg  # noqa: E402
from rohrlaser import server_rechte as srt  # noqa: E402
from rohrlaser import zugang_server as zs  # noqa: E402
from rohrlaser import server_sicherung as ss  # noqa: E402
from rohrlaser import server_assistent as sa  # noqa: E402
from rohrlaser import server_dienst as sd  # noqa: E402
from rohrlaser import server_wal as sw  # noqa: E402
from rohrlaser import server_entfernen as se  # noqa: E402
from rohrlaser import server_update as su  # noqa: E402
from rohrlaser import server_finden as sf  # noqa: E402

SEITE = A4
RAND = 18 * mm
BREITE = SEITE[0] - 2 * RAND
BLAU = colors.HexColor("#1F4E78")
HELLBLAU = colors.HexColor("#EAF1F8")
MITTELBLAU = colors.HexColor("#8EA9C1")
GRAU = colors.HexColor("#595959")
LINIE = colors.HexColor("#D9D9D9")
ORANGE = colors.HexColor("#C55A11")
HELLORANGE = colors.HexColor("#FBE5D6")

# Beispielwerte, die im Handbuch durchgehend verwendet werden (die IT ersetzt sie durch ihre eigenen)
SERVERNAME = "ROHRLASER-SRV"
SERVER_IP = "192.168.1.10"
SUBNETZ = "192.168.1.0/24"
SERVER_ORDNER = r"D:\RohrlaserServer"
PROGRAMM_ORDNER = r"C:\Rohrlaser"
EXE = "Rohrlaser-Angebotskalkulation.exe"
FREIGABE = r"\\ROHRLASER-SRV\Rohrlaser-Ablage"
DIENSTKONTO = r"FIRMA\svc-rohrlaser"
GRUPPE = "GG-Rohrlaser-Benutzer"
NAS = r"\\NAS\Backup\Rohrlaser"
SETUP_ORDNER = r"C:\Program Files\NexTube Server"

# Größen der VM nach Platzzahl: Schätzwerte (Datenbank klein, der Server rechnet nicht), bestätigt
# durch den eingebauten Lasttest auf der echten Hardware.
GROESSEN = [
    ("bis 5", "4", "8 GB", "250 GB", "500 GB"),
    ("bis 10 (Empfehlung)", "8", "16 GB", "500 GB", "1 TB"),
    ("bis 25", "12–16", "32 GB", "1 TB", "2 TB"),
]


def _zeiten():
    """Sicherungszeiten der Aufgabenplanung als Text: „12:30 und 22:30“."""
    z = ss._uhrzeiten(ss.UHRZEITEN)
    return " und ".join([", ".join(z[:-1]), z[-1]]) if len(z) > 1 else z[0]


def pg_version():
    """PostgreSQL-Version des Programmpakets, aus dem Bau-Workflow (Kommentar „Windows-Programme von PostgreSQL X“)."""
    paket = WURZEL / ".github" / "workflows" / "paket.yml"
    try:
        text = paket.read_text(encoding="utf-8")
        m = (re.search(r'foreach \(\$v in @\("(\d+\.\d+)-\d+"', text)      # EnterpriseDB-Programme (seit 0.9.568)
             or re.search(r"Windows-Programme von PostgreSQL (\d+\.\d+)", text))
        return m.group(1) if m else "16"
    except OSError:
        return "16"


def pg_einstellungen():
    """Die Einstellungen, die der Server in postgresql.conf schreibt (dieselbe Funktion wie beim Einrichten)."""
    server = object.__new__(sb.ZentralerServer)
    server.port = sb.PORT
    server.daten = Path(SERVER_ORDNER)
    werte = {}
    for zeile in server._konfiguration().splitlines():
        m = re.match(r"\s*([a-z_]+)\s*=\s*(.+?)\s*$", zeile)
        if m:
            werte[m.group(1)] = m.group(2).strip("'")
    from rohrlaser import server_wal
    werte["archive_command"] = server_wal.archive_command(server, posix=False)     # Windows-Form fürs Handbuch
    return werte


def befehle():
    """Befehle des Servers aus der Hilfe von server_betrieb: Liste (Befehl mit Optionen, Beschreibung)."""
    ergebnis, aktuell = [], None
    for zeile in sb.HILFE.splitlines()[1:]:
        if not zeile.strip():
            continue
        if zeile.startswith("  ") and not zeile.startswith("      "):
            teile = re.split(r"\s{2,}", zeile.strip(), maxsplit=1)
            aktuell = [teile[0], teile[1] if len(teile) > 1 else ""]
            ergebnis.append(aktuell)
        elif aktuell is not None:
            aktuell[1] = (aktuell[1] + " " + zeile.strip()).strip()
    return [(b, t) for b, t in ergebnis]


# --------------------------------------------------------------------------------------------- Schrift und Stile
def schrift():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for ordner in (Path("/usr/share/fonts/truetype/dejavu"), Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"):
        normal, fett = ordner / "DejaVuSans.ttf", ordner / "DejaVuSans-Bold.ttf"
        mono = ordner / "DejaVuSansMono.ttf"
        if normal.is_file():
            pdfmetrics.registerFont(TTFont("IT", str(normal)))
            pdfmetrics.registerFont(TTFont("IT-Fett", str(fett if fett.is_file() else normal)))
            pdfmetrics.registerFontFamily("IT", normal="IT", bold="IT-Fett", italic="IT", boldItalic="IT-Fett")
            if mono.is_file():
                pdfmetrics.registerFont(TTFont("IT-Mono", str(mono)))
                return "IT", "IT-Fett", "IT-Mono"
            return "IT", "IT-Fett", "Courier"
    return "Helvetica", "Helvetica-Bold", "Courier"


NORMAL, FETT, MONO = schrift()
PFEIL = "→" if NORMAL == "IT" else "->"


def _stil(name, **kw):
    basis = dict(fontName=NORMAL, fontSize=9.5, leading=13.5, textColor=colors.black, spaceAfter=4)
    basis.update(kw)
    return ParagraphStyle(name, **basis)


TEXT = _stil("text")
KLEIN = _stil("klein", fontSize=8.5, leading=11.5, textColor=GRAU)
ZELLE = _stil("zelle", fontSize=8.5, leading=11.5, spaceAfter=0)
ZELLE_KOPF = _stil("zellekopf", fontName=FETT, fontSize=8.5, leading=11.5, spaceAfter=0, textColor=colors.white)
H1 = _stil("h1", fontName=FETT, fontSize=17, leading=22, textColor=BLAU, spaceBefore=4, spaceAfter=8)
H2 = _stil("h2", fontName=FETT, fontSize=12, leading=16, textColor=BLAU, spaceBefore=10, spaceAfter=5)
LISTE = _stil("liste", leftIndent=12, bulletIndent=2, spaceAfter=2.5)
CODE = _stil("code", fontName=MONO, fontSize=8, leading=10.5, textColor=colors.black, spaceAfter=0)
HINWEIS = _stil("hinweis", fontSize=9, leading=12.5, spaceAfter=0)
INHALT1 = _stil("inhalt1", fontName=FETT, fontSize=10.5, leading=16, leftIndent=0)
INHALT2 = _stil("inhalt2", fontSize=9, leading=13, leftIndent=14)


def _t(text):
    """Pfeile für Menüwege; ohne DejaVu ASCII."""
    return text.replace("→", PFEIL)


# --------------------------------------------------------------------------------------------- Dokument
TITEL = "IT-Handbuch Rohrlaser-Server"
UNTERTITEL = "Voraussetzungen, Einrichtung und Betrieb der Serverversion"


class Handbuch(BaseDocTemplate):
    def __init__(self, ziel, titel=TITEL, untertitel=UNTERTITEL):
        self.titel, self.untertitel = titel, untertitel
        super().__init__(str(ziel), pagesize=SEITE, leftMargin=RAND, rightMargin=RAND, topMargin=22 * mm,
                         bottomMargin=18 * mm, title=titel, author=NAME, subject=untertitel)
        rahmen = Frame(RAND, 18 * mm, BREITE, SEITE[1] - 40 * mm, id="text")
        self.addPageTemplates([PageTemplate("titel", [rahmen], onPage=self._titelseite),
                               PageTemplate("normal", [rahmen], onPageEnd=self._seite)])
        self.kapitel_name = ""

    def afterFlowable(self, f):
        if isinstance(f, Paragraph) and f.style.name in ("h1", "h2"):
            ebene = 0 if f.style.name == "h1" else 1
            text = f.getPlainText()
            if ebene == 0:
                self.kapitel_name = text
            if text == "Inhalt":
                return
            schluessel = f"k{id(f)}"
            self.canv.bookmarkPage(schluessel)
            self.canv.addOutlineEntry(text, schluessel, level=ebene, closed=ebene > 0)
            self.notify("TOCEntry", (ebene, text, self.page, schluessel))

    def beforeDocument(self):
        self.kapitel_name = ""

    def _titelseite(self, c, doc):
        c.saveState()
        c.setFillColor(BLAU)
        c.rect(0, SEITE[1] - 95 * mm, SEITE[0], 95 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont(FETT, 26)
        c.drawString(RAND, SEITE[1] - 45 * mm, self.titel)
        c.setFont(NORMAL, 13)
        c.drawString(RAND, SEITE[1] - 56 * mm, self.untertitel)
        c.setFont(NORMAL, 10.5)
        c.drawString(RAND, SEITE[1] - 70 * mm, f"{NAME} · Programmversion {VERSION} · "
                                                f"Stand {datetime.date.today():%d.%m.%Y}")
        c.restoreState()

    def _seite(self, c, doc):
        c.saveState()
        c.setFont(NORMAL, 8)
        c.setFillColor(GRAU)
        c.drawString(RAND, SEITE[1] - 13 * mm, self.titel)
        c.drawRightString(SEITE[0] - RAND, SEITE[1] - 13 * mm, self.kapitel_name)
        c.setStrokeColor(LINIE)
        c.line(RAND, SEITE[1] - 15 * mm, SEITE[0] - RAND, SEITE[1] - 15 * mm)
        c.drawString(RAND, 10 * mm, f"Programmversion {VERSION}")
        c.drawRightString(SEITE[0] - RAND, 10 * mm, f"Seite {doc.page}")
        c.restoreState()


class Inhalt:
    """Sammelt die Bausteine (Flowables) des Handbuchs."""

    def __init__(self):
        self.teile = []
        self.nummer = 0
        self.unter = 0

    def kapitel(self, titel):
        self.nummer += 1
        self.unter = 0
        if self.nummer > 1:
            self.teile.append(PageBreak())
        self.teile.append(Paragraph(f"{self.nummer}. {titel}", H1))

    def abschnitt(self, titel):
        self.unter += 1
        self.teile.append(CondPageBreak(30 * mm))
        self.teile.append(Paragraph(f"{self.nummer}.{self.unter} {titel}", H2))

    def text(self, *absaetze):
        for a in absaetze:
            self.teile.append(Paragraph(_t(a), TEXT))

    def klein(self, text):
        self.teile.append(Paragraph(_t(text), KLEIN))

    def liste(self, *punkte, nummeriert=False):
        for i, p in enumerate(punkte, 1):
            zeichen = f"{i}." if nummeriert else "•"
            self.teile.append(Paragraph(_t(p), LISTE, bulletText=zeichen))
        self.teile.append(Spacer(1, 3))

    def haken(self, *punkte):
        for p in punkte:
            self.teile.append(Paragraph(_t(p), LISTE, bulletText="□" if NORMAL == "IT" else "[ ]"))
        self.teile.append(Spacer(1, 3))

    def code(self, text):
        block = Preformatted(text.strip("\n"), CODE)
        t = Table([[block]], colWidths=[BREITE])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F3F3F3")),
                               ("BOX", (0, 0), (-1, -1), 0.5, LINIE),
                               ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        self.teile.append(t)
        self.teile.append(Spacer(1, 6))

    def hinweis(self, text, warnung=False):
        t = Table([[Paragraph(_t(text), HINWEIS)]], colWidths=[BREITE])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), HELLORANGE if warnung else HELLBLAU),
                               ("LINEBEFORE", (0, 0), (0, -1), 3, ORANGE if warnung else BLAU),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        self.teile.append(t)
        self.teile.append(Spacer(1, 8))

    def tabelle(self, kopf, zeilen, breiten):
        daten = [[Paragraph(_t(k), ZELLE_KOPF) for k in kopf]]
        daten += [[Paragraph(_t(str(z)), ZELLE) for z in zeile] for zeile in zeilen]
        gesamt = sum(breiten)
        t = Table(daten, colWidths=[b * BREITE / gesamt for b in breiten], repeatRows=1)
        stil = [("BACKGROUND", (0, 0), (-1, 0), BLAU), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINIE),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        stil += [("BACKGROUND", (0, r), (-1, r), HELLBLAU) for r in range(2, len(daten), 2)]
        t.setStyle(TableStyle(stil))
        self.teile.append(t)
        self.teile.append(Spacer(1, 8))

    def bild(self, zeichnung):
        self.teile.append(KeepTogether([zeichnung, Spacer(1, 8)]))


def aufbau_bild():
    """Aufbau: Arbeitsplätze -> Server-VM (Datenbank, Ablage, Server-Dienst, Sicherung) -> zweites Ziel."""
    b, h = BREITE, 92 * mm
    d = Drawing(b, h)
    s = b / 760.0

    def y(v):
        return h - v * s

    def kasten(x, yo, w, hh, titel, zeilen, akzent=False, gestrichelt=False, fuellung=None):
        r = Rect(x * s, y(yo + hh), w * s, hh * s, rx=6, ry=6,
                 fillColor=fuellung or (HELLBLAU if akzent else colors.white),
                 strokeColor=BLAU if akzent else MITTELBLAU, strokeWidth=1.6 if akzent else 0.9)
        if gestrichelt:
            r.strokeDashArray = [3, 3]
        d.add(r)
        d.add(String((x + 10) * s, y(yo + 22), titel, fontName=FETT, fontSize=9.5, fillColor=colors.black))
        for i, z in enumerate(zeilen):
            d.add(String((x + 10) * s, y(yo + 40 + 15 * i), z, fontName=NORMAL, fontSize=8, fillColor=GRAU))

    def pfeil(x1, y1, x2, y2, text=None, tx=None, ty=None):
        d.add(Line(x1 * s, y(y1), x2 * s, y(y2), strokeColor=GRAU, strokeWidth=1))
        if y1 == y2:
            d.add(Polygon([x2 * s, y(y2), (x2 - 8) * s, y(y2) + 3.5, (x2 - 8) * s, y(y2) - 3.5],
                          fillColor=GRAU, strokeColor=None))
        else:
            d.add(Polygon([x2 * s, y(y2), x2 * s - 3.5, y(y2 - 8), x2 * s + 3.5, y(y2 - 8)],
                          fillColor=GRAU, strokeColor=None))
        if text:
            d.add(String(tx * s, y(ty), text, fontName=NORMAL, fontSize=7, fillColor=GRAU))

    kasten(10, 60, 210, 170, "Arbeitsplätze", ["Programm in der Serverversion", "Anmeldung je Mitarbeiter",
                                                 "Büro, Werkstatt, Laptop"])
    d.add(Rect(300 * s, y(290), 450 * s, 270 * s, rx=6, ry=6, fillColor=colors.HexColor("#F4F6F8"),
               strokeColor=MITTELBLAU, strokeWidth=0.9))
    d.add(String(312 * s, y(44), f"Server-VM {SERVERNAME} · Windows Server", fontName=FETT, fontSize=10,
                 fillColor=BLAU))
    kasten(312, 60, 205, 95, f"PostgreSQL {pg_version()}", ["Zentrale Datenbank", f"Port {sb.PORT}, nur TLS"],
           akzent=True)
    kasten(533, 60, 205, 95, "Server-Dienst", ["Lebenszeichen, Anmeldeschutz", "Update, Übernahme (kein Rechnen)"])
    kasten(312, 175, 205, 95, "Ablage", ["Gemeinsame Dateien", "Windows-Freigabe, Port 445"])
    kasten(533, 175, 205, 95, "Sicherung", [f"täglich {_zeiten()} Uhr", "Datenbank + Ablage, mit Probe"])
    kasten(533, 320, 205, 70, "NAS / zweites Ziel", ["Kopie Sicherung + Ablage"], gestrichelt=True)
    pfeil(220, 100, 312, 100, f"TCP {sb.PORT}, TLS", 226, 92)
    pfeil(220, 205, 312, 205, "SMB, TCP 445", 226, 197)
    pfeil(635, 270, 635, 320, "SHA-256-geprüft", 642, 300)
    return d


# --------------------------------------------------------------------------------------------- Kapitel
def kapitel_ueberblick(i):
    i.kapitel("Zweck und Aufbau")
    i.text(f"Die Serverversion von {NAME} ersetzt die bisherige Datenbank je PC (mit Abgleich über den gemeinsamen "
           "Ordner) durch <b>eine zentrale Datenbank auf einem Server-Rechner im Firmennetz</b>. Ausgelegt ist sie "
           "für 10 bis 25 gleichzeitig arbeitende Mitarbeiter. Das Programm bleibt an jedem Arbeitsplatz installiert "
           "und verbindet sich nur mit dem Server; Oberfläche, Kalkulation und Ergebnisse sind dieselben.",
           "Auf dem Server laufen vier Bausteine: die PostgreSQL-Datenbank, die Dateiablage als Windows-Freigabe, "
           "der Server-Dienst (Lebenszeichen, Anmeldeschutz, Updates) und die tägliche Sicherung. Alle vier sind Teil "
           "des Programmpakets; die IT installiert keine zusätzliche Software.")
    i.hinweis("<b>Der Server rechnet nie</b> (Patrick 02.12.2026). STEP-/IGES-Messung, Geometrie, Abwicklung, "
              "3D-Vorschau, Schneidfolge, Zeiten, Preise und Angebote rechnet ausschließlich der Arbeitsplatz mit "
              "seiner eigenen CPU und seinem eigenen Zwischenspeicher. Der Server speichert und verteilt nur die "
              "Ergebnisse. Das Server-Setup enthält deshalb kein Messprogramm (STEP-Import) und keinen CAD-Kern, ein "
              "Server-Update installiert es nicht nach.")
    i.bild(aufbau_bild())
    i.hinweis("<b>Grundregel: alles lokal im Firmennetz.</b> Der Server braucht keinen Internetzugang, keine Cloud, "
              "keine Portfreigabe nach außen und keine Fernwartung. Auch die eingebaute KI arbeitet nur lokal.")
    i.abschnitt("Wer macht was")
    i.tabelle(["Aufgabe", "Wer", "Abschnitt"], [
        ["VM bereitstellen, Windows, Laufwerke, Netzwerk, Firewall, Virenscanner", "IT", "2–4"],
        ["Dienstkonto, Freigabe der Ablage, Sicherungsziel außerhalb der VM", "IT", "3, 7"],
        ["Server einrichten, Aufgabenplanung, Lasttest, erste Sicherung", "IT mit Verwalter der Kalkulation", "5"],
        ["Mitarbeiter anlegen, Rechte vergeben, Daten übernehmen", "Verwalter der Kalkulation", "5, 6"],
        ["Arbeitsplätze verbinden", "IT oder Mitarbeiter", "6"],
        ["Programm-Updates", "Verwalter + IT", "8"],
        ["Überwachung, Windows-Updates, Wiederherstellungstest", "IT", "7, 8"],
    ], [60, 25, 15])
    i.abschnitt("Begriffe")
    i.tabelle(["Begriff", "Bedeutung"], [
        ["Server-Ordner", f"Ordner auf dem Server, z. B. <i>{SERVER_ORDNER}</i>: Datenbank (pg), Ablage, Sicherung, "
                          "Zertifikate, Zugangsdatei."],
        ["Zugangsdatei", f"<i>{sb.ZUGANG_DATEI}</i>: Adresse, Port und Zertifikat der Zertifizierungsstelle für die "
                         "Arbeitsplätze. Enthält kein Passwort."],
        ["Ablage", "Gemeinsame Dateien (Angebotsordner, PDF, STEP, Anfragen, Austausch, Updates) "
                   "als Windows-Freigabe."],
        ["Server-Dienst", "Aufgabe <i>Rohrlaser-Server Dienst</i>: Lebenszeichen, Anmeldeschutz, Netzfreigabe, "
                           "Server-Update und Datenübernahme. Rechnet nie."],
        ["Verwalter", "Mitarbeiter mit Recht <i>verwalter</i>: legt Zugänge an, hebt die Programmversion des "
                      "Servers."],
        ["Pflichtversion", "Programmversion des Servers. Nur Arbeitsplätze mit genau dieser Version dürfen "
                           "schreiben."],
    ], [22, 78])


def kapitel_voraussetzungen(i):
    pg = pg_einstellungen()
    i.kapitel("Voraussetzungen")
    i.text("Benötigt wird <b>ein Windows-Server oder eine virtuelle Maschine im Firmennetz</b>. Für 10 gleichzeitige "
           "Arbeitsplätze empfehlen wir 8 vCPU, 16 GB RAM und 500 GB SSD.")
    i.abschnitt("Hardware bzw. virtuelle Maschine")
    i.tabelle(["Gleichzeitige Plätze", "vCPU", "RAM", "SSD am Server (System + Daten + Ablage)",
               "Sicherungsziel außerhalb der VM"], GROESSEN, [20, 10, 12, 30, 28])
    i.klein("Die Größen sind Schätzwerte. Die Datenbank selbst bleibt klein (wenige GB); den Platz füllen vor allem "
            "STEP-, PDF- und Mail-Dateien in der Ablage und die täglichen Sicherungen. Der eingebaute Lasttest "
            "(Abschnitt 5) bestätigt die Größe auf der echten Hardware.")
    i.liste("<b>Nur SSD oder NVMe</b>, keine drehenden Platten: die Datenbank schreibt jede Speicherung sofort "
            f"sicher auf die Platte (fsync = {pg.get('fsync', 'on')}, synchronous_commit = "
            f"{pg.get('synchronous_commit', 'on')}).",
            "<b>Zwei Laufwerke</b>: C: für Windows und Programm (mindestens 80 GB), D: für Datenbank, Ablage und "
            "Sicherung. So hält ein volles Systemlaufwerk die Datenbank nicht an.",
            "<b>Rechenleistung</b> braucht der Server kaum: er rechnet keine STEP-Importe und keine Kalkulation. "
            "Die Kerne dienen der Datenbank und der Sicherung; Rechenleistung gehört an die Arbeitsplätze.")
    i.abschnitt("Datenbank-Einstellungen (fest, keine Anpassung nötig)")
    i.tabelle(["Einstellung", "Wert", "Bedeutung"], [
        ["port", pg.get("port", sb.PORT), "Netzwerkport der Datenbank (beim Einrichten mit --port änderbar)"],
        ["listen_addresses", pg.get("listen_addresses", "*"), "hört auf alle Netzwerkkarten; Einschränkung über die "
                                                               "Firewall (Abschnitt 4)"],
        ["max_connections", pg.get("max_connections", sb.MAX_VERBINDUNGEN),
         "25 Plätze × (Programm, Hintergrund, Sicherung) mit Reserve"],
        ["shared_buffers", pg.get("shared_buffers", ""), "Puffer der Datenbank im Arbeitsspeicher"],
        ["work_mem", pg.get("work_mem", ""), "Arbeitsspeicher je Sortier-/Rechenschritt"],
        ["maintenance_work_mem", pg.get("maintenance_work_mem", ""), "für Wartung und Sicherung"],
        ["ssl", pg.get("ssl", "on"), "nur verschlüsselte Verbindungen"],
        ["ssl_min_protocol_version", pg.get("ssl_min_protocol_version", ""), "ältere TLS-Versionen abgelehnt"],
        ["password_encryption", pg.get("password_encryption", ""), "Passwörter nur als Prüfwert"],
        ["idle_in_transaction_session_timeout", pg.get("idle_in_transaction_session_timeout", ""),
         "hängende Transaktionen werden beendet"],
        ["log_connections / log_disconnections", f"{pg.get('log_connections', 'on')} / "
                                                 f"{pg.get('log_disconnections', 'on')}",
         "An- und Abmeldungen im Protokoll der Datenbank"],
    ], [34, 18, 48])
    i.abschnitt("Betriebssystem")
    i.liste("<b>Windows Server 2019, 2022 oder 2025, 64 Bit</b> (Standard-Edition genügt). Windows 10/11 Pro ist "
            "für kleine Installationen möglich.",
            "Deutsche oder englische Oberfläche, aktuelle Windows-Updates.",
            "Kein Linux: Server, Server-Dienst und Sicherung sind das Windows-Programm selbst und laufen über die "
            "Windows-Aufgabenplanung.",
            "Kein .NET, keine Treiber, keine Windows-Dienste und keine Schreibzugriffe auf die Registry durch das "
            "Programm.")
    i.abschnitt("Hypervisor")
    i.liste("Geeignet: <b>Hyper-V, VMware ESXi/vSphere, Proxmox VE</b>.",
            "Arbeitsspeicher <b>fest zuteilen</b> (kein dynamischer Arbeitsspeicher, kein Ballooning).",
            "Virtuelle Platten auf SSD-Storage; Thin Provisioning nur mit ausreichend Reserve.",
            "vCPUs nicht überbuchen, wenn andere rechenintensive VMs auf demselben Host laufen.",
            "VM-Snapshots ersetzen <b>nicht</b> die Programmsicherung (Abschnitt 7). Wenn die VM gesichert wird, dann "
            "anwendungskonsistent (VSS) und nicht während der Programmsicherung.")
    i.abschnitt("Software und Lizenz")
    i.liste(f"<b>PostgreSQL {pg_version()} ist im Programmpaket enthalten</b> (Ordner <i>pgsql</i> neben der .exe). "
            "Keine separate Installation, kein eigener PostgreSQL-Dienst, keine Installation mit Adminrechten. "
            "Seit 0.9.568 sind es die Windows-Programme von EnterpriseDB mit OpenSSL (TLS für den zentralen "
            "Server); jeder Bau prüft einen Serverstart mit Verschlüsselung. Ein PostgreSQL ohne OpenSSL meldet "
            "das Programm vor dem Anlegen des Servers.",
            "Die Visual-C++-Laufzeitdateien für PostgreSQL liegen ebenfalls im Paket.",
            f"<b>Programm</b>: portable {NAME} in genau der Version der Arbeitsplätze (Stand dieses Handbuchs: "
            f"{VERSION}).",
            "<b>Lizenz</b>: eine Lizenz der Art <i>Server</i> für diesen Rechner. Aktivierung per Lizenzschlüssel ohne "
            "Internet (Aktivierungsanfrage als Datei an Patrick, Aktivierung zurück einspielen). Neue Hardware oder "
            "Windows-Neuinstallation braucht eine neue Aktivierung.")


def kapitel_vorbereitung(i):
    i.kapitel("Vorbereitung durch die IT")
    i.text("Vor der Einrichtung bereitet die IT sechs Dinge vor: Dienstkonto, Laufwerke und Ordner, Netzwerkfreigabe, "
           "Virenscanner-Ausnahmen, Energie- und Update-Verhalten sowie das Sicherungsziel.")
    i.abschnitt("Dienstkonto")
    i.liste(f"Eigenes Konto anlegen, z. B. <i>{DIENSTKONTO}</i> (Domäne) oder ein lokales Konto auf dem Server.",
            "<b>Passwort läuft nicht ab</b>, sonst starten die geplanten Aufgaben danach nicht mehr. Wird es doch "
            "geändert, die Aufgaben neu eintragen (Befehl <i>aufgaben</i>).",
            "Lokale Administratorrechte auf dem Server für die Einrichtung (Aufgabenplanung). Keine "
            "Domain-Admin-Rechte nötig.",
            "Mit diesem Konto wird der Server eingerichtet: ihm gehört danach der Server-Ordner, unter ihm laufen "
            "Server, Server-Dienst und Sicherung, auch ohne Anmeldung am Server.")
    i.abschnitt("Laufwerke und Ordner")
    i.tabelle(["Pfad (Beispiel)", "Zweck", "Zugriff"], [
        [PROGRAMM_ORDNER, "Programm (portable ZIP entpackt), darin pgsql", "Dienstkonto lesen, IT ändern"],
        [SERVER_ORDNER, "Server-Ordner (entsteht beim Einrichten)", "nur Dienstkonto und IT-Admins"],
        [SERVER_ORDNER + r"\pg", "PostgreSQL-Daten", "nur Dienstkonto"],
        [SERVER_ORDNER + r"\Ablage", "gemeinsame Dateien (Freigabe, siehe 3.3)", "alle Mitarbeiter lesen/schreiben"],
        [SERVER_ORDNER + "\\" + ss.ORDNER, "tägliche Sicherungen", "nur Dienstkonto und IT-Admins"],
        [SERVER_ORDNER + r"\ca.key", "Schlüssel der eigenen Zertifizierungsstelle", "nur Dienstkonto; verlässt den "
                                                                                     "Server nie"],
    ], [32, 40, 28])
    i.text("Den Server-Ordner und seine Unterordner legt das Programm beim Einrichten selbst an und setzt die Rechte. "
           "Die IT legt nur das Laufwerk an und gibt dem Dienstkonto dort Vollzugriff.")
    i.text("Ab 0.9.578 setzt der Assistent (auch Variante <i>Update</i>) im Schritt <i>Server-Ordner absichern</i> "
           "die Rechte des Server-Ordners ohne Vererbung: nur SYSTEM, Administratoren, der Datenbank-Dienst "
           "(NetworkService, Ändern) und das Konto der Aufgaben. <i>ca.key</i>, <i>server.key</i> (auch in "
           "<i>pg</i>), <i>pg_zugang.json</i> und die Zugangsdatei bekommen eigene Rechte (Dienst nur lesen). Der "
           "Funktionstest prüft danach, dass weder <i>Jeder</i> noch <i>Benutzer</i>, <i>Authentifizierte "
           "Benutzer</i> oder <i>Gäste</i> dort lesen dürfen, und meldet sonst eine Warnung. Die Ablage behält ihr "
           "eigenes Recht für die Mitarbeiter-Gruppe.")
    i.abschnitt("Netzwerkfreigabe für die Ablage")
    i.liste(f"Nach der Einrichtung (Schritt 5.4; der Assistent aus 5.1 macht das selbst) den Ordner <i>{SERVER_ORDNER}\\Ablage</i> freigeben, z. B. als "
            f"<i>{FREIGABE}</i>.",
            f"Freigabe- und NTFS-Rechte: eine Gruppe, z. B. <i>{GRUPPE}</i>, mit Ändern; Dienstkonto Vollzugriff. "
            "Gibt es die Gruppe nicht (Rechner ohne Domäne, Test auf einem Laptop), gibt der Assistent die Ablage für "
            "<i>Authentifizierte Benutzer</i> frei und sagt es im Protokoll; später auf die eigene Gruppe umstellen.",
            "Die Firewall-Regeln gelten für die Netzprofile Domäne und Privat. Ist das Netz als <i>Öffentlich</i> "
            "eingestuft (typisch für Laptops), warnt der Assistent: Netz auf <i>Privat</i> stellen.",
            "SMB 3 verwenden, SMB 1 deaktiviert lassen. Keine Offline-Dateien für diese Freigabe.",
            "Lange Pfade (über 260 Zeichen) kommen vor, z. B. Mails mit langem Betreff. <i>LongPathsEnabled</i> per "
            "Gruppenrichtlinie aktivieren wird empfohlen.")
    i.code(f"""New-SmbShare -Name "Rohrlaser-Ablage" -Path "{SERVER_ORDNER}\\Ablage" `
  -ChangeAccess "FIRMA\\{GRUPPE}" -FullAccess "{DIENSTKONTO}" """)
    i.abschnitt("Virenscanner")
    i.text("Ausnahmen für die Echtzeitprüfung eintragen, sonst bremst oder blockiert der Scanner die Datenbankdateien:")
    i.liste(f"Ordner <i>{PROGRAMM_ORDNER}\\pgsql</i> und <i>{SERVER_ORDNER}\\pg</i>",
            f"Prozesse <i>postgres.exe, pg_ctl.exe, pg_dump.exe, pg_restore.exe</i> aus <i>{PROGRAMM_ORDNER}\\pgsql\\"
            "bin</i>",
            f"Optional <i>{SERVER_ORDNER}\\{ss.ORDNER}</i> (große Dateien, die nach dem Schreiben geprüft werden)")
    i.hinweis("Die Ablage selbst weiter scannen lassen: Dort liegen Mail-Anhänge von Kunden.", warnung=True)
    i.abschnitt("Energie und Windows-Updates")
    i.liste("Energieprofil „Höchstleistung“, Ruhezustand und Standby aus.",
            f"Windows-Updates mit Neustart nur im Wartungsfenster, z. B. Sonntag nachts, nicht während der "
            f"Sicherungen ({_zeiten()} Uhr, jeweils rund eine Stunde).",
            "Nach jedem Neustart starten Server und Server-Dienst automatisch über die Aufgabenplanung.")
    i.abschnitt("Zweites Sicherungsziel")
    i.text(f"Ein Ziel außerhalb der VM bereitstellen, z. B. eine Freigabe <i>{NAS}</i> auf einem NAS oder einem "
           "anderen Host. Der Server kopiert jede gute Sicherung samt Ablage selbst dorthin und prüft jede Datei per "
           "SHA-256. Das Dienstkonto braucht dort Ändern-Rechte, normale Mitarbeiter keine. Empfohlen: auf dem NAS "
           "Snapshots oder eine schreibgeschützte Versionierung aktivieren (Schutz vor Verschlüsselungstrojanern). "
           "Einzelheiten in Abschnitt 7.")


def kapitel_netzwerk(i):
    i.kapitel("Netzwerk und Sicherheit")
    i.text(f"Der Server ist <b>nur im Firmennetz erreichbar</b>: Datenbank auf TCP {sb.PORT} und Ablage über SMB "
           "(TCP 445). Es gibt keine Portfreigabe ins Internet, keine Cloud und keine Fernwartung von außen.")
    i.abschnitt("Ports und Firewall")
    i.tabelle(["Dienst", "Port", "Richtung", "Erlaubte Quelle / Ziel"], [
        ["PostgreSQL (Datenbank)", f"TCP {sb.PORT} (beim Einrichten mit --port änderbar)", "eingehend",
         "nur Subnetz/VLAN der Arbeitsplätze"],
        ["Ablage (Windows-Freigabe)", "TCP 445", "eingehend", "nur Subnetz/VLAN der Arbeitsplätze"],
        ["Serversuche (optional)", f"UDP {sf.SUCH_PORT}", "eingehend", "nur Subnetz/VLAN der Arbeitsplätze; "
         "antwortet mit Name, Adressen, Port und öffentlichem CA-Zertifikat"],
        ["Internet (ausgehend)", "–", "ausgehend", "wird nicht gebraucht: Server, Arbeitsplätze und Updates kommen "
         "ohne Internet aus (Updates nur als .rlupdate-Datei)"],
        ["Alles andere", "–", "–", "gesperrt"],
    ], [26, 22, 14, 38])
    i.text("<b>Keine Verbindung nach außen</b> (ab 0.9.603): Jeder Programmprozess (Arbeitsplatz, Server-Befehle, "
           "Server-Dienst, Auslastung) setzt beim Start einen Netzschutz: Verbindungen sind nur zu diesem Rechner, "
           "zu privaten Netzen (10.x, 172.16–31.x, 192.168.x, fc00::/7), Link-Local, 100.64.0.0/10, Multicast und "
           "Broadcast erlaubt. Jeder andere Versuch wird abgewiesen und mit Ziel und Adresse protokolliert "
           "(<i>Verbindung nach außen abgewiesen</i>; Update-Center → Diagnose zeigt die Versuche). Nutzt das "
           "Firmennetz öffentliche Adressen, trägt die IT diese Netze in die Datei <i>Netz-intern.txt</i> im "
           "Programmordner ein (je Zeile ein Netz in CIDR-Schreibweise, # leitet einen Kommentar ein) oder in die "
           "Umgebungsvariable <i>RL_NETZ_INTERN</i>. Die Datei bleibt bei Setup und Update erhalten. Abgeschaltet "
           "sind Online-Update, Live-Frachttarife, OCI-/Shop-Abfragen und Links ins Internet. Outlook (über COM), "
           "PostgreSQL und Windows selbst sind eigene Programme und davon nicht betroffen. Eine Firewallregel für "
           "ausgehenden Verkehr ist deshalb nicht nötig; wer zusätzlich absichern will, sperrt für die Programmdateien "
           "ausgehend alles außer dem Firmennetz. Ab 0.9.612 prüft das Programm auch die Ziele, die nicht über "
           "seine eigenen Netzfunktionen laufen, vor dem Verbinden: Datenbank-Server (PostgreSQL) sowie Ablage und "
           "Sicherungsziel als UNC-Pfad müssen im Firmennetz liegen. Ab 0.9.641 (Systemaudit): die Verbindung "
           "geht an die geprüfte Adresse, der Name wird nicht ein zweites Mal aufgelöst (auch PostgreSQL bekommt "
           "die Adresse als <i>hostaddr</i>, der Name bleibt für die Zertifikatsprüfung); ein Datenbank-Server, "
           "dessen Name sich nicht auflösen lässt, wird nicht angesprochen; jede Ordner-Einstellung (gemeinsamer "
           "Ordner, Update-Ordner, Ablage, ERP-Ordner, KI-Modelle, Auslastung) nimmt nur UNC-Pfade im Firmennetz an, "
           "auch mit WebDAV-Zusatz (<i>\\\\server@SSL\\…</i>) wird der Rechner geprüft; ein älterer Eintrag nach "
           "außen wird nicht benutzt. Der STEP-Import-Prozess setzt den Netzschutz ebenfalls. 6to4-Adressen "
           "(2002::/16) zählen nach ihrer IPv4-Adresse, Teredo (2001::/32) gilt nie als intern.")
    i.text("<b>Was der Server von selbst tut</b> (ohne Bedienung, alles nur auf diesem Rechner bzw. im Firmennetz, "
           "nichts geht nach außen): Datenbank und Server-Dienst beim Hochfahren starten (Aufgabenplanung); "
           "Lebenszeichen mit Systemwerten in die eigene Datenbank schreiben; Anmeldeschutz (Sperre nach "
           "Fehlversuchen in pg_hba.conf); beim Start fehlende eigene Rechnernamen ins Serverzertifikat ergänzen "
           "(gleicher Schlüssel, gleiche CA); Sicherung zu den eingetragenen Uhrzeiten mit Aufräumen alter "
           "Sicherungen (Aufbewahrung siehe Sicherung). Es gibt keine automatischen Updates, keine Downloads und "
           "keine Meldungen an Dritte: Updates nur über eine .rlupdate-Datei, die ein Verwalter auswählt; Aufträge an "
           "den Server (Sicherung, Update, Übernahme, Rechnen) stößt immer ein angemeldeter Mitarbeiter an.")
    i.text("Beispiel für die Windows-Firewall (PowerShell als Administrator, Subnetz anpassen):")
    i.code(f"""New-NetFirewallRule -DisplayName "Rohrlaser PostgreSQL" -Direction Inbound -Protocol TCP `
  -LocalPort {sb.PORT} -RemoteAddress {SUBNETZ} -Action Allow -Profile Domain,Private""")
    i.text(f"Die <b>Serversuche</b> (UDP {sf.SUCH_PORT}, Regel „{sa.SUCHE_REGEL}“) beantwortet der Server-Dienst. "
           "Sie verrät nichts Geheimes: Name, Adressen, Port, Programmversion und das öffentliche Zertifikat der "
           "eigenen Zertifizierungsstelle. Vertraut wird erst nach dem Vergleich des Fingerabdrucks; verbunden wird "
           "immer mit TLS gegen genau dieses Zertifikat. Wer sie nicht will, lässt die Regel weg: dann geht es über "
           "Adresse oder Zugangsdatei.")
    i.text("Die Datenbank hört auf alle Netzwerkkarten (listen_addresses = *). Eingeschränkt wird doppelt: durch die "
           "Firewall-Regel und durch die Datenbank selbst (pg_hba.conf). Sie nimmt Anmeldungen nur aus den "
           f"<b>freigegebenen Netzen</b> an, Vorgabe <i>{', '.join(sd.NETZ_VORGABE)}</i> (die Netze der Netzwerkkarten "
           "des Server-Rechners, wie <i>LocalSubnet</i> der Firewall). Der Assistent übernimmt die Quelle der "
           "Firewall-Regel. Liegen Arbeitsplätze in einem anderen VLAN oder kommen sie über VPN, das Netz "
           "freigeben (wirkt sofort, ohne Neustart):")
    i.code(f"%RL% netz --ordner {SERVER_ORDNER} --netz samenet 10.8.0.0/24")
    i.text("<b>Nur Firmennetz</b> (ab 0.9.612): <i>alle</i>, 0.0.0.0/0 und öffentliche Netze nimmt der Befehl nicht "
           "an; stehen sie noch in einer alten Einstellung, gibt der Server-Dienst sie nicht frei. Dasselbe gilt für "
           "die Quelle der Firewall-Regel im Assistenten (<i>Any</i> wird abgewiesen). Netze mit öffentlichen "
           "Adressen, die zum Firmennetz gehören, trägt die IT in <i>Netz-intern.txt</i> ein. Hat der Server-Rechner "
           "selbst eine öffentliche Adresse, warnt die Serververwaltung, solange <i>samenet</i> freigegeben ist: dann "
           "das Firmennetz ausdrücklich eintragen. Die Serversuche (UDP) antwortet nur Absendern im Firmennetz; "
           "Datenbank-Verbindungen, die Ablage und das zweite Sicherungsziel werden vor dem Verbinden bzw. "
           "Eintragen geprüft und nur im Firmennetz zugelassen.")
    i.text("Der Verwalter-Login der Datenbank (Superuser) ist aus dem Netz immer gesperrt und nur am Server-Rechner "
           "selbst nutzbar. Prüfen vom Arbeitsplatz aus:")
    i.code(f"Test-NetConnection {SERVERNAME} -Port {sb.PORT}")
    i.abschnitt("Adresse und Namen")
    i.liste(f"<b>Feste IP-Adresse</b> (statisch oder DHCP-Reservierung) und ein <b>DNS-Eintrag</b>, z. B. "
            f"<i>{SERVERNAME}</i>.",
            "Beide werden beim Einrichten mit <i>--adresse</i> eingetragen und stehen im Zertifikat. Die Arbeitsplätze "
            "prüfen den Namen (verify-full): eine neue Adresse mit <i>%RL% zertifikate --ordner … --adresse NAME</i> "
            "ergänzen (gleicher Schlüssel, die Arbeitsplätze merken nichts). Rechnername und eigene IPv4-Adressen "
            "ergänzt der Server bei jedem Start selbst. Für eine neue Adresse in der Zugangsdatei den Befehl "
            "<i>zugang</i> ausführen und sie an den Arbeitsplätzen einlesen.",
            "Netzwerk zum Server: 1 Gbit/s kabelgebunden. WLAN geht; bricht die Verbindung ab, wird ein geöffnetes "
            f"Angebot nach {sm.FRISCH_S} Sekunden für Kollegen frei.")
    i.abschnitt("Zertifikat und Verschlüsselung")
    i.liste(f"Beim Einrichten erzeugt der Server <b>eine eigene Zertifizierungsstelle ({Z.CA_JAHRE} Jahre) und ein "
            f"Server-Zertifikat ({Z.SERVER_JAHRE} Jahre)</b>, ECDSA P-256, mit dem Zufall des Betriebssystems. Kein "
            "Kauf, keine Verteilung über den Windows-Zertifikatsspeicher nötig. Gibt es schon Zertifikate (Reparatur, "
            "Neuinstallation über einen bestehenden Server-Ordner), bleiben sie: Updates, Reparatur und Neustart "
            "ändern die Serveridentität nie.",
            "Das Zertifikat enthält die Namen und Adressen aus <i>--adresse</i>, dazu immer den eigenen Rechnernamen, "
            "localhost und 127.0.0.1; beim Start ergänzt der Server seinen Rechnernamen und seine IPv4-Adressen.",
            f"Die Arbeitsplätze bekommen nur das CA-Zertifikat, über die Zugangsdatei <i>{sb.ZUGANG_DATEI}</i> oder "
            "die Serversuche. Der Schlüssel der Zertifizierungsstelle verlässt den Server-Ordner nie.",
            "<b>Vertrauensaufbau</b>: Beim Verbinden gibt der Arbeitsplatz den <b>Server-Code</b> ein (die ersten 12 "
            "Zeichen des Fingerabdrucks, z. B. A1B-2C3-D4E-5F6; steht am Server, im Einrichtungsprotokoll und in der "
            "Serververwaltung). Ohne passenden Code wird nicht verbunden, auch nicht über die Serversuche.",
            "Geprüft wird die Kette <b>und</b> der Name bzw. die Adresse des Servers (sslmode verify-full). Es gibt "
            "keinen Rückfall auf unverschlüsselt oder ungeprüft.",
            "Kein mTLS: jeder Mitarbeiter meldet sich mit eigenem Kürzel und Passwort an, einzeln sperrbar.",
            f"Verbindungen nur mit <b>TLS {pg_einstellungen().get('ssl_min_protocol_version', 'TLSv1.2')[4:]} oder "
            "neuer</b>; unverschlüsselte Verbindungen lehnt der Server ab (pg_hba: hostssl, scram-sha-256).",
            "Passwörter liegen am Server nur als Prüfwert (scram-sha-256). Das Passwort des Verwalter-Logins "
            "steht verschlüsselt (Windows-DPAPI) in pg_zugang.json im Server-Ordner.")
    i.abschnitt("Anmeldeschutz und Sitzungen")
    i.liste(f"Nach <b>{sd.FEHL_GRENZE} falschen Passwörtern</b> in {sd.FENSTER_S // 60} Minuten sperrt der "
            f"Server-Dienst das Kürzel, nach {sd.ADRESSE_GRENZE} Fehlversuchen die Absenderadresse: zuerst "
            f"{sd.SPERRE_S} Sekunden, bei Wiederholung doppelt so lange, höchstens {sd.SPERRE_MAX_S // 60} Minuten. "
            "Die Sperre steht vor der Passwortprüfung in pg_hba.conf; auch ein richtiges Passwort wird dann ohne "
            "Hinweis abgewiesen. Die Anmeldung am Server-Rechner selbst wird nie gesperrt.",
            "Grundlage ist das Protokoll von PostgreSQL in Tagesdateien (<i>pg\\log\\postgresql-Mon.log</i> … "
            "<i>-Sun.log</i>, eine Woche, dann überschrieben). Liegt die Bibliothek auth_delay im Paket, verzögert "
            f"der Server zusätzlich jede fehlgeschlagene Anmeldung um {sd.AUTH_DELAY_MS} ms.",
            f"Sperren ansehen und aufheben: <i>%RL% schutz --ordner {SERVER_ORDNER} [--entsperren KÜRZEL]</i>. "
            "Jede Sperre steht im Serverprotokoll.",
            f"Sitzungen: <i>%RL% sitzungen</i> zeigt alle Verbindungen der Mitarbeiter, <i>%RL% abmelden --kuerzel "
            "AB --grund …</i> trennt sie. Das Programm des Mitarbeiters meldet die Abmeldung beim nächsten Puls "
            f"(höchstens {sm.PULS_S} s) und schließt sich; gespeicherte Eingaben bleiben. Zum dauerhaften Aussperren "
            "zusätzlich den Zugang sperren.")
    i.abschnitt("Reiter Leistung und pg_stat_statements (seit 0.9.833)")
    i.text("Der Server lädt beim Start die Bibliothek <i>pg_stat_statements</i> (neben <i>auth_delay</i>, "
           "<i>shared_preload_libraries</i>; bei älteren Servern trägt <i>%RL% starten</i> sie per ALTER SYSTEM nach, "
           "wirksam nach dem nächsten Neustart). Die Statistik bleibt im Server; die Erweiterung liegt nur in der "
           "Verwaltungsdatenbank <i>postgres</i>, nie in der Programmdatenbank. Der Server-Dienst liest alle "
           f"{slg.LEISTUNG_S // 60} Minuten die langsamsten Abfragen (normalisiert mit $1 …, keine Werte aus den "
           "Daten), tote Zeilen, letzte VACUUM/ANALYZE, ungenutzte Indizes, Hinweise auf fehlende Indizes und die "
           f"Verbindungen je Login und legt sie in die Serverinfo (<i>{slg.INFO_SCHLUESSEL}</i>). Die Serververwaltung "
           "zeigt sie im Reiter <i>Leistung</i>; dafür braucht kein Login zusätzliche Rechte.")
    i.liste("<b>Nichts wird automatisch geändert</b>: keine Indizes, keine Autovacuum-Werte. Die Werte sind die "
            "Messung, nach der entschieden wird (Grundregel: keine Optimierung ohne Messung). Autovacuum je Tabelle "
            "für die wachsenden Tabellen (Änderungsverlauf, Protokolle, Puls) wird erst mit den Zahlen eines echten "
            "Serverberichts eingestellt.",
            "Messung im Test: Lasttest mit 25 Plätzen ohne und mit pg_stat_statements je zweimal 6,4/6,9 s gegen "
            "6,5/6,1 s für rund 1.200 Aktionen, kein messbarer Unterschied.",
            "Ein Tabelleneintrag mit ⚠ hat mehr als 20 % tote Zeilen (mindestens 1.000): Autovacuum prüfen, im Zweifel "
            "<i>VACUUM (ANALYZE)</i> von Hand im Wartungsfenster.")
    i.abschnitt("Serververwaltung im Programm")
    i.text("Verwalter sehen im Programm unter <i>Zusammenarbeit → Serververwaltung …</i> dieselben Werte wie <i>%RL% status</i>, "
           "<i>sitzungen</i> und <i>schutz</i>, ohne Anmeldung am Server-Rechner. Grundlage sind die Tabellen, die der "
           f"Server-Dienst alle {sd.LEBENSZEICHEN_S} s schreibt ({sd.ZUSTAND}: Systemwerte, {sd.SCHUTZ}: Sperren, "
           f"Serverinfo {sd.SICHERUNGEN_INFO}: Liste der Sicherungen), die Anwesenheit der Arbeitsplätze und das "
           "Serverprotokoll. Reiter: Status, Benutzer, Sitzungen, Anmeldungen, Arbeitsplätze, Protokolle, Sicherungen, "
           "Leistung.")
    i.liste(f"<b>Jetzt sichern</b> legt einen Auftrag in <i>{sd.AUFTRAEGE}</i> an (nur Verwalter; ein offener Auftrag "
            "wird nicht verdoppelt). Der Server-Dienst führt ihn in seiner nächsten Runde mit <i>sichern</i> samt "
            "Rücksicherungsprobe aus und trägt das Ergebnis ein; misslingt die Probe, steht der Auftrag auf "
            "<i>fehler</i>. Läuft der Server-Dienst nicht, bleibt der Auftrag offen: dann warnt der Status oben.",
            "Warnungen im Kopf: Server-Dienst meldet sich nicht (länger als drei Runden), unter 10 % freier Platz, "
            "über 90 % Arbeitsspeicher, Sicherung zu alt oder Probe misslungen, Ablage nicht erreichbar.",
            "Arbeitsplätze: Deaktivieren nutzt die Arbeitsplatzsperre des Zugangssystems (gilt für alle PCs), "
            "Umbenennen ändert nur den Anzeigenamen, die Kennung bleibt.",
            "Protokoll <i>Datenbank</i> zeigt zusätzlich die Kennzahlen aus pg_stat_database (Transaktionen, Deadlocks, "
            "Konflikte, Temporärdateien) und wartende Sperren bzw. Abfragen über 5 s im Augenblick des Öffnens.",
            "<b>Serverbericht erstellen …</b> (Status) und <i>%RL% bericht [--pfad ZIEL] [--anonym]</i> am Server: "
            "nur lesende Messung als ZIP (Verbindungen je Login und Programm, lange Abfragen, Sperren, Tabellen und "
            "nie benutzte Indizes, Kennzahlen, Einstellungen, Dienst, Sicherung; am Server zusätzlich Spiegel-Abrufe "
            "und Anmeldungen je Tag aus dem Server-Protokoll und die Größe von WAL- und Sicherungsordner). Der "
            "Bericht wartet höchstens 2 s auf eine Sperre; Größen kommen ohne Sperre aus der Statistik (ungefähr). "
            "Ohne Pfad liegt das ZIP in <i>Berichte</i> im Server-Ordner. Bei Support-Fragen zum Serverbetrieb "
            "bitte diesen Bericht (mit <i>--anonym</i>) mitschicken.")
    i.abschnitt("Grenzen je Login und Puls im Hintergrund")
    i.text("Seit 0.9.827 setzt der Server für jeden Mitarbeiter-Login rl_… beim Anlegen und bei jedem Serverstart "
           "(<i>%RL% starten</i>, Aufgabe „Rohrlaser-Server starten“) dieselben Grenzen. Sie wirken ab der nächsten "
           "Anmeldung und sind mit <i>\\drg+</i> in psql oder im Serverbericht sichtbar.")
    i.tabelle(["Grenze", "Wert", "Wozu"], [
        ["CONNECTION LIMIT", str(sb.GRENZE_VERBINDUNGEN), "ein Platz braucht bis zu fünf Verbindungen (Programm, "
         "Puls, Zuhörer, Spiegel, kurzzeitig Hilfsfäden); Reserve für zwei Plätze mit demselben Kürzel"],
        ["lock_timeout", sb.GRENZE_SPERRE, "wer auf eine Sperre wartet, bricht ab statt die Warteschlange zu "
         "verlängern; das Programm meldet den Fehler und versucht es beim nächsten Mal"],
        ["statement_timeout", sb.GRENZE_ABFRAGE, "nur für Zugriffe außerhalb des Programms (psql, Excel, "
         "Auswertungen); das Programm setzt beim Verbinden selbst 30 s, das geht vor"]], [25, 12, 63])
    i.liste("Der Puls des Programms (alle 15 s) läuft in einem eigenen Faden mit eigener Verbindung. Hängt der "
            "Server, wartet nur dieser Faden (höchstens bis zur Sperrgrenze bzw. bis die Verbindung als tot gilt, "
            "30 s); die Oberfläche bleibt bedienbar und gibt keinen zweiten Puls ab. Danach verbindet sich der "
            "nächste Puls neu.",
            "Verbindungen je Platz im Normalbetrieb: zwei (Programm, Puls), dazu der Zuhörer für Sofort-Meldungen "
            "und während eines Spiegel-Abrufs eine weitere. Der Serverbericht zeigt die Verbindungen je Login.")
    i.abschnitt("Rollen und Rechte")
    i.tabelle(["Ebene", "Wer", "Was"], [
        ["Windows", "Dienstkonto", "führt Server, Server-Dienst und Sicherung aus; Eigentümer des Server-Ordners"],
        ["Windows", "IT-Admins", "Zugriff auf Server-Ordner und Sicherung"],
        ["Windows", f"Gruppe {GRUPPE}", "nur die Freigabe Ablage"],
        ["Programm", "verwalter", "Mitarbeiter anlegen/sperren, Programmversion des Servers heben, Ablage eintragen"],
        ["Programm", "bearbeiten", "Angebote anlegen und bearbeiten"],
        ["Programm", "lesen", "nur ansehen (z. B. Werkstatt); setzt der Server selbst durch"],
    ], [15, 25, 60])
    i.text(f"In der Datenbank gibt es die Rollen <i>{sb.ROLLE_APP}</i> (Eigentümer der Tabellen, kein Superuser), "
           f"<i>{sb.ROLLE_LESEN}</i> (nur lesen) und <i>{sb.ROLLE_VERWALTER}</i>. Jeder Mitarbeiter hat einen eigenen "
           f"Login <i>{sb.LOGIN_PRAEFIX}&lt;kürzel&gt;</i> mit Passwort (mindestens 8 Zeichen). An- und Abmeldungen, "
           "Übernahmen, Übergaben und Benutzeränderungen stehen im Serverprotokoll. Jedes gelöschte Angebot "
           "ebenfalls (Trigger <i>rl_loeschprotokoll</i>, Art <i>geloescht</i>, mit Login, Nummer und Grund); "
           "wer direkt in der Datenbank löscht, erscheint mit Grund „ohne Programm“.")
    i.text(f"<b>Einzelrechte am Server</b>: Zusätzlich gibt es je änderndes Einzelrecht eine Gruppe "
           f"<i>{srt.PRAEFIX}&lt;recht&gt;</i> (z. B. Materialstammdaten, Preise, Angebote löschen, Benutzer "
           "verwalten). Trigger <i>rl_recht</i> an den geschützten Tabellen prüfen bei jedem Login "
           f"<i>{sb.LOGIN_PRAEFIX}…</i>, ob er die Gruppe hat (session_user, gilt auch nach SET ROLE); fehlt sie, "
           "bricht der Server mit „Keine Berechtigung am Server“ ab. Die Gruppen pflegt das Programm beim Speichern "
           f"eines Benutzers über die Funktion <i>{srt.FUNKTION_PFLEGEN}</i> (SECURITY DEFINER, nur "
           f"{sb.ROLLE_VERWALTER}): keine eigenen Gruppen, nur Gruppen, die der Aufrufer selbst hat. Bestehende und "
           "neue Logins bekommen zunächst alle Gruppen; die Gruppen nicht von Hand vergeben.")
    i.text(f"<b>Schutz gegen Umgehen</b> (Systemaudit 29.11.2026): Die Trigger <i>rl_recht</i> stehen auf ALWAYS, "
           "greifen also auch bei <i>session_replication_role = replica</i>. Der Ereignis-Trigger "
           f"<i>{srt.FUNKTION_DDL}</i> lehnt jede Strukturänderung (Tabellen, Trigger, Funktionen ändern oder löschen) "
           f"von Logins <i>{sb.LOGIN_PRAEFIX}…</i> ab, die nicht {sb.ROLLE_VERWALTER} sind; die Datenpflege macht "
           "ohnehin ein Verwalter. Der Superuser liest und schreibt nie in den Programmdaten: Server-Dienst, "
           f"Sicherung, Übernahme und Befehle wie <i>status</i> oder <i>ablage</i> arbeiten als <i>{sb.ROLLE_APP}</i>, "
           "der Superuser nur für Rollen, Rechte und Datenbanken. Das Abmelden von Mitarbeitern (Funktion "
           "<i>rl_sitzung_beenden</i>) gehört der Rolle <i>rohrlaser_dienst</i> (ohne Anmeldung, kein Superuser, "
           "darf nur Verbindungen trennen und Abmeldungen eintragen). Rechenaufträge nimmt der Dienst gar nicht an (die "
           "Auftragstabelle lässt nur Server-Update und Übernahme zu); Dateien nur aus der Ablage, und nur, wenn der Auftrag vom Login eines Verwalters stammt "
           "(Spalte <i>login</i>, setzt die Datenbank).")
    i.text(f"<b>Systemtabellen und Protokolle</b> (Systemaudit 03.12.2026): Die Trigger <i>rl_system</i> "
           f"(Funktion <i>{srt.FUNKTION_SYSTEM}</i>, ALWAYS) lassen Logins <i>{sb.LOGIN_PRAEFIX}…</i> ohne "
           f"{sb.ROLLE_VERWALTER} in <i>server_info</i> (Pflichtversion, Schema, Ablage) gar nicht schreiben; im "
           "Nummernregister <i>server_nummern</i>, im Serverprotokoll und im Sicherheitsprotokoll <i>zg_protokoll</i> "
           "nur neue Zeilen anfügen (im Sicherheitsprotokoll zusätzlich die ältesten Zeilen über 200.000 aufräumen). "
           "Ändern, Löschen und Leeren lehnt der Server mit „Keine Berechtigung am Server“ ab, auch über eine eigene "
           "Verbindung am Programm vorbei. Angebote und Positionen bearbeiten Mitarbeiter weiter wie im Programm. Der "
           "Schutz wird bei der Datenpflege der nächsten Version eingerichtet.")
    i.text(f"<b>Positionen</b> (C-2026-008, seit 0.9.688): <i>TRUNCATE positionen</i> und ein DELETE, das Positionen "
           f"<b>mehrerer</b> Angebote auf einmal trifft, lehnt der Server für Logins <i>{sb.LOGIN_PRAEFIX}…</i> ohne "
           f"das Recht „Angebote löschen“ ab (Trigger <i>rl_recht</i> und <i>rl_positionen_loeschen</i>, Funktion "
           f"<i>{srt.FUNKTION_POSITIONEN}</i>, ALWAYS). Das Programm löscht Positionen immer nur eines Angebots je "
           "Befehl, das normale Bearbeiten ist nicht betroffen.")
    i.text(f"<b>Angebote und Positionen</b> (Desktop Next Generation M2, seit 0.9.839): Die Trigger "
           f"<i>{srt.FUNKTION_ANGEBOT}</i> und <i>{srt.FUNKTION_POSITION}</i> (ALWAYS) verlangen für Logins "
           f"<i>{sb.LOGIN_PRAEFIX}…</i> ohne {sb.ROLLE_VERWALTER} dieselben Einzelrechte wie das Programm: neues "
           "Angebot nur mit „Angebote erstellen“, Angebotsfelder, Positionen, Staffeln und Stufen ändern nur mit "
           "„Angebote bearbeiten“ (seit 0.9.840 auch Staffeln und Stufen; Löschen eines ganzen Angebots samt "
           "Positionen prüft nur „Angebote löschen“). Ausgenommen sind Systemvorgänge, die das Programm auch beim Ansehen schreibt "
           "(Rechenergebnis, Kennzahlen, Freigabe, ERP-Preise, Übergabe, Palettenschein), das Umbenennen einer "
           "Maschine (Recht Maschinen) und mit „Angebote erstellen“ das Füllen eines Angebots, das dieselbe "
           "Verbindung gerade angelegt hat (Kopie, neue Fassung). Ändert ein Login Angebote oder Positionen mit "
           f"einer eigenen Verbindung am Programm vorbei (application_name beginnt nicht mit „{srt.PROGRAMM_KENNUNG}“), "
           f"schreibt der Trigger <i>{srt.FUNKTION_OHNE_PROGRAMM}</i> je Transaktion und Tabelle einen Eintrag der "
           f"Art <i>{srt.P_OHNE_PROGRAMM}</i> mit Login und Angebotsnummer ins Serverprotokoll. Grenze: Wer sich "
           "selbst als Programm ausgibt, erscheint dort nicht; seine Rechte prüft der Server trotzdem.")
    i.text("<b>Einkaufspreise</b> (Desktop Next Generation M2.1 E, seit 0.9.841): Das Recht „Einkaufspreise "
           "anzeigen“ blendet Einkaufspreise nur <b>im Programm</b> aus (Material, Zukaufartikel, Stammdaten, "
           "Angebot, Kalkulations-PDF). Am Server lässt es sich nicht durchsetzen, weil jeder Arbeitsplatz selbst "
           "rechnet und dafür die Preise lesen muss. <b>Grenze</b>: Wer sein Server-Login kennt und sich mit einem "
           "eigenen Werkzeug (psql, Excel, ODBC) verbindet, kann die Preistabellen lesen. Wer das verhindern muss, "
           "gibt diesen Mitarbeitern das Login-Passwort nicht heraus (das Programm meldet sich selbst an) und "
           "prüft das Serverprotokoll auf Einträge „ohne Programm“.")
    i.text(f"<b>Entwickler am Server</b>: Es gibt kein festes Entwicklerpasswort. Der Server-Dienst prüft "
           f"signierte Anmeldeanfragen im Ordner <i>{zs.ORDNER}</i> der Ablage (Entwickler-Ausweis mit dem "
           f"Lizenzschlüssel geprüft, nur für diesen Server, 2 Minuten gültig) und vergibt dem Login "
           f"<i>{sb.login_name(zs.KUERZEL)}</i> ein zufälliges Passwort mit VALID UNTIL +{zs.GUELTIG_H} h. Die "
           "Antwort ist nur für den anfragenden Arbeitsplatz lesbar (X25519, AES-GCM). Voraussetzung: Server-"
           "Dienst läuft, Ablage ist vom Arbeitsplatz erreichbar. Jede Freigabe steht im Protokoll des Dienstes.")


def kapitel_einrichtung(i):
    i.kapitel("Einrichtung Schritt für Schritt")
    i.abschnitt("Empfohlen: Server-Setup mit Assistent")
    i.text("<b>NexTube-Server-Setup.exe</b> (im Download neben dem normalen Setup) installiert das Programm für alle "
           f"Benutzer nach <i>{SETUP_ORDNER}</i> und startet danach den <b>Einrichtungs-Assistenten</b>. Er fragt "
           "zuerst die <b>Art der Einrichtung</b> und erledigt dann die Schritte 5.4 bis 5.12 in einem Durchgang "
           "(außer Mitarbeiter, Daten und Lasttest):")
    i.tabelle(["Art", "Wofür"], [[t, x] for t, x in sa.VARIANTEN.values()], [22, 78])
    i.tabelle(["Seite", "Angaben", "Vorgabe"], [
        ["Server", "Server-Ordner, Firmenname, DNS-Name und feste IP, Port",
         f"D:\\RohrlaserServer, Rechnername und IP, {sb.PORT}"],
        ["Erster Administrator", "Kürzel und Passwort (mindestens 8 Zeichen)", "–"],
        ["Netzwerk (nicht bei Standard)", "Firewall-Regel (erlaubte Quelle), Freigabe der Ablage, Windows-Gruppe der "
         "Mitarbeiter; bei Erweitert auch Windows-Dienst und Serversuche",
         f"LocalSubnet, {sa.FREIGABE_NAME}, {sa.GRUPPE_VORGABE}, Dienst und Suche an"],
        ["Sicherung", "Uhrzeiten, zweites Ziel (NAS), Dienstkonto und sein Windows-Passwort; für Test- oder "
         "Einzelplatz wahlweise „Aufgaben nur bei Anmeldung“ (ohne Passwort)",
         f"{_zeiten()} Uhr, angemeldetes Konto"],
        ["Zusammenfassung", "alle Schritte zum Nachlesen, dann „Einrichten“", "–"],
    ], [20, 50, 30])
    i.liste("Setup <b>als Dienstkonto angemeldet</b> starten (Administratorrechte werden abgefragt). Dem Konto, das "
            "einrichtet, gehört danach der Server-Ordner.",
            "Der Assistent zeigt jeden Schritt mit Haken. Misslingt die Firewall-Regel oder der Windows-Dienst, ist "
            "das nur eine Warnung (von Hand nachholen, Abschnitt 4.1); bei jedem anderen Fehler hält er an und nennt "
            "Schritt und Grund. Nach dem Beheben <b>Wiederholen ab Schritt N</b>: die fertigen Schritte davor bleiben. "
            "Oder <b>Angaben ändern …</b>: zurück zur Seite mit den Angaben dieses Schritts, dann mit <i>Weiter</i> bis "
            "<i>Einrichten</i>; es geht ab genau diesem Schritt weiter. Der Assistent darf auch später erneut laufen, "
            "ohne neues Setup (Startmenü oder Desktop: <i>NexTube Server einrichten</i>, oder <i>Server-Assistent.cmd</i> "
            "im Programmordner als Administrator).",
            "<b>Dienstkonto und Windows-Passwort</b>: Die Aufgaben laufen auch ohne Anmeldung, dafür braucht die "
            "Aufgabenplanung das Windows-Passwort des Kontos. Bei einem <b>Microsoft-Konto</b> (Anmeldung mit "
            "E-Mail-Adresse, typisch Windows 11 Home) gilt das Passwort des Microsoft-Kontos, <b>nicht die PIN</b>. "
            "Ist <i>Für mehr Sicherheit nur die Windows Hello-Anmeldung zulassen</i> eingeschaltet "
            "(Registrierung DevicePasswordLessBuildVersion = 2), lehnt Windows jedes Passwort ab: unter "
            "Einstellungen → Konten → Anmeldeoptionen ausschalten und sich einmal mit dem Passwort anmelden. Als "
            "Konto geht auch <i>MicrosoftAccount\\&lt;E-Mail-Adresse&gt;</i>. Der Assistent warnt bei beidem schon "
            "bei den Voraussetzungen. Lehnt Windows das Passwort ab, fragt <b>Wiederholen</b> Konto und Passwort neu "
            "ab. Für einen Test- oder Einzelplatz-Rechner gibt es <b>Aufgaben nur bei Anmeldung</b>: kein Passwort "
            "gespeichert, Server und Sicherung laufen aber nur, solange das Konto angemeldet ist (Start bei der "
            "Anmeldung statt beim Hochfahren). Für einen echten Server nicht verwenden.",
            "Gleich nach dem Anlegen legt der Assistent die <b>Programmdaten</b> an, genau wie der erste Start des "
            "Programms als Administrator (Tabellen, Grunddaten, Server-Tabellen für Server-Dienst und Anwesenheit). "
            "Schon vorhandene Programmdaten bleiben unverändert.",
            "Als Adressen schlägt der Assistent den Windows-Rechnernamen (COMPUTERNAME) und die IP vor. Der "
            "Funktionstest prüft, ob sich jede eingetragene Adresse auflösen lässt: eine nicht auflösbare ist eine "
            "Warnung (aus der Zugangsdatei nehmen oder im DNS eintragen), keine einzige ein Fehler.",
            "Der letzte Schritt <b>Zustand prüfen</b> verlangt ein frisches Lebenszeichen des Server-Dienstes. Fehlt "
            "es, startet der Assistent die Aufgabe <i>Rohrlaser-Server Dienst</i> und wartet bis zu zwei Minuten; "
            "kommt keins, ist der Schritt ein Fehler (Aufgabe und fehler.log prüfen, dann Wiederholen).",
            "Vorletzter Schritt ist ein <b>Funktionstest</b> wie von einem Arbeitsplatz: Anmeldung des Administrators "
            "mit TLS und Prüfung des Zertifikats, Schreiben und Lesen (mit Umlauten), Antwort auf die Serversuche. "
            "Die <b>Zusammenfassung</b> nennt jeden Schritt mit Ergebnis.",
            "Am Ende stehen Zugangsdatei und <b>Fingerabdruck</b> auf dem Bildschirm; das Protokoll steht in "
            f"<i>{SERVER_ORDNER}\\{sa.PROTOKOLL}</i> (ohne Passwörter).",
            "Danach bleibt nur: Server-Lizenz im Programm aktivieren (Startmenü: <i>NexTube Server – Programm "
            "(Lizenz)</i>), Mitarbeiter anlegen (5.8), Daten übernehmen (6.2), Lasttest (5.11).",
            "<b>Update des Servers</b>: neues NexTube-Server-Setup.exe einfach ausführen. Es hält den Windows-Dienst "
            "<i>Rohrlaser-Datenbank</i> und die geplanten Aufgaben an, stoppt den Server (auch nach einer "
            "abgebrochenen Einrichtung), tauscht die Programmdateien und startet Dienst und Server wieder; Daten "
            "und Einstellungen "
            "bleiben. Danach den Assistenten mit der Art <i>Update</i> starten: Sicherung mit Probe, Dienst und "
            "Aufgaben erneuern, Funktionstest.",
            "<b>Deinstallation</b> (Windows: Apps → NexTube Server → Deinstallieren) sichert zuerst, trägt dann "
            f"{se.befehle_text()} aus. <b>Die Daten bleiben</b> im Server-Ordner; ein neuer Assistent auf denselben "
            "Ordner macht dort weiter. Löschen nur von Hand, mit Bestätigung und einer Kopie der Sicherung außerhalb "
            f"des Server-Ordners: <i>%RL% deinstallieren --ordner {SERVER_ORDNER} --pfad \\\\NAS\\Archiv "
            f"--daten-loeschen --bestaetigung \"{se.BESTAETIGUNG}\"</i>. Die Sicherungen bleiben auch dann.")
    i.text("Für Skripte gibt es denselben Ablauf ohne Fenster mit einer Antwortdatei (JSON mit den Feldern "
           "ordner, firma, admin, adressen, port, firewall, freigabe, freigabe_name, gruppe, nas, uhrzeiten, konto; "
           "fehlende Passwörter werden abgefragt):")
    i.code(f'"{SETUP_ORDNER}\\{EXE}" --server-assistent D:\\antworten.json')
    i.abschnitt("Von Hand: die Befehle einzeln")
    i.text("Wer lieber jeden Schritt selbst ausführt, macht das in der Eingabeaufforderung des Servers, angemeldet als "
           f"Dienstkonto. Alle Befehle beginnen mit <i>{PROGRAMM_ORDNER}\\{EXE} --server</i>; unten steht dafür "
           "kurz <i>%RL%</i>. Nach dem Server-Setup geht es kürzer: Startmenü <i>NexTube Server – Befehle</i>, dann "
           "<i>Server status --ordner …</i> statt <i>%RL% status --ordner …</i>.")
    i.code(f"set RL={PROGRAMM_ORDNER}\\{EXE} --server")
    i.abschnitt("Programm ablegen und Lizenz aktivieren")
    i.text(f"Portable ZIP in genau der Version der Arbeitsplätze nach <i>{PROGRAMM_ORDNER}</i> entpacken. Programm "
           "einmal starten, <i>Hilfe → Lizenz … → Mit Lizenzschlüssel aktivieren</i>, Server-Lizenz aktivieren.")
    i.abschnitt("Server anlegen")
    i.code(f'%RL% einrichten --ordner {SERVER_ORDNER} --admin PB --name "Firmenname" ^\n'
           f"  --adresse {SERVERNAME} {SERVER_IP}")
    i.text("Das Passwort des ersten Administrators wird abgefragt. Es entstehen Datenbank, Zertifikate, Rollen und "
           f"die Zugangsdatei <i>{SERVER_ORDNER}\\{sb.ZUGANG_DATEI}</i>.")
    i.hinweis("<b>Fingerabdruck und Server-Code notieren</b> (werden angezeigt) und in der IT-Dokumentation ablegen. "
              "Die Arbeitsplätze geben den Server-Code beim Verbinden ein. Gleich danach das Sicherungskennwort "
              "setzen (Abschnitt Zertifikate, Sicherung).")
    i.abschnitt("Ablage freigeben und eintragen")
    i.text("Freigabe wie in 3.3 anlegen, dann den Pfad eintragen, unter dem die Arbeitsplätze sie erreichen:")
    i.code(f"%RL% ablage --ordner {SERVER_ORDNER} --pfad {FREIGABE}")
    i.abschnitt("Anfrage-Akten in der Datenbank (ab 0.9.615)")
    i.text("Im Serverbetrieb mit eingetragener Ablage führt das Programm Status und Verlauf der Anfragen in der "
           "Datenbank am Server (Tabellen anfrage_akten, anfrage_ereignisse, anfrage_schluessel, anfrage_sperren, "
           "anfrage_info); die Dateien (Mails, STEP, PDF) bleiben in der Ablage unter <i>Anfragen_Akten</i>. Die "
           "Tabellen legt die Datenpflege des Verwalters beim Anheben auf diese Version an. Danach übernimmt der "
           "erste Arbeitsplatz mit dieser Version übernimmt die vorhandenen Aktenordner einmal (Sperre in der "
           "Datenbank, nur ein Platz), prüft danach jede Akte und lässt die Ordner unverändert liegen. Weicht die "
           "Prüfung ab, bleibt alles bei den Ordnern und das Protokoll nennt die Akten. Die Datenbank-Sicherung "
           "enthält damit auch die Anfragen. Die Betriebsart ohne Server (Datenbank je PC) bleibt bei den Ordnern.")
    i.code(f"%RL% anfragen --ordner {SERVER_ORDNER}\n%RL% anfragen --ordner {SERVER_ORDNER} --rueckweg")
    i.text("Ohne Zusatz zeigt der Befehl den Stand der Übernahme. <i>--rueckweg</i> schreibt Kopf und Verlauf aus "
           "der Datenbank in die Aktenordner zurück (nur Fehlendes, wiederholbar); danach arbeiten alle "
           "Arbeitsplätze wieder mit den Ordnern. Vorher alle Arbeitsplätze schließen.")
    i.abschnitt("Abgebrochenes Anlegen einer Anfrage (Ordner _eingang)")
    i.text("Eine neue Anfrage entsteht zuerst unter <i>Anfragen_Akten\\_eingang\\&lt;Kennung&gt;</i>; die Datei "
           "<i>ziel.json</i> darin nennt die Anfrage-Nummer. Bricht das Anlegen ab (Absturz, Netz weg), stellt der "
           "nächste Abruf eines Arbeitsplatzes die Akte daraus fertig und entfernt den Ordner erst, wenn jede Datei "
           "mit Prüfsumme in der Akte liegt. Ein Ordner, der nie einer Anfrage zugeordnet wurde, wird nach einer "
           "Stunde nach <i>_eingang_rest</i> verschoben (mit <i>grund.txt</i>), nicht gelöscht; die Mail wird beim "
           "nächsten Abruf neu angelegt. Liegt in einem Ordner eine <i>diagnose.txt</i>, waren die Angaben "
           "widersprüchlich oder beschädigt: das Programm fasst ihn nicht mehr an, das Protokoll nennt ihn. Dann "
           "die Dateien von Hand prüfen und den Ordner erst danach entfernen.")
    i.abschnitt("Automatischen Start und Sicherung einrichten")
    i.code(f"%RL% aufgaben --ordner {SERVER_ORDNER} --uhrzeit {ss.UHRZEITEN}")
    i.text("Trägt drei Aufgaben in die Windows-Aufgabenplanung ein: Server beim Hochfahren starten, Server-Dienst "
           f"beim Hochfahren starten, sichern um {_zeiten()} Uhr. War der Server zur Sicherungszeit aus, holt "
           "Windows die Sicherung nach, sobald er wieder läuft; ein Fehlstart wird bis zu dreimal (alle 15 Minuten) "
           "wiederholt. Sie laufen unter dem Konto, das den Server eingerichtet hat, "
           "auch ohne Anmeldung; sein Windows-Passwort wird dafür einmal abgefragt. <i>--konto DOMÄNE\\NAME</i> "
           "nimmt ein anderes Konto mit Zugriff auf den Ordner.")
    i.abschnitt("Starten und prüfen")
    i.code(f"%RL% starten --ordner {SERVER_ORDNER}\n%RL% status --ordner {SERVER_ORDNER}")
    i.text("<i>status</i> zeigt, ob der Server läuft, die Programmversion, die Verbindungen und die Benutzer. Danach "
           "den Server einmal neu starten und prüfen, dass er von selbst wieder läuft.")
    i.abschnitt("Mitarbeiter anlegen")
    i.code(f'%RL% benutzer --ordner {SERVER_ORDNER} --kuerzel AB --recht bearbeiten --name "Anna Becker"')
    i.text("Rechte: <i>bearbeiten</i>, <i>lesen</i> (Werkstatt) oder <i>verwalter</i>. <i>--sperren</i> sperrt einen "
           "Zugang. Später geht das auch im Programm unter <i>Einstellungen → Benutzer und Rollen</i> (nur "
           "Administratoren); ein neuer Benutzer braucht dort gleich ein Passwort.")
    i.abschnitt("Zweites Sicherungsziel eintragen")
    i.code(f"%RL% sicherungsziel --ordner {SERVER_ORDNER} --pfad {NAS}")
    i.text("Prüft, dass das Ziel beschreibbar ist, und trägt es ein. Ab jetzt geht jede gute Sicherung samt Ablage "
           "auch dorthin. Ohne <i>--pfad</i> zeigt der Befehl das eingetragene Ziel.")
    i.abschnitt("Daten übernehmen")
    i.text("Siehe Abschnitt 6.2.")
    i.abschnitt("Lasttest")
    i.code(f"%RL% lasttest --ordner {SERVER_ORDNER} --plaetze 25")
    i.text("Lässt 25 Arbeitsplätze gleichzeitig arbeiten (Anlegen, Reservieren, Positionen, Liste, Notizen). "
           "<b>Bestanden</b>: keine Fehler und 95 % der Aktionen unter 1 Sekunde. Probe-Zugänge und Probe-Angebote "
           "werden danach entfernt, Angebotsnummern nicht verbraucht. Im Labor lagen 95 % unter 641 ms.")
    i.abschnitt("Erste Sicherung mit Probe")
    i.code(f"%RL% sichern --ordner {SERVER_ORDNER}")
    i.hinweis("Danach ist der Server betriebsbereit. Die Abnahme-Checkliste steht im letzten Kapitel.")


def kapitel_arbeitsplaetze(i):
    su_eingang = "&lt;Ablage&gt;\\_Uebernahme"
    i.kapitel("Arbeitsplätze anbinden und Daten übernehmen")
    i.text("Jeder Arbeitsplatz wird <b>einmal mit der Zugangsdatei verbunden</b>; danach meldet sich jeder "
           "Mitarbeiter mit Kürzel und Passwort an und kann an jedem Arbeitsplatz arbeiten.")
    i.abschnitt("Voraussetzungen am Arbeitsplatz")
    i.liste("Windows 10/11, 64 Bit. Programm in <b>derselben Version wie der Server</b>.",
            f"Netzwerkzugriff auf {SERVERNAME} Port {sb.PORT} und auf die Freigabe der Ablage.",
            "Keine Windows-Adminrechte nötig. Ist in der Kalkulation der Admin-Schutz an, vorher unter Einstellungen "
            "<i>Als Admin freischalten …</i> (Admin-Passwort der Kalkulation); sonst erklärt der Knopf <i>Mit dem "
            "Server verbinden …</i> genau das. Die bisherige lokale Datenbank des Arbeitsplatzes bleibt als Rückweg "
            "erhalten.")
    i.abschnitt("Lokale Daten per Knopf übertragen (empfohlen, ab 0.9.575)")
    i.text("Am Arbeitsplatz nach dem Verbinden, als <b>Verwalter</b> angemeldet: <i>Daten und Sicherung → Datenbank … → Lokale Daten "
           "auf den Server übertragen …</i>. Kein Export, kein Kopieren, keine Eingabeaufforderung. Das Programm "
           "startet die bisherige lokale Datenbank dieses PCs (Ordner <i>Daten\\pg</i>, unverändert seit dem "
           "Verbinden), schreibt eine Übertragungsdatei mit Prüfsumme in die Ablage am Server "
           f"(<i>{su_eingang}</i>) und gibt sie dem Server-Dienst. Der Server sichert zuerst seinen Stand "
           "(<i>Sicherung</i> im Server-Ordner, Rückweg) und übernimmt dann:")
    i.liste("<b>Server noch ohne Angebote</b>: alles (Angebote, Positionen, Kunden, Stammdaten, Einstellungen, "
            "Aufträge) in einer Transaktion, danach Tabelle für Tabelle verglichen; bei einer Abweichung kommt der "
            "vorherige Stand zurück.",
            "<b>Am Server stehen schon Angebote</b>: die eigenen Angebote dieses PCs (wie <i>dazunehmen</i>): "
            "vorhandene ersetzt, neue angelegt, jedes danach geprüft. Trägt am Server ein anderes Angebot dieselbe "
            "Nummer, wird nichts überschrieben; die Nummer steht im Bericht. Kunden, Stammdaten und Firmenwerte am "
            "Server bleiben.",
            "Einstellungen je Arbeitsplatz und je Benutzer (Ordner, Thema, Signatur …) kommen unter ihrem Namen im "
            "Serverbetrieb an und ändern nie die anderer Plätze.",
            "Fortschritt je Angebot im Fenster; Abbrechen geht, solange der Server noch nicht angefangen hat. Am "
            "Ende ein Bericht (neu, ersetzt, gleich, nicht übernommen, Sicherung). Voraussetzung: Ablage am Server "
            "erreichbar und Aufgabe <i>Rohrlaser-Server Dienst</i> läuft.")
    i.abschnitt("Daten übernehmen von Hand (einmal beim Umstieg)")
    i.liste("Am Haupt-PC ein letztes Mal abgleichen und unter <i>Datei → Daten exportieren …</i> eine Export-Datei "
            "schreiben (oder eine Sicherung .db nehmen).",
            "Die Datei auf den Server kopieren und einspielen (Befehl unten). Alles kommt in einer Transaktion in den "
            "Server und wird danach Tabelle für Tabelle, Zeile für Zeile verglichen. Bei einer Abweichung kommt der "
            "vorherige Stand zurück und das Programm nennt die Tabellen.",
            "Nur wenn auf anderen PCs seit dem letzten Abgleich gearbeitet wurde: dort exportieren und mit "
            "<i>dazunehmen</i> ergänzen.",
            "Zur Kontrolle mit <i>vergleichen</i> prüfen (ändert nichts).", nummeriert=True)
    i.code(f"""%RL% uebernehmen --ordner {SERVER_ORDNER} --datei D:\\Export.zip
%RL% dazunehmen  --ordner {SERVER_ORDNER} --datei D:\\Export_AB.zip --kuerzel AB
%RL% vergleichen --ordner {SERVER_ORDNER} --datei D:\\Export.zip""")
    i.text("Die Export-Datei muss von derselben Programmversion sein wie der Server. Stehen schon Angebote am Server, "
           "geht <i>uebernehmen</i> nur mit <i>--ersetzen</i>; vorher sichert der Server seinen Stand. Kopien der "
           "Angebote von Kollegen werden deren Angebote (Bearbeiter = Kürzel).")
    i.abschnitt("Arbeitsplatz verbinden")
    i.liste("Im Programm <i>Daten und Sicherung → Datenbank … → Mit dem Server verbinden …</i>: <b>Im Netz suchen</b> (der "
            "Server-Dienst antwortet) oder die Adresse eingeben und <b>Prüfen</b>. Antwortet nichts, sagt der "
            "Assistent, ob wenigstens der Datenbank-Port erreichbar ist; dann die Zugangsdatei nehmen: "
            f"<i>{sb.ZUGANG_DATEI}</i> (Adresse, Port und CA-Zertifikat, kein Passwort) an den Arbeitsplatz geben "
            "und <i>Zugangsdatei wählen …</i>.",
            "Der Assistent zeigt die Programmversion des Servers: weicht sie ab, erst das Programm aktualisieren.",
            "<b>Name dieses PCs</b> vergeben (Vorgabe Rechnername); er erscheint in der Serververwaltung.",
            "<b>Server-Code eingeben</b> (notiert beim Einrichten). Passt er nicht, verbindet das Programm nicht: "
            "dann abbrechen und die IT fragen.",
            "Mit Kürzel und Passwort anmelden (vorher ein Verbindungstest zum Datenbank-Port), Programm neu starten.",
            "Erreicht der Arbeitsplatz die Ablage unter einem anderen Pfad (Laufwerksbuchstabe), unter "
            "<i>Einstellungen → Mein Arbeitsplatz am Server</i> eintragen.", nummeriert=True)
    i.text("Fällt der Server im laufenden Betrieb aus, bietet das Programm nach 2 Minuten <i>Im Notbetrieb "
           "weiterarbeiten …</i> an (seit 0.9.829, nur auf Klick): das Hauptfenster schließt die tote Verbindung, "
           "schließt sich und öffnet sich mit der Offline-Anmeldung der laufenden Sitzung im Notbetrieb neu, ohne "
           "Programmneustart.")
    i.text("Ist der Server nicht erreichbar, bietet das Programm <i>Noch einmal</i>, <i>Im Notbetrieb arbeiten</i> "
           "oder <i>Beenden</i>. <i>Zurück zur lokalen Datenbank …</i> (Daten und Sicherung → Datenbank, mit Rückfrage) stellt die "
           "alte Betriebsart wieder her.")
    i.abschnitt("Notbetrieb bei Server- oder Netzausfall (Plan B)")
    i.liste(
        "<b>Spiegel</b>: jeder Arbeitsplatz holt im Hintergrund mit <i>pg_dump</i> ein Abbild der Serverdatenbank "
        "(eigener Login des Mitarbeiters, TLS verify-full, nur lesend) nach <i>Daten\\Notbetrieb\\Spiegel</i>; die "
        "letzten 2 bleiben, jeder mit SHA-256 und Angaben (.json). Abstand: Einstellung <i>notbetrieb_spiegel_std</i> "
        "(Vorgabe 2 Stunden, 0 = aus). <b>Seit 0.9.832 (Teilspiegel)</b>: das volle Abbild nur einmal am Tag je "
        f"Platz, versetzt zwischen {nb.VOLL_AB_MIN // 60} und {(nb.VOLL_AB_MIN + nb.VOLL_FENSTER_MIN) // 60} Uhr "
        f"(spätestens nach {nb.VOLL_SPAETESTENS_H} h, sofort bei neuem Datenbankaufbau); dazwischen nur ein "
        "Teilspiegel <i>teil_&lt;Zeit&gt;.json.gz</i> mit den geänderten Angeboten (je Kennung, erkannt am "
        "Änderungszähler und den Staffeln) und den geänderten Stammdaten-Tabellen (erkannt an der Statistik des "
        f"Servers). Wäre ein Teil größer als {nb.TEIL_GRENZE // 2 ** 20} MB, wird gleich voll gespiegelt. Jeder Teil "
        "hat SHA-256 und Verweis auf seinen Vollspiegel; der Notbetrieb spielt Vollspiegel + Teile der Reihe nach ein, "
        "ein beschädigter Teil beendet die Kette (Stand bis zum Teil davor). Gemessen (Test, 40 Angebote): Teil "
        "1,9 KB in 0,06 s statt 1 MB in 0,3 s. Last am Server damit im Alltag ein kleiner Lesevorgang je Platz "
        "und Abstand, ein voller je Platz und Tag.",
        "<b>Ordnerprüfung mit Zeitlimit</b>: ob gemeinsamer Ordner oder Ablage erreichbar sind, prüft ein Hilfsfaden "
        "höchstens 3 s lang; antwortet die Freigabe nicht, gilt sie als nicht erreichbar. Prüfen mehrere Abläufe "
        "denselben Ordner gleichzeitig, warten sie auf dieselbe Prüfung (seit 0.9.617; vorher meldete der zweite "
        "fälschlich „nicht erreichbar“, z. B. beim Vergeben von Angebotsnummern).",
        "<b>Offline-Anmeldung</b>: nach jeder Server-Anmeldung ein scrypt-Prüfwert in "
        "<i>Daten\\Notbetrieb\\anmeldung.json</i> (Windows-DPAPI, an den PC gebunden), gültig <b>14 Tage</b> "
        "(Patrick 02.12.2026). Am Server gesperrte Benutzer verlieren die Offline-Anmeldung bei ihrem nächsten "
        "Anmeldeversuch am Server; ganz sicher sperrt man einen Benutzer offline, indem man die Datei am PC löscht.",
        "<b>Notbetriebs-Datenbank</b>: eingebettetes PostgreSQL in <i>Daten\\Notbetrieb\\pg</i> (wie die lokale "
        "Betriebsart, nur 127.0.0.1), entsteht aus dem Spiegel per <i>pg_restore</i>; nimmt keine Verbindung nach außen "
        "auf. Zustand und Basis (Fingerabdruck je Angebot) in <i>notbetrieb.json</i>.",
        "<b>Rückübertragung</b>: über die normale Verbindung des angemeldeten Mitarbeiters (Schreibrecht), je Angebot "
        "mit Prüfung gegen den Stand des Spiegels; Konflikte nie automatisch, beide Fassungen als Datei in "
        "<i>Konflikte</i>; Serverprotokoll-Eintrag <i>notbetrieb</i>. Danach wandert alles nach <i>Erledigt</i>.",
        "<b>Dateien</b> (seit 0.9.834): Angebotsordner der übertragenen Angebote (PDF, CSV, STEP, Fassungen) kopiert "
        "das Programm aus der lokalen Ablage in die Ablage am Server, unter der endgültigen Nummer; vorhandene "
        "Dateien werden nie überschrieben (Zwischendatei .neu, dann Umbenennen).",
        "<b>Stammdaten, Einstellungen, Löschungen</b> (seit 0.9.834): beim Anlegen merkt sich der Notbetrieb je "
        f"Zeile einen Prüfwert (<i>{nb.BASIS_ZEILEN}</i>). Ist alles übertragen, legt das Programm die offline neuen, "
        "geänderten und gelöschten Zeilen (Schlüssel uid, Einstellungen nach Name, sonst Primärschlüssel) und die "
        f"offline gelöschten Angebote als Liste in <i>&lt;Ablage&gt;\\{nb.RUECKKEHR}</i> (Kopie in "
        "<i>Daten\\Notbetrieb\\Rueckkehr</i>). Zeilen, die am Server schon gleich sind, und Merker des Programms "
        "fehlen. Nichts wird automatisch übernommen: der Verwalter entscheidet in der Serververwaltung (Status → "
        "<i>Notbetrieb-Listen …</i>) je Zeile <i>übernehmen</i> (Zeile an den Server, Einstellungen als Wert dieses "
        "Platzes/Benutzers, gelöschte Angebote in den Papierkorb, Löschschutz gilt) oder <i>verwerfen</i>. Die "
        f"Entscheidung steht mit Kürzel und Zeit in der Liste; erledigte Listen wandern nach <i>{nb.ERLEDIGT}</i>.",
        "<b>Grenzen</b>: Die Lizenz ist eine signierte Datei und braucht ohnehin keinen Server. Anfrage-Akten, die im "
        "Notbetrieb entstehen, bleiben am PC (sie leben im Serverbetrieb in der Datenbank).")
    i.abschnitt("Ablage prüfen (seit 0.9.834)")
    i.text("Serververwaltung → Status → <i>Ablage prüfen …</i> liest die Ablage am Server, ohne etwas zu ändern: jede "
           "Datei, die eine Anfrage-Akte nennt, muss da sein (Größe; auf Wunsch SHA-256 aller Dateien); Dateien im "
           "Dateien-Ordner einer Akte ohne Verweis; Angebotsordner, deren Nummer es in der Datenbank nicht gibt; "
           f"Reste abgebrochener Schreibvorgänge (.neu/.tmp älter als {AP.REST_ALTER_S // 60} Minuten). Aufräumen "
           f"nur nach Bestätigung und nie löschend: die gewählten Einträge wandern nach <i>{AP.AUSSORTIERT}\\Zeit</i> "
           "mit gleichem relativen Pfad (zurücklegen von Hand). Fehlende Dateien bleiben gemeldet: Quelle ist dann "
           "die Sicherung. Angebots-PDF, Angebotsakte und die Dateien der Akte schreibt das Programm seit 0.9.834 "
           "immer erst als <i>.neu</i> und benennt sie fertig um: ein Netzabbruch hinterlässt keine halbe Datei.")
    i.abschnitt("Was die Mitarbeiter merken")
    i.tabelle(["Thema", "Verhalten"], [
        ["Anmelden", "Kürzel und Passwort beim Start; die Prüfung macht der Server."],
        ["Gleichzeitig öffnen", "Wer ein Angebot zuerst öffnet, bearbeitet es; Kollegen sehen es nur an, mit Name und "
                                "Arbeitsplatz in einer gelben Leiste."],
        ["Absturz, Netz weg", f"Meldet sich ein Arbeitsplatz {sm.FRISCH_S} Sekunden nicht, werden seine Angebote frei."],
        ["Live", f"Änderungen von Kollegen erscheinen innerhalb von Sekunden; Arbeitsplätze melden sich alle "
                 f"{sm.PULS_S} Sekunden."],
        ["Nummern", "Angebots-, AB-, Auftrags- und Rahmenauftragsnummern vergibt der Server, nie doppelt."],
        ["Rechnen", "Jeder Arbeitsplatz misst und kalkuliert selbst; Serverausfall bricht keine laufende Messung "
                    "ab. Der Server speichert nur die Ergebnisse."],
    ], [22, 78])


def kapitel_sicherung(i):
    i.kapitel("Sicherung, Wiederherstellung und Notfall")
    i.text(f"Der Server <b>sichert sich täglich selbst</b> (Vorgabe {_zeiten()} Uhr; die Mittagssicherung um 12:30 "
           "entfällt seit 0.9.830, das WAL-Archiv sichert laufend): Datenbank, Ablage "
           "und Server-Einstellungen. Jede Sicherung wird sofort probeweise eingespielt und geprüft und danach auf "
           "ein zweites Ziel kopiert. Aufgabe der IT: das zweite Ziel bereitstellen, die Warnungen überwachen und "
           "einmal im Jahr die Wiederherstellung üben.")
    i.tabelle(["Risiko", "Abgesichert durch"], [
        ["Bedienfehler, versehentlich gelöscht", f"{ss.BEHALTEN} tägliche Stände, {ss.WOCHEN} Wochen-, "
                                                 f"{ss.MONATE} Monatsstände; ältere Dateistände der Ablage 60 Tage"],
        ["Sicherung unbemerkt kaputt", "Rücksicherungsprobe: jede Sicherung wird probeweise eingespielt und per "
                                       "Prüfsumme verglichen"],
        ["Server zur Sicherungszeit aus", "Aufgabenplanung holt die Sicherung nach; Warnung nach "
                                          f"{ss.WARNEN_H} Stunden"],
        ["Platte/VM defekt, Trojaner am Server", "zweites Ziel mit SHA-256-Prüfung; dort am besten Snapshots"],
        ["Neuer Server-Rechner", "zurueckholen --mit-zertifikat (fragt das Sicherungskennwort): Daten, Zugänge, "
                                 "Ablage und Zertifikat; alte Zugangsdatei gilt weiter"],
        ["Fehler bleibt unbemerkt", "Windows-Ereignisprotokoll (Quelle Rohrlaser-Server), Warnung an die Verwalter "
                                    "im Programm"],
        ["Datenverlust zwischen zwei Sicherungen", f"WAL-Archiv (seit 0.9.830): höchstens {sw.ARCHIV_TIMEOUT} "
                                                   "Arbeit, Rücksicherung auf jeden Zeitpunkt seit der ältesten "
                                                   "Basissicherung"],
    ], [34, 66])
    i.abschnitt("Was die Programmsicherung macht")
    i.liste(f"Sicherung mit festem Stand nach <i>{SERVER_ORDNER}\\{ss.ORDNER}</i>: Datenbank (<i>{ss.ENDUNG}</i>), "
            f"Zugänge (<i>.rollen.sql</i>), Prüfwerte (<i>.json</i>), Server-Einstellungen (<i>{ss.KONFIG}</i>: "
            "öffentliche Zertifikate, Zugangsdatei und die privaten Schlüssel <b>nur verschlüsselt</b> mit dem "
            f"Sicherungskennwort in <i>{Z.GEHEIM_DATEI}</i>, scrypt + AES-256-GCM) und die Liste der Ablage-Dateien. "
            "Ohne Sicherungskennwort fehlen die privaten Schlüssel; die Sicherung meldet das. Ab 0.9.639 stehen mit "
            "Sicherungskennwort auch die Zugänge (Prüfwerte der Passwörter) nur verschlüsselt da (<i>.rollen.geheim</i> "
            "statt <i>.rollen.sql</i>), auch auf dem zweiten Ziel.",
            "Die Ablage wird nach <i>Sicherung\\Dokumente</i> gespiegelt (nur Geänderte werden kopiert, ältere und "
            "gelöschte Stände bleiben 60 Tage). Alte Ordner STEP-Cache und _Rechnen (bis 0.9.612) bleiben außen vor.",
            "Gleich danach: Einspielen in eine Probe-Datenbank und Zeile-für-Zeile-Vergleich. Nur dann gilt die "
            "Sicherung als gut.",
            f"Aufbewahrung: die {ss.BEHALTEN} neuesten täglichen Stände (<i>--behalten N</i>), dazu je Woche "
            f"({ss.WOCHEN} Wochen) und je Monat ({ss.MONATE} Monate) die neueste gute. Sicherungen mit "
            "<i>--anlass vor_Update</i> bleiben dauerhaft.",
            f"Ist die letzte gute Sicherung oder die letzte Kopie aufs zweite Ziel älter als {ss.WARNEN_H} Stunden, "
            "warnt das Programm die Verwalter.",
            f"Jedes Ergebnis steht im Windows-Ereignisprotokoll: Anwendung, Quelle <i>{ss.EREIGNIS_QUELLE}</i>, "
            "ID 200 = gut, ID 201 = Fehler.")
    i.code(f"%RL% sichern     --ordner {SERVER_ORDNER}\n%RL% sicherungen --ordner {SERVER_ORDNER}")
    i.abschnitt("WAL-Archiv und Rücksicherung auf einen Zeitpunkt")
    i.liste(f"PostgreSQL legt jede fertige WAL-Datei (Änderungsprotokoll, spätestens alle {sw.ARCHIV_TIMEOUT}) über "
            f"<i>archive_command</i> in <i>{SERVER_ORDNER}\\{sw.ORDNER}</i> ab. Der Ordner braucht Schreibrecht für "
            "den Datenbank-Dienst (NetworkService; richtet <i>starten</i> ein).",
            f"Der Server-Dienst gibt die Dateien an das zweite Ziel weiter (<i>{NAS}\\{sw.ZIEL2_WAL}</i>, SHA-256 "
            "geprüft) und löscht sie erst danach am Server. Ohne zweites Ziel bleibt das Archiv am Server und schützt "
            "dann nur vor Bedienfehlern.",
            f"Einmal je {sw.BASIS_TAGE} Tage legt die abendliche Sicherung eine Basissicherung an (pg_basebackup, am "
            f"zweiten Ziel unter <i>{sw.BASIS}</i>) und spielt sie probeweise mit dem Archiv ein. Es bleiben "
            f"{sw.BASIS_BEHALTEN}; WAL-Dateien vor der ältesten werden gelöscht.",
            f"Hängt das Archiv (Ziel fehlt, kein Schreibrecht) oder liegen über {sw.RUECKSTAU_WARNEN // 1024 ** 3} GB "
            "WAL am Server, warnen Lebenszeichen und Windows-Ereignisprotokoll. PostgreSQL arbeitet weiter, die "
            "WAL-Dateien sammeln sich dann in pg_wal: nicht wochenlang so laufen lassen.",
            "Ältere Server bekommen das Archiv beim nächsten <i>starten</i>; es wirkt nach dem folgenden Neustart der "
            "Datenbank. Die Aufgabe „Rohrlaser-Server Sicherung“ mit 12:30 und 22:30 bitte einmal mit <i>aufgaben</i> "
            "neu anlegen (Vorgabe jetzt 22:30).",
            "Rücksicherung auf einen Zeitpunkt (Ortszeit des Servers): die passende Basissicherung wird in einen "
            "Probe-Ordner entpackt, ein zweiter PostgreSQL (nur 127.0.0.1, freier Port) spielt die WAL-Dateien bis "
            "dahin nach, daraus entsteht ein geprüftes Abbild; dann der gewohnte Weg wie <i>zurueckholen --datei</i> "
            "(jetziger Stand wird vorher gesichert). Die Ablage bleibt dabei unverändert.")
    i.code(f"%RL% wal          --ordner {SERVER_ORDNER} [--basis]\n"
           f"%RL% zurueckholen --ordner {SERVER_ORDNER} --zeitpunkt \"2026-12-30 11:55\" [--nur-abbild]")
    i.abschnitt("Zweites Ziel")
    i.code(f"%RL% sicherungsziel --ordner {SERVER_ORDNER} --pfad {NAS}")
    i.liste("Nach jeder guten Sicherung kopiert der Server Abbild und Begleitdateien dorthin und prüft jede Datei per "
            "SHA-256. Die Ablage wird dort ein zweites Mal gespiegelt. Alte Stände werden dort wie am Server "
            "aufgeräumt. Liegt das zweite Ziel auf demselben Datenträger wie der Server-Ordner, weist der Befehl darauf "
            "hin (schützt nicht vor einem Plattenschaden). Das Datenbank-Abbild selbst ist dort nicht verschlüsselt: "
            "Zugriff auf die NAS-Freigabe nur für Administratoren und das Dienstkonto.",
            "Schlägt die Kopie fehl (NAS aus, voll, keine Rechte), bleibt die Sicherung am Server gut. Der Befehl "
            "endet aber mit Fehler, das Ereignisprotokoll bekommt ID 201 und die Verwalter eine Warnung.",
            "Zusätzliche Sicherung der VM oder des NAS (Band, Cloud-Backup der IT) bleibt sinnvoll, ist aber nicht "
            "mehr Voraussetzung.")
    i.hinweis("Das zweite Ziel vor fremdem Zugriff schützen: es enthält die Prüfwerte der Passwörter und den "
              "Schlüssel der Zertifizierungsstelle. <b>Den Ordner pg nie direkt kopieren</b>, solange der Server "
              "läuft; maßgeblich ist die geprüfte Sicherung.", warnung=True)
    i.abschnitt("Wiederherstellen")
    i.code(f"%RL% zurueckholen --ordner {SERVER_ORDNER} --datei {SERVER_ORDNER}\\{ss.ORDNER}\\server_….pgdump")
    i.text("Erst wird der jetzige Stand gesichert, dann die Sicherung in eine neue Datenbank eingespielt und geprüft, "
           "erst danach getauscht. Die Arbeitsplätze verbinden sich von selbst neu; die bisherige Datenbank bleibt "
           "bis zum nächsten Zurückholen erhalten. Die Ablage kommt mit zurück: fehlende Dateien zurück, "
           "abweichende ersetzt (der abweichende Stand liegt danach in <i>_vor_Wiederherstellung</i>), später "
           "entstandene bleiben. <i>--ohne-ablage</i> lässt die Ablage unverändert. Vor der ersten Änderung prüft der "
           "Befehl, dass Abbild und Zugänge lesbar sind; scheitert das Einspielen danach, werden eben angelegte "
           "Zugänge wieder entfernt (ab 0.9.639).")
    i.abschnitt("Server wiederherstellen mit dem Assistenten (seit 0.9.835)")
    i.text("Auf dem neuen Server-Rechner das Server-Setup installieren und den Server-Assistenten als Administrator "
           "starten, Variante <b>Server wiederherstellen</b>. Gefragt werden: Server-Ordner (leer), Name und IP "
           "(wie der alte Rechner), Kürzel des Verwalters mit neuem Passwort, <b>Sicherungsordner</b> (NAS bzw. "
           "zweites Ziel oder ein kopierter Sicherungsordner), <b>Sicherungskennwort</b>, optional ein "
           "<b>Zeitpunkt</b> und ob Zertifikate und Zugangsdatei übernommen werden (empfohlen). Schon auf der Seite "
           "zeigt der Assistent, welche Sicherung, welche Basissicherung und wie viele WAL-Dateien er nimmt.")
    i.liste("Voraussetzungen und Sicherungsordner prüfen (nur lesen).",
            "Leeren Server anlegen (wie <i>einrichten</i>, ohne Programmdaten: die kommen aus der Sicherung).",
            "Datenbank einspielen: ohne Zeitpunkt aus der neuesten guten Sicherung, mit Zeitpunkt aus der "
            "Basissicherung davor plus WAL-Archiv bis genau dahin; geprüft gegen die Prüfwerte, dann getauscht. "
            "Zugänge der Mitarbeiter kommen mit ihren Passwörtern zurück. Ein falsches Sicherungskennwort bricht ab, "
            "bevor die Datenbank geändert ist.",
            "Ablage auf den Stand der Sicherung, Zertifikate und Zugangsdatei aus der Sicherung (der Fingerabdruck "
            "bleibt, die Arbeitsplätze verbinden sich ohne neue Zugangsdatei), Sicherungskennwort wieder gesetzt.",
            "Netz, Dienst, Firewall, Freigabe, zweites Ziel und Aufgaben wie beim Einrichten; danach eine Sicherung "
            "des wiederhergestellten Stands mit Probe, Funktionstest wie ein Arbeitsplatz, Zustand.",
            nummeriert=True)
    i.text("Aus dem Sicherungsordner wird nur gelesen. Die Probe-Instanz beim Nachspielen läuft nur auf 127.0.0.1 an "
           "einem freien Port und wird danach gelöscht; dort meldet sich der Verwalter der Basissicherung ohne "
           "Passwort an (das Passwort des alten Rechners ist auf dem neuen unbekannt). Geprüft in der automatischen "
           "Prüfung (<i>test_server_wiederherstellen</i>): leerer Ordner, Zeitpunkt, Zeilen davor da und danach nicht, "
           "Fingerabdruck und Zugangsdatei gleich, Mitarbeiter-Login mit altem Passwort.")
    i.abschnitt("Datenbank auf einen Zeitpunkt (laufender Server)")
    i.text("Serververwaltung → Sicherungen → <i>Auf Zeitpunkt zurückholen …</i> prüft einen Zeitpunkt gegen das "
           "WAL-Archiv (an? Basissicherung davor?) und nennt den Befehl für den Server-Rechner zum Kopieren. Vom "
           "Arbeitsplatz aus wird nichts geändert: das Zurückholen ersetzt den Stand für alle und gehört an den "
           "Server-Rechner, wenn niemand arbeitet. Der jetzige Stand wird vorher gesichert.")
    i.code(f'%RL% zurueckholen --ordner {SERVER_ORDNER} --zeitpunkt "2026-12-30 11:55"')
    i.abschnitt("Standby-Server (nur beschrieben, nicht eingerichtet)")
    i.text("Ein zweiter, ständig mitlaufender Server (Streaming-Replikation) würde den Ausfall auf Minuten verkürzen, "
           "kostet aber einen zweiten Rechner, Pflege und eine Umschaltung, die geübt sein muss. Bei 10 bis 50 Plätzen "
           "mit Notbetrieb (14 Tage offline) und WAL-Archiv (höchstens 5 Minuten Verlust) ist er nicht nötig "
           "(Entscheidung E2 vom 25.12.2026). Soll er später kommen: zweiter Rechner mit gleicher PostgreSQL-Version, "
           "<i>pg_basebackup -R</i> vom Server, <i>primary_conninfo</i> mit eigenem Replikations-Login über TLS, "
           "Umschalten mit <i>pg_ctl promote</i> und neuem DNS-Eintrag; das Programm ändert sich dafür nicht.")
    i.abschnitt("Notfall: Server-Rechner defekt")
    i.liste("Neue VM nach Abschnitt 2 bis 4 vorbereiten, <b>mit gleicher IP und gleichem DNS-Namen</b>.",
            "Programm in derselben Version ablegen und <i>einrichten</i> wie in 5.4, oder mit dem Server-Setup (5.1).",
            "Direkt vom zweiten Ziel zurückholen (Befehl unten). Daten, Zugänge mit Passwörtern, Ablage und "
            "Zertifikate kommen zurück; nur der neu angelegte Administrator behält sein neues Passwort.",
            "Freigabe der Ablage anlegen, <i>ablage</i>, <i>sicherungsziel</i> und <i>aufgaben</i> neu eintragen.",
            "Die Arbeitsplätze verbinden sich mit der bisherigen Zugangsdatei. Nur bei anderem Namen/IP: mit "
            "<i>zugang</i> eine neue Zugangsdatei schreiben und überall einlesen.",
            nummeriert=True)
    i.code(f"%RL% zurueckholen --ordner {SERVER_ORDNER} --datei {NAS}\\server_….pgdump --mit-zertifikat")
    i.text("Während der Server ausfällt, arbeiten die Mitarbeiter im <i>Notbetrieb</i> mit dem letzten Spiegel "
           "ihres PCs weiter (Offline-Anmeldung 14 Tage). Ist der Server zurück, überträgt jeder seine Änderungen mit "
           "Konfliktprüfung (Kapitel Arbeitsplätze, Abschnitt Notbetrieb). Wurde der Server aus einer älteren "
           "Sicherung zurückgeholt, erscheinen am Server neuere Notbetriebs-Angebote als neu bzw. ersetzen nur "
           "unveränderte; nichts wird still überschrieben.")


def kapitel_betrieb(i):
    i.kapitel("Updates, laufender Betrieb und Überwachung")
    i.text("<b>Alle Arbeitsplätze arbeiten mit derselben Programmversion wie der Server.</b> Ein Arbeitsplatz mit "
           "anderer Version öffnet nur zum Ansehen, bei geändertem Datenbankaufbau gar nicht. Updates laufen deshalb "
           "immer in dieser Reihenfolge:")
    i.abschnitt("Server vom Arbeitsplatz aus aktualisieren (ab 0.9.576, empfohlen)")
    i.text("Ein Verwalter aktualisiert den Server ohne Fernzugriff auf den Server-Rechner: <i>Datei → "
           "Serververwaltung … → Status → Server aktualisieren …</i> und die Update-Datei "
           "<i>Rohrlaser-Update.rlupdate</i> wählen (USB-Stick, Netzlaufwerk). Der Arbeitsplatz prüft die Datei, "
           "zeigt Version, Signatur, Herausgeber, Erstellungsdatum, Komponente und Update-ID und legt sie mit "
           "SHA-256 in die Ablage am Server (<i>_Update</i>). Der Server-Dienst prüft alles am Server selbst noch "
           "einmal: Ablagepfad (nur <i>_Update\\*.rlupdate</i>, keine Verknüpfung, kein ..), SHA-256, Signatur, "
           "Produkt und Komponente, Pfade und Größen; er lehnt ältere Stände ab und nimmt den Auftrag nur von einem "
           "Login mit Verwalterrecht an (die Datenbank trägt den Login selbst ein). <b>Der Server lädt nichts aus dem "
           "Internet</b>; alte Aufträge der Art <i>online</i> lehnt er ab. Zwei Updates gleichzeitig verhindert eine "
           "Sperre (<i>_update\\server_update.sperre</i>, eine verwaiste Sperre gilt nach 6 Stunden als frei) und der "
           "offene Auftrag in der Datenbank. Dann:")
    i.liste("Pflichtsicherung mit Rücksicherungsprobe (Anlass <i>vor-update</i>).",
            "Pakete aus der Update-Datei auspacken und prüfen; Lebenszeichen und Anmeldeschutz des Dienstes laufen "
            "dabei weiter.",
            "Jede Programmdatei, die von der neuen Version abweicht, wird getauscht, egal wie viele Versionen "
            "dazwischen liegen; die alten Dateien bleiben bis zum nächsten Update in <i>_update\\alt</i>, bei einem "
            "Fehler kommt alles zurück. Seit 0.9.613 räumt das Update auch Reste gelöschter Programm-Module weg (z. B. "
            "nach einem von Hand über den alten Ordner entpackten Stand); sie führen nie in den Lesemodus.",
            "<i>_update\\Neustart.cmd</i> startet nach 5 Sekunden die Aufgabe <i>Rohrlaser-Server Dienst</i> neu, "
            "bei geänderten PostgreSQL-Dateien vorher den Dienst <i>Rohrlaser-Datenbank</i>. Verbundene "
            "Arbeitsplätze verlieren dabei kurz die Verbindung.",
            "Der Arbeitsplatz wartet, bis sich der Server mit der neuen Version meldet. Die Datenbank hebt danach "
            "wie unten ein Verwalter beim Start der neuen Version.", nummeriert=True)
    i.text("Jeder Versuch steht im Serverprotokoll (Art <i>update</i>) mit Update-ID, Version vorher und nachher, "
           "SHA-256, Signatur, Benutzer und Ergebnis, bei einem Fehler mit <i>alte Dateien zurückgestellt</i>. "
           "Grenze: Änderungen am Setup selbst (Aufgaben, Verknüpfungen, Dienst) brauchen weiter das Server-Setup. "
           "Voraussetzung: Server mindestens 0.9.576 (das erste Mal mit dem Setup).")
    i.abschnitt("Update direkt am Server-Rechner (USB-Stick, ohne Arbeitsplatz)")
    i.text("Derselbe Prüf- und Installationsweg wie oben, als Befehl am Server-Rechner (Eingabeaufforderung als "
           "Benutzer mit Schreibrecht im Server-Programmordner):")
    i.code(f"%RL% update --ordner {SERVER_ORDNER} --datei E:\\Rohrlaser-Update.rlupdate")
    i.liste("Prüft die Datei (Endung, Aufbau, Signatur, Komponente, Prüfsummen), sichert mit Probe, tauscht unter "
            "der Sperre, stellt bei einem Fehler alles zurück und startet Dienst bzw. Aufgabe über "
            "<i>_update\\Neustart.cmd</i> neu.",
            "Die Ausgabe nennt Version vorher und nachher, Update-ID, Sicherung und Ergebnis; dasselbe steht im "
            "Serverprotokoll (<i>lokal am Server</i>).",
            "Läuft schon ein Update, bricht der Befehl mit einer Meldung ab und ändert nichts.")
    i.abschnitt("Programm-Update am Server-Rechner (Setup)")
    i.liste(f"<i>%RL% sichern --ordner {SERVER_ORDNER} --anlass vor_Update</i> (oder der Assistent mit der Art "
            "<i>Update</i>, er sichert selbst).",
            "Server-Dienst beenden (Aufgabenplanung), Programm am Server-Rechner aktualisieren.",
            "An einem <b>Verwalter-Arbeitsplatz</b> die neue Version starten: das Programm fragt <i>Server "
            "umstellen</i> und hebt die Pflichtversion.",
            "Server-Dienst am Server neu starten.",
            "Alle Arbeitsplätze aktualisieren.", nummeriert=True)
    i.abschnitt("Pflichtsicherung, Protokoll und Rückweg")
    i.liste(f"<b>Nie ohne Sicherung</b>: bevor das Programm die Datenbank hebt, muss eine gute Sicherung mit "
            f"Rücksicherungsprobe da sein, die höchstens {su.FRISCH_MIN} Minuten alt ist. Sonst beauftragt es den "
            f"Server-Dienst (Anlass <i>{su.ANLASS}</i>) und wartet bis zu {su.WARTEN_S // 60} Minuten. Ohne gute "
            "Sicherung wird nicht gehoben: der Server bleibt auf der alten Version, die Meldung nennt den Befehl für "
            "die Sicherung von Hand.",
            "Nur Verwalter heben. Mitarbeiter mit neuerer Version arbeiten bis dahin nur zum Ansehen.",
            "<b>Protokoll</b>: Sicherung, Beginn und Ende (Version und Schema vorher/nachher, Dauer) oder Abbruch "
            "stehen im Serverprotokoll (Serververwaltung → Protokolle → Server, Art <i>update</i>). Bricht die "
            "Datenpflege ab, bleibt der Server als alte Version eingetragen; der nächste Start eines Verwalters "
            "macht sie fertig, oder der Rückweg unten holt den Stand davor.",
            f"<b>Rückweg</b>: <i>%RL% rollback --ordner {SERVER_ORDNER}</i> am Server-Rechner. Der jetzige Stand wird "
            "noch gesichert (Anlass <i>vor-rollback</i>, damit auch der Rückweg umkehrbar ist), dann kommt die letzte "
            "gute Sicherung vor dem Update zurück (Datenbank und Ablage). Eine bestimmte Sicherung: <i>--datei "
            "PFAD</i>. Danach die Arbeitsplätze im Update-Center auf die vorige Version zurückstellen.",
            "Arbeit, die nach dem Update gespeichert wurde, ist nach dem Rückweg nur noch in der Sicherung "
            "<i>vor-rollback</i>. Deshalb den Rückweg gleich entscheiden, nicht erst nach Tagen.")
    i.text("<b>Woher kommt das Update?</b> Nur über eine Update-Datei (<i>.rlupdate</i>, z. B. per USB) oder einen "
           "Update-Ordner im Firmennetz (die ausgepackte Datei, Update-Center). Das Programm sucht nie selbst im "
           "Internet. Jede Datei ist signiert und wird vor dem Einspielen geprüft (Signatur, Produkt, Komponente, "
           "SHA-256); ein Rückschritt auf eine ältere Version ist nicht möglich, eine Option „Signatur ignorieren“ gibt "
           "es nicht. Gesperrte Lizenzen erfährt ein Rechner über die Sperrliste in der Update-Datei.")
    i.abschnitt("Signatur und Schlüsselrotation")
    i.liste("Die Update-Datei enthält die Dateiliste <i>Update.json</i> (Manifest mit Produkt, Komponente, Version, "
            "Update-ID, Herausgeber, Erstellungszeit und SHA-256 jeder Datei) und ihre Ed25519-Signatur "
            "<i>Update.json.sig</i> mit der Schlüssel-ID. Kalkulation/Server und Auslastung signieren mit "
            "getrennten Kontexten; eine Datei der einen Komponente gilt nie für die andere.",
            "Im Programm steht nur der <b>öffentliche</b> Schlüssel (<i>update_schluessel.py</i>). Der private "
            "Schlüssel liegt nur beim Herausgeber (geschützte Build-Umgebung), nie im Programm, Repository oder Setup.",
            "<b>Rotation</b>: neuen Schlüssel erzeugen (<i>werkzeuge/lizenz_werkzeug.py update-secret</i>), den "
            "öffentlichen Teil mit neuer ID zusätzlich in <i>update_schluessel.py</i> eintragen und diese Version "
            "noch mit dem alten Schlüssel signiert verteilen. Ab der nächsten Version mit dem neuen Schlüssel "
            "signieren; den alten öffentlichen Schlüssel erst entfernen, wenn alle Plätze die Übergangsversion haben.",
            "Ist ein privater Schlüssel kompromittiert: Übergangsversion ohne den alten öffentlichen Schlüssel mit dem "
            "neuen signieren und an allen Plätzen und am Server einspielen.")
    i.abschnitt("Windows-Updates und Neustarts")
    i.liste(f"Im Wartungsfenster einspielen, nicht während der Sicherungen ({_zeiten()} Uhr).",
            "Beim Herunterfahren beendet sich PostgreSQL sauber. Nach dem Neustart starten Server und Server-Dienst "
            f"automatisch. Empfohlen: Datenbank als Windows-Dienst <i>{sd.DIENST_NAME}</i> (Assistent oder "
            f"<i>%RL% dienst --ordner {SERVER_ORDNER}</i>): Starttyp automatisch, Konto NetworkService, Windows "
            "startet ihn nach einem Absturz nach 5, 30 und 60 Sekunden neu. Starten und Stoppen mit den Befehlen "
            "<i>starten</i>/<i>stoppen</i> gehen dann über den Dienst.",
            "Arbeitsplätze verbinden sich selbst neu; Eingaben, die gerade nicht gespeichert werden konnten, werden "
            "gemerkt und nachgespeichert. Seit 0.9.829 stehen sie zusätzlich als Datei <i>Daten\\ausstehende_eingaben.json"
            "</i> am Arbeitsplatz (Format 1: je Vorgang UUID, Zeit in UTC, Kürzel, Platz, Art feld/position/angebot, "
            "Tabelle, Zeile, Feld, Wert, gelesene Version, angezeigter Wert) und überstehen Absturz und Neustart. "
            "Steht der Wert schon in der Datenbank, zählt der Vorgang als erledigt (genau einmal). Verworfene "
            "Vorgänge mit Grund in <i>verworfene_eingaben.jsonl</i>; eine unlesbare Datei wird als <i>.defekt-…</i> "
            "beiseitegelegt.")
    i.abschnitt("PostgreSQL-Versionen (seit 0.9.836)")
    i.text("<b>Kleine Versionen</b> (16.x, Fehler- und Sicherheitskorrekturen) kommen mit dem Server-Update: die "
           "Update-Datei bringt die Programme in <i>pgsql\\bin</i> mit, der Datenordner bleibt unverändert. Wirksam "
           "wird die neue Version mit dem nächsten Neustart des Servers. Die Serververwaltung (Status) und der "
           "Serverbericht zeigen die laufende Version; sind die Programme neuer, steht dort „Neustart des Servers "
           "ausstehend“. Am Server: <i>%RL% hauptversion</i> zeigt laufend, Programme und Datenordner.")
    i.text("<b>Hauptversion</b> (16 → 17): vorbereitet, aber nicht eingeschaltet. Erst ein Update, das PostgreSQL 17 "
           "mitbringt, schaltet sie ein (Entscheidung Patrick). Bis dahin kann die IT den Weg prüfen, ohne etwas zu "
           "ändern:")
    i.code(f"%RL% hauptversion --ordner {SERVER_ORDNER} --neu-bin \"C:\\Program Files\\PostgreSQL\\17\\bin\"")
    i.liste("Pflichtsicherung mit Rücksicherungsprobe; ohne gute Sicherung kein Wechsel.",
            f"Neuer Datenordner <i>{spv.NEU}</i> (initdb wie beim Einrichten), Server kurz angehalten, "
            "<i>pg_upgrade --check</i>, dann pg_upgrade im Kopiermodus: der alte Datenordner bleibt unberührt.",
            "Probe: der neue Ordner startet an einem freien Port nur auf 127.0.0.1, alle Tabellen mit Anzahl und "
            "Prüfsumme wie vorher. Danach läuft der Server wieder mit der alten Version weiter (Dauer: einige "
            "Minuten Stillstand, je nach Größe).",
            f"Umstellen (<i>--umstellen</i>) geht erst, wenn die Programme des Servers die neue Version haben; der "
            f"alte Ordner wird zu <i>pg-16{spv.ALT_ENDUNG}</i> (Rückweg: <i>%RL% hauptversion --zurueck --alt-bin "
            "…</i>, Stand beim Wechsel; Änderungen danach nur aus Sicherung/WAL des neuen Ordners).",
            nummeriert=True)
    i.text("Der Weg wird in der automatischen Prüfung durchlaufen (<i>test_server_pg_version</i>: 16 → 17, falls "
           "PostgreSQL 17 dort installiert ist, sonst 16 → 16 mit demselben Ablauf).")
    i.abschnitt("Überwachung")
    i.tabelle(["Was", "Wie", "Schwelle / Hinweis"], [
        ["Server läuft", f"%RL% status oder Port-Check TCP {sb.PORT}", "Alarm, wenn nicht erreichbar"],
        ["Letzte Sicherung", "Programm: Daten und Sicherung → Datenbank … oder %RL% sicherungen",
         f"Warnung ab {ss.WARNEN_H} Stunden"],
        ["Freier Plattenplatz D:", "Monitoring der VM, Server-Ampel", "Warnung unter 20 % (Ampel: gelb unter 10 %, "
         "rot unter 5 %)"],
        ["CPU / RAM der VM", "Monitoring der VM", "dauerhaft über 80 %: VM vergrößern"],
        ["Geplante Aufgaben", "Windows-Aufgabenplanung, letztes Ergebnis", "Ergebnis ungleich 0 prüfen"],
        ["Sicherung + zweites Ziel", f"Ereignisprotokoll Anwendung, Quelle {ss.EREIGNIS_QUELLE}",
         "ID 201 = Fehler: Alarm; keine ID 200 seit 24 h: Alarm"],
        ["Server-Dienst", "Programm: Daten und Sicherung → Datenbank … („Server-Dienst bereit“)",
         f"meldet sich alle {sr.LEBENSZEICHEN_S} s; fehlt er, gehen Server-Update und Übernahme nicht"],
        ["Systemwerte, Anmeldungen", "%RL% status (CPU, RAM, Platte, Laufzeit, angemeldete Benutzer)",
         f"Lebenszeichen alle {sd.LEBENSZEICHEN_S} s; älter als {3 * sd.LEBENSZEICHEN_S} s: Dienst prüfen"],
        ["Anmeldeschutz", "%RL% schutz, Serverprotokoll", "viele Sperren einer Adresse: Herkunft klären"],
        ["Server-Ampel (seit 0.9.831)", f"Ereignisprotokoll Anwendung, Quelle {ss.EREIGNIS_QUELLE}, IDs "
         f"{min(samp.EREIGNIS.values())}-{max(samp.EREIGNIS.values()) + 1}",
         "Warnung = gelb, Fehler = rot (Tabelle unten); ID 400 = behoben"],
    ], [24, 40, 36])
    i.abschnitt("Server-Ampel und Ereignis-Nummern (seit 0.9.831)")
    i.text("Jeder Arbeitsplatz zeigt rechts in der Statusleiste eine Ampel <i>● Server</i>. Mitarbeiter sehen nur "
           "die Farbe und einen Satz; Verwalter sehen im Tooltip die Befunde und per Klick den Weg zur Lösung "
           "(dasselbe oben im Reiter Status der Serververwaltung). Die Werte kommen aus dem Lebenszeichen des "
           "Server-Dienstes; der Puls liest sie höchstens einmal je Minute. Ist der Server vom Arbeitsplatz aus "
           "nicht erreichbar, ist die Ampel rot.")
    i.text(f"Der Server-Dienst schreibt jeden Befund <b>einmal</b> ins Windows-Ereignisprotokoll des Server-Rechners "
           f"(Anwendung, Quelle <i>{ss.EREIGNIS_QUELLE}</i>), wird er schlimmer (gelb → rot) noch einmal, und "
           f"einen Eintrag ID {samp.EREIGNIS_BEHOBEN}, sobald er weg ist. So sieht die IT die Warnungen mit ihrem "
           "vorhandenen Monitoring. Der Server baut dafür keine Verbindung nach außen auf und schickt keine Mails. "
           "Es wird nie etwas automatisch gelöscht.")
    i.tabelle(["Befund", "Gelb (Warnung)", "Rot (Fehler)"], [
        ["Freier Platz am Laufwerk des Server-Ordners",
         f"unter {samp.PLATTE_GELB:.0%}: ID {samp.EREIGNIS['platte']}".replace("%", " %"),
         f"unter {samp.PLATTE_ROT:.0%}: ID {samp.EREIGNIS['platte'] + 1}; Text nennt, was belegt (Sicherungen, "
         "WAL-Archiv, Ablage, Protokolle, Datenbank)".replace("%", " %")],
        ["Letzte gute Sicherung", f"älter als {samp.SICHERUNG_GELB_H} h oder Probe misslungen: ID "
         f"{samp.EREIGNIS['sicherung']}", f"älter als {samp.SICHERUNG_ROT_H} h oder keine: ID "
         f"{samp.EREIGNIS['sicherung'] + 1}"],
        ["Zertifikate", f"läuft in unter {samp.ZERTIFIKAT_GELB_TAGE} Tagen ab oder fehlerhaft: ID "
         f"{samp.EREIGNIS['zertifikat']}", "–"],
        ["WAL-Archiv", f"hängt oder Rückstau: ID {samp.EREIGNIS['wal']}", "–"],
        ["Server-Dienst still", f"keine Meldung seit {samp.DIENST_STILL_S} s (nur in der Ampel; der Dienst kann "
         "sich nicht selbst melden: Aufgabenplanung überwachen)", "–"],
        ["Server nicht erreichbar", "–", "nur am Arbeitsplatz (Ampel rot); Port-Check siehe oben"],
    ], [28, 36, 36])
    i.text("Im Programm zeigt <i>Daten und Sicherung → Datenbank …</i> außerdem die PostgreSQL-Version, die Größe der Datenbank, "
           "die Verbindungen, wartende Sperren, Abfragen über 5 Sekunden und die letzten langsamen Abfragen. Das "
           "Fenster <i>Kollegen am Server</i> zeigt, wer mit welcher Version an welchem Arbeitsplatz angemeldet ist.")
    i.abschnitt("Regelmäßige Aufgaben der IT")
    i.haken("Wöchentlich: Ereignisprotokoll (Quelle Rohrlaser-Server) und freien Platz auf dem NAS prüfen",
            "Monatlich: freier Plattenplatz, Windows-Updates",
            "Nach Änderungen an der VM oder neuer Hardware: Lasttest wiederholen",
            "Jährlich: Wiederherstellung auf einer Test-VM üben (Abschnitt 7.4)",
            "Bei Mitarbeiterwechsel: Zugang im Programm sperren")


def kapitel_stoerungen(i):
    i.kapitel("Störungen und Lösungen")
    i.tabelle(["Meldung / Beobachtung", "Ursache", "Was tun"], [
        ["Arbeitsplatz: Server nicht erreichbar", "Server aus, Aufgabe nicht gestartet, Firewall, falsche Adresse",
         f"%RL% status; Aufgabenplanung prüfen; Test-NetConnection {SERVERNAME} -Port {sb.PORT}"],
        ["Server-Code passt nicht", "anderer Rechner antwortet oder Server neu eingerichtet",
         "nicht verbinden; Adresse prüfen; bei Neueinrichtung neue Zugangsdatei verteilen"],
        ["Adresse steht nicht im Zertifikat", "Arbeitsplatz nutzt einen Namen/eine IP, die beim Einrichten fehlte",
         "%RL% zertifikate --ordner … --adresse NAME (gleicher Schlüssel, nichts an den Arbeitsplätzen)"],
        ["Zertifikat des Servers abgelaufen", "Serverzertifikat älter als seine Laufzeit (Warnung kam 90 Tage vorher)",
         "%RL% zertifikate --ordner … --erneuern (gleiche Zertifizierungsstelle, Arbeitsplätze unverändert)"],
        ["Zertifikat passt nicht (andere Zertifizierungsstelle)", "Server neu eingerichtet oder fremder Rechner",
         "nicht verbinden; ist der Server neu: neue Zugangsdatei und neuen Server-Code verteilen"],
        ["Zertifikat des Servers fehlt", "Datei server_ca.pem am Arbeitsplatz gelöscht",
         "Zugangsdatei neu einlesen (Daten und Sicherung → Datenbank … → Mit dem Server verbinden …)"],
        ["Nur ansehen wegen Programmversion", "Arbeitsplatz hat eine andere Version als der Server",
         "Arbeitsplatz auf die Serverversion aktualisieren (8.1)"],
        ["Ablage nicht erreichbar", "Freigabe, NTFS-Rechte oder Pfad",
         "Freigabe im Explorer öffnen; Gruppe prüfen; Pfad unter Mein Arbeitsplatz am Server"],
        ["PostgreSQL startet nicht", "Virenscanner sperrt Dateien, Platte voll, Rechte am Ordner pg",
         "Ausnahmen (3.4) prüfen, Platz schaffen, Dienstkonto Vollzugriff auf den Server-Ordner"],
        ["Assistent Schritt Aufgabenplanung: „Der Benutzername oder das Kennwort ist falsch“",
         "Microsoft-Konto mit PIN statt Passwort, „nur Windows Hello“ eingeschaltet, falsches Konto",
         "Passwort des Microsoft-Kontos (nicht PIN); Windows Hello-only aus und einmal mit Passwort anmelden; "
         "Konto MicrosoftAccount\\<E-Mail>; „Wiederholen“ fragt neu ab; Test-PC: „Aufgaben nur bei Anmeldung“"],
        ["Befehl „Server …“ zeigt nichts an", "Fensterprogramm ohne Konsole (vor 0.9.574)",
         "ab 0.9.574 steht jede Ausgabe zusätzlich in %TEMP%\\Rohrlaser-Server-Befehl.txt; Server.cmd zeigt sie bei "
         "einem Fehler an"],
        ["„Server läuft nicht“ bei status, sichern oder lasttest endet mit Fehler, obwohl der Dienst läuft",
         "vor 0.9.579: pg_ctl status konnte den Ordner pg ohne erhöhte Rechte nicht lesen (Rechte nach S-01)",
         "ab 0.9.579 zählt der Dienststatus bzw. der Port; vorher Eingabeaufforderung als Administrator"],
        ["„Keine Berechtigung am Server: Datenbankstruktur ändern … dürfen nur Verwalter“",
         "eigene Verbindung oder Werkzeug eines Mitarbeiters ohne Verwalterrecht ändert Tabellen oder Trigger",
         "gewollt (Schutz der Rechte); Strukturänderungen nur als Verwalter"],
        ["Auftrag „Auftrag abgelehnt: … nicht in der Ablage“",
         "Auftrag mit Dateien außerhalb der Ablage (nicht vom Programm gestellt)",
         "Auftrag im Programm neu stellen; im Serverprotokoll nachsehen, wer ihn gestellt hat"],
        ["Aufgabe „Rohrlaser-Server Rechner“ meldet „--server rechnen wird nicht mehr unterstützt“",
         "Einrichtung bis 0.9.612: die alte Aufgabe startet jetzt nur noch den Server-Dienst (ohne Rechnen)",
         "Einrichtungs-Assistent → Aufgabenplanung erneuern: legt „Rohrlaser-Server Dienst“ an und trägt die alte "
         "Aufgabe aus. Danach optional %RL% altlasten --ordner … (anzeigen) bzw. --loeschen (nach Sicherung)"],
        ["Sicherung vor „Daten importieren“: „permission denied for table server_zustand“",
         "Tabellen des Servers, die der Arbeitsplatz nicht lesen darf (vor 0.9.574)",
         "ab 0.9.574 lässt die Sicherung am Arbeitsplatz sie aus; der Server sichert sie selbst"],
        ["Server-Dienst: „Server-Tabellen fehlen noch“, Aufgabe Ergebnis 267011",
         "Server ohne Programmdaten (Einrichtung vor 0.9.574, noch kein Administrator im Programm); Aufgabe noch "
         "nie gelaufen (startet sonst erst beim Hochfahren)",
         "Assistent ab 0.9.574 erneut ausführen (legt die Programmdaten an, startet den Dienst) oder Programm "
         "einmal als Administrator starten; der Server-Dienst wartet bis dahin"],
        ["Server-Setup: „DeleteFile … Code 5, Zugriff verweigert“ (pgsql\\bin)",
         "Datenbank-Dienst hielt die Dateien offen (Setup vor 0.9.574)",
         "net stop \"Rohrlaser-Datenbank\", Setup wiederholen, danach net start \"Rohrlaser-Datenbank\"; ab "
         "0.9.574 macht das Setup das selbst"],
        ["Update: „Sicherung vor dem Update nicht gemacht“, danach Lesemodus",
         "Server-Dienst nahm den Auftrag nicht an (vor 0.9.578 half nur ein Neustart der Aufgabe)",
         "ab 0.9.578 sichert der Arbeitsplatz nach 2 Minuten selbst (Daten\\Sicherung, geprüft) und hebt dann; "
         "die Aufgabe „Rohrlaser-Server Dienst“ trotzdem prüfen bzw. neu starten"],
        ["Arbeitsplatz: „Unerwarteter Fehler … VerbindungWeg“ (vor 0.9.578)",
         "Datenbank-Dienst gestoppt oder Netz weg während einer Aktion",
         "ab 0.9.578 Meldung „Verbindung zum Server unterbrochen“ (Noch einmal / Weiter / Beenden); Dienst "
         "„Rohrlaser-Datenbank“ prüfen; das Programm verbindet sich von selbst neu"],
        ["Funktionstest: „Server-Ordner nicht abgesichert … für alle lesbar“",
         "Rechte des Server-Ordners von C:\\ geerbt (Einrichtung vor 0.9.578)",
         "Assistent mit Variante Update ausführen (Schritt Server-Ordner absichern) oder Rechte von Hand wie unter Laufwerke und Ordner"],
        [f"Sicherung älter als {ss.WARNEN_H} Stunden", "Aufgabe fehlgeschlagen, Passwort des Dienstkontos geändert",
         "Aufgabenplanung prüfen; bei neuem Passwort %RL% aufgaben erneut; %RL% sichern von Hand"],
        ["Zweites Ziel fehlgeschlagen (ID 201)", "NAS aus, voll, Freigabe oder Rechte des Dienstkontos",
         "NAS prüfen; %RL% sicherungsziel zeigt das Ziel; danach %RL% sichern von Hand"],
        ["Rücksicherungsprobe misslungen", "Sicherungslaufwerk voll oder defekt",
         "Platz prüfen, %RL% sichern wiederholen; bleibt es, Support-Bericht senden"],
        ["Server-Protokoll wächst schnell, viele Anmeldungen „Rohrlaser-Kalkulation (Wartung)“",
         "Server-Dienst baute vor 0.9.582 je Runde zwei neue Verbindungen auf (rund 1.400 je Stunde, 15 MB Protokoll "
         "am Tag)", "ab 0.9.582 hält er eine Verbindung und verbindet nur nach einem Abbruch neu; Server aktualisieren"],
        ["„Der Server-Dienst antwortet seit N min nicht“ während „Server aktualisieren“ (0 %)",
         "Server-Dienst vor 0.9.597 meldet sich während eines Auftrags (lange Messung) nicht", "warten; ab 0.9.597 "
         "meldet sich der Dienst weiter"],
        ["Server-Update: „läuft schon ein Update“", "zweites Update gleichzeitig oder verwaiste Sperre nach Absturz",
         "erstes Update abwarten; eine Sperre älter als 6 Stunden gilt als frei (<i>_update\\server_update.sperre</i>)"],
        ["Server-Update: „nur noch aus einer Update-Datei“", "Arbeitsplatz mit alter Version schickt einen "
         "Online-Auftrag", "Arbeitsplatz zuerst aktualisieren, dann die .rlupdate wählen"],
        ["Protokoll: „Verbindung nach außen abgewiesen“", "Programmteil wollte ins Internet oder Ziel im Firmennetz "
         "hat eine öffentliche Adresse", "Ziel prüfen; internes Netz in <i>Netz-intern.txt</i> eintragen"],
        ["Große STEP-Importe langsam", "Server-Dienst läuft nicht oder VM zu klein",
         "Rechner-Aufgabe starten; CPU-Last prüfen, ggf. mehr vCPU"],
        ["Angebot bleibt „bearbeitet von …“", "Arbeitsplatz abgestürzt",
         f"nach {sm.FRISCH_S} Sekunden frei; sonst Übernehmen … im Programm"],
        ["Anmeldung abgelehnt", "falsches Passwort oder Zugang gesperrt",
         "Verwalter setzt das Passwort neu oder entsperrt unter Benutzer und Rollen"],
        ["„Server lässt diese Anmeldung gerade nicht zu“", "Anmeldeschutz nach Fehlversuchen (Kürzel oder Adresse)",
         "warten (1 bis 60 min) oder %RL% schutz --entsperren KÜRZEL; Passwort prüfen"],
        ["„nicht im freigegebenen Netz des Servers“", "Arbeitsplatz in anderem VLAN/VPN",
         "%RL% netz --netz samenet <Netz des Platzes>; Firewall-Regel ebenso"],
        ["Programm schließt sich: vom Administrator abgemeldet", "Verwalter hat abgemeldet (Wartung)",
         "Programm neu starten und anmelden; bei Sperre Verwalter fragen"],
    ], [27, 33, 40])
    i.text("Für alles andere im Programm <i>Hilfe → Support-Paket erstellen …</i> und das Paket an Patrick senden.")


def kapitel_abnahme(i):
    i.kapitel("Abnahme-Checkliste und Befehlsreferenz")
    i.abschnitt("Abnahme")
    i.haken("VM nach Tabelle 2.1, Windows Server, SSD, feste IP und DNS-Name",
            "Dienstkonto angelegt, Passwort läuft nicht ab",
            "Virenscanner-Ausnahmen eingetragen",
            f"Firewall: {sb.PORT} und 445 nur aus dem Arbeitsplatz-Subnetz, sonst nichts eingehend",
            "Server-Lizenz aktiviert",
            "Server-Setup mit Assistent (oder einrichten von Hand) ausgeführt, Fingerabdruck in der IT-Dokumentation notiert",
            "Ablage freigegeben und mit ablage eingetragen",
            "aufgaben eingetragen; nach einem Neustart läuft der Server von selbst",
            "Mitarbeiter angelegt, Rechte geprüft",
            "Daten übernommen, vergleichen ohne Abweichung",
            "lasttest bestanden (95 % unter 1 Sekunde)",
            "sicherungsziel eingetragen; erste Sicherung mit erfolgreicher Probe, Kopie auf dem NAS vorhanden",
            "Ereignisprotokoll zeigt ID 200 (Quelle Rohrlaser-Server)",
            "Wiederherstellung einmal auf einer Test-VM vom NAS geübt (zurueckholen --mit-zertifikat)",
            "ein Arbeitsplatz verbunden, Angebot angelegt, an einem zweiten Arbeitsplatz sichtbar",
            "ein Angebot an zwei Plätzen gleichzeitig geöffnet: der zweite Platz sieht nur ansehen",
            "Sicherungskennwort gesetzt und im Tresor, Notfallkarte (Handbuch E) ausgefüllt neben dem Server",
            "WAL-Archiv an (<i>wal</i>), erste Basissicherung mit Probe am NAS",
            "Server-Ampel an einem Arbeitsplatz grün; Platte künstlich gefüllt: gelb und Ereignis 410",
            "Serverbericht erstellt (<i>bericht --anonym</i>) und an den Programm-Ansprechpartner gegeben",
            "Server wiederherstellen mit dem Assistenten einmal auf einer Test-VM geübt (mit Zeitpunkt)")
    i.abschnitt("Befehlsreferenz")
    i.text(f"Alle Befehle: <i>{EXE} --server &lt;befehl&gt; --ordner {SERVER_ORDNER} …</i>. Die Liste kommt direkt "
           "aus dem Programm.")
    zeilen = [[b.replace("--ordner ORDNER ", "").replace(" --ordner ORDNER", ""), t] for b, t in befehle()]
    i.tabelle(["Befehl", "Wofür"], zeilen, [40, 60])
    i.text("Ausführlich mit Bildern steht alles in der Bedienungsanleitung, Kapitel „Zentraler Server "
           "(Serverversion)“.")


def kapitel_client(i):
    i.kapitel("Arbeitsplatz in fünf Minuten")
    i.text("Dieser Teil richtet sich an die Person, die einen PC an den Server anbindet (IT oder Verwalter). Der "
           "Server läuft bereits (Handbuch A). Ein Arbeitsplatz braucht keine Windows-Adminrechte und keine "
           "Datenbank; bei eingeschaltetem Admin-Schutz der Kalkulation vorher <i>Als Admin freischalten …</i>.")
    i.abschnitt("Vorher klären")
    i.haken("Programm in <b>derselben Version</b> wie der Server (Server-Version steht im Fenster beim Verbinden)",
            f"PC im Firmennetz; TCP {sb.PORT} zum Server frei (Test: <i>Test-NetConnection {SERVERNAME} -Port "
            f"{sb.PORT}</i>)",
            "Kürzel und Passwort des Mitarbeiters (legt der Verwalter an)",
            "Server-Code des Servers (Anfang des Fingerabdrucks; steht am Server, in der Serververwaltung und in "
            "der IT-Dokumentation)")
    i.abschnitt("Verbinden")
    i.liste("Programm starten, <i>Daten und Sicherung → Datenbank … → Mit dem Server verbinden …</i>.",
            f"<b>Im Netz suchen</b>: der Server antwortet über UDP {sf.SUCH_PORT}. Antwortet nichts (anderes Netz, "
            f"VPN), Adresse eingeben (z. B. {SERVERNAME}) und <b>Prüfen</b>, oder die Zugangsdatei "
            "<i>Arbeitsplatz-Zugang.rlserver</i> wählen.",
            "<b>Server-Code eingeben</b>. Passt er nicht, verbindet das Programm nicht: IT fragen.",
            "Die Zeile <i>Version</i> sagt, ob die Programmversion passt.",
            "<b>Name dieses PCs</b> vergeben (z. B. BUERO-1). Er erscheint in der Serververwaltung.",
            "Kürzel und Passwort eingeben, <b>Verbinden</b>. Vorher prüft das Programm, ob der Server erreichbar ist.",
            "Programm neu starten. Die bisherigen Daten des PCs bleiben unverändert erhalten.",
            nummeriert=True)
    i.abschnitt("Update und Rückweg am Arbeitsplatz")
    i.liste("Nach einem Server-Update: <i>Hilfe → Update-Center …</i> auf die Version des Servers bringen. Bis dahin "
            "öffnet das Programm nur zum Ansehen.",
            "Rückweg nach einem Server-Rollback: im Update-Center <i>Vorige Version</i>.",
            "Zurück auf die lokalen Daten dieses PCs: <i>Daten und Sicherung → Datenbank … → Zurück zur lokalen Datenbank …</i>.")
    i.abschnitt("Typische Probleme am Arbeitsplatz")
    i.tabelle(["Beobachtung", "Was tun"], [
        ["Im Netz suchen findet nichts", f"anderes Netz/VPN oder UDP {sf.SUCH_PORT} gesperrt: Adresse eingeben und "
         "Prüfen, oder Zugangsdatei"],
        ["Prüfen: antwortet nicht", f"Server aus, Firewall am Server (TCP {sb.PORT}), falscher Name; IT fragen"],
        ["Server-Code passt nicht", "nicht verbinden, IT informieren (falscher Rechner antwortet)"],
        ["Adresse steht nicht im Zertifikat", "Verwalter ergänzt sie am Server (zertifikate --adresse)"],
        ["Nur ansehen wegen Programmversion", "Update-Center: auf die Version des Servers"],
        ["Anmeldung abgelehnt / gesperrt", "Passwort prüfen; Verwalter hebt die Sperre in der Serververwaltung auf"],
        ["Programm schließt sich: abgemeldet", "Verwalter hat abgemeldet (Wartung): neu starten und anmelden"],
    ], [40, 60])


def kapitel_verwaltung_alltag(i):
    i.kapitel("Administration im Alltag")
    i.text("Alles hier geht im Programm unter <i>Zusammenarbeit → Serververwaltung …</i> (nur Verwalter) oder am "
           f"Server-Rechner mit <i>%RL% &lt;befehl&gt; --ordner {SERVER_ORDNER}</i>. Die Reiter: Status, Benutzer, "
           "Sitzungen, Anmeldungen, Arbeitsplätze, Protokolle, Sicherungen; Stand alle 30 Sekunden.")
    i.tabelle(["Aufgabe", "Im Programm", "Am Server-Rechner"], [
        ["Neuer Mitarbeiter", "Zugangssystem: Benutzer und Rollen", "benutzer --kuerzel KÜRZEL --recht bearbeiten"],
        ["Mitarbeiter scheidet aus", "Benutzer sperren (Daten bleiben)", "benutzer --kuerzel KÜRZEL --sperren"],
        ["Passwort vergessen", "Verwalter setzt ein neues Passwort", "benutzer --kuerzel KÜRZEL (fragt Passwort)"],
        ["Mitarbeiter gesperrt (Fehlversuche)", "Serververwaltung → Benutzer → Sperre aufheben",
         "schutz --entsperren KÜRZEL"],
        ["Jemand muss raus (Wartung)", "Sitzungen → Abmelden mit Grund", "abmelden --kuerzel KÜRZEL --grund TEXT"],
        ["PC ersetzt oder umbenannt", "Arbeitsplätze → Umbenennen; alten PC Deaktivieren", "–"],
        ["Sofort sichern", "Sicherungen → Jetzt sichern (macht der Server-Dienst)", "sichern --anlass Hand"],
        ["Ist alles gesund?", "Status: Warnungen stehen rot oben", "status"],
        ["Wer war wann angemeldet?", "Anmeldungen (Filter je Kürzel)", "–"],
        ["Update einspielen", "Kapitel Updates; Verwalter startet die neue Version zuerst",
         "Assistent mit Art Update"],
    ], [26, 40, 34])
    i.hinweis("Mitarbeiter nie löschen, nur sperren: ihre Angebote, Verläufe und Protokolle bleiben so zuordenbar.")


def kapitel_diagnose(i):
    i.kapitel("Fehlersuche Schritt für Schritt")
    i.liste("<b>Status ansehen</b>: Serververwaltung → Status, oder am Server <i>%RL% status</i>. Läuft der "
            "Server-Dienst, ist die Sicherung frisch, ist Platz frei?",
            "<b>Protokolle</b>: Serververwaltung → Protokolle, Bereich <i>Fehler</i>, dann <i>Server</i> "
            "(Updates, Sicherungen, Abmeldungen) und <i>Datenbank</i> (Sperren, lange Abfragen).",
            f"<b>Windows-Ereignisprotokoll</b> am Server: Anwendung, Quelle <i>{ss.EREIGNIS_QUELLE}</i> (ID 200 gut, "
            "201 Fehler).",
            f"<b>Netz</b>: vom Arbeitsplatz <i>Test-NetConnection {SERVERNAME} -Port {sb.PORT}</i>; Serversuche "
            f"braucht UDP {sf.SUCH_PORT} im selben Netz.",
            f"<b>Dateien</b> im Server-Ordner: <i>pg_server.log</i> (seit 0.9.722 beim Start ab 10 MB "
            f"neu begonnen, die vorige bleibt als <i>pg_server.alt.log</i>) und <i>pg\\log</i> (PostgreSQL), "
            f"<i>{sa.PROTOKOLL}</i> (Assistent), <i>Sicherung</i> (Sicherungen mit Probe-Ergebnis).",
            "<b>Support-Paket</b>: im Programm <i>Hilfe → Support-Paket erstellen …</i> und an Patrick senden. Es "
            "enthält keine Passwörter.", nummeriert=True)
    i.abschnitt("Wo steht was")
    i.tabelle(["Was", "Wo"], [
        ["Programmfehler eines Arbeitsplatzes", "Daten\\Protokoll\\fehler.log am Arbeitsplatz, im Support-Paket"],
        ["Anmeldungen, Abmeldungen, Sperren", "Serververwaltung → Anmeldungen / Protokolle → Benutzer"],
        ["Updates und Rückwege", "Serververwaltung → Protokolle → Server (Art update, rollback)"],
        ["Sicherungen", "Serververwaltung → Sicherungen; %RL% sicherungen"],
        ["Einrichtung und Deinstallation", f"{SERVER_ORDNER}\\{sa.PROTOKOLL}; Protokolle → Installation"],
    ], [40, 60])


def kapitel_notfall(i):
    i.kapitel("Notfallhandbuch")
    i.hinweis("Ruhe bewahren: Jede Sicherung ist geprüft (Rücksicherungsprobe). Vor jedem Zurückholen sichert das "
              "Programm den jetzigen Stand noch einmal. Nichts geht verloren, was gesichert war.", warnung=True)
    i.abschnitt("Notfallkarte (eine Seite, neben den Server legen)")
    i.tabelle(["Schritt", "Was tun"], [
        ["1. Ruhe", "Uhrzeit notieren. Nichts löschen, nichts neu installieren, bevor klar ist, was fehlt."],
        ["2. Weiterarbeiten", "Ampel rot: Mitarbeiter nach 2 Minuten „Im Notbetrieb weiterarbeiten …“ (bis 14 Tage). "
                              "Eingaben gehen nicht verloren."],
        ["3. Ursache", "Server-Rechner an? Netz? Am Server: <i>%RL% status</i>, Windows-Ereignisprotokoll "
                       "(Quelle Rohrlaser, Nummern 400–441)."],
        ["4a. Daten falsch", "Serververwaltung → Sicherungen → Auf Zeitpunkt zurückholen … → Befehl am Server."],
        ["4b. Rechner defekt", "Neuer Rechner mit gleichem Namen/IP, Server-Setup, Assistent „Server "
                               "wiederherstellen“: NAS-Ordner, Sicherungskennwort (Tresor), ggf. Zeitpunkt."],
        ["4c. Update misslungen", f"<i>%RL% rollback --ordner {SERVER_ORDNER}</i>"],
        ["5. Zurück", "Mitarbeiter übertragen den Notbetrieb (Statusanzeige unten); der Verwalter entscheidet die "
                      "Notbetrieb-Listen (Serververwaltung → Status)."],
        ["6. Danach", "Serverbericht erstellen, Ablage prüfen, Sicherung mit Probe; Vorfall notieren."],
    ], [22, 78])
    i.abschnitt("Notfallblatt (ausfüllen und ausdrucken)")
    i.tabelle(["Angabe", "Eintrag"], [
        ["Server-Rechner (Name / IP)", ""], ["Fingerabdruck des Servers", ""], ["Server-Code", ""],
        ["Sicherungskennwort (im Tresor)", ""],
        ["Server-Ordner", ""], ["Zweites Sicherungsziel (NAS)", ""], ["Dienstkonto", ""],
        ["Verwalter (Kürzel, Passwort im Tresor)", ""], ["Ansprechpartner IT / Telefon", ""],
        ["Ansprechpartner Programm", "Patrick"],
    ], [45, 55])
    i.abschnitt("Was tun, wenn …")
    i.tabelle(["Lage", "Sofort", "Dann"], [
        ["Server-Rechner defekt", "Mitarbeiter: Im Notbetrieb arbeiten (Spiegel des PCs, 14 Tage)",
         "neue VM mit gleichem Namen/IP, Programm in gleicher Version, zurueckholen --mit-zertifikat vom NAS "
         "(Kapitel Sicherung)"],
        ["Daten versehentlich gelöscht oder falsch", "nichts weiter ändern; Uhrzeit notieren",
         "passende Sicherung wählen (sicherungen), zurueckholen --datei …; der jetzige Stand wird vorher gesichert"],
        ["Update misslungen", "Programm an den Arbeitsplätzen nicht weiter nutzen",
         f"rollback --ordner {SERVER_ORDNER}, dann Arbeitsplätze im Update-Center auf die vorige Version"],
        ["Verschlüsselungstrojaner / Einbruch", "Server und NAS vom Netz trennen",
         "neue VM, vom NAS (nur gesicherte, saubere Stände) zurueckholen --mit-zertifikat, danach alle Passwörter "
         "neu (benutzer --kuerzel …)"],
        ["Platte voll", "Status zeigt Warnung; alte Dateien außerhalb des Server-Ordners löschen",
         "Platte vergrößern; Sicherungen nie von Hand löschen, sondern --behalten nutzen"],
        ["Verwalter-Passwort vergessen", "am Server-Rechner anmelden",
         "benutzer --kuerzel KÜRZEL (neues Passwort) oder einen zweiten Verwalter nutzen"],
        ["Server nicht erreichbar, Ursache unklar", "Status am Server, Aufgabenplanung, Firewall",
         "Kapitel Fehlersuche; im Zweifel Server neu starten (Aufgabe startet ihn von selbst)"],
    ], [24, 30, 46])
    i.abschnitt("Üben")
    i.text("Einmal im Quartal auf einer Test-VM vom NAS zurückholen und ein Angebot öffnen. Erst ein geübter "
           "Rückweg ist ein sicherer Rückweg.")
    i.liste("Test-VM ohne Verbindung zum echten Server (eigenes Netz oder andere IP), damit sich kein Arbeitsplatz "
            "dorthin verbindet.",
            "Assistent „Server wiederherstellen“ mit dem NAS-Ordner; einmal ohne, einmal mit Zeitpunkt (z. B. gestern "
            "11:00).",
            "Mit einem Arbeitsplatz-Programm anmelden (Zugangsdatei des echten Servers, Adresse der Test-VM in der "
            "hosts-Datei), ein Angebot öffnen, Serverbericht erstellen.",
            "Dauer und Auffälligkeiten ins Notfallblatt; Test-VM danach löschen.",
            nummeriert=True)


def kapitel_deinstallation(i):
    i.kapitel("Deinstallation")
    i.liste("Windows: <i>Apps → NexTube Server → Deinstallieren</i>. Das Setup sichert zuerst und trägt dann "
            f"{se.befehle_text()} aus.",
            "<b>Die Daten bleiben</b> im Server-Ordner. Ein neuer Assistent auf denselben Ordner macht dort weiter.",
            "Löschen nur am Server-Rechner, mit Bestätigung und einer Kopie der Sicherung außerhalb des "
            f"Server-Ordners: <i>%RL% deinstallieren --ordner {SERVER_ORDNER} --pfad \\\\NAS\\Archiv --daten-loeschen "
            f"--bestaetigung \"{se.BESTAETIGUNG}\"</i>. Die Sicherungen bleiben auch dann.")


KAPITEL = [kapitel_ueberblick, kapitel_voraussetzungen, kapitel_vorbereitung, kapitel_netzwerk, kapitel_einrichtung,
           kapitel_arbeitsplaetze, kapitel_sicherung, kapitel_betrieb, kapitel_verwaltung_alltag, kapitel_stoerungen,
           kapitel_diagnose, kapitel_notfall, kapitel_abnahme]

# Serverversion professionell ausbauen, Paket E (29.11.2026): fünf Handbücher für je eine Zielgruppe
HANDBUECHER = [
    ("A_Server-Installation", "Handbuch A: Server-Installation", "Server vorbereiten, einrichten, abnehmen",
     "Dieses Handbuch führt die IT durch Vorbereitung, Einrichtung und Abnahme des zentralen Servers.",
     [kapitel_ueberblick, kapitel_voraussetzungen, kapitel_vorbereitung, kapitel_netzwerk, kapitel_einrichtung,
      kapitel_deinstallation, kapitel_abnahme]),
    ("B_Client-Installation", "Handbuch B: Arbeitsplatz anbinden", "Arbeitsplätze mit dem Server verbinden",
     "Dieses Handbuch beschreibt, wie ein Arbeitsplatz an den zentralen Server kommt und Daten übernimmt.",
     [kapitel_client, kapitel_arbeitsplaetze]),
    ("C_Administration", "Handbuch C: Administration", "Benutzer, Arbeitsplätze, Updates und Sicherungen",
     "Dieses Handbuch richtet sich an die Verwalter im Programm und die IT im laufenden Betrieb.",
     [kapitel_verwaltung_alltag, kapitel_betrieb, kapitel_sicherung, kapitel_netzwerk]),
    ("D_Fehlersuche", "Handbuch D: Fehlersuche", "Störungen erkennen und beheben",
     "Dieses Handbuch hilft, Störungen am Server und an den Arbeitsplätzen schnell einzugrenzen.",
     [kapitel_diagnose, kapitel_stoerungen, kapitel_client]),
    ("E_Notfallhandbuch", "Handbuch E: Notfall", "Ausfall, Datenverlust, misslungenes Update",
     "Dieses Handbuch gehört ausgedruckt neben den Server: was im Notfall in welcher Reihenfolge zu tun ist.",
     [kapitel_notfall, kapitel_sicherung]),
]


def alle_erzeugen(ordner):
    """IT-Handbuch (alles) und die Handbücher A–E. Ergebnis: Liste der Pfade."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    pfade = [erzeugen(ordner / "IT-Handbuch_Server.pdf")]
    for datei, titel, unter, vorwort, kapitel in HANDBUECHER:
        pfade.append(erzeugen(ordner / f"Server-Handbuch_{datei}.pdf", kapitel, titel, unter, vorwort + " Verweise "
                              "wie „Abschnitt 4.1“ meinen das vollständige IT-Handbuch."))
    return pfade



VORWORT = ("Dieses Handbuch beschreibt alle Voraussetzungen und Schritte, um den zentralen Server der "
           f"{NAME} im Firmennetz einzurichten und zu betreiben. Es richtet sich an die IT im Unternehmen.")


def erzeugen(ziel, kapitel=None, titel=TITEL, untertitel=UNTERTITEL, vorwort=VORWORT):
    i = Inhalt()
    inhalt = TableOfContents()
    inhalt.levelStyles = [INHALT1, INHALT2]
    vorne = [Spacer(1, 80 * mm), Paragraph(
        vorwort + " Namen, Adressen und Pfade (z. B. " + SERVERNAME + ", " + SERVER_IP + ", " + SERVER_ORDNER
        + ") sind Beispiele und werden durch die eigenen ersetzt.", TEXT),
        Spacer(1, 4), Paragraph("Alle technischen Werte in diesem Handbuch stammen direkt aus der Programmversion "
                                f"{VERSION}. Mit jeder neuen Version entsteht das Handbuch neu.", KLEIN),
        PageBreak(), Paragraph("Inhalt", H1), inhalt]
    from reportlab.platypus.doctemplate import NextPageTemplate
    vorne.insert(0, NextPageTemplate("normal"))
    for k in (kapitel or KAPITEL):
        k(i)
    doc = Handbuch(ziel, titel, untertitel)
    doc.multiBuild(vorne + [PageBreak()] + i.teile)
    return Path(ziel)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--ziel", default=str(HIER / "IT-Handbuch_Server.pdf"))
    p.add_argument("--alle", metavar="ORDNER", help="IT-Handbuch und die Handbücher A–E in diesen Ordner")
    a = p.parse_args(argv)
    for ziel in (alle_erzeugen(a.alle) if a.alle else [erzeugen(a.ziel)]):
        print(f"{ziel} geschrieben ({ziel.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
