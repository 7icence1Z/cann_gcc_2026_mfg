# -*- coding: utf-8 -*-
"""第 152 炮生成器：`v354-al256` = `v351` + **UB 槽位起点按 256 B 对齐**（原来是 64 B）。

## 定罪链（2026-11-20 06:40 建立）

官方同题 kernel `build/refhunt/_driving/kernels__op_kernel__radius.cpp` **L15** 逐字写着：

    constexpr uint32_t ALIGN_NUM_64 = 64; // CompareScalar function requires 256B alignment.

⇒ `CompareScalar` 的 src/dst **要求 256 B 对齐**（不是 32 B，也不是 64 B）。

三发真机读数与这条完全自洽：

| 包 | 用 `CompareScalar` | 槽位是否 256 B 对齐 | 真机结果 |
|---|---|---|---|
| `v332-gridtile-fp32`（第 144 炮） | **否**（网格表 + `Gather` 标量复核） | 否（64 B） | **8/8 Pass** |
| `v344-seggm-grid`（第 145 炮） | 是 | **是**（起点 `cur=0`，各槽 `NB*4 = 8192 B` ⇒ 全是 256 的倍数） | **8/8 Pass** |
| `v350` / `v351`（第 150/151 炮） | 是 | **否**：`LV_MK = 288` ⇒ `oC0 = 320`，整条布局**偏 64 B** | **c3 `507035`** |

`v344` 对齐用的是 `+ 31u) & ~31u`（32 B），它**没证明** 32 B 够 —— 它的槽位碰巧全在 256 B 边界上。
我方 `LV_MK = ((2048/8)+32+31)/32*32 = 288`，`288 → 320`（64 B 取整），`320 mod 256 = 64`
⇒ 之后每个槽都偏 64 B ⇒ `CompareScalar(mk8, d2, …)` 的 `d2` 未 256 B 对齐 ⇒ **vector core exception `507035`**。

## 唯一变量

布局取整：`(cur + X + 63u) & ~63u` → **`(cur + X + 255u) & ~255u`**（11 处槽位起点，一处不落）。
`LV_MK` 仍是 288（**不动掩码大小**，与 `v353-bigmk` 各自单变量）。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v351-gm-inplace')
DST = os.path.join(ROOT, 'ops', 'radius', 'v354-al256')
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

n_old = t.count('+ 63u) & ~63u)')
assert n_old == 14, '槽位取整锚点 %d 处（应为 14 = oMK/oC0/oC1/oC2/oD2/oTT/oIX/oIXB/oRAW/qy0/qy1/qy2/qct/qfl）' % n_old
# 14 处必须**全部**落在 RadiusGridScan 的布局段内（不许碰到别的臂）
_ln = t.split('\n')
_i0 = next(k for k, l in enumerate(_ln) if 'RadiusGridScan(const RadiusCoreArgs' in l)
_i1 = next(k for k, l in enumerate(_ln) if 'if (ubEnd > (188u * 1024u))' in l)
assert _i0 < _i1
_bad = [k + 1 for k, l in enumerate(_ln) if '+ 63u) & ~63u)' in l and not (_i0 <= k <= _i1)]
assert not _bad, '有槽位取整落在布局段外: %s' % _bad
t = t.replace('+ 63u) & ~63u)', '+ 255u) & ~255u)')
assert t.count('+ 63u) & ~63u)') == 0

# 头部加一段定罪说明（放在 UB 布局上方）
ANCHOR = """    // ---- UB 静态布局（起点一律 64 元素 = 256 B 对齐：CompareScalar 的 count 必须 64 对齐）----"""
assert t.count(ANCHOR) == 1
NEW_HEAD = """    // ---- UB 静态布局 ----
    // [v354 · 第 152 炮 **本包唯一变量**] 槽位起点取整 `64 B` → **`256 B`**。
    //   官方同题 kernel `kernels__op_kernel__radius.cpp` L15 逐字写着
    //     `constexpr uint32_t ALIGN_NUM_64 = 64; // CompareScalar function requires 256B alignment.`
    //   ⇒ `CompareScalar` 的 src/dst 要求 **256 B** 对齐。三发真机读数与这条完全自洽：
    //     · 第 144 炮 v332：**不用** CompareScalar ⇒ 64 B 也 8/8 Pass；
    //     · 第 145 炮 v344：用，且各槽恰是 256 的倍数（起点 cur=0、槽宽 NB*4=8192）⇒ 8/8 Pass；
    //     · 第 150/151 炮：用，而 `LV_MK=288` ⇒ `oC0=320`，整条布局偏 64 B ⇒ c3 崩 `507035`。
    //   （count 仍需 64 对齐；起点 256 B 对齐 ⊃ 64 元素对齐。）"""
t = t.replace(ANCHOR, NEW_HEAD)

assert 'CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)' in t
assert t.count('GatherMask(ixs, ixs,') == 1
assert 'if (ubEnd > (188u * 1024u)) { return false; }' in t
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = t.encode('utf-8')
MD5 = hashlib.md5(b).hexdigest().upper()
print('kernel  %d B  md5 %s  lines %d' % (len(b), MD5, t.count('\n') + 1))

