# -*- coding: utf-8 -*-
"""生成 `build/v2044_us4/suite_c2ring.py`：冻结 µs 三列套件的**逐字副本 + 追加触发用例**。

为什么要追加（2026-11-30 实测的盲点，AGENTS §9 ⑳ 的第三次复发）：
  冻结套件 69 次对拍里，**环序臂一次都没进**（毒化探针 0 命中）——
  因为它的 c2 档用例全是 `k ∈ {17,25}`（`kk % 4 != 0`），且 y 批窗口起点 `q0` 使 64 B 接缝不成立
  ⇒ 本包的 `if (seamBad && !rowW) return false;` 把它们**全部 decline** 了。
  也就是说 `RESULT: PASS` 对"环序臂的对齐/语义"**零信息**（≙ 什么都没测）。

本副本只做两件事，判据一字不改：
  1. 追加 14 条**真能进臂**的用例：`kk % 4 == 0`（`k ∈ {4,8,12,16,32}`）覆盖 ①②③ 三支 ＋
     `kk % 4 != 0`、`rbR % 4 != 0` 两类**必须 decline 且仍等于 REF** 的反例；
  2. 允许用**目录路径**跑（毒化探针在 `build/v2044_us4/_probe`，不能进 `ops/radius/`），
     文件名用 `basename` 派生（`TAG`），其余逐字不动。

用法：
    python -X utf8 -B build/v2044_us4/make_align_suite.py
    python -X utf8 -B build/v2044_us4/suite_c2ring.py                       # 本包
    python -X utf8 -B build/v2044_us4/suite_c2ring.py build/v2044_us4/_probe # 毒化探针
"""
import hashlib
import io
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2035_us4_body', 'suite_us4_sort.py')
DST = os.path.join(HERE, 'suite_c2ring.py')

# ---- 追加用例：字段 = (name, n, m, d, k, r, dt, ign, half, px, py, bns) ----
NEW = """
# ===== [v2044] 追加：**真能进环序臂**的用例（kk%4==0 才可能落盘；见 build/v2044_us4/NOTES.md §5）=====
US4 = US4 + [
    # ③ 逐查询裁剪写（rowW）：k=12 ⇒ kk8=16 ≠ kk、kk%4==0；q0=15 ⇒ p0=15*96=1440 非 64 B 倍数 ⇒ seamBad
    ('c2ring-k12-rowW-b2-n448', 448, 32, 2, 12, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 15, 32], (1, 20, 40)),
    # ② 压实落盘（64 B 接缝成立）：同 k=12，q0=16 ⇒ p0=16*96=1536 = 64*24 ⇒ 不走 rowW
    ('c2ring-k12-compact-b2-n448', 448, 32, 2, 12, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 16, 32], (1, 20, 40)),
    # ① 整块快路（kk8==kk）：k=16 ⇒ tot8*8 恒 32 B
    ('c2ring-k16-fastW-b2-n448', 448, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 16, 32], (1, 20, 40)),
    # k=8 / k=4：kk8==kk 与 kk8≠kk 的最小形态
    ('c2ring-k8-fastW-b2-n512', 512, 32, 2, 8, 100.0, 'f32', False, 4,
     [0, 256, 512], [0, 16, 32], (1, 20, 40)),
    ('c2ring-k4-rowW-b2-n512', 512, 32, 2, 4, 100.0, 'f32', False, 4,
     [0, 256, 512], [0, 15, 32], (1, 20, 40)),
    # n 上界 2032（环序最多多 3 lane ⇒ al ≤ 2048）
    ('c2ring-k32-n2032-b2', 2032, 40, 2, 32, 100.0, 'f32', False, 4,
     [0, 1016, 2032], [0, 20, 40], (1, 20, 40)),
    # n 下界 64 + rb=32
    ('c2ring-k16-n64-b2', 64, 16, 2, 16, 100.0, 'f32', False, 4,
     [0, 32, 64], [0, 8, 16], (1, 20, 40)),
    # 三批（bx=3）：rb=300 / rb=700 都 ≡ 0 (mod 4) ⇒ 批批进臂
    ('c2ring-k12-b3-n1024-ign', 1024, 24, 2, 12, 100.0, 'f32', True, 4,
     [0, 300, 700, 1024], [0, 11, 24], (1, 20, 40)),
    # 稀疏（命中 ≪ K）：只有"环序/窗口"写错才抓得住
    ('c2ring-k12-sparse-b2-n448', 448, 32, 2, 12, 6.0, 'f32', False, 400,
     [0, 224, 448], [0, 15, 32], (1, 20, 40)),
    # ---- 反例：**必须 decline、输出仍逐字节等于 REF** ----
    # rbR % 4 != 0（Bug #1 的闸）：465? 不，取 rb=225 / 226
    ('c2ring-rb225-decline-b2-n449', 449, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 225, 449], [0, 16, 32], (1, 20, 40)),
    ('c2ring-rb226-decline-b2-n450', 450, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 226, 450], [0, 16, 32], (1, 20, 40)),
    # kk % 4 != 0 且 64 B 接缝不成立 ⇒ decline（c2 真身 k=17 就在这一类）
    ('c2ring-k17-seamdecl-b2-n448', 448, 32, 2, 17, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 15, 32], (1, 20, 40)),
    # kk % 4 != 0 但接缝成立 ⇒ 走 ②（合法：gdma 是 4 的倍数 ⇒ 32 B）
    ('c2ring-k17-compact-b2-n448', 448, 32, 2, 17, 100.0, 'f32', False, 4,
     [0, 224, 448], [0, 16, 32], (1, 20, 40)),
    # n > 2032 ⇒ decline（容量闸）
    ('c2ring-n2048-decline-b2', 2048, 32, 2, 16, 100.0, 'f32', False, 4,
     [0, 1024, 2048], [0, 16, 32], (1, 20, 40)),
]
"""

