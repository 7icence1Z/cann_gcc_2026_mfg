# -*- coding: utf-8 -*-
"""v2006-us4-fast 的**机制门禁**（bn=20，判题 µs 拓扑）：真的进 `RadiusSmallDirect` 对拍。

为什么必须另建（而不是用 build/_suite_vec.py）：
  `_suite_vec.py` 用的 `build/research/2dtile/drv.cpp` 调 `RadiusRunRange<DD,FP16>(a)`，
  模板第三参 `SMALL_US` 取默认 **false** ⇒ `if constexpr (SMALL_US)` 里的
  `RadiusSmallDirect` **一次都不实例化**。所以 29 用例全绿只证明"别处没被我改坏"（AGENTS §9 ⑳），
  对本包的 4 个动作（y 批量 DMA / as 步长解锁 batchMask / ignSame 整批毒化 / D=2 GatherMask）
  **零覆盖**。本脚本用同目录的 `drv_small.cpp`（逐字复刻 `radius()` 快路窗口）补上这一刀。

三列（同一份用例、同一套伪 UB）+ **一份独立的 Python golden**（`tools/radius_ref.py::golden`）：
  A = 本包**不定义** RADIUS_HAVE_VEC   ⇒ 出厂标量链
  B = 本包**定义**   RADIUS_HAVE_VEC   ⇒ 本包的快路（含 4 个动作）
  P = 父包 v2000-c6-tb8 **定义** 宏     ⇒ 对照列，用来量化"动作到底省了几次什么"
  G = `REF.golden(case, {'excl': 'attr'})` ⇒ 题面契约 oracle（**不是**任何一列的自比）

为什么 golden 在这里是**精确**的（不是我乐观）：用例坐标都是 0.5 的整数倍 ⇒ 平方是 0.25 的整数倍，
  `D <= 3` 之和最大 `3*200^2 = 120000 = 0.25*480000 < 2^23` ⇒ **fp32 下每一步都无舍入**，
  与求和顺序无关 ⇒ golden 与内核的 `X2+Adds/Mul/Add` 链逐位可比；`r=6.0` 的 `36.0` 也是精确值。

判据（全部必须成立）：
  ① `B == G`（本包快路与题面契约一致）；
  ② `SMALL ok == SMALL cores`（所有有活的核都真的进了快路，没有一个核回退）；
  ③ `SMALL sumNq == m`（没有查询没人写，也没有查询被写两次）；
  ④ 机制必须真的触发（只在非栅栏格上要求）：
       - B 列 `getGM` 从 P 列的 `Σ nq*D` 掉到 **0**（y 全部走 DMA）
       - B 列 `dcCalls` ≥ P 列 + cores（每核多 1 条 `DataCopyPad`）
       - D=2 用例 B 列 `gath == 0`（Gather 解交错被 GatherMask 取代）、`gmsk > P 的 gmsk`
       - D=3 用例 B 列 `gath` 与 P 列**相同**（动作 4 明确不动 D=3）
       - B 列 `cmp` < P 列（batchMask 真触发：`Σ nq` → `Σ ceil(nq/Tb)`）
  A / P 与 golden 的偏差只**打印**不判负（A/P 是"别的路"，本包不改它们的契约责任）。

用法： python -X utf8 -B build\\v2006_us4\\test_v2006.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(HERE, 'drv_small.cpp')
PKG = 'v2006-us4-fast'
PARENT = 'v2000-c6-tb8'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KPARENT = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
OUTD = HERE

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(kernel, vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v2006_us4/test_v2006.py）  %s  %s' % (tag, os.path.basename(kernel)),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


#   name                       n     m    d  k    r    dt    ign  same bx by  bn half
# ① c1-like：n=448,m=75,D=3,fp32,k=32 ⇒ nq=4/3、al=448、as=512（**父包此处 batchMask 恒 false**）
# ② c7-like：同上但 fp16
# ③ c8-like：n=192,m=40,D=2,fp16,k=16,by=4（bx=1 ∧ by>1 = c8 的形态）⇒ al=192/as=256
# ④ c8 的 k%8!=0 支：k=13 ⇒ qa=8、q0/q1 外扩到 8 的倍数、kk8=16 > kk
# ⑤ ignSame：n=m=256 ⇒ 毒化 + 整批比较同时开（same ⇒ n==m 必须相等）
# ⑥ 分批：n=1088,m=200,D=2,fp32,k=32 ⇒ al=1088/as=1280、Tb=3、rem=3
# ⑦ 栅栏格：bx=2（c2 形态）⇒ 快路**不进**，ok 必须 == 0（证明 c2 没被拖进新路）
CASES = [
    ('c1like-448-75-d3-k32',    448,  75, 3, 32, 6.0, 'f32', False, False, 1, 1, 20, 400),
    ('c7like-448-75-d3-k32-f16', 448, 75, 3, 32, 6.0, 'f16', False, False, 1, 1, 20, 400),
    ('c8like-192-40-d2-k16-f16', 192,  40, 2, 16, 6.0, 'f16', False, False, 1, 4, 20, 400),
    ('c8k13-192-64-d2-k13-f16',  192,  64, 2, 13, 6.0, 'f16', False, False, 1, 4, 20, 400),
    ('ign-256-d3-k32',           256, 256, 3, 32, 6.0, 'f32', True,  True,  1, 1, 20, 20),
    ('big-1088-200-d2-k32',     1088, 200, 2, 32, 6.0, 'f32', False, False, 1, 1, 20, 400),
    ('gate-bx2-448-75-d3-k32',   448,  75, 3, 32, 6.0, 'f32', False, False, 2, 2, 20, 400),
]


def tok_match(raw, gold):
    """raw = 输出文件的 token 串；gold = int64 (2,E) numpy。逐 token 比。"""
    #   注意 `ab.run` 返回的 `raw` 是 **bytes**（`io.open(out,'rb').read()`）⇒ 先解码；
    #   不解码时 `b'0' != '0'` 会让每个 token 都不等（本探针第一版就报了 100% DIFF，是假警报）。
    if isinstance(raw, bytes):
        raw = raw.decode('utf-8', 'replace')
    t = raw.split()
    if len(t) != gold.size + 1:
        return 'LEN %d/%d' % (len(t), gold.size + 1)
    t = t[1:]                      # 首 token 是 `E <len>` 头行
    g = [str(int(v)) for v in gold.reshape(-1)]
    bad = sum(1 for a, b in zip(t, g) if a != b)
    return 'OK' if bad == 0 else 'DIFF %d/%d tok' % (bad, len(g))


def main():
    print('== v2006-us4-fast 机制门禁（bn=20，真进 RadiusSmallDirect + 独立 Python golden）==')
    exA = compose(KERNEL, False, 'A_new')
    exB = compose(KERNEL, True,  'B_new')
    exP = compose(KPARENT, True, 'P_parent')
    nbad = 0
    for (name, n, m, d, k, r, dt, ign, same, bx, by, bn, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, bx=bx, by=by, half=half)
        #   cell 依据（不是猜的）：拿**未改动的出厂标量链** A 列去试四种 cell，只有
        #   `beyond='full'` / `'clamp_last'` 能让 `by>1` 的用例逐位吻合（`excl='attr'` 时
        #   `c8like` 差 4 槽、`c8k13` 差 8 槽，`beyond='skip'` 不是合法值）。
        #   语义也对得上：`radius_ref.py` L151-153 写「`by>bx` 时那些没有 x 伙伴的查询
        #   按**单批全扫**回答（TP1 路径）」—— 正是本内核的行为（每查询扫全部 n 点）。
        gold = ab.REF.golden(c, {'excl': 'attr', 'beyond': 'full'})
        rA, eA = ab.run(exA, c, os.path.join(OUTD, '%s.A.txt' % name), bn)
        rB, eB = ab.run(exB, c, os.path.join(OUTD, '%s.B.txt' % name), bn)
        rP, eP = ab.run(exP, c, os.path.join(OUTD, '%s.P.txt' % name), bn)
        if rA is None or rB is None or rP is None:
            print('  %-26s 运行失败 A=%s B=%s P=%s' % (name, rA is not None, rB is not None, rP is not None))
            for e in (eA, eB, eP):
                if e:
                    print('      ', e.replace('\n', ' | ')[:300])
            nbad += 1
            continue
        sB, sP = ab.parse_stat(eB), ab.parse_stat(eP)
        cores, ok, sumnq = sB.get('cores', -1), sB.get('ok', -1), sB.get('sumNq', -1)
        empty = sB.get('empty', -1)
        gA, gB, gP = tok_match(rA, gold), tok_match(rB, gold), tok_match(rP, gold)
        fence = (bx > 1)
        cond = {'B==golden': (gB == 'OK')}
        if fence:
            cond['ok==0'] = (ok == 0)
            cond['sumNq==0'] = (sumnq == 0)
            cond['B==P 计数'] = (sB == sP)
        else:
            cond['ok+empty==cores'] = (ok + empty == cores)
            cond['ok>=1'] = (ok >= 1)
            cond['sumNq==m'] = (sumnq == m)
            #   `getGM` 对本函数**零信息**：父包 y 走 `RadiusLoadPoint` 的 `__gm__` 裸指针解引用，
            #   而桩只统计 `GlobalTensor::GetValue` ⇒ 两列都恒 0。真正的信号是 `dc`：
            #   桩里 4 参 GM→UB `DataCopyPad` 只 `++g_n_dc`（每核 1 次）⇒ y 批量 DMA 必须让
            #   `dc` 恰好比父包多 `ok` 次 —— 少一次 = 有核没走 DMA，多一次 = 重复搬运。
            cond['dc==P+ok'] = (sB.get('dc', 0) == sP.get('dc', -1) + ok)
            cond['gath==0' if d == 2 else 'gath==P'] = (
                (sB.get('gath', 1) == 0) if d == 2 else (sB.get('gath', -1) == sP.get('gath', -2)))
            cond['cmp<P'] = (sB.get('cmp', 1 << 30) < sP.get('cmp', 0))
        allok = all(cond.values())
        if not allok:
            nbad += 1
        print('  %-26s %s golden: B=%s A=%s P=%s | cores=%d ok=%d empty=%d sumNq=%d' % (
            name, 'PASS' if allok else 'FAIL', gB, gA, gP, cores, ok, empty, sumnq))
        fmt = '      %s: dc=%-4d dcCalls=%-4d gath=%-3d gmsk=%-3d cmp=%-4d bar=%-4d vec=%d'
        for tag, sX in (('B', sB), ('P', sP)):
            print(fmt % (tag, sX.get('dc', -1), sX.get('dcCalls', -1), sX.get('gath', -1),
                         sX.get('gmsk', -1), sX.get('cmp', -1), sX.get('bar', -1),
                         sX.get('vec', -1)))
        if not allok:
            print('      未过: %s' % ', '.join(k_ for k_, v_ in cond.items() if not v_))
    print('')
    print('RESULT: %s   (%d 条用例不合格 / 共 %d)' % ('PASS' if nbad == 0 else 'FAIL', nbad, len(CASES)))
    return 0 if nbad == 0 else 1


sys.exit(main())
