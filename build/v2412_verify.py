# -*- coding: utf-8 -*-
"""v2412-c6scalrep 的第 ④ 道门：规模 / 卫生 / 不动既有包 的机器体检。

只读，不改任何文件（`--set-md5` 除外，那是把期望 md5 回填进 build/v2412_build.py）。
用法： python -X utf8 -B build/v2412_verify.py
"""
import hashlib
import io
import os
import re
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2412-c6scalrep')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
K = FILES[0]
EXPECT = {
    'op_kernel/radius.cpp': '4ba70c9a991bf9ff6be5b10a12e4cb80',
    'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
    'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
    'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
}
# 既有包（冻结）在本班开工前的 md5，用来证明"没动它们"
FROZEN = {
    'v2403-recheckrep': '7063eb1ced004a81fafcb344262a9783',
    'v2411-c4hitrep': '845b5242bf2ade555e55a8dec0938a75',
    'v2335-us4-fma': '6c4387b2b496c7750af718932ce9b9d9',
}

ok = []
bad = []


def chk(cond, msg):
    (ok if cond else bad).append(msg)
    print(('  ok   ' if cond else '  FAIL ') + msg)


def rb(p):
    return io.open(p, 'rb').read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


print('== ① 文件存在 / 规模 ==')
tot = 0
for rel in FILES:
    p = os.path.join(PKG, rel)
    chk(os.path.isfile(p), '存在 %s' % rel)
    if os.path.isfile(p):
        n = len(rb(p))
        tot += n
        chk(n < 399360, '%s %d B' % (rel, n))
chk(tot < 399360, '4 文件合计 %d B < 399 360 B' % tot)

print('== ② md5 ==')
for rel, want in EXPECT.items():
    got = md5b(rb(os.path.join(PKG, rel)))
    chk(got == want, '%s md5 %s%s' % (rel, got, '' if got == want else '  !=  %s' % want))

print('== ③ 编码卫生（kernel） ==')
kb = rb(os.path.join(PKG, K))
chk(b'\r\n' not in kb, 'CRLF = 0（%d 处）' % kb.count(b'\r\n'))
chk(not kb.startswith(b'\xef\xbb\xbf'), 'BOM 无')
txt = kb.decode('utf-8')
nl_mine = txt.count('\n')
chk('\ufffd' not in txt, 'U+FFFD 无')
ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
chk(not ctrl, '控制字符 0 个（%r）' % ctrl[:5])
chk(nl_mine == 6102 + 56, 'kernel 行数 %d（= 父 6102 + 56）' % nl_mine)
for rel in FILES[1:]:
    b = rb(os.path.join(PKG, rel))
    chk(b'\r\n' not in b and not b.startswith(b'\xef\xbb\xbf'), '%s 无 CRLF/BOM' % rel)

print('== ④ 其余 3 文件逐字节 = 父包 ==')
for rel in FILES[1:]:
    a = rb(os.path.join(BASE, rel))
    b = rb(os.path.join(PKG, rel))
    chk(a == b, '%s 逐字节相同（%d B）' % (rel, len(b)))

print('== ⑤ 唯一变量 = 一处插入 ==')
bb = rb(os.path.join(BASE, K))
sys.path.insert(0, os.path.join(ROOT, 'build'))
import v2412_build as B          # noqa: E402
base_txt = bb.decode('utf-8')
chk(base_txt.count(B.OLD) == 1, '父包里锚点出现 %d 次（必须 1）' % base_txt.count(B.OLD))
mine_txt = txt
chk(mine_txt.count(B.OLD) == 0, '本包锚点被插入块切开（%d 次，符合预期）' % mine_txt.count(B.OLD))
chk(mine_txt.count(B.REP.strip('\n')) == 1, '本包插入块出现 %d 次（必须 1）' % mine_txt.count(B.REP.strip('\n')))
only_ins = mine_txt.replace(B.REP, '', 1)
chk(only_ins == base_txt, '本包去掉插入块 == 父包逐字节')

print('== ⑥ 提交面红线 ==')
n_fma_m, n_fma_b = mine_txt.count('MulAddDst'), base_txt.count('MulAddDst')
chk(n_fma_m == n_fma_b, '无新增 FMA 原语（`MulAddDst` %d 次 = 父包 %d 次）' % (n_fma_m, n_fma_b))
uf = re.findall(r'\(float\)\s*\(\s*(?:\(?\s*)?(?:uint32_t|uint64_t|unsigned|size_t|uint8_t|uint16_t)\b', mine_txt)
chk(not uf, '无 (float)(<无符号表达式>)：%r' % uf[:3])
chk('PRINTF' not in mine_txt and 'printf' not in mine_txt, '无 PRINTF')
chk('getenv' not in mine_txt, '无 getenv')
chk(mine_txt.count('SyncAll') == base_txt.count('SyncAll'), 'SyncAll 次数不变（%d = %d）' %
    (mine_txt.count('SyncAll'), base_txt.count('SyncAll')))
host = io.open(os.path.join(PKG, FILES[3]), encoding='utf-8').read()
chk('currentWorkspace[0] = 0' in host, 'host workspace = 0 原样（`currentWorkspace[0] = 0;`）')
chk(mine_txt.count('PipeBarrier') == base_txt.count('PipeBarrier') + B.REP.count('PipeBarrier'),
    'PipeBarrier 增量 == 插入块里的数量（+%d）' % B.REP.count('PipeBarrier'))

print('== ⑦ 既有包没被动 ==')
for pkg, want in FROZEN.items():
    p = os.path.join(ROOT, 'ops', 'radius', pkg, K)
    got = md5b(rb(p))
    chk(got == want, '%s kernel md5 %s' % (pkg, got))

print('== ⑧ git：ops/radius 下已跟踪文件无改动 ==')
r = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no', '--', 'ops/radius'],
                   cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
chk(r.stdout.strip() == '', 'git status 空%s' % ('' if not r.stdout.strip() else '：' + r.stdout.strip()[:200]))
r2 = subprocess.run(['git', 'status', '--porcelain', '--', 'ops/radius/v2412-c6scalrep'],
                    cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
chk(all(x.startswith('??') for x in r2.stdout.strip().split('\n') if x),
    'v2412 包内全部是新文件（?? 开头）：%d 行' % len([x for x in r2.stdout.strip().split('\n') if x]))

print('-' * 78)
print('RESULT: %s —— v2412-c6scalrep　（%d 项通过 / %d 项失败）' %
      ('HYGIENE OK' if not bad else 'FAIL', len(ok), len(bad)))
for b in bad:
    print('  └ ' + b)
