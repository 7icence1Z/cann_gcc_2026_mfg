# -*- coding: utf-8 -*-
"""v1850-c3vec 专用门禁：c3 形状（D=2 / fp16 / K=64 / n≈1.6~2.1e4 / bn=40）下的三列对拍 + 陷阱。

## 为什么 `_suite_vec.py` 不够（它 29/29 PASS 也只是必要条件）

1. **形状不对**：29 个用例里唯一进新臂的 `n4097-d2-f16-k8` 是 `k=8`、`n=4097`（2 个块），
   **没有一条是 `k=64` + `n≈2e4`**（c3 的 8~11 个块）⇒ 块循环的「`ixi` 活表跨块累加」、
   尾块（nvu<64 ⇒ pf=0）、`qpad>0`（`qs0 % 8 != 0`）三条核心路径**零覆盖**。
   实测：这条漏网曾让第一版真出过一个 bug（`ixi` 用块内号 ⇒ 第 2 块起全部偏 2048），
   本脚本的 C1/C2 已能抓住它。
2. **核数不对**：`_suite_vec` 恒 `bn=1`（AGENTS §9 第 20 条）⇒ `q0=0`，`qb8/qpad` 恒 0，
   **32 B 对齐下取整这一整段从不执行**；判题机是 `blockDim=40`。
3. **`ignSame` 不对**：29 个用例里 fp16 的 ign 用例 `ign-d3-n1025-f16` 是 D=3（不进臂），
   `ign-d2-n1025` 是 f32（不进臂）⇒ **`ignSame ∧ DD=2 ∧ fp16` 零覆盖**。
4. **没有真陷阱**：shim 无对齐规则、无写粒度假定（AGENTS §4 第 1 条），
   所以「本地全绿」对 32 B 越写零信息。本脚本改用**驱动自带的两个哨兵**做陷阱：
   `drv.cpp` L61-62 把输出区两侧各铺 64 个 `424242`（CANARY，抓越界写）、把结果区铺 `777`（抓漏写）。
   ⚠️ `777` 本身可能是合法点号（n>777）⇒ **不能拿它当全局哨兵**，改用结构校验（见 C3）。

## 六道检查

| # | 检查 | 抓什么 |
|---|---|---|
| C1 | `B(new) == A(new)` 逐字节 | 新臂 vs 本包自己的标量链（`RadiusScanQuery`）——语义总账 |
| C2 | `B(new) == P(parent v1791)` 逐字节 | 新臂 vs **父包已上判题机的快路**——不引入回归 |
| C3 | 结构校验 + `424242`/`CANARY` 缺席 | 漏写槽位（`777` 残留）/ 越界写 / 空槽没填 `-1` / 未按扫描序 |
| C4 | 桩计数 `dcCalls==2·active`、`gmsk==Σnq_c·nblocks` | **新臂是否真在每一个活跃核上接管**（不是"碰巧绿"）|
| C5 | Python 复算每个 `DataCopy` 的 GM 字节偏移 `% 32 == 0` | 真机 `507015` / 偏移被向下截断 |
| C6 | 用 A 列真值**回放**本臂的 head/mid/tail 分配 | 给出真实成本模型的输入（不是猜的命中密度）|

C4 是唯一能证"臂跑了"的手段：`DataCopyPad` 在整核出口**恰好 2 次**（o0/o1 各一次）是新臂的
指纹（父包 `RadiusGridScan` 按分组多次 flush），`GatherMask` 恰好 `nq×块数` 次。
**只报"六门全绿"不合格**（AGENTS §9 第 20 条）。

用法:
    python -X utf8 -B build/v1850_c3vec/test_c3vec.py [bn]
"""
import hashlib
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
OUTD = os.path.join(HERE, '_out')

PKG_NEW = os.path.join(ROOT, 'ops', 'radius', 'v1850-c3vec', 'op_kernel', 'radius.cpp')
PKG_PARE = os.path.join(ROOT, 'ops', 'radius', 'v1791-small-direct-gm', 'op_kernel', 'radius.cpp')
PARENT_MD5 = '849C2E251F4BF0B7F8F81B89C2A31285'

BN = 40
for _a in sys.argv[1:]:
    if _a.isdigit():
        BN = int(_a)

NB = 2048
DD = 2
PAD_SENTINEL = '424242'

