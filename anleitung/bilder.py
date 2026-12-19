"""Bildschirmfotos für die Bedienungsanleitung, aus dem echten Programm mit Beispieldaten.

Das Programm läuft unsichtbar (QT_QPA_PLATFORM=offscreen), startet mit den Beispiel-Stammdaten,
bekommt
ein realistisches Angebot (Maschinengestell aus der Abnahme), wird bedient wie von Hand und
fotografiert Fenster, Reiter und Dialoge. Wichtige Bedienelemente bekommen rote Nummern, die der Text
der Anleitung aufgreift. Die PDF-Ausgaben des Programms werden als Seitenbilder eingebunden.

Aufruf: python anleitung/bilder.py ZIELORDNER   (schreibt PNG-Dateien und bilder.json)
"""
import datetime
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")      # doppelte Auflösung, damit der Druck scharf wird

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
sys.path.insert(0, str(WURZEL / "programm"))
sys.path.insert(0, str(WURZEL / "tools"))
sys.path.insert(0, str(WURZEL / "tests"))

from PySide6.QtCore import QLocale, QPoint, QRect, QRectF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPen  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QAbstractItemView, QApplication, QDialog, QPushButton  # noqa: E402

from abnahme_angebote import ANGEBOTE  # noqa: E402

STEP = sorted((WURZEL / "tests" / "step").glob("*.step"))
BAUGRUPPE = WURZEL / "tests" / "step_satz" / "T08_Gestell_Baugruppe.step"
SENKUNG = WURZEL / "tests" / "step_konturen" / "K04_RE60x40x3_Senkung_Flowdrill.step"
ANBAU = WURZEL / "tests" / "step_anbau" / "A11_RE60x40x3_Kopfplatte_Mutter_Ecke.step"
ROT = QColor("#D0021B")

FIRMA = ("Muster Rohrlaser GmbH", "Industriestraße 12", "12345 Musterstadt", "Tel. 01234 5678-0 · info@muster-rohrlaser.example")


class Fotograf:
    def __init__(self, ziel):
        self.ziel = Path(ziel)
        self.ziel.mkdir(parents=True, exist_ok=True)
        self.bilder = {}

    def foto(self, name, wurzel, marken=(), ausschnitt=None):
        """wurzel fotografieren; marken = [(Widget oder (Widget, QRect im Widget), Nummer)];
        ausschnitt = QRect in Koordinaten von wurzel (nur diesen Teil speichern)."""
        QApplication.processEvents()
        if os.environ.get("RL_TEXTE_PRUEFEN"):         # abgeschnittene Texte je Bild sammeln (Plan 06.11.2026 E1)
            from rohrlaser.texte_pruefen import abgeschnitten
            self.texte = getattr(self, "texte", {})
            self.texte[name] = [str(x) for x in abgeschnitten(wurzel)]
            (self.ziel / "texte.json").write_text(json.dumps(self.texte, ensure_ascii=False, indent=1), encoding="utf-8")
        bild = wurzel.grab()
        dpr = bild.devicePixelRatio()
        p = QPainter(bild)
        p.setRenderHint(QPainter.Antialiasing)
        for ziel, nr in marken:
            w, r = ziel if isinstance(ziel, tuple) else (ziel, None)
            if r is None and hasattr(w, "ort"):         # Zelle der STEP-Prüfliste (S3): kein eigenes Fenster
                w, r = w.ort()
            r = QRect(r) if r is not None else w.rect()
            r.moveTopLeft(w.mapTo(wurzel, r.topLeft()))
            eltern = w.parentWidget()
            while eltern is not None and eltern is not wurzel:      # in einem Rollbereich nur den sichtbaren Teil
                r = r.intersected(QRect(eltern.mapTo(wurzel, QPoint(0, 0)), eltern.size()))
                eltern = eltern.parentWidget()
            r = r.adjusted(-2, -2, 2, 2)
            p.setPen(QPen(ROT, 2.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r), 4, 4)
            d = 20
            mitte = QPoint(r.left() + 2, r.top() + 2)
            kreis = QRectF(mitte.x() - d / 2, mitte.y() - d / 2, d, d)
            p.setPen(QPen(QColor("white"), 1.5))
            p.setBrush(ROT)
            p.drawEllipse(kreis)
            f = QFont(QApplication.font())
            f.setBold(True)
            f.setPointSizeF(8.5)
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(kreis, Qt.AlignCenter, str(nr))
        p.end()
        if ausschnitt is not None:
            bild = bild.copy(QRect(int(ausschnitt.x() * dpr), int(ausschnitt.y() * dpr),
                                   int(ausschnitt.width() * dpr), int(ausschnitt.height() * dpr)))
        datei = self.ziel / f"{name}.png"
        bild.save(str(datei))
        self.bilder[name] = dict(datei=datei.name, breite=bild.width(), hoehe=bild.height())
        return datei


def tab_rect(reiter, text):
    if hasattr(reiter, "eintrag_rect"):  # Einstellungen: Navigation links
        return reiter.eintrag_rect(text)
    if hasattr(reiter, "ort"):          # Angebot: auch Unterreiter (z. B. Stangenbild im Schnittplan)
        r, i = reiter.ort(text)
        return (r.tabBar(), r.tabBar().tabRect(i))
    leiste = reiter.tabBar()
    for i in range(reiter.count()):
        if reiter.tabText(i) == text:
            return (leiste, leiste.tabRect(i))
    raise KeyError(text)


def knopf(wurzel, text):
    for b in wurzel.findChildren(QAbstractButton):
        if b.text() == text:
            return b
    raise KeyError(text)


