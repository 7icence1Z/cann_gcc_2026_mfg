# -*- coding: utf-8 -*-
"""把 `ops/radius/v543-segvec/op_kernel/radius.cpp` 里的 WR511 `diag` 仪器**整段剥离**。

## 为什么

第 219 炮（sid `6b027c4d…`，2026-11-22 13:23:25，判 `Compile Error`）。
真因：这个内核是从 devlab 孪生 `build/devlab/wr/_pkg543`（**WR511 仪器版**）恢复的，
它的 `RadiusCoreArgs` 带 `diag`、并且 `Init()` 里写 `args_.diag = td.diag;`、
`Process()` 里读 `td_.diag`。而判题包自己的 `op_kernel/radius_tiling.h`
（与判题通过的 `v511-f2cast` **逐字节相同**、md5 1036A150…）里 `struct RadiusTilingData`
**没有 `diag` 成员** ⇒ bisheng 报 "no member named 'diag'"。

本地为什么看不见：`_suite_vec.py` / `_suite_seg.py` / hostsim 只抽
`[CORE-BEGIN]..[CORE-END]` 的核心，用的是 harness 自己那份 `RadiusCoreArgs`，
**从不编译** `KernelRadius::Init/Process` 那段 ⇒ 这类"跨文件字段"错误本地恒绿。

## 判据

判题通过的 `v511-f2cast` 内核里 `diag` = 0 处、`Wr511` = 0 处 ⇒ 剥离后两包**骨架同形**：
本脚本执行完，本包内核在**去掉注释**后 `diag` / `Wr511` 必须都是 0 处。

## 覆盖的 12 处

1  struct 字段；2  bit15 continue；3  bit14 最小同步；4  bit0 命中写；
5  bit1 空槽循环；6  bit0（F2 归并臂）；7  bit1（F2 空槽）；8  Wr511Burn/Wr511BucketCost 两个助手；
9  bit16 MARKER；10 五条强制臂（bit9/10/11/12/13）；11 `args_.diag = td.diag` 的原址；12 `td_.diag` 入口天花板。

用 `python -X utf8 -B build\\_segstrip511.py` 跑；幂等（已剥离则报 `ALREADY CLEAN`）。
"""

import io
import os
import re

SRC = os.path.join('ops', 'radius', 'v543-segvec', 'op_kernel', 'radius.cpp')


def load():
    with io.open(SRC, encoding='utf-8', newline='') as f:
        return f.read()


