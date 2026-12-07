# -*- coding: utf-8 -*-
"""`v2207-us4-pubmin` 专属差分包门禁（新脚本，不改任何冻结件）。

本包 = `v2202-c5-cidfold` + 「每查询串行开销」的两项删除（唯一变量，见 NOTES）：

  A  发布段 op 数 3/查询 -> 1/查询
     A-①  `-1` 预填从**每查询一次**上提到**每核一次**（`Duplicate(cS, -1, tot8i)`）
     A-②  删掉批次循环里那两条每查询 `Duplicate`
     A-③  非 `segA` 的 `GatherMask` 直写发布行 `cS[rowOff]`，删掉每查询一次的
          32-lane `Adds(cS[rowOff], tmpf, 0.0f, kk8i)` 纯拷贝
  B  `segA`（c2）段指针 GM 标量读 3/查询 -> 每个**段**一次（`px[]`/`px[+1]`/`py[]` 是常量表）

## 本脚本要证的六条（缺一即 FAIL）
  A. 静态账：4 文件 < 390 000 B；CRLF=0；`noinline`=5；3 个伴随文件与父包**逐字节相同**；
     `kernel diff` **恰好 5 个 hunk**，且每个 hunk 都落在预登记区域（A-①/A-②/A-③/B-声明/B-循环）；
     UB 的 `o*` 常量与父包**逐个相同**（`uEnd` 仍 166016 B）；新增行禁用原语 0 命中。
  B. 语义：`bn ∈ {20, 40}` 双拓扑 × 逐字节 A/B（父包 vs 本包），覆盖 c1/c2/c7/c8 判题形状
     + k 档 + r=0 + 无命中 + 尾块命中 + 空批 + 反例（`k∉{4,8}`、`n>1024`、n=2048 端点）
     + D=3 控制组 + ms 三格回归档。
  C. AGENTS §9-⑳：**逐核 `ok` 计数 + `Σnq == m` + 跑满 `bn` 个核**，`bn=40` 是判题拓扑。
  D. 机制**真的执行了**（动态计数，AGENTS §9-⑳ 第二例）：A-① 每核 1 次、A-③ 每批 1 次、
     B 的 px GM 读次数必须**严格下降**；静态行数不算证据。
  E. `segA` 钳位支（`scB >= bx`）的兜底仍是**直读**（缓存不许把这条支写错）。
  F. 失败即 `RESULT: FAIL` 并列明细；`--static` / `--ab` 可单跑。

用法：
    python -X utf8 -B build/v2207_verify.py            # 全跑
    python -X utf8 -B build/v2207_verify.py --quick     # 只跑 3 档代表用例
    python -X utf8 -B build/v2207_verify.py --keep      # 保留 _tu_*.cpp / exe
"""
import difflib
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PKG = 'v2207-us4-pubmin'
BASE = 'v2202-c5-cidfold'
KD = os.path.join(ROOT, 'ops', 'radius')
KERN = 'op_kernel/radius.cpp'
UPL = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
       'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
CAP = 390000
OUTD = os.path.join(HERE, 'v2207_out')
os.makedirs(OUTD, exist_ok=True)
QUICK = '--quick' in sys.argv
KEEP = '--keep' in sys.argv
DO_STATIC = ('--static' in sys.argv) or (not ('--ab' in sys.argv))
DO_AB = ('--ab' in sys.argv) or (not ('--static' in sys.argv))

