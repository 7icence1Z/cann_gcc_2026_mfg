# -*- coding: utf-8 -*-
"""[v2141-c6-vec] 包定向验证（父包 = v2136-c2-thin-unlock）。

本包唯一变量 = `RadiusUbDirect<2,false>` 的**慢路查询维批量阶梯**（T2 = 4×1024 / T3 = 2×2048）：
`fastMask` 位上为 0 的查询不再逐条从 0 重扫，而是 4/2 条一组铺进同一条 4096-lane 链，
单次 `GatherMask` 的压实结果即该查询在 `[0,W)` 内的 first-K 前缀（扫描序、升序）。
凑满 `kk` 即整行成立；未凑满下移一档；`[0,2048)` 内仍凑不满的走**保留原文**的逐条全扫。

本脚本（全部只 import，不改任何冻结文件）：
  · `build/v2136_verify.py` —— `ab`（`ab2dt`：SIM 抽取 / shim / `ab.run`）、`mk_case`、`cores_of`、
    `SEG` / `NONSEG` 29 用例非 seg/seg 回归表、`SORT_STUB`、`DRV_ALIGN`（出参 64 B 对齐）
  · 本脚本自己实现 §0 静态红线 / §1 差分收边 / §2 c6 稠密矩阵 / §3 40 核分区与 `ok` 插桩 /
    §4 变异有牙 / §5 29 用例 × bn 回归

列（col）：
  A  = **本包 + 标量链**（`RADIUS_HAVE_VEC` 不给 ⇒ `RadiusRunRange` 的逐查询标量全扫 = golden）
  B  = 本包 + 向量（生产路径；`RadiusUbDirect` 直呼 + `ok` 打印）
  P  = **父包** + 向量（同 B 的驱动补丁 ⇒ 与 B 同一口径的 A/B）
  T  = 本包 + 向量 + `TIER` 探针（只加 fprintf，语义不变 ⇒ 必须仍逐字节等于 A）
  M2 = 本包 + 变异 m2（T2 的「凑满 kk」判据退化成「非空」⇒ 阶梯真的执行时必产出错行）

⚠️ 本机无 NPU ⇒ 全部是**语义与门控**证据；任何 µs / 收益数字必须标 `[UNVERIFIED]`。

用法：
  python -X utf8 -B build/v2141_verify.py                # 全跑
  python -X utf8 -B build/v2141_verify.py --only 0       # 只跑静态段
  python -X utf8 -B build/v2141_verify.py --no-mutant    # 跳过变异列
  python -X utf8 -B build/v2141_verify.py --filter n4096 # 只跑名字含子串的用例
"""
import hashlib
import importlib.util
import io
import os
import re
import difflib
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PKG = 'v2141-c6-vec'
PARENT = 'v2136-c2-thin-unlock'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL_B = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
KERNEL_A = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2141_verify_out')
os.makedirs(OUTD, exist_ok=True)

_spec = importlib.util.spec_from_file_location('v2136v', os.path.join(HERE, 'v2136_verify.py'))
V6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V6)
ab = V6.ab

BNS = [1, 40]
FAILS = []
VERBOSE = '-v' in sys.argv
NO_MUT = '--no-mutant' in sys.argv
ONLY = None
for _i, _a in enumerate(sys.argv):
    if _a == '--only' and _i + 1 < len(sys.argv):
        ONLY = int(sys.argv[_i + 1])
FILTER = None
for _i, _a in enumerate(sys.argv):
    if _a == '--filter' and _i + 1 < len(sys.argv):
        FILTER = sys.argv[_i + 1]

FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']


def fail(msg):
    FAILS.append(msg)
    print('  FAIL ' + msg)


def read_b(p):
    with io.open(p, 'rb') as f:
        return f.read()


def read_txt(p):
    return io.open(p, encoding='utf-8', newline='').read()