def save(s):
    with io.open(SRC, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


def code_of(s):
    """去注释后的正文（保留换行，行号不变）。"""
    def blank(m):
        return ''.join('\n' if ch == '\n' else ' ' for ch in m.group(0))
    t = re.sub(r'/\*.*?\*/', blank, s, flags=re.S)
    return re.sub(r'//[^\n]*', blank, t)


def main():
    s = load()
    code = code_of(s)
    n_diag = len(re.findall(r'\bdiag\b', code))
    n_wr = len(re.findall(r'Wr511', code))
    if n_diag == 0 and n_wr == 0:
        print('ALREADY CLEAN: diag=0 Wr511=0')
        return 0
    print('BEFORE: diag=%d Wr511=%d' % (n_diag, n_wr))

    edits = []

    # 1) struct 字段
    edits.append((
        '    uint32_t diag;    // [WR511] 写端诊断位图：0 = 正常；bit0 跳命中写，bit1 跳空槽填充\n',
        ''))

    # 2) bit15：只量 ALU+比较
    edits.append((
        '                if ((a.diag & 32768u) != 0u) { continue; }   // [WR511] bit15：只量 ALU+比较\n',
        ''))

    # 3) bit14：最小同步 V_S 取代全冲刷
    edits.append((
        '                if ((a.diag & 16384u) != 0u) {   // [WR511] bit14：最小同步 V_S 取代全冲刷\n'
        '                    SetFlag<HardEvent::V_S>(6);\n'
        '                    WaitFlag<HardEvent::V_S>(6);\n'
        '                } else {\n'
        '                    PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）\n'
        '                }\n',
        '                PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel（与 v355 同位同形态）\n'))

    # 4) bit0：命中写（向量臂）
    edits.append((
        '                    if ((a.diag & 1u) == 0u && !(a.ignSame && g == qbase + q)) {   // [WR511] bit0\n',
        '                    if (!(a.ignSame && g == qbase + q)) {\n'))

    # 5) bit1：空槽循环（向量臂）
    edits.append((
        '            for (int64_t c = ((a.diag & 2u) != 0u) ? kk : cs; c < kk; ++c) {   // [WR511] bit1\n',
        '            for (int64_t c = cs; c < kk; ++c) {\n'))

    # 6) bit0：命中写（F2 归并臂）
    edits.append((
        '                if ((a.diag & 1u) == 0u && !(a.ignSame && jv == i)) {   // [WR511] bit0\n',
        '                if (!(a.ignSame && jv == i)) {\n'))

    # 7) bit1：空槽循环（F2 臂）
    edits.append((
        '            for (int64_t c = ((a.diag & 2u) != 0u) ? kk : cntq; c < kk; ++c) {   // [WR511] bit1\n',
        '            for (int64_t c = cntq; c < kk; ++c) {\n'))

    # 8) 两个烧时间助手（含其两段注释）
    edits.append((
        '// [WR511] 烧时间助手：1 权重 = 30000 次 64 位串行乘加（同 [v319] 尺子口径，平台实测 70 us/权重）。\n'
        '//   把「这条臂跑没跑」编码进耗时（跑了才烧）⇒ 一发读出路由 + 各臂实测代价。\n'
        '__aicore__ inline void Wr511Burn(const RadiusCoreArgs &a, uint32_t w) {\n'
        '    if (w == 0u) { return; }\n'
        '    const int64_t iters = static_cast<int64_t>(w) * 30000LL;\n'
        '    uint64_t acc = 0;\n'
        '    for (int64_t t = 0; t < iters; ++t) { acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t); }\n'
        '    if (acc == 0x5DEECE66DULL) { a.o0[0] = -777777LL; }\n'
        '}\n'
        '\n'
        '// [WR511] 桶建成本微基准：每点 1 次 xorshift + 1 次 UB 随机读改写（= 计数排序 scatter 的主导项）。\n'
        '//   返回后调用方立刻 return ⇒ 输出不写（只在本仪器里用，判题包没有这段）。\n'
        '__aicore__ inline void Wr511BucketCost(const RadiusCoreArgs &a) {\n'
        '    enum { WGC = 4096 };\n'
        '    AscendC::LocalTensor<int32_t> cnt(AscendC::TPosition::VECCALC, 160u * 1024u, (uint32_t)WGC);\n'
        '    for (int64_t i = 0; i < (int64_t)WGC; ++i) { cnt.SetValue(i, 0); }\n'
        '    uint32_t h = 2463534242u;\n'
        '    int64_t acc = 0;\n'
        '    const int64_t np = static_cast<int64_t>(a.n);\n'
        '    for (int64_t i = 0; i < np; ++i) {\n'
        '        h ^= h << 13; h ^= h >> 17; h ^= h << 5;\n'
        '        const int32_t id = static_cast<int32_t>(h & 4095u);\n'
        '        const int32_t v = cnt.GetValue(id);\n'
        '        cnt.SetValue(id, v + 1);\n'
        '        acc += v;\n'
        '    }\n'
        '    if (acc == 0x7fffffffLL) { a.o0[0] = -777777LL; }\n'
        '}\n'
        '\n',
        ''))

    # 9) bit16 MARKER
    edits.append((
        '    if ((a.diag & 65536u) != 0u) { a.o0[0] = -888888LL; return; }   // [WR511] bit16 MARKER\n',
        ''))

    # 10) 五条强制臂（bit9/10/11/12/13）
    edits.append((
        '    // ---- [WR511] 强制臂：diag bit=0 时一字不执行（判题路径不受影响）----\n'
        '    if ((a.diag & 512u) != 0u) {                                               // bit9 门控臂 +8\n'
        '        if (FP16) { RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1); }\n'
        '        else      { RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1); }\n'
        '        Wr511Burn(a, 8u);\n'
        '        return;\n'
        '    }\n'
        '    if ((a.diag & 1024u) != 0u) {                                              // bit10 网格臂: 成+2 / 败+16\n'
        '        if (RadiusGridScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { Wr511Burn(a, 2u); return; }\n'
        '        Wr511Burn(a, 16u);\n'
        '    }\n'
        '    if ((a.diag & 2048u) != 0u) {                                              // bit11 桶臂: 成+4 / 败+32\n'
        '        if (!FP16 && RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { Wr511Burn(a, 4u); return; }\n'
        '        Wr511Burn(a, 32u);\n'
        '        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
        '        return;\n'
        '    }\n'
        '    if ((a.diag & 8192u) != 0u) {                                              // bit13 只建桶 +1\n'
        '        Wr511BucketCost(a);\n'
        '        Wr511Burn(a, 1u);\n'
        '        return;\n'
        '    }\n'
        '    if ((a.diag & 4096u) != 0u) {                                              // bit12 倒扫臂 +16\n'
        '        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
        '        Wr511Burn(a, 16u);\n'
        '        return;\n'
        '    }\n',
        '    // [segfix 2026-11-22] 原 [WR511] 五条"强制臂"（diag bit9/10/11/12/13 的路由门控）整段删除：\n'
        '    //   它们读 `a.diag`，而 `diag` 是 devlab 孪生专用仪器字段，判题包不交付\n'
        '    //   （tiling 里没有它 ⇒ 第 219 炮 Compile Error）。删除后本模板只剩下面正式路由，\n'
        '    //   判题路径逐字节不变（原来 diag 恒 0 ⇒ 这五条 if 从来不进）。\n'))

    # 11) Init 里那条 `args_.diag = td.diag` 的原址（现已是 segfix 注释块 + args_.diag = 0u）
    cur = load()
    m = re.search(r'[ ]*// \[segfix 2026-11-22\] \*\*判题包的 `radius_tiling\.h` 里没有 `diag`.*?'
                  r'args_\.diag = 0u;\n', cur, re.S)
    if m:
        edits.append((m.group(0),
                      '        // [segfix 2026-11-22] 此处原本是 WR511 的 `args_.diag = td.diag;`，\n'
                      '        //   而判题包 `radius_tiling.h`（= v511 那份，md5 1036A150…）没有 `diag` 字段\n'
                      '        //   ⇒ bisheng 报 "no member named \'diag\'"，第 219 炮 Compile Error 的真因。\n'
                      '        //   现连同整个 diag 仪器一起剥离（本文件代码区 0 处 diag / Wr511）。\n'))

    for old, new in edits:
        cnt = s.count(old)
        if cnt != 1:
            print('EDIT FAILED (count=%d): %s' % (cnt, old.split('\n')[0][:88]))
            return 2
        s = s.replace(old, new, 1)

    save(s)
    code2 = code_of(s)
    nd, nw = len(re.findall(r'\bdiag\b', code2)), len(re.findall(r'Wr511', code2))
    print('AFTER : diag=%d Wr511=%d  (%d B)' % (nd, nw, len(s.encode('utf-8'))))
    if nd or nw:
        for i, l in enumerate(code2.split('\n')):
            if re.search(r'\bdiag\b|Wr511', l):
                print('  LEFTOVER %d: %s' % (i + 1, l.strip()[:100]))
        print('RESULT: STRIP INCOMPLETE')
        return 3
    print('RESULT: STRIP OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
