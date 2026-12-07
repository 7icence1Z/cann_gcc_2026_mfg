# -*- coding: utf-8 -*-
"""[v2262 · c4 排序账 + 五相操作数普查]

目的（M1）：把 c4 的 647 cyc/q 残差钉死。三个问题：
  ① `RadiusSortCalib` 跑几次？（`spNmax` 在 L4889 初始化、L4963 调用 ⇒ 推测一次，要实测）
  ② `RadiusSortPoolG` 每格几次？输入 `al` 的分布？（probe8 的 `sort32=1157`/核 ÷26.5 格 = 43.7 次/格，
     与"排 248 项只需 8 次 Sort32"矛盾 5.5 倍 ⇒ 必须分清 Sort32 来自池排还是自检）
  ③ S1–S5 五相各自的 op 数 / DMA 数 / 屏障数。

做法：完全沿用 `probe8.py` 的行首前缀插桩机制（不包裹调用），**额外**加 5 个点式计数器
（池排 / 自检 / 三处 `RadiusSortGP` / `RadiusSort256`）+ `al` 分桶直方图 + `SyncAll`/`PipeBarrier` 归类。
探针体插在 `RadiusSortPoolG` 之前（probe8 插在 `RadiusGlobalCSR` 前，但本脚本的计数点更早，必须前移）。

用法：`python -B build/v2262_c4_sortcount/probe_v2262.py`
产物：`build/v2262_c4_sortcount/_v2262.log`
"""
import importlib.util
import io
import os
import re
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2262-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2262_c4_sortcount', '_v2262.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

OPS = ['Adds', 'Mul', 'Add', 'Sub', 'CompareScalar', 'GatherMask', 'Gather', 'Cast',
       'Duplicate', 'GetValue', 'SetValue', 'DataCopyPad', 'DataCopy', 'Sort32', 'MrgSort',
       'SyncAll', 'PipeBarrier', 'Sort256', 'Other']
NREG = 6
NCNT = NREG * len(OPS)
NSITE = 12                      # 点式计数 + al 桶
RE_HDR = re.compile(r'//\s*=+\s*阶段\s*([1-6])\s*[：:]')
RE_OTHER = r'\b(Select|Mins|Maxs|Abs|Exp|Sqrt|Reciprocal|Div|Lerp|Not|And|Or)\s*\('
RE_OPS = [(n, re.compile(r'^\s*' + n + r'\s*[<(]')) for n in
          ('Adds', 'Mul', 'Add', 'Sub', 'CompareScalar', 'GatherMask', 'Gather', 'Cast',
           'Duplicate', 'DataCopyPad', 'DataCopy', 'Sort32', 'MrgSort')]
RE_GV = re.compile(r'^\s*(?:const\s+|auto\s+)?[\w:<>]+\s+\w+\s*=.*\.(GetValue|SetValue)\s*\(')

GLOB = r'''
// ===== [v2262] 点式计数 + al 直方图 + 分相 op census（临时探针包，正式包零字节） =====
static long long gC[__NCNT__];
static long long gS[__NSITE__];
static inline void PBC(int k) { __sync_fetch_and_add(&gC[k], 1LL); }
static inline void PSC(int k) { __sync_fetch_and_add(&gS[k], 1LL); }
static inline void PBAL(int v) {
    int b = (v <= 64) ? 0 : ((v <= 128) ? 1 : ((v <= 256) ? 2 : ((v <= 512) ? 3 : 4)));
    __sync_fetch_and_add(&gS[6 + b], 1LL);
    __sync_fetch_and_add(&gS[11], (long long)v);
}
static long long gM[5] = {-1, -1, -1, -1, -1};
struct V2262Dump {
    ~V2262Dump() {
        FILE *f = (FILE *)fopen("__LOG__", "a");
        if (!f) { return; }
        fprintf(f, "META n=%ld m=%ld k=%ld D=%ld f16=%ld\n",
                gM[0], gM[1], gM[2], gM[3], gM[4]);
        fprintf(f, "OPS");
        for (int i = 0; i < __NCNT__; ++i) { fprintf(f, " %lld", gC[i]); }
        fprintf(f, "\nSITE");
        for (int i = 0; i < __NSITE__; ++i) { fprintf(f, " %lld", gS[i]); }
        fprintf(f, "\n");
        fclose(f);
    }
} gV2262Dump;
'''

