# -*- coding: utf-8 -*-
"""v2172 门禁：`rowB` 32 B 对齐（507015 根因）+ 静态红线 + 全谱回归。

判据分三层：
  L1 解析层：对 k = 1..64 枚举 `rowB`，断言 `tb*4 % 32 == 0`、`rowB*kk8 <= 2048`、`rb8 == rowB`；
             并**必须先证明"修复前必然违规"**（负对照，否则门禁对该 bug 无判别力）。
  L2 静态层：v2172 包内三处 `&= ~7` 必须在；红线计数（4 文件 / <390 KB / CRLF=0 / 禁用 API）。
  L3 回归层：用既有 bench（`build/v2166_verify.py`，PKG 可覆盖）跑 52 形状 A/B 逐字节 + us4 29×2，
             必须 `RESULT: PASS`。

用法：python -X utf8 -B build/v2172_verify.py [--no-regress]
"""
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__)) + os.sep + '..'
ROOT = os.path.abspath(ROOT)
PKG = os.environ.get('PKG', 'v2172-c6-csr-kw-fix')
SRC = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')

PCAP = 4096            # DD==2（c6 档）
LANE = PCAP // 2       # 2048
fails = []


def ck(cond, msg):
    if not cond:
        fails.append(msg)
    return cond


def row_b(kk8):
    """v2157/v2166 原式"""
    rb = LANE // kk8
    if rb < 1:
        rb = 1
    if rb > 64:
        rb = 64
    return rb


def row_b_fix(kk8):
    """v2172 加固后"""
    rb = row_b(kk8)
    if rb >= 8:
        rb &= ~7
    return rb