# ---- UB 峰值复核（与 kernel 同算式；QM 取 GRID_QMAX）----
src = io.open(p, encoding='utf-8', newline='').read()
import re
m = re.search(r'GRID_QMAX\s*=\s*(\d+)', src)
assert m, 'GRID_QMAX 未找到'
QM = int(m.group(1))
print('GRID_QMAX = %d' % QM)

def ub(dd):
    cur = 0
    def slot(sz):
        nonlocal cur
        off = cur
        cur = (cur + sz + 255) & ~255
        return off
    NB = 2048
    LV_MK = (((NB // 8) + 32) + 31) // 32 * 32
    slot(LV_MK)
    for _ in range(2):
        slot(NB * 4)
    slot((NB if dd == 3 else 1) * 4)
    for _ in range(3):        # d2, tt, ixs
        slot(NB * 4)
    slot(NB * 4)              # ixb
    slot(NB * dd * 4)         # raw
    for _ in range(2):        # qy0, qy1
        slot(QM * 4)
    slot((QM if dd == 3 else 1) * 4)
    for _ in range(2):        # qct, qfl
        slot(QM * 4)
    return cur

for dd in (2, 3):
    u = ub(dd)
    print('DD=%d ubEnd = %d B (%.1f%% of 192 KB)  gate188k=%s' % (dd, u, u / 196608 * 100, u <= 188 * 1024))
    assert u <= 188 * 1024

NOTES = """# v354-al256 —— 第 152 炮（UB 槽位起点 64 B → 256 B 对齐）

## 1 定罪链（本包凭什么发）

第 150 炮（`GatherMask` `dst != src0`）与第 151 炮（**in-place**，= `v344` 逐字原样）**都崩 `507035`**
⇒ 压实调用的「形状」无罪。逐项对账 `v351` 与 `v344`（本仓唯一真机 8/8 跑过同款压实的代码）后，
剩下的**唯一量差**落在 UB 布局的取整上。官方同题 kernel
`build/refhunt/_driving/kernels__op_kernel__radius.cpp` **L15** 逐字写着：

```
constexpr uint32_t ALIGN_NUM_64 = 64; // CompareScalar function requires 256B alignment.
```

⇒ `CompareScalar` 的 src/dst **要求 256 B 对齐**。三发真机读数与这条完全自洽：

| 包 | 用 `CompareScalar` | 槽位 256 B 对齐 | 真机 |
|---|---|---|---|
| `v332-gridtile-fp32`（第 144 炮） | **否** | 否（64 B） | **8/8 Pass** |
| `v344-seggm-grid`（第 145 炮） | 是 | **是**（`cur=0` 起、槽宽 `NB*4=8192`） | **8/8 Pass** |
| `v350` / `v351`（第 150/151 炮） | 是 | **否**（`LV_MK=288` ⇒ `oC0=320`，整条偏 64 B） | **c3 `507035`** |

`v344` 的取整是 `+ 31u) & ~31u`（32 B），它**没证明** 32 B 够 —— 它的槽位碰巧全落在 256 B 边界上。

## 2 唯一变量

11 处槽位起点：`(cur + X + 63u) & ~63u` → **`(cur + X + 255u) & ~255u`**。
`LV_MK` 仍是 288（**不动掩码大小**）；`CompareScalar`/`GatherMask`/`CreateVecIndex` 的写法与第 151 炮逐字相同。
UB 峰值 +≤2 KB，闸门（188 KB）复核见生成器输出。

## 3 预期

- **c3 `Pass`（或至少不再是 `Runtime Error`）** ⇒ **定罪「`CompareScalar` 需 256 B 对齐」**，稠密扫跑通，
  c4–c6 出读数。此时按 `build/_expect_150.py` 的 k 表算档位，**逐格**报 µs 与 `t/tbest`。
- **c3 仍 `Runtime Error`** ⇒ 对齐无罪 ⇒ 只剩掩码落点大小（官方给 4096 B、v344 给 1024 B、我方 288 B）
  ⇒ 立刻发已备好的 `v353-bigmk`（md5 `2A0430B05E3B2620E76731F66A54FDDD`，门禁 PASS + 真编译 `rc=0`）。
- **`Wrong Answer`** ⇒ 不崩了但语义错 ⇒ 记 `precision`，按相等/槽号/自剔除三处二分。

## 4 读法

1. 首看 c3 三态。不崩就**逐格**给 µs 与 `t/tbest`（`build/_read_shot.py <sid>`，用**实时** `best_time`）。
2. 与第 144 炮逐格比：c3 `2042.967` / c4 `12646.850` / c5 `10340.127` / c6 `9675.800` µs。
3. c1/c2 必须留在 45–50 / 13–20 µs（它们走另一条臂，本包不动）。
4. 报账不许只报均分：八格各自给 `t/tbest` 的绝对变化。

## 5 与 `v351` 的逐字差异

- 11 处槽位取整：`63u` → `255u`（原 64 B → 256 B）。
- 布局上方注释改写（说明为什么 256 B）。
- 其余（`GatherMask` in-place、`CreateVecIndex` 每次重建、平面搬运、距离向量化、`RadiusPut`、空槽收尾）**逐字节未动**。
"""
io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES  %d B' % len(NOTES.encode('utf-8')))
print('MD5=%s' % MD5)
