"""A-2026-009: Actions-Laufdaten auswerten (nur lesend, keine Schreibzugriffe auf GitHub).

Eingaben (vorher mit gh api erzeugen, je eine Zeile pro Lauf bzw. Job, Tab-getrennt):
  runs.tsv:  gh api "repos/<repo>/actions/runs?per_page=100&page=N" --jq ".workflow_runs[] | [.id,.name,.path,.event,
             .status,.conclusion,.head_branch,.run_attempt,.created_at,.run_started_at,.updated_at] | @tsv"
  jobs.tsv:  gh api "repos/<repo>/actions/runs/<id>/jobs?per_page=100&filter=all" --jq ".jobs[] | [.run_id,.name,.status,
             .conclusion,.started_at,.completed_at,(.labels|join(\",\"))] | @tsv"
Aufruf: python3 A-2026-009_auswertung.py runs.tsv jobs.tsv > A-2026-009_actions_laufdaten.csv
"""
import csv, sys, math, statistics as st, collections, datetime as dt
runs={}
for r in csv.reader(open(sys.argv[1]),delimiter='\t'):
    runs[r[0]]=dict(name=r[1],event=r[3],concl=r[5],branch=r[6],created=r[8])
def p(t): return dt.datetime.fromisoformat(t.replace('Z','+00:00')) if t else None
END=dt.datetime(2026,12,4,13,30,tzinfo=dt.timezone.utc)
def kat(run,job):
    n,e=run['name'],run['event']
    if n=='Paket' and e=='pull_request': return 'PR-Pruefung (Paket)'
    if n=='Paket' and e=='push': return 'Push main (Paket)'
    if n=='Paket' and e=='workflow_dispatch':
        if job.startswith('windows') or job.startswith('auslastung'): return 'Windows-Build Sammel-Release (Paket)'
        return 'Sammel-Release Linux-Jobs (Paket)'
    if n=='Pruefung' and e=='schedule': return 'Woechentliche Pruefung'
    if n=='Pruefung': return 'PR-Pruefung PostgreSQL/pip-audit (Pruefung)'
    if n=='Fenster Windows': return 'Fenster-Windows-Tests'
    if n=='Auslastung': return 'Auslastungsbuild'
    if 'Copilot' in n or 'Agent Merge' in n: return 'Copilot (Agent/Review)'
    if 'github_actions' in n: return 'Dependabot'
    return 'Sonstige ('+n+')'
rows=collections.defaultdict(list)
for j in csv.reader(open(sys.argv[2]),delimiter='\t'):
    if len(j)<7: continue
    rid,name,status,concl,s,c,labels=j[:7]
    if rid not in runs or not s or not c: continue
    a,b=p(s),p(c)
    if b<=a and concl=='skipped': continue
    sec=max(0,(b-a).total_seconds())
    if sec==0: continue
    run=runs[rid]
    os_='windows' if 'windows' in labels else 'linux'
    rows[(kat(run,name),name.split(' (')[0],os_)].append((a,sec,rid))
w=csv.writer(sys.stdout)
w.writerow(['zeitraum','kategorie','job','runner','laeufe_jobs','median_min','p95_min','summe_min_gerundet','summe_min_exakt','kosten_usd_privat'])
tot={}
for tag,days in (('30',30),('alle(~48)',999)):
    start=END-dt.timedelta(days=days)
    T=collections.Counter()
    for (k,job,os_),L in sorted(rows.items()):
        L=[x for x in L if x[0]>=start]
        if not L: continue
        m=[x[1]/60 for x in L]
        ger=sum(math.ceil(x) for x in m)
        price=0.010 if os_=='windows' else 0.006
        q=sorted(m); p95=q[min(len(q)-1,int(math.ceil(0.95*len(q)))-1)]
        w.writerow([tag,k,job,os_,len(L),round(st.median(m),1),round(p95,1),ger,round(sum(m)),round(ger*price,2)])
        T[(k,os_)]+=ger
    tot[tag]=T
for tag,T in tot.items():
    print('#',tag)
    for (k,o),v in sorted(T.items()): print('#  ',k,o,v, round(v*(0.01 if o=='windows' else 0.006),2))
    lin=sum(v for (k,o),v in T.items() if o=='linux'); win=sum(v for (k,o),v in T.items() if o=='windows')
    print('#  SUMME linux',lin,'win',win,'USD',round(lin*0.006+win*0.01,2))
