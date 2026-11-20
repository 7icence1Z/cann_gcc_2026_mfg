# -*- coding: utf-8 -*-
"""第 151 炮生成器：`v351-gm-inplace` = `v350` + 把 `GatherMask` 改成**与真机 8/8 的 v344 逐字同形**。

只在第 150 炮**仍读 `ACL error 507035`** 时才发（那就是「`GatherMask` 的 dst≠src0 形态」被定罪）。

v344（第 145 炮，8/8）L1368–1373 的真机形态：
    CreateVecIndex(ix, (int32_t)s, al);                                     // 紧邻重建恒等表
    …
    GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)len, {1,1,0,0}, selv);
                  ↑↑ dst == src0（in-place），掩码由**同一对象的 ReinterpretCast** 给出

本包把 v350 的三行改成同一形态（其余逐字节不动）：
  A. 插入 `CreateVecIndex(ixs, (int32_t)0, (int32_t)al);` + 两个 `PipeBarrier<PIPE_V>()`
     —— 必须在**每次** GatherMask 之前重建：in-place 压实会覆盖 `ixs[0, selCnt)`，
     而 `selCnt ≤ nvu ≤ al` ⇒ 重建 `[0, al)` 即可覆盖全部会被读到的下标。
  B. `GatherMask(sel, ixs, …)` → `GatherMask(ixs, ixs, …)`（dst == src0）。
  C. 取出循环读 `ixs.GetValue(t)`（`sel` 随之无用 ⇒ 删其声明；它本来只是 `oTT` 的别名，**不动 UB**）。
代价：每 (查询, 点块) 多一次 `CreateVecIndex(2048)` ≈ 96 cycles，对本块 ≈ 1058 cycles ⇒ **约 +9%**。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v350-noprobe1')
DST = os.path.join(ROOT, 'ops', 'radius', 'v351-gm-inplace')
KERN = 'op_kernel/radius.cpp'
SRC_MD5 = '954F6F2C939638D261CB80CD76394A8D'

got = hashlib.md5(open(os.path.join(SRC, KERN), 'rb').read()).hexdigest().upper()
assert got == SRC_MD5, 'v350 kernel md5 %s != %s' % (got, SRC_MD5)

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, KERN)
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r' not in t

# ---------- A) 每查询重建恒等表 ----------
OLD_A = """                uint64_t selCnt = 0u;
                // [v350 · D] 掩码改用 `mk8.ReinterpretCast<uint32_t>()`，与第 145 炮 v344 L1373 真机 8/8 同形
                GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selCnt);"""
NEW_A = """                uint64_t selCnt = 0u;
                // [v351 · 第 151 炮] **in-place 压实**：与第 145 炮 v344（真机 8/8）逐字同形。
                //   in-place 会把 `ixs[0, selCnt)` 覆盖掉 ⇒ 每次调用前必须重建恒等表；
                //   `selCnt ≤ nvu ≤ al` ⇒ 重建 `[0, al)` 已覆盖全部会被读到的下标（`al` 是 64 对齐的 valid）。
                CreateVecIndex(ixs, (int32_t)0, (int32_t)al);
                PipeBarrier<PIPE_V>();
                GatherMask(ixs, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selCnt);"""
assert t.count(OLD_A) == 1, 'A 锚点命中 %d' % t.count(OLD_A)
t = t.replace(OLD_A, NEW_A)

# ---------- B) 取出循环改读 ixs ----------
OLD_B = '                    const int64_t v = (int64_t)sel.GetValue((uint32_t)t);'
NEW_B = '                    const int64_t v = (int64_t)ixs.GetValue((uint32_t)t);   // [v351] in-place ⇒ 结果在 ixs'
assert t.count(OLD_B) == 1, 'B 锚点命中 %d' % t.count(OLD_B)
t = t.replace(OLD_B, NEW_B)

# ---------- C) 删掉 sel 声明（它只是 oTT 的别名，删了不动 UB） ----------
OLD_C = '    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);   // GatherMask 落点（int32；复用 tt：不交叠 src）\n'
assert t.count(OLD_C) == 1, 'C 锚点命中 %d' % t.count(OLD_C)
t = t.replace(OLD_C, '    // [v351] `sel` 已不需要：压实 in-place 落在 `ixs`，原 `sel` 只是 `oTT` 的别名（UB 不变）\n')

# ---------- 自检 ----------
for pat in ('sel.GetValue', 'GatherMask(sel', 'GatherMask(sel,', ' sel (', 'sel (TPosition'):
    assert pat not in t, '还有 sel 残留: %s' % pat
assert t.count('GatherMask(') == 1
assert 'GatherMask(ixs, ixs,' in t
assert t.count('CreateVecIndex(') == 2, 'CreateVecIndex 应 2 处（恒等表 + 每查询重建），实际 %d' % t.count('CreateVecIndex(')
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = t.encode('utf-8')
MD5 = hashlib.md5(b).hexdigest().upper()
print('kernel  %d B  md5 %s  lines %d' % (len(b), MD5, t.count('\n') + 1))

NOTES = """# v351-gm-inplace —— 第 151 炮（`GatherMask` 改 in-place，与真机 8/8 的 v344 逐字同形）