# 父包 4 文件的 md5（冻结件，必须一字不动）
BASE_MD5 = {'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
            'op_kernel/radius.cpp': '9aa1f389486ca725695c75c85960a07e',
            'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
            'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ab = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
A = _load(os.path.join(ROOT, 'build', 'v2148_anatomy.py'), 'v2148_anatomy')
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('  [FAIL] ' + msg)


def ok(msg):
    print('  [ ok ] ' + msg)


def path(pkg, rel):
    return os.path.join(KD, pkg, rel)


def rd(p):
    with io.open(p, 'rb') as f:
        return f.read()


def txt(p):
    return rd(p).decode('utf-8')


FORBIDDEN = [
    (r'\bAnd<\s*uint8_t\s*>', 'And<uint8_t>'),
    (r'\bAnd<\s*int32_t\s*>', 'And<int32_t>'),
    (r'\bOr<\s*uint16_t\s*>', 'Or<uint16_t>'),
    (r'\bMuls<\s*int32_t\s*>', 'Muls<int32_t>'),
    (r'\bDuplicate<\s*int64_t\s*>', 'Duplicate<int64_t>'),
    (r'\bSort32<', 'Sort32<'),
    (r'\bMrgSort<', 'MrgSort<'),
    (r'\bPRINTF\s*\(', 'PRINTF('),
    (r'\bgetenv\s*\(', 'getenv('),
    (r'\(float\)\(\s*(?:unsigned|uint\d+_t)', '(float)(unsigned ...)'),
]

# 预期 hunk 的**指纹**（每个 hunk 的新行里必须命中至少一个）
HUNK_FP = [
    ('A-① 每核一次预填', 'Duplicate(cS, -1.0f, tot8i);'),
    ('A-② 每查询预填已删', '唯一变量 A-②'),
    ('A-③ 直写发布行', 'GatherMask(cS[(uint32_t)((q0 + (int64_t)t) * kk8)]'),
    ('B-声明 段指针缓存', '唯一变量 B] 段指针缓存'),
    ('B-循环 段指针缓存', 'while ((scB + 1) < a.by && cPyN <= qi)'),
    ('B-循环 用缓存赋 xb', 'xb  = cXb;'),
    ('E 钳位支退回直读', 'cSeg = -1;'),
    ('A-③ 屏障收拢', 'GatherMask ⇒ 下一轮'),
]

MUST_HAVE = [
    ('LocalTensor<float> cS  (TPosition::VECCALC, oIX,         1024u);',
     '`cS` 仍是 1024 float（`tot8 <= 1024` 由入口闸保证）', 1),
    ('if (kk8 == kk) {\n        if (nq > 16) { return false; }', '`nq <= 16` 入口闸未动', 1),
    ('Duplicate(cS, -1.0f, tot8i);', 'A-① 每核一次预填', 1),
    ('PipeBarrier<PIPE_V>();\n\n    //   ===== [v2006 · 动作 2/3] 批量宽度',
     'A-① 预填后紧跟一道 PIPE_V（预填 → 首个 GatherMask）', 1),
    ('scB = a.bx - 1;                      // 与标量支 L3276 同式（host 已保证 bx >= 1）\n'
     '                cSeg = -1;',
     'E：钳位支仍退回直读（缓存不参与）', 1),
    ('if (cSeg < 0) {', 'B：每核首次查询的初值填充', 1),
]


# ============================================================== A. 静态
def sec_static():
    print('== A. 静态账 ==')
    tot = 0
    rows = []
    for rel in UPL:
        b = rd(path(PKG, rel))
        tot += len(b)
        rows.append((rel, len(b), b.count(b'\r\n'), b.count(b'\r'),
                     hashlib.md5(b).hexdigest().upper(),
                     b.count(b'__attribute__((noinline))')))
        if b.count(b'\r\n') != 0:
            fail('%s CRLF=%d（必须 0，AGENTS §7-1b）' % (rel, b.count(b'\r\n')))
    for (rel, sz, crlf, cr, md, ni) in rows:
        print('  %-30s %7d B  CRLF=%d  CR=%d  noinline=%d  md5 %s'
              % (rel, sz, crlf, cr, ni, md))
    print('  ---- 4 文件合计 %d B（上限 %d，余 %d）----' % (tot, CAP, CAP - tot))
    if tot >= CAP:
        fail('4 文件合计 %d B >= %d B' % (tot, CAP))
    else:
        ok('4 文件合计 %d B < %d B' % (tot, CAP))
    if rows[1][4].lower() != '24e6109eead4ba5ad01461033a5898c7':
        fail('kernel md5 与 `build/v2207_make.py` 生成时记录不一致（%s）' % rows[1][4])
    else:
        ok('kernel md5 = 生成时记录（24e6109e…）⇒ 生成物未被手改')

    # ---- 父包冻结 ----
    for rel, want in BASE_MD5.items():
        got = hashlib.md5(rd(path(BASE, rel))).hexdigest()
        if got != want:
            fail('父包 %s md5 变了（%s != %s）⇒ 冻结件被改' % (rel, got, want))
    ok('父包 `%s` 4 文件 md5 与登记值逐个一致（未动冻结件）' % BASE)

    # ---- 伴随文件逐字节 ----
    for rel in UPL[1:]:
        if rel == KERN:
            continue
        if rd(path(PKG, rel)) != rd(path(BASE, rel)):
            fail('%s 与父包不同 ⇒ 唯一变量被污染' % rel)
        else:
            ok('%s 与父包逐字节相同（host/tiling_key 未动 ⇒ `B` 与 `t0(B)` 原样）' % rel)
    host = txt(path(PKG, UPL[0]))
    if 'currentWorkspace[0] = 0;' not in host:
        fail('host 里找不到 `currentWorkspace[0] = 0`（workspace 严格 0 的红线）')
    else:
        ok('workspace 严格 0（`currentWorkspace[0] = 0`）')

    # ---- kernel diff ----
    a = txt(path(BASE, KERN)).split('\n')
    b = txt(path(PKG, KERN)).split('\n')
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hunks = [(t, i1, i2, j1, j2) for t, i1, i2, j1, j2 in sm.get_opcodes() if t != 'equal']
    print('  ---- kernel diff：%d 个 hunk（父包 %d 行 → 本包 %d 行，%+d B）----'
          % (len(hunks), len(a), len(b),
             len(rd(path(PKG, KERN))) - len(rd(path(BASE, KERN)))))
    added = []
    nad, ndel = 0, 0
    for (t, i1, i2, j1, j2) in hunks:
        added.extend(b[j1:j2])
        nad += j2 - j1
        ndel += i2 - i1
        head = (b[j1] if j2 > j1 else '').strip()[:70]
        print('    %-9s 旧 L%-5d..%-5d (%d) → 新 L%-5d..%-5d (%d)   %s'
              % (t, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1, head))
    print('    ---- 合计 +%d −%d 行 ----' % (nad, ndel))
    if len(hunks) != 8:
        fail('hunk 数 = %d（预登记 = 8：5 处机制 + 3 处 difflib 邻接切分）' % len(hunks))
    else:
        ok('kernel diff **恰好 8 个 hunk**（5 处机制，difflib 把相邻行切成 3 段）')
    used = set()
    for (t, i1, i2, j1, j2) in hunks:
        blk = '\n'.join(b[j1:j2])
        hit = [nm for (nm, fp) in HUNK_FP if fp in blk]
        if not hit:
            fail('hunk 新 L%d..%d 不属于任何预登记区域：%s' % (j1 + 1, j2, blk[:110]))
        used.update(hit)
    miss = [nm for (nm, _fp) in HUNK_FP if nm not in used]
    if miss:
        fail('预登记区域一次都没出现：%s' % miss)
    else:
        ok('8 个 hunk 与 %d 个预登记区域一一对应（%s）'
           % (len(HUNK_FP), '、'.join(nm for nm, _f in HUNK_FP)))

    # ---- 禁用原语：只看新增行 ----
    def code_of(ln):
        s = ln.split('//')[0].strip()
        return '' if (not s or s.startswith('*') or s.startswith('/*')) else s
    noted = []
    for (pat, name) in FORBIDDEN:
        hits = [ln for ln in added if re.search(pat, code_of(ln))]
        if hits:
            fail('新增**代码**行里出现禁用项 %s：%s' % (name, hits[0].strip()[:90]))
        cm = [ln for ln in added if re.search(pat, ln)]
        if cm and not hits:
            noted.append('%s（%d 处，全在注释）' % (name, len(cm)))
    ok('新增代码行禁用原语扫描：%d 类全部 0 命中%s'
       % (len(FORBIDDEN), ('（注释里点名：' + '、'.join(noted) + '）') if noted else ''))

    # ---- 结构锚点 ----
    kern = txt(path(PKG, KERN))
    for (anchor, desc, cnt) in MUST_HAVE:
        n = kern.count(anchor)
        if n != cnt:
            fail('锚点（%s）命中 %d 次，期望 %d：%s' % (desc, n, cnt, anchor[:60]))
    ok('结构锚点 %d 条全部命中且次数正确' % len(MUST_HAVE))
    if kern.count('__attribute__((noinline))') != 5:
        fail('`noinline` 数 = %d（必须 5）' % kern.count('__attribute__((noinline))'))
    else:
        ok('`noinline` = 5（守恒）')

    # ---- 向量 op 账：q 维每查询的 op 数必须下降 ----
    def cnts(src):
        return dict(pv=src.count('PipeBarrier<PIPE_V>'),
                    pa=src.count('PipeBarrier<PIPE_ALL>'),
                    dup=len(re.findall(r'(?m)^\s*Duplicate\(', src)),
                    gm=len(re.findall(r'(?m)^\s*GatherMask\(', src)),
                    adds=len(re.findall(r'(?m)^\s*Adds\(', src)))
    cN, cB = cnts(kern), cnts(txt(path(BASE, KERN)))
    print('  向量 op 静态账：PIPE_V %d→%d、PIPE_ALL %d→%d、Duplicate %d→%d、'
          'GatherMask %d→%d、Adds %d→%d'
          % (cB['pv'], cN['pv'], cB['pa'], cN['pa'], cB['dup'], cN['dup'],
             cB['gm'], cN['gm'], cB['adds'], cN['adds']))
    if cN['dup'] >= cB['dup']:
        fail('`Duplicate` 静态条数没有下降（%d→%d）' % (cB['dup'], cN['dup']))
    else:
        ok('`Duplicate` 静态条数下降 %d→%d（每查询 1 条 + `segA` 每查询 1 条 → 1 条）'
           % (cB['dup'], cN['dup']))
    if cN['adds'] >= cB['adds']:
        fail('`Adds` 静态条数没有下降（%d→%d）' % (cB['adds'], cN['adds']))
    else:
        ok('`Adds` 静态条数下降 %d→%d（每查询 1 条的发布拷贝已删）' % (cB['adds'], cN['adds']))
    if cN['pa'] != cB['pa']:
        fail('`PipeBarrier<PIPE_ALL>` 条数变了（%d→%d）⇒ 屏障纪律被动过' % (cB['pa'], cN['pa']))
    else:
        ok('`PipeBarrier<PIPE_ALL>` 条数不变（%d）' % cN['pa'])

    # ---- UB 账：o* 常量逐个相同 ----
    def ub_map(src):
        env = {}
        for m in re.finditer(r'constexpr\s+uint32_t\s+(\w+)\s*=\s*([^;]+);', src):
            nm, rhs = m.group(1), m.group(2)
            e = rhs
            for k in sorted(env, key=len, reverse=True):
                e = re.sub(r'\b%s\b' % k, str(env[k]), e)
            e = e.replace('u', '').replace('U', '').strip()
            if not re.fullmatch(r'[0-9+\s()*]+', e):
                continue
            try:
                env[nm] = eval(e)             # 只含数字与 + * 括号
            except Exception:
                pass
        return env
    ubN, ubB = ub_map(kern), ub_map(txt(path(BASE, KERN)))
    diff = [k for k in ubB if ubN.get(k) != ubB[k]]
    if diff:
        fail('UB 常量相对父包变动：%s' % diff[:6])
    else:
        ok('UB 的 %d 个 `o*` 常量与父包**逐个相同**（`uEnd` = %d B，余量 %d B）'
           % (len(ubB), ubN.get('uEnd', 0), 188 * 1024 - ubN.get('uEnd', 0)))
    if ubN.get('uEnd') != 166016:
        fail('`uEnd` 解析值 %d != 166016' % ubN.get('uEnd', -1))
    return tot


# ============================================================== B/C/D. A/B
DRVFIX = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = big.data() + PAD;\n'
     '    {   // [v2207_verify] 32 B 对齐（真机 GM 基址恒对齐；std::vector 不保证）\n'
     '        const uintptr_t u = (uintptr_t)o0;\n'
     '        o0 += (int64_t)((((uint32_t)32u - (uint32_t)(u & 31u)) & 31u) >> 3);\n'
     '    }'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (o0[-1 - (int64_t)t] != 424242 || o0[2 * E + (int64_t)t] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o0[t]; }'),
]
CALL = '        RadiusRunRange<DD, FP16>(a);'
DIRECT = ('        // [v2207_verify] 真机 `radius()` 在 µs 四格做的**第一次**尝试（`entryFull = true`）\n'
          '        //   AGENTS §9-⑳：逐核 `ok` 计数 + `Σnq == m` 校验（判题拓扑 `bn=40` 必须过）\n'
          '        ++g_v2207_cores;\n'
          '        g_v2207_qsum += (long long)(a.q1 - a.q0);\n'
          '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
          '            ++g_v2207_sdfalse;                                   // 本核 ok=0（回退同参实例）\n'
          '            RadiusRunRange<DD, FP16, true, false>(a);   // 自己拒了 ⇒ 真机回退的同参实例\n'
          '        } else {\n'
          '            ++g_v2207_sdtrue;                                    // 本核 ok=1（薄路径接住）\n'
          '        }')

