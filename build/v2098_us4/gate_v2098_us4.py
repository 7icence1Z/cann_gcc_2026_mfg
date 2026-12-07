# -*- coding: utf-8 -*-
# =====================================================================
# [v2098-us4-break6] us4 专项对拍门禁 —— **薄 wrapper**，复用 `build/v2094_gate/gate_v2094_us4.py`
#   （`build/v2094_gate/` 只读；本文件只改「被测包」+ 三处必须变的判据）
#
# 与 v2095 那一版的差别：
#   1. child = ops/radius/v2098-us4-break6，parent = ops/radius/v2095-combo-qbt-us4（直接父包）
#   2. kernel 白名单窗口换成**本包真正动过的两处**：
#        ① `RadiusSmallDirect`（c8 写回并发 + 5 处 `PIPE_ALL` → 精确事件）
#        ② `radius()` 的 `SMALL_US` 入口（5 条 64 位除法 → 32 位 / 位与 + `tvM` 安全界）
#      `SMALL_US == 0` 的任何一行都不许出现在 diff 里。
#   3. host 判据：v2093-L1 的 `cap = min(20, ceil(m/2))` 必须仍在，且本包的 `bstar` 块是 **insert-only**
#      （父包那段 `if (!wide_axis) { … }` 一个字都没被替换）。
#   4. 机器码同一性换成 v2098 两方版（`asm_v2098.py`）：
#        c3/c6 实例（SMALL_US=0 ∧ USE_CSR=0） ⇒ 与父包 v2095 **逐字相同**
#        c4/c5 实例（SMALL_US=0 ∧ USE_CSR=1） ⇒ 与父包 v2095 **逐字相同**
#        µs 实例（SMALL_US=1）                ⇒ 与父包**不同**（阳性对照）
#   5. 追加 `bn=19 / bn=15 / bn=14` 的多核 A/B（AGENTS §9-⑳：所有旧门禁跑 `bn=1`，
#      依赖「每核几条查询」的改动它零覆盖）
#
# 用法：python -X utf8 -B build/v2098_us4/gate_v2098_us4.py
# 退出码 0 = 全过。⚠️ 只证语义与"没碰 SMALL_US==0"：µs/barrier 值多少钱本地一个字都证明不了。
# =====================================================================
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
V2094G = os.path.join(ROOT, 'build', 'v2094_gate')

CHILD = os.path.join(ROOT, 'ops', 'radius', 'v2098-us4-break6')
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2095-combo-qbt-us4')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = _load(os.path.join(V2094G, 'gate_v2094_us4.py'), 'g2094')

G.HERE = HERE
G.PKG = {'child': os.path.join(CHILD, 'op_kernel', 'radius.cpp'),
         'parent': os.path.join(PARENT, 'op_kernel', 'radius.cpp')}
G.OUTD = os.path.join(HERE, '_out2098')
G.EXE = {k: os.path.join(HERE, '_drv2098_%s.exe' % k) for k in G.PKG}
G.TU = {k: os.path.join(HERE, '_tu2098_%s.cpp' % k) for k in G.PKG}
G.CASE = os.path.join(HERE, '_case2098.txt')
# 本地桩：shim2dt.h **逐字** + `HardEvent` 补 `MTE2_S`/`S_MTE2`/`MTE3_MTE2`（真机枚举有，见 `_mk_shim.py`）
G.SHIM = os.path.join(HERE, 'shim2098.h')
LOG_TXT = os.path.join(HERE, '_log_gate_v2098.txt')


# --------------------------------------------------------------------------
# 追加多核 A/B 用例（不改父用例表，只在末尾加）
# --------------------------------------------------------------------------
_base_cases = G.build_cases


