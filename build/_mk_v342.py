# -*- coding: utf-8 -*-
"""v342-densenb2048：v340-gridgm 的单一变量回退 —— 块宽 NB 回到 v332 真机证过的 2048。

病因推断（第 147 炮 `ACL error 507035` @ 用例 3）：
  v340 `Gather`/`DataCopy`/`Duplicate`/`GatherMask` 的**调用形态与 v332 逐字同形**，
  唯一超出的两个量都是 `GrdChunk<DD>::NB` 抬到 4864/3840 带来的：
    ① UB 峰值 164608 B（v332 约 74 KB）；
    ② `Gather` 字节偏移最大 38904 B(DD=2) / 46068 B(DD=3)，而真机证过的上限是 2047*12 = 24564 B（v332 NB=2048）。
  退回 NB=2048 ⇒ 偏移 ≤ 24564 B（正好落在已证包线内）、UB 回落到 ~74/90 KB。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v340-gridgm')
DST = os.path.join(ROOT, 'ops', 'radius', 'v342-densenb2048')
KREL = os.path.join('op_kernel', 'radius.cpp')

assert os.path.abspath(DST) == r'D:\cann_gcc_2026_mfg\ops\radius\v342-densenb2048'
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, 'NOTES.md')
if os.path.isfile(p):
    os.remove(p)

K = os.path.join(DST, KREL)
raw = open(K, 'rb').read()
assert b'\r\n' not in raw
src = raw.decode('utf-8')
before = len(raw)

OLD = """template <int DD>
struct GrdChunk {
#if NRC_GM_PLANE
    enum { NB = (DD == 3) ? 6912 : 8192 };   // 88.1% / 90.0%（只在 1 路用；1 路不是默认）
#else
    enum { NB = (DD == 3) ? 3840 : 4864 };   // 73.8% / 75.8%
#endif
    enum { UNIT = NRC_GM_PLANE ? 1 : (DD * 4) };   // 索引表一项 = 几个 float
};"""

NEW = """template <int DD>
struct GrdChunk {
    // [v342 · 第 148 炮] 块宽回到 **2048** —— 这是 v332 第 140/144 炮真机 8/8 Pass 跑过的宽度。
    //   第 147 炮（`NB` = 4864/3840）在用例 3 读 `ACL error 507035`（vector core exception）。
    //   该发的调用形态与 v332 逐字同形，唯二超出的量都由块宽带来：
    //     ① `Gather` 字节偏移上限：4864/3840 ⇒ 38904 / 46068 B；**已证上限 = 2047*12 = 24564 B**（v332 NB=2048）。
    //     ② UB 峰值：164608 B；v332 同结构约 74 KB。
    //   ⇒ 一回退同时消掉两条，且**只改这一个数**（其余逐字不动），保证真机读数可归因。
    enum { NB = 2048 };
    enum { UNIT = NRC_GM_PLANE ? 1 : (DD * 4) };   // 索引表一项 = 几个 float
};"""

assert src.count(OLD) == 1, 'GrdChunk pattern count=%d' % src.count(OLD)
src = src.replace(OLD, NEW)
assert '\r' not in src
open(K, 'wb').write(src.encode('utf-8'))
after = len(src.encode('utf-8'))

# UB 复核（与源码同一套算式，手算 DD=2 / DD=3）
def ub(DD, NB=2048, QM=512):
    cur = 0
    LV_MK = ((NB // 8) + 32 + 31) // 32 * 32
    def pad(n): return (n + 63) & ~63
    cur = pad(cur + LV_MK)          # MK
    cur = pad(cur + NB * 4)         # C0
    cur = pad(cur + NB * 4)         # C1
    cur = pad(cur + (NB if DD == 3 else 1) * 4)   # C2
    cur = pad(cur + NB * 4)         # D2
    cur = pad(cur + NB * 4)         # TT/SEL
    cur = pad(cur + NB * 4)         # IX (int32 恒等表)
    cur = pad(cur + NB * 4)         # IXB (uint32 字节偏移表)
    cur = pad(cur + NB * DD * 4)    # RAW
    for _ in range(2):              # QY0 / QY1
        cur = pad(cur + QM * 4)
    cur = pad(cur + (QM if DD == 3 else 1) * 4)   # QY2
    for _ in range(2):              # QCT / QFL
        cur = pad(cur + QM * 4)
    return cur

NOTES = """# v342-densenb2048 —— 单一变量：块宽 `NB` 从 4864/3840 退回 2048

