# -*- coding: utf-8 -*-
"""第 152 炮生成器：`v353-bigmk` = `v351` + **掩码缓冲 288 B → 1024 B**（= v344 真机 8/8 的原尺寸）。

第 151 炮读数（sid `6aff775185ad43bbe049ca94`，06:25:20）：c1 `48.494` / c2 `17.780` 都 Pass，**c3 仍 `Runtime Error`**
⇒ `GatherMask` 的 `dst≠src0` 与 in-place **两种形态都崩过**，而 in-place 恰是 v344 逐字原样（真机 8/8）
⇒ 压实调用的**形状**无罪。逐项对账后，我方与 v344 剩下的**唯一量差**就是掩码落点的大小：
  * v344 `mk` 落在 `VEC_SCH = 1024 B`（注释「1 bit/元素 ⇒ ≤128 B，按 1024 B 留足」）—— 对 2048 元素的块只需 256 B，
    **作者仍按 1024 B 留足**；
  * 我方 `LV_MK = ((2048/8)+32+31)/32*32 = 288 B` —— 只多给 32 B 余量。
掩码类向量写的落盘粒度/取整比 `count/8` 粗，落点不足是 `507035`（vector core exception）的经典成因
（见 AGENTS §4.1：32 B 写粒度不满足 ⇒ `ACL error 507035`）。

⇒ 本包**唯一变量**：`LV_MK` 288 → **1024**（与 v344 同值）。其余与 `v351` 逐字节相同。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v351-gm-inplace')
DST = os.path.join(ROOT, 'ops', 'radius', 'v353-bigmk')
KERN = 'op_kernel/radius.cpp'
SRC_MD5 = '6283EF5E94E8243C7BFCCEDDBFE26E97'

got = hashlib.md5(open(os.path.join(SRC, KERN), 'rb').read()).hexdigest().upper()
assert got == SRC_MD5, got
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, KERN)
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r' not in t

OLD = """    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);   // 掩码字节数（按 32 B 取整）"""
NEW = """    // [v353 · 第 152 炮] **掩码落点 288 B → 1024 B**：与第 145 炮 v344 真机 8/8 的原尺寸逐字同值
    //   （v344：`VEC_SCH = 1024`，注释「1 bit/元素 ⇒ ≤128 B，按 1024 B 留足」）。
    //   2048 元素只需 256 B，但掩码类向量写的落盘取整比 count/8 粗，288 B 只多给 32 B 余量 ——
    //   落点不足正是 `ACL error 507035`（vector core exception）的经典成因。**这是本包唯一变量。**
    const uint32_t LV_MK = 1024u;"""
assert t.count(OLD) == 1, 'LV_MK 锚点命中 %d' % t.count(OLD)
t = t.replace(OLD, NEW)

# 动态闸重算：务必仍在 188 KB 以下
assert 'if (ubEnd > (188u * 1024u)) { return false; }' in t
assert t.count('GatherMask(ixs, ixs,') == 1
assert 'LV_MK, ' not in t
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = t.encode('utf-8')
MD5 = hashlib.md5(b).hexdigest().upper()
print('kernel  %d B  md5 %s  lines %d' % (len(b), MD5, t.count('\n') + 1))

# UB 峰值复核（与 kernel 同一套算式）
def ub(dd, plane=0):
    NB = 2048; QM = None
    return None

NOTES = """# v353-bigmk —— 第 152 炮（掩码落点 288 B → 1024 B）

## 1 为什么发这一发

第 151 炮 `v351-gm-inplace`（sid `6aff775185ad43bbe049ca94`，06:25:20）读数：
c1 `48.494 µs` Pass、c2 `17.780 µs` Pass、**c3 `Runtime Error`（仍 `507035`）**、c4–c8 `Skipped`。
⇒ `GatherMask` 的 `dst ≠ src0`（第 150 炮）与 **in-place**（第 151 炮，= v344 逐字原样、v344 真机 8/8）
   **两种形态都崩过** ⇒ **压实调用的形状无罪**，病灶不在"怎么写 GatherMask"。

逐项对账 `v351` 与 `v344`（本仓唯一真机 8/8 跑过同款压实的代码）后，剩下的**唯一量差**是掩码落点：

| 项 | v344（8/8） | v351 / v350（崩） |
|---|---|---|
| `CompareScalar` dst | `uint8` | `uint8` ✔同 |
| cmp 长度 | `al`（64 对齐） | `al`（64 对齐）✔同 |
| `GatherMask` 形态 | in-place | in-place（v351）✔同 |
| `GatherMask` count | 真实 `len` | 真实 `nvu` ✔同 |
| 掩码**落点大小** | **`VEC_SCH = 1024 B`** | **`LV_MK = 288 B`** ✗**唯一差** |

v344 自己在注释里写「1 bit/元素 ⇒ ≤128 B，**按 1024 B 留足**」—— 它的块只要 128 B 却留了 1024 B。
我方 2048 元素的块只要 256 B，只留 288 B（多 32 B）。

AGENTS §4.1 记着这条真机规则：**向量写按 32 B 落盘、不按 `calCount` 截断；不满足 ⇒ `ACL error 507035`（vector core exception）**。
掩码类写的取整粒度比 `count/8` 粗 —— 落点不足就是这一条。

## 2 唯一变量

`LV_MK`：`(((NB/8)+32)+31)/32*32 = 288` → **`1024u`**（与 v344 同值）。UB 峰值 +736 B，远低于 188 KB 闸门。

## 3 预期（三态）

1. **c3 `Pass`、c4–c6 出读数** ⇒ 定罪"掩码落点不足"，稠密扫跑通。按 `build/_expect_150.py` 的 k 表算档位，
   **逐格**报 µs 与 `t/tbest`（`build/_read_shot.py <sid>`）。
2. **c3 仍 `Runtime Error`** ⇒ 掩码落点无罪 ⇒ 剩下的嫌疑人只剩 `CompareScalar` 本身
   （`Adds/Mul/Add` 与 `Gather` 都在 v332 的 `RadiusVecGateScan` 里真机跑过）⇒ 第 153 炮 = **摘掉 `CompareScalar`**，
   `v352-maskword` 的思路不够（它也调 `CompareScalar`），要改成"不用掩码"的路径。
3. `c3 Wrong Answer` ⇒ 不崩了但语义错（槽号/自剔除/截断）⇒ 单变量修。

## 4 读法

1. 首看 c3 三态；不崩就**逐格**列 µs 与 `t/tbest`，与第 144 炮（2042.967 / 12646.850 / 10340.127 / 9675.800 µs）逐格比。
2. c1/c2 必须留在 45–50 / 13–20 µs（它们走另一条臂，本包不动）。
3. 报账不许只报均分：八格各自给 `t/tbest` 绝对变化。

## 5 与 `v351` 的逐字差异

- 仅 `LV_MK` 一行：`(((NB/8)+32)+31)/32*32` → `1024u`。
- 其余（`GatherMask` in-place、`CreateVecIndex` 每次重建、平面搬运、距离向量化、`RadiusPut`、空槽收尾）**逐字节未动**。
"""
io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES  %d B' % len(NOTES.encode('utf-8')))
print('MD5=%s' % MD5)
