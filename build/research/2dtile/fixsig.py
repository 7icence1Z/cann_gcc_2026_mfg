# -*- coding: utf-8 -*-
"""[146→] 修 v347/v346 的 AscendC 调用签名：索引张量必须 int32_t（真机法则）。

v347 里有两份稠密扫描（我新加的 `RadiusDenseScanHalf` + 继承自 v340 的 fp32 `RadiusGridScan`），
各有 5 个位点是 `CreateVecIndex(ix, (uint32_t)0u, ...)` / `GatherMask(sel, ix, ...)`，
`ix`/`sel` 都是 `LocalTensor<uint32_t>` ⇒ 第 146 炮真机在 `T = unsigned` 处炸
（`cast between floating and unsigned integer ... not allowed in aicore function`
+ `Adds` 的 `SupportType<unsigned int,...>` 静态断言）。

修法（逐字对齐 v344 的真机形态 v344:1370/1373，`ix` 是 `LocalTensor<int32_t>`）：
  · `sel` 声明改 int32（GatherMask 落点，v344 里 dst/src 同为 int32 张量）
  · 加一行 `ixs = ix.ReinterpretCast<int32_t>()` —— **同一块内存**，`Gather` 继续吃 uint32 的 `ix`
    （v344:1053 `Gather(c0, raw, bidx, 0u, nvu)` 的形态一字不动），`ixs` 只喂 CreateVecIndex/GatherMask
  · 表由原来的标量 SetValue 循环照旧写 `ix` ⇒ `ixs` 自动就是同一份字节（零额外代价、零额外 UB）
"""
import hashlib
import io
import sys

OPS = 'ops/radius'
TARGETS = [
    ('v347-densefp16', [
        # 声明块（两份稠密扫描各一处，文本完全相同 ⇒ 各出现 2 次）
        ("    LocalTensor<uint32_t> sel (TPosition::VECCALC, oTT,  (uint32_t)NB);   "
         "// GatherMask 落点（复用 tt：不交叠 src）\n"
         "    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX,  (uint32_t)NB);\n",
         "    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);   "
         "// GatherMask 落点：真机形态 dst/src 同为 int32（v344:1373）\n"
         "    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX,  (uint32_t)NB);   "
         "// Gather 偏移表：真机形态是 uint32（v344:1053）\n"
         "    LocalTensor<int32_t>  ixs = ix.ReinterpretCast<int32_t>();            "
         "// 同一块内存的 int32 视图：CreateVecIndex/GatherMask 只吃 int32\n", 2),
        ("CreateVecIndex(ix, (uint32_t)0u, 64u);",
         "CreateVecIndex(ixs, (int32_t)0, 64u);", 2),
        ("CreateVecIndex(ix, (uint32_t)0u, (uint32_t)NB);",
         "CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);", 2),
        ("GatherMask(sel, ix, mk32", "GatherMask(sel, ixs, mk32", 4),
        # 探针读回：int32 张量，别拿无符号字面量比（合法但会招 -Wsign-compare）
        ("sel.GetValue(0u) != 0u", "sel.GetValue(0u) != 0", 2),
        ("sel.GetValue(1u) != 1u", "sel.GetValue(1u) != 1", 2),
        ("sel.GetValue(2u) != 32u", "sel.GetValue(2u) != 32", 2),
        ("sel.GetValue(3u) != 33u", "sel.GetValue(3u) != 33", 2),
    ]),
    # v346：新函数 `RadiusGridScanHalf` 只有 float 向量算子 + uint32 的 Gather 偏移表，
    #       没有 CreateVecIndex / GatherMask ⇒ 该类缺陷**零位点**（仍是空表也跑一遍，留下证据）。
    ('v346-gridfp16', []),
]


def main():
    bad = 0
    for pkg, reps in TARGETS:
        p = '%s/%s/op_kernel/radius.cpp' % (OPS, pkg)
        s = io.open(p, encoding='utf-8', newline='').read()
        before = hashlib.md5(s.encode('utf-8')).hexdigest().upper()
        print('=== %s  md5 %s  %d B' % (pkg, before, len(s.encode('utf-8'))))
        for old, new, want in reps:
            got = s.count(old)
            if got != want:
                print('  !! 锚点出现 %d 次（期望 %d）: %r' % (got, want, old[:60]))
                bad += 1
                continue
            s = s.replace(old, new)
            print('  ok x%d  %s' % (got, old.strip()[:70]))
        s = s.replace('\r\n', '\n')
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(s)
        after = hashlib.md5(s.encode('utf-8')).hexdigest().upper()
        print('  -> md5 %s  %d B  crlf %d\n' % (after, len(s.encode('utf-8')), s.count('\r\n')))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