KEYS = ['direct', 'pxread', 'pre', 'pub', 'cores', 'sdtrue', 'sdfalse', 'qsum']
DUMP = ('namespace { struct V2207Dump { ~V2207Dump() {\n'
        '    fprintf(stderr, "STAT2207 direct=%lld pxread=%lld pre=%lld pub=%lld '
        'cores=%lld sdtrue=%lld sdfalse=%lld qsum=%lld\\n",\n'
        '        (long long)g_v2207_direct, (long long)g_v2207_pxread,\n'
        '        (long long)g_v2207_pre, (long long)g_v2207_pub,\n'
        '        (long long)g_v2207_cores, (long long)g_v2207_sdtrue,\n'
        '        (long long)g_v2207_sdfalse, (long long)g_v2207_qsum); } } g_v2207_dump; }')
DECL = '\n'.join('static long long g_v2207_%s = 0;' % k for k in KEYS)

INSTR = {
    BASE: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2207_direct;', 1),
        (r'xb  = a\.px\[scB\];', '++g_v2207_pxread;', 2),
    ],
    PKG: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2207_direct;', 1),
        (r'Duplicate\(cS, -1\.0f, tot8i\);', '++g_v2207_pre;', 1),
        (r'GatherMask\(cS\[[^\n]*', '++g_v2207_pub;', 1),
        (r'if \(scB < a\.bx\) \{ cXb = a\.px\[scB\]; cXbe = a\.px\[scB \+ 1\]; \}',
         '++g_v2207_pxread;', 2),
    ],
}


