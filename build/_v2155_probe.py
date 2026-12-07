# -*- coding: utf-8 -*-
"""调试：给已生成的 B 列 TU 插一段界内断言，回答「dst 为什么是垃圾」。"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
TU = os.path.join(HERE, '_v2155', '_tu_v2155-csr-fold-vec_B.cpp')
s = io.open(TU, encoding='utf-8', newline='').read()

OLD = '                dst = u.cMy.GetValue((uint32_t)cid) + slot;'
assert s.count(OLD) == 1, s.count(OLD)
NEW = (OLD + '\n'
       '                if ((uint32_t)dst > 20000u) {\n'
       '                    fprintf(stderr, "DBGDST bid=%lld cid=%d cMy=%d slot=%d dst=%d\\n",\n'
       '                            (long long)a.bid, (int32_t)cid, (int32_t)u.cMy.GetValue((uint32_t)cid),\n'
       '                            (int32_t)slot, (int32_t)dst);\n'
       '                    return true;\n'
       '                }')
s = s.replace(OLD, NEW)

OLD2 = '            dst = u.cMy.GetValue((uint32_t)cid) + slot;'
if OLD2 in s:
    s = s.replace(OLD2, OLD2 + '\n'
                  '            if ((uint32_t)dst > 20000u) {\n'
                  '                fprintf(stderr, "DBGDST2 bid=%lld cid=%d cMy=%d slot=%d dst=%d\\n",\n'
                  '                        (long long)a.bid, (int32_t)cid, (int32_t)u.cMy.GetValue((uint32_t)cid),\n'
                  '                        (int32_t)slot, (int32_t)dst);\n'
                  '                return true;\n'
                  '            }')
    print('also patched 12-space variant')

# 顺手把 cid 的来源也打一次（点侧 okv 分支）
OLD3 = '                              ? cidP.GetValue((uint32_t)(cidBase + pb0 + t))'
if s.count(OLD3) == 1:
    print('okv read present once')

out = os.path.join(HERE, '_v2155', '_tu_probe_B.cpp')
io.open(out, 'w', encoding='utf-8', newline='\n').write(s)
exe = os.path.join(HERE, '_v2155', '_probe_B.exe')
p = subprocess.run([r'C:\mingw64\bin\g++.exe', '-O1', '-g', '-std=c++17', '-w', '-o', exe, out],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('compile rc =', p.returncode)
if p.returncode != 0:
    print((p.stderr or '')[:1500])
    sys.exit(1)

case = os.path.join(HERE, '_v2155', '_case_dbg.txt')
o = os.path.join(HERE, '_v2155', '_probe_out.txt')
r = subprocess.run([exe, case, o, '1', '40'], capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
print('run rc =', r.returncode)
err = (r.stderr or '')
print('--- stderr (first 25 lines) ---')
for line in err.split('\n')[:25]:
    print(line)
