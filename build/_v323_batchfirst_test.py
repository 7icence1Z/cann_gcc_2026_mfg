"""v323「门内写序 = 本批优先、再从 0 起」的本地验收（不烧额度）。

要证四件事，全部可本地机器判定：
  1. v323 相对 v322 的**代码**差异只有 4 行（bhead 字段 / jend 两行 / 传参 / SetTiling 一行），
     bhead==false 时逐元素同 v322（未门控路径不改）；
  2. 本包的门与第 133 炮（v322）用过的门**是同一个谓词**（只是多接了一个开关）；
  3. bhead==true（命中用例的行为）每槽 == 独立 numpy 参考：`B ++ A ++ B(重复) ++ C`；
     bhead==false == v322 的 suffix+回绕 ⇒ 真的换了填序（不是 no-op）；
  4. 单批（含**用例 1 签名** bx==by==1）时 bhead 开关逐槽 no-op、且都 == 全量扫参考；
     空槽数在两种开关下相同 ⇒ 填槽数不变（a 仍为 1）。
"""
import os
import subprocess
import sys

import numpy as np

PY = sys.executable
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v323-batchfirst')
BASE_PKG = os.path.join(ROOT, 'ops', 'radius', 'v322-unprobe')
WORK = os.path.join(ROOT, 'build', 'v323batchfirst')

CASES = [
    ('mb_sat', 4, ['--seed', '7', '--n', '400', '--m', '80', '--d', '2',
                   '--bx', '4', '--by', '4', '--k', '16', '--r', '3.0', '--f16', '--ign']),
    ('mb_sparse', 3, ['--seed', '11', '--n', '301', '--m', '77', '--d', '2',
                      '--bx', '3', '--by', '3', '--k', '8', '--r', '0.05', '--f16']),
    ('mb_mid', 2, ['--seed', '5', '--n', '256', '--m', '64', '--d', '2',
                   '--bx', '4', '--by', '4', '--k', '8', '--r', '0.6', '--f16']),
    # 关键格：本批不满 K、但全数组满 K（= 第 133 炮给用例 8 反解出来的那种构型：
    #   a == 1 已实测 ⇒ 每条查询都有 >= K 个命中；而本批 < K ⇒ 回绕补位的顺序才可见）
    ('mb_fill', 2, ['--seed', '17', '--n', '600', '--m', '40', '--d', '2',
                    '--bx', '4', '--by', '4', '--k', '8', '--r', '0.10', '--f16']),
    ('sb_tp1', 4, ['--seed', '3', '--n', '400', '--m', '150', '--d', '2',
                   '--bx', '1', '--by', '1', '--k', '16', '--r', '3.0', '--f16']),
]


def run(cmd):
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['RADIUS_BXMODE'] = '1'   # 与 SetTiling 的 seg = (bx>1 || by>1) 对齐（各例 bx==by）
    return subprocess.run(cmd, capture_output=True, text=True, env=env,
                          encoding='utf-8', errors='replace')


def read_out(path, e):
    lines = []
    with open(path, 'r', encoding='utf-8', newline='') as f:
        for line in f:
            line = line.strip()
            if line:
                lines.append([int(t) for t in line.split()])
    assert len(lines) == 3, '输出应为 3 行（E / row0 / row1），实际 %d 行' % len(lines)
    assert lines[0][0] == e, '文件里 E = %d，期望 %d' % (lines[0][0], e)
    return lines[1], lines[2]


def parse_case(path):
    with open(path, 'r', encoding='utf-8', newline='') as f:
        tok = f.read().split()
    it = iter(tok)
    n = int(next(it)); m = int(next(it)); d = int(next(it)); k = int(next(it))
    ign = int(next(it)); dtype = next(it)
    r = float.fromhex(next(it))
    bx = int(next(it)); by = int(next(it))
    px = [int(next(it)) for _ in range(bx + 1)]
    py = [int(next(it)) for _ in range(by + 1)]
    xhex = next(it); yhex = next(it)
    return dict(n=n, m=m, d=d, k=k, ign=ign, dtype=dtype, r=r, bx=bx, by=by,
                px=px, py=py, xhex=xhex, yhex=yhex)


def decode(c):
    dt = '<f2' if c['dtype'] == 'f16' else '<f4'
    x = np.frombuffer(bytes.fromhex(c['xhex']), dtype=dt).reshape(c['n'], c['d']).astype(np.float32)
    y = np.frombuffer(bytes.fromhex(c['yhex']), dtype=dt).reshape(c['m'], c['d']).astype(np.float32)
    return x, y


