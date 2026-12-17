"""Kopfband des Angebots (UI/UX Next Level Phase 3, Freigabe Patrick 26.11.2026, Variante A mit F4).

Über den Reitern des Angebots eine Zeile mit allem, was man beim Bearbeiten sehen will, ohne die Übersicht rechts:
links Angebotsnummer, Vorgang und Stand der Optimierung als Chips, darunter Kunde, Kundennummer und Maschine;
in der Mitte (UI 3.0, Paket U4: Kopfstreifen dreispaltig Kunde · Status/Termine · Preis/Marge) Angebotsdatum,
Gültigkeit, Lieferzeit, Bearbeiter und die Anfrage des Kunden; rechts Verkaufspreis groß, Marge als Chip (Ampel der Preisleiter: gut, knapp, kritisch) mit
Deckungsbeitrag, der Hauptknopf „Angebot (PDF)“ und ein Knopf „Übersicht“, der die bisherige Übersicht rechts
ein- und ausblendet (F4: sie entfällt als Vorgabe, bleibt aber erreichbar).

Das Band rechnet nichts selbst: es zeigt die Zahlen, die das Angebot für die Übersicht schon gerechnet hat
(Verkaufspreis aus dem Preisaufbau, Marge und Ampel aus preisleiter.bewertung, Deckungsbeitrag aus ertrag).
Die Optik kommt aus dem Designsystem (bausteine.py, stil.py), Farben stehen hier keine.
"""
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout

from . import bausteine, design

STAND_CHIP = {"aktuell": ("Optimiert", "ok"), "noch nicht optimiert": ("Nicht optimiert", "warnung")}
VORGANG_CHIP = {"Entwurf": "neutral", "Verschickt": "info", "Beauftragt": "ok", "Abgelehnt": "fehler",
                "Ersetzt": "neutral"}


def _z(wert, stellen=2):
    return f"{wert:,.{stellen}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def stand_chip(stand):
    """(Text, Stufe) für den Stand der Optimierung; alles andere ist veraltet (rot)."""
    return STAND_CHIP.get(stand, ("Veraltet", "fehler"))


def fehler_text(fehler):
    """Kurztext für Positionen mit FEHLER (Nesting-Test 29.11.2026): „3 Positionen mit FEHLER“."""
    return f"{fehler} Position{'en' if fehler != 1 else ''} mit FEHLER"


def marge_chip(bewertung):
    """(Text, Stufe) für die Marge aus preisleiter.bewertung; ohne Bewertung neutral."""
    if not bewertung or bewertung.get("marge") is None:
        return "Marge –", "neutral"
    from . import preisleiter as pl
    stufe = {pl.GUT: "ok", pl.KNAPP: "warnung", pl.KRITISCH: "fehler"}.get(bewertung.get("stufe"), "neutral")
    return f"Marge {_z(100 * bewertung['marge'], 1)} %", stufe


def unterzeile(kopf, gueltig=None):
    """Kunde · Kd.-Nr. · Maschine (leere Teile fallen weg). Die Gültigkeit steht seit UI 3.0 (U4) in der
    mittleren Spalte (termine); gueltig bleibt als Argument für ältere Aufrufer und wird hier nicht mehr gezeigt."""
    teile = [kopf.get("kunde") or "Ohne Kunde"]
    if kopf.get("kundennr"):
        teile.append(f"Kd.-Nr. {kopf['kundennr']}")
    if kopf.get("maschine"):
        teile.append(f"Maschine {kopf['maschine']}")
    return " · ".join(teile)


BALD_TAGE = 7          # verschicktes Angebot läuft in höchstens so vielen Tagen ab: gelb


def lieferzeit_kurz(kopf):
    """Lieferzeit des Angebots kurz für das Kopfband („ca. 10 Arbeitstage“, „KW 46/2026“, „bis 15.11.2026“);
    leer ohne eigene Lieferzeit. Gleicher Text wie im Angebot (angebot.lieferzeit_text), nur ohne Satzrahmen."""
    from .angebot import lieferzeit_text
    text = lieferzeit_text(kopf)
    if not text:
        return ""
    text = text.removeprefix("Lieferzeit: ").rstrip(".")
    return text.replace(" nach Auftragseingang", "")


