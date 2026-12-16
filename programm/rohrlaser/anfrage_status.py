"""Zentrale Statusfilter und einheitliche Sicherheitsanzeige der Anfragen (Auftrag C-2026-001, Paket 5, 03.12.2026).

Statusfilter (Arbeitsliste): eine Leiste mit festen Fragen, jede mit Zähler, auf allen Plätzen gleich gerechnet:
  neu           noch nicht übernommen
  meine         mir zugewiesen oder von mir bearbeitet (auch die abwesender Kollegen, die ich vertrete)
  pruefen       prüfbedürftig: Kunde nicht sicher, Mail-Art unklar, ähnliche/doppelte Mail, Virus-Befund
  kalkulation   in Bearbeitung und als nächste Aktion Kalkulieren bzw. Angebot senden
  warten        Wartezustand (von Hand, Rückfrage oder Angebot beim Kunden)
  ueberfaellig  nächste Aktion überfällig (Stufe 2 und 3 aus anfrage_aufgabe)
  erledigt      erledigt (ohne „Keine Anfrage“ und Gelöschte)
Die Filter zählen nur aktive Anfragen (ohne Gelöschte und Aussortierte), außer „Erledigt“.

Sicherheit: alle Stufen der Erkennung (Mail-Art sicher/wahrscheinlich/unklar/bestätigt, Werte sicher/prüfen/unsicher,
Kunde eindeutig/wahrscheinlich/…) werden auf drei Stufen abgebildet und überall gleich gezeigt:
  sicher (grün, ✓) · prüfen (gelb, ?) · unsicher (rot, !). Ohne Qt."""
import html

from . import design
from . import anfrage_art as aa
from . import anfrage_aufgabe as aufg
from . import anfragen_akten as ak

SICHER, PRUEFEN, UNSICHER = "sicher", "prüfen", "unsicher"
FARBE = {SICHER: design.GRUEN, PRUEFEN: design.ORANGE, UNSICHER: design.ROT, "": "#666666"}
ZEICHEN = {SICHER: "✓", PRUEFEN: "?", UNSICHER: "!", "": "·"}
_STUFE = {"sicher": SICHER, "bestätigt": SICHER, "eindeutig": SICHER, "hand": SICHER, "von hand": SICHER,
          "wahrscheinlich": PRUEFEN, "prüfen": PRUEFEN, "pruefen": PRUEFEN, "vorschlag": PRUEFEN,
          "mehrdeutig": UNSICHER, "unbekannt": UNSICHER, "unklar": UNSICHER, "unsicher": UNSICHER, "keiner": UNSICHER, "fehlt": UNSICHER}
_STUFE.update({aa.SICHER_ART: SICHER, aa.WAHRSCHEINLICH: PRUEFEN, aa.UNKLAR: UNSICHER})


def stufe(wert):
    """Eine der drei Stufen (oder '' wenn unbekannt) für jede Sicherheitsangabe der Erkennung."""
    return _STUFE.get(str(wert or "").strip().lower(), "")


def plakette(wert, text=None, farbe=None):
    """HTML-Kennzeichen, überall gleich: „✓ sicher“, „? wahrscheinlich“, „! unklar“. text: angezeigter Text (Vorgabe:
    der Wert selbst); farbe(hex) -> hex für das Farbschema (stil.farbe), sonst die Grundfarbe."""
    st = stufe(wert)
    f = FARBE[st]
    if farbe is not None:
        try:
            f = farbe(f)
        except Exception:               # noqa: BLE001 – Anzeige, nie ein Fehler
            pass
    return (f"<span style='color:{f}'>{ZEICHEN[st]}&nbsp;{html.escape(str(text if text is not None else wert or '?'))}"
            "</span>")


FILTER = {"neu": ("Neu", "Noch nicht übernommen"),
          "meine": ("Meine", "Mir zugewiesen oder von mir bearbeitet, auch die abwesender Kollegen, die ich vertrete"),
          "pruefen": ("Prüfbedürftig", "Kunde nicht sicher, Mail-Art unklar, ähnliche oder doppelte Mail, Virus-Befund"),
          "kalkulation": ("Kalkulation", "In Bearbeitung: kalkulieren oder Angebot senden"),
          "warten": ("Warten", "Wartet auf Kunde, intern oder auf Lieferant (mit Wiedervorlage)"),
          "ueberfaellig": ("Überfällig", "Nächste Aktion überfällig"),
          "erledigt": ("Erledigt", "Erledigt (ohne „Keine Anfrage“ und Gelöschte)")}


def aktiv(a):
    return not a.geloescht and not a.aussortiert and a.status != ak.ERLEDIGT


def pruefbeduerftig(a):
    """Prüfbedürftig ohne die Mail zu lesen (nur Kopf und Stand): Kunde, Mail-Art, ähnlich/doppelt, Virus."""
    if not aktiv(a):
        return False
    ein = a.einordnung or {}
    try:
        virus = a.virus()
    except Exception:                   # noqa: BLE001
        virus = False
    return bool(a.kunde_pruefen() or ein.get("sicherheit") == aa.UNKLAR or virus
                or bool(a.kopf.get("aehnlich"))
                or any(e.get("zweiter_weg") for e in a.verlauf))


def passt(key, a, ich="", vertreten=(), aufgabe=None):
    """Akte a im Statusfilter key? aufgabe: anfrage_aufgabe.naechste(a, …) (für warten/kalkulation/überfällig)."""
    if key == "erledigt":
        return a.status == ak.ERLEDIGT and not a.geloescht and not a.aussortiert
    if not aktiv(a):
        return False
    if key == "neu":
        return a.status == ak.NEU
    if key == "meine":
        return ak.ist_meine(a, ich, vertreten)
    if key == "pruefen":
        return pruefbeduerftig(a)
    auf = aufgabe or {}
    if key == "warten":
        return auf.get("art") == aufg.WARTEN
    if key == "kalkulation":
        return a.status == ak.BEARBEITUNG and auf.get("art") == aufg.AKTION and (
            auf.get("text") == "Kalkulieren" or str(auf.get("text") or "").startswith("Angebot "))
    if key == "ueberfaellig":
        return auf.get("art") == aufg.AKTION and int(auf.get("stufe") or 0) >= 2
    return True


def zaehlen(akten, ich="", vertreten=(), aufgabe=None):
    """{key: Anzahl} für die Leiste; aufgabe(a) liefert die nächste Aktion (je Akte einmal)."""
    z = dict.fromkeys(FILTER, 0)
    for a in akten:
        auf = aufgabe(a) if aufgabe and aktiv(a) else None
        for k in FILTER:
            if passt(k, a, ich, vertreten, auf):
                z[k] += 1
    return z
