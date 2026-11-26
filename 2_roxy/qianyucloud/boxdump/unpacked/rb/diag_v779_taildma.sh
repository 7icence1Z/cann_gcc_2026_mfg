set +e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
CANNLIB=/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64
V=/root/rb/inst/v779-taildma
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB:$LD_LIBRARY_PATH
BD=/root/rb/bins/pipe_sparse
echo "--- bench dir ---"; ls -l $BD | head -12
RF=$(cat $BD/r.txt)
flock /root/rb/ab24-device.lock /root/rb/bin/driver2 6000 64 20000 2 $RF 2 $BD fp32 2>&1 | tr '\n' ' ' | grep -o 'rc=[0-9-]*.*median=[0-9.]*'
python3 - <<'PY'
import os, array, struct
BD = "/root/rb/bins/pipe_sparse"
K = 64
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

