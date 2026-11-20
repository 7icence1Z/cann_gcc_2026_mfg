# -*- coding: utf-8 -*-
"""生成 v363-wrapvec：给**多批**（a.seg）fp32 格加一条逐查询向量臂。

唯一变量：`RadiusRunRange` 里新增一条路由
  `if (!FP16 && a.seg && a.n >= WV_MIN) { RadiusWrapScanVec<DD>(...); return; }`
其余所有格（含 !seg 的全部格、fp16 的全部格）逐字节不动。

新臂的语义目标 = `RadiusScanQuery<DD,false>`（probe=false 分支）**逐槽同序**：
  pass0 = [xb, p0end)、pass1 = [0, p1end)；bhead ⇒ (xbe, n)，!bhead ⇒ (n, xb)；
  段内 j 严格升序、攒满 k 即停、ignSame 逐槽跳过、空槽 (-1,-1)。
复刻手段：两段区间 + 每段按 1024 点块升序 + 块内掩码字（v355 真机 8/8 证过的 LSB-first 展开）
+ `g ∈ [lo, hi)` 过滤（把"段外但同块"的命中剔掉，顺序因此与标量路径完全一致）。

用法：python -B build/_mk_v363.py [基线包名]     默认 v360-lown
"""
import io
import os
import sys
import shutil
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = sys.argv[1] if len(sys.argv) > 1 else 'v360-lown'
DST = 'v363-wrapvec'

SRC = os.path.join(OPS, BASE)
OUT = os.path.join(OPS, DST)
assert os.path.isdir(SRC), 'base package missing: ' + SRC

FILES = [
    'CMakeLists.txt',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]

if os.path.isdir(OUT):
    shutil.rmtree(OUT)
