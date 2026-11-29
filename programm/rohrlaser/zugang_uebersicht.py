"""Zugangssystem Paket F: Entwickler-Übersicht (Daten, ohne Qt).

Sammelt für den Entwickler an einer Stelle, was die Installation über Benutzer, Rechte, Lizenzen und Arbeitsplätze
weiß: Programmversion, Datenbank und Verbindung, angemeldete Benutzer und Sitzungen, Arbeitsplätze, Lizenzen mit
Modulen, Konten mit Rollen und Einzelrechten, Sicherheits- und Lizenzprotokoll, Anmeldeversuche und den
Migrationsbericht. Jeder Teil wird für sich gelesen; fehlt etwas (alte Datenbank, kein Server, kein Lizenzordner),
steht dort der Grund und die übrigen Teile bleiben lesbar.

Hier steht nur Lesen. Geändert wird über die bestehenden Seiten (Benutzer und Rollen, Arbeitsplätze und Rechte,
Lizenz); die prüfen ihre Rechte selbst. Die Übersicht verlangt das Recht entwickler.dashboard, das nur ein gültiger
Entwickler-Ausweis gibt (zugang_berechtigung.NUR_ENTWICKLER).

Geheimnisse kommen nie in die Übersicht: keine Passwort-Prüfwerte, keine PIN, kein TOTP-Geheimnis, keine Tokens
(Sitzungen stehen in der Datenbank ohnehin nur als SHA-256).
"""
import datetime
from collections import namedtuple
from pathlib import Path

from . import protokoll as _protokoll
from . import zugang_berechtigung as B

RECHT = "entwickler.dashboard"
Teil = namedtuple("Teil", "name titel spalten zeilen text")

TEILE = (
    ("system", "System"),
    ("sitzungen", "Sitzungen"),
    ("arbeitsplaetze", "Arbeitsplätze"),
    ("lizenzen", "Lizenzen"),
    ("konten", "Benutzer und Rollen"),
    ("rechte", "Rechte je Rolle"),
    ("protokoll", "Sicherheitsprotokoll"),
    ("versuche", "Anmeldeversuche"),
    ("lizenzprotokoll", "Lizenzprotokoll"),
    ("migration", "Migration"),
)
TITEL = dict(TEILE)


def _zeit(t):
    return str(t or "")[:19].replace("T", " ")


def _ja(w):
    return "ja" if w else "nein"


# ------------------------------------------------------------------ einzelne Teile
def _installation(db):
    from . import zugang_daten
    i = zugang_daten.installation(db)
    u = zugang_daten.UMGEBUNG_TEXT.get(i["umgebung"], "–")
    return f"{i.get('name') or 'ohne Namen'} ({u}, Kennung {i['kennung']})"


def system(db, lizenz_stelle=None):
    from . import VERSION, datenspeicher
    zeilen = [("Programmversion", VERSION)]
    with_ = [("Datenbank", lambda: datenspeicher.status(db).split("\n")[0]),
             ("Schema", lambda: str(_schema(db))),
             ("Server", lambda: db.server.text() if getattr(db, "server", None) is not None else "kein (Datenbank je PC)"),
             ("Verbindung", lambda: datenspeicher.status_werte(db).get("verbindung") or "–"),
             ("Lesemodus", lambda: str(getattr(db, "nur_lesen", "") or "nein")),
             ("Installation", lambda: _installation(db)),
             ("Arbeitsplatz", lambda: _platz())]
    if lizenz_stelle is not None:
        with_.append(("Lizenz", lambda: lizenz_stelle.text()))
    for titel, f in with_:
        try:
            zeilen.append((titel, f()))
        except Exception as e:      # noqa: BLE001 – Teil fehlt: Grund statt Abbruch
            zeilen.append((titel, f"nicht lesbar ({type(e).__name__})"))
    return Teil("system", TITEL["system"], ("Angabe", "Wert"), zeilen, "")


def _schema(db):
    from . import db_verbindung
    from .datenbank import SCHEMA_VERSION
    ist = db_verbindung.schema_version(db.con)
    return f"{ist} (Programm erwartet {SCHEMA_VERSION})" if ist != SCHEMA_VERSION else str(ist)


def _platz():
    from . import server_betrieb
    return server_betrieb.platz()


def sitzungen(db):
    from . import zugang_daten as D
    offen = D.sitzungen_lesen(db, offen=True, letzte=200)
    zeilen = [(s["kuerzel"], s["benutzer"], _ja(s["entwickler"]), s["platz"], _zeit(s["beginn"]), _zeit(s["letzte"]),
               s["grund"] or "") for s in offen]
    andere = D.andere_online(db)
    text = (f"{len(offen)} offene Sitzung(en) an diesem Platz bzw. dieser Datenbank. "
            + (f"Kollegen angemeldet: {', '.join(f'{k} ({r})' for k, r in sorted(andere.items()))}."
               if andere else "Keine Kollegen angemeldet (oder kein gemeinsamer Ordner/Server)."))
    return Teil("sitzungen", TITEL["sitzungen"], ("Kürzel", "Benutzer", "Entwickler", "Arbeitsplatz", "Beginn",
                                                  "Letzte Eingabe", "Stand"), zeilen, text)