def termine(kopf, gueltig=None, vorgang="Entwurf", heute=None):
    """Mittlere Spalte des Kopfbands: (Zeile 1, Zeile 2, Stufe der Gültigkeit).
    Zeile 1 „vom TT.MM.JJJJ · gültig bis TT.MM.JJJJ“, Zeile 2 „Lieferzeit … · Bearbeiter … · Ihre Anfrage …“.
    Stufe: „fehler“ für ein verschicktes, abgelaufenes Angebot (wie angebot_fenster.abgelaufen), „warnung“, wenn es
    in höchstens BALD_TAGE Tagen abläuft, sonst „neutral“. Nur Anzeige, keine Rechnung."""
    import datetime
    heute = heute or datetime.date.today()
    oben, stufe = [], "neutral"
    try:
        oben.append(f"vom {datetime.date.fromisoformat(kopf.get('datum') or ''):%d.%m.%Y}")
    except (ValueError, TypeError):
        pass
    if gueltig is not None:
        rest = (gueltig - heute).days
        text = f"gültig bis {gueltig:%d.%m.%Y}"
        if vorgang == "Verschickt" and rest < 0:
            text, stufe = text + " (abgelaufen)", "fehler"
        elif vorgang == "Verschickt" and rest <= BALD_TAGE:
            text, stufe = text + f" (noch {rest} Tag{'' if rest == 1 else 'e'})", "warnung"
        oben.append(text)
    unten = []
    if lieferzeit_kurz(kopf):
        unten.append(f"Lieferzeit {lieferzeit_kurz(kopf)}")
    if kopf.get("bearbeiter"):
        unten.append(f"Bearbeiter {kopf['bearbeiter']}")
    if kopf.get("kundenreferenz"):
        unten.append(f"Ihre Anfrage {kopf['kundenreferenz']}")
    elif kopf.get("projekt"):
        unten.append(f"Projekt {kopf['projekt']}")
    return " · ".join(oben) or "Ohne Datum", " · ".join(unten) or "Lieferzeit wie Bedingungen", stufe


