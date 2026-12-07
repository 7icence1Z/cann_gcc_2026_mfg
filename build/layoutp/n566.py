# -*- coding: utf-8 -*-
import hashlib
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
KERN = os.path.join('op_kernel', 'radius.cpp')
BASE = 'v511-f2cast'
PKG = 'v566-lay-d2nig'


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()


b = os.path.join(OPS, BASE, KERN)
k = os.path.join(OPS, PKG, KERN)
notes = u'''# {pkg} —— 只对 DD==2 的实例加 noinline

> **状态：未发**。本文时间数字全部是 devlab 读数，`[UNVERIFIED]`（未经判题机验证）。

## 1. 血统

| 项 | 值 |
|---|---|
| 基线包 | `{base}` |
| 基线内核 md5 | `{bmd5}`（{bsize} B） |
| 本包内核 md5 | `{kmd5}`（{ksize} B，Δ {delta} B） |
| host / tiling | 与基线逐字节相同 |

## 2. 唯一变量

`op_kernel/radius.cpp`：新增 `RadiusGridScanSel<DD,FP16>` 薄壳（primary 原样转调），
**只对 `<2,false>` 与 `<2,true>` 两个显式特化加 `__attribute__((noinline))`**；
两处调用点改用薄壳。D=3 实例走的还是 `RadiusGridScan<DD,FP16>` 原路。

语义不可能变化（纯代码生成属性）。本地门禁：`_suite_vec` 29/29、`_suite_seg` 8/8、`_segchk_pkg` OK。

## 3. 为什么不是已封方向

`v558-lay-nigrid` 把 `noinline` 打在模板上、**所有实例一起生效**：`long2`（fp32 D=3）−13.1%，
但 `c4ms`（fp32 D=2，= 判题 c4）**+0.5%** ⇒ 收益只属于 D=3 实例。本包把属性收窄到 D=2，
回答「D=2 这一支是零还是负」。

## 4. 预期与判据

判据（lead 定）：`c3 形`（fp32 D=2 K=64 m=800 n=2000）≤ −8% ⇒ 报发；
`c3 形` 与 `c4ms` 都 ≤ −3% ⇒ 收档、这条轴判死。
**若 `.o` 与基线逐字节相同 ⇒ 直接判死，不必测。**

## 5. 判题读数

**未发**。sid：未发。
'''.format(pkg=PKG, base=BASE, bmd5=md5(b), bsize=os.path.getsize(b),
           kmd5=md5(k), ksize=os.path.getsize(k), delta=os.path.getsize(k) - os.path.getsize(b))
with io.open(os.path.join(OPS, PKG, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(notes)
print('NOTES OK', md5(k), os.path.getsize(k))