# ============================================================================ §0
def part0_static():
    print('\n=== 0) 静态红线 / 四文件身份 / UB 台账 / 变量收边 ===')
    tot = 0
    for rel in FILES:
        b = read_b(os.path.join(PKGDIR, rel))
        a = read_b(os.path.join(PARDIR, rel))
        tot += len(b)
        same = hashlib.md5(a).hexdigest() == hashlib.md5(b).hexdigest()
        crlf = b.count(b'\r\n')
        print('  %-28s %7d B  md5 %s  crlf %d  父包同文件%s'
              % (rel, len(b), hashlib.md5(b).hexdigest().upper(), crlf,
                 '逐字节相同' if same else '**不同**'))
        if crlf != 0:
            fail('%s CRLF=%d' % (rel, crlf))
        if rel != 'op_kernel/radius.cpp' and not same:
            fail('%s 与父包不同（唯一变量只许在 op_kernel/radius.cpp）' % rel)
    print('  四文件合计 %d B（红线 < 390000，余 %d）' % (tot, 390000 - tot))
    if tot >= 390000:
        fail('四文件合计 %d B ≥ 390000' % tot)

    kb = KERNEL_B
    tb = read_txt(kb)
    ta = read_txt(KERNEL_A)

    # ---- 静态红线（编译不过 / 直接 0 分的那几条）：**按"本包新增了多少处"判**，
    #      不按"文件里有没有"判 —— `CAST_FLOOR` 在父包 L4242 的注释里就有一处（"是禁项"）。
    for pat, why in (('PRINTF', '禁用 PRINTF'), ('getenv', '禁用 getenv'),
                     ('Muls<int32_t>', 'Muls<int32_t> 真机 RE 族'),
                     ('Duplicate<int64_t', 'Duplicate<int64_t> 不支持'),
                     ('CAST_FLOOR', 'CAST_FLOOR 不可用'),
                     ('Select(', 'Select 未验证')):
        nb_, na_ = tb.count(pat), ta.count(pat)
        if nb_ > na_:
            fail('内核新增 %s（本包 %d 处 / 父包 %d 处，%s）' % (pat, nb_, na_, why))
    unl = re.findall(r'\(float\)\([^()]*\b(?:uint|unsigned)[^()]*\)', tb)
    if unl:
        fail('出现 unsigned→float 强转 %d 处（AICore 禁，需 (float)(int32_t)(...) 中转）' % len(unl))
    # host 侧 workspace 必须严格 0
    host = read_txt(os.path.join(PKGDIR, 'op_host', 'radius.cpp'))
    if 'GetWorkspaceSizes(1)[0] = 0' not in host and 'currentWorkspace[0] = 0' not in host:
        fail('host 侧找不到 workspace=0 的写法')
    else:
        print('  host: workspace 严格 0（已核）')

    # ---- UB 台账
    m_ue = re.search(r'const int32_t uEnd\s*=\s*(\d+);', tb)
    m_ut = re.search(r'const int32_t uTMPL\s*=\s*uEnd;\s*//\s*(\d+)', tb)
    m_et = re.search(r'const int32_t uEndT\s*=\s*uTMPL\s*\+\s*GRP\s*\*\s*32\s*\*\s*4;\s*//\s*(\d+)', tb)
    if 'static_assert(uEndT <= 188 * 1024' not in tb:
        fail('uEndT 的 static_assert 丢了')
    if m_ue and m_ut and m_et:
        u_end, u_tmpl, u_endt = int(m_ue.group(1)), int(m_ut.group(1)), int(m_et.group(1))
        if u_tmpl != u_end:
            fail('uTMPL %d ≠ uEnd %d' % (u_tmpl, u_end))
        if u_endt != u_tmpl + 16 * 32 * 4:
            fail('uEndT 台账对不上：%d + 16*32*4 ≠ %d' % (u_tmpl, u_endt))
        if u_endt % 32 != 0:
            fail('uEndT 未 32 B 对齐')
        print('  UB: uEnd=%d  uTMPL=%d  uEndT=%d（32 B 对齐）≤188KB 余 %d B；本包**未新增** UB 块'
              % (u_end, u_tmpl, u_endt, 188 * 1024 - u_endt))
        if u_endt > 188 * 1024:
            fail('uEndT 越界')
    else:
        fail('UB 台账锚点缺失')

    # ---- 变量收边：**一次编辑**的可证形式 = 前缀相同 + 后缀相同 + 中间一段被换掉
    i = 0
    while i < min(len(ta), len(tb)) and ta[i] == tb[i]:
        i += 1
    body_head0 = '                    const int32_t m = ((nu - u0) < 4) ? (nu - u0) : 4;'
    if ta.count(body_head0) != 1 or tb.count(body_head0) != 1:
        fail('后缀锚点不唯一')
    ja = ta.index(body_head0)
    suf = ta[ja:]
    j = tb.find(suf)
    if j < 0 or not tb.endswith(suf):
        fail('后缀（`qi` 之后到 EOF，含写回段）不是逐字节相同')
    else:
        print('  前缀逐字节相同到 offset %d（父包 L%d）' % (i, ta[:i].count('\n') + 1))
        print('  后缀逐字节相同：父包 offset %d→EOF（L%d→EOF，%d B / %d 行）'
              % (ja, ta[:ja].count('\n') + 1, len(suf), suf.count('\n') + 1))
        print('  ⇒ 唯一编辑区间 = [%d, %d)：旧 %d B → 新 %d B（净 %+d B）'
              % (i, j, ja - i, j - i, len(tb) - len(ta)))
        if not (i > 0 and j > i and ja > i):
            fail('编辑区间为空/倒置')
        if not (i < ja and (j - i) > 0):
            fail('编辑区间不成立')

    # ① 8/4 批预扫必须原文存活
    PRE_HEAD = '        uint32_t fastMask = 0u;'
    PRE_TAIL = '            fastMask |= (bmask4 << (uint32_t)qb);\n        }'
    assert tb.count(PRE_HEAD) == 1 and tb.count(PRE_TAIL) == 1
    pre = ta[ta.index(PRE_HEAD):ta.index(PRE_TAIL) + len(PRE_TAIL)]
    if tb.find(pre) < 0:
        fail('8×512 / 4×512 预扫段被改动（必须逐字保留）')
    else:
        print('  预扫段（`Tb=8` 512 档 + `Tb=4` 尾组）逐字保留：%d B' % len(pre))

    # ② 慢路循环体：**逐行 diff 只允许 5 个 hunk**（零重扫必须改 5 处起点/判据），其余逐字保留
    GONE_OK = set([
        '        for (int64_t qq = 0; qq < gn; ++qq) {',
        '            if (((fastMask >> (uint32_t)qq) & 1u) != 0u) { continue; }',
        '            int32_t nmask = 0;',
        '            for (int32_t rg = 0; rg < 2; ++rg) {',
        '                Duplicate(rowI[rof], (int32_t)-1, (uint32_t)kpad);',
        '                Duplicate(rowJ[rof], (int32_t)-1, (uint32_t)kpad);',
        '                int32_t h = 0;',
        '                for (int32_t u0 = 0; u0 < nu && h < kk32; u0 += 4) {',
    ])
    GONE_IN_BODY = GONE_OK - set(['        for (int64_t qq = 0; qq < gn; ++qq) {'])
    GTOT = '        const uint32_t gtot = (uint32_t)(gn * kk);              // 本组有效槽数'
    LA = ta.split('\n')
    LB = tb.split('\n')
    hA = [k for k, l in enumerate(LA) if l == '        for (int64_t qq = 0; qq < gn; ++qq) {']
    hB = [k for k, l in enumerate(LB) if l == '        for (int32_t lb = 0; lb < nlow; ++lb) {']
    assert len(hA) == 1 and len(hB) == 1
    ra = LA[hA[0]:LA.index(GTOT)]
    rb = LB[hB[0]:LB.index(GTOT)]
    sm = difflib.SequenceMatcher(None, ra, rb, autojunk=False)
    hunks, gone_r = 0, []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal':
            hunks += 1
            gone_r += ra[i1:i2]
    print('  慢路循环体：%d 行 → %d 行，diff hunk %d 个（零重扫：起点/判据 5 处）'
          % (len(ra), len(rb), hunks))
    if hunks != 5:
        fail('慢路循环体的 diff hunk = %d ≠ 5（改动只应是零重扫的 5 处）' % hunks)
    if set(gone_r) != GONE_OK:
        fail('慢路循环体里被删掉的行不是预期那 8 条：%r' % sorted(set(gone_r)))
    for seg, why in (
        ('                    while (nmask < u0 + m) {\n'
         '                        const uint32_t uof = (uint32_t)(nmask * 512);', '慢路分块的 6 条链'),
        ('                if (tmp1.GetValue((uint32_t)(kk32 - 1)) >= 0) { fast = 1; break; }',
         '两档窗的凑满判据'),
        ('                    int32_t nh = (int32_t)selv;\n'
         '                    if (nh > (kk32 - h)) { nh = kk32 - h; }', '逐命中写回'),
        ('                Adds(rowJ[rof], tmp1, (int32_t)0, (uint32_t)kpad);', 'fast 分支的行搬运')):
        if tb.count(seg) != 1:
            fail('慢路循环体里的既有段被改动：%s' % why)

    # ③ 写回段必须原文存活
    WB = '        const uint32_t gtot = (uint32_t)(gn * kk);'
    wb = ta[ta.index(WB):ta.index(WB) + 6000]
    if tb.find(wb) < 0:
        fail('写回段被改动（应当一字未动）')
    else:
        print('  写回段逐字保留：前 6000 B 命中')

    # ④ 新增内容本身：阶梯的 4 个 op 与两档 GatherMask 的 calCount
    must = [
        ('int32_t bad[GRP];', '阶梯：未凑满查询收集'),
        ('for (int32_t b0 = 0; b0 < nbad; b0 += 4)', 'T2 = 4 查询 × 1024'),
        ('GatherMask(tmp8[t * 1024u], ixi, mkbu[(uint32_t)(t * 32)], true, 1024u',
         'T2 单次 GatherMask(1024) 压实 4 条查询'),
        ('for (int32_t b0 = 0; b0 < nstill; b0 += 2)', 'T3 = 2 查询 × 2048'),
        ('GatherMask(tmp8[t * 2048u], ixi, mkbu[(uint32_t)(t * 64)], true, 2048u',
         'T3 单次 GatherMask(2048) 压实 2 条查询'),
        ('if (sv[t] >= (uint64_t)kk32) {', '凑满判据（sv ≥ kk）'),
        ('for (int32_t lb = 0; lb < nlow; ++lb) {', '残留档入口'),
    ]
    for s, why in must:
        n = tb.count(s)
        if n != 2 if s.startswith('if (sv[') else n != 1:
            fail('锚点数量异常 %d: %s（%s）' % (n, s[:48], why))
    print('  新代码锚点齐全（T2/T3 两档 + 凑满判据 ×2 + 残留入口）')
    # 新增差分只有这一处：父包全文中不存在的行 = 新增行
    new_lines = [l for l in tb.split('\n') if l not in set(ta.split('\n'))]
    gone = [l for l in ta.split('\n') if l not in set(tb.split('\n'))]
    print('  新增行 %d / 消失行 %d（消失的只应是 1 条旧循环头 + 1 条 fastMask continue）'
          % (len(new_lines), len(gone)))
    extra = [l for l in gone if l not in GONE_OK]
    if extra:
        fail('有非预期的行消失：%r' % [x[:80] for x in extra])
    print('  消失行全部落在白名单内（%d 条）' % len(gone))


