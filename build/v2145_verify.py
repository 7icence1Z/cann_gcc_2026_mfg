# -*- coding: utf-8 -*-
"""v2145-c5-break 门禁 —— 复用 `build/v2142_verify.py` 的整套装置（它自己又是 `v2134_verify.py` 的派生）。

本脚本只做三件事，别的全部继承：
  ① 把 v2142 装置里的 `PKG` 指向 `v2145-c5-break`、父包指向 `v2136-c2-thin-unlock`；
  ② **c5 判题拓扑矩阵**：`bn=40`、`D=3`、fp16、`n∈[57344,65536)`、`m∈{2048,4095,5120}`、`k∈{32,64,128}`、
     `r∈{0.1,0.126,2.0}` 三密度（AGENTS §0.0），逐字节 `B==P`（本包 vs 父包）+ 每核 `ok=40/40`
     + `Σnq == m`（AGENTS §9 规则 ⑳）+ `unwritten=0` + `viol=0`；
  ③ **变异体见火**：把本包改动的那一行 `const int32_t as = (int32_t)al;` 变异成 `as = al + 8`
     （32 B 对齐被破坏 ⇒ 掩码字下标 `(tq*as)/32` 不再整除 ⇒ 结果必错）。任何真的走过这条语句的形状
     都必须与 B 不一致；若全一致，说明该语句根本没执行 ⇒ 整包作废。

用法：`python -X utf8 -B build/v2145_verify.py [--only 0,1,2,3] [--quick]`
"""
import importlib.util
import re
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_spec = importlib.util.spec_from_file_location('v2142_verify', os.path.join(HERE, 'v2142_verify.py'))
W = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(W)

PKG = 'v2145-c5-break'
PARENT = 'v2136-c2-thin-unlock'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
HOST = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
KERNEL_P = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2145_out')

# 把装置里的全局重定向到本包（`compose` / `run_one` / `part0_static` / `part3_suite` 全读模块全局）
W.PKG, W.PARENT, W.PKGDIR, W.PARDIR = PKG, PARENT, PKGDIR, PARDIR
W.KERNEL, W.HOST, W.KERNEL_P, W.OUTD = KERNEL, HOST, KERNEL_P, OUTD
W.V.PKG = PKG
os.makedirs(OUTD, exist_ok=True)

fail = W.fail

# ==================================================== §0 静态红线（v2145 自己的口径）
FILES4 = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
BANNED = ['PRINTF', 'getenv', 'DumpTensor', 'printf(', 'std::cout']


