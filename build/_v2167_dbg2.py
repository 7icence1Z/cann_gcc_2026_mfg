# -*- coding: utf-8 -*-
import os, subprocess
OUTD = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2167_verify_out')
src = open(os.path.join(OUTD, 'bench.cpp'), encoding='utf-8').read()
old = ('                                if (mn != mo) { if (bad < 3) printf("    mask diff tq=%d lane=%d\\n", tq, lane); ++bad; }')
new = ('                                if (mn != mo) { if (cases < 4000 && fails < 3) printf("    diff al=%d as=%d nb=%d real=%d r2=%g tq=%d lane=%d ppj=%g qi=%d new=%g old=%g\\n",'
       ' al, as, nb, real, (double)r2, tq, lane, (double)ppj[lane < (int)ppj.size() ? lane : 0], (int)qif[tq],'
       ' (double)dNew[i], (double)dOld[i]); ++bad; }')
assert old in src, 'anchor not found'
src = src.replace(old, new)
p = os.path.join(OUTD, 'bench_dbg2.cpp')
open(p, 'w', encoding='utf-8', newline='\n').write(src)
r = subprocess.run([r'C:\mingw64\bin\g++.exe', '-O2', '-std=c++17', '-w', '-o',
                    os.path.join(OUTD, 'bench_dbg2.exe'), p], capture_output=True, text=True, cwd=OUTD)
print('compile rc', r.returncode)
if r.returncode:
    print(r.stderr[:1500])
else:
    r = subprocess.run([os.path.join(OUTD, 'bench_dbg2.exe')], capture_output=True, text=True, cwd=OUTD)
    print('\n'.join(r.stdout.split('\n')[:10]))
