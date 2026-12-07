"""v2226-c3-break 静态红线审计（口径 = v2221_s4pack/static_check.py，基线换成 v2221-s4pack-c4dma）。

用法: python -B build/v2226_c3break/static_check.py

本包唯一变量 = `RadiusGlobalCSR<DD,FP16>` 内**三条 c3 档纯 AIV 改写**：
  [PACKV]   阶段 2 用一条 `Cast` 产出 (x,y) 的 fp16 打包字面，阶段 4 逐点少 2 次 UB 标量读 + 位桩。
  [CIDMOV]  阶段 2 的格号缓存改整块 `Adds<int32_t>`（旧：每点 1 次 UB 标量存）。
  [HISTSCAN] 阶段 3 的 40 行直方图前缀改 Hillis-Steele 扫描（旧：40 步依赖链）。
三道门都是**运行期**判据：`packP` 含 `f16s`（= F16P ∧ !kW ∧ !haloG）∧ !useHalo；
`scanHist` 含 `DD==2 ∧ FP16 ∧ !kW`；`cidCache` 是父包既有门 ⇒ c4(DD=2,!FP16)/c5(DD=3)/µs 四格/c6 全部走旧路。
"""
import io
import os
import re
import sys

if sys.stdout.encoding is None or 'utf' not in sys.stdout.encoding.lower():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = 'v2226-c3-break'
BASE = 'v2221-s4pack-c4dma'
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']
KERNEL = 'op_kernel/radius.cpp'
HOST = 'op_host/radius.cpp'

FAILS = []
NFAIL = 0


def strip_comments(s):
    """去掉 `//` 行注释（禁项扫描只看真代码；本仓曾因注释里提到禁项而误报）。"""
    out = []
    for line in s.split('\n'):
        i = line.find('//')
        out.append(line if i < 0 else line[:i])
    return '\n'.join(out)


def hdr(s):
    print('\n' + '=' * 78)
    print('== ' + s)


def ok(s):
    print('  [OK]   ' + s)


def bad(s):
    global NFAIL
    NFAIL += 1
    FAILS.append(s)
    print('  [FAIL] ' + s)


def load(pkg, rel):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, rel)
    if not os.path.isfile(p):
        bad('缺文件 %s/%s' % (pkg, rel))
        return None
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def raw(pkg, rel):
    with open(os.path.join(ROOT, 'ops', 'radius', pkg, rel), 'rb') as f:
        return f.read()


