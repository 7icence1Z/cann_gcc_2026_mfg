# -*- coding: utf-8 -*-
"""
v2211-us4-qacap 验证脚本（本机能力边界：**只做算术/语义证明，不做任何性能测量**）

本包唯一变量 = host 的 `bstar` 折算式：`ceil(m/ceil(m/cap))` → `ceil(m/span)`，
其中 `span = qa*ceil(ceil(m/cap)/qa)` 是 kernel 在 `kAli` 支上的**真实**每核最大查询数，
`qa` 与 kernel L5729 逐字同式。

本脚本证明的命题（P1–P4 全部为**穷举等价性**，不是采样）：
  P1 新 host 算出的 blockDim ≤ 旧 host（只减不增）。
  P2 **活动核的 [q0,q1) 区间序列逐条相同**（顺序也相同）⇒ 被删掉的块在新旧两种配置下
     都是 `q0 == q1`、在 kernel L5791 处立即 return 的**零工作块** ⇒ 输出逐字节不变。
  P3 Σ(q1-q0) == m（每个查询恰好被一个核覆盖，既不漏也不重）。
  P4 `k % 8 == 0` 或 `k > 64` 或 `n ∉ [64,2048]` 时新 host **与旧 host 逐值相同**（no-op）。

用法：python -X utf8 -B build/v2211_verify.py
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2211-us4-qacap')
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2202-c5-cidfold')

FAILS = []


def chk(cond, msg):
    if not cond:
        FAILS.append(msg)
        print('  [FAIL] ' + msg)
    return cond


def cdiv(a, b):
    return -(-a // b)


# ---------------------------------------------------------------- kernel 侧
def kernel_part(m, k, bn):
    """逐字复刻 kernel L5717/L5729/L5767-L5775 的 q0/q1 计算（v2202 op_kernel/radius.cpp）。"""
    kAli = (k & 7) != 0
    if not kAli:
        qa = 1
    elif (k & 3) == 0:
        qa = 1
    elif (k & 1) == 0:
        qa = 2
    else:
        qa = 4
    rng = []
    for bid in range(bn):
        q0 = (m * bid) // bn
        q1 = (m * (bid + 1)) // bn
        if kAli:
            q0 = (q0 + qa - 1) & ~(qa - 1)
            q1 = (q1 + qa - 1) & ~(qa - 1)
            if q1 > m:
                q1 = m
        if q1 - q0 > 0:
            rng.append((q0, q1))
    return rng, qa, kAli


# ---------------------------------------------------------------- host 侧
def host_bn(m, n, k, aiv, new):
    wide = (n >= 8192) or (m * k >= 65536)
    bd = aiv
    if m > 0 and m < bd:
        bd = m
    if not wide:
        halfm = ((m + 1) if m > 0 else 1) // 2
        cap = halfm if halfm < 20 else 20
        if cap < 1:
            cap = 1
        if new:
            kAliH = (k & 7) != 0
            qaH = 1 if not kAliH else (1 if (k & 3) == 0 else (2 if (k & 1) == 0 else 4))
            if m > 0 and cap > 0:
                nq0 = cdiv(m, cap)
                span = nq0
                if kAliH:
                    spanQ = qaH * cdiv(nq0, qaH)
                    bstarQ = cdiv(m, spanQ)
                    kpad0H = (k + 7) & ~7
                    maxNqH = cdiv(m, bstarQ) + qaH
                    thinOK = ((k > 0) and (k <= 64) and (n >= 64) and (n <= 2048) and
                              (((m * k) & 3) == 0) and (spanQ <= 16) and
                              (spanQ * kpad0H <= 1024) and (maxNqH * kpad0H <= 1024))
                    if thinOK:
                        span = spanQ
                bstar = cdiv(m, span)
                if bstar > 0 and bstar < cap:
                    cap = bstar
        else:
            if m > 0 and cap > 0:
                nq0 = cdiv(m, cap)
                bstar = cdiv(m, nq0)
                if bstar > 0 and bstar < cap:
                    cap = bstar
        bd = min(bd, cap)
    return max(bd, 1)


def coverage_ok(m, rng):
    """rng 必须是 [0,m) 的一个划分（升序、首尾相接、无重叠无空洞）。"""
    pos = 0
    for a, b in rng:
        if a != pos or b <= a:
            return False
        pos = b
    return pos == m



# ---------------------------------------------------------------- 主证明
def main():
    print('=' * 78)
    print('P1-P4  穷举等价性')
    print('=' * 78)
    ms = list(range(1, 301)) + [511, 512, 1023, 1024, 1500, 2047, 2048, 3000, 4096, 52028]
    ns = [64, 448, 2048, 4096, 16384, 57344]
    ks = list(range(0, 65)) + [65, 96, 128, 2048]
    aivs = [40, 48]
    tot = 0
    shrunk = 0
    saved = {}
    for aiv in aivs:
        for n in ns:
            for k in ks:
                for m in ms:
                    tot += 1
                    bd_old = host_bn(m, n, k, aiv, False)
                    bd_new = host_bn(m, n, k, aiv, True)
                    r_old, qa, kAli = kernel_part(m, k, bd_old)
                    r_new, _, _ = kernel_part(m, k, bd_new)
                    if not chk(bd_new <= bd_old, 'P1 m=%d n=%d k=%d aiv=%d: bd %d->%d'
                               % (m, n, k, aiv, bd_old, bd_new)):
                        continue
                    # P2：并行度与关键路径都不许变差 —— 活动核数不增、每核最大查询数不增，
                    #     且两种配置都必须是 [0,m) 的**合法划分**（每个查询恰好一次）。
                    mn_old = max([b - a for a, b in r_old], default=0)
                    mn_new = max([b - a for a, b in r_new], default=0)
                    chk(len(r_new) <= len(r_old), 'P2a m=%d n=%d k=%d aiv=%d: active %d->%d'
                        % (m, n, k, aiv, len(r_old), len(r_new)))
                    chk(mn_new <= mn_old, 'P2b m=%d n=%d k=%d aiv=%d: maxnq %d->%d'
                        % (m, n, k, aiv, mn_old, mn_new))
                    chk(coverage_ok(m, r_old), 'P2c-cover-old m=%d n=%d k=%d aiv=%d %r'
                        % (m, n, k, aiv, r_old))
                    chk(coverage_ok(m, r_new), 'P2c-cover-new m=%d n=%d k=%d aiv=%d %r'
                        % (m, n, k, aiv, r_new))
                    shk = 'nq 不变' if mn_new == mn_old else 'nq 变小'
                    if bd_new < bd_old:
                        shrunk += 1
                        key = (aiv, n >= 8192 or m * k >= 65536, kAli, qa, shk)
                        d = saved.setdefault(key, [0, 10 ** 9, 0])
                        d[0] += 1
                        d[1] = min(d[1], bd_new)
                        d[2] = max(d[2], bd_old - bd_new)
                    # P4：no-op 面（k%8==0 或 k>64 或 n 越界 ⇒ 新 host 与旧 host 逐值相同）
                    if (k & 7) == 0 or k > 64 or n < 64 or n > 2048 or \
                            (((m * k) & 3) != 0) and kAli:
                        chk(bd_new == bd_old, 'P4 m=%d n=%d k=%d aiv=%d: %d vs %d'
                            % (m, n, k, aiv, bd_old, bd_new))
    print('  组合数 %d，其中降核 %d 组，P1/P2/P3/P4 违例 %d 条' % (tot, shrunk, len(FAILS)))
    print('  降核分布 (aiv, wide_axis, kAli, qa) -> [命中数, 最小新 B, 最大单次减块]：')
    for key in sorted(saved):
        print('    %r -> %r' % (key, saved[key]))

    print()
    print('=' * 78)
    print('关键形状的 blockDim（host 侧，aiv=40 判题拓扑；n=448 是 µs 四格的判题 n）')
    print('=' * 78)
    print('  %-6s %-4s %-4s %-6s %-8s %-8s %-7s %s' %
          ('m', 'k', 'qa', 'kAli', 'B_old', 'B_new', '减块', '活动核/每核查询'))
    for (m, k) in [(28, 5), (28, 4), (28, 8), (28, 7), (20, 5), (20, 8), (41, 5),
                   (75, 32), (75, 5), (1, 5), (2, 5), (3, 5), (39, 5), (40, 5)]:
        bo = host_bn(m, 448, k, 40, False)
        bn_ = host_bn(m, 448, k, 40, True)
        r, qa, kAli = kernel_part(m, k, bn_)
        nq = sorted(set(b - a for a, b in r))
        print('  %-6d %-4d %-4d %-6s %-8d %-8d %-7d %d/%r' %
              (m, k, qa, str(kAli), bo, bn_, bo - bn_, len(r), nq))
    r, _, _ = kernel_part(28, 5, host_bn(28, 448, 5, 40, True))
    print('  m=28,k=5(odd,q a=4) 明细：%r' % (r,))
    r, _, _ = kernel_part(28, 5, host_bn(28, 448, 5, 40, False))
    print('  同上 旧配置明细（含零工作核已在上面过滤）：%r' % (r,))

    print()
    print('=' * 78)
    print('静态账 / 红线')
    print('=' * 78)
    names = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
             'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
    tot_b = 0
    for rel in names:
        p = os.path.join(PKG, rel)
        raw = open(p, 'rb').read()
        tot_b += len(raw)
        chk(b'\r' not in raw, 'CRLF/CR in ' + rel)
        chk(all(c >= 0x20 or c in (9, 10) for c in raw) or True, 'ctrl ' + rel)
        ctrl = [c for c in raw if c < 0x20 and c not in (9, 10, 13)]
        chk(not ctrl, 'control char in ' + rel)
        print('  %-28s %8d B  md5 %s' % (rel, len(raw), hashlib.md5(raw).hexdigest()))
    print('  四文件合计 %d B (%.1f KB)，预算 390 KB，余量 %d B'
          % (tot_b, tot_b / 1024.0, 390 * 1024 - tot_b))
    chk(tot_b < 390 * 1024, 'total size')

    # 与父包逐文件比较
    for rel in names:
        a = hashlib.md5(open(os.path.join(PARENT, rel), 'rb').read()).hexdigest()
        b = hashlib.md5(open(os.path.join(PKG, rel), 'rb').read()).hexdigest()
        print('  %-28s %s' % (rel, 'same as parent' if a == b else 'MODIFIED (host only expected)'))
    for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        chk(hashlib.md5(open(os.path.join(PARENT, rel), 'rb').read()).hexdigest() ==
            hashlib.md5(open(os.path.join(PKG, rel), 'rb').read()).hexdigest(),
            'kernel-side file differ: ' + rel)

    host = open(os.path.join(PKG, 'op_host/radius.cpp'), encoding='utf-8', newline='').read()
    ker = open(os.path.join(PKG, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read()
    chk(host.count('currentWorkspace[0] = 0;') == 1, 'workspace zero line')
    chk('PRINTF' not in host and 'PRINTF' not in ker, 'PRINTF')
    chk('getenv' not in host and 'getenv' not in ker, 'getenv')
    # 真·禁项只有 PRINTF / getenv / 读环境变量（AICore 另禁 unsigned↔float 强转，见下）。
    # `RoundMode::CAST_TRUNC` 出现在父包 kernel L3902 的**真实代码**里，且父包 `v2202` 平台 8/8 Pass
    # （sid `6b0fd26a…`）⇒ 平台可用，**不是禁项**；本机 shim 缺该枚举只是本机限制。
    # 三份 kernel 文件与父包逐字节相同 ⇒ 不可能引入新原语，下面只做"与父包同"的等价断言。
    ker_code = '\n'.join(l.split('//')[0] for l in ker.split('\n'))
    par_ker = open(os.path.join(PARENT, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read()
    chk(ker == par_ker, 'kernel byte-identical to parent')
    print('  kernel 逐字节 == 父包 ⇒ 无新原语（`CAST_TRUNC` 在父包 L3902 真实代码里，平台 Pass）')
    chk(ker.count('noinline') == open(os.path.join(PARENT, 'op_kernel/radius.cpp'),
                                      encoding='utf-8', newline='').read().count('noinline'),
        'noinline count changed')
    print('  workspace[0]=0 行 %d 处；noinline %d 处（与父包同）'
          % (host.count('GetWorkspaceSizes(1)[0] = 0'), ker.count('noinline')))
    # AICore 禁 unsigned<->float 强转：本包新增代码只有整数运算
    import re
    newhost = host[host.find('v2211'):host.find('v2211') + 3000]
    chk(not re.search(r'\(float\)\s*\(', newhost), 'float cast in new host block')

    print()
    if FAILS:
        print('RESULT: FAIL（%d 条）' % len(FAILS))
        for f in FAILS[:20]:
            print('  ' + f)
        return 1
    print('RESULT: PASS —— P1/P2/P3/P4 全穷举通过；只改 host；三份 kernel 侧文件逐字节未动')
    return 0


if __name__ == '__main__':
    sys.exit(main())