# ============================================================================ 装配
DRV_ANCHOR = '        RadiusRunRange<DD, FP16>(a);\n    }'

# 保真补丁（所有列共用）：`a.bn / a.bid` 在生产里由 `Process` 用
# `GetBlockNum() / GetBlockIdx()` 写入（radius.cpp L5507-5513），而 `drv.cpp` 只写 q0/q1。
# 不补这两行 ⇒ `RadiusUbDirect` 的 L2951 门恒拒 ⇒ **c6 臂在本机永远不可测**。
DRV_SETB = '        a.bn = bn; a.bid = bid;   // [v2141_verify] 生产 L5512-5513 的等价\n'

DRV_SCALAR = DRV_SETB + '        RadiusRunRange<DD, FP16>(a);\n    }'

# 向量列：直呼 c6 臂（生产 `RadiusRunRange` 的默认实参 = `(a.q0,a.q1,0,MAX,0,MAX)`），
# 只为拿到 `ok`；拒收时按生产语义落回 `RadiusRunRange`（厚路径）。
DRV_VEC = (DRV_SETB +
           '        const bool ok_ = RadiusUbDirect<DD, FP16>(a, a.q0, a.q1, 0,\n'
           '                                                  0x7FFFFFFFFFFFFFFFLL, 0,\n'
           '                                                  0x7FFFFFFFFFFFFFFFLL);\n'
           '        if (!ok_) { RadiusRunRange<DD, FP16>(a); }\n'
           '        fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld ok=%d\\n",\n'
           '                (long long)bid, (long long)a.q0, (long long)a.q1, (int)ok_);\n'
           '    }')

