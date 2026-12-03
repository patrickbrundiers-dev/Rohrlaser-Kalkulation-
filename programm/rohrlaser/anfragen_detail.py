"""Detailbereich der Anfrageverwaltung (A-2026-004 Paket 5, Designkonzept Abschnitt 2 „Detailkopf“, „Nächster
Schritt“ und „Reiter“, Freigabe Patrick 03.12.2026).

Nur Anzeige: was im Kopf, im Band und in den Reitern steht, berechnet weiter AnfragenSeite._zeigen (Aufgabe,
Ampel, Nachfassen, Erkennung …). Aufbau:
- Kopf: Betreff groß, Nr. · Von · Eingang, darunter Chips (Status/Phase, Priorität ab hoch, Bearbeiter,
  Antwortfrist, ohne STEP) und Hinweise (Gelöscht, Keine Anfrage, Wichtig-Punkte)
- Band „Nächster Schritt“: nächste Aktion oder Wartezustand mit Frist, Rückfrage/Nachfassen, „Die Antwort
  liefert …“; rechts die passenden Knöpfe (Rückfrage …, Wartet …, Warten beenden, Wiedervorlage …, Antwort
  erhalten, Erinnerung …). Farbe nach Stufe, immer mit Zeichen und Text.
- Reiter mit Zählern: Übersicht (Karten Kunde und Herkunft, Stand, Hinweise, Anhänge, Nachricht, Notizen) ·
  E-Mails (alle Mails der Anfrage mit Text) · Dateien (DokumentePanel) · Technik (Erkannt/Fehlt, technische Angaben,
  Vormessung) · Verlauf (Chronik und Verlauf zusammen)
"""
import html
from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTabWidget, QTextBrowser, QVBoxLayout, QWidget

from . import anfragen_dokumente as adok
from . import bausteine as bs
from . import design
from . import stil

# Knöpfe im Band: Schlüssel -> (Text, Link-Ziel für AnfragenSeite._link, Tooltip)
BAND_KNOEPFE = {
    "weiter": ("Warten beenden", "weiter:", "Wartezustand beenden: die Anfrage erscheint wieder mit ihrer nächsten "
               "Aktion"),
    "wiedervorlage": ("Wiedervorlage …", "warten:", "Termin setzen, an dem die Anfrage wieder nach vorne kommt"),
    "antwort": ("Antwort erhalten", "antwort:", "Der Kunde hat geantwortet (z. B. per Telefon): Rückfrage bzw. "
                "Versand gilt als beantwortet"),
    "nachfassen": ("Erinnerung …", "nachfassen:", "Erinnerung an den Kunden in Outlook öffnen (wird nicht "
                   "automatisch gesendet)"),
}


def aufbauen(seite):
    """Baut Kopf, Band und Reiter (Attribute kopf, kopf_chips, schritt, reiter, inhalt, dokumente, technik,
    chronik). Ergebnis: das Widget für die rechte Seite (ohne Aktionsleiste)."""
    s = seite
    rechts = QWidget()
    rl = QVBoxLayout(rechts)
    rl.setContentsMargins(8, 0, 0, 0)
    rl.setSpacing(design.ABSTAND_KLEIN)
    s.kopf_titel = QLabel()
    s.kopf_titel.setObjectName("detailtitel")
    s.kopf_titel.setWordWrap(True)
    s.kopf_titel.setTextInteractionFlags(Qt.TextSelectableByMouse)
    rl.addWidget(s.kopf_titel)
    s.kopf = QLabel()
    s.kopf.setWordWrap(True)
    s.kopf.setTextFormat(Qt.RichText)
    s.kopf.setObjectName("nebentext")
    s.kopf.linkActivated.connect(lambda u: s._link(QUrl(u)))
    rl.addWidget(s.kopf)
    s.kopf_chips = QWidget()
    s.kopf_chips.setLayout(QHBoxLayout())
    s.kopf_chips.layout().setContentsMargins(0, 0, 0, 0)
    s.kopf_chips.layout().setSpacing(design.ABSTAND_KLEIN)
    s.kopf_chips.layout().addStretch(1)
    rl.addWidget(s.kopf_chips)
    s.schritt = bs.hinweisband("", "info")
    s.schritt.setObjectName("hinweis_info")
    s.schritt.text.linkActivated.connect(lambda u: s._link(QUrl(u)))
    s.schritt_knoepfe = {}
    zeile = s.schritt.layout()
    for key, (text, ziel, tipp) in BAND_KNOEPFE.items():
        k = QPushButton(text)
        k.setToolTip(tipp)
        k.clicked.connect(lambda _=False, z=ziel: s._link(QUrl(z)))
        k.hide()
        zeile.addWidget(k)
        s.schritt_knoepfe[key] = k
    rl.addWidget(s.schritt)

    s.inhalt = QTextBrowser()
    s.inhalt.setOpenLinks(False)
    s.inhalt.anchorClicked.connect(s._link)
    s.reiter = QTabWidget()      # 20.11.2026: Übersicht · Dokumente & Mails · Chronik; Paket 5: wie Designkonzept
    s.reiter.addTab(s.inhalt, "Übersicht")
    s.mails = QTextBrowser()
    s.mails.setOpenLinks(False)
    s.mails.anchorClicked.connect(s._link)
    s.reiter.addTab(s.mails, "E-Mails")
    s.dokumente = adok.DokumentePanel(s)
    s.reiter.addTab(s.dokumente, "Dateien")
    s.technik = QTextBrowser()
    s.technik.setOpenLinks(False)
    s.technik.anchorClicked.connect(s._link)
    s.reiter.addTab(s.technik, "Technik")
    s.chronik = QTextBrowser()
    s.chronik.setOpenLinks(False)
    s.chronik.anchorClicked.connect(s._link)
    s.reiter.addTab(s.chronik, "Verlauf")
    rl.addWidget(s.reiter, 1)
    s.detail_layout = rl
    return rechts


