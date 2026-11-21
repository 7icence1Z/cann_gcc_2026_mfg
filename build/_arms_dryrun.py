# -*- coding: utf-8 -*-
"""Local dry-run of build/devlab/entry_arms.sh's patchers against the RECORD package.

Purpose: catch regex/shape failures here (Windows, free) instead of on the 910B tonight.
It replicates patch_kernel()/patch_host() byte-for-byte in logic, applies every arm to
copies of ops/radius/v468-mixaiv, and reports what each arm actually produced.
"""
import io
import os
import re
import shutil
import subprocess

PKG = 'ops/radius/v468-mixaiv'
K = os.path.join(PKG, 'op_kernel', 'radius.cpp')
H = os.path.join(PKG, 'op_host', 'radius.cpp')
TMP = 'build/devlab/_dryrun'

TILING_RE = r'GET_TILING_DATA_WITH_STRUCT\s*\(\s*\w+\s*,\s*(\w+)\s*,\s*\w+\s*\)\s*;'


def patch_kernel_text(base, arm):
    s = base
    hits = re.findall(TILING_RE, s)
    m = re.search(TILING_RE, s)
    if not m:
        raise SystemExit('NO_TILING_MACRO')
    var = m.group(1)
    early = arm in ('A1', 'A3', 'A4', 'A5', 'A7')
    at_first = arm == 'A2'
    note = 'tiling var=%s  (#macro occurrences=%d)' % (var, len(hits))
    if early:
        s = s[:m.end()] + '\n    if (%s.m == 0u) { return; }\n    return;\n' % var + s[m.end():]
    elif at_first:
        j = s.rindex('\n', 0, m.start()) + 1
        s = s[:j] + '    return;\n' + s[j:]
    if arm in ('A4', 'A5', 'A13'):
        n = s.count('KERNEL_TASK_TYPE_DEFAULT')
        s = re.sub(r'[ \t]*KERNEL_TASK_TYPE_DEFAULT\s*\([^;]*\)\s*;[ \t]*\n', '', s)
        note += '  | removed KERNEL_TASK_TYPE_DEFAULT x%d' % n
    if arm in ('A7', 'A12'):
        n = s.count('KERNEL_TYPE_MIX_AIV_1_0')
        s = s.replace('KERNEL_TYPE_MIX_AIV_1_0', 'KERNEL_TYPE_AIV_ONLY')
        if n == 0:
            raise SystemExit('NO_TASK_TYPE_TOKEN')
        note += '  | MIX_AIV_1_0 -> AIV_ONLY x%d' % n
    if arm == 'A8':
        s = s[:m.end()] + '\n    const int64_t __cyc_in = GetSystemCycle();\n' + s[m.end():]
        pos = s.index('op.Process();')
        pos = s.index('\n', pos) + 1
        s = s[:pos] + (
            '    if (GetBlockIdx() == 0) {\n'
            '        __gm__ int64_t* __st = reinterpret_cast<__gm__ int64_t*>(out);\n'
            '        __st[0] = __cyc_in;\n'
            '        __st[(int64_t)tiling_data.m * (int64_t)tiling_data.k] = GetSystemCycle();\n'
            '    }\n') + s[pos:]
        note += '  | cycle stamps x2'
    return s, note