def arbeitsplaetze(db):
    from . import zugang_daten as D
    gesperrt = D.plaetze_gesperrt(db)
    zeilen = []
    for p in D.arbeitsplaetze(db):
        g = gesperrt.get(p["platz"])
        zeilen.append((p["platz"], p["name"] or "", p["version"] or "", _zeit(p["zuerst"]), _zeit(p["zuletzt"]),
                       f"gesperrt ({g.get('grund') or 'ohne Grund'})" if g else "frei"))
    for platz, g in sorted(gesperrt.items()):
        if platz not in {z[0] for z in zeilen}:
            zeilen.append((platz, "", "", "", "", f"gesperrt ({g.get('grund') or 'ohne Grund'})"))
    return Teil("arbeitsplaetze", TITEL["arbeitsplaetze"], ("Arbeitsplatz", "Name", "Version", "Zuerst", "Zuletzt",
                                                            "Zustand"), zeilen,
                f"{len(zeilen)} Arbeitsplätze, davon {len(gesperrt)} gesperrt.")


def lizenz_status(inhalt, heute, ersetzt, gesperrt):
    """Zustand einer Lizenzdatei für die Übersicht: aktiv, abgelaufen, ersetzt, gesperrt."""
    lid = str(inhalt.get("lizenz_id") or "")
    if lid and lid in gesperrt:
        return "gesperrt"
    if lid and lid in ersetzt:
        return "ersetzt"
    bis = inhalt.get("gueltig_bis")
    if bis:
        try:
            if datetime.date.fromisoformat(str(bis)) < heute:
                return "abgelaufen"
        except ValueError:
            return "ungültiges Datum"
    return "gültig"


def lizenzen(lizenz_stelle, heute=None):
    from . import lizenz as L
    from . import module
    heute = heute or datetime.date.today()
    if lizenz_stelle is None:
        return Teil("lizenzen", TITEL["lizenzen"], ("Datei",), [], "Keine Lizenzverwaltung in diesem Programm.")
    o = Path(lizenz_stelle.ordner)
    sperr = L.sperrliste_pruefen(o / L.SPERRLISTE, lizenz_stelle.schluessel) or {}
    gesperrt = {str(x) for x in sperr.get("gesperrt") or ()}
    ersetzt = L.ersetzte(o)
    dateien = ([o / L.AKTIV] if (o / L.AKTIV).is_file() else []) + sorted((o / L.ALT).glob("*.lizenz"))
    try:
        from . import aktivierung
        if aktivierung.vorhanden(o):
            dateien.insert(0, None)
    except Exception as e:          # noqa: BLE001
        _protokoll.warnung(f"Übersicht: Aktivierung nicht lesbar ({e})")
    zeilen = []
    for p in dateien:
        try:
            if p is None:
                from . import aktivierung
                i, wo = aktivierung.pruefen(o, lizenz_stelle.schluessel), "Aktivierung (Lizenz 2.0)"
            else:
                i, wo = L.pruefen(p, lizenz_stelle.schluessel), ("aktiv" if p.name == L.AKTIV else f"alt/{p.name}")
        except L.LizenzFehler as e:
            zeilen.append((wo if p is None else p.name, "", "", "", "", "", f"ungültig: {e}"))
            continue
        except Exception as e:      # noqa: BLE001
            zeilen.append((str(p), "", "", "", "", "", f"nicht lesbar ({type(e).__name__})"))
            continue
        mods = i.get("module")
        zeilen.append((wo, str(i.get("lizenz_id") or ""), str(i.get("typ") or i.get("art") or ""),
                       ", ".join(x for x in (i.get("inhaber"), i.get("firma")) if x),
                       str(i.get("gueltig_bis") or "unbefristet"),
                       module.text(mods) if mods else "alle", lizenz_status(i, heute, ersetzt, gesperrt)))
    z = lizenz_stelle.zustand
    text = (f"Wirksam: {lizenz_stelle.text()}. " if z is not None else "") + \
        (f"Gleichzeitige Benutzer höchstens {lizenz_stelle.sitzungen_max()}. " if lizenz_stelle.sitzungen_max()
         else "") + f"Gesperrte Lizenzen laut Sperrliste: {len(gesperrt)}."
    return Teil("lizenzen", TITEL["lizenzen"], ("Datei", "Lizenz-ID", "Art", "Inhaber", "Gültig bis", "Module",
                                                "Zustand"), zeilen, text)