# 探针列：只在残留档入口前插一行 fprintf（语义零变化）
TR_ANCHOR = ('        //   剩余查询（`[0,2048)` 内都凑不满 `kk` 的病态/极稀疏档）走**原逐条全扫**，'
             '代码逐字保留。\n')
TR_SNIP = ('        {\n'
           '        long long nhit_ = 0, hsum_ = 0;\n'
           '        for (int32_t z_ = 0; z_ < nlow; ++z_) {\n'
           '            if (lowh[z_] > 0) { ++nhit_; hsum_ += (long long)lowh[z_]; }\n'
           '        }\n'
           '        fprintf(stderr, "TIER qg=%lld gn=%lld bad=%lld t2=%lld t3=%lld low=%lld'
           ' nhit=%lld hsum=%lld\\n",\n'
           '                (long long)qg, (long long)gn, (long long)nbad,\n'
           '                (long long)(nbad - nstill), (long long)(nstill - nlow), (long long)nlow,\n'
           '                nhit_, hsum_);\n'
           '        }\n')

# 变异 m2：T2 的「凑满 kk」判据退化成「非空」⇒ 未凑满的行也搬到 rowJ（尾部是上一批残值）
MUT2_OLD = ('                    if (sv[t] >= (uint64_t)kk32) {\n'
            '                        Adds(rowJ[(uint32_t)(bad[b0 + t] * kpad)], tmp8[t * 1024u], (int32_t)0,')
MUT2_NEW = ('                    if (sv[t] != 0u) {\n'
            '                        Adds(rowJ[(uint32_t)(bad[b0 + t] * kpad)], tmp8[t * 1024u], (int32_t)0,')

# c6 稠密矩阵要 E = m*k 到 8192*31 ⇒ 大缓冲必须放大（父包口径 8192 只够 m*k ≤ 4032）
BIGCAP = 1 << 20
V6.DRV_BIG_DECL = ('#define V2136_BIGCAP ((int64_t)%d)\n'
                   'static int64_t v2136_bigbuf[2 * %d + 2 * 64] __attribute__((aligned(64)));\n'
                   '#define V2141_ARENA ((size_t)(1 << 20))\n'
                   'static unsigned char v2141_arena[2 * (1 << 20)] __attribute__((aligned(512)));\n'
                   % (BIGCAP, BIGCAP))

