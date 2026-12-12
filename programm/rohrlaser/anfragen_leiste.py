"""Aktionsleiste unten rechts in der Anfrageverwaltung (A-2026-004 Paket 6, Designkonzept Abschnitt 2 „Aktionsleiste“,
Freigabe Patrick 03.12.2026).

Eine Zeile: links die Auswahl Bearbeiter, dann die sichtbaren Aktionen des Zustands, „Weitere Aktionen ▾“ (mit
Untermenü Priorität, Löschen … abgesetzt am Ende) und ganz rechts die Hauptaktion als blauer Knopf mit „↵“.
Was wo steht, sagt anfragen_aktionen.ORT; ob eine Aktion möglich ist, kommt unverändert aus
AnfragenSeite._knoepfe. Die bisherigen Knöpfe (k_uebernehmen …) bleiben als unsichtbare Träger dieses Zustands
erhalten (Ablage `alte_knoepfe`, nie angezeigt); ihr isHidden() ist die logische Sichtbarkeit, die das Register liest.
Jeder Klick läuft über seite.aktion(id).ausfuehren(): eine gesperrte Aktion wird nie still ausgeführt.
"""
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QPushButton, QWidget

from . import anfragen_akten as ak
from . import anfragen_aktionen as aakt
from . import bausteine as bs
from . import design

# alle Aktionen, die je Zustand sichtbar bzw. im Menü stehen können (Reihenfolge wie im Designkonzept)
SICHTBAR = tuple(dict.fromkeys(k for z in aakt.ORT.values() for k in z[1]))
MENUE = tuple(dict.fromkeys(k for z in aakt.ORT.values() for k in z[2]))
# kürzere Beschriftung in der Leiste (Paket 7: Seite passt bei 125 % Skalierung auf 1.366 px); Tooltip sagt alles
KURZ = {"erledigen": "Erledigen"}


def aufbauen(seite, alte):
    """Baut die Leiste. alte = bisherige Bedien-Widgets (Knöpfe, Priorität), die als Zustandsträger in die
    unsichtbare Ablage wandern. Ergebnis: das Leisten-Widget (Attribute leiste, leiste_knoepfe, k_weitere, k_haupt)."""
    s = seite
    s.alte_knoepfe = QWidget(s)          # nie sichtbar: hält Sichtbarkeit/Freigabe aus _knoepfe
    s.alte_knoepfe.hide()
    lay_alt = QHBoxLayout(s.alte_knoepfe)
    for w in alte:
        lay_alt.addWidget(w)
        w.setVisible(True)               # logisch sichtbar (die Ablage selbst bleibt verborgen); _knoepfe setzt um
    s.leiste = QFrame()
    s.leiste.setObjectName("aktionsleiste")
    s.leiste.setProperty("symbole_aus", True)   # feste Breitenvorgabe (Paket 7): keine Zusatzsymbole (Icon-Design)
    zeile = QHBoxLayout(s.leiste)
    zeile.setContentsMargins(0, design.ABSTAND_KLEIN, 0, 0)
    zeile.setSpacing(design.ABSTAND_KLEIN)
    zeile.addWidget(s.wahl_bearbeiter)
    s.leiste_knoepfe = {}
    for kennung in SICHTBAR:
        k = QPushButton(KURZ.get(kennung, aakt.AKTION[kennung].text))
        k.setObjectName("aktion_" + kennung)
        k.clicked.connect(lambda _=False, i=kennung: ausfuehren(s, i))
        k.hide()
        zeile.addWidget(k)
        s.leiste_knoepfe[kennung] = k
    eintraege = [(k, aakt.AKTION[k].text, (lambda i=k: ausfuehren(s, i)), aakt.AKTION[k].gefaehrlich)
                 for k in MENUE if k != "prioritaet"]
    s.k_weitere = bs.aktionsmenue(eintraege)
    s.k_weitere.menue.setToolTipsVisible(True)
    s.menue_prio = QMenu("Priorität", s.k_weitere.menue)
    erste_gefahr = next((a for k, a in s.k_weitere.aktionen.items() if aakt.AKTION[k].gefaehrlich), None)
    trenner = None
    if erste_gefahr is not None:          # Trennlinie vor Löschen …: Priorität davor einsortieren
        acts = s.k_weitere.menue.actions()
        i = acts.index(erste_gefahr)
        trenner = acts[i - 1] if i and acts[i - 1].isSeparator() else erste_gefahr
    s.k_weitere.menue.insertMenu(trenner, s.menue_prio) if trenner is not None else \
        s.k_weitere.menue.addMenu(s.menue_prio)
    s.prio_aktionen = {}
    for p in ak.PRIORITAETEN:
        q = s.menue_prio.addAction(ak.PRIORITAET_TEXT[p])
        q.setCheckable(True)
        q.triggered.connect(lambda _=False, p=p: ausfuehren(s, "prioritaet", p))
        s.prio_aktionen[p] = q
    zeile.addWidget(s.k_weitere)
    zeile.addStretch(1)
    s.k_haupt = QPushButton()
    s.k_haupt.setObjectName("primaer")
    s.k_haupt.clicked.connect(lambda: ausfuehren(s, getattr(s, "_haupt_id", None)))
    zeile.addWidget(s.k_haupt)
    s._aktion_laeuft = False
    return s.leiste


