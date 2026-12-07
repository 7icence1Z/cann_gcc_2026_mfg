import sys,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'build'));import devlab9502 as dl
cmd="""python3 - <<'PY'
import os,time,pathlib,signal
pids=[107353,107728]
for pid in pids:
 p=pathlib.Path('/proc')/str(pid)
 if not p.exists():continue
 status=(p/'status').read_text();cmd=(p/'cmdline').read_bytes().replace(b'\\0',b' ').decode()
 ppid=int(next(x.split()[1] for x in status.splitlines() if x.startswith('PPid:')))
 assert ppid==1 and '/workspace/run_9502/bin/driver3 75 32 2048 3 2.0 5 ' in cmd,(pid,ppid,cmd)
 print('VERIFIED_ORPHAN',pid,ppid,cmd,flush=True)
for pid in pids:
 try:os.kill(pid,signal.SIGTERM)
 except ProcessLookupError:pass
time.sleep(3)
for pid in pids:
 p=pathlib.Path('/proc')/str(pid)
 if not p.exists():continue
 status=(p/'status').read_text();cmd=(p/'cmdline').read_bytes().replace(b'\\0',b' ').decode()
 ppid=int(next(x.split()[1] for x in status.splitlines() if x.startswith('PPid:')))
 if ppid==1 and '/workspace/run_9502/bin/driver3 75 32 2048 3 2.0 5 ' in cmd:
  os.kill(pid,signal.SIGKILL); print('KILL9',pid,flush=True)
PY
npu-smi info
pgrep -af '[d]river3|[u]ab\\.sh|[b]ench_' || true
"""
r=dl._req('/run','POST',{'cmd':cmd,'timeout':30});print(r)
(B:=pathlib.Path(__file__).resolve().parent/'logs'/'recovery.txt').write_text(str(r),encoding='utf-8')