# 🔴 本地脚手架**第二类**系统性盲点：`drv.cpp` 把用例缓冲区 `std::vector<uint8_t>` 的
#   `data()` 直接当 GM 输入，而 MinGW 的 vector 只有 16 B 对齐 ⇒ 命中 `radius.cpp` L2928
#   的 `(a.x & 31) != 0` 自检 ⇒ **c6 臂恒 `return false`、本机永远测不到这条路径**
#   （父包 `v2136_verify.py` 只修了出参 `o0`，没修入参）。真机 GM 恒 512 B 对齐 ⇒ 本地等价成对齐。
DRV_IN_OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());')
DRV_IN_NEW = ('    // [v2141_verify] 真机 GM 输入 512 B 对齐；vector 只有 16 B ⇒ 拷进对齐 arena\n'
              '    if (c.xbuf.size() > V2141_ARENA || c.ybuf.size() > V2141_ARENA) {\n'
              '        fprintf(stderr, "ARENA overflow x=%zu y=%zu\\n", c.xbuf.size(), c.ybuf.size());\n'
              '        ++g_fail; return;\n'
              '    }\n'
              '    std::memcpy(v2141_arena, c.xbuf.data(), c.xbuf.size());\n'
              '    std::memcpy(v2141_arena + V2141_ARENA, c.ybuf.data(), c.ybuf.size());\n'
              '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(v2141_arena);\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(v2141_arena + V2141_ARENA);')


def compose(col, kernel_path, vec, drv_new, trace=False, mutant=False):
    shim = read_txt(ab.SHIM)
    assert shim.count(V6.HE_OLD) == 1
    shim = shim.replace(V6.HE_OLD, V6.HE_NEW)
    drv = read_txt(ab.DRV)
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in V6.DRV_ALIGN:
        assert drv.count(old) == 1, 'drv 对齐锚点不唯一: %d' % drv.count(old)
        drv = drv.replace(old, new)
    drv = V6.DRV_BIG_DECL + drv
    assert drv.count(DRV_IN_OLD) == 1, 'drv 入参锚点不唯一: %d' % drv.count(DRV_IN_OLD)
    drv = drv.replace(DRV_IN_OLD, DRV_IN_NEW)
    assert drv.count(DRV_ANCHOR) == 1, 'drv 入口锚点不唯一: %d' % drv.count(DRV_ANCHOR)
    drv = drv.replace(DRV_ANCHOR, drv_new)
    core = ab.SIM.extract_core(kernel_path)
    if mutant:
        assert core.count(MUT2_OLD) == 1, '变异锚点不唯一: %d' % core.count(MUT2_OLD)
        core = core.replace(MUT2_OLD, MUT2_NEW)
    if trace:
        assert core.count(TR_ANCHOR) == 1, 'trace 锚点不唯一: %d' % core.count(TR_ANCHOR)
        core = core.replace(TR_ANCHOR, TR_SNIP + TR_ANCHOR)
    parts = [
        '// 自动生成，勿手改（build/v2141_verify.py）  col=%s' % col,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, V6.SORT_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给宏）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_v2141_%s.cpp' % col)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_v2141_%s.exe' % col)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: col=%s' % col)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ============================================================================ 用例
def mk(name, n, m, k, r, half, ign=0):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    return V6.mk_case(name, n, m, 2, k, r, ign, False, half, [0, n], [0, m])


DENS = (('dense', 100.0, 8), ('med', 40.0, 400), ('sparse', 6.0, 400))


def build_cases():
    """c6 形状矩阵：**只覆盖 RadiusUbDirect 的受理域**（其余档另列为拒收对照）。"""
    cs = []

    def add(name, n, m, k, r, half, ign=0, want=True, bns=None):
        cs.append({'name': name, 'n': n, 'm': m, 'k': k, 'r': r, 'half': half,
                   'ign': ign, 'want': want, 'bns': bns or BNS})

    # (a) n 扫描（判题分箱 n < 8192；含下界 512 与上界 8192）
    for n in (512, 1024, 2048, 4096, 6144, 8000, 8192):
        for dn, r, half in DENS:
            add('n%d-%s' % (n, dn), n, 2048, 4, r, half)
    # (b) m 扫描（每核 nq = m/40 从 12 到 204）
    for m in (512, 2048, 4096, 8192):
        for dn, r, half in (('dense', 100.0, 8), ('sparse', 6.0, 400)):
            add('m%d-%s' % (m, dn), 4096, m, 4, r, half)
    # (c) k 扫描：`RadiusUbDirect` 只受理 1..32 且 `k % 8 != 0` ⇒ 12 个合法档全覆盖
    for k in (1, 2, 3, 4, 5, 7, 9, 15, 17, 23, 25, 31):
        for dn, r, half in DENS:
            add('k%d-%s' % (k, dn), 4096, 2048, k, r, half)
    # (d) n × kk 的阶梯边界（512 / 1024 / 2048 / 2048+ 各侧，以及 kk 帖窗口）
    for n in (513, 1023, 1025, 2047, 2049, 2560):
        for dn, r, half in (('med', 40.0, 400), ('sparse', 6.0, 400)):
            add('b%d-%s' % (n, dn), n, 1024, 7, r, half)
    # (e) 拒收对照（`want=False`）：这些 shape 在真机上**不进** c6 臂（父包同款），
    #     本包必须与父包逐字节相同（证明改动没有溢出到别的臂）。
    for k in (8, 16, 24, 32):                      # kk % 8 == 0
        add('rej-k%d' % k, 4096, 2048, k, 40.0, 400, want=False)
    add('rej-k33', 4096, 2048, 33, 40.0, 400, want=False)     # kk > 32
    add('rej-k63', 4096, 2048, 63, 40.0, 400, want=False)     # kk > 32（c6 若真是 63 ⇒ 本包无效）
    add('rej-n511', 511, 2048, 4, 40.0, 400, want=False)      # n < 512
    add('rej-n9000', 9000, 2048, 4, 40.0, 400, want=False)    # n > 8192
    add('rej-r0', 4096, 2048, 4, 0.0, 400, want=False)        # r == 0
    add('rej-ign', 4096, 4096, 4, 40.0, 400, ign=1, want=False)   # ignSame ⇒ 臂拒收
    #   m=200/bn=40 ⇒ m//bn = 5 ⇒ 5*4 = 20 > 7 ⇒ **仍然受理**（这是入口门里最容易搞反的一档）
    add('ok-mthin', 4096, 200, 4, 40.0, 400, want=True)
    return cs


