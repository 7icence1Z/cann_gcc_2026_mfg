"""造三把"尺子"：v207-jmeter / v208-jmeter-local / v209-row0probe（零炮）。

三把尺子都是 `v202-faithful` 的派生物，**扫描/窗/剔除/落批/r 门控一字不动**，
只改"写进 out 的值"，所以读数是**无歧义**的（不依赖"猜哪一维错"）：

  v207-jmeter      : o0 全部写 -2（命中槽与空槽都写）           · o1 保持全局 j
  v208-jmeter-local: o0 全部写 -2                              · o1 改成批内局部号 j - xb
  v209-row0probe   : o0 保持 i（空槽仍 -1）                     · o1 全部写 -1

门控（三包相同，与 v204 一致）：
    probe = (a.bx > 1 || a.by > 1)
`bx > 1` 才是平台 `SetTiling` 里 `seg` 的真门控（`args_.seg = (td.bx > 1u)`），
用例 1 是 `bx==1 && by==1` ⇒ 门控关 ⇒ **与 v202 逐位相同（构造性，不依赖任何假设）**。
门控开着而 `by==1`（`bx>1`）的用例：`yb = py[0] = 0` ⇒ 局部号 ≡ 全局号，这类用例只能读 `E`，
读不出坐标系 —— 本脚本把它们单独列出来（`bx>1, by==1` 一例），用来证明 OR 门控真的生效。

本脚本只负责**装配 + 落盘 + 记账**；语义对拍与预测值见 `verify_rulers.py`。
"""
import hashlib
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPS = os.path.join(ROOT, 'ops', 'radius')
V202 = os.path.join(OPS, 'v202-faithful')

UPLOAD = (('op_kernel', 'radius.cpp'), ('op_kernel', 'radius_tiling.h'),
          ('op_kernel', 'tiling_key_radius.h'), ('op_host', 'radius.cpp'))


def read_lf(path):
    with open(path, 'rb') as fh:
        return fh.read().decode('utf-8').replace('\r\n', '\n')


