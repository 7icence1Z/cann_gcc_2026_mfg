import sys,pathlib,base64,json
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
B=pathlib.Path(__file__).resolve().parent;R='/tmp/bench_c4c5_40aiv'
names=['logs/short_main.log','results/short_summary.json']+['logs/short_'+tag+'_'+case+'.log' for tag,case in [('v2597-c3vec','c5small'),('v2606-c5fast','c5small'),('v2597-c3vec','c4small'),('v2599-c4cellub','c4small'),('v2597-unclamped','c4small')]]
for name in names:
 obj=dl._req('/get?path='+R+'/'+name)
 if 'b64' not in obj:print('MISSING',name);continue
 p=B/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(base64.b64decode(obj['b64']));print(name,p.stat().st_size)
r=dl._req('/run','POST',{'cmd':'npu-smi info; pgrep -af "[d]river3|[u]ab\\.sh|/tmp/bench_c4c5_40aiv/[d]river|[s]hort_diag.py" || true','timeout':30},tries=1);print(r);(B/'logs/final_device.txt').write_text(str(r),encoding='utf-8')