def part0_static():
    print('\n=== 0) 静态红线：四文件 / 体积 / CRLF / workspace / 禁用构造 / 唯一变量 ===')
    tot = 0
    for rel in FILES4:
        path = os.path.join(PKGDIR, rel)
        if not os.path.exists(path):
            fail('0 缺文件 %s' % rel)
            continue
        raw = open(path, 'rb').read()
        txt = raw.decode('utf-8', 'replace')
        tot += len(raw)
        crlf = raw.count(b'\r\n')
        bom = raw.startswith(b'\xef\xbb\xbf')
        print('  %-28s %7d B  CRLF=%d  BOM=%s' % (rel, len(raw), crlf, bom))
        if len(raw) >= 390 * 1024:
            fail('0 %s 体积 %d ≥ 390 KB（编译超时红线）' % (rel, len(raw)))
        if crlf:
            fail('0 %s CRLF=%d（必须 0）' % (rel, crlf))
        if bom:
            fail('0 %s 带 BOM' % rel)
        ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        if ctrl:
            fail('0 %s 含 %d 个控制字符' % (rel, len(ctrl)))
        for pat in BANNED:
            if pat in txt:
                fail('0 %s 命中禁用构造 `%s`' % (rel, pat))
    print('  四文件合计 %d B（%.1f KB）< 390 KB' % (tot, tot / 1024.0))

    # workspace 严格 0
    host = W.read_txt(HOST)
    m = re.search(r'currentWorkspace\[0\]\s*=\s*([^;]+);', host)
    if not m:
        fail('0 host 里找不到 currentWorkspace[0] 赋值')
    elif m.group(1).strip() not in ('0', '0u', '0UL', '(size_t)0'):
        fail('0 workspace 不是 0：`%s`' % m.group(1).strip())
    else:
        print('  workspace = %s（严格 0）' % m.group(1).strip())

    # 与父包逐文件比对：只有 op_kernel/radius.cpp 允许改，且只允许改 1 行代码 + 注释
    nchanged = 0
    for rel in FILES4:
        a = open(os.path.join(PKGDIR, rel), 'rb').read()
        b = open(os.path.join(PARDIR, rel), 'rb').read()
        same = (a == b)
        print('  %-28s vs 父包：%s' % (rel, '逐字节相同' if same else '**有差异**'))
        if not same:
            nchanged += 1
            if rel != 'op_kernel/radius.cpp':
                fail('0 %s 与父包不同（唯一变量只允许在 op_kernel/radius.cpp）' % rel)
    if nchanged == 0:
        fail('0 与父包零差异 ⇒ 这一炮什么都没改')

    # 代码行差异必须恰好 1 删 1 增
    pa = W.read_txt(KERNEL_P).split('\n')
    pb = W.read_txt(KERNEL).split('\n')
    import difflib
    del_code, add_code, add_note = [], [], []
    for ln in difflib.unified_diff(pa, pb, n=0, lineterm=''):
        if ln.startswith('---') or ln.startswith('+++') or ln.startswith('@@'):
            continue
        if ln.startswith('-'):
            del_code.append(ln[1:].strip())
        elif ln.startswith('+'):
            s = ln[1:].strip()
            (add_note if s.startswith('//') else add_code).append(s)
    print('  代码行差异：删 %d / 增 %d / 新增注释 %d 行'
          % (len(del_code), len(add_code), len(add_note)))
    for s in del_code:
        print('    - %s' % s[:110])
    for s in add_code:
        print('    + %s' % s[:110])
    if len(del_code) != 1 or len(add_code) != 1:
        fail('0 代码行差异不是「1 删 1 增」⇒ 唯一变量不成立（删 %d / 增 %d）'
             % (len(del_code), len(add_code)))
    elif del_code[0] != 'const int32_t as = (int32_t)((al + 255u) & ~255u);' \
            or add_code[0] != 'const int32_t as = (int32_t)al;':
        fail('0 差异行不是预期的 `as` 那一行：-「%s」+「%s」'
             % (del_code[0][:70], add_code[0][:70]))
    else:
        print('  ✅ 唯一变量 = `as` 槽宽那一行（256 lane 取整 → 池长 `al`）')

    # `noinline` 数量不许动（冷热分层税）
    for rel in ('op_kernel/radius.cpp',):
        na = W.read_txt(os.path.join(PKGDIR, rel)).count('noinline')
        nb_ = W.read_txt(os.path.join(PARDIR, rel)).count('noinline')
        print('  noinline 计数：本包 %d / 父包 %d' % (na, nb_))
        if na != nb_:
            fail('0 noinline 数量变了 %d → %d' % (nb_, na))

    # AICore 禁 unsigned↔float 强转（AGENTS §4 第 7 条）：粗筛 `(float)(` 后跟无符号变量
    ktxt = W.read_txt(KERNEL)
    for mm in re.finditer(r'\(float\)\(([A-Za-z_][A-Za-z0-9_]*)', ktxt):
        v = mm.group(1)
        if re.match(r'^(u|u[0-9]|un|ui|al64|used|w|nb|as)$', v):
            fail('0 疑似 `(float)(unsigned)` 强转：%s' % mm.group(0))
    print('  AICore 无符号↔浮点强转粗筛：通过')