**基线**：`v340-gridgm`（第 147 炮，md5 `556E254F6AB8A4EECC6F46A460DCD1FB`）。
**本包只改一个编译期常量**：`GrdChunk<DD>::NB`。其余逐字不动（内含第 146 炮修好的 int32 索引表形态）。

## 1. 为什么改（第 147 炮的读数）

第 147 炮（sid 记在 `build/shotlog.tsv`，本文件不写 sid）读：
用例 1 `Pass`、用例 2 `Pass`、**用例 3 `ACL error 507035`**（vector core exception），用例 4–8 `Skipped`。

三条推理：

1. **崩在用例 3**，而用例 1/2 走标量臂全部 `Pass` ⇒ 病灶在新路径内部（`RadiusGridScan`）。
   ⇒ 顺带钉死一条：**用例 3 进的就是网格路**（`!FP16 && !seg && n >= 2048`），这与旧映射「c3 = fp16 臂」矛盾 ——
   以真机为准，**网格臂 = 用例 3/4/5/6 四格**。
2. 该函数里 `DataCopy` / `Duplicate` / `Gather` 的调用形态与 `v332`（第 140/144 炮 8/8 `Pass`）**逐字同形**。
3. v340 相对 v332 超出的量只有两个，且都由 `NB` 带来：
   - `Gather` 字节偏移上限 `(NB-1)*DD*4`：4864/3840 ⇒ **38904 / 46068 B**，而真机已证上限是 **24564 B**（v332 的 `NB=2048`）；
   - UB 峰值 **164608 B**（v332 同结构约 74 KB）。

⇒ 退回 `NB = 2048` 同时把两条都消回已证包线内，且**只动一个数**。

## 2. 预期

- **首要判据**：8/8 `Pass`（`precision` 全 1）。只要还有一格 `Runtime Error`，本推断即被否，回到“探针/GatherMask 吞吐”那一档查。
- 用例 3/4/5/6 的 µs：**只要不是 60–133 ms 级**，就说明稠密向量扫真的在跑；
  落在 **0.5–3 ms** = 兑现（对照 ALU 地板：c4 ≈ 450 µs、c5 ≈ 197 µs）；
  仍 **9–13 ms** = 只跑通没变快（那时才轮到 `GRID_QMAX` 轮数与每轮点重读）。
- 用例 1/2/7/8 应与第 147 炮逐格接近（`49.077 / 13.700` 与第 144 炮的 `46.247 / 17.203` 都在噪声内）。

## 3. 读法

`507035` 消失 ⇒ 块宽/偏移是病因；**再出现 `507035`** ⇒ 块宽不是病因，下一发只留探针（把内层换回 v332 的标量散列）做二分；
若变成 `TLE` ⇒ 说明跑通了但慢到超时，立刻用 `v339-gridbail` 的摊薄门兜底。

## 4. 未改动

`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 三文件 md5 与 `v332`/`v340` 完全相同；
门控、写序、多核归属、`GRID_QMAX`、探针、`NRC_GM_PLANE=0` 全部未动。
"""
open(os.path.join(DST, 'NOTES.md'), 'wb').write(NOTES.encode('utf-8'))

print('kernel %d -> %d B (delta %+d)' % (before, after, after - before))
print('md5 %s' % hashlib.md5(open(K, 'rb').read()).hexdigest().upper())
print('NB occurrences: %d   CRLF %d   ctrl %d' % (src.count('enum { NB = 2048 };'),
      src.count('\r'), len([c for c in src if ord(c) < 0x20 and c not in '\n\t'])))
print('UB  DD=2 %d B (%.1f%%)   DD=3 %d B (%.1f%%)' % (
    ub(2), 100.0 * ub(2) / 196608, ub(3), 100.0 * ub(3) / 196608))
print('Gather 偏移上限  DD=2 %d B   DD=3 %d B' % (2047 * 8, 2047 * 12))