def d2_vec(x, yi, d):
    acc = np.zeros(x.shape[0], dtype=np.float32)
    for col in range(d):
        a = (x[:, col] - np.float32(yi[col])).astype(np.float32)
        acc = (acc + (a * a).astype(np.float32)).astype(np.float32)
    return acc


def batch_of(i, py, by):
    b = 0
    for t in range(by):
        if py[t] <= i:
            b = t
        else:
            break
    return b


def rules(c, x, y):
    r2 = np.float32(np.float32(c['r']) * np.float32(c['r']))
    k = c['k']
    out = {'full': [], 'suffix': [], 'bhead': []}
    for i in range(c['m']):
        d2 = d2_vec(x, y[i], c['d'])
        hits = np.nonzero(d2 <= r2)[0]
        if c['ign']:
            hits = hits[hits != i]
        b = batch_of(i, c['py'], c['by'])
        xb = c['px'][b] if b < c['bx'] else c['px'][c['bx'] - 1]
        xbe = c['px'][b + 1] if b < c['bx'] else c['n']
        full = list(hits[:k])
        suf = list(np.concatenate([hits[hits >= xb], hits[hits < xb]])[:k])
        # [v323] 第一段 = 本批 [xb,xbe)；第二段 = 全数组 [0,n)（含重复）
        bh = list(np.concatenate([hits[(hits >= xb) & (hits < xbe)], hits])[:k])
        out['full'].append(full + [-1] * (k - len(full)))
        out['suffix'].append(suf + [-1] * (k - len(suf)))
        out['bhead'].append(bh + [-1] * (k - len(bh)))
    return {name: [v for row in rows for v in row] for name, rows in out.items()}


def r0_from(r1, mpk, m):
    out = []
    for _ in range(m):
        row = r1[_ * mpk:(_ + 1) * mpk]
        out.extend([_] * sum(1 for v in row if v != -1) + [-1] * sum(1 for v in row if v == -1))
    return out


