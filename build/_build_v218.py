# -*- coding: utf-8 -*-
"""Build ops/radius/v218-wrapscan: byte-copy v115-suffixlocal, then patch ONLY the scan loop."""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'ops' / 'radius' / 'v115-suffixlocal'
DST = ROOT / 'ops' / 'radius' / 'v218-wrapscan'

FILES = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]

# ---------------------------------------------------------------- 1. byte copy
if DST.exists():
    shutil.rmtree(DST)
DST.mkdir(parents=True)
for rel in FILES:
    d = DST / rel
    d.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC / rel, d)   # 二进制复制，保持字节一致


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


for rel in FILES:
    assert md5(SRC / rel) == md5(DST / rel), rel
print('[copy] 8 files byte-identical to v115')

# ---------------------------------------------------------------- 2. patch kernel
kp = DST / 'op_kernel' / 'radius.cpp'
raw = kp.read_bytes()
assert b'\r\n' not in raw, 'source already CRLF?!'
txt = raw.decode('utf-8')

# --- 2a function doc comment (the same scan loop)
old_c = ('// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。\n')
new_c = ('// 一条查询的完整扫描：从 xb 起**环绕**扫一圈（先 [xb, xe)，再 [0, xb)），收满 k 就停，\n'
         '// 剩下的槽位填 (-1,-1)。\n')
assert txt.count(old_c) == 1
txt = txt.replace(old_c, new_c)

# --- 2b the scan loop itself: one段 [xb, xe) becomes two段 [xb, xe) + [0, xb)
old_head = (
    '    if (r2 > 0.0f) {\n'
    '        int64_t j = xb;\n'
    '        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿\n'
    '        for (; j + 4 <= xe; j += 4) {\n'
)
new_head = (
    '    if (r2 > 0.0f) {\n'
    '        int64_t j = xb;\n'
    '        // [v218] 环绕扫描（wrapscan）：扫描序 = xb, xb+1, …, n-1, 0, 1, …, xb-1。\n'
    '        //   pass 0 扫第一段 [xb, xe)（seg 开时 xe == n），pass 1 接第二段 [0, xb)；\n'
    '        //   两段共用同一个命中计数 cnt 与同一个上限 k —— 循环条件里的 cnt < k 就是\n'
    '        //   "第一段收满 k 就不进第二段"，没满则继续在第二段里补，补满即停。\n'
    '        //   两段合起来正好覆盖全部 n 个点（池拉满），只是顺序从 xb 起。\n'
    '        //   xb == 0（seg 关 / 批号越界）⇒ 第二段长度 0、空转 ⇒ 与底座逐位相同。\n'
    '        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {\n'
    '            const int64_t jend = (pass == 0) ? xe : xb;\n'
    '        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿\n'
    '        for (; j + 4 <= jend; j += 4) {\n'
)
assert txt.count(old_head) == 1
txt = txt.replace(old_head, new_head)

# --- 2c tail of the first段 keeps its bound, then hands over to the second段
old_tail = (
    '        for (; j < xe; ++j) {\n'
)
assert txt.count(old_tail) == 1
txt = txt.replace(old_tail, '        for (; j < jend; ++j) {\n')

old_end = (
    '                    if (cnt == k) { break; }\n'
    '                }\n'
    '            }\n'
    '        }\n'
    '    }\n'
    'radius_done:\n'
)
new_end = (
    '                    if (cnt == k) { break; }\n'
    '                }\n'
    '            }\n'
    '        }\n'
    '            j = 0;   // [v218] 第二段 [0, xb) 从 0 起（第一段已满 k 时上面的循环条件直接跳出）\n'
    '        }\n'
    '    }\n'
    'radius_done:\n'
)
assert txt.count(old_end) == 1
txt = txt.replace(old_end, new_end)

kp.write_bytes(txt.encode('utf-8'))

# ---------------------------------------------------------------- 3. LF assertions
# A6 只检查 4 个上传文件；底座 op_host/CMakeLists.txt 自带 24 处 CRLF，不许改（要保持字节一致）。
UPLOAD_4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
for rel in UPLOAD_4:
    b = (DST / rel).read_bytes()
    n = b.count(b'\r\n')
    assert n == 0, '%s CRLF %d' % (rel, n)
    b.decode('utf-8')  # must stay valid UTF-8
print('[LF ] 4 upload files CRLF count == 0')
for rel in FILES:
    print('   CRLF %d  %s' % ((DST / rel).read_bytes().count(b'\r\n'), rel))

# ---------------------------------------------------------------- 4. report
kb = kp.read_bytes()
print('kernel md5=%s bytes=%d lines=%d' % (hashlib.md5(kb).hexdigest(), len(kb),
                                           kb.decode('utf-8').count('\n')))
for rel in FILES:
    p = DST / rel
    print('  %s  %6d B  %s' % (md5(p), p.stat().st_size, rel))
