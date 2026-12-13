"""Messung Algorithmus 2.0 Paket 6 (AA-06): Strahltests und Zeit der Erreichbarkeit je Prüf-STEP. Aufruf aus programm/step_messung: python3 ../../docs/system-audit/p6_2026-12-11/erreich_zaehlen.py"""
from pathlib import Path
WURZEL = Path(__file__).resolve().parents[3]
import sys,time,glob,json
sys.path.insert(0,".")
import step_geometrie as g
orig=g._erreichbarkeit; log=[]
def wrap(naehte,teile,koerper,stand=None,strahlen=g.ERREICH_STRAHLEN):
    st = stand if stand is not None else {}
    t=time.perf_counter(); orig(naehte,teile,koerper,st,strahlen)
    log.append((st.get("erreich_strahlen",0), round(time.perf_counter()-t,3), len(naehte), st.get("erreichbar_vollstaendig",True)))
g._erreichbarkeit=wrap
for f in sorted(glob.glob(str(WURZEL / "tests") + "/**/*.st*p",recursive=True)):
    n=len(log)
    try:
        g.analysiere_datei(f, True)
    except Exception as e:      # fehlgeschlagene Datei sichtbar melden, nicht still auslassen
        print(json.dumps([f.split("/")[-1], "FEHLER", repr(e)]), flush=True)
    for x in log[n:]:
        print(json.dumps([f.split("/")[-1]]+list(x)), flush=True)
