# -*- coding: utf-8 -*-
"""`v2208-c4-hist2` 专属差分包门禁（新脚本，不改任何冻结件）。

本包 = `v2202-c5-cidfold` + **HIST2 残余**：把 `RadiusGlobalCSR` 阶段 3 的分片归约闸门
`C >= 256` 放宽到 `C >= 144`，使 `f16s` 档（D=2 ∧ fp16 ∧ !kW ∧ !halo，即**判题格 c3/c8**）
在 `C == 144` 时也能走 40 核分片归约，而不是退回「每个核把 40 行整表重读一遍」的 `else` 支路。

> 背景（本包存在的唯一理由，见 NOTES.md §1）：DESIGN.md §0.5 把 HIST2 记成
> 「c4 421→81.8 µs、c5 196→63.3 µs，−18~−25 µs 待吃」。**实测（本脚本 D 段）证明那笔钱
> 早已被 `v2121 M5-2` 的 `shHist` 吃掉**：c4(C=1024)/c5(C=1728)/c3(C=256)/c6(C=1024) 上
> `shHist` 全部 `40/40` 核为真。HIST2 唯一**还没吃**的残余，就是被 256 闸门挡在外面的 `C=144` 档。

本脚本要证的不是"跑一跑没崩"，而是下面五段，缺一即 FAIL：

## A. 静态红线（8 项）
  4 个上传文件 < 390 000 B；全包 `CRLF=0` / 裸 `CR=0` / 控制字符 = 0；`workspace=0`；
  `noinline=5` 且**函数名与父包逐个相同**；禁项在**代码域**为 0；`RADIUS_PROBE` 未定义；
  `PipeBarrier`/`syncAll` 计数与父包逐个相同（本包只动一个整型常量，不许顺带改屏障）。

## A8. 分片几何审计（纯算术，不需要真机）
  对闸门放行后的**每一个**可达 `C`（{144,64} ∪ 阶梯全档 {1024,576,256,144,64,1728,1000}），
  按内核自己的式子 `cg=C>>3`、`c0=(cg·bid)//40<<3`、`c1=(cg·(bid+1))//40<<3`、`sLen=c1-c0`
  重算 40 个核的分片，逐条验：
    ① `sLen % 8 == 0`（32 B 写粒度）；② `sLen <= 64`；③ `80·sLen <= 8192`（`u.hblk` 容量）；
    ④ 全部 40×40 个写基址 `(r·C+c0)·4 % 32 == 0`；⑤ 读基址 `c0·4 % 32 == 0` 且读步长 `(C-sLen)·4 % 32 == 0`；
    ⑥ `Σ_bid sLen == C`（分片恰好铺满，无覆盖空洞——否则 row 0..39 的某一段永远没人写）；
    ⑦ 打印 `else` 支路 vs 分片支路的阶段 3 字节/核与折合 µs（`DESIGN §1.4`：6.2 B·cycle⁻¹·core⁻¹）。
  ⇒ ⑦ 里的 µs 一律 `[UNVERIFIED]`：本机无 NPU，只是**定价**，不是读数。

## B. 唯一变量
  `diff(v2202, v2208)` 必须**恰好 1 条非注释代码行被替换**（`C >= 256` → `C >= 144`），
  新增非注释代码行 = **1 条**、删除 = 1 条；其余 3 个上传文件与父包**逐字节相同**；
  父包 4 文件 md5 逐个未变（冻结件）；hunk 落在阶段 3（新文件 L4390–L4440）。
  ⚠️ 这一条是本包的全部价值主张：**若多出哪怕一条代码行，"单变量"就不成立了。**

## C. bn=40 判题拓扑的语义对拍（G/P/N 三列）
  G = 父包标量链（`#undef RADIUS_HAVE_VEC`，**独立 golden**）
  P = 父包 CSR 臂（对照）    N = 本包 CSR 臂
  23 个用例：c3/c4/c5/c6 典型 + 两侧 `n` 边界 + `r=0`/`r=8`/`k=8` 退化 + **4 个 `C=144` 新覆盖用例**。
  判据：`P==N==G` 逐字节、`ok(N)==ok(P)`、`Σnq == m`、`unwritten == 0/0`（即放宽闸门后**语义等价**）。

## D. HIST2 分片支路**真的执行了**（每核动态计数，不是静态数行）
  在 P 与 N 的内核里都插一个探针（`#ifdef H2_INSTR`，锚点 = `if (shHist) {` 之后），
  逐核累加 `(C, on, bid)`。判据：
    ① `C(P) == C(N)` 每个用例都成立（放宽闸门**不许**扰动阶梯选档）；
    ② 每个用例 `on ∈ {0, cnt}`（40 核闸门一致 ⇒ 无屏障散度）且 `cnt % 40 == 0`；
    ③ `C >= 256` 的用例：P 与 N 都 `40/40`（**新增 0 覆盖，一字不变**）；
    ④ `C == 144` 的用例：P `0/40` → N `40/40`（**这就是本包的全部收益面**，要求 >= 3 个用例）；
    ⑤ `C == 64` 的用例：P 与 N 都 `0/40`（**故意不放行**的那一档，见 NOTES.md §5 预登记）；
    ⑥ `flip >= 3`（机制有可观测的适用面，AGENTS §9 ⑳：`bn=1` 对本包零覆盖 ⇒ 只认 `bn=40`）。

用法：
    python -X utf8 -B build/v2208_verify.py            # 全跑
    python -X utf8 -B build/v2208_verify.py --quick    # 只跑 A/A8/B（跳过编译与 23 用例）
    python -X utf8 -B build/v2208_verify.py --keep     # 保留 _tu_*.cpp / exe
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PKG = 'v2208-c4-hist2'
PAR = 'v2202-c5-cidfold'
KD = os.path.join(ROOT, 'ops', 'radius')
K_NEW = os.path.join(KD, PKG, 'op_kernel', 'radius.cpp')
K_PAR = os.path.join(KD, PAR, 'op_kernel', 'radius.cpp')
FILES4 = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
# 父包冻结件指纹（NOTES.md 血统段逐字引用）
PAR_MD5 = {
    'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
    'op_kernel/radius.cpp': '9aa1f389486ca725695c75c85960a07e',
    'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
    'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde',
}
EXPECT_OLD = '    const bool shHist = (!useHalo) && (C >= 256) && ((C & 7) == 0);'
EXPECT_NEW = '    const bool shHist = (!useHalo) && (C >= 144) && ((C & 7) == 0);'
LIMIT4 = 390000
OUTD = os.path.join(HERE, 'v2208_c4_hist2', '_out')
QUICK = '--quick' in sys.argv
KEEP = '--keep' in sys.argv


# v2174 的门禁解决了"40 线程真同步 + 排序桩 + 64B 对齐 out"，这里只复用、不改它。
_spec = importlib.util.spec_from_file_location(
    'v2174_verify', os.path.join(HERE, 'v2174_verify.py'))
v74 = importlib.util.module_from_spec(_spec)
_argv = sys.argv
sys.argv = ['v2174_verify.py', '--quick']
try:
    _spec.loader.exec_module(v74)
finally:
    sys.argv = _argv
ab = v74.ab
HE_OLD, HE_NEW = v74.HE_OLD, v74.HE_NEW
DRV40 = v74.DRV
SORT_STUB = v74.SORT_STUB


def rdb(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def md5b(b):
    return hashlib.md5(b).hexdigest()


T_NEW = txt(K_NEW)
T_PAR = txt(K_PAR)


def ops(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']


def strip_comments(t):
    """行级去注释，行号不变（与 build/_prefire_check.py 同款语义）。"""
    res, inblk = [], False
    for line in t.split('\n'):
        keep, i, n = [], 0, len(line)
        while i < n:
            if inblk:
                j = line.find('*/', i)
                if j < 0:
                    keep.append(' ' * (n - i))
                    i = n
                else:
                    keep.append(' ' * (j + 2 - i))
                    i = j + 2
                    inblk = False
            else:
                j, k = line.find('//', i), line.find('/*', i)
                if j < 0 and k < 0:
                    keep.append(line[i:])
                    i = n
                elif k < 0 or (j >= 0 and j < k):
                    keep.append(line[i:j])
                    i = n
                else:
                    keep.append(line[i:k])
                    i = k
                    inblk = True
        res.append(''.join(keep))
    return '\n'.join(res)


BAN = [('Muls<int32_t>', re.compile(r"Muls\s*<\s*int32_t\s*>")),
       ('Duplicate<int64_t>', re.compile(r"Duplicate\s*<\s*int64_t\s*>")),
       ('Select(', re.compile(r"\bSelect\s*\(")),
       ('RoundMode::CAST_FLOOR', re.compile(r"CAST_FLOOR")),
       ('And<uint8_t>', re.compile(r"And\s*<\s*uint8_t\s*>")),
       ('And<int32_t>', re.compile(r"And\s*<\s*int32_t\s*>")),
       ('Or<uint16_t>', re.compile(r"Or\s*<\s*uint16_t\s*>")),
       ('PRINTF', re.compile(r"\bPRINTF\b")),
       ('getenv', re.compile(r"\bgetenv\s*\("))]
RX_CAST = re.compile(r"\(float\)\s*\(([^()]*)\)")
UNS = re.compile(r"(\b\d+[uU]\b)|(\buint32_t\b)|(\buint64_t\b)|(\bsize_t\b)"
                 r"|(\buint16_t\b)|(\buint8_t\b)|(\bunsigned\b)")

# 阶梯可达的 C 全集（`gsC={32,24,16,12,8}` ⇒ cp=(G²+7)&~7；D=3 另有 1728/1000）
C_ALL = [1024, 576, 256, 144, 64, 1728, 1000]
HBLK_FLOATS = 8192          # u.hblk
DMA_BPC = 6.2               # DESIGN §1.4  DMA B·cycle⁻¹·core⁻¹
CYC_PER_US = 1800.0         # 1.8 GHz


# ============================ A. 静态红线 ============================
def static_gates():
    print('== A. 静态红线（4 文件体积 / CRLF / workspace / noinline / 禁项 / 屏障计数）==')
    bad = 0
    tot = 0
    for rel in FILES4:
        p = os.path.join(KD, PKG, rel)
        if not os.path.exists(p):
            print('  FAIL 缺文件 %s' % rel)
            bad += 1
            continue
        tot += os.path.getsize(p)
    print('  A1 4 文件合计 %d B（上限 %d）%s' % (tot, LIMIT4, 'OK' if tot < LIMIT4 else 'FAIL'))
    if tot >= LIMIT4:
        bad += 1

    ctrl_all = 0
    for rel in FILES4 + ['NOTES.md']:
        p = os.path.join(KD, PKG, rel)
        if not os.path.exists(p):
            print('  FAIL 缺文件 %s' % rel)
            bad += 1
            continue
        b = rdb(p)
        c_crlf = b.count(b'\r\n')
        c_cr = b.count(b'\r') - c_crlf
        t = b.decode('utf-8')
        c_ctrl = len([c for c in t if ord(c) < 0x20 and c not in '\n\t'])
        ctrl_all += c_crlf + c_cr + c_ctrl
        if c_crlf or c_cr or c_ctrl:
            print('  FAIL %-28s CRLF=%d 裸CR=%d 控制字符=%d' % (rel, c_crlf, c_cr, c_ctrl))
    print('  A2 LF-only / 无裸 CR / 无控制字符：%s' % ('OK' if ctrl_all == 0 else 'FAIL'))
    if ctrl_all:
        bad += 1

    host = txt(os.path.join(KD, PKG, 'op_host/radius.cpp'))
    m = re.findall(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*([^;]+);', host)
    wsok = bool(m) and all(x.strip() in ('0', '0ul', '0UL') for x in m)
    print('  A3 currentWorkspace[0] = %r => %s' % (m, 'OK(=0)' if wsok else 'FAIL'))
    if not wsok:
        bad += 1

    bad_before_ban = bad

    code_new, code_par = strip_comments(T_NEW), strip_comments(T_PAR)
    f_new = re.findall(r'__attribute__\(\(noinline\)\)\s+(?:__aicore__\s+)?[\w:<>,\s\*&]+?\b(\w+)\s*\(', code_new)
    f_par = re.findall(r'__attribute__\(\(noinline\)\)\s+(?:__aicore__\s+)?[\w:<>,\s\*&]+?\b(\w+)\s*\(', code_par)
    print('  A4 noinline 父包 %d 个 %s' % (len(f_par), f_par))
    print('     noinline 本包 %d 个 %s' % (len(f_new), f_new))
    if len(f_new) != 5 or f_new != f_par:
        print('  FAIL noinline 集合变了')
        bad += 1

    for nm, rx in BAN:
        hits = [i + 1 for i, l in enumerate(code_new.split('\n')) if rx.search(l)]
        if hits:
            print('  FAIL 内核代码出现禁用 API %-20s 行 %s' % (nm, hits[:8]))
            bad += 1
    castbad = []
    for i, l in enumerate(code_new.split('\n')):
        for g in RX_CAST.findall(l):
            if UNS.search(g):
                castbad.append((i + 1, l.strip()[:100]))
    if castbad:
        for i, l in castbad:
            print('  FAIL L%d 无符号->浮点 强转：%s' % (i, l))
        bad += 1
    print('  A5 禁项（代码域）：%s' % ('OK 9 类全 0，无 unsigned->float' if bad == bad_before_ban
                                    else '见上'))
    if '#define RADIUS_PROBE' in T_NEW:
        print('  FAIL 包内定义了 RADIUS_PROBE（插桩不许进提交面）')
        bad += 1
    print('  A6 RADIUS_PROBE 未定义：OK')

    nv_p = code_par.count('PipeBarrier<PIPE_V>')
    nv_n = code_new.count('PipeBarrier<PIPE_V>')
    na_p = code_par.count('PipeBarrier<PIPE_ALL>')
    na_n = code_new.count('PipeBarrier<PIPE_ALL>')
    ns_p = code_par.count('syncAll()')
    ns_n = code_new.count('syncAll()')
    print('  A7 PipeBarrier  PIPE_V %d -> %d (%+d)   PIPE_ALL %d -> %d (%+d)   syncAll %d -> %d (%+d)'
          % (nv_p, nv_n, nv_n - nv_p, na_p, na_n, na_n - na_p, ns_p, ns_n, ns_n - ns_p))
    if not (nv_p == nv_n and na_p == na_n and ns_p == ns_n):
        print('  FAIL 屏障/同步计数变了（本包只许改一个整型常量）')
        bad += 1
    print('  A 段：%s' % ('OK' if bad == 0 else '%d 项失败' % bad))
    return bad


# ============================ A8. 分片几何审计 ============================
def shard_geometry():
    print()
    print('== A8. 分片几何审计（纯算术；闸门放行后每个可达 C 的 32 B 对齐 / 铺满 / 容量）==')
    bad = 0
    g = re.search(r'const bool shHist = \(!useHalo\) && \(C >= (\d+)\) && \(\(C & 7\) == 0\);',
                  T_NEW)
    if g is None:
        print('  FAIL 找不到 shHist 闸门（形状变了）')
        return 1
    gate = int(g.group(1))
    ldr = re.search(r'const int32_t gsC\[5\] = \{([^}]*)\};', T_NEW)
    gs = [int(x) for x in ldr.group(1).split(',')] if ldr else []
    ladder = [(x * x + 7) & ~7 for x in gs]
    print('  A8.0 闸门 = C >= %d ；阶梯 gsC=%s ⇒ cp=%s' % (gate, gs, ladder))
    cps = set(ladder) | set(C_ALL)
    if gate not in cps:
        print('  FAIL 闸门 %d 不是阶梯上的任何一个 cp（会变成死值）' % gate)
        bad += 1
    on = sorted([c for c in cps if c >= gate and (c & 7) == 0])
    off = sorted([c for c in cps if not (c >= gate and (c & 7) == 0)])
    print('     放行 %s   仍走 else %s' % (on, off))
    print('     （净省/µs 与 I* 全部 [UNVERIFIED]：本机无 NPU，只是按 DESIGN §1.4 的 6.2 B·cycle⁻¹ 定价；'
          'I* = 每次 DMA 发射的盈亏平衡代价，真机未测）')
    rows = []

    for C in sorted(cps):
        cg = C >> 3
        prob = []
        tot = 0
        smax = 0
        for bid in range(40):
            c0 = ((cg * bid) // 40) << 3
            c1 = ((cg * (bid + 1)) // 40) << 3
            sLen = c1 - c0
            tot += sLen
            smax = max(smax, sLen)
            if sLen % 8:
                prob.append('bid=%d sLen=%d 非 8 倍数' % (bid, sLen))
            if sLen > 64:
                prob.append('bid=%d sLen=%d > 64（注释上限）' % (bid, sLen))
            if 80 * sLen > HBLK_FLOATS:
                prob.append('bid=%d 80*sLen=%d > hblk' % (bid, 80 * sLen))
            if (c0 * 4) % 32:
                prob.append('bid=%d 读基址 c0=%d 未 32B 对齐' % (bid, c0))
            if ((C - sLen) * 4) % 32:
                prob.append('bid=%d 读步长 (C-sLen)=%d 未 32B 对齐' % (bid, C - sLen))
            if (sLen * 4) % 32:
                prob.append('bid=%d 写长度 sLen*4=%d 未 32B 对齐' % (bid, sLen * 4))
            for r in range(40):
                if ((r * C + c0) * 4) % 32:
                    prob.append('bid=%d r=%d 写基址未 32B 对齐' % (bid, r))
                    break
        if tot != C:
            prob.append('ΣsLen=%d != C=%d（分片没铺满 ⇒ 有格永远没人写 row）' % (tot, C))
        # 定价（[UNVERIFIED]）
        #   else 支路 = 2 个平面 × (5 或 10) 次「大 DMA 读」，无写回（L4484-4497 点 / L4567-4580 查询）
        #   分片支路 = 2 个平面 × (1 次跨步读 + 40 次 32 B 写 + 2 次回读)，最坏路径落在分片属主核上
        els = 2 * 40 * C * 4
        shd = 2 * (40 * smax * 4) * 2 + 2 * 2 * C * 4
        n_el = 2 * (5 if (8 * C) <= 8192 else 10)          # hStg8 = (8*C <= 8*1024)
        n_sh = 2 * (1 + 40 + 2)
        du = (els - shd) / DMA_BPC / CYC_PER_US
        # 设每次 DMA 发射代价 I cycle（本机**测不到**，是真机未知量），
        # 则 Δµs(I) = (els-shd)/6.2/1800 - (n_sh-n_el)*I/1800 ⇒ 盈亏平衡 I*
        ibe = ((els - shd) / DMA_BPC) / (n_sh - n_el)
        flag = 'ON ' if C in on else 'off'
        print('     C=%-5d %s  sLen=%-3d 铺满=%s  else=%-7dB/核(%.2fµs,%2d次)  分片=%-6dB/核(%.2fµs,%2d次)'
              '  净省=%+6.2fµs  I*=%6.1f cyc'
              % (C, flag, smax, 'OK' if tot == C else 'BAD', els, els / DMA_BPC / CYC_PER_US, n_el,
                 shd, shd / DMA_BPC / CYC_PER_US, n_sh, du, ibe))
        if (tot == C) and (C in on) and ibe < 40.0:
            print('       ⚠️ 该档盈亏平衡 I*=%.1f cycle < 40 ⇒ 若「每次 DMA 发射」比 40 cycle 贵，'
                  '这档按定价是**负**的（本包据此把它留在闸门外）' % ibe)
        rows.append((C, ibe, C in on))
        if prob:
            for x in prob[:6]:
                print('       FAIL %s' % x)
            bad += 1
    # 预登记一致性：闸门必须恰好开在「I* >= 40 cycle」的档位上（144 开、64 关）
    viol = [(C, ibe, o) for (C, ibe, o) in rows if o != (ibe >= 40.0)]
    print('  A8.1 预登记一致性「放行 <=> I* >= 40 cycle」：%s'
          % ('OK' if not viol else 'FAIL %s' % viol))
    if viol:
        bad += 1
    print('  A8 段：%s' % ('OK（放行档全部满足 32 B 粒度 + 铺满 + 容量；64 档按定价留在闸门外）'
                          if bad == 0 else '%d 档失败' % bad))
    return bad


# ============================ B. 唯一变量 ============================
def only_variable():
    print()
    print('== B. 唯一变量（恰好 1 条非注释代码行被替换；其余 3 文件逐字节相同）==')
    bad = 0
    for rel, exp in sorted(PAR_MD5.items()):
        got = md5b(rdb(os.path.join(KD, PAR, rel)))
        if got != exp:
            print('  FAIL 父包 %s md5 %s != 冻结值 %s' % (rel, got, exp))
            bad += 1
    print('  B0 父包 4 文件 md5 逐个未变：OK')

    same = 0
    for rel in FILES4:
        if rel == 'op_kernel/radius.cpp':
            continue
        if rdb(os.path.join(KD, PKG, rel)) == rdb(os.path.join(KD, PAR, rel)):
            same += 1
        else:
            print('  FAIL 伴随文件被改：%s' % rel)
            bad += 1
    print('  B1 伴随文件逐字节相同 %d/3' % same)
    if same != 3:
        bad += 1

    L_par, L_new = T_PAR.split('\n'), T_NEW.split('\n')
    hk = ops(L_par, L_new)
    lo, hi = 4390, 4445
    print('  B2 diff hunk 数 = %d（应 == 1）' % len(hk))
    for k, (t, i1, i2, j1, j2) in enumerate(hk):
        inside = (j1 + 1 >= lo) and (j2 <= hi)
        print('     %2d v2202 L%-5d..%-5d  -%-2d/+%-3d -> v2208 L%-5d..%-5d  %s'
              % (k + 1, i1 + 1, i2, i2 - i1, j2 - j1, j1 + 1, j2,
                 'in-stage3' if inside else 'OUT OF SCOPE'))
        if not inside:
            bad += 1
    if len(hk) != 1:
        print('  FAIL hunk 数 != 1')
        bad += 1

    add = [l for (t, i1, i2, j1, j2) in hk for l in L_new[j1:j2]
           if l.strip() and not l.strip().startswith('//')]
    dele = [l for (t, i1, i2, j1, j2) in hk for l in L_par[i1:i2]
            if l.strip() and not l.strip().startswith('//')]
    print('  B3 非注释：新增 %d 条 / 删除 %d 条（都应为 1）' % (len(add), len(dele)))
    if len(add) != 1 or len(dele) != 1:
        print('  FAIL 不是单变量：新增 %r 删除 %r' % (add, dele))
        bad += 1
    else:
        if add[0] != EXPECT_NEW:
            print('  FAIL 新增行不是预期闸门：%r' % add[0])
            bad += 1
        if dele[0] != EXPECT_OLD:
            print('  FAIL 删除行不是父包闸门：%r' % dele[0])
            bad += 1
        print('      - %s' % dele[0].strip())
        print('      + %s' % add[0].strip())
    print('  B 段：%s' % ('OK' if bad == 0 else '%d 项失败' % bad))
    return bad


# ============================ 列合成 ============================
def _shim(patch_he=True, tl=False, sort=True):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if patch_he:
        if shim.count(HE_OLD) != 1:
            raise SystemExit('HardEvent 锚点不唯一: %d' % shim.count(HE_OLD))
        shim = shim.replace(HE_OLD, HE_NEW)
    if tl:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[7:])
    if sort:
        if 'g_n_sort32' not in SORT_STUB:
            raise SystemExit('SORT_STUB 不可用')
        shim += SORT_STUB
    return shim


def _cc(tu, tag, pthread=False):
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w'] + (['-pthread'] if pthread else []) + \
          ['-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


H2_PRELUDE = r'''
#include <cstdio>
#define H2_INSTR 1
// 只统计 C 与闸门是否打开：本包唯一的变量就是闸门，所以探针只需证明
// 「40 个核在这个 C 上给出的 shHist 完全一致，且 P/N 的 C 相同」。
static long long g_h2_cnt[8] = {0};     // 每个 C 档被探到的核数
static long long g_h2_on[8]  = {0};     // 其中 shHist 为真的核数
static long long g_h2_bid[8] = {0};     // 核号累加（自检：40 核应 = 780）
static int H2Tier(long long C) {
    switch (C) {
        case 144:  return 0;
        case 256:  return 1;
        case 576:  return 2;
        case 1000: return 3;
        case 1024: return 4;
        case 1728: return 5;
        case 64:   return 6;
        default:   return 7;
    }
}
static void H2Gate(long long C, long long on, long long bid) {
    int t = H2Tier(C);
    __atomic_fetch_add(&g_h2_cnt[t], 1LL, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_h2_bid[t], bid, __ATOMIC_RELAXED);
    if (on) { __atomic_fetch_add(&g_h2_on[t], 1LL, __ATOMIC_RELAXED); }
}
struct H2Report {
    ~H2Report() {
        // 阶梯全集（gsC={32,24,16,12,8} ⇒ 1024/576/256/144/64，D=3 另加 1728/1000）+ 一个「不认识」槽
        static const long long CV[8] = {144, 256, 576, 1000, 1024, 1728, 64, -1};
        for (int t = 0; t < 8; ++t) {
            if (g_h2_cnt[t] == 0) { continue; }
            std::printf("H2CASE C%lld:%lld/%lld bid=%lld\n",
                        CV[t], g_h2_on[t], g_h2_cnt[t], g_h2_bid[t]);
        }
        std::fflush(stdout);
    }
} g_h2_report;
'''

# 锚点必须在**闸门之后、分支之前**：若插在 `if (shHist) {` 里面，闸门为假时探针不执行，
# 就永远看不到「P 没放行 / N 放行了」这个翻转（v2208 第一版就是这么错的）。
RX_GATE = re.compile(r'[ \t]*const bool shHist = [^\n]*\n')


def _h2hook(core):
    ms = RX_GATE.findall(core)
    if len(ms) != 1:
        raise SystemExit('H2 插桩锚点计数 %d != 1（shHist 闸门行）' % len(ms))

    def rep(mo):
        return (mo.group(0) +
                '#ifdef H2_INSTR\n'
                '    H2Gate((long long)C, shHist ? 1LL : 0LL, (long long)a.bid);\n'
                '#endif\n')
    return RX_GATE.sub(rep, core, count=1)


def compose40(kind, kpath, tag, instrument=False):
    """kind: 'G' 标量链 / 'C' 40 线程 CSR；instrument 对 P 与 N 都开。"""
    core = ab.SIM.extract_core(kpath)
    if instrument:
        core = _h2hook(core)
    parts = ['// 自动生成，勿手改（build/v2208_verify.py）  %s  %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             _shim(tl=(kind == 'C'), sort=True),
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1',
             '#define RADIUS_PROBE 1',
             H2_PRELUDE if instrument else '',
             core,
             '#undef RADIUS_HAVE_VEC' if kind == 'G' else '',
             DRV40]
    tu = os.path.join(OUTD, '_tu40_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    return _cc(tu, '40_%s' % tag, pthread=(kind == 'C'))


# ============================ C/D. bn=40 ============================
# name              n      m     d   k    r     f16 ign same hot  expect_C
CASES40 = [
    # --- 判题典型的 C>=256 档：本包必须**一字不变** ---
    ('c4-typ',      20000,  2048,  2,  64, 0.060,  0,  0,  0,  0, 1024),
    ('c4-nlo',      16384,  1024,  2,  64, 0.100,  0,  0,  0,  0, 1024),
    ('c4-nhi',      24575,  1024,  2,  64, 0.060,  0,  0,  0,  0, 1024),
    ('c4-ign',      20000,  1024,  2,  64, 0.100,  0,  1,  1,  0, 1024),
    ('c4-dense',    20000,  1024,  2,  64, 0.400,  0,  0,  0,  0, 1024),
    ('c5-typ',      16384,  5120,  3,  64, 0.200,  1,  0,  0,  0, 1728),
    ('c5-nhi',      65535,  5120,  3,  64, 0.126,  1,  0,  0,  0, 1728),
    ('c3-typ',      16384,  2048,  2,  64, 0.060,  1,  0,  0,  0,  256),
    ('c3-ign',      16384,  1024,  2,  64, 0.100,  1,  1,  1,  0,  256),
    ('c3-576',      16384,  2048,  2,  24, 0.060,  1,  0,  0,  0,  576),
    ('c8-256k32',    8192,  2048,  2,  32, 0.126,  1,  0,  0,  0,  256),
    ('c6-typ',       4096,  2048,  2,  32, 0.126,  0,  0,  0,  0, 1024),
    ('c6-k56',       4096,  1024,  2,  56, 0.200,  0,  0,  0,  0, 1024),
    ('dense-d2',     4096,  1024,  2, 128, 0.400,  0,  0,  0,  0, 1024),
    ('overfull',    10000,  1024,  3,  64, 0.200,  1,  0,  0,  1, 1000),
    # --- 本包**新覆盖**的 C=144 档（f16s：D=2 ∧ fp16 ∧ k%8==0 ⇒ !kW）---
    ('c3-144',      12288,  2048,  2,  64, 0.060,  1,  0,  0,  0,  144),
    ('c8-144k56',    8192,  2048,  2,  56, 0.126,  1,  0,  0,  0,  144),
    ('c8-144k48',    8192,  2048,  2,  48, 0.126,  1,  0,  0,  0,  144),
    ('c8-144k40',    8192,  2048,  2,  40, 0.126,  1,  0,  0,  0,  144),
    # --- **故意不放行**的 C=64 档：P/N 都必须 0/40（预登记理由见 NOTES §5）---
    ('c8-64excl',    8192,  2048,  2,  64, 0.126,  1,  0,  0,  0,   64),
    # --- 退化 / 边界：CSR 臂根本不进（ok=0），只验"不崩且不误报" ---
    ('r0',           4096,  1024,  2,  64, 0.000,  0,  0,  0,  0,    0),
    ('bigr',         4096,  1024,  3,  64, 8.000,  0,  0,  0,  0,    0),
    ('edge-k8',      4096,  1024,  2,   8, 0.126,  0,  0,  0,  0,    0),
]
RX_H2 = re.compile(r'H2CASE C(\d+):(\d+)/(\d+) bid=(\d+)')


def parse_h2(stdout):
    return {int(m.group(1)): (int(m.group(2)), int(m.group(3)), int(m.group(4)))
            for m in RX_H2.finditer(stdout or '')}


def run40(exe, name, args):
    out = os.path.join(OUTD, '_%s_%s.bin' % (name, os.path.basename(exe)[1:-4]))
    try:
        p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=3600)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT', None, None
    if p.returncode != 0:
        return None, 'exit=%d %s' % (p.returncode, (p.stderr or '')[:300]), None, None
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, (p.stdout or ''), v74.parse_sum(p.stdout), parse_h2(p.stdout)


def bn40():
    print()
    print('== C/D. bn=40 判题拓扑：G/P/N 语义对拍 + HIST2 分片支路逐核触发计数 ==')
    exG = compose40('G', K_PAR, 'G')
    exP = compose40('C', K_PAR, 'P', instrument=True)
    exN = compose40('C', K_NEW, 'N', instrument=True)
    bad = 0
    flip = 0
    for (name, n, m, d, k, r, f16, ign, same, hot, eC) in CASES40:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
        rg, _sg, _s, _h = run40(exG, name, args)
        rp, _sp, sm_p, h_p = run40(exP, name, args)
        rn, _sn, sm_n, h_n = run40(exN, name, args)
        if rg is None or rp is None or rn is None:
            print('  %-11s 运行失败 G=%s P=%s N=%s' % (name, bool(rg), bool(rp), bool(rn)))
            bad += 1
            continue
        chk = []
        if not (rp == rn):
            chk.append('P!=N')
        if not (rp == rg):
            chk.append('P!=G')
        ok_n = sm_n['ok'] if sm_n else -1
        ok_p = sm_p['ok'] if sm_p else -1
        if ok_n != ok_p:
            chk.append('ok(N)=%d!=ok(P)=%d' % (ok_n, ok_p))
        if sm_n is None:
            chk.append('汇总行缺')
        else:
            if sm_n['nqsum'] != m:
                chk.append('Σnq=%d!=m' % sm_n['nqsum'])
            if sm_n['unw0'] or sm_n['unw1']:
                chk.append('unwritten=%d/%d' % (sm_n['unw0'], sm_n['unw1']))

        # --- D：闸门 A/B ---
        cp = sorted(h_p.keys())
        cn = sorted(h_n.keys())
        gp = h_p.get(cp[0]) if cp else None
        gn = h_n.get(cn[0]) if cn else None
        dtxt = 'C=-- shHist P=--/-- N=--/--'
        if -1 in cp or -1 in cn:
            chk.append('探针读到阶梯之外/未知的 C（H2CASE C-1）')
        if cp != cn:
            chk.append('C档 P=%s!=N=%s（放宽闸门不许扰动阶梯选档）' % (cp, cn))
        if eC == 0:
            if cp or cn:
                chk.append('期望 ok=0 却有探针 C=%s/%s' % (cp, cn))
        else:
            if not cp:
                chk.append('缺 H2 探针（期望 C=%d）' % eC)
            else:
                cpv = cp[0]
                op, tp, bp = gp
                cnv = cn[0]
                on, tn, bn_ = gn
                dtxt = 'C=%-4d shHist P=%2d/%2d N=%2d/%2d' % (cpv, op, tp, on, tn)
                if cpv != eC or cnv != eC:
                    chk.append('C=%d/%d != 期望 %d' % (cpv, cnv, eC))
                for tag, (cv, o, t, b) in (('P', (cpv, op, tp, bp)),
                                           ('N', (cnv, on, tn, bn_))):
                    if t % 40:
                        chk.append('%s 探针核数 %d 非 40 倍数' % (tag, t))
                    if o not in (0, t):
                        chk.append('%s 闸门散度 %d/%d（40 核必须一致）' % (tag, o, t))
                    if t == 40 and b != 780:
                        chk.append('%s 核号和 %d != 780（不是 40 个不同核）' % (tag, b))
                if eC >= 256:
                    if not (op == tp and on == tn):
                        chk.append('C>=256 档 P/N 不一致（应 40/40 == 40/40）')
                elif eC == 144:
                    if not (op == 0 and on == tn):
                        chk.append('C=144 档未翻转：P=%d/%d N=%d/%d' % (op, tp, on, tn))
                    else:
                        flip += 1
                elif eC == 64:
                    if not (op == 0 and on == 0):
                        chk.append('C=64 档被放行了（预登记为不放行）：P=%d N=%d' % (op, on))
        print('  %-11s P==N==G:%-5s ok=%2d/40 nq=%-5d unw=%d/%d  %s%s'
              % (name, (rp == rn == rg), ok_n,
                 sm_n['nqsum'] if sm_n else -1,
                 sm_n['unw0'] if sm_n else -1, sm_n['unw1'] if sm_n else -1,
                 dtxt, '' if not chk else '   << ' + ' '.join(chk)))
        if chk:
            bad += 1
    print('  D6 发生 0->40 翻转的 C=144 用例数 = %d（要求 >= 3）' % flip)
    if flip < 3:
        print('  FAIL 机制覆盖不足 ⇒ 新分支等于没跑（AGENTS §9 ⑳）')
        bad += 1
    print('  C/D 段：%s' % ('OK' if bad == 0 else '%d 项失败' % bad))
    return bad


# ============================ main ============================
def main():
    os.makedirs(OUTD, exist_ok=True)
    print('#' * 92)
    print('# v2208-c4-hist2 门禁：阶段 3 分片归约闸门 C>=256 -> C>=144（唯一变量）')
    print('# 父包 = v2202-c5-cidfold   kernel md5 = %s' % PAR_MD5['op_kernel/radius.cpp'])
    print('#' * 92)
    bad = static_gates()
    bad += shard_geometry()
    bad += only_variable()
    if QUICK:
        print()
        print('  --quick：跳过 C/D（需要编译 + 23 用例 × 3 列）')
    else:
        bad += bn40()
    print()
    print('=' * 92)
    if bad == 0:
        print('RESULT: V2208 OK  （A 静态 / A8 几何 / B 单变量%s）'
              % ('' if QUICK else ' / C-D bn=40 语义+触发'))
    else:
        print('RESULT: V2208 FAIL  %d 项' % bad)
    print('=' * 92)
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
