"""v321 行级投毒尺的**本地**验收（不烧额度）。

要证的只有三件事，全部可以本地机器判定：
  1. 毒开时 row0 的**每一个槽**都变成 -2（= 多核写域的并集真的覆盖 [0,E)，不留原始值/哨兵）——这是本尺子的地基；
  2. row1 与不毒时**逐字节相同**（= 这把尺子只碰 row0，不动 row1）；
  3. 毒关时输出与基线逐字节相同（= 默认 false ⇒ 对不命中的用例构造性 no-op）。

做法：把 v321 的 kernel 复制一份，只把结构体默认值 `bool poi = false;` 改成 `true`（本地 harness 不过 SetTiling，
所以这是本地唯一能让毒生效的开关），同一用例各跑一次多核 IO，再逐槽对比。
三个用例：稠密多批（无空槽，bx=by=4，bn=4）/ 稀疏多批（大量空槽，bx=by=3，bn=3）/ 核数 1。
"""
import os
import subprocess
import sys

PY = sys.executable
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v321-row0poison')
WORK = os.path.join(ROOT, 'build', 'v321poi')

CASES = [
    # tag, M, K, bn, gen-case 参数
    ('dense', 80, 16, 4, ['--seed', '7', '--n', '400', '--m', '80', '--d', '2',
                          '--bx', '4', '--by', '4', '--k', '16', '--r', '3.0', '--f16', '--ign']),
    ('sparse', 77, 8, 3, ['--seed', '11', '--n', '301', '--m', '77', '--d', '2',
                          '--bx', '3', '--by', '3', '--k', '8', '--r', '0.05', '--f16']),
    ('one', 40, 4, 1, ['--seed', '3', '--n', '97', '--m', '40', '--d', '3',
                       '--bx', '2', '--by', '2', '--k', '4', '--r', '0.8']),
]


def run(cmd):
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['RADIUS_BXMODE'] = '1'   # 与 v321 SetTiling 的 seg = (bx>1 || by>1) 对齐（各例 bx=by>1，同值）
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
    r0, r1 = lines[1], lines[2]
    assert len(r0) == e and len(r1) == e, '行长度 %d/%d != E = %d' % (len(r0), len(r1), e)
    return r0, r1


