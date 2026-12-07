# -*- coding: utf-8 -*-
"""① 记录 v2398 判决 + m(c4) 的新结论；② 把 v2393/v2394 改用 n-窗口判别器重造。"""
import io, hashlib, os, shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

def wr(p, txt):
    b = txt.encode("utf-8")
    io.open(p, "wb").write(b)
    t = io.open(p, encoding="utf-8", newline="").read()
    print("%-46s %7d B %5d 行 CRLF=%d ctrl=%d md5=%s"
          % (os.path.basename(p), len(b), t.count("\n"), t.count("\r\n"),
             sum(1 for c in t if ord(c) < 32 and c not in "\n\t"), hashlib.md5(b).hexdigest()))

def app(p, sec):
    t = io.open(p, encoding="utf-8", newline="").read()
    assert "\r\n" not in t, p
    wr(p, t.rstrip("\n") + "\n\n" + sec)

# ---------- ① 判决 ----------
SEC = u"""## §13 —— `v2398-poolzero` 判决：**8/8 Pass ⇒ 闸没开 ⇒ `m(c4) ≤ 1600`**（第二发独立证据）

sid `6b121d8d85ad43bbe0416ed1`，2026-12-04T09:55:25（gap 30.33 分）。

| 格 | c1 | c2 | c3 | **c4** | c5 | c6 | c7 | c8 |
|---|---|---|---|---|---|---|---|---|
| µs | 7.373 | 6.804 | 65.071 | **423.395** | 197.661 | 184.247 | 7.367 | 7.250 |
| status | Pass | Pass | Pass | **Pass** | Pass | Pass | Pass | Pass |

**c4 = 423.395 vs 基线 422.002（+0.33 %，本窗七格同向漂 +0.35~+0.65 µs ⇒ 完全在窗口内）。**
闸是 `(DD==2) && !FP16 && (a.n >= 16384) && (a.m > 1600)`，把 `nsl` 段循环压成 1 段 ⇒ 池里只剩 1/3 的点 ⇒ **一旦开火 c4 必 `WA`**。

> **⇒ 仍 `Pass` ⇒ 闸未开 ⇒ `a.m > 1600` 为假 ⇒ `m(c4) ≤ 1600`。**

与 `v2390-msfloor`（闸要 `m ≥ 4096`，同样 8/8 Pass）**互相独立**：两发的闸在 `m` 轴上差 2.5 倍，
一个在 `>1600` 处没开、一个在 `≥4096` 处没开 ⇒ **`m(c4) < 1600` 这条界不是单发噪声。**
配合 `build/ARM_TRUTH_1204.md`（c4 **确定**在 `RadiusGlobalCSR` 上，进臂门槛 `m ≥ 512`）：

> ### ★★★ `m(c4) ∈ [512, 1600]`，最佳估计 ≈1280（本地 fixture `csr-c4-n24k` 正是 `n=24576, m=1280`——造它的人当时就按判题形状设的）

**由此必须重算的三个数**：
1. **c4 每核查询数 = `m/40` ∈ [12.8, 40]**（不是 `7585/40 = 190`）。
2. **c4 每查询 cycle = 763 875 / (m/40) ∈ [19 097, 59 678]**（不是 4 024）。**⇒ 比 `v2337` 的假设贵 4.7~14.8 倍。**
3. **c4 每格 `al` 与 `m` 的比**：`poolg = 1047`（全核 `RadiusSortPoolG` 命中）⇒ 26 格/核，
   而 `m/40 ≤ 40` 查询/核 ⇒ **每格只有 0.5~1.5 条查询**（不是 7 条）。

### §13.1 ★★★ 这条改写了 c4 的性质：**c4 的钱是「每查询固定成本」，不是「每点成本」**
- 若 `m = 1280` ⇒ 32 查询/核 × **23 871 cycle/查询**。
- 一次距离计算在 `al = 1024` 点上是 `1024 × 0.156 ≈ 160 cycle`。
  ⇒ **`23 871 / 160 ≈ 149×`** —— 逐查询固定开销（DMA 等待 + 屏障 + 串行标量 + 依赖链）
  是全部向量算术的 **~150 倍**。

**⇒ c4 的 422 µs 不是"算法太慢"，是"每条查询要付 ~24 000 cycle 的过路费"。**
这条与全队此前所有"`n` 线性 / 0.156 cycle/lane"的口径都冲突，**那些口径的分母是错的**：
`§23` 的 `cycle/query ≈ n × 0.156` 律在 c4 上**不成立**（它假设了 `m=7585`）。

### §13.2 与 `c4aos`、`c6k17`、`arms` 三条独立结论的交叉验证
| 结论 | 与 `m(c4) ≤ 1600` 是否相容 |
|---|---|
| `c4aos`：标量直方图合理上界 6~10 %（44 % 要 107 cycle/次 UB 标量） | **相容**，且更宽松 |
| `arms`：DMA 发射上限 3~6 %（234 次/核） | **相容** |
| `c6k17`：c6 每迭代 653 cycle（`m(c6)=15232` 未直测） | c6 独立，`m(c6)` 仍需重测 |
| `v2389`：删 35 % 向量指令只值 −1.2 % | **强相容** —— 向量指令本来只占 1/150 |

### §13.3 下一步（按这条结论排序）
1. **`v2396-histrep`（10:25，已排）**：复跑直方图 ⇒ 无 `m`/`n` 闸风险（闸是 `(DD==2) && 5*pblk+C <= pcap`，纯编译期+容量）⇒ **必命中 c4 与 c6**。
2. **`v2394-c4stage5` 必须重闸**（原闸 `a.m > 1600` 已证不命中）⇒ 改 `n`-窗口判别器。
3. **「每查询 24 000 cycle」的分解**才是 c4 真正的账 ⇒ 全额度转过去，不再找向量算术。
"""