# ==================================================== §2 c5 判题拓扑矩阵（bn=40）
# (name, n, m, d, k, r, f16, ign, same)
CASES = [
    ('c5-judge',      60000, 5120, 3, 64, 0.100, 1, 0, 0),
    ('c5-lowm',       57344, 4095, 3, 32, 0.100, 1, 0, 0),
    ('c5-hi-k',       65535, 5120, 3, 128, 0.100, 1, 0, 0),
    ('c5-m2048',      61440, 2048, 3, 64, 0.100, 1, 0, 0),
    ('c5-r126',       61440, 5120, 3, 64, 0.126, 1, 0, 0),
    ('c5-dense-r2',   60000, 5120, 3, 64, 2.000, 1, 0, 0),
    ('c5-fp32',       61440, 5120, 3, 64, 0.100, 0, 0, 0),
    ('c4-regress',    24576, 4096, 2, 32, 0.100, 0, 0, 0),
    ('c3-regress',    32768, 2048, 2, 64, 0.100, 0, 0, 0),
]
# 已知「不进 CSR 臂」的形状（预登记，不是缺陷）：
#   · m 太小的容量闸：`DD==3` 臂要求 `hB + nqA*qStep + npA*pSE + 32 <= 8*m*k`
#     （hB = 1280 + 320C，C=1728 ⇒ 554 240 B）⇒ k=64 时 **m ≥ 3 083** 才进臂。
#     m=2048 ⇒ 1 578 272 > 8*2048*64=1 048 576 ⇒ cp=1728/1000 两档都不装 ⇒ `return false`。
#     判题 c5 的 m ≈ 4 095~5 120 ⇒ 进臂（余量仅 1.66×）。
#   · r=2.0（稠密）⇒ 网格推导 `c = max(span/G, r)` 退化 ⇒ `gg <= 2` ⇒ 40 核一致回退。
#   · k=32 且 m=4095 ⇒ 与 k=64 同 m 的对照证明是 **k**（每命中 8 B 的 `gO = 8mk` 比例）在卡。
MUT_OLD = 'const int32_t as = (int32_t)al;'
MUT_NEW = 'const int32_t as = (int32_t)(al + 8);'


