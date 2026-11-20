# -*- coding: utf-8 -*-
"""第 152 炮生成器：`v352-maskword` = `v350` + **把 `CreateVecIndex`/`GatherMask` 整段摘掉，改标量扫掩码字**。

只在第 151 炮（`v351-gm-inplace`）**仍读 `Runtime Error`** 时才发。

保留（都是真机证过的）：
  * 平面搬运 `DataCopy + Duplicate + Gather`（v332 8/8）
  * 距离向量化 `Adds/Mul/Adds/Mul/Add`（v344 8/8 L1347–1356）
  * `CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)`（v344 8/8 L1360 同位同形）
摘掉（唯一变量）：
  * `CreateVecIndex(ixs, …)` 重建、`GatherMask(sel, ixs, …)` 压实、`sel/ixs.GetValue` 取值
改成：
  * `PipeBarrier<PIPE_ALL>()` 后**标量读掩码字**：每 32 个点一个 `uint32` 字，零字直接跳过（64 次读/查询/块），
    非零字按位展开（`bits >>= 1` 配合 `bit0` 判定 ⇒ **LSB-first**；若读 `Wrong Answer` 说明位序相反，
    下一发只翻 `V352_LSB` 为 0 即可，单变量）。
  * 块内下标 `e = w*32 + bb`，全局号 `g = nbase + e`；`ignSame` 仍按 `g == qbase+q` 逐槽跳过（与 v350 同）。
代价：每 (查询, 块) 64 次 UB 读 + 命中位数次移位 ⇒ 远小于 2048 次标量读，不会 TLE。
"""
import io, os, shutil, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v350-noprobe1')
DST = os.path.join(ROOT, 'ops', 'radius', 'v352-maskword')
KERN = 'op_kernel/radius.cpp'
SRC_MD5 = '954F6F2C939638D261CB80CD76394A8D'

got = hashlib.md5(open(os.path.join(SRC, KERN), 'rb').read()).hexdigest().upper()
assert got == SRC_MD5, got
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, KERN)
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r' not in t

OLD = """                uint64_t selCnt = 0u;
                // [v350 · D] 掩码改用 `mk8.ReinterpretCast<uint32_t>()`，与第 145 炮 v344 L1373 真机 8/8 同形
                GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selCnt);
                PipeBarrier<PIPE_ALL>();

                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                // [v350 · E] ignore_same_index = **取出时逐槽跳过**（与 v332 标量内层逐位同口径）；
                //   截断口径同 v332：`cntq` 到 `kk` 就停（不再先算 take/room）。
                for (int64_t t = 0; t < (int64_t)selCnt && cntq < kk; ++t) {
                    const int64_t v = (int64_t)sel.GetValue((uint32_t)t);
                    const int64_t g = nbase + v;   // sel 直接是块内下标 e（不再除 DD*4，无双换算）
                    if (a.ignSame && g == qbase + q) { continue; }
                    RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                    ++cntq;
                }"""
NEW = """                // [v352 · 第 152 炮] **摘掉 `CreateVecIndex` + `GatherMask` 压实**，改「标量扫掩码字」：
                //   每 32 个点 = 一个 `uint32` 掩码字，零字直接跳过（64 次读/查询/块），非零字按位展开。
                //   `CompareScalar` 本身是真机证过的（v344 8/8 L1360 同位同形），所以这一发只测"压实"。
                PipeBarrier<PIPE_ALL>();   // V(CompareScalar) 写完 → 标量读掩码（v344 L1369 同位同形态）
                LocalTensor<uint32_t> mk32w = mk8.ReinterpretCast<uint32_t>();

                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);
                // [v350 · E] ignore_same_index = **取出时逐槽跳过**（与 v332 标量内层逐位同口径）；
                //   截断口径同 v332：`cntq` 到 `kk` 就停（不再先算 take/room）。
                const int64_t nw = (int64_t)((nvu + 31u) / 32u);
                for (int64_t w = 0; w < nw && cntq < kk; ++w) {
                    uint32_t bits = mk32w.GetValue((uint32_t)w);
                    if (bits == 0u) { continue; }
                    int64_t bb = 0;
#if V352_LSB
                    // LSB-first：掩码字第 b 位 = 本字第 b 个元素（AscendC `CompareScalar` 的自然布局）
                    while (bits != 0u && cntq < kk) {
                        if ((bits & 1u) != 0u) {
                            const int64_t g = nbase + w * 32 + bb;
                            if (!(a.ignSame && g == qbase + q)) {
                                RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                        bits >>= 1; ++bb;
                    }
#else
                    // MSB-first（备选；只翻这个宏）
                    while (bits != 0u && cntq < kk) {
                        if ((bits & 0x80000000u) != 0u) {
                            const int64_t g = nbase + w * 32 + bb;
                            if (!(a.ignSame && g == qbase + q)) {
                                RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                                ++cntq;
                            }
                        }
                        bits <<= 1; ++bb;
                    }
#endif
                }"""
