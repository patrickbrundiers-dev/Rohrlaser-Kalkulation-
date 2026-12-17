"""Datenhaltung Phase B (Patrick 15.12.2026): nach 30 Tagen fallen nur Kopien und Zwischenstände weg, jede Löschung
nur, wenn das Original noch da ist.

A1 Angebotsakte: alte Fassungen Gesamt/Intern/Technik und alte Schnittschemata älter als 30 Tage weg; Fassungen an
   den Kunden, junge Fassungen und Fassungen ohne aktuelle Datei bleiben; die aktuellen Dateien bleiben.
A2 PPEASE-Ablage wird nie angefasst (auch wenn sie unter der Ablage liegt).
A3 Austausch _Versionen: alt + Original da -> weg; ohne Original bleibt; PPEASE-Bereich nie.
A4 Original verschwindet zwischen Plan und Ausführung: Fassung bleibt. Einmal am Tag (Merker).
A5 Spiegel Dokumente\\alt: ersetzte Stände nach 30 Tagen weg, Stände gelöschter Dateien bleiben bis 60 Tage.
A6 Angebots-Cache: unbenutzt seit 30 Tagen (vorher 180).
A7 Spiegel auf derselben Platte als Verweis (Patrick 17.12.2026)."""
import datetime
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "programm"))

from rohrlaser import aufbewahrung as ab, austausch_dateien as ad, dauermerker, dokumente_sicherung as ds  # noqa: E402


def ok(text):
    print("OK  " + text)


def datei(p, inhalt=b"x" * 100, alter_tage=0):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(inhalt)
    if alter_tage:
        t = time.time() - alter_tage * 86400
        os.utime(p, (t, t))
    return p


tmp = Path(tempfile.mkdtemp(prefix="aufbewahrung_"))
ablage = tmp / "Angebote"
akte = ablage / "2026" / "2026-00012 Kunde" / "Angebotsakte"
pdf, vers, schnitt = akte / "PDF", akte / "PDF" / "Versionen", akte / "Schnittschemata"
for z in ("Gesamt", "Kunde", "Intern"):
    datei(pdf / f"Angebot_2026-00012_{z}.pdf")
datei(schnitt / "Angebot_2026-00012_Schnittschema.pdf")
g_alt = datei(vers / "Angebot_2026-00012_Gesamt_V1_2026-10-01_0800.pdf", alter_tage=45)
g_alt2 = datei(vers / "Angebot_2026-00012_Gesamt_V1_2026-10-01_0800_2.pdf", alter_tage=45)
i_alt = datei(vers / "Angebot_2026-00012_Intern_V1_2026-10-01_0800.pdf", alter_tage=45)
k_alt = datei(vers / "Angebot_2026-00012_Kunde_V1_2026-10-01_0800.pdf", alter_tage=400)
t_alt = datei(vers / "Angebot_2026-00012_Technik_V1_2026-10-01_0800.pdf", alter_tage=45)   # Technik.pdf fehlt
g_jung = datei(vers / "Angebot_2026-00012_Gesamt_V2_2026-12-10_0800.pdf", alter_tage=5)
s_alt = datei(schnitt / "Angebot_2026-00012_Schnittschema_V1_2026-10-01_0800.pdf", alter_tage=45)
fremd = datei(vers / "Notiz.pdf", alter_tage=400)

# PPEASE-Ablage unter der Ablage
ppease = ablage / "PPEASE"
pp_akte = ppease / "2026-44327" / "Angebotsakte"
datei(pp_akte / "PDF" / "Angebot_9_Gesamt.pdf")
pp_alt = datei(pp_akte / "PDF" / "Versionen" / "Angebot_9_Gesamt_V1_2026-10-01_0800.pdf", alter_tage=90)

plan = ab.planen(None, [ablage], sperre=[ppease])
weg = {f for f, _ in plan}
assert weg == {g_alt, g_alt2, i_alt, s_alt}, sorted(p.name for p in weg)
for f, o in plan:
    assert o.is_file() and o.parent in (pdf, schnitt), (f, o)
