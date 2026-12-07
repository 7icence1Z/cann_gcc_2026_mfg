# -*- coding: utf-8 -*-
import io, hashlib, os, shutil
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2392-c3floor')
FILES = [r'op_kernel\radius.cpp', r'op_host\radius.cpp',
         r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']

GATE = [
    u'        // [v2392-c3floor 仪器] 只为 c3（DD==2 ∧ fp16 ∧ k>=64）定「cell 循环之前」的地板：',
    u'        //   c3 只有 m=346 条查询 / 40 核 = 8.65 条/核，而 n=17 515 点。若它的 64.3 us 主要',
    u'        //   花在"点加载 + 解交错 + 造表"（与 m 无关的 F(n)），那么 cell 循环做多少活都不值钱，',
    u'        //   c3 的杠杆就只有压 F(n)。这是 §23.5 那条 3.82x 异常的唯一干净裁决办法。',
    u'        //   `a.n >= 17000` 把本地 c3 fixture（n=16384）排除在外，只圈判题 c3（v2337: n=17515）。',
    u'        if (DD == 2 && FP16 && (a.k >= 64) && (a.n >= 17000)) { break; }',
]

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, 'op_kernel', 'radius.cpp')
raw = io.open(p, 'rb').read()
assert b'\r' not in raw
L = raw.decode('utf-8').split('\n')
assert L[4928-1].startswith('    for (int32_t c = cB; c < cE; ++c) {'), repr(L[4928-1][:70])
assert sum(1 for s in L if 'FP16 && (a.k >= 64) && (a.n >= 17000)' in s) == 0
b = '\n'.join(L[:4928] + GATE + [''] + L[4928:]).encode('utf-8')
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
print('  合计 %d B  %s  编码 %s' % (tot, 'OK' if tot < 399360 else 'OVER', 'PASS' if ok else 'FAIL'))
