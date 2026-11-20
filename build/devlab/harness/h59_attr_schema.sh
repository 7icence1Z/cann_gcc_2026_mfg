#!/bin/bash
# h59 — what does msopgen need in the IR json for attrs, and what is radius's entry signature?
set +e
MS=/usr/local/Ascend/cann-9.2.1/python/site-packages/msopgen
echo "===== 1. attr schema in msopgen ====="
grep -rn "attr" $MS/config/*.json 2>/dev/null | head -20
echo "--- transform.json keys ---"
/usr/local/python3.12.16/bin/python3 -c "
import json
d=json.load(open('$MS/config/transform.json'))
print(list(d.keys()))
for k in d:
    v=d[k]
    if isinstance(v,dict): print(k,'->dict',list(v.keys())[:8])
    elif isinstance(v,list): print(k,'->list',v[:6])
    else: print(k,'->',v)
" 2>&1 | head -30

echo
echo "===== 2. how is 'attr' parsed? ====="
grep -rn "ATTR\|attr_desc\|\"attr\"\|'attr'" $MS/*.py $MS/**/*.py 2>/dev/null | head -20

echo
echo "===== 3. a real sample json with attrs, if any shipped ====="
find /usr/local/Ascend/cann-9.2.1 -name '*.json' -path '*msopgen*' 2>/dev/null | head -10
find /usr/local/Ascend/cann-9.2.1 -name '*template*' -maxdepth 6 2>/dev/null | head -10

echo
echo "===== 4. radius kernel entry ====="
grep -n '__global__ __aicore__ void\|extern \"C\"' /workspace/dsh/kernels/v374/radius.cpp 2>/dev/null | head
echo "--- (fallback: local copy) ---"
tail -20 /workspace/dsh/kernels/v374/radius.cpp 2>/dev/null
