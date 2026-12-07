import pathlib,subprocess
R=pathlib.Path('/tmp/bench_c4c5_40aiv');f=(R/'logs/short_main.log').open('w');p=subprocess.Popen(['python3','-u',str(R/'short_diag.py')],stdout=f,stderr=subprocess.STDOUT,start_new_session=True);print('SHORT_PID',p.pid)
