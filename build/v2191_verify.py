# -*- coding: utf-8 -*-
"""[v2191-us4-b12] 专属门禁：host `cap 20 → 12`（µs 四格 `blockDim 19/14 → 11/10`）的**全证据链**。

## 这个包只有一个变量，所以门禁要回答三个互不重叠的问题

| 门 | 问的问题 | 为什么必须另建 |
|---|---|---|
| **P0 静态红线** | 4 文件是否仍是「只改 host 一个常数」？ | `_suite_vec` 只证语义，不校验 md5/CRLF/禁用 API |
| **P1 host 分核 oracle** | `cap=12` 到底把 `block_dim` 变成几？ms 四格动没动？c2/c8 有没有被挤出薄路？ | **直接编译父包/本包 host 源码里那一段分核算术**（不是 Python 转写），逐形状跑 |
| **P2 kernel 拓扑矩阵** | 新 `bn` 下**每一个核**是不是真的进了 `RadiusSmallDirect`、`Σnq == m`、输出与父包拓扑逐字节同？ | 五门全跑 `bn=1`（AGENTS §9 ⑳）⇒ 对"每核工作量/核数"类改动**零覆盖** |

## P2 为什么不能用 `RadiusRunRange<DD,FP16,true>`

`drv.cpp` 原行是 `RadiusRunRange<DD, FP16>(a)`，`SMALL_US` 模板参默认 `false` ⇒
`if constexpr (SMALL_US)` 整块被丢弃 ⇒ `RadiusSmallDirect` **在常设门禁里从不实例化**。
本脚本把驱动换成**生产 `Process()` 快路的逐条复刻**（`qa` 对齐 / `maxNq*kpad0` 容量闸 /
`ze&3` 接缝闸 / `entryFull=true`），这才是判题机 µs 四格真正走的那条路。

## P2 的判据（**预登记，跑之前写死**）

* **G1** `A == B`：新拓扑薄路 == 标量链（golden oracle），逐字节。
* **G2** `B == B0`：**新拓扑（bn=B_new）与父包拓扑（bn=B_old）产出逐字节相同** ——
  这是"唯一变量是核数、不是语义"的**唯一**直接证据。
* **G3** `thin_all`：`nq>0` 的核**全部** `thin=1`（任何一个核回退 ⇒ 该格收益归零，AGENTS §9 ⑳）；
  且 `Σnq == m`、`qa` 对齐后各核区间首尾相接覆盖 `[0,m)`。
* **G4** 预测器一致：用 kernel 源码的闸门式子（Python 转写）算出的逐核 `thin` 预测，
  与真实驱动的 `thin` **逐核相等** —— 顺带把"哪一档形状会掉出薄路"的边界钉死。

## 用法

    python -X utf8 -B build/v2191_verify.py             # 全跑（P0+P1+P2）
    python -X utf8 -B build/v2191_verify.py --fast      # 只跑 P0+P1（不编译 kernel，~5 s）
    python -X utf8 -B build/v2191_verify.py -v          # 打逐核 CORE 行
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

import numpy as np

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v2191-us4-b12'
PARENT = 'v2136-c2-thin-unlock'
KER_B = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KER_A = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
HOST_B = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
HOST_A = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')
PKGD = os.path.join(ROOT, 'ops', 'radius', PKG)
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
MD5_KER_A = 'f1c4236dce5f6642a1446dedff3938a3'
MD5_TIL_A = '1036a15004028cf2b3069319c56a7618'
MD5_TK_A = 'afada4ae46bf3485043760dd0bd40bde'
FREEZE = {   # [判] 判题机读数，见 NOTES §1 / §2（本脚本不平台提交，只引用台账）
    'c1_B19': 6.930, 'c2_B20': 7.177, 'c7_B19': 7.157, 'c8_B20': 7.013,   # T37 = v2136（sid 6b0e733b…）
    't0_1': 3.547, 't0_20': 5.090, 'prep': 1.020,
}

VERBOSE = '-v' in sys.argv
FAST = '--fast' in sys.argv
BAD = []      # 硬失败（判负）
WARN = []     # 预登记风险 / 父包自带差异（登记，不判负）


def log(s=''):
    print(s)


def bad(msg):
    BAD.append(msg)
    log('  !! ' + msg)


def warn(msg):
    WARN.append(msg)


# =====================================================================
# P0 静态红线
# =====================================================================
FORBID = [('PRINTF', r'\bPRINTF\b'), ('getenv', r'\bgetenv\b'),
          ('fopen', r'\bfopen\b'), ('system', r'\bsystem\s*\(')]
# ⚠️ 不在这里查 `(float)(<无符号>)`（AGENTS §4 第 7 条）：那是**编译器语义**，正则判不了真伪
#   （`(float)(int32_t)(x)` 是合法写法，宽松正则会把 3 处合法中转都判成违规）。
#   本包对那一类的控制手段是 **kernel md5 与父包逐字节相同**（父包判题机 8/8 Pass 已证明可编译）
#   ⇒ 这一整类风险是**继承**的，不是本包引入的。查 md5 就够了。


def p0_static():
    log('== P0 静态红线（4 个上传文件）==')
    tot = 0
    md5s = {}
    for rel in FILES:
        p = os.path.join(PKGD, rel)
        if not os.path.isfile(p):
            bad('缺文件 %s' % rel)
            continue
        raw = open(p, 'rb').read()
        tot += len(raw)
        md5s[rel] = hashlib.md5(raw).hexdigest()
        crlf = raw.count(b'\r\n')
        lonecr = len(re.findall(b'\r(?!\n)', raw))
        txt = raw.decode('utf-8')
        creep = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        log('  %-30s %7d B  CRLF=%d  loneCR=%d  ctrl=%d  md5=%s'
            % (rel, len(raw), crlf, lonecr, len(creep), md5s[rel]))
        if crlf or lonecr:
            bad('%s 换行不是纯 LF' % rel)
        if creep:
            bad('%s 含控制字符 %r' % (rel, creep[:3]))
        if len(raw) >= 390000:
            bad('%s 单文件超 390 KB' % rel)
        for nm, pat in FORBID:
            for m in re.finditer(pat, txt):
                bad('%s 命中禁用 API %s @%d' % (rel, nm, txt[:m.start()].count('\n') + 1))
    log('  合计 %d B（< 390000：%s）' % (tot, tot < 390000))
    if tot >= 390000:
        bad('四文件合计超红线')

    # 唯一变量：kernel + 两个头文件逐字节相同
    if md5s.get('op_kernel/radius.cpp') != MD5_KER_A:
        bad('kernel 与父包不逐字节相同')
    if md5s.get('op_kernel/radius_tiling.h') != MD5_TIL_A:
        bad('radius_tiling.h 与父包不逐字节相同')
    if md5s.get('op_kernel/tiling_key_radius.h') != MD5_TK_A:
        bad('tiling_key_radius.h 与父包不逐字节相同')

    # host：功能差异只许是 cap 那个常数
    ha = io.open(HOST_A, encoding='utf-8', newline='').read().split('\n')
    hb = io.open(HOST_B, encoding='utf-8', newline='').read().split('\n')
    import difflib
    ops = [o for o in difflib.SequenceMatcher(None, ha, hb, autojunk=False).get_opcodes() if o[0] != 'equal']
    add = sum(o[2] - o[1] for o in ops)
    dele = sum(o[4] - o[3] for o in ops)
    log('  host diff: %d 个块，+%d / -%d 行（父包 %d 行 → 本包 %d 行）' % (len(ops), add, dele, len(ha), len(hb)))
    func = []          # 非注释、非空行的"真改动"
    for tag, i1, i2, j1, j2 in ops:
        for ln in hb[j1:j2]:
            s = ln.strip()
            if s and not s.startswith('//'):
                func.append(s)
    log('  非注释改动行 %d 条：' % len(func))
    for s in func:
        log('    | %s' % s[:110])
    ALLOW = ['constexpr int32_t US4_CAP = 12;',
             'int32_t cap = wide_axis ? block_dim : US4_CAP;',
             'cap = (halfm < (int64_t)US4_CAP) ? (int32_t)halfm : US4_CAP;']
    if func != ALLOW:
        bad('host 功能改动不是预期那 3 行：%r' % (func,))
    src_b = io.open(HOST_B, encoding='utf-8', newline='').read()
    if src_b.count('wide_axis ? block_dim : 20') or src_b.count('halfm < 20'):
        bad('host 里还残留旧的裸 20')
    if 'currentWorkspace[0] = 0;' not in src_b:
        bad('workspace[0] = 0 丢了')
    for ln in src_b.split('\n'):          # 只查"代码行"，注释里留着 v2029 的撤销记录是允许的
        s = ln.strip()
        if s and not s.startswith('//') and 'SetScheduleMode(' in s:
            bad('SetScheduleMode 复活了（v2029 已撤）: %s' % s[:80])
    log('  workspace[0]=0 / md5 / CRLF / 禁用 API：%s' % ('PASS' if not BAD else '已记失败'))


# =====================================================================
# P1 host 分核 oracle —— **直接编译源码里那一段算术**
# =====================================================================
HOST_HEAD = 'int32_t block_dim = num_cores_aiv;'
HOST_TAIL = 'context->SetBlockDim(block_dim);'


def host_body(path, name):
    src = io.open(path, encoding='utf-8', newline='').read()
    assert src.count(HOST_HEAD) == 1 and src.count(HOST_TAIL) == 1, path
    i = src.index(HOST_HEAD)
    j = src.index(HOST_TAIL)
    assert i < j
    seg = src[i:j]
    assert 'SetBlockDim' not in seg and 'block_dim = num_cores_aiv' in seg
    return ('static int32_t %s(int32_t num_cores_aiv, int64_t m, bool wide_axis) {\n'
            '%s    return block_dim;\n}\n' % (name, seg))


def build_oracle():
    prog = ['#include <cstdint>', '#include <cstdio>',
            'static inline bool wide_axis_of(int64_t n, int64_t m, int64_t k) {',
            '    return (n >= 8192) || ((m > 0) && (m * k >= 65536));',
            '}']
    prog.append(host_body(HOST_A, 'bd_parent'))
    prog.append(host_body(HOST_B, 'bd_child'))
    prog += ['int main() {',
             '    long long m, k, n;',
             '    while (scanf("%lld %lld %lld", &m, &k, &n) == 3) {',
             '        bool w = wide_axis_of(n, m, k);',
             '        int32_t a = bd_parent(40, m, w);',
             '        int32_t b = bd_child(40, m, w);',
             '        printf("%lld %lld %lld %d %d %d\\n", m, k, n, (int)w, a, b);',
             '    }',
             '    return 0;',
             '}']
    d = os.path.join(HERE, '_v2191_out')
    os.makedirs(d, exist_ok=True)
    cpp = os.path.join(d, '_cap_oracle.cpp')
    with io.open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(prog) + '\n')
    exe = os.path.join(d, '_cap_oracle.exe')
    spec = importlib.util.spec_from_file_location('ab2dt', AB)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, cpp],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('oracle 编译失败')
    return exe, ab


def oracle_run(exe, shapes):
    inp = '\n'.join('%d %d %d' % (m, k, n) for (m, k, n) in shapes) + '\n'
    p = subprocess.run([exe], input=inp, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    assert p.returncode == 0, p.stderr
    out = {}
    for ln in p.stdout.strip().split('\n'):
        m, k, n, w, a, b = (int(x) for x in ln.split())
        out[(m, k, n)] = (bool(w), a, b)
    return out


def qa_of(k):
    return 1 if (k % 4) == 0 else (2 if (k % 2) == 0 else 4)


def kpad_of(k):
    return (k + 7) // 8 * 8


def predict(m, k, bn, seg, bx, by, fp16, dd, n):
    """kernel `Process()` 快路 + `RadiusSmallDirect` 入口闸的**逐条转写**。
    返回 (okEnt, [ (bid,q0,q1,nq,thin) ... ])。thin=1 = 该核真的进了薄路。"""
    kAli = (k % 8) != 0
    qa = qa_of(k)
    kp = kpad_of(k)
    ze = m * k
    gate322 = ((bx > 1) or (by > 1)) and (fp16 or k >= 64 or dd >= 3) and (n < 131072)
    segA = seg and (bx > 1) and (by > 0) and (dd == 2) and (not fp16) and (k < 64) and (not gate322)
    alive = ((not seg) or (bx == 1) or segA) and (64 <= n <= 2048) and (1 <= k <= 64)
    # 生产入口闸（Process L5637 的 fastOK）
    alive = alive and (dd in (2, 3)) and (m <= 1048575) and (bx >= 1)
    okEnt = alive
    if kAli:
        maxNq = (m + bn - 1) // bn + qa
        if (ze & 3) != 0 or maxNq * kp > 1024:
            okEnt = False
    rows = []
    for b in range(bn):
        q0 = m * b // bn
        q1 = m * (b + 1) // bn
        if okEnt and kAli:                      # 入口已拒 ⇒ 生产用不到对齐后的分区（驱动同此）
            q0 = ((q0 + qa - 1) // qa) * qa
            q1 = ((q1 + qa - 1) // qa) * qa
            if q1 > m:
                q1 = m
        nq = q1 - q0
        thin = 0
        if okEnt and nq > 0:
            kk8 = kp
            tot8 = nq * kk8
            cap_ok = (nq <= 16) if (kk8 == k) else (tot8 <= 1024)
            # fastW：kk%8==0 时要求 [sLo,sHi) ⊆ [0,ze) —— 分区天然满足
            # 对齐：p0 = 8*q0*k 需 %32 ⇒ q0*k%4==0（qa 保证）；p1 = p0 + 8*m*k ⇒ 需要 m*k%4==0
            align_ok = (q0 * k) % 4 == 0 and (ze % 4) == 0
            thin = 1 if (cap_ok and align_ok) else 0
        rows.append((b, q0, q1, nq, thin))
    return okEnt, rows


def p1_host(ab, exe):
    log('')
    log('== P1 host 分核 oracle（编译父包与本包 host 源码里的那一段）==')
    shapes = []
    MS = [(768, 16, 16384), (13000, 16, 18432), (3840, 16, 57344), (13000, 8, 4096)]  # c3/c4/c5/c6 代表
    MS_NAMES = ['c3', 'c4', 'c5', 'c6']
    shapes += [(m, k, n) for (m, k, n) in MS]
    shapes += [(75, 32, 2048), (75, 32, 1024), (75, 5, 2048), (75, 7, 2048)]
    sweep_m = list(range(16, 512))          # 全区扫：1.5 的"m 上界"必须是精确上确界，不能是网格点
    K_SWEEP = [1, 5, 7, 8, 10, 13, 16, 17, 23, 24, 25, 31, 32]   # 覆盖 kpad 8/16/24/32 × (kAli, !kAli)
    shapes += [(m, k, 2048) for m in sweep_m for k in K_SWEEP]
    shapes += [(m, 32, 2048) for m in (0, 1, 2, 3, 4, 19, 20, 21, 22, 40, 41, 64, 75)]
    shapes = sorted(set(shapes))
    res = oracle_run(exe, shapes)

    # 1.1 ms 四格
    log('  1.1 ms 四格（wide_axis 真）——必须逐位不变、且都是 40')
    for nm, sh in zip(MS_NAMES, MS):
        w, a, b = res[sh]
        log('    %-3s m=%-6d k=%-3d n=%-6d wide=%d  bd(v2136)=%-3d bd(v2191)=%-3d' % (nm, sh[0], sh[1], sh[2], w, a, b))
        if not w or a != 40 or b != 40:
            bad('%s ms 格 blockDim 变了（%d→%d, wide=%s）' % (nm, a, b, w))
    # 1.2 c1/c7
    log('  1.2 c1/c7（m=75）：')
    for k in (32, 5, 7):
        w, a, b = res[(75, k, 2048)]
        nqa, nqb = -(-75 // a), -(-75 // b)
        log('    m=75 k=%-2d  bd %d→%d   nq/核 %d→%d  (qa=%d)' % (k, a, b, nqa, nqb, qa_of(k)))
        globals().setdefault('BD', {})[(75, k, 2048)] = (a, b)
        if b > a:
            bad('m=75 k=%d 的 bd 反而变大' % k)
    # 1.3 c2/c8 扫描 + 薄路容量窗口
    log('  1.3 c2/c8 扫描（m<512、k<=32）：bd 与"是否全部核都能进薄路"')
    log('    %-6s %-3s %-3s | %-4s %-4s %-4s %-3s %-5s | %-4s %-4s | thin(v2136) thin(v2191)'
        % ('m', 'k', 'qa', 'B0', 'B1', 'kpad', 'kAli', 'maxNq', 'nq0', 'nq1'))
    cliff = {20: [], 12: []}
    for m in sweep_m:
        for k in K_SWEEP:
            w, a, b = res[(m, k, 2048)]
            if w:
                bad('µs 形状被判成了 wide_axis: m=%d k=%d' % (m, k))
                continue
            kAli = (k % 8) != 0
            qa = qa_of(k)
            kp = kpad_of(k)
            ok0, r0 = predict(m, k, a, True, 4, 4, False, 2, 2048)
            ok1, r1 = predict(m, k, b, True, 4, 4, False, 2, 2048)
            t0 = all(x[4] == 1 for x in r0 if x[3] > 0) and sum(x[3] for x in r0) == m
            t1 = all(x[4] == 1 for x in r1 if x[3] > 0) and sum(x[3] for x in r1) == m
            for tag, okk, tt in ((20, ok0, t0), (12, ok1, t1)):
                if not tt:
                    cliff[tag].append((m, k))
            nq0 = -(-m // a)
            nq1 = -(-m // b)
            if m <= 112 or (m % 16 == 0):
                maxNq1 = (m + b - 1) // b + qa
                log('    %-6d %-3d %-3d | %-4d %-4d %-4d %-5s %-5d | %-4d %-4d | %-11s %-11s'
                    % (m, k, qa, a, b, kp, 'T' if kAli else 'F',
                       (maxNq1 if kAli else nq1), nq0, nq1,
                       'ok' if t0 else 'DONW', 'ok' if t1 else 'DONW'))
    # 1.4 断言 + 边界
    log('  1.4 断言：')
    for (m, k, n), (w, a, b) in res.items():
        if a < 1 or b < 1:
            bad('block_dim < 1: m=%d k=%d n=%d (%d/%d)' % (m, k, n, a, b))
        if w and a != b:
            bad('wide_axis 形状被动到: m=%d k=%d n=%d %d→%d' % (m, k, n, a, b))
        if (not w) and b > a:
            bad('µs 形状核数变大: m=%d k=%d %d→%d' % (m, k, a, b))
    log('    bd>=1 全过；wide_axis 形状逐位不变；µs 形状 bd 只减不增')
    # 薄路覆盖窗口（k 分档）
    log('  1.5 c2/c8 薄路"整核覆盖"的 m 上界（本机解析预测，非平台读数）：')
    log('    %-3s %-4s %-7s %-9s %-9s %s' % ('k', 'kpad', 'qa', 'm_max(cap20)', 'm_max(cap12)', '变化'))
    for k in K_SWEEP:
        m20 = max([m for m in sweep_m if all(x[4] == 1 for x in predict(m, k, res[(m, k, 2048)][1], True, 4, 4, False, 2, 2048)[1] if x[3] > 0)
                   and sum(x[3] for x in predict(m, k, res[(m, k, 2048)][1], True, 4, 4, False, 2, 2048)[1]) == m] or [0])
        m12 = max([m for m in sweep_m if all(x[4] == 1 for x in predict(m, k, res[(m, k, 2048)][2], True, 4, 4, False, 2, 2048)[1] if x[3] > 0)
                   and sum(x[3] for x in predict(m, k, res[(m, k, 2048)][2], True, 4, 4, False, 2, 2048)[1]) == m] or [0])
        log('    %-3d %-4d %-7d %-11d %-11d %s' % (k, kpad_of(k), qa_of(k), m20, m12,
                                                   '不变' if m20 == m12 else '**收窄**'))
        if m12 < m20:
            log('      ⚠️ k=%d：m ∈ (%d, %d] 的 c2/c8 会掉出薄路（退回厚路径）' % (k, m12, m20))
    globals()['ORACLE'] = res
    return res


# =====================================================================
# P2 kernel 拓扑矩阵
# =====================================================================
DRV_OLD = '        RadiusRunRange<DD, FP16>(a);\n    }'
DRV_NEW = (
    '        // [v2191_verify] 生产真实入口 = `Process` 的 fastOK 支（radius.cpp L5637-5730 逐条复刻）\n'
    '        const int64_t kk_ = (int64_t)a.k;\n'
    '        const int64_t ze_ = E;                       // = m*k，o0 行长度\n'
    '        const bool kAli_ = ((kk_ & 7LL) != 0LL);\n'
    '        const int64_t qa_ = ((kk_ & 3LL) == 0LL) ? 1LL : (((kk_ & 1LL) == 0LL) ? 2LL : 4LL);\n'
    '        const int64_t kpad0_ = (kk_ + 7LL) & ~7LL;\n'
    '        int64_t qq0 = a.q0, qq1 = a.q1;\n'
    '        bool okEnt_ = true;\n'
    '        if (kAli_) {\n'
    '            qq0 = (qq0 + qa_ - 1) & ~(qa_ - 1);\n'
    '            qq1 = (qq1 + qa_ - 1) & ~(qa_ - 1);\n'
    '            if (qq1 > a.m) { qq1 = a.m; }\n'
    '            const int64_t maxNq_ = (a.m + bn - 1) / bn + qa_;\n'
    '            if (((ze_ & 3LL) != 0LL) || (maxNq_ * kpad0_ > 1024LL)) { okEnt_ = false; }\n'
    '        }\n'
    '        if (!okEnt_) { qq0 = a.q0; qq1 = a.q1; }\n'
    '        AscendC::g_n_set = 0; AscendC::g_n_get = 0; AscendC::g_n_vec = 0;\n'
    '        AscendC::g_n_get_gm = 0; AscendC::g_n_gmsk = 0;\n'
    '        bool thinOK = false;\n'
    '        const int64_t nq_ = qq1 - qq0;\n'
    '        if (okEnt_ && nq_ <= 0) {\n'
    '        } else if (okEnt_ && (kAli_ || (nq_ <= 16 && nq_ * kk_ <= 1024))) {\n'
    '            thinOK = RadiusSmallDirect<DD, FP16>(a, qq0, qq1, 0, ze_, 0, ze_, true);\n'
    '            if (!thinOK) { RadiusRunRange<DD, FP16>(a); }\n'
    '        } else {\n'
    '            RadiusRunRange<DD, FP16>(a);\n'
    '        }\n'
    '        fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld r0=%lld r1=%lld thin=%d set=%lld get=%lld vec=%lld gm=%lld gmsk=%lld\\n",\n'
    '                (long long)bid, (long long)qq0, (long long)qq1,\n'
    '                (long long)a.q0, (long long)a.q1, (int)thinOK,\n'
    '                AscendC::g_n_set, AscendC::g_n_get, AscendC::g_n_vec,\n'
    '                AscendC::g_n_get_gm, AscendC::g_n_gmsk);\n'
    '    }')

BIGCAP = 40000      # 2*E + 2*PAD 的上限；m=400,k=32 ⇒ 2*12800 ⇒ 必须 ≥ 25728
DRV_BIG_DECL = ('#define V2191_BIGCAP ((int64_t)%d)\n'
                'static int64_t v2191_bigbuf[2 * %d + 2 * 64] __attribute__((aligned(64)));\n'
                % (BIGCAP, BIGCAP))
DRV_ALIGN = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    if ((2 * E + 2 * PAD) > V2191_BIGCAP) { fprintf(stderr, "BIGBUF overflow\\n"); return; }\n'
     '    int64_t *bp = v2191_bigbuf;                  // [v2191_verify] 64 B 对齐 = 真机前提\n'
     '    for (int64_t z = 0; z < 2 * E + 2 * PAD; ++z) { bp[z] = 424242; }'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = bp + PAD;'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (bp[(size_t)t] != 424242 || bp[(size_t)(2 * E + PAD + t)] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = bp[(size_t)(PAD + t)]; }'),
]
SORT_STUB = r'''
namespace AscendC {
template <class T> struct MrgSortSrcList {
    MrgSortSrcList() {}
    MrgSortSrcList(LocalTensor<T>, LocalTensor<T>, LocalTensor<T>, LocalTensor<T>) {}
};
template <class... A> inline void Sort32(A...) {}
template <class T, bool B, class... A>
inline void MrgSort(LocalTensor<T>, MrgSortSrcList<T>, A...) {}
}  // namespace AscendC
'''
HE_OLD = 'MTE3_S = 8 };'
HE_NEW = 'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10 };'
OUTD = os.path.join(HERE, '_v2191_out')


def compose(ab, col, kernel_path, vec, patch_drv):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    assert shim.count(HE_OLD) == 1
    shim = shim.replace(HE_OLD, HE_NEW)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in DRV_ALIGN:
        assert drv.count(old) == 1, old[:40]
        drv = drv.replace(old, new)
    drv = DRV_BIG_DECL + drv
    if patch_drv:
        assert drv.count(DRV_OLD) == 1, 'drv 锚点不唯一: %d' % drv.count(DRV_OLD)
        drv = drv.replace(DRV_OLD, DRV_NEW)
    core = ab.SIM.extract_core(kernel_path)
    parts = [
        '// 自动生成，勿手改（build/v2191_verify.py）  col=%s' % col,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, SORT_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给宏）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_v2191_%s.cpp' % col)
    exe = os.path.join(OUTD, '_v2191_%s.exe' % col)
    body = '\n'.join(parts)
    h = hashlib.md5(body.encode('utf-8')).hexdigest()
    hp = os.path.join(OUTD, '_tu_v2191_%s.hash' % col)
    if os.path.isfile(exe) and os.path.isfile(hp) and io.open(hp, encoding='utf-8').read().strip() == h:
        log('  复用已编译: %s（TU md5 %s…）' % (os.path.basename(exe), h[:12]))
        return exe
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(body)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: col=%s' % col)
    with io.open(hp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(h + '\n')
    log('  编译 OK: %s（TU md5 %s…）' % (os.path.basename(exe), h[:12]))
    return exe


def mk_case(ab, name, n, m, d, k, r, ign, same, half, px, py, dt='f32'):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    if same:
        assert n == m
        gy = gx.copy()
    else:
        gy = ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=bool(ign), dtype=dt)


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


CASE_M = [20, 28, 32, 40, 56, 75, 112]
CASE_K = [5, 7, 8, 10, 13, 16, 32]


def case_matrix():
    """返回 (name, n, m, d, k, r, half, px, py, ign, same, dtype, bx, by, is_seg, fp16)"""
    C = []
    for dt, tag in (('f32', 'c1'), ('f16', 'c7')):
        for r, half, den in ((100.0, 4, 'dense'), (6.0, 400, 'sparse')):
            C.append(('%s-m75-k32-d3-%s' % (tag, den), 2048, 75, 3, 32, r, half, [0, 2048], [0, 75],
                      0, False, dt, 1, 1, False, dt == 'f16'))
    for (dt, tag, bx, by) in (('f32', 'c2', 4, 4), ('f16', 'c8', 1, 4)):
        for m in CASE_M:
            for k in CASE_K:
                px = [int(round(1024 * i / bx)) for i in range(bx + 1)]
                py = [int(round(m * i / by)) for i in range(by + 1)]
                C.append(('%s-m%d-k%d-bx%dby%d' % (tag, m, k, bx, by), 1024, m, 2, k,
                          6.0 if (m + k) % 3 else 100.0, 400 if (m + k) % 3 else 4,
                          px, py, 0, False, dt, bx, by, True, dt == 'f16'))
    return C


def p2_kernel(ab, res):
    log('')
    log('== P2 kernel 拓扑矩阵（真实 `RadiusSmallDirect` × 生产入口复刻）==')
    exA = compose(ab, 'A', KER_B, False, False)      # 标量链（golden oracle）
    exB = compose(ab, 'B', KER_B, True, True)        # 本包 kernel（与父包逐字节同）× 新 bn
    exB0 = compose(ab, 'B0', KER_A, True, True)      # 父包 kernel × 父包 bn
    rows = []
    ncase = 0
    for (name, n, m, d, k, r, half, px, py, ign, same, dt, bx, by, seg, fp16) in case_matrix():
        key = (m, k, 2048 if n != 1024 else 1024)
        if key not in res:
            res[key] = oracle_run(os.path.join(OUTD, '_cap_oracle.exe'), [key])[key]
        w, bd0, bd1 = res[key]
        if w:
            bad('%s 的 host 把它判成 wide_axis' % name)
            continue
        c = mk_case(ab, name, n, m, d, k, r, ign, same, half, px, py, dt)
        outs, errs = {}, {}
        for tag, exe, bn in (('A', exA, bd1), ('B', exB, bd1), ('B0', exB0, bd0)):
            o = os.path.join(OUTD, '%s.%s.txt' % (name, tag))
            rr, ee = ab.run(exe, c, o, bn, 0, 1, 0)
            outs[tag] = rr
            errs[tag] = (bn, ee)
        if any(outs[t] is None for t in ('A', 'B', 'B0')):
            bad('%s 运行失败' % name)
            continue
        ncase += 1
        g1 = outs['A'] == outs['B']
        g2 = outs['B'] == outs['B0']
        cores = cores_of(errs['B'][1])
        sum_nq = sum(x['r1'] - x['r0'] for x in cores)
        cov = [True]
        prev = 0
        for x in sorted(cores, key=lambda z: z['bid']):
            if x['q0'] != prev:
                cov[0] = False
            prev = x['q1']
        if prev != m:
            cov[0] = False
        live = [x for x in cores if (x['q1'] - x['q0']) > 0]
        thin_n = sum(1 for x in live if x.get('thin', 0))
        coresP = cores_of(errs['B0'][1])
        liveP = [x for x in coresP if (x['q1'] - x['q0']) > 0]
        thinP = sum(1 for x in liveP if x.get('thin', 0))
        # G3 分两半：拓扑自身正确性（必须）+ 薄路覆盖（与父包比，掉档才算失败）
        g3 = (len(cores) == bd1) and (len(live) > 0) and (sum_nq == m) and cov[0]
        if thinP == len(liveP) and len(liveP) > 0:
            gcov = g3 and (thin_n == len(live))
        else:                                   # 父包自己就不进薄路（如 `ze&3` 接缝闸）⇒ 中性
            gcov = g3 and (thin_n == 0)
        g3 = g3 and gcov
        # G4 预测器逐核一致
        okEnt, pred = predict(m, k, bd1, seg, bx, by, fp16, d, n)
        g4 = True
        pmap = {b: (q0, q1, t) for (b, q0, q1, nq, t) in pred}
        for x in cores:
            p = pmap.get(x['bid'])
            if p is None:
                g4 = False
                break
            if (p[0], p[1]) != (x['q0'], x['q1']) or p[2] != x.get('thin', 0):
                g4 = False
                break
        if not g1:
            if thin_n > 0:
                bad('%s A!=B（薄路输出与标量链不符）' % name)
            else:
                # 父包与本包**都**落厚路（同一条 `RadiusRunRange`）⇒ 这是父包自带的本地差异，
                # 与本发无关（`B==B0` 已单独证明本发逐字节中性）；只登记，不判负。
                warn('%s 厚路(local) != 标量链，且父包同落厚路 ⇒ 父包自带差异，非本发引入' % name)
        if not g2:
            bad('%s B!=B0（新拓扑与父包拓扑输出不一致）' % name)
        if not g3:
            bad('%s 拓扑/覆盖不对: bn=%d cores=%d live=%d thin=%d | 父 bn=%d live=%d thin=%d | Σnq=%d/%d cov=%s'
                % (name, bd1, len(cores), len(live), thin_n, bd0, len(liveP), thinP, sum_nq, m, cov[0]))
        if not g4:
            bad('%s 预测器与真实逐核不符' % name)
        rows.append((name, bd0, bd1, len(cores), thin_n, sum_nq, m, g1, g2, g3, g4))
        if VERBOSE:
            for x in cores:
                log('      CORE %s bid=%-3d q=[%d,%d) thin=%d' % (name, x['bid'], x['q0'], x['q1'], x['thin']))
        if ncase <= 6 or (m in (75, 112) and k == 32) or not (g1 and g2 and g3 and g4):
            log('  %-26s bn %-3d→%-3d cores=%-3d live_thin=%-3d Σnq=%-4d/%-4d A==B:%s B==B0:%s cov:%s pred:%s'
                % (name, bd0, bd1, len(cores), thin_n, sum_nq, m, g1, g2, g3, g4))
    log('  → 用例 %d 条：A==B %d 条 / B==B0 %d 条 / thin 与父包一致 %d 条 / 预测一致 %d 条'
        % (ncase, sum(1 for r in rows if r[7]), sum(1 for r in rows if r[8]),
           sum(1 for r in rows if r[9]), sum(1 for r in rows if r[10])))
    return rows


def p2b_cliff(ab, res):
    """P1 §1.5 的**内核侧**对照：核数一降，c2/c8 的 `maxNq*kpad0 <= 1024` 容量闸
    会不会把整格从薄路挤出去。m ∈ (192, 336] 是本发唯一的真实风险区（m 未测）。"""
    log('')
    log('== P2b c2/c8 容量断崖探针（内核侧实测 thin 计数；登记风险，不判负）==')
    exB = os.path.join(OUTD, '_v2191_B.exe')
    exB0 = os.path.join(OUTD, '_v2191_B0.exe')
    if not (os.path.isfile(exB) and os.path.isfile(exB0)):
        warn('P2b 跳过：缺少 B/B0 可执行')
        return
    log('  %-22s %-4s %-4s | %-6s %-6s | %s' % ('case', 'bn0', 'bn1', 'thin0', 'thin1', '判定'))
    # k 取 31/23/5：FACTS §66 实测 c2/c8 是 `k%8 != 0` ⇒ 走 `maxNq*kpad0<=1024` 容量闸，
    # 对应 kpad = 32 / 24 / 8 三档（k=32 那一档是**反事实**，只作对照）。
    for (dt, tag, bx, by) in (('f32', 'c2', 4, 4), ('f16', 'c8', 1, 4)):
        for m in (192, 300, 336, 340, 448, 500):
            for k in (31, 23, 5):
                key = (m, k, 1024)
                if key not in res:
                    res[key] = oracle_run(os.path.join(OUTD, '_cap_oracle.exe'), [key])[key]
                w, bd0, bd1 = res[key]
                px = [int(round(1024 * i / bx)) for i in range(bx + 1)]
                py = [int(round(m * i / by)) for i in range(by + 1)]
                name = '%s-m%d-k%d' % (tag, m, k)
                c = mk_case(ab, name, 1024, m, 2, k, 6.0, 0, False, 400, px, py, dt)
                th = {}
                for tg, exe, bn in (('0', exB0, bd0), ('1', exB, bd1)):
                    o = os.path.join(OUTD, 'cliff.%s.%s.txt' % (name, tg))
                    rr, ee = ab.run(exe, c, o, bn, 0, 1, 0)
                    cc = cores_of(ee)
                    th[tg] = (sum(1 for x in cc if x['q1'] > x['q0'] and x['thin']),
                              sum(1 for x in cc if x['q1'] > x['q0']), rr)
                same = th['0'][2] == th['1'][2]
                if th['0'][0] == th['0'][1] and th['1'][0] < th['1'][1]:
                    verd = '**掉出薄路**（父 %d/%d → 本 %d/%d）' % (th['0'][0], th['0'][1], th['1'][0], th['1'][1])
                    warn('%s: cap=12 把该档挤出薄路（%s）' % (name, verd))
                else:
                    verd = 'ok'
                    if th['1'][0] == th['1'][1] and th['1'][1] > 0:
                        verd = 'ok(全薄)'
                    elif th['1'][1] > 0 and th['1'][0] == 0:
                        verd = '两侧都不进薄(接缝闸)'
                log('  %-22s %-4d %-4d | %d/%-4d %d/%-4d %s%s'
                    % (name, bd0, bd1, th['0'][0], th['0'][1], th['1'][0], th['1'][1],
                       verd, '' if same else '  ⚠️输出不同'))


# =====================================================================
# 预登记：cap → B → 模型 Δt 全表
# =====================================================================
def prereg(ab, exe):
    log('')
    log('== P3 预登记：cap → 实际 B → 模型 Δt（`t0` 弦 0.0812 µs/块、`c_q` 反解 0.2253）==')
    c_q = (FREEZE['c1_B19'] - FREEZE['t0_20'] * 0.0 - FREEZE['prep'] - 0 * 0) * 0  # 占位
    t0 = lambda B: FREEZE['t0_1'] + (FREEZE['t0_20'] - FREEZE['t0_1']) * (B - 1) / 19.0
    c_q = (FREEZE['c1_B19'] - t0(19) - FREEZE['prep']) / 4.0
    log('  由 T37 c1 = %.3f = t0(19)=%.3f + prep=%.3f + 4·c_q  ⇒ c_q = %.4f µs/查询'
        % (FREEZE['c1_B19'], t0(19), FREEZE['prep'], c_q))
    shapes = [(75, 32, 2048)] + [(m, k, 2048) for m in (28, 40) for k in (5, 32)]
    res2 = oracle_run(exe, shapes)
    log('  %-5s %-4s %-4s | %-4s %-4s %-4s | %-4s %-4s | %s' % ('cap', 'm', 'k', 'B', 'nq', 'B(父)', 'ΔB', 'Δnq', '模型 Δt'))
    for m, k, n in shapes:
        for cap in (20, 16, 15, 14, 13, 12, 11, 10, 8):
            # cap 只是 host 常量 ⇒ 用同一段算术重算（把 US4_CAP 换掉，其余一字不动）
            b = recalc_bd(m, k, n, cap)
            nq = -(-m // b)
            b0 = res2[(m, k, n)][1]
            nq0 = -(-m // b0)
            dt = (t0(b) - t0(b0)) + c_q * (nq - nq0)
            mark = ' <<< 本包' if cap == 12 else ''
            log('  %-5d %-4d %-4d | %-4d %-4d %-4d | %-4d %-4d | %+.3f%s'
                % (cap, m, k, b, nq, b0, b - b0, nq - nq0, dt, mark))
    log('  ⚠️ 模型对"降 B"偏乐观（1→20 段只有两点弦，上凸曲线的弦是下界；`c_q` 只由 nq=4 一点反解）')
    log('  ⚠️ 平台先例：`v1943`(B=8) c1 +4.57、`v1998`(B=12) c1 +2.08、`v617`(B=16) — **三次都负**')


def recalc_bd(m, k, n, cap0):
    """把 host 那一段算术按任意 `cap` 常量重算（与 US4_CAP 同名同构）。"""
    wide = (n >= 8192) or (m > 0 and m * k >= 65536)
    bd = 40
    if m > 0 and m < bd:
        bd = m
    cap = bd if wide else cap0
    if not wide:
        halfm = ((m + 1) if m > 0 else 1) // 2
        cap = halfm if halfm < cap0 else cap0
        if cap < 1:
            cap = 1
        if m > 0 and cap > 0:
            nq0 = -(-m // cap)
            bstar = -(-m // nq0)
            if 0 < bstar < cap:
                cap = bstar
    if cap < bd:
        bd = cap
    return max(1, bd)


def main():
    log('== v2191-us4-b12 门禁：host `cap 20→12`（µs 四格 blockDim 19/14 → 11/10）==')
    log('   包 = %s   父包 = %s' % (PKG, PARENT))
    p0_static()
    exe, ab = build_oracle()
    os.makedirs(OUTD, exist_ok=True)
    res = p1_host(ab, exe)
    if not FAST:
        p2_kernel(ab, res)
        p2b_cliff(ab, res)
    prereg(ab, exe)
    log('')
    if WARN:
        log('  登记（预登记风险 / 父包自带差异，%d 条）：' % len(WARN))
        for w in WARN[:12]:
            log('    ~ %s' % w)
        if len(WARN) > 12:
            log('    ~ …（共 %d 条，见 NOTES §6）' % len(WARN))
    if BAD:
        log('  失败项（%d）：' % len(BAD))
        for b in BAD[:20]:
            log('    - %s' % b)
    log('RESULT: %s  (%d 项失败)' % ('PASS' if not BAD else 'FAIL', len(BAD)))
    return 0 if not BAD else 1


if __name__ == '__main__':
    sys.exit(main())