SITES = [
    # (名字, 锚串, 插在锚行**之前**的独立一行) —— 锚行原文一字不动，
    # 否则会撞上 `run_suite.build_exe` 自己的插桩锚点（L216）。
    ('poolG', 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }',
     'PBAL(al); PSC(0);'),
    ('calib', 'spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);',
     'PSC(1);'),
    ('sortGP_pool', 'LocalTensor<float> res = RadiusSortGP<DD>(u, u.dd, sramp.template ReinterpretCast<uint32_t>(), n);',
     'PSC(2);'),
    ('sortGP_calib', 'LocalTensor<float> res = RadiusSortGP<DD>(u, u.dd, u.hits.template ReinterpretCast<uint32_t>(), nn);',
     'PSC(3);'),
    ('sort256', 'RadiusSort256<DD>(u, u.dd, u.qTot.template ReinterpretCast<uint32_t>());',
     'PSC(4);'),
]


def mark_comments(lines):
    out = [True] * (len(lines) + 1)
    dock = False
    for i, s in enumerate(lines, 1):
        t2 = s.strip()
        if dock:
            if '*/' in t2:
                dock = False
            out[i] = True
            continue
        if t2.startswith('/*'):
            if '*/' not in t2:
                dock = True
            out[i] = True
            continue
        out[i] = (t2 == '' or t2.startswith('//'))
    return out


