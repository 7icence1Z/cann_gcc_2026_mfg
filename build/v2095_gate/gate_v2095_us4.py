# -*- coding: utf-8 -*-
# =====================================================================
# [v2095-combo-qbt-us4] us4 专项对拍门禁 —— **薄 wrapper**，复用 `build/v2094_gate/gate_v2094_us4.py`
#   （本文件不复制那 570 行逻辑，只改「被测包」与两处必须变的判据；`build/v2094_gate/` 只读）
#
# 与 v2094 那一版的差别（都能从本包定义直接推出，不是"放松判据"）：
#   1. child = ops/radius/v2095-combo-qbt-us4/op_kernel/radius.cpp
#   2. host 判据：**只认 L1，且必须没有 L2a**（`tiling->spin = 0u` 缺席是本包的定义之一）
#      ⇒ v2095 的 host L137..142 与父包逐字节相同 ⇒ wide_axis==true 的 c3–c6 host 侧零改动。
#   3. kernel 越界审计：改动除了 `RadiusSmallDirect` 与 `#ifdef V2093_QVPROBE` 之外，
#      还**必须**落在 `RadiusGlobalCSR` 阶段 5（那就是 T2 的 CSR QBT）；两处都算白名单。
#   4. 机器码同一性换成 v2095 的三方版（`asm_v2095.py`）：
#        c3/c6 实例（SMALL_US=0 ∧ USE_CSR=0）  ⇒ 与父包 v2072 **逐字相同**
#        c4/c5 实例（SMALL_US=0 ∧ USE_CSR=1）  ⇒ 与 **T2 包 v2091** 逐字相同（= T18 已验证的那个镜像）
#        µs 实例（SMALL_US=1）                  ⇒ 与父包**不同**（阳性对照，证明仪器看得见 L2c/q-vs）
#   5. 输出目录 / TU / exe / case / log 全部落在 `build/v2095_gate/`（父目录一个字节不写）。
#
# 用法：python -X utf8 -B build/v2095_gate/gate_v2095_us4.py
# 退出码 0 = 全过。⚠️ 只证语义：µs 与 barrier 值多少钱，本地一个字都证明不了。
# =====================================================================
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
V2094G = os.path.join(ROOT, 'build', 'v2094_gate')

CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2095-combo-qbt-us4')
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = _load(os.path.join(V2094G, 'gate_v2094_us4.py'), 'g2094')

# ---- 被测包换成 v2095；所有产物落 v2095_gate ----
G.HERE = HERE
G.PKG = {'child': os.path.join(CHILD, 'op_kernel', 'radius.cpp'),
         'parent': os.path.join(PARENT, 'op_kernel', 'radius.cpp')}
G.OUTD = os.path.join(HERE, '_out2095')
G.EXE = {k: os.path.join(HERE, '_drv2095_%s.exe' % k) for k in G.PKG}
G.TU = {k: os.path.join(HERE, '_tu2095_%s.cpp' % k) for k in G.PKG}
G.CASE = os.path.join(HERE, '_case2095.txt')
LOG_TXT = os.path.join(HERE, '_log_gate_v2095.txt')