class Kopfband(QFrame):
    """Band über den Reitern. aktionen: Widgets, die rechts außen stehen (Hauptknopf zuletzt)."""

    def __init__(self, aktionen=(), uebersicht_umschalten=None):
        super().__init__()
        self.setObjectName("kopfband")
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(design.ABSTAND_GROSS, design.ABSTAND_KLEIN, design.ABSTAND, design.ABSTAND_KLEIN)
        zeile.setSpacing(design.ABSTAND)       # vier Abstände (U4: Mitte dazu), zusammen nicht breiter als vorher
        links = QVBoxLayout()
        links.setSpacing(2)
        oben = QHBoxLayout()
        oben.setSpacing(design.ABSTAND_KLEIN)
        self.nummer = QLabel()
        self.nummer.setObjectName("seitentitel")
        self.nummer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.vorgang = bausteine.chip("Entwurf", "neutral", zeichen=False)
        self.stand = bausteine.chip("Nicht optimiert", "warnung")
        for w in (self.nummer, self.vorgang, self.stand):
            oben.addWidget(w, 0, Qt.AlignVCenter)
        # Versandstatus (02.12.2026): Angebots-Mail vorbereitet, aber noch nicht als gesendet bestätigt
        self.versand = QToolButton()
        self.versand.setObjectName("versand_offen")
        self.versand.setCursor(Qt.PointingHandCursor)
        self.versand.setVisible(False)
        oben.addWidget(self.versand, 0, Qt.AlignVCenter)
        oben.addStretch(1)
        from .angebot_oben import KurzZeile     # vorhandene Kurzzeile („…“ + Tooltip), kein eigener Baustein
        # Kunde · Kd.-Nr. · Maschine kürzt mit „…“ statt das Band zu verbreitern: mit breiterer Schrift (CI, Windows-
        # Skalierung) zwang die volle Zeile das Fenster bei 1024 px auf 1047 px (Layout-Rundgang L5, 17.12.2026)
        self.unter = KurzZeile()
        self.unter.setObjectName("nebentext")
        links.addLayout(oben)
        links.addWidget(self.unter)
        zeile.addLayout(links, 1)

        # Mitte (UI 3.0, U4): Status und Termine; elidiert statt das Band zu verbreitern (Mindestbild 1366 px)
        mitte = QVBoxLayout()
        mitte.setSpacing(2)
        self.termin, self.termin_unter = KurzZeile(), KurzZeile()
        self.termin_unter.setObjectName("nebentext")
        mitte.addStretch(1)
        mitte.addWidget(self.termin)
        mitte.addWidget(self.termin_unter)
        mitte.addStretch(1)
        self.mitte = mitte
        zeile.addLayout(mitte, 1)

        preis = QVBoxLayout()
        preis.setSpacing(0)
        titel = QLabel("Verkaufspreis")
        titel.setObjectName("kennzahltitel")
        titel.setAlignment(Qt.AlignRight)
        self.vk = QLabel("–")
        self.vk.setObjectName("kennzahl_gross")
        self.vk.setAlignment(Qt.AlignRight)
        self.vk.setTextInteractionFlags(Qt.TextSelectableByMouse)
        preis.addWidget(titel)
        preis.addWidget(self.vk)
        zeile.addLayout(preis)
        marge = QVBoxLayout()
        marge.setSpacing(2)
        self.marge = bausteine.chip("Marge –", "neutral")
        self.db_text = QLabel()
        self.db_text.setObjectName("nebentext")
        self.db_text.setAlignment(Qt.AlignRight)
        marge.addWidget(self.marge, 0, Qt.AlignRight)
        marge.addWidget(self.db_text)
        zeile.addLayout(marge)
        self.aktionen = QHBoxLayout()
        self.aktionen.setSpacing(design.ABSTAND_KLEIN)
        self.uebersicht = None
        if uebersicht_umschalten is not None:
            self.uebersicht = QToolButton()
            self.uebersicht.setText("Übersicht")
            self.uebersicht.setCheckable(True)
            self.uebersicht.setToolTip("Übersicht rechts (Preisaufbau, Zeiten, Kennzahlen, Meldungen) ein- oder "
                                       "ausblenden; auch unter Ansicht")
            self.uebersicht.toggled.connect(uebersicht_umschalten)
            self.aktionen.addWidget(self.uebersicht)
        for w in aktionen:
            self.aktionen.addWidget(w)
        zeile.addLayout(self.aktionen)

    def versand_setzen(self, versand):
        """Knopf „Versand bestätigen“, solange eine Angebots-Mail an Outlook übergeben bzw. als Datei gespeichert,
        aber nicht als gesendet bestätigt ist."""
        from . import angebot_mail
        offen = angebot_mail.offene(versand)
        self.versand.setVisible(bool(offen))
        if offen:
            self.versand.setText(f"✉ Versand bestätigen{f' ({len(offen)})' if len(offen) > 1 else ''}")
            self.versand.setToolTip("Angebots-Mail vorbereitet, aber noch nicht als gesendet bestätigt:\n"
                                    + "\n".join(angebot_mail.verlauf_text(v) for v in offen)
                                    + "\n\nKlick: Versand bestätigen oder als nicht gesendet markieren. Mit Outlook "
                                    "bestätigt das Programm den Versand auch selbst aus den Gesendeten Elementen.")
        return bool(offen)

    def vk_setzen(self, vk):
        """Verkaufspreis: Betrag groß, Zustandstext („wird berechnet …“) klein und grau. Der Zustandstext in der
        großen Kennzahlschrift war fast doppelt so breit wie ein Preis und zwang das Fenster bei 1024 px während der
        Berechnung breiter; Qt verkleinert es danach nicht mehr (Layout-Rundgang L5 in CI, 17.12.2026)."""
        if isinstance(vk, (int, float)):
            text, name = f"{_z(vk)} €", "kennzahl_gross"
        else:
            text, name = (str(vk) if vk else "–"), ("nebentext" if vk else "kennzahl_gross")
        self.vk.setText(text)
        if self.vk.objectName() != name:
            self.vk.setObjectName(name)
            self.vk.style().unpolish(self.vk)
            self.vk.style().polish(self.vk)

    def setzen(self, kopf, vk=None, stand="noch nicht optimiert", bewertung=None, deckung=None, gueltig=None,
               vorgang="Entwurf", fehler=0):
        """Werte zeigen. vk: Betrag oder Text („wird berechnet …“); deckung: Deckungsbeitrag in €. fehler = Zahl der
        Positionen mit FEHLER: dann steht statt „✓ Optimiert“ der Fehler rot da und die Marge ist nicht grün, denn
        Preis und Marge sind unvollständig (Nesting-Test 29.11.2026: Stange länger als die Maschine, Material 0 €,
        trotzdem „✓ Optimiert“ und „✓ Marge 18,6 %“)."""
        self.nummer.setText(kopf.get("nummer") or "Neues Angebot")
        bausteine.chip_setzen(self.vorgang, vorgang, VORGANG_CHIP.get(vorgang, "neutral"), zeichen=False)
        if fehler:
            bausteine.chip_setzen(self.stand, fehler_text(fehler), "fehler")
            self.stand.setToolTip("Diese Positionen werden nicht richtig gerechnet (z. B. Stange länger als die "
                                  "Maschine zulässt): Material und Preis fehlen teilweise. Siehe Meldungen.")
        else:
            bausteine.chip_setzen(self.stand, *stand_chip(stand))
            self.stand.setToolTip("" if stand in STAND_CHIP else str(stand))
        self.unter.setText(escape(unterzeile(kopf)))
        oben, unten, stufe = termine(kopf, gueltig, vorgang)
        self.termin.setText(escape(oben))
        self.termin.setObjectName({"fehler": "fehlertext", "warnung": "warntext"}.get(stufe, ""))
        self.termin.style().unpolish(self.termin)
        self.termin.style().polish(self.termin)
        self.termin_unter.setText(escape(unten))
        self.termin_unter.setToolTip("\n".join(x for x in (
            unten, f"Projekt: {kopf['projekt']}" if kopf.get("projekt") else "",
            "Ändern unter Angebotsdaten (Kopf des Angebots)") if x))
        self.vk_setzen(vk)
        text, stufe = marge_chip(bewertung)
        if fehler:                          # Preis unvollständig: Marge nie grün
            text, stufe = (text + " (unvollständig)" if bewertung and bewertung.get("marge") is not None
                           else text), "fehler"
        bausteine.chip_setzen(self.marge, text, stufe)
        self.marge.setToolTip(("Preis unvollständig: " + fehler_text(fehler) + ". " if fehler else "")
                              + "Marge vom Warenwert (Gewinn ÷ Verkaufspreis ohne durchgereichte Beträge wie Fracht "
                              "und Zukauf), wie in der Kachel Gewinn. " + ((bewertung or {}).get("text") or ""))
        self.db_text.setText(f"DB {_z(deckung)} €" if isinstance(deckung, (int, float)) else "")
        self.db_text.setVisible(isinstance(deckung, (int, float)))
        self.versand_setzen(kopf.get("versand"))
        return self


