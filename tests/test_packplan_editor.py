"""Test: Packeditor im Frachtrechner (Auftrag A-2026-003, Konzept K-2026-003 P0c/P0d, Freigabe Patrick 03.12.2026).

- Packplan bearbeiten …: Editor aus der angezeigten Packliste, Baum je Packstück, Bilanz je Position, Fracht live.
- Verschieben, neues Packstück, Teilen, Zusammenführen, Entfernen (Inhalt wird offen), Offene einsortieren,
  Rückgängig/Wiederholen; ungültige Aktionen werden abgelehnt und ändern nichts.
- Eigenschaften: Ladungsträger, Brutto von Hand, Sonderladung nur mit Bemerkung, Sicherung, Bündel.
- Bestätigen sperrt, Entsperren gibt frei.
- Übernahme: Packliste, Ladungsträger und Fracht aus dem Plan, Rezept-Knöpfe der Ladeansicht aus.
- Fracht berechnen im Angebot: Plan gespeichert, beim nächsten Öffnen wieder da; Mengenänderung -> veraltet mit Grund.
"""
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import fracht_angebot, packplan  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.fracht_seite import FrachtDialog  # noqa: E402
from rohrlaser.packplan_editor import ZIEL_NEU, ZIEL_OFFEN  # noqa: E402

BILDER = os.environ.get("PACKPLAN_BILDER")      # Ordner für Vorher-Nachher-Bilder (optional)


def ok(text):
    print("OK    ", text)


def bild(widget, name):
    if BILDER:
        app.processEvents()
        widget.grab().save(str(Path(BILDER) / f"{name}.png"))


app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
db.einstellung_setzen("absender_plz", "33129")
db.einstellung_setzen("palette_packkern", "ja")
db.fracht_richtwerte_laden("33129")
aid = beispiel_angebot.anlegen(db)
fenster = Hauptfenster(db, stumm=True)
fenster.resize(1300, 900)
r = fenster.fracht.rechner
fenster.fracht.zeigen(r)
r.plz.setText("20095")
assert r.aus_angebot_laden(aid)
assert r.packplan is None and "Automatischer Packvorschlag" in r.packplan_status.text()
assert not r.packplan_weg.isVisibleTo(r)
bild(r.packliste_box, "vorher_packliste")
ok("Ohne Packplan: automatischer Vorschlag, Knopf „Packplan bearbeiten …“ in der Packliste")

# --- Editor aus der angezeigten Packliste
d = r.packplan_dialog(stumm=True)
pos, werte = r.ware
soll = packplan.soll(pos, werte)
n_alt = len(r.packliste["paletten"])
assert len(d.plan["packstuecke"]) == n_alt and d.baum.topLevelItemCount() == n_alt
assert d.bilanz.rowCount() == len(soll) and not d.erg["offen"] and not d.erg["fehler"]
assert all(d.bilanz.item(i, 3).text() == "0" for i in range(d.bilanz.rowCount()))
assert "Fracht:" in d.fracht.text() and "€" in d.fracht.text(), d.fracht.text()
assert d.ansicht.packliste and d.ansicht.packliste.get("packplan")
ok(f"Editor: {n_alt} Packstück(e) wie die Packliste, Bilanz je Position ({len(soll)}) ohne offene Teile, Fracht live")

p1 = d.plan["packstuecke"][0]["id"]
pid, da = d.plan["packstuecke"][0]["inhalt"][0]["pos_id"], d.plan["packstuecke"][0]["inhalt"][0]["stueck"]
assert da >= 2
vorher = copy.deepcopy(d.plan)
assert not d.verschieben_dialog(pid, p1, ZIEL_NEU, stueck=da + 1)
assert d.plan == vorher and "nur" in d.letzte_meldung, d.letzte_meldung
ok(f"Mehr verschieben als vorhanden abgelehnt, Plan unverändert ({d.letzte_meldung})")

d.p_lht.setCurrentIndex(max(0, d.p_lht.findData(d.plan["packstuecke"][0]["lht_id"])))
assert d.verschieben_dialog(pid, p1, ZIEL_NEU, stueck=1)
assert len(d.plan["packstuecke"]) == n_alt + 1 and packplan.menge(d.plan["packstuecke"][-1], pid) == 1
assert not d.erg["offen"] and not d.erg["fehler"]
assert d.plan["status"] == packplan.BEARBEITET and d.protokoll.count() == 1
p_neu = d.plan["packstuecke"][-1]["id"]
ok("1 Stück auf ein neues Packstück verschoben: Bilanz hält, Status „von Hand bearbeitet“, Protokoll")

