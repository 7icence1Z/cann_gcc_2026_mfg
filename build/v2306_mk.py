# -*- coding: utf-8 -*-
"""v2306-c3-fast 生成器（幂等）。

血统：ops/radius/v2304-c6-batchcast/（= v2285 + 整池 spOK 解锁 + 整批一次 Cast）
唯一变量（**一行**，`RadiusGlobalCSR` 的 `postS` 闸）：
    `postS = spOK && !useHalo && (DD==3 ? qn<=16 : qn<=8)`
 -> `postS = spOK && !useHalo && !((DD==2) && FP16) && (DD==3 ? qn<=16 : qn<=8)`

为什么：c3（`DD==2 ∧ FP16`）的 `qn` 结构性只有 2~3 条/格（实测 512 查询摊到 233 个格组、
`nb` p50 = 2），于是 `qn <= 8` 恒真 ⇒ `postS` 恒真 ⇒ **每条查询**走 `u.dd` 上的纯标量希尔排序
（`GetValue/SetValue` 7.4 cycle/次），并且把整池向量排序 `RadiusSortPoolG` 整段跳过。
`postS` 一关：整池排一次（`al ≈ 576` lane，按 `nb` 摊），逐查询只剩 `GatherMask` + 一次 `Cast`
—— 即 c6 已经在跑的那条腿（`v2304` 里 100% 的 c6 查询走它，判题 8/8）。

用法：python -B build\\v2306_mk.py
"""
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2304-c6-batchcast')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2306-c3-fast')

FILES = [
    ('op_kernel/radius.cpp', 'df7329fc8a9486c87d384919494e6bb0'),
    ('op_host/radius.cpp', '3a9117f4cbec71b55c9dc38203abcd38'),
    ('op_kernel/radius_tiling.h', '1036a15004028cf2b3069319c56a7618'),
    ('op_kernel/tiling_key_radius.h', 'afada4ae46bf3485043760dd0bd40bde'),
]

OLD = ('            const bool postS = spOK && (!useHalo) && (((DD) == 3) ? (qn <= 16) : (qn <= 8));')

NEW = """            // ===== [v2306 · C3POSTS] c3 档关闭 `postS`：把逐查询标量希尔排序换成整池向量排序 =====
            //   [机制] `postS` 的本意是"批太小就不值得整池排一次，逐查询排那几个命中更省"。
            //     但 c3（`DD==2 ∧ FP16 ∧ k=64 ∧ n=16385`）实测 `qn` p50 = 2、`nb` p50 = 2、
            //     512 条查询摊到 **233 个格组** ⇒ `qn <= 8` 恒真 ⇒ `postS` 恒真 ⇒
            //     L5122 的 `RadiusSortPoolG`（整池排一次）被整段跳过，改由 L5254 的
            //     `u.dd` 希尔排序对**每条查询的全部命中**做纯标量插入/移位
            //     （每元素 2~3 次 UB 标量访问，各 7.4 cycle）。
            //   [代价对比] 关掉后：整池 `al ≈ 576 lane` 排一次 ⇒ 按 `nb≈2.6` 摊 ≈ 400~700/查询；
            //     留住的是逐查询 `GatherMask(al)` + 一次 `Cast(nc8 <= 32)`（c6 已判题 8/8 在跑的那条腿）。
            //     省掉的是 `hn ≈ k` 个元素的希尔排序（`hn^1.25` 次比较 x 2~3 次标量访问 ≈ 3~6k cycle/查询）。
            //   [为什么不影响别的格] `DD==3` 与 fp32 的 `DD==2` 逐字不变；fp16 且 `qn >= 9` 本来
            //     就是 `postS == false`，逐字不变；`useHalo` 档仍走原路。
            //   [为什么安全] `postS` 只影响"用哪条路排 j"，两条路都产出 j 升序的前 K；
            //     `ignore_same_index` 的二分腿由 L5196 的 `!postS` 门**只在池已升序时**才启用
            //     （c3 判题 `ignSame = 0`，且本包不变量里 `postS` 的语义契约不变）。
            const bool postS = spOK && (!useHalo) && (!((DD) == 2 && FP16))
                               && (((DD) == 3) ? (qn <= 16) : (qn <= 8));"""

