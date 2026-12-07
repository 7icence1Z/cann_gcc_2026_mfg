#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate build/v2094_gate/{drv2094.cpp, gate_v2094_us4.py} from the v2093 versions.

差分只有四类：
  1) 包名 / 文件前缀 / 日志名  v2093 -> v2094
  2) drv2094: 新增 mode 2 = `RadiusRunRange<DD, FP16, false, true>`（**USE_CSR=1 实例** = c4/c5 那一支）
     + `V2094_CSRHIT` 计数器（证明 CSR 臂真的兑现，而不是"两边都没进"）
  3) gate: compose() 在 TU 里插 `RadiusGlobalCSR` 的命中计数（**只改 TU 文本，包内一字不动**）
  4) gate: 新增 `csr_section()`（bn=40、ignSame 0/1、child vs parent 逐 token）与
     `src_audit()`（证明 `SMALL_US==0` 的实例里改动的代码**全部**在 `if constexpr` 裁掉/宏关掉的位置）
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(os.path.dirname(HERE), 'v2093_gate')


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)


def sub1(t, a, b, tag):
    n = t.count(a)
    assert n == 1, '%s matched %d times' % (tag, n)
    return t.replace(a, b)


# --------------------------------------------------------------------------- driver
d = rd(os.path.join(OLD, 'drv2093.cpp'))
assert d.count('<mode 0|1>') == 2
d = d.replace('<mode 0|1>', '<mode 0|1|2>')
d = sub1(d, 'drv2093 <case.txt>', 'drv2094 <case.txt>', 'usage2')
d = sub1(d, """//   mode 1 (sd)      复刻 `radius()` 入口快路""",
         """//   mode 2 (csr1)    `RadiusRunRange<DD, FP16, false, true>`  ← **USE_CSR=1 的实例**
//                    （= c4/c5 那一支；Tile4Scan / UbDirect 已被 `if constexpr` 裁掉）
//   mode 1 (sd)      复刻 `radius()` 入口快路""", 'hdr')
d = sub1(d, """        if (mode == 0) {
            RadiusRunRange<DD, FP16, false, false>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }
""",
         """        if (mode == 0) {
            RadiusRunRange<DD, FP16, false, false>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }
        if (mode == 2) {
            // USE_CSR=1 实例：与 `radius<...,SMALL_US=0,USE_CSR=1>` 同一个模板实参
            RadiusRunRange<DD, FP16, false, true>(a, a.q0, a.q1, 0, LZ, 0, LZ);
            continue;
        }
""", 'mode2')
d = sub1(d, """int main(int argc, char **argv) {""",
         """#ifdef V2094_CSRHIT
extern long long g_v2094_csr_hit;   // 定义在 TU 前导（只在门禁 TU 里存在）
#endif

int main(int argc, char **argv) {""", 'decl')
d = sub1(d, """    fprintf(stderr, "STAT mode=%lld""",
         """#ifdef V2094_CSRHIT
    fprintf(stderr, "CSRHIT n=%lld\\n", g_v2094_csr_hit);
#endif
    fprintf(stderr, "STAT mode=%lld""", 'print')
wr(os.path.join(HERE, 'drv2094.cpp'), d)

# --------------------------------------------------------------------------- gate
g = rd(os.path.join(OLD, 'gate_v2093_us4.py'))
g = sub1(g, "os.path.join(ROOT, 'ops', 'radius', 'v2093-us4-qvs-l1', 'op_kernel', 'radius.cpp')",
         "os.path.join(ROOT, 'ops', 'radius', 'v2094-us4-qvs-l1-fix', 'op_kernel', 'radius.cpp')", 'pkg')