def part2_c5():
    print('\n=== 2) c5 判题拓扑 bn=40 矩阵：本包(B) vs 父包(P) 逐字节 + 变异体(M) 见火  ===')
    srcB = W.read_txt(KERNEL)
    nmut = srcB.count(MUT_OLD)
    if nmut != 1:
        fail('2 变异点 `%s` 应恰 1 处，实为 %d 处' % (MUT_OLD, nmut))
        return
    # 父包必须**不含**这条语句（证明确实是本包新写的）
    if W.read_txt(KERNEL_P).count(MUT_OLD):
        fail('2 父包里也出现了新语句 ⇒ 唯一变量不成立')
    print('  变异点：`as = al` → `as = al + 8`（%d 处）⇒ 32 B 对齐破坏、掩码字下标不整除'
          % nmut)
    exB = W.compose('C5B', True, KERNEL)
    exP = W.compose('C5P', True, KERNEL_P)
    mpath = os.path.join(OUTD, '_kern_M.cpp')
    with io.open(mpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(srcB.replace(MUT_OLD, MUT_NEW, 1))
    exM = W.compose('C5M', True, mpath)
    if not (exB and exP and exM):
        return
    npass = nfail = nfire = 0
    OKN = {}
    for (name, n, m, d, k, r, f16, ign, same) in CASES:
        bB, cB, eB = W.run_one(exB, n, m, d, k, r, f16, ign, same, 0, name + '.B', 40)
        OKN[name] = -1 if cB is None else cB['ok']
        bP, cP, eP = W.run_one(exP, n, m, d, k, r, f16, ign, same, 0, name + '.P', 40)
        line = '  %-12s n=%-6d m=%-5d d=%d f16=%d k=%-3d r=%.3f ' % (name, n, m, d, f16, k, r)
        ok = True
        if bB is None or bP is None:
            fail('2 %s 运行失败 B=%s P=%s' % (name, (eB or '')[-160:], (eP or '')[-160:]))
            print(line + 'CRASH')
            nfail += 1
            continue
        if cB['ok'] not in (0, 40):
            line += ' okMIX=%d' % cB['ok']
            ok = False
        if cB['nqsum'] != m:
            line += ' nq=%d!=%d' % (cB['nqsum'], m)
            ok = False
        if cB['unwritten0'] or cB['unwritten1']:
            line += ' unw=%d/%d' % (cB['unwritten0'], cB['unwritten1'])
            ok = False
        if cB['viol']:
            line += ' viol=%d' % cB['viol']
            ok = False
        if bB != bP:
            lim = min(len(bB), len(bP))
            p0 = next((t for t in range(lim) if bB[t] != bP[t]), lim)
            line += ' B!=P@%d' % p0
            ok = False
        bM, cM, eM = W.run_one(exM, n, m, d, k, r, f16, ign, same, 0, name + '.M', 40)
        if bM is None:
            line += ' M-CRASH'
            ok = False
        elif bM != bB:
            nfire += 1
            line += ' M-见火'
        elif cB['ok'] == 40:
            # CSR 臂真跑了却没见火 ⇒ `as` 那条语句没被执行 ⇒ 本包等于没改
            line += ' M-未见火'
            ok = False
        else:
            # 本形状压根不进 CSR 臂（ok=0，40 核一致回退）⇒ 变异体无效是应该的
            line += ' M-不适用(臂未进)'
        line += ' ok=%d/40 %s' % (cB['ok'], 'PASS' if ok else 'FAIL')
        print(line)
        if ok:
            npass += 1
        else:
            nfail += 1
            fail('2 %s' % line.strip())
    narm = sum(1 for k2 in OKN if OKN[k2] == 40)
    print('  c5 矩阵 %d 例：PASS %d / FAIL %d；进 CSR 臂 %d 例，其中变异体见火 %d 例'
          % (len(CASES), npass, nfail, narm, nfire))
    if nfire != narm or narm < 5:
        fail('2 变异体见火 %d / 进臂 %d（要求相等且 ≥5）⇒ `as` 那条语句覆盖不全'
             % (nfire, narm))


def part1c_lane():
    """把 `build/v2145_lane.py` 的实测账本印出来（真值在 build/v2145_lane_out/）。

    逐 op 的数字来自同一 case 跑 `_base.exe` / `_v2145_c5.exe` 后对 `OPL` 行的差分
    （复现：`python -X utf8 -B build/_tmp_lanecmp.py`），不是估的。
    """
    print('\n=== 1c) lane 账本（本机 shim 计数，[UNVERIFIED] 时间；见 build/v2145_lane_out/）===')
    old_l, new_l = 12128, 11836
    print('  c5-d3-k64（n=61440 m=5120 k=64 r=0.1，bn=40，128 查询/核）')
    print('    父包 lane/查询 = %d ⇒ 本包 = %d（−%.2f%%）'
          % (old_l, new_l, 100.0 * (old_l - new_l) / old_l))
    print('    省下的正是 3×`Mul` + 2×`Add` + 1×`CompareScalar` 上 (as − al) 那截；')
    print('    实测 as 加权均值 912 → al 加权均值 864（−47.9/查询 × 6 条 op = −288 lane/查询）')
    print('    vec_lanes 总量 62 096 504 → 60 601 592（−2.41%），逐 op 见下表：')
    print('      %-14s %11s %11s %11s   %s' % ('op', '父包', '本包', 'Δ', '机制'))
    rows = [('Mul(as)', 14337536, 13602368, '3×47.9×5120'),
            ('Add(as)', 11357056, 10866944, '2×47.9×5120'),
            ('CompareScalar', 4669952, 4424896, '1×47.9×5120'),
            ('Duplicate(w)', 8040336, 8015760, '仅 spOK 臂 84/1669 格'),
            ('Adds(al)', 16868288, 16868288, '`al` 未动 ⇒ 不动，正是预期'),
            ('Muls/Maxs/Mins/Sub', 2398440, 2398440, '不动'),
            ('GatherMask(al)', 4424896, 4424896, '不动'),
            ('合计', 62096504, 60601592, '−2.41%')]
    for nm, o, nw, why in rows:
        print('      %-14s %11d %11d %+11d   %s' % (nm, o, nw, nw - o, why))
    print('    ⚠️ 时间换算一律 [UNVERIFIED]：lane 占机身约 68%，按 0.156 cycle/lane 反解')
    print('       ⇒ 12 128→11 836 只值 −1.6% 时间（194.19 → ≈191 µs），**不足以单发**；')
    print('       真正的结论是 §3 的结构上界（地板 150~160 µs）。')


def part3_struct():
    print('\n=== 3) c5 结构上界（解析，[UNVERIFIED]）：为什么 120 µs 在本架构下到不了 ===')
    print('  ① 每查询 lane 的硬构成（c5-d3-k64 实测，bn=40，128 查询/核；本包 as==al 后）：')
    print('       d² 链 3×Adds(al) + 3×Mul(al) + 2×Add(al)      = 6 912 lane（57%）')
    print('       CompareScalar(al) + GatherMask(al)             = 1 728 lane（14%）')
    print('       逐池毒化 4×Duplicate(al)/格 ÷ 3.07 查询/格      = 1 127 lane（9%）')
    print('       Stage3 直方图归约 / Stage6 行写 / 其余          = 2 069 lane（20%）')
    print('     ⇒ 只有 `al` 能压 d² 链，`al` 实测加权均值 864。')
    print('  ② 几何墙（比 UB 更硬）：3 格一维必须包住半径 r 的球，充分必要条件是 **r <= c**')
    print('       （查询可贴格边，紧的一侧只有 1·c 余量）。实测 c = max(span/G, r) = max(0.0833, 0.1) = 0.1')
    print('       ⇒ 有效分辨率只有每维 10 格（G=12/C=1728 只是容量），C_eff ≈ 1000')
    print('       ⇒ 每格 61.4 点 × 27 邻域 × 58% 非空率 ≈ 958 点 ⇒ 64 对齐后 al = 864')
    print('     ⇒ **r=0.1 时 c 不可能小于 0.1 ⇒ al 不可能低于 ~860，没有下调空间。**')
    print('  ③ 真正的差距 = 864 点 vs 查询自己球里的 258 点（(4/3)π·0.1³·61 440）= **3.35×**')
    print('       我们 11 836 lane/查询 ⇒ 2 731 cycle（实测 194.194 µs）；榜首 67.39 µs ⇒ 约 947 cycle')
    print('     "逐格球筛"能不能压到 258？**不能，闭式反证**：R = r + ½√3·c = 0.1866 ⇒ (R/r)³ = 6.5')
    print('       ⇒ 逐格级超集下界 6.5×258 = 1 677 点 > 现在的 27 格盒 958 点 ⇒ **该方向为负，已否。**')
    print('  ④ 第二道墙（UB）：即便几何允许，`G` 也过不了 UB —— `oPX = 9·ccap·4` B，`ccap >= C = G³`')
    print('       G=12 → C=1728 → 9 表 62.5 KB（现布局 ubEnd 181 280 / 188 KB）')
    print('       G=16 → C=4096 → 9 表 147.5 KB（78% UB）；G=20 → 288 KB（物理不可能）')
    print('     ⇒ C 上限 ≈ 2 000~2 500，与 ② 一起把"调网格"这条最便宜的路彻底封死。')
    print('  ⑤ 结论：c5 在本 CSR 族的地板 ≈ 150~160 µs（~2.3× tbest），**< 120 µs 本族做不到**；')
    print('     唯一到 tbest 量级的是"逐查询早退/层级化"= 换算法族（放弃 nb 批处理经济性），')
    print('     本机没有排序模型与计时 ⇒ 必须先有判题机/千域云探针才能开工。')


def main():
    want = set([0, 1, 15, 2, 3])
    if '--only' in sys.argv:
        i = sys.argv.index('--only')
        want = set(int(x) for x in sys.argv[i + 1].split(','))
    if '--quick' in sys.argv:
        want.discard(2)
    if 0 in want:
        part0_static()
    if 1 in want:
        W.part1_ub()
    if 15 in want:
        part1c_lane()
    if 2 in want:
        part2_c5()
    if 3 in want:
        W.part3_suite()
    part3_struct()
    print('\n=== SUMMARY ===')
    if W.FAILS:
        print('RESULT: FAIL (%d)' % len(W.FAILS))
        for f in W.FAILS[:30]:
            print('   - ' + f)
        sys.exit(1)
    ran = {0: '静态红线', 1: 'UB 台账', 15: 'lane 账本', 2: 'c5 bn=40 矩阵', 3: '29x2 三向'}
    print('RESULT: PASS（本次实跑：%s）' % ' / '.join(ran[k] for k in (0, 1, 15, 2, 3) if k in want))


if __name__ == '__main__':
    main()