NOTES = u"""# v2306-c3-fast

## 血统
`ops/radius/v2304-c6-batchcast/`（内核 md5 `df7329fc8a9486c87d384919494e6bb0`，host `3a9117f4cbec71b55c9dc38203abcd38`）
⇒ 本包 = `v2304`（= `v2285` + c6 整池 `spOK` 解锁 + 整批一次 `Cast`）+ **一行** `postS` 闸。

⚠️ **依赖**：`v2306` 的 c6 半边就是 `v2304` 的。若 T102 判 `v2304` 的 c6 不成立，本包不可单独发炮，
应改为在 `v2285` 上重出 c3-only 版（同样的这一行，`NOTES` 的机制段不变）。

## 唯一变量（一行，`RadiusGlobalCSR` 的 `postS` 闸，`v2304` L5115）
```
postS = spOK && !useHalo && (DD==3 ? qn<=16 : qn<=8)
   ->  postS = spOK && !useHalo && !(DD==2 && FP16) && (DD==3 ? qn<=16 : qn<=8)
```

## 机制（本地实测，`build/v2306_c3qn.py` 插桩，判题 c3 形状 `n=16385 / k=64 / D=2 / fp16 / r=6.0`）
| 读数 | m=512 | m=768 | m=1023 |
|---|---|---|---|
| `spOK` 覆盖 | 96.3% | 98.6% | 99.3% |
| `qsArm` 覆盖 | 76.6% | 74.1% | 70.8% |
| `postS` 查询 | **493/493** | **757/757** | **960/1016** |
| `qn` p50 / max | 2 / 7 | 2 / 8 | 3 / 10 |
| `nb` p50 / max | 2 / 7 | 2 / 7 | 3 / 8 |
| `as` 取值 | 256/512/768 | 256/512/768 | 256/512/768 |
| `al64` p50 / max | 576 / 704 | 576 / 640 | 640 / 640 |
| `hn`（每查询命中）p50 / max | 11 / 23 | 11 / 22 | 11 / 22 |

⇒ 三件事同时成立：① c3 **不是**被 `spOK` 挡住的（96~99% 进得去）；② 批宽 `nb` 被
"每格 2~3 条查询"结构性压到 2（不是被 `as = ceil256(al)` 压的 —— `as` 只决定上界 `4096/as`，
而 `qn` 本身就只有 2~3）；③ **`postS` 100% 命中**，于是每条查询都在 `u.dd` 上做纯标量希尔排序
（`GetValue/SetValue` = 7.4 cycle/次，`hn^1.25` 次比较），且 L5122 的整池向量排序被整段跳过。

那 62% 的说法（父包 L5374 注释）在**本地判题形状上不成立**：`spOK` 覆盖 96~99%、
必走 `qsArm` 之外的标量插入排序的只有 0.7~3.7%。所以 c3 的税在 `postS` 这一支，不在 `spNmax`。

## 预期（`[UNVERIFIED]`，无平台读数）
`postS` 段 ≈ 3~6k cycle/查询（`hn ≈ k = 64` 时），换成"整池排一次 + 逐查询 `GatherMask`/`Cast`"
后每查询 ≈ 0.4~0.8k。c3 机身 ≈ 50 µs（65.6 − `t0(40)+prep ≈ 15.9`）⇒ 后段估 **12~20 µs**
⇒ **c3 预期 30~40 µs（1.0~1.25×，现值 2.06×）**。
其余七格：`DD==3` 与 fp32 逐字不变；fp16∧`qn>=9` 本来 `postS==false` 逐字不变。

## 预登记判据（先写后测）
1. `build/v2202_suite/run_suite.py v2306-c3-fast` ⇒ **34/34 PASS**（必须含 `csr-c3-d2k64-f16`、
   `c3-d2k64-f16`、`csr-k16-d2-f16` 三个 fp16 格，其中 b40 的 `qn≈2` 才真跑翻转后的腿）；
2. `build/v2306_c3qn.py`（克隆，PACKS 加 `('6','v2306-c3-fast')`）⇒ **`postS 查询 = 0`**、
   `spOK/qsArm` 逐格与 `v2304` 相同、`gold=OK`；
3. 4 文件 < 386 000 B、`CRLF=0`、`BOM=0`；
4. **反证**：若平台 c3 只降到 55~60 µs（−10% 以内）⇒ 说明 `hn` 很小（本地 11）而税在**批级固定价**
   （`Duplicate/Mul/Add/Compare` 摊到 `nb=2.6`）⇒ 下一炮应改"跨格并批"（把同一 `bid` 下相邻小
   `qn` 的格组并成一个批、共享 `w` 预算），而不是继续动排序；
   若 c3 反而变慢 ⇒ 整池排序在 `al=576` 上比标量更贵（`spCal`/`Sort32` 固定价），立即回滚。

## 未提交
平台未发（**严禁提交**）。本地证据只有 CPU-shim 语义 + 逐格机制计数，性能一律 `[UNVERIFIED]`。
"""


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    for rel, want in FILES:
        p = os.path.join(PARENT, rel)
        got = md5(open(p, 'rb').read())
        if got != want:
            print('FATAL 父包 md5 不符 %s: %s != %s' % (rel, got, want))
            return 2
    print('父包 md5 全部相符')

    kp = os.path.join(PARENT, 'op_kernel/radius.cpp')
    s = open(kp, 'rb').read().decode('utf-8')
    n = s.count(OLD)
    if n != 1:
        print('FATAL postS 锚点命中 %d 次（应为 1）' % n)
        return 3
    s = s.replace(OLD, NEW)
    print('postS 锚点替换完成')

    if os.path.isdir(DST):
        shutil.rmtree(DST)
    for rel, _ in FILES:
        src = os.path.join(PARENT, rel)
        dst = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel == 'op_kernel/radius.cpp':
            with open(dst, 'w', encoding='utf-8', newline='\n') as f:
                f.write(s)
        else:
            shutil.copyfile(src, dst)
    with open(os.path.join(DST, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(NOTES)

    tot = 0
    bad = 0
    for rel, _ in FILES:
        b = open(os.path.join(DST, rel), 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        bom = b.startswith(b'\xef\xbb\xbf')
        if crlf or bom:
            bad += 1
        print('%-32s %8d B  md5 %s  CRLF=%d BOM=%d' % (rel, len(b), md5(b), crlf, int(bom)))
    print('4 文件合计 %d B（限 386000）%s' % (tot, 'OK' if tot < 386000 else 'OVER'))
    print('RESULT: ' + ('OK' if (tot < 386000 and not bad) else 'FAIL'))
    return 0 if (tot < 386000 and not bad) else 4


if __name__ == '__main__':
    sys.exit(main())