assert all(f.exists() for f in weg), "Planen ändert nichts"
erg = ab.ausfuehren(plan)
assert erg["geloescht"] == 4 and erg["frei"] == 400 and not erg["fehler"], erg
assert not any(f.exists() for f in weg)
for bleibt in (k_alt, t_alt, g_jung, fremd, pp_alt, *pdf.glob("*.pdf"), schnitt / "Angebot_2026-00012_Schnittschema.pdf"):
    assert bleibt.exists(), bleibt
ok("A1 Angebotsakte: alte Gesamt/Intern/Schnittschema weg, Kunde, junge, ohne Original und aktuelle bleiben")
assert pp_alt.exists() and ab.planen(None, [ppease], sperre=[ppease]) == []
ok("A2 PPEASE-Ablage wird nie angefasst")

# ---------------------------------------------------------------- A3 Austausch
aus = tmp / "Austausch"
pers = aus / ad.PERSOENLICH_ORDNER / "PB"
datei(aus / "Plan.xlsx")
a_alt = datei(aus / ad.VERSIONEN / "Plan_V1_2026-10-01_080000_PB.xlsx", alter_tage=40)
a_jung = datei(aus / ad.VERSIONEN / "Plan_V2_2026-12-14_080000_PB.xlsx", alter_tage=1)
a_ohne = datei(aus / ad.VERSIONEN / "Weg_V1_2026-10-01_080000_PB.xlsx", alter_tage=40)
datei(pers / "Mein.docx")
p_alt = datei(pers / ad.VERSIONEN / "Mein_V1_2026-10-01_080000_PB.docx", alter_tage=40)
pp_ord = tmp / "PPEASE_Haupt"
datei(pp_ord / "2026-1" / "Angebot.pdf")
pp_v = datei(pp_ord / "2026-1" / ad.VERSIONEN / "Angebot_V1_2026-10-01_080000_PB.pdf", alter_tage=40)
w = {ad.DATEIEN: aus, ad.PERSOENLICH: pers, ad.ANFRAGEN: None, ad.ANGEBOTE: None, ad.PPEASE: pp_ord}
plan = ab.planen(w, [], sperre=[pp_ord])
assert sorted(f for f, _ in plan) == sorted([a_alt, p_alt]), plan
ab.ausfuehren(plan)
assert not a_alt.exists() and not p_alt.exists() and a_jung.exists() and a_ohne.exists() and pp_v.exists()
ok("A3 Austausch: alte Fassungen mit Original weg, junge und ohne Original bleiben, PPEASE nie")

# ---------------------------------------------------------------- A4 Original weg, täglich
o = datei(tmp / "B" / "Angebotsakte" / "PDF" / "Angebot_5_Intern.pdf")
v = datei(tmp / "B" / "Angebotsakte" / "PDF" / "Versionen" / "Angebot_5_Intern_V1_2026-10-01_0800.pdf", alter_tage=40)
plan = ab.planen(None, [tmp / "B"])
assert [f for f, _ in plan] == [v]
o.unlink()
assert ab.ausfuehren(plan)["geloescht"] == 0 and v.exists(), "Original fehlt: Fassung bleibt"
daten = tmp / "Daten"
daten.mkdir()
datei(o)
heute = datetime.date(2026, 12, 15)
assert ab.taeglich(daten, [tmp / "B"], heute=heute)["geloescht"] == 1 and not v.exists()
assert ab.taeglich(daten, [tmp / "B"], heute=heute) is None, "am selben Tag nur einmal"
assert ab.faellig(daten, heute + datetime.timedelta(days=1))
ok("A4 Original vor dem Löschen erneut geprüft; Aufräumen einmal am Tag")

