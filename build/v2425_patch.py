# -*- coding: utf-8 -*-
"""施工：`ops/radius/v2425-c6poolbatch`（血统 = `v2335-us4-fma`，340492 B / md5 6c4387b2…）。

唯一变量 = **③ 池重建的跨 run `blockCount` 合批**（`!f16s` 分支，L5092–5102）：
  26 个 run 的 `sCnt` 全相等 且 `cOff[sCell[s]] = ust + s*ucn`（等距）⇒ 一面一发
  `DataCopyPad(…, {(uint16_t)nsl, ucn*4, 0u, pad*4, 0u}, padF)`，descriptor 形态**照抄** L4594 / L4611
  的既有先例（`{blockCount, blockLen 字节, srcGap 字节, dstGap 字节, 0}`）；不满足 ⇒ 原样逐 run。

同时保留 `②`（`cnt` 搭车 `gST` 行尾槽，`73 → 23` 净 50 cycle/查询）：
  E1 5 个 `pCN` 写点 → 尾槽 rst-1｜E6 跳过阶段 6 的 `gCN` DMA｜E7 阶段 6 从尾槽读回。

**`①`（行 DMA 合批）不建**：`v2422` 插桩已判死（`merge = 0/1288`，布局下界），留着只是死码 + `(nb+1)` 次 UB 读税。

UB：新增缓冲 **0 个**（尾槽复用 `u.row32`，回读复用 `u.dd`，池 DMA 只是改 descriptor）。
"""
import io
import os
import sys

PKG = os.path.join('ops', 'radius', 'v2425-c6poolbatch')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')
MARK = '[v2425]'


def ind_of(line):
    return line[:len(line) - len(line.lstrip())]


