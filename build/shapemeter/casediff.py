# -*- coding: utf-8 -*-
"""casediff —— 逐用例、逐核数（bn=1/3/7/40）对比两个 kernel 输出是否逐位相同。

为什么自己写：`radius_hostsim.py --all` 只报「一致/不一致」的总数，不落盘每个用例的输出，
而 `v198/v199` 的验收要求是「by==1 的用例逐字节不变」+「by>1 的用例变了几条、每条差几个元素」。

做法（不改任何共享工具）：把 `tools/radius_hostsim.py` 当模块导入，取出它的 PRELUDE/HELPER/
HALF_REF/DRIVER 与 `extract_core()`，在 DRIVER 的 `check()` 开头插入一个 dump 调用，
把每个用例在 bn∈{1,3,7,40} 下的 (size, FNV-1a 64 位哈希) 打到 stdout；B>1 的用例连数组一起打。
两个 kernel 各编译一份、各跑一遍，然后逐 (用例序号, bn) 比对。

用法：
    python build/shapemeter/casediff.py --base ops/radius/v115-suffixlocal \
        --cmp ops/radius/v198-localj [--cmp ops/radius/v199-localboth ...]
输出：build/shapemeter/_casediff.txt（同时打屏）
"""
from __future__ import annotations
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / 'build' / 'shapemeter' / '_casediff_work'

DUMP_FN = r'''
// ===== casediff: 逐用例落盘 kernel 输出 =====
static int g_dci = 0;
static void dump_case(const CaseIn& c, const char* tag) {
    for (int bn : {1, 3, 7, 40}) {
        std::vector<int64_t> got;
        if (c.D == 3) {
            if (c.fp16) run_kernel<3, true>(c, got, bn);
            else        run_kernel<3, false>(c, got, bn);
        } else {
            if (c.fp16) run_kernel<2, true>(c, got, bn);
            else        run_kernel<2, false>(c, got, bn);
        }
        unsigned long long h = 1469598103934665603ULL;
        for (size_t t = 0; t < got.size(); ++t) {
            h ^= (unsigned long long)got[t];
            h *= 1099511628211ULL;
        }
        printf("DUMP %d %d %s D%lld K%lld M%lld N%lld B%lld r%.9g ign%d fp16%d sz%zu h%016llx",
               g_dci, bn, tag, (long long)c.D, (long long)c.K, (long long)c.M, (long long)c.N,
               (long long)c.B, (double)c.r, (int)c.ign, (int)c.fp16, got.size(), h);
        printf(" px");
        for (size_t q = 0; q < c.px.size(); ++q) printf(",%lld", (long long)c.px[q]);
        printf(" py");
        for (size_t q = 0; q < c.py.size(); ++q) printf(",%lld", (long long)c.py[q]);
        if (c.B > 1) {
            printf(" vals");
            for (size_t t = 0; t < got.size(); ++t) printf(",%lld", (long long)got[t]);
        }
        printf("\n");
    }
    ++g_dci;
}
'''

ANCHOR = 'static void check(const CaseIn& c, const char* tag) {'
CALL_ANCHOR = ANCHOR + '\n    ++g_cases;'

# 可选字段注入：`RadiusCoreArgs` 里新加的成员，由 tools/radius_ref.py 的 STUB_FIELDS 统一登记。
# 规则：**只有被对拍的 kernel 的结构体里真的声明了这个成员才注入** ⇒ 老 kernel（v115 没有 `float r;`）
# 的驱动逐字节不变，历史读数不受影响；新 kernel（v202 起有 `float r;`）自动拿到 `a.r = c.r;`。
# 插在 `a.r2 = ...` 之后，保证与 host 的 SetTiling 同序（r 原值 + r2 = host 口径的平方）。
OPTIONAL_ANCHOR = re.compile(r'^(\s*)a\.r2\s*=.*$', re.M)