def main():
    hdr('① 四文件体积 / CRLF / 尾换行')
    tot = 0
    for rel in FILES:
        b = raw(PKG, rel)
        tot += len(b)
        crlf = b.count(b'\r\n')
        lonecr = b.count(b'\r') - crlf
        if crlf == 0 and lonecr == 0:
            ok('%-30s %7d B  CRLF=0 loneCR=0' % (rel, len(b)))
        else:
            bad('%-30s CRLF=%d loneCR=%d' % (rel, crlf, lonecr))
        if len(b) and b[-1:] != b'\n':
            bad('%s 末尾无换行' % rel)
    if tot < 390000:
        ok('4 文件合计 %d B < 390000（余 %d）' % (tot, 390000 - tot))
    else:
        bad('4 文件合计 %d B 越 390000' % tot)
    nh = [len(open(os.path.join(ROOT, 'ops', 'radius', PKG, r), 'rb').read())
          for r in FILES]

    hdr('② 与基线 %s 的差集：只许动 kernel 一个文件' % BASE)
    for rel in FILES:
        a = raw(BASE, rel)
        b = raw(PKG, rel)
        if a == b:
            ok('%-30s 与基线逐字节相同（%d B）' % (rel, len(b)))
        elif rel == KERNEL:
            ok('%-30s 与基线不同（%d → %d B，Δ%+d）' % (rel, len(a), len(b), len(b) - len(a)))
        else:
            bad('%-30s 与基线不同（只允许改 kernel）' % rel)

    hdr('③ workspace / 禁用构造 / noinline / SyncAll（逐量与基线对表）')
    host = load(PKG, HOST) or ''
    if re.search(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*0\s*;', host) or \
            re.search(r'GetWorkspaceSizes\s*\(\s*1\s*\)\s*\[\s*0\s*\]\s*=\s*0', host):
        ok('host: workspace[0] = 0（严格零）')
    else:
        bad('host: 未见 workspace[0] = 0')
    for tag, rx in (('__attribute__((noinline))', r'__attribute__\(\(noinline\)\)'),
                    ('syncAll()', r'\bsyncAll\s*\(\s*\)')):
        na = len(re.findall(rx, load(BASE, KERNEL) or ''))
        nb = len(re.findall(rx, load(PKG, KERNEL) or ''))
        if na == nb:
            ok('%-28s 计数 %d（与基线一致）' % (tag, nb))
        else:
            bad('%-28s 计数 %d ≠ 基线 %d' % (tag, nb, na))

    hdr('④ 禁用 API / 禁用构造全表（去注释后扫，且与基线逐量对表：只许减不许增）')
    k = load(PKG, KERNEL) or ''
    kc = strip_comments(k)
    ac = strip_comments(load(BASE, KERNEL) or '')
    banned = [
        ('PRINTF', r'\bPRINTF\s*\('),
        ('getenv', r'\bgetenv\s*\('),
        ('Muls<int32_t>', r'Muls\s*<\s*int32_t\s*>'),
        ('Select(', r'\bSelect\s*\('),
        ('ArithProgression', r'ArithProgression'),
        ('CreateVecIndex', r'CreateVecIndex'),
        ('CAST_FLOOR', r'CAST_FLOOR'),
        ('Duplicate<int64_t>', r'Duplicate\s*<\s*int64_t\s*>'),
        ('Or<uint16_t>', r'Or\s*<\s*uint16_t\s*>'),
        ('And<uint8_t>', r'And\s*<\s*uint8_t\s*>'),
        ('And<int32_t>', r'And\s*<\s*int32_t\s*>'),
    ]
    for tag, rx in banned:
        na = len(re.findall(rx, ac))
        nb = len(re.findall(rx, kc))
        if nb == 0 and na == 0:
            ok('无 %s' % tag)
        elif nb <= na:
            ok('%-22s 新包 %d ≤ 基线 %d（未新增）' % (tag, nb, na))
        else:
            bad('%-22s 新包 %d > 基线 %d（新增了禁项）' % (tag, nb, na))
    # 无符号 → 浮点强转（§4 第 7 条，v980 判题机编译错误）：gate 为「新增行里不许出现」
    def unsigned_casts(s):
        r = []
        for m in re.finditer(r'\(\s*float\s*\)\s*(\([^)]*\)|[A-Za-z_][A-Za-z0-9_]*)', s):
            r.append(m.group(0))
        return r
    ua = unsigned_casts(ac)
    ub = unsigned_casts(kc)
    neu = [x for x in ub if x not in ua]
    if not neu:
        ok('无新增 (float)(<无符号>) 形态（基线 %d 处已自带中转）' % len(ua))
    else:
        bad('新增疑似无符号转浮点 %d 处: %s' % (len(neu), neu[:6]))

    hdr('⑤ 新增/改动锚点必须存在且唯一')
    # 三道刀的总闸必须全开（bisect 后忘了恢复 = 静默退回老路）
    for nm in ('V2226_PACKV', 'V2226_CIDMOV', 'V2226_HISTSCAN'):
        m = re.findall(r'static constexpr int %s\s*=\s*(\d+);' % nm, k)
        if m == ['1']:
            ok('总闸 %-16s = 1（开）' % nm)
        else:
            bad('总闸 %s = %s（必须为 1）' % (nm, m))
    anchors = [
        ('[PACKV] 打包面进 u.dd', r'pkBase64\s*=\s*\(\(int64_t\)cidBase \+ npt \+ nq \+ 7\) & ~\(int64_t\)7'),
        ('[PACKV] 向量域 Cast', r'Cast\(pkH\[\(uint32_t\)\(2 \* pkBase \+ 2 \* pb0\)\], u\.raw, RoundMode::CAST_RINT'),
        ('[PACKV] 阶段 4 读打包字', r'pkU\.GetValue\(\(uint32_t\)\(pkBase \+ pb0 \+ t\)\)'),
        ('[CIDMOV] 点侧向量搬', r'Adds\(cidP\[\(uint32_t\)\(cidBase \+ pb0\)\], u\.cidA, \(int32_t\)0, \(uint32_t\)len\)'),
        ('[CIDMOV] 查询侧不向量化',
         r'cidP\.SetValue\(\(uint32_t\)\(cidBase \+ \(int32_t\)npt \+ qb0 \+ t2\),'),
        ('[HISTSCAN] 整块镜像', r'Adds\(B, A, 0\.0f, tot40\);'),
        ('[HISTSCAN] 扫描原语', r'Add\(A\[\(uint32_t\)\(d \* sLen\)\], B\[\(uint32_t\)\(d \* sLen\)\], B, rest\)'),
        ('[HISTSCAN] 点侧门', r'DataCopyPad\(gPH\[\(uint32_t\)\(r \* C \+ c0\)\], u\.hblk\[\(uint32_t\)\(sr \* sLen\)\]'),
        ('[HISTSCAN] 查询侧门', r'DataCopyPad\(gQH\[\(uint32_t\)\(r \* C \+ c0\)\], u\.hblk\[\(uint32_t\)\(sr \* sLen\)\]'),
        ('[HISTSCAN] c3 门', r'const bool scanHist = \(V2226_HISTSCAN != 0\) && shHist && \(DD == 2\) && FP16 && \(!kW\)'),
    ]
    for tag, rx in anchors:
        n = len(re.findall(rx, k))
        if n == 1:
            ok('%-22s ×1' % tag)
        else:
            bad('%-22s ×%d（期望 1）' % (tag, n))

    hdr('⑥ 旧路必须仍是原样（c4/c5/µs 四格/c6 逐字不动）')
    frozen = [
        ('shHist 老链：点侧', r'Adds\(dstPre, u\.cAcc, 0\.0f, \(uint32_t\)sLen\)'),
        ('shHist 老链：查询侧', r'Adds\(dstPre, u\.qAcc, 0\.0f, \(uint32_t\)sLen\)'),
        ('shHist 老写回：点侧', r'DataCopyPad\(gPH\[\(uint32_t\)\(r \* C \+ c0\)\], u\.hblk\[\(uint32_t\)\(\(40 \+ r\) \* sLen\)\]'),
        ('shHist 老写回：查询侧', r'DataCopyPad\(gQH\[\(uint32_t\)\(r \* C \+ c0\)\], u\.hblk\[\(uint32_t\)\(\(40 \+ r\) \* sLen\)\]'),
        ('shHist 门本身（不改）', r'const bool shHist = \(!useHalo\) && \(C >= 256\) && \(\(C & 7\) == 0\);'),
        ('useHalo 池装填', r'if \(useHalo\) \{\s*\n\s*if \(f16s\) \{\s*\n\s*RadiusCsrPoolLoadH\(u\.ppx, hPl, b0 \+ sxOff, hstart, real\);'),
        ('spOK 定义（不改）', r'bool spOK = useHalo \? true : \(\(qn >= 2\) && \(real >= 64\) && \(al64 <= \(int32_t\)RadiusCsrUB<DD>::nmax\)\);'),
        ('S4PACK 旧式打包仍在', r': \(\(uint32_t\)RadiusF32ToF16Bits\(vx\) \| \(\(uint32_t\)RadiusF32ToF16Bits\(vy\) << 16\)\);'),
        ('v2221 S4PACK 解交错坡道', r'LocalTensor<uint32_t> rE = u\.rmp\.template ReinterpretCast<uint32_t>\(\);'),
        ('c3 as 恢复门', r'const int32_t as = \(\(DD == 2\) && FP16 && \(al > 0u\)\)'),
    ]
    for tag, rx in frozen:
        n = len(re.findall(rx, k))
        if n >= 1:
            ok('%-22s 在（×%d）' % (tag, n))
        else:
            bad('%-22s 不见了（被误改）' % tag)

    hdr('⑦ UB 布局 static_assert（32 B / 越界）仍在')
    for tag, rx in (
            ('ubEnd <= 192512', r'ubEnd\s*<=\s*192512'),
            ('oRM == ubEnd', r'oRM\s*==\s*RadiusCsrUB<2>::ubEnd'),
            ('cidIOff == oPZ', r'cidIOff\s*==\s*RadiusCsrUB<2>::oPZ'),
    ):
        if re.search(rx, k):
            ok('static_assert %s' % tag)
        else:
            bad('static_assert %s 缺失' % tag)
    # 新增的两个常量必须在 c3 档下自洽（数值复算）
    pcap, npt_max, nq_max = 4096, 615, 26
    pk = (0 + npt_max + nq_max + 7) & ~7
    if pk + ((npt_max + 15) & ~7) <= pcap:
        ok('[PACKV] 容量自洽：npt=%d,nq=%d ⇒ pkBase=%d, 尾=%d ≤ pcap=%d'
           % (npt_max, nq_max, pk, pk + ((npt_max + 15) & ~7), pcap))
    else:
        bad('[PACKV] 容量越界 pkBase=%d' % pk)
    c256 = 256
    slenmax = (((c256 >> 3) + 39) // 40) * 8
    if 80 * slenmax <= 8 * 1024:
        ok('[HISTSCAN] 容量自洽：C=%d ⇒ sLenMax=%d ⇒ 80*%d=%d ≤ 8192'
           % (c256, slenmax, slenmax, 80 * slenmax))
    else:
        bad('[HISTSCAN] 容量越界 sLenMax=%d' % slenmax)

    hdr('⑧ 与基线 kernel 的 hunk 清单（人工可核）')
    import difflib
    a = (load(BASE, KERNEL) or '').split('\n')
    b = k.split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    nop = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        nop += 1
        print('  %-8s 基线 L%-5d..%-5d (%2d)  →  新 L%-5d..%-5d (%2d)  | %s'
              % (tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1,
                 (b[j1].strip()[:60] if j1 < len(b) else '')))
    print('  -- 非 equal hunk 共 %d 个' % nop)

    print('\n' + '=' * 78)
    if NFAIL == 0:
        print('RESULT: PASS  (0 失败)')
    else:
        print('RESULT: FAIL  (%d 失败)' % NFAIL)
        for s in FAILS:
            print('  - ' + s)
    return 0 if NFAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
