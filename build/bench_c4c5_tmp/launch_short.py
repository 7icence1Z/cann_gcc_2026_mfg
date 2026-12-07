import sys,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
B=pathlib.Path(__file__).resolve().parent;R='/tmp/bench_c4c5_40aiv'
for name in ['short_diag.py','start_short.py']:
 p=B/name;tmp=B/(name+'.upload');tmp.write_bytes(p.read_bytes()+b'\n#'+b' upload-padding'*600+b'\n');dl.put_file(tmp,R+'/'+name)
r=dl._req('/run','POST',{'cmd':'python3 '+R+'/start_short.py','timeout':30},tries=1);print(r)