def konten(db):
    from . import zugang_daten as D
    zeilen = []
    staende = D._staende(db)
    for k, ko in sorted(D.konten(db).items()):
        st = staende.get(k) or {}
        zeilen.append((k, ko["name"], ", ".join(B.ROLLE_TITEL.get(r, r) for r in ko["rollen"]) or "–",
                       ", ".join(ko["plus"]) or "–", ", ".join(ko["minus"]) or "–", ko["status"],
                       _ja(ko["hash"] or ko["pin"]), _ja(ko["totp"]), _zeit(st.get("letzte")), st.get("platz") or ""))
    return Teil("konten", TITEL["konten"], ("Kürzel", "Name", "Rollen", "Zusätzlich", "Entzogen", "Status",
                                            "Passwort/PIN", "Einmalcode", "Letzte Anmeldung", "Platz"), zeilen,
                f"{len(zeilen)} {'Konto' if len(zeilen) == 1 else 'Konten'}. Der Entwickler hat kein Konto: er meldet sich nur mit seinem Ausweis an.")


def rechte():
    rollen = list(B.ROLLEN)
    zeilen = [(r.titel, r.name, r.gruppe, r.modul or "") + tuple("✓" if r.name in B.ROLLEN[k][1] else ""
                                                                    for k in rollen) for r in B.RECHTE]
    return Teil("rechte", TITEL["rechte"], ("Recht", "Name", "Gruppe", "Modul") + tuple(B.ROLLEN[k][0] for k in rollen),
                zeilen, "Die Rolle Entwickler hat alle Rechte, auch künftige, und entsteht nur durch den Ausweis.")


def protokoll(db, letzte=300):
    from . import zugang_daten as D
    zeilen = [(_zeit(e["zeit"]), e["aktion"], e["benutzer"] or "", e["arbeitsplatz"] or "", e["objekt"] or "",
               e["ergebnis"] or "", ", ".join(f"{k}={v}" for k, v in sorted((e["details"] or {}).items())))
              for e in reversed(D.protokoll_lesen(db, letzte))]
    return Teil("protokoll", TITEL["protokoll"], ("Zeit", "Aktion", "Benutzer", "Arbeitsplatz", "Objekt", "Ergebnis",
                                                  "Details"), zeilen, "Neueste zuerst, ohne Passwörter und Tokens.")


def versuche(db, letzte=300):
    from . import zugang_daten as D
    zeilen = [(_zeit(v["zeit"]), v["kuerzel"], v["platz"] or "", v["ergebnis"]) for v in reversed(D.versuche(db, None, letzte))]
    fehl = sum(1 for z in zeilen if z[3] != "ok")
    return Teil("versuche", TITEL["versuche"], ("Zeit", "Kürzel", "Arbeitsplatz", "Ergebnis"), zeilen,
                f"{len(zeilen)} Anmeldeversuche, davon {fehl} abgelehnt.")


def lizenzprotokoll(lizenz_stelle, letzte=300):
    from . import lizenz as L
    if lizenz_stelle is None:
        return Teil("lizenzprotokoll", TITEL["lizenzprotokoll"], ("Eintrag",), [], "Keine Lizenzverwaltung.")
    zeilen = [(z[:19], z[19:].strip()) for z in reversed(L.protokoll_lesen(lizenz_stelle.ordner, letzte))]
    return Teil("lizenzprotokoll", TITEL["lizenzprotokoll"], ("Zeit", "Eintrag"), zeilen,
                "Laden, Ersetzen, Ablauf und Prüfungen der Lizenz an diesem Rechner, neueste zuerst.")


def migration(db):
    from . import zugang_daten as D
    m = D.migrationen(db)
    zeilen = [(_zeit(x["zeit"]), f"{x['von']} → {x['nach']}", x["version"] or "", x["sicherung"] or "", x["status"])
              for x in m]
    text = D.bericht_text(m[-1]["bericht"]) if m and m[-1].get("bericht") else "Noch kein Migrationsbericht."
    return Teil("migration", TITEL["migration"], ("Zeit", "Schema", "Version", "Sicherung vorher", "Status"), zeilen,
                text)


# ------------------------------------------------------------------ alles
def sammeln(db, lizenz_stelle=None, heute=None):
    """Alle Teile der Übersicht (Liste von Teil). Ein Teil, der sich nicht lesen lässt, steht mit Grund da."""
    aufrufe = dict(system=lambda: system(db, lizenz_stelle), sitzungen=lambda: sitzungen(db),
                   arbeitsplaetze=lambda: arbeitsplaetze(db), lizenzen=lambda: lizenzen(lizenz_stelle, heute),
                   konten=lambda: konten(db), rechte=rechte, protokoll=lambda: protokoll(db),
                   versuche=lambda: versuche(db), lizenzprotokoll=lambda: lizenzprotokoll(lizenz_stelle),
                   migration=lambda: migration(db))
    aus = []
    for name, titel in TEILE:
        try:
            aus.append(aufrufe[name]())
        except Exception as e:      # noqa: BLE001 – ein Teil darf die Übersicht nicht verhindern
            _protokoll.warnung(f"Entwickler-Übersicht: Teil {name} nicht lesbar ({e})")
            aus.append(Teil(name, titel, ("Hinweis",), [], f"Nicht lesbar: {type(e).__name__}: {e}"))
    return aus


def darf(pruefstelle):
    """'' wenn die angemeldete Sitzung die Übersicht sehen darf, sonst der Grund."""
    if pruefstelle is None:
        return "Niemand angemeldet."
    return pruefstelle.grund(RECHT)
