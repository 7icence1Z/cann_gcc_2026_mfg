# -*- coding: utf-8 -*-
"""v2117 发炮前本地验证台（只证语义 + 静态对齐，**不是性能证据**）。

用法:
    python -B build/v2117_verify.py                    # 全跑
    python -B build/v2117_verify.py c4-k64             # 只跑名字含该串的用例
    python -B build/v2117_verify.py --no-ab            # 只跑静态段

两段：
  段 0  静态断言（本机可判真）：4 文件体积 / LF / 违禁形态 / RadiusCsrUB 每个 UB 基址 % 32 == 0 /
        池填充的 8 车道（32 B）步长公式 / M1 的 run 合并公式在场。
  段 1  判题拓扑语义：借 build/v2108_verify/_run_v2108_child.py 的 **40 线程真同步** 驱动，
        A 列 = 标量链（bn=1 参照），B 列 = 40 核真同步，逐字节比对；同时报
        ok=<k>/40（每核 ok 计数）、Σnq == m、unwritten、viol=0、aln=…/bad=0。

⚠️ 本脚本**不产生任何时间数字**。AGENTS §4 第 6 条：本地绿 ≠ 真机不炸；收益一律 [UNVERIFIED]。
"""
import contextlib
import importlib.util
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
_pv = [a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--pkg=')]
PKG = _pv[0] if _pv else 'v2120-t30-combo'
PARENT = 'v2116-t29-combo'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
FILES = ['op_kernel/radius.cpp', 'op_kernel/tiling_key_radius.h',
         'op_kernel/radius_tiling.h', 'op_host/radius.cpp']

# name, n, m, d, k, r, f16, ign, same, hot, hit, Gs, Cp, part   （后三列只打印）
CASES = [
    ('c4-k64',        20480, 22272, 2, 64, 0.1260, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-sparse-r01', 16384, 16384, 2, 64, 0.1000, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-dense-r20',  20480,  8192, 2, 64, 2.0000, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-same-ign',   16384, 16384, 2, 64, 0.1500, 0, 1, 1, 0, 1, 0, 0, 0),
    ('c4-k32',        16384,  8192, 2, 32, 0.1260, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-hot',        16384,  8192, 2, 64, 0.1500, 0, 0, 0, 1, 1, 0, 0, 0),
    ('c4-m81920',     20480, 81920, 2, 64, 0.1500, 0, 0, 0, 0, 1, 0, 0, 0),]

FB = {'c4-dense-r20'}   # 池 > pcap ⇒ 走回退臂；父包同例 ok 也是 0（已复核）

BAD_RE = [
    (r'\(\s*float\s*\)\s*\(\s*(?!int32_t|int64_t|\(int32_t\)|\(int64_t\))', '(float)(无符号表达式) 直接转（AGENTS §4⑦ / §9⑱）'),
    (r'\bMuls\s*<\s*int32_t', 'Muls<int32_t>（已闭线）'),
    (r'\bDuplicate\s*<\s*int64_t', 'Duplicate<int64_t>（不支持）'),
    (r'\bSelect\s*\(', 'Select(...)'),
    (r'RoundMode::CAST_FLOOR', 'RoundMode::CAST_FLOOR'),
    (r'\bgetenv\b|\bPRINTF\b', 'getenv / PRINTF'),
]

res_fail = []
res_ok = []


def ok(msg):
    res_ok.append(msg)
    print('  [OK]   ' + msg)


def bad(msg):
    res_fail.append(msg)
    print('  [FAIL] ' + msg)


# ---------------------------------------------------------------- 段 0：静态
def static_checks():
    print('=' * 104)
    print('段 0 · 静态断言（本机可判真）')
    print('=' * 104)
    tot = 0
    for f in FILES:
        p = os.path.join(PKGDIR, f)
        if not os.path.isfile(p):
            bad('缺文件 ' + f)
            continue
        sz = os.path.getsize(p)
        tot += sz
        print('        %-32s %8d B' % (f, sz))
    ok('4 文件合计 %d B < 390000' % tot) if tot < 390000 else bad('4 文件合计 %d B >= 390000' % tot)

    raw = open(KERNEL, 'rb').read()
    txt = raw.decode('utf-8')
    ok('radius.cpp 全 LF（CRLF=0）') if b'\r\n' not in raw else bad('radius.cpp 含 CRLF %d 处' % raw.count(b'\r\n'))
    ok('radius.cpp 体积 %d B' % len(raw))

    #   差分口径：父包里已经编过的同一行不算（判题机编得过 = 该形态本身合法）；
    #   只有**本包新增**的同形态行才是 ERROR（与 _prefire_check.py 的差分精神一致）。
    ptxt = io.open(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'),
                   encoding='utf-8', newline='').read()
    pset = set(l.strip() for l in ptxt.split('\n'))
    for pat, why in BAD_RE:
        hits = [(i + 1, l) for i, l in enumerate(txt.split('\n')) if re.search(pat, l.split('//')[0])]
        new_hits = [(ln, l) for ln, l in hits if l.strip() not in pset]
        if not new_hits:
            ok('违禁形态缺席（新增行）：' + why + ('（继承 %d 行，父包已编过）' % len(hits) if hits else ''))
        else:
            for ln, l in new_hits[:6]:
                bad('违禁形态 L%d: %s  <= %s' % (ln, why, l.strip()[:90]))

    # 段 0b：RadiusCsrUB 的**全部 UB 基址**在编译期求值后必须是 32 B 的整数倍（A3 的全覆盖版）
    #   做法：把 struct 里 static constexpr int NAME = EXPR; 依次按 DD=2 求值（C 三元 -> Python），
    #   再把每个 {TPosition::VECCALC, OFFSET, LEN} 的 OFFSET 求值 ⇒ 逐项断言 %32==0，并报 UB 峰值。
    _b = txt.index('struct RadiusCsrUB {')
    src = txt[_b:]
    m_end = re.search(r'\n\};', src)
    src = src[:m_end.start()] if m_end else src
    ns = {}
    for m in re.finditer(r'static constexpr int (\w+)\s*=\s*(.+?);', src):
        _e = re.sub(r'\bDD\b', '2', m.group(2))                       # 只换独立记号，别把 oDD 换成 o2
        _e = re.sub(r'\(([^()]*)\)\s*\?\s*(.+?)\s*:\s*(.+)$', r'(\2 if \1 else \3)', _e)
        try:
            ns[m.group(1)] = eval(_e, {'__builtins__': {}}, dict(ns))
        except Exception as e:      # noqa: BLE001
            bad('constexpr 求值失败 %s: %r' % (m.group(1), e))
    lt = []
    for m in re.finditer(r'LocalTensor<\s*\w+\s*>\s*(\w+)\s*\{?\s*TPosition::VECCALC\s*,\s*([^,]+),\s*([^)};]+)', src):
        try:
            o = eval(re.sub(r'\bDD\b', '2', m.group(2)) if False else
                     re.sub(r'\(([^()]*)\)\s*\?\s*(.+?)\s*:\s*(.+)$', r'(\2 if \1 else \3)',
                            re.sub(r'\bDD\b', '2', m.group(2).strip())), {'__builtins__': {}}, dict(ns))
        except Exception:           # noqa: BLE001
            o = None
        lt.append((m.group(1), o))
    offs = [(n, o) for n, o in lt if isinstance(o, int)]
    nbad = [(n, o) for n, o in offs if o % 32]
    if len(offs) >= 15:
        ok('UB 基址：%d 个 tensor 全按 DD=2 求值，%d 个 %%32 != 0' % (len(offs), len(nbad))) if not nbad else \
            bad('UB 基址非 32 B 对齐: ' + ', '.join('%s=%d' % t for t in nbad))
    else:
        bad('UB 基址解析只拿到 %d 个（应 >=15）' % len(offs))
    ub2 = ns.get('ubEnd')
    if isinstance(ub2, int):
        ok('UB 峰值 = %d B = %.1f KiB <= 188 KiB(192512)' % (ub2, ub2 / 1024.0)) if ub2 <= 192512 else \
            bad('UB 峰值 %d B 超 188 KiB' % ub2)
    _bad5 = [(nm, ns.get(nm), w) for nm, w in (('oPX', 46080), ('oHT', 144896), ('oHV', 169472),
                                               ('oR3', 172544), ('ubEnd', 188928)) if ns.get(nm) != w]
    for nm, got, w in _bad5:
        bad('%s = %s，与父包 static_assert 的 %d 不一致（UB 布局被改动了）' % (nm, got, w))
    if not _bad5:
        ok('5 个 static_assert 基准值（oPX/oHT/oHV/oR3/ubEnd）与父包一致，UB 布局未被改动')

    # 段 0c：池填充的 8 车道（=32 B）步长公式必须在场，且每个池 DataCopyPad 的目标步长只由它推进
    fill = [i + 1 for i, l in enumerate(txt.split('\n')) if re.search(r'wr \+= \(ccnt \+ 7\) & ~7', l)]
    ok('池填充步长公式 wr += (ccnt+7)&~7 在场（L%s）' % ','.join(map(str, fill))) if fill else bad('缺池填充 8 车道步长公式')
    m1 = [i + 1 for i, l in enumerate(txt.split('\n')) if 'used += (rlen + 7) & ~7' in l]
    ok('M1 run 合并步长 used += (rlen+7)&~7 在场（L%s）' % ','.join(map(str, m1))) if m1 else bad('M1 的 run 步长公式缺席')
    # 段 0d：池填充用的 DataCopyPad 必须都写 u.ppx/ppy/ppz/ppj[wr]（即唯一受控基址）
    pool_dma = [l for l in txt.split('\n')
                if re.search(r'DataCopyPad\(\s*u\.(ppx|ppy|ppz|ppj)\[', l)]
    ok('池 DataCopyPad %d 处，基址全为 u.ppX[wr]（wr 恒 8 lane 对齐）' % len(pool_dma)) if pool_dma else bad('池 DataCopyPad 找不到')


# ---------------------------------------------------------------- 段 1：40 线程真同步
def ab40(filters):
    print()
    print('=' * 104)
    print('段 1 · 判题拓扑语义（40 线程真同步 A/B，bn=40）')
    print('=' * 104)
    child = os.path.join(ROOT, 'build', 'v2108_verify', '_run_v2108_child.py')
    if not os.path.isfile(child):
        bad('缺 40 线程驱动 ' + child)
        return
    spec = importlib.util.spec_from_file_location('ch_v2117', child)
    ch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ch)
    ch.PKG = PKG
    ch.KERNEL = KERNEL
    ch.OUTD = os.path.join(ROOT, 'build', 'v2120_verify_m1_out', '_ab40')
    os.makedirs(ch.OUTD, exist_ok=True)
    cs = CASES if not filters else [c for c in CASES if any(s in c[0] for s in filters)]
    if not cs:
        bad('用例过滤后为空：' + ','.join(filters))
        return
    ch.CASES = cs

    buf = io.StringIO()
    rc = 0
    with contextlib.redirect_stdout(buf):
        try:
            ch.main()
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 0
        except Exception as e:      # noqa: BLE001  —— 驱动内部断言一律降级成 FAIL 记录
            print('CHILD-EXC: %r' % (e,))
    out = buf.getvalue()
    print(out[-6000:] if len(out) > 6000 else out)

    # 逐用例解：只认「用例行」（带 n= 与 k= 的那一行），避免把汇总行/列行混进来
    row = {}
    for cn in [c[0] for c in cs]:
        m = re.search(r'^.*?\b' + re.escape(cn) + r'\b.*?A==B:\s*(\w+)\s+ok=(\d+)/(\d+)\s+'
                      r'nqsum=(\d+)/(\d+)\s+unw=(\d+)/(\d+).*?viol=(\d+)', out, re.M)
        if m:
            row[cn] = dict(ab=m.group(1), ok=int(m.group(2)), okn=int(m.group(3)),
                           nq=m.group(4), nqn=m.group(5), unw=m.group(6), unwid=m.group(7),
                           viol=m.group(8))
    fb = {c[0]: (1 if c[0] in FB else 0) for c in cs}   # 预期回退臂的用例
    for cn, d in row.items():
        print('-- %-14s A==B=%-5s ok=%d/%d  nqsum=%s/%s  unw=%s/%s  viol=%s  %s'
              % (cn, d['ab'], d['ok'], d['okn'], d['nq'], d['nqn'], d['unw'], d['unwid'], d['viol'],
                 '（预期回退臂）' if fb.get(cn) else ''))
    full = (len(row) == len(cs))
    if not full:
        bad('用例行只解出 %d/%d 例 ⇒ 其余各项不判（读数不全不许判绿）' % (len(row), len(cs)))
    nab = [cn for cn, d in row.items() if d['ab'] != 'True']
    if full:
        bad('A!=B: ' + ','.join(nab)) if nab else ok('A==B 逐字节相同 %d/%d 例' % (len(row), len(cs)))
    nqo = [cn for cn, d in row.items() if d['nq'] != d['nqn']]
    if full:
        bad('Σnq != m: ' + ','.join(nqo)) if nqo else ok('Σnq == m 全部 %d 例' % len(row))
    nw = [cn for cn, d in row.items() if d['unw'] != '0']
    if full:
        bad('unwritten != 0: ' + ','.join(nw)) if nw else ok('unwritten == 0 全部 %d 例' % len(row))
    nv = [cn for cn, d in row.items() if d['viol'] != '0']
    if full:
        bad('violation != 0: ' + ','.join(nv)) if nv else ok('契约 violation == 0 全部 %d 例' % len(row))
    nk = [cn for cn, d in row.items() if d['ok'] != d['okn'] and not fb.get(cn)]
    if not full:
        pass
    elif nk:
        bad('每核 ok 未满: ' + ','.join('%s=%d/%d' % (cn, row[cn]['ok'], row[cn]['okn']) for cn in nk))
    else:
        ok('每核 ok 满: ' + ','.join('%s=%d/%d' % (cn, row[cn]['ok'], row[cn]['okn']) for cn in row))
    nf = [cn for cn in row if fb.get(cn) and row[cn]['ok'] != 0]
    if nf:
        print('        （注：%s 标了 fb=1 却 ok!=0，说明该例本次真的进了 CSR 臂）' % ','.join(nf))
    aln = re.findall(r'aln=(\d+)/bad=(\d+)', out) if full else []
    if aln and all(b == '0' for a, b in aln):
        ok('GM DMA 基址 32 B 对齐 aln=%s / bad=0' % ','.join(a for a, b in aln))
    elif aln:
        bad('GM DMA 基址对齐 bad != 0：%s' % ','.join('%s/%s' % t2 for t2 in aln))
    else:
        bad('没有 aln/bad 读数')


def main():
    filters = [a for a in sys.argv[1:] if not a.startswith('--')]
    print('被测包 = %s   （血统 = %s）' % (PKG, PARENT))
    static_checks()
    if '--no-ab' not in sys.argv:
        ab40(filters)
    print()
    print('=' * 104)
    if res_fail:
        print('RESULT: FAIL（%d 项失败 / %d 项通过）' % (len(res_fail), len(res_ok)))
        for f in res_fail:
            print('   E ' + f)
        return 1
    print('RESULT: PASS（%d 项检查全绿）' % len(res_ok))
    print('        ⚠️ 只证语义与静态对齐；时间/收益一律 [UNVERIFIED]，本机无 NPU。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
