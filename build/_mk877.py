# -*- coding: utf-8 -*-
"""生成 `v877-c6cell`：只改 `RadiusRunRange` 的**进臂判据**（唯一变量）。

血统 = `v870-slim-mech`（op_kernel/radius.cpp 131 316 B / md5 04D9720C…）。
本包只做一件事：原 `armWorth` 对 `n<8192`（判题 c6 档）恒为负 ⇒ 给它单开一档
`armSmall = n<8192 && n>=1024 && m>=512`，`n>=8192` 的形状一个字节不碰。

为什么这是安全的最小改动（写进 NOTES，脚本里也断言）：
  ① 算术上 `n<8192 ⇒ n*(0.156-6/128) <= 893.8 < 1400`，再减非负的 `n*128/m`
     ⇒ 原式在该档恒 false ⇒ `armWorth || armSmall` **只可能新进，不可能踢出**；
  ② `n>=1024` 对齐 cells 臂内部自检门的 `a.n<1024`，`m>=512` 对齐 `a.m<512`；
     这两个常量就是内部门自己的数，没有引入新阈值；
  ③ 外层 `a.bx==1 && a.by==1` 原样不动（c2/c8 多批仍不进）；
  ④ 内部两道闸（L1676 自检门、网格臂 L987 的 188 KiB UB 门）一个字节未动。

生成器只复制 op_host/ 与 op_kernel/（**不复制 NOTES.md**，避免重跑时覆盖手写 NOTES）。
"""
import hashlib
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'ops' / 'radius' / 'v870-slim-mech'
DST = ROOT / 'ops' / 'radius' / 'v877-c6cell'
REF848 = ROOT / 'ops' / 'radius' / 'v848-clamp-gridpair' / 'op_kernel' / 'radius.cpp'
PARENT_MD5 = '04D9720CD00CDCC59E1D0FC2E75D74BB'
SIZE_CAP = 134104                     # v848-clamp-gridpair/op_kernel/radius.cpp 的字节数

OLD = ('    bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f\n'
       '                     - (float)a.n * 128.0f / (float)a.m) > 0.0f;\n')

NEW = (OLD +
       '    // [v877 · 唯一变量] n<8192（c6 档）原判据恒为负 => 给它单独一档；n>=8192 一律沿用原式。\n'
       '    //   恒负证明：n<8192 => n*(0.156-6/128) <= 8191*0.109125 = 893.8 < 1400，而第三项\n'
       '    //   n*128/m > 0 只会更负 => 原式在该档恒 false => 新档只可能新进、不可能踢出任何形状。\n'
       '    //   下界 1024 = cells 臂内部自检门的 a.n<1024；m>=512 = 内部门的 a.m<512\n'
       '    //   （c1 m=75 / c2·c8 m=20 在此被挡，c2/c8 另有外层 bx==1 && by==1 挡）。\n'
       '    //   内部两道闸（a.m/a.n/k/r/o0/a0/a1/b0/b1 自检门、188 KiB UB 门）原样保留，未放宽。\n'
       '    bool armSmall = ((a.n < 8192) && (a.n >= 1024) && (a.m >= 512));\n'
       '    armWorth = armWorth || armSmall;\n')


def main():
    parent = SRC / 'op_kernel' / 'radius.cpp'
    praw = parent.read_bytes()
    pmd5 = hashlib.md5(praw).hexdigest().upper()
    assert pmd5 == PARENT_MD5, '父包 md5 漂移: %s' % pmd5
    assert REF848.is_file() and REF848.stat().st_size == SIZE_CAP, 'v848 基线字节数对不上'

    ptext = praw.decode('utf-8')
    assert ptext.count(OLD) == 1, 'anchor count %d' % ptext.count(OLD)

    if DST.exists():
        shutil.rmtree(DST)
    DST.mkdir(parents=True)
    for sub in ('op_host', 'op_kernel'):
        shutil.copytree(SRC / sub, DST / sub)

    kp = DST / 'op_kernel' / 'radius.cpp'
    text = ptext.replace(OLD, NEW)
    assert text.count(NEW) == 1
    # 只改这一处：把新增块换回原块必须逐字回到父包
    assert text.replace(NEW, OLD) == ptext, '除 armWorth 块外还有改动'
    kp.write_text(text, encoding='utf-8', newline='\n')

    raw = kp.read_bytes()
    lines = text.split('\n')
    arm_line = next(i for i, s in enumerate(lines, 1) if 'bool armSmall' in s)
    gate_line = next(i for i, s in enumerate(lines, 1) if 'if (a.m<512 || a.m>65536' in s)
    ub_line = next(i for i, s in enumerate(lines, 1) if '188u * 1024u' in s)

    crlf = raw.count(b'\r\n')
    print('v848 基线 %d B | 父包 %d B | 本包 %d B | 净 %+d B | 上限内余量 %d B'
          % (SIZE_CAP, len(praw), len(raw), len(raw) - SIZE_CAP, SIZE_CAP - len(raw)))
    print('CRLF %d | md5 %s | 父包 md5 %s' % (crlf, hashlib.md5(raw).hexdigest().upper(), pmd5))
    print('新档行 L%d | cells 自检门 L%d | 网格臂 UB 门 L%d' % (arm_line, gate_line, ub_line))
    assert crlf == 0, 'CRLF 不为 0'
    assert len(raw) <= SIZE_CAP, '净字节 %d 超上限 %d' % (len(raw), SIZE_CAP)
    assert len(raw) > len(praw), '本包必须比父包大（只加档，不减东西）'
    print('OK: 唯一改动 = 进臂判据新增 n<8192 档；其余字节与父包逐一相同')
    return 0


if __name__ == '__main__':
    sys.exit(main())
