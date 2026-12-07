# -*- coding: utf-8 -*-
"""v2160 静态向量发射普查：把 `RadiusGlobalCSR` 区的向量 API 调用按所属函数归类。

目的：回答「m=512（每核 12.8 查询）为什么能烧 141 us vec」——即找出与查询数无关的
「每核一次」「每点一次(n/40)」「每格一次(C/40)」三类固定成本。

用法：python -B build/v2160_veccensus.py [--src <path>] [--lo 3446]
"""
import io, re, sys, collections

SRC = 'ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp'
LO = 3446

VEC = ['Duplicate', 'Adds', 'Muls', 'Mul', 'Add', 'Sub', 'Maxs', 'Mins', 'Max', 'Min',
       'Cast', 'GatherMask', 'Gather', 'CompareScalar', 'Select', 'Sort32', 'MrgSort',
       'Copy', 'Exp', 'Sqrt', 'Div', 'Reciprocal', 'Abs', 'And', 'Or', 'Not',
       'ShiftLeft', 'ShiftRight', 'Transpose', 'Brcb', 'ReduceSum', 'WholeReduceSum',
       'PairReduceSum', 'BlockReduceSum', 'GetReduceMaxMinCount', 'Arange',
       'CreateVecIndex', 'SetAtomicAdd', 'DataCopyPad', 'SetValue', 'GetValue',
       'PipeBarrier', 'SetFlag', 'WaitFlag', 'SyncAll']
# 注意：Vector 类 vs 标量类 vs 搬运类分开算价
SCALAR = {'SetValue', 'GetValue'}
DMA = {'DataCopyPad', 'Copy'}
SYNC = {'PipeBarrier', 'SetFlag', 'WaitFlag', 'SyncAll'}


def load():
    s = io.open(SRC, encoding='utf-8').read()
    return s.split('\n')


def functions(lines, lo):
    """返回 [(name, start, end)] —— 用花括号配平切函数体（从 LO 起）。"""
    out = []
    pat = re.compile(r'^\s*(?:template\s*<[^>]*>\s*)?(?:__aicore__\s+)?(?:inline\s+)?'
                     r'(?:[\w:<>,\s\*&]+?\s+)?(\w+)\s*\([^;]*$')
    i = lo - 1
    n = len(lines)
    while i < n:
        l = lines[i]
        m = pat.match(l)
        if m and 'if' not in l[:l.find('(')] and 'for' not in l[:l.find('(')] and 'while' not in l[:l.find('(')]:
            # 找函数体的第一个 '{'
            j = i
            depth = 0
            started = False
            while j < n:
                for ch in lines[j]:
                    if ch == '{':
                        depth += 1
                        started = True
                    elif ch == '}':
                        depth -= 1
                if started and depth == 0:
                    out.append((m.group(1), i + 1, j + 1))
                    i = j + 1
                    break
                j += 1
            else:
                i += 1
        else:
            i += 1
    return out


def main():
    lines = load()
    fns = functions(lines, LO)
    if '--dump' in sys.argv:
        for nm, a, b in fns:
            print('%-34s L%-5d-L%-5d  %d lines' % (nm, a, b, b - a + 1))
        return
    # 归属：行号落进哪个函数（取最内层 = 起始最大的那个）
    for nm, a, b in fns:
        cnt = collections.Counter()
        for ln in range(a, b + 1):
            t = lines[ln - 1]
            for v in VEC:
                if re.search(r'(?<![\w:])' + v + r'\s*[(<]', t):
                    cnt[v] += 1
        if not cnt:
            continue
        tot_v = sum(c for k, c in cnt.items() if k not in SCALAR | DMA | SYNC)
        tot_s = sum(c for k, c in cnt.items() if k in SCALAR)
        tot_d = sum(c for k, c in cnt.items() if k in DMA)
        tot_y = sum(c for k, c in cnt.items() if k in SYNC)
        print('=== %s  L%d-L%d (vec %d / scalar %d / dma %d / sync %d) ==='
              % (nm, a, b, tot_v, tot_s, tot_d, tot_y))
        top = sorted(((k, c) for k, c in cnt.items()), key=lambda x: -x[1])
        print('   ' + '  '.join('%s:%d' % (k, c) for k, c in top if c))


if __name__ == '__main__':
    main()
