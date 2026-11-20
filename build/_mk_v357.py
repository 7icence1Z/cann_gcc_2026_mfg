# -*- coding: utf-8 -*-
"""生成 `ops/radius/v357-boxskip`：v355（第 152 炮 **8/8 Pass**）**只加一件东西** —— 块 AABB 预筛。

唯一变量：进入逐块扫描之前，先用「本块的坐标包围盒」判掉那些**绝不可能命中**的 (查询, 块) 对。

为什么是它（第 152 炮的读数直接指出来）：
  c3 2042.967 → 154.366（**13.2×**）、c6 9675.800 → 840.550（**11.5×**），
  但 c4 12646.850 → 3747.419（3.4×）、c5 10340.127 → 2597.797（4.0×）——**越大的格子收益越小**。
  成本模型：稠密扫 = 每查询每块 9 条向量指令 × 2048 lane（≈0.109 cycle/元素，已贴在向量单元峰值上），
  总成本 ∝ M·n；而 `remain` 只在该查询**凑满 K** 时才落下去 ⇒ 成本由「命中数不足 K 的稀疏查询」支配，
  它们必须把 n 个点整扫一遍。**除非按块判掉。**
  块 AABB 是**精确**的（块的坐标包围盒），球与盒不相交 ⇒ 该块一个点都不在半径内 ⇒ 跳过与不跳过**逐位等价**，
  不漏任何命中、不改扫描序（`K` 的「按扫描序取前 K」不受影响）。

成本/收益（只在划算时启用，见 `useBox`）：
  预算表代价 = `DD·n` 次标量读（每核一次，≈8 cycle/点）；
  收益 = 被跳过的 (查询,块) 对数 × `0.109·NB` cycle。
  比值 ≈ `73·DD / M_core` ⇒ 门控 `M_core = qs1-qs0 >= 700`（D=3 时预开销 ≤ 31% 主开销，跳过率 >0.31 即净赚）。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v355-mkword-novec')
DST = os.path.join(ROOT, 'ops', 'radius', 'v357-boxskip')

FILES = ['op_host/radius.cpp', 'op_host/CMakeLists.txt',
         'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/CMakeLists.txt',
         'CMakeLists.txt', 'README.md']

if os.path.isdir(DST):
    shutil.rmtree(DST)
for rel in FILES:
    s = os.path.join(SRC, rel)
    d = os.path.join(DST, rel)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(s, d)

KP = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(KP, encoding='utf-8', newline='').read()
assert '\r' not in t


def sub(old, new, tag):
    global t
    assert t.count(old) == 1, '%s: count=%d' % (tag, t.count(old))
    t = t.replace(old, new, 1)


# ---- ① UB 槽位：在最后追加包围盒表（不动任何既有槽的地址）----
A1 = """    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
"""
B1 = """    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    // [v357] 块坐标包围盒表：块 b 的盒 = [min0,min1,(min2),max0,max1,(max2)]，**追加在最后**
    //   ⇒ 既有槽的地址一个字节都不动（AGENTS §5.5：动布局会一次性改变所有 shape 的读数）。
    //   BXNB 必须 >= ceil(n/NB)：n ≤ 1e6、NB = 2048 ⇒ ≤ 489 块，取 512。
    const uint32_t oBOX = cur; cur = ((cur + (uint32_t)(BXN * BXD * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
    const int64_t  nbTot  = (n + NB - 1) / NB;
    // 启用条件（不启用 = 与 v355 逐字节同行为）：
    //   块数够多才有得跳；查询数够多才摊得平预算表；块数超表则直接关（宁可慢，不越界）。
    const bool     useBox = (nbTot >= 2) && (nbTot <= (int64_t)BXN) && ((qs1 - qs0) >= 700);
"""
sub(A1, B1, 'layout')

# ---- ② 常量 ----
A2 = """    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
"""
B2 = """    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    constexpr uint32_t BXN = 512u;                    // 包围盒表容量（块）
    constexpr uint32_t BXD = (DD == 3) ? 6u : 4u;     // 每块存几维（min/max 交错）
"""
sub(A2, B2, 'consts')

# ---- ③ 张量声明 ----
A3 = """    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
"""
B3 = """    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);
    LocalTensor<float>    boxf(TPosition::VECCALC, oBOX, (uint32_t)(BXN * BXD));
"""
sub(A3, B3, 'tensor')

# ---- ④ 预算表 + 保守阈值（放在索引表建好之后、查询轮之前）----
A4 = """    PipeBarrier<PIPE_ALL>();

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
"""
B4 = """    PipeBarrier<PIPE_ALL>();

    // ---- [v357] 块包围盒预算表：每核一次，只用到第 144 炮 8/8 验过的形态
    //      （DataCopy + Duplicate + Gather + 标量 GetValue/SetValue）----
    //   跳过判据要**保守**：盒是按块算的精确 min/max，判据再用 rtest = max(r², r·r)·1.004 + 1e-20，
    //   放宽 0.4% 是为了吃掉 fp32 舍入 —— **宁可少跳，绝不漏真命中**。
    float rmax = a.r;
    if (a.r2 > rmax) { rmax = a.r2; }
    const float rmx2  = (a.r2 > (rmax * rmax)) ? a.r2 : (rmax * rmax);
    const float rtest = rmx2 * 1.004f + 1.0e-20f;
    if (useBox) {
        for (int64_t b = 0; b < nbTot; ++b) {
            const int64_t  s0q = b * NB;
            const int64_t  vd  = ((n - s0q) < NB) ? (n - s0q) : NB;
            const uint32_t nf8b = (uint32_t)(((vd * DD) + 7) & ~((int64_t)7));
            DataCopy(raw, gx[(uint32_t)(s0q * DD)], nf8b);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Duplicate(c0, GRID_FAR, (uint32_t)NB);
            Duplicate(c1, GRID_FAR, (uint32_t)NB);
            if (DD == 3) { Duplicate(c2, GRID_FAR, (uint32_t)NB); }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, ix, 0u, (uint32_t)vd);
            Gather(c1, raw, ix, 4u, (uint32_t)vd);
            if (DD == 3) { Gather(c2, raw, ix, 8u, (uint32_t)vd); }
            PipeBarrier<PIPE_ALL>();
            float m0 = c0.GetValue(0u); float M0 = m0;
            float m1 = c1.GetValue(0u); float M1 = m1;
            float m2 = 0.0f; float M2 = 0.0f;
            if (DD == 3) { m2 = c2.GetValue(0u); M2 = m2; }
            for (int64_t e = 1; e < vd; ++e) {
                const float v0 = c0.GetValue((uint32_t)e);
                const float v1 = c1.GetValue((uint32_t)e);
                if (v0 < m0) { m0 = v0; } else if (v0 > M0) { M0 = v0; }
                if (v1 < m1) { m1 = v1; } else if (v1 > M1) { M1 = v1; }
                if (DD == 3) {
                    const float v2 = c2.GetValue((uint32_t)e);
                    if (v2 < m2) { m2 = v2; } else if (v2 > M2) { M2 = v2; }
                }
            }
            const uint32_t ob = (uint32_t)(b * (int64_t)BXD);
            boxf.SetValue(ob + 0u, m0);
            boxf.SetValue(ob + 1u, m1);
            boxf.SetValue(ob + 2u, M0);
            boxf.SetValue(ob + 3u, M1);
            if (DD == 3) {
                boxf.SetValue(ob + 4u, m2);
                boxf.SetValue(ob + 5u, M2);
            }
        }
        PipeBarrier<PIPE_ALL>();
    }

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
"""
sub(A4, B4, 'prepass')

# ---- ⑤ 逐块把盒读进标量（每块每轮 4~6 次，可忽略）----
A5 = """            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
            for (int64_t q = 0; q < nq; ++q) {
"""
B5 = """            float bm0 = 0.0f; float bx0 = 0.0f;
            float bm1 = 0.0f; float bx1 = 0.0f;
            float bm2 = 0.0f; float bx2 = 0.0f;
            if (useBox) {
                const uint32_t ob = (uint32_t)((nbase / NB) * (int64_t)BXD);
                bm0 = boxf.GetValue(ob + 0u);
                bm1 = boxf.GetValue(ob + 1u);
                bx0 = boxf.GetValue(ob + 2u);
                bx1 = boxf.GetValue(ob + 3u);
                if (DD == 3) { bm2 = boxf.GetValue(ob + 4u); bx2 = boxf.GetValue(ob + 5u); }
            }

            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
            for (int64_t q = 0; q < nq; ++q) {
"""
sub(A5, B5, 'hoist')

# ---- ⑥ 跳过判据：球心到块的**盒距离** > 半径 ⇒ 该块对本查询零命中 ----
A6 = """                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;
"""
B6 = """                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;

                // [v357] 块 AABB 预筛：盒是块内点集的精确包围盒 ⇒ 盒距离 > r ⇒ 本块零命中，
                //   跳过与不跳过**逐位等价**（不改扫描序，`K` 的"按扫描序取前 K"不受影响）。
                if (useBox) {
                    float d2b = 0.0f;
                    if (yy0 < bm0) { const float t0 = bm0 - yy0; d2b += t0 * t0; }
                    else if (yy0 > bx0) { const float t0 = yy0 - bx0; d2b += t0 * t0; }
                    if (yy1 < bm1) { const float t1 = bm1 - yy1; d2b += t1 * t1; }
                    else if (yy1 > bx1) { const float t1 = yy1 - bx1; d2b += t1 * t1; }
                    if (DD == 3) {
                        if (yy2 < bm2) { const float t2 = bm2 - yy2; d2b += t2 * t2; }
                        else if (yy2 > bx2) { const float t2 = yy2 - bx2; d2b += t2 * t2; }
                    }
                    if (d2b > rtest) { continue; }
                }
"""
sub(A6, B6, 'skiptest')

ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, ctrl[:8]
io.open(KP, 'w', encoding='utf-8', newline='\n').write(t)

raw = io.open(KP, 'rb').read()
md5 = hashlib.md5(raw).hexdigest().upper()
print('kernel %d B / %d 行 / md5 %s' % (len(raw), raw.count(b'\n'), md5))
print('CRLF =', raw.count(b'\r\n'))
for f in ('PRINTF', 'getenv'):
    assert f not in t, f

NOTES = """# v357-boxskip —— 稠密扫加「块 AABB 预筛」

> 上游 = 第 152 炮 `v355-mkword-novec`（真机 **8/8 Pass**，sid `6aff85a785ad43bbe059eb49`）。
> 本包**只加一件东西**：进逐块扫描前先判「这块离查询太远 ⇒ 一个点都不可能命中」。

## §1 为什么是这一刀（第 152 炮自己的读数指出来的）

| 用例 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|
| 第 144 炮 µs | 2042.967 | 12646.850 | 10340.127 | 9675.800 |
| 第 152 炮 µs | **154.366** | **3747.419** | **2597.797** | **840.550** |
| 提速 | **13.2×** | 3.4× | 4.0× | 11.5× |

稠密扫的成本 ∝ `M·n`：每查询每块 9 条向量指令 × 2048 lane ≈ **0.109 cycle/元素**，已经贴在向量单元峰值上
（再想靠"少几条指令"拿 2 倍是不存在的）。而 `remain > 0` 这个循环条件只在**该查询凑满 K** 时才落下
⇒ 成本由「命中数不足 K 的稀疏查询」支配：它们必须把 n 个点整扫一遍。**唯一的出路是判掉无关的块。**
块 AABB 是**精确**包围盒 ⇒ 盒距离 > r 时该块零命中，跳过与不跳过**逐位等价**（扫描序不变，
`K` 的"按扫描序取前 K"不受影响）。

## §2 做什么（唯一变量）

1. UB 末尾**追加**一张包围盒表（`BXN=512` 块 × `BXD=4/6`），既有槽地址一个字节不动；
2. 每核一次预算：逐块 `DataCopy + Duplicate + Gather` 载入平面，标量求 min/max 存表；
3. 每块把 4~6 个盒标量读进寄存器（每块一次）；
4. 逐查询先算**球心到盒的距离平方**，`> rtest` 就 `continue`（跳过 9 条向量指令 + 掩码字扫）。

保守性：`rtest = max(a.r2, r·r) × 1.004 + 1e-20` —— 放宽 0.4% 吃掉 fp32 舍入，**宁可少跳，绝不漏真命中**。

## §3 门控（不启用时与 v355 逐字节同行为）

`useBox = (nbTot >= 2) && (nbTot <= 512) && ((qs1 - qs0) >= 700)`

预算表代价 = `DD·n` 次标量读 ≈ `8·DD·n` cycle/核；收益 = 跳过的 (查询,块) 对 × `0.109·NB` cycle。
比值 ≈ `73·DD / M_core` ⇒ `M_core >= 700` 时，D=3 的预开销 ≤ 31% 主开销，跳过率 > 0.31 即净赚。
块数超表或查询太少 ⇒ 自动关掉，**不赌**。

## §4 预期 / 读法

| 读数 | 判决 |
|---|---|
| c3–c6 **全部 Pass** 且 c4/c5 明显下降 | 预筛有效，按 `t/tbest` 逐格对账 |
| c3–c6 Pass 但 c4/c5 不动 | `M_core < 700` 或数据空间上不散（盒几乎都相交）⇒ 判据无油水，改打"盒再分层"或换算法族 |
| 任一格 **WA** | 预筛漏了真命中（保守性破了）⇒ 立刻 `rtest` 加倍重发，别改别的 |
| 任一格 **507035** | 预算表段落引入了新的违例形态（`DataCopy` 在 `raw` 上重复用 + `PipeBarrier<PIPE_ALL>`）⇒ 先把预算表挪进主块循环里再发 |

**读法纪律**：只认 `precision == 1.0`；c1/c2/c7/c8 本包**构造性 no-op**（它们不进 `RadiusGridScan`），
必须留在 46.0 / 14.6 / 62.7 / 17.5 µs 附近，漂 > ±10% 则归因失效（先同字节重发量噪声）。
逐格报 `t/tbest` 绝对变化。

## §5 门禁

4 个可上传文件；全 LF；无 `PRINTF`/`getenv`；`workspace_bytes = 0` 未动。
`RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim 的 S1–S6 **看不到向量段**，
必须另跑 `build/_syn342.py`（真机头替身）证明它编得过；**编过 ≠ 跑过**。

kernel md5 `__MD5__`，`__BYTES__` B。
"""
NOTES = NOTES.replace('__MD5__', md5).replace('__BYTES__', str(len(raw)))
io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES %d B' % os.path.getsize(os.path.join(DST, 'NOTES.md')))
print('OK')