def band_einhaengen(seite, *knoepfe):
    """Vorhandene Knöpfe (Rückfrage …, Wartet …) ins Band „Nächster Schritt“ vor die Band-Knöpfe setzen."""
    zeile = seite.schritt.layout()
    for k in knoepfe:
        zeile.insertWidget(zeile.count() - len(seite.schritt_knoepfe), k)


def kopf_setzen(seite, titel, zeilen, chips):
    """Kopf: titel (Text), zeilen (HTML-Zeilen), chips [(Text, Stufe)]."""
    seite.kopf_titel.setText(titel)
    seite.kopf_titel.setVisible(bool(titel))
    seite.kopf.setText("<br>".join(z for z in zeilen if z))
    lay = seite.kopf_chips.layout()
    while lay.count() > 1:
        w = lay.takeAt(0).widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
    for i, (text, stufe) in enumerate(chips):
        lay.insertWidget(i, bs.chip(text, stufe))
    seite.kopf_chips.setVisible(bool(chips))


def band_setzen(seite, zeilen, stufe, knoepfe):
    """Band „Nächster Schritt“: zeilen (HTML), stufe (ok/info/warnung/fehler/neutral), knoepfe = sichtbare
    Schlüssel aus BAND_KNOEPFE. Ohne Zeilen und ohne Knöpfe: ausgeblendet."""
    text = "<br>".join(z for z in zeilen if z)
    seite.schritt.text.setText(text)
    stufe = stufe if stufe in design.CHIPS else "info"
    name = "hinweis_" + ("info" if stufe == "neutral" else stufe)
    if seite.schritt.objectName() != name:
        seite.schritt.setObjectName(name)
        seite.schritt.style().unpolish(seite.schritt)
        seite.schritt.style().polish(seite.schritt)
    zeichen = seite.schritt.layout().itemAt(0).widget()
    if isinstance(zeichen, QLabel):
        zeichen.setText(f"<b>{design.CHIPS[stufe][2] or 'i'}</b>")
    for key, k in seite.schritt_knoepfe.items():
        k.setVisible(key in knoepfe)
    eigene = [w for w in (getattr(seite, "k_rueckfrage", None), getattr(seite, "k_warten", None)) if w is not None]
    seite.schritt.setVisible(bool(text) or bool(knoepfe) or any(not w.isHidden() for w in eigene))


def reiter_zaehler(seite, mails, dateien, fehlt, verlauf):
    """Reitertitel mit Zählern: E-Mails (n), Dateien (n), Technik ! (wenn Angaben fehlen), Verlauf (n)."""
    r = seite.reiter
    for w, text in ((seite.mails, f"E-Mails ({mails})" if mails else "E-Mails"),
                    (seite.dokumente, f"Dateien ({dateien})" if dateien else "Dateien"),
                    (seite.technik, "Technik !" if fehlt else "Technik"),
                    (seite.chronik, f"Verlauf ({verlauf})" if verlauf else "Verlauf")):
        r.setTabText(r.indexOf(w), text)
    r.setTabToolTip(r.indexOf(seite.technik), "Es fehlen Angaben für die Kalkulation" if fehlt else "")


def karte(titel, inhalt, voll=False):
    """Eine Karte der Übersicht: (Titel, HTML, ganze Breite)."""
    return (titel, inhalt, voll)