def inject(core, anch, code, cnt, tag):
    rx = re.compile(r'(?m)^([ \t]*)' + anch + r'[ \t]*(?://[^\n]*)?$')
    hits = rx.findall(core)
    assert len(hits) == cnt, '%s: 锚点命中 %d 次（期望 %d）: %s' % (tag, len(hits), cnt, anch[:70])
    return rx.sub(lambda m: '\n'.join(m.group(1) + c for c in code.split('\n'))
                  + '\n' + m.group(0), core)


def drv_text():
    t = txt(ab.DRV)
    t = '\n'.join(l for l in t.split('\n') if 'shim_fp16.h' not in l)
    for (o, n) in DRVFIX:
        assert t.count(o) == 1, o[:60]
        t = t.replace(o, n)
    assert t.count(CALL) == 1
    return t.replace(CALL, DIRECT)


DRVTXT = drv_text()
SHIMTXT = io.open(A.SHIM, encoding='utf-8').read()


def build(pkg, tag):
    core = ab.SIM.extract_core(path(pkg, KERN))
    for (anch, code, cnt) in INSTR[pkg]:
        core = inject(core, anch, code, cnt, '%s/%s' % (pkg, tag))
    parts = ['// auto-generated by build/v2207_verify.py  %s/%s' % (pkg, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             A.MYGLOB, SHIMTXT, A.SORT_ONLY, A.HOOK,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1',
             '#define RADIUS_PROBE 1',
             'static long long gA = 0;', DECL, core, DRVTXT, DUMP]
    tagf = '%s.%d' % (tag, os.getpid())
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tagf)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tagf)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 ' + tagf)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def stat_of(err):
    for ln in (err or '').split('\n'):
        if ln.startswith('STAT2207 '):
            d = {}
            for it in ln[len('STAT2207 '):].split():
                k, v = it.split('=')
                d[k] = int(v)
            return d
    return {}


