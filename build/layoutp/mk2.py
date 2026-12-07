# -*- coding: utf-8 -*-
"""第 0 号候选：把 fp16 热臂的块循环起点对齐到 64 B（上届冠军 EIGH_PAD 的同构做法）。

    python -X utf8 -B build/layoutp/mk2.py <编号> align64
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v511-f2cast'
KERN = os.path.join('op_kernel', 'radius.cpp')
LOOP = '        for (int64_t it = 0; it < nIter && remain > 0; ++it) {'
FN = '__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'
PAD = [
    '        // [布局探针] 只发一条对齐伪指令，不生成任何机器指令；作用是把下面的热块循环',
    '        // 起点挪到 64 B 边界（上届冠军 eigh 的 EIGH_PAD 同构做法，refs/eigh-project#L237）',
    '        __asm__ __volatile__(".align 64\\n");',
]


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()


def main(argv):
    num, kind = argv[0], argv[1]
    assert kind == 'align64'
    pkg = 'v%s-lay-%s' % (num, kind)
    dst = os.path.join(OPS, pkg)
    if os.path.isdir(dst):
        print('EXISTS %s' % dst)
        return 2
    if [d for d in os.listdir(OPS) if d.startswith('v%s-' % num)]:
        print('NUMBER TAKEN')
        return 2
    src = os.path.join(OPS, BASE)
    base_kern = os.path.join(src, KERN)
    bmd5, bsize = md5(base_kern), os.path.getsize(base_kern)
    shutil.copytree(src, dst)
    p = os.path.join(dst, KERN)
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    lines = text.split('\n')
    fi = lines.index(FN)
    ti = next(k for k in range(fi, len(lines)) if lines[k] == LOOP)
    out = lines[:ti] + PAD + lines[ti:]
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write('\n'.join(out))
    kmd5, size = md5(p), os.path.getsize(p)
    notes = u'''# {pkg} —— 热块循环 64 B 对齐（第 0 号候选）

> **状态：未发**。本文时间数字全部是 devlab 读数，`[UNVERIFIED]`（未经判题机验证）。

## 1. 血统

| 项 | 值 |
|---|---|
| 基线包 | `{base}`（判题 8/8 Pass，均分 25.399） |
| 基线内核 md5 | `{bmd5}`（{bsize} B） |
| 本包内核 md5 | `{kmd5}`（{ksize} B，Δ {delta} B） |
| host / tiling | 与基线逐字节相同 |

## 2. 唯一变量

在 `RadiusVecGateScanHalf` 的**块循环**（`for (int64_t it = 0; it < nIter && remain > 0; ++it)`，
即 c7/c8 每次都要跑 n/VEC_CH 次的那层循环）之前插入 **一条对齐伪指令**：

```cpp
__asm__ __volatile__(".align 64\\n");
```

**不生成任何机器指令**（对齐伪指令只让汇编器补零），所以活数量、指令数、UB 布局、
寄存器分配前的 IR 全都不变；唯一变化是**该循环起点在 .text 里的地址对齐到 64 B**。

## 3. 为什么列第 0 号

上届冠军 `eigh` 的做法就是「用 `EIGH_PAD*` 把热循环挪到 64 B 边界」，且有记录
「一次 −120 B 的位移就让下游 Stage 3/4 退 14 µs」（`refs/eigh-project/研读笔记-前三名eigh代码.md#L237-239`）。
本包的扰动方向与之同构，但**更纯**：不新增活、不改语义、不改任何数据布局，只改代码对齐。

## 4. 判据

真机 device event、交替 A/B 配对中位数，c7 形 / c8 形各 ≥10 轮 × 30 reps：
**任一一格 ≥8% 低于基线且 OUTBIN 逐字节相同 ⇒ 可发**；<8% 不发（μs 格单发噪声 ±3~7 μs）。

反证条件：① 若 bisheng 拒绝 aicore 函数内联汇编 ⇒ 编译失败，本包作废（这也是有价值的负结果）；
② 若 OUTBIN 不同 ⇒ 语义漂移，整包作废。

## 5. 判题读数

**未发**。sid：未发。
'''.format(pkg=pkg, base=BASE, bmd5=bmd5, bsize=bsize, kmd5=kmd5, ksize=size,
           delta=size - bsize)
    with io.open(os.path.join(dst, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(notes)
    print('CREATED %s  insert at line %d (after %s)' % (pkg, ti + 1, lines[ti - 1].strip()[:50]))
    print('  kernel md5 %s  %d B (base %d B, %+d)' % (kmd5, size, bsize, size - bsize))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
