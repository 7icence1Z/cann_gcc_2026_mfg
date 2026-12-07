# -*- coding: utf-8 -*-
import io, os, re, subprocess
OUTD = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2167_verify_out')
src = open(os.path.join(OUTD, 'bench.cpp'), encoding='utf-8').read()
inject = ('                        wn = g_writes;\n'
          '                        if (cases < 6) {\n'
          '                            printf("DBG al=%d as=%d nb=%d real=%d r2=%g qif0=%d ppj[0]=%g wn=%ld\\n",'
          ' al, as, nb, real, r2, (int)qif[0], (double)ppj[0], wn);\n'
          '                        }\n')
assert 'wn = g_writes;' in src
src = src.replace('                        wn = g_writes;\n', inject, 1)
p = os.path.join(OUTD, 'bench_dbg.cpp')
open(p, 'w', encoding='utf-8', newline='\n').write(src)
r = subprocess.run([r'C:\mingw64\bin\g++.exe', '-O2', '-std=c++17', '-w', '-o',
                    os.path.join(OUTD, 'bench_dbg.exe'), p], capture_output=True, text=True, cwd=OUTD)
print('compile rc', r.returncode)
if r.returncode:
    print(r.stderr[:2000])
else:
    r = subprocess.run([os.path.join(OUTD, 'bench_dbg.exe')], capture_output=True, text=True, cwd=OUTD)
    print('\n'.join(r.stdout.split('\n')[:12]))