d.rueckgaengig()
assert d.plan == vorher
d.wiederholen()
assert len(d.plan["packstuecke"]) == n_alt + 1
ok("Rückgängig / Wiederholen")

assert d.verschieben_dialog(pid, p_neu, ZIEL_OFFEN, stueck=1)
assert d.erg["offen"] == {str(pid): 1} and "Offen" in d.baum.topLevelItem(d.baum.topLevelItemCount() - 1).text(0)
assert len(d.plan["packstuecke"]) == n_alt          # leeres Packstück entfällt
assert d.bilanz.item([d.bilanz.item(i, 0).text() for i in range(d.bilanz.rowCount())].index(
    d.namen.get(str(pid), str(pid))), 3).text() == "1"
d.einsortieren()
assert not d.erg["offen"] and len(d.plan["packstuecke"]) == n_alt + 1
ok("Zu den offenen Teilen und wieder einsortieren: offen sichtbar (Baum und Bilanz rot), danach alles gepackt")

# Teilen und Zusammenführen
d.gewaehlt = p1
n = len(d.plan["packstuecke"])
d._teilen()
assert len(d.plan["packstuecke"]) == n + 1 and not d.erg["offen"]
neu = d.plan["packstuecke"][-1]["id"]
d.gewaehlt = neu
assert d.aktion("zusammenfuehren", pid=p1, mit=neu)
assert len(d.plan["packstuecke"]) == n and not d.erg["offen"]
ok("Teilen und Zusammenführen: Stückzahl bleibt")

# Entfernen: Inhalt wird offen, nie verloren
letzte = d.plan["packstuecke"][-1]
assert d.aktion("loeschen", pid=letzte["id"])
assert sum(d.erg["offen"].values()) == sum(x["stueck"] for x in letzte["inhalt"])
d.rueckgaengig()
ok("Packstück entfernen: Inhalt steht als offen (Rückgängig stellt her)")

# Eigenschaften: Brutto von Hand, Sonderladung nur mit Bemerkung, Sicherung
d.gewaehlt = p1
d.neu_zeigen()
assert d.gewaehlt == p1
d.p_brutto_hand.setChecked(True)
d.p_brutto.setText("345")
d.eigenschaften_uebernehmen()
assert d.erg["je"][p1]["brutto"] == 345 and d.erg["je"][p1]["hand"]
d.p_sonder.setChecked(True)
d.p_bemerkung.setText("")
d.eigenschaften_uebernehmen()
assert not packplan.packstueck(d.plan, p1).get("sonderladung") and "Bemerkung" in d.letzte_meldung
d.p_sonder.setChecked(True)
d.p_bemerkung.setText("mit Kran verladen")
d.eigenschaften_uebernehmen()
assert packplan.packstueck(d.plan, p1)["sonderladung"]
d.p_sicherung.insertRow(0)
from PySide6.QtWidgets import QTableWidgetItem  # noqa: E402

for c, w in enumerate(("Kantenschutz", "4", "1,50", "0,2")):
    d.p_sicherung.setItem(0, c, QTableWidgetItem(w))
d.eigenschaften_uebernehmen()
sich = packplan.packstueck(d.plan, p1)["sicherung"]
assert sich and sich[0]["art"] == "Kantenschutz" and sich[0]["anzahl"] == 4, sich
assert abs(sum(x for _, x in packplan.sicherung_kosten(d.plan)) - 6.0) < 1e-6
assert d.aktion("buendel", pid=p1, pos_id=pid, stueck_je=1, umreifung=2)
assert packplan.packstueck(d.plan, p1)["buendel"]
ok("Eigenschaften: Brutto 345 kg von Hand, Sonderladung nur mit Bemerkung, Sicherung 4 × 1,50 €, Bündel")