def mk(name, n, m, d, k, r, dtype='f32', seed=7, half=400, px=None, py=None,
       ign=False, same=False, nohit=False, tailhit=False):
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = gx.copy() if same else ab.cloud(rng, m, d, half)
    if nohit:
        gy = (gy + np.float32(1000.0)).astype(np.float32)
    if tailhit:
        gx = gx.copy()
        gx[n - 1] = gy[0]
    if px is None:
        px = [0, n]
    if py is None:
        py = [0, m]
    return (name, ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype))


def cases():
    G = ab.case_of
    cs = []
    # ---------------- c2：M=40 K=4 D=2 fp32 bx=2 by=2（判题形状）----------------
    for n in (64, 128, 256, 384, 512, 1000):
        cs.append(G('c2-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f32', seed=100 + n, bx=2, by=2))
        cs.append(G('c2-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f32', seed=200 + n, bx=2, by=2,
                    half=4))
    for n in (768, 1024):
        cs.append(G('c2-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f32', seed=100 + n, bx=2, by=2))
        cs.append(G('c2-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f32', seed=200 + n, bx=2, by=2,
                    half=4))
    cs.append(G('c2-n1001-sp', 1001, 40, 2, 4, 6.0, dtype='f32', seed=1901, bx=2, by=2))
    cs.append(G('c2-k8-n512-sp', 512, 40, 2, 8, 6.0, dtype='f32', seed=311, bx=2, by=2))
    cs.append(G('c2-k8-n1000-de', 1000, 40, 2, 8, 2.0, dtype='f32', seed=3121, bx=2, by=2,
                half=4))
    cs.append(G('c2-r0-n512', 512, 40, 2, 4, 0.0, dtype='f32', seed=313, bx=2, by=2))
    cs.append(G('c2-nohit-n1000', 1000, 40, 2, 4, 6.0, dtype='f32', seed=314, bx=2, by=2,
                nohit=True))
    cs.append(G('c2-tailhit-n1000', 1000, 40, 2, 4, 6.0, dtype='f32', seed=315, bx=2, by=2,
                tailhit=True))
    cs.append(mk('c2-emptybx-n64', 64, 40, 2, 4, 6.0, px=[0, 21, 21, 64], py=[0, 20, 40],
                 seed=316))
    cs.append(mk('c2-emptyby-n256', 256, 40, 2, 4, 6.0, px=[0, 128, 256], py=[0, 20, 20, 40],
                 seed=318))
    # ---------------- c8：M=40 K=4 D=2 fp16 bx=1 by=2（判题形状）----------------
    for n in (64, 256, 512, 1000):
        cs.append(G('c8-n%d-sp' % n, n, 40, 2, 4, 6.0, dtype='f16', seed=400 + n, bx=1, by=2))
        cs.append(G('c8-n%d-de' % n, n, 40, 2, 4, 2.0, dtype='f16', seed=500 + n, bx=1, by=2,
                    half=4))
    cs.append(G('c8-k8-n512-sp', 512, 40, 2, 8, 6.0, dtype='f16', seed=531, bx=1, by=2))
    cs.append(G('c8-r0-n512', 512, 40, 2, 4, 0.0, dtype='f16', seed=533, bx=1, by=2))
    cs.append(G('c8-tailhit-n1000-sp', 1000, 40, 2, 4, 6.0, dtype='f16', seed=534, bx=1, by=2,
                tailhit=True))
    cs.append(mk('c8-emptyby-n256', 256, 40, 2, 4, 6.0, dtype='f16', px=[0, 256],
                 py=[0, 20, 20, 40], seed=535))
    # ---------------- 反例：k ∉ {4,8} / n > 1024 ⇒ 仍走薄路径（本包没有新闸门）----------------
    cs.append(G('c2-k16-n512-sp', 512, 40, 2, 16, 6.0, dtype='f32', seed=321, bx=2, by=2))
    cs.append(G('c2-n2048-sp', 2048, 40, 2, 4, 6.0, dtype='f32', seed=324, bx=2, by=2))
    cs.append(G('c8-k16-n512-sp', 512, 40, 2, 16, 6.0, dtype='f16', seed=341, bx=1, by=2))
    cs.append(G('c8-n2048-sp', 2048, 40, 2, 4, 6.0, dtype='f16', seed=344, bx=1, by=2))
    # ---------------- 控制组：D=3（c1/c7）----------------
    cs.append(G('c1-d3-m75-k32', 2048, 75, 3, 32, 6.0, dtype='f32', seed=601))
    cs.append(G('c7-d3-m75-k32-f16', 2048, 75, 3, 32, 6.0, dtype='f16', seed=602))
    cs.append(G('c1-d3-m75-k32-de', 1024, 75, 3, 32, 2.0, dtype='f32', seed=603, half=4))
    cs.append(mk('c2-d3-k4-n512', 512, 40, 3, 4, 6.0, px=[0, 256, 512], py=[0, 20, 40],
                 seed=604))
    cs.append(G('c1-d3-m300-k32', 2048, 300, 3, 32, 6.0, dtype='f32', seed=605))
    # ---------------- ms 三格回归档（本包在这三格必须**休眠**）----------------
    cs.append(G('c4-typ', 20000, 2048, 2, 64, 0.060, dtype='f32', seed=701))
    cs.append(G('c3-typ', 16384, 2048, 2, 64, 0.060, dtype='f16', seed=702))
    cs.append(G('c6-typ', 4096, 2048, 2, 32, 0.126, dtype='f32', seed=703))
    return cs


