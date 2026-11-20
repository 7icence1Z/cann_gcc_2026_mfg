#!/bin/bash
# c2 — add p10 to the TIMING line (min is fragile, p10 is the steady-state fast reading)
set +e
S=/workspace/dsh/c2
sed -i 's|printf("TIMING n=%d kernel_us median=%.3f min=%.3f mean=%.3f max=%.3f\\n",\n|X|' $S/driver3.cpp
python3 - "$S/driver3.cpp" <<'PYEOF'
import sys, io
p = sys.argv[1]
t = io.open(p, encoding="utf-8").read()
old = '''        printf("TIMING n=%d kernel_us median=%.3f min=%.3f mean=%.3f max=%.3f\\n",
               (int)ms_list.size(), ms_list[ms_list.size()/2]*1000.0, ms_list[0]*1000.0,
               sum/ms_list.size()*1000.0, ms_list.back()*1000.0);'''
new = '''        printf("TIMING n=%d kernel_us median=%.3f min=%.3f p10=%.3f mean=%.3f max=%.3f\\n",
               (int)ms_list.size(), ms_list[ms_list.size()/2]*1000.0, ms_list[0]*1000.0,
               ms_list[ms_list.size()/10]*1000.0,
               sum/ms_list.size()*1000.0, ms_list.back()*1000.0);'''
assert old in t, "anchor not found"
t = t.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("patched", p)
PYEOF
V=/workspace/dsh/variants/v373-ntab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
g++ -O2 -std=c++17 $S/driver3.cpp -o $S/driver3 \
    -I$AH/include -I$I/op_api/include -L$I/op_api/lib -L$AH/lib64 \
    -lcust_opapi -lnnopbase -lascendcl -ldl 2>&1 | head -20
ls -l $S/driver3 && echo RECOMPILED