assert os.path.isfile(PKG_NEW), PKG_NEW
assert os.path.isfile(PKG_PARE), PKG_PARE
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                        n      m      k   r     dt    ign   same  half  bn
CASES = [
    # —— c3 真形：n∈[16385,20480)、k=64、D=2、fp16
    #    `r`/`half` 两档按 §0.6「三密度」纪律取（稀疏 / 稠密），命中密度在 C6 里实测打印
    ('c3-sparse-n16385-m1280', 16385, 1280, 64, 6.0, 'f16', False, False, 400, 40),
    ('c3-sparse-n20480-m1760', 20480, 1760, 64, 6.0, 'f16', False, False, 400, 40),
    ('c3-dense-n20496-m1240', 20496, 1240, 64, 2.0, 'f16', False, False, 4, 40),
    ('c3-mid-n16385-m1280-r018', 16385, 1280, 64, 0.18, 'f16', False, False, 400, 40),
    # —— c3 的**真实命中密度**：约 31 命中/2048 点块（判题口径 ~1.5%）⇒ K=64 在第 2~3 块填满
    #    `cloud` 用 0.5 格点在 [-half/2, half/2] ⇒ 格位 (4·half+1)² = 641601；命中数 ≈ n·4πr²/格位
    #    r=27.7 ⇒ 4πr²/C = 0.0150 ⇒ 246 命中/查询 ÷ 9 块 ≈ 27 命中/块（与判题的 ~31 同档）
    ('c3-truedens-n16385-r277', 16385, 1280, 64, 27.7, 'f16', False, False, 400, 40),
    ('c3-truedens-n20480-r277', 20480, 1760, 64, 27.7, 'f16', False, False, 400, 40),
    # —— ignSame：开（无重合点）/ 真打（same=True：查询点就是点集里的点，逐块投毒）
    ('c3-ign-n17000-m1240', 17000, 1240, 64, 6.0, 'f16', True, False, 400, 40),
    ('c3-ign-same-n2049', 2049, 2049, 64, 6.0, 'f16', True, True, 400, 40),
    # —— 边界：n 恰为 NB 整数倍 / m=BN（每核 1 查询）/ 尾块只有 1 点且强制开门
    ('c3-bound-n16384-m40', 16384, 40, 64, 6.0, 'f16', False, False, 400, 40),
    ('c3-tailhit-n4097-m40', 4097, 40, 64, 6.0, 'f16', False, False, 400, 1),
]
NEG = ('negctl-nq65-n4097-m65', 4097, 65, 64, 6.0, 'f16', False, False, 400, 1)
TAILHIT = {'c3-tailhit-n4097-m40'}
STAT_PRE = ('STAT ', 'GATE ', 'ST2 ', 'ST3 ')