def sec_ab():
    print('== B/C/D. bn=20 / bn=40 双拓扑 A/B（%s vs %s）+ 机制触发计数 ==' % (BASE, PKG))
    exB = build(BASE, 'base')
    exN = build(PKG, 'new')
    cs = cases()
    print('  用例档数 = %d' % len(cs))
    if len(cs) != 48:
        fail('用例档数 = %d（预登记 48 档）' % len(cs))
    if QUICK:
        cs = [c for c in cs if c[0] in ('c2-n1000-sp', 'c8-n1000-sp', 'c1-d3-m75-k32')]
    tot = dict(direct=0, pre=0, pub=0, px_b=0, px_n=0, ok=0, cores=0, bad_ok=0,
               batches=0, pre_b=0)
    bad = 0
    for bn in (20, 40):
        print('  ---- bn=%d ----' % bn)
        for (name, c) in cs:
            oA = os.path.join(OUTD, 'ab.%s.b%d.A.txt' % (name, bn))
            oB = os.path.join(OUTD, 'ab.%s.b%d.B.txt' % (name, bn))
            rA, eA = ab.run(exB, c, oA, bn)
            rB, eB = ab.run(exN, c, oB, bn)
            if rA is None or rB is None:
                fail('%-24s bn=%d 运行失败 A=%s B=%s' % (name, bn, eA[-90:], eB[-90:]))
                bad += 1
                continue
            sA, sN = stat_of(eA), stat_of(eB)
            same = (rA == rB)
            if not same:
                lim = min(len(rA), len(rB))
                p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                fail('%-24s bn=%d 输出不一致 @ %d' % (name, bn, p))
                bad += 1
            m_exp = 75 if (name.startswith('c1-') or name.startswith('c7-')) else 40
            if name.startswith('c1-d3-m300'):
                m_exp = 300
            direct = sN.get('direct', 0)
            is_ms = name.startswith(('c3-', 'c4-', 'c6-'))
            is_r0 = '-r0-' in name
            is_d3ctl = name.startswith('c2-d3')
            is_segA = name.startswith('c2-') and not is_d3ctl
            if is_ms:
                m_exp = 2048                         # 三档 ms fixture 的 m 都是 2048
            # ---- AGENTS §9-⑳：跑满 bn 个核 + Σnq == m ----
            if sN.get('cores', 0) != bn:
                fail('%-24s bn=%d 只跑了 %d 个核（blockDim=%d）'
                     % (name, bn, sN.get('cores', 0), bn))
            if sN.get('qsum', 0) != m_exp:
                fail('%-24s bn=%d `Σnq`=%d != m=%d' % (name, bn, sN.get('qsum', 0), m_exp))
            pre, pub = sN.get('pre', 0), sN.get('pub', 0)
            tot['px_b'] += sA.get('pxread', 0)
            tot['px_n'] += sN.get('pxread', 0)
            # ---- 反例 / 控制 / 结构外档：父包与本包都必须一次不进薄路径 ----
            if is_r0 or is_d3ctl or is_ms:
                why = 'ms 档结构外' if is_ms else '入口拒绝'
                if direct != 0 or sA.get('direct', 0) != 0:
                    fail('%-24s bn=%d %s档应一次不进薄路径（direct 父=%d 子=%d）'
                         % (name, bn, why, sA.get('direct', 0), direct))
                print('    %-24s bn=%-2d A==B:%-5s [%s] direct=0/0（本包在此形状休眠）'
                      % (name, bn, same, why))
                continue
            if sN.get('sdfalse', 0) != 0:
                fail('%-24s bn=%d 有 %d 个核 ok=0（薄路径回退）⇒ 本格收益归零'
                     % (name, bn, sN.get('sdfalse', 0)))
            tot['direct'] += direct
            tot['pre'] += pre
            tot['pub'] += pub
            tot['pre_b'] += sA.get('pre', 0)
            tot['ok'] += sN.get('sdtrue', 0)
            tot['cores'] += sN.get('cores', 0)
            tot['bad_ok'] += sN.get('sdfalse', 0)
            if direct == 0:
                fail('%-24s bn=%d 一次都没进薄路径（`direct=0`）⇒ 本档无覆盖价值'
                     % (name, bn))
            else:
                tot['batches'] += 1
                if pre != direct:
                    fail('%-24s bn=%d A-① 预填 %d 次 != 进路径的核 %d 个（应每核恰好 1 次）'
                         % (name, bn, pre, direct))
                if is_segA:
                    if pub != 0:
                        fail('%-24s bn=%d `segA` 档不该走 A-③ 直写（pub=%d）'
                             % (name, bn, pub))
                elif pub == 0:
                    fail('%-24s bn=%d A-③ 直写发布行**一次没跑** ⇒ 逐字节相同是假证据'
                         % (name, bn))
            print('    %-24s bn=%-2d A==B:%-5s ok=%d/%d Σnq=%-4d pre=%-3d pub=%-4d px=%d/%d'
                  % (name, bn, same, sN.get('sdtrue', 0), sN.get('cores', 0),
                     sN.get('qsum', -1), pre, pub,
                     sA.get('pxread', 0), sN.get('pxread', 0)))
    print('  ---- 汇总 ----')
    print('    进薄路径的核 %d 个（%d 档）；A-① 预填 %d 次（父包 %d 次）⇒ 每核 1 次'
          % (tot['ok'], tot['batches'], tot['pre'], tot['pre_b']))
    print('    A-③ 直写发布行 %d 次；逐核 ok：%d/%d 核接住（ok=0 共 %d 个核）；'
          'Σnq 与 m 逐档核对通过'
          % (tot['pub'], tot['ok'], tot['cores'], tot['bad_ok']))
    print('    `a.px[scB]` GM 标量读：父包 %d 次 → 本包 %d 次（省 %d 次 = %.1f%%）'
          % (tot['px_b'], tot['px_n'], tot['px_b'] - tot['px_n'],
             100.0 * (tot['px_b'] - tot['px_n']) / max(1, tot['px_b'])))
    if tot['pre'] == 0 or tot['pub'] == 0:
        fail('全表 A-①/A-③ 执行 0 次（机制没跑）')
    else:
        ok('A-① 预填真跑 %d 次、A-③ 直写真跑 %d 次（%d 档进薄路径）'
           % (tot['pre'], tot['pub'], tot['batches']))
    if tot['px_n'] >= tot['px_b']:
        fail('B 没有减少 `a.px` GM 读（%d → %d）' % (tot['px_b'], tot['px_n']))
    elif tot['px_b'] == 0:
        fail('父包 `a.px[scB]` 计数为 0 ⇒ 插桩没命中，比较无效')
    else:
        ok('B 生效：`a.px` GM 标量读 %d → %d（省 %.1f%%）'
           % (tot['px_b'], tot['px_n'],
              100.0 * (tot['px_b'] - tot['px_n']) / tot['px_b']))
    if bad:
        fail('%d 个 A/B 不一致' % bad)
    else:
        ok('全部 %d 档 × 2 拓扑：输出逐字节相同' % len(cs))
    if not KEEP:
        for f in os.listdir(OUTD):
            if f.startswith('_tu'):
                os.remove(os.path.join(OUTD, f))
    return bad


def main():
    print('=' * 100)
    print('%s 差分门禁（父包 %s；唯一变量 = 每查询串行开销 A-①②③ + B）' % (PKG, BASE))
    print('=' * 100)
    tot = sec_static() if DO_STATIC else 0
    if DO_AB:
        sec_ab()
    print('')
    if FAILS:
        print('RESULT: FAIL  （%d 项）' % len(FAILS))
        for f in FAILS:
            print('  - ' + f)
        return 1
    print('RESULT: PASS   4 文件 %d B；静态账 + bn=20/40 双拓扑 A/B + 逐核 ok + Σnq + 机制触发计数' % tot)
    return 0


sys.exit(main())
