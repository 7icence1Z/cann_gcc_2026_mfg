# -*- coding: utf-8 -*-
"""v1593-ybulk 边界自检：唯一变量核实（与**新血统** `v940-c2vec` 的逐文件比对）。

血统变更记录：本包第一版挂在 `v1460-gmask` 上；`v1460-gmask` 判题 = **负结果**
（sid `6b079d3e85ad43bbe0b866a0`，均分 **−1.26**、`DD=3` 灾难）⇒ 按 lead 指令重挂 `v940-c2vec`，
只保留 y 预填机制，`v1460` 的 `GatherMask` 改动**整块不进来**（v940 里根本没有掩码缓冲 `pmsk`）。

只证两件事：
  ① 四个文件的 md5 / 逐字节：除 `op_kernel/radius.cpp` 外**全部相同**；
  ② `op_kernel/radius.cpp` 的差异**只落在** y 预填那一段，且父包一侧的行**一行不少地出现**在新文件里
     （旧逐查询标量路径作为不可达兜底逐字节保留）。
外加编码体检：CRLF=0 / 控制字符=0 / FFFD=0 / 单尾换行。

用法: python -B build/cb01/cliff/_v1593_diff.py
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
PAR = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec')
NEW = os.path.join(ROOT, 'ops', 'radius', 'v1593-ybulk')
PAR_MD5 = '3FDCDA816CE866E4E122719D2524F237'
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
WIN_LO = (1130, 1140)       # 差异窗口起点必须落在这里（父包 y 预填 = L1135 `int64_t remain = 0;`）

bad = []


def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def blob(p):
    with open(p, 'rb') as f:
        return f.read()


print('== v1593-ybulk 边界自检（血统 v940-c2vec）==')
got = hashlib.md5(blob(os.path.join(PAR, FILES[0]))).hexdigest().upper()
print('  父包 v940-c2vec kernel md5 = %s  (%d B)' % (got, os.path.getsize(os.path.join(PAR, FILES[0]))))
if got != PAR_MD5:
    bad.append('父包 kernel md5 与 lead 给的不符')
if os.path.isdir(os.path.join(ROOT, 'ops', 'radius', 'v1460-gmask')):
    h = hashlib.md5(blob(os.path.join(ROOT, 'ops', 'radius', 'v1460-gmask', 'op_kernel', 'radius.cpp'))).hexdigest().upper()
    print('  旧父包 v1460-gmask kernel md5 = %s  （未被本包触碰，仅记录）' % h)

for f in FILES:
    if not os.path.isfile(os.path.join(NEW, f)):
        bad.append('缺文件 %s' % f)
        continue
    same = blob(os.path.join(PAR, f)) == blob(os.path.join(NEW, f))
    print('  %s %-32s %7d B' % ('SAME ' if same else 'DIFF ', f, os.path.getsize(os.path.join(NEW, f))))
    if f != 'op_kernel/radius.cpp' and not same:
        bad.append('%s 被改动（唯一变量之外）' % f)

pl = rd(os.path.join(PAR, FILES[0])).split('\n')
nl = rd(os.path.join(NEW, FILES[0])).split('\n')
print('  行数: 父 %d → 新 %d  (+%d / -0)' % (len(pl), len(nl), len(nl) - len(pl)))

lo = 0
while lo < min(len(pl), len(nl)) and pl[lo] == nl[lo]:
    lo += 1
hi_p, hi_n = len(pl), len(nl)
while hi_p > lo and hi_n > lo and pl[hi_p - 1] == nl[hi_n - 1]:
    hi_p -= 1
    hi_n -= 1
print('  差异窗口(新文件 1-based): L%d–L%d  (%d 行)' % (lo + 1, hi_n, hi_n - lo))
if not (WIN_LO[0] <= lo + 1 <= WIN_LO[1]):
    bad.append('差异窗口起点 L%d 不在预期 %s（父包 y 预填在 L1135 起）' % (lo + 1, WIN_LO))

nstrip = set(l.strip() for l in nl)
gone = [l for l in pl[lo:hi_p] if l.strip() and l.strip() not in nstrip]
print('  父包窗口内"消失"的非空行: %d' % len(gone))
for l in gone:
    print('    - %s' % l.strip()[:100])
if gone:
    bad.append('父包有 %d 行未能原样保留' % len(gone))

added = [l for l in nl[lo:hi_n] if l.strip() and l.strip() not in set(x.strip() for x in pl)]
print('  新增非空行: %d' % len(added))

for f in FILES:
    raw = blob(os.path.join(NEW, f))
    t = raw.decode('utf-8')
    crlf = raw.count(b'\r\n')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    fffd = t.count('\ufffd')
    tail = t.endswith('\n') and not t.endswith('\n\n')
    print('  编码 %-32s CRLF=%d ctrl=%d fffd=%d tail_nl=%s' % (f, crlf, len(ctrl), fffd, tail))
    ok_tail = tail or (f == 'op_kernel/tiling_key_radius.h')   # 父包该文件本来就没有尾换行，逐字节相同 ⇒ 不算违规
    if crlf or ctrl or fffd or not ok_tail:
        bad.append('%s 编码不合规' % f)

need = ['[v1593', 'ybulk', 'nfy', 'DataCopy(rawH, gyh[yq0], nfy)', 'DataCopy(raw, gyf[yq0], nfy)',
        'Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)ylen)', 'raw.GetValue(yb + 0u)',
        'SetFlag<HardEvent::V_S>(0)', 'PipeBarrier<PIPE_ALL>()', 'if (DD == 3) { qy2.SetValue']
txt = '\n'.join(nl)
for s in need:
    if s not in txt:
        bad.append('缺锚点: %s' % s)
# 反面锚点：v1460 的机制**必须一个都不出现**
for s in ['pmsk', 'nwtot', 'GatherMask(qy0', 'if (!ybulk)']:
    if s in txt:
        bad.append('出现了不该有的 v1460 机制残留: %s' % s)
print('')
print('RESULT: %s' % ('SCOPE OK' if not bad else 'FAIL: ' + '; '.join(bad)))
sys.exit(0 if not bad else 1)