def karten_html(karten):
    """Karten als Tabelle (QTextBrowser kann kein Grid): halbe Karten paarweise nebeneinander, volle über die ganze
    Breite. Rahmen und Titelfarbe passend zum Theme."""
    rand = stil.farbe("#D5DBE3").name()
    grau = stil.farbe("#5F6B7A").name()
    zeilen, halb = [], []

    def zelle(k, spalten=1):
        titel, inhalt, _v = k
        breite = "100%" if spalten == 2 else "50%"
        return (f"<td colspan='{spalten}' width='{breite}' valign='top' style='border:1px solid {rand}; "
                f"padding:8px'><p style='margin:0 0 4px 0; color:{grau}; font-weight:bold'>{html.escape(titel)}"
                f"</p>{inhalt}</td>")

    def halb_leeren():
        if len(halb) == 1:
            zeilen.append(f"<tr>{zelle(halb[0], 2)}</tr>")
        elif halb:
            zeilen.append(f"<tr>{zelle(halb[0])}{zelle(halb[1])}</tr>")
        halb.clear()

    for k in karten:
        if not k[1]:
            continue
        if k[2]:
            halb_leeren()
            zeilen.append(f"<tr>{zelle(k, 2)}</tr>")
        else:
            halb.append(k)
            if len(halb) == 2:
                halb_leeren()
    halb_leeren()
    return ("<table width='100%' cellspacing='6' cellpadding='0' style='border-collapse:separate'>"
            + "".join(zeilen) + "</table>") if zeilen else ""


def mails_html(akte, lesen):
    """Reiter E-Mails: jede Mail der Anfrage mit Von, Datum, Betreff und Text (neueste zuerst). lesen(pfad) -> Mail
    oder None. Ergebnis (HTML, Anzahl)."""
    e = html.escape
    grau = stil.farbe("#5F6B7A").name()
    teile = []
    mails = [d for d in akte.dateien() if d["art"] == "mail" and not d.get("gesperrt")]
    gelesen = []
    for d in mails:
        m = lesen(d["pfad"]) if d["pfad"].exists() else None
        gelesen.append((d, m))
    gelesen.sort(key=lambda dm: str(dm[1].datum or "") if dm[1] is not None else "", reverse=True)
    for d, m in gelesen:
        name = f"<a href='datei:{e(d.get('datei', d['name']))}'>{e(d['name'])}</a>"
        if m is None:
            teile.append(f"<p><b>{name}</b><br><span style='color:{grau}'>nicht lesbar</span></p>")
            continue
        von = e(m.absender_name or m.absender) + (f" &lt;{e(m.absender)}&gt;" if m.absender_name and m.absender
                                                  else "")
        datum = m.datum.strftime("%d.%m.%Y %H:%M") if hasattr(m.datum, "strftime") else ""
        teile.append(f"<p style='margin-bottom:2px'><b>{e(m.betreff) or '(ohne Betreff)'}</b><br>"
                     f"<span style='color:{grau}'>Von {von}{' · ' + datum if datum else ''} · {name}</span></p>"
                     f"<p style='margin-top:2px; margin-bottom:18px'>{e(m.text).replace(chr(10), '<br>')}</p>")
    if not teile:
        return f"<p style='color:{grau}'>Keine E-Mail-Datei in dieser Anfrage.</p>", 0
    return "".join(teile), len(gelesen)


def schritt_aktionen(seite):
    """Schlüssel der sichtbaren Band-Knöpfe (Testschnittstelle)."""
    return [k for k, w in seite.schritt_knoepfe.items() if not w.isHidden()]


def _text(html):
    from PySide6.QtGui import QTextDocument
    d = QTextDocument()
    d.setHtml(html)
    return d.toPlainText()


def kopf_text(seite):
    """Kopf und Band als reiner Text, wie der Benutzer sie liest (Titel, Zeilen, Chips, Band, Band-Knöpfe)."""
    lay = seite.kopf_chips.layout()
    chips = [lay.itemAt(i).widget().text() for i in range(lay.count()) if lay.itemAt(i).widget() is not None]
    teile = [seite.kopf_titel.text(), _text(seite.kopf.text()), " · ".join(chips)]
    if not seite.schritt.isHidden():
        teile.append(_text(seite.schritt.text.text()))
        teile += [k.text() for k in seite.schritt.findChildren(QPushButton) if not k.isHidden()]
    return "\n".join(t for t in teile if t)


def detail_text(seite, html=False):
    """Inhalt aller Text-Reiter (Übersicht, Technik, Verlauf) zusammen (Testschnittstelle)."""
    if html:
        return "".join(w.toHtml() for w in (seite.inhalt, seite.technik, seite.chronik))
    return "\n".join(w.toPlainText() for w in (seite.inhalt, seite.technik, seite.chronik))


def reiter_texte(seite):
    """Reitertitel in Reihenfolge (Testschnittstelle)."""
    return [seite.reiter.tabText(i) for i in range(seite.reiter.count())]