def ausfuehren(seite, kennung, *werte):
    """Aktion über das Register ausführen; Doppelklick/zweiter Klick während der Aktion läuft nicht doppelt."""
    if not kennung or getattr(seite, "_aktion_laeuft", False):
        return None
    seite._aktion_laeuft = True
    try:
        return seite.aktion(kennung).ausfuehren(*werte)
    finally:
        seite._aktion_laeuft = False


def abgleichen(seite):
    """Leiste aus dem Zustand der gewählten Anfrage setzen (nach AnfragenSeite._knoepfe)."""
    s = seite
    a = s.akte()
    z = aakt.zustand_von(a)
    haupt, sichtbar, menue = aakt.ORT[z] if z else (None, (), ())
    for kennung, k in s.leiste_knoepfe.items():
        zs = s.aktion(kennung)
        k.setVisible(kennung in sichtbar and zs.sichtbar)
        k.setEnabled(zs.frei)
        k.setToolTip(zs.grund or getattr(s, aakt.AKTION[kennung].knopf).toolTip() or aakt.AKTION[kennung].text)
    for kennung, q in s.k_weitere.aktionen.items():
        zs = s.aktion(kennung)
        q.setVisible(kennung in menue and zs.sichtbar)
        q.setEnabled(zs.frei)
        q.setToolTip(zs.grund or getattr(s, aakt.AKTION[kennung].knopf).toolTip())
    zp = s.aktion("prioritaet")
    s.menue_prio.menuAction().setVisible("prioritaet" in menue and zp.sichtbar)
    s.menue_prio.setEnabled(zp.frei)
    for p, q in s.prio_aktionen.items():
        q.setChecked(bool(a) and a.prioritaet == p)
    s.k_weitere.setVisible(any(q.isVisible() for q in s.k_weitere.menue.actions() if not q.isSeparator()))
    s._haupt_id = haupt
    zh = s.aktion(haupt) if haupt else None
    s.k_haupt.setVisible(bool(zh and zh.sichtbar))
    if zh:
        s.k_haupt.setText(f"{zh.text}  ↵" if haupt in ("uebernehmen", "kalkulieren") else zh.text)
        s.k_haupt.setEnabled(zh.frei)
        s.k_haupt.setToolTip(zh.grund or getattr(s, aakt.AKTION[haupt].knopf).toolTip())
    personen = any(s.aktion(k).sichtbar for k in ("uebernehmen", "zuweisen", "bearbeiter"))
    s.wahl_bearbeiter.setVisible(personen)


def leiste_aktionen(seite):
    """(Hauptaktion, [sichtbare Knöpfe], [Menüeinträge]) als Kennungen, wie der Benutzer sie sieht (Testschnittstelle).
    Gesperrte Einträge stehen mit „(gesperrt)“ dahinter."""
    s = seite

    def name(k, frei):
        return k if frei else f"{k} (gesperrt)"
    haupt = name(s._haupt_id, s.k_haupt.isEnabled()) if not s.k_haupt.isHidden() and s._haupt_id else None
    knoepfe = [name(k, w.isEnabled()) for k, w in s.leiste_knoepfe.items() if not w.isHidden()]
    menue = [name(k, q.isEnabled()) for k, q in s.k_weitere.aktionen.items() if q.isVisible()]
    if s.menue_prio.menuAction().isVisible():
        menue.append(name("prioritaet", s.menue_prio.isEnabled()))
    return haupt, knoepfe, menue
