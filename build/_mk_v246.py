# -*- coding: utf-8 -*-
"""建 ops/radius/v246-equalbatch = v218，唯一变量：查询→批号 从 searchsorted(ptr_y,i) 改成 (i*By)//M。

语义格 = `wrap-equalbatch-global-scan`（tools/radius_ref.py 的 batch='equal'）。
用例 1 构造性安全：v215-bxby 实测 by₁ = 1 ⇒ b ≡ 0 ⇒ 与 v218 逐位相同。
"""
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v218-wrapscan'
DST = ROOT / 'ops/radius/v246-equalbatch'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

kpath = DST / 'op_kernel/radius.cpp'
txt = kpath.read_bytes().decode('utf-8')
assert '\r\n' not in txt

OLD = """    int64_t b = 0;
    // 查询 q0 落在 y 的哪个 batch：二分（B 可能到 1e6，不能线性找）
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // 批边界只前进：i 单调 ⇒ b 单调
        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
"""

NEW = """    int64_t b = 0;
    // [v246] 等分落批：查询 i 的批号 = (i * By) // M。
    //   原 v218 用 searchsorted(ptr_y, i)（先用二分定 q0 的批号、再随 i 单调前进），
    //   本包**只换这一处**：把 b 的来源从 ptr_y 换成"查询区间按 By 等分"。
    //   落批越界（b >= bx）的处理、起点 xb = px[b]、剔除原点 yb = py[b]、环绕扫描、
    //   K 截断、空槽填充一律不动（见 RadiusRunRange 下面 10 行）。
    //   by == 0 或 m == 0 时 b = 0（与 v218 的初始 b = 0 一致）。
    for (int64_t i = a.q0; i < a.q1; ++i) {
        b = (a.m > 0) ? ((i * a.by) / a.m) : 0;
"""
n = txt.count(OLD)
assert n == 1, '锚点命中 %d 次（应为 1）' % n
txt = txt.replace(OLD, NEW)
assert 'searchsorted' not in txt.split('\n')[0]  # 不关心里程碑，只看下面的硬断言
assert 'a.py[mid] <= a.q0' not in txt
assert '(i * a.by) / a.m' in txt

# 顶部说明同步
txt = txt.replace('// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）',
                  '// 一个核负责的查询区间 [q0, q1)：[v246] 批号 = (i*By)//M（等分落批）')
kpath.write_bytes(txt.encode('utf-8'))
assert kpath.read_bytes().count(b'\r\n') == 0


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest().upper()


print('kernel  md5 =', md5(kpath), kpath.stat().st_size, 'B')
for f in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp'):
    print('%-28s md5 = %s  %d B' % (f, md5(DST / f), (DST / f).stat().st_size))
print('diff 行数（相对 v218）:', sum(1 for _ in ()))
import difflib  # noqa: E402

a = (SRC / 'op_kernel/radius.cpp').read_bytes().decode('utf-8').split('\n')
b = kpath.read_bytes().decode('utf-8').split('\n')
d = [l for l in difflib.unified_diff(a, b, lineterm='') if l[:1] in '+-' and l[:3] not in ('+++', '---')]
print('unified diff 行数 =', len(d))
for l in d:
    print('   ', l)
