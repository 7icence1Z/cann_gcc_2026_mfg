import sys,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
B=pathlib.Path(__file__).resolve().parent;R='/tmp/bench_c4c5_40aiv'
for name in ['build_all.sh','generate.py']:
 p=B/name; raw=p.read_bytes(); padded=B/(name+'.upload'); padded.write_bytes(raw+b'\n#'+b' upload-padding'*600+b'\n'); dl.put_file(padded,R+'/'+name)
cmd='nohup bash '+R+'/build_all.sh > '+R+'/logs/build_all.log 2>&1 < /dev/null & echo BUILD_PID=$!; nohup python3 '+R+'/generate.py > '+R+'/logs/generate.log 2>&1 < /dev/null & echo FIXTURE_PID=$!'
r=dl._req('/run','POST',{'cmd':cmd,'timeout':30});print(r)