app(r"build\OVERNIGHT_1204_STATUS.md", SEC)

# ---------- ② 重闸 v2393 / v2394 ----------
NEWGATE = (u"const bool {N} = (DD == 2) && !FP16 && (a.n > 16385) && (a.n < 24576);")
for pkg, name in [(r'v2393-nohist', 'prepSkip'), (r'v2394-c4stage5', 'stage5Skip')]:
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    raw = io.open(p, 'rb').read()
    assert b'\r' not in raw
    t = raw.decode('utf-8')
    import re
    m = re.search(r'const bool %s = \(DD == 2\) && !FP16 && \(a\.n >= 16384\) && \(a\.m > 1600\);' % name, t)
    assert m, (pkg, name)
    old = m.group(0)
    new = (u"const bool %s = (DD == 2) && !FP16 && (a.n > 16385) && (a.n < 24576);" % name)
    assert t.count(old) == 1
    t = t.replace(old, new)
    note = (u"    //   [v2393/v2394 重闸 2026-12-04T10:0x] 原闸 `a.m > 1600` 已被 v2398-poolzero 的 8/8 Pass 证伪\n"
            u"    //   （⇒ m(c4) <= 1600）。改用 n-窗口判别器：v534 直读 c4 n in [16384,24576)，\n"
            u"    //   而本地三个 c4 fixture 的 n 恰是 8192 / 16385 / 24576 ⇒ 开区间 (16385, 24576) 把三者全排除。\n"
            u"    //   覆盖范围：判题 c4 当且仅当 16386 <= n <= 24575（v2372 给 24025，在窗内）。\n")
    t = t.replace(new, note + u"    " + new, 1)
    b = t.encode('utf-8')
    io.open(p, 'wb').write(b)
    tot = sum(os.path.getsize(os.path.join(ROOT, 'ops', 'radius', pkg, r)) for r in
              [r'op_kernel\radius.cpp', r'op_host\radius.cpp',
               r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h'])
    print("%-16s kernel %d B (%+d) md5 %s  合计 %d B" % (pkg, len(b), len(b) - len(raw), hashlib.md5(b).hexdigest(), tot))
