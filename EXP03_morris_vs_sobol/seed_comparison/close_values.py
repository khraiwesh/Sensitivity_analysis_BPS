"""Rank gaps and CI overlaps for seeds 100/200/300 at N16..N128 (+ seed-100 max N), from the export JSONs."""
import json, csv
from pathlib import Path
EXP = Path(__file__).resolve().parent.parent / 'exports'  # EXP03_morris_vs_sobol/exports in the results branch
AB={'Resource Calendars':'RC','Arrival Calendar':'AC','Gateways':'GW','Arrival Distribution':'AD','Resource Numbers':'RN','Tasks and Resources Distributions':'TRD'}
KP={'cycle_time':'ACT','processing_time':'APT','waiting_time':'AWT'}
srcs=[(EXP/'exp03_sobol_export_20261213T062241Z.json',{'BPIC_2012','ACR','BPIC_2017'}),
      (EXP/'exp03_sobol_export_acr_bpic2017_20261213T223411Z.json',{'ACR','BPIC_2017'}),
      (EXP/'exp03_sobol_export_seeds200_300_20261214T234858Z.json',{'ACR','BPIC_2012','BPIC_2017'})]
D={}
for f,ds in srcs:
    for j in json.load(open(f))['jobs']:
        if j['dataset'] not in ds: continue
        for k,a in j['analysis'].items():
            D[(j['dataset'],j['variant'],KP[k],j['sampling_seed'],j['N'])]={AB[g]:(a['ST'][g],a['ST_conf'][g]) for g in a['ST']}
rows=[]
for key,d in sorted(D.items()):
    r=sorted(d.items(), key=lambda kv:(-kv[1][0],kv[0]))
    row=dict(dataset=key[0],variant=key[1],kpi=key[2],seed=key[3],N=key[4],ranking='>'.join(g for g,_ in r))
    for i in range(3):
        (ga,(sa,ca)),(gb,(sb,cb))=r[i],r[i+1]
        row[f'gap_{i+1}_{i+2}']=round(sa-sb,4)
        row[f'ci_overlap_{i+1}_{i+2}']= (sa-ca) <= (sb+cb)
    for i,(g,(s,c)) in enumerate(r[:4]): row[f'ST_{i+1}']=f'{g}={s:.4f}±{c:.4f}'
    rows.append(row)
with open(Path(__file__).resolve().parent / 'rank_gaps_all_seeds.csv','w',newline='') as fh:
    w=csv.DictWriter(fh,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
sel=[r for r in rows if r['N'] in (64,128)]
def cnt(cond): return sum(1 for r in sel if cond(r))
print('jobs N64/N128:',len(sel))
for p in ('1_2','2_3','3_4'):
    print(p,'CI overlap',cnt(lambda r:r[f'ci_overlap_{p}']),'gap<0.01',cnt(lambda r:r[f'gap_{p}']<0.01),'gap<0.03',cnt(lambda r:r[f'gap_{p}']<0.03))
print('--- close cases (gap<0.03) at N64/N128, ranks 1-2 and 2-3:')
for r in sel:
    for p in ('1_2','2_3'):
        if r[f'gap_{p}']<0.03: print(r['dataset'],r['variant'],r['kpi'],'s',r['seed'],'N',r['N'],p,r[f'gap_{p}'],r['ST_1'],r['ST_2'],r['ST_3'])
