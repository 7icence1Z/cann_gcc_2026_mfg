# -*- coding: utf-8 -*-
"""重写 AGENTS.md 的 §0 顶部块：**撤销「256 B 对齐」定罪**（第 152 炮已证伪），换上新的定罪方向。

同一脚本顺手保证：无控制字符、LF、并打印体积变化（本文件有 65536 B 注入预算，超了尾部会被静默截断）。
"""
import io, sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\AGENTS.md'

NEW = r'''## 0. 一句话现状（**2026-11-20 07:06：`256 B 对齐`定罪已被第 152 炮**证伪**；连崩六发的病灶改判为「`CompareScalar` / `GatherMask` / `CreateVecIndex` 在真机上**从未成功执行过**」；第 153 炮 `v355-mkword-novec` 07:26:30 已武装** —— 只读下面第一个 🚀 块）

> # 🚀🚀🚀 2026-11-20 07:06 **`256 B 对齐`无罪（152 炮仍崩 c3）；新定罪 = 压实三件套「真机零次成功执行」；153 炮已武装**
>
> 台账 **152 炮**。**最好的一发仍是第 144 炮 `v332-gridtile-fp32`**（sid `6aff4cec85ad43bbe0199842`，03:24:26，8/8 `Pass`）
>
> | 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
> |---|---|---|---|---|---|---|---|---|
> | 我们 µs（第 144 炮） | 46.247 | 17.203 | 2042.967 | **12646.850** | **10340.127** | 9675.800 | 56.607 | 13.537 |
> | 官方 `tbest` µs（**实时**） | 7.087 | 5.350 | **53.134** | **223.071** | **183.357** | **112.717** | 7.107 | 5.177 |
> | `t/tbest` | 6.53× | 3.22× | **38.45×** | **56.69×** | **56.39×** | **85.84×** | 7.97× | 2.61× |
>
> 衍生均分按实时 tbest = **15.77**（`build/_read_shot.py <sid|latest>` 每次现算，别抄旧数）。
> 兑现阶梯 `build/_expect_150.py`（网格四格同乘 k）：k=0.2 ⇒ 18.42 / **0.1 ⇒ 20.83** / 0.05 ⇒ 25.78 / 0.03 ⇒ 35.28 / 0.02 ⇒ 48.23。
>
> ## ⛔ 已作废的两个前提（不要再引用）
>
> 1. **「`CompareScalar` 要 256 B 对齐」= 假。** 第 152 炮 `v354-al256`（14 处槽位起点 `63u→255u`，`_v354_layout.py` 独立复算过全部 ≡0 mod 256）**照样崩 c3 `507035`**。官方 L15 那句注释只是 API 用法提示，不是我们能用的因果。
> 2. **「`v344` 是压实模板、真机证过」= 假。** `v344-seggm-grid/NOTES.md` §7.3 逐字：**「`seg` 臂仍未被测到 ⇒ 这条轴的状态是未测，不是已闭」**。它的钩子要求 `!FP16 && a.seg && a.probe && n>=256 && xbe>xb`，而**每一格都与这个合取式矛盾**（c3 是 `!seg` fp32、c8 被 `gate322` 关 probe）⇒ **`v344` 的 8/8 对 `CompareScalar`/`GatherMask` 零证明力**。同理 `v332` L562 自认「`CreateVecIndex` 在 127.0.0.1 之外无处可验，本发不赌」。
>
> ## 🔊 现在只剩这一个事实：压实三件套真机从未成功跑过
>
> 凡是**真的进到**稠密内层的包，**无一例外**崩在 c3 `ACL error 507035`（vector core exception / `returncode=2`）：
>
> | 炮 | 包 | 新引入的东西 | 真机 |
> |---|---|---|---|
> | 147 | `v340-gridgm` | `CompareScalar`+`GatherMask`+`CreateVecIndex`（`dst≠src0`） | c3 `507035` |
> | 148 | `v342-densenb2048` | 同上，NB=3840/4864 | c3 `507035` |
> | 149 | `v350-noprobe1` | 同 147，删探针 | c3 `507035` |
> | 150 | `v351-gm-inplace` | **in-place** `GatherMask(ixs,ixs,..)` | c3 `507035` |
> | 151 | `v354-al256` | 槽位 256 B 取整 | c3 `507035` |
> | 145 | `v344-seggm-grid` | （同样三件套，但钩子不可达） | **8/8 Pass**（伪） |
>
> 已排除：`dst`/`src0` 是否同址（两向都崩）、掩码缓冲 288 B ≥ 2048 bit 的 256 B（`v353-bigmk` 因此**作废，不要再发**）、UB 槽位 64 B vs 256 B（都崩）。
> **唯一还没被单独摘掉的 = `CompareScalar`。** 第 153 炮就是最后一步二分（见下）。
>
> ## 🎯 第 153 炮 `v355-mkword-novec`（md5 `9614A3F9E9C8989C5FA625209D223F81`，93062 B，门禁 PASS，`_syn342.py` `rc=0`）07:26:30 已武装
>
> 血统：`v352-maskword`（已把 `GatherMask` **整块摘掉**，改成「标量扫 32 位掩码字 + 按位展开」）+ **只删顶层 `CreateVecIndex` 一行**（`GatherMask` 一走它就无消费者 = 纯死代码）。
> ⇒ 内层剩下的**全部**是第 144 炮 8/8 验过的形态（`DataCopy`+`Gather`+`Duplicate`+`Adds/Mul/Add`+`SetValue`/`GetValue`），**唯一未证的只剩 `CompareScalar`**。
>
> | c3 读数 | 判决 | 下一步 |
> |---|---|---|
> | 仍 `507035` | **`CompareScalar` 定罪**（或掩码缓冲口径） | 不再调参；换命中判据（向量 `Select`/`ReduceSum` 系）或回到 v332 标量复核、改打写端 |
> | `Pass` | 稠密扫首次跑通，`CreateVecIndex`+`GatherMask` 一并脱罪 | 按 k 表逐格对账、**逐格**报 `t/tbest` 绝对变化 |
> | `Wrong Answer` | 不崩但语义错 | 只翻 `V352_LSB` 0/1（掩码位序），单变量再发 |
>
> c1/c2 必须留在 45–50 / 13–20 µs（走另一条臂，本包对其构造性 no-op）；漂 >±10% 则本发归因失效。
>
> ## 四条已钉死的硬事实（不变）
> ① **c4/c5/c6 的病灶是「每条查询扫全部点」这件事本身** —— 网格桶改的是「要扫多少」，第一次真正换算法族。
> ② **网格臂 = c3/c4/c5/c6 四格**（147 炮真机钉死）；**c7 = fp16 臂**（139→140 炮 1.59×）。
> ③ 早退轴按「已饱和」结案；成本模型 = 「每候选 5 cycles 标量散列 vs 顺序向量 0.047 cycles/元素」。
> ④ 门控上限 `f ≈ 0.25` 与「少调用」仍关闭（143 炮砍到 ~0.29×，c4 一动不动）。
> ⑤ **`RadiusGridScan` 只在 `!FP16 && !a.seg && a.n >= 2048` 进**（`v332` L1298–1302）⇒ c1 走 `RadiusVecGateScan`、
>   c2/c8 走 v325 原路、c7 走 `RadiusVecGateScanHalf`。**稠密扫一旦跑通，同样能改这四格**（它们也在逐点标量复核）。
> ⑥ 写端（`RadiusPut`：标量 int64 GM 写 + 每槽 4 次范围判断，随 `m·K`）**一字未动**；若 c3 通了而 c4–c6 的 k≈1.0，说明瓶颈在写不在扫。
>
> **发炮纪律**：过夜窗口相邻两发 **≥ 30 min**，按**上一发真实时刻**算。**宁可空过窗口，也不发已知会负的机制。**
> **AscendC 调用签名一律逐字抄「本仓真机编过的那一版」（`v332` / 官方 265 行），不抄桩、不凭记忆。**
> **「真机编过」≠「真机跑过」**：`_syn342.py` 用自写 shim，本地**没有**任何 CANN 头 ⇒ 它只证明语法。
> `RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim 从不编译向量段 ⇒ **S1–S6 全绿不证明真机能编过**
> （每次改向量段必须另跑 `build/_syn342.py`）。
> 剩余额度约 **33 发**（11-20 已用 17 发：137–152）。报账**逐格列 `t/tbest` 的绝对变化**，不许只报均分。'''

lines = io.open(P, encoding='utf-8', newline='').read().split('\n')
s = next(i for i, l in enumerate(lines) if l.startswith('## 0. 一句话现状'))
e = next(i for i in range(s, len(lines)) if lines[i] == '>' and lines[i + 1] == '> ---')
old_bytes = sum(len(l.encode('utf-8')) + 1 for l in lines[s:e])
print('替换 line %d..%d（%d 行 / %d B）' % (s + 1, e, e - s, old_bytes))

new_lines = NEW.split('\n')
new_bytes = sum(len(l.encode('utf-8')) + 1 for l in new_lines)
print('新块 %d 行 / %d B  ⇒ 净 %+d B' % (len(new_lines), new_bytes, new_bytes - old_bytes))

out = lines[:s] + new_lines + lines[e:]
txt = '\n'.join(out)
ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, 'ABORT ctrl %r' % ctrl[:8]
assert '\r' not in txt
io.open(P, 'w', encoding='utf-8', newline='\n').write(txt)
sz = len(txt.encode('utf-8'))
print('AGENTS.md 新体积 = %d B （注入预算 65536 B，余量 %d B）' % (sz, 65536 - sz))