def angebot_anlegen(db, vorlage, nummer, kunde, kundennr, bemerkung, saetze=None):
    """Angebot aus einer Vorlage der Abnahme anlegen; saetze = Anzahl Gestelle (Spalte Satz, Stück je Satz)."""
    a = db.angebot_neu(dict(nummer=nummer, kunde=kunde, kundennr=kundennr, maschine=vorlage["maschine"],
                            stange=vorlage["stange"], bemerkung=bemerkung, datum="2026-10-19"))
    for p in vorlage["positionen"]:
        werte = dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"], profil_id=p["profil"],
                     werkstoff_id=p["werkstoff"], laenge=p["laenge"], stueck=p["stueck"])
        for f in ("schneidweg", "einstiche", "a_gerade", "b_gerade", "stange"):
            if p.get(f) is not None:
                werte[f] = p[f]
        if saetze:
            werte.update(satz="MG 2000", je_satz=p["stueck"] // saetze)
        db.position_neu(a, werte)
    return a


def mit_dialog(aktion, foto, name, antwort):
    """aktion() öffnet einen modalen Dialog; der wird fotografiert und mit antwort(dialog) geschlossen."""
    def knipsen():
        d = QApplication.activeModalWidget()
        if d is None:
            QTimer.singleShot(50, knipsen)
            return
        foto.foto(name, d)
        antwort(d)
    QTimer.singleShot(100, knipsen)
    return aktion()


def ja(d):
    for b in d.findChildren(QPushButton):
        if b.text().replace("&", "") in ("Yes", "Ja", "OK"):
            b.click()
            return
    d.accept()


def reiter_waehlen(s, text):
    if hasattr(s.reiter, "waehlen"):
        s.reiter.waehlen(text)
        QApplication.processEvents()
        return
    for i in range(s.reiter.count()):
        if s.reiter.tabText(i) == text:
            s.reiter.setCurrentIndex(i)
            QApplication.processEvents()
            return
    raise KeyError(text)


def kunden_bilder(f, db, foto):
    from rohrlaser import kunden_daten as kd
    from rohrlaser.kunden_seite import KundenFormular
    k = f.kunden
    vorhanden = next((x for x in db.zeilen("kunden") if x.get("kundennr")), None)
    if vorhanden:
        nr = vorhanden["kundennr"]
        if not kd.ansprechpartner(db, nr):
            kd.person_speichern(db, nr, dict(vorname="Erika", nachname="Muster", position="Einkauf", haupt="ja",
                                             einkauf="ja", telefon="0201 123 45", email="einkauf@example.com"))
        kd.person_speichern(db, nr, dict(vorname="Jan", nachname="Technik", position="Konstruktion", technik="ja",
                                         email="technik@example.com"))
        kd.adresse_speichern(db, nr, dict(art=kd.LIEFERUNG, bezeichnung="Werk 2", strasse="Hafenweg 3", plz="45127",
                                          ort="Essen", land="DE", standard="ja"))
    k.zeigen("uebersicht")
    for _ in range(3):
        QApplication.processEvents()
    foto.foto("kunden_uebersicht", f, [(k.ansicht_wahl, 1), (k.uebersicht.suche, 2), (k.uebersicht.status, 3),
                                       (k.uebersicht.knopf["neu"], 4), (k.uebersicht.als_karten, 5),
                                       (k.uebersicht.ansicht, 6)])
    if vorhanden:
        k.oeffnen(vorhanden["kundennr"])
        for _ in range(3):
            QApplication.processEvents()
        foto.foto("kunden_profil", f, [(k.profil.kacheln, 1), (k.profil.knopf["bearbeiten"], 2),
                                       (k.profil.knopf["angebot"], 3), (k.profil.reiter.tabBar(), 4)])
    d = KundenFormular(k, db, neu=True, vorschlag=dict(name=(vorhanden or {}).get("name") or "Muster Metallbau GmbH",
                                                         plz="45127", ort="Essen"))
    d.show()
    for _ in range(3):
        QApplication.processEvents()
    foto.foto("kunden_formular", d, [(d.schritte.tabBar(), 1), (d.dub, 2), (d.speichern_knopf, 3)])
    d.close()
    k.zeigen("uebersicht")


def main(ziel):
    from rohrlaser import staffeln
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.step_dialog import StepPruefDialog
    from rohrlaser.fenster import Hauptfenster
    from rohrlaser.__main__ import deutsch

    QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    deutsch(app)
    app.setFont(QFont("Liberation Sans", 9))
    foto = Fotograf(ziel)
    tmp = Path(tempfile.mkdtemp(prefix="anleitung_"))
    programmordner = tmp / "Rohrlaser-Angebotskalkulation"
    (programmordner / "Daten").mkdir(parents=True)
    db = Datenbank(programmordner / "Daten" / "rohrlaser.db")
    # Die Bilder der Artikelverwaltung zeigen die zentrale Zukaufartikelverwaltung (Vorgabe aus seit 23.11.2026);
    # das Bild zukauf_dialog_angebot zeigt den Dialog ohne sie
    db.einstellung_setzen("funktion_zukauf_stamm", "ja")
    f = Hauptfenster(db, programmordner, stumm=True)
    f.resize(1280, 760)
    f.show()
    QApplication.processEvents()

    def start_zeigen():
        # Pfad so zeigen, wie er unter Windows aussieht
        f.start.neu_laden()
        f.start.info.setText(f.start.info.text().replace(str(db.pfad), r"C:\Rohrlaser\Daten\rohrlaser.db"))
        f.reiter.setCurrentWidget(f.start)
        f.statusBar().showMessage("Bereit")

    def reiterflaeche(seite):
        """Nur die Reiter des Angebots (Kopf und Knöpfe stehen schon auf dem ersten Bild)."""
        y = seite.reiter.mapTo(f, QPoint(0, 0)).y() - 4
        return QRect(0, y, f.width(), f.height() - y)

    def bereit():
        f.statusBar().setStyleSheet("")
        f.statusBar().showMessage("Bereit")

    # 1) Start mit Beispieldaten
    start_zeigen()
    foto.foto("start_beispiel", f, [(knopf(f.start, "Datensicherung erstellen"), 1),
                                    (knopf(f.start, "Sicherung wiederherstellen …"), 2),
                                    (knopf(f.start, "Datenordner öffnen"), 3)])

    # 2) Eigener Briefkopf und Nummernkreis
    for i, text in enumerate(FIRMA, 1):
        db.einstellung_setzen(f"briefkopf_{i}", text)
    db.einstellung_setzen("letzte_angebotsnummer", "A-2026-0038")
    for kd in (("10417", "Metallbau Krüger", "Werkstraße 3", "34117 Kassel", "Herr Krüger", "0561 12345",
                "info@krueger-metallbau.example", 2, 10, 30, "Stammkunde"),
               ("10233", "Anlagenbau Hessler", "Am Hafen 8", "60314 Frankfurt", "Frau Hessler", "069 987654",
                "einkauf@hessler-anlagenbau.example", 3, 14, 45, "Rahmenvertrag")):
        db.neu("kunden", dict(zip(("kundennr", "name", "strasse", "plz_ort", "ansprechpartner", "telefon", "email",
                                   "skonto", "skonto_tage", "zahlungsziel", "bemerkung"), kd)))
    # Lieferlängen: 12-m-Stangen nur für ein Profil, das in den übrigen Beispielangeboten nicht vorkommt
    db.neu("lieferlaengen", dict(profil_id="RR 48,3x2,6", werkstoff_id="S235-10219", laenge=12000,
                                 lieferant="Beispiel-Lieferant", bemerkung="geschnitten nach Werkstücklängen"))
    f.alles_neu_laden()

    # 3) Admin-Schutz: geschützte Seite für Nicht-Admins, dann als Admin freigeschaltet; Stammdaten als Unterreiter
    f.bereich.sperren()
    f.reiter.setCurrentWidget(f.bereich)
    f.bereich.zeigen(next(s for s in f.einstellungen.seiten if s.schluessel == "e_zuschlaege"))
    QApplication.processEvents()
    foto.foto("einstellungen_gesperrt", f, [(f.bereich.leiste.text, 1), (f.bereich.passwort, 2),
                                            (knopf(f.bereich, "Als Admin freischalten …"), 3)],
              ausschnitt=QRect(0, 0, f.width(), f.bereich.passwort.mapTo(f, QPoint(0, 0)).y() + 260))
    f.bereich.oeffnen(db.einstellung("passwort"))
    f.bereich.zeigen(f.admin_seite)
    QApplication.processEvents()
    foto.foto("admin_schutz", f, [(f.admin_seite.haken["e_zuschlaege"], 1),
                                  (knopf(f.admin_seite, "Vorschlag wiederherstellen"), 2)])
    # Arbeitsplätze und Rechte: drei Plätze aus dem gemeinsamen Ordner (Beispiel), ein weiterer Admin
    from rohrlaser import VERSION, admin_schutz
    heute = datetime.date.today()
    db.einstellung_setzen("teilen_mitarbeiter", {
        "MA": {"name": "Max Arnold", "rechner": "PC-FERTIGUNG", "version": VERSION,
               "stand": f"{heute.isoformat()}T07:42:00",
               "lizenz": {"art": "benutzer", "stufe": "gueltig", "gueltig_bis": (heute + datetime.timedelta(days=80)).isoformat()}},
        "SK": {"name": "Sabine Krüger", "rechner": "PC-BUERO2", "version": VERSION,
               "stand": f"{heute.isoformat()}T08:15:00",
               "lizenz": {"art": "benutzer", "stufe": "bald", "gueltig_bis": (heute + datetime.timedelta(days=12)).isoformat()}}})
    db.einstellung_setzen(admin_schutz.LIZENZ_INFO, {"art": "admin", "stufe": "admin"})
    kuerzel_vorher = (db.einstellung("benutzer_kuerzel"), db.einstellung("benutzer_name"))
    db.einstellung_setzen("benutzer_kuerzel", "PB")
    db.einstellung_setzen("benutzer_name", "Paul Berger")
    admin_schutz.recht_setzen(db, "SK", admin_schutz.ADMIN, "Sabine Krüger", "Start-2026")
    db.einstellung_setzen(admin_schutz.VERLAUF, [
        {"zeit": f"{heute.isoformat()}T08:31:12", "wer": "Sabine Krüger (SK)", "was": "Tabellen: Preise"},
        {"zeit": f"{heute.isoformat()}T09:02:40", "wer": "Hauptadmin (PB)", "was": "Einstellungen: Rechte"}])
    ps = f.plaetze_seite
    f.bereich.zeigen(ps)
    QApplication.processEvents()
    foto.foto("arbeitsplaetze_rechte", f, [(ps.wahl["SK"], 1), (knopf(ps, "Neues Startpasswort …"), 2),
                                           (ps.verlauf, 3)])
    db.einstellung_setzen("benutzer_kuerzel", kuerzel_vorher[0])
    db.einstellung_setzen("benutzer_name", kuerzel_vorher[1])
    # Schweiß-Stammdaten werden leer ausgeliefert: wie mit dem Knopf 'Richtwerte laden' füllen
    next(s for s in f.seiten if s.t.name == "schweissverfahren").schweiss_richtwerte(bestaetigt=True)
    for seite in f.seiten:
        f.zeigen(seite)
        QApplication.processEvents()
        marken = []
        if seite.t.name == "profile":
            marken = [(tab_rect(f.bereich.unter, seite.t.titel), 1), (knopf(seite, "Neue Zeile"), 2),
                      (knopf(seite, "Zeilen löschen"), 3), (seite.suche, 4)]
            kopf = seite.ansicht.horizontalHeader()
            spalte = len(seite.modell.spalten) - 1
            x = kopf.sectionViewportPosition(spalte)
            marken.append(((kopf, QRect(x, 0, min(kopf.sectionSize(spalte), kopf.width() - x), kopf.height())), 5))
        if seite.t.name == "schweiss_kennwerte":
            marken = [(tab_rect(f.bereich.unter, seite.t.titel), 1), (knopf(seite, "Richtwerte laden"), 2),
                      (seite.ansicht, 3)]
        if seite.t.name == "zusatzarbeiten":
            z = f.zusatz
            z.auswaehlen(next(x["id"] for x in z.sichtbar if x["name"] == "Feuerverzinken"))
            for _ in range(3):            # Detailbereich erst nach dem Layout vollständig
                QApplication.processEvents()
            marken = [(tab_rect(f.bereich.unter, z.titel), 1), (knopf(z, "+ Zusatzarbeit hinzufügen"), 2),
                      (z.suche, 3), (z.kat_filter, 4), (z.k_bearbeiten, 5), (z.detail, 6)]
        foto.foto("stamm_" + seite.t.name, f, marken)
        if seite.t.name == "zusatzarbeiten":
            # Formular mit dem Beispiel aus der Anleitung (nicht gespeichert)
            fo = z.neu()
            fo.name.setText("Entgraten von Hand")
            fo.kategorie.setCurrentText("Nachbearbeitung")
            fo.beschreibung.setText("Kanten nach dem Laserschneiden brechen")
            fo.zeit.setText("5")
            fo.satz.setText("60")
            fo.material.setText("2")
            fo.zuschlag_material.setText("10")
            fo._geaendert()
            for _ in range(3):
                QApplication.processEvents()
            foto.foto("zusatz_formular", fo.window(), [(fo.name, 1), (fo.zeit, 2), (fo.material, 3), (fo.mehr, 4),
                                             (fo.ergebnis, 5), (fo.speichern_knopf, 6)])
            fo.abbrechen()

    # 3b) Zukaufartikel (Beispielwerte aus der Aufgabenstellung, keine echten Preise)
    from rohrlaser import zukauf
    k = db.zukauf_kategorien()["Schrauben und Muttern"]
    db.aendern("zukauf_kategorien", k["id"], "aufschlag_methode", zukauf.PROZENT)
    db.aendern("zukauf_kategorien", k["id"], "aufschlag_wert", 30)
    for werte, bezuege in (
            (dict(artikelnr="Z-1001", bezeichnung="Sechskantschraube M6x20 8.8 verzinkt", kategorie="Schrauben und Muttern",
                  einheit="Stück", aufschlag_quelle=zukauf.INDIVIDUELL, aufschlag_methode=zukauf.PROZENT, aufschlag_wert=25),
             [dict(lieferant="Schraubenhandel Beispiel", lieferanten_artnr="DIN933-M6-20", preiseinheit=100, vpe=100,
                   preise=[dict(ab=1, preis=12.0)], fracht=5.0)]),
            (dict(artikelnr="Z-1002", bezeichnung="Sechskantmutter M6 verzinkt", kategorie="Schrauben und Muttern",
                  einheit="Stück"),
             [dict(lieferant="Schraubenhandel Beispiel", preiseinheit=100, preise=[dict(ab=1, preis=4.5)])]),
            (dict(artikelnr="Z-2001", bezeichnung="Lasche 40x60x3 S235, gelasert", kategorie="Blechteile", einheit="Stück",
                  aufschlag_quelle=zukauf.INDIVIDUELL, aufschlag_methode=zukauf.MARGE, aufschlag_wert=20),
             [dict(lieferant="Blechbearbeitung Beispiel", preiseinheit=1,
                   preise=[dict(ab=1, preis=1.20), dict(ab=100, preis=0.95), dict(ab=500, preis=0.80)])]),
            (dict(artikelnr="Z-3001", bezeichnung="Drehteil Distanzhülse Ø20x30", kategorie="Fremdfertigung",
                  einheit="Stück"), [])):
        db.zukauf_speichern(None, werte, bezuege)
    # Kundenverwaltung (23.11.2026): Übersicht, Kundenprofil, Eingabemaske
    kunden_bilder(f, db, foto)
    f.alles_neu_laden()
    f.reiter.setCurrentWidget(f.zukauf)
    zs = f.zukauf.artikel
    zs.neu_laden()
    zs.auswaehlen(next(x["id"] for x in zs.sichtbar if x["artikelnr"] == "Z-1001"))
    for _ in range(3):
        QApplication.processEvents()
    foto.foto("zukauf_uebersicht", f, [(tab_rect(f.reiter, "Zukaufartikel"), 1), (zs.neu_knopf, 2), (zs.suche, 3),
                                       (zs.kat_filter, 4), (zs.k_bearbeiten, 5), (zs.detail, 6)])
    fo = zs.bearbeiten()
    fo.verbrauch.setText("100")
    fo._geaendert()
    fo.geaendert = False
    for titel in fo.abschnitte:          # für das Foto alle Abschnitte offen (C Aufschlag ist sonst zu)
        fo.abschnitt_aufklappen(titel, True)
    if zs.dialog is not None:
        zs.dialog.resize(620, 1700)
    for _ in range(3):
        QApplication.processEvents()
    foto.foto("zukauf_formular", fo.window(), [(fo.bezeichnung, 1), (fo.lieferanten, 2), (fo.quelle, 3),
                                               (fo.mehr, 4), (fo.ergebnis, 5), (fo.speichern_knopf, 6)])
    fo.abbrechen()
    f.zukauf.unter.setCurrentWidget(f.zukauf.kategorien)
    QApplication.processEvents()
    foto.foto("zukauf_kategorien", f, [(tab_rect(f.zukauf.unter, "Kategorien"), 1)])
    # Lieferanten mit Materialgruppen, Anrede, Standardvorlage (Materialanfragen über Outlook, 13.11.2026)
    for name, mail, gruppen, anrede in (("Stahlhandel Nord", "anfrage@stahl-nord.example", "Stahl",
                                         "Sehr geehrter Herr Maier"),
                                        ("Edelstahl Süd", "vertrieb@edelstahl-sued.example", "Edelstahl; Aluminium", ""),
                                        ("Blech Ost", "info@blech-ost.example", "Blechteile", "")):
        z = next((x for x in db.zeilen("zukauf_lieferanten") if x["name"] == name), None)
        zid = z["id"] if z else db.neu("zukauf_lieferanten", dict(name=name))
        for feld, wert in (("email", mail), ("materialgruppen", gruppen), ("anrede", anrede or None)):
            db.aendern("zukauf_lieferanten", zid, feld, wert)
    f.zukauf.unter.setCurrentWidget(f.zukauf.lieferanten)
    f.zukauf.lieferanten.neu_laden()
    QApplication.processEvents()
    foto.foto("zukauf_lieferanten", f, [(tab_rect(f.zukauf.unter, "Lieferanten"), 1),
                                        (tab_rect(f.zukauf.unter, "Materialgruppen"), 2)])
    f.zukauf.unter.setCurrentWidget(zs)

    # 4) Einstellungen: Seiten nach Themen (Plan „Einstellungen aufräumen“ 29.10.2026), zuerst Funktionen
    f.zeigen(f.einstellungen)
    QApplication.processEvents()
    foto.foto("einstellungen", f, [(tab_rect(f.bereich.unter, "Funktionen"), 1),
                                   (knopf(f.bereich, "Admin sperren"), 2)])
    # E-Mail-Vorlagen der Materialanfrage (13.11.2026): eine eigene Vorlage neben „Standard“
    mvs = f.mail_vorlagen
    f.bereich.zeigen(mvs)
    mvs.neu()
    mvs.name.setText("Stahl Rohr")
    mvs.gruppe.setCurrentText("Stahl")
    mvs.speichern()
    QApplication.processEvents()
    foto.foto("mail_vorlagen", f, [(mvs.vorlagen_liste, 1), (mvs.betreff, 2), (mvs.text, 3), (mvs.pdf, 4), (mvs.vorschau, 5),
                                   (mvs.speichern_knopf, 6)])
    funktionen_seite = f.einstellungen.seiten[0]
    foto.foto("einstellungen_funktionen", f, [(funktionen_seite.felder["funktion_blech"], 1)])
    zuschlaege = f.einstellung_zeigen("gewinn")
    QApplication.processEvents()
    foto.foto("einstellungen_unten", f)
    nav = f.bereich.unter
    nav.suche.setText("gewinn")
    QApplication.processEvents()
    foto.foto("einstellungen_suche", f, [(nav.suche, 1), (nav.baum, 2), (zuschlaege.boxen[0], 3)],
              ausschnitt=QRect(0, 0, f.width(), 360))
    nav.suche.setText("")

    # 5) Angebote: Beispielangebot Maschinengestell (2 Gestelle), dazu zwei ältere Angebote für die Liste
    vorlagen = {a["nummer"]: a for a in ANGEBOTE}
    a1 = angebot_anlegen(db, vorlagen["ABN-01"], "A-2026-0039", "Metallbau Krüger", "10417", "Geländer Treppenhaus")
    a2 = angebot_anlegen(db, vorlagen["ABN-08"], "A-2026-0040", "Metallbau Krüger", "10417", "Nachbestellung")
    haupt = angebot_anlegen(db, vorlagen["ABN-02"], "A-2026-0041", "Anlagenbau Hessler", "10233",
                            "Maschinengestell MG 2000", saetze=2)
    db.einstellung_setzen("letzte_angebotsnummer", "A-2026-0041")
    # Zusatzarbeiten unter Position: nur auf dem eigenen Bild an, die übrigen Bilder zeigen die Liste einzeilig
    db.einstellung_setzen("ansicht_zusatz_unterzeilen", False)
    for a in (a1, a2):
        f.angebot_oeffnen(a).optimieren()
        f.angebot_schliessen(a)
    f.reiter.setCurrentWidget(f.angebote)
    f.angebote.neu_laden()
    bereit()
    au = f.angebote
    foto.foto("angebote", f, [(tab_rect(f.reiter, "Angebote"), 1), (knopf(au, "Neues Angebot"), 2),
                               (knopf(au, "Kopieren"), 3), (au.suche, 4)])
    mit_dialog(lambda: au._kunde_fuer_kopie(db.angebot(a2)), foto, "kopieren_dialog", lambda d: d.reject())
    # Benutzer und gemeinsamer Ordner (nur ausgefüllt, nicht gespeichert: die Bilder rechnen ohne Kürzel)
    from rohrlaser.teilen_fenster import BenutzerDialog
    bd = BenutzerDialog(f)
    for feld, wert in ((bd.name, "Patrick Brundiers"), (bd.kuerzel, "PB"), (bd.email, "p.brundiers@firma.de"),
                       (bd.telefon, "05250 1234-12"), (bd.ordner, r"\\server\Kalkulation\Gemeinsam")):
        feld.setText(wert)
    mit_dialog(bd.exec, foto, "benutzer_dialog", lambda d: d.reject())

    # 6) Angebot öffnen: Positionen vor der Optimierung (breiteres Fenster: Kalkulationsgruppen nebeneinander)
    f.resize(1680, 980)
    s = f.angebot_oeffnen(haupt)
    s.kopf_bereich.kopf_aufklappen(True)        # ausgefülltes Angebot öffnet mit zugeklapptem Kopf; hier alle Felder
    bereit()
    kopf_box = s.kopf_bereich.kopf_inhalt.parentWidget()
    foto.foto("angebot_positionen", f, [(kopf_box, 1), (s.stand.parentWidget(), 2), (s.pos_ansicht, 3),
                                        (knopf(s, "Neue Position"), 4), (knopf(s, "Zusatzarbeiten …"), 5),
                                        (s.ablage_klein, 6), (knopf(s, "Optimieren"), 7),
                                        ((s.pos_seite, QRect(0, 0, s.pos_seite.width(), s.pos_ansicht.y() - 2)), 8),
                                        (s.schritte, 9)])
    kb = s.kopf_bereich
    s.kopf_bereich.erweitert_bereich.aufklappen(True)
    s.kopf_bereich.maschinen_bereich.aufklappen(True)
    kb.fracht_aufklappen(True)
    kb.kalkulation_aufklappen(True)
    QApplication.processEvents()
    foto.foto("angebot_erweitert", s.teiler.widget(0).widget())     # ganzer oberer Teil, auch was gerollt wäre
    kb.erweitert_bereich.aufklappen(False)
    kb.maschinen_bereich.aufklappen(False)
    kb.fracht_aufklappen(False)
    kb.kalkulation_aufklappen(False)
    s.zeige_berechnet.setChecked(True)
    foto.foto("angebot_berechnet", f)
    s.zeige_berechnet.setChecked(False)

    # 7) Optimieren und Ergebnisse (Angebotskopf zugeklappt auf eine Zeile, wie beim Öffnen eines fertigen Angebots)
    kb.kopf_aufklappen(False)
    s.optimieren()
    foto.foto("angebot_optimiert", f, [(s.schritte, 1)])   # Stand-Kasten nur noch bei offen/veraltet (B4)
    for text, name in (("Kalkulation", "erg_kalkulation"), ("Schnittplan", "erg_schnittplan"),
                       ("Stangenbild", "erg_stangenbild"), ("Auswertung", "erg_auswertung")):
        reiter_waehlen(s, text)
        if text == "Schnittplan":       # erste Position im Teilebaum mit 3D-Vorschau, Stange 3 im Schnittplan
            erste = s.teile_baum.baum.topLevelItem(0)
            if erste is not None and erste.childCount():
                s.teile_baum.baum.setCurrentItem(erste.child(0))
            s.stangen_ansicht.selectRow(2)
            QApplication.processEvents()
        if text == "Stangenbild":
            s.stangen_seite.markieren(None)
            s.stangen_seite.ansicht_setzen("Stangenmuster", melden=False)
        marken = [(s.kompakt_ansicht, 1), (s.kalk_kompakt, 2)] if name == "erg_kalkulation" else \
            [(s.teile_baum.baum, 1), (s.teile_baum.vorschau, 2), (s.stangen_ansicht, 3)] if name == "erg_schnittplan" \
            else [(s.stangen_seite.knoepfe.buttons()[0], 1)] if name == "erg_stangenbild" else ()
        foto.foto(name, f, marken, ausschnitt=reiterflaeche(s))
    # Stangenbild: Übersicht (jede Stange eine Zeile) und Detail einer Stange mit Kacheln und Abwicklung
    st = s.stangen_seite
    reiter_waehlen(s, "Stangenbild")
    st.ansicht_setzen("Übersicht", melden=False)
    QApplication.processEvents()
    foto.foto("erg_stangen_uebersicht", f, [(st.knoepfe.buttons()[1], 1), (st.tabelle, 2), (st.seiten_detail, 3)],
              ausschnitt=reiterflaeche(s))
    st.stange_zeigen(st.stangen[0]["nr"] if st.stangen else None, ansicht="Detail")
    if st.stangen:
        st.markieren(st.stangen[0]["teile"][0]["ref"], springen=False)
    QApplication.processEvents()
    foto.foto("erg_stangen_detail", f, [(st.detail.kz, 1), (st.detail.teile, 2), (st.abwicklung, 3),
                                        (st.detail.vor, 4)], ausschnitt=reiterflaeche(s))
    st.markieren(None)
    st.ansicht_setzen("Stangenmuster", melden=False)
    # Zeiten & Arbeitskosten mit Beispielzeiten, danach wieder die Vorgaben (Preise der übrigen Bilder unverändert)
    zb = db.zeitbasis_vorgabe(s.kopf.get("maschine"))
    beispiel = {"Materialbereitstellung": dict(ruestzeit=10), "Entgraten / Nachbearbeitung": dict(zeit=20),
                "Qualitätskontrolle": dict(ruestzeit=5, zeit=10), "Verpackung": dict(zeit=120, bezug="Stange")}
    for x in zb["schritte"]:
        x.update(beispiel.get(x["schritt"], {}))
    db.zeitbasis_speichern(haupt, zb)
    s.neu_laden()
    reiter_waehlen(s, "Zeiten && Arbeitskosten")
    zs = s.zeiten_seite
    foto.foto("erg_zeiten", f, [(zs.alle, 1), (zs.uebernehmen, 2), (zs.summen, 3)], ausschnitt=reiterflaeche(s))
    db.zeitbasis_speichern(haupt, db.zeitbasis_vorgabe(s.kopf.get("maschine")))
    s.neu_laden()
    # veraltet nach einer Änderung
    pos = db.positionen(haupt)
    db.position_aendern(pos[0]["id"], "stueck", 10)
    s.neu_laden()
    reiter_waehlen(s, "Positionen")
    foto.foto("angebot_veraltet", f, [(s.stand, 1)])
    db.position_aendern(pos[0]["id"], "stueck", 8)
    s.neu_laden()
    s.optimieren()

    # 7a) Zusatzarbeiten: alle Teile feuerverzinkt; Pos. 1 zusätzlich Gewinde und Gravur extra (Dialog);
    #     Pos. 2 mit manueller Schneidzeit
    s.zusatzarbeiten(list(range(len(s.positionen))), (None, json.dumps([dict(name="Feuerverzinken")])))

    def zusatz_ausfuellen(fenster):
        from rohrlaser import zusatz_fenster
        from rohrlaser.zusatz_dialog import TEXT
        fenster.reiter.setCurrentIndex(zusatz_fenster.ZUSATZ)      # gemeinsames Fenster (Z3), Reiter Zusatzarbeiten
        QApplication.processEvents()
        d = fenster.zusatz
        d.gewinde.setText("2xM8")
        r = d.hinzufuegen("Gravur extra")
        d.tabelle.cellWidget(r, TEXT).setText("Logo")
        QApplication.processEvents()
        foto.foto("zusatz_dialog", fenster, [(d.gewinde, 1), (d.liste, 2), (d.tabelle.cellWidget(0, 2), 3),
                                             (d.tabelle.cellWidget(r, TEXT), 4), (d.neu_knopf, 5), (d.summe, 6)])
        fenster._ok()
    QTimer.singleShot(100, lambda: _warte_modal(zusatz_ausfuellen))
    s.zusatzarbeiten([0])
    db.position_aendern(s.positionen[1]["id"], "zeit_manuell", 45.0)
    s.neu_laden()

    # 7a1) Häkchen „Zusatzarbeiten unter Position“: je Arbeitsschritt eine Zeile unter der Position
    s.unter_haken_pos.setChecked(True)
    s.pos_ansicht.auto_groesse.anpassen()
    QApplication.processEvents()
    v = s.pos_ansicht
    oben = s.unter_haken_pos.mapTo(f, QPoint(0, 0)).y() - 6
    unten = v.viewport().mapTo(f, QPoint(0, v.rowViewportPosition(2) + v.rowHeight(2))).y() + 4
    h0 = s.pos_unter.hoehe(0)
    y0 = v.rowViewportPosition(0) + v.rowHeight(0) - h0
    x0 = max(v.columnViewportPosition(s.pos_unter.spalte), 0)
    foto.foto("zusatz_unterzeilen", f, [(s.unter_haken_pos, 1),
                                        ((v.viewport(), QRect(x0, y0, min(760, v.viewport().width() - x0), h0)), 2)],
              ausschnitt=QRect(0, oben, f.width() - s.uebersicht_rahmen.width() - 10, unten - oben))
    s.unter_haken_pos.setChecked(False)
    QApplication.processEvents()

    # 7a2) Schneidweg-Rechner: Gehrung, Bohrungen, Langloch (nur Foto, Abbrechen: Position bleibt unverändert)
    def schneidweg_ausfuellen(d):
        d.winkel["a"].setValue(45)
        d.zeile_neu(dict(art="Bohrung", anzahl=4, d=8.5, x=300, abstand=150))
        d.zeile_neu(dict(art="Langloch", anzahl=2, l=30, b=10, x=600, abstand=1200, seite=d.qs.seiten()[1]))
        d.zeile_neu(dict(art="Rechteck", anzahl=1, b=60, h=20, r=2, x=1500))
        d.naht_vorgabe.setCurrentText("feste Position")
        if hasattr(d.naht_winkel, "setCurrentIndex"):
            d.naht_winkel.setCurrentIndex(2)        # 180° unten
        d.resize(1450, 980)
        QApplication.processEvents()
        d.tabelle.selectRow(1)
        d.skizze.zoom = 2.0                 # Ausschnitt: erste Hälfte des Teils
        ed = d.editor
        ed.modus_setzen("Beides")
        ed.tabelle_zeigen(True)
        ed.leiste_unten.zaehler.setChecked(True)            # Prüfmeldungen aufgeklappt
        ed.aktualisieren()                  # Merkmale und Prüfmeldungen sofort (sonst 0,15 s nach der Eingabe)
        ed.waehlen("kontur:1")
        QApplication.processEvents()
        foto.foto("schneidweg_dialog", d, [(ed.band, 1), (ed.band.knopf("Bohrung"), 2), (ed.baum, 3),
                                           (d.ansicht3d, 4), (ed.ansichten.wuerfel, 5), (d.skizze, 6),
                                           (ed.eigenschaften, 7), (d.tabelle, 8), (d.ergebnis_tabelle, 9),
                                           (ed.leiste_unten.kacheln[0], 10), (ed.leiste_unten.zaehler, 11),
                                           (ed.rueck, 12)])
        d.ansicht_wahl.setCurrentText("Abwicklung")
        d.skizze.resize(d.skizze.width(), 300)
        d.skizze.zoom = 2.0
        QApplication.processEvents()
        foto.foto("schneidweg_abwicklung", d.skizze, [])
        return QDialog.Rejected
    s.schneidweg_berechnen(0, dialog=schneidweg_ausfuellen)

    # 7a2a) Biegerohr im Schneidweg-Rechner (Position nur für das Foto, nichts gespeichert): RR 40 × 2 mit 90° und 45°
    from rohrlaser import schneidweg as sw
    from rohrlaser.schneidweg_dialog import SchneidwegDialog
    rr = next((dict(pr, profil_id=pid) for pid, pr in s.k.profile.items() if pr.get("form") == "Rundrohr"),
              dict(form="Rundrohr", a=40, wand=2, profil_id="RR 40x2"))
    biege = dict(mittellinie=638.5, aussen_d=40.0, faktor=1.0, elemente=[
        dict(art="gerade", s0=0, s1=200, laenge=200), dict(art="bogen", s0=200, s1=325.66, laenge=125.66, radius=80,
                                                             winkel=90),
        dict(art="gerade", s0=325.66, s1=475.66, laenge=150), dict(art="bogen", s0=475.66, s1=538.5, laenge=62.83,
                                                                     radius=80, winkel=45),
        dict(art="gerade", s0=538.5, s1=638.5, laenge=100)],
        lra=[dict(gerade=200, drehung=0, winkel=90, radius=80), dict(gerade=150, drehung=90, winkel=45, radius=80),
             dict(gerade=100, drehung=0, winkel=0, radius=None)],
        xyz=[[0, 0, 0], [0, 0, 280], [263.14, 0, 280], [357.28, 94.14, 280]])
    technik = dict(quelle=sw.QUELLE_STEP, a=dict(gemessen=125.66, form="gerade"), b=dict(gemessen=125.66, form="gerade"),
                   konturen=[dict(art="Bohrung", anzahl=1, d=8, x=100, seite=0.0, gemessen=26.6),
                             dict(art="Bohrung", anzahl=1, d=6, x=262.8, seite=90.0, gemessen=20.0)],
                   biegerohr=biege)
    p_b = dict(id=None, pos=900, artikel="Bügel gebogen", profil_id=rr["profil_id"], laenge=638.5, stueck=10,
               technik=json.dumps(technik))
    d = SchneidwegDialog(s, p_b, rr, s.kopf, s.k, s.tabellen, db, s.positionen)
    d.resize(1450, 980)
    d.ansicht_wahl.setCurrentText("Abwicklung")
    QApplication.processEvents()
    d.editor.leiste_unten.zaehler.setChecked(True)
    d.editor.aktualisieren()
    QApplication.processEvents()
    foto.foto("biegerohr_rechner", d, [(d.editor.baum, 1), (d.skizze, 2), (d.editor.meldungen, 3)])
    d.reject()

    # 7a2a1) Am 3D-Modell bearbeiten (Position nur für das Foto): Griffe, Maße und Schnittebenen am Langloch
    qr40 = next((dict(pr, profil_id=pid) for pid, pr in s.k.profile.items() if pr.get("form") == "Quadratrohr"),
                dict(form="Quadratrohr", a=40, b=40, wand=3, profil_id="QR 40x40x3"))
    technik = dict(quelle=sw.QUELLE, a=dict(winkel=45, achse="über Höhe"), b={}, konturen=[
        dict(art="Bohrung", anzahl=2, d=8.5, x=80, abstand=60),
        dict(art="Langloch", anzahl=1, l=30, b=10, x=330, seite="vorne"),
        dict(art="Bohrung", anzahl=1, d=8.5, x=230, seite="vorne")])
    p_g = dict(id=None, pos=910, artikel="Strebe", profil_id=qr40["profil_id"], laenge=600, stueck=10,
               technik=json.dumps(technik))
    d = SchneidwegDialog(s, p_g, qr40, s.kopf, s.k, s.tabellen, db, s.positionen)
    ed = d.editor
    d.resize(1700, 820)
    ed.modus_setzen("3D")
    ed.tabelle_zeigen(False)
    ed.darstellung_setzen("Mit Kanten")
    QApplication.processEvents()
    ed.waehlen("kontur:1")
    d.ansicht3d.ansicht.zoom = 0.92
    QApplication.processEvents()
    foto.foto("editor_griffe", d.ansicht3d.ansicht, [])
    ed.darstellung_setzen("Schattiert")             # gemerkte Einstellungen für die weiteren Fotos zurück
    ed.modus_setzen("Beides")
    ed.tabelle_zeigen(True)
    d.reject()

    # 7a2a2) Knickrahmen im Schneidweg-Rechner (Position nur für das Foto, nichts gespeichert): 500 × 300 aus QR 40
    qr = next((dict(pr, profil_id=pid) for pid, pr in s.k.profile.items() if pr.get("form") == "Quadratrohr"),
              dict(form="Quadratrohr", a=40, b=40, wand=3, profil_id="QR 40x40x3"))
    p_k = dict(id=None, pos=910, artikel="Rahmen 500 × 300", profil_id=qr["profil_id"], laenge=1600, stueck=10,
               werkstoff_id="S235-10219")
    d = SchneidwegDialog(s, p_k, qr, s.kopf, s.k, s.tabellen, db, s.positionen)
    d.knickrahmen(werte=dict(schenkel=[500, 300, 500, 300], geschlossen=True, beta=90, steg="unten"))
    d.resize(1450, 980)
    d.ansicht_wahl.setCurrentText("Abwicklung")
    d.editor.aktualisieren()
    QApplication.processEvents()
    foto.foto("knickrahmen_rechner", d, [(d.editor.band.knopf("Knickrahmen"), 1), (d.tabelle, 2), (d.skizze, 3), (d.summe, 4)])
    d.reject()

    # 7a2a3) Knickverbindung aus vier Einzelrohren mit Gehrung (Lage wie aus einer STEP-Baugruppe, nur für das Foto)
    import zlib
    from rohrlaser.knickrahmen_dialog import KnickverbindungDialog

    def schenkel(nr, o, z, lg):
        enden = [dict(art=f"Ende {e}", form="Gehrung", gehrung=45.0, richtung=180.0) for e in "AB"]
        netz = dict(p=[], t={}, lage=[*o, *z, 0, 0, 1])
        return dict(datei="Rahmen.step", artikel=f"Rahmen-K{nr}", koerper=str(nr), profilform="Quadratrohr",
                    abm_a="40", abm_b="40", wandstaerke="2", laenge=str(lg), konturen_liste=json.dumps(enden),
                    _netz=zlib.compress(json.dumps(netz).encode("utf-8")))
    mw_k = [schenkel(1, (0, 20, 0), (1, 0, 0), 500), schenkel(2, (480, 0, 0), (0, 1, 0), 300),
            schenkel(3, (500, 280, 0), (-1, 0, 0), 500), schenkel(4, (20, 300, 0), (0, -1, 0), 300)]
    d = KnickverbindungDialog(s, mw_k, [0, 1, 2, 3], dict(z=0, freistich=0, k=0.5))
    d.resize(640, 420)
    foto.foto("knickverbindung", d, [(d.start, 1), (d.umkehren, 2), (d.schraeg, 3), (d.vorschau, 4)])
    d.reject()
    # Knickrahmen aus einem Körper (K1-3): dieselben Schenkel, wie sie die Messung aus dem Körper schneidet
    d = KnickverbindungDialog(s, mw_k, [0, 1, 2, 3], dict(z=0, freistich=0, k=0.5), koerper=True)
    d.resize(640, 420)
    foto.foto("knickrahmen_koerper", d, [(d.start, 1), (d.vorschau, 2)])
    d.reject()

    # Steckverbindung (K2-1): Aufnahme mit den Schlitzen für einen Stecker QR 40 × 40 × 2 (nur für das Foto)
    from rohrlaser import schneidweg as sw_, steckverbindung as sv_
    qr2 = next((dict(pr, profil_id=pid) for pid, pr in s.k.profile.items() if pr.get("form") == "Quadratrohr"
                and pr.get("a") == 40 and pr.get("wand") == 2), dict(form="Quadratrohr", a=40, b=40, wand=2,
                                                                       profil_id="QR 40x40x2"))
    v_ = dict(sv_.vorgaben(qr2), id="foto", stecker=dict(ende="a"), x=400, seite="oben")
    auf_ = sv_.anwenden(v_, sw_.lesen(None), sw_.lesen(None), qr2, qr2)[0]
    p_s = dict(id=None, pos=920, artikel="Aufnahme", profil_id=qr2["profil_id"], laenge=800, stueck=10,
               werkstoff_id="S235-10219", technik=sw_.speichern(dict(auf_, quelle=sw_.QUELLE)))
    d = SchneidwegDialog(s, p_s, qr2, s.kopf, s.k, s.tabellen, db, s.positionen)
    d.resize(1450, 980)
    d.ansicht_wahl.setCurrentText("Abwicklung")
    d.editor.aktualisieren()
    QApplication.processEvents()
    foto.foto("steckverbindung", d, [(d.tabelle, 1), (d.skizze, 2), (d.summe, 3)])
    d.reject()

    # 7a2b) Schweißbaugruppe (nur Foto, Abbrechen: nichts gespeichert); Kennwerte aus den Richtwerten
    from rohrlaser import baugruppe
    from rohrlaser.baugruppe_dialog import BaugruppeDialog
    bg_tab = dict(s.tabellen, **baugruppe.richtwerte())
    d = BaugruppeDialog(s, dict(pos=900, stueck=4), s.positionen, bg_tab, s._saetze(),
                        {q["id"] for q in s.positionen[:3]})
    d.bezeichnung.setText("Rahmen R1")
    d.artikel.setText("R1-4711")
    konsole = d.knoten_neu("Konsole", 2)
    d.teil_setzen(s.positionen[2]["id"], True, konsole, 1)
    d.teil_setzen(s.positionen[0]["id"], True, "", 2)
    d.naht_neu(dict(mass=3, laenge=120, anzahl=8, heftpunkte=2, lage="PA"))
    d.naht_neu(dict(knoten=konsole, mass=5, laenge=250, anzahl=4, beidseitig=True, lage="PF"))
    d.arbeitsgang_neu(dict(name="Schleifen", zeit_min=6))
    d.arbeitsgang_neu(dict(name="Vorrichtung", satz_id=None, einmal_eur=400, umlage=baugruppe.UMLAGE_ANTEILIG,
                           anteil=25))
    d.resize(1400, 560)
    d.show()
    QApplication.processEvents()
    foto.foto("baugruppe_struktur", d, [(d.bezeichnung, 1), (d.anzahl, 2), (d.knoten_tab, 3), (d.teile_tab, 4),
                                        (d.kopf_rechts, 5)])
    d.reiter.setCurrentIndex(1)
    QApplication.processEvents()
    sp = [x.schluessel for x in d.naht_tab.spalten]
    d.naht_tab.selectRow(1)             # Detailfeld zeigt die markierte Nahtgruppe
    QApplication.processEvents()
    foto.foto("baugruppe_naehte", d, [(d.naht_tab.cellWidget(0, sp.index("verfahren")), 1),
                                      (d.naht_tab.cellWidget(0, sp.index("mass")), 2),
                                      (d.naht_tab.cellWidget(0, sp.index("heftpunkte")), 3),
                                      (d.naht_alle, 4), (d.naht_weg, 5),
                                      (d.naht_tab.cellWidget(1, sp.index("_zeit")), 6)])
    d.reiter.setCurrentIndex(2)
    QApplication.processEvents()
    sp = [x.schluessel for x in d.ag_tab.spalten]
    foto.foto("baugruppe_arbeitsgaenge", d, [(d.ag_tab.cellWidget(0, sp.index("satz_id")), 1),
                                             (d.ag_tab.cellWidget(1, sp.index("einmal_eur")), 2),
                                             (d.ag_tab.cellWidget(1, sp.index("umlage")), 3),
                                             (d.ag_tab.cellWidget(1, sp.index("fremd")), 4),
                                             (knopf(d, "Vorrichtung hinzufügen"), 5),
                                             (d.ag_tab.cellWidget(0, sp.index("bezug")), 6), (d.mengen_info, 7)])
    # Vorkalkulation (Regeln aus den Richtwerten): Rüsten, Positionieren, Wenden, Verputzen als gelbe Vorschläge
    d.stamm_felder["gewicht"].setText("18")
    d.wenden.setValue(1)
    d.vorkalkulation()
    QApplication.processEvents()
    zeile = next(r for r, a in enumerate(d.bg["arbeitsgaenge"]) if (a.get("vk") or {}).get("art") == "ruesten")
    sp = [x.schluessel for x in d.ag_tab.spalten]
    foto.foto("baugruppe_vorkalk", d, [(knopf(d, "Vorkalkulation rechnen"), 1),
                                       (d.ag_tab.cellWidget(zeile, sp.index("ruest_min")), 2), (d.wenden, 3),
                                       (d.vk_info, 4), (knopf(d, "Vorschläge bestätigen"), 5)])
    # Nahtkandidaten aus STEP (D6): wie nach dem Import mit Häkchen „als Schweißbaugruppe“
    kand = ([dict(teile=[1, 3], knoten=konsole, laenge_mm=125.7, stossart="Kehlnaht", dicke_mm=4.0)] * 4
            + [dict(teile=[1, 2], knoten="", laenge_mm=188.5, stossart="Kehlnaht", dicke_mm=3.0)] * 2
            + [dict(teile=[2, 4], knoten="", laenge_mm=60.0, stossart="Stumpfnaht", dicke_mm=5.0)])
    d.bg["vorschlaege"] = baugruppe.vorschlaege_aus_step(d.bg, kand)
    d._vorschlaege_zeigen()
    d.reiter.setCurrentIndex(1)
    d.regel_haken.setChecked(True)
    d.vorschlag_tab.resizeColumnsToContents()
    d.vorschlag_tab.selectRow(0)
    QApplication.processEvents()
    foto.foto("baugruppe_vorschlaege", d.vorschlag_rahmen, [(d.vorschlag_tab, 1), (knopf(d, "Markierte übernehmen"), 2),
                                                            (d.regel_haken, 3)])
    # Editor 2.0 (19.11.2026): Gesamtzeit von Hand mit Zeitvorschlag, Auswertung der Zeiten von Hand
    from rohrlaser import bg_zeit_dialoge, bg_zeitlernen
    d.klappen["zeit"].oeffnen(True)
    zf = d.zeit_feld
    auto_bg = d.erg["zeiten"]["auto_je_bg_min"]
    zf.felder["gesamt_min"].setText(f"{round(auto_bg * 1.26):d}")
    zf.felder["gesamt_min"].editingFinished.emit()
    zf.vorschlag_setzen(dict(min=round(auto_bg * 1.29, 1), n=18, text="18 vergleichbare Baugruppen (Stahl · MAG)"))
    QApplication.processEvents()
    foto.foto("baugruppe_gesamtzeit", d.klappen["zeit"], [(zf.felder["gesamt_min"], 1), (zf.vorschlag_w, 2),
                                                         (zf.felder["stueck_min"], 3), (zf.frei, 4)])
    zf.alles_automatisch()
    m_f = dict(naht_m=2.0, teile_n=6, gewicht_kg=25.0, naht_n=8, dicke_mm=4.0, gruppe="Stahl", verfahren="MAG")
    daten_f = []
    for nr, (auto_f, hand_f, grp, verf, kg, tag) in enumerate((
            (90, 120, "Stahl", "MAG", 18, 3), (110, 145, "Stahl", "MAG", 25, 9), (100, 135, "Stahl", "MAG", 32, 14),
            (95, 130, "Stahl", "MAG", 22, 20), (240, 290, "Stahl", "MAG", 140, 27), (60, 66, "Edelstahl", "WIG", 6, 2),
            (75, 90, "Edelstahl", "WIG", 9, 11), (130, 160, "Edelstahl", "WIG", 14, 19), (45, 44, "Aluminium", "WIG", 4, 5),
            (80, 76, "Aluminium", "WIG", 8, 16), (150, 330, "Stahl", "MAG", 60, 23), (180, 215, "Stahl", "MAG", 75, 29)), 1):
        mm_ = dict(m_f, gruppe=grp, verfahren=verf, gewicht_kg=kg)
        daten_f.append(dict(id=nr, angebot=f"2026-{400 + nr:05d}", bg_id=f"f{nr}", titel=f"Rahmen {nr}", m=mm_,
                            art=bg_zeitlernen.art_text(mm_), auto_min=float(auto_f), hand_min=float(hand_f),
                            faktor=hand_f / auto_f, status="", quelle="Gesamtzeit", kuerzel="PB", grund="",
                            vorschlag_min=None, geaendert=f"2026-10-{tag:02d}T09:00:00"))
    alt_faelle = bg_zeitlernen.faelle
    bg_zeitlernen.faelle = lambda *_a, **_k: daten_f
    try:
        ad = bg_zeit_dialoge.AuswertungDialog(s, db)
        ad.resize(980, 520)
        ad.show()
        QApplication.processEvents()
        foto.foto("baugruppe_auswertung", ad, [(ad.wahl, 1), (ad.reiter.tabBar(), 2)])
        ad.reject()
    finally:
        bg_zeitlernen.faelle = alt_faelle
    # Steckverbindung (K2-2): Reiter Steckverbindungen mit einer Verbindung zwischen zwei Teilen
    from rohrlaser import steckverbindung as sv_
    rohre_ = [t["_id"] for t in d.teile if (s.k.profile.get(t["_q"].get("profil_id")) or {}).get("form") in sv_.FORMEN]
    if len(rohre_) >= 2 and d.steck_neu(rohre_[0], rohre_[1], x=300, seite="oben"):
        d.reiter.setCurrentIndex(3)
        d.steck_tab.resizeRowsToContents()
        QApplication.processEvents()
        sp = [x.schluessel for x in d.steck_tab.spalten]
        foto.foto("baugruppe_stecken", d, [(d.steck_tab.cellWidget(0, sp.index("_auf")), 1),
                                           (d.steck_tab.cellWidget(0, sp.index("x")), 2),
                                           (d.steck_tab.cellWidget(0, sp.index("anzahl")), 3),
                                           (d.steck_tab.cellWidget(0, sp.index("_text")), 4),
                                           (knopf(d, "Steckverbindung hinzufügen"), 5)])
    d.reject()

    # 7a3) Materialanfrage (nur Foto, Schließen: nichts geöffnet)

    def anfrage_foto(d):
        d.resize(900, 680)
        QApplication.processEvents()
        d.resize(1100, 860)
        for i in range(d.weitere.count()):
            if d.weitere.item(i).data(Qt.UserRole) == "Edelstahl Süd":
                d.weitere.item(i).setCheckState(Qt.Checked)
        d.liefertermin.setText("KW 49")
        d.gueltig.setText("31.12.2026")
        QApplication.processEvents()
        foto.foto("materialanfrage", d, [(d.lieferant, 1), (d.vorlage, 2), (d.tabelle, 3), (d.liefertermin, 4),
                                         (d.weitere, 5), (d.anhaenge, 6), (d.text, 7), (d.outlook_knopf, 8)])
        return QDialog.Rejected
    s.material_anfragen(dialog=anfrage_foto)

    # 7a3b) Reiter Materialanfragen mit zwei Beispielanfragen (danach wieder entfernt)
    from rohrlaser import materialanfragen as mv_
    for lief, an, st in (("Stahlhandel Nord", "anfrage@stahl-nord.example", mv_.VERSENDET),
                         ("Edelstahl Süd", "vertrieb@edelstahl-sued.example", mv_.ENTWURF)):
        e_ = mv_.anlegen(db, s.id, dict(kennung=mv_.naechste_kennung(db, s.id, s.kopf.get("nummer")), lieferant=lief,
                                        an=an, vorlage="Stahl Rohr", betreff=f"Materialanfrage – {s.kopf.get('nummer')}",
                                        text="Sehr geehrte Damen und Herren,\n\nbitte erstellen Sie uns ein Angebot …",
                                        zeilen=["4 Stangen Quadratrohr 40 x 40 x 3, S235JRH, à 6.000 mm"],
                                        schluessel=[], anhaenge=["Materialliste.pdf"], liefertermin="KW 49",
                                        gueltig="31.12.2026", intern="Rahmenpreis prüfen", weg="outlook",
                                        weg_text="in Outlook geöffnet"), db.einstellung("benutzer_kuerzel") or "")
        if st != mv_.ENTWURF:
            mv_.status_setzen(db, s.id, e_["kennung"], st, db.einstellung("benutzer_kuerzel") or "",
                              "in Outlook gesendet")
    f.reiter.setCurrentWidget(f.materialanfragen)
    f.materialanfragen.neu_laden()
    QApplication.processEvents()
    ms_ = f.materialanfragen
    foto.foto("materialanfragen", f, [(ms_.zaehler[mv_.ENTWURF], 1), (ms_.tabelle, 2), (ms_.detail, 3),
                                      (ms_.pruefen_knopf, 4), (ms_.erneut_knopf, 5)])
    db.zusatz_setzen(s.id, mv_.SCHLUESSEL, None)
    f.angebot_oeffnen(s.id)

    # 7a4) Fenster Material … (nur Foto, Abbrechen: nichts geändert)

    def material_foto(d):
        d.resize(1320, 420)
        QApplication.processEvents()
        z = d.tabelle
        foto.foto("material_fenster", d, [((z.viewport(), z.visualItemRect(z.item(0, 0))), 1), (d.laengen[0], 2),
                                          (d.summe, 3), (d.felder[0], 4), (d.handling, 5)])

        def abmessung_foto(f):            # Doppelklick auf Stangen: Abmessungs-Fenster
            f.resize(1250, 860)
            QApplication.processEvents()
            if f.teile:
                f.teil_waehlen(f.teile[0]["ref"])
            foto.foto("abmessung_fenster", f, [(f.rolle, 1), (f.muster_tab, 2), (f.bilanz_box, 3), (f.teile_tab, 4),
                                               (f.k_drucken, 5)])
        d.zeigen = abmessung_foto
        d.oeffnen(0, 7)
        return QDialog.Rejected
    s.material_einstellen(dialog=material_foto)
    bereit()
    m = s.pos_modell
    versteckt = [i for i, (art, x) in enumerate(m.spalten) if art == "feld" and x.name in
                 ("einstiche", "stange", "satz", "je_satz", "preis_m")]
    for c in versteckt:
        s.pos_ansicht.setColumnHidden(c, True)
    spalte = {m.name(i): i for i in range(m.columnCount())}
    kopf = s.pos_ansicht.horizontalHeader()

    def kopf_marke(c):
        x = kopf.sectionViewportPosition(c)
        return (kopf, QRect(x, 0, kopf.sectionSize(c), kopf.height()))
    QApplication.processEvents()
    status = s.pos_ansicht.visualRect(m.index(1, spalte["status"]))
    foto.foto("angebot_zusatz", f, [(kopf_marke(spalte["zeit_manuell"]), 1), (kopf_marke(spalte["zusatz"]), 2),
                                    ((s.pos_ansicht.viewport(), status), 3)], ausschnitt=reiterflaeche(s))
    s._spalten_zeigen()

    # 7b) Zukaufteile in einem eigenen Angebot (A-2026-0039), damit die Preise der übrigen Bilder bleiben
    ids = {x["artikelnr"]: x["id"] for x in db.zukauf_artikel_liste()}
    sz = f.angebot_oeffnen(a1)
    bereit()

    def zukauf_ausfuellen(d):
        d.hinzufuegen(ids["Z-1001"], 4)
        d.frei_hinzufuegen("Mutter M8", 4, ek=0.08, hersteller="Muster Normteile", lieferant="Schrauben-Handel")
        d.frei_hinzufuegen("Nietmutter M8", 2, ek=0.25)        # Artikel direkt eingetippt, ohne Artikelstamm
        d.tabelle.selectRow(1)
        d.details_knopf.setChecked(True)
        d.resize(1250, 430)
        QApplication.processEvents()
        foto.foto("zukauf_dialog", d, [(d.auswahl, 1), (d.menge, 2), (d.tabelle, 3),
                                       (knopf(d, "Aus Stammdaten aktualisieren …"), 4), (d.details, 5),
                                       (d.info, 6)])
        d.accept()
        return QDialog.Accepted
    sz.zukaufteile([0], dialog=zukauf_ausfuellen)

    # Zentrale Zukaufartikelverwaltung aus (Vorgabe, 23.11.2026): Dialog nur mit Artikeln des Angebots
    db.einstellung_setzen("funktion_zukauf_stamm", "nein")
    f.funktionen_anwenden()

    def zukauf_nur_angebot(d):
        d.mehrere_hinzufuegen("Scheibe DIN 125 M8\t8\t0,02\nGriff Edelstahl; 1; 7,90; G-100; Muster GmbH")
        d.tabelle.selectRow(len(d.eintraege) - 1)
        d.resize(1250, 430)
        QApplication.processEvents()
        foto.foto("zukauf_dialog_angebot", d, [(d.auswahl, 1), (knopf(d, "▲"), 2),
                                               (knopf(d, "Mehrere hinzufügen …"), 3),
                                               (knopf(d, "Aus anderem Angebot …"), 4), (d.tabelle, 5),
                                               (d.summe, 6)])
        d.reject()
        return QDialog.Rejected
    sz.zukaufteile([0], dialog=zukauf_nur_angebot)
    db.einstellung_setzen("funktion_zukauf_stamm", "ja")
    f.funktionen_anwenden()

    def schnell_ausfuellen(d):
        d.bezeichnung.setText("Blech Lasche 80x40x5")
        d.ek.setText("2,50")
        d.aufschlag.setText("20")
        d.menge.setText("2")
        d.show()
        QApplication.processEvents()
        foto.foto("zukauf_schnell", d, [(d.bezeichnung, 1), (d.kategorie, 2), (d.ek, 3), (d.menge, 4),
                                        (d.weiter_knopf, 5)])
        d.reject()
        return QDialog.Rejected
    sz.zukauf_schnell([0], dialog=schnell_ausfuellen)

    def blech_ausfuellen(d):            # Blech-Editor: U-Profil aus 1.4301 mit Bohrungen und Langlöchern
        d.werkstoff.setCurrentText("1.4301 2B")
        d.dicke.setValue(2)
        d._vorlage(d.vorlage.findText("U-Profil"))
        d.kantlaenge.setValue(300)
        d.kontur_neu(dict(art="Bohrung", anzahl=1, d=6.6, x=40, y=56))
        d.kontur_neu(dict(art="Langloch", anzahl=1, l=20, b=8.5, x=260, y=56))
        d.stueck.setValue(20)
        d.resize(1350, 900)
        d.show()
        d.editor.leiste_unten.zaehler.setChecked(True)
        d.editor.aktualisieren()
        QApplication.processEvents()
        foto.foto("blech_editor", d, [(d.bezeichnung, 1), (d.werkstoff, 2), (d.art, 3), (d.schenkel, 4),
                                      (d.tabelle, 5), (d.skizze, 6), (d.summe, 7), (d.ok_knopf, 8),
                                      (d.ansicht3d, 9), (d.form, 10), (d.editor.baum, 11),
                                      (d.editor.meldungen, 12)])
        d.reject()
        return QDialog.Rejected
    sz.blech_neu(dialog=blech_ausfuellen)
    # Richtpreis Dreh-/Frästeil (0.9.240): Stufenwelle Ø30/20/16 × 120 mit Einstich und Fasen, 20 Stück (erfunden)
    from rohrlaser import drehfraes_preis
    from rohrlaser.drehfraes_dialog import DrehfraesDialog
    welle = dict(art="Drehteil", durchmesser=30.0, innen=0.0, laenge=120.0, volumen=50800.0,
                 merkmale=["3 Außendurchmesser (Absatz/Einstich)", "Fase/Kegel"], zusatz=[],
                 kennwerte=dict(aussen=[dict(d=30, l=40, z=20), dict(d=20, l=36, z=58), dict(d=17, l=2, z=77),
                                        dict(d=20, l=22, z=89), dict(d=16, l=20, z=110)], innen=[], einstiche=1,
                                fasen=2, radien=0, konturen=0, stirn=4, stirn_flaeche=14.1, dreh_flaeche=86.0,
                                querbohrungen=[], schluessel=0, schluessel_flaeche=0.0, frei_flaeche=0.0,
                                flaeche=100.1, wand_min=None))
    # 3D wie in der STEP (0.9.254): dieselbe Stufenwelle als STEP gemessen, Netz unverändert im Editor
    sys.path.insert(0, str(WURZEL / "tests"))
    sys.path.insert(0, str(WURZEL / "programm" / "step_messung"))
    import step_messen as sm_
    from formen_baukasten import plus as plus_, schreibe as schreibe_df, zyl as zyl_
    from rohrlaser import step as step_df
    df_tmp = tmp / "drehfraes_3d"
    df_tmp.mkdir()
    schreibe_df({"Stufenwelle": plus_(zyl_(15, 40), zyl_(10, 36, 40), zyl_(8.5, 2, 76), zyl_(10, 22, 78),
                                      zyl_(8, 20, 100))}, df_tmp)
    sm_.main(["--ausgabe", str(df_tmp / "m.txt"), "--netze", str(df_tmp / "netze"), str(df_tmp / "Stufenwelle.step")])
    mw_df = step_df.lade_netze(step_df.lies_messwerte(df_tmp / "m.txt"), df_tmp / "netze")
    netz_df = step_df.netz_der_art(dict(profilform="Drehteil", _netz=mw_df[0].get("_netz"))) if mw_df else None
    d = DrehfraesDialog(f, dict(drehfraes_preis.aus_step(welle, "S235JR", 20), eigene={"aufschlag": 10.0}),
                        db.drehfraes_einstellungen(), titel="Drehteil Ø30 × 120 mm S235JR", netz=netz_df)
    d.resize(1240, 1060)
    d.show()
    QApplication.processEvents()
    foto.foto("drehfraes_richtpreis", d, [(d.stueck, 1), (d.skizze, 2), (d.befunde, 3), (d.tabelle, 4),
                                          (d.summe, 5), (d.richtwerte, 6), (d.ansicht3d, 7)])
    d.close()
    from rohrlaser import fraesen_nach
    from rohrlaser.fraesen_nach_dialog import FraesenNachDialog
    d = FraesenNachDialog(f, dict(werkstoff="S235JR", stueck=10, gewicht=38, laenge=800, breite=450, hoehe=300,
                                  aufspannungen=1, bearbeitungen=[
                                      dict(art=fraesen_nach.PLAN, anzahl=1, l=200, b=200, t=1),
                                      dict(art=fraesen_nach.GEWINDE, anzahl=4, d=10.2, t=20),
                                      dict(art=fraesen_nach.REIBEN, anzahl=2, d=12, t=20)]),
                          db.drehfraes_einstellungen(), titel="Pos. 10 Grundrahmen geschweißt (Beispiel)")
    d.resize(1100, 800)
    d.show()
    QApplication.processEvents()
    foto.foto("fraesen_nach", d, [(d.gewicht, 1), (d.eingabe, 2), (d.summe, 3)])
    d.close()
    sz.optimieren()
    reiter_waehlen(sz, "Zukaufteile")
    bereit()
    foto.foto("angebot_zukaufteile", f, [(tab_rect(sz.reiter, "Zukaufteile"), 1), (sz.zukauf_info, 2),
                                         (sz.zukauf_ansicht, 3)], ausschnitt=reiterflaeche(sz))
    f.angebot_schliessen(a1)
    # Preisänderung der Schraube (12,00 → 12,80 € je 100 St): Protokoll und betroffenes Angebot
    art = db.zukauf_artikel(ids["Z-1001"])
    bez = art.pop("bezuege")
    bez[0]["preise"] = [dict(ab=1, preis=12.80), dict(ab=1000, preis=10.50)]
    db.zukauf_speichern(ids["Z-1001"], art, bez)
    f.reiter.setCurrentWidget(f.zukauf)
    f.zukauf.unter.setCurrentWidget(f.zukauf.preise)
    bereit()
    pr = f.zukauf.preise
    foto.foto("zukauf_preise", f, [(tab_rect(f.zukauf.unter, "Preisänderungen"), 1), (pr.tabelle, 2),
                                   (pr.tab_betroffen, 3), (pr.k_oeffnen, 4), (pr.k_aktualisieren, 5)])
    # CSV-Import: Vorschau mit einer geänderten, einer neuen und einer fehlerhaften Zeile
    from rohrlaser import zukauf_csv
    from rohrlaser.zukauf_preise import CsvImportDialog
    text = zukauf_csv.exportieren(db.zukauf_artikel_liste()).lstrip("\ufeff").splitlines()
    kopf_csv = text[0].split(";")
    spalte_csv = {zukauf_csv.titel(n): n for n in zukauf_csv.ARTIKEL_SPALTEN + zukauf_csv.BEZUG_SPALTEN}

    def csv_zeile(**w):
        return ";".join(w.get(spalte_csv[t], "") for t in kopf_csv)
    inhalt = "\n".join([text[0], text[1].replace("ab 1: 12,80", "ab 1: 13,20"),
                        csv_zeile(artikelnr="Z-1003", bezeichnung="Unterlegscheibe 6,4 verzinkt",
                                  kategorie="Schrauben und Muttern", einheit="Stück",
                                  lieferant="Schraubenhandel Beispiel", preiseinheit="100", preise="ab 1: 1,90"),
                        csv_zeile(artikelnr="Z-1004", bezeichnung="Federring M6", lieferant="Schraubenhandel Beispiel",
                                  preise="ab 1: -0,50")])
    v = zukauf_csv.vorschau(inhalt, db.zukauf_artikel_liste(), db.zukauf_kategorien())
    d = CsvImportDialog(f, db, v, "Zukaufartikel.csv")
    d.resize(1250, 330)
    d.show()
    QApplication.processEvents()
    foto.foto("zukauf_csv", d, [(d.zusammenfassung, 1), (d.tabelle, 2), (d.importieren_knopf, 3)])
    d.reject()
    f.zukauf.unter.setCurrentWidget(f.zukauf.artikel)
    s = f.angebot_oeffnen(haupt)

    # 8) Staffeln: Gestelle als Satz
    for menge, bem in ((1, "Einzelgestell"), (2, "Anfrage"), (5, "kleine Serie"), (10, "Rahmenauftrag")):
        db.staffel_neu(haupt, dict(schluessel="MG 2000", menge=menge, bezeichnung=bem))
    s.neu_laden()
    reiter_waehlen(s, "Staffeln")
    bereit()
    st = s.st_seite
    foto.foto("staffeln_vorher", f, [(knopf(s, "Neue Stufe …"), 1), (knopf(s, "Stufe bearbeiten …"), 2),
                                     (s.staffel_ansicht, 3), (knopf(s, "Staffelpreise rechnen"), 4)],
              ausschnitt=reiterflaeche(s))
    s.staffelpreise_rechnen()

    def stufe_setzen(zeile, **werte):
        stufe = st.modell.daten[zeile]
        alt = {x.name: stufe.get(x.name) for x in staffeln.EINSTELLUNG_FELDER if x.name != "meterpreise"}
        mengen = [(staffeln.txt(z["schluessel"]), z["menge"], z.get("bis")) for z in s.stufen
                  if z.get("stufe_id") == stufe["id"]]
        st.stufe_speichern(stufe["id"], dict(alt, **werte), staffeln.meterpreise(stufe), mengen)
    for zeile, zuschlag in enumerate((20, 15, 10, 5)):      # Materialzuschlag je Stufe (Beispiel)
        stufe_setzen(zeile, mat_zuschlag=zuschlag)
    from rohrlaser.staffel_seite import StufeDialog
    d = StufeDialog(st, st.modell.daten[0])
    d.felder["gewinn"].setText("12")
    d.show()
    QApplication.processEvents()
    # Fenster der Stufe wie ein eigenes Angebot (24.11.2026): Positionen, Kalkulation, Schnittplan, Einstellungen
    foto.foto("staffel_positionen", d, [(d.kopf, 1), (d.reiter.tabBar(), 2), (d.mengen, 3), (d.summenzeile, 4),
                                        (d.rechnen_knopf, 5)])
    d.zeigen(d.felder["gewinn"].parentWidget())
    QApplication.processEvents()
    foto.foto("staffel_stufe", d, [(d.felder["gewinn"], 1), (d.felder["fracht"], 2), (d.erweitert, 3),
                                   (d.gruppen["Einstellungen"].tabBar(), 4)])
    d.reject()
    d = StufeDialog(st, st.modell.daten[0])          # Kalkulation und Zeiten der Stufe (09.11.2026)
    d.show()
    e = d.ergebnis
    d.zeigen(e.kalk_seite)
    QApplication.processEvents()
    foto.foto("staffel_kalkulation", d, [(e.stand, 1), (e.summen, 2), (e.preis, 3), (e.kompakt_haken, 4),
                                         (e.kompakt_ansicht, 5)])
    d.zeigen(e.zeiten_seite)
    QApplication.processEvents()
    foto.foto("staffel_zeiten", d, [(e.zeiten, 1), (e.zeit_summen, 2)])
    d.zeigen(e.werte_seite)
    QApplication.processEvents()
    foto.foto("staffel_werte", d, [(e.werte, 1)])
    d.reject()
    st.vorher = {}
    st.stand()
    oben_vorher = s.teiler.sizes()
    s.teiler.setSizes([0, sum(oben_vorher)])          # Kopf des Angebots zuklappen: mehr Platz fürs Ergebnis
    st.teiler.setSizes([140, 2000])
    baum = st.baum
    baum.collapseAll()
    baum.zeile("material").setExpanded(True)
    QApplication.processEvents()
    def rect(schl):
        r = baum.visualItemRect(baum.zeile(schl))
        r.setWidth(baum.columnWidth(0))
        return (baum.viewport(), r)
    foto.foto("staffeln", f, [((st.ansicht.viewport(), st.ansicht.visualRect(st.modell.index(0, 3))), 1),
                              (rect("material"), 2), (rect("selbst"), 3), (rect("vk"), 4), (rect("brutto"), 5),
                              (st.vergleich, 6), (st.info, 7)], ausschnitt=reiterflaeche(s))
    stufe_setzen(3, ruesten=staffeln.SEPARAT, neben_einheit=12)
    for schl in ("fertigung", "ruesten", "gemeinkosten"):
        baum.zeile(schl).setExpanded(True)
    baum.zeile("material").setExpanded(False)
    QApplication.processEvents()
    baum.scrollToItem(baum.zeile("fertigung"), QAbstractItemView.PositionAtTop)
    QApplication.processEvents()
    foto.foto("staffeln_details", f, [(rect("fertigung"), 1), (rect("ruesten"), 2), (rect("gemeinkosten"), 3),
                                      (rect("einmalig"), 4), (rect("aenderung"), 5)], ausschnitt=reiterflaeche(s))
    st.ansicht.setCurrentIndex(st.modell.index(min(2, st.modell.rowCount() - 1), 0))   # Stangen der Stufe 3
    st.ergebnis_reiter.setCurrentIndex(1)
    QApplication.processEvents()
    foto.foto("staffeln_stangen", f, [(st.ergebnis_reiter.tabBar(), 1), (st.stangen_titel, 2), (st.stangen.tabelle, 3),
                                      (st.stangen.stangen_seite, 4)], ausschnitt=reiterflaeche(s))
    st.ergebnis_reiter.setCurrentIndex(0)
    s.teiler.setSizes(oben_vorher)

    # 8a) Nachkalkulation nach dem Auftrag: eine Stange QR 40x40x3 mehr, Laser etwas länger, Rechnung Verzinkerei
    reiter_waehlen(s, "Nachkalkulation")
    nk = s.nachkalk
    gr = {g["profil"]: g for g in __import__("rohrlaser.nachkalkulation", fromlist=["x"]).gruppen(
        s.ergebnis, s.kopf, s.positionen, s.k, s.tabellen)}
    soll = {z["text"]: z for z in nk.vergleich.zeilen}
    nk.setzen(dict(laser_h=round(soll["Laserzeit"]["soll_menge"] * 1.15, 2), ruest_min=75,
                   zusatz=round(soll["Gewinde und Zusatzarbeiten"]["soll"] + 38, 2), sonstiges=24.0,
                   bemerkung="Stiele nachgeschnitten, Verzinkerei-Rechnung 4711"),
              {g["schluessel"]: g["soll"] + (1 if p == "QR 40x40x3" else 0) for p, g in gr.items()},
              {g["schluessel"]: round(g["meterpreis"] * 1.06, 2) for p, g in gr.items() if p == "QR 40x40x3"})
    nk.bereich("Übersicht")
    bereit()
    foto.foto("nachkalkulation", f, [(nk.status_chip, 1), (nk.leiste, 2), (nk.bereiche.tabBar(), 3),
                                     (nk.vergleich_ansicht, 4), (nk.weitere, 5)],
              ausschnitt=reiterflaeche(s))

    # 9) Ausgabe
    reiter_waehlen(s, "Positionen")
    bereit()
    unterkante = knopf(s, "Angebot (PDF)").mapTo(f, QPoint(0, 0)).y() + 34
    oberkante = knopf(s, "Angebot (PDF)").mapTo(f, QPoint(0, 0)).y() - 10
    oberkante = min(oberkante, s.schritte.mapTo(f, QPoint(0, 0)).y() - 6)
    unterkante = max(unterkante, s.schritte.mapTo(f, QPoint(0, 0)).y() + s.schritte.height() + 6)
    foto.foto("ausgabe_leiste", f, [(knopf(s, "Angebot (PDF)"), 1), (knopf(s, "Ausgaben"), 2), (s.schritte, 3)],
              ausschnitt=QRect(0, oberkante, f.width(), unterkante - oberkante))
    pdfs = dict(angebot=s.angebot_pdf(), werkstatt=s.werkstatt_pdf(), kalkulation=s.kalkulation_pdf(),
                nachkalkulation=s.nachkalk.pdf())
    s.csv_export()
    seiten = {}
    for art, pfad in pdfs.items():
        info = subprocess.run(["pdfinfo", str(pfad)], capture_output=True, text=True, check=True).stdout
        n = int(next(z.split()[-1] for z in info.splitlines() if z.startswith("Pages:")))
        seiten[art] = n
        for nr in range(1, n + 1):
            pdf_seite(pfad, foto, f"pdf_{art}_{nr}", nr)
    # je Angebot ein Ordner (angebotsordner.py): Ordnername + Dateien darin
    ordner = Path(pdfs["angebot"]).parent
    ablage = [ordner.name + "\\"] + sorted(p.name for p in ordner.iterdir() if p.is_file())

    # 10) STEP-Import in ein neues Angebot (Testteile aus tests/step)
    neu = db.angebot_neu(dict(kunde="Stahlbau Ostermann", kundennr="10588", bemerkung="Teile laut Zeichnung (STEP)"))
    s2 = f.angebot_oeffnen(neu)
    f.stumm = False

    def pruefen_ausfuellen():                            # nach der Messung: Prüfdialog mit der Rohrliste
        d = QApplication.activeModalWidget()
        if not isinstance(d, StepPruefDialog):
            QTimer.singleShot(50, pruefen_ausfuellen)
            return
        d.resize(1300, 620)
        d.alle_setzen("S235-10219", 10)                  # „Für alle“
        d.zeile_setzen("T05_RR33-7x2-6_L500", stueck=25)
        d.zeile_setzen("T04_RE60x40x3_Gehrung", werkstoff="S355-10219")
        d.datei_waehlen(1)                               # mit ▶ zur zweiten Datei (T02 mit Bohrung)
        d.baum.setCurrentItem(next(z.it for z in d.zeilen if z.datei == d.datei))
        bereit()
        foto.foto("step_pruefen", d, [(d.kopf, 1), (d.baum, 2), (d.leiste, 3)])
        f.stumm = True                                   # danach keine Rückfragen mehr
        d.accept()
    QTimer.singleShot(100, pruefen_ausfuellen)
    s2.step_importieren([str(p) for p in STEP])
    f.stumm = True
    bereit()
    s2.zeige_step.setChecked(True)
    foto.foto("step_positionen", f, [(s2.spalten_knopf, 1)])     # STEP-Werte stehen im Menü Weitere Spalten (B3)
    d3 = s2.ansicht_3d(6)                                # 3D-Ansicht: T07 mit Innenkontur und Gravur
    d3.resize(1150, 560)
    d3.show()
    bereit()
    foto.foto("step_3d", d3, [(d3.ansicht.knoepfe, 1)])
    d3.close()
    # 10a) Offen gezeichnetes Rohr (U mit Gehrung, tests/step_offen): aus dem Rohr mit Stegen, Art umschaltbar, Stege rot
    sys.path.insert(0, str(WURZEL / "programm" / "step_messung"))
    import step_messen
    from rohrlaser import step as step_
    offen_tmp = tmp / "step_offen"
    offen_tmp.mkdir()
    step_messen.main(["--ausgabe", str(offen_tmp / "m.txt"), "--netze", str(offen_tmp / "netze"),
                      str(WURZEL / "tests" / "step_offen" / "OR1_U_offen_RE60x40x3.step")])
    mw = step_.lade_netze(step_.lies_messwerte(offen_tmp / "m.txt"), offen_tmp / "netze")
    for m_ in mw:   # U mit scharfen Schenkelenden ist seit 0.9.249 ein Kantteil: in der Spalte Art aus dem Rohr gewählt
        if m_.get("profilform") == "Blech gekantet" and step_.geschlossen(m_):
            step_.rohr_wechseln(m_)
    d = StepPruefDialog(f, mw, db.kontext(), "S235-10219", 1)
    d.resize(1300, 560)
    d.show()
    z = d.zeilen[0]
    d.baum.setCurrentItem(z.it)
    d._zeigen(z.it)
    bereit()
    foto.foto("step_offenes_rohr", d, [(d.baum.itemWidget(z.it, d.SP_ART), 1), (d.baum.itemWidget(z.it, d.SP_PROFIL), 2),
                                       (d.ansicht, 3)])
    d.reject()
    # 10b) Art wählen (0.9.254): kurzer dicker Kant-Winkel 40 × 40 × 8 mit Biegeradius – Kantteil (vorher Frästeil),
    # Spalte Art mit Blech / Rohr/Profil / Dreh-/Frästeil, Grund in der Hinweisspalte, 3D
    sys.path.insert(0, str(WURZEL / "tests"))
    import erzeuge_testteile as et_
    from formen_baukasten import schreibe as schreibe_
    art_tmp = tmp / "art_auswahl"
    art_tmp.mkdir()
    schreibe_({"Winkel_40x40x8": et_.profil([(0, 0), (40, 0), (40, 8), (8, 8), (8, 40), (0, 40)], 100,
                                            {(0, 0): 16, (8, 8): 8})}, art_tmp)
    step_messen.main(["--ausgabe", str(art_tmp / "m.txt"), "--netze", str(art_tmp / "netze"), "--flachstahl-bis",
                      "0", str(art_tmp / "Winkel_40x40x8.step")])
    mw = step_.lade_netze(step_.lies_messwerte(art_tmp / "m.txt"), art_tmp / "netze")
    d = StepPruefDialog(f, mw, db.kontext(), "S235-10219", 1, db.zukauf_artikel_liste())
    d.resize(1300, 560)
    d.show()
    z = d.zeilen[0]
    d.baum.setCurrentItem(z.it)
    d._zeigen(z.it)
    bereit()
    art_cb = d.baum.itemWidget(z.it, d.SP_ART)
    foto.foto("art_auswahl", d, [(art_cb, 1), (d.baum, 2), (d.ansicht, 3)])
    d.reject()
    # 3D-Ansichten (3E-11): Leiste, Würfel, Messen mit Kernwerten (Bohrungsmitte zur Kante) und Mess-Tafel
    from rohrlaser import ansicht3d as a3d, rohr3d, schneidweg as sw_
    w3 = a3d.Ansicht3DMitKnoepfen()
    w3.resize(1000, 560)
    w3.setzen(rohr3d.netz(dict(a={"winkel": 30}, b={}, konturen=[
        dict(art=sw_.BOHRUNG, anzahl=1, d=10, x=100), dict(art=sw_.LANGLOCH, anzahl=1, l=30, b=10, x=200,
                                                         seite="vorne")]),
        dict(form="Quadratrohr", a=40, b=40, wand=3, profil_id="QR 40x40x3"), 300), "QR 40×40×3, 300 mm")
    w3.show()
    bereit()
    a3 = w3.ansicht
    a3.messen_setzen(True)
    geo, bp = a3.geometrie(), a3.bildpunkt()
    kante = max(geo.geraden, key=lambda g: g["laenge"] if abs(g["r"][2]) > 0.99 and g["a"][1] > 15 else 0)
    for v in (geo.kreise[0]["m"], kante["mitte"]):
        x, y, _ = bp(v)
        a3.klicken(x, y)
    w3.leiste.stand()
    bereit()
    foto.foto("ansicht_3d_messen", w3, [(w3.leiste.blick_knopf, 1), (w3.leiste.darstellung, 2),
                                        (w3.leiste.perspektive, 3), (a3.tafel, 4), (w3.wuerfel, 5)])
    w3.close()
    reiter_waehlen(s2, "STEP-Protokoll")
    foto.foto("step_protokoll", f, ausschnitt=reiterflaeche(s2))
    s2.optimieren()
    reiter_waehlen(s2, "Positionen")
    s2.zeige_step.setChecked(False)
    bereit()
    foto.foto("step_optimiert", f)

    # 11) Baugruppe (mehrere Teile in einer STEP) als Satz: oben im Prüfdialog 4 Sätze eintragen
    gestell = db.angebot_neu(dict(kunde="Stahlbau Ostermann", kundennr="10588", bemerkung="Gestell als Baugruppe (STEP)"))
    s3 = f.angebot_oeffnen(gestell)
    f.stumm = False

    def satz_ausfuellen():                               # nach der Messung: Prüfdialog mit Feld „Sätze“
        d = QApplication.activeModalWidget()
        if not isinstance(d, StepPruefDialog):
            QTimer.singleShot(50, satz_ausfuellen)
            return
        d.resize(1300, 520)
        d.satz_knopf.setChecked(True)
        d.satz_spin.setValue(4)
        d.baugruppe_zeigen(d.datei)                      # 3D: ganze Baugruppe
        bereit()
        foto.foto("step_satz_pruefen", d, [(d.satz_feld, 1), (d.baum, 2), (d.ansicht, 3)])
        f.stumm = True
        d.accept()
    QTimer.singleShot(100, satz_ausfuellen)
    s3.step_importieren([str(BAUGRUPPE)], werkstoff="S235-10219")
    f.stumm = True
    bereit()
    spalten = [i for i, (art, x) in enumerate(s3.pos_modell.spalten) if art == "feld" and x.name in ("satz", "je_satz", "stueck")]
    s3.pos_ansicht.scrollTo(s3.pos_modell.index(0, max(spalten)))
    QApplication.processEvents()
    foto.foto("step_satz_positionen", f, [(s3.pos_ansicht, 1)])

    # 11a1) Sätze abheben (27.10.2026): zwei Sätze und Einzelteile, Positionsliste und kompakte Kalkulation
    mix = db.angebot_neu(dict(kunde="Stahlbau Ostermann", kundennr="10588", bemerkung="Gestelle und Einzelteile"))
    mg, vm = vorlagen["ABN-02"]["positionen"], vorlagen["ABN-03"]["positionen"]
    for nr, p, satz, saetze, stueck in [(10, mg[0], "Gestell MG 2000", 4, None), (20, mg[1], "Gestell MG 2000", 4, None),
                                        (30, mg[2], "Gestell MG 2000", 4, None), (40, mg[4], None, None, None),
                                        (50, vm[0], "Tischgestell VM", 10, 40), (60, vm[1], "Tischgestell VM", 10, 40),
                                        (70, mg[5], None, None, None)]:
        werte = dict(pos=nr, artikel=p["artikel"], bezeichnung=p["bezeichnung"], profil_id=p["profil"],
                     werkstoff_id=p["werkstoff"], laenge=p["laenge"], stueck=stueck or p["stueck"],
                     schneidweg=p["schneidweg"], einstiche=p["einstiche"])
        if satz:
            werte.update(satz=satz, je_satz=werte["stueck"] // saetze)
        db.position_neu(mix, werte)
    s6 = f.angebot_oeffnen(mix)
    s6.optimieren()
    reiter_waehlen(s6, "Positionen")
    bereit()
    v6, m6 = s6.pos_ansicht, s6.pos_modell
    sp = next(c for c in range(m6.columnCount()) if m6.name(c) == "satz")
    unten = v6.viewport().mapTo(f, QPoint(0, v6.rowViewportPosition(6) + v6.rowHeight(6))).y() + 4
    oben = v6.mapTo(f, QPoint(0, 0)).y() - 4
    kopf6 = v6.verticalHeader()
    foto.foto("satz_abheben", f, [((v6.viewport(), v6.visualRect(m6.index(0, sp))), 1),
                                  ((kopf6, QRect(0, kopf6.sectionViewportPosition(0), kopf6.width(),
                                                 3 * kopf6.defaultSectionSize())), 2)],
              ausschnitt=QRect(0, oben, f.width() - s6.uebersicht_rahmen.width() - 10, unten - oben))
    reiter_waehlen(s6, "Kalkulation")
    k6 = s6.kompakt_ansicht
    unten = k6.mapTo(f, QPoint(0, k6.rowViewportPosition(6) + k6.rowHeight(6) + k6.horizontalHeader().height())).y() + 4
    oben = k6.mapTo(f, QPoint(0, 0)).y() - 4
    foto.foto("satz_kalkulation", f, ausschnitt=QRect(0, oben, f.width() - s6.uebersicht_rahmen.width() - 10,
                                                      unten - oben))
    f.angebot_schliessen(mix)

    # 11a2) Strukturbaum mit 3D im Baugruppen-Editor (D1): Teile des Gestells, ein Teil in einer Unterbaugruppe
    from rohrlaser.baugruppe_dialog import BaugruppeDialog
    d = BaugruppeDialog(s3, dict(pos=900, stueck=4), s3.positionen, s3.tabellen, s3._saetze(),
                        {q["id"] for q in s3.positionen}, netze=db.netze(s3.id))
    d.bezeichnung.setText("Gestell T08")
    seite_kn = d.knoten_neu("Seitenteil", 2)
    erstes = next((t for t in d.teile if t.get("drin") and (t.get("je") or 1) % 2 == 0),
                  next(t for t in d.teile if t.get("drin")))
    d.teil_verschieben(erstes["_id"], seite_kn)
    d.resize(1400, 700)
    d.show()
    d.baum.setCurrentItem(d.baum_items[("knoten", seite_kn)])
    QApplication.processEvents()
    foto.foto("baugruppe_baum", d, [(d.baum, 1), ((d.baum.viewport(), d.baum.visualItemRect(
        d.baum_items[("knoten", seite_kn)])), 2), (d.ansicht3d, 3)])
    d.reject()

    # 11b) Bohrungen prüfen: Rechteckrohr mit Senkungen und Flowdrill (K04), Dialog per Doppelklick
    from rohrlaser.zusatz_fenster import ZusatzFenster
    senk = db.angebot_neu(dict(kunde="Stahlbau Ostermann", kundennr="10588", bemerkung="Senkungen und Flowdrill"))
    s4 = f.angebot_oeffnen(senk)
    s4.step_importieren([str(SENKUNG)], werkstoff="S235-10219")
    bereit()

    def bohrbild_ausfuellen():
        fenster = QApplication.activeModalWidget()
        if not isinstance(fenster, ZusatzFenster) or fenster.bohr is None:      # Reiter Bohrungen und Gewinde (Z3)
            QTimer.singleShot(50, bohrbild_ausfuellen)
            return
        d = fenster.bohr
        d.setzen(0, "bestätigt", gravur=True)            # Senkung bestätigt, Senk-Ø gravieren
        d.setzen(1, "bestätigt")                         # Flowdrill M8 bestätigt
        bereit()
        foto.foto("bohrbild_dialog", fenster, [(d.tabelle, 1), (knopf(d, "Alle bestätigen"), 2), (d.hand, 3),
                                               (d.auswirkung, 4)])
        fenster.reject()
    QTimer.singleShot(100, bohrbild_ausfuellen)
    s4.bohrungen_pruefen([0])

    # 11c) Anbauteile prüfen: Rechteckrohr mit Kopfplatte, Mutter und Lasche an der Ecke (A11) im Prüfdialog
    anb = db.angebot_neu(dict(kunde="Stahlbau Ostermann", kundennr="10588", bemerkung="Rohr mit Anbauteilen"))
    s5 = f.angebot_oeffnen(anb)
    f.stumm = False

    def anbau_ausfuellen():
        d = QApplication.activeModalWidget()
        if not isinstance(d, StepPruefDialog):
            QTimer.singleShot(50, anbau_ausfuellen)
            return
        d.resize(1500, 560)
        d.alle_setzen("S235-10219", 10)
        d.baum.setCurrentItem(d.zeilen[0].it)
        for c in (1, d.SP_PROFIL, d.SP_WERKSTOFF, d.SP_STUECK, d.SP_KONTUREN):     # Platz für die Spalte Anbauteile
            d.baum.setColumnHidden(c, True)
        d.baum.setColumnWidth(d.SP_ANBAU, 260)
        d.ansicht.modus_setzen("Original")
        bereit()
        foto.foto("anbau_pruefen", d, [(d.baum, 1), (d.ansicht.modi, 2), (d.ansicht.info, 3)])
        for c in (1, d.SP_PROFIL, d.SP_WERKSTOFF, d.SP_STUECK, d.SP_KONTUREN):
            d.baum.setColumnHidden(c, False)
        a = d.anbau_pruefen(0, dialog=True)
        a.resize(1000, 330)
        nr = next(i for i, x in enumerate(a.liste) if x.get("vertrauen") == "prüfen")
        a.setzen(nr, art="Lasche")                       # an der Ecke erkannt: Art von Hand korrigiert
        a.show()
        bereit()
        foto.foto("anbau_dialog", a, [(a.tabelle, 1), (knopf(a, "Alle bestätigen"), 2), (a.ohne, 3),
                                      (a.auswirkung, 4)])
        a.alle_bestaetigen()
        a.accept()
        d.anbau_uebernehmen(0, a.ergebnis)
        d.ansicht.modus_setzen("Gravurkonturen")
        bereit()
        foto.foto("anbau_gravur", d.ansicht, [(d.ansicht.modi, 1)])
        d.ansicht.modus_setzen("Original")
        f.stumm = True
        d.accept()
    QTimer.singleShot(100, anbau_ausfuellen)
    s5.step_importieren([str(ANBAU)], werkstoff="S235-10219")
    f.stumm = True
    bereit()
    c = next(i for i, (art, _) in enumerate(s5.pos_modell.spalten) if art == "anbau")
    s5.pos_ansicht.scrollTo(s5.pos_modell.index(0, c))
    QApplication.processEvents()
    foto.foto("anbau_position", s5.pos_ansicht, ausschnitt=QRect(0, 0, s5.pos_ansicht.width(), 90))

    # Sicherung wiederherstellen: einige Sicherungen verschiedener Art, Ordner wie unter Windows
    from rohrlaser.sicherung_dialog import WiederherstellenDialog
    for zusatz in (None, "vor_update", None, "beenden"):
        db.sicherung(zusatz=zusatz)
    w = WiederherstellenDialog(f)
    for r in range(w.tabelle.rowCount()):
        w.tabelle.item(r, 5).setText(r"C:\Rohrlaser\Daten\Sicherung")
    w.tabelle.resizeColumnsToContents()
    w.resize(860, 330)
    w.show()
    QApplication.processEvents()
    foto.foto("sicherung_wiederherstellen", w, [(w.tabelle, 1), (w.ok, 2)])
    w.close()

    # Update aus .rlupdate: Prüfdialog vor dem Einspielen (Stände nur als Beispiel)
    from rohrlaser import update_fenster
    m = update_fenster.frage(f, dict(version="0.3.0", stand=64, datum="2026-10-22",
                                     aenderung="Updates nur noch aus .rlupdate"),
                             dict(version="0.3.0", stand=61, datum="2026-10-20"))
    m.show()
    QApplication.processEvents()
    foto.foto("update_hinweis", m, [(m.jetzt, 1)])
    m.close()

    # Update-Center (Hilfe → Update-Center …): Stand nach einer Suche im Update-Ordner (Stände nur als Beispiel)
    from rohrlaser import update_center, update_quellen
    from rohrlaser import update as upd
    beispiel = upd.Dateiliste(dict(version="0.9.410", stand=2100, datum="2026-11-20", dateien={}, pakete={}))
    ordner_q = update_quellen.Quelle(r"\\server\Rohrlaser\Updates\Kalkulation\Update.json", r"\\server\Rohrlaser\Updates")
    ordner_q.art = "ordner"
    alt_suche, alt_lokal = f.updater.letzte_suche, f.updater.lokal
    f.updater.lokal = dict(version="0.9.405", stand=2080, datum="2026-11-18")
    f.updater.letzte_suche = dict(beste=(ordner_q, beispiel), ergebnisse=[
        (ordner_q, beispiel, None)])
    c = update_center.UpdateCenter(f)
    c.resize(900, 560)
    c.show()
    QApplication.processEvents()
    foto.foto("update_center", c, [(c.l_verfuegbar, 1), (c.k_datei, 2), (c.k_ordner, 3), (c.k_zurueck, 4),
                                    (c.reiter.tabBar(), 5)])
    c.close()
    f.updater.letzte_suche, f.updater.lokal = alt_suche, alt_lokal

    # Lizenz: Dialog Hilfe → Lizenz … mit einer Beispiel-Lizenz (Wegwerfschlüssel, Rechner-ID nur als Beispiel)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from rohrlaser import lizenz
    from rohrlaser.lizenz_dialog import LizenzDialog
    privat, rid = Ed25519PrivateKey.generate(), "RL-7F3A-91C2-0B5D-E4A8"
    heute = datetime.date.today()
    inhalt = dict(lizenz_id=f"L-{heute.year}-0007", art="benutzer", inhaber="Max Mustermann", firma="Musterbau GmbH",
                  ausgestellt=heute.isoformat(), gueltig_ab=heute.isoformat(),
                  gueltig_bis=(heute + datetime.timedelta(days=182)).isoformat(), rechner=[rid],
                  funktionen=["alle"], test=False, schluessel_id="B1", hinweis="")
    lordner = Path(tempfile.mkdtemp(prefix="lizenz_bild_"))
    (lordner / lizenz.AKTIV).write_text(json.dumps(dict(format=1, inhalt=inhalt, signatur=lizenz.signieren(
        inhalt, privat))), encoding="utf-8")
    stelle = lizenz.LizenzStelle(lordner, None, {"B1": lizenz.oeffentlich_text(privat)}, rid, durchsetzung=True)
    stelle.pruefen()
    d = LizenzDialog(f, stelle, stumm=True)
    d.show()
    QApplication.processEvents()
    foto.foto("lizenz_dialog", d, [(d.status, 1), (d.rechner, 2), (knopf(d, "Kopieren"), 3),
                                   (knopf(d, "E-Mail an Patrick …"), 4), (knopf(d, "Lizenzdatei laden …"), 5)])
    d.close()

    # Hauptadmin-Lizenz (12.11.2026): Anmeldefenster beim Start (Wegwerfschlüssel, Beispielpasswort nur für das Bild)
    from rohrlaser import hauptadmin
    from rohrlaser.anmelde_fenster import AnmeldeDialog
    ha_ordner = Path(tempfile.mkdtemp(prefix="hauptadmin_bild_"))
    (ha_ordner / hauptadmin.DATEI).write_text(json.dumps(hauptadmin.erstellen(
        "Patrick", "Beispiel-Passwort-1", privat, "B1", f"HA-{heute.year}-0001", kdf=dict(n=2 ** 14))),
        encoding="utf-8")
    ha_stelle = lizenz.LizenzStelle(ha_ordner, None, {"B1": lizenz.oeffentlich_text(privat)}, rid, durchsetzung=True)
    ha_stelle.sperre_orte = [ha_ordner / hauptadmin.ANMELDUNG]
    d = AnmeldeDialog(ha_stelle, f)
    d.show()
    QApplication.processEvents()
    foto.foto("hauptadmin_anmeldung", d, [(d.info, 1), (d.passwort, 2), (d.anmelden, 3), (d.beenden, 4)])
    d.close()

    # Erste Schritte (Verbesserungsplan 06.11.2026, B4): Hilfe → Erste Schritte … mit dem Stand des Beispiels
    d = f.erste_schritte()
    d.show()
    QApplication.processEvents()
    foto.foto("erste_schritte", d, [(d.haken["firma"], 1), (d.knoepfe["preise"], 2)])
    d.close()

    # 12) Frachtkosten (Beispieldaten BEISPIEL)
    fb = f.fracht
    f.bereich.sperren()
    fb.zeigen(fb.zonen)
    bereit()
    foto.foto("fracht_gesperrt", f, [(f.bereich.unter.eintrag_rect(f.bereich.unter.tabText(
                                         f.bereich.unter.indexOf(fb.zonen))), 1), (f.bereich.passwort, 2),
                                     (knopf(f.bereich, "Als Admin freischalten …"), 3)])
    f.bereich.oeffnen(db.einstellung("passwort"))
    db.einstellung_setzen("absender_plz", "34117")
    fb.zeigen(fb.rechner)
    r = fb.rechner
    r.abs_plz.setText("34117")
    r.kunde.setCurrentText("10233 – Anlagenbau Hessler")
    r.plz.setText("25980")
    r.versandart.setCurrentText("Stückgut")
    r.netto.setValue(486)
    r.erweitert.aufklappen(True)
    r.max_laenge.setText("2150")
    r.packvorschlag()
    r.leistungen["AVIS-BSP"][0].setChecked(True)
    r.rechnen()
    bereit()
    foto.foto("fracht_rechner", f, [(fb.pflegen_knopf, 1), (r.plz, 2), (r.zone, 3),
                                    (r.netto, 4), (r.lht_tabelle, 5), (knopf(r, "Packvorschlag"), 6),
                                    (r.leistungen_box, 7), (r.anzeige, 8), (r.speichern_knopf, 9)])
    r.speichern()
    r.versandart.setCurrentText("Palettenversand")
    r.plz.setText("81241")
    r.lht_tabelle.setRowCount(0)
    r.lht_neu("EUR", 2)
    r.lht_neu("GB", 1)
    r.rechnen()
    r.bezeichnung.setText("Gestelle Hessler")
    r.speichern()
    f.resize(1024, 700)
    QApplication.processEvents()
    bereit()
    foto.foto("fracht_schmal", f)
    f.resize(1280, 760)
    QApplication.processEvents()
    fb.zeigen(fb.zonen)
    fb.zonen.test_plz.setText("25980")
    bereit()
    foto.foto("fracht_zonen", f, [(fb.zonen.test_plz, 1), (knopf(fb.zonen, "CSV exportieren"), 2),
                                  (knopf(fb.zonen, "CSV importieren"), 3), (tab_rect(fb.zonen.oben, "Länder"), 4),
                                  (fb.zonen.standard_knopf, 5)])
    fb.zeigen(fb.tarife)
    t = fb.tarife.tarife
    t.ansicht.setCurrentIndex(t.filter.index(1, 0))
    bereit()
    foto.foto("fracht_tarife", f, [(knopf(fb.tarife, "Neue Version …"), 1), (fb.tarife.preis_titel, 2),
                                   (fb.tarife.alle, 3)])
    fb.zeigen(fb.lht)
    bereit()
    foto.foto("fracht_lht", f)
    fb.zeigen(fb.zuschlaege)
    bereit()
    foto.foto("fracht_zuschlaege", f, [(tab_rect(fb.zuschlaege.unter, "Dieselpreise"), 1),
                                       (tab_rect(fb.zuschlaege.unter, "Dieselstaffel"), 2),
                                       (tab_rect(fb.zuschlaege.unter, "Währungen"), 3)])
    fb.zeigen(fb.dienstleister)
    bereit()
    foto.foto("fracht_dienstleister", f, [(knopf(fb.dienstleister, "Kundentarif anlegen"), 1),
                                          (fb.dienstleister.kundentarife, 2)])
    fb.zeigen(fb.historie)
    bereit()
    foto.foto("fracht_historie", f, [(fb.historie.tabelle, 1), (knopf(fb.historie, "Kalkulation anzeigen"), 2),
                                     (fb.historie.einstellungen, 3), (knopf(fb.historie, "Beispieldaten laden"), 4),
                                     (knopf(fb.historie, "Richtwerte laden"), 5)])

    # Fracht im Angebot: berechnen und übernehmen (Hauptangebot, nach allen anderen Bildern des Angebots)
    f.resize(1680, 980)
    s = f.angebot_oeffnen(haupt)
    d = s.fracht_berechnen()
    d.rechner.versandart.setCurrentText("Stückgut")
    d.rechner.rechnen()
    d.uebernehmen()
    kb = s.kopf_bereich
    bereit()
    kb.fracht_aufklappen(True)
    QApplication.processEvents()
    karte_fracht = kb.fracht_karte
    foto.foto("angebot_fracht", karte_fracht, [(kb.fracht_modus, 1), (kb.fracht_umlage, 2), (kb.fracht_knopf, 3),
                                               (kb.fracht_text, 4), (kb.fracht_auto, 5)])

    # Lieferlängen: 6 m gegen 12 m (eigenes Angebot, nach allen anderen Bildern)
    f.angebot_schliessen(haupt)
    rahmen = db.angebot_neu(dict(nummer="A-2026-0050", kunde="Metallbau Krüger", kundennr="10417", maschine="T03",
                                 stange=6000, bemerkung="Stützen Halle 3", datum="2026-10-20"))
    db.position_neu(rahmen, dict(pos=10, artikel="ST-3100", bezeichnung="Stütze", profil_id="RR 48,3x2,6",
                                 werkstoff_id="S235-10219", laenge=3100, stueck=30, schneidweg=320, einstiche=2))
    s = f.angebot_oeffnen(rahmen)
    s.optimieren()
    reiter_waehlen(s, "Auswertung")
    s.laengen_zeigen()
    bereit()
    foto.foto("erg_lieferlaengen", s.laengen_dialog, [(s.laengen_ansicht, 1)])
    s.laenge_waehlen("laenge:0:12000")
    reiter_waehlen(s, "Stangenbild")
    bereit()
    foto.foto("erg_lieferlaengen_bild", f, ausschnitt=reiterflaeche(s))
    reiter_waehlen(s, "Auswertung")
    bereit()
    foto.foto("erg_lieferlaengen_geplant", s.laengen_dialog, [(s.laengen_ansicht, 1)])
    s.laengen_dialog.close()

    # Fenster aus dem Menü Datei: Preis-Simulator, Wochenauslastung, Reklamationen; Stundensatz ermitteln; Etiketten
    from rohrlaser import reklamation
    from rohrlaser.auslastung_dialog import AuslastungDialog
    from rohrlaser.etiketten_dialog import EtikettenDialog
    from rohrlaser.preis_simulator_dialog import PreisSimulatorDialog
    from rohrlaser.reklamation_dialog import ReklamationenDialog
    from rohrlaser.stundensatz_dialog import StundensatzDialog
    f.angebot_schliessen(rahmen)

    def fenster_foto(name, d, marken):
        d.show()
        QApplication.processEvents()
        foto.foto(name, d, marken(d))
        d.close()

    sim = PreisSimulatorDialog(f, admin=False)
    sim.material["Edelstahl"].setValue(8)
    sim.maschine.setValue(10)
    sim.rechnen()
    fenster_foto("preis_simulator", sim, lambda d: [(d.material["Edelstahl"], 1), (d.maschine, 2), (d.knopf, 3),
                                                     (d.tabelle, 4)])
    # Angebotsvergleich: eigenes Angebot (A) gegen ein Konkurrenzangebot als CSV (B, Preise teils höher/niedriger)
    from rohrlaser import angebotsvergleich as av
    from rohrlaser.angebotsvergleich_dialog import AngebotsvergleichDialog
    vgl = AngebotsvergleichDialog(f)
    vgl.angebot_waehlen("A", haupt)
    eigen_pos = av.positionen(vgl.quellen["A"])[0]
    faktoren = (1.12, 0.97, 1.0, 1.04, 0.9, 1.08)
    fremd = [[p["pos"], p["artikel"], p["bezeichnung"][:40], av._t(p["menge"]),
              av.euro(p["stueckpreis"] * faktoren[i % len(faktoren)]), ""] for i, p in enumerate(eigen_pos[:-1])]
    fremd.append(["99", "ZK-100", "Montagewinkel", "4", "3,80", ""])
    vgl.quelle_setzen("B", dict(name="Wettbewerber.csv", titel="Wettbewerber", eigen=False, kopf={},
                                spalten=["Pos.", "Art.-Nr.", "Bezeichnung", "Menge", "Preis", "Gesamt"], zeilen=fremd),
                      dict(pos="Pos.", artikel="Art.-Nr.", bezeichnung="Bezeichnung", menge="Menge",
                           stueckpreis="Preis"))
    vgl.resize(1250, 640)
    fenster_foto("angebotsvergleich", vgl, lambda d: [(d.titel["A"], 1), (d.titel["B"], 2), (d.ergebnis_text, 3),
                                                       (d.tabelle, 4), (d.pdf_knopf, 5)])
    heute = datetime.date(2026, 10, 21)
    for angebot, auftragsnr, termin in ((rahmen, "AB-26-0815", "2026-10-30"), (haupt, "AB-26-0821", "2026-11-06")):
        db.vorgang_setzen(angebot, "Beauftragt")
        db.auftrag_setzen(angebot, auftragsnr, termin)
    fenster_foto("auslastung", AuslastungDialog(f, heute),
                 lambda d: [(d.wochen, 1), (d.sicht, 2), (d.balken, 3), (d.tafel, 4), (d.details, 5)])
    stuetze = db.positionen(rahmen)[0]["id"]
    reklamation.speichern(db, rahmen, dict(position_id=stuetze, menge=2, fehlerart="Grat oder Schlacke",
                                           ursache="intern: Fertigung", massnahme="Nacharbeit", kosten=48.5))
    reklamation.speichern(db, haupt, dict(position_id=None, fehlerart="Transportschaden", massnahme="Gutschrift",
                                          kosten=120))
    fenster_foto("reklamationen", ReklamationenDialog(f, heute), lambda d: [(d.filter, 1), (d.tabelle, 2)])
    t03 = next(z for z in db.zeilen("maschinen") if z["maschinen_id"] == "T03")
    t03.update(anschaffung=650000, nutzungsdauer=10, flaeche=60, instandhaltung=3, wartung=8000, leistung_kw=35,
               verschleiss=4, bediener_anteil=50)                  # Beispielwerte einer Rohrlaseranlage (erfunden)
    fenster_foto("stundensatz_ermitteln", StundensatzDialog(f, t03, db.einstellungen()),
                 lambda d: [(d.felder["anschaffung"], 1), (d.tabelle, 2), (d.vergleich, 3)])
    etiketten = EtikettenDialog(f, db, db.angebot(rahmen), db.positionen(rahmen))
    etiketten.resize(820, etiketten.sizeHint().height())
    fenster_foto("etiketten_dialog", etiketten,
                 lambda d: [(d.format, 1), (d.je_stueck, 2), (d.start, 3)])

    # Online-Preise (18.11.2026): Beispiel-Händler mit Beispiel-Preisliste (keine echten Lieferantenpreise)
    from rohrlaser import onlinepreise as op_
    from rohrlaser.onlinepreise_dialog import OnlinePreiseDialog
    k_ = db.kontext()
    for name, eintraege in (
            ("Beispiel-Händler A", [dict(artikelnr="A-6040", bezeichnung="Rechteckrohr 60x40x3 S235JRH EN 10219",
                                         basis="€/kg", preis=1.32, laenge=6000, lieferzeit=3, verfuegbarkeit="Lager")]),
            ("Beispiel-Händler B", [dict(artikelnr="B-118", bezeichnung="Rechteckrohr 60x40x3", werkstoff="S235JRH EN "
                                         "10219", basis="€/m", preis=6.10, laenge=6000, staffel="ab 1: 6,10 | ab 120: 5,85",
                                         lieferzeit=2, verfuegbarkeit="24 h")]),
            ("Beispiel-Händler C", [dict(artikelnr="C-77", bezeichnung="RHP 60x40x3 S235JRH", basis="€/Stange",
                                         preis=41.50, laenge=6000, lieferzeit=5)])):
        if op_.lieferant(db, name) is None:
            db.neu(op_.LIEFERANTEN.name, dict(op_.VORGABE_WERTE, name=name, weg="Preisliste", fracht=45.0, frei_ab=500))
        for e in eintraege:
            op_.eintragen(db, name, e, "BEISPIEL-Preisliste", k_)
    op_dlg = OnlinePreiseDialog(db, f, dict(profil_id="RE 60x40x3", werkstoff_id="S235-10219", menge_m=60))
    op_dlg.resize(1400, 620)
    fenster_foto("onlinepreise", op_dlg, lambda d: [(d.e_abmessung, 1), (d.tabelle, 2), (d.info, 3),
                                                     (d.k_uebernehmen, 4), (d.k_shop, 5), (d.reiter.tabBar(), 6)])

    # Menü Hilfe
    f.reiter.setCurrentWidget(f.start)
    start_zeigen()
    (Path(ziel) / "bilder.json").write_text(json.dumps(dict(bilder=foto.bilder, seiten=seiten, ablage=ablage),
                                                       indent=1, ensure_ascii=False), encoding="utf-8")
    f.close()
    db.schliessen()


def _warte_modal(aufruf):
    d = QApplication.activeModalWidget()
    if d is None:
        QTimer.singleShot(50, lambda: _warte_modal(aufruf))
        return
    aufruf(d)


def pdf_seite(pdf, foto, name, seite, dpi=110):
    """Eine PDF-Seite als PNG (pdftoppm aus Poppler)."""
    basis = foto.ziel / name
    subprocess.run(["pdftoppm", "-png", "-r", str(dpi), "-f", str(seite), "-l", str(seite), "-singlefile",
                    str(pdf), str(basis)], check=True)
    foto.bilder[name] = dict(datei=basis.with_suffix(".png").name)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "anleitung_bilder")