def main():
    raw = io.open(KER, encoding='utf-8', newline='').read()
    if MARK in raw:
        print('SKIP: 已打过补丁（文件里已有 %s 标记）' % MARK)
        return 0
    L = raw.split('\n')

    def at(i):
        return L[i - 1]

    chk = [
        (5241, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5347, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5412, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5460, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5496, 'pCN[(uint32_t)qi] = 0.0f;'),
        (5509, 'DataCopyPad(u.dd, gCN[(uint32_t)q0],'),
        (5541, 'PipeBarrier<PIPE_ALL>();'),
        (5539, 'DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],'),
        (5087, 'DataCopyPad(u.ppj[wrj], gSJ[(uint32_t)cstart],'),
        (5092, 'for (int32_t s = 0; s < nsl; ++s) {'),
        (5093, 'const int32_t ccnt = sCnt[s];'),
        (5094, 'const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);'),
        (5095, 'DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);'),
        (5096, 'DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);'),
        (5097, 'if (DD == 3) {'),
        (5098, 'DataCopyPad(u.ppz[wr], gSZ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);'),
        (5100, 'DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);'),
        (5101, 'wr += (ccnt + 7) & ~7;'),
        (5102, '}'),
        (5104, 'PipeBarrier<PIPE_ALL>();'),
        (4238, 'const int32_t rst = kW ?'),
        (4219, 'const bool kW = ((a.k & 7) != 0);'),
    ]
    bad = [(i, s) for i, s in chk if s not in at(i)]
    assert not bad, 'ANCHOR MISS %r' % bad
    assert at(5092).startswith('            for '), 'E8 indent=%r' % at(5092)

    edits = []

    # ---------------- E8: 池重建跨 run 合批（唯一变量） ----------------
    j8 = ind_of(at(5092))
    e8 = [
        j8 + '// ==== ' + MARK + ' 池重建：26 个 run 一面一发 blockCount 合批（唯一变量） ====',
        j8 + '//   判据：sCnt 全相等 且 cOff[sCell[s]] = ust + s*ucn（GM 侧等距、无 gap）⇒ 一发覆盖 nsl 个 run。',
        j8 + '//   descriptor 形态照抄既有先例 L4594/L4611：{blockCount, blockLen(字节), srcGap(字节), dstGap(字节), 0}。',
        j8 + '//   不满足 ⇒ 退回下面原逐 run 循环（与血统逐字节同构）。',
        j8 + 'const int32_t wr0 = wr;',
        j8 + 'int32_t ucn = 0, ust = 0;',
        j8 + 'bool uniP = (nsl > 1);',
        j8 + 'if (uniP) {',
        j8 + '    ucn = sCnt[0];',
        j8 + '    ust = (int32_t)u.cOff.GetValue((uint32_t)sCell[0]);',
        j8 + '    if (ucn <= 0) { uniP = false; }',
        j8 + '}',
        j8 + 'if (uniP) {',
        j8 + '    for (int32_t s = 1; s < nsl; ++s) {',
        j8 + '        if ((sCnt[s] != ucn) ||',
        j8 + '            ((int32_t)u.cOff.GetValue((uint32_t)sCell[s]) != (ust + s * ucn))) { uniP = false; break; }',
        j8 + '    }',
        j8 + '}',
        j8 + 'if (uniP) {',
        j8 + '    const uint32_t sB = (uint32_t)(ucn * 4);                          // blockLen（字节）',
        j8 + '    const uint32_t dB = (uint32_t)(((((ucn + 7) & ~7)) - ucn) * 4);    // dstGap（字节，0~28）',
        j8 + '    DataCopyPad(u.ppx[wr0], gSX[(uint32_t)ust], {(uint16_t)nsl, sB, 0u, dB, 0u}, padF);',
        j8 + '    DataCopyPad(u.ppy[wr0], gSY[(uint32_t)ust], {(uint16_t)nsl, sB, 0u, dB, 0u}, padF);',
        j8 + '    if (DD == 3) {',
        j8 + '        DataCopyPad(u.ppz[wr0], gSZ[(uint32_t)ust], {(uint16_t)nsl, sB, 0u, dB, 0u}, padF);',
        j8 + '    }',
        j8 + '    DataCopyPad(u.ppj[wr0], gSJ[(uint32_t)ust], {(uint16_t)nsl, sB, 0u, dB, 0u}, padF);',
        j8 + '    wr += nsl * ((ucn + 7) & ~7);',
        j8 + '} else {',
    ]
    e8.extend(L[5092 - 1:5102])                   # 原逐 run 循环（含 for/if/…/}）逐字节保留
    e8.append(j8 + '}')
    edits.append((5092, 5102, e8))

    # ---------------- E7: 阶段 6 从行尾槽读回 cnt（插在 L5541 后） ----------------
    i7 = ind_of(at(5541))
    edits.append((5542, 5541, [
        i7 + '// ' + MARK + ' cnt 搭车：本批 nb 行已从 gST 读进 u.row32（行距 rst）⇒ 从尾槽 rst-1 取回',
        i7 + '//   合法性：kW ⇒ rst = (kk+7)&~7 ≥ kk+1 ⇒ 尾槽恒落在 kk 之外（k=9/10/15/17/23/31 → rst-1=15/15/15/23/23/31）',
        i7 + 'for (int32_t rq = 0; rq < nb; ++rq) {',
        i7 + '    u.dd.SetValue((uint32_t)(tb + rq),',
        i7 + '        (float)(int32_t)u.row32.GetValue((uint32_t)(rq * (int32_t)rst + ((int32_t)rst - 1))));',
        i7 + '}',
        i7 + 'PipeBarrier<PIPE_ALL>();',
    ]))

    # ---------------- E6: 跳过阶段 6 的 gCN DMA ----------------
    edits.append((5509, 5509, [
        '    if (!(kW && (!kScal))) {',
        at(5509),
        '    }',
    ]))

    # ---------------- E4: 空查询腿 ----------------
    i4 = ind_of(at(5496))
    edits.append((5496, 5496, [
        i4 + 'if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(t * kk8 + (kk8 - 1)), (int32_t)0); }',
        i4 + 'else { ' + at(5496).strip() + ' }',
    ]))

    # ---------------- E3 / E2b: 标量腿（单行，行内偏移 0） ----------------
    for ln in (5460, 5412):
        ix = ind_of(at(ln))
        edits.append((ln, ln, [
            ix + 'if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }',
            ix + 'else { ' + at(ln).strip() + ' }',
        ]))

    # ---------------- E2: !spOK 腿 ----------------
    i2 = ind_of(at(5347))
    edits.append((5347, 5347, [
        i2 + 'if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(tq * kk8 + (kk8 - 1)), (int32_t)cnt); }',
        i2 + 'else { ' + at(5347).strip() + ' }',
    ]))

    # ---------------- E1: spOK 腿（Cast 刚写过整行 ⇒ 必须 V→S 排序） ----------------
    i1 = ind_of(at(5241))
    edits.append((5241, 5241, [
        i1 + '// ' + MARK + ' cnt==kk 时 nc8 == rst == kk8 ⇒ 上面那道 Cast 会写满尾槽 ⇒ 必须先把 V 的写做完',
        i1 + 'if (kW && (!kScal)) { PipeBarrier<PIPE_ALL>(); rw.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }',
        i1 + 'else { ' + at(5241).strip() + ' }',
    ]))

    edits.sort(key=lambda x: -x[0])
    limit = 10 ** 9
    for s, e, new in edits:
        assert e < limit, 'edit overlap at %r (limit %d)' % ((s, e), limit)
        limit = s
        if e >= s:
            L[s - 1:e] = new
        else:
            L[s - 1:s - 1] = new
    out = '\n'.join(L)
    assert out.count('\r') == 0
    io.open(KER, 'w', encoding='utf-8', newline='\n').write(out)
    print('OK: patched %s -> %d B' % (KER, len(out.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
