# -*- coding: utf-8 -*-
"""v2320 = v2265-c5-postS-ign (历史最好 c1/c4/c5/c6) + 两处**已知真机收益**的改动。

1) `segA = false`  —— c2 历史最好（T88/T89 双发：c2 7.243 -> 6.713 µs）
2) `RadiusC3Stream<2,true>` —— 逐字节从 v2264-c3-stream 移植（T93 判题：c3 66.040 -> 61.458 µs，
   已证真机兑现；臂内零 SyncAll，门只看 shape/对齐/UB ⇒ 全核判决一致）

**不**带 `RadiusFlatIdx2`（T104 判题证明 c3/c4 都没省出时间，且 24.5 KB 死码还税了 c3/c5/c6）。

生成完跑：run_suite.py / build/v2264_stream.py <pkg> 40
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2265-c5-postS-ign')
DONOR = os.path.join(ROOT, 'ops', 'radius', 'v2264-c3-stream')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2320-c3stream-sega')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)


# ---------- 0) 整目录复制（4 个文件）----------
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    a = open(os.path.join(SRC, rel), 'rb').read()
    b = open(os.path.join(DST, rel), 'rb').read()
    assert a == b, rel

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
k = rd(KP)

# ---------- 1) 从 v2264 抽臂（逐字节）----------
dk = rd(os.path.join(DONOR, 'op_kernel', 'radius.cpp')).split('\n')
SHIM_MARK = '#ifdef RADIUS_CPU_SHIM'
SHIM = SHIM_MARK
st = None
for j, l in enumerate(dk):
    if l.startswith('// [v2264 · 唯一变量]'):
        st = j - 1                       # 上一行是 ===== 分隔线
        break
assert st is not None, 'v2264 臂注释没找到'
assert dk[st].startswith('// ===='), dk[st][:60]
end = None
for j in range(len(dk)):
    if dk[j] == SHIM_MARK:
        e = j - 1
        while dk[e].strip() == '' or dk[e].lstrip().startswith('//'):
            e -= 1
        assert dk[e] == '}', repr(dk[e])
        end = e
        break
assert end is not None
ARM = '\n'.join(dk[st:end + 1])
assert 'struct RadiusC3UB' in ARM and 'bool RadiusC3Stream(' in ARM, '臂块边界不对'
assert 'RadiusCsrLoadPts' in ARM and 'RadiusCoreArgs' in ARM
assert 'return true;\n}' in ARM[-40:], ARM[-40:]

# ---------- 2) 插臂（放在 RADIUS_CPU_SHIM 实例化块之前，与 v2264 同位置）----------
SHIM_MARK = '#ifdef RADIUS_CPU_SHIM'
SHIM = SHIM_MARK
assert k.count(SHIM) == 1, k.count(SHIM)
k = k.replace(SHIM, ARM + '\n\n' + SHIM, 1)

# ---------- 3) 派发（c3 专属：fp16 ∧ d==2 ∧ (kk&7)==0）----------
FP16CSR = 'if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }'
assert k.count(FP16CSR) == 1, k.count(FP16CSR)
i = k.find(FP16CSR)
ls = k.rfind('\n', 0, i) + 1
indent = k[ls:i]
k = k[:ls] + indent + 'if (RadiusC3Stream<2, true>(args_)) { return; }\n' + k[ls:]

# ---------- 4) segA = false（c2 历史最好）----------
OLD_SEGA = ('const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) '
            '&& (kk < 64) && (!gate322);')
assert k.count(OLD_SEGA) == 1, k.count(OLD_SEGA)
k = k.replace(OLD_SEGA,
              'const bool segA = false; (void)gate322;   // [v2320] c2 历史最好：关掉 segA（T88/T89 双发 c2 -0.53 us）')
wr(KP, k)

# ---------- 6) 体积：v2265 底板 + 23.7 KB 臂 = 394 792 B（> 390 KB 红线）→ 只删够用的整行注释 ----------
#   T104 已证明"删整行注释"在判禁机上无害（337 KB 那发 8/8 Pass）；这里只删到 378 000 B，
#   从头往后删、删够即停 ⇒ 本炮的臂与活跃代码段的注释全部保留；`[CORE-*]` 标记强制保留。
BUDGET = 378000


def total_bytes():
    return sum(os.path.getsize(os.path.join(DST, r)) for r in
               ('op_host/radius.cpp', 'op_kernel/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'))


if total_bytes() > BUDGET:
    cur = rd(KP).split('\n')
    need = total_bytes() - BUDGET + 2000
    out, drop_next, keep_cont, removed = [], False, False, 0
    for ln in cur:
        body = ln.rstrip()
        if drop_next:
            drop_next = body.endswith('\\')
            continue
        if keep_cont:
            out.append(ln)
            keep_cont = body.endswith('\\')
            continue
        if removed < need and ln.strip().startswith('//') and '[CORE-' not in ln:
            removed += len(ln.encode('utf-8')) + 1
            drop_next = body.endswith('\\')
            continue
        out.append(ln)
        keep_cont = body.endswith('\\')
    wr(KP, '\n'.join(out))
    print('slim: %d -> %d lines; removed %d B; total %d B' % (len(cur), len(out), removed, total_bytes()))

# ---------- 7) 自检 ----------
k = rd(KP)
assert ARM in k, '臂不是逐字节'
assert '[CORE-BEGIN]' in k and '[CORE-END]' in k, 'CORE 标记被删'
assert k.count('RadiusC3Stream') == 2, k.count('RadiusC3Stream')       # 定义 + 调用
assert 'RadiusFlatIdx2' not in k, '不该带 FlatIdx2'
assert 'const bool segA = false;' in k
assert (kk8 := k.count('RadiusC3Stream<2, true>(args_)')) == 1, kk8
total = 0
for rel in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    bb = open(os.path.join(DST, rel), 'rb').read()
    total += len(bb)
    print('%-26s %7d B  crlf=%d bom=%d' % (rel, len(bb), bb.count(b'\r\n'), 1 if bb[:3] == b'\xef\xbb\xbf' else 0))
print('4 files total = %d B  (cap 386000 / red 390000)' % total)
assert total < 386000, total
print('OK  arm=%d B  dispatch=%d' % (len(ARM.encode('utf-8')), k.count('RadiusC3Stream')))
