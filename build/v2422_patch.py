# -*- coding: utf-8 -*-
"""[v2422-c6rowbatch] 施工：把 c6 写回路径的行 DMA 合批（唯一变量 = ① 合批）。

血统 = ops/radius/v2335-us4-fma （340492 B / md5 6c4387b2b496c7750af718932ce9b9d9）
新包 = ops/radius/v2422-c6rowbatch

改动（lead 施工单 ①②③；② 由 ①+③ 免费实现，见 NOTES.md §2）：
  ③ cnt 搭车进 gST 行尾槽 rst-1：5 个 pCN 写点全改（L5241 / 5347 / 5412 / 5460 / 5496）
  ① 行数据合批：`!spOK` 腿里把 nb 次 `rst*4 B` DataCopyPad 合成 1 次 `nb*rst*4 B`
     （**不假设 qi 连续**，每批用 nb+1 次 UB 标量读实测；不连续就退回逐行臂）
  ③' 阶段 6 改从行尾槽读回 cnt（跳过 gCN 那次 DMA）

UB 预算：新增缓冲 **0 个**（`AGENTS §4(b)`：`slab+packet = 4096 float` 已贴顶）。
  合批写复用 `u.row32`（本来就装 nb 行、行距 kk8 ≡ rst，见 L4238/4239）；
  cnt 回读复用 `u.dd`（本来就按 nq 装 float 计数，见 L5509）。

只做行号切片（自底向上），每处都断言"原文恰好 1 处"。
"""
import io
import os
import sys

PKG = os.path.join('ops', 'radius', 'v2422-c6rowbatch')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')
MARK = '[v2422]'


def ind_of(line):
    return line[:len(line) - len(line.lstrip())]