def patch_host_text(base, mode):
    h = base
    note = ''
    if mode == '1':
        h, n = re.subn(r'context->SetBlockDim\(block_dim\);',
                       'block_dim = 1;\n        context->SetBlockDim(block_dim);', h, count=1)
        assert n == 1, 'NO_SETBLOCKDIM'
        note = 'block_dim=1'
    elif mode == '20':
        h, n = re.subn(r'context->SetBlockDim\(block_dim\);',
                       'block_dim = 20;\n        context->SetBlockDim(block_dim);', h, count=1)
        assert n == 1, 'NO_SETBLOCKDIM'
        note = 'block_dim=20'
    elif mode == 'sched':
        h, n = re.subn(r'context->SetBlockDim\(block_dim\);',
                       'context->SetBlockDim(block_dim);\n        context->SetScheduleMode(1);', h, count=1)
        assert n == 1, 'NO_SETBLOCKDIM'
        note = 'SetScheduleMode(1)'
    elif mode in ('ws16m', 'ws4k'):
        val = '33817600' if mode == 'ws16m' else '4096'
        assert h.count('currentWorkspace[0] = 0;') == 1, 'NO_WS_ZERO_LINE'
        h = h.replace('currentWorkspace[0] = 0;', 'currentWorkspace[0] = %s;' % val)
        note = 'workspace=%s' % val
    return h, note


ARMS = [('A0', 'A0', '0'), ('A1', 'A1', '0'), ('A2', 'A2', '0'), ('A3', 'A1', '1'),
        ('A4', 'A4', '0'), ('A5', 'A4', '1'), ('A6', 'A0', 'sched'), ('A7', 'A7', '20'),
        ('A8', 'A8', '0'), ('A9', 'A1', 'ws16m'), ('A10', 'A1', 'ws4k'),
        ('A12', 'A12', '0'), ('A13', 'A13', '0')]


def main():
    kb = io.open(K, encoding='utf-8').read()
    hb = io.open(H, encoding='utf-8').read()
    if os.path.isdir(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    print('base kernel %d B  host %d B' % (len(kb), len(hb)))
    print('macro occurrences: %d   KERNEL_TASK_TYPE_DEFAULT: %d   MIX_AIV_1_0: %d   SetBlockDim: %d' % (
        len(re.findall(TILING_RE, kb)), kb.count('KERNEL_TASK_TYPE_DEFAULT'),
        kb.count('KERNEL_TYPE_MIX_AIV_1_0'), hb.count('context->SetBlockDim(block_dim);')))
    print()
    rows = []
    for arm, karm, hmode in ARMS:
        try:
            kt, kn = patch_kernel_text(kb, karm)
            ht, hn = patch_host_text(hb, hmode)
        except SystemExit as e:
            print('%-3s PATCH-FAIL: %s' % (arm, e))
            rows.append((arm, 'FAIL', '', ''))
            continue
        kp = os.path.join(TMP, arm + '_radius.cpp')
        hp = os.path.join(TMP, arm + '_host.cpp')
        io.open(kp, 'w', encoding='utf-8', newline='').write(kt)
        io.open(hp, 'w', encoding='utf-8', newline='').write(ht)
        # where did the return land?
        loc = 'n/a'
        m = re.search(TILING_RE, kb)
        if karm in ('A1', 'A3', 'A4', 'A5', 'A7'):
            line = kb[:m.end()].count('\n') + 1
            loc = 'after tiling L%d' % line
        elif karm == 'A2':
            line = kb[:kb.rindex('\n', 0, m.start()) + 1].count('\n') + 1
            loc = 'before tiling L%d' % line
        print('%-3s %-58s | host: %-18s | k %+6d B  h %+5d B' % (
            arm, kn + '  ' + loc, hn or '(不变)', len(kt) - len(kb), len(ht) - len(hb)))
        rows.append((arm, 'OK', str(len(kt)), hn))
    print()
    # sanity: A1/A3 must contain exactly one bare "return;" right after the macro
    a1 = io.open(os.path.join(TMP, 'A1_radius.cpp'), encoding='utf-8').read()
    tail = a1[a1.index('if (tiling_data.m == 0u)') - 40:][:200]
    print('--- A1 insertion context ---')
    print(tail.replace('\n', ' | ')[:260])
    print()
    ok = all(r[1] == 'OK' for r in rows)
    print('RESULT: %s (%d/%d arms patched)' % ('ALL OK' if ok else 'PROBLEMS', sum(r[1] == 'OK' for r in rows), len(rows)))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
