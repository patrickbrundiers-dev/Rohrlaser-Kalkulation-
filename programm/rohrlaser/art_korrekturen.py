"""Prüfsammlung wächst von selbst (Vorschlag N5, Patrick 07.11.2026): jede im Prüfdialog von Hand geänderte Art eines
STEP-Teils (z. B. Rundstahl → Drehteil, Blech → Flachstahl) merkt sich das Programm im Ordner Daten/Prüfsammlung:
eine Zeile in korrekturen.jsonl mit den Kennwerten der Messung (Hüllmaße, Volumen, Flächen, Regel, Merkmale) und ein
kleines Vorschaubild. Datei-, Artikel- und Bauteilnamen stehen nicht in korrekturen.jsonl. Das Support-Paket nimmt
den Ordner mit; daraus werden neue Erkennungsregeln und Testfälle. Seit 0.9.606 (Patrick 01.12.2026) liegt von jeder
STEP-Datei mit Problemteil zusätzlich eine Kopie in Prüfsammlung/STEP (step_merken, unten); ins Support-Paket kommt
sie nur mit dem Haken „STEP-Dateien der Problemteile mitsenden“.
"""
import datetime
import json
import uuid
from pathlib import Path

ORDNER = "Prüfsammlung"
DATEI = "korrekturen.jsonl"
HOECHSTENS = 500            # ältere Einträge (und ihre Bilder) fallen weg
KENNWERTE = ("bauteiltyp", "profilform", "abm_a", "abm_b", "wandstaerke", "laenge", "huelle", "volumen", "n_flaechen",
             "n_kanten", "art_regel", "art_grund", "sicherheit", "drehfraes")


def ordner(db_pfad):
    return Path(db_pfad).parent / ORDNER


def art_text(m):
    from . import step
    return f"{step.art_gruppe(m)}: {m.get('profilform') or m.get('bauteiltyp') or '?'}"


def start_merken(messwerte):
    """Art jedes Teils vor dem Prüfdialog: {(Datei, Körper): (Text, Kennwerte)}."""
    return {(m.get("datei"), str(m.get("koerper"))): (art_text(m), kennwerte(m)) for m in messwerte
            if not m.get("fehler")}


def kennwerte(m):
    out = {k: m.get(k) for k in KENNWERTE if m.get(k) not in (None, "")}
    if m.get("hinweise"):
        out["hinweise"] = str(m["hinweise"])[:300]
    return out


def korrekturen(start, messwerte):
    """Teile, deren Art im Prüfdialog geändert wurde: Liste dict(gemessen, gewaehlt, kennwerte, m)."""
    out, gesehen = [], set()
    for m in messwerte:
        s = start.get((m.get("datei"), str(m.get("koerper"))))
        if s is None or m.get("fehler"):
            continue
        neu = art_text(m)
        if neu == s[0]:
            continue
        from . import step
        schl = step.art_schluessel(m) or (s[0], neu, json.dumps(s[1], sort_keys=True, default=str))
        if schl in gesehen:         # gleiche Teile einer Baugruppe nur einmal
            continue
        gesehen.add(schl)
        out.append(dict(gemessen=s[0], gewaehlt=neu, kennwerte=s[1], m=m))
    return out


def _bild(m):
    """Vorschaubild (PNG-Bytes) der gewählten Art oder None (ohne 3D-Daten, ohne Qt)."""
    try:
        from PySide6.QtCore import QBuffer, QIODevice
        from . import step
        from .ansicht3d import entpacken, vorschaubild
        netz = step.netz_der_art(m)
        pix = vorschaubild(entpacken(netz) if isinstance(netz, (bytes, bytearray)) else netz, 240, 160)
        if pix is None:
            return None
        puffer = QBuffer()
        puffer.open(QIODevice.WriteOnly)
        pix.save(puffer, "PNG")
        return bytes(puffer.data())
    except Exception:  # das Bild darf das Merken nie verhindern
        return None


def merken(ziel, liste, version=None, jetzt=None):
    """Korrekturen (aus korrekturen()) anhängen. Ergebnis: Anzahl gespeicherter Einträge."""
    if not liste:
        return 0
    from . import VERSION
    ziel = Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    jetzt = jetzt or datetime.datetime.now()
    zeilen = []
    for k in liste:
        e = dict(id=uuid.uuid4().hex[:12], datum=jetzt.isoformat(timespec="seconds"), version=version or VERSION,
                 gemessen=k["gemessen"], gewaehlt=k["gewaehlt"], kennwerte=k["kennwerte"])
        bild = _bild(k["m"])
        if bild:
            (ziel / f"{e['id']}.png").write_bytes(bild)
            e["bild"] = f"{e['id']}.png"
        zeilen.append(json.dumps(e, ensure_ascii=False, default=str))
    datei = ziel / DATEI
    alt = datei.read_text(encoding="utf-8").splitlines() if datei.is_file() else []
    alle = alt + zeilen
    for z in alle[:-HOECHSTENS]:            # zu viele: die ältesten mit Bild löschen
        try:
            b = json.loads(z).get("bild")
            if b:
                (ziel / b).unlink(missing_ok=True)
        except (ValueError, OSError):
            pass
    datei.write_text("\n".join(alle[-HOECHSTENS:]) + "\n", encoding="utf-8")
    return len(zeilen)