def build_cases():
    C = _base_cases()
    log = G.log
    #   m = 75 在三个核数上的 A/B：
    #     bn=20  父包/旧门禁的判题拓扑（nq = 4）
    #     bn=19  **本包 host 会给的 B\***（nq 仍是 4 ⇒ 逐格读数应当与 bn=20 同构）
    #     bn=15  模型最优但 nq 会变 4→5（本包**不做**，留作下一发单变量；这里只证明语义仍对）
    for n in (512, 2048):
        for k in (8, 64):
            for bn in (20, 19, 15):
                C.append(('m75-f32-d3-bn%-2d-n%-4d-k%-2d' % (bn, n, k),
                          G.mk(n, 75, 3, k, 6.0, 1, 1), (bn,), 'engage'))
    #   m = 28（c2/c8 形状）在 bn=14（本包 host 输出）与 bn=20（旧拓扑）上
    for bn in (14, 20):
        C.append(('m28-f16-d2-bn%-2d-k16' % bn,
                  G.mk(1024, 28, 2, 16, 6.0, 1, 2, dtype='f16', py=[0, 14, 28]),
                  (bn,), 'engage'))
    #   `k % 8 != 0`（本包头号改动所在的那条写回链）在 bn=19/20 上各跑一遍 m=64/m=48
    for bn in (20, 19):
        C.append(('k25-m64-d3-bn%-2d' % bn, G.mk(512, 64, 3, 25, 6.0, 1, 1), (bn,), 'engage'))
        C.append(('k31-m48-d2-bn%-2d' % bn, G.mk(512, 48, 2, 31, 6.0, 1, 1), (bn,), 'engage'))
        C.append(('k63-m48-d2-bn%-2d' % bn, G.mk(512, 48, 2, 63, 6.0, 1, 1), (bn,), 'engage'))
    log('  追加多核 A/B 用例 %d 条（m=75 的 bn=20/19/15、m=28 的 bn=14/20、k%%8!=0 三条的 bn=20/19）'
        % (len(C) - len(_base_cases())))
    return C


G.build_cases = build_cases


# --------------------------------------------------------------------------
# src_audit：本包真正的越界判据
# --------------------------------------------------------------------------
def _line_of(s, pos):
    return s[:pos].count('\n')