for rel in FILES:
    s = os.path.join(SRC, rel.replace('/', os.sep))
    d = os.path.join(OUT, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(s, d)
for rel in ('NOTES.md', 'README.md'):
    shutil.copyfile(os.path.join(SRC, rel), os.path.join(OUT, rel))
print('copied %d files from %s' % (len(FILES) + 2, BASE))

KP = os.path.join(OUT, 'op_kernel', 'radius.cpp')
t = io.open(KP, encoding='utf-8', newline='').read()
assert '\r' not in t


def rep(old, new, cnt=1):
    global t
    c = t.count(old)
    assert c == cnt, 'anchor count %d (expect %d): %r' % (c, cnt, old[:70])
    t = t.replace(old, new)


# ---------------- A. 新臂函数体（插在向量段内、RadiusRunRange 之前） ----------------
NEWFN = u'''// ================= [v363] 多批（a.seg）逐查询向量化环绕扫描 =================
// 为什么是这条轴（不是猜）：c2/c8 是全场最烂的两格（t/tbest 3.58 / 3.39），它们走的是
//   `RadiusScanQuery` 的**纯标量**逐点路径（每点 3 次 GM 读 + 4 条浮点 + 写端判断 ≈ 15–40 cycle），
//   而稠密臂的向量路径是 **0.156 cycle/元素**（9–10 条向量指令 ÷ 64 lane）—— 差两个数量级。
//   这两格从第 137 炮起**从没被任何向量改动碰过**（都被 `!a.seg` 挡在门外）。
// 语义等价（不是近似）：本函数逐段复刻 `RadiusScanQuery<DD,false>` 的 probe=false 分支：
//   两段上界 p0end = bhead ? xbe : xe、p1end = bhead ? n : xb（**逐字照抄 L276/L277**）；
//   段内 j 严格升序、攒满 k 即停、`ignore_same_index` 在取出时逐槽跳过、空槽 (-1,-1)。
//   复刻手段 = 「段区间 + 每段按 1024 点块升序 + 块内掩码字升序」+ `g ∈ [lo, hi)` 过滤：
//   块起点下对齐到 1024 只会多算几个段外点，它们在取出时被 lo/hi 剔掉 ⇒ **写入次序与标量路径逐槽相同**。
//   掩码位序 = LSB-first（`V352_LSB` 默认值），这是第 152 炮真机 8/8 跑过的形态。
constexpr int64_t WV_NB  = 1024;   // 每块点数（64 的整数倍；`CompareScalar` 的 count 要 64 对齐）
constexpr int64_t WV_MIN = 256;    // 进臂下限（更短的数组搬块固定开销不划算，留给标量路径）

template <int DD>
__aicore__ inline void RadiusWrapScanVec(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    const uint32_t NB = (uint32_t)WV_NB;

    // ---- UB 静态布局（起点 64 元素 = 256 B 对齐）----
    uint32_t cur = 0u;
    const uint32_t LV_MK = (uint32_t)((((NB / 8u) + 32u) + 31u) / 32u * 32u);   // 掩码字节数（32 B 取整）
    const uint32_t oMK  = cur; cur = ((cur + LV_MK + 63u) & ~63u);
    const uint32_t oC0  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC1  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC2  = cur; cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oD2  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oTT  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NB * DD * 4) + 63u) & ~63u);
    // 合计（DD=3）：37120 B ⇒ 远低于 188 KB 静态闸，无需运行时判预算。

    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,  NB);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,  NB);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,  (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  NB);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  NB);
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, NB);
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));

    // 字节偏移表（`Gather` 的 srcOffset 是字节域）：与稠密臂同形态、同 uint32 类型。
    for (uint32_t e = 0; e < NB; ++e) { ix.SetValue(e, e * (uint32_t)(DD * 4)); }
    PipeBarrier<PIPE_ALL>();

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);

    int64_t b = 0;
    if (a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= qs0) { lo = mid; } else { hi = mid - 1; }
        }
        b = lo;
    }
    for (int64_t i = qs0; i < qs1; ++i) {
        while ((b + 1) < a.by && a.py[b + 1] <= i) { ++b; }
        const int64_t xe = n;
        int64_t xb = 0;
        int64_t xbe = 0;
        if (b < a.bx) {
            xb = a.px[b];
            xbe = a.px[b + 1];
        } else {
            // 与 RadiusRunRange 的越界查询分支**逐字相同**（b >= bx 只有 by > bx 时可达）
            b = a.bx - 1;
            xb = a.px[b];
            xbe = a.px[b + 1];
        }
        __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
        const float yy0 = yf[0];
        const float yy1 = yf[1];
        const float yy2 = (DD == 3) ? yf[2] : 0.0f;

        int64_t cnt = 0;
        if (canScan) {
            const int64_t p0end = a.bhead ? xbe : xe;
            const int64_t p1end = a.bhead ? n : xb;
            for (int64_t s = 0; s < 2 && cnt < kk; ++s) {
                const int64_t lo = (s == 0) ? xb : 0;
                const int64_t hi = (s == 0) ? p0end : p1end;
                if (hi <= lo) { continue; }
                for (int64_t nbase = (lo / WV_NB) * WV_NB; nbase < hi && cnt < kk; nbase += WV_NB) {
                    const int64_t valid = ((n - nbase) < WV_NB) ? (n - nbase) : WV_NB;
                    const uint32_t nvu = (uint32_t)valid;
                    const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
                    const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));
                    DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
                    SetFlag<HardEvent::MTE2_V>(0);
                    WaitFlag<HardEvent::MTE2_V>(0);
                    Duplicate(c0, GRID_FAR, NB);
                    Duplicate(c1, GRID_FAR, NB);
                    if (DD == 3) { Duplicate(c2, GRID_FAR, NB); }
                    PipeBarrier<PIPE_V>();
                    Gather(c0, raw, ix, 0u, nvu);
                    Gather(c1, raw, ix, 4u, nvu);
                    if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
                    PipeBarrier<PIPE_V>();
                    // d2 的累加次序与标量 oracle、与稠密臂**逐位相同**
                    Adds(d2, c0, -yy0, al);
                    Mul(d2, d2, d2, al);
                    Adds(tt, c1, -yy1, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                    if (DD == 3) {
                        Adds(tt, c2, -yy2, al);
                        Mul(tt, tt, tt, al);
                        Add(d2, d2, tt, al);
                    }
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
                    PipeBarrier<PIPE_ALL>();   // V(CompareScalar) 写完 → 标量读掩码（v355 同位同形态）
                    LocalTensor<uint32_t> mk32w = mk8.ReinterpretCast<uint32_t>();
                    const int64_t nw = (int64_t)((nvu + 31u) / 32u);
                    for (int64_t w = 0; w < nw && cnt < kk; ++w) {
                        uint32_t bits = mk32w.GetValue((uint32_t)w);
                        if (bits == 0u) { continue; }
                        int64_t bb = 0;
                        while (bits != 0u && cnt < kk) {
                            if ((bits & 1u) != 0u) {
                                const int64_t g = nbase + w * 32 + bb;
                                if (g >= lo && g < hi && !(a.ignSame && g == i)) {
                                    RadiusPut(a.o0, a.o1, i * kk + cnt, i, g, a0, b0, a1, b1);
                                    ++cnt;
                                }
                            }
                            bits >>= 1; ++bb;
                        }
                    }
                    PipeBarrier<PIPE_V>();
                    SetFlag<HardEvent::V_MTE2>(1);
                    WaitFlag<HardEvent::V_MTE2>(1);
                }
            }
        }
        // 空槽收尾：(-1,-1)（与标量路径 radius_done 之后逐字相同）
        for (int64_t c = cnt; c < kk; ++c) {
            RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
        }
    }
}

'''

rep(u"#endif  // RADIUS_HAVE_VEC\n\n// 一个核负责的查询区间", NEWFN + u"#endif  // RADIUS_HAVE_VEC\n\n// 一个核负责的查询区间")

# ---------------- B. 路由（紧跟在 fp16 单批臂之后） ----------------
DISP = u'''        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
'''
DISP_NEW = DISP + u'''    // [v363] fp32 **多批**（a.seg）⇒ 逐查询向量臂。c2/c8 的 t/tbest 3.58/3.39 是全场最烂，
    //   它们一直走纯标量逐点路径（~15–40 cycle/点），而向量路径是 0.156 cycle/元素。
    //   等价性前提：① 两段上界与标量路径逐字相同（p0end/p1end）；② 段内写序 = 块升序 ++ 掩码字升序，
    //   段外命中由 `g ∈ [lo,hi)` 剔除；③ yi/ignSame/截断/空槽全部原样。
    if (!FP16 && a.seg && a.n >= WV_MIN) {   // [v363] 多批向量臂
        RadiusWrapScanVec<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
'''
rep(DISP, DISP_NEW)

# ---------------- 体检 ----------------
bad = [(i + 1, c) for i, c in enumerate(t) if ord(c) < 0x20 and c not in '\n\t']
assert not bad, 'control chars: %r' % bad[:5]
for w in ('PRINTF', 'getenv'):
    assert w not in t, 'banned word: ' + w
assert t.count('RadiusWrapScanVec') == 2, t.count('RadiusWrapScanVec')

data = t.encode('utf-8')
io.open(KP, 'wb').write(data)
print('kernel %d B  %d lines  md5 %s' % (len(data), t.count('\n'), hashlib.md5(data).hexdigest().upper()))

# ---------------- NOTES ----------------
NOTES = u'''# v363-wrapvec —— 第 156 炮：给**多批**（a.seg）fp32 加一条逐查询向量臂

## §1 血统与唯一变量

* 血统：`@BASE@`（逐字节拷贝 9 个文件，只改 `op_kernel/radius.cpp`）。
* **唯一变量**：`RadiusRunRange` 里新增一条路由
  `if (!FP16 && a.seg && a.n >= WV_MIN) { RadiusWrapScanVec<DD>(...); return; }`
  以及被它调用的新函数 `RadiusWrapScanVec<DD>`（`WV_NB = 1024`、`WV_MIN = 256`）。
* 其余所有格**逐字节不动**：`!seg` 的全部格（c1/c3–c7 走的是原来的 fp32 稠密臂 / fp16 臂）
  与 fp16 的全部格都不进新臂。

## §2 为什么值得一发

c2/c8 是全场最烂的两格（第 154 炮 `t/tbest` **3.58 / 3.39**），而它们走的是
`RadiusScanQuery` 的**纯标量**逐点路径：每点 3 次 GM 读 + 4 条浮点 + 写端 4 次范围判断 ≈ **15–40 cycle/点**。
稠密臂的向量路径是 **0.156 cycle/元素**（9–10 条向量指令 ÷ 64 lane）—— 差两个数量级。
自第 137 炮起所有向量改动都被 `!a.seg` 挡在门外 ⇒ 这两格**从没被向量化碰过**，
是"平等对待每一格"里唯一还没出过手的一格（另两格 c1/c7 已分别由第 154/155 炮打过）。

## §3 等价性论证（为什么不是近似）

目标 = `RadiusScanQuery<DD,false>` 的 `probe=false` 分支，**逐槽同序**：

1. 两段上界 `p0end = bhead ? xbe : xe`、`p1end = bhead ? n : xb` —— **逐字照抄**原函数 L276/L277；
   本函数按同样的两段顺序扫，第二段从 0 起。
2. 段内块升序（`nbase = (lo/WV_NB)*WV_NB` 起、每次 +WV_NB）+ 块内掩码字升序（32 点/字、字内 LSB-first）
   ⇒ 与标量 `j++` 的访问序**在同段内完全一致**；块起点下对齐多算的段外点由 `g ∈ [lo, hi)` 剔掉。
3. `d2` 的累加次序（`(x0-y0)² + (x1-y1)² [+ (x2-y2)²]`）与标量 `RadiusDist2`、与稠密臂三处**逐位相同**。
4. `ignore_same_index` 在**取出时**逐槽跳过（`g == i`），与第 150 炮起的口径一致。
5. 攒满 `k` 即停（含块内、字内半途停）⇒ 命中集合与次序都与标量路径相同。
6. 空槽统一 `(-1, -1)`，收尾循环与标量路径 `radius_done:` 之后逐字相同。
7. `b` 的推进与越界钳位（`b = a.bx - 1`）**逐字照抄** `RadiusRunRange`。
8. `probe`：与既有两条向量臂同口径（真机 `probe` 恒 false；`!seg` 的两条臂也不看它）。

掩码位序 LSB-first 是 `V352_LSB` 默认值，第 152 炮（`v355`，真机 8/8 Pass）跑的就是这一形态。

## §4 预期

| 用例 | 第 154 炮 µs | 本发预期 | 依据 |
|---|---|---|---|
| 2（多批） | 19.167 | **6–10** | 标量 `m·n` 全换成 0.156 cycle/元素；固定开销（造表 ~2–3 µs + 每块 DMA/同步）留底 |
| 8（多批） | 17.550 | **6–10** | 同上 |
| 1/3/4/5/6/7 | 38.775 / 92.300 / 1577.260 / 1020.770 / 607.477 / 62.245 | **不动 ±10%** | 构造性不进新臂（`!seg`）⇒ 只受 kernel 体积/布局效应影响 |

## §5 判决表（待真机回填）

| 读数 | 判决 | 下一步 |
|---|---|---|
| 8/8 Pass 且 c2/c8 降 ≥2× | 多批也是"逐点标量"的病 | 把同一臂扩到 fp16 多批 + 把 `WV_MIN` 降到 64 |
| 8/8 Pass 但 c2/c8 不动 | 这两格是固定开销主导（造表/launch） | 砍造表：偏移表按 `min(WV_NB, n)` 建，或走 plane 路 |
| c2/c8 变慢 ≤1.3× | 造表 + 每块同步吃掉了收益 | `WV_NB` 提到 2048（同步次数减半）并砍造表 |
| 任一格 WA | 段序或过滤有漏 | 立刻回退本包，用 `build/_wv_equiv.py` 逐槽对拍定位 |
| 任一格 RE/507035 | 新臂的 UB 形态在真机不成立 | 永久退休本臂，多批归入标量族 |

## §6 附注

* 本地 `_syn342.py` 只证语法（`RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之外，hostsim 不编译向量段）
  ⇒ **"真机编过 ≠ 真机跑过"**，本包必须真机验一次才能下结论。
* 逻辑等价另用 `python -B build/_wv_equiv.py` 逐槽对拍（Python 复刻标量路径与新臂的访问序）。
'''.replace(u'@BASE@', BASE)
dataN = NOTES.replace('\r\n', '\n').encode('utf-8')
io.open(os.path.join(OUT, 'NOTES.md'), 'wb').write(dataN)
print('NOTES %d B' % len(dataN))

RDP = os.path.join(OUT, 'README.md')
rd = io.open(RDP, encoding='utf-8', newline='').read() if os.path.exists(RDP) else u''
banner = (u'> **第 156 炮候选 `v363-wrapvec`**（血统 `' + BASE + u'`）：唯一变量 = 给**多批**（`a.seg`）fp32 格\n'
          u'> 加一条逐查询向量臂（`RadiusWrapScanVec`，1024 点/块、掩码字 LSB-first、`g ∈ [lo,hi)` 过滤），\n'
          u'> 目标是把 c2/c8（`t/tbest` 3.58 / 3.39）的纯标量逐点扫描换成 0.156 cycle/元素。详见 `NOTES.md`。\n\n')
rd = banner + rd.replace(banner, u'')
dataR = rd.replace('\r\n', '\n').encode('utf-8')
io.open(RDP, 'wb').write(dataR)
print('README %d B' % len(dataR))
print('OK 产出: ' + OUT)
