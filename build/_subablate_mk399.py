# -*- coding: utf-8 -*-
"""生成 `ops/radius/v399-segearly`（乙批：每元素效率 / 段内早退）。

做法：整目录复制 `ops/radius/v373-ntab`，然后把 `RadiusGridScan` 的**逐查询循环体**
（v373 行 1140–1193，一次 2048 lane 稠密扫描）换成**按 SEG=256 点小段推进、凑满 K 立即跳出**
的等价实现（形态逐字沿用本仓已上过真机的 `v392-uballfast` 的 `RadiusUballScan` 段循环）。

唯一变量：`RadiusGridScan` 内层「每查询一次 2048 lane」→「每查询多次 256 lane + 段间早退」。
其余一切（块载入 / Duplicate(GRID_FAR) / Gather 去交错 / 造表 / 空槽收尾 / 写端 / 屏障位置）一字不动。

断言（任一不成立就停，不落盘）：
  * 血统包 md5 = 7CB9B829557423C8F0D011D845853ACA
  * 被替换的第一行/最后一行文本逐字匹配（行号漂移会立刻炸）
  * 落盘文件无 `\\r`（UTF-8 / LF）
用法： python -X utf8 -B build\\_subablate_mk399.py
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v373-ntab')
DST = os.path.join(ROOT, 'ops', 'radius', 'v399-segearly')
KER = os.path.join('op_kernel', 'radius.cpp')
BASE_MD5 = '7CB9B829557423C8F0D011D845853ACA'

# v373 里被替换的行区间（1-based，含两端）
L0, L1 = 1140, 1193
HEAD = '            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----'
TAIL = '            }'

NEW = '''            // ---- 逐查询：按 SEG 小段推进，凑满 K 立即跳下一条（v399）----
            //
            // [v399 · 乙批] **本包唯一变量**：内层粒度从「每查询一次 2048 lane」改成
            //   「每查询多次 SEG(=256) lane，凑满 K 立即 break」。
            //   动机：基线把整块的 2048 个点都算完才看 `cntq >= kk`。命中密度高时（c3/c5）
            //   或 K 小、命中集中时（c1/c7），一个查询的真命中往往落在段号很小的位置，
            //   后面的 lane 是纯浪费（8 条原语 + CompareScalar + GatherMask 全按 `al` 计价）。
            //   段内早退把这部分按段切掉；**每段的成本与基线同样的指令序列**，只是宽度 256 而非 2048。
            //
            // 等价性（逐位，不需实测）：
            //   ① 段的推进序 = 点下标升序，与基线「块内一次全扫」的扫描序**逐点相同**
            //      ⇒ 每个查询的命中列表（及其前 K 个）逐元素相同；
            //   ② 段尾 `[seg, SEG)` 必是 `GRID_FAR`：块载入时 `Duplicate(GRID_FAR)` 铺满 `[0, NB)`，
            //      `Gather` 只覆盖 `[0, nvu)` ⇒ 那一段的值恒为 1e30 ⇒ 平方成 inf ⇒ 永不命中
            //      （而且 `GatherMask` 的读掩码数按 `seg` 截断，与基线「CompareScalar 用对齐宽度
            //      `al`、GatherMask 用真实点数 `nvu`」的不对称形态逐字同构）；
            //   ③ `SEG | NB`（2048/256 = 8）且 `sb` 恒为 SEG 的倍数 ⇒ 段基址 `oC + sb*4` 恒
            //      1024 B 对齐，且 `sb + SEG <= NB` ⇒ 永不越出平面缓冲；
            //   ④ `cntq` 在段间只在寄存器里累加，**每查询仍只写一次 `qct`**（与基线同位同形）；
            //      `qfl`/`remain` 的更新条件与基线逐字相同 ⇒ 块级早退行为不变。
            //
            // 历史口径（保留，勿删）：v350·C 的「掩码里清自己那一位」已被证明不可靠（位序未知）⇒
            //   自剔除仍在取出时逐槽跳过；v358 的 `GatherMask(sel, ixs, ...)` 仍是压实形态。
            for (int64_t q = 0; q < nq; ++q) {
                if (qfl.GetValue((uint32_t)q) != 0u) { continue; }
                SetFlag<HardEvent::S_V>(0);
                WaitFlag<HardEvent::S_V>(0);
                const float yy0 = qy0.GetValue((uint32_t)q);
                const float yy1 = qy1.GetValue((uint32_t)q);
                const float yy2 = (DD == 3) ? qy2.GetValue((uint32_t)q) : 0.0f;
                int64_t cntq = (int64_t)qct.GetValue((uint32_t)q);   // [v399] 提前读一次，段间不再读 qct
                for (int64_t sb = 0; sb < (int64_t)nvu && cntq < kk; sb += SEG) {
                    const int64_t seg = (((int64_t)nvu - sb) < SEG) ? ((int64_t)nvu - sb) : SEG;
                    const uint32_t sal = (uint32_t)SEG;   // 64 对齐的固定宽度；段尾 [seg, SEG) 是 GRID_FAR
                    // 段基址 = 平面基址 + sb*4 B（sb 恒为 SEG 的倍数 ⇒ 1024 B 对齐）
                    LocalTensor<float> s0(TPosition::VECCALC, oC0 + (uint32_t)(sb * 4), sal);
                    LocalTensor<float> s1(TPosition::VECCALC, oC1 + (uint32_t)(sb * 4), sal);
                    LocalTensor<float> s2(TPosition::VECCALC, oC2 + (uint32_t)(sb * 4),
                                          (uint32_t)(DD == 3 ? SEG : 1));
                    // d2 = (x0-y0)^2 + (x1-y1)^2 [+ (x2-y2)^2] —— 与标量 oracle 的累加次序逐位相同
                    Adds(d2, s0, -yy0, sal);
                    Mul(d2, d2, d2, sal);
                    Adds(tt, s1, -yy1, sal);
                    Mul(tt, tt, tt, sal);
                    Add(d2, d2, tt, sal);
                    if (DD == 3) {
                        Adds(tt, s2, -yy2, sal);
                        Mul(tt, tt, tt, sal);
                        Add(d2, d2, tt, sal);
                    }
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk8, d2, a.r2, CMPMODE::LE, sal);
                    PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 → GatherMask 读掩码
                    uint64_t selv = 0;
                    GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), true, (uint32_t)seg,
                               {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 sel
                    int64_t nh = (int64_t)selv;
                    if (nh > seg) { nh = seg; }   // 防御：出参异常时不许越读 UB
                    for (int64_t r = 0; r < nh && cntq < kk; ++r) {
                        const int64_t g = nbase + sb + (int64_t)sel.GetValue((uint32_t)r);
                        // ignore_same_index = 取出时逐槽跳过（与标量链逐位同口径）
                        if (!(a.ignSame && g == qbase + q)) {
                            RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }
                    if (cntq >= kk) { break; }
                }
                qct.SetValue((uint32_t)q, (uint32_t)cntq);
                if (cntq >= kk) { qfl.SetValue((uint32_t)q, 1u); --remain; }
            }'''

# `SEG` 常量：插在块循环之前（v373 行 1091 `for (int64_t nbase = 0; ...)` 的前一行）
SEG_ANCHOR = '        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {'
SEG_DECL = '''        // [v399] 段宽：256 点 = 4 个 64 lane 组（CompareScalar 的 64 对齐单位），且 256 | NB(2048)。
        //   取 256 而不是 512/1024：段越窄，早退能省下的"最后一截"越多，但屏障按段计价；
        //   256 正好是 v392 在真机同族形态上用过的宽度（`RadiusUballScan` 的 SEG），不引入未证常数。
        const int64_t SEG = 256;
'''
SEG_END = '''        }

        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----'''


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()


def main():
    s = os.path.join(SRC, KER)
    assert md5(s) == BASE_MD5, md5(s)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, KER)
    raw = io.open(p, encoding='utf-8', newline='').read()
    assert '\r' not in raw
    lines = raw.split('\n')
    assert len(lines) == 1593, len(lines)          # 1592 行 + 末行空串
    assert lines[L0 - 1] == HEAD, lines[L0 - 1]
    assert lines[L1 - 1] == TAIL, repr(lines[L1 - 1])
    assert 'qct.SetValue' in lines[L1 - 3], lines[L1 - 3]
    out = lines[:L0 - 1] + NEW.split('\n') + lines[L1:]
    txt = '\n'.join(out)
    # SEG 常量
    assert txt.count(SEG_ANCHOR) == 1
    txt = txt.replace(SEG_ANCHOR, SEG_DECL + SEG_ANCHOR)
    assert '\r' not in txt
    io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
    print('v399-segearly kernel %d B  md5 %s  行数 %d' %
          (os.path.getsize(p), md5(p), txt.count('\n')))
    # 其余 4 文件必须与血统逐字节相同
    for name in sorted(os.listdir(SRC)):
        if name == 'op_kernel':
            continue
        a, b = os.path.join(SRC, name), os.path.join(DST, name)
        if os.path.isdir(a):
            continue
        assert md5(a) == md5(b), name
    print('其余文件与血统逐字节相同 OK')


if __name__ == '__main__':
    main()
