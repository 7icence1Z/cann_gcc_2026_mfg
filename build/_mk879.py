# -*- coding: utf-8 -*-
r"""生成 `ops/radius/v879-vecpartial/**`（血统 `v875-lay3072`，唯一变量 = 写回分支）。

## 本包唯一变量
`RadiusCellExact` 里「命中落盘」的闸：父包只在 **本 packet 就填满该行**（`nh >= k`）时走向量；
本包把 **部分命中**（`0 < nh < k`，且 `count == 0`）也交给**同一套** `Duplicate + 3xCast + 2xDataCopyPad`，
`kk = nh`。目的：`packet` / `capacity` 减半导致 `nh` 变小时不再掉进逐命中标量慢路径。

## 三条 fail-closed（代码里逐条落在 `ok` 判据上，见 NOTES.md）
1. `a.ignSame`：命中集合按 lane **严格升序** ⇒ 二分（log2(256)≤8 次）判 `i` 是否在其中；
   在 ⇒ `ok=0` 退标量（**不做**向量写后标量修补）。
2. 32 B 基址对齐：`&a.o0[i*a.k]` 与 `&a.o1[i*a.k]` 同时 `&31==0`（复用父包 `ok`），否则退标量。
3. `nh` 上限：部分闸显式 `nh <= 256`，且 `kk = min(nh,k) <= k <= 256` ⇒ 三个 256 元素缓冲不越界。

## 硬约束
* 只读父包，只写本包 4 个代码文件；`packet`/`slab`/`capacity`/所有 UB 地址一字不动。
* 生成文本 `newline='\n'`，`\r\n` 必须为 0。

用法：`python -X utf8 -B build\_mk879.py`
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8') if hasattr(sys.stdout, 'reconfigure') else None

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v875-lay3072')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v879-vecpartial')
PARENT_LIMIT = 134104          # v848 基线净字节上限（本包必须 <=）

# ---------------------------------------------------------------- 锚点
OLD_GATE = (
    "        if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {\n"
    "            const int kk = (int)a.k;\n"
)
NEW_GATE = (
    "        // [v879 · 唯一变量] 部分命中（0<nh<k）也向量落盘：kk=nh，下面向量写法原样复用。\n"
    "        //   闸：count==0（前缀 0 ⇒ 不偏移）、k<=256、nh<=256；对齐/ignSame 见下方 ok 判据。\n"
    "        int kk = 0;\n"
    "        if (count == 0 && a.k <= 256) {\n"
    "            if ((int)nh >= (int)a.k) { kk = (int)a.k; }                 // 满行：父包原路\n"
    "            else if ((int)nh > 0 && (int)nh <= 256) { kk = (int)nh; }   // 部分行：本包新增\n"
    "        }\n"
    "        if (kk) {\n"
)
OLD_OUT = (
    "                u.counts.SetValue(q, kk);\n"
    "                continue;\n"
)
NEW_OUT = (
    "                u.counts.SetValue(q, kk);\n"
    "                if (kk < (int)a.k) { ++pending; }   // 部分行仍缺槽 ⇒ 与标量 pending 同义\n"
    "                continue;\n"
)

COPIED = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def main():
    srcf = os.path.join(PARENT, 'op_kernel', 'radius.cpp')
    raw = open(srcf, 'rb').read()
    assert raw.count(b'\r\n') == 0, '父包 kernel 竟含 CRLF'
    src = raw.decode('utf-8')

    # 锚点必须各出现且只出现一次（改错一处就整段失效 ⇒ 编译期/门禁期拦不住）
    assert src.count(OLD_GATE) == 1, '锚点 OLD_GATE 计数 %d != 1' % src.count(OLD_GATE)
    assert src.count(OLD_OUT) == 1, '锚点 OLD_OUT 计数 %d != 1' % src.count(OLD_OUT)
    out = src.replace(OLD_GATE, NEW_GATE).replace(OLD_OUT, NEW_OUT)

    # 替换后自检：新标记各 1 次、旧闸消失、容量三常量未动
    for tok in ('int kk = 0;', 'else if ((int)nh > 0 && (int)nh <= 256)',
                'if (kk < (int)a.k) { ++pending; }'):
        assert out.count(tok) == 1, '自检失败：%r 计数 %d' % (tok, out.count(tok))
    assert out.count('(int)nh >= (int)a.k && a.k <= 256') == 0, '旧闸未被替换干净'
    for tok in ('static constexpr int slab = 1024, packet = 1024, capacity = packet + slab;',
                'static_assert(170*1024+6144+512*4 <= 192512'):
        assert out.count(tok) == (2 if 'static_assert' in tok else 1), \
            '容量/布局常量被误改：%r' % tok

    # 唯一改动面：diff 只允许出现在这些行上（父包 -> 本包 的逐行对拍自检见下）
    newl, oldl = out.split('\n'), src.split('\n')
    assert len(newl) == len(oldl) + 7, '行数差 %d（应为 +7）' % (len(newl) - len(oldl))

    os.makedirs(os.path.join(PKG, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(PKG, 'op_host'), exist_ok=True)

    dstf = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    with io.open(dstf, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    for rel in COPIED:
        b = open(os.path.join(PARENT, rel), 'rb').read()
        assert b.count(b'\r\n') == 0, '%s 含 CRLF' % rel
        with open(os.path.join(PKG, rel.replace('/', os.sep)), 'wb') as f:
            f.write(b)

    nb = open(dstf, 'rb').read()
    print('kernel : %d B  CRLF %d  md5 %s' % (len(nb), nb.count(b'\r\n'),
                                              hashlib.md5(nb).hexdigest().upper()))
    print('parent : %d B  (净 %+d B；上限 %d ⇒ %s)'
          % (len(raw), len(nb) - len(raw), PARENT_LIMIT,
             'OK' if len(nb) <= PARENT_LIMIT else 'BLOCK'))
    print('总净字节（kernel 上限口径）: %d' % len(nb))
    assert len(nb) <= PARENT_LIMIT, '净字节超限'
    print('OK 生成 ops/radius/v879-vecpartial')
    return 0


if __name__ == '__main__':
    sys.exit(main())