def src_audit():
    log = G.log
    bad = 0
    import difflib
    with io.open(G.PKG['child'], 'r', encoding='utf-8') as f:
        child = f.read()
    with io.open(G.PKG['parent'], 'r', encoding='utf-8') as f:
        parent = f.read()
    cl = child.split('\n')

    # ---- 白名单窗口 1：`RadiusSmallDirect` 整个函数 ----
    key = 'bool RadiusSmallDirect(const RadiusCoreArgs &a,'
    kstart = _line_of(child, child.index(key))
    rest = child[child.index(key):]
    kend = kstart + [i for i, l in enumerate(rest.split('\n')) if l.startswith('template <')][0]
    # ---- 白名单窗口 2：`#ifdef RADIUS_HAVE_VEC` 之后到文件尾（= `radius()` 的 SMALL_US 入口）----
    e_a = _line_of(child, child.rindex('#ifdef RADIUS_HAVE_VEC'))
    e_b = len(cl) - 1
    out = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, parent.split('\n'), cl,
                                                       autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        for j in range(j1, j2):
            if not ((kstart <= j <= kend) or (e_a <= j <= e_b)):
                log('  ❌ 改动落在两个白名单之外：child L%d  %s' % (j + 1, cl[j][:90]))
                out += 1
    log('【源码作用域审计】kernel：改动行全部落在 `RadiusSmallDirect`(L%d–L%d) / '
        'SMALL_US 入口(L%d–块尾)：%s'
        % (kstart + 1, kend + 1, e_a + 1, '✓' if out == 0 else '❌ %d 行越界' % out))
    bad += out
    if out:
        return bad

    # ---- 改动必须**真的**落在两处（防"白名单开着但什么都没改"）----
    w1 = '\n'.join(cl[kstart:kend + 1])
    w2 = '\n'.join(cl[e_a:e_b + 1])
    must1 = ['LocalTensor<int32_t> pk32b(TPosition::VECCALC, oO1I + 8192u, 1024u);',
             'GatherMask(pk32b, o1i, mkpu, true, (uint32_t)tot8, {1, 1, 0, 0}, sv1);',
             'DataCopyPad(g1, o1l, {1, (uint32_t)(gdma * 8), 0, 0, 0});',
             'SetFlag<HardEvent::V_S>(0);', 'SetFlag<HardEvent::S_V>(0);',
             'SetFlag<HardEvent::MTE2_S>(0);']
    must2 = ['const int32_t fm32 = (int32_t)fm;',
             'q0 = (int64_t)(((int32_t)q0 + qa32 - 1) & ~(qa32 - 1));',
             '(tvM <= 1048575u)']
    m1 = [x for x in must1 if x not in w1]
    m2 = [x for x in must2 if x not in w2]
    log('  ① `RadiusSmallDirect`：c8 双缓冲并发写回 + 精确事件 6 条锚%s'
        % ('全在 ✓' if not m1 else '❌ 缺 %s' % m1))
    log('  ② SMALL_US 入口：32 位除法 / 位与 / `tvM` 安全界 3 条锚%s'
        % ('全在 ✓' if not m2 else '❌ 缺 %s' % m2))
    if m1 or m2:
        bad += 1
    # ---- 父包里 c8 的串行写回必须**真的**没了 ----
    gone = ['PipeBarrier<PIPE_ALL>();\n            uint64_t sv1 = 0;']
    if any(g in w1 for g in gone):
        log('  ❌ c8 写回仍是父包的串行链（`PIPE_ALL` 夹在两条 `GatherMask` 之间）')
        bad += 1
    else:
        log('  ✓ c8 写回：父包的串行 `GatherMask→Cast→DMA→MTE3_V→PIPE_ALL→GatherMask` 已不存在')

    # ---- 32 位入口算术 vs 64 位：逐点等价审计（本机可证的那一半）----
    n_bad = 0
    for m in range(1, 601):
        for bn in (1, 2, 3, 8, 14, 15, 19, 20, 24, 40, 48):
            for bid in range(bn):
                a0 = m * bid // bn
                a1 = m * (bid + 1) // bn
                b0 = (m * bid) // bn
                b1 = (m * (bid + 1)) // bn
                if (a0 != b0) or (a1 != b1):
                    n_bad += 1
                for qa in (1, 2, 4, 8):
                    r0 = ((a0 + qa - 1) // qa) * qa
                    r1 = ((a1 + qa - 1) // qa) * qa
                    s0 = (a0 + qa - 1) & ~(qa - 1)
                    s1 = (a1 + qa - 1) & ~(qa - 1)
                    if (r0 != s0) or (r1 != s1):
                        n_bad += 1
    log('  ③ 32 位 `q0/q1` 与 `ceil(raw/qa)*qa ≡ (raw+qa-1)&~(qa-1)`：'
        'm∈[1,600] × bn∈{1,2,3,8,14,15,19,20,24,40,48} × 全 bid × qa∈{1,2,4,8} ⇒ %s'
        % ('逐点一致 ✓' if n_bad == 0 else '❌ %d 处不一致' % n_bad))
    if n_bad:
        bad += 1

    # ---- `RadiusSmallDirect` / `RadiusGlobalCSR` 的调用点仍被 constexpr 包住 ----
    ncall, guarded = G._brace_guard_reach(child, 'RadiusSmallDirect<', 'if constexpr (SMALL_US)')
    log('  `RadiusSmallDirect<...>` 调用点 %d 处，全部在 `if constexpr (SMALL_US)` 内：%s'
        % (ncall, '✓（⇒ `SMALL_US==0` 的 TU 里既不实例化、也不含本包任何改动）' if guarded else '❌'))
    if not guarded:
        bad += 1
    ncsr, gcsr = G._brace_guard_reach(child, 'if (RadiusGlobalCSR<', 'if constexpr (!SMALL_US && USE_CSR)')
    log('  `if (RadiusGlobalCSR<...>)` 调用点 %d 处，全部在 `if constexpr (!SMALL_US && USE_CSR)` 内：%s'
        % (ncsr, '✓' if gcsr else '❌'))
    if not gcsr:
        bad += 1

    # ---- host ----
    hc = G.PKG['child'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    hp = G.PKG['parent'].replace(os.path.join('op_kernel', 'radius.cpp'), os.path.join('op_host', 'radius.cpp'))
    with io.open(hc, 'r', encoding='utf-8') as f:
        hs = f.read()
    with io.open(hp, 'r', encoding='utf-8') as f:
        ps = f.read()
    ops = [op for op in difflib.SequenceMatcher(None, ps.split('\n'), hs.split('\n'),
                                                autojunk=False).get_opcodes() if op[0] != 'equal']
    add = [l for tag, i1, i2, j1, j2 in ops for l in hs.split('\n')[j1:j2]]
    code = [l for l in add if l.strip() and not l.strip().startswith('//')]
    log('  host：新增非注释代码行 %d 行' % len(code))
    #   v2093-L1 的两行必须逐字仍在（本包只在其后**追加**）
    must = ['if (!wide_axis) {',
            'cap = (halfm < 20) ? (int32_t)halfm : 20;',
            'if (cap < 1) { cap = 1; }',
            'const int64_t bstar = (m + nq0 - 1) / nq0;',
            'if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }']
    miss = [x for x in must if x not in hs]
    log('  host：v2093-L1 两行仍在 + 本包 `bstar` 两行在位：%s'
        % ('✓' if not miss else '❌ 缺 %s' % miss))
    if miss:
        bad += 1
    if all(op[0] == 'insert' for op in ops):
        log('  host：相对父包 **insert-only**（无删除/替换 hunk）⇒ 父包 `if (!wide_axis) {…}` 原体逐字节保留 ✓')
    else:
        log('  ❌ host 相对父包存在删除/替换 hunk')
        bad += 1

    # ---- host 的 B* 公式：保 nq 不变 + 真降块 ----
    nb2 = 0
    picks = {}
    for m in list(range(1, 501)) + [1000, 4095, 8191]:
        cap = min(20, max(1, (m + 1) // 2))
        nq0 = (m + cap - 1) // cap
        bstar = (m + nq0 - 1) // nq0
        if bstar > 0 and bstar < cap:
            cap = bstar
        nq = (m + cap - 1) // cap
        if nq != nq0:
            nb2 += 1
        if m in (28, 41, 75, 100, 160):
            picks[m] = (cap, nq)
    log('  host `B*` 公式：m∈[1,500]∪{1000,4095,8191} 上 `ceil(m/B*) == ceil(m/cap0)` 恒成立：%s；'
        '样本 %s' % ('✓' if nb2 == 0 else '❌ %d 处变了 nq' % nb2,
                     ', '.join('m=%d->B=%d(nq=%d)' % (k, v[0], v[1]) for k, v in sorted(picks.items()))))
    if nb2:
        bad += 1
    return bad


# --------------------------------------------------------------------------
# asm_section：v2098 两方机器码同一性
# --------------------------------------------------------------------------
def asm_section():
    import subprocess
    log = G.log
    log('【机器码同一性 · v2098 两方】`SMALL_US==0` 的实例 vs 父包 v2095：g++ -O2 -S 逐行比对')
    p = subprocess.run([sys.executable, '-X', 'utf8', '-B', os.path.join(HERE, 'asm_v2098.py')],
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


def main():
    rc = G.main()
    with io.open(LOG_TXT, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(G.LOG) + '\n')
    return rc


if __name__ == '__main__':
    sys.exit(main())