def main():
    raw = io.open(KER, encoding='utf-8', newline='').read()
    if MARK in raw:
        print('SKIP: 已打过补丁（文件里已有 %s 标记）' % MARK)
        return 0
    L = raw.split('\n')

    def at(i):          # 1-based
        return L[i - 1]

    # ---------------- 断言原文（防串味） ----------------
    chk = [
        (5241, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5347, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5412, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5460, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;'),
        (5496, 'pCN[(uint32_t)qi] = 0.0f;'),
        (5509, 'DataCopyPad(u.dd, gCN[(uint32_t)q0],'),
        (5541, 'PipeBarrier<PIPE_ALL>();'),
        (5539, 'DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],'),
        (5543, 'GatherMask(u.spA.template ReinterpretCast<int32_t>(), u.row32,'),
        (5357, 'for (int32_t tq = 0; tq < nb; ++tq) {'),
        (5363, 'DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],'),
        (5369, '}'),
        (4238, 'const int32_t rst = kW ?'),
        (4239, 'const int32_t kk8 = rst;'),
        (4219, 'const bool kW = ((a.k & 7) != 0);'),
    ]
    bad = [(i, s) for i, s in chk if s not in at(i)]
    assert not bad, 'ANCHOR MISS %r' % bad

    edits = []          # (start, end, [new lines]) 1-based inclusive; e < s => pure insertion

    # ---------- E7: 阶段 6 kW 批循环里从行尾槽读回 cnt（纯插入在 L5541 之后） ----------
    i7 = ind_of(at(5541))
    e7 = [
        i7 + '// ' + MARK + ' cnt 搭车：本批 nb 行已从 gST 读进 u.row32（行距 rst）⇒ 从尾槽 rst-1 取回',
        i7 + '//   合法性：kW ⇒ rst = (kk+7)&~7 ≥ kk+1 ⇒ 尾槽恒落在 kk 之外（k=9/10/15/17/23/31 → rst-1=15/15/15/23/23/31）',
        i7 + 'for (int32_t rq = 0; rq < nb; ++rq) {',
        i7 + '    u.dd.SetValue((uint32_t)(tb + rq),',
        i7 + '        (float)(int32_t)u.row32.GetValue((uint32_t)(rq * (int32_t)rst + ((int32_t)rst - 1))));',
        i7 + '}',
        i7 + 'PipeBarrier<PIPE_ALL>();',      # S 读 row32 完 -> 下一批 MTE2 才可覆写
    ]
    edits.append((5542, 5541, e7))

    # ---------- E6: 阶段 6 跳过 gCN 读（kW && !kScal 时 gCN 已无人写） ----------
    edits.append((5509, 5509, [
        '    if (!(kW && (!kScal))) {',
        at(5509),
        '    }',
    ]))

    # ---------- E4: 空查询腿 pCN -> 尾槽 0 ----------
    i4 = ind_of(at(5496))
    edits.append((5496, 5496, [
        i4 + 'if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(t * kk8 + (kk8 - 1)), (int32_t)0); }',
        i4 + 'else { ' + at(5496).strip() + ' }',
    ]))

    # ---------- E3 / E2b: 标量腿（单行，行内偏移 0） ----------
    for ln in (5460, 5412):
        ix = ind_of(at(ln))
        edits.append((ln, ln, [
            ix + 'if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }',
            ix + 'else { ' + at(ln).strip() + ' }',
        ]))

    # ---------- E5: 合批写回（唯一变量） ----------
    j = ind_of(at(5357))
    e5 = [
        j + '// ==== ' + MARK + ' 行数据合批（唯一变量）：批内 nb 行已在 u.row32 按 kk8 ≡ rst 行距铺好 ====',
        j + '//   连续性**不假设**：每批用 nb+1 次 UB 标量读实测；不连续 ⇒ 退回下面的逐行臂（与基线逐字节同构）。',
        j + 'int64_t qi0m = 0;',
        j + 'bool kwCont = false;',
        j + 'if (kW && (!kScal) && (nb > 1)) {',
        j + '    qi0m = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);',
        j + '    kwCont = true;',
        j + '    for (int32_t qgm = 0; qgm < nb; ++qgm) {',
        j + '        if ((int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + qgm)) != qi0m + (int64_t)qgm) {',
        j + '            kwCont = false; break;',
        j + '        }',
        j + '    }',
        j + '}',
        j + 'if (kwCont) {',
        j + '    RPAD((int64_t)qi0m * (int64_t)rst * 4, (int64_t)nb * (int64_t)rst * 4);',
        j + '    DataCopyPad(gST[(uint32_t)(qi0m * rst)], u.row32,',
        j + '                {1u, (uint32_t)(nb * rst * 4), 0u, 0u, 0u});',
        j + '} else {',
    ]
    e5.extend(L[5357 - 1:5369])                  # 原逐行臂整段保留（逐字节同构的退路）
    e5.append(j + '}')
    edits.append((5357, 5369, e5))

    # ---------- E2: !spOK 腿 pCN -> 尾槽（批内第 tq 行） ----------
    i2 = ind_of(at(5347))
    edits.append((5347, 5347, [
        i2 + 'if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(tq * kk8 + (kk8 - 1)), (int32_t)cnt); }',
        i2 + 'else { ' + at(5347).strip() + ' }',
    ]))

    # ---------- E1: spOK 腿 pCN -> 尾槽（rw 即批内第 tq 行） ----------
    i1 = ind_of(at(5241))
    edits.append((5241, 5241, [
        i1 + 'if (kW && (!kScal)) { rw.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }',
        i1 + 'else { ' + at(5241).strip() + ' }',
    ]))

    # ---------------- 自底向上套用 ----------------
    edits.sort(key=lambda x: -x[0])
    limit = 10 ** 9
    for s, e, new in edits:
        assert e < limit, 'edit overlap at %r (limit %d)' % ((s, e), limit)
        limit = s
        if e >= s:
            L[s - 1:e] = new
        else:
            L[s - 1:s - 1] = new                 # 纯插入：插在行 s 之前 ⇒ 即 L(s-1) 之后
    out = '\n'.join(L)
    assert out.count('\r') == 0
    io.open(KER, 'w', encoding='utf-8', newline='\n').write(out)
    print('OK: patched %s -> %d B' % (KER, len(out.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
