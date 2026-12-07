# -*- coding: utf-8 -*-
"""v2043-combo-t3 结构与体积审计：证明"改动只落在 3 个区域"，并打出最终 4 文件指纹。"""
import difflib
import hashlib
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2043-combo-t3'
BASE = 'v2041-csr-v3'
V2036 = 'v2036-c6-ubxband'
V2039 = 'v2039-c3-fast'

FILES = ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
         'op_host/radius.cpp', 'op_kernel/radius.cpp']


def rd(p):
    return io.open(os.path.join(ROOT, p), encoding='utf-8', newline='').read()


def rbk(p):
    with io.open(os.path.join(ROOT, p), 'rb') as f:
        return f.read()


k = rd('ops/radius/%s/op_kernel/radius.cpp' % PKG)
b = rd('ops/radius/%s/op_kernel/radius.cpp' % BASE)

kl, bl = k.split('\n'), b.split('\n')
sm = difflib.SequenceMatcher(None, bl, kl, autojunk=False)
print('== diff %s -> %s ==' % (BASE, PKG))
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    print('  %-8s base[%5d:%5d] -> new[%5d:%5d]  (Δlines %+d)' % (tag, i1 + 1, i2, j1 + 1, j2, (j2 - j1) - (i2 - i1)))
op = [o for o in sm.get_opcodes() if o[0] != 'equal']
print('  changed regions =', len(op))

# 三个允许区域的身份判定
regions = []
for tag, i1, i2, j1, j2 in op:
    txt = '\n'.join(kl[j1:j2])
    oldtxt = '\n'.join(bl[i1:i2])
    def com_only(s):
        return all((not x.strip()) or x.strip().startswith('//') for x in s.split('\n'))
    kind = ('注释裁剪（零语义：只删/改整行注释）' if com_only(txt) and com_only(oldtxt) else
            'c6 新增块' if 'RadiusC6UbXBand' in txt and 'RadiusXbBid' in txt else
            'c6 调度行' if 'RadiusC6UbXBand<DD, FP16>' in txt else
            'c3 RadiusTile4Scan' if ('tbMax' in txt or 'selv4' in txt or 'oSEL' in txt) else
            '未分类')
    regions.append(kind)
    print('  -> %s' % kind)
assert regions.count('c6 新增块') == 1, regions
assert regions.count('c6 调度行') == 1, regions
assert regions.count('c3 RadiusTile4Scan') >= 6, regions
assert '未分类' not in regions, regions
nc = sum(1 for r in regions if r == 'c3 RadiusTile4Scan')
print('  REGION CHECK: %d 处代码改动（c3 ×%d / c6 块 / c6 调度行）+ %d 处纯注释裁剪  ==  OK'
      % (len(regions) - (len(regions) - nc - 2), nc, len(regions) - nc - 2))

# ---- c3 的两个唯一变量在不在 ----
print('\n== 关键代码存在性 ==')
for name, needle, want in [
        ('[v2039] 批量 GatherMask（selt/selv4）', 'LocalTensor<int32_t> selt(TPosition::VECCALC', 1),
        ('[v2039] 单次 V_S 排干', 'SetFlag<HardEvent::V_S>(0);', None),
        ('[v2043-arch] tbMax 批容量', 'const uint32_t tbMax = (tbc < 1u) ? 1u : ((tbc < 4u) ? tbc : 4u);', 1),
        ('[v2043-arch] 组批循环用 tbMax', 'while (q < cnq && na < tbMax) {', 1),
        ('旧写法 na < 4u 已消失', 'na < 4u', 0),
        ('[v2036] c6 臂函数', '__aicore__ inline bool RadiusC6UbXBand(', 1),
        ('[v2036] c6 调度行', 'if (RadiusC6UbXBand<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }', 1),
        ('CORE-BEGIN 标记', '// ======== [CORE-BEGIN] ========', 1),
        ('CORE-END 标记', '// ======== [CORE-END] ========', 1),
        ('测试注入锚点「三路归并」', '            //   ---- 三路归并', 1)]:
    n = k.count(needle)
    ok = (n == want) if want is not None else (n >= 1)
    print('  %-40s count=%d  %s' % (name, n, 'OK' if ok else 'FAIL'))
    assert ok, name

# ---- 4 文件指纹 ----
print('\n== 4 文件指纹（上传集）==')
tot = 0
for f in FILES:
    raw = rbk('ops/radius/%s/%s' % (PKG, f))
    tot += len(raw)
    same = raw == rbk('ops/radius/%s/%s' % (BASE, f))
    print('  %-30s %7d B  CRLF=%d  md5=%s  %s' % (f, len(raw), raw.count(b'\r\n'),
                                                  hashlib.md5(raw).hexdigest(),
                                                  '(== v2041)' if same else '(changed)'))
print('  TOTAL = %d B   (判题硬限 399360 / 本包上限 385000)' % tot)
assert tot < 399360 and tot <= 385000
assert rbk('ops/radius/%s/op_kernel/radius.cpp' % PKG).count(b'\r\n') == 0
print('\nAUDIT: PASS')
