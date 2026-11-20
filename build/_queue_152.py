# -*- coding: utf-8 -*-
"""给 `build/overnight/QUEUE_1120.md` 追加 §7.10.7：两发连崩后的定罪 + 第 152/153 炮安排。"""
import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '### 7.10.9' not in t

ADD = '''
### 7.10.9 **定罪：`CompareScalar` 的 src/dst 要求 256 B 对齐**（06:40，两发连崩之后的收敛）

#### 两发连崩的读数

| 炮 | 包 | c1 | c2 | c3 | c4–c8 |
|---|---|---|---|---|---|
| 150 | `v350-noprobe1` | Pass 45.107 | Pass 14.347 | **Runtime Error 507035** | Skipped |
| 151 | `v351-gm-inplace` | Pass 48.494 | Pass 17.780 | **Runtime Error 507035** | Skipped |

`v351` 的压实调用是 **in-place**，与 `v344`（第 145 炮，真机 8/8）**逐字同形**；`v350` 是 `dst≠src0`。
两种写法都崩 ⇒ **「`GatherMask` 怎么写」这条轴整个关掉**（连同"探针 1 / 独立 `mk32` 句柄 / 标量清掩码位"三处也一并洗清，
因为 `v351` 里根本没有它们）。

#### 定罪依据（官方源码逐字）

`build/refhunt/_driving/kernels__op_kernel__radius.cpp` **L15**：

```
constexpr uint32_t ALIGN_NUM_64 = 64; // CompareScalar function requires 256B alignment.
```

**`CompareScalar` 要求 256 B 对齐**（不是 32 B、也不是 64 B）。三发真机读数与这条完全自洽：

| 包 | 用 `CompareScalar` | 槽位是否 256 B 对齐 | 真机 |
|---|---|---|---|
| 第 144 炮 `v332-gridtile-fp32` | **否**（网格表 + `Gather` 标量复核） | 否（我们按 64 B 取整） | **8/8 Pass** |
| 第 145 炮 `v344-seggm-grid` | 是 | **是**（起点 `cur=0`、槽宽 `NB*4 = 8192 B` ⇒ 全是 256 的倍数） | **8/8 Pass** |
| 第 150/151 炮 `v350`/`v351` | 是 | **否**：`LV_MK = 288` ⇒ `oC0 = 320`，整条布局**偏 64 B** | **c3 `507035`** |

关键一点：`v344` 的取整原文是 `+ 31u) & ~31u`（32 B），**它没有证明 32 B 够** ——
它只是碰巧让所有槽位落在 256 B 边界上（起点 0、槽宽全是 8192 的倍数）。
我方 `LV_MK = ((2048/8)+32+31)/32*32 = 288`，取整后 `320`，`320 mod 256 = 64`
⇒ 从 `oC0` 开始每一个槽都偏 64 B ⇒ **`CompareScalar(mk8, d2, …)` 的 `d2` 未 256 B 对齐 ⇒ vector core exception。**

#### 第 152 炮 = `v354-al256`（06:56:00 已武装）

- **唯一变量**：14 处槽位起点 `(cur + X + 63u) & ~63u` → **`(cur + X + 255u) & ~255u`**（`LV_MK` 仍是 288）。
- kernel 92277 B，md5 `60D1DEB7CB32604460963DD5776BFEAA`；门禁 `RESULT: PASS`（S4 `64/519`、S6 同 `v351`）；
  `build/_syn342.py` 真编译 `rc=0 core=57633 B tu=84691 B`（**向量段确实进了 TU**）。
- UB 峰值：`DD=2` 74752 B / `DD=3` 92672 B，闸门 188 KB 复核通过（`GRID_QMAX = 512`）。
- 三态读法：c3 `Pass` ⇒ 定罪成立、稠密扫跑通 ⇒ 按 k 表算档位并**逐格**报 `t/tbest`；
  c3 仍 `507035` ⇒ 对齐无罪 ⇒ 发 `v353-bigmk`（`LV_MK` 288 → 1024，= `v344` 同值，**顺带**也会让槽位落回 256 B 边界，
  所以它是"掩码落点大小"与"对齐"两支的交集包，单发能分开"对齐是不是唯一原因"）；
  c3 `Wrong Answer` ⇒ 不崩了但语义错 ⇒ 按相等 / 槽号 / 自剔除三处二分。

#### 沉淀成纪律（写进 `AGENTS.md` §0 与 §9）

- **UB 槽位起点一律按 256 B 取整**；凡是要喂 `CompareScalar` / `GatherMask` 的 src/dst 尤其。
- 本次三发（`v335`/`v342`/`v350`/`v351`）白烧约 4 发额度的根因是：**照抄了调用"形状"，没照抄调用"环境"**
  （对齐、缓冲尺寸这些没写在调用里、但写在宿主代码里的前提）。⇒ 抄官方/抄自己真机 8/8 的包时，
  **必须连着它所在的布局代码一起抄**，不能只抄那三行。
'''

out = t.rstrip('\n') + '\n' + ADD
assert '\\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
print('QUEUE_1120.md -> %d B' % len(out.encode('utf-8')))
