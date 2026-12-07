# -*- coding: utf-8 -*-
"""[v2059-us4-directcs] 跨查询污染压力门 —— 专门证 `tmpB` **批内分槽** 没有被相邻查询踩坏。

## 为什么必须有这一道（它是本发唯一新增的语义风险面）

本发把 `RadiusSmallDirect` 收尾的压实从"逐查询 `Duplicate → GatherMask → Adds`（3 道屏障/条）"
改成"批内 `rem` 槽三批流水（3 道屏障/批）"。父包的 `tmpf` 逐查询复用 ⇒ 相邻查询天然不可能
互相看到；本发给每条查询一个**独立槽**（槽步长 `as`），所以必须正面证明：

  * 稠密查询（`selv >> kk8`，`GatherMask` 的写外延按 32 B 粒度越过本行）**不会**把自己的
    溢出/垃圾留在**下一条查询的槽首 `kk8` lane** 里（那会变成 `-1` 预填位被顶掉 ⇒ 空槽变成点号）；
  * 稀疏查询（`selv == 0` 或 `selv < kk8`）整行必须恒 `(-1,-1)`；
  * 同一批里 **稠密在首/中/末** 三种位置都要跑（溢出方向单一，位置不同暴露的错不一样）。

## 判据

`REF == T` 逐字节（`REF` = 不定义 `RADIUS_HAVE_VEC` 的逐查询标量链；`T` = `SMALL_US = true` 的 µs 实例）。
只证语义，**不证性能**；任何 µs 一律 `[UNVERIFIED]`。

用法: python -X utf8 -B build/v2059_us4_gate/stress_crossq.py [包名，默认 v2059-us4-directcs]
"""
import hashlib
import io
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(ROOT, 'build')
GATE = os.path.join(HERE, 'gate_v2059.py')
OUTD = os.path.join(HERE, '_out_stress')
os.makedirs(OUTD, exist_ok=True)

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKGNAME = argv[0] if argv else 'v2059-us4-directcs'

# ---- 把 gate_v2059.py 当库加载（剥掉末尾的 `sys.exit(main())`），复用它的三列拼法与 mkcase ----
#   这样本脚本的 T/REF 两列拼法、shim、排序族桩与 69 用例门**逐字同源**，不存在"自造 TU"的风险。
src = io.open(GATE, encoding='utf-8').read()
if src.count('sys.exit(main())') != 1:
    raise SystemExit('gate_v2059.py 末尾形态变了，无法当库加载')
src = src.replace('sys.exit(main())', 'GATE_LOADED = True')
G = {'__name__': 'gate_v2059_lib', '__file__': GATE}
exec(compile(src, GATE, 'exec'), G)
G['PKG'] = PKGNAME                      # 允许换包（默认就是 v2059-us4-directcs）
G['KERNEL'] = os.path.join(ROOT, 'ops', 'radius', PKGNAME, 'op_kernel', 'radius.cpp')
assert os.path.isfile(G['KERNEL']), G['KERNEL']
ab = G['ab']
np = ab.np


def dense_cloud(name, n, d, hits, dt):
    """`hits` 个点挤在原点附近（半径 0.6 内）；其余点排在 x = 1000, 1000.5, 1001 …（互相间隔 0.5）。
    `dt == 'f16'` 时把坐标钉到 **f16 可精确表示**的值上（`radius_ref.dump_case` 拒绝有损 f16 用例）。"""
    rng = np.random.default_rng((sum(name.encode('utf-8')) * 7919) & 0x7FFFFFFF)
    gx = np.zeros((n, d), np.float32)
    if hits > 0:
        gx[:hits, :] = rng.uniform(-0.6, 0.6, size=(hits, d)).astype(np.float32)
    if n > hits:
        gx[hits:, 0] = (1000.0 + np.arange(n - hits) * 0.5).astype(np.float32)
    if dt == 'f16':
        gx = gx.astype(np.float16).astype(np.float32)      # 逐位可表示（否则 dump_case 拒绝）
    return gx


def case_dense_at(name, n, m, d, k, r, dt, ign, hits, dense_slots):
    """`dense_slots` 里的查询钉在原点（命中恰 `hits` 个点），其余查询钉在 x=3000（0 命中）。"""
    gx = dense_cloud(name, n, d, hits, dt)
    gy = np.full((m, d), 3000.0, np.float32)
    for q in dense_slots:
        gy[q, :] = 0.0
    if dt == 'f16':
        gy = gy.astype(np.float16).astype(np.float32)
    px, py = [0, n], [0, m]
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)


