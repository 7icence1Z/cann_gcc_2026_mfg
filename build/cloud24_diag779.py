# -*- coding: utf-8 -*-
"""跑一次 v779 并**解剖**错位：把 out.bin 与 ref.bin 按 int64 逐元素比，打印
（1）前 12 个不一致的 (槽号, 行号, 行内偏移, 得到, 应为)，（2）"行内偏移"的直方图。
槽号按 K 分块，一眼能看出是「尾段被盖」还是「整行错位」还是「32 B/512 B 对齐问题」。

用法: python -u -X utf8 -B build/cloud24_diag779.py <pkg> <m> <k> <n> <D> <bench> <dtype>
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

pkg, m, k, n, d, bench, dt = sys.argv[1:8]

script = f"""set +e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
CANNLIB=/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64
V=/root/rb/inst/{pkg}
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB:$LD_LIBRARY_PATH
BD=/root/rb/bins/{bench}
echo "--- bench dir ---"; ls -l $BD | head -12
RF=$(cat $BD/r.txt)
flock /root/rb/ab24-device.lock /root/rb/bin/driver2 {m} {k} {n} {d} $RF 2 $BD {dt} 2>&1 | tr '\\n' ' ' | grep -o 'rc=[0-9-]*.*median=[0-9.]*'
python3 - <<'PY'
import os, array, struct
BD = "/root/rb/bins/{bench}"
K = {k}
cand = [f for f in os.listdir(BD)]
def load(name):
    p = os.path.join(BD, name)
    if not os.path.exists(p): return None
    b = open(p, 'rb').read()
    return array.array('q', b[:len(b)//8*8])
ref = out = None
for f in cand:
    if f.startswith('ref'): ref = load(f)
    if f.startswith('out') or f.startswith('res'): out = load(f)
print('files:', cand, 'ref_n=', None if ref is None else len(ref), 'out_n=', None if out is None else len(out))
if ref is None or out is None:
    raise SystemExit('no ref/out')
n = min(len(ref), len(out)); bad = []
for i in range(n):
    if ref[i] != out[i]:
        bad.append(i)
print('total bad elems =', len(bad), 'of', n)
for i in bad[:12]:
    slot = i // 2; which = 'o0' if i % 2 == 0 else 'o1'
    print('  elem %d  row %d  off %d  %s  got %d  want %d' % (i, slot // K, slot % K, which, out[i], ref[i]))
from collections import Counter
print('off-hist:', sorted(Counter((i // 2) % K for i in bad).items())[:20])
print('off-hist tail:', sorted(Counter((i // 2) % K for i in bad).items())[-8:])
print('rows bad:', len(set((i // 2) // K for i in bad)))
PY
echo "=== diag done ==="
"""
remote = f"/root/rb/diag_{pkg}.sh".replace("-", "_")
rc, out, err = ssh.run(f"cat > {remote} <<'EOS'\n{script}\nEOS\necho up", 120)
print("upload:", rc, out.strip()[:60], flush=True)
rc, out, err = ssh.run(f"bash {remote}", 900)
print(out)
if err.strip():
    print("[stderr]", err[:300])