def l1_analytic():
    kk8s = sorted(set(((k + 7) // 8) * 8 for k in range(1, 65)))
    print('[L1] kk8 全集 = %s' % kk8s)
    bad_old, bad_new, bad_k = [], [], []
    for kk8 in kk8s:
        for f, tag, acc in ((row_b, 'old', bad_old), (row_b_fix, 'new', bad_new)):
            rb = f(kk8)
            # `tb` 是 rowB 的整数倍（main 循环 tb += rowB），只需验证一个周期
            if (rb * 4) % 32 != 0:
                acc.append('%s kk8=%d rowB=%d tb*4=%d' % (tag, kk8, rb, rb * 4))
            if rb * kk8 > 2048:
                fails.append('[L1] %s kk8=%d rowB=%d 溢出 row32/row64(%d>2048)' % (tag, kk8, rb, rb * kk8))
            if ((rb + 7) & ~7) != rb and tag == 'new':
                fails.append('[L1] new kk8=%d rb8 != rowB' % kk8)
        if (row_b(kk8) * 4) % 32 != 0:
            for k in range(1, 65):
                if ((k + 7) // 8) * 8 == kk8:
                    bad_k.append(k)
    print('[L1] 修复前违规 %d 档（kk8）：%s' % (len(bad_old), ' / '.join(bad_old) or '（无）'))
    print('[L1]   ⇒ 覆盖 k = %s（共 %d 个）' % (bad_k, len(bad_k)))
    print('[L1] 修复后违规 %d 档：%s' % (len(bad_new), ' / '.join(bad_new) or '（无）'))
    # 负对照：修复前必须**确实**有违规，否则本门对 507015 无判别力
    ck(len(bad_old) == 3, '[L1] 负对照：修复前应恰有 3 个 kk8 档违规（40/48/56），实得 %d' % len(bad_old))
    ck(bad_k == list(range(33, 57)),
       '[L1] 负对照：k band 应为 33..56（kk8 40/48/56 三档），实得 %s' % bad_k)
    ck(len(bad_new) == 0, '[L1] 修复后仍违规 %d 档' % len(bad_new))
    # 正对照：c3/c4/c5 档（kk8=64 ⇒ rowB=32）与 c6 小 k 档（kk8=8/16/24/32）修复前后一致
    for kk8 in (8, 16, 24, 32, 64):
        ck(row_b(kk8) == row_b_fix(kk8), '[L1] 正对照 kk8=%d 不应被改动' % kk8)
    print('[L1] 正对照（kk8 ∈ {8,16,24,32,64}）修复前后一致 ✓')


def l2_static():
    src = io.open(SRC, encoding='utf-8', newline='').read()
    raw = open(SRC, 'rb').read()
    host = io.open(HOST, encoding='utf-8', newline='').read()
    print('[L2] v2172 kernel = %d B / host = %d B' % (len(raw), len(host.encode('utf-8'))))
    # 三处加固
    for name in ('rowB', 'rowBo', 'rowBe'):
        pat = r'if \(%s >= 8\) \{ %s &= ~7; \}' % (name, name)
        ck(len(re.findall(pat, src)) == 1, '[L2] 缺少或重复的 8 对齐锚点：%s' % name)
    # 红线
    ck(raw.count(b'\r\n') == 0, '[L2] CRLF != 0（%d 处）' % raw.count(b'\r\n'))
    ck(len(raw) < 390000, '[L2] 源码 >= 390 KB')
    ck('PRINTF' not in src and 'getenv' not in src, '[L2] 出现 PRINTF/getenv')
    # AICore 禁止 (float)(<无符号>)
    ck(not re.search(r'\(float\)\s*\(\s*(?:uint32_t|uint64_t|size_t)', src), '[L2] (float)(无符号) 违禁强转')
    # 承重不变量：**与冻结的 v2166 逐条相等**（比硬编码数字更强：证明只改了 rowB，没顺手改别的）
    base = os.path.join(ROOT, 'ops', 'radius', 'v2166-c6-csr-kw', 'op_kernel', 'radius.cpp')
    src0 = io.open(base, encoding='utf-8', newline='').read()
    inv = [
        (r'pCN\[\(uint32_t\)qi\]', None),
        (r'RadiusRow64Out\(gO1, a\.o1, ', None),
        (r'RadiusRow64Out\(gO0, a\.o0, ', None),
        (r'syncAll\(\)', None),
        (r'\bnoinline\b', None),
    ]
    for pat, _ in inv:
        a, b = len(re.findall(pat, src0)), len(re.findall(pat, src))
        ck(a == b, '[L2] 不变量 %s 与 v2166 不等：%d -> %d' % (pat, a, b))
    print('[L2] 承重不变量与 v2166 逐条相等 ✓')
    # ---- HARDEN-2：`RadiusRow64Out` 零 flag + 标量尾读 src32 ----
    m0 = re.search(r'__aicore__ inline void RadiusRow64Out\((.*?)\n\}', src, re.S)
    ck(m0 is not None, '[L2] 找不到 RadiusRow64Out 函数体')
    body = m0.group(1) if m0 else ''
    ck('SetFlag' not in body and 'WaitFlag' not in body,
       '[L2] RadiusRow64Out 内仍有 SetFlag/WaitFlag（flag id 嵌套未清除）')
    ck(body.count('PipeBarrier<PIPE_ALL>') == 1,
       '[L2] RadiusRow64Out 内 PIPE_ALL 应恰 1 道（DMA 前缀 vs 标量尾）')
    ck('src32.GetValue' in body, '[L2] 标量尾未改读 src32(int32)')
    ck('src.GetValue' not in body, '[L2] 标量尾仍在读 int64 视图 src.GetValue')
    ck('const LocalTensor<int32_t> &src32' in body, '[L2] 缺 src32 形参')
    calls = [c for c in re.findall(r'RadiusRow64Out\(.*?\);', src, re.S) if 'gO0' in c or 'gO1' in c]
    ck(len(calls) == 5, '[L2] 调用点应 5 处，实得 %d' % len(calls))
    ck(all('u.row32' in c for c in calls), '[L2] 有调用点未传 u.row32')
    # 每处 kW 写循环进出各一道 PIPE_ALL：3 批量点 ×2 + 2 单行点 ×2 + helper 内 1 = 11 道
    # ⚠️ 必须**去注释后再数**：本包注释里出现 `PipeBarrier<PIPE_ALL>()` 字样会虚增 1。
    code0 = re.sub(r'//[^\n]*', '', src0)
    code1 = re.sub(r'//[^\n]*', '', src)
    n0 = len(re.findall(r'PipeBarrier<PIPE_ALL>', code0))
    n1 = len(re.findall(r'PipeBarrier<PIPE_ALL>', code1))
    ck(n1 == n0 + 11, '[L2] PIPE_ALL 应为 %d（v2166 %d + 11），实得 %d' % (n0 + 11, n0, n1))
    ck(len(re.findall(r'DataCopyPad\(', code1)) == len(re.findall(r'DataCopyPad\(', code0)),
       '[L2] DataCopyPad 计数变了（`!kW` 路不应改动）')
    # flag 逐类型配平（无悬空 flag）
    for ev in ('V_MTE3', 'MTE3_V', 'V_S', 'S_V'):
        a = len(re.findall(r'SetFlag<HardEvent::%s>' % ev, code1))
        b = len(re.findall(r'WaitFlag<HardEvent::%s>' % ev, code1))
        ck(a == b, '[L2] flag %s 不配平 Set=%d Wait=%d' % (ev, a, b))
        print('[L2] flag %-6s Set=%d Wait=%d' % (ev, a, b))
    # helper 内原有 1 对 MTE3_V / V_S / S_V，现已删除 ⇒ 只允许 −1；V_MTE3 不变
    for ev, d in (('V_MTE3', 0), ('MTE3_V', -1), ('V_S', -1), ('S_V', -1)):
        a = len(re.findall(r'SetFlag<HardEvent::%s>' % ev, code0))
        b = len(re.findall(r'SetFlag<HardEvent::%s>' % ev, code1))
        ck(b == a + d, '[L2] flag %s 计数应为 v2166 %d %+d，实得 %d' % (ev, a, d, b))
    # "唯一变量"证明：忽略缩进与顺序，只比较真正新增/删除了哪些**语句**
    import collections
    c0 = collections.Counter(l.strip() for l in src0.splitlines())
    c1 = collections.Counter(l.strip() for l in src.splitlines())
    added = [l for l in (c1 - c0) if l and not l.startswith('//')]
    removed = [l for l in (c0 - c1) if l and not l.startswith('//')]
    wl = re.compile(r'rowB|rowBe|rowBo|v2172|RadiusRow64Out|PIPE_ALL|row32|SetFlag|WaitFlag'
                    r'|HardEvent|kW\b|src32|LocalTensor|hd\b|gp\[off|for \(int32_t e'
                    r'|for \(int32_t|const int64_t qi|u\.row64\(\)\['
                    r'|^[{}]+$|^[{}] else \{$')
    off = [l for l in added + removed if not wl.search(l)]
    print('[L2] 实质新增 %d 条 / 删除 %d 条（已忽略注释与缩进），白名单外 %d 条'
          % (len(added), len(removed), len(off)))
    for l in off[:10]:
        print('      ? %s' % l[:110])
    ck(len(off) == 0, '[L2] 出现白名单外的实质改动 %d 条（唯一变量被破坏）' % len(off))
    # 4 文件（+NOTES.md）
    files = []
    for d, _, fs in os.walk(os.path.join(ROOT, 'ops', 'radius', PKG)):
        for f in fs:
            files.append(os.path.relpath(os.path.join(d, f), os.path.join(ROOT, 'ops', 'radius', PKG)))
    ck(len(files) == 5, '[L2] 包内文件数应为 5（4 源 + NOTES），实得 %d：%s' % (len(files), files))
    ck(any(f.lower().endswith('notes.md') for f in files), '[L2] 缺 NOTES.md')
    print('[L2] 文件：%s' % ' '.join(sorted(files)))


def l3_regress():
    bench = os.path.join(ROOT, 'build', 'v2166_verify.py')
    env = dict(os.environ)
    env['PKG'] = PKG
    env['PYTHONIOENCODING'] = 'utf-8'
    out = os.path.join(ROOT, 'build', 'v2172_verify_out')
    if not os.path.isdir(out):
        os.makedirs(out)
    log = os.path.join(out, 'verify.log')
    print('[L3] 回归：%s（PKG=%s）…' % (os.path.basename(bench), PKG))
    with open(log, 'wb') as fh:
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B', bench],
                           cwd=ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT)
    txt = io.open(log, encoding='utf-8', errors='replace').read()
    tail = [l for l in txt.splitlines() if 'RESULT' in l or 'SUMMARY' in l]
    for l in tail[-3:]:
        print('   | %s' % l.strip())
    ok = ('RESULT: PASS' in txt) and r.returncode == 0
    ck(ok, '[L3] bench 未 PASS（rc=%d），日志 %s' % (r.returncode, log))
    return ok


l1_analytic()
l2_static()
if '--no-regress' not in sys.argv:
    l3_regress()
else:
    print('[L3] 已跳过（--no-regress）')

print('')
if fails:
    print('RESULT: FAIL —— %d 项' % len(fails))
    for f in fails:
        print('   ✗ %s' % f)
    sys.exit(1)
print('RESULT: PASS —— HARDEN-1 rowB 32 B 对齐（kk8 40/48/56 共 24 个 k，0 残留）'
      ' + HARDEN-2 RadiusRow64Out 零 flag / 标量尾读 src32 / kW 路每批 2 道 PIPE_ALL'
      ' + 静态红线 + 全谱回归')