def write_lf(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    raw = open(path, 'rb').read()
    assert b'\r\n' not in raw, path


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


def fresh(dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(V202, dst)
    # 只重写 kernel 与 NOTES；README.md 是平台模板（391 B, md5 3c478c69…）原样保留，
    # 其余 8 个文件逐字节拷自 v202（op_host + 两个头文件必须与 v202 完全相同）。
    for name in ('NOTES.md', 'op_kernel/radius.cpp'):
        p = os.path.join(dst, *name.split('/'))
        if os.path.exists(p):
            os.remove(p)


# ------------------------------------------------------------------ 公共锚点
SIG_OLD = '''                                       float r, float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {'''
SIG_NEW = '''                                       float r, float r2, int64_t k, bool ignSame,
                                       bool probe,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {'''

CALL_OLD = ('        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, '
            'a.r, a.r2, a.k, a.ignSame, a.o0, a.o1);')
CALL_NEW = '''        // 尺子门控：`bx > 1` 是平台 SetTiling 里 seg 的真门控（args_.seg = (td.bx > 1u)）；
        // 只用 `by > 1` 会漏掉 `bx>1, by==1` 的用例（v204 就是这么漏的，已一并改正）。
        // 用例 1 是 bx==1 && by==1 ⇒ probe == false ⇒ 本包在用例 1 上**逐位等于 v202**。
        const bool probe = (a.bx > 1 || a.by > 1);
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame,
                                  probe, a.o0, a.o1);'''

VOID_YB = '    (void)yb;\n'

FILL_OLD = '''    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }'''

O0_OLD = 'o0[slot + cnt] = i;'
O1_SITES = ('o1[slot + cnt] = j + 0;', 'o1[slot + cnt] = j + 1;',
            'o1[slot + cnt] = j + 2;', 'o1[slot + cnt] = j + 3;',
            'o1[slot + cnt] = j;')


def patch_common(src, tag, why):
    """三包共用：加 probe 参数 + 门控注释 + 调用点。"""
    assert src.count(SIG_OLD) == 1, 'signature 锚点命中 %d 次' % src.count(SIG_OLD)
    src = src.replace(SIG_OLD, SIG_NEW)
    assert src.count(CALL_OLD) == 1, '调用点锚点命中 %d 次' % src.count(CALL_OLD)
    src = src.replace(CALL_OLD, CALL_NEW)
    assert src.count(VOID_YB) == 1
    bump = ''.join('    // %s\n' % ln for ln in why)
    src = src.replace(VOID_YB, VOID_YB + bump)
    return src


# ------------------------------------------------------------------ v207
def build_v207():
    dst = os.path.join(OPS, 'v207-jmeter')
    fresh(dst)
    src = read_lf(os.path.join(V202, 'op_kernel', 'radius.cpp'))
    src = patch_common(src, 'v207', [
        '[v207] J 尺子（仪器，不是候选实现）：只量"我们算出的候选 j"是否等于 golden 的 row1。',
        '  相对 v202 的唯一改动 = 写出 out 的值，扫描/窗/剔除/落批/r 门控一字不动。',
        '    o0: 命中槽与空槽**全部**写 -2（-2 不是任何合法查询号 i，也不是空槽标记 -1）',
        '    o1: 保持不变（命中槽 = 全局 j，空槽 = -1）',
        '  读数含义（预登记在 NOTES.md §2，事后不许改）：',
        '    o0 恒 -2 ⇒ 永远对不上（golden 的 row0 只会是 i 或 -1）⇒ row0 贡献 0 分',
        '    o1 空槽 -2 vs golden -1 ⇒ 空槽也 0 分 ⇒ matched = #(我们与 golden 同 j 的命中槽)',
        '    ⇒ p = F/(2E) = 159/320 = 0.496875 ⟺ 候选 j 与 golden row1（全局号）逐槽相等。',
    ])
    n0 = src.count(O0_OLD)
    assert n0 == 5, 'v207 的 o0 站点数 = %d（应为 5）' % n0
    src = src.replace(O0_OLD, 'o0[slot + cnt] = probe ? -2 : i;')
    fill_new = '''    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = probe ? -2 : -1;
        o1[slot + c] = probe ? -2 : -1;
    }'''
    assert src.count(FILL_OLD) == 1
    src = src.replace(FILL_OLD, fill_new)
    write_lf(os.path.join(dst, 'op_kernel', 'radius.cpp'), src)
    return dst


# ------------------------------------------------------------------ v208
def build_v208():
    dst = os.path.join(OPS, 'v208-jmeter-local')
    fresh(dst)
    src = read_lf(os.path.join(V202, 'op_kernel', 'radius.cpp'))
    src = patch_common(src, 'v208', [
        '[v208] J 尺子（局部号版）：与 v207 同一把尺子，只把 row1 换成**批内局部号** j - xb。',
        '  相对 v207 的唯一改动 = 5 处 o1（4 点展开 4 处 + 尾循环 1 处）多减一个 xb。',
        '  读数含义（预登记在 NOTES.md §2）：',
        '    若 golden 的 row1 是局部号 ⇒ p = F/(2E) = 0.496875（与 v207 的全局号读法镜像）',
        '    若 golden 的 row1 是全局号 ⇒ p = F0/(2E) ≈ f0 * 0.496875（只有 xb == 0 的批能对上）',
    ])
    n0 = src.count(O0_OLD)
    assert n0 == 5
    src = src.replace(O0_OLD, 'o0[slot + cnt] = probe ? -2 : i;')
    for site in O1_SITES[:4]:
        assert src.count(site) == 1, site
        tail = site[len('o1[slot + cnt] = '):-1]          # 'j + 0'..'j + 3'
        src = src.replace(site, 'o1[slot + cnt] = probe ? (%s - xb) : (%s);' % (tail, tail))
    site = 'o1[slot + cnt] = j;'
    assert src.count(site) == 1
    src = src.replace(site, 'o1[slot + cnt] = probe ? (j - xb) : j;')
    fill_new = '''    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = probe ? -2 : -1;
        o1[slot + c] = probe ? -2 : -1;
    }'''
    assert src.count(FILL_OLD) == 1
    src = src.replace(FILL_OLD, fill_new)
    write_lf(os.path.join(dst, 'op_kernel', 'radius.cpp'), src)
    return dst


# ------------------------------------------------------------------ v209
def build_v209():
    dst = os.path.join(OPS, 'v209-row0probe')
    fresh(dst)
    src = read_lf(os.path.join(V202, 'op_kernel', 'radius.cpp'))
    src = patch_common(src, 'v209', [
        '[v209] ROW0 尺子（仪器）：o0 保持写 i，把**所有** o1 改写成 -1（空槽补洞仍 (-1,-1)）。',
        '  相对 v202 的唯一改动 = 5 处 o1 的值，row0 与扫描逻辑一字不动。',
        '  读数含义（预登记在 NOTES.md §2）：',
        '    golden 的 row0 是全局查询号 ⇒ 命中槽 row0 每槽 +1；空槽两边都是 (-1,-1) ⇒ 每槽 +2',
        '      ⇒ matched = F + 2Z ⇒ p = (F + 2Z)/(2E) = 0.5 + Z/(2E) = 0.503125（Z = E/160）',
        '    golden 的 row0 是局部号 i - yb ⇒ 命中槽 row0 只在 py[b] == 0 的批上对上',
        '      ⇒ p = (F_y0 + 2Z)/(2E) ≈ 0.00625 + 很小的量（与 0.503125 差一个数量级）',
        '  ⚠️ 空槽的 +2 与 row0 约定无关（题面固定 (-1,-1)），所以全局号的精确值是 0.503125',
        '     而不是 0.5 —— 差的那 1/320 = Z/(2E) 正是空槽贡献，五位数打印下看得出来。',
    ])
    n0 = src.count(O0_OLD)
    assert n0 == 5
    for site in O1_SITES[:4]:
        assert src.count(site) == 1, site
        tail = site[len('o1[slot + cnt] = '):-1]
        src = src.replace(site, 'o1[slot + cnt] = probe ? -1 : (%s);' % tail)
    site = 'o1[slot + cnt] = j;'
    assert src.count(site) == 1
    src = src.replace(site, 'o1[slot + cnt] = probe ? -1 : j;')
    write_lf(os.path.join(dst, 'op_kernel', 'radius.cpp'), src)
    return dst


# ------------------------------------------------------------------ 报告
def report(tag, dst, base):
    kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
    tot = 0
    for sub, name in UPLOAD:
        p = os.path.join(dst, sub, name)
        raw = open(p, 'rb').read()
        tot += len(raw)
        assert b'\r\n' not in raw, 'CRLF: ' + p
        print('  %-34s %6d B  md5=%s  crlf=%d'
              % (sub + '/' + name, len(raw), md5(p), raw.count(b'\r\n')))
    print('  == %s：kernel %d B  md5=%s' % (tag, os.path.getsize(kp), md5(kp)))
    print('  == upload 合计 %d B（底座 %s 的 kernel md5=%s）' % (tot, base, md5(os.path.join(base, 'op_kernel', 'radius.cpp'))))
    print('  == 版本头：%s' % read_lf(kp).splitlines()[0])
    return kp


def numstat(a, b):
    import subprocess
    r = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--', a, b],
                       cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip().split('\t')[:2]


if __name__ == '__main__':
    print('尺子装配（底座 v202-faithful，kernel md5=%s）'
          % md5(os.path.join(V202, 'op_kernel', 'radius.cpp')))
    for tag, fn in (('v207-jmeter', build_v207), ('v208-jmeter-local', build_v208),
                    ('v209-row0probe', build_v209)):
        d = fn()
        print('=' * 84)
        kp = report(tag, d, V202)
        ns = numstat(os.path.join(V202, 'op_kernel', 'radius.cpp'), kp)
        print('  == numstat vs v202：%s / %s' % (ns[0], ns[1]))
    sys.exit(0)