def md5f(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()


def parse_stat(err):
    """`drv.cpp` 的计数器散在 STAT/ST2/ST3 三行里；`ab.parse_stat` 只认 STAT/GATE ⇒ 自己解析。"""
    d = {}
    for ln in err.split('\n'):
        for pre in STAT_PRE:
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return d


def compose(kernel, vec, tag):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    # ---- 测试台修正：把输出 GM 基址抬到 32 B 对齐（**只改本脚本生成的 TU，冻结的 drv.cpp 一字不动**）
    #   为什么必须改：`std::vector<int64_t>` 只有 16 B 对齐，`E` 小（如 m=40 ⇒ 42 KB < mmap 阈值）
    #   时基址常是 `%32 == 16` ⇒ 本包 fail-closed 的「`&a.o0[sLo]` 32 B 对齐」闸会 decline。
    #   真机上 GM 张量基址是 32 B（实际 ≥512 B）对齐，且 `kk%8==0 ⇒ qs0*kk*8 % 64 == 0`
    #   ⇒ 那道闸在真机恒真、永不误拒。桩不修的话，"臂有没有跑"取决于 malloc 运气，
    #   这才是**本地绿对真机零信息**的又一例（AGENTS §4 第 1 条同族）。
    #   ⇒ 桩里按同样的规则抬到 32 B，才谈得上"每核都进臂"的证据。
    subs = [
        ('std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
         'std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
         '    const int64_t DL = (int64_t)(((-(int64_t)((uintptr_t)big.data() & 31)) & 31) >> 3);'),
        ('__gm__ int64_t *o0 = big.data() + PAD;',
         '__gm__ int64_t *o0 = big.data() + PAD + DL;'),
        ('big[(size_t)(2 * E + PAD + t)]', 'big[(size_t)(2 * E + PAD + DL + t)]'),
        ('out[(size_t)t] = big[(size_t)(PAD + t)]', 'out[(size_t)t] = big[(size_t)(PAD + DL + t)]'),
    ]
    for _o, _n in subs:
        assert drv.count(_o) == 1, 'drv.cpp 变体失配（冻结文件被改？）: %s' % _o[:50]
        drv = drv.replace(_o, _n)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v1850_c3vec/test_c3vec.py）  %s' % tag,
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
    print('  编译 OK: %s  <- %s' % (tag, os.path.relpath(kernel, ROOT).replace('\\', '/')))
    return exe


def run(exe, case, tag, bn):
    out = os.path.join(OUTD, '%s.%d.txt' % (tag, bn))
    return ab.run(exe, case, out, bn)


# ---------------------------------------------------------------- C5：对齐复算
def align_audit(m, bn, kk, n):
    """复算新臂里两处 `DataCopy` 的 GM 字节偏移，断言 32 B 对齐（AGENTS「DataCopy GM 基址」）。

    · 前导 y：`gyh.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a.y) + qb8*DD)`，长度 `nfh` 个 half
    · 点块 x：`gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a.x) + nbase*DD)`
    · 落盘  ：`&a.o0[qs0*kk]`（字节 = qs0*kk*8）与 `DataCopyPad` 的 `blockLen = tot*8`
    """
    viol = []
    gates = []          # 闸门本会 decline 的情况（负控专用，不是违规：臂本来就不该进）
    act = 0
    qpads = set()
    for bid in range(bn):
        q0, q1 = m * bid // bn, m * (bid + 1) // bn
        if q0 >= q1:
            continue
        act += 1
        qb8 = q0 & ~7
        qpad = q0 - qb8
        qpads.add(qpad)
        nql = qpad + (q1 - q0)
        nfh = (nql * DD + 15) & ~15
        if (qb8 * DD * 2) % 32:
            viol.append('y 基址 %d' % (qb8 * DD * 2))
        if (nfh * 2) % 32:
            viol.append('y 长度 %d' % (nfh * 2))
        if (q0 * kk * 8) % 32:
            viol.append('o0 基址 %d' % (q0 * kk * 8))
        if (q1 * kk * 8) % 32:
            viol.append('o1 尾 %d' % (q1 * kk * 8))
        nq_c = q1 - q0
        if nq_c > 64 or nq_c * kk > 4096:
            gates.append('nq=%d 超闸' % nq_c)
        if nfh > 144:
            gates.append('nfh=%d >144' % nfh)
    nbase = 0
    while nbase < n:
        if (nbase * DD * 2) % 32:
            viol.append('x 基址 %d' % (nbase * DD * 2))
        nbase += NB
    return viol, gates, act, sorted(qpads)


# ------------------------------------------------------------ C3：结构校验
def structural(rB, m, kk, n):
    """从输出反推契约：行内 (查询号, 点号) 对、`-1` 只能出现在尾部、点号严格升序。

    这条同时抓「漏写」（`drv.cpp` 的 `777` 会落在点号行里 → 要么越界、要么破坏升序）
    与「32 B 粒度越写」（会破坏邻槽的 `-1` 或升序）。**不用 `777` 当全局哨兵**
    （n>777 时它是合法点号，会假阳 —— 第一版就是这么误报的）。
    """
    t = rB.split()
    E = m * kk
    if len(t) != 2 * E + 1:
        return 'LEN %d != %d' % (len(t), 2 * E + 1)
    head, r0, r1 = t[0], t[1:1 + E], t[1 + E:]
    if head != str(E).encode():
        return 'HEADER %s != %d' % (head, E)
    for q in range(m):
        seen = []
        closed = False
        for j in range(kk):
            a = int(r0[q * kk + j])
            b = int(r1[q * kk + j])
            if (a == -1) != (b == -1):
                return 'q%d 槽%d 半空 (%d,%d)' % (q, j, a, b)
            if a == -1:
                closed = True
                continue
            if closed:
                return 'q%d 槽%d 空洞后又有命中（first-K 连续性）' % (q, j)
            if a != q:
                return 'q%d 槽%d 查询号错 %d' % (q, j, a)
            if not (0 <= b < n):
                return 'q%d 槽%d 点号越界 %d (n=%d)' % (q, j, b, n)
            seen.append(b)
        if seen != sorted(seen):
            return 'q%d 点号非升序（扫描序契约）' % q
        if len(set(seen)) != len(seen):
            return 'q%d 点号重复' % q
    return None


# -------------------------------------------------- C6：用 A 列真值回放 head/mid/tail
def replay(rA, m, kk, n):
    """按 A 列（标量 oracle）的真值回放本臂的槽位分配 ⇒ 真实成本模型的输入。

    本臂对每 (查询, 块)：`h=min((8-c%8)%8, wr)`、`mid=(wr-h)&~7`、`tail=wr-h-mid`；
    标量 op 数 = h+tail（各 1 次 GetValue + 1 次 SetValue），`Gather` 数 = [mid>0]。
    """
    t = rA.split()
    E = m * kk
    r1 = [int(x) for x in t[1 + E:]]
    head = mid = tail = gath = hits = 0
    per_q_hits = []
    nblk = (n + NB - 1) // NB
    bfill = []          # 每条查询「填满 k 所在块号」；永不填满记 nblk-1（早退因此不可能发生）
    for q in range(m):
        js = [v for v in r1[q * kk:(q + 1) * kk] if v != -1]
        per_q_hits.append(len(js))
        hits += len(js)
        blocks = {}
        for j in js:
            blocks.setdefault(j // NB, []).append(j)
        c = 0
        fb = nblk - 1
        for b in sorted(blocks):
            if c >= kk:
                break
            wr = min(len(blocks[b]), kk - c)
            if wr <= 0:
                break
            h = min((8 - (c % 8)) % 8, wr)
            m_ = (wr - h) & ~7
            t_ = wr - h - m_
            head += h
            mid += m_
            tail += t_
            if m_ > 0:
                gath += 1
            c += wr
            if c >= kk:
                fb = b
                break
        bfill.append(fb)
    return dict(head=head, mid=mid, tail=tail, gath=gath, hits=hits,
                nblk=nblk, bfill=bfill, q=max(per_q_hits) if per_q_hits else 0,
                hpq=hits / float(m), sat=sum(1 for v in per_q_hits if v >= kk))


def fingerprint(rep, m, kk, nblk, bn):
    """把「块早退」写成可判定的数 —— 这是 lead 复审揪出的那条 4.8× 浪费的本地证据。

    本臂的块循环是**每核独立**跑 `nbase = 0, NB, ...`，直到本核 `remain == 0`（全部查询都填满 k）
    ⇒ `iter_b(核) = 1 + max_{q∈核} bfill(q)`（bfill = 该查询填满 k 的块号；永不填满 ⇒ `nblk-1`）。

    - `dcc`（`DataCopy(Local,Global,count)` 次数）= 每核 1 次 y 前导 + 每块 1 次 x DMA
      ⇒ `Σ_核 (1 + iter_b)`。**没有早退时它 = act*(1+nblk)**，两者的差就是省下来的块数。
    - `gmsk`（`GatherMask` 次数）= 每个「查询 × 该查询尚未填满的块」一次
      ⇒ `Σ_核 Σ_{q∈核} min(iter_b, bfill(q)+1)`；填满后该查询**连掩码都不算**。
    """
    bfill = rep['bfill']
    dcc = gmsk = 0
    itbs = []
    for bid in range(bn):
        q0, q1 = m * bid // bn, m * (bid + 1) // bn
        if q0 >= q1:
            continue
        itb = min(nblk, 1 + max(bfill[q0:q1]))
        itbs.append(itb)
        dcc += 1 + itb
        gmsk += sum(min(itb, bfill[q] + 1) for q in range(q0, q1))
    return dcc, gmsk, itbs


def main():
    print('=' * 104)
    print('v1850-c3vec 专用门禁（c3 形状 · bn=%d · %d 正例 + 1 负控 × 3 列）' % (BN, len(CASES)))
    print('=' * 104)
    print('  new  %s  md5 %s' % (os.path.relpath(PKG_NEW, ROOT).replace('\\', '/'), md5f(PKG_NEW)))
    print('  par  %s  md5 %s' % (os.path.relpath(PKG_PARE, ROOT).replace('\\', '/'), md5f(PKG_PARE)))
    par = md5f(PKG_PARE)
    assert par == PARENT_MD5, '父包 md5 漂移 %s != %s' % (par, PARENT_MD5)

    # ---- 静态纪律（只审新臂那一段；shim 查不出来、真机会炸/编译不过的几条）----
    src = io.open(PKG_NEW, encoding='utf-8', newline='').read()
    i0 = src.index('// [v1850 · 本包唯一机制变量]')
    i1 = src.index('#endif  // RADIUS_HAVE_VEC', i0)
    blk = src[i0:i1]
    st = []
    if '\r' in src:
        st.append('CR 存在（CRLF=%d）' % src.count('\r\n'))
    for must in ('reinterpret_cast<__gm__ half *>(a.y) + qb8 * DD',
                 'reinterpret_cast<__gm__ half *>(a.x) + nbase * DD',
                 'const int64_t  qb8  = qs0 & ~((int64_t)7);'):
        if must not in src:
            st.append('缺对齐表达式: %s' % must)
    for bad in ('Adds(ix[', 'Adds(ixq[', 'Adds(ix4['):
        if bad in blk:
            st.append('对 uint32 视图调 Adds: %s' % bad)
    if 'Duplicate<int64_t>(' in blk:
        st.append('用了 Duplicate<int64_t>（不支持）')
    if '(float)(' in blk:
        st.append('新臂里有 (float)( 强转（AICore 禁 unsigned↔浮点）')
    if 'Gather(o1i[' not in blk:
        st.append('缺批量 Gather 落点')
    if os.path.getsize(PKG_NEW) >= 390 * 1024:
        st.append('源 >= 390 KB')
    print('  静态纪律：%s' % ('OK（0 项）' if not st else 'FAIL: ' + '; '.join(st)))

    exA = compose(PKG_NEW, False, 'A')
    exB = compose(PKG_NEW, True, 'B')
    exP = compose(PKG_PARE, True, 'P')

    bad = 0
    trap = 0
    print('')
    print('  %-26s %-5s %-5s %-5s %-13s %-6s %s'
          % ('用例', 'C1', 'C2', 'C3', 'C4 dcc/gmsk', 'C5', '分配'))
    print('  ' + '-' * 100)
    rows = []
    for (name, n, m, kk, r, dt, ign, same, half, bn) in CASES + [NEG]:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, DD, kk, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, tailhit=(name in TAILHIT))
        rA, eA = run(exA, c, name + '.A', bn)
        rB, eB = run(exB, c, name + '.B', bn)
        rP, eP = run(exP, c, name + '.P', bn)
        if rA is None or rB is None or rP is None:
            print('  %-26s 运行失败 A=%s B=%s P=%s' % (name, eA[:40], eB[:40], eP[:40]))
            bad += 1
            continue
        c1 = (rB == rA)
        c2 = (rB == rP)
        # C3：结构 + 越界哨兵
        why3 = structural(rB, m, kk, n)
        toks = rB.split()
        if PAD_SENTINEL.encode() in toks:
            why3 = why3 or '越界哨兵 %s 残留' % PAD_SENTINEL
        if any('CANARY' in e for e in (eA, eB, eP)):
            why3 = why3 or 'CANARY 越界写'
        c3 = (why3 is None)
        if not c3:
            trap += 1
        # C4：桩计数
        sA, sB, sP = parse_stat(eA), parse_stat(eB), parse_stat(eP)
        viol, gates, act, qpads = align_audit(m, bn, kk, n)
        nblk = (n + NB - 1) // NB
        sum_nq = sum(m * (i + 1) // bn - m * i // bn for i in range(bn))
        rep = replay(rA, m, kk, n) if not name.startswith('negctl') else None
        if name.startswith('negctl'):
            c4 = (sB.get('dcCalls', -1) == sP.get('dcCalls', -2))       # 负控：都 decline
            c5 = (viol == []) and (len(gates) > 0)   # 负控只有一条 C5 判据：闸门确实会关（gates 非空）
            c4n = 'decline ok (dcc=%d)' % sB.get('dcCalls', -1)
        else:
            # 新臂指纹（含早退）：dcc/gmsk 都按「每核块迭代次数 iter_b」精确预测，
            #   见 `fingerprint()`。没有早退时 dcc = act*(1+nblk)、gmsk = Σnq*nblk；
            #   退回父路 (RadiusGridScan) 则 dcc = act*块数（无 y 前导），恰好差 act。
            exp_dcc, exp_gmsk, itbs = fingerprint(rep, m, kk, nblk, bn)
            c4 = (sB.get('dcCalls', -1) == exp_dcc) and (sB.get('gmsk', -1) == exp_gmsk) \
                and (sum_nq == m)
            c4n = '%d/%d<%d>' % (sB.get('dcCalls', -1), sB.get('gmsk', -1), exp_dcc)
            c5 = (viol == [])
        if not (c1 and c2 and c3 and c4 and c5):
            bad += 1
        if rep:
            rows.append((name, n, m, bn, rep, sA, sB, sP, qpads))
            alloc = 'h=%d mid=%d t=%d G=%d' % (rep['head'], rep['mid'], rep['tail'], rep['gath'])
        else:
            alloc = '-'
        print('  %-26s %-5s %-5s %-5s %-13s %-6s %s'
              % (name, c1, c2, c3, c4n,
                 'OK' if c5 else (viol[0] if viol else gates[0]), alloc))
        if not (c1 and c2 and c3 and c4 and c5):
            print('       ✗ c1=%s c2=%s c3=%s c4=%s c5=%s | act=%d nblk=%d sum_nq=%d exp_dcc=%d '
                  'exp_gmsk=%d | B: dcc=%d gmsk=%d dc=%d | P: dcc=%d dc=%d | qpads=%s viol=%s'
                  % (c1, c2, c3, c4, c5, act, nblk, sum_nq,
                     (fingerprint(rep, m, kk, nblk, bn)[0] if rep else act * (1 + nblk)),
                     (fingerprint(rep, m, kk, nblk, bn)[1] if rep else sum_nq * nblk),
                     sB.get('dcCalls', -1), sB.get('gmsk', -1), sB.get('dc', -1),
                     sP.get('dcCalls', -1), sP.get('dc', -1), qpads, viol[:2]))

    # ---------------- C6 报告：真实分配 vs 基线模型 ----------------
    print('')
    print('  C6 真实槽位分配（用 A 列 oracle 回放；basline = 27.8 cycle/槽）')
    print('  %-26s %-5s %-4s %-6s %-6s %-6s %-5s %-6s %-6s %-6s %-7s %s'
          % ('用例', 'nq', 'blk', '命中/q', 'head/q', 'mid/q', 'tail/q', 'Gather', '标量op/q', 'sat',
             '块迭代', 'vs 基线'))
    for (name, n, m, bn, rep, sA, sB, sP, qpads) in rows:
        nq = sum(m * (i + 1) // bn - m * i // bn for i in range(bn)) // max(
            sum(1 for i in range(bn) if m * (i + 1) // bn > m * i // bn), 1)
        f = float(m)
        # 本臂每查询的标量 op 数（head+tail 各 1 Get + 1 Set ⇒ 记 2 次标量访问）
        sc = 2.0 * (rep['head'] + rep['tail']) / f
        # 基线：每槽 1 次标量取下标（GetValue）+ 1 次标量写回（SetValue）
        base = 2.0 * rep['hits'] / f
        itbs = fingerprint(rep, m, kk, rep['nblk'], bn)[2]
        itb = (sum(itbs) / float(len(itbs))) if itbs else 0.0
        print('  %-26s %-5d %-4d %-6.1f %-6.2f %-6.2f %-5.2f %-6.2f %-6.2f %-6d %-7s %.2fx'
              % (name, nq, rep['nblk'], rep['hpq'], rep['head'] / f, rep['mid'] / f,
                 rep['tail'] / f, rep['gath'] / f, sc, rep['sat'],
                 '%.2f/%d' % (itb, rep['nblk']),
                 (base / sc) if sc > 0 else float('inf')))
    print('')
    print('  （sc = 本臂标量访问/查询；base = 基线标量访问/查询；末列 = base/sc，>1 才赚）')
    print('  （块迭代 = 每核实际跑的点块数均值/总块数 —— 早退生效时它 ≪ 总块数；'
          '填满 k 后不再算掩码）')
    print('')
    print('  trap(C3) 触发数 = %d，静态纪律项 = %d' % (trap, len(st)))
    print('RESULT: %s   (%d 个用例不过 / 共 %d)'
          % ('PASS' if (bad == 0 and trap == 0 and not st) else 'FAIL', bad, len(CASES) + 1))
    return 0 if (bad == 0 and trap == 0 and not st) else 1


sys.exit(main())
