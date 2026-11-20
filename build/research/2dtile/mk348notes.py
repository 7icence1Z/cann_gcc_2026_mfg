# -*- coding: utf-8 -*-
"""生成 `ops/radius/v348-densefp16nb2048/NOTES.md`（**整篇重写**，不再沿用 v347 的正文）。

起因：`v348` 是 `copytree(v347)` 建的，`NOTES.md` 也一起被拷了过来 ⇒ 正文里写着
「本包 kernel 109544 B / md5 `6E676D13…` / 块宽 4096·2944」，**与磁盘上的本包不符**。
lead 05:40 已把 `v348` 降级为**参照物**（`v349` 改从 `v342` 打补丁建）⇒ 本包正文
不需要再继承 v347 的长篇推导，只要**如实**写清"它是什么、改了什么、证据到哪、为什么不发"。

保留的硬要求（门禁 S5）：必须含「预期」与「读法」两节。
"""
import hashlib
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v348-densefp16nb2048'

TXT = '''# v348-densefp16nb2048 —— `v347` 的**单变量回退**（稠密块宽 → 2048）；参照物，未发射

> **一句话**：把 `v347-densefp16` 里两处稠密块宽 `4096 / 2944` 压回 **`2048 / 2048`**，
> 让 `Gather` 的字节偏移上限从 **32760 / 35316 B** 落回 **16376 / 24564 B** 的已证包线内。
> 除此之外**一个字节不改**（同一函数、同一 API 序列、同一探针、同一清位、同一写序）。
> 它同时 = **`v342-densenb2048` 的 fp32 路 + 一条 fp16 稠密臂**（fp32 臂 UB 与 `v342` 逐位同数）。

| 项 | 值 |
|---|---|
| 基底 | `ops/radius/v347-densefp16`（kernel `109544` B，md5 `6E676D13870C588BC1A0FDAFAA48C172`） |
| 本包 kernel | **`110586` B，md5 `8CD7D79405135429DBC22C14C238EB97`，1895 行，crlf 0** |
| 唯一改动 | 两处 `enum { NB = … }` → **`enum { NB = 2048 };`**（fp32 `GrdChunk<DD>` + fp16 `GrdChunkH<DD>`）；另有两处**注释**块由"4864/3840→145152 B"改成"2048→82368/104768 B"（只落在 `//` 行） |
| `op_host/radius.cpp` / `radius_tiling.h` / `tiling_key_radius.h` | **与基底逐字节相同**（md5 见 §6） |
| UB 峰值（`ubcalc.py` 逐槽结算） | fp16 臂 DD=2 **82368 B (41.9 %)** / DD=3 **104768 B (53.3 %)**；fp32 臂 **74176 B (37.7 %)** / **92480 B (47.0 %)** |
| `Gather` 偏移上限 `(NB-1)*DD*4` | **16376 B / 24564 B**（= 第 140/144 炮 8/8 证过的包线） |
| 是否发过炮 | **没有**（`pre_submit` PASS；lead 已把它降级为参照物） |

---

## 1. 为什么有这个包：第 147 炮的 `ACL error 507035`

第 147 炮（`v340-gridgm`）**编译过**（⇒ `CreateVecIndex<int32_t>`、`GatherMask`、`CMPMODE::GT`
三样全部由真机背书），但**用例 3 读 `ACL error 507035`（vector core exception）** ⇒ 整表作废。
`v332 → v340` 的全文件 diff 只落在 `RadiusGridScan`，而里面只有一件事变了：**块宽**。

| 包 | 稠密块宽 NB（DD=2 / DD=3） | `Gather` 偏移上限 | UB 峰值 DD=2 / DD=3 | 判定 |
|---|---|---|---|---|
| `v332`（第 140/144 炮 8/8） | 2048 / 2048 | 16376 / **24564 B** | 74176 / 92480 B | ✅ 已证包线 |
| `v340`（147 炮） | 4864 / 3840 | 38904 / **46068 B** | 164608 / 164352 B | ❌ 超包线 87 % |
| `v347-densefp16` | 4096 / 2944 | 32760 / **35316 B** | fp16 156352 / 146112 B；fp32 164608 / 164352 B | ❌ 超包线，禁发 |
| **`v348`（本包）** | **2048 / 2048** | **16376 / 24564 B** | fp16 82368 / 104768 B；fp32 74176 / 92480 B | ✅ 恰在包线上 |
| `v346-gridfp16` | 2048 / 2048 | 16376 / 24564 B | 100288 / 120352 B | ✅ 在包线上 |
| `v342-densenb2048`（148 炮） | 2048 / 2048 | 16376 / 24564 B | 74176 / 92480 B | ✅ 在包线上 |

⇒ 本包的立项理由只有一条：**把 `v347` 的块宽压回包线**，于是"`v347` 到底是不是死在块宽"这件事
在本地就成了**可发的一颗棋子**（真机裁决仍是唯一裁决）。

## 2. 改动的精确位置（供人工复核，不靠脚本信任）

| 文件 | 行 | 改前 | 改后 |
|---|---|---|---|
| `op_kernel/radius.cpp` | **L988** | `enum { NB = (DD == 3) ? 3840 : 4864 };` | **`enum { NB = 2048 };`** |
| 同上 | **L1006** | `enum { NB = (DD == 3) ? 2944 : 4096 };` | **`enum { NB = 2048 };`** |
| 同上 | L977–978 附近的头部理由块、以及两个函数体内的"静态闸"注释块 | 写着 `4864/3840 → 145152 B (73.8 %)` 这类**已作废**数字 | 换成 2048 的实数与包线口径 |

`#if NRC_GM_PLANE`（= 0，死分支）里的 `enum { NB = (DD == 3) ? 6912 : 8192 };` **原样保留**
（它不参与本包任何一次分配；`NRC_GM_PLANE` 一旦改成 1，块宽问题会以另一种形态回来，见素材 §1 的表）。

## 3. 本地证据（三样仪器，全部可复跑）

```bash
python -B build/research/2dtile/denseH.py            # DENSEH_COL0=v348-densefp16nb2048；24 条 + bn=3 子集
python -B build/research/2dtile/denseH.py --msb      # 掩码位序翻成 MSB-first（测 31 位清位的两支）
python -B build/research/2dtile/denseH.py --bail     # 开工前钉 return false，验逃生口与基线逐字节相同
python -B build/research/2dtile/opinv2.py v348-densefp16nb2048 RadiusDenseScanHalf
python -B build/research/2dtile/ubcalc.py            # UB / 包线表
```

结果（col0 = 本包；col1 = `v340` 的 fp16 门控全扫 witness；col2 = `v346`；col3 = `v344`）：

* **反例合计 = 0**（`h01…h24` 全部 `col0 == col1` 逐 token 全等，`bn=3` 子集 `h07/h11/h13/h23` 亦 0 反例）；
* "新路真的跑过"的硬证据：`n >= 1024 但 cmp == 0 的用例 = 0`（`cmp` = `CompareScalar` 调用计数；
  门控 witness 那一列恒 0）⇒ 稠密函数在每个 `n >= 2048` 的用例上都执行了；
* `opinv2.py`（剥注释、按大括号配平取函数体）：`RadiusDenseScanHalf` 250 行，
  `CreateVecIndex=2 GatherMask=3 Gather=3 CompareScalar=3 CMPMODE::GT=2 Cast=1`；
  全文件 `CMPMODE::GT = 4`（fp16 臂 2 + fp32 臂 2）、`unsigned = 0`、`ReinterpretCast = 0`；
* 块宽从 4096/2944 到 2048 **语义中性**：三条 `Gather` 的偏移表 `ix[e] = e*(DD*4)` 与 `NB` 无关，
  `al = ((valid+63)/64)*64`、`nvu = valid` 也都只依赖 `valid`，不依赖块宽。

## 4. 预登记（**预期 / 读法**；本包未发射，条只为"万一要发"而写死）

**预期**：靶位按 147 炮更正 —— fp16 臂 = **`c7`（59.044 µs / 8.31×）**，`c3` 属 **fp32 网格臂**、与本包无关。
若发：`c7` 兑现线 **≤ 50 µs**；`c1/c2/c4/c5/c6/c8` 任一格移动 > 15 % 即回滚（本包只该动 fp16 稠密路）。

**读法**：
1. 先看**是否整表 `Pass`** —— 本包把风险从"块宽"换成了"fp16 稠密路从未上机"；
   一旦读到 `ACL error 507035`，**整表作废**（147 炮先例），此时**不能**把它当成"块宽被排除"的证据
   （块宽在 `v348` 里已经压到 2048，再炸就不是块宽）；
2. `c7` 的 `t/tbest` 绝对变化必须逐格报（`8.31× → ?`），不许只报均分；
3. 若 `c7` 不动（±15 % 内）而 `Pass` ⇒ fp16 臂的门（`n >= 1024`）没命中，或该格 `n < 1024` ⇒ 下探门限，
   **不要**据此否定"稠密化"这件事（`h01…h24` 是构造性 no-op 的旁证）；
4. 若 `c1/c2` 有位移 ⇒ 说明改动溢出了 fp16 稠密路（本包只改 `NB` 常量，理论上不可能），先查 host 侧有没有别的差异。

## 5. 体位：**已降级为参照物（lead 05:40 决定）**

`v348` 的 fp32 臂与 `v342`（148 炮）**同形同计数**，但**不是同一串字节**：槽命名、`#if !NRC_GM_PLANE`
包法、字面量后缀（`!= 0u` vs `!= 0`）、以及注释四类装饰差异都在。按 147 炮的教训（"签名同形 ≠ 同物"），
149 炮改为 **`v349-densefp16-on-v342`**：从 `v342` `copytree` 后**只插入** `GrdChunkH` + `RadiusDenseScanHalf`
+ 一行 dispatch，`RadiusGridScan` 段落 `sha256` 与 `v342` **逐字节相同**（装配器
`build/research/2dtile/mk349.py` 自带该断言，未运行）。
⇒ **本包从此只读**：不进发射队列，不改文件，只作"fp16 稠密路能否在 2048 块宽下成立"的本地旁证。

## 6. 四个上传文件的 md5

| 文件 | md5 | 字节 |
|---|---|---|
{mdrows}
（`op_host` / 两个 `tiling*.h` 与 `v347` / `v346` / `v342` **完全同源**。）

## 7. 仪器边界（今晚新增，比本包本身重要）

`pre_submit.py` 对**向量段无感**：`#define RADIUS_HAVE_VEC 1` 写在 `[CORE-BEGIN]` **之前**，
而 hostsim 只抽 `[CORE-BEGIN]..[CORE-END]` ⇒ 它抽出的正文里**没有这个宏** ⇒ 整个向量段被预处理掉
⇒ **连语法错误都查不出来**。实测：本包曾有一版是 `enum { NB = 2048; }`（大括号里多一个分号），
门禁 **`RESULT: PASS`（S1–S6 全绿）**，是 `denseH.py` 真编译整份 core 才报出
`error: expected declaration before '}}'`。
⇒ **纪律**：向量段的任何改动，门禁 PASS 之后必须再过一次真编译（`denseH.py`、或 lead 的
`build/_syn342.py` 那种 `gcc -c` 语法闸），否则 PASS 只是标量段的 PASS。
'''


def md5(b):
    return hashlib.md5(b).hexdigest().upper()


def main():
    d = os.path.join(ROOT, 'ops', 'radius', PKG)
    rows = []
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        b = io.open(os.path.join(d, rel), 'rb').read()
        rows.append('| `%s` | `%s` | %d |' % (rel, md5(b), len(b)))
    txt = TXT.replace('{mdrows}', '\n'.join(rows)).replace('\r\n', '\n')
    p = os.path.join(d, 'NOTES.md')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    b = txt.encode('utf-8')
    ctrl = [c for c in b if c < 0x20 and c not in (0x0a, 0x09)]
    print('NOTES.md %d B  crlf %d  ctrl %d  md5 %s' % (len(b), txt.count('\r\n'), len(ctrl), md5(b)))
    for kw in ('预期', '读法', '507035', '24564'):
        print('  含 %-8s %s' % (kw, 'YES' if kw in txt else 'NO'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
