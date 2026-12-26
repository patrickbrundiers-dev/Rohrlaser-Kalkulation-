"""Server wiederherstellen (Plan „Serverbetrieb robuster und besser“, Paket S8, Patrick 25.12.2026). Ohne Qt.

Fällt der Server-Rechner aus (Platte defekt, Rechner gestohlen), baut die IT auf einem neuen Rechner den Server aus
der Sicherung neu auf: Programm installieren, Server-Assistent → Variante „Server wiederherstellen“. Der Assistent
fragt nur den Sicherungsordner (NAS bzw. zweites Ziel oder ein kopierter Sicherungsordner), das Sicherungskennwort,
optional einen Zeitpunkt und die üblichen Angaben (Server-Ordner, Administrator, Adressen) und führt aus:

  Voraussetzungen und Sicherung prüfen → leeren Server anlegen → Datenbank aus der neuesten guten Sicherung (oder
  Basissicherung + WAL-Archiv bis zum Zeitpunkt) einspielen, geprüft gegen die Prüfwerte → Ablage auf den Stand der
  Sicherung → Zertifikate und Zugangsdatei aus der Sicherung (die Arbeitsplätze verbinden sich ohne neue
  Zugangsdatei) → Sicherungskennwort wieder setzen → Netz, Dienst, Firewall, Freigabe, Aufgaben wie beim Einrichten
  → Sicherung des wiederhergestellten Stands mit Probe → Funktionstest.

Gelesen wird aus dem Sicherungsordner nur; geschrieben wird nur im neuen Server-Ordner. Die Bausteine sind dieselben
wie bei „zurueckholen“ (server_sicherung.zurueckholen, server_wal.auf_zeitpunkt), nur auf einem leeren Server.
"""
import datetime
from pathlib import Path

from . import server_sicherung as ss
from . import server_wal as sw


class WiederherstellenFehler(Exception):
    pass


def _zeit(zeitpunkt):
    if not zeitpunkt:
        return None
    return sw._zeit_text(zeitpunkt)[0]


def sicherungen(quelle):
    """Gute Serversicherungen im Sicherungsordner (neueste zuerst); auch eine Ebene tiefer (z. B. NAS\\Rohrlaser)."""
    q = Path(quelle)
    orte = [q] + ([p for p in sorted(q.iterdir()) if p.is_dir()] if q.is_dir() else [])
    out = []
    for o in orte:
        out += [x for x in ss.sicherungen_in(o) if x["gut"]]
    return sorted(out, key=lambda x: x.get("zeit") or "", reverse=True)


