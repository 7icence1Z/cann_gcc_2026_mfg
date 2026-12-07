import sys,pathlib,base64,json
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
B=pathlib.Path(__file__).resolve().parent;R='/tmp/bench_c4c5_40aiv'
p=B/'bench.sh';tmp=B/'bench.sh.upload';tmp.write_bytes(p.read_bytes()+b'\n#'+b' upload-padding'*600+b'\n');dl.put_file(tmp,R+'/bench.sh')
for name in ['fix/meta.json','logs/build_all.log','logs/generate.log']+['inst/'+tag+'/logs/build.log' for tag in ['v2571-yub','v2597-c3vec','v2599-c4cellub','v2606-c5fast']]:
 obj=dl._req('/get?path='+R+'/'+name)
 if 'b64' in obj:
  target=B/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(base64.b64decode(obj['b64']))
print('uploaded bench; collected evidence')