# --------------------------------------------------------------------------
# src_audit：唯一必须重写的一段（L2a 的期望反过来了，且多一个 CSR 白名单窗口）
# --------------------------------------------------------------------------
def src_audit():
    log = G.log
    log('【源码作用域审计】`SMALL_US == 0` 的实例里，改动的代码必须全部在 `if constexpr` / `#ifdef` 之外可达')
    bad = 0
    with io.open(G.PKG['child'], 'r', encoding='utf-8') as f:
        child = f.read()
    with io.open(G.PKG['parent'], 'r', encoding='utf-8') as f:
        parent = f.read()
    cl = child.split('\n')

    # ---- 白名单窗口 1/3：`RadiusSmallDirect`（L2c + q-vs 全在里面） ----
    kstart = child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,')
    kstart = child[:kstart].count('\n')
    rest = child[child.index('bool RadiusSmallDirect(const RadiusCoreArgs &a,'):]
    kend = kstart + [i for i, l in enumerate(rest.split('\n')) if l.startswith('template <')][0]
    # ---- 窗口 2：`#ifdef V2093_QVPROBE` 插桩块 ----
    i0 = child.index('#ifdef V2093_QVPROBE')
    probe_a = child[:i0].count('\n')
    probe_b = child[:i0 + child[i0:].index('#endif')].count('\n') + 2
    # ---- 窗口 3：T2 的 `RadiusGlobalCSR` 阶段 5（TbB 上限 / 部分尾批 / 批 GatherMask） ----
    csr_head = 'bool RadiusGlobalCSR('
    csr_a = child[:child.index(csr_head)].count('\n')
    _tail = child[child.index(csr_head):]
    csr_b = csr_a + [i for i, l in enumerate(_tail.split('\n'))
                     if i > 0 and l.startswith('template <')][0]
    import difflib
    out = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, parent.split('\n'), cl,
                                                       autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        for j in range(j1, j2):
            if not (kstart <= j <= kend or probe_a <= j <= probe_b or csr_a <= j <= csr_b):
                log('  ❌ 改动落在三个白名单之外：child L%d  %s' % (j + 1, cl[j][:90]))
                out += 1
    log('  kernel：改动行全部落在 `RadiusSmallDirect`(L%d–L%d) / `#ifdef V2093_QVPROBE`(L%d–L%d)'
        ' / `RadiusGlobalCSR`(L%d–L%d)：%s'
        % (kstart + 1, kend + 1, probe_a + 1, probe_b + 1, csr_a + 1, csr_b + 1,
           '✓' if out == 0 else '❌ %d 行越界' % out))
    bad += out

    # ---- 改动必须**真的落在** CSR 阶段 5，且真的含 T2 的三条锚 ----
    csr_txt = '\n'.join(cl[csr_a:csr_b + 1])
    must_csr = ['if (TbB > 16) { TbB = 16; }', 'int32_t nb = qm - q;',
                'uint64_t nhv[16];', 'Duplicate(u.dd, -1.0f, (uint32_t)w);']
    miss_csr = [m for m in must_csr if m not in csr_txt]
    log('  kernel：T2 的 CSR QBT 四条锚%s' % ('全在 RadiusGlobalCSR 内 ✓' if not miss_csr
                                             else ' ❌ 缺 %s' % miss_csr))
    if miss_csr:
        bad += 1
    if 'nk2[4]' in child or 'TOP-1b' in child:
        log('  ❌ 父包的批尾标量补 -1 仍在（T2 没生效）')
        bad += 1

    # ---- `RadiusSmallDirect` 的 5 个调用点必须仍全被 `if constexpr (SMALL_US)` 包住 ----
    ncall, guarded = G._brace_guard_reach(child, 'RadiusSmallDirect<', 'if constexpr (SMALL_US)')
    log('  `RadiusSmallDirect<...>` 调用点 %d 处，全部在 `if constexpr (SMALL_US)` 作用域内：%s'
        % (ncall, '✓（⇒ `SMALL_US==0` 的 TU 里该函数不被实例化）' if guarded else '❌'))
    if not guarded:
        bad += 1
    # ---- `RadiusGlobalCSR` 的真调用点只在 `if constexpr (!SMALL_US && USE_CSR)` 里 ----
    ncsr, gcsr = G._brace_guard_reach(child, 'if (RadiusGlobalCSR<', 'if constexpr (!SMALL_US && USE_CSR)')
    log('  `if (RadiusGlobalCSR<...>)` 调用点 %d 处，全部在 `if constexpr (!SMALL_US && USE_CSR)` 内：%s'
        % (ncsr, '✓' if gcsr else '❌'))
    if not gcsr:
        bad += 1

    # ---- host：**只有 L1，且必须没有 L2a** ----
    hc = G.PKG['child'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    hp = G.PKG['parent'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    with io.open(hc, 'r', encoding='utf-8') as f:
        hs = f.read()
    with io.open(hp, 'r', encoding='utf-8') as f:
        ps = f.read()
    import difflib
    ops = [op for op in difflib.SequenceMatcher(None, ps.split('\n'), hs.split('\n'),
                                                autojunk=False).get_opcodes() if op[0] != 'equal']
    add = [l for tag, i1, i2, j1, j2 in ops for l in hs.split('\n')[j1:j2]]
    code = [l for l in add if l.strip() and not l.strip().startswith('//')]
    log('  host：新增非注释代码行 %d 行 = %s' % (len(code), ' | '.join(x.strip() for x in code)))
    must = ['if (!wide_axis) {', 'cap = (halfm < 20) ? (int32_t)halfm : 20;']
    miss = [m for m in must if not any(m in l for l in code)]
    if miss:
        log('  ❌ host 缺 L1：%s' % miss)
        bad += 1
    if 'tiling->spin' in hs:
        log('  ❌ host 含 L2a（`tiling->spin = 0u`）—— 本包明确不带 L2a')
        bad += 1
    if all(op[0] == 'insert' for op in ops):
        log('  host：相对父包 insert-only（= L1 两条注释块+if 块），**无删除/替换** ⇒ 父包 L137..142 逐字节保留 ✓')
    else:
        log('  ❌ host 相对父包存在删除/替换 hunk（L137..142 可能被动过）')
        bad += 1
    return bad


# --------------------------------------------------------------------------
# asm_section：v2095 三方机器码同一性
# --------------------------------------------------------------------------
def asm_section():
    import subprocess
    log = G.log
    log('【机器码同一性 · v2095 三方】`SMALL_US==0` 的实例：g++ -O2 -S 逐行比对')
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join(HERE, 'asm_v2095.py')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    for ln in (p.stdout or '').split('\n'):
        if ln.strip():
            log('  ' + ln)
    if p.returncode != 0:
        for ln in (p.stderr or '').strip().split('\n')[-10:]:
            if ln.strip():
                log('  ! ' + ln)
        log('  ⇒ 机器码同一性 ❌')
        return 1
    return 0


G.src_audit = src_audit
G.asm_section = asm_section

_orig_done = None


def main():
    rc = G.main()
    # G.main() 的 done() 会把日志写 `_log_gate_v2094.txt`（现在 HERE = v2095_gate），再存一份明确命名的
    with io.open(LOG_TXT, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(G.LOG) + '\n')
    return rc


if __name__ == '__main__':
    sys.exit(main())