src = io.open(SRC, encoding='utf-8', newline='').read()

# ---- ① 让 PKG 支持目录路径（其余一律不动）；文件名改用 TAG ----
subs = [
    ("PKG = argv[0] if argv else 'v2033-us4-break5'\n"
     "KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')\n",
     "PKG = argv[0] if argv else 'v2033-us4-break5'\n"
     "# [v2044] 允许传**目录**（毒化探针不进 ops/radius/）；文件名用 basename 派生，判据不变\n"
     "PKGDIR = os.path.abspath(PKG) if os.path.isdir(PKG) else os.path.join(ROOT, 'ops', 'radius', PKG)\n"
     "TAG = re.sub(r'[^0-9A-Za-z_.-]', '_', os.path.basename(PKGDIR.rstrip('/\\\\')))\n"
     "KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')\n"),
    ("'// 自动生成，勿手改（build/us4_break5/_suite_us4.py）  %s  col=%s' % (PKG, col),",
     "'// 自动生成，勿手改（build/us4_break5/_suite_us4.py）  %s  col=%s' % (TAG, col),"),
    ("tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, col))",
     "tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (TAG, col))"),
    ("exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, col))",
     "exe = os.path.join(OUTD, '_%s_%s.exe' % (TAG, col))"),
    ("raise SystemExit('编译失败: %s %s' % (PKG, col))",
     "raise SystemExit('编译失败: %s %s' % (TAG, col))"),
    ("print('  编译 OK: %s_%s.exe' % (PKG, col))",
     "print('  编译 OK: %s_%s.exe' % (TAG, col))"),
    ("o = os.path.join(OUTD, '%s.%s.%s.txt' % (PKG, name, col))",
     "o = os.path.join(OUTD, '%s.%s.%s.txt' % (TAG, name, col))"),
]
body = src
for o, n in subs:
    assert body.count(o) == 1, '锚点命中 %d 次：%r' % (body.count(o), o[:70])
    body = body.replace(o, n, 1)

# ---- ② 在 US4 列表收尾 `]` 之后追加用例 ----
m = re.search(r'^US4 = \[', body, re.M)
assert m
end = body.index('\n]\n', m.end())
body = body[:end + 3] + NEW + body[end + 3:]
assert 'c2ring-k12-rowW-b2-n448' in body

banner = ('# =====================================================================\n'
          '# [v2044] 冻结 µs 三列套件（build/v2035_us4_body/suite_us4_sort.py）的**逐字副本**，\n'
          '#   只做两件事：追加 14 条"真能进环序臂"的用例 ＋ 允许传目录路径；判据一字不改。\n'
          '#   生成器 build/v2044_us4/make_align_suite.py，勿手改。\n'
          '# =====================================================================\n')
i = body.index('\n')
if 'coding' in body[:i]:
    body = body[i + 1:]
with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(banner + body.lstrip('\n'))
b = io.open(DST, 'rb').read()
print('wrote %-22s %7d B  crlf=%d  md5=%s' % ('suite_c2ring.py', len(b), b.count(b'\r\n'),
                                             hashlib.md5(b).hexdigest()))