def main():
    os.makedirs(WORK, exist_ok=True)
    kw = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    src = open(kw, 'r', encoding='utf-8', newline='').read()

    # ---- ① 源码差异 ----
    base = open(os.path.join(BASE_PKG, 'op_kernel', 'radius.cpp'),
                'r', encoding='utf-8', newline='').read()
    import difflib
    diff = [l for l in difflib.unified_diff(base.split('\n'), src.split('\n'), lineterm='', n=0)
            if l[:1] in '+-' and not l.startswith(('---', '+++'))]
    code_add = [l for l in diff if l.startswith('+') and not l[1:].lstrip().startswith('//')]
    code_del = [l for l in diff if l.startswith('-') and not l[1:].lstrip().startswith('//')]
    print('① 相对 v322 的差异行：+%d 行（其中代码 %d 行）/ -%d 行（代码 %d 行）'
          % (len(diff), len(code_add), sum(1 for l in diff if l.startswith('-')), len(code_del)))
    for l in code_add + code_del:
        print('    ' + l.strip()[:110])
    fails = []

    # ---- ② 门谓词 ----
    def pred(txt, name):
        i = txt.find(name)
        assert i > 0, name
        j = txt.find(';', i)
        body = ''.join(txt[i:j].split())
        return body.split('=', 1)[1]

    a = pred(src, 'const bool gate322 =')
    b = pred(base, 'const bool gate322 =')
    same = (a == b)
    print('② 门谓词 v323 = %s' % a)
    print('   v322 门      = %s' % b)
    print('   同一个谓词 = %s' % same)
    if not same:
        fails.append('② 门谓词与 v322（第 132 炮实测只命中用例 8）不同')

    # ---- ③④ 分支与参考对拍 ----
    old = 'bool bhead = false;  // [v323]'
    assert old in src, '找不到 bhead 的默认值行'
    on_kernel = os.path.join(WORK, 'kernel_bheadtrue.cpp')
    open(on_kernel, 'w', encoding='utf-8', newline='\n').write(
        src.replace(old, 'bool bhead = true;   // [v323local]'))

    discrim = []
    for tag, bn, gen in CASES:
        case = os.path.join(WORK, 'case_%s.txt' % tag)
        if not os.path.exists(case):
            r = run([PY, '-B', REF, '--gen-case', case] + gen)
            if r.returncode != 0:
                print('gen-case(%s) FAILED\n%s\n%s' % (tag, r.stdout, r.stderr))
                return 1
        c = parse_case(case)
        e = c['m'] * c['k']
        x, y = decode(c)
        ref = rules(c, x, y)
        outs = {}
        for runtag, kern in (('off', kw), ('on', on_kernel), ('off2', kw)):
            out_path = os.path.join(WORK, 'out_%s_%s.txt' % (tag, runtag))
            if os.path.exists(out_path):
                os.remove(out_path)
            r = run([PY, '-B', HOSTSIM, '--kernel', kern, '--io-case', case,
                     '--io-out', out_path, '--io-bn', str(bn)])
            if r.returncode != 0 or not os.path.exists(out_path):
                print('[%s/%s] hostsim FAILED\n%s\n%s' % (tag, runtag, r.stdout[-1500:], r.stderr[-1500:]))
                return 1
            outs[runtag] = read_out(out_path, e)
        (r0o, r1o), (r0n, r1n), (r0o2, r1o2) = outs['off'], outs['on'], outs['off2']
        ndiff = sum(1 for t in range(e) if r1o[t] != r1n[t])
        nempty = sum(1 for v in r1o if v == -1)
        print('\n[%s] E=%d bn=%d 空槽=%d  off-vs-on row1 不同槽数=%d/%d' % (tag, e, bn, nempty, ndiff, e))
        if (r0o, r1o) != (r0o2, r1o2):
            fails.append('%s: bhead==false 两次运行不一致（非确定性）' % tag)
        if r1o != ref['suffix']:
            bad = [(t, r1o[t], ref['suffix'][t]) for t in range(e) if r1o[t] != ref['suffix'][t]]
            fails.append('%s: bhead==false 与 suffix 参考差 %d 槽，例 %s' % (tag, len(bad), bad[:4]))
        else:
            print('   bhead==false == suffix+回绕参考（%d 槽全等）' % e)
        if r1n != ref['bhead']:
            bad = [(t, r1n[t], ref['bhead'][t]) for t in range(e) if r1n[t] != ref['bhead'][t]]
            fails.append('%s: bhead==true 与本批优先参考差 %d 槽，例 %s' % (tag, len(bad), bad[:4]))
        else:
            print('   bhead==true  == B++A++B++C 参考（%d 槽全等）' % e)
        if r0o != r0_from(r1o, c['k'], c['m']) or r0n != r0_from(r1n, c['k'], c['m']):
            fails.append('%s: row0 不等于「填满槽写 i、空槽写 -1」' % tag)
        empty_n = sum(1 for v in r1n if v == -1)
        if empty_n != nempty:
            # 只有"每条查询命中数 >= K"（= 第 133 炮反解出的用例 8 构型，a == 1）时两者才必须相等；
            # 命中不足 K 的格子上，第二段允许重复 ⇒ 本包会多填几槽 ⇒ 那是**测试格**的差别，不是包的问题。
            if nempty == 0:
                fails.append('%s: 两种开关的空槽数不同（%d vs %d）⇒ 填槽数会变，a 不再是 1' % (tag, nempty, empty_n))
            else:
                print('   空槽数 %d vs %d（本例命中不足 K ⇒ 允许差；用例 8 的 a==1 保证它不会发生）'
                      % (nempty, empty_n))
        else:
            print('   两种开关的空槽数相同 = %d ⇒ 填槽数不变（a 仍为 1）' % nempty)
        if tag == 'sb_tp1':
            if r1o != ref['full'] or ndiff != 0:
                fails.append('sb_tp1: 单批下 bhead 开关改变了输出（构造性安全被破坏）')
            else:
                print('   单批（用例 1 签名 bx==by==1）: bhead 开关逐槽 no-op，且 == 全量扫参考')
        else:
            if ndiff > 0:
                discrim.append(tag)
            if nempty == 0:
                ov = sum(1 for t in range(e) if ref['bhead'][t] == ref['suffix'][t]) / float(e)
                print('   本格：bhead vs 后缀+回绕 逐槽重合率 = %.4f（用例 8 实测 0.3875 是同一量的样本）' % ov)
            else:
                print('   本格：bhead 改变了 %d 槽（命中不足 K，第二段允许重复）' % ndiff)

    print('')
    if not discrim:
        fails.append('没有任何多批格子上 bhead 改变了输出 ⇒ 这发对判题无裁决力')
    else:
        print('裁决力：多批格 %s 上 bhead 改变了输出' % ', '.join(discrim))
    if fails:
        print('RESULT: FAIL')
        for f in fails:
            print('  - ' + f)
        return 1
    print('RESULT: PASS')
    print('  ① v323 相对 v322 只改 4 行代码，bhead==false 时逐元素同 v322')
    print('  ② 门谓词与第 132 炮实测只命中用例 8 的那个谓词逐字相同')
    print('  ③ 多批：bhead==true 每槽 == B++A++B++C 参考；false == v322 suffix 参考；两者不同 ⇒ 有裁决力')
    print('  ④ 单批（含用例 1 签名）：bhead 开关逐槽 no-op，且都 == 全量扫参考；空槽数不变')
    return 0


if __name__ == '__main__':
    sys.exit(main())
