# -*- coding: utf-8 -*-
"""建 v2393-nohist：只把「逐点/逐查询标量直方图」的两条内层循环跑空，其余逐字节不动。"""
import io, hashlib, os, shutil
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2393-nohist')
FILES = [r'op_kernel\radius.cpp', r'op_host\radius.cpp',
         r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = io.open(p, 'rb').read()
assert b'\r' not in raw
L = raw.decode('utf-8').split('\n')

# 1) 在 L4535 之前插入 prepSkip 声明
ANCHOR_DECL = 4246 - 1
assert 'nq > (int64_t)RadiusCsrUB<DD>::pcap' in L[ANCHOR_DECL], repr(L[ANCHOR_DECL][:120])
DECL = [
    u'        // [v2393-nohist 仪器] 只把「逐点/逐查询标量直方图」的两条内层循环跑空：',
    u'        //   v2390-msfloor 已证 c4 的 422 us 全部花在进 cell 循环之前（整条 cell/池排序/',
    u'        //   距离/压实/写回机器免费）。本包再切一刀：若 c4 崩掉，那这两条串行标量直方图',
    u'        //   就是 prep 的全部；若 c4 不动，prep 在别处（建表 Gather / 40 路扫描合并 / 点 DMA）。',
    u'        //   只圈判题 c4 的 shape，本地 fixture 不受影响。',
    u'        const bool prepSkip = (DD == 2) && !FP16 && !kW && (a.k >= 64) && (a.n >= 16384) && (a.m >= 4096);',
]

# 2) 两条内层循环条件加闸（L4549 / L4568，1-based）
IDX1 = 4549 - 1
IDX2 = 4568 - 1
OLD = u'for (int32_t t = 0; t < len; ++t) {'
assert L[IDX1].strip() == OLD, repr(L[IDX1])
assert L[IDX2].strip() == OLD, repr(L[IDX2])
NEW = u'for (int32_t t = 0; t < (prepSkip ? 0 : len); ++t) {'

L[IDX1] = L[IDX1].replace(OLD, NEW)
L[IDX2] = L[IDX2].replace(OLD, NEW)
L = L[:ANCHOR_DECL] + DECL + L[ANCHOR_DECL:]

b = '\n'.join(L).encode('utf-8')
io.open(p, 'wb').write(b)
ok = True
for rel in FILES:
    bb = io.open(os.path.join(DST, rel), 'rb').read()
    tt = bb.decode('utf-8')
    crlf, fffd = tt.count('\r\n'), tt.count('\ufffd')
    ctrl = sum(1 for c in tt if ord(c) < 32 and c not in '\n\t')
    print('  %-30s %8d B  md5 %s  CRLF=%d FFFD=%d ctrl=%d' % (rel, len(bb), hashlib.md5(bb).hexdigest(), crlf, fffd, ctrl))
    if crlf or fffd or ctrl: ok = False
tot = sum(os.path.getsize(os.path.join(DST, r)) for r in FILES)
print('  kernel +%d B   合计 %d B  %s  编码 %s' % (len(b) - len(raw), tot, 'OK' if tot < 399360 else 'OVER', 'PASS' if ok else 'FAIL'))
print('  闸计数 prepSkip ?: %d  声明 %d' % (sum(1 for s in L if 'prepSkip ? 0 : len' in s), sum(1 for s in L if 'const bool prepSkip' in s)))
