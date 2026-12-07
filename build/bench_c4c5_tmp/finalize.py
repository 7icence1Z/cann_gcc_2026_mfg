import pathlib,sys,base64,json
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
B=pathlib.Path(__file__).resolve().parent;R='/tmp/bench_c4c5_40aiv'
p=B/'logs/bench.log';dl.put_file(p,R+'/logs/bench.log')
r=dl._req('/run','POST',{'cmd':'python3 '+R+'/summarize_remote.py','timeout':60},tries=1)
print('RC',r.get('rc'));print(r.get('out',''));print(r.get('err',''))
obj=dl._req('/get?path='+R+'/results/summary.json');(B/'summary.json').write_bytes(base64.b64decode(obj['b64']))