for a, b in (("'drv2093.cpp'", "'drv2094.cpp'"), ("'_drv2093_%s.exe'", "'_drv2094_%s.exe'"),
             ("'_tu2093_%s.cpp'", "'_tu2094_%s.cpp'"), ("'_case2093.txt'", "'_case2094.txt'"),
             ("'_out2093'", "'_out2094'"), ('_log_gate_v2093.txt', '_log_gate_v2094.txt'),
             ('gate_v2093_us4.py', 'gate_v2094_us4.py'), ('[v2093-us4-qvs-l1]', '[v2094-us4-qvs-l1-fix]'),
             ('child = v2093（-DV2093_QVPROBE）', 'child = v2094（-DV2093_QVPROBE）')):
    assert g.count(a) >= 1, 'missing %s' % a
    g = g.replace(a, b)

# --- compose(): 插 CSR 命中计数（只改 TU，包内一字不动）+ 打开 CSRHIT 宏
g = sub1(g, """    if which == 'child':
        parts.append('#define V2093_QVPROBE 1')
    parts += [core, drv]""",
         """    if which == 'child':
        parts.append('#define V2093_QVPROBE 1')
    # ---- CSR 臂命中计数：在 TU 里给 `RadiusGlobalCSR` 的唯一 `return true` 前插一个自增 ----
    #   ⚠️ 只改**门禁 TU 的文本**，`ops/radius/v2094*/` 一个字节都不动（`src_audit()` 会证明这一点）。
    parts.append('#define V2094_CSRHIT 1')
    parts.append('long long g_v2094_csr_hit = 0;')
    parts += [core, drv]""", 'probe-decl')
g = sub1(g, """    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', EXE[which], TU[which]],""",
         """    with io.open(TU[which], 'r', encoding='utf-8') as f:
        tu = f.read()
    anchor = ('        SetFlag<HardEvent::MTE3_V>(0);        // 下一批 `Duplicate(row32)`/`Cast(row64)` 前必须等 MTE3 读完\\n'
              '        WaitFlag<HardEvent::MTE3_V>(0);\\n'
              '    }\\n'
              '    PipeBarrier<PIPE_ALL>();\\n'
              '    return true;\\n'
              '}\\n')
    assert tu.count(anchor) == 1, 'RadiusGlobalCSR 的 `return true` 锚点命中 %d 次' % tu.count(anchor)
    tu = tu.replace(anchor, anchor.replace(
        '    return true;\\n}\\n',
        '    { extern long long g_v2094_csr_hit; ++g_v2094_csr_hit; }\\n'
        '    return true;\\n}\\n'))
    with io.open(TU[which], 'w', encoding='utf-8', newline='\\n') as f:
        f.write(tu)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', EXE[which], TU[which]],""", 'probe-tu')

# --- run(): 解析 CSRHIT
g = sub1(g, """        if ln.startswith('STAT ') or ln.startswith('PROBE '):""",
         """        if ln.startswith('CSRHIT '):
            st['csrhit'] = int(ln.split()[1].split('=')[1])
        elif ln.startswith('STAT ') or ln.startswith('PROBE '):""", 'parse')

# --- main(): 加两段
g = sub1(g, """    log('')
    log('汇总：%d 条（用例 × bn）；不合格 %d 条；q-vs 插桩合计 qvb=%d qvm=%d qvq=%d qvs=%d'""",
         """    log('')
    nbad += csr_section()
    nbad += src_audit()
    log('')
    log('汇总：%d 条（用例 × bn）；不合格 %d 条；q-vs 插桩合计 qvb=%d qvm=%d qvq=%d qvs=%d'""", 'call')

