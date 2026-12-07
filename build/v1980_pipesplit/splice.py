# -*- coding: utf-8 -*-
"""把 v1980 的新 `RadiusCellExactFast` 块（+ ctz helper）与新的 `fastOk` 拼进
`ops/radius/v1980-cells-pipesplit/op_kernel/radius.cpp`。

只做两处**定点**替换（其余字节一律不动）：
  ① 从 `// ===== [v1942 · 本包唯一机制变量] 单遍干净分组的「零 V→S」收尾快路 =====`
     到 `template<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup(` 之前 —— 整块换成新块；
  ② `fastOk` 的两条门（去掉 `r2 < 1e28f` 补偿门与 `o0/o1` 32 B 对齐门，保留 `(kk & 7) == 0`）。
写文件走**二进制 + LF**（Windows 上 `Path.write_text()` 会产出 CRLF ⇒ 会被 pre_submit A6 拦下）。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1980-cells-pipesplit', 'op_kernel', 'radius.cpp')
NEW = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_newblock.cpp')

with io.open(PKG, encoding='utf-8', newline='') as f:
    src = f.read()
with io.open(NEW, encoding='utf-8', newline='') as f:
    blk = f.read().replace('\r\n', '\n')

START = '// ===== [v1942 · 本包唯一机制变量] 单遍干净分组的「零 V→S」收尾快路'
END = 'template<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup('

i = src.find(START)
assert i >= 0, 'START not found'
j = src.find(END, i)
assert j > i, 'END not found'
print('replace region: [%d, %d)  %d bytes -> %d bytes' % (i, j, j - i, len(blk)))
src = src[:i] + blk + '\n' + src[j:]

OLD_GATE = ('    const bool fastOk = kkG > 0 && kkG <= 64 && (kkG & 7) == 0\n'
            '                        && (!a.ignSame || a.r2 < 1.0e28f)\n'
            '                        && ((((uint64_t)(uintptr_t)a.o0) & 31u) == 0u)\n'
            '                        && ((((uint64_t)(uintptr_t)a.o1) & 31u) == 0u);\n')
NEW_GATE = ('    // [v1980] 门只留结构必需的两条（见 `RadiusCellExactFast` 的 doc 末段）：\n'
            '    //   `kk` 容量 + `kk % 8 == 0` 的 64 B 缓存行守卫。`r2 < 1e28f` 补偿门随「向量自身剔除」\n'
            '    //   链一起删除（本包不再往 `d2` 上加 1e30f）；`o0/o1` 32 B 对齐门随 `DataCopyPad` 落盘\n'
            '    //   一起删除（标量逐槽存不要求对齐；`RadiusQueryCells` L2070 已要求 `o0` 64 B 对齐）。\n'
            '    const bool fastOk = kkG > 0 && kkG <= 64 && (kkG & 7) == 0;\n')
assert src.count(OLD_GATE) == 1, 'gate block count=%d' % src.count(OLD_GATE)
src = src.replace(OLD_GATE, NEW_GATE)

out = src.encode('utf-8')
with io.open(PKG, 'wb') as f:
    f.write(out)
print('written %d bytes; CRLF=%d' % (len(out), out.count(b'\r\n')))