assert t.count(OLD) == 1, '锚点命中 %d' % t.count(OLD)
t = t.replace(OLD, NEW)

# 宏定义（放在 NRC_GM_PLANE 的 #define 旁，保持在同一处可改）
OLD_D = '#define NRC_GM_PLANE 0'
assert t.count(OLD_D) == 1
t = t.replace(OLD_D, OLD_D + '\n#ifndef V352_LSB\n#define V352_LSB 1     // 1 = 掩码字 LSB-first；读 WA 时翻 0 再发（单变量）\n#endif')

assert t.count('GatherMask(') == 0, 'GatherMask 应已全摘'
assert t.count('CreateVecIndex(') == 1, 'CreateVecIndex 应只剩恒等表那 1 处'
assert t.count('mk32w.GetValue') == 1
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = t.encode('utf-8')
MD5 = hashlib.md5(b).hexdigest().upper()
print('kernel  %d B  md5 %s  lines %d' % (len(b), MD5, t.count('\n') + 1))

NOTES = """# v352-maskword —— 第 152 炮（摘掉 `GatherMask` 压实，改标量扫掩码字）

## 1 为什么发这一发

只在第 151 炮 `v351-gm-inplace` **仍读 `Runtime Error` / `ACL error 507035`** 时才发。
那时 `GatherMask` 的**两种形态**（`dst≠src0` 与 in-place）都崩过，而 `CompareScalar` 本身是
第 145 炮 `v344` 真机 8/8 证过的（L1360 同位同形）⇒ 把「压实」这一步整个换成标量扫掩码字，
就能把病灶夹到"`CompareScalar` 之前"还是"`CompareScalar` 之后"。

## 2 预期

- **c3 `Pass`，c4–c6 出读数** ⇒ 病灶 = `GatherMask`/`CreateVecIndex` 这段压实（向量单元）；
  读 k 表（`build/_expect_150.py`）算档位。**这是最好的结果**。
- **c3 `Wrong Answer`** ⇒ 不崩了，但掩码字**位序**与假设相反（LSB-first 假设错）⇒ 翻 `V352_LSB=0` 再发一发。
- **c3 仍 `507035`** ⇒ 病灶在 `CompareScalar` 及其之前的向量段（`Adds/Mul/Add`、`Gather`）——
  但那三者都是 v332/v344 真机证过的 ⇒ 此时要把嫌疑转到"**这个函数被谁调用/参数**"上（例如 `qs0/qs1/nq`、
  `Gather` 的 `nvu`、`GNB` 的选择），而不是继续怀疑 API。
- `TLE` ⇒ 标量扫比预期贵（每查询 64 字 + 移位）⇒ 减 `GRID_QMAX` 轮次或抬块宽，别再动压缩形态。

## 3 读法

1. 首看 c3 三态；只要不崩就**逐格**报 µs 与 `t/tbest`（`build/_read_shot.py <sid>`，用实时 `best_time`）。
2. c4/c5/c6 与第 144 炮（12646.850 / 10340.127 / 9675.800 µs）逐格比。
3. c1/c2 必须在 45–50 / 13–20 µs 区间（它们走标量臂，本包不动）。

## 4 与 `v350` 的逐字差异（唯一变量 = 压实方式）

- 删除 `uint64_t selCnt`、`GatherMask(sel, ixs, …)`、以及 `sel.GetValue` 取值循环。
- 新增 `LocalTensor<uint32_t> mk32w = mk8.ReinterpretCast<uint32_t>();` + 掩码字扫描（`nw = ceil(nvu/32)`）。
- `CompareScalar`、平面搬运、距离向量化、`RadiusPut`、空槽收尾**逐字节未动**。
- UB 布局未动（`mk8`/`sel`/`ixs` 声明保留，仍与 v342/v350 逐位相同）。
"""
io.open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES  %d B' % len(NOTES.encode('utf-8')))
print('MD5=%s' % MD5)
