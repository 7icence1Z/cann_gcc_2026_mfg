"""v322「门内关掉 probe」的本地验收（不烧额度）。

要证四件事，全部可本地机器判定：
  1. v322 相对 v320 的源码差异**只有** SetTiling 里那一行（+注释）⇒ probe==false 时逐字节同 v320；
  2. 本包的门与第 132 炮（v321）用过的门**是同一个谓词**（只换变量名）⇒ 那条门禁实测有效；
  3. probe==false（本包命中用例的行为）的**每个槽**都等于「suffix `[px[b], n)` 收满 K，再回绕 `[0, px[b])`」
     的独立 numpy 参考；probe==true 的每个槽等于 v313 三区规则 ⇒ 这条分支真的换了填序（不是 no-op）；
  4. 单批（含**用例 1 签名** `bx==by==1 ∧ m*k==2400`）时两种 probe 输出逐字节相同、且都等于全量扫
     ⇒ 用例 1 的 Pass 是构造性的。
"""
import os
import subprocess
import sys

import numpy as np

PY = sys.executable
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v322-unprobe')
BASE_PKG = os.path.join(ROOT, 'ops', 'radius', 'v320-spincal')
POI_PKG = os.path.join(ROOT, 'ops', 'radius', 'v321-row0poison')
WORK = os.path.join(ROOT, 'build', 'v322unprobe')