def expect_ok(n, m, k, r, ign, bn):
    """`RadiusUbDirect` 入口门的 Python 镜像（radius.cpp L2927-2964）。"""
    if not (512 <= n <= 8192):
        return False
    if not (1 <= k <= 32):
        return False
    if (k & 7) == 0:
        return False
    if ign:
        return False
    if not (r > 0.0):
        return False
    if m <= 0:
        return False
    if bn <= 0:
        return False
    if (m // bn) * k <= 7:
        return False
    return True


def cores_of(err):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith('CORE '):
            d = {}
            for it in ln[5:].split():
                kk, vv = it.split('=')
                d[kk] = int(vv)
            out.append(d)
    return out


def tiers_of(err):
    t2 = t3 = low = bad = nhit = hsum = 0
    for ln in (err or '').split('\n'):
        if ln.startswith('TIER '):
            d = {}
            for it in ln[5:].split():
                kk, vv = it.split('=')
                d[kk] = int(vv)
            t2 += d['t2']
            t3 += d['t3']
            low += d['low']
            bad += d['bad']
            nhit += d.get('nhit', 0)
            hsum += d.get('hsum', 0)
    return t2, t3, low, bad, nhit, hsum


def first_diff(a, b):
    if a is None or b is None:
        return -1
    lim = min(len(a), len(b))
    return next((t for t in range(lim) if a[t] != b[t]), -2)


# ============================================================================ §2
def part2_matrix(exe):
    print('\n=== 2) c6 稠密矩阵（fp32 / D=2 / !seg / 512 ≤ n ≤ 8192 / 1 ≤ k ≤ 32 / k%%8≠0）===')
    cases = build_cases()
    if FILTER:
        cases = [c for c in cases if FILTER in c['name']]
    ncase = 0
    agg = {'ok': 0, 't2': 0, 't3': 0, 'low': 0, 'bad': 0, 'nhit': 0, 'hsum': 0}
    for c in cases:
        nm = mk(c['name'], c['n'], c['m'], c['k'], c['r'], c['half'], c['ign'])
        for bn in c['bns']:
            want = expect_ok(c['n'], c['m'], c['k'], c['r'], c['ign'], bn)
            if want != c['want']:
                fail('%s bn=%d 用例期望自相矛盾（%s/%s）' % (c['name'], bn, want, c['want']))
            outs, errs = {}, {}
            for tag in ('A', 'B', 'P', 'T', 'M2'):
                if tag not in exe:
                    continue
                o = os.path.join(OUTD, '%s.bn%d.%s.txt' % (c['name'], bn, tag))
                rr, ee = ab.run(exe[tag], nm, o, bn, 0, 0, 0)
                outs[tag], errs[tag] = rr, ee
            ncase += 1
            note = []
            if any(outs.get(t) is None for t in ('A', 'B', 'P')):
                print('  %-16s FAIL-RUN A=%s B=%s P=%s' % (c['name'],
                      (errs.get('A') or '')[:30], (errs.get('B') or '')[:30],
                      (errs.get('P') or '')[:30]))
                fail('%s bn=%d 运行失败' % (c['name'], bn))
                continue
            eq_ba = outs['B'] == outs['A']
            eq_pa = outs['P'] == outs['A']
            eq_bp = outs['B'] == outs['P']
            cores = cores_of(errs.get('B'))
            nok = sum(1 for x in cores if x.get('ok', 0))
            sum_nq = sum(x['q1'] - x['q0'] for x in cores)
            # 分区：Σ == m 且首尾相接
            cov = True
            prev = 0
            for x in sorted(cores, key=lambda z: z['bid']):
                if x['q0'] != prev:
                    cov = False
                prev = x['q1']
            if prev != c['m']:
                cov = False
            t2, t3, low, bad, nhit, hsum = tiers_of(errs.get('T'))
            if 'T' in exe:
                agg['t2'] += t2
                agg['t3'] += t3
                agg['low'] += low
                agg['bad'] += bad
                agg['nhit'] += nhit
                agg['hsum'] += hsum
                if t2 + t3 + low != bad:
                    note.append('TIER 账不平 %d+%d+%d≠%d' % (t2, t3, low, bad))
                    fail('%s bn=%d TIER 账不平' % (c['name'], bn))
                if outs.get('T') != outs['A']:
                    note.append('T≠A@%d' % first_diff(outs.get('T'), outs['A']))
                    fail('%s bn=%d 探针列语义漂移' % (c['name'], bn))
            if not (eq_ba and eq_pa and eq_bp):
                note.append('A/B/P %s%s%s' % ('' if eq_ba else 'B≠A ', '' if eq_pa else 'P≠A ',
                                              '' if eq_bp else 'B≠P'))
                fail('%s bn=%d A/B/P 不等 %s' % (c['name'], bn, note[-1]))
            if not cov or sum_nq != c['m']:
                note.append('分区 Σnq=%d≠m=%d cov=%s' % (sum_nq, c['m'], cov))
                fail('%s bn=%d 分区断裂' % (c['name'], bn))
            if want:
                agg['ok'] += 1
                if nok != len(cores):
                    note.append('ok=%d/%d' % (nok, len(cores)))
                    fail('%s bn=%d c6 臂未在全部核生效' % (c['name'], bn))
            else:
                if nok != 0:
                    note.append('拒收档却有 ok=%d' % nok)
                    fail('%s bn=%d 拒收档意外进了 c6 臂' % (c['name'], bn))
            if VERBOSE or note or bn == 40:
                print('  %-16s bn=%-2d %-5s ok=%2d/%-2d Σnq=%d/%d T2=%-4d T3=%-3d low=%-4d  %s'
                      % (c['name'], bn, 'ML' if not c['want'] else '', nok, len(cores),
                         sum_nq, c['m'], t2, t3, low, ' '.join(note)))
    print('  用例 %d 条（× bn）：c6 臂受理 %d 条；阶梯累计 T2=%d T3=%d 残留=%d（bad=%d）'
          % (ncase, agg['ok'], agg['t2'], agg['t3'], agg['low'], agg['bad']))
    print('  零重扫：残留档里带非空前缀的查询 %d 次、复用命中 %d 个（`h0>0` ⇒ 阶梯压实过的前缀'
          '直接被尾巴继承，不再重扫 `[0,%d)`）'
          % (agg['nhit'], agg['hsum'], 2048))
    if agg['t2'] + agg['t3'] == 0:
        fail('阶梯一次都没执行（T2=T3=0）⇒ 本包的改动是死码')
    if agg['low'] > 0 and agg['nhit'] == 0:
        fail('残留档 %d 次但零重扫前缀一次都没被用上（h0 恒 0）⇒ 零重扫是空转' % agg['low'])
    if agg['low'] == 0:
        print('  ⚠️ 残留档 0 次：本矩阵没打到「[0,2048) 内凑不满」的病态档')
    return ncase


# ============================================================================ §3
def part3_mutant(exe):
    print('\n=== 3) 变异有牙（m2 = T2 凑满判据退化成"非空"）===')
    if exe.get('M2') is None:
        print('  跳过（--no-mutant）')
        return
    cases = ['n4096-sparse', 'n2048-sparse', 'n8192-sparse', 'k7-sparse', 'k31-sparse',
             'b1025-sparse', 'm8192-sparse']
    bite = 0
    for name in cases:
        found = [c for c in build_cases() if c['name'] == name]
        if not found:
            continue
        c = found[0]
        nm = mk(c['name'], c['n'], c['m'], c['k'], c['r'], c['half'], c['ign'])
        o1 = os.path.join(OUTD, '%s.bn40.A2.txt' % name)
        o2 = os.path.join(OUTD, '%s.bn40.M2.txt' % name)
        rA, _ = ab.run(exe['A'], nm, o1, 40, 0, 0, 0)
        rM, _ = ab.run(exe['M2'], nm, o2, 40, 0, 0, 0)
        d = (rA is not None and rM is not None and rA != rM)
        bite += 1 if d else 0
        print('  %-16s 变异%s（first_diff=%s）' % (name, '咬中' if d else '未咬',
                                                first_diff(rA, rM)))
    print('  变异咬中 %d/%d 条稀疏档 ⇒ 阶梯路径**确实执行**' % (bite, len(cases)))
    if bite == 0:
        fail('变异一次都没咬中 ⇒ 阶梯代码可能是死码')


# ============================================================================ §4
def part4_regression(exe):
    print('\n=== 4) 29 × 2 回归（`v2136_verify.py` 的 SEG / NONSEG 表，bn ∈ {1,40}）===')
    rows = []
    cases = []
    for (name, n, m, k, r, half, px, py, ign, same) in V6.SEG:
        cases.append((name, n, m, k, r, half, px, py, ign, same, True))
    for (name, n, m, k, r, half, ign, same) in V6.NONSEG:
        cases.append((name, n, m, k, r, half, [0, n], [0, m], ign, same, False))
    print('  用例表 %d 条（SEG %d + NONSEG %d）' % (len(cases), len(V6.SEG), len(V6.NONSEG)))
    if FILTER:
        cases = [c for c in cases if FILTER in c[0]]
    for bn in BNS:
        for (name, n, m, k, r, half, px, py, ign, same, is_seg) in cases:
            nm = V6.mk_case(name, n, m, 2, k, r, ign, same, half, px, py)
            outs, errs = {}, {}
            for tag in ('A', 'B', 'P'):
                o = os.path.join(OUTD, 'R.%s.bn%d.%s.txt' % (name, bn, tag))
                rr, ee = ab.run(exe[tag], nm, o, bn, 0, 0, 0)
                outs[tag], errs[tag] = rr, ee
            if any(outs.get(t) is None for t in ('A', 'B', 'P')):
                fail('回归 %s bn=%d 运行失败' % (name, bn))
                continue
            eq_ba, eq_bp = outs['B'] == outs['A'], outs['B'] == outs['P']
            cores = cores_of(errs.get('B'))
            nok = sum(1 for x in cores if x.get('ok', 0))
            sum_nq = sum(x['q1'] - x['q0'] for x in cores)
            if not (eq_ba and eq_bp):
                fail('回归 %s bn=%d B≠A(%s) / B≠P(%s)'
                     % (name, bn, first_diff(outs['B'], outs['A']), first_diff(outs['B'], outs['P'])))
            if sum_nq != m:
                fail('回归 %s bn=%d Σnq=%d≠m=%d' % (name, bn, sum_nq, m))
            rows.append((bn, name, is_seg, eq_ba, eq_bp, nok, len(cores)))
            print('  %-28s bn=%-2d %-4s B==A:%-5s B==P:%-5s ok=%2d/%-2d Σnq=%d/%d'
                  % (name, bn, 'SEG' if is_seg else 'non', eq_ba, eq_bp, nok, len(cores),
                     sum_nq, m))
    good = sum(1 for r in rows if r[3] and r[4])
    print('  回归通过 %d/%d 条（× bn）' % (good, len(rows)))
    if good != len(rows):
        fail('回归未全绿')
    return len(rows)


# ============================================================================ main
def main():
    print('== v2141 差分包门禁：c6 慢路查询维批量阶梯（A=标量golden / B=本包向量 / P=父包向量 / '
          'T=探针 / M2=变异）==')
    print('   包 = %s   父包 = %s   bn ∈ %s   出目录 = %s'
          % (PKG, PARENT, BNS, os.path.relpath(OUTD, ROOT)))
    print('   ⚠️ 本机无 NPU ⇒ 以下是**语义与门控**证据，不含任何 µs 读数')
    if ONLY is None or ONLY == 0:
        part0_static()
        if '--static-only' in sys.argv:
            print('\nRESULT: %s   (%d 项失败)' % ('PASS' if not FAILS else 'FAIL', len(FAILS)))
            return 0 if not FAILS else 1
    exe = {}
    if ONLY is None or ONLY >= 2:
        exe['A'] = compose('A', KERNEL_B, False, DRV_SCALAR)
        exe['B'] = compose('B', KERNEL_B, True, DRV_VEC)
        exe['P'] = compose('P', KERNEL_A, True, DRV_VEC)
        exe['T'] = compose('T', KERNEL_B, True, DRV_VEC, trace=True)
        if not NO_MUT:
            exe['M2'] = compose('M2', KERNEL_B, True, DRV_VEC, mutant=True)
    ncase = 0
    if ONLY is None or ONLY == 2:
        ncase = part2_matrix(exe) if exe else 0
    if ONLY is None or ONLY == 3:
        part3_mutant(exe)
    nreg = 0
    if ONLY is None or ONLY == 4:
        nreg = part4_regression(exe)
    print('\n---- 汇总 ----')
    print('  c6 矩阵用例 %d 条（× bn）  回归 %d 条（× bn）' % (ncase, nreg))
    if FAILS:
        print('  失败项：')
        for b in FAILS[:40]:
            print('    - %s' % b)
    print('')
    print('RESULT: %s   (%d 项失败)' % ('PASS' if not FAILS else 'FAIL', len(FAILS)))
    return 0 if not FAILS else 1


if __name__ == '__main__':
    sys.exit(main())