def main():
    if os.path.exists(LOG):
        os.remove(LOG)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    lines = t.split('\n')

    # 探针体插在 `RadiusSortPoolG` 之前：本脚本的计数点在 L3819，比 probe8 的锚点更早
    gpos = None
    for i, s in enumerate(lines, 1):
        if s.startswith('__aicore__ inline void RadiusSortPoolG('):
            gpos = i
            break
    assert gpos is not None, 'RadiusSortPoolG 头部未找到'
    gline = gpos

    nsite = 0
    lines = t.split('\n')
    for name, a, pre in SITES:
        cand = [i for i, s in enumerate(lines) if a in s]
        assert len(cand) == 1, ('锚串 %s 命中 %d 行' % (name, len(cand)))
        i = cand[0]
        ind = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
        lines.insert(i, ind + pre)
        nsite += 1
    t = '\n'.join(lines)
    lines = t.split('\n')
    com = mark_comments(lines)

    # 分相
    reg = [0] * (len(lines) + 1)
    cur = 0
    for i, s in enumerate(lines, 1):
        m = RE_HDR.search(s)
        if m:
            cur = int(m.group(1))
        reg[i] = cur

    hits, skipped = {}, []
    for i, s in enumerate(lines):
        ln = i + 1
        if com[ln] or ln < gline:
            continue
        op = None
        for name, rx in RE_OPS:
            if rx.match(s):
                op = name
                break
        if op is None:
            st = s.strip()
            if 'AscendC::SyncAll(' in st:
                op = 'SyncAll'
            elif 'PipeBarrier<' in st:
                op = 'PipeBarrier'
            elif 'RadiusSort256<' in st and 'inline' not in st:
                op = 'Sort256'
            elif RE_GV.match(s):
                op = 'GetValue' if '.GetValue' in s else 'SetValue'
            elif re.search(RE_OTHER, s) and st[:1].isalpha():
                op = 'Other'
        if op is None:
            continue
        j = i - 1
        while j >= 0 and com[j + 1]:
            j -= 1
        prev = lines[j].strip() if j >= 0 else ';'
        if not (prev.endswith('{') or prev.endswith(';') or prev.endswith('}')):
            skipped.append((ln, op, prev[:56]))
            continue
        hits[ln] = (reg[ln], op)

    idx = {o: k for k, o in enumerate(OPS)}
    for ln in sorted(hits, reverse=True):
        r, op = hits[ln]
        lines[ln - 1] = 'PBC(%d); %s' % ((r % NREG) * len(OPS) + idx[op], lines[ln - 1])
    t = '\n'.join(lines)

    glob = GLOB.replace('__NCNT__', str(NCNT)).replace('__NSITE__', str(NSITE)) \
               .replace('__LOG__', LOG.replace('\\', '/'))
    # ⚠️ 必须插到 `template <int DD>` **之前**，否则那条 template 会罩住探针体
    k = gpos - 1                       # 0-based：函数签名行
    while k > 0 and lines[k - 1].lstrip().startswith('template'):
        k -= 1
    assert lines[k].strip() != '', 'GLOB 落点异常'
    lines.insert(k, glob)
    t = '\n'.join(lines)

    ENT = 'if (a.bid < 0 || a.bid >= 40) { return false; }'
    assert t.count(ENT) == 1
    t = t.replace(ENT, ENT + '\n    { gM[0] = (long)a.n; gM[1] = (long)a.m;'
                             ' gM[2] = (long)a.k; gM[3] = (long)(DD == 3 ? 3 : 2);'
                             ' gM[4] = FP16 ? 1 : 0; }', 1)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)

    print('[v2262] 点式计数 %d 处；op 插桩 %d 行（>= L%d），跳过 %d 行'
          % (nsite, len(hits), gline, len(skipped)))
    for ln, op, prev in skipped[:10]:
        print('   skip L%-5d %-13s prev=%r' % (ln, op, prev))

    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.CASES[:] = [
        ('v2262-c4', 24576, 25600, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('v2262-c5', 57344, 5120, 3, 64, 6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ]
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    shutil.rmtree(DST, ignore_errors=True)

    if not os.path.exists(LOG):
        print('!! 没有日志：编译或运行失败')
        return rc
    L = [x.strip() for x in io.open(LOG, encoding='utf-8') if x.strip()]
    rows, i = [], 0
    while i < len(L):
        if L[i].startswith('META') and i + 2 < len(L) and L[i + 1].startswith('OPS ') and L[i + 2].startswith('SITE '):
            rows.append((dict(x.split('=') for x in L[i].split()[1:]),
                         [int(x) for x in L[i + 1].split()[1:]],
                         [int(x) for x in L[i + 2].split()[1:]]))
            i += 3
        else:
            i += 1
    tot = {}
    for m, v, s in rows:
        key = (int(m['D']), int(m['f16']))
        a = tot.setdefault(key, ([0] * NCNT, [0] * NSITE))
        for k in range(NCNT):
            a[0][k] += v[k]
        for k in range(NSITE):
            a[1][k] += s[k]

    SN = ['池排 RadiusSortPoolG 次数', '自检 RadiusSortCalib 次数',
          'RadiusSortGP 调用(池排内)', 'RadiusSortGP 调用(自检内)', 'RadiusSort256 次数',
          '(未用 s[5])', 'al<=64', 'al 65..128', 'al 129..256', 'al 257..512', 'al>512', 'Σal(池排)']
    for key in sorted(tot):
        a, s = tot[key]
        print('\n===== D=%d f16=%d —— 40 核合计（点式） =====' % key)
        for k, n in enumerate(SN):
            print('  %-26s %d' % (n, s[k]))
        if s[0]:
            print('  %-26s %.2f 次/格' % ('池排/格（假设 40 核共 1060 格）', s[0] / 1060.0))
            print('  %-26s %.1f' % ('平均 al', s[11] / float(s[0])))
        print('\n----- 分相 op 次数（40 核合计） -----')
        print('%-24s' % 'op' + ''.join('%-9s' % ('R%d' % r) for r in range(NREG)))
        for k, op in enumerate(OPS):
            row = [a[(r % NREG) * len(OPS) + k] for r in range(NREG)]
            if sum(row):
                print('%-24s' % op + ''.join('%-9d' % x for x in row))
    print('\n[R0=辅助函数区(排序/自检) R1..R5=阶段1..5；桶 5=al>512]')
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)
