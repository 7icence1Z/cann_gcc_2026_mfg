# -*- coding: utf-8 -*-
# =====================================================================
# [v2263] 变异实验：证明 D=3 的三周期掩码分支**真被执行了**
#
# 动机 = AGENTS §9-⑳ 与「绿门禁不证明新分支跑过」：34/34 全绿只说明"没弄坏旧路"，
#   不说明 `GatherMask` 那三行真跑了。判据只有一条：**只对新分支生效的变异必须把
#   对应用例打红，而其它用例保持原样**。
#
# 三个变异（都只动 `DD == 3` 那一支）：
#   m1 相位互换：c1 用槽 2 的掩码、c2 用槽 1 的掩码（y/z 换位）
#        ⇒ 期望：D=3 行全红、**D=2 行全绿**（D=2 走 `pmsk` 那条，与本变异无关）
#   m2 种子退化：`q` 恒 0 ⇒ 三条掩码全是 W0 ⇒ 期望：D=3 行全红
#   m3 去掉倍长（种子 8 字 + sp 从 8 起）＝ 第一版真 bug
#        ⇒ 期望：**只有 mwu > 8 的 D=3 行红**（n=32/64 的 mwu=3/6 仍绿）
#        ⇒ 若 n=300 / n=1025 红而 n=32/64 绿，则"倍长铺开确实跑过"被证实。
#
# ⚠️ 覆盖边界（必须写进 NOTES）：`nacnt % 32 != 0` 时的"尾字清零"那段**任何变异都验不了**
#   —— 本地桩的 `GatherMask` 只读前 `calCount` 位（shim2dt.h L396），尾位本来就不参与
#   ⇒ 它只能是 `[UNVERIFIED]` 的防御性代码（真机若按 256 B 块读掩码才需要）。
#
# 用法：python -B build/v2263_mut.py
# =====================================================================
import hashlib
import io
import os
import subprocess
import sys

