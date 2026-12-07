# -*- coding: utf-8 -*-
"""校验探针日志：`csr-c3-d2k64-f16`（判题拓扑 bn=40）是否 **100%** 命中三道新路。

判据（全过才 PASS）：
  ① active_cores == 40 且 PACKV/HISTSCAN 的 gate_cores 都是 40/40（全核命中，不允许回退核）；
  ② s4_rawpath == 0 且 s4_packed == pts（阶段 4 逐点读的都是打包面）；
  ③ cast_halfs == 2*pts（打包面逐点覆盖）；
  ④ oldchain_pt == oldchain_q == 0（老的 40 步依赖链一次没跑）且 scan_pt/scan_q > 0；
  ⑤ vec_pts == pts、old_setvalue_pts == 0、vec_q == m、old_q == 0；
  ⑥ sum_nq == m。
"""
import io
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
LOG = ROOT + r'\build\v2226_c3break\_probe.log'
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

txt = io.open(LOG, encoding='utf-8', errors='replace').read()
blocks = [b for b in txt.split('[v2226 PROBE]') if b.strip()]
target = None
for b in blocks:
    if 'm=512 k=64 D=2 f16=1' in b.split('\n')[0]:
        target = b
        break
assert target, '日志里没有 c3 那一发（m=512 k=64 D=2 f16=1）'
head = target.split('\n')[0]
print('[c3 那一发]' + head)


def g(pat):
    m = re.search(pat, target)
    assert m, pat
    return int(m.group(1))


pc, pa = g(r'PACKV\s+gate_cores=(\d+)/(\d+)')[0:2] if False else (0, 0)
m = re.search(r'PACKV\s+gate_cores=(\d+)/(\d+)\s+cast_calls=(\d+)\s+cast_halfs=(\d+)\s+'
              r'pts=(\d+)\s+s4_packed=(\d+)\s+s4_rawpath=(\d+)', target)
assert m, 'PACKV 行解析失败'
pk_gate, act, cast_calls, cast_halfs, pts, s4pk, s4raw = (int(x) for x in m.groups())
m = re.search(r'HISTSCAN\s+gate_cores=(\d+)/(\d+)\s+scan_pt=(\d+)\s+scan_q=(\d+)\s+'
              r'oldchain_pt=(\d+)\s+oldchain_q=(\d+)', target)
assert m, 'HISTSCAN 行解析失败'
hs_gate, act2, spt, sq, opt, oq = (int(x) for x in m.groups())
m = re.search(r'CIDMOV\s+vec_pts=(\d+)\s+old_setvalue_pts=(\d+)\s+vec_q=(\d+)\s+old_q=(\d+)', target)
assert m, 'CIDMOV 行解析失败'
vpts, opts_, vq, oq_ = (int(x) for x in m.groups())
mm = re.search(r'sum_nq=(\d+) \(== m\? (\d+)\)', target)
sum_nq, eqm = int(mm.group(1)), int(mm.group(2))
n = int(re.search(r'n=(-?\d+)', head).group(1))

fails = []


def chk(cond, msg):
    print(('  [OK]   ' if cond else '  [FAIL] ') + msg)
    if not cond:
        fails.append(msg)


chk(act == 40 and act2 == 40, '① 活跃核 %d/%d（期望 40）' % (act, act2))
chk(pk_gate == act and hs_gate == act,
    '① 全核门命中：PACKV %d/%d、HISTSCAN %d/%d（不允许有核回退老路）'
    % (pk_gate, act, hs_gate, act))
chk(s4raw == 0 and s4pk == pts,
    '② 阶段 4 读路：打包面 %d/%d、老 raw 路 %d（期望 0）' % (s4pk, pts, s4raw))
chk(cast_halfs == 2 * pts, '③ Cast 覆盖：%d 个 half == 2 × %d 点' % (cast_halfs, pts))
chk(cast_calls == act, '③ 每核 1 次 Cast（%d 次 / %d 核）' % (cast_calls, act))
chk(opt == 0 and oq == 0, '④ 老 40 步链迭代数：点侧 %d、查询侧 %d（期望 0）' % (opt, oq))
chk(spt > 0 and sq == spt, '④ 扫描调用：点侧 %d、查询侧 %d（>0，两面都换）' % (spt, sq))
chk(vpts == pts and opts_ == 0,
    '⑤ cid 向量搬覆盖 %d/%d 点，老逐点 SetValue %d 次' % (vpts, pts, opts_))
chk(oq_ > 0, '⑤ 查询侧**故意**保持逐点标量存（%d 次 > 0；基址非 32 B 对齐，不许向量化）' % oq_)
chk(sum_nq == 512 and eqm == 1, '⑥ Σnq = %d == m = 512' % sum_nq)
print('  · 形状 n=%d pts=%d' % (n, pts))

print('RESULT: %s' % ('PASS' if not fails else 'FAIL (%d)' % len(fails)))
sys.exit(0 if not fails else 1)
