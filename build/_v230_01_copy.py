# -*- coding: utf-8 -*-
"""[v230] 建包：v218-wrapscan -> v230-wrapexcl

* 8 个上传集文件二进制复制（7 个保持逐字节相同）；
* op_kernel/radius.cpp 只改 5 处剔除判据 + 注释 + 一行 [v230] 文件头说明；
* 全程 binary read/write，落盘必为 LF-only。
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan')
DST = os.path.join(ROOT, 'ops', 'radius', 'v230-wrapexcl')
FILES = [
    'CMakeLists.txt', 'README.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]
KERNEL = 'op_kernel/radius.cpp'


def md5b(data):
    return hashlib.md5(data).hexdigest().upper()


def main():
    print('SRC', SRC)
    print('DST', DST)
    # 1) 二进制复制 8 个文件
    for rel in FILES:
        s = os.path.join(SRC, rel)
        d = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with open(s, 'rb') as fh:
            data = fh.read()
        # 逐字节复制：op_host/CMakeLists.txt 在 v218 里本来就是 CRLF（A6 只查 4 个源码文件，
        # 不去动它，否则就违反"另 7 文件与 v218 逐字节相同"）。
        with open(d, 'wb') as fh:
            fh.write(data)
        print('copy %-32s %5d B  %s' % (rel, len(data), md5b(data)))

    # 2) 打补丁（只对 kernel）
    kp = os.path.join(DST, KERNEL)
    with open(kp, 'rb') as fh:
        src = fh.read().decode('utf-8')
    assert '\r' not in src
    orig = src

    def rep(old, new, times=1):
        nonlocal src
        got = src.count(old)
        assert got == times, 'expect %d occurrence(s), got %d for %r' % (times, got, old[:70])
        src = src.replace(old, new)

    # 2a) 文件头：加 [v230] 说明
    rep('// Kernel侧核函数实现\n//\n// [v01] 04 Radius',
        '// Kernel侧核函数实现\n'
        '//\n'
        '// [v230] = v218-wrapscan + 唯一一处语义改动：ignore_same_index 的剔除判据从"批内号相等"\n'
        '//   ((j - xb) == (i - yb)) 改成题面 L279 的"全局号相等" (j == i)，共 5 处（4 点展开各 1 处\n'
        '//   + 尾循环 1 处）。位置不动：仍在"累加计数之前"，与参照 golden 的"先剔除、后截断"顺序一致。\n'
        '//   * ptr_x == ptr_y ⇒ xb == yb ⇒ 两式恒等 ⇒ 与 v218 逐字节相同；\n'
        '//   * ignoreSame == 0 ⇒ 整个剔除分支短路 ⇒ 同样与 v218 逐字节相同（构造性安全）。\n'
        '//   窗 / 环绕顺序 / 取前 K / (-1,-1) / d2 <= r*r / b 的二分，全部不动。\n'
        '//\n'
        '// [v01] 04 Radius')

    # 2b) C4 注释：核对 + 补一行历史说明
    rep('//   C4 ignore_same_index 的剔除条件是 **x 的全局序号 == 查询全局序号 i**（不是批内下标）\n',
        '//   C4 ignore_same_index 的剔除条件是 **x 的全局序号 == 查询全局序号 i**（不是批内下标）\n'
        '//     [v230] 本包起代码与这句一致：判据就是 j == i（题面 L279）。v218 及更早的包装的是\n'
        '//     批内号 (j - xb) == (i - yb)，只在 ptr_x[b] == ptr_y[b] 时才等价于 j == i。\n')

    # 2c) 5 处剔除判据
    for n in (0, 1, 2, 3):
        rep('!(ignSame && ((j + %d) - xb) == (i - yb))' % n,
            '!(ignSame && (j + %d) == i)' % n)
    rep('!(ignSame && (j - xb) == (i - yb))', '!(ignSame && j == i)')

    # 2d) yb 自此不再参与判据：保留入参/变量（不删），显式消 warning（与 v202-faithful 同款）
    rep('    const int64_t slot = i * k;\n',
        '    // [v230] 剔除改用全局号 j == i 后，批内基数 yb 不再入判据；保留变量与入参合法，\n'
        '    //        这里显式消 unused-parameter 告警（不删变量、不动调用点）。\n'
        '    (void)yb;\n'
        '    const int64_t slot = i * k;\n')

    out = src.encode('utf-8')
    assert b'\r' not in out, 'patched kernel has CR'
    assert b'\x00' not in out
    with open(kp, 'wb') as fh:
        fh.write(out)

    print('')
    print('kernel: %d B -> %d B, md5 %s -> %s'
          % (len(orig.encode('utf-8')), len(out), md5b(orig.encode('utf-8')), md5b(out)))
    # 自检：**代码行**（去掉注释行）里的批内号判据必须已全部消失；注释里保留原文说明
    txt = out.decode('utf-8')
    code = '\n'.join(ln for ln in txt.split('\n')
                     if not ln.lstrip().startswith('//'))
    for bad in ('(j - xb)', '(j + 0) - xb', '(j + 1) - xb', '(j + 2) - xb', '(j + 3) - xb'):
        assert bad not in code, bad
    new = (code.count('ignSame && (j + 0) == i') + code.count('ignSame && (j + 1) == i')
           + code.count('ignSame && (j + 2) == i') + code.count('ignSame && (j + 3) == i')
           + code.count('ignSame && j == i'))
    assert new == 5, new
    print('OK  代码行里批内号判据 0 处、全局号判据 %d 处；注释行里保留原文对照说明' % new)
    return 0


if __name__ == '__main__':
    sys.exit(main())