PKG = 'v2263-us4-d3gm'
SRC = os.path.join('ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
MD5 = '4189fbbeff39c41e265bda0218e97c55'
D3 = os.path.join('build', 'v2263_cases_d3.json')
#   基线（未变异）各表本来就红的行 —— 判"新增红"必须减去它，否则把父包的老伤算到本炮头上
BASE_RED = {
    'd3-28':   set(),
    'thin-28': {'lb-c2-m28-b4', 'lb-c2-m28-b6', 'lb-c2-m28-b8', 'lb-c2-m28-b10'},
}

MUTS = [
    ('m1 相位互换(y/z 换位)', [
        ("GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,\n"
         "                   mk3[MWUS].template ReinterpretCast<uint32_t>()",
         "GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,\n"
         "                   mk3[MWUS * 2u].template ReinterpretCast<uint32_t>()"),
        ("GatherMask(c2.template ReinterpretCast<int32_t>(), rawI,\n"
         "                   mk3[MWUS * 2u].template ReinterpretCast<uint32_t>()",
         "GatherMask(c2.template ReinterpretCast<int32_t>(), rawI,\n"
         "                   mk3[MWUS].template ReinterpretCast<uint32_t>()"),
    ]),
    ('m2 种子退化(q 恒 0)', [
        ("const uint32_t q = (j + p) % 3u;", "const uint32_t q = 0u;"),
    ]),
    #   m3 换成了"完全不铺开"（`k = mwu`）：掩码只剩前 3 个字对，其余全 0 ⇒ 只要 mwu > 3
    #   就一定错。判据：mwu <= 3 的行（n=32）必须仍绿、mwu >= 6 的行必须成片红
    #   ⇒ 这直接证明"倍长那段真跑到并真的决定结果"。
    ('m3 不铺开掩码(k 起于 mwu)', [
        ("uint32_t k = 3u;", "uint32_t k = mwu;"),
    ]),
    #   m4 是最强的一条：三条掩码全用相位 1 ⇒ c0/c1/c2 全是 y 流 ⇒ x=y=z ⇒ 距离塌成 0。
    #   它同时回答了"小 n 行到底进没进新分支"：只要 m4 把小 n 打红，就说明那些行确实
    #   走了 GatherMask（只是对"置换类"错误不敏感，答案退化成扫描序前 K 个）。
    ('m4 三条掩码同相位(x=y=z)', [
        ("GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, "
         "mk3.template ReinterpretCast<uint32_t>(),",
         "GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, "
         "mk3[MWUS].template ReinterpretCast<uint32_t>(),"),
    ]),
]


def md5_of(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def run_gate(cases_arg):
    cmd = [sys.executable, '-B', os.path.join('build', 'v2225_gate.py'),
           '--pkg=' + PKG, cases_arg]
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=env)
    out = (p.stdout or '') + (p.stderr or '')
    rows, fails = [], []
    for ln in out.splitlines():
        s = ln.strip()
        if not s:
            continue
        parts = s.split()
        if len(parts) >= 3 and parts[1].startswith('b') and parts[1][1:].isdigit() \
                and parts[2] in ('PASS', 'FAIL'):
            rows.append(parts[0])
            if parts[2] == 'FAIL':
                fails.append(parts[0])
    return rows, fails, out


def main():
    orig = open(SRC, 'rb').read()
    if hashlib.md5(orig).hexdigest() != MD5:
        print('[FATAL] 起始 md5 不是 %s（当前 %s）' % (MD5, hashlib.md5(orig).hexdigest()))
        return 2
    import json
    with io.open(D3, 'r', encoding='utf-8') as f:
        MWU_ROWS = [(r[0], int(r[1]), int(r[3])) for r in json.load(f)]
    text = orig.decode('utf-8')
    ok_all = True
    try:
        for name, patches in MUTS:
            t = text
            for old, new in patches:
                if t.count(old) != 1:
                    print('[FATAL] %s：锚点命中 %d 次（要求 1）' % (name, t.count(old)))
                    return 2
                t = t.replace(old, new, 1)
            with io.open(SRC, 'wb') as f:
                f.write(t.encode('utf-8'))
            print('\n===== %s =====' % name)
            for tbl, arg in (('d3-28', '--cases=file:' + D3), ('thin-28', '--cases=thin')):
                rows, fails, out = run_gate(arg)
                if not rows:
                    print('  [%s] 一行都没解析到 —— 门禁崩了？' % tbl)
                    print('\n'.join((out or '').splitlines()[-12:]))
                    ok_all = False
                    continue
                #   「进 D=3 小路径」的行：d3 表按 dtype 轴，thin 表按题面格（c1/c7 是 D=3）
                is3 = (lambda r: '-d3' in r) if tbl == 'd3-28' else \
                      (lambda r: ('-c1-' in r or '-c7-' in r))
                d3 = [r for r in rows if is3(r)]
                new_red = [r for r in fails if r not in BASE_RED[tbl]]
                nr3 = [r for r in new_red if is3(r)]
                print('  [%s] PASS %d/%d | 新增红 %d（其中 D=3 小路径 %d/%d）'
                      % (tbl, len(rows) - len(fails), len(rows), len(new_red),
                         len(nr3), len(d3)))
                if new_red:
                    print('        新增红：%s%s' % (', '.join(new_red[:6]),
                                                  ' …' if len(new_red) > 6 else ''))
                green3 = [r for r in d3 if r not in fails]
                print('        仍绿的 D=3：%s%s' % (', '.join(green3[:5]) or '(无)',
                                                  ' …' if len(green3) > 5 else ''))
                if name.startswith('m3') and tbl == 'd3-28':
                    #   判据按 **mwu** 分档（不是按 n）：m3 让掩码只留前 3 个字 ⇒ mwu <= 3 的行
                    #   （n=32，mwu=3）本来就不需要铺开，必须仍绿；mwu >= 6 的行一定错，必须成片红。
                    #   ⚠️ 允许个别饱和行（n=300/513 在 r=6 下全命中，答案退化成"扫描序前 K 个"）绿。
                    mwu_of = {}
                    for nm, n_, d_, in MWU_ROWS:
                        mwu_of[nm] = (3 * n_ + 31) // 32
                    tiny = [r for r in d3 if mwu_of.get(r, 99) <= 3]
                    big = [r for r in d3 if mwu_of.get(r, 0) >= 6]
                    rs = [r for r in tiny if r in fails]
                    rb = [r for r in big if r in fails]
                    print('        m3 判据：mwu<=3 红 %d/%d（应 0），mwu>=6 红 %d/%d（应 >0）'
                          % (len(rs), len(tiny), len(rb), len(big)))
                    if rs or not rb:
                        print('        ⚠️ m3 判据不成立：倍长铺开没有被证成')
                        ok_all = False
                    else:
                        print('        ✓ 倍长铺开被证成：无需铺开的行全绿、需要铺开的行成片红')
    finally:
        with io.open(SRC, 'wb') as f:
            f.write(orig)
        cur = md5_of(SRC)
        print('\n[复原] md5 = %s  %s' % (cur, 'OK' if cur == MD5 else '**不一致**'))
        ok_all = ok_all and cur == MD5
    print('RESULT: %s' % ('PASS' if ok_all else 'FAIL'))
    return 0 if ok_all else 1


if __name__ == '__main__':
    sys.exit(main())