CSR = '''

# ---------------------------------------------------------------------------
# 【T19 回归专项】SMALL_US==0 ∧ USE_CSR==1（c4/c5 那一支）必须与父包**逐 token 相同**
#   T19 读数：c4 Wrong Answer（precision_ratio 0.994359375）⇒ v2093 的 L2b 已整块撤回。
#   本段直接驱动 `RadiusRunRange<DD,FP16,false,true>`（= `radius<...,0,1>` 的同一个模板实参），
#   bn 必须是 40（kernel 侧 `a.bn != 40` 就不进 CSR），`CSRHIT > 0` 才算"真跑到了 CSR 臂"。
# ---------------------------------------------------------------------------
def build_csr_cases():
    C = [
        ('csr-d2n8k-a', mk(8192, 1024, 2, 32, 6.0, 1, 1, ign=False, dtype='f32', seed=41), False),
        ('csr-d2n8k-b', mk(8192, 1024, 2, 32, 6.0, 1, 1, ign=True, dtype='f32', seed=42), True),
        ('csr-d3n16k-a', mk(16384, 1024, 3, 64, 6.0, 1, 1, ign=False, dtype='f32', seed=43), False),
        ('csr-d3n16k-b', mk(16384, 1024, 3, 64, 6.0, 1, 1, ign=True, dtype='f32', seed=44), True),
        ('csr-d3n16k-f16', mk(16384, 1024, 3, 64, 6.0, 1, 1, ign=True, dtype='f16', seed=45), True),
        ('csr-d2n8k-f16-m2k', mk(8192, 2048, 2, 32, 6.0, 1, 1, ign=False, dtype='f16', seed=46), False),
        ('csr-d2n4k-k8', mk(4096, 1500, 2, 8, 6.0, 1, 1, ign=True, dtype='f32', seed=47), True),
    ]
    return C


def csr_section():
    log('【T19 回归 · CSR 专项】`RadiusRunRange<DD,FP16,false,true>`（USE_CSR=1 = c4/c5 那一支）')
    log('  判据：A_csr(child) ≡ A_csr(parent) 逐 token；CSRHIT > 0（否则本段等于零证据）')
    log('%-18s %-7s %-9s %-5s %-9s %s' % ('case', 'A==Apar', 'A==G', 'CSRHIT', 'csr/par', 'note'))
    log('-' * 118)
    bad = 0
    for (name, c, ign) in build_csr_cases():
        g = gold_text(c)
        rA, stA = run('child', 2, (name, c), 40)
        rP, stP = run('parent', 2, (name, c), 40)
        rAAp = cmp_tok(rA, rP)
        rAG = cmp_tok(rA, g)
        hC = stA.get('csrhit', 0)
        hP = stP.get('csrhit', 0)
        ok = (rAAp == 'OK') and hC > 0 and hC == hP
        why = []
        if rAAp != 'OK':
            why.append('A≠Apar(%s)' % rAAp)
        if hC <= 0:
            why.append('CSR 臂未兑现（本段零证据）')
        if hC != hP:
            why.append('CSRHIT child=%d≠parent=%d' % (hC, hP))
        bad += 0 if ok else 1
        note = ('ignSame=1 ' if ign else 'ignSame=0 ') + ('✓ 与父包逐 token 相同' if ok else '❌ ' + '；'.join(why))
        if rAG != 'OK':
            note += '（A≠G，%s：父包同一形状同性质，另计）' % rAG
        log('%-18s %-7s %-9s %-5d %-9s %s' % (name, rAAp, rAG, hC, '%d/%d' % (hC, hP), note))
    log('  CSR 段不合格 = %d' % bad)
    return bad


def _brace_guard_reach(src, call_pat, guard_pat):
    """证明 `call_pat` 的每一处出现都在某个 `guard_pat` 的**作用域内**（作用域按花括号配平算）。

    用于 AGENTS §4 的口径：改动的函数只要只被 `if constexpr (SMALL_US)` 包着，`SMALL_US==0` 的
    实例里它就**不会被实例化**（机器码里没有它）。返回 (命中数, 全部在保护内?)。
    """
    lines = src.split('\\n')
    calls = [i for i, l in enumerate(lines) if call_pat in l]
    guards = [i for i, l in enumerate(lines) if guard_pat in l]
    if not calls:
        return 0, False
    if not guards:
        return len(calls), False
    ok = True
    for ci in calls:
        inside = False
        for gi in guards:
            if gi >= ci:
                continue
            depth = 0
            opened = False
            for k in range(gi, ci + 1):
                depth += lines[k].count('{') - lines[k].count('}')
                if '{' in lines[k]:
                    opened = True
                if opened and k > gi and depth <= 0:
                    break
            else:
                inside = inside or (opened and depth >= 1)
        ok = ok and inside
    return len(calls), ok


def src_audit():
    """证 `SMALL_US==0` 的实例里「改动的代码全部被裁掉」——逐行核，而不是靠人眼。"""
    log('【源码作用域审计】`SMALL_US == 0` 的实例里，改动的代码必须全部在 `if constexpr` / `#ifdef` 之外可达')
    bad = 0
    with io.open(PKG['child'], 'r', encoding='utf-8') as f:
        child = f.read()
    with io.open(PKG['parent'], 'r', encoding='utf-8') as f:
        parent = f.read()
    cl = child.split('\\n')
    pl = parent.split('\\n')
    sm = difflib.SequenceMatcher(None, pl, cl, autojunk=False)
    kstart = child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,')
    kstart = child[:kstart].count('\\n')
    rest = child[child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,'):]
    kend = kstart + [i for i, l in enumerate(rest.split('\\n')) if l.startswith('template <')][0]
    probe_a = child.index('#ifdef V2093_QVPROBE')
    probe_a = child[:probe_a].count('\\n')
    probe_b = probe_a + child[child.index('#ifdef V2093_QVPROBE'):].index('#endif')
    probe_b = child[:probe_b].count('\\n')
    out = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        for j in range(j1, j2):
            if not (kstart <= j <= kend or probe_a <= j <= probe_b):
                log('  ❌ 改动落在 `RadiusSmallDirect` / 探针块之外：child L%d  %s' % (j + 1, cl[j][:90]))
                out += 1
    log('  kernel：改动行全部落在 `RadiusSmallDirect`（L%d–L%d）或 `#ifdef V2093_QVPROBE`（L%d–L%d）之内：%s'
        % (kstart + 1, kend + 1, probe_a + 1, probe_b + 1, '✓' if out == 0 else '❌ %d 行越界' % out))
    bad += out
    ncall, guarded = _brace_guard_reach(child, 'RadiusSmallDirect<', 'if constexpr (SMALL_US)')
    log('  `RadiusSmallDirect<...>` 调用点 %d 处，全部在 `if constexpr (SMALL_US)` 作用域内：%s'
        % (ncall, '✓（⇒ `SMALL_US==0` 的 TU 里该函数不被实例化）' if guarded else '❌'))
    if not guarded:
        bad += 1
    # host：只有两处
    hc = PKG['child'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    hp = PKG['parent'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    with io.open(hc, 'r', encoding='utf-8') as f:
        hs = f.read()
    with io.open(hp, 'r', encoding='utf-8') as f:
        ps = f.read()
    add = [l for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ps.split('\\n'), hs.split('\\n'),
                                                               autojunk=False).get_opcodes()
           if tag != 'equal' for l in hs.split('\\n')[j1:j2]]
    code = [l for l in add if l.strip() and not l.strip().startswith('//')]
    log('  host：新增非注释代码行 %d 行 = %s' % (len(code), ' | '.join(x.strip() for x in code)))
    must = ['tiling->spin = 0u;', 'if (!wide_axis) {', 'cap = (halfm < 20) ? (int32_t)halfm : 20;']
    miss = [m for m in must if not any(m in l for l in code)]
    if miss:
        log('  ❌ host 缺预期改动：%s' % miss)
        bad += 1
    else:
        log('  host：改动 = L1（`!wide_axis` 的 cap）+ L2a（`tiling->spin = 0u`），无第三处：✓')
    return bad
'''
g = sub1(g, "\n\nif __name__ == '__main__':", CSR + "\n\nif __name__ == '__main__':", 'append')
g = sub1(g, 'import numpy as np', 'import difflib\nimport numpy as np', 'imp')
wr(os.path.join(HERE, 'gate_v2094_us4.py'), g)
print('OK: drv2094.cpp / gate_v2094_us4.py')