def load_ref():
    spec = importlib.util.spec_from_file_location(
        'radius_ref_mod', ROOT / 'tools' / 'radius_ref.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def inject_optional_fields(core: str, drv: str):
    """按 STUB_FIELDS 把结构体真的声明了的可选成员补进驱动；返回 (drv, 注入的行)。"""
    ref = load_ref()
    injected = []
    for name, member_re, stmt, _src in ref.STUB_FIELDS:
        if re.search(member_re, core) is None:
            continue                      # kernel 没这个成员 ⇒ 一个字都不改
        if re.search(r'\ba\.' + re.escape(name) + r'\s*=', drv):
            continue                      # 驱动自己已经填了
        m = OPTIONAL_ANCHOR.search(drv)
        if m is None:
            raise SystemExit('驱动里找不到 `a.r2 = ...` 锚点，无法注入 %r' % stmt)
        drv = drv[:m.start()] + m.group(0) + '\n' + m.group(1) + stmt + drv[m.end():]
        injected.append(stmt)
    return drv, injected


def load_hs():
    spec = importlib.util.spec_from_file_location(
        'radius_hostsim_mod', ROOT / 'tools' / 'radius_hostsim.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def build_and_run(kernel: Path, outdir: Path, tag: str) -> list:
    hs = load_hs()
    core = hs.extract_core(str(kernel))
    drv = (hs.DRIVER
           .replace('__G_SEG__', '1')
           .replace('__G_POLICY__', '0')
           .replace('__G_CAPR__', '456')
           .replace('__SEG_ASSIGN__', 'a.seg = c.ign;'))
    if ANCHOR not in drv or CALL_ANCHOR not in drv:
        raise SystemExit('DRIVER 结构变了，锚点找不到：%r / %r' % (ANCHOR, CALL_ANCHOR))
    drv, injected = inject_optional_fields(core, drv)
    print('  [stub] 可选字段注入：%s'
          % ('、'.join(injected) if injected else '无（该 kernel 的结构体没有这些成员）'))
    drv = drv.replace(ANCHOR, DUMP_FN + '\n' + ANCHOR, 1)
    drv = drv.replace(CALL_ANCHOR, CALL_ANCHOR + '\n    dump_case(c, tag);', 1)

    outdir.mkdir(parents=True, exist_ok=True)
    src = outdir / ('sim_%s.cpp' % tag)
    exe = outdir / ('sim_%s.exe' % tag)
    src.write_text(hs.PRELUDE + hs.HELPER + hs.HALF_REF + core + drv, encoding='utf-8')
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', str(exe), str(src)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('[%s] 编译失败:\n%s\n%s' % (tag, p.stderr[:4000], p.stdout[:1000]))
    p = subprocess.run([str(exe)], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    rows = []
    for line in p.stdout.splitlines():
        if not line.startswith('DUMP '):
            continue
        tok = line.split()
        d = {'idx': int(tok[1]), 'bn': int(tok[2]), 'tag': tok[3]}
        for t in tok[4:]:
            m = re.match(r'^(D|K|M|N|B|r|ign|fp16|sz|h)(.+)$', t)
            if m:
                d[m.group(1)] = m.group(2)
        for t in tok[4:]:
            if t.startswith('px,'):
                d['px'] = [int(v) for v in t[3:].split(',') if v]
            elif t.startswith('py,'):
                d['py'] = [int(v) for v in t[3:].split(',') if v]
            elif t.startswith('vals,'):
                d['vals'] = [int(v) for v in t[5:].split(',') if v]
        d['size'] = int(d['sz']); d['hash'] = d['h']; d['B'] = int(d['B'])
        rows.append(d)
    if not rows:
        raise SystemExit('[%s] 一条 DUMP 都没出来（rc=%d）\n%s\n%s'
                         % (tag, p.returncode, p.stdout[-2000:], p.stderr[-2000:]))
    return rows


def key(rows):
    return {(r['idx'], r['bn']): r for r in rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--cmp', action='append', required=True)
    a = ap.parse_args()
    base_pkg = (ROOT / a.base) if not Path(a.base).is_absolute() else Path(a.base)
    base_k = base_pkg / 'op_kernel' / 'radius.cpp'
    out = []

    def say(s=''):
        out.append(s)
        print(s)

    say('casediff  %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    say('python    %s' % sys.version.split()[0])
    say('base      %s  (%d B, md5 %s)' % (a.base, base_k.stat().st_size, md5(base_k)))
    for c in a.cmp:
        ck = (ROOT / c) / 'op_kernel' / 'radius.cpp'
        say('cmp       %s  (%d B, md5 %s)' % (c, ck.stat().st_size, md5(ck)))
    say()

    t0 = datetime.datetime.now()
    base_rows = build_and_run(base_k, WORK, 'base')
    say('base: %d 条 DUMP（%d 用例 x 4 bn），编译+运行 %.1f s'
        % (len(base_rows), len(base_rows) // 4, (datetime.datetime.now() - t0).total_seconds()))
    Bk = key(base_rows)

    for c in a.cmp:
        ck = (ROOT / c) / 'op_kernel' / 'radius.cpp'
        tag = Path(c).name.replace('-', '_')
        rows = build_and_run(ck, WORK, tag)
        Ck = key(rows)
        say('')
        say('=' * 78)
        say('对比 %s  vs  %s' % (Path(c).name, Path(a.base).name))
        say('=' * 78)

        missing = sorted(set(Bk) - set(Ck))
        extra = sorted(set(Ck) - set(Bk))
        if missing or extra:
            say('!! 用例序列对不上：base 独有 %d、cmp 独有 %d ⇒ 后面的逐条比对不可信'
                % (len(missing), len(extra)))
        same_keys = sorted(set(Bk) & set(Ck))

        # 按用例聚合
        cases = {}
        for (idx, bn) in same_keys:
            b, cc = Bk[(idx, bn)], Ck[(idx, bn)]
            st = cases.setdefault(idx, {'tag': b['tag'], 'B': b['B'], 'px': b['px'],
                                        'py': b['py'], 'diff_bn': [], 'size_diff': [],
                                        'ediff_max': 0, 'ediff': {}})
            if b['size'] != cc['size']:
                st['size_diff'].append(bn)
            elif b['hash'] != cc['hash']:
                st['diff_bn'].append(bn)
                if 'vals' in b and 'vals' in cc:
                    n = sum(1 for x, y in zip(b['vals'], cc['vals']) if x != y)
                    st['ediff'][bn] = n
                    st['ediff_max'] = max(st['ediff_max'], n)

        n1 = sum(1 for st in cases.values() if st['B'] == 1)
        nb = sum(1 for st in cases.values() if st['B'] > 1)
        bad1 = [i for i, st in cases.items() if st['B'] == 1 and (st['diff_bn'] or st['size_diff'])]
        badb = [i for i, st in cases.items() if st['B'] > 1 and (st['diff_bn'] or st['size_diff'])]
        say('用例总数 %d（B==1 的 %d 条、B>1 的 %d 条；每例 4 个 bn ⇒ 共 %d 次 kernel 运行比对）'
            % (len(cases), n1, nb, len(same_keys)))
        say('B==1 逐位不同：%d 条 %s' % (len(bad1), '' if not bad1 else ' -> ' + str(bad1)))
        say('B>1  逐位不同：%d / %d 条' % (len(badb), nb))
        for i in sorted(badb):
            st = cases[i]
            say('   #%-3d %-16s B=%d px=%s py=%s  bn=%s 差元素 %s'
                % (i, st['tag'], st['B'], st['px'], st['py'],
                   st['diff_bn'] or ('size' + str(st['size_diff'])),
                   {k: st['ediff'].get(k) for k in st['diff_bn']} or st['size_diff']))
        # 未变的 by>1 用例也列出（是"结构上不该变"的旁证）
        for i in sorted(set(cases) - set(badb)):
            st = cases[i]
            if st['B'] > 1:
                say('   #%-3d %-16s B=%d px=%s py=%s  4 个 bn 全同（未变）'
                    % (i, st['tag'], st['B'], st['px'], st['py']))

    say('')
    say('总耗时 %.1f s' % (datetime.datetime.now() - t0).total_seconds())
    (ROOT / 'build' / 'shapemeter' / '_casediff.txt').write_text('\n'.join(out) + '\n',
                                                                  encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
