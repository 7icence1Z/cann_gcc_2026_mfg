import sys,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
r=dl._req('/run','POST',{'cmd':'cat /tmp/bench_c4c5_40aiv/logs/build_all.log; pgrep -af "[d]river3|[u]ab\\.sh"; grep -inE "warning:|error:" /tmp/bench_c4c5_40aiv/inst/*/logs/build.log || true','timeout':30});print(r.get('out',''));print(r.get('err',''))