def summenzeile(positionen, aktiv, werte=(), vk=None):
    """Text der Summenzeile unter der Positionsliste (UI 3.0, U4): „Summe: 3 Positionen · 30 Teile · 41,2 kg ·
    Verkaufspreis 373,90 € netto“. Nur aktive Positionen (aktiv(p)); Gewicht nur, wenn alle aktiven eines haben;
    vk wie im Kopfband (Betrag oder Text, z. B. „wird berechnet …“). Rechnet keinen Preis selbst."""
    n, teile, kg, kg_ganz = 0, 0, 0.0, True
    for i, p in enumerate(positionen):
        if not aktiv(p):
            continue
        n += 1
        st = p.get("stueck") or 0
        try:
            teile += int(st)
        except (TypeError, ValueError):
            pass
        g = (werte[i] or {}).get("gewicht") if i < len(werte) else None
        if g:
            kg += g * (st or 0)
        else:
            kg_ganz = False
    teile_text = [f"Summe: {n} Position{'' if n == 1 else 'en'}", f"{teile:,} Teile".replace(",", ".")]
    if n and kg_ganz and kg:
        teile_text.append(f"{_z(kg, 1)} kg")
    if isinstance(vk, (int, float)):
        teile_text.append(f"Verkaufspreis {_z(vk)} € netto")
    elif vk:
        teile_text.append(f"Verkaufspreis {vk}")
    return " · ".join(teile_text)
