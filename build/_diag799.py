# -*- coding: utf-8 -*-
"""[diag799] 稠密 fixture 上把 v799-rowfill 的真实输出落盘并逐位对拍，定位 7 个坏槽的性质。

判读表：
  got == -1                 ⇒ 补齐项 `-1` 泄漏进 `o1`（我的挡板没挡住）
  got 是合法点但比 want 靠后 ⇒ 快路径取的「前 k 个」不是扫描序前 k 个
  got 非法（不在 [0,n)）      ⇒ Cast/DMA 数据错

用法: python -u -X utf8 -B build\_diag799.py [pkg]
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

PKG = sys.argv[1] if len(sys.argv) > 1 else "v799-rowfill"
BENCH = "ab24_c4_fp32_20000_6000_64_2"
M, K, N, D = 6000, 64, 20000, 2

PRE = (
    "set +e; export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:"
    "/usr/local/Ascend/driver/lib64/driver; source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1; "
    "CANNLIB=/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64; "
)
MARK = "=== DIAG799 START ==="

DIAG = f'''
import struct
M,K,N,D = {M},{K},{N},{D}
def i64(p):
    b=open(p,'rb').read(); return list(struct.unpack('<%dq'%(len(b)//8), b))
def f32(p,dtype='fp32'):
    b=open(p,'rb').read()
    if dtype=='fp16':
        import numpy as np
        return np.frombuffer(b,dtype=np.float16).astype(np.float32).tolist()
    return list(struct.unpack('<%df'%(len(b)//4), b))
got=i64('/root/got.bin'); ref=i64('/root/ref.bin')
print('n_got',len(got),'n_ref',len(ref))
x=f32('/root/rb/bins/{BENCH}/x.bin'); y=f32('/root/rb/bins/{BENCH}/y.bin')
print('x',len(x),'y',len(y),'D',D)
bad=[i for i in range(min(len(got),len(ref))) if got[i]!=ref[i]]
print('mismatch',len(bad))
rows={{}}
for i in bad:
    rows.setdefault(i//K,[]).append((i%K, got[i], ref[i]))
def dist(slotval, row):
    if slotval<0 or slotval>=N: return None
    s=0.0
    for d in range(D):
        t=x[slotval*D+d]-y[row*D+d]; s+=t*t
    return s
for r in sorted(rows):
    print('--- row', r, 'bad slots', [s for s,_,_ in rows[r]])
    for s,g,w in rows[r]:
        print('    slot',s,'got',g,'want',w,'| d2(got)',dist(g,r),'d2(want)',dist(w,r))
    # 该行完整 want 序列的最后几个，看是不是尾部
    base=r*K
    print('    want row tail', ref[base+K-3:base+K], ' got row tail', got[base+K-3:base+K])
'''

remote = PRE + (
    f"I=/root/rb/inst/{PKG}/install/vendors/customize; export ASCEND_CUSTOM_OPP_PATH=$I; "
    f"export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB:$LD_LIBRARY_PATH; "
    f"BD=/root/rb/bins/{BENCH}; RF=$(cat $BD/r.txt); "
    f"VAR_NAME={PKG} OUTBIN=/root/got.bin flock /root/rb/ab24-device.lock "
    f"/root/rb/bin/driver3 {M} {K} {N} {D} $RF 1 $BD fp32 2>&1 | grep -E 'MM |RUN|VARIANT|LIB'; "
    f"cp $BD/ref.bin /root/ref.bin; echo '{MARK}'; "
    f"python3 -c $'\\n'\n"
)
# 用 heredoc 传 python（避免引号地狱）
script = PRE + f"""I=/root/rb/inst/{PKG}/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB:$LD_LIBRARY_PATH
BD=/root/rb/bins/{BENCH}
RF=$(cat $BD/r.txt)
VAR_NAME={PKG} OUTBIN=/root/got.bin flock /root/rb/ab24-device.lock /root/rb/bin/driver3 {M} {K} {N} {D} $RF 1 $BD fp32 2>&1 | grep -E 'MM |RUN|VARIANT'
cp $BD/ref.bin /root/ref.bin
cat > /root/diag799.py <<'PYEOF'
{DIAG}
PYEOF
python3 /root/diag799.py
"""
rc, out, err = ssh.run(script, 900)
print(out)
if err.strip():
    print("[stderr]", err[:600])
