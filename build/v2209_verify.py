# -*- coding: utf-8 -*-
"""`v2209-us4-pubmin2` 专属差分包门禁（**新脚本**，不改任何冻结件）。

本包 = `v2202-c5-cidfold`（父包）＋ 把 `RadiusSmallDirect` 里「每查询串行开销」的两项
删除**以正确形态**重新落地（唯一变量，见 `NOTES.md`）：

  A-①  `cS`（发布行）从 `oIX`（8 KB = 1024 float）迁到 `oRAW`（24 KB = 6144 float）
        容量证明：入口已闸 `tot8 <= 1024` 且 `nvu <= n <= NB`（2048）
        ⇒ `max_write_end = (nq-1)*kk8 + nvu < tot8 + nvu <= 3072 <= 6144`（12 KB 安全带）。
        `oRAW` 在解交错之后**再无任何读写** ⇒ WAR 安全；512 B 对齐 + `kk8 % 8 == 0`
        ⇒ 行基址恒 32 B 对齐。
  A-②  `segA`（判题 c2）的 `-1` 预填：**每查询一次** → **每核一次**
        （`if (segA) { Duplicate(cS, -1.0f, tot8i); PipeBarrier<PIPE_V>(); }`，删掉批次循环里
        每查询那条 `Duplicate`）。
  A-③  `!segA` 的压实**直写发布行**：删掉 `GatherMask` → `tmpf` → `Adds(cS[rowOff], tmpf…)`
        那条 32-lane 纯拷贝。**关键**：必须**逐查询交错**「洗本行 → 压实本行」；
        若"先把 `rem` 行全洗成 `-1`、再按 `t` 升序统一压实"，则命中数 `H > kk8` 时的溢出
        会落在**已经洗过、不会再洗**的下一行上 ⇒ `v2207-us4-pubmin` 的跨行踩踏 bug。
  B    `segA` 段指针 GM 标量读 3/查询 → 每个**段**一次（`px[]/px[+1]/py[]` 是常量表；
        钳位支仍直读并复位缓存）。

## 本脚本要证的六条（缺一即 FAIL）
  A. 静态账：4 文件 < 390 000 B；CRLF=0；`noinline`=5；3 个伴随文件与父包**逐字节相同**；
     `kernel diff` **恰好 12 个 hunk**，每个 hunk 都落在 12 个预登记区域之一且全部到齐；
     UB 的 `o*` 常量与父包**逐个相同**（`uEnd` 仍 166016 B）；新增代码行禁用原语 0 命中；
     `Adds(cS[` / `LocalTensor<float> tmpf` / `Duplicate(tmpf` / `Adds(cS[rowOff], tmpf` = 0。
  B. 语义：`bn ∈ {20, 40}` 双拓扑 × 逐字节 A/B（父包 vs 本包）。
  C. AGENTS §9-⑳：**逐核 `ok` 计数 + `Σnq == m` + 跑满 `bn` 个核**（`bn=40` 是判题拓扑）。
  D. 机制**真的执行了**（动态计数）：`!segA` 档 `row(洗行)==m ∧ pub(压实)==m ∧ pre==0`；
     `segA` 档 `pre==direct ∧ row==0 ∧ pub==0`；`B` 的 `a.px` GM 读必须**严格下降**；
     `segA` 钳位支（`scB >= bx`）**仍直读**且被真跑到。
  E. **对抗性用例的杀伤力自证**：同一批「稠密-前 / 稀疏 / 混合命中」用例喂给
     `v2207-us4-pubmin`，必须**大面积 DIFF**（若 v2207 也全绿，说明用例没有杀伤力、
     本包的 A==B 就是空证据）。v2207 只读，不动一个字节。
  F. 失败即 `RESULT: FAIL` 并列明细；`--static` / `--ab` / `--quick` / `--nobug` / `--keep` 可组合。

用法：
    python -X utf8 -B build/v2209_verify.py              # 全跑（约 2~4 分钟）
    python -X utf8 -B build/v2209_verify.py --static      # 只跑静态账
    python -X utf8 -B build/v2209_verify.py --quick       # 静态 + 3 档代表用例
    python -X utf8 -B build/v2209_verify.py --nobug       # 不跑 E（v2207 反证）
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

PKG = 'v2209-us4-pubmin2'
BASE = 'v2202-c5-cidfold'
BUG = 'v2207-us4-pubmin'
KD = os.path.join(ROOT, 'ops', 'radius')
KERN = 'op_kernel/radius.cpp'
UPL = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
       'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
CAP = 390000
OUTD = os.path.join(HERE, 'v2209_out')
os.makedirs(OUTD, exist_ok=True)
QUICK = '--quick' in sys.argv
KEEP = '--keep' in sys.argv
NOBUG = '--nobug' in sys.argv
DO_STATIC = ('--static' in sys.argv) or (not ('--ab' in sys.argv))
DO_AB = ('--ab' in sys.argv) or (not ('--static' in sys.argv))

# 三个包的 4 文件 md5（父包与 v2207 是冻结件，必须一字不动；本包是本次产物）
BASE_MD5 = {'op_host/radius.cpp': '3a9117f4cbec71b55c9dc38203abcd38',
            'op_kernel/radius.cpp': '9aa1f389486ca725695c75c85960a07e',
            'op_kernel/radius_tiling.h': '1036a15004028cf2b3069319c56a7618',
            'op_kernel/tiling_key_radius.h': 'afada4ae46bf3485043760dd0bd40bde'}
BUG_MD5 = '24e6109eead4ba5ad01461033a5898c7'
NEW_MD5 = '8aa6400ee6aac7a44b1006335abf05eb'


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


def md5(b):
    return hashlib.md5(b).hexdigest()


# ============================================================ 静态账
# 新增行里不许出现的原语（本项目踩过的全部死门）
FORBIDDEN = [
    (r'\bPRINTF\s*\(', 'PRINTF'),
    (r'\bprintf\s*\(', 'printf'),
    (r'\bgetenv\s*\(', 'getenv'),
    (r'\bSyncAll\s*\(', 'SyncAll'),
    (r'\bDataCopyPad\s*\(', 'DataCopyPad（新写路径必须走既有写回）'),
    (r'\bSetValue\s*\(', 'SetValue（大批标量写）'),
    (r'\bGetValue\s*\(', 'GetValue'),
    (r'\bGather\s*\(', 'Gather（段内新搬移）'),
    (r'\bDataCopy\s*\(', 'DataCopy（新 DMA）'),
    (r'\bCast\s*\(', 'Cast（新类型转换）'),
    (r'\b(__gm__|GlobalTensor)', 'GM 直接访存'),
    (r'\bnew\s|\bmalloc\s*\(', '堆分配'),
    (r'\bfloat\s*\(\s*\w*u\b', '无符号→浮点强转（AGENTS §4-7 会编译不过）'),
]

# 12 个预登记区域（每个 hunk 必须命中至少一个；12 个必须全部到齐）
HUNK_FP = [
    ('①tmpf-声明删除', '已无任何用户'),
    ('②cS迁oRAW', 'static_assert(1024u + NB <= NB * 3u'),
    ('③segA每核一次预填', 'Duplicate(cS, -1.0f, tot8i);'),
    ('④B-段指针缓存声明', 'int64_t cSeg = -1, cXb = 0, cXbe = 0, cPyN = 0;'),
    ('⑤屏障账注释改写', '屏障账（A-③ 的代价项）'),
    ('⑥!segA-逐查询洗行+压实', 'GatherMask(cS[rowOff].template ReinterpretCast<int32_t>()'),
    ('⑦Adds发布拷贝已删', 'Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i)'),
    ('⑧B-循环体用缓存', '判据用缓存（与 L3263 同式，只是不重读）'),
    ('⑨B-钳位支用缓存', 'xb  = cXb;'),
    ('⑩B-钳位复位缓存', 'cSeg = -1;'),
    ('⑪屏障注释-上批读mk8', '上一批 GatherMask 读 mk8 → 本查询覆写 mk8'),
    ('⑫屏障注释-CompareScalar', 'CompareScalar → 下面 GatherMask 读掩码'),
]

# 必须命中的结构锚点（count, 说明）
MUST_HAVE = [
    ('LocalTensor<float> cS  (TPosition::VECCALC, oRAW,       NB * 3u);', 1,
     'cS 落在 oRAW，长度 NB*3 = 6144 float'),
    ('static_assert(1024u + NB <= NB * 3u,', 1, '容量 static_assert 在场'),
    ('        Duplicate(cS, -1.0f, tot8i);', 1, 'A-② 每核一次预填'),
    ('if (segA) {', 2, 'A-② 的预填 if + segA 分支 else'),
    ('        Duplicate(cS[rowOff], -1.0f, kk8i);', 1, 'A-③ 逐查询洗本行'),
    ('GatherMask(cS[rowOff].template ReinterpretCast<int32_t>(),', 1, 'A-③ 压实直写本行'),
    ('const uint32_t mOff   = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;', 1,
     'A-③ 掩码偏移（!batchMask 时恒 0）'),
    ('int64_t cSeg = -1, cXb = 0, cXbe = 0, cPyN = 0;', 1, 'B 缓存声明'),
    ('while ((scB + 1) < a.by && cPyN <= qi) {', 1, 'B 段推进用缓存判据'),
    ('xb  = cXb;', 1, 'B 命中段用缓存'),
    ('xb  = a.px[scB];', 1, 'B 钳位支仍直读'),
    ('cSeg = -1;', 1, 'B 钳位复位缓存'),
    ('if (nq > 16) { return false; }', 1, '入口闸门（cS 容量前提）未动'),
    ('if (tot8 > 1024) { return false; }', 1, '入口闸门（cS 容量前提）未动'),
    ('static_assert(uEnd <= 188u * 1024u, "RadiusSmallDirect UB overflow");', 1, 'UB 上限'),
]

# 必须**消失**的东西（A-③/A-② 的删除物）
MUST_NOT = [
    ('Adds(cS[', '每查询 32-lane 发布拷贝'),
    ('LocalTensor<float> tmpf', '`tmpf` 声明（已无用户）'),
    ('Duplicate(tmpf', '父包每查询洗 `tmpf`'),
    ('Adds(cS[rowOff], tmpf', '父包发布拷贝本体'),
    ('Duplicate(cS[rowOff], -1.0f, tot8i)', '不该有的整段洗'),
    ('Duplicate(cS, -1.0f, kk8i)', '不该有的整段洗'),
]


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


def sec_static():
    print('== A. 静态账 ==')
    tot = 0
    for rel in UPL:
        b = rd(path(PKG, rel))
        tot += len(b)
        c = txt(path(PKG, rel))
        ncrlf = b.count(b'\r\n')
        ncr = b.count(b'\r')
        print('  %-34s %7d B  md5=%s  CRLF=%d CR=%d' % (rel, len(b), md5(b), ncrlf, ncr))
        if ncrlf or ncr:
            fail('%s 有 CRLF=%d / CR=%d（必须 0，AGENTS §7-1b）' % (rel, ncrlf, ncr))
    print('  合计 %d B / 上限 %d B（余 %d）' % (tot, CAP, CAP - tot))
    if tot >= CAP:
        fail('4 文件合计 %d B >= %d B（AGENTS §3-③）' % (tot, CAP))
    else:
        ok('4 文件 %d B < %d B' % (tot, CAP))
    if md5(rd(path(PKG, KERN))) != NEW_MD5:
        fail('本包 kernel md5 变了（预登记 %s）⇒ 与门禁跑的不是同一份' % NEW_MD5)
    else:
        ok('本包 kernel md5 = %s（与预登记一致）' % NEW_MD5)
    if md5(rd(path(BUG, KERN))) != BUG_MD5:
        fail('冻结件 %s 被改动了（md5 不再是 %s）' % (BUG, BUG_MD5))
    else:
        ok('冻结件 %s 逐字节未动（md5 %s）' % (BUG, BUG_MD5[:8]))

    # ---- 伴随文件必须与父包逐字节相同 ----
    for rel in UPL:
        if rel == KERN:
            continue
        if md5(rd(path(PKG, rel))) != BASE_MD5[rel]:
            fail('%s 与父包不逐字节相同（host/tiling 一改，`B` 与 `t0(B)` 就变了）' % rel)
        else:
            ok('%s 与父包逐字节相同' % rel)
    for rel in UPL:
        if md5(rd(path(BASE, rel))) != BASE_MD5[rel]:
            fail('父包 %s 被改动了（冻结区）' % rel)
    ok('父包 %s 4 文件全部未动' % BASE)
    host = txt(path(PKG, UPL[0]))
    if 'currentWorkspace[0] = 0;' not in host:
        fail('host 里找不到 `currentWorkspace[0] = 0`（workspace 严格 0 的红线）')

    # ---- 变体包必须自带 NOTES.md（AGENTS 远端交接硬性规则 4）----
    nb = os.path.join(KD, PKG, 'NOTES.md')
    if not os.path.exists(nb):
        fail('包内缺 NOTES.md（AGENTS 远端交接硬性规则 4）')
    else:
        nraw, ntx = rd(nb), txt(nb)
        print('  NOTES.md %d B  CRLF=%d' % (len(nraw), nraw.count(b'\r\n')))
        if nraw.count(b'\r\n') or nraw.count(b'\r'):
            fail('NOTES.md 有 CRLF/裸 CR')
        if len(nraw) < 3000:
            fail('NOTES.md 只有 %d B ⇒ 太薄（血统/唯一变量/预期/预登记判据都要写）' % len(nraw))
        for (needle, desc) in [(NEW_MD5, '本包 kernel md5'),
                               ('v2202-c5-cidfold', '血统包名'),
                               ('[UNVERIFIED]', '未验证标注'),
                               ('未发', '未发声明'),
                               ('预登记判据', '预登记判据')]:
            if needle not in ntx:
                fail('NOTES.md 缺「%s」（`%s`）' % (desc, needle))
        ctl = [c for c in ntx if ord(c) < 0x20 and c not in '\n\t']
        if ctl:
            fail('NOTES.md 里有 %d 个控制字符（AGENTS §7-1c 的反引号转义事故）' % len(ctl))
        ok('NOTES.md %d B：血统/md5/[UNVERIFIED]/未发/预登记判据齐备、无控制字符'
           % len(nraw))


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
        head = (b[j1] if j2 > j1 else '').strip()[:64]
        print('    %-9s 旧 L%-5d..%-5d (%d) → 新 L%-5d..%-5d (%d)   %s'
              % (t, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1, head))
    print('    ---- 合计 +%d −%d 行 ----' % (nad, ndel))
    if len(hunks) != 12:
        fail('hunk 数 = %d（预登记 = 12）' % len(hunks))
    else:
        ok('kernel diff **恰好 12 个 hunk**（10 处机制 + difflib 把相邻行切成 2 段）')
    used = set()
    for (t, i1, i2, j1, j2) in hunks:
        blk = '\n'.join(b[j1:j2]) if j2 > j1 else '\n'.join(a[i1:i2])   # 纯删 hunk 看旧行
        hit = [nm for (nm, fp) in HUNK_FP if fp in blk]
        if not hit:
            fail('hunk 新 L%d..%d 不属于任何预登记区域：%s' % (j1 + 1, j2, blk[:110]))
        used.update(hit)
    miss = [nm for (nm, _fp) in HUNK_FP if nm not in used]
    if miss:
        fail('预登记区域一次都没出现：%s' % miss)
    else:
        ok('12 个 hunk 覆盖全部 %d 个预登记区域' % len(HUNK_FP))

    # ---- 禁用原语：只看新增代码行 ----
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
            noted.append('%s(%d处注释)' % (name, len(cm)))
    ok('新增代码行禁用原语扫描：%d 类全部 0 命中%s'
       % (len(FORBIDDEN), ('（注释里点名：' + '、'.join(noted) + '）') if noted else ''))

    # ---- 结构锚点 ----
    kern = txt(path(PKG, KERN))
    bad = 0
    for (anchor, cnt, desc) in MUST_HAVE:
        n = kern.count(anchor)
        if n != cnt:
            fail('锚点（%s）命中 %d 次，期望 %d：%s' % (desc, n, cnt, anchor[:60]))
            bad += 1
    if not bad:
        ok('结构锚点 %d 条全部命中且次数正确' % len(MUST_HAVE))
    for (anchor, desc) in MUST_NOT:
        n = kern.count(anchor)
        if n != 0:
            fail('本该消失的东西还在（%s）× %d：%s' % (desc, n, anchor[:60]))
        else:
            ok('已消失：%s（`%s`）' % (desc, anchor[:44]))
    if kern.count('__attribute__((noinline))') != 5:
        fail('`noinline` 数 = %d（必须 5）' % kern.count('__attribute__((noinline))'))
    else:
        ok('`noinline` = 5（守恒）')

    # ---- 向量 op 账 ----
    def cnts(src):
        return dict(pv=src.count('PipeBarrier<PIPE_V>'),
                    pa=src.count('PipeBarrier<PIPE_ALL>'),
                    dup=len(re.findall(r'(?m)^\s*Duplicate\(', src)),
                    gm=len(re.findall(r'(?m)^\s*GatherMask\(', src)),
                    adds=len(re.findall(r'(?m)^\s*Adds\(', src)),
                    lines=src.count('\n'))
    cN, cB = cnts(kern), cnts(txt(path(BASE, KERN)))
    print('  向量 op 静态账：PIPE_V %d→%d、PIPE_ALL %d→%d、Duplicate %d→%d、'
          'GatherMask %d→%d、Adds %d→%d、换行数 %d→%d'
          % (cB['pv'], cN['pv'], cB['pa'], cN['pa'], cB['dup'], cN['dup'],
             cB['gm'], cN['gm'], cB['adds'], cN['adds'], cB['lines'], cN['lines']))
    if cN['gm'] != cB['gm']:
        fail('`GatherMask` 条数变了（%d→%d）⇒ 压实次数应当**守恒**（只是换了落点）'
             % (cB['gm'], cN['gm']))
    else:
        ok('`GatherMask` 条数守恒 %d（压实次数不变，只换落点）' % cN['gm'])
    if cN['dup'] != cB['dup']:
        fail('`Duplicate` 条数变了（%d→%d）⇒ 应当 −2 +2 抵消' % (cB['dup'], cN['dup']))
    else:
        ok('`Duplicate` 条数守恒 %d（−2：每查询洗 tmpf/整段；+2：每核一次/逐查询洗本行）'
           % cN['dup'])
    if cN['adds'] != cB['adds'] - 1:
        fail('`Adds` 条数 %d（期望 %d = 父包 −1）' % (cN['adds'], cB['adds'] - 1))
    else:
        ok('`Adds` %d→%d（删掉每查询一条 32-lane 发布拷贝）' % (cB['adds'], cN['adds']))
    if cN['pa'] != cB['pa']:
        fail('`PipeBarrier<PIPE_ALL>` 条数变了（%d→%d）⇒ 屏障纪律被动过'
             % (cB['pa'], cN['pa']))
    else:
        ok('`PipeBarrier<PIPE_ALL>` 条数不变（%d）' % cN['pa'])
    if not (cB['pv'] <= cN['pv'] <= cB['pv'] + 4):
        fail('`PipeBarrier<PIPE_V>` 条数 %d→%d（预期 +0..+4：预填 1 + 交错洗行 2）'
             % (cB['pv'], cN['pv']))
    else:
        ok('`PipeBarrier<PIPE_V>` %d→%d（+%d：预填每核 1 道 + `!segA` 交错洗行/压实 2 道）'
           % (cB['pv'], cN['pv'], cN['pv'] - cB['pv']))

    # ---- UB 账 ----
    ubN, ubB = ub_map(kern), ub_map(txt(path(BASE, KERN)))
    diff = [k for k in ubB if ubN.get(k) != ubB[k]]
    if diff:
        fail('UB 常量相对父包变动：%s' % diff[:6])
    else:
        ok('UB 的 %d 个 `o*` 常量与父包**逐个相同**（`uEnd` = %d B，余量 %d B）'
           % (len(ubB), ubN.get('uEnd', 0), 188 * 1024 - ubN.get('uEnd', 0)))
    if ubN.get('uEnd') != 166016:
        fail('`uEnd` 解析值 %d != 166016' % ubN.get('uEnd', -1))
    if ubN.get('oRAW', 0) + 24576 > ubB.get('oRAWH', 1 << 30):
        fail('`oRAW` 的 24 KB 与 `oRAWH` 重叠')
    else:
        ok('`oRAW` = %d..%d（24 KB = 6144 float）不与 `oRAWH` 重叠；cS 上界 3072 float 只用一半'
           % (ubN.get('oRAW', 0), ubN.get('oRAW', 0) + 24576))
    return tot


# ============================================================ B/C/D. A/B
DRVFIX = [
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = big.data() + PAD;\n'
     '    {   // [v2209_verify] 32 B 对齐（真机 GM 基址恒对齐；std::vector 不保证）\n'
     '        const uintptr_t u = (uintptr_t)o0;\n'
     '        o0 += (int64_t)((((uint32_t)32u - (uint32_t)(u & 31u)) & 31u) >> 3);\n'
     '    }'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (o0[-1 - (int64_t)t] != 424242 || o0[2 * E + (int64_t)t] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = o0[t]; }'),
]
CALL = '        RadiusRunRange<DD, FP16>(a);'
DIRECT = ('        // [v2209_verify] 真机 `radius()` 在 µs 四格做的**第一次**尝试（`entryFull = true`）\n'
          '        //   AGENTS §9-⑳：逐核 `ok` 计数 + `Σnq == m` 校验（判题拓扑 `bn=40` 必须过）\n'
          '        ++g_v2209_cores;\n'
          '        g_v2209_qsum += (long long)(a.q1 - a.q0);\n'
          '        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
          '            ++g_v2209_sdfalse;                                   // 本核 ok=0（回退同参实例）\n'
          '            RadiusRunRange<DD, FP16, true, false>(a);   // 自己拒了 ⇒ 真机回退的同参实例\n'
          '        } else {\n'
          '            ++g_v2209_sdtrue;                                    // 本核 ok=1（薄路径接住）\n'
          '        }')

KEYS = ['direct', 'pre', 'row', 'pub', 'clamp', 'pxread',
        'cores', 'sdtrue', 'sdfalse', 'qsum']
DUMP = ('namespace { struct V2209Dump { ~V2209Dump() {\n'
        '    fprintf(stderr, "STAT2209 direct=%lld pre=%lld row=%lld pub=%lld clamp=%lld '
        'pxread=%lld cores=%lld sdtrue=%lld sdfalse=%lld qsum=%lld\\n",\n'
        '        (long long)g_v2209_direct, (long long)g_v2209_pre, (long long)g_v2209_row,\n'
        '        (long long)g_v2209_pub, (long long)g_v2209_clamp,\n'
        '        (long long)g_v2209_pxread, (long long)g_v2209_cores,\n'
        '        (long long)g_v2209_sdtrue, (long long)g_v2209_sdfalse,\n'
        '        (long long)g_v2209_qsum); } } g_v2209_dump; }')
DECL = '\n'.join('static long long g_v2209_%s = 0;' % k for k in KEYS)

INSTR = {
    BASE: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2209_direct;', 1),
        (r'xb  = a\.px\[scB\];', '++g_v2209_pxread;', 2),
    ],
    PKG: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2209_direct;', 1),
        (r'Duplicate\(cS, -1\.0f, tot8i\);', '++g_v2209_pre;', 1),
        (r'Duplicate\(cS\[rowOff\], -1\.0f, kk8i\);', '++g_v2209_row;', 1),
        (r'GatherMask\(cS\[[^\n]*', '++g_v2209_pub;', 1),
        (r'xb  = a\.px\[scB\];', '++g_v2209_clamp;', 1),
        (r'if \(scB < a\.bx\) \{ cXb = a\.px\[scB\]; cXbe = a\.px\[scB \+ 1\]; \}',
         '++g_v2209_pxread;', 2),
    ],
    BUG: [
        (r'const int32_t kk8i = \(int32_t\)kk8;', '++g_v2209_direct;', 1),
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
    for (anch, code, cnt) in INSTR.get(pkg, []):
        core = inject(core, anch, code, cnt, '%s/%s' % (pkg, tag))
    parts = ['// auto-generated by build/v2209_verify.py  %s/%s' % (pkg, tag),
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
        if ln.startswith('STAT2209 '):
            d = {}
            for it in ln[len('STAT2209 '):].split():
                k, v = it.split('=')
                d[k] = int(v)
            return d
    return {}


# ------------------------------------------------------------ 用例
SX = 128.0        # 查询间距：`128*t`（t<=299 ⇒ 38272 < 65504）在 fp16 里**精确**
FAR = -30000.0    # 填充点基线（fp16 精确），与一切查询 >= 30000 远 ⇒ 恒不命中


def pat(n, kind, kk8):
    """精确命中数模式（`H[t]` = 查询 t 的命中数）。默认全 0。"""
    H = [0] * 64
    if kind == 'mix':                       # 稠密(>>kk8) / 空 / 3 / 巨大 / 尾块稠密
        H[0] = n // 4
        H[2] = 3
        H[3] = n // 3
        H[6] = 64
        H[14] = 64
    elif kind == 'mixend':                  # 稠密全压在**末尾行**
        H[6] = n // 3
        H[14] = n - n // 3 - 16
    elif kind == 'alldense':                # 每行都溢（bn=40 的 8 行全覆盖）
        for t in range(8):
            H[t] = n // 8
    elif kind == 'onemax':                  # 单查询吃满 n（最坏写出 = n）
        H[0] = n - 8
    elif kind == 'edge':                    # kk8-1 / kk8 / kk8+1 / 1 / 0
        H[0] = kk8
        H[1] = kk8 + 1
        H[2] = max(kk8 - 1, 1)
        H[3] = 1
    return H


def adv(name, n, d, k, kind, dtype='f32', m=300, r=2.0):
    """对抗 fixture：查询 t 在 `(SX*t, 0, 0)`；`H[t]` 个点**与查询同址**（距离 0 ⇒ 必命中）；
    其余点远离一切查询（⇒ 必不命中）⇒ `H[t]` 是**逐查询精确**的命中数，与浮点舍入无关。
    `m=300`：`bn=20` ⇒ 每核 15 条（末批 `rem=1`）；`bn=40` ⇒ 每核 7 条（末批 `rem=1`）。"""
    kk8 = (k + 7) & ~7
    H = pat(n, kind, kk8)
    s = sum(H)
    assert s <= n, (name, s, n)
    gy = np.zeros((m, d), np.float32)
    gy[:, 0] = np.float32(SX) * np.arange(m, dtype=np.float32)
    xs = []
    for t in range(64):
        if H[t]:
            xs.extend([[float(SX * t)] + [0.0] * (d - 1)] * H[t])
    for i in range(n - s):
        xs.append([FAR - SX * (i % 16)] + [0.0] * (d - 1))
    gx = np.asarray(xs, np.float32)
    assert gx.shape == (n, d), gx.shape
    assert len(xs) == n, (len(xs), n)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype=dtype)
    return (name, c, dict(n=n, m=m, d=d, k=k, dtype=dtype, bx=1, by=1,
                          hits=[H[t] for t in range(15)]))


def nat(name, n, m, d, k, r, dtype='f32', seed=7, half=4):
    """自然分布（0.5 格点云 + 半径 r）：命中数由数据决定，`half=4` 时是稠密档。"""
    G = ab.case_of
    c = G(name, n, m, d, k, r, dtype=dtype, seed=seed, half=half)
    return (name, c[1], dict(n=n, m=m, d=d, k=k, dtype=dtype, bx=1, by=1, hits=None))


def seg(name, n, m, d, k, r, dtype='f32', seed=7, bx=2, by=2, half=4):
    G = ab.case_of
    c = G(name, n, m, d, k, r, dtype=dtype, seed=seed, bx=bx, by=by, half=half)
    return (name, c[1], dict(n=n, m=m, d=d, k=k, dtype=dtype, bx=bx, by=by, hits=None))


def cases():
    cs = []
    # ⚠️ `m` 的选法不是随意的：`kk8 != kk`（k%8 != 0）时入口还要过
    #   `p0 = &o0[q0*kk]` 的 **32 B 对齐**（`q0*kk*8 % 32 == 0` ⇒ `q0*kk % 4 == 0`），
    #   而 `q0 = m*bid/bn`。`m=300 ∧ bn=20` ⇒ `q0 = 15*bid` ⇒ 只有 `bid%4==0` 的 5 个核对齐，
    #   其余 15 个核 fail-closed 回退（父包与本包**完全一致**地回退，A==B 仍成立，但那一格的
    #   机制计数被摊薄）。k%8!=0 的档一律用 `m=320` ⇒ `q0 = 16*bid` ⇒ 20/20 核全对齐。
    #   k%8==0（k=32/64）时 `q0*32*8 = 256*q0` 恒 32 B 对齐 ⇒ 保留 `m=300`（每核 15 条 ⇒
    #   末批 `rem=1`，正好压 `!batchMask` 那条路）。
    # ===== 组 A：`!segA`（bx=by=1）逐查询精确命中数对抗，m=300 =====
    cs.append(adv('A1-mix-n512-d2-k32-f32', 512, 2, 32, 'mix'))
    cs.append(adv('A2-mix-n1024-d2-k32-f32', 1024, 2, 32, 'mix'))
    cs.append(adv('A3-mix-n2048-d2-k32-f32', 2048, 2, 32, 'mix'))
    cs.append(adv('A4-mix-n2048-d3-k32-f32', 2048, 3, 32, 'mix'))
    cs.append(adv('A5-mix-n2048-d2-k7-f32', 2048, 2, 7, 'mix', m=320))
    cs.append(adv('A6-mix-n2048-d2-k32-f16', 2048, 2, 32, 'mix', dtype='f16'))
    cs.append(adv('A7-mix-n2048-d3-k7-f16', 2048, 3, 7, 'mix', dtype='f16', m=320))
    cs.append(adv('A8-mix-n1024-d2-k64-f32', 1024, 2, 64, 'mix'))
    cs.append(adv('A9-end-n2048-d2-k32-f32', 2048, 2, 32, 'mixend'))
    cs.append(adv('A10-end-n512-d2-k7-f32', 512, 2, 7, 'mixend', m=320))
    cs.append(adv('A11-all-n2048-d2-k32-f32', 2048, 2, 32, 'alldense'))
    cs.append(adv('A12-all-n512-d2-k7-f32', 512, 2, 7, 'alldense', m=320))
    cs.append(adv('A13-all-n1024-d2-k32-f16', 1024, 2, 32, 'alldense', dtype='f16'))
    cs.append(adv('A14-max-n2048-d2-k7-f32', 2048, 2, 7, 'onemax', m=320))
    cs.append(adv('A15-max-n2048-d3-k32-f16', 2048, 3, 32, 'onemax', dtype='f16'))
    cs.append(adv('A16-edge-n1024-d2-k32-f32', 1024, 2, 32, 'edge'))
    cs.append(adv('A17-edge-n1024-d2-k7-f32', 1024, 2, 7, 'edge', m=320))
    cs.append(adv('A18-sparse-n512-d2-k32-f32', 512, 2, 32, 'mix'))
    # ===== 组 N：自然稠密云（同样落 `!segA`）=====
    cs.append(nat('N1-dense-n2048-d2-k32-f32-m300', 2048, 300, 2, 32, 2.0, seed=1101))
    cs.append(nat('N2-dense-n2048-d2-k7-f32-m320', 2048, 320, 2, 7, 2.0, seed=1102))
    cs.append(nat('N3-dense-n1024-d3-k32-f16-m300', 1024, 300, 3, 32, 2.0, seed=1103,
                  dtype='f16'))
    cs.append(nat('N4-dense-n2048-d2-k32-f32-m40', 2048, 40, 2, 32, 2.0, seed=1104))
    cs.append(nat('N5-dense-n2048-d2-k32-f16-m40', 2048, 40, 2, 32, 2.0, seed=1105,
                  dtype='f16'))
    # ===== 组 S：`segA` 回归（c2/c8，A-② + B）=====
    cs.append(seg('S1-c2-n1000-k4-sp-m40', 1000, 40, 2, 4, 6.0, seed=1201))
    cs.append(seg('S2-c2-n2048-k8-de-m40', 2048, 40, 2, 8, 2.0, seed=1202))
    cs.append(seg('S3-c2-n512-k32-de-m300', 512, 300, 2, 32, 2.0, seed=1203))
    cs.append(seg('S4-c2-clamp-bx2by4-n800-k4', 800, 40, 2, 4, 2.0, seed=1204, bx=2, by=4))
    cs.append(seg('S5-c8-bx1by4-n1024-k32-f16', 1024, 40, 2, 32, 2.0, seed=1205,
                  dtype='f16', bx=1, by=4))
    # ===== 组 M：ms 三格（本包必须**休眠**，direct=0）=====
    cs.append(nat('M1-c4-typ', 20000, 2048, 2, 64, 0.060, seed=1301, half=400))
    cs.append(nat('M2-c6-typ', 4096, 2048, 2, 32, 0.126, seed=1302, half=400))
    return cs


GROUP_A = 18          # 前 18 档是"精确命中数对抗"


def sec_ab():
    print('== B/C/D. bn=20 / bn=40 双拓扑 A/B（%s vs %s）+ 机制触发计数 =='
          % (BASE, PKG))
    exB = build(BASE, 'base')
    exN = build(PKG, 'new')
    cs = cases()
    print('  用例档数 = %d' % len(cs))
    if len(cs) != 30:
        fail('用例档数 = %d（预登记 30 档）' % len(cs))
    if QUICK:
        keep = ('A3-mix-n2048-d2-k32-f32', 'A11-all-n2048-d2-k32-f32',
                'S3-c2-n512-k32-de-m300')
        cs = [c for c in cs if c[0] in keep]
    tot = dict(direct=0, pre=0, row=0, pub=0, clamp=0, px_b=0, px_n=0,
               ok=0, cores=0, bad=0, nseg=0, nnseg=0, dormant=0)
    bad = 0
    keepA = {}          # 组 A 的 A==B 结论，留给 E 用
    for bn in (20, 40):
        print('  ---- bn=%d ----' % bn)
        for (name, c, meta) in cs:
            oA = os.path.join(OUTD, 'ab.%s.b%d.A.txt' % (name, bn))
            oB = os.path.join(OUTD, 'ab.%s.b%d.B.txt' % (name, bn))
            rA, eA = ab.run(exB, c, oA, bn)
            rB, eB = ab.run(exN, c, oB, bn)
            if rA is None or rB is None:
                fail('%-28s bn=%d 运行失败 A=%s B=%s' % (name, bn, eA[-90:], eB[-90:]))
                bad += 1
                continue
            sA, sN = stat_of(eA), stat_of(eB)
            same = (rA == rB)
            if not same:
                lim = min(len(rA), len(rB))
                p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
                fail('%-28s bn=%d 输出不一致 @ %d（%s）'
                     % (name, bn, p, ab.cmp_bytes(rA, rB)))
                bad += 1
            if name.startswith('M'):
                keepA[(name, bn)] = None
            else:
                keepA[(name, bn)] = (rA, rB, same)
            m_exp = meta['m']
            # ---- AGENTS §9-⑳：跑满 bn 个核 + Σnq == m ----
            if sN.get('cores', 0) != bn:
                fail('%-28s bn=%d 只跑了 %d 个核（blockDim=%d）'
                     % (name, bn, sN.get('cores', 0), bn))
            if sN.get('qsum', 0) != m_exp:
                fail('%-28s bn=%d `Σnq`=%d != m=%d' % (name, bn, sN.get('qsum', -1), m_exp))
            direct, pre = sN.get('direct', 0), sN.get('pre', 0)
            row, pub = sN.get('row', 0), sN.get('pub', 0)
            clamp = sN.get('clamp', 0)
            tot['px_b'] += sA.get('pxread', 0)
            tot['px_n'] += sN.get('pxread', 0)
            tot['clamp'] += clamp
            is_segA = (pre == direct and direct > 0) or name.startswith(('S1', 'S2', 'S3'))
            # ---- ms 三档：结构外，必须一次不进 ----
            if name.startswith('M'):
                tot['dormant'] += 1
                if direct != 0 or sA.get('direct', 0) != 0:
                    fail('%-28s bn=%d ms 档应一次不进薄路径（direct 父=%d 子=%d）'
                         % (name, bn, sA.get('direct', 0), direct))
                print('    %-28s bn=%-2d A==B:%-5s direct=0/0（n>2048 ⇒ 入口拒绝，本包休眠）'
                      % (name, bn, same))
                continue
            if sN.get('sdfalse', 0) != 0:
                fail('%-28s bn=%d 有 %d 个核 ok=0（薄路径回退）⇒ 本格收益归零'
                     % (name, bn, sN.get('sdfalse', 0)))
            if direct == 0:
                fail('%-28s bn=%d 一次都没进薄路径（direct=0）⇒ 本档无覆盖价值' % (name, bn))
                continue
            tot['direct'] += direct
            tot['pre'] += pre
            tot['row'] += row
            tot['pub'] += pub
            tot['ok'] += sN.get('sdtrue', 0)
            tot['cores'] += sN.get('cores', 0)
            tot['bad'] += sN.get('sdfalse', 0)
            # ---- D. 机制执行计数（每档都要对）----
            if pre == 0:
                # `!segA`：逐查询洗行 + 逐查询压实，一次不少
                tot['nnseg'] += 1
                if row != m_exp:
                    fail('%-28s bn=%d `!segA` 洗行 %d 次 != m=%d（每查询必须恰好 1 次）'
                         % (name, bn, row, m_exp))
                if pub != m_exp:
                    fail('%-28s bn=%d `!segA` 压实 %d 次 != m=%d' % (name, bn, pub, m_exp))
            else:
                tot['nseg'] += 1
                if pre != direct:
                    fail('%-28s bn=%d A-② 预填 %d 次 != 进路径的核 %d 个（应每核恰好 1 次）'
                         % (name, bn, pre, direct))
                if row != 0 or pub != 0:
                    fail('%-28s bn=%d `segA` 档不该走 A-③ 逐查询洗/直写（row=%d pub=%d）'
                         % (name, bn, row, pub))
            if name.startswith('S4') and clamp == 0:
                fail('%-28s bn=%d B 的钳位支一次没跑到（clamp=0）⇒ 兜底未验' % (name, bn))
            if name.startswith('S') and not name.startswith('S4') and clamp != 0:
                fail('%-28s bn=%d 不该进钳位支（clamp=%d）' % (name, bn, clamp))
            print('    %-28s bn=%-2d A==B:%-5s ok=%d/%d Σnq=%-4d pre=%-3d row=%-4d pub=%-4d '
                  'clamp=%-2d px=%d/%d'
                  % (name, bn, same, sN.get('sdtrue', 0), sN.get('cores', 0),
                     sN.get('qsum', -1), pre, row, pub, clamp,
                     sA.get('pxread', 0), sN.get('pxread', 0)))
    print('  ---- 汇总 ----')
    print('    进薄路径的核 %d 个；`!segA` 档 %d 个（洗行 %d 次 + 压实 %d 次）；'
          '`segA` 档 %d 个（预填 %d 次 = 进路径核数）'
          % (tot['ok'], tot['nnseg'], tot['row'], tot['pub'], tot['nseg'], tot['pre']))
    print('    `a.px[scB]` GM 标量读：父包 %d 次 → 本包 %d 次（省 %d 次 = %.1f%%）；'
          'B 钳位支真跑 %d 次'
          % (tot['px_b'], tot['px_n'], tot['px_b'] - tot['px_n'],
             100.0 * (tot['px_b'] - tot['px_n']) / max(1, tot['px_b']), tot['clamp']))
    if tot['row'] == 0 or tot['pub'] == 0:
        fail('全表 A-③（逐查询洗行/压实）执行 0 次 ⇒ 机制没跑')
    else:
        ok('A-③ 真跑：洗行 %d 次、压实 %d 次（`!segA` %d 档）'
           % (tot['row'], tot['pub'], tot['nnseg']))
    if tot['pre'] == 0:
        fail('全表 A-②（每核一次预填）执行 0 次 ⇒ 机制没跑')
    else:
        ok('A-② 真跑 %d 次（`segA` %d 档，每核恰好 1 次）' % (tot['pre'], tot['nseg']))
    if tot['px_b'] == 0:
        fail('父包 `a.px[scB]` 计数为 0 ⇒ 插桩没命中，B 的比较无效')
    elif tot['px_n'] >= tot['px_b']:
        fail('B 没有减少 `a.px` GM 读（%d → %d）' % (tot['px_b'], tot['px_n']))
    else:
        ok('B 生效：`a.px` GM 标量读 %d → %d（省 %.1f%%）'
           % (tot['px_b'], tot['px_n'],
              100.0 * (tot['px_b'] - tot['px_n']) / tot['px_b']))
    if bad:
        fail('%d 个 A/B 不一致' % bad)
    else:
        ok('全部 %d 档 × 2 拓扑：输出逐字节相同' % len(cs))
    return exB, exN, cs, keepA


# ============================================================ E. v2207 反证
def sec_bug(cs, keepA):
    print('== E. 对抗用例的**杀伤力自证**：同一批用例喂给 %s（只读冻结件）==' % BUG)
    if md5(rd(path(BUG, KERN))) != BUG_MD5:
        fail('%s 被改动了 ⇒ 反证无效' % BUG)
        return
    exG = build(BUG, 'bug')
    sel = [c for c in cs if c[0].startswith(('A', 'N'))][:12]
    ndiff, ncmp = 0, 0
    for bn in (20, 40):
        for (name, c, meta) in sel:
            if (name, bn) not in keepA or keepA[(name, bn)] is None:
                continue
            rA, _rB, same = keepA[(name, bn)]
            oG = os.path.join(OUTD, 'bug.%s.b%d.txt' % (name, bn))
            rG, eG = ab.run(exG, c, oG, bn)
            if rG is None:
                fail('%-28s bn=%d v2207 运行失败：%s' % (name, bn, eG[-90:]))
                continue
            sG = stat_of(eG)
            sameG = (rA == rG)
            ncmp += 1
            if not sameG:
                ndiff += 1
            print('    %-28s bn=%-2d 父包 vs v2207: %-12s （v2207 direct=%d）'
                  % (name, bn, '同' if sameG else ab.cmp_bytes(rA, rG),
                     sG.get('direct', 0)))
    print('    v2207 在 %d 档里 DIFF %d 档' % (ncmp, ndiff))
    bar_cmp, bar_diff = (4, 4) if QUICK else (16, 12)
    if ncmp < bar_cmp:
        fail('反证只跑了 %d 档（< %d）⇒ 证据太薄' % (ncmp, bar_cmp))
    elif ndiff < bar_diff:
        fail('v2207 只 DIFF %d 档（< %d）⇒ 这些用例**没有杀伤力**，本包的 A==B 是空证据'
             % (ndiff, bar_diff))
    else:
        ok('同一批用例：本包 100%% 与父包逐字节相同，而 v2207 在 %d/%d 档 DIFF '
           '⇒ 用例有杀伤力、本包的相同不是空证据' % (ndiff, ncmp))


def main():
    print('=' * 100)
    print('%s 差分门禁（父包 %s；唯一变量 = A-①②③ 正确形态 + B；反证件 %s）'
          % (PKG, BASE, BUG))
    print('=' * 100)
    tot = sec_static() if DO_STATIC else 0
    if DO_AB:
        exB, exN, cs, keepA = sec_ab()
        if not NOBUG:
            sec_bug(cs, keepA)
    print('')
    if FAILS:
        print('RESULT: FAIL  （%d 项）' % len(FAILS))
        for f in FAILS:
            print('  - ' + f)
        return 1
    print('RESULT: PASS   4 文件 %d B；静态 12 hunk/UB/原语 + bn=20/40 双拓扑 A/B + '
          '逐核 ok + Σnq + 机制触发计数 + v2207 反证' % tot)
    return 0


sys.exit(main())
