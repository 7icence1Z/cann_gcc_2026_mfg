# -*- coding: utf-8 -*-
"""生成 `ops/radius/v2182-c6-s3-bisect/`：从 `v2179-c6-bisect-s3` 整目录复制，
只在**阶段 3 的 `if (shHist)` 之前**插入一道 `kW && !shHist` 闸（1 条语句 + 注释）。

唯一变量（`op_kernel/radius.cpp`）：
  父包 L4408 `const bool shHist = ...;` 之后、L4410 `if (shHist) {` 之前，
  插入 `if (kW && !shHist) { return true; }`。
  ⇒ c6 若 `shHist==false`（`C ∈ {144,64}`）⇒ 走 `WA`；若 `shHist==true` ⇒ 落到父包的 T59 闸（L4595）⇒ 仍 `RE`。

纪律：父包只读（本脚本只 `copy`，不写父包）；输出 LF-only（`newline='\n'`）；写完自检 CRLF=0。
用法：`python -B build/v2182_mkpkg.py`
"""
import hashlib
import io
import os
import shutil
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2179-c6-bisect-s3')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2182-c6-s3-bisect')
REL = [('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
       ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp')]

ANCHOR = '    if (shHist) {\n'
GATE = (
    '    // ===== [v2182 · T62] 二分闸：阶段 3 的**分支归属**（`shHist` 真/假）=====\n'
    '    //   血统：T59（`v2179`，闸在阶段 3 之后）c6 **RE** ⇒ 507015 严格落在阶段 3；\n'
    '    //        T61（`v2181`，1D 换法）**不可用**——它把 T59 的闸整块删了，跑的是阶段 1-6，\n'
    '    //        窗口从 {1-3} 变回 {1-6} ⇒ 它的 RE 不含"阶段 3 干净"的信息（详见 NOTES.md §2）。\n'
    '    //   `shHist` 只由 `(useHalo, C)` 决定，两者都是 shape 常量 ⇒ 40 核**同取同舍**，\n'
    '    //   本闸不破坏 `syncAll` 的核间一致性（与 T57/T58/T59 同一条纪律）。\n'
    '    //   预期读数（见 NOTES.md §4，发炮前写下）：\n'
    '    //     WA ⇒ `shHist==false`（C∈{144,64}）⇒ 507015 在 **`else` 分支**（全仓真机从未执行过的死码）；\n'
    '    //     RE ⇒ `shHist==true`（C∈{256,576,1024}）⇒ 窗口收窄到 `if (shHist)` 分支（L4410-4477）。\n'
    '    //   只有 c6 会撞到本闸：c1/c2/c7/c8 走 `bn=20` 的臂（L3982 直接 return false），\n'
    '    //   c1/c3/c4/c5 的 k 是 64/整 8 ⇒ `kW==false` ⇒ 其余 7 格结构性零风险。\n'
    '    if (kW && !shHist) { return true; }\n'
    '\n'
)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def main():
    if os.path.exists(DST):
        shutil.rmtree(DST)
    os.makedirs(DST)
    for sub, name in REL:
        os.makedirs(os.path.join(DST, sub), exist_ok=True)
        shutil.copy2(os.path.join(SRC, sub, name), os.path.join(DST, sub, name))

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    src = io.open(kp, encoding='utf-8', newline='').read()
    assert src.count(ANCHOR) == 1, 'anchor count=%d' % src.count(ANCHOR)
    out = src.replace(ANCHOR, GATE + ANCHOR)
    assert out.count('if (kW && !shHist) { return true; }') == 1
    assert out.count('if (kW) { return true; }') == 1, 'T59 闸必须保留'
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)

    raw = open(kp, 'rb').read()
    print('父包 v2179 kernel: %d B  md5=%s' % (os.path.getsize(os.path.join(SRC, 'op_kernel', 'radius.cpp')),
                                             md5(os.path.join(SRC, 'op_kernel', 'radius.cpp'))))
    print('本包 v2182 kernel: %d B  md5=%s  CRLF=%d  行数=%d'
          % (len(raw), hashlib.md5(raw).hexdigest(), raw.count(b'\r\n'), out.count('\n')))
    tot = 0
    for sub, name in REL:
        p = os.path.join(DST, sub, name)
        b = open(p, 'rb').read()
        tot += len(b)
        print('   %-30s %7d B  CRLF=%d  md5=%s'
              % (sub + '/' + name, len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest()))
    print('四文件合计 %d B（红线 < 390000）' % tot)
    return 0


if __name__ == '__main__':
    sys.exit(main())