# ---------------------------------------------------------------- A5 Spiegel
sich = tmp / "Sicherung"
quelle = tmp / "Ablage"
datei(quelle / "a" / "da.pdf")
alt_ord = sich / ds.ORDNER / ds.ALT
heute = datetime.date(2026, 12, 15)
t40 = (heute - datetime.timedelta(days=40)).isoformat()
t10 = (heute - datetime.timedelta(days=10)).isoformat()
t70 = (heute - datetime.timedelta(days=70)).isoformat()
ersetzt = datei(alt_ord / t40 / "a" / "da.pdf")
geloescht = datei(alt_ord / t40 / "a" / "weg.pdf")
jung = datei(alt_ord / t10 / "a" / "da.pdf")
uralt = datei(alt_ord / t70 / "a" / "weg.pdf")
assert ds.aufraeumen(sich, heute, ablage=quelle) == 2
assert not ersetzt.exists() and geloescht.exists() and jung.exists() and not uralt.parent.parent.exists()
ds.aufraeumen(sich, heute)                  # ohne Ablage: nur die 60-Tage-Regel
assert geloescht.exists()
ok("A5 Spiegel: ersetzte Stände nach 30 Tagen weg, letzte Kopie gelöschter Dateien bleibt bis 60 Tage")

# ---------------------------------------------------------------- A7 Spiegel als Verweis (Patrick 17.12.2026)
q7, s7 = tmp / "A7" / "Ablage", tmp / "A7" / "Sicherung"
f1 = datei(q7 / "2026-1" / "a.pdf", b"A" * 5000)
f2 = datei(q7 / "2026-1" / "b.stp", b"B" * 7000)
z = ds.spiegeln(q7, s7, verweis=False)                     # alter Zustand: volle Kopien
sp1, sp2 = s7 / ds.ORDNER / ds.AKTUELL / "2026-1" / "a.pdf", s7 / ds.ORDNER / ds.AKTUELL / "2026-1" / "b.stp"
assert z["neu"] == 2 and not os.path.samefile(f1, sp1)
heute = datetime.date.today()
gleich_alt = datei(s7 / ds.ORDNER / ds.ALT / heute.isoformat() / "2026-1" / "a.pdf", b"A" * 5000)
anders_alt = datei(s7 / ds.ORDNER / ds.ALT / heute.isoformat() / "2026-1" / "b.stp", b"X" * 7000)
assert ds.verweis_moeglich(q7, s7)
z = ds.spiegeln(q7, s7)                                    # gleiche Platte: Kopien werden Verweise
assert z["verweise"] == 2 and os.path.samefile(f1, sp1) and os.path.samefile(f2, sp2), z
assert not gleich_alt.exists() and anders_alt.exists(), "gleicher alter Stand weg, anderer bleibt"
assert z["frei"] == 5000 + 7000 + 5000, z
f3 = datei(q7 / "2026-1" / "c.pdf", b"C" * 3000)
ds.spiegeln(q7, s7)
assert os.path.samefile(f3, s7 / ds.ORDNER / ds.AKTUELL / "2026-1" / "c.pdf"), "neue Datei als Verweis"
neu = q7 / "2026-1" / "a.neu"                              # Programm ersetzt a.pdf (neue Datei, gleicher Name)
neu.write_bytes(b"N" * 4000)
os.replace(neu, f1)
f3.unlink()                                                # versehentlich gelöscht
z = ds.spiegeln(q7, s7)
assert z["geaendert"] == 1 and z["weg"] == 1, z
alt7 = s7 / ds.ORDNER / ds.ALT / heute.isoformat() / "2026-1"
assert (alt7 / "a.pdf").read_bytes() == b"A" * 5000, "alter Stand bleibt über den Verweis"
assert (alt7 / "c.pdf").read_bytes() == b"C" * 3000, "gelöschte Datei rettbar"
assert sp1.read_bytes() == b"N" * 4000 and os.path.samefile(f1, sp1)
ok("A7 Spiegel auf derselben Platte als Verweis: Kopien werden Verweise, gleiche alte Stände weg, "
   "ersetzte und gelöschte Dateien bleiben rettbar")

assert dauermerker.UNBENUTZT_TAGE == 30 and ab.TAGE == 30 and ds.ERSETZT_TAGE == 30
ok("A6 Angebots-Cache: unbenutzte Angebotsdateien nach 30 Tagen weg")
print("Alle Prüfungen Aufbewahrung (Phase B) bestanden.")
