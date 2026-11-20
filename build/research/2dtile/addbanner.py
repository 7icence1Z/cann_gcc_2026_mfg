# -*- coding: utf-8 -*-
"""给 `v346` / `v347` 的 NOTES.md 顶部加一段**更正横幅**（幂等，重复运行不会叠加）。

为什么用"横幅"而不是改正文：这两份 NOTES 是 29103 B / 23515 B 的长文，正文里 §4/§8/§11
多处写着「主靶 c3」，而 lead 在 05:10 用第 147 炮真机读数**推翻了这条映射**：
  * c3 ∈ **fp32 网格臂**（147 炮：用例 3 崩在网格内层）；
  * fp16 臂的格是 **c7 = 59.044 µs / 8.31×**。
逐处改写长文容易漏、也容易被"改错了"（这几份文档已经救过两次自己的错），
⇒ 一律在顶部立一块**比正文优先级更高**的更正牌，正文的「靶 c3」按"靶 c7"读。

同时把第 147 炮换来的**块宽包线**（`Gather` 字节偏移 `(NB-1)*DD*4 <= 24564 B`）作为一张表钉在这里，
三个包（v346 / v347 / v348）一次列全，避免下次再出现"签名同形就当同物"。
"""
import hashlib
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
OPS = os.path.join(ROOT, 'ops', 'radius')
MARK = '<!-- C7-BANNER v1 -->'

BANNER = '''{mark}
> # 🔴 读前必读（2026-11-20 05:55 更正 —— 本文件正文里的「靶 c3」一律按「靶 c7」读）
>
> **① 靶位更正（第 147 炮真机钉死）**：`c3` / `c4` / `c5` / `c6` 四格走的是 **fp32 网格臂**
> （147 炮：用例 1/2 走标量臂全 `Pass`、**用例 3 崩在网格内层** ⇒ c3 进的就是网格路）。
> ⇒ **fp16 臂的格是 `c7`（59.044 µs / 8.31×）**，`c3`（2042.967 µs / 37.98×）与本包**无关**，
> 由 `v342-densenb2048` 那条线（g5）负责。本文件正文 §4 的「主靶 c3」表、§5 的「≥1900 µs 门限未命中」
> 判读口径、§11 的「c3 应从 2042.967 往 600 µs 走」全部**按 c7 读**：c7 的兑现线是 **≤ 50 µs**，
> 变慢 > 15 % 即回滚。**给本包记 c3 的账一律作废。**
>
> **② 第 147 炮 = `ACL error 507035`（vector core exception）的归因与包线**：
> `v332`（第 140/144 炮 8/8）用的是 `NB = 2048`，其 `Gather` 字节偏移上限 = `(NB-1)*DD*4 = 24564 B`（DD=3）
> ⇒ 把它当**已证包线**。抬块宽前先算这张表：
>
> | 包 | 稠密块宽 NB（DD=2 / DD=3） | `Gather` 偏移上限 | UB 峰值 DD=2 / DD=3 | 判定 |
> |---|---|---|---|---|
> | `v332`（8/8 基准） | 2048 / 2048 | 16376 / **24564 B** | 74176 / 92480 B | ✅ 已证 |
> | `v340`（147 炮，炸） | 4864 / 3840 | 38904 / **46068 B** | 164608 / 164352 B | ❌ 超包线 87 % |
> | `v347-densefp16` | 4096 / 2944 | 32760 / **35316 B** | fp16 156352 / 146112 B；fp32 164608 / 164352 B | ❌ **超包线，禁发** |
> | `v348-densefp16nb2048` | 2048 / 2048 | 16376 / **24564 B** | fp16 82368 / 104768 B；fp32 74176 / 92480 B | ✅ 在包线上 |
> | `v346-gridfp16`（本包） | 2048 / 2048 | 16376 / **24564 B** | fp16 100288 / 120352 B | ✅ 在包线上 |
> | `v342-densenb2048` | 2048 / 2048 | 16376 / 24564 B | 74176 / 92480 B | ✅ 在包线上（148 炮） |
>
> **③ 本包的体位**：{stance}
>
> **④ 仪器纪律（今晚新增）**：`pre_submit.py` 对**向量段无感** —— `#define RADIUS_HAVE_VEC 1` 在
> `[CORE-BEGIN]` 之前 ⇒ hostsim 的 TU 里没有这个宏 ⇒ 整段向量代码被预处理掉，**连语法错误都查不出来**。
> 实测：`v348` 曾有一版写着 `enum {{ NB = 2048; }}`（大括号里多一个分号）⇒ 门禁 **PASS**，
> 是 `denseH.py`（真编译整份 core）报的 `error: expected declaration before '}}'`。
> ⇒ 本包的任何改动，**门禁 PASS 之后必须再过一遍真编译**（`denseH.py` 或 `opinv2.py` 同款 TU）。
> 另：`build/research/2dtile/opinv2.py` 是**剥注释**的逐函数 API 统计器，凡"某函数里 `CMPMODE::GT = 0`"
> 这类断言都必须用它复算（注释里大量出现 API 名，不剥注释会数出假阳性）。
'''