def basen(quelle):
    """Gute Basissicherungen im Sicherungsordner (<Quelle>/Basis), neueste zuerst."""
    o = Path(quelle) / sw.BASIS
    out = []
    if o.is_dir():
        import json
        for d in sorted(o.iterdir()):
            try:
                m = json.loads((d / "basis.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if m.get("gut"):
                out.append(dict(m, ordner=d))
    return sorted(out, key=lambda m: m.get("zeit", ""), reverse=True)


def pruefen(quelle, zeitpunkt=None):
    """Was im Sicherungsordner liegt und ob es reicht (nur lesen). Ergebnis: dict(sicherung, basis, wal, zeitpunkt,
    fehler [Text], hinweise [Text])."""
    out = dict(sicherung=None, basis=None, wal=0, zeitpunkt=None, fehler=[], hinweise=[])
    q = Path(quelle) if quelle else None
    if q is None or not q.is_dir():
        out["fehler"].append(f"Sicherungsordner {quelle or '(leer)'} ist nicht erreichbar.")
        return out
    try:
        zp = _zeit(zeitpunkt)
    except (ValueError, sw.WalFehler) as e:
        out["fehler"].append(f"Zeitpunkt: {e}")
        return out
    out["zeitpunkt"] = zp
    alle = sicherungen(q)
    if zp is not None:
        vorher = [x for x in alle if x.get("zeit") and datetime.datetime.fromisoformat(x["zeit"]).astimezone() <= zp]
        out["sicherung"] = (vorher or alle or [None])[0]
        b = [m for m in basen(q) if datetime.datetime.fromisoformat(m["zeit"]).astimezone() <= zp]
        out["basis"] = b[0] if b else None
        w = q / sw.ZIEL2_WAL
        out["wal"] = sum(1 for p in w.iterdir() if sw._ist_wal(p.name)) if w.is_dir() else 0
        if out["basis"] is None:
            out["fehler"].append(f"Für {zp:%d.%m.%Y %H:%M} liegt keine Basissicherung davor in {q / sw.BASIS}: "
                                 "ohne Zeitpunkt die neueste Sicherung nehmen.")
        elif not out["wal"]:
            out["fehler"].append(f"Im Sicherungsordner fehlt das WAL-Archiv ({q / sw.ZIEL2_WAL}).")
    else:
        out["sicherung"] = alle[0] if alle else None
    if out["sicherung"] is None:
        if zp is None:
            out["fehler"].append(f"In {q} liegt keine gute Serversicherung (server_….pgdump mit bestandener Probe).")
        else:
            out["hinweise"].append("Keine tägliche Sicherung gefunden: Zertifikate und Ablage kommen nicht mit "
                                   "zurück (neue Zugangsdatei an alle Arbeitsplätze).")
    elif not ss.neben(out["sicherung"]["datei"], ss.KONFIG).exists():
        out["hinweise"].append("Zur Sicherung fehlen die Server-Einstellungen: neue Zertifikate, neue Zugangsdatei.")
    return out


def text(befund):
    z = []
    s = befund.get("sicherung")
    if s:
        z.append(f"Sicherung: {Path(s['datei']).name} vom {str(s.get('zeit'))[:16].replace('T', ' ')} "
                 f"({s.get('mb', 0):.1f} MB, Probe bestanden)")
    if befund.get("zeitpunkt"):
        b = befund.get("basis")
        z.append(f"Zeitpunkt {befund['zeitpunkt']:%d.%m.%Y %H:%M:%S}: Basissicherung "
                 f"{b['zeit'][:16].replace('T', ' ') if b else 'FEHLT'}, {befund['wal']} WAL-Dateien")
    z += [f"FEHLER: {f}" for f in befund.get("fehler") or []]
    z += [f"Hinweis: {h}" for h in befund.get("hinweise") or []]
    return "\n".join(z)


def zurueckholen(server, quelle, kennwort=None, zeitpunkt=None, zertifikat=True, melden=print):
    """Datenbank, Ablage und (zertifikat=True) Zertifikate/Zugangsdatei aus dem Sicherungsordner in den gerade
    angelegten Server. Ergebnis: dict(sicherung, bis, zertifikat, ablage)."""
    melden = melden or (lambda _t: None)
    befund = pruefen(quelle, zeitpunkt)
    if befund["fehler"]:
        raise WiederherstellenFehler("\n".join(befund["fehler"]))
    s = befund["sicherung"]
    if zertifikat and s is not None:            # vor jeder Änderung: Schlüssel lesbar? (Kennwort richtig)
        ss.konfiguration_lesen(s["datei"], kennwort)
    out = dict(sicherung=str(s["datei"]) if s else None, bis=None, zertifikat=[], ablage=None)
    if befund["zeitpunkt"] is not None:
        sw.auf_zeitpunkt(server, befund["zeitpunkt"], melden=melden, ziel2=Path(quelle), zurueckholen=True,
                               mit_ablage=False)
        out["bis"] = befund["zeitpunkt"].isoformat(timespec="seconds")
        if s is not None:
            from . import dokumente_sicherung as ds
            if ds.liste(s["datei"]) is not None:
                with server.programm_verbinden() as con:
                    from . import server_betrieb as sb
                    info = sb.info_lesen(con)
                ablage = ss.ablage_lokal(server, info)
                ablage.mkdir(parents=True, exist_ok=True)
                out["ablage"] = ds.zurueckholen(s["datei"], ablage)
                melden(f"Ablage {ablage} auf den Stand von {Path(s['datei']).name}.")
            if zertifikat:
                out["zertifikat"] = ss.konfiguration_zurueckholen(server, s["datei"], kennwort)
    else:
        b = ss.zurueckholen(server, s["datei"], melden=melden, mit_ablage=True, mit_zertifikat=zertifikat,
                            kennwort=kennwort)
        out.update(zertifikat=b["zertifikat"], ablage=b["ablage"], bis=s.get("zeit"))
    if out["zertifikat"]:
        melden("Zertifikate und Zugangsdatei aus der Sicherung übernommen: die Arbeitsplätze verbinden sich ohne "
               "neue Zugangsdatei. Server startet neu.")
        server.stoppen()
        server.starten()
    if kennwort:
        server.sicherungskennwort_setzen(kennwort)
    return out