def eintraege(ziel):
    datei = Path(ziel) / DATEI
    if not datei.is_file():
        return []
    out = []
    for z in datei.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(z))
        except ValueError:
            continue
    return out


def dateien(ziel):
    """Dateien für das Support-Paket: korrekturen.jsonl und die Bilder."""
    ziel = Path(ziel)
    if not (ziel / DATEI).is_file():
        return []
    return [ziel / DATEI] + sorted(p for p in ziel.glob("*.png"))


# ------------------------------------------------------------------ STEP-Dateien der Problemteile (Patrick 01.12.2026)
# „Kann man einstellen, dass die STEP-Daten, die fehlerhaft waren, direkt im Support-Paket mit gespeichert werden?“
# Beim Übernehmen aus dem Prüfdialog legt das Programm von jeder STEP-Datei mit einem Problemteil (Art von Hand
# geändert, nicht messbar oder mit Fehler gemessen) eine Kopie in Prüfsammlung/STEP ab. Das Support-Paket nimmt sie
# nur mit, wenn der Haken „STEP-Dateien der Problemteile mitsenden“ gesetzt ist (Kundendaten).
STEP_ORDNER = "STEP"
STEP_LISTE = "step.jsonl"
STEP_HOECHSTENS = 30            # so viele Dateien bleiben (die neuesten)
STEP_MB = 200                   # und zusammen höchstens so viel
STEP_DATEI_MB = 100             # größere Dateien werden nicht kopiert


def step_ordner(ziel):
    return Path(ziel) / STEP_ORDNER


def problem_dateien(messwerte, korrektur_liste=()):
    """{Dateiname: Grund} der STEP-Dateien mit Problemteilen: Art von Hand geändert, nicht messbar, Fehler."""
    out = {}
    for k in korrektur_liste or ():
        d = (k.get("m") or {}).get("datei")
        if d:
            out.setdefault(d, f"Art von Hand geändert: {k['gemessen']} → {k['gewaehlt']}")
    for m in messwerte or ():
        d = m.get("datei")
        if not d or d in out:
            continue
        if m.get("fehler"):
            out[d] = f"Fehler beim Messen: {str(m['fehler'])[:200]}"
        elif m.get("pruefstatus") == "nicht messbar":
            out[d] = "nicht messbar" + (f": {str(m.get('hinweise'))[:200]}" if m.get("hinweise") else "")
    return out


def _pruefsumme(pfad):
    import hashlib
    h = hashlib.sha1()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def step_eintraege(ziel):
    datei = step_ordner(ziel) / STEP_LISTE
    if not datei.is_file():
        return []
    out = []
    for z in datei.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(z))
        except ValueError:
            continue
    return out


def step_merken(ziel, quellen, gruende, version=None, jetzt=None):
    """STEP-Dateien kopieren. quellen = {Dateiname: Pfad}, gruende = {Dateiname: Grund} (problem_dateien). Gleicher
    Inhalt wird nur einmal abgelegt. Danach bleiben die neuesten STEP_HOECHSTENS Dateien, zusammen höchstens STEP_MB.
    Ergebnis: Anzahl neu abgelegter Dateien."""
    import shutil
    from . import VERSION
    ordner = step_ordner(ziel)
    jetzt = jetzt or datetime.datetime.now()
    alt = step_eintraege(ziel)
    summen = {e.get("pruefsumme") for e in alt}
    neu = []
    for name, grund in gruende.items():
        quelle = quellen.get(name)
        try:
            if quelle is None or not Path(quelle).is_file() or Path(quelle).stat().st_size > STEP_DATEI_MB * 2 ** 20:
                continue
            summe = _pruefsumme(quelle)
            if summe in summen:
                continue
            ordner.mkdir(parents=True, exist_ok=True)
            ziel_name = f"{jetzt:%Y-%m-%d_%H%M%S}_{uuid.uuid4().hex[:6]}_{Path(name).name}"
            shutil.copy2(quelle, ordner / ziel_name)
        except OSError:
            continue
        summen.add(summe)
        neu.append(dict(datei=ziel_name, original=Path(name).name, grund=grund, datum=jetzt.isoformat(timespec="seconds"),
                        version=version or VERSION, pruefsumme=summe, groesse=(ordner / ziel_name).stat().st_size))
    if not neu:
        return 0
    alle = alt + neu
    behalten, summe_b = [], 0
    for e in reversed(alle):                # die neuesten zuerst behalten
        g = int(e.get("groesse") or 0)
        if len(behalten) < STEP_HOECHSTENS and summe_b + g <= STEP_MB * 2 ** 20 and (ordner / e["datei"]).is_file():
            behalten.append(e)
            summe_b += g
        else:
            (ordner / e["datei"]).unlink(missing_ok=True)
    behalten.reverse()
    (ordner / STEP_LISTE).write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in behalten),
                                     encoding="utf-8")
    return len(neu)


def step_dateien(ziel):
    """STEP-Dateien für das Support-Paket (mit der Liste step.jsonl: Grund, Datum, Version je Datei)."""
    ordner = step_ordner(ziel)
    eintraege = step_eintraege(ziel)
    da = [ordner / e["datei"] for e in eintraege if (ordner / e["datei"]).is_file()]
    return ([ordner / STEP_LISTE] + da) if da else []