## 1 为什么发这一发

只在**第 150 炮 `v350-noprobe1` 仍读 `ACL error 507035`** 时才发。
那样的话，`v350` 已经证明：探针 1、独立 `mk32` 句柄、"标量清掩码位"三者**都不是崩因**，
网格臂里与真机 8/8 形态不一致的地方就**只剩一处**：`GatherMask` 用了 `dst ≠ src0`。

`v344`（第 145 炮，真机 8/8）的形态是 **in-place**：
```
CreateVecIndex(ix, (int32_t)s, al);                                   // 紧邻重建
GatherMask(ix, ix, mk.ReinterpretCast<uint32_t>(), true, len, {1,1,0,0}, selv);
```
本包把 `v350` 改成同一形态（唯一变量）。

## 2 预期

- **c3 `Pass`** ⇒ **`GatherMask` 的 `dst ≠ src0` 被定罪**，稠密扫跑通，c4–c6 出读数（按 `build/_expect_150.py` 的 k 表算档位）。
- **c3 仍 `507035`** ⇒ 压实本身（`GatherMask` 任意形态）都不该出现在这条路上 ⇒ 下一步把压实换成
  **标量位扫描**（`mk8` 每 32 位一个 `GetValue`，纯标量、零向量 API，代价 ≈ +64 次标量读/查询），或者退回 `v332` 的标量选槽内层。
- `TLE` ⇒ 稠密扫跑通但太慢（每 (查询, 块) 多一次 `CreateVecIndex`）⇒ 先量化，再决定是否换标量位扫描。
- `c1/c2` 必须与第 144/148 炮同量级（46–50 / 13–20 µs）。

## 3 读法

1. 首看 c3 三态；只要不崩就**逐格给 µs 与 `t/tbest`**（用 `build/_read_shot.py <sid>` 的**实时** `best_time`），不许只报均分。
2. c4/c5/c6 与第 144 炮（12646.850 / 10340.127 / 9675.800 µs）**逐格**比。
3. 若 c3 读 `Wrong Answer`：说明不崩但语义有差 ⇒ 记 `precision`，先查 `RadiusPut` 槽号口径。

## 4 与 `v350` 的逐字差异（唯一变量 = `GatherMask` 落点）

- 插入 `CreateVecIndex(ixs, (int32_t)0, (int32_t)al);` + 两个 `PipeBarrier<PIPE_V>()`（in-place 覆盖后必须重建）。
- `GatherMask(sel, ixs, …)` ⇒ `GatherMask(ixs, ixs, …)`（dst == src0）。
- 取出循环 `sel.GetValue` ⇒ `ixs.GetValue`。
- 删除 `sel` 声明（原来只是 `oTT` 的别名 ⇒ **UB 与 v342/v350 逐位相同**，74176 / 92480 B）。
"""
io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES  %d B' % len(NOTES.encode('utf-8')))
print('MD5=%s' % MD5)