# Bestätigen sperrt
assert d.aktion("bestaetigen")
assert not d.k_verschieben.isEnabled() and d.k_sperre.text() == "Entsperren"
assert not d.aktion("neues_packstueck", lht_id=d.plan["packstuecke"][0]["lht_id"])
assert d.aktion("entsperren") and d.k_verschieben.isEnabled()
assert d.aktion("bestaetigen")
bild(d, "nachher_packeditor")
ok("Bestätigen sperrt den Plan (Knöpfe aus, Aktionen abgelehnt), Entsperren gibt frei")

# --- Übernahme in den Rechner
r.packplan_setzen(d.plan)
assert r.packliste.get("packplan") and r.packplan_weg.isVisibleTo(r)
assert "bestätigt" in r.packplan_status.text(), r.packplan_status.text()
lht_plan = packplan.lht_liste(*_e, r.daten["lht"]) if (_e := (r.packplan, packplan.rechnen(
    r.packplan, pos, werte, r.daten["lht"], r._pack_einst()))) else None
assert [(x["lht_id"], x["anzahl"]) for x in r.lht_eintraege()] == [(x["lht_id"], x["anzahl"]) for x in lht_plan]
e = r.rechnen()
assert e["gesamt"] is not None, e.get("fehler")
r.rechts_reiter.setCurrentIndex(3)
app.processEvents()
r.pack_ansicht.leinwand.wahl = 0
r.pack_ansicht._knoepfe()
assert not r.pack_ansicht.allein.isEnabled() and "Packeditor" in r.pack_ansicht.allein.toolTip()
assert r.pack_hand == {}
bild(r.packliste_box, "nachher_packliste")
ok(f"Übernommen: Ladungsträger aus dem Plan ({', '.join(f'{x['anzahl']} × {x['lht_id']}' for x in lht_plan)}), "
   f"Fracht {e['gesamt']:.2f} €, Ladeansicht ohne Rezept-Knöpfe")

# --- Fracht berechnen im Angebot: speichern und wieder öffnen
seite = fenster.angebot_oeffnen(aid)
dlg = FrachtDialog(seite)
dlg.rechner.plz.setText("20095")
dlg.rechner.packvorschlag()
dlg.rechner.packplan_setzen(copy.deepcopy(d.plan))
assert dlg.rechner.packliste.get("packplan")
assert dlg.uebernehmen()
dd = fracht_angebot.daten(db.angebot(aid))
assert dd.get("packplan") and "palette_hand" not in (dd.get("paletten") or {})
assert packplan.lesen(dd["packplan"])["packstuecke"] == d.plan["packstuecke"]
seite = fenster.angebot_oeffnen(aid)
dlg2 = FrachtDialog(seite)
assert dlg2.rechner.packplan and dlg2.rechner.packplan["packstuecke"] == d.plan["packstuecke"]
dlg2.rechner.packvorschlag()
assert dlg2.rechner.packliste.get("packplan")
dlg2.reject()
ok("Fracht berechnen …: Packplan im Angebot gespeichert (ohne altes Rezept), beim nächsten Öffnen wieder wirksam")

# --- Mengenänderung: veraltet mit Grund, Rechner packt automatisch
pos2 = copy.deepcopy(pos)
for p in pos2:
    if str(p.get("id")) == str(pid):
        p["stueck"] = int(p["stueck"]) + 5
r.ware = (pos2, werte)
r.packvorschlag()
assert not r.packliste.get("packplan") and r.packplan_grund and "veraltet" in r.packplan_grund
assert "veraltet" in r.packplan_status.text()
ok(f"Stückzahl geändert: {r.packplan_grund[:70]}…, Fracht rechnet automatisch")

d2 = r.packplan_dialog(stumm=True)
assert d2.erg["offen"] == {str(pid): 5}
assert not d2.k_einsortieren.isEnabled()         # bestätigter Plan: erst entsperren
d2.einsortieren()
assert d2.erg["offen"] and "entsperren" in d2.letzte_meldung.lower(), d2.letzte_meldung
assert d2.aktion("entsperren")
d2.einsortieren()
assert not d2.erg["offen"]
r.packplan_setzen(d2.plan)
assert r.packliste.get("packplan") and not r.packplan_grund
ok("Bestätigter Plan: erst entsperren, dann die 5 neuen Teile einsortiert: Plan wieder wirksam")

json.dumps(r.packplan)
print("OK: Packeditor")