STANCE = {
    'v346-gridfp16':
        '**唯一"结构上免疫 147 那一类"的 fp16 载体** —— `opinv2.py`（剥注释、按大括号配平取函数体）实测：\n'
        '> `RadiusGridScanHalf` 333 行里 `CreateVecIndex / GatherMask / CompareScalar / CMPMODE::GT` **全为 0**，\n'
        '> 只有 `Gather=3`（`uint32` 偏移表，第 140/144 炮 8/8 证过）+ `DataCopy=1` + `Cast=1`。\n'
        '> ⇒ 它**不碰** 147 炮里被怀疑的那三样。本包块宽 2048、偏移恰在包线上、门禁 PASS、`denseH` 0 反例，**随时可发**。',
    'v347-densefp16':
        '**冻结，禁发**：kernel md5 `6E676D13…` 一字不动（dtype 合法性已由 147 炮编译过背书），\n'
        '> 但块宽 4096/2944 ⇒ `Gather` 偏移 32760 / **35316 B**，**超出已证包线 24564 B**，与 v340 同一条死因。\n'
        '> 本包的唯一价值 = **147 炮的 `CMPMODE::GT` 真机背书的载体**（`cmp340.py`：与 g5 修好的 v340 逐行比对，\n'
        '> `CreateVecIndex` 2/2、`GatherMask` 3/3、`CompareScalar` 3/3、`Gather` 3/3 **逐字节相同**，2 条 `GT` 同形）。',
    'v348-densefp16nb2048':
        '`v347` 的**单变量回退**（稠密 `NB` 4096/2944 → 2048/2048），偏移落回 16376 / 24564 B 包线内，\n'
        '> UB 与 `v342` 的 fp32 臂逐位同数（74176 / 92480 B）⇒ 是"`v342` 的 fp32 路 + 一条 fp16 稠密臂"。\n'
        '> **lead 已把它降级为参照物**（`v349` 改从 `v342` 打补丁建，保证 148 炮真机验过的 fp32 字节序列不变），\n'
        '> 本包从此只读。',
}


def banner(pkg):
    return BANNER.format(mark=MARK, stance=STANCE[pkg])


def main():
    rc = 0
    for pkg in ('v346-gridfp16', 'v347-densefp16', 'v348-densefp16nb2048'):
        p = os.path.join(OPS, pkg, 'NOTES.md')
        if not os.path.exists(p):
            print('%-26s MISSING' % pkg)
            rc = 1
            continue
        b = io.open(p, 'rb').read()
        t = b.decode('utf-8')
        if MARK in t:
            print('%-26s 已有横幅，跳过（%d B）' % (pkg, len(b)))
            continue
        t2 = banner(pkg) + '\n' + t
        t2 = t2.replace('\r\n', '\n')
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t2)
        b2 = t2.encode('utf-8')
        ctrl = [c for c in b2 if c < 0x20 and c not in (0x0a, 0x09)]
        print('%-26s %d B → %d B  crlf %d  ctrl %d  md5 %s' %
              (pkg, len(b), len(b2), t2.count('\r\n'), len(ctrl),
               hashlib.md5(b2).hexdigest().upper()))
    return rc


if __name__ == '__main__':
    sys.exit(main())
