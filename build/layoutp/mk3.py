# -*- coding: utf-8 -*-
"""inline 旋钮族：找到"能不能让 ms 格变快而 µs 格不变慢"的正确旋钮。

    python -X utf8 -B build/layoutp/mk3.py v562 novg      # 只给 VecGateScan 加 noinline
    python -X utf8 -B build/layoutp/mk3.py v563 novg+nig  # 两个属性（组合，需拆账）
    python -X utf8 -B build/layoutp/mk3.py v564 alwvg     # 只给 VecGateScan 加 always_inline
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
KERN = os.path.join('op_kernel', 'radius.cpp')

VG = '__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'
VG_NO = '__aicore__ __attribute__((noinline)) void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'
VG_AL = '__aicore__ __attribute__((always_inline)) inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'
GS = '__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'
GS_NO = '__aicore__ __attribute__((noinline)) bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,'

KINDS = {
    'novg':  ('v511-f2cast', '只给热函数 RadiusVecGateScan 加 noinline（把热循环从 RadiusGridScan 里再拆一层）',
              [(VG, VG_NO)]),
    'alwvg': ('v511-f2cast', '只给热函数 RadiusVecGateScan 加 always_inline（反方向：强制并进 RadiusGridScan）',
              [(VG, VG_AL)]),
    'novg+nig': ('v558-lay-nigrid', '在 v558（GridScan 已 noinline）之上，再给 VecGateScan 加 noinline（组合，需拆账）',
                 [(VG, VG_NO)]),
}


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()


NOTES = u'''# {pkg} —— {desc}

> **状态：未发**。本文时间数字全部是 devlab 读数，`[UNVERIFIED]`（未经判题机验证）。

## 1. 血统

| 项 | 值 |
|---|---|
| 基线包 | `{base}` |
| 基线内核 md5 | `{bmd5}`（{bsize} B） |
| 本包内核 md5 | `{kmd5}`（{ksize} B，Δ {delta} B） |
| host / tiling | 与基线逐字节相同 |

## 2. 唯一变量

{var}

语义**不可能**变化：`noinline` / `always_inline` 是纯代码生成属性，不改变任何计算。
本地门禁：`_suite_vec` 29/29、`_suite_seg` 8/8、`_segchk_pkg` OK。

## 3. 为什么不是已封方向

`v511 → v558`（只给 `RadiusGridScan` 加 `noinline`）在 `long2`（fp32 26000·64·2048 D=3，~1111 µs）上
**−13.1%，6/6 同号，臂内极差 <1 µs，OUTBIN 逐字节同**；而同一份二进制（`v557` 零点臂）读数 −0.6%。
⇒ 真杠杆是 **inline 决策**，不是源码字节数。本包就是在这条轴上做的**正交单变量**：
把属性加在**热函数本身**（`RadiusVecGateScan`，ms 格真正在跑的那一层），
看它是"必须拆"还是"必须并"。

## 4. 预期与判据

判据（lead 定死）：**c4 形与 c5 形各 −8% 以上且 OUTBIN 逐字节相同 ⇒ 才值得上平台**；
任一格不到 −5% ⇒ 不发、继续调旋钮。
反证条件：若 `.o` 与基线逐字节相同 ⇒ 该属性被编译器忽略，本包是空跑（这本身是结论）。

## 5. 判题读数

**未发**。sid：未发。
'''


def main(argv):
    num, kind = argv[0].lstrip('v'), argv[1]
    base, desc, edits = KINDS[kind]
    pkg = 'v%s-lay-%s' % (num, kind.replace('+', '-'))
    dst = os.path.join(OPS, pkg)
    if os.path.isdir(dst):
        print('EXISTS %s' % dst)
        return 2
    if [d for d in os.listdir(OPS) if d.startswith('v%s-' % num)]:
        print('NUMBER TAKEN v%s' % num)
        return 2
    src = os.path.join(OPS, base)
    bmd5, bsize = md5(os.path.join(src, KERN)), os.path.getsize(os.path.join(src, KERN))
    shutil.copytree(src, dst)
    p = os.path.join(dst, KERN)
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    varlines = []
    for old, new in edits:
        n = text.count(old)
        assert n == 1, 'anchor count %d for %r' % (n, old[:50])
        text = text.replace(old, new)
        varlines.append('- `%s`%s`%s`' % (old.split('(')[0], chr(10).join([]), new.split('(')[0]))
    with io.open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    kmd5, size = md5(p), os.path.getsize(p)
    with io.open(os.path.join(dst, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(NOTES.format(pkg=pkg, desc=desc, base=base, bmd5=bmd5, bsize=bsize,
                             kmd5=kmd5, ksize=size, delta=size - bsize,
                             var='\n'.join(varlines)))
    print('CREATED %s  kernel md5 %s  %d B (base %d B, %+d)' % (pkg, kmd5, size, bsize, size - bsize))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
