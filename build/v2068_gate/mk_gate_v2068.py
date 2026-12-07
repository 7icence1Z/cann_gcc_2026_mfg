# -*- coding: utf-8 -*-
"""[v2068-us4-fast] 门禁生成器：把 `build/v2064_gate/gate_v2064.py` 逐字改成本包的门。

为什么要生成而不是手抄：那 490 行里 400 行（shim 抽取、`compose`、三列编译、`run_probe`、
汇总）与包无关，手抄必然漂。本脚本只做**确定性替换**，每条替换都断言"恰好命中 1 次"，
命中次数不对就退出（AGENTS §8.3：读数必须能追到源文件）。

唯一变量差异（v2064 → v2068）：
  ① `cap` 不动（都留在父包的 20）⇒ 两道容量闸回到父包口径
     `nq <= 16 && nq*kk <= 1024`（`kk8 == kk` 支）/ `maxNq*kpad0 <= 1024`（`kk8 != kk` 支）；
  ② 用例矩阵换成"判题 c1/c7/c8 真身 + 边界"，bn 主扫 `20 / 40`（判题拓扑）并保留 `8`；
  ③ 期望：所有用例的**每个有效核**都必须进 `RadiusSmallDirect`（`hit == bn`），
     只有两道对照（`r=0`、`tot8` 越界）必须 decline。
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', 'v2064_gate', 'gate_v2064.py')
DST = os.path.join(HERE, 'gate_v2068.py')

HEADER = '''# -*- coding: utf-8 -*-
"""[v2068-us4-fast] `RadiusSmallDirect` 批内压实三段流水 + 整批单次预填：三列对拍 + 入口路真执行插桩。

## 本包改了什么（全部在 `op_kernel/radius.cpp` 的 `RadiusSmallDirect` 里；`cap` 一个字节不动）

  · 机制 1：压实落点从 `tmpf`(`oTT`，与 `tt` 同址 ⇒ 只能逐查询串行) 改成批内 `rem` 槽
    `tmpB`(`oRAW`，槽步长 `as`) ⇒ `rem` 条查询的 `Duplicate/GatherMask/Adds` 可以**分三段发射**；
  · 机制 2：`-1` 预填从"每查询 1 条 `Duplicate`(kk8)"改成"整批 1 条 `Duplicate`(tl = rem*as)"；
  · 屏障：每批 `3*rem → 3` 道 `PIPE_V`；逐查询 `PIPE_ALL` 本来就是 0（只有 `ignSame` 每批 2 道）。

## 三列（`SMALL_US = true` = 判题机 µs 四格真身）

  REF = 不定义 `RADIUS_HAVE_VEC`  ⇒ 逐查询标量链（语义参照）
  B   = v2058 内核 + 入口快路驱动 ⇒ **父包**在这一格的真实行为
  T   = v2068 内核 + 入口快路驱动 ⇒ 本包（驱动与 B **逐字相同**）

B/T 的驱动都复刻 `radius()` 入口快路（`entryFull = true`、`qa` 外扩、`(m*k) % 8 == 0`、
`maxNq*kpad0 <= 1024` / `nq <= 16 && nq*k <= 1024`），并 `alignas(64)` 化 `out`
（真机 GM 512 B 对齐；驱动的 `std::vector` 只有 16 B ⇒ 不复刻的话 64 B 接缝闸会让**所有**
`k%8!=0` 用例 decline，`v2059` 已在这条上踩过：那份 69 用例门里 `bat = 0`）。

判据：每个 (用例, bn) 上 **REF == B == T** 逐字节；T 列必须 `hit == bn`（每个有效核都真进
`RadiusSmallDirect`）且 `bat > 0`（批循环真执行）；`Σtot8` 必须等于独立算出的逐核窗口和
（AGENTS §9-⑳：只报"全绿"不合格，必须报执行计数）。

## 已知边界（不许当证据用）

  * 只证**语义 + 执行次数**，不证时间。任何 µs 一律 `[UNVERIFIED]`。
  * 本机无 NPU/CANN ⇒ 桩（`shim2dt.h`）无排序模型；`bn` 的拓扑是本机模拟的 `for (bid = 0..bn-1)`。
  * 本门不覆盖 tiling 解析（驱动直接调 `RadiusSmallDirect`）。

