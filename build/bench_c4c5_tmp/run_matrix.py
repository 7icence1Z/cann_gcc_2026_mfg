import sys,pathlib,base64
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
B=pathlib.Path(__file__).resolve().parent
for name in ['summarize_remote.py','bench.sh']:
 p=B/name;tmp=B/(name+'.upload');tmp.write_bytes(p.read_bytes()+b'\n#'+b' upload-padding'*600+b'\n');dl.put_file(tmp,'/tmp/bench_c4c5_40aiv/'+name)
cmd='bash /tmp/bench_c4c5_40aiv/bench.sh'
r=dl._req('/run','POST',{'cmd':cmd,'timeout':1800},timeout=(20,1860),tries=1)
print('RC',r.get('rc'));print(r.get('out',''));print(r.get('err',''))
(B/'logs'/'bench.log').write_text(r.get('out','')+'\n'+r.get('err',''),encoding='utf-8',newline='\n')