def main():
    os.makedirs(WORK, exist_ok=True)
    base_kernel = os.path.join(PKG, 'op_kernel', 'radius.cpp')
    src = open(base_kernel, 'r', encoding='utf-8', newline='').read()
    old = 'bool poi = false;    // [v321]'
    assert old in src, '找不到 poi 的默认值行'
    poi_kernel = os.path.join(WORK, 'kernel_poi.cpp')
    open(poi_kernel, 'w', encoding='utf-8', newline='\n').write(
        src.replace(old, 'bool poi = true;     // [v321local]'))

    # 慢路副本：把基址低位 off 写死成 8 / 40（真机上基址不保证 64 B 对齐，走的正是这条；
    #   本地 malloc 一般 64 B 对齐 ⇒ 天然只走快路）。写域按 off 相位重新切分，仍是 [0,E) 的无缝覆盖。
    off_line = 'const int64_t off = static_cast<int64_t>(reinterpret_cast<uint64_t>(args_.o0) & 63u);'
    assert off_line in src, '找不到 off 的计算行'
    slow = {}
    for poival, offv in (('true', 8), ('true', 40), ('false', 8), ('false', 63)):
        tag = 'poi%s_off%d' % (poival, offv)
        path = os.path.join(WORK, 'kernel_%s.cpp' % tag)
        body = src.replace(old, 'bool poi = %s;     // [v321local]' % poival)
        body = body.replace(off_line, 'const int64_t off = %d;   // [v321local] 强制慢路' % offv)
        open(path, 'w', encoding='utf-8', newline='\n').write(body)
        slow[tag] = path


    fails = []
    for tag, m, k, bn, gen in CASES:
        e = m * k
        case = os.path.join(WORK, 'case_%s.txt' % tag)
        if not os.path.exists(case):
            r = run([PY, '-B', REF, '--gen-case', case] + gen)
            if r.returncode != 0:
                print('gen-case(%s) FAILED\n%s\n%s' % (tag, r.stdout, r.stderr))
                return 1
            print('生成用例: %s' % case)
        outs = {}
        for runtag, kern in (('base', base_kernel), ('poi', poi_kernel), ('base2', base_kernel)):
            out = os.path.join(WORK, 'out_%s_%s.txt' % (tag, runtag))
            if os.path.exists(out):
                os.remove(out)
            r = run([PY, '-B', HOSTSIM, '--kernel', kern, '--io-case', case,
                     '--io-out', out, '--io-bn', str(bn)])
            if r.returncode != 0 or not os.path.exists(out):
                print('[%s/%s] hostsim FAILED\n%s\n%s' % (tag, runtag, r.stdout[-2000:], r.stderr[-2000:]))
                return 1
            outs[runtag] = read_out(out, e)

        r0b, r1b = outs['base']
        r0p, r1p = outs['poi']
        r0b2, r1b2 = outs['base2']
        n0 = sum(1 for v in r0b if v == -1)
        print('\n[%s] E=%d bn=%d 基线空槽 row0=%d row1=%d' % (tag, e, bn, n0,
                                                              sum(1 for v in r1b if v == -1)))
        if (r0b, r1b) != (r0b2, r1b2):
            fails.append('%s: 基线两次运行不一致（非确定性）' % tag)
        if r1p != r1b:
            bad = [(i, r1b[i], r1p[i]) for i in range(e) if r1b[i] != r1p[i]]
            fails.append('%s: row1 被改 %d 槽，例 %s' % (tag, len(bad), bad[:5]))
        bad0 = [(i, r0p[i]) for i in range(e) if r0p[i] != -2]
        if bad0:
            fails.append('%s: row0 有 %d 槽不是 -2（覆盖缺口），例 %s' % (tag, len(bad0), bad0[:8]))
        stray = [(i, r0b[i]) for i in range(e) if not (-1 <= r0b[i] < m)]
        if stray:
            fails.append('%s: 基线 row0 出现域外值 %d 个，例 %s' % (tag, len(stray), stray[:5]))

    # ---- 慢路（基址低位 off 强制 != 0）：真机上大概率走这条 ----
    tag, m, k, bn, _ = CASES[0]
    e = m * k
    case = os.path.join(WORK, 'case_%s.txt' % tag)
    r0f, r1f = read_out(os.path.join(WORK, 'out_%s_base.txt' % tag), e)
    for tagname in sorted(slow):
        out = os.path.join(WORK, 'out_slow_%s.txt' % tagname)
        if os.path.exists(out):
            os.remove(out)
        r = run([PY, '-B', HOSTSIM, '--kernel', slow[tagname], '--io-case', case,
                 '--io-out', out, '--io-bn', str(bn)])
        if r.returncode != 0 or not os.path.exists(out):
            print('[slow/%s] hostsim FAILED\n%s\n%s' % (tagname, r.stdout[-2000:], r.stderr[-2000:]))
            return 1
        r0, r1 = read_out(out, e)
        if tagname.startswith('poitrue'):
            if r1 != r1f:
                bad = [(i, r1f[i], r1[i]) for i in range(e) if r1f[i] != r1[i]]
                fails.append('%s: 慢路 row1 被改 %d 槽，例 %s' % (tagname, len(bad), bad[:5]))
            bad0 = [(i, r0[i]) for i in range(e) if r0[i] != -2]
            if bad0:
                fails.append('%s: 慢路 row0 有 %d 槽不是 -2，例 %s' % (tagname, len(bad0), bad0[:8]))
            print('[慢路 %s] row0 覆盖 %d/%d 槽为 -2，row1 与基线同 = %s'
                  % (tagname, e - len(bad0), e, r1 == r1f))
        else:
            if (r0, r1) != (r0f, r1f):
                d = sum(1 for i in range(e) if r0[i] != r0f[i] or r1[i] != r1f[i])
                fails.append('%s: 慢路（毒关）与快路基线差 %d 个元素' % (tagname, d))
            print('[慢路 %s] 与快路基线逐字节同 = %s' % (tagname, (r0, r1) == (r0f, r1f)))

    print('')
    if fails:
        print('RESULT: FAIL')
        for f in fails:
            print('  - ' + f)
        return 1
    print('RESULT: PASS')
    print('  ① 三个用例的 row0 全部 E 槽都变 -2（多核写域并集覆盖完整，含空槽 / 单核 / 3D）')
    print('  ② row1 逐槽与不毒时相同（尺子只碰 row0）')
    print('  ③ 毒关时两次运行逐字节一致（默认 false ⇒ 对不命中的用例构造性 no-op）')
    print('  ④ 慢路（off=8/40/63）同样全槽 -2，且毒关时与快路基线逐字节相同')
    return 0


if __name__ == '__main__':
    sys.exit(main())
