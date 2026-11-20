# -*- coding: utf-8 -*-
"""v341-gtfree：把 v340-gridgm 的两处 `CMPMODE::GT` 换成零先例依赖的等价形态。

只做一件事：探针 1 的指纹从「命中点=1.0，比 > 0.5」改成「非命中点=1.0，命中点=0.0，比 <= 0.5」。
掩码逐位相同，但用到的 API 全部有真机背书：`Duplicate` / `SetValue` / `CompareScalar(CMPMODE::LE)`
（LE 的一手先例 = `v344-seggm-grid/op_kernel/radius.cpp:1360`，8/8 Pass）。

本包**不是**为了提性能，只在第 147 炮因 `CMPMODE::GT` 编译失败时顶上。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v340-gridgm')
DST = os.path.join(ROOT, 'ops', 'radius', 'v341-gtfree')
KREL = os.path.join('op_kernel', 'radius.cpp')

# ---- 1. 复制包（先删残留，避免串味；路径已硬编码并核实） ----
assert os.path.abspath(DST) == r'D:\cann_gcc_2026_mfg\ops\radius\v341-gtfree'
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
# 只留 4 个上传文件 + 自己的 NOTES
for junk in ('NOTES.md',):
    p = os.path.join(DST, junk)
    if os.path.isfile(p):
        os.remove(p)

K = os.path.join(DST, KREL)
raw = open(K, 'rb').read()
assert b'\r\n' not in raw, 'source kernel has CRLF'
src = raw.decode('utf-8')
before_bytes = len(raw)

# ---- 2. 六处逐字替换（两个指纹块各三处），每处必须唯一 ----
REPL = [
    # 块 1：Duplicate 0.0 -> 1.0（改成"背景为 1.0"）
    ("""        Duplicate(d2, 0.0f, 64u);
        PipeBarrier<PIPE_V>();
        d2.SetValue(0u, 1.0f);
        d2.SetValue(1u, 1.0f);
        d2.SetValue(32u, 1.0f);
        d2.SetValue(33u, 1.0f);
        PipeBarrier<PIPE_ALL>();
        CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);""",
     """        // [v341 · 去 GT] 指纹改用「背景 1.0 / 命中 0.0 + CMPMODE::LE 0.5f」：
        //   掩码 = (d2 <= 0.5) = (d2 == 0.0f) = 命中点，与原来的 (d2 > 0.5) 逐位相同。
        //   `CMPMODE::GT` 在全仓零先例（只有官方 LT、v344 LE）；LE 有真机背书，GT 没有。
        Duplicate(d2, 1.0f, 64u);
        PipeBarrier<PIPE_V>();
        d2.SetValue(0u, 0.0f);
        d2.SetValue(1u, 0.0f);
        d2.SetValue(32u, 0.0f);
        d2.SetValue(33u, 0.0f);
        PipeBarrier<PIPE_ALL>();
        CompareScalar(mk8, d2, 0.5f, CMPMODE::LE, 64u);"""),
    # 块 2：同一个改法（元素 40）
    ("""        Duplicate(d2, 0.0f, 64u);
        PipeBarrier<PIPE_V>();
        d2.SetValue(40u, 1.0f);
        PipeBarrier<PIPE_ALL>();
        CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u);""",
     """        Duplicate(d2, 1.0f, 64u);
        PipeBarrier<PIPE_V>();
        d2.SetValue(40u, 0.0f);
        PipeBarrier<PIPE_ALL>();
        CompareScalar(mk8, d2, 0.5f, CMPMODE::LE, 64u);"""),
]
for old, new in REPL:
    assert src.count(old) == 1, 'pattern count != 1: %d' % src.count(old)
    src = src.replace(old, new)

# 注意：断言必须查「调用形态」`CMPMODE::GT,`（带逗号）—— 上面新加的注释里出现了这个词的字样。
assert src.count('CMPMODE::GT,') == 0, 'still has GT call'
assert src.count('CMPMODE::LE,') == 3, 'LE call count %d (expect 3 = 主扫描 L1156 一处 + 本包新增两处)' % src.count('CMPMODE::LE,')
assert '\r' not in src
open(K, 'wb').write(src.encode('utf-8'))
after_bytes = len(src.encode('utf-8'))

# ---- 3. NOTES.md（S5 要「预期」「读法」；**绝不写任何 sid**，避免 shots.py collect 串名） ----
NOTES = """# v341-gtfree —— 保险包：把探针里的 `CMPMODE::GT` 换成有真机背书的等价形态

**基线**：`v340-gridgm`（md5 `556E254F6AB8A4EECC6F46A460DCD1FB`，第 147 炮的发射形态）。
**本包不追求提速**，只在第 147 炮因 `CMPMODE::GT` 编译失败时顶上，省掉一个 30 min 窗口。

## 1. 唯一改动（2 处，都在探针 1 内）

探针 1 用稀疏指纹 `{0,1,32,33}` 检验 `CompareScalar` 的掩码位序与 `GatherMask` 的计数口径。原实现：
背景 `0.0`、命中点 `1.0`，然后 `CompareScalar(mk8, d2, 0.5f, CMPMODE::GT, 64u)`。

本包改成：背景 `1.0`、命中点 `0.0`，然后 `CompareScalar(mk8, d2, 0.5f, CMPMODE::LE, 64u)`。

**等价性**：`d2 ∈ {0.0, 1.0}` ⇒ `(d2 > 0.5) ≡ (d2 <= 0.5)` 取反后作用于同一集合，
而"命中点"的定义同时从 `1.0` 换成 `0.0`，两次取反相消 ⇒ **掩码逐位相同**，后续 `w0/w1` 判据、`pc` 判据、`sel` 判据全部不变。

**为什么这么改**：`CMPMODE::GT` 在全仓**零先例**（唯一的枚举先例是官方 kernel `L152` 的 `LT` 与 `v344-seggm-grid:1360` 的 `LE`）。
改成 `LE` 之后，本包用到的每一个调用和常量都有真机背书，不再有"知情项"。

## 2. 预期

- 若第 147 炮（`v340`，含 `GT`）**编译通过** ⇒ 说明 `GT` 本身没问题，本包**不必发**（发了也只能与 147 逐格相同）。
- 若第 147 炮**报 `CMPMODE` 相关编译错** ⇒ 发本包，预期 8/8 `Pass` 且 c4/c5/c6 与第 147 炮"本该读到"的稠密扫形态一致（0.5–3 ms 量级）。
- 若第 147 炮报的是**别的**错（例如 `GatherMask` / `Gather` 的签名） ⇒ 本包照样会炸，不要发，回去查那一条。

## 3. 读法

只看 `precision` 是否 8/8 `= 1`，以及 c4/c5/c6 的 µs。**本包与 `v340` 的唯一区别在探针取值的正负号，
所以它读出来的 c1（探针固定成本那一格）应当与 147 逐格相同**；c1 若有可见偏差，说明是仪器噪声而不是改动。

## 4. 未改动

`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 三个文件与 `v332`/`v340` **md5 完全相同**。
`GRID_QMAX`、`NB`、门控、写序、多核归属全部未动。
"""
open(os.path.join(DST, 'NOTES.md'), 'wb').write(NOTES.encode('utf-8'))

print('kernel %d -> %d bytes  delta %+d' % (before_bytes, after_bytes, after_bytes - before_bytes))
print('md5 %s' % hashlib.md5(open(K, 'rb').read()).hexdigest().upper())
print('GT 0 / LE %d / CRLF %d' % (src.count('CMPMODE::LE'), src.count('\r')))
print('dst ok: %s' % DST)
