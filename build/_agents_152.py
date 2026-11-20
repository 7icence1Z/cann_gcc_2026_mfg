# -*- coding: utf-8 -*-
"""把 AGENTS.md §0 顶部的现状块整段换成 2026-11-20 06:40 的新块。

块边界：以「> # 🚀🚀🚀 2026-11-20 06:05」开头，到其后第一条「> ---」为止（含）。
预算：AGENTS.md 上限 65536 B（超出会被静默截断），必须断言。
"""
import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
P = os.path.join(ROOT, 'AGENTS.md')
BUDGET = 65536

t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
lines = t.split('\n')

i0 = next(k for k, l in enumerate(lines) if l.startswith('> # 🚀🚀🚀 2026-11-20 06:05'))
i1 = next(k for k in range(i0 + 1, len(lines)) if lines[k].strip() == '> ---')
old = '\n'.join(lines[i0:i1 + 1])
print('old block %d lines, %d B' % (i1 - i0 + 1, len(old.encode('utf-8'))))

NEW = '''> # 🚀🚀🚀 2026-11-20 06:40 **两发连崩后定罪 = `CompareScalar` 要 256 B 对齐（官方 L15 逐字写着）；第 152 炮 `v354-al256` 06:56 已武装**
>
> 台账 **150 炮**（`shots_verify` ⇒ `OK 台账三要素: 150 / 150`）。
> **最好的一发 = 第 144 炮 `v332-gridtile-fp32`**（sid `6aff4cec85ad43bbe0199842`，03:24:26，8/8 `Pass`）
>
> | 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
> |---|---|---|---|---|---|---|---|---|
> | 我们 µs（第 144 炮） | 46.247 | 17.203 | 2042.967 | **12646.850** | **10340.127** | 9675.800 | 56.607 | 13.537 |
> | 官方 `tbest` µs（**实时**） | 7.087 | 5.350 | 53.861 | **223.071** | **183.357** | **112.717** | 7.107 | 5.177 |
> | `t/tbest` | 6.53× | 3.22× | **37.93×** | **56.69×** | **56.39×** | **85.84×** | 7.96× | 2.61× |
>
> ★ 真机接口每格自带**实时** `best_time`（`build/_read_shot.py <sid|latest>` 直接打印）。
> ⇒ 衍生均分按实时 tbest = **15.77**；**「c4 ALU 地板 450 µs」已被实时 tbest 否掉**（别人已到 223 µs
> ⇒ 我们缺的是**算法族**，不是参数）。兑现阶梯 `build/_expect_150.py`（网格四格同乘 k）：
> k=0.2 ⇒ 18.42 / 0.1 ⇒ 20.83 / 0.05 ⇒ 25.78 / 0.03 ⇒ **35.28** / 0.02 ⇒ 48.23。
>
> ## ✅ 定罪：`CompareScalar` 的 src/dst 要求 **256 B 对齐**
>
> 第 150 炮（`GatherMask` `dst≠src0`）、第 151 炮（**in-place** = `v344` 逐字原样）**都崩 c3 `507035`**
> ⇒ 压实调用的「形状」无罪。逐项对账后剩下的唯一量差 = **UB 槽位取整**。官方同题 kernel
> [`kernels__op_kernel__radius.cpp`](build/refhunt/_driving/kernels__op_kernel__radius.cpp) **L15** 逐字：
> `constexpr uint32_t ALIGN_NUM_64 = 64; // CompareScalar function requires 256B alignment.`
>
> | 包 | 用 `CompareScalar` | 槽位 256 B 对齐 | 真机 |
> |---|---|---|---|
> | 第 144 炮 `v332-gridtile-fp32` | **否** | 否（64 B） | **8/8 Pass** |
> | 第 145 炮 `v344-seggm-grid` | 是 | **是**（`cur=0` 起、槽宽 `NB*4=8192`） | **8/8 Pass** |
> | 第 150/151 炮 `v350`/`v351` | 是 | **否**：`LV_MK=288` ⇒ `oC0=320`，整条布局偏 64 B | **c3 `507035`** |
>
> `v344` 的取整是 `+31u) & ~31u`（32 B），它**没证明** 32 B 够 —— 它的槽位碰巧全落在 256 B 边界上。
>
> - **第 152 炮 `v354-al256`**（md5 `60D1DEB7CB32604460963DD5776BFEAA`，92277 B，门禁 PASS + 真编译 `rc=0`）
>   06:56:00 已武装：**唯一变量 = 14 处槽位起点 `63u` → `255u`**（`LV_MK` 仍是 288）。UB 峰值 74752/92672 B。
> - **第 153 炮备选 `v353-bigmk`**（md5 `2A0430B05E3B2620E76731F66A54FDDD`，作图：`LV_MK` 288 → 1024 = v344 同值；
>   它**顺带**也让槽位落回 256 B 边界）⇒ 若 152 仍崩，先发它确认「掩码落点大小」这一支。
> - **第 152 炮三态读法**：c3 `Pass` ⇒ 定罪成立、稠密扫跑通 ⇒ 按 k 表算档位并**逐格**报 `t/tbest`；
>   c3 仍 `507035` ⇒ 对齐无罪 ⇒ 发 `v353-bigmk`；c3 `Wrong Answer` ⇒ 不崩但语义错 ⇒ 查槽号/自剔除/截断。
>   c1/c2 必须留在 45–50 / 13–20 µs（另一条臂，本包不动）。
>
> ## 四条已钉死的硬事实（不变）
> ① **c4/c5/c6 的病灶是「每条查询扫全部点」这件事本身** —— 网格桶改的是「要扫多少」，第一次真正换算法族。
> ② **网格臂 = c3/c4/c5/c6 四格**（147 炮真机钉死）；**c7 = fp16 臂**（139→140 炮 1.59×）。
> ③ 早退轴按「已饱和」结案；成本模型 = 「每候选 5 cycles 标量散列 vs 顺序向量 0.047 cycles/元素」。
> ④ 门控上限 `f ≈ 0.25` 与「少调用」仍关闭（143 炮砍到 ~0.29×，c4 一动不动）。
> ⑤ **`RadiusGridScan` 只在 `!FP16 && !a.seg && a.n >= 2048` 进**（`v332` L1298–1302）⇒ c1 走 `RadiusVecGateScan`、
>   c2/c8 走 v325 原路、c7 走 `RadiusVecGateScanHalf`。**稠密压实一旦跑通，同样能改这四格**（它们也在逐点标量复核）。
>
> **发炮纪律**：过夜窗口相邻两发 **≥ 30 min**，按**上一发真实时刻**算。**宁可空过窗口，也不发已知会负的机制。**
> **AscendC 调用签名一律逐字抄「本仓真机编过的那一版」（v332/v344/官方 265 行），不抄桩、不凭记忆。**
> **对齐纪律（新）：UB 槽位起点按 256 B 取整**；`CompareScalar`/`GatherMask` 的 src/dst 尤其。
> `RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim 从不编译向量段 ⇒ **S1–S6 全绿不证明真机能编过**
> （每次改向量段必须另跑 `build/_syn342.py` 真编译）。
> 剩余额度约 **34 发**（11-20 已用 16 发：137–152）。报账**逐格列 `t/tbest` 的绝对变化**，不许只报均分。
>
> ---'''

new_lines = NEW.split('\n')
out = '\n'.join(lines[:i0] + new_lines + lines[i1 + 1:])
nb = len(out.encode('utf-8'))
print('new block %d lines, %d B' % (len(new_lines), len(NEW.encode('utf-8'))))
print('AGENTS.md -> %d B (budget %d, headroom %d)' % (nb, BUDGET, BUDGET - nb))
assert nb <= BUDGET, nb
assert '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
print('written')
