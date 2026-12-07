import io, os, shutil, hashlib, re

ROOT = r'D:\cann_gcc_2026_mfg'
PAR = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1608-bd8c2')

OLD = 'int32_t cap = wide_axis ? block_dim : 20;'
NEW = 'int32_t cap = wide_axis ? block_dim : ((m > 0 && m <= 24) ? 8 : 20);'
# 唯一变量：上面这一行表达式 + 紧随其后的说明注释块（注释不改语义）

def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest().upper()

def crlf(p):
    b = open(p, 'rb').read()
    return b.count(b'\r\n'), len([c for c in b if c < 0x20 and c not in (0x0a, 0x09, 0x0d)])

# ---------- 0. 前置核对：父包状态 ----------
assert os.path.isdir(PAR), 'parent missing'
if os.path.isdir(PKG):
    raise SystemExit('REFUSE: %s already exists' % PKG)

par_host = os.path.join(PAR, 'op_host', 'radius.cpp')
src = io.open(par_host, encoding='utf-8', newline='').read()
assert src.count(OLD) == 1, 'OLD must appear exactly once, got %d' % src.count(OLD)
lines = src.split('\n')
hit = [i for i, l in enumerate(lines) if OLD in l]
print('父包 host hits =', [(i + 1) for i in hit])

# ---------- 1. 整目录复制 ----------
shutil.copytree(PAR, PKG)
print('copied ->', PKG)

# ---------- 2. 只改 host 那一行 + 加注释块 ----------
COMMENT = '''        // [v1608-bd8c2] µs 级格里 m 小的两格（c2/c8, m=20）把上限核数 20 -> 8。
        //   理由与证据链见本包 NOTES.md §1/§2；**内核一个字节未动**（md5 与 v940 相同）。
        //   生效面 = {c2, c8}，且这一句只对 wide_axis == false 的格子起作用。
        //   净增益 = t0(20) - t0(8) - 2*cq = 0.974 - 0.356 = 0.618 µs（**不含 prep、不含 disint**）。
'''
patched = src.replace(OLD, COMMENT + '        ' + NEW)
assert patched.count(NEW) == 1 and patched.count(OLD) == 0
dst_host = os.path.join(PKG, 'op_host', 'radius.cpp')
with io.open(dst_host, 'w', encoding='utf-8', newline='\n') as f:
    f.write(patched)

# ---------- 3. 体积 / md5 / 换行 ----------
print('\n%-26s %10s  %s' % ('file', 'bytes', 'md5'))
for rel in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
            'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp'):
    a, b = os.path.join(PAR, rel), os.path.join(PKG, rel)
    la, lb = os.path.getsize(a), os.path.getsize(b)
    ma, mb = md5(a), md5(b)
    print('%-26s %10d  %s  %s' % (rel, lb, mb, '== 父包' if ma == mb else '** 已改 (+%d B)' % (lb - la)))
    c, ctl = crlf(b)
    assert c == 0, '%s has %d CRLF' % (rel, c)
    assert ctl == 0, '%s has %d ctrl' % (rel, ctl)
print('CRLF/ctrl: 四文件全 0  PASS')

# ---------- 4. 逐行 diff：必须只有 1 行表达式 + 注释 ----------
a = io.open(par_host, encoding='utf-8', newline='').read().split('\n')
b = io.open(dst_host, encoding='utf-8', newline='').read().split('\n')
print('\nhost: 父 %d 行 -> 本包 %d 行 (+%d)' % (len(a), len(b), len(b) - len(a)))
print('  新增行里表达式 =', sum(1 for l in b if NEW in l), '（必须 1）')
print('  残留旧表达式 =', sum(1 for l in b if OLD in l), '（必须 0）')
print('  去注释后逐字相同 =', [l for l in b if not l.lstrip().startswith('//')
                            and 'v1608-bd8c2' not in l and NEW not in l] == [l for l in a if NEW not in l])

# ---------- 5. 生效面证明：wide_axis 为真的格子 cap 两侧恒等 ----------
print('\n=== 生效面（按 host L148 判据，不用未知量）===')
print('  L148: wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536))')
print('  L149: cap = wide_axis ? block_dim : [(m>0 && m<=24) ? 8 : 20]')
print('  ⇒ wide_axis == true 时 cap 两侧**都是 block_dim** ⇒ 该格字节级不变，与 n/m/k 精确值无关。')
cells = [
    # name, wide_axis, 证据
    ('c1', False, 'n=448<8192; m*k=2400<65536; m=75>24 ⇒ cap=20（不变）'),
    ('c2', False, 'n=448<8192; m*k=20*k<65536（k<64）; m=20<=24 ⇒ cap=8  ★变'),
    ('c3', True,  'fp16/K>=64/D=2: n∈[16384,24576) ⇒ n>=8192 成立'),
    ('c4', True,  'n∈[16384,24576) ⇒ n>=8192 成立（m/k 未知也不需要）'),
    ('c5', True,  'n∈[57344,65536) ⇒ n>=8192 成立'),
    ('c6', True,  'n<8192 但 m=52028 ⇒ m*k>=65536 对任意 k>=2 成立；'
                  '而**今日 c6 已在 40 核上跑**（AGENTS §4(b)）⇒ wide_axis 必为真，自证'),
    ('c7', False, 'n=448; m=75>24 ⇒ cap=20（不变）'),
    ('c8', False, 'n=448; m=20<=24 ⇒ cap=8  ★变'),
]
for nm, wa, why in cells:
    print('  %-3s wide_axis=%-5s %s' % (nm, wa, why))
chg = [n for n, wa, _ in cells if not wa and n in ('c2', 'c8')]
print('  ⇒ 实际变化面 =', chg, '；ms 四格全部 wide_axis=true ⇒ 零变化')