用法: python -X utf8 -B build/v2068_gate/gate_v2068.py [-v]
（本文件由 `build/v2068_gate/mk_gate_v2068.py` 从 `build/v2064_gate/gate_v2064.py` 生成）
"""'''

US4A = '''US4A = [
    # ① 判题 c1 真身：`m=75 / k=32 / D=3 / n=448`（`al=448 ⇒ as=512 ⇒ Tb=4`）
    #    bn=20 ⇒ nq=4 = **刚好一整批**（本包主战场）；bn=40 ⇒ nq=2；bn=8 ⇒ nq=10（3 批）
    ('v2068-c1-m75-k32-d3-f32', 448, 75, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 75], (20, 40, 8)),
    # ② 判题 c7 真身：同形状但 **fp16**（`y` 走 `rawYf` = `oRAWH`，与 `tmpB`(oRAW) 不交叠）
    ('v2068-c7-m75-k32-d3-f16', 448, 75, 3, 32, 100.0, 'f16', False, 4,
     [0, 448], [0, 75], (20, 40, 8)),
    # ③ 判题 c8 画像：fp16 · D2 · `bx==1 ∧ by>1` 的 ptr_y（`qa=8` 外扩 ⇒ 每核 nq 差 1）
    ('v2068-c8-m256-k17-f16-byn3', 1024, 256, 2, 17, 100.0, 'f16', False, 4,
     [0, 1024], [0, 85, 170, 256], (20, 40)),
    # ④ `kk8 != kk` ∧ D3 ∧ rem=4：k=17 ⇒ kk8=24（`oPK32`/`oMKP` 支，含逐点裁剪写）
    ('v2068-k17-d3-m64', 1024, 64, 3, 17, 100.0, 'f32', False, 4,
     [0, 1024], [0, 64], (20, 40)),
    # ⑤ **多批**：as=2048（n=2048）⇒ Tb=2 ⇒ m=8 拆成 4 批（每批 2 槽，跨批覆写 `tmpB`）
    ('v2068-k25-n2048-m8', 2048, 8, 3, 25, 100.0, 'f32', False, 4,
     [0, 2048], [0, 8], (1, 20)),
    # ⑥ **`rem = 1` 尾批**：m=5 ⇒ 第 1 批 rem=4、第 2 批 rem=1（走 `batchMask == false` 支）
    ('v2068-k32-m5-n448-rem1', 448, 5, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 5], (1,)),
    # ⑦ `ignSame=1`（`n == m`）：整批 2 道 `PIPE_ALL`，毒化 lane 序号必须带 `q0`
    ('v2068-ign-m256-k32', 256, 256, 2, 32, 100.0, 'f32', True, 4,
     [0, 256], [0, 256], (20, 40)),
    # ⑧ 稀疏 `r=6`（命中 ≪ K）：压实结果只有前几槽非空，尾部 `-1` 必须还在
    ('v2068-sparse-r6-m64', 448, 64, 2, 32, 6.0, 'f32', False, 400,
     [0, 448], [0, 64], (20,)),
    # ⑨ 上下界：n=64（`tvN >= 64` 贴底，as=256 ⇒ Tb=4）与 n=2048（as=2048 ⇒ Tb=2）
    ('v2068-n64-m32-k32', 64, 32, 2, 32, 100.0, 'f32', False, 4,
     [0, 64], [0, 32], (20,)),
    # ⑩ 稠密（`r=100` ⇒ 每查询命中≈全点）：`GatherMask` 写外延 `selv` 顶到 `nvu=448 >> kk8=32`，
    #    这正是"不能直接压到 `cS` 行"的证据（写外延必须由 `tmpB` 的 `as` 槽接住）
    ('v2068-dense-r100-m128', 448, 128, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 128], (20,)),
    # ⑪ 对照：`r = 0` ⇒ `!(a.r > 0)` 闸，**必须 decline**，且 T 仍逐字节 == REF
    ('v2068-ctrl-r0-m64', 448, 64, 2, 32, 0.0, 'f32', False, 4,
     [0, 448], [0, 64], (20,)),
    # ⑫ 对照：k=64 ⇒ kk8=64、bn=1 时 nq=m=64 > 16 ⇒ **必须 decline**（`oO0I/oPK32` 越界保护）
    ('v2068-ctrl-capblock-m64-k64', 1024, 64, 2, 64, 100.0, 'f32', False, 4,
     [0, 1024], [0, 64], (1,)),
]
'''

EXPECT_NEW = '''
#   `hit` 的**预期**（1 = T 列每个有效核都进；0 = 必须 decline 的对照组）
EXPECT = {
    # `a.r > 0` 闸 ⇒ 整段 `(-1,-1)`，必须 decline 后仍与 REF 逐字节同
    'v2068-ctrl-r0-m64': 0,
    # `nq = 64 > 16`（`kk8 == kk` 支的父包容量闸）⇒ 必须 decline，否则 `oO0I/oPK32` 越界写
    'v2068-ctrl-capblock-m64-k64': 0,
}
'''

EXPECT_ANCHOR = '''#   `hit` 的**预期**（1 = T 列每个有效核都进；0 = 必须 decline 的对照组）
EXPECT = {
    # `tot8 = 64*64 = 4096 > 2048` ⇒ 新闸必须挡住（否则 `oO0I/oPK32` 越界写）
    'v2064-capblock-m512-k64': 0,
    # `a.r > 0` 闸 ⇒ 整段 `(-1,-1)`，必须 decline 后仍与 REF 逐字节同
    'v2064-r0-m512-k17': 0,
    # ⚠️ c7 画像这条 **m=75 ∧ k=17 ⇒ m*k = 1275，`1275 % 8 = 3`** ⇒ 入口快路的
    #   `(m*k) % 8 == 0`（o1 行首 64 B 接缝）不成立 ⇒ 整核 decline。这是**既有**约束，
    #   与 cap 无关（`cap=20` 时代同样 decline）⇒ 用它当"新闸没放宽语义"的对照。
    'v2064-c7-m75-k17-d3-f16': 0,
}
'''


def rep(txt, old, new):
    n = txt.count(old)
    if n != 1:
        raise SystemExit('替换点命中 %d 次（要求 1）: %r' % (n, old[:70]))
    return txt.replace(old, new)


def main():
    txt = io.open(SRC, encoding='utf-8').read()

    # ---- ① 头部 docstring 整块替换（`"""` 到第二个 `"""`）----
    i = txt.index('"""')
    j = txt.index('"""', i + 3) + 3
    txt = txt[:i] + HEADER + txt[j:]

    # ---- ② 包名 / 编年史标签 ----
    txt = rep(txt, "NEW = 'v2064-us4-bd8-cap2k'", "NEW = 'v2068-us4-fast'")
    txt = rep(txt, "'[v2064-us4-bd8-cap2k] µs 四格 `cap 20 → 8`：三列对拍 + 入口路真执行插桩'",
                   "'[v2068-us4-fast] `RadiusSmallDirect` 三段流水：三列对拍 + 入口路真执行插桩'")
    txt = rep(txt, "for tag, p in (('B=v2058', KOLD), ('T=v2064', KNEW)):",
                   "for tag, p in (('B=v2058', KOLD), ('T=v2068', KNEW)):")
    txt = rep(txt, "'== 三列对拍（REF = 标量链 / B = v2058 / T = v2064；B/T 都走入口快路 entryFull=true）=='",
                   "'== 三列对拍（REF = 标量链 / B = v2058 / T = v2068；B/T 都走入口快路 entryFull=true）=='")
    txt = rep(txt, "'== bn=8 执行证据（T = v2064；B = v2058 同一驱动同一用例）=='",
                   "'== 执行证据（T = v2068；B = v2058 同一驱动同一用例）=='")

    # ---- ③ 两道容量闸回到父包口径（v2068 = cap 20 不动）----
    txt = rep(txt, "ok = 1 if ((ze % 8 == 0) and (maxNq * kk8 <= 2048) and nq * kk8 <= 2048) else 0",
                   "ok = 1 if ((ze % 8 == 0) and (maxNq * kk8 <= 1024) and nq * kk8 <= 1024) else 0")
    txt = rep(txt, "ok = 1 if (nq <= 64 and nq * k <= 2048) else 0",
                   "ok = 1 if (nq <= 16 and nq * k <= 1024) else 0")
    txt = rep(txt, """              const bool capOK = kAli ? (((ze & 7LL) == 0LL) && (maxNq * kp0 <= 2048LL))
                                      : ((w1 - w0) <= 64LL && (w1 - w0) * c.K <= 2048LL);""",
                   """              const bool capOK = kAli ? (((ze & 7LL) == 0LL) && (maxNq * kp0 <= 1024LL))
                                      : ((w1 - w0) <= 16LL && (w1 - w0) * c.K <= 1024LL);""")

    # ---- ④ 用例矩阵 + 期望表（**先**换 EXPECT，再切 US4A，因为 US4A 的终点正是 EXPECT 的头）----
    txt = rep(txt, EXPECT_ANCHOR, EXPECT_NEW.lstrip('\n'))
    a = txt.index('US4A = [')
    b = txt.index('#   `hit` 的**预期**')
    txt = txt[:a] + US4A + '\n' + txt[b:]

    # ---- ⑤ "每个有效核都必须进" 的判据：只对 `bn <= m`（每核非空）的 ({用例}, bn) 生效 ----
    txt = rep(txt, """        if bn == 8 and exp == 1 and pr['T']['decl'] > 0:
            ok = False
            note += ' bn=8 有核 decline(decl=%d)' % pr['T']['decl']
        if bn == 8 and exp == 1 and pr['T']['hit'] != bn:
            ok = False
            note += ' bn=8 进臂核数 %d != bn %d' % (pr['T']['hit'], bn)""",
                   """        allcore = (exp == 1) and ((name, bn) in wmap)
        ncore = wmap[(name, bn)]['cores'] if ((name, bn) in wmap) else bn
        nblk = min(int(wmap[(name, bn)]['m']), bn) if ((name, bn) in wmap) else bn
        if allcore and pr['T']['decl'] != nblk - ncore:
            ok = False
            note += ' bn=%d 空核 %d != 启动块 %d-有效核 %d' % (bn, pr['T']['decl'], nblk, ncore)
        if allcore and pr['T']['hit'] != ncore:
            ok = False
            note += ' bn=%d 进臂核数 %d != 有效核 %d' % (bn, pr['T']['hit'], ncore)""")
    txt = rep(txt, """        if exp is not None and bn == 8:
            hit_rows.append((name, bn, pr['T']['hit'], pr['B']['hit'], pr['T']['bat'],
                             pr['T']['totsum']))""",
                   """        if exp is not None:
            hit_rows.append((name, bn, pr['T']['hit'], pr['B']['hit'], pr['T']['bat'],
                             pr['T']['totsum']))""")

    # ---- ⑥ 探针类型名（只影响本机 stderr 标签，与判据无关）----
    txt = rep(txt, 'g_v2064probe', 'g_v2068probe')
    txt = rep(txt, "'// 自动生成，勿手改（build/v2064_gate/gate_v2064.py）  col=%s  pkg=%s' % (col, col),",
                   "'// 自动生成，勿手改（build/v2068_gate/gate_v2068.py）  col=%s  pkg=%s' % (col, col),")
    txt = rep(txt, 'struct V2064Probe', 'struct V2068Probe')
    txt = rep(txt, '~V2064Probe()', '~V2068Probe()')

    # ---- ⑦ 尾部注 ----
    txt = rep(txt, """    print('  注：本机无 NPU/CANN ⇒ 只证语义与执行次数；`t0(8) ≈ 4.116 µs` 是'
          '`t0(1)=3.547 / t0(20)=5.090` 的线性外推 [UNVERIFIED]。')""",
                   """    print('  注：本机无 NPU/CANN ⇒ 只证语义与执行次数；任何 µs/收益一律 [UNVERIFIED]。')""")

    # ---- ⑦ 断言：正文里不许有 v2064 残留（头部的"由谁生成"一行除外）----
    body = txt[txt.index('"""', txt.index('"""') + 3) + 3:]
    for bad_tok in ('v2064', 'bd8', 'cap2k'):
        if bad_tok in body:
            k = body.index(bad_tok)
            raise SystemExit('生成结果里残留 %r: %r' % (bad_tok, body[k - 80:k + 40]))

    with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('生成 %s  %d B  %d 行' % (os.path.basename(DST), len(txt.encode('utf-8')),
                                    txt.count('\n') + 1))


main()