# 字段 = (name, n, m, d, k, r, dt, ign, hits, dense_slots, bn)
#   n=448 / m=6 ⇒ `as=512`、`Tb=4`、`kk8=24`（k=17）、`kk8=8`（k=8）⇒ bn=1 时首批 rem=4。
CASES = [
    # 1) 稠密在**批首**、后面 3 条全稀疏：`selv = 448 >> kk8 = 24` ⇒ 溢出外延 448 lane。
    ('xq-dense-first',      448, 6, 2, 17, 1.0, 'f32', False, 448, (0,), 1),
    # 2) 稠密在**批中**（第 2 槽），前后都稀疏。
    ('xq-dense-mid',        448, 6, 2, 17, 1.0, 'f32', False, 448, (1,), 1),
    # 3) 稠密在**批末**（第 4 槽），前 3 条稀疏。
    ('xq-dense-last',       448, 6, 2, 17, 1.0, 'f32', False, 448, (3,), 1),
    # 4) **关键格**：命中数只比行宽多 1（25 > kk8=24）⇒ 32 B 粒度写恰好越过行尾 8 lane，
    #    是"踩下一槽预填"最短的那条路。前后都稀疏。
    ('xq-just-spill-first', 448, 6, 2, 17, 1.0, 'f32', False, 25, (0,), 1),
    ('xq-just-spill-mid',   448, 6, 2, 17, 1.0, 'f32', False, 25, (1,), 1),
    # 5) 交替 稠密/稀疏/稠密/稀疏（批内 2 稠密 2 稀疏交错，溢出方向与预填方向互相打架）。
    ('xq-alt',              448, 6, 2, 17, 1.0, 'f32', False, 448, (0, 2), 1),
    # 6) `kk8 == kk`（k=8，走批量 `GatherMask` 落盘支）：`selv = 448 >> 8`。
    ('xq-k8-dense-mid',     448, 6, 2, 8, 1.0, 'f32', False, 448, (1,), 1),
    # 7) D=3 + fp16（c7/c8 档）。
    ('xq-d3-dense-mid',     448, 6, 3, 17, 1.0, 'f32', False, 448, (1,), 1),
    ('xq-f16-dense-mid',    448, 6, 2, 17, 1.0, 'f16', False, 448, (1,), 1),
    # 8) n 贴 2048 上界（`as = 2048`、`Tb = 2` ⇒ rem = 2）+ 稠密在批首。
    ('xq-n2048-dense-first', 2048, 6, 2, 17, 1.0, 'f32', False, 2048, (0,), 1),
    # 9) 多核拓扑（bn=20）：m=48 ⇒ `(m/bn)*kk = 2*17 = 34 > 7` 过栅，每核 2~3 条 ⇒ rem >= 2 会真跑；
    #    稠密查询每 4 条一个（跨核分布）。
    ('xq-bn20-dense-mix',   448, 48, 2, 17, 1.0, 'f32', False, 448,
     (0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44), 20),
]


def main():
    print('== [v2059] 跨查询污染压力门：%s ==' % PKGNAME)
    print('   内核 md5: %s' % hashlib.md5(open(G['KERNEL'], 'rb').read()).hexdigest())
    ex_ref = G['compose']('REF')
    ex_t = G['compose']('T')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, hits, slots, bn) in CASES:
        c = case_dense_at(name, n, m, d, k, r, dt, ign, hits, slots)
        oref, er = ab.run(ex_ref, c, os.path.join(OUTD, name + '.REF.txt'), bn=bn)
        ot, _ = ab.run(ex_t, c, os.path.join(OUTD, name + '.T.txt'), bn=bn)
        res = ab.cmp_bytes(oref, ot)
        ok = (res == 'OK')
        if not ok:
            bad += 1
        print('  %-24s n=%-4d m=%-3d d=%d k=%-2d %s hits=%-4d slots=%-18s bn=%-2d  %s'
              % (name, n, m, d, k, dt, hits, str(slots), bn, 'REF==T: %s  %s' % (ok, res)))
        # 反例自检（独立于 REF==T 的第二道证明）：输出文件 = 第 1 行 `E`、随后两行各 `E=m*k` 个 token
        #   （第 1 行 = 下标 `j`，第 2 行 = 点号 `id`）⇒ 查询 q 的命中数 = 那 `k` 个 token 里 != -1 的个数。
        if ok and oref is not None:
            tok = oref.decode('ascii').split()    # `oref` 是 bytes ⇒ 必须先解码
            E = int(tok[0])
            idx = tok[1:1 + E]
            if len(idx) == E == m * k:
                for q in range(m):
                    row = idx[q * k: (q + 1) * k]
                    nhit = sum(1 for x in row if x != '-1')
                    if q in slots:
                        print('     ·  查询 %-2d 稠密：命中 %d 个（行宽 kk=%d）' % (q, nhit, k))
                    elif nhit != 0:
                        bad += 1
                        print('     !! %s 的查询 %d 本应整行 -1，实际命中 %d 个：%s'
                              % (name, q, nhit, row[:6]))
    print('')
    print('RESULT: %s   (%d 处不一致 / 共 %d 用例)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
