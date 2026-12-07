# -*- coding: utf-8 -*-
"""生成 build/v2045_csrv4/test_csrv4.py = `build/v2041_csr_v3/test_csr40.py` 的逐字副本
   + 只改「PKG 指向哪个包」+ 追加 v2045 专属形状（不改任何判据、不放宽任何断言）。

为什么要复制（不是放宽判据）：冻结脚本把 `PKG = 'v2041-csr-v3'` 写死在源码里 ⇒ 传 argv 无效。

为什么必须跑 40 核（AGENTS §4 ⑳）：本包的三个改动全在「每核工作量 / 排池长度 / 每批查询数」上，
`bn = 1` 的门禁对这些分支零覆盖。这个套件是 40 线程真同步 A/B（A = 标量链 golden，B = `RADIUS_HAVE_VEC`）。
"""
import hashlib
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2041_csr_v3', 'test_csr40.py')
DST = os.path.join(HERE, 'test_csrv4.py')

BANNER = (
    "# =====================================================================\n"
    "# [v2045] CSR v4 `bn=40` 40 线程真同步门禁（B 列 = v2045-csr-v4）\n"
    "#   冻结门禁 build/v2041_csr_v3/test_csr40.py 的逐字副本，由\n"
    "#   build/v2045_csrv4/make_test_csrv4.py 生成，勿手改。\n"
    "#   只做两件事：① PKG 指向 v2045-csr-v4；② 追加 v2045 专属形状：\n"
    "#     - c5 真实规模 D=3（n=61440, m=4096, k=64）=> `al64` 落在 (1024, 2048] 区间，\n"
    "#       这是升级 1 唯一想打开的那一格（血统被 `al64 <= 1024` 挡死，从未进过池）；\n"
    "#     - D=3 的 kk8 = 512 / 1024（`rowB = 1536/kk8` ⇒ 1~3 条/批，含 nb=1 尾批）；\n"
    "#     - D=3 的 kk8 = 2048（本包新加的 `k <= 1024` 门必须无损退回）；\n"
    "#     - D=2 的 kk8 = 2048 / 512（`rowB = 2048/kk8` = 1 / 4，批省度两端）；\n"
    "#     - `al64 > 2048`（n=102400 稠密）=> `spOK=false` 必须无损走标量兜底。\n"
    "#   判据 100% 逐字保留：A/B 逐字节相同 + 40/40 `ok` + `sum(nq)==m` + `unwritten==0`\n"
    "#   + 排序桩 `viol==0` + `1 <= mrgsort/sort32 <= 12` + 排池分支真执行计数。\n"
    "# =====================================================================\n")

EXTRA = r"""    # ===== [v2045] 本包专属形状（追加，不替换任何既有用例）=====
    #   `al64` 的可控来源：D=3 的 C=1000 格 × 27 邻域，密度 = n/C ⇒ used ≈ 27*n/C。
    #   n=61440 ⇒ used ≈ 1660 ⇒ al64 ≈ 1664 ∈ (1024, 2048] —— 正是 c5 的 `al64 ≈ 1728` 那一档。
    ('c5real-d3-f16-n61k',   61440,  4096,  3, 64,  0.10, 1,  0,  0,  0, 1),   # ★升级 1 的目标格
    ('c5real-d3-f16-n61k-ign', 61440, 4096, 3, 64,  0.10, 1,  1,  1,  0, 1),   # ★同上 + ign + 同集（惩罚路）
    ('c5real-d3-f32-n61k',   61440,  4096,  3, 64,  0.10, 0,  0,  0,  0, 1),   # ★D=3 fp32 同密度（无 fp16 旁路）
    ('c5real-d3-f16-r30',    61440,  4096,  3, 64,  0.30, 1,  1,  1,  0, 1),   # ★高命中率：cnt 到 kk 的快路
    ('k512-d3-f16',          16384,  4096,  3, 512, 0.10, 1,  0,  0,  0, 1),   # ★kk8=512 ⇒ rowB=3（含 nb=1/2 尾批）
    ('k1024-d3-f16',         16384,  4096,  3, 1024,0.10, 1,  0,  0,  0, 1),   # ★kk8=1024 ⇒ rowB=1（纯尾批路径）
    ('k2048-d3-degrade',     16384,  4096,  3, 2048,0.10, 1,  0,  0,  0, 0),   # ★本包新门 `k<=1024` 必须无损退回
    ('k2048-d2',             20000,  3072,  2, 2048,0.06, 0,  0,  0,  0, 1),   # ★DD==2 kk8=2048 ⇒ rowB=1
    ('k512-d2',              20000,  3072,  2, 512, 0.10, 0,  0,  0,  0, 1),   # ★DD==2 kk8=512 ⇒ rowB=4
    ('overfull-al2k-d3',    102400,  8192,  3, 64,  0.60, 1,  0,  0,  0, 1),   # ★al64>2048 ⇒ spOK=false 兜底
"""


def main():
    with io.open(SRC, encoding='utf-8', newline='') as f:
        body = f.read()
    i = body.index('\n')
    if 'coding' in body[:i]:
        body = body[i + 1:]
    if body.count("PKG = 'v2041-csr-v3'") != 1:
        raise SystemExit('PKG 锚点异常')
    body = body.replace("PKG = 'v2041-csr-v3'", "PKG = 'v2045-csr-v4'", 1)
    tail = ("    ('pool-1024-d3-f16',     16000,  2048,  3, 64,  0.30, 1,  1,  1,  0, 1),"
            "   # \u2605D=3 \u8d70\u540c\u4e00\u6761\u6392\u6c60\u8def\uff08ppz \u7f6e\u6362\uff09\n]\n")
    if body.count(tail) != 1:
        raise SystemExit('CASES 尾锚点异常（命中 %d 次）' % body.count(tail))
    body = body.replace(tail, tail[:-2] + EXTRA + ']\n', 1)
    with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(BANNER + body)
    b = io.open(DST, 'rb').read()
    print('wrote test_csrv4.py %d B CRLF=%d md5=%s'
          % (len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
