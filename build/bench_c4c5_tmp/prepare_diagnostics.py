import pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
B=pathlib.Path(__file__).resolve().parent;R='/tmp/bench_c4c5_40aiv'
s=(B/'build_all.sh').read_text();s=s.replace('for TAG in v2571-yub v2597-c3vec v2599-c4cellub v2606-c5fast; do','for TAG in v2597-unclamped; do')
pre='''python3 - <<'PY'
import pathlib,shutil
r=pathlib.Path('/tmp/bench_c4c5_40aiv/src');shutil.copytree(r/'v2597-c3vec',r/'v2597-unclamped',dirs_exist_ok=True)
p=r/'v2597-unclamped/op_host/radius.cpp';s=p.read_bytes();s=s.replace(b'\\n        if (num_cores_aiv > 40) num_cores_aiv = 40;',b'');p.write_bytes(s)
PY
'''
p=B/'build_unclamped.sh';p.write_text(pre+s,encoding='utf-8',newline='\n')
for name in ['build_unclamped.sh','smallfix.py']:
 p=B/name;tmp=B/(name+'.upload');tmp.write_bytes(p.read_bytes()+b'\n#'+b' upload-padding'*600+b'\n');dl.put_file(tmp,R+'/'+name)
r=dl._req('/run','POST',{'cmd':'python3 '+R+'/smallfix.py; bash '+R+'/build_unclamped.sh','timeout':300},timeout=(20,360),tries=1);print(r)
