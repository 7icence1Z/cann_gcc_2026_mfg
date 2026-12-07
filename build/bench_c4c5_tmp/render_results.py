import pathlib,json,re,statistics
B=pathlib.Path(__file__).resolve().parent;data=json.loads((B/'summary.json').read_text());rows=data['rows']
for a in rows:
 if 'timing' in a:
  a['med']=float(re.search(r'median=([0-9.]+)',a['timing']).group(1));a['min']=float(re.search(r'min=([0-9.]+)',a['timing']).group(1))
print('| Case | r | Baseline | Baseline best-min µs | Candidate best-min µs | Speedup | Baseline medians µs | Candidate medians µs |')
print('|---|---:|---|---:|---:|---:|---|---|')
for case,rads,tags,cand in [('c4',[.1,.126,2.],['v2597-c3vec','v2571-yub'],'v2599-c4cellub'),('c5',[.5,.635,2.],['v2597-c3vec'],'v2606-c5fast')]:
 for rr in rads:
  for tag in tags:
   ar=[a for a in rows if a['tag']==tag and a['case']==case and a['r']==rr and 'min' in a];br=[a for a in rows if a['tag']==cand and a['case']==case and a['r']==rr and 'min' in a]
   if not ar or not br:print('MISSING',case,rr,tag,cand);continue
   am=min(a['min'] for a in ar);bm=min(a['min'] for a in br)
   print(f"| {case} | {rr} | {tag} | {am:.3f} | {bm:.3f} | {am/bm:.3f}× | {', '.join(str(a['med']) for a in ar)} | {', '.join(str(a['med']) for a in br)} |")
print('ROWS',len(rows),'RUN STATUS',[(a['tag'],a['case'],a['r'],a.get('run','MISSING')) for a in rows if 'mismatches=0/' not in a.get('run','')]);print('PAIRS',len(data['pairs']),'EQUAL',sum(p.get('equal',False) for p in data['pairs']))