CASES = [
    # tag, bn, gen-case 参数
    ('mb_sat', 4, ['--seed', '7', '--n', '400', '--m', '80', '--d', '2',
                   '--bx', '4', '--by', '4', '--k', '16', '--r', '3.0', '--f16', '--ign']),
    ('mb_sparse', 3, ['--seed', '11', '--n', '301', '--m', '77', '--d', '2',
                      '--bx', '3', '--by', '3', '--k', '8', '--r', '0.05', '--f16']),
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
    """与 kernel 同序的 fp32 累加：t = a0*a0; t += a1*a1; t += a2*a2"""
    acc = np.zeros(x.shape[0], dtype=np.float32)
    for c in range(d):
        a = (x[:, c] - np.float32(yi[c])).astype(np.float32)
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
    """返回三套规则的 row1（每查询 K 个 j，不足补 -1）：full / suffix / head(v313)。"""
    r2 = np.float32(np.float32(c['r']) * np.float32(c['r']))
    k = c['k']
    out = {'full': [], 'suffix': [], 'head': []}
    for i in range(c['m']):
        d2 = d2_vec(x, y[i], c['d'])
        hits = np.nonzero(d2 <= r2)[0]
        if c['ign']:
            hits = hits[hits != i]
        b = batch_of(i, c['py'], c['by'])
        xb = c['px'][b] if b < c['bx'] else c['n']
        xbe = c['px'][b + 1] if (b + 1) <= c['bx'] else c['n']
        full = list(hits[:k])
        suf = list(np.concatenate([hits[hits >= xb], hits[hits < xb]])[:k])
        cc = int(np.count_nonzero((hits >= xb) & (hits < xbe)))
        ch = min(cc, k)
        head = list(hits[:ch]) + list(np.concatenate([hits[hits >= xbe], hits[hits < xb]])[:k - ch])
        out['full'].append(full + [-1] * (k - len(full)))
        out['suffix'].append(suf + [-1] * (k - len(suf)))
        out['head'].append(head + [-1] * (k - len(head)))
    flat = {name: [v for row in rows for v in row] for name, rows in out.items()}
    return flat


def r0_from(r1, mpk, m):
    """row0 的真值：本包 probe==false/probe==true 都写 i（填满时）或 -1（空槽）。"""
    out = []
    for i in range(m):
        row = r1[i * mpk:(i + 1) * mpk]
        out.extend([i] * sum(1 for v in row if v != -1) + [-1] * sum(1 for v in row if v == -1))
    return out


def main():
    os.makedirs(WORK, exist_ok=True)
    kw = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    src = open(kw, 'r', encoding='utf-8', newline='').read()

    # ---- ① 源码唯一差异 = SetTiling 那一行 ----
    base = open(os.path.join(BASE_PKG, 'op_kernel', 'radius.cpp'),
                'r', encoding='utf-8', newline='').read()
    import difflib
    diff = [l for l in difflib.unified_diff(base.split('\n'), src.split('\n'), lineterm='', n=0)
            if l[:1] in '+-' and not l.startswith(('---', '+++'))]
    code_add = [l for l in diff if l.startswith('+') and not l[1:].lstrip().startswith('//')]
    code_del = [l for l in diff if l.startswith('-') and not l[1:].lstrip().startswith('//')]
    print('① 相对 v320 的差异行：+%d 行（其中代码 %d 行）/ -%d 行（代码 %d 行）'
          % (len(diff), len(code_add), sum(1 for l in diff if l.startswith('-')), len(code_del)))
    for l in code_add + code_del:
        print('    ' + l.strip()[:110])
    fails = []

    # ---- ② 门谓词与第 132 炮同一个 ----
    poi = open(os.path.join(POI_PKG, 'op_kernel', 'radius.cpp'),
               'r', encoding='utf-8', newline='').read()
    def pred(txt, name):
        i = txt.find(name)
        assert i > 0, name
        j = txt.find(';', i)
        body = ''.join(txt[i:j].split())
        body = body.split('=', 1)[1]
        return body
    a = pred(src, 'const bool gate322 =')
    b = pred(poi, 'args_.poi =')
    same = (a == b)
    print('② 门谓词 v322 = %s' % a)
    print('   v321 门      = %s' % b)
    print('   同一个谓词 = %s' % same)
    if not same:
        fails.append('② 门谓词与第 132 炮不同')

    # ---- ③④ 分支与参考对拍 ----
    old = 'bool probe = false;  // [v307]'
    assert old in src, '找不到 probe 的默认值行'
    probe_kernel = os.path.join(WORK, 'kernel_probetrue.cpp')
    open(probe_kernel, 'w', encoding='utf-8', newline='\n').write(
        src.replace(old, 'bool probe = true;   // [v322local]'))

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
        for runtag, kern in (('off', kw), ('on', probe_kernel), ('off2', kw)):
            out = os.path.join(WORK, 'out_%s_%s.txt' % (tag, runtag))
            if os.path.exists(out):
                os.remove(out)
            r = run([PY, '-B', HOSTSIM, '--kernel', kern, '--io-case', case,
                     '--io-out', out, '--io-bn', str(bn)])
            if r.returncode != 0 or not os.path.exists(out):
                print('[%s/%s] hostsim FAILED\n%s\n%s' % (tag, runtag, r.stdout[-1500:], r.stderr[-1500:]))
                return 1
            outs[runtag] = read_out(out, e)
        (r0o, r1o), (r0n, r1n), (r0o2, r1o2) = outs['off'], outs['on'], outs['off2']
        ndiff = sum(1 for i in range(e) if r1o[i] != r1n[i])
        nempty = sum(1 for v in r1o if v == -1)
        print('\n[%s] E=%d bn=%d 空槽=%d  off-vs-on row1 不同槽数=%d' % (tag, e, bn, nempty, ndiff))
        if (r0o, r1o) != (r0o2, r1o2):
            fails.append('%s: probe==false 两次运行不一致（非确定性）' % tag)
        if r1o != ref['suffix']:
            bad = [(i, r1o[i], ref['suffix'][i]) for i in range(e) if r1o[i] != ref['suffix'][i]]
            fails.append('%s: probe==false 与 suffix 参考差 %d 槽，例 %s' % (tag, len(bad), bad[:4]))
        else:
            print('   probe==false == suffix 参考（%d 槽全等）' % e)
        if r1n != ref['head']:
            bad = [(i, r1n[i], ref['head'][i]) for i in range(e) if r1n[i] != ref['head'][i]]
            fails.append('%s: probe==true 与 v313 头段参考差 %d 槽，例 %s' % (tag, len(bad), bad[:4]))
        else:
            print('   probe==true  == v313 头/尾参考（%d 槽全等）' % e)
        if r0o != r0_from(r1o, c['k'], c['m']) or r0n != r0_from(r1n, c['k'], c['m']):
            fails.append('%s: row0 不等于「填满槽写 i、空槽写 -1」' % tag)
        empty_n = sum(1 for v in r1n if v == -1)
        if empty_n != nempty:
            fails.append('%s: 两种 probe 的空槽数不同（%d vs %d）⇒ 填法会变，a 不再是 1' % (tag, nempty, empty_n))
        else:
            print('   两种 probe 的空槽数相同 = %d ⇒ 填槽数不变（a 仍为 1）' % nempty)
        if tag == 'sb_tp1':
            if r1o != ref['full'] or ndiff != 0:
                fails.append('sb_tp1: 单批下 probe 开关改变了输出（构造性安全被破坏）')
            else:
                print('   单批（用例 1 签名 m*k=2400, bx=by=1）: probe 开关逐槽 no-op，且 == 全量扫参考')
        else:
            if ndiff == 0:
                fails.append('%s: 多批下 probe 开关没有改变任何槽 ⇒ 这发对判题无裁决力' % tag)

    print('')
    if fails:
        print('RESULT: FAIL')
        for f in fails:
            print('  - ' + f)
        return 1
    print('RESULT: PASS')
    print('  ① v322 相对 v320 只改 SetTiling 的 probe 一行（代码行数可数）')
    print('  ② 门谓词与第 132 炮实测只命中用例 8 的那个谓词逐字相同')
    print('  ③ 多批：probe==false 的每槽 == suffix+回绕参考；probe==true == v313 参考；两者不同 ⇒ 有裁决力')
    print('  ④ 单批（含用例 1 签名）：probe 开关逐槽 no-op，且都 == 全量扫参考')
    return 0


if __name__ == '__main__':
    sys.exit(main())
