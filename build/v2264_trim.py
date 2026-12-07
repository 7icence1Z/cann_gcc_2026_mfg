# -*- coding: utf-8 -*-
"""把本臂自己的注释压到最短，腾出上传体积（基线注释一个字节都不动）。

每个区间替换前都断言「区间内每一行都是纯注释行」——防手误改到代码。
"""
import io

P = r'ops\radius\v2264-c3-stream\op_kernel\radius.cpp'
lines = io.open(P, encoding='utf-8', newline='').read().split('\n')

REPL = [
    (5660, 5680, [
        "// ============================================================================",
        "// [v2264 · 唯一变量] c3「流式 + 私有池」臂（血统 v2221-s4pack-c4dma；本文件其余部分逐字节未动）",
        "//   做法：按空间把 bn 核切成 br×bc 超格；每核把全量 n 点流式过一遍，把落进本格矩形的候选压进 UB",
        "//   私有池，再逐查询只对池做球测 ⇒ 每查询比较量从 n 降到池长（稀疏 c3 约 550~900 lane），",
        "//   无排序 / 无直方图 / 无 rdma 表。",
        "//   红线：全臂**零 `SyncAll`**（门只看 shape/对齐/UB，与数据、核号无关 ⇒ 全核判决必然一致），",
        "//   唯一的 `return false` 在任何写出之前。池溢出**不**回退：基线与本臂分查询的方式不同，",
        "//   部分核回退会漏行 ⇒ 走 P4b 逐查询全域重扫（j 升序、满 k 即停）。",
        "//   与 PLAN 的偏离：① 无 P1 直方图/无 SyncAll（改固定超格，P4 不均 ≈1.45× `[UNVERIFIED]`）；",
        "//   ② 无环扫（池已给严格 j 升序；`GatherMask` 掩码基址须 32 lane 对齐）。详见 NOTES.md。",
        "// ============================================================================",
    ]),
    (5689, 5690, [
        "    // 池 j 的浮点副本：`ignSame` 惩罚链要 j 的**浮点值**（int32 池当 float 读是次正规 / NaN）",
    ]),
    (5714, 5716, [
        "    // 本格矩形判定：w1 = Σ_axis max(lo-axis,0) + max(axis-hi,0) ⇒ 一次 `CompareScalar(LE, 0)`",
    ]),
    (5804, 5805, [
        "    // 采样包围盒：前 32 点 / 64 次标量 UB 读 ≈ 0.26 µs（改 128 点 = 1.05 µs）",
    ]),
    (5857, 5859, [
        "    // ===== 4. P3：流式扫全量 n 点，按 j 升序把「本格矩形 +r」内的点压进私有池 =====",
    ]),
    (5869, 5871, [
        "    // ===== 3b. 池区一次性铺 1e30：`GatherMask` 只覆前 cnt lane ⇒ 空洞/尾 lane 的 d2 恒 inf、永不假命中",
    ]),
    (5895, 5897, [
        "            // 属性分支（全核一致）；惩罚链要 j 的**浮点值**：借已空闲的 raw 造 0..len-1 浮点坡道 + Adds(st)",
    ]),
    (5913, 5914, [
        "        // 按 8 lane 推进：向量写基址须 32 B 对齐；中间空洞由 sx=1e30 保证永不命中",
    ]),
    (5946, 5949, [
        "            // 命中缓冲先铺 -1；`GatherMask` 只覆前 cnt lane ⇒ 空槽天然是 -1（v626 生产证据）",
    ]),
    (5994, 5994, [
        "                        // 同一套浮点坡道（raw 在本块两次 Gather 之后已空闲）",
    ]),
    (6014, 6014, [
        "                    // 块命中缓冲复用 cx（本块已用完；下一块会被 Gather 覆盖）",
    ]),
    (6024, 6025, [
        "                        // 回退支路用标量搬运（≤kk 次）：nhit 是任意值、向量写基址须 32 B 对齐，换掉 507035",
    ]),
    (6034, 6037, [
        "            // --- P5 写回：plane1 = j；plane0 = 前 nhit 槽 qi、其余 -1（全程 int32）---",
    ]),
    (6041, 6043, [
        "            // 常量段必须是 **int32 值 qi**（float 0.0 铺底 + `Adds<int32>`；int32 当 float 读会得 NaN）",
    ]),
]

# 从下往上替换，保证行号不漂
saved = 0
for a, b, new in sorted(REPL, key=lambda x: -x[0]):
    seg = lines[a - 1:b]
    for k, l in enumerate(seg):
        assert l.strip().startswith('//'), 'L%d 不是纯注释行: %r' % (a + k, l[:60])
    old_b = len('\n'.join(seg).encode('utf-8'))
    new_b = len('\n'.join(new).encode('utf-8'))
    saved += old_b - new_b
    lines[a - 1:b] = new

txt = '\n'.join(lines)
assert '\n'.join([]) == ''
io.open(P, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(P, 'rb').read()
print('saved %d B ; file now %d B ; CRLF=%d' % (saved, len(raw), raw.count(b'\r\n')))
