import pathlib,re,json,hashlib
R=pathlib.Path('/tmp/bench_c4c5_40aiv');rows=[];current=None
for line in (R/'logs/bench.log').read_text(errors='replace').splitlines():
 if line.startswith('BEGIN '):
  a=line.split();current=dict(tag=a[1],case=a[2],r=float(a[3].split('=')[1]),round=int(a[4].split('=')[1]));rows.append(current)
 elif current is not None:
  if line.startswith('LIB '):current['lib']=line
  if line.startswith('RUN '):current['run']=line
  if line.startswith('TIMING '):current['timing']=line
  if 'ws_bytes=' in line:current['workspace']=line
pairs=[]
for case,rads,tags in [('c4',[.1,.126,2.],['v2597-c3vec','v2571-yub']),('c5',[.5,.635,2.],['v2597-c3vec'])]:
 cand='v2599-c4cellub' if case=='c4' else 'v2606-c5fast'
 for rr in rads:
  for rd in [1,2]:
   for tag in tags:
    paths=[R/'results'/f'{t}_{case}_{rr}_{rd}.bin' for t in [tag,cand]]
    item=dict(case=case,r=rr,round=rd,base=tag,candidate=cand)
    if all(p.exists() for p in paths):
     blobs=[p.read_bytes() for p in paths];item.update(bytes=[len(b) for b in blobs],equal=blobs[0]==blobs[1],md5=[hashlib.md5(b).hexdigest() for b in blobs])
    else:item['missing']=[str(p) for p in paths if not p.exists()]
    pairs.append(item)
result=dict(rows=rows,pairs=pairs);(R/'results/summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
