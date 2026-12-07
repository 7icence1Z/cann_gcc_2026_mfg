# -*- coding: utf-8 -*-
"""生成两枚"毒化探针"副本，用来**分辨"臂没进"与"臂进了但 decline"**
（AGENTS §9 ⑳ / §8.5：本地全绿可能只是新分支一次没跑）。

  `_probe`        : 毒化点 = 三支落盘之前 ⇒ 命中 ⟺ **真的会写 GM**（= 机制兑现）
  `_probe_entry`  : 毒化点 = 形状闸之后、内层调用之前 ⇒ 命中 ⟺ **臂被考虑过**（= 形状资格）

两者相减 = 形状合格但被内层对齐/容量闸 decline 的用例（正是 fail-closed 的可见证据）。
毒化内容都是 `return true;`（一个字节都不写）⇒ 该写的行不写 ⇒ 输出与参考实现不符。

用法：python -X utf8 -B build/v2044_us4/make_probe.py
"""
import hashlib
import io
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2044-us4-c2fix', 'op_kernel')
FILES = ['radius.cpp', 'radius_tiling.h', 'tiling_key_radius.h']

# 落盘锚点（唯一）：三支写 GM 之前
A_LAND = ('    if (kk8 == kk) {\n'
          '    Cast(o0l, o0i, RoundMode::CAST_NONE, tot8i);')
P_LAND = ('    //   [PROBE] 对齐闸全过、马上要写 GM ⇒ 这里直接 return，一个字节都不写。\n'
          '    //   某用例因此对不上 ⟺ 环序臂在它上面**真的走到了落盘**。\n'
          '    if (rbRot > 0) { return true; }\n')

# 形状闸锚点（唯一）：`RadiusSmallDirectSeg` 的最后一道标量闸之后
A_ENTRY = ('    if (a.m >= 16777215 || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }\n'
           '    //   每块查询数上限')
P_ENTRY = ('    //   [PROBE] 形状闸已过 ⇒ 记一次"臂被考虑"后就 return（不写任何字节）。\n'
           '    { return true; }\n')


def build(dirname, anchor, poison, tag):
    dst = os.path.join(HERE, dirname, 'op_kernel')
    if not os.path.isdir(dst):
        os.makedirs(dst)
    src = io.open(os.path.join(SRC, 'radius.cpp'), encoding='utf-8', newline='').read()
    assert src.count(anchor) == 1, '%s: 锚点命中 %d 次' % (tag, src.count(anchor))
    out = src.replace(anchor, poison + anchor, 1)
    assert out != src
    with io.open(os.path.join(dst, 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    for n in FILES[1:]:
        shutil.copyfile(os.path.join(SRC, n), os.path.join(dst, n))
    b = io.open(os.path.join(dst, 'radius.cpp'), 'rb').read()
    print('%-14s radius.cpp %8d B  crlf=%d  md5=%s'
          % (dirname, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()))


build('_probe', A_LAND, P_LAND, 'land')
build('_probe_entry', A_ENTRY, P_ENTRY, 'entry')
print('OK  两枚探针都在 build/v2044_us4/ 下（不进 ops/、不参与提交）')
