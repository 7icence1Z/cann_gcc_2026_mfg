# -*- coding: utf-8 -*-
"""[v328] 热路径指令数口径：把 `RadiusScanQuery` 单独抽到一个 TU 里（只有一个调用点 ⇒
gcc 必然内联成一个函数），`g++ -O1 -S` 出汇编，然后按"回边"切出循环体数指令。

口径（写进报告时必须一起给）：
  工具   = g++ 15.2.0 (MinGW-W64)，`-O1 -std=c++17 -S -fno-asynchronous-unwind-tables`
  范围   = 生成的 `asm_<tag>.s` 里 `probe_DD_FP16` 这个函数（CORE 段原样 + 一个只调
           `RadiusScanQuery<DD,FP16>` 的薄包装 ⇒ 函数体就是这条查询扫描的全部代码）
  循环体 = 从回边目标标签到回边分支本身（含循环簿记 `j += 8` / `cmp` / `jmp`），
           指令 = 汇编里以 tab 开头的非 `.` 指令行（标签、`.cfi*` 不计）
  "直线路径" = 从回边标签起，到**第一条能跳过命中写块的条件分支**为止的指令条数
           （= 一个 8 点组在"零命中"时的直线路径，也正是 c1/c4/c6 的主路径）

⚠️ 这是 **g++/x86 侧**的汇编，不是昇腾 ccec 的汇编 ⇒ 只能当"每 8 点的标量指令条数"的
   同口径相对值（旧→新），不能当绝对周期数。
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OUTD = os.path.join(HERE, 'work')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
OLD_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
NEW_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v328-bitmask', 'op_kernel', 'radius.cpp')

PRELUDE = '#include <cstdint>\n#include <cstdio>\n#include <cmath>\n#define __aicore__\n#define __gm__\n'

WRAP = r'''
// 薄包装：唯一调用点 ⇒ RadiusScanQuery 被内联进来，函数体 = 整条查询扫描
extern "C" void probe_%(tag)s(__gm__ int64_t *o0, __gm__ int64_t *o1, __gm__ uint8_t *xbase,
                             long long i, long long xb, long long xe, long long k, long long ign,
                             float y0, float y1, float y2, float r, float r2) {
    RadiusScanQuery<%(dd)d, %(fp16)s>(i, xb, xe, /*yb=*/0, xbase, y0, y1, y2, r, r2, k,
                                     ign != 0, o0, o1,
                                     0, 0x7FFFFFFFFFFFFFFFLL, 0, 0x7FFFFFFFFFFFFFFFLL,
                                     /*probe=*/false, /*xbe=*/0, /*n=*/0, /*bhead=*/false);
}
'''

CMP = ('comiss', 'comisd', 'ucomiss', 'ucomisd')
BR = re.compile(r'^j(?!mp)')       # 条件跳转
JMP = re.compile(r'^j')            # 任意跳转（回边检测用：gcc 旋转循环的尾巴常是 jmp）


def load_core(path):
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    a = '// ======== [CORE-BEGIN] ========'
    b = '// ======== [CORE-END] ========'
    return src.split(a, 1)[1].split(b, 1)[0]


def build_asm(core, tag, dd, fp16, opt):
    src = PRELUDE + core + (WRAP % {'tag': tag, 'dd': dd, 'fp16': 'true' if fp16 else 'false'})
    sp = os.path.join(OUTD, 'asm_%s.cpp' % tag)
    ap = os.path.join(OUTD, 'asm_%s.s' % tag)
    with open(sp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    cmd = ['g++', opt, '-std=c++17', '-w', '-S', '-fno-asynchronous-unwind-tables',
           '-o', ap, sp]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译失败 %s:\n%s' % (tag, (p.stderr or '')[:3000]))
    return ap


def slice_func(text, name):
    """切出一个函数：从它的标签起到下一个"真正的全局符号"（LFB/LFE/.L 之外的列 0 标签）
    或 .globl/.section/.def/.ident 为止。"""
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        s = ln.rstrip()
        if s.endswith(':') and not ln[:1].isspace() and name in s:
            start = i
            break
    if start is None:
        raise SystemExit('找不到函数 %s' % name)
    body = []
    for ln in lines[start + 1:]:
        s = ln.rstrip()
        if ln[:1].isspace() and s.lstrip().split(' ')[0] in ('.globl', '.ident', '.file'):
            break
        if s and not ln[:1].isspace() and s.endswith(':'):
            lab = s[:-1].lstrip('.')
            if not lab.startswith('LFB') and not lab.startswith('LFE') and not s.startswith('.L'):
                break
        body.append(ln)
    return body


def loops(body):
    """返回 [(label, lo, hi, n_instr, n_cmp, n_cond_branch), ...]（只认块内回边）。"""
    labels = {}
    for i, ln in enumerate(body):
        s = ln.rstrip()
        if s.endswith(':') and not ln[:1].isspace():
            labels[s[:-1]] = i
    inst = []                          # (行号, 助记符)
    for i, ln in enumerate(body):
        s = ln.strip()
        if not s or s.startswith('.') or s.endswith(':'):
            continue
        inst.append((i, s.split()[0].split('\t')[0]))
    res = []
    for idx, (ln_i, mn) in enumerate(inst):
        if not JMP.match(mn):
            continue
        s = body[ln_i]
        mt = s.split(None, 1)
        if len(mt) < 2:
            continue
        tgt = mt[1].strip()
        if tgt not in labels or labels[tgt] > ln_i:
            continue                   # 前向分支 / 跨函数
        lo = labels[tgt]
        inside = [(x, m) for (x, m) in inst if lo <= x <= ln_i]
        n_cmp = sum(1 for (x, m) in inside if m in CMP)
        n_br = sum(1 for (x, m) in inside if BR.match(m))
        res.append((tgt, lo, ln_i, len(inside), n_cmp, n_br))
    return res, inst


def nested_note(body, inst, lps, lo, hi):
    """若 [lo,hi] 里嵌着更小的循环（= 掩码版的 `while (msk)` 写块），返回
    (内层标签行, 内层回边行, 内层指令数)；否则 None。
    "零命中直线路径" = 整循环体 - 内层写块。"""
    inner = [t for t in lps if lo < t[1] and t[2] < hi]
    if not inner:
        return None
    inner.sort(key=lambda t: (t[2] - t[1]))
    t = inner[0]
    return (t[1], t[2], t[3])


def main():
    os.makedirs(OUTD, exist_ok=True)
    core_old = load_core(OLD_KERNEL)
    core_new = load_core(NEW_KERNEL)
    rows = []
    for opt in ('-O1', '-O2'):
        for dd, fp16 in ((2, False), (3, False), (2, True), (3, True)):
            t = 'd%d_%s_%s' % (dd, 'f16' if fp16 else 'f32', opt.replace('-', ''))
            for side, core in (('old', core_old), ('new', core_new)):
                ap = build_asm(core, side + '_' + t, dd, fp16, opt)
                text = open(ap, 'r', encoding='utf-8', errors='replace').read()
                # -O1：RadiusScanQuery 不内联 ⇒ 直接分析它自己的符号（与 hostsim 的编译口径一致）
                # -O2：内联进 probe_<tag> ⇒ 分析那个薄包装（同一段代码，仅作交叉验证）
                name = 'RadiusScanQuery' if opt == '-O1' else ('probe_%s_%s' % (side, t))
                body = slice_func(text, name)
                lps, inst = loops(body)
                rows.append((opt, dd, fp16, side, name, len(body), lps, body, inst))
                print('%s DD=%d %-3s %-3s 函数 %-14s 体 %4d 行；循环 %d 个: %s'
                      % (opt, dd, 'f16' if fp16 else 'f32', side,
                         'RsQ' if opt == '-O1' else 'wrapper', len(body), len(lps),
                         ', '.join('cmp%d/instr%d@%s' % (x[4], x[3], x[0]) for x in lps)))
    with open(os.path.join(HERE, 'asm_count.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# v328 热路径指令数明细（口径见 asmcount.py 顶部）\n\n')
        for (opt, dd, fp16, side, name, nb, lps, body, inst) in rows:
            f.write('== %s DD=%d %s %-3s  （函数 %d 行，循环 %d 个）\n'
                    % (opt, dd, 'f16' if fp16 else 'f32', side, nb, len(lps)))
            for (lab, lo, hi, ni, nc, nb_) in lps:
                nn = nested_note(body, inst, lps, lo, hi)
                if nn is None:
                    f.write('   循环 %-14s n_instr=%-4d n_cmp=%-2d n_br=%-2d 内层写块: 无\n'
                            % (lab, ni, nc, nb_))
                else:
                    f.write('   循环 %-14s n_instr=%-4d n_cmp=%-2d n_br=%-2d '
                            '内层写块 n_instr=%d  ⇒ 零命中直线路径 ≈ %d\n'
                            % (lab, ni, nc, nb_, nn[2], ni - nn[2]))
            f.write('\n')
    print('明细 -> asm_count.txt ; 汇编 -> work/asm_*.s')
    return 0


if __name__ == '__main__':
    sys.exit(main())
